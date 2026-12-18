"""Thumb-1 subset emitted for the bundled STM32 service.

Instruction-level, event driven. Only the flags and addressing modes used by
the firmware are implemented. Reject unsupported instructions explicitly.
"""
from struct import unpack_from

FLASH = 0x08000000
RAM = 0x20000000
MASK = 0xffffffff


class Thumb:
    def __init__(self, code: bytes, read_io, write_io):
        self.code = code
        self.ram = bytearray(20 * 1024)
        self.read_io = read_io
        self.write_io = write_io

    def load(self, addr, size):
        if RAM <= addr <= RAM + len(self.ram) - size:
            i = addr - RAM
            return int.from_bytes(self.ram[i:i + size], "little")
        return self.read_io(addr)

    def store(self, addr, size, value):
        if RAM <= addr <= RAM + len(self.ram) - size:
            i = addr - RAM
            self.ram[i:i + size] = value.to_bytes(4, "little")[:size]
        else:
            self.write_io(addr, value)

    def run(self):
        # Fresh service call, persistent SRAM and peripherals. LR marks return to the host.
        r = [0] * 16
        r[13], r[14] = RAM + len(self.ram), MASK
        pc = 0
        z = n = c = False
        for _ in range(500000):
            if not 0 <= pc <= len(self.code) - 2:
                raise RuntimeError("STM32 instruction outside firmware")
            op = unpack_from("<H", self.code, pc)[0]
            pc += 2
            d, s, imm = op & 7, (op >> 3) & 7, (op >> 6) & 31
            byte = op & 255
            result = None
            if op < 0x1000:  # LSLS / LSRS
                if op & 0x800:
                    shift = imm or 32
                    c = bool(r[s] & (1 << (shift - 1)))
                    result = r[s] >> shift
                else:
                    if imm:
                        c = bool(r[s] & (1 << (32 - imm)))
                    result = r[s] << imm
            elif 0x1800 <= op < 0x2000:  # ADDS / SUBS, register or imm3
                b = imm & 7 if op & 0x400 else r[imm & 7]
                result = r[s] + (MASK - b + 1 if op & 0x200 else b)
                c = result > MASK
            elif 0x2000 <= op < 0x4000:  # MOVS, CMP, ADDS, SUBS imm8
                d = (op >> 8) & 7
                if op < 0x2800:
                    result = byte
                elif op < 0x3000:
                    c, z, n = r[d] >= byte, r[d] == byte, bool((r[d] - byte) & (1 << 31))
                else:
                    result = r[d] + (MASK - byte + 1 if op & 0x800 else byte)
                    c = result > MASK
            elif op & 0xffc0 == 0x4000:
                result = r[d] & r[s]
            elif op & 0xffc0 == 0x4040:
                result = r[d] ^ r[s]
            elif op & 0xffc0 == 0x4140:  # ADCS
                result = r[d] + r[s] + c
                c = result > MASK
            elif op & 0xffc0 == 0x4240:  # RSBS
                result, c = -r[s], r[s] == 0
            elif op & 0xffc0 == 0x4280:  # CMP
                c, z, n = r[d] >= r[s], r[d] == r[s], bool((r[d] - r[s]) & (1 << 31))
            elif op & 0xffc0 == 0x4600:
                r[d] = r[s]
            elif op & 0xf800 == 0x4800:  # LDR literal, PC is current address + 4
                r[(op >> 8) & 7] = unpack_from("<I", self.code, ((pc + 2) & ~3) + byte * 4)[0]
            elif 0x5000 <= op < 0xa000:  # LDR/STR by register, imm5 or SP-relative
                if op < 0x6000:
                    kind = (op >> 9) & 7
                    size = (4, 2, 1, 0, 4, 2, 1, 0)[kind]
                    if not size:
                        raise RuntimeError("Unsupported signed load")
                    addr = r[s] + r[imm & 7]
                elif op < 0x9000:
                    size = (4, 1, 2)[(op >> 12) - 6]
                    addr = r[s] + size * imm
                else:
                    size, d, addr = 4, (op >> 8) & 7, r[13] + byte * 4
                if op & 0x800:
                    r[d] = self.load(addr, size)
                else:
                    self.store(addr, size, r[d])
            elif op & 0xf800 == 0xa800:
                r[(op >> 8) & 7] = r[13] + byte * 4
            elif op & 0xff00 == 0xb000:
                r[13] += (-4 if byte & 128 else 4) * (byte & 127)
            elif op & 0xffc0 == 0xb2c0:  # UXTB
                r[d] = r[s] & 255
            elif op & 0xffc0 == 0xba40:  # REV16
                r[d] = ((r[s] & 0xff00ff) << 8) | ((r[s] >> 8) & 0xff00ff)
            elif op & 0xfe00 == 0xb400:  # PUSH
                for i in range(8, -1, -1):
                    if op & (1 << i):
                        r[13] -= 4
                        self.store(r[13], 4, r[14 if i == 8 else i])
            elif op & 0xfe00 == 0xbc00:  # POP
                for i in range(9):
                    if op & (1 << i):
                        value = self.load(r[13], 4)
                        r[13] += 4
                        if i == 8:
                            if value == MASK:
                                return
                            pc = (value & ~1) - FLASH
                        else:
                            r[i] = value
            elif 0xd000 <= op < 0xd600:
                if (z, not z, c, not c, n, not n)[(op >> 8) & 7]:
                    pc += 2 + ((byte ^ 128) - 128) * 2
            elif op & 0xf800 == 0xe000:
                pc += 2 + (((op & 2047) ^ 1024) - 1024) * 2
            else:
                raise RuntimeError(f"Unsupported Thumb opcode 0x{op:04X} at +0x{pc - 2:X}")
            if result is not None:
                r[d] = result & MASK
                z, n = r[d] == 0, bool(r[d] & (1 << 31))
        raise RuntimeError("STM32 firmware instruction limit reached")
