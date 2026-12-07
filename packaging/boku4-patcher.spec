# PyInstaller spec: onedir "boku4-patcher" with two executables sharing one folder:
#   boku4-patcher  (windowed, opens the GUI; arguments -> CLI)
#   boku4-patch    (console, CLI)
# Build (from the repo root):
#   uv run --with pyinstaller --with numpy --with pillow pyinstaller packaging/boku4-patcher.spec \
#       --distpath build/dist --workpath build/pyi --noconfirm
# boku4 modules are imported lazily inside functions, so every one is listed as a hidden import.
from pathlib import Path

root = Path(SPECPATH).parent
src = root / "src"
hidden = ["boku4." + p.stem for p in sorted((src / "boku4").glob("*.py")) if p.stem != "__main__"]
hidden += ["tkinter", "tkinter.ttk", "tkinter.filedialog", "tkinter.messagebox", "tkinter.scrolledtext"]
excludes = ["capstone", "pytest", "matplotlib", "scipy", "pandas", "IPython", "setuptools", "pip", "unittest",
            "pydoc", "doctest", "numpy.tests", "PIL.ImageQt", "PyQt5", "PyQt6", "PySide2", "PySide6"]

a = Analysis(
    [str(src / "boku4" / "frozen_main.py")],
    pathex=[str(src)],
    hiddenimports=hidden,
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

gui_exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="boku4-patcher", console=False, upx=False)
cli_exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="boku4-patch", console=True, upx=False)

coll = COLLECT(gui_exe, cli_exe, a.binaries, a.datas, strip=False, upx=False, name="boku4-patcher")
