"""Own a single Run-mode UART connection for the lifetime of its controller window."""
import asyncio
from contextlib import ExitStack

from fastapi import WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from ..tools import core as T
from .uart import DisplayUART, VirtualWire


class Link:
    def __init__(self):
        with T.EMU_LOCK:
            self.uart = DisplayUART(T._emu())
            self.project = T._EMU["project"]
        self.baud = self.project.display.baud
        self.ports = ExitStack()
        self.board = None
        self.screen_port = self.mcu_port = None
        self.to_screen = VirtualWire(self.baud)
        self.to_mcu = VirtualWire(self.baud)

    def connect(self, mode: str, screen="", mcu=""):
        if mode not in ("virtual", "pair", "external"):
            raise ValueError("Unknown UART mode")
        if mode != "virtual":
            import serial
            available = {p["port"] for p in T.list_serial_ports()}
            if screen not in available or (mode == "pair" and (mcu not in available or mcu == screen)):
                raise ValueError("Select distinct available serial ports")

            def open_port(name):
                port = serial.Serial(name, self.baud, timeout=0, write_timeout=0.5)
                return self.ports.enter_context(port)

            self.screen_port = open_port(screen)
            if mode == "pair":
                self.mcu_port = open_port(mcu)
        if mode != "external":
            from .stm32 import STM32
            self.board = STM32(self.baud, self.uart.crc)
        return self.description()

    @property
    def pending(self):
        return bool(self.screen_port or self.to_screen.pending or self.to_mcu.pending)

    def description(self):
        return dict(type="ready", baud=self.baud, crc=self.uart.crc, upload=self.uart.dev.auto_upload,
                    variables=[dict(name=v.name, vp=self.uart.dev.variables[v.name], type=v.type)
                               for v in self.project.variables if v.type != "text"], project=self.project.name,
                    pages=[dict(id=p.id, name=p.name) for p in self.project.pages])

    def _command(self, cmd: int, vp: int, value: int = 0, count: int = 1):
        if not self.board or cmd not in (0x82, 0x83) or count not in (1, 2):
            raise ValueError("Invalid STM32 command")
        if not 0 <= vp <= 65536 - count or not -(1 << (16 * count - 1)) <= value < (1 << (16 * count)):
            raise ValueError("VP or value out of range")
        return self.board.service(cmd, vp, value, count)

    def step(self, command=None):
        frames = []
        dirty = False
        errors = self.uart.errors
        if command is not None:
            tx = self._command(**command)
            (self.mcu_port or self.to_screen).write(tx)
            frames.append(("TX", tx.hex(" ")))

        data = self.screen_port.read(1024) if self.screen_port else self.to_screen.read()
        replies = []
        with T.EMU_LOCK:
            if T._emu() is not self.uart.dev:
                raise T.ToolError("Display restarted")
            for raw, reply, changed in self.uart.feed(data):
                if not self.board:
                    frames.append(("TX", raw.hex(" ")))
                dirty |= changed
                replies.append(("RX", reply))
            replies.extend(("UP", raw) for raw in self.uart.uploads())
        for direction, raw in replies:
            (self.screen_port or self.to_mcu).write(raw)
            frames.append((direction, raw.hex(" ")))
        received = b""
        if self.board:
            received = self.mcu_port.read(1024) if self.mcu_port else self.to_mcu.read()
            if received:
                self.board.service(rx=received)
        if frames or received or errors != self.uart.errors:
            return dict(type="traffic", frames=frames, dirty=dirty, errors=self.uart.errors,
                        board=self.board.state() if self.board else None)


async def serve(socket: WebSocket):
    link = None
    try:
        config = await socket.receive_json()
        if config.get("mode") in ("desktop", "manual"):
            from .desktop import serve_desktop
            await serve_desktop(socket, **config)
            if socket.client_state == WebSocketState.CONNECTED:
                await socket.close()
            return
        link = await asyncio.to_thread(Link)
        await socket.send_json(await asyncio.to_thread(link.connect, **config))
        while True:
            # Keep the event loop responsive even when a physical port stalls.
            try:
                command = await asyncio.wait_for(socket.receive_json(), 0.01 if link.pending else 0.05)
            except asyncio.TimeoutError:
                command = None
            event = await asyncio.to_thread(link.step, command)
            if event:
                await socket.send_json(event)
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        if socket.client_state == WebSocketState.CONNECTED:
            await socket.send_json(dict(type="error", message=str(exc)))
            await socket.close(code=1011)
    finally:
        if link:
            link.ports.close()
