"""Controller-side transports. Neither the project nor a display engine is required."""
from collections import deque
import json
import re
import select
import socket
import time

import serial
from serial.tools.list_ports import comports

from opendgus.formats.cfg import SUPPORTED_BAUDS
from opendgus.emulator.stm32 import STM32


def ports():
    return {item.device: item.description for item in comports()}


def parse_command(address, width, value=None, kind=""):
    """VP addresses are hexadecimal. Respect the type when the display supplies a map."""
    if not re.fullmatch(r"(?:0[xX])?[0-9a-fA-F]{1,4}", address.strip()):
        raise ValueError("VP")
    vp = int(address, 16)
    if kind:
        width = 32 if kind.endswith("32") else 16
    if width not in (16, 32) or vp + width // 16 > 65536:
        raise ValueError("VP")
    if value is None:
        return 0x83, vp, 0, width // 16
    raw = value.strip()
    if not re.fullmatch(r"-?[0-9]+|0[xX][0-9a-fA-F]+", raw):
        raise ValueError("value")
    hex_value = raw.lower().startswith("0x")
    n = int(raw, 16 if hex_value else 10)
    low = 0 if kind.startswith("uint") else -(1 << (width - 1))
    high = 1 << (width - 1 if kind.startswith("int") and not hex_value else width)
    if not low <= n < high:
        raise ValueError("value")
    return 0x82, vp, n, width // 16


def encode_raw(text, encoding="HEX", ending=""):
    """Convert exactly what the terminal will put on the wire."""
    if not text or encoding not in ("HEX", "UTF-8", "GB2312", "ASCII") or ending not in ("", "\r", "\n", "\r\n"):
        raise ValueError("Invalid terminal input")
    if encoding == "HEX":
        data = bytes.fromhex(text)
    else:
        data = text.encode(encoding)
    if not data:
        raise ValueError("Empty command")
    return data + ending.encode("ascii")


class Controller:
    def __init__(self, port, info):
        self.port = port
        self.info = info
        self.board = STM32(info["baud"], info["crc"])
        self.variables = {v["vp"]: v for v in info["variables"]}
        self.buffer = bytearray()
        self.reads = deque(maxlen=128)
        self.errors = 0
        self.last_byte = 0.0

    @classmethod
    def physical(cls, device, baud, crc):
        if device not in ports() or baud not in SUPPORTED_BAUDS:
            raise ValueError("Invalid serial port or baud rate")
        port = serial.Serial(device, baud, timeout=0, write_timeout=0.5)
        try:
            return cls(port, dict(baud=baud, crc=crc, project=device, variables=[], pages=[], upload=True))
        except Exception:
            port.close()
            raise

    @classmethod
    def pair(cls, code):
        number, _, secret = code.strip().partition("-")
        if not re.fullmatch(r"[0-9]{1,5}", number) or not 0 < int(number) <= 65535 or not re.fullmatch(
                r"[0-9a-f]{16}", secret):
            raise ValueError("Invalid pairing code")
        port = socket.create_connection(("127.0.0.1", int(number)), timeout=3)
        try:
            port.sendall(secret.encode())
            # No buffered read-ahead: touch uploads can follow the metadata immediately.
            with port.makefile("rb", buffering=0) as stream:
                info = json.loads(stream.readline(1024 * 1024))
            if info.get("type") != "ready" or info["baud"] not in SUPPORTED_BAUDS:
                raise ValueError("Invalid display configuration")
            port.settimeout(0.5)
            return cls(port, info)
        except Exception:
            port.close()
            raise

    def close(self):
        self.port.close()

    def send(self, address, width, value=None):
        var = self.variables.get(int(address, 16), {})
        cmd, vp, n, count = parse_command(address, width, value, var.get("type", ""))
        raw = self.board.service(cmd, vp, n, count)
        self.send_raw(raw)
        if cmd == 0x83:
            self.reads.append((vp, count, time.monotonic()))
        return raw

    def send_raw(self, raw):
        if isinstance(self.port, socket.socket):
            self.port.sendall(raw)
        elif self.port.write(raw) != len(raw):
            raise OSError("Incomplete serial write")

    def receive(self, raw_mode=False):
        if isinstance(self.port, socket.socket):
            if not select.select([self.port], [], [], 0)[0]:
                return []
            data = self.port.recv(1024)
            if not data:
                raise EOFError
        else:
            data = self.port.read(1024)
        if raw_mode:
            # Raw mode includes noise, partial replies and non-DGUS traffic.
            payload = bytes(self.buffer) + data
            self.buffer.clear()
            self.reads.clear()
            return [("RX", payload)] if payload else []
        if not data:
            return []
        now = time.monotonic()
        if self.buffer and now - self.last_byte > 1:
            self.errors += 1
            self.buffer.clear()
        self.last_byte = now
        self.buffer.extend(data)
        frames = []
        while self.buffer:
            buf = self.buffer
            i = buf.find(b"\x5a\xa5")
            if i < 0:
                buf[:] = b"\x5a" if buf.endswith(b"\x5a") else b""
                break
            del buf[:i]
            if len(buf) < 3 or len(buf) < 3 + buf[2]:
                break
            raw = bytes(buf[:3 + buf[2]])
            del buf[:len(raw)]
            old = self.board.state()
            self.board.service(rx=raw)
            state = self.board.state()
            direction = "RX"
            if state["received"] != old["received"]:
                # 0x83 has no transaction ID. Match outstanding reads by VP and word count.
                direction = "UP"
                for item in self.reads:
                    if item[:2] == (state["vp"], raw[6]) and now - item[2] < 2:
                        self.reads.remove(item)
                        direction = "RX"
                        break
            elif state["ack"] == old["ack"]:
                self.errors += 1
                direction = "ERR"
            frames.append((direction, raw))
        return frames
