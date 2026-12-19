"""Build an independently distributable controller with its own firmware and Tk runtime."""
from pathlib import Path

root = Path(SPECPATH).parent
data = "opendgus/data/stm32"
a = Analysis(
    [str(root / "packaging/entries/stm32.py")],
    pathex=[str(root / "src")],
    datas=[(str(root / "src" / data / "controller.bin"), data),
           (str(root / "app/src/locales/*.json"), data + "/locales"),
           (str(root / "LICENSE"), ".")],
    excludes=["pytest", "numpy", "IPython", "PyInstaller"],
)
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name="OpenDGUS-STM32",
          console=False, icon=str(root / "packaging/icons/icon.ico"), upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="STM32", upx=False)
