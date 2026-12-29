import json
import os
from unittest.mock import Mock

import pytest

from opendgus.compiler import compile_project
from opendgus.incremental import UploadPlan
from opendgus.templates import home_control
from opendgus.tools import core


def test_incremental_uart(tmp_path, monkeypatch):
    project = home_control.build(480, 272)
    monkeypatch.setattr(core.SESSION, "folder", tmp_path)
    monkeypatch.setattr(core.SESSION, "load", lambda: project)
    monkeypatch.setattr("time.sleep", lambda _: None)
    device = Mock()
    driver = Mock(BLOCK_SIZE=4096)
    connect = Mock(return_value=(driver, device))
    monkeypatch.setattr(core, "_dev", connect)

    def send(port="COM5", incremental=True):
        return core.device_upload(port, confirm=True, incremental=incremental)

    full = send()["uploaded"]
    assert len(full) >= 4 and all("CFG" not in line for line in full)
    record = tmp_path / "build" / "last_upload.json"
    assert json.loads(record.read_text())["port"] == "COM5"
    folder = record.parent / "DWIN_SET"
    times = {p.name: p.stat().st_mtime_ns for p in folder.iterdir()}
    assert send()["unchanged"]
    assert connect.call_count == device.reset.call_count == 1
    assert times == {p.name: p.stat().st_mtime_ns for p in folder.iterdir()}
    var = next(v for v in project.variables if v.type != "text")
    var.init = 1 if not var.init else 0
    result = send()["uploaded"]
    assert len(result) == 1 and result[0].startswith("22.bin")
    assert (folder / "32_pages.icl").stat().st_mtime_ns == times["32_pages.icl"]
    assert len(send("COM6")["uploaded"]) == len(full)
    before = record.read_bytes()
    device.upload_slot.side_effect = IOError("disconnected")
    with pytest.raises(IOError):
        send("COM6", incremental=False)
    assert record.read_bytes() == before
    device.upload_slot.side_effect = None
    assert len(send("COM6")["uploaded"]) == len(full)


def test_timestamp_and_hash(tmp_path):
    build = compile_project(home_control.build(480, 272), tmp_path)
    plan = UploadPlan(build, "COM1", True)
    plan.begin()
    plan.complete()
    stamp = json.loads(plan.path.read_text())
    newer = stamp["completed_ns"] + 1_000_000_000
    os.utime(build.out_dir / "14.bin", ns=(newer, newer))
    stamp["files"]["22.bin"]["sha256"] = "old"
    plan.path.write_text(json.dumps(stamp))
    assert [b[0] for b in UploadPlan(build, "COM1", True).blobs] == ["22.bin", "14.bin"]
    plan.path.write_text("{")
    assert len(UploadPlan(build, "COM1", True).blobs) == len(plan.blobs)
