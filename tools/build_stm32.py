"""Rebuild the bundled Cortex-M3 service with the dev extra's Zig/Clang."""
import subprocess
import sys
import tempfile
from pathlib import Path

firmware = Path(__file__).resolve().parents[1] / "src/opendgus/data/stm32"
zig = [sys.executable, "-m", "ziglang"]
with tempfile.TemporaryDirectory() as temp:
    obj = str(Path(temp) / "controller.o")
    binary = Path(temp) / "controller.bin"
    # Limit code generation to the Thumb-1 subset supported by the Cortex-M3 simulator.
    subprocess.run([*zig, "cc", "-target", "thumb-freestanding-eabi", "-mcpu=cortex_m0",
                    "-Oz", "-ffreestanding", "-c", "controller.c", "-o", obj], cwd=firmware, check=True)
    subprocess.run([*zig, "ld.lld", "-T", "controller.ld", "--oformat=binary", obj, "-o", str(binary)],
                   cwd=firmware, check=True)
    (firmware / "controller.bin").write_bytes(binary.read_bytes())
