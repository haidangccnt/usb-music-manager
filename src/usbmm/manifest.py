"""Danh mục các file phần mềm đã xuất vào thư mục đích (để lần sau chỉ cập nhật phần thay đổi)."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

MANIFEST = ".usbmm_manifest.json"
PENDING = ".usbmm_pending.json"


def track_key(t) -> str:
    """Nhận diện một bài nguồn: tên nguồn + đường dẫn trong nguồn + dung lượng (không phụ thuộc ký tự ổ đĩa)."""
    return f"{Path(t.spath).name.lower()}|{t.inner.lower()}|{t.size}"


def _atomic_write(path: Path, data: dict):
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def write_manifest(folder: Path, entries):
    """entries: [(tên file, track)] theo thứ tự phát."""
    files = []
    for name, t in entries:
        try:
            size = (folder / name).stat().st_size
        except OSError:
            size = t.size
        files.append({"name": name, "key": track_key(t), "size": size})
    _atomic_write(folder / MANIFEST, {"version": 1, "written": time.time(), "files": files})


def read_manifest(folder: Path):
    try:
        data = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
        if data.get("version") == 1 and isinstance(data.get("files"), list):
            return data["files"]
    except (OSError, ValueError):
        pass
    return None


def write_pending(folder: Path, data: dict):
    _atomic_write(folder / PENDING, data)


def read_pending(folder: Path):
    try:
        return json.loads((folder / PENDING).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
