"""Run the compiled controller firmware, display UART and desktop transport together."""
import socket
import sys
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from opendgus.data.controllers.python.opendgus import DGUS, frame, words
from opendgus.emulator import Device
from opendgus.emulator.controller_port import Controller, parse_command
from opendgus.emulator.link import Link
from opendgus.emulator.stm32 import STM32, USART1
from opendgus.emulator.uart import DisplayUART, VirtualWire
from opendgus.formats.cfg import SUPPORTED_BAUDS
from opendgus.model import Variable
from opendgus.server import create_app
from opendgus.templates import home_control
from opendgus.tools import core as T


@pytest.mark.parametrize("crc", [False, True])
def test_cortex_m3_firmware_round_trip(tmp_path, crc):
    dev = Device(tmp_path)
    if crc:
        dev.cfg_flags |= 0x80
    uart = DisplayUART(dev)
    board = STM32(115200, crc)
    assert board.registers[USART1 + 8] == 625 and board.registers[USART1 + 12] == 0x200c
    assert not board.state()["led"]
    write = board.service(0x82, 0x5000, 0x81234567, 2)
    read = board.service(0x83, 0x5000, count=2)
    assert write == frame(0x82, words(0x5000, 0x8123, 0x4567), crc)
    assert read == frame(0x83, words(0x5000) + b"\x02", crc)
    assert not list(uart.feed(b"noise\x5a"))
    events = list(uart.feed(write[1:] + read))
    assert [event[2] for event in events] == [True, False]
    ack, reply = [event[1] for event in events]
    assert ack == frame(0x82, b"OK", crc)
    assert reply == frame(0x83, words(0x5000) + b"\x02" + words(0x8123, 0x4567), crc)
    for byte in ack + reply:
        board.service(rx=bytes([byte]))
    assert board.state() == dict(ack=1, received=1, vp=0x5000, value=0x81234567, led=True)
    dev._upload(None, 0x5000, words=[0])
    board.service(rx=next(uart.uploads()))
    assert board.state()["received"] == 2 and not board.state()["led"]
    assert not list(uart.uploads())
    dev.auto_upload = False
    dev._upload(None, 0x5000)
    assert not list(uart.uploads())


def test_uart_rejects_corruption_overflow_and_partial_writes(tmp_path):
    dev = Device(tmp_path)
    dev.cfg_flags |= 0x80
    uart = DisplayUART(dev)
    corrupt = bytearray(frame(0x82, words(0x5000, 55), True))
    corrupt[-1] ^= 1
    bad = [corrupt, frame(0x82, words(0xffff, 1, 2), True), frame(0x82, words(0x5000) + b"X", True),
           frame(0x83, words(0x5000) + b"\x00", True), frame(0x83, words(0x5000) + b"\x7d", True)]
    assert not list(uart.feed(b"".join(bad)))
    assert uart.errors == len(bad)
    assert dev.word(0x5000) == dev.word(0xffff) == 0
    board = STM32(9600, True)
    board.service(rx=bytes.fromhex("5a a5 08 83 50 00 01 00 01 00 00"))
    assert not board.state()["received"]
    assert list(uart.feed(board.service(0x82, 0x84, 0x5a010003, 2)))
    assert dev.page == 3


def test_virtual_wire_paces_8n1(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr("opendgus.emulator.uart.monotonic", lambda: clock[0])
    wire = VirtualWire(10000)
    wire.write(b"abc")
    assert wire.read() == b""
    clock[0] = 0.0011
    assert wire.read() == b"a"
    wire.write(b"d")
    clock[0] = 0.005
    assert wire.read() == b"bcd"


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setattr(T.SESSION, "folder", tmp_path)
    monkeypatch.setattr(T, "_EMU", {})
    p = home_control.build(800, 480)
    p.variables.extend([Variable(name="counter", type="int32"), Variable(name="unsigned", type="uint16")])
    p.display.uart_crc = True
    p.save(tmp_path)
    T.emulator_start()
    return T._EMU["project"]


def test_controller_updates_lcd_and_live_standby(project):
    """Use the shipped controller driver, including its single-byte brightness writes."""
    dev = T._emu()
    uart = DisplayUART(dev)
    rx = bytearray()

    class Port:
        def write(self, data):
            for _, reply, _ in uart.feed(data):
                rx.extend(reply)

        def any(self):
            return len(rx)

        def read(self, n):
            data = rx[:n]
            del rx[:n]
            return data

    lcd = DGUS(Port(), crc=True)
    lcd.set_page(1)
    assert lcd.get_page() == 1
    before = dev.render().tobytes()
    vp = dev.variables["temperature"]
    lcd.write(vp, 235)
    assert lcd.read(vp) == [235]
    assert dev.render().tobytes() != before
    lcd.set_brightness(35)
    assert lcd.read(0x31) == [0x5A23]
    lcd.set_standby(True, level=20, seconds=1, normal=80)
    assert T.emulator_state()["standby"] == {"enabled": True, "level": 20, "timeout_s": 1, "normal": 80}
    initial_ms = dev.ms
    with TestClient(create_app("test"), headers={"X-OpenDGUS-Token": "test"}) as client:
        for idle_ms, expected in [(999, 80), (1000, 20), (0, 80)]:
            res = client.post("/api/emulator/idle", json={"idle_ms": idle_ms})
            assert res.json() == {"backlight": expected, "dimmed": expected == 20}
            assert lcd.read(0x31) == [0x5A00 | expected]
        assert client.post("/api/emulator/idle", json={"idle_ms": -1}).status_code == 422
    lcd.set_standby(False)
    assert not T.emulator_state()["standby"]["enabled"]
    assert lcd.read(0x31) == [0x5A64]
    assert dev.ms == initial_ms and uart.errors == 0
    assert T.SESSION.load().display == project.display


def test_independent_controller_manual_pair_and_release(project):
    with TestClient(create_app("test")) as client:
        with client.websocket_connect("/ws/stm32?token=test") as ws:
            ws.send_json({"mode": "manual"})
            code = ws.receive_json()["code"]
            port = int(code.split("-")[0])
            with socket.create_connection(("127.0.0.1", port), timeout=2) as invalid:
                invalid.sendall(b"x" * 16)
                assert invalid.recv(1) == b""
            console = Controller.pair(code)
            try:
                assert ws.receive_json() == console.info
                assert console.info["crc"] and console.info["baud"] == 115200
                assert console.send("5001", 16, "1") == frame(0x82, words(0x5001, 1), True)
                assert ws.receive_json()["dirty"]
                assert T._emu().var("dev1") == 1
                console.send("5001", 16)
                touch = next(c for c in project.pages[0].controls if c.var == "dev1")
                assert ws.receive_json()["frames"][-1][0] == "RX"
                T.emulator_tap(touch.x + 10, touch.y + 10)
                assert ws.receive_json()["frames"][-1][0] == "UP"
                events = []
                end = time.monotonic() + 3
                while len(events) < 3 and time.monotonic() < end:
                    events.extend(console.receive())
                    time.sleep(0.01)
                assert [d for d, _ in events] == ["RX", "RX", "UP"]
                assert console.board.state() == dict(received=2, ack=1, vp=0x5001, value=0, led=False)
            finally:
                console.close()
            assert ws.receive()["type"] == "websocket.close"
        with pytest.raises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=0.1)
        with client.websocket_connect("/ws/stm32?token=test") as ws:
            ws.send_json({"mode": "manual"})
            assert ws.receive_json()["code"] != code


def test_automatic_controller_process_stops_with_run(project, monkeypatch, tmp_path):
    """Exercise the real subprocess boundary without needing a desktop or a serial driver."""
    from opendgus.emulator import desktop

    ended = tmp_path / "closed"
    program = """
import os, pathlib, sys
from opendgus.emulator.controller_port import Controller
c = Controller.pair(os.environ["OPENDGUS_STM32_PAIR"])
c.send("5001", 16, "1")
while c.port.recv(1024):
    pass
c.close()
pathlib.Path(sys.argv[1]).touch()
"""
    monkeypatch.setattr(desktop, "launch_command", lambda: [sys.executable, "-c", program, str(ended)])
    with TestClient(create_app("test")) as client:
        with client.websocket_connect("/ws/stm32?token=test") as ws:
            ws.send_json({"mode": "desktop"})
            assert ws.receive_json()["type"] == "ready"
            assert ws.receive_json()["dirty"] and T._emu().var("dev1") == 1
            ws.close()
            end = time.monotonic() + 3
            while not ended.exists() and time.monotonic() < end:
                time.sleep(0.02)
        assert ended.exists()


def test_standalone_port_without_project(monkeypatch):
    import serial
    from opendgus.emulator import controller_port

    class Port:
        closed = False
        data = bytearray()

        def write(self, data):
            self.sent = data
            return len(data)

        def read(self, size):
            data, self.data = self.data, bytearray()
            return data

        def close(self):
            self.closed = True

    port = Port()
    monkeypatch.setattr(controller_port, "ports", lambda: {"COM7": "test"})
    monkeypatch.setattr(serial, "Serial", lambda *args, **kwargs: port)
    with pytest.raises(ValueError):
        Controller.physical("COM8", 9600, True)
    console = Controller.physical("COM7", 9600, True)
    try:
        console.send("0x84", 32, "0x5a010001")
        assert port.sent == frame(0x82, words(0x84, 0x5a01, 1), True)
        console.send("5001", 16)
        assert port.sent == frame(0x83, words(0x5001) + b"\x01", True)
        reply = frame(0x83, words(0x5001) + b"\x01\x00\x01", True)
        port.data.extend(reply[:4])
        assert console.receive() == []
        port.data.extend(reply[4:] + reply[:-1] + bytes([reply[-1] ^ 1]))
        assert [d for d, _ in console.receive()] == ["RX", "ERR"]
        assert console.board.state()["led"] and console.errors == 1
    finally:
        console.close()
    assert port.closed
    assert parse_command("5000", 16, "-123456789", "int32") == (0x82, 0x5000, -123456789, 2)
    assert parse_command("5000", 16, "65535", "bits")[-1] == 1
    for addr, width, value, kind in [("ffff", 32, "1", ""), ("5000", 16, "65536", ""),
                                     ("5000", 16, "-1", "uint16"), ("0x", 16, "0", "")]:
        with pytest.raises(ValueError):
            parse_command(addr, width, value, kind)


def test_burst_across_display_bauds(project, monkeypatch):
    """Drive both virtual wires with a fixed clock so slow links split replies across reads."""
    clock = [0.0]
    monkeypatch.setattr("opendgus.emulator.uart.monotonic", lambda: clock[0])
    vp = T._emu().variables["counter"]
    values = [0, 1, 0x12345678, 0xffffffff]
    for baud in SUPPORTED_BAUDS:
        project.display.baud = baud
        link = Link()
        assert link.connect("virtual")["baud"] == baud
        for value in values:
            link.step(dict(cmd=0x82, vp=vp, value=value, count=2))
            link.step(dict(cmd=0x83, vp=vp, count=2))
        replies = []
        for _ in range(100):
            clock[0] += 0.01
            event = link.step()
            if event:
                replies.extend(bytes.fromhex(raw) for direction, raw in event["frames"] if direction == "RX")
            if not link.to_screen.pending and not link.to_mcu.pending:
                break
        expected = []
        for value in values:
            expected.append(frame(0x82, b"OK", True))
            expected.append(frame(0x83, words(vp) + b"\x02" + value.to_bytes(4, "big"), True))
        assert replies == expected
        assert link.board.state() == dict(received=4, ack=4, vp=vp, value=values[-1], led=True)


def test_desktop_session_auth_touch_and_write(project):
    with TestClient(create_app("test")) as client:
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/ws/stm32?token=wrong"):
                pass
        with client.websocket_connect("/ws/stm32?token=test") as ws:
            ws.send_json({"mode": "virtual"})
            ready = ws.receive_json()
            assert ready["crc"] and ready["baud"] == 115200
            vps = {v["name"]: v["vp"] for v in ready["variables"]}
            with client.websocket_connect("/ws/stm32?token=test") as other:
                assert other.receive()["code"] == 4409
            touch = next(c for c in project.pages[0].controls if c.var == "dev1")
            T.emulator_tap(touch.x + 10, touch.y + 10)
            assert ws.receive_json()["frames"][0][0] == "UP"
            assert ws.receive_json()["board"]["led"]
            ws.send_json(dict(cmd=0x82, vp=vps["counter"], value=-123456, count=2))
            assert ws.receive_json()["frames"][0][0] == "TX"
            assert ws.receive_json()["dirty"]
            assert ws.receive_json()["board"]["ack"] == 1
            assert T.emulator_state()["variables"]["counter"] == -123456
            T.emulator_set_variable("unsigned", 65535)
            assert T.emulator_state()["variables"]["unsigned"] == 65535
        with client.websocket_connect("/ws/stm32?token=test") as ws:
            ws.send_json({"mode": "virtual"})
            assert ws.receive_json()["type"] == "ready"
            ws.send_json(dict(cmd=0x82, vp=65535, count=2))
            assert ws.receive_json()["type"] == "error"


def test_system_ports_and_external_board(project, monkeypatch):
    import serial

    class Port:
        def __init__(self, name, baud, **kw):
            assert baud == 115200 and kw["timeout"] == 0
            self.name = name
            self.closed = False
            ports[name] = self

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.closed = True

        def write(self, data):
            buffers["B" if self.name == "A" else "A"].extend(data)

        def read(self, size):
            buf = buffers[self.name]
            data = bytes(buf[:size])
            del buf[:size]
            return data

    ports = {}
    buffers = {"A": bytearray(), "B": bytearray()}
    monkeypatch.setattr(T, "list_serial_ports", lambda: [{"port": p} for p in buffers])
    monkeypatch.setattr(serial, "Serial", Port)
    link = Link()
    with pytest.raises(ValueError):
        link.connect("pair", "A", "A")
    with link.ports:
        link.connect("pair", "A", "B")
        event = link.step(dict(cmd=0x82, vp=0x5000, value=44))
        assert event["board"]["ack"] == 1 and event["dirty"]
        assert link.step(dict(cmd=0x83, vp=0x5000))["board"]["value"] == 44
    assert all(p.closed for p in ports.values())
    link = Link()
    with link.ports:
        link.connect("external", "A")
        assert link.board is None
        buffers["A"].extend(frame(0x82, words(0x5000, 22), True))
        assert link.step()["dirty"]
        assert buffers["B"] == frame(0x82, b"OK", True)
        T.emulator_start()
        with pytest.raises(T.ToolError):
            link.step()
    assert ports["A"].closed
