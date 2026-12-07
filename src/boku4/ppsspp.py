"""PPSSPP harness: launch the emulator and drive its WebSocket debugger.

Dev-only (the patcher never imports this). Protocol reference: PPSSPP
`Core/Debugger/WebSocket/*.cpp` (v1.20.4). Requests are JSON text frames
{"event": name, "ticket": t, ...params}; replies echo the ticket, and errors
come back as {"event": "error", "message": ..., "ticket": t}.

The harness runs PPSSPP with its own ini (`--config=`) so test settings never
touch the owner's play settings; the memstick is still the portable one.
"""

from __future__ import annotations

import base64
import itertools
import json
import os
import socket
import struct
import subprocess
import time
from pathlib import Path

DEFAULT_PORT = 45333


class DebuggerError(RuntimeError):
    pass


class WebSocket:
    """Minimal RFC 6455 client: text frames, client masking, ping/pong, close."""

    def __init__(self, host: str, port: int, path: str, timeout: float = 10.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
               f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        self.sock.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise DebuggerError("connection closed during handshake")
            head += chunk
        status, _, rest = head.partition(b"\r\n\r\n")
        if b" 101 " not in status.split(b"\r\n", 1)[0]:
            raise DebuggerError(f"handshake failed: {status[:80]!r}")
        self.buf = rest

    def _recv_exact(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(max(65536, n - len(self.buf)))
            if not chunk:
                raise DebuggerError("connection closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        mask = os.urandom(4)
        n = len(payload)
        if n < 126:
            head = struct.pack("!BB", 0x80 | opcode, 0x80 | n)
        elif n < 1 << 16:
            head = struct.pack("!BBH", 0x80 | opcode, 0x80 | 126, n)
        else:
            head = struct.pack("!BBQ", 0x80 | opcode, 0x80 | 127, n)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(head + mask + masked)

    def send_text(self, text: str) -> None:
        self._send_frame(0x1, text.encode("utf-8"))

    def recv_text(self) -> str:
        parts: list[bytes] = []
        while True:
            b0, b1 = self._recv_exact(2)
            opcode, n = b0 & 0x0F, b1 & 0x7F
            if n == 126:
                n = struct.unpack("!H", self._recv_exact(2))[0]
            elif n == 127:
                n = struct.unpack("!Q", self._recv_exact(8))[0]
            mask = self._recv_exact(4) if b1 & 0x80 else None
            data = self._recv_exact(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x9:      # ping
                self._send_frame(0xA, data)
                continue
            if opcode == 0x8:      # close
                raise DebuggerError("server closed the connection")
            if opcode in (0x1, 0x0, 0x2):
                parts.append(data)
                if b0 & 0x80:
                    return b"".join(parts).decode("utf-8")

    def close(self) -> None:
        try:
            self._send_frame(0x8, b"")
        except OSError:
            pass
        self.sock.close()


def wait_until(pred, timeout: float, every: float = 0.1, between=None):
    """Poll `pred()` until it returns something truthy; that value, or None after `timeout` seconds.
    `between()` runs after each miss (for example a button tap). Replaces fixed sleeps: the harness
    goes on as soon as RAM shows the state it waits for (S15 harness speed-up)."""
    end = time.monotonic() + timeout
    while True:
        got = pred()
        if got:
            return got
        if time.monotonic() >= end:
            return None
        if between is not None:
            between()
        time.sleep(every)


class Debugger:
    def __init__(self, port: int = DEFAULT_PORT, host: str = "127.0.0.1", timeout: float = 10.0):
        self.ws = WebSocket(host, port, "/debugger", timeout)
        self._tickets = itertools.count(1)

    def send(self, event: str, **params) -> None:
        self.ws.send_text(json.dumps({"event": event, **params}))

    def call(self, event: str, **params) -> dict:
        ticket = f"t{next(self._tickets)}"
        self.ws.send_text(json.dumps({"event": event, "ticket": ticket, **params}))
        while True:
            msg = json.loads(self.ws.recv_text())
            if msg.get("ticket") != ticket:
                continue  # broadcast events (log lines, cpu.stepping notices...)
            if msg.get("event") == "error":
                raise DebuggerError(f"{event}: {msg.get('message')}")
            return msg

    def wait_event(self, event: str, timeout: float = 10.0) -> dict:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            msg = json.loads(self.ws.recv_text())
            if msg.get("event") == event:
                return msg
        raise DebuggerError(f"timed out waiting for {event}")

    def status(self) -> dict:
        return self.call("game.status")

    # --- memory (PSP virtual addresses, e.g. 0x08804000) ---
    def read(self, address: int, size: int) -> bytes:
        return base64.b64decode(self.call("memory.read", address=address, size=size)["base64"])

    def write(self, address: int, data: bytes) -> None:
        self.call("memory.write", address=address, base64=base64.b64encode(data).decode())

    def read_u32(self, address: int) -> int:
        return self.call("memory.read_u32", address=address)["value"] & 0xFFFFFFFF

    def write_u32(self, address: int, value: int) -> None:
        self.write(address, struct.pack("<I", value & 0xFFFFFFFF))

    # --- input. Button names: cross circle square triangle up down left right
    #     start select ltrigger rtrigger (PPSSPP InputSubscriber). ---
    def press(self, button: str, frames: int = 4) -> None:
        """Press and release one button; the press lasts `frames` frames."""
        self.call("input.buttons.press", button=button, duration=frames)

    def tap(self, button: str, frames: int = 2) -> None:
        """Press one button without waiting for the reply (fast menu mashing; `press` waits for
        the press to end). The reply is skipped by the next `call`."""
        self.send("input.buttons.press", button=button, duration=frames)

    def hold(self, buttons: dict[str, bool]) -> None:
        self.call("input.buttons.send", buttons=buttons)

    def analog(self, x: float, y: float) -> None:
        """Set the left stick (-1..1 each; y = 1 is up). The field walks with the stick, not the d-pad."""
        self.call("input.analog.send", x=x, y=y, stick="left")

    def pause(self) -> bool:
        """Pause the CPU; True if this call paused it (False: it was already paused)."""
        if self.call("cpu.status").get("stepping"):
            return False
        self.send("cpu.stepping")
        try:
            self.wait_event("cpu.stepping", timeout=3.0)
        except (OSError, DebuggerError):
            if not self.call("cpu.status").get("stepping"):
                raise
        return True

    def resume(self) -> None:
        if not self.call("cpu.status").get("stepping"):
            return
        self.send("cpu.resume")
        try:
            self.wait_event("cpu.resume", timeout=3.0)
        except (OSError, DebuggerError):
            if self.call("cpu.status").get("stepping"):
                raise

    def screenshot_png(self) -> bytes:
        """PNG of the current output frame. Pauses the CPU briefly if it is running."""
        # cpu.stepping / cpu.resume reply only with a broadcast event (no ticket).
        paused_here = False
        if not self.call("cpu.status").get("stepping"):
            self.send("cpu.stepping")
            self.wait_event("cpu.stepping")
            paused_here = True
        try:
            msg = self.call("gpu.buffer.screenshot", type="uri")
        finally:
            if paused_here:
                self.send("cpu.resume")
                self.wait_event("cpu.resume")
        uri = msg["uri"]
        return base64.b64decode(uri.split(",", 1)[1])

    def close(self) -> None:
        self.ws.close()


def _png(width: int, height: int, rgb_rows: list[bytes]) -> bytes:
    import zlib

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    raw = b"".join(b"\x00" + row for row in rgb_rows)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


def capture_window(pid: int) -> "Capture":
    """PNG of the client area of the main window of process `pid` (Windows only).

    Uses PrintWindow(PW_RENDERFULLCONTENT), which works for Vulkan/D3D windows
    even when they are partly covered.

    Why not the WebSocket debugger: in PPSSPP 1.20.4 gpu.buffer.screenshot and
    gpu.buffer.renderColor fail with "Could not download output" whenever the
    CPU is paused (Vulkan, D3D11, OpenGL and the software renderer alike), and
    the API has no GE-level break that would make the readback work.
    """
    import ctypes
    from ctypes import wintypes

    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    # Without DPI awareness, GetClientRect returns scaled (logical) pixels while
    # PrintWindow draws physical ones, so on a 200% display we'd get a quarter.
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):
            found.append(hwnd)
        return True

    user32.EnumWindows(enum, 0)
    if not found:
        raise DebuggerError(f"no visible window for pid {pid}")
    hwnd = found[0]
    if user32.IsIconic(hwnd):          # minimized: restore it without taking focus
        SW_SHOWNOACTIVATE = 4
        user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
        time.sleep(0.5)
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    w, h = rect.right, rect.bottom
    if w <= 0 or h <= 0:
        raise DebuggerError("window has no client area (minimized?)")
    hdc_win = user32.GetDC(hwnd)
    hdc = gdi32.CreateCompatibleDC(hdc_win)
    bmp = gdi32.CreateCompatibleBitmap(hdc_win, w, h)
    gdi32.SelectObject(hdc, bmp)
    PW_CLIENTONLY, PW_RENDERFULLCONTENT = 1, 2
    if not user32.PrintWindow(hwnd, hdc, PW_CLIENTONLY | PW_RENDERFULLCONTENT):
        raise DebuggerError("PrintWindow failed")

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                    ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

    bih = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(hdc, bmp, 0, h, buf, ctypes.byref(bih), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(hdc)
    user32.ReleaseDC(hwnd, hdc_win)

    return Capture(w, h, buf.raw)


class Capture:
    def __init__(self, width: int, height: int, bgra: bytes):
        self.width, self.height, self.bgra = width, height, bgra

    def png(self) -> bytes:
        w, rows = self.width, []
        for y in range(self.height):
            line = self.bgra[y * w * 4:(y + 1) * w * 4]
            rgb = bytearray(w * 3)
            rgb[0::3], rgb[1::3], rgb[2::3] = line[2::4], line[1::4], line[0::4]
            rows.append(bytes(rgb))
        return _png(w, self.height, rows)

    def thumbnail(self, tw: int = 48, th: int = 27) -> bytes:
        """Mean green-channel value per cell: a cheap, resolution-independent signature."""
        out = bytearray(tw * th)
        w, h = self.width, self.height
        for ty in range(th):
            y0, y1 = ty * h // th, (ty + 1) * h // th
            for tx in range(tw):
                x0, x1 = tx * w // tw, (tx + 1) * w // tw
                total = n = 0
                for y in range(y0, y1, 2):
                    row = self.bgra[(y * w + x0) * 4 + 1:(y * w + x1) * 4:8]
                    total += sum(row)
                    n += len(row)
                out[ty * tw + tx] = total // max(n, 1)
        return bytes(out)


def thumb_distance(a: bytes, b: bytes) -> float:
    if len(a) != len(b):
        raise ValueError("thumbnail sizes differ")
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


# Pixel-exact capture (vwf-check): the PSP frame at 1x, scaled to the window by whole
# pixels without filtering, so every PSP pixel is a solid NxN block in the capture.
NATIVE_1X = {"InternalResolution": "1", "BufferFiltering": "2", "TextureFiltering": "2",
             "DisplayIntegerScale": "True"}
# [General] keys that pin the window so the client area holds the frame at 3x (1440x816).
WINDOW_3X = {"WindowWidth": "1462", "WindowHeight": "902"}


def write_harness_ini(path: Path, port: int, backend: str = "3 (VULKAN)",
                      graphics: dict[str, str] | None = None, general: dict[str, str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    extra = "".join(f"{k} = {v}\n" for k, v in (graphics or {}).items())
    gen = "".join(f"{k} = {v}\n" for k, v in (general or {}).items())
    path.write_text(
        "[General]\n"
        "RemoteDebuggerOnStartup = True\n"
        "RemoteDebuggerLocal = True\n"
        f"RemoteISOPort = {port}\n"
        "CheckForNewVersion = False\n"
        "FirstRun = False\n"
        "NotificationPos = -1\n"      # no "State loaded" notice in captures (S15: loads now take 0.1 s, not 3)
        + gen +
        "[Graphics]\n"
        f"GraphicsBackend = {backend}\n" + extra,
        encoding="utf-8",
    )


HARNESS_INI = "boku4-harness.ini"


def launch(exe: Path, iso: Path, port: int = DEFAULT_PORT, boot_timeout: float = 60.0,
           state: Path | None = None,
           graphics: dict[str, str] | None = None,
           general: dict[str, str] | None = None) -> tuple[subprocess.Popen, Debugger]:
    """Start PPSSPP on `iso` and return (process, connected debugger) once the game runs.

    PPSSPP resolves `--config=<name>` inside memstick/PSP/SYSTEM (an absolute
    path is silently ignored and the main ppsspp.ini is used instead), so the
    harness ini is written there. `state` loads a savestate right after boot
    (PPSSPP's --state= flag).
    """
    write_harness_ini(exe.parent / "memstick" / "PSP" / "SYSTEM" / HARNESS_INI, port, graphics=graphics,
                      general=general)
    ensure_state_keys(exe.parent / "memstick" / "PSP" / "SYSTEM" / "controls.ini")
    args = [str(exe), f"--config={HARNESS_INI}"]
    if state is not None:
        args.append(f"--state={state.resolve()}")
    proc = subprocess.Popen(args + [str(iso)])
    end = time.monotonic() + boot_timeout
    last: Exception | None = None
    while time.monotonic() < end:
        if proc.poll() is not None:
            raise DebuggerError(f"PPSSPP exited with code {proc.returncode}")
        try:
            dbg = Debugger(port)
            if dbg.status().get("game"):
                return proc, dbg
            dbg.close()
        except (OSError, DebuggerError) as e:
            last = e
        time.sleep(1.0)
    proc.kill()
    raise DebuggerError(f"game did not start within {boot_timeout}s ({last})")


STATE_KEYS = {"Save State": "1-132", "Load State": "1-134"}   # F2 / F4 (PPSSPP keycodes)


def ensure_state_keys(controls: Path, extra: dict[str, str] | None = None) -> None:
    """`save_state` posts F2. PPSSPP rewrites controls.ini and can drop the Save State mapping
    (it happened between S06 and S07), so put the F2/F4 mappings back before every launch."""
    lines = controls.read_text(encoding="utf-8-sig").splitlines() if controls.is_file() else ["[ControlMapping]"]   # PPSSPP writes a BOM
    have = {ln.split("=")[0].strip() for ln in lines if "=" in ln}
    missing = [f"{k} = {v}" for k, v in {**STATE_KEYS, **(extra or {})}.items() if k not in have]
    if not missing:
        return
    i = next((k for k, ln in enumerate(lines) if ln.strip() == "[ControlMapping]"), None)
    if i is None:
        lines = ["[ControlMapping]"] + missing + lines
    else:
        lines[i + 1:i + 1] = missing
    controls.write_text("\n".join(lines) + "\n", encoding="utf-8")


def menu_command(hwnd: int, label: str) -> int | None:
    """Command id of the main-window menu item whose text (without '&' and the shortcut) is `label`.
    In 1.20.4: File > Save state = 40034, Load state = 40035."""
    import ctypes
    from ctypes import wintypes

    u = ctypes.WinDLL("user32")
    u.GetMenu.restype = wintypes.HMENU
    u.GetMenu.argtypes = [wintypes.HWND]
    u.GetSubMenu.restype = wintypes.HMENU
    u.GetSubMenu.argtypes = [wintypes.HMENU, ctypes.c_int]
    u.GetMenuItemCount.argtypes = [wintypes.HMENU]
    u.GetMenuItemID.restype = wintypes.UINT
    u.GetMenuItemID.argtypes = [wintypes.HMENU, ctypes.c_int]
    u.GetMenuStringW.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.LPWSTR, ctypes.c_int, wintypes.UINT]

    def walk(m) -> int | None:
        for i in range(u.GetMenuItemCount(m)):
            buf = ctypes.create_unicode_buffer(256)
            u.GetMenuStringW(m, i, buf, 256, 0x400)       # MF_BYPOSITION
            sub = u.GetSubMenu(m, i)
            if sub:
                found = walk(sub)
                if found is not None:
                    return found
            elif buf.value.split("\t")[0].replace("&", "").strip().lower() == label:
                return u.GetMenuItemID(m, i)
        return None

    menu = u.GetMenu(hwnd)
    return walk(menu) if menu else None


def _main_window(pid: int) -> int:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):
            found.append(hwnd)
        return True

    user32.EnumWindows(enum, 0)
    if not found:
        raise DebuggerError(f"no visible window for pid {pid}")
    return found[0]


def save_state(exe: Path, proc: subprocess.Popen, dest: Path, timeout: float = 10.0) -> Path:
    """Save to PPSSPP slot 0 with its default hotkey (F2) and copy the file to `dest`.

    The WebSocket API in 1.20.4 has no savestate events, so this posts the key
    to the emulator window (Windows only). Savestates hold game memory: work/ only.
    """
    import ctypes
    import shutil

    slot = exe.parent / "memstick" / "PSP" / "PPSSPP_STATE"
    before = {p: p.stat().st_mtime for p in slot.glob("*.ppst")} if slot.is_dir() else {}
    user32 = ctypes.WinDLL("user32")
    user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    hwnd = _main_window(proc.pid)
    cmd = menu_command(hwnd, "save state")
    if cmd is not None:   # File > Save state (quick save to the current slot): needs no focus or key map
        user32.PostMessageW(hwnd, 0x111, cmd, 0)          # WM_COMMAND
    else:
        VK_F2, WM_KEYDOWN, WM_KEYUP = 0x71, 0x100, 0x101
        user32.PostMessageW(hwnd, WM_KEYDOWN, VK_F2, 0x003C0001)
        time.sleep(0.1)
        user32.PostMessageW(hwnd, WM_KEYUP, VK_F2, 0xC03C0001)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        time.sleep(0.5)
        for p in slot.glob("*_0.ppst"):
            if before.get(p) != p.stat().st_mtime:
                time.sleep(0.5)  # let the write finish
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, dest)
                return dest
    raise DebuggerError("savestate did not appear (is the window focused/visible?)")


def quit_(proc: subprocess.Popen, dbg: Debugger | None) -> None:
    if dbg:
        dbg.close()
    proc.terminate()
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        proc.kill()
