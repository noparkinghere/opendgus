# PyInstaller spec for the OpenDGUS Python sidecar.
#
# Builds ONE folder (dist/opendgus-backend/) holding three console programs that share a single
# _internal/ bundle:
#   opendgus-server  - editor backend spawned by the desktop app (opendgus.server:main)
#   opendgus-mcp     - MCP server for Claude Desktop / Codex / Antigravity (opendgus.mcp_server:main)
#   opendgus-load    - flash a build onto a display over serial (opendgus.device.dwinload:main)
#
# Build (from the repo root):
#   .venv/Scripts/python.exe -m PyInstaller packaging/opendgus-backend.spec --noconfirm \
#       --distpath packaging/dist --workpath packaging/build
# or `npm run dist:backend` in app/.
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
SRC = os.path.join(ROOT, "src")
ENTRIES = os.path.join(SPECPATH, "entries")

# Templates and server transports are resolved at runtime. PyInstaller follows the regular imports.
editor_hiddenimports = collect_submodules("opendgus.templates")
for package in ("uvicorn", "websockets", "anyio"):
    editor_hiddenimports += collect_submodules(package)

editor_data = [
    (os.path.join(SRC, "opendgus", "data"), os.path.join("opendgus", "data")),
]
editor_data += collect_data_files("anthropic")
editor_data += collect_data_files("openai")

excludes = ["tkinter", "_tkinter", "matplotlib", "numpy", "IPython", "pytest", "PyInstaller"]


def analysis(script, hiddenimports=(), datas=(), extra_excludes=(), binaries=()):
    return Analysis(
        [os.path.join(ENTRIES, script)],
        pathex=[SRC],
        binaries=list(binaries),
        datas=list(datas),
        hiddenimports=list(hiddenimports),
        hookspath=[],
        runtime_hooks=[],
        excludes=[*excludes, *extra_excludes],
        noarchive=False,
    )


def exe(a, name):
    pyz = PYZ(a.pure)
    return EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name=name,
        debug=False,
        strip=False,
        upx=False,
        console=True,
        contents_directory="_internal",
    )


# The standalone UART loader only needs its own imports and the bundled Python runtime.
a_server = analysis("opendgus_server.py", editor_hiddenimports, editor_data, ["mcp"])
# Windows CPython may keep the DLL for dual-ABI extensions outside its normal DLL search path.
abi3t_dll = os.path.join(sys.base_prefix, "abi3t-compat", "python3t.dll")
compat_binaries = [(abi3t_dll, ".")] if sys.platform == "win32" and os.path.isfile(abi3t_dll) else []
a_mcp = analysis("opendgus_mcp.py", editor_hiddenimports, editor_data + collect_data_files("mcp"),
                 ["anthropic", "openai"], binaries=compat_binaries)
a_load = analysis("opendgus_load.py")

exe_server = exe(a_server, "opendgus-server")
exe_mcp = exe(a_mcp, "opendgus-mcp")
exe_load = exe(a_load, "opendgus-load")

coll = COLLECT(
    exe_server,
    a_server.binaries,
    a_server.datas,
    exe_mcp,
    a_mcp.binaries,
    a_mcp.datas,
    exe_load,
    a_load.binaries,
    a_load.datas,
    strip=False,
    upx=False,
    name="opendgus-backend",
)
