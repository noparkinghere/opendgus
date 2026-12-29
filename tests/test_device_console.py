"""Interoperability of the exported C99 UART library and the standalone STM32 simulator."""
import importlib.util
from pathlib import Path
import subprocess
import sys

import pytest

from opendgus.data.controllers.python.opendgus import frame, words
from opendgus.emulator import desktop
from opendgus.emulator.stm32 import STM32
from opendgus_device.export import export_c


@pytest.mark.parametrize("locale", ["ru", "ru-RU", "Russian_Russia"])
def test_device_russian_locale(tmp_path, monkeypatch, locale):
    pytest.importorskip("tkinter")
    from opendgus_device import console

    monkeypatch.setattr(console, "PREFERENCE", tmp_path / "OpenDGUS_Device" / "language.txt")
    monkeypatch.setenv("OPENDGUS_DEVICE_LANG", locale)
    assert console.preferred_language() == "ru"
    assert console.translations()["connect"] == "Подключить"
    assert console.translations()["clear"] == "Очистить"


def test_device_keeps_language_until_user_changes_it(tmp_path, monkeypatch):
    pytest.importorskip("tkinter")
    from opendgus_device import console

    old = tmp_path / "OpenDGUS_Buds" / "language.txt"
    new = tmp_path / "OpenDGUS_Device" / "language.txt"
    monkeypatch.setattr(console, "PREFERENCE", new)
    monkeypatch.setenv("OPENDGUS_DEVICE_LANG", "en")
    assert console.preferred_language() == "en"
    old.parent.mkdir()
    old.write_text("ro", encoding="utf8")
    assert console.preferred_language() == "ro"
    new.parent.mkdir()
    new.write_text("zh-CN", encoding="utf8")
    assert console.preferred_language() == "zh-CN"
    assert old.read_text(encoding="utf8") == "ro"


def test_device_discovery_is_optional_and_persistent(tmp_path, monkeypatch):
    name = "OpenDGUS_Device.exe" if sys.platform == "win32" else "OpenDGUS_Device"
    path = tmp_path / "OpenDGUS_Device" / name
    config = tmp_path / "device-path.txt"
    monkeypatch.setenv("OPENDGUS_APP_DIR", str(tmp_path / "OpenDGUS_Host"))
    monkeypatch.setenv("OPENDGUS_DEVICE_CONFIG", str(config))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    with pytest.raises(FileNotFoundError):
        desktop.launch_command()
    path.parent.mkdir()
    path.touch()
    assert desktop.launch_command() == [str(path)]
    bundled = tmp_path / "OpenDGUS_Host" / "OpenDGUS_Device" / name
    bundled.parent.mkdir(parents=True)
    bundled.touch()
    assert desktop.launch_command() == [str(bundled)]
    other = tmp_path / "external dir" / name
    other.parent.mkdir()
    other.touch()
    config.write_text(str(other), encoding="utf8")
    assert desktop.launch_command() == [str(other)]
    config.write_text(str(config), encoding="utf8")
    assert desktop.launch_command() == [str(bundled)]


def test_export_never_overwrites_or_injects_source(tmp_path):
    first = export_c(tmp_path, 115200, False, [], "5000", 16, "1")
    (first / "dgus.c").write_text("custom")
    variables = [dict(vp=0x5001, name="lamp\n#error", type="int16"),
                 dict(vp=0x5002, name="lamp_error", type="uint32")]
    second = export_c(tmp_path, 9600, True, variables, "5001", 16, "-1")
    assert (first / "dgus.c").read_text() == "custom"
    assert {p.name for p in second.iterdir()} == {"dgus.h", "dgus.c", "dgus_stm32_hal.h", "dgus_config.h"}
    text = (second / "dgus_config.h").read_text()
    assert "#error" not in text and "DGUS_VP_LAMP_ERROR_2 0x5002u" in text
    assert "DGUS_SELECTED_VALUE 0xFFFFu" in text and "DGUS_BAUD 9600u" in text
    with pytest.raises(ValueError):
        export_c(tmp_path, 9600, False, [], "FFFF", 32, "2")


def test_cortex_m3_and_host_match_simulated_firmware(tmp_path):
    if not importlib.util.find_spec("ziglang"):
        pytest.skip("install the dev extra to run the ARM and native C checks")
    folder = export_c(tmp_path, 115200, True, [], "5000", 32, "-123456789")
    cc = [sys.executable, "-m", "ziglang", "cc", "-std=c99", "-Wall", "-Wextra", "-Werror"]
    arm = ["-target", "thumb-freestanding-eabi", "-mcpu=cortex_m3", "-ffreestanding", "-Os"]
    adapter = """
#include <stdint.h>
typedef struct { int port; } UART_HandleTypeDef;
enum { HAL_OK };
int HAL_UART_Transmit(UART_HandleTypeDef *, uint8_t *, uint16_t, uint32_t);
#include "dgus_stm32_hal.h"
void configure(dgus_t *d, UART_HandleTypeDef *port) { dgus_hal_init(d, port); }
"""
    (folder / "adapter.c").write_text(adapter)
    for file in ("dgus.c", "adapter.c"):
        subprocess.run([*cc, *arm, "-c", file, "-o", file + ".o"], cwd=folder, check=True)
    harness = r"""
#include <stdio.h>
#include "dgus_config.h"
static int tx(void *p, uint8_t *raw, uint16_t size) {
    (void)p;
    for (unsigned i = 0; i < size; i++) printf("%02X", raw[i]);
    puts("");
    return 0;
}
int main(void) {
    dgus_t d;
    dgus_data_t out;
    for (int crc = 0; crc < 2; ++crc) {
        dgus_init(&d, tx, NULL, crc);
        if (dgus_write_selected(&d) || dgus_read_selected(&d) || dgus_write(&d, 0x5001, 1, 1)
            || dgus_page(&d, 1) || dgus_brightness(&d, 35)) return 1;
        if (!dgus_read(&d, 0xffff, 2) || !dgus_write(&d, 0xffff, 1, 2)
            || !dgus_write(&d, 0, 65536u, 1) || !dgus_read(&d, 0, 0)) return 2;
    }
    int c;
    while ((c = getchar()) != EOF) {
        switch (dgus_feed(&d, (uint8_t)c, &out)) {
            case DGUS_INVALID: puts("BAD"); break;
            case DGUS_ACK: puts("ACK"); break;
            case DGUS_DATA: printf("%04X %04X %04X\n", out.vp, dgus_word(&out,0), dgus_word(&out,1)); break;
            default: break;
        }
    }
    return 0;
}
"""
    (folder / "check.c").write_text(harness)
    exe = folder / ("check.exe" if sys.platform == "win32" else "check")
    subprocess.run([*cc, "dgus.c", "check.c", "-o", str(exe)], cwd=folder, check=True)
    expected = []
    for crc in (False, True):
        board = STM32(115200, crc)
        for args in [(0x82, 0x5000, -123456789, 2), (0x83, 0x5000, 0, 2),
                     (0x82, 0x5001, 1, 1), (0x82, 0x84, 0x5a010001, 2)]:
            expected.append(board.service(*args).hex().upper())
        expected.append(frame(0x82, words(0x82) + b"\x23", crc).hex().upper())
    ack = frame(0x82, b"OK", True)
    data = frame(0x83, words(0x5000) + b"\x02" + words(0xf8a4, 0x32eb), True)
    touch = frame(0x83, words(0x5001) + b"\x01" + words(1), True)
    stream = b"noise\x5a" + ack + data + data[:-1] + bytes([data[-1] ^ 1]) + touch
    result = subprocess.run([str(exe)], input=stream, stdout=subprocess.PIPE, check=True)
    assert result.stdout.decode().splitlines() == expected + ["ACK", "5000 F8A4 32EB", "BAD", "5001 0001 0000"]
