"""Entry point of the frozen (PyInstaller) patcher: no arguments -> the window; arguments -> the CLI
(so `patch ...` and the internal `_patch-stage` child work from the exe)."""

from __future__ import annotations

import multiprocessing
import os
import sys


def _fix_stdio() -> None:
    """A windowed exe has no console: sys.stdout/stderr may be None. When the parent gave us a pipe (the
    `_patch-stage` child), write UTF-8 to it; otherwise discard."""
    for fd, name in ((1, "stdout"), (2, "stderr")):
        if getattr(sys, name) is None:
            try:
                os.fstat(fd)
                stream = open(fd, "w", encoding="utf-8", errors="replace", buffering=1, closefd=False)
            except OSError:
                stream = open(os.devnull, "w", encoding="utf-8")
            setattr(sys, name, stream)
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _report(text: str) -> None:
    """Never let an error reach PyInstaller's "Unhandled exception" dialog: stderr (console or the parent's
    pipe) and a log file in the temp folder."""
    try:
        print(text, file=sys.stderr, flush=True)
    except Exception:  # noqa: BLE001
        pass
    try:
        import tempfile
        from pathlib import Path

        (Path(tempfile.gettempdir()) / "boku4-patcher-error.log").write_text(text, encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def main() -> int:
    multiprocessing.freeze_support()     # the build and CSO writer use process pools
    _fix_stdio()
    try:
        from boku4 import cli

        if len(sys.argv) > 1:
            return cli.main(sys.argv[1:])
        from boku4 import gui

        return gui.main()
    except SystemExit as e:
        if e.code not in (None, 0) and not isinstance(e.code, int):
            _report(str(e.code))
            return 1
        return e.code or 0
    except BaseException:  # noqa: BLE001
        import traceback

        _report(traceback.format_exc())
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
