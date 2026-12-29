"""Build an independently distributable controller with its own firmware and Tk runtime."""
from pathlib import Path
import sys
import tomllib

root = Path(SPECPATH).parent
data = "opendgus/data/stm32"
name = "OpenDGUS_Device"
version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf8"))["project"]["version"]
metadata = None
if sys.platform == "win32":
    from PyInstaller.utils.win32 import versioninfo as vi
    number = (*map(int, version.split("-")[0].split(".")), 0)
    fields = dict(ProductName=name, FileDescription=name, OriginalFilename=name + ".exe",
                  ProductVersion=version, FileVersion=version)
    metadata = vi.VSVersionInfo(ffi=vi.FixedFileInfo(filevers=number, prodvers=number), kids=[
        vi.StringFileInfo([vi.StringTable("040904B0", [vi.StringStruct(k, v) for k, v in fields.items()])]),
        vi.VarFileInfo([vi.VarStruct("Translation", [1033, 1200])])])
a = Analysis(
    [str(root / "packaging/entries/device.py")],
    pathex=[str(root / "src")],
    datas=[(str(root / "packaging/icons/device.png"), "opendgus_device"),
           (str(root / "packaging/icons/device.ico"), "opendgus_device"),
           (str(root / "src" / data / "controller.bin"), data),
           (str(root / "app/src/locales/*.json"), "opendgus_device/locales"),
           (str(root / "src/opendgus_device/c"), "opendgus_device/c"),
           (str(root / "LICENSE"), ".")],
    hiddenimports=["encodings.gb2312"],
    excludes=["opendgus.emulator.engine", "PIL", "pytest", "numpy", "IPython", "PyInstaller"],
)
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=name, version=metadata,
          console=False, icon=str(root / "packaging/icons/device.ico"), upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name=name, upx=False)
