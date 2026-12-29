"""Build OpenDGUS_Device without building the Electron editor or its server."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    if sys.platform != "win32":
        platform = sys.platform
    else:
        platform = "x64" if sys.maxsize > 2**32 else "ia32"
    subprocess.run([sys.executable, "-m", "PyInstaller", "packaging/device.spec", "--noconfirm",
                    "--clean", "--distpath", "packaging/dist", "--workpath", "packaging/build"],
                   cwd=ROOT, check=True)
    src = ROOT / "packaging/dist/OpenDGUS_Device"
    dest = ROOT / "packaging/dist/device-packages"
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest / f"OpenDGUS_Device-{version}-{platform}.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for file in sorted(src.rglob("*")):
            if file.is_file():
                z.write(file, file.relative_to(src.parent))
        z.write(ROOT / "docs/reference/stm32.md", "OpenDGUS_Device/docs/reference/stm32.md")
        z.write(ROOT / "docs/reference/quick-start.ru.md", "OpenDGUS_Device/docs/reference/quick-start.ru.md")
        z.write(ROOT / "docs/images/stm32.png", "OpenDGUS_Device/docs/images/stm32.png")
    sys.path.insert(0, str(ROOT / "src"))
    from opendgus_device.export import export_c

    uart = dest / f"OpenDGUS_Device-{version}-UART-C.zip"
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(uart, "w", zipfile.ZIP_DEFLATED) as z:
        example = export_c(tmp, 115200, False, [], "5001", 16, "1")
        for file in sorted(example.iterdir()):
            z.write(file, file.relative_to(tmp))
    checksums = []
    for package in (archive, uart):
        with zipfile.ZipFile(package) as z:
            bad = z.testzip()
            if bad:
                raise ValueError(f"Corrupt archive member {bad}")
        with package.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        checksums.append(f"{digest}  {package.name}\n")
        print(package)
    (dest / "SHA256SUMS.txt").write_text("".join(checksums), encoding="ascii")


if __name__ == "__main__":
    main()
