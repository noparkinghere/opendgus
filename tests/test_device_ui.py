"""Exercise the actual Tk console with isolated preferences and virtual transports."""
import socket
from pathlib import Path

import pytest
import serial

from opendgus.data.controllers.python.opendgus import frame, words
from opendgus_device import controller_port
from opendgus_device.controller_port import Controller

tk = pytest.importorskip("tkinter")
from opendgus_device import console


@pytest.fixture
def ui(monkeypatch, tmp_path):
    monkeypatch.setattr(console, "PREFERENCE", tmp_path / "OpenDGUS_Device" / "language.txt")
    monkeypatch.setenv("OPENDGUS_DEVICE_LANG", "ru")
    monkeypatch.setattr(console, "ports", lambda: {})
    monkeypatch.setattr(controller_port, "ports", lambda: {})
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display unavailable: {exc}")
    root.withdraw()
    window = console.Console(root)
    try:
        yield window
    finally:
        window.close()


def switch(ui, code):
    ui.languages.set(console.LANGUAGES[code])
    ui.switch_language()
    assert console.preferred_language() == code
    assert ui.labels["title"] in ui.root.title()
    for key, caption in ui.captions.items():
        assert caption.get() == ui.labels[key]


def test_device_switch_and_errors(ui, monkeypatch):
    assert ui.language == "ru"
    assert ui.message["text"] == "Порты не найдены"
    ui.toggle.invoke()
    assert ui.message["text"] == ui.labels["selectPort"]
    ui.mode.current(1)
    ui.choose_mode()
    ui.port.set("неверный код")
    ui.toggle.invoke()
    assert ui.message["text"] == ui.labels["pairFailed"]
    for lang in ("ro", "en", "zh-CN", "ru"):
        switch(ui, lang)
        assert ui.port.get() == "неверный код"
        assert ui.mode.get() == ui.labels["paired"]
        assert ui.message["text"] == ui.labels["pairFailed"]
        assert ui.suffix.get() == ui.labels["noSuffix"]
        assert ui.variable.get() == ui.labels["manual"]
    ui.mode.current(0)
    ui.choose_mode()

    def busy(*args):
        raise OSError("COM1")

    monkeypatch.setattr(Controller, "physical", busy)
    ui.toggle.invoke()
    assert ui.message["text"] == ui.labels["portFailed"] + " COM1"
    switch(ui, "en")
    assert ui.message["text"] == ui.labels["portFailed"] + " COM1"


def test_device_commands_and_export(ui, monkeypatch, tmp_path):
    info = dict(project="Дом", baud=115200, crc=False, upload=False,
                variables=[dict(name="Температура", vp=0x5000, type="int32")],
                pages=[dict(id=2, name="Кухня")])
    host, device = socket.socketpair()
    with host, device:
        host.settimeout(2)
        controller = Controller(device, info)
        monkeypatch.setattr(Controller, "pair", lambda code: controller)
        ui.mode.current(1)
        ui.choose_mode()
        ui.toggle.invoke()
        assert ui.message["text"] == ui.labels["noUpload"]
        assert ui.width.get() == "32 бита"
        assert "CRC16 выкл." in ui.title["text"]
        ui.value.set("-2")
        ui.write.invoke()
        assert host.recv(11) == bytes.fromhex("5A A5 07 82 50 00 FF FF FF FE")
        ui.read.invoke()
        assert host.recv(7) == bytes.fromhex("5A A5 04 83 50 00 02")
        host.sendall(bytes.fromhex("5A A5 08 83 50 00 02 FF FF FF FE"))
        ui.tick()
        assert ui.last["text"] == "Температура  0x5000 = -2"
        ui.jump.invoke()
        assert host.recv(10) == bytes.fromhex("5A A5 07 82 00 84 5A 01 00 02")
        ui.page.set("65536")
        ui.jump.invoke()
        log = ui.log.get("1.0", "end")
        for lang in ("en", "zh-CN", "ro", "ru"):
            switch(ui, lang)
            assert ui.message["text"] == ui.labels["invalidPage"]
            assert ui.title["text"].endswith(ui.labels["crcOff"])
            assert ui.controller is controller and ui.value.get() == "-2"
            assert ui.width.get() == ui.labels["bits32"]
            assert ui.page.get() == "65536" and ui.variable.get().startswith("Температура")
            assert ui.log.get("1.0", "end") == log
        ui.poll.set(True)
        ui.tick()
        assert host.recv(7) == bytes.fromhex("5A A5 04 83 50 00 02")
        target = tmp_path / "Проект"
        target.mkdir()
        results = []
        monkeypatch.setattr(console.filedialog, "askdirectory", lambda **kw: str(target))
        for method in ("showinfo", "showerror"):
            monkeypatch.setattr(console.messagebox, method, lambda *args, **kw: results.append(args))
        ui.export_button.invoke()
        assert results[0][0] == ui.labels["exported"]
        config = (Path(results[0][1]) / "dgus_config.h").read_text()
        assert "DGUS_SELECTED_VALUE 0xFFFFFFFEu" in config
        assert "DGUS_VP_REG_5000 0x5000u" in config
        ui.address.set("Ошибка")
        ui.write.invoke()
        assert ui.message["text"] == ui.labels["invalid"] and not ui.poll.get()
        ui.export_button.invoke()
        assert results[1] == (ui.labels["export"], ui.labels["invalid"])
        host.close()
        ui.tick()
        assert ui.controller is None and ui.message["text"] == ui.labels["lost"]
        assert ui.last["text"] == "—"


def test_device_crc_ack_upload_and_recovery(ui, monkeypatch):
    info = dict(project="Стенд", baud=115200, crc=True, upload=True, pages=[],
                variables=[dict(name="Сигнал", vp=0x5000, type="uint16")])
    host, device = socket.socketpair()
    with host, device:
        host.settimeout(2)
        controller = Controller(device, info)
        monkeypatch.setattr(Controller, "pair", lambda code: controller)
        ui.mode.current(1)
        ui.choose_mode()
        ui.toggle.invoke()
        assert ui.width.get() == "16 бит"
        assert "CRC16 вкл." in ui.title["text"]
        ui.value.set("65535")
        ui.write.invoke()
        write = frame(0x82, words(0x5000, 65535), True)
        assert host.recv(len(write)) == write
        ack = frame(0x82, b"OK", True)
        host.sendall(ack[:3])
        ui.tick()
        assert controller.board.state()["ack"] == 0
        switch(ui, "en")
        host.sendall(ack[3:])
        ui.tick()
        assert controller.board.state()["ack"] == 1
        ui.read.invoke()
        read = frame(0x83, words(0x5000) + b"\x01", True)
        assert host.recv(len(read)) == read
        reply = frame(0x83, words(0x5000) + b"\x01" + words(65535), True)
        invalid = bytearray(reply)
        invalid[-1] ^= 1
        host.sendall(invalid)
        ui.tick()
        assert controller.errors == 1 and ui.last["text"] == "—"
        switch(ui, "ru")
        host.sendall(reply)
        ui.tick()
        assert ui.last["text"] == "Сигнал  0x5000 = 65535"
        host.sendall(frame(0x83, words(0x5000) + b"\x01" + words(1), True))
        ui.tick()
        assert ui.last["text"] == "Сигнал  0x5000 = 1"
        assert ui.stats["text"] == "ACK 1    RX 2    ERR 1"
        assert "UP " in ui.log.get("1.0", "end")
        ui.toggle.invoke()
        assert ui.stats["text"] == "ACK 0    RX 0    ERR 0"
        assert ui.status["text"] == ui.labels["offline"]


def test_device_serial_terminal(ui, monkeypatch):
    with serial.serial_for_url("loop://", timeout=0) as port:
        info = dict(project="COM", baud=9600, crc=True, upload=True, variables=[], pages=[])
        monkeypatch.setattr(Controller, "physical", lambda *args: Controller(port, info))
        ui.toggle.invoke()
        assert "CRC16 вкл." in ui.title["text"] and ui.width.get() == "16 бит"
        ui.command.set("Привет, мир 🙂")
        for encoding in ("HEX", "ASCII", "GB2312"):
            ui.encoding.set(encoding)
            ui.reset_decoder()
            ui.transmit_button.invoke()
            assert ui.message["text"] == ui.labels["rawInvalid"]
            assert port.in_waiting == 0
        ui.command.set("Привет, мир")
        ui.transmit_button.invoke()
        assert port.read(64) == "Привет, мир".encode("gb2312")
        ui.encoding.set("UTF-8")
        ui.reset_decoder()
        ui.suffix.set("CRLF")
        ui.raw_rx.set(False)
        ui.poll.set(True)
        ui.transmit_button.invoke()
        assert ui.raw_rx.get() and not ui.poll.get()
        assert ui.command["values"] == ("Привет, мир",)
        ui.tick()
        assert r"Привет, мир\r\n" in ui.log.get("1.0", "end")
        first, second = "Я".encode()
        port.write(bytes([first]))
        ui.tick()
        switch(ui, "en")
        switch(ui, "ru")
        port.write(bytes([second]))
        ui.tick()
        assert "'Я'" in ui.log.get("1.0", "end")
        assert ui.suffix.get() == "CRLF"
        ui.clear()
        assert not ui.log.get("1.0", "end").strip()
        ui.toggle.invoke()
        assert not port.is_open


def test_second_interpreter(ui):
    root = tk.Tk()
    root.withdraw()
    second = console.Console(root)
    try:
        second.value.set("25")
        assert ui.value.get() != second.value.get()
        assert second.value._tk is root.tk
    finally:
        second.close()
