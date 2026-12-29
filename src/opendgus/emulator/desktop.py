"""One Run session owns one short-lived loopback UART and optionally its controller process."""
import asyncio
import json
import os
from pathlib import Path
import secrets
import sys

from .link import Link


def launch_command():
    """Launch only a local installation or a path selected by the native file picker."""
    name = "OpenDGUS_Device.exe" if sys.platform == "win32" else "OpenDGUS_Device"
    config = os.getenv("OPENDGUS_DEVICE_CONFIG")
    if config and Path(config).is_file():
        selected = Path(Path(config).read_text(encoding="utf-8").strip())
        if selected.is_absolute() and selected.name == name and selected.is_file():
            return [str(selected)]
    root = os.getenv("OPENDGUS_APP_DIR")
    if root:
        here = Path(root)
        for path in (here / "OpenDGUS_Device" / name, here.parent / "OpenDGUS_Device" / name, here / name):
            if path.is_file():
                return [str(path)]
    if not getattr(sys, "frozen", False) and (Path(__file__).parents[2] / "opendgus_device").is_dir():
        return [sys.executable, "-m", "opendgus_device"]
    raise FileNotFoundError("OpenDGUS_Device")


async def run_uart(socket, reader, writer):
    # Create the queues only after the simulator has authenticated. Only raw USART bytes
    # travel over this connection after the initial project description.
    link = await asyncio.to_thread(Link)
    info = link.description()
    writer.write(json.dumps(info).encode() + b"\n")
    await writer.drain()
    await socket.send_json(info)
    while True:
        try:
            data = await asyncio.wait_for(reader.read(1024), 0.005 if link.pending else 0.03)
            if not data:
                break
            link.to_screen.write(data)
        except asyncio.TimeoutError:
            pass
        event = await asyncio.to_thread(link.step)
        if event:
            await socket.send_json(event)
        reply = link.to_mcu.read()
        if reply:
            writer.write(reply)
            await writer.drain()


async def serve_desktop(socket, mode, lang="en"):
    loop = asyncio.get_running_loop()
    peer = loop.create_future()
    key = secrets.token_hex(8).encode()
    child = None
    tasks = []

    async def accept(reader, writer):
        try:
            hello = await asyncio.wait_for(reader.readexactly(len(key)), 3)
            if not peer.done() and secrets.compare_digest(hello, key):
                peer.set_result((reader, writer))
                return
        except (OSError, asyncio.IncompleteReadError, asyncio.TimeoutError):
            pass
        writer.close()

    listener = await asyncio.start_server(accept, "127.0.0.1", 0)
    code = f"{listener.sockets[0].getsockname()[1]}-{key.decode()}"
    try:
        if mode == "desktop":
            child = await asyncio.create_subprocess_exec(
                *launch_command(), env={**os.environ, "OPENDGUS_DEVICE_PAIR": code,
                                       "OPENDGUS_DEVICE_LANG": lang, "PYINSTALLER_RESET_ENVIRONMENT": "1"},
                **({"creationflags": 0x08000000} if sys.platform == "win32" else {}))
            tasks.append(asyncio.create_task(child.wait()))
        else:
            await socket.send_json({"type": "pair", "code": code})
        # Keep one receive alive across the handshake and the session, including idle periods.
        tasks.append(asyncio.create_task(socket.receive()))
        done, _ = await asyncio.wait([peer, *tasks], timeout=60, return_when=asyncio.FIRST_COMPLETED)
        if not done:
            raise TimeoutError("STM32 pairing timed out")
        if peer not in done:
            if child and child.returncode:
                raise RuntimeError(f"STM32 exited with code {child.returncode}")
            return
        listener.close()
        uart = asyncio.create_task(run_uart(socket, *peer.result()))
        tasks.append(uart)
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        listener.close()
        if not peer.done():
            peer.cancel()
        else:
            peer.result()[1].close()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if child and child.returncode is None:
            try:
                await asyncio.wait_for(child.wait(), 0.5)
            except asyncio.TimeoutError:
                child.terminate()
                await child.wait()
