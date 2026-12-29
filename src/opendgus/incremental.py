"""Persist a successful UART transfer separately from the SD-card payload."""
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile


def replace_bytes(path: Path, data: bytes):
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
    try:
        tmp.write_bytes(data)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


class UploadPlan:
    def __init__(self, build, port, incremental):
        self.path = build.out_dir.parent / "last_upload.json"
        self.pending = self.path.with_suffix(".pending")
        self.port = port
        self.files = {}
        self.blobs = []
        previous = {}
        cutoff = 0
        if incremental and not self.pending.exists():
            try:
                record = json.loads(self.path.read_text(encoding="utf8"))
                if (isinstance(record, dict) and record.get("port") == port
                        and isinstance(record.get("files"), dict)
                        and type(record.get("completed_ns")) is int):
                    previous = record["files"]
                    cutoff = record["completed_ns"]
            except (OSError, ValueError):
                pass
        order = sorted(((name, f) for name, f in build.files.items() if f["slot"] is not None),
                       key=lambda item: -item[1]["slot"])
        for name, info in order:
            path = build.out_dir / name
            self.files[name] = {"slot": info["slot"], "sha256": info["sha256"]}
            if previous.get(name) == self.files[name] and path.stat().st_mtime_ns <= cutoff:
                continue
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != info["sha256"]:
                raise RuntimeError(f"Build changed during upload preparation: {name}")
            self.blobs.append((name, info, data))

    def begin(self):
        # A failed write can leave the display different from BOTH builds.
        self.pending.touch()

    def complete(self):
        now = time.time_ns()
        record = {"completed_utc": datetime.fromtimestamp(now / 1e9, timezone.utc).isoformat(),
                  "completed_ns": now, "port": self.port, "files": self.files}
        replace_bytes(self.path, (json.dumps(record, indent=2) + "\n").encode())
        self.pending.unlink()
