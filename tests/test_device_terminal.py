"""Controller terminal tests without a real COM port."""
import socket

import pytest
import serial

from opendgus_device.controller_port import Controller, encode_raw


def controller(port):
    return Controller(port, dict(baud=115200, crc=False, variables=[]))


@pytest.mark.parametrize("bad", ["", " ", "0", "1 23", "5A GG", "0xFF"])
def test_invalid_bytes(bad):
    with pytest.raises(ValueError):
        encode_raw(bad)


def test_encoding():
    assert encode_raw("00ff 0a\n55") == b"\0\xff\nU"
    assert encode_raw(" 测试 ", "GB2312", "\r\n") == b" \xb2\xe2\xca\xd4 \r\n"
    assert encode_raw("中文", "UTF-8", "\n") == "中文\n".encode()
    with pytest.raises(ValueError):
        encode_raw("中", "ASCII")


def test_serial_loopback():
    with serial.serial_for_url("loop://", timeout=0) as port:
        link = controller(port)
        payload = bytes(range(256))
        link.send_raw(payload)
        assert link.receive(raw_mode=True) == [("RX", payload)]
        assert link.receive(raw_mode=True) == []


def test_virtual_wire_and_return_to_registers():
    a, b = socket.socketpair()
    with a, b:
        a.settimeout(1)
        b.settimeout(1)
        link = controller(a)
        link.send_raw(b"\x00AT\r\n")
        assert b.recv(5) == b"\x00AT\r\n"
        b.sendall(bytes.fromhex("5a a5 09"))
        assert link.receive() == []
        b.sendall(b"OK")
        assert link.receive(raw_mode=True) == [("RX", b"\x5a\xa5\x09OK")]
        link.send("52a0", 16)
        assert b.recv(7) == bytes.fromhex("5A A5 04 83 52 A0 01")
        reply = bytes.fromhex("5A A5 06 83 52 A0 01 00 55")
        b.sendall(reply)
        assert link.receive() == [("RX", reply)]
