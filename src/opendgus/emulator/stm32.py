"""Event-driven STM32F103C8 subset for the bundled DGUS controller firmware."""
from collections import deque
from pathlib import Path
from struct import pack_into, unpack_from

from .thumb import Thumb

USART1 = 0x40013800
GPIOC_ODR = 0x4001100c


class STM32:
    def __init__(self, baud: int, crc: bool):
        code = (Path(__file__).parents[1] / "data/stm32/controller.bin").read_bytes()
        self.cpu = Thumb(code, self._read, self._write)
        pack_into("<II", self.cpu.ram, 0, round(72000000 / baud), crc)
        self.rx: deque[int] = deque()
        self.tx = bytearray()
        self.registers = {USART1 + 8: 0, USART1 + 12: 0, GPIOC_ODR: 0}
        self.service()

    def _read(self, addr):
        if addr == USART1:
            return 0xc0 | (0x20 if self.rx else 0)  # TXE, TC, RXNE
        if addr == USART1 + 4:
            return self.rx.popleft() if self.rx else 0
        return self.registers[addr]

    def _write(self, addr, value):
        if addr == USART1 + 4:
            self.tx.append(value & 0xff)
        elif addr in self.registers:
            self.registers[addr] = value
        else:
            raise ValueError(f"Unknown STM32 register 0x{addr:08X}")

    def service(self, cmd=0, vp=0, value=0, count=1, rx=b"") -> bytes:
        self.rx.extend(rx)
        self.tx.clear()
        pack_into("<4I", self.cpu.ram, 8, cmd, vp, value & 0xffffffff, count)
        self.cpu.run()
        return bytes(self.tx)

    def state(self):
        received, ack, vp, value = unpack_from("<4I", self.cpu.ram, 24)
        led = not bool(self.registers[GPIOC_ODR] & (1 << 13))
        return dict(received=received, ack=ack, vp=vp, value=value, led=led)
