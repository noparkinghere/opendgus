import json
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen

from fastapi.testclient import TestClient

from opendgus.formats.cfg import CfgOptions, SUPPORTED_BAUDS, build_cfg
from opendgus.server import create_app
from opendgus.tools import SESSION

TOK = "test-token"


def client():
    return TestClient(create_app(TOK), headers={"X-OpenDGUS-Token": TOK})


def test_auth_required():
    c = TestClient(create_app(TOK))
    assert c.get("/api/health").status_code == 200
    assert c.get("/api/tools").status_code == 401


def test_ready_reports_the_listening_port():
    with ThreadPoolExecutor() as executor, subprocess.Popen(
        [sys.executable, "-m", "opendgus.server"], stdout=subprocess.PIPE, text=True,
    ) as server:
        try:
            ready = json.loads(executor.submit(server.stdout.readline).result(timeout=15))
            assert ready["event"] == "ready"
            with urlopen(f"http://127.0.0.1:{ready['port']}/api/health", timeout=5) as response:
                assert json.load(response)["ok"]
        finally:
            server.terminate()


def test_busy_port_does_not_report_ready():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        result = subprocess.run(
            [sys.executable, "-m", "opendgus.server", "--port", str(listener.getsockname()[1])],
            capture_output=True, text=True, timeout=10,
        )
    assert result.returncode != 0
    assert '"event": "ready"' not in result.stdout


def test_tools_and_editing_flow(tmp_path):
    SESSION.folder = None
    c = client()
    tools = {t["name"]: t for t in c.get("/api/tools").json()}
    assert "add_control" in tools and tools["add_control"]["input_schema"]["required"] == ["page", "type", "x",
                                                                                          "y", "w", "h"]
    r = c.post("/api/tools/create_project", json={"folder": str(tmp_path / "p"), "template": "home_control",
                                                  "width": 800, "height": 480})
    assert r.status_code == 200, r.text
    proj = c.get("/api/project").json()["project"]
    assert proj["display"]["width"] == 800 and len(proj["pages"]) == 2

    # editor saves a modified project
    proj["pages"][0]["name"] = "Renamed"
    assert c.put("/api/project", json=proj).json()["ok"]
    assert c.get("/api/project").json()["project"]["pages"][0]["name"] == "Renamed"
    bad = dict(proj, display={**proj["display"], "width": -5})
    assert c.put("/api/project", json=bad).status_code == 400

    assert c.get("/api/preview/99.png").status_code == 404
    png = c.get("/api/preview/0.png?scale=0.5")
    assert png.status_code == 200 and png.headers["content-type"] == "image/png" and png.content[:4] == b"\x89PNG"

    err = c.post("/api/tools/add_control", json={"page": 0, "type": "nope", "x": 0, "y": 0, "w": 1, "h": 1})
    assert err.status_code == 400 and "unknown widget" in err.json()["error"]

    img = c.post("/api/tools/render_page", json={"page": 1, "scale": 0.25}).json()["result"]
    assert img["mime"] == "image/png" and len(img["image"]) > 100

    cat = c.get("/api/catalog").json()
    assert cat["spec_count"] == 47 and any(w["type"] == "toggle" for w in cat["widgets"])
    assert cat["display_bauds"] == list(SUPPORTED_BAUDS)
    assert 4800 in cat["display_bauds"] and 921600 not in cat["display_bauds"]
    for baud in cat["display_bauds"]:
        build_cfg(CfgOptions(baud=baud))


def test_websocket_notifies_changes(tmp_path):
    SESSION.folder = None
    c = client()
    c.post("/api/tools/create_project", json={"folder": str(tmp_path / "w")})
    with c.websocket_connect(f"/ws?token={TOK}") as ws:
        assert ws.receive_json()["type"] == "project_changed"           # initial state
        c.post("/api/tools/add_page", json={"name": "Two"})
        assert ws.receive_json()["type"] == "project_changed"


def test_icon_and_template_thumbnails():
    c = client()
    r = c.get("/api/icon/bulb.png?size=48")
    assert r.status_code == 200 and r.content[:4] == b"\x89PNG"
    assert c.get("/api/icon/definitely-not-an-icon.png").status_code == 404
    r = c.get("/api/template/home_control.png?width=800&height=480&scale=0.25")
    assert r.status_code == 200 and r.content[:4] == b"\x89PNG"
