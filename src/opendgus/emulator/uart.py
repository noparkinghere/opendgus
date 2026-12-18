"""Display side of the DGUS UART2 byte stream, shared by virtual and physical links."""
from struct import pack, unpack
from time import monotonic

from ..formats.crc import dwin_crc_bytes
from .engine import Device

HEADER = b"\x5a\xa5"


class DisplayUART:
    def __init__(self, dev: Device):
        self.dev = dev
        self.crc = bool(dev.cfg_flags & 0x80)
        self.buffer = bytearray()
        self.last_byte = 0.0
        self.cursor = len(dev.uploads)
        self.errors = 0

    def frame(self, body: bytes) -> bytes:
        if self.crc:
            body += dwin_crc_bytes(body)
        return HEADER + bytes([len(body)]) + body

    def uploads(self):
        while self.cursor < len(self.dev.uploads):
            raw = self.dev.uploads[self.cursor]["frame"]
            self.cursor += 1
            if len(raw) + 2 * self.crc > 258:
                self.errors += 1
                continue
            yield self.frame(raw[3:])

    def feed(self, data: bytes):
        """Yield (request, response, display changed) for complete frames only."""
        if not data:
            return
        buf = self.buffer
        now = monotonic()
        if buf and now - self.last_byte > 1:
            buf.clear()
            self.errors += 1
        self.last_byte = now
        buf.extend(data)
        while buf:
            start = buf.find(HEADER)
            if start < 0:
                buf[:] = b"\x5a" if buf[-1] == 0x5a else b""
                return
            del buf[:start]
            if len(buf) < 3:
                return
            end = 3 + buf[2]
            if len(buf) < end:
                return
            request = bytes(buf[:end])
            del buf[:end]
            body = request[3:]
            if self.crc:
                if len(body) < 3 or body[-2:] != dwin_crc_bytes(body[:-2]):
                    self.errors += 1
                    continue
                body = body[:-2]
            response = self._respond(body)
            if response is None:
                self.errors += 1
                continue
            yield request, self.frame(response), body[0] == 0x82

    def _respond(self, body: bytes) -> bytes | None:
        if len(body) < 4:
            return None
        cmd, vp = unpack(">BH", body[:3])
        data = body[3:]
        if cmd == 0x83 and len(data) == 1:
            n = data[0]
            if 1 <= n <= 125 - self.crc and vp + n <= 0x10000:
                return body + pack(f">{n}H", *self.dev.read_vp(vp, n))
        if cmd == 0x82:
            if vp == 0x82 and len(data) == 1:  # one-byte brightness command
                data += bytes([self.dev.word(vp) & 0xff])
            n = len(data) // 2
            if len(data) % 2 == 0 and vp + n <= 0x10000:
                self.dev.write_vp(vp, unpack(f">{n}H", data))
                return b"\x82OK"
        return None


class VirtualWire:
    """One direction of a full duplex 8N1 link. Pace bytes at ten line bits per byte."""
    def __init__(self, baud: int):
        self.rate = baud / 10
        self.pending = bytearray()
        self.start = 0.0

    def write(self, data: bytes):
        if len(self.pending) + len(data) > 65536:
            raise BufferError("UART buffer full")
        if not self.pending:
            self.start = monotonic()
        self.pending.extend(data)

    def read(self) -> bytes:
        n = min(1024, len(self.pending), int((monotonic() - self.start) * self.rate))
        data = bytes(self.pending[:n])
        del self.pending[:n]
        self.start += n / self.rate
        return data
