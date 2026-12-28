"""Đường dẫn portable: dữ liệu nằm cạnh file exe (thư mục Data)."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_dir() -> Path:
    """Thư mục chứa USBMusicManager.exe (hoặc thư mục dự án khi chạy từ mã nguồn)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def resource_dir() -> Path:
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", app_dir()))
    return app_dir()


def find_7z() -> Path | None:
    for base in (resource_dir(), app_dir()):
        p = base / "tools" / "7zip" / "7z.exe"
        if p.is_file():
            return p
    for p in (Path(r"C:\Program Files\7-Zip\7z.exe"), Path(r"C:\Program Files (x86)\7-Zip\7z.exe")):
        if p.is_file():
            return p
    return None


def _writable(d: Path) -> bool:
    try:
        d.mkdir(parents=True, exist_ok=True)
        t = d / ".write_test"
        t.write_text("x")
        t.unlink()
        return True
    except OSError:
        return False


_DATA: Path | None = None


def data_dir() -> Path:
    """Thư mục Data portable. Có thể ép bằng biến môi trường USBMM_DATA (dùng khi kiểm thử)."""
    global _DATA
    if _DATA is not None:
        return _DATA
    env = os.environ.get("USBMM_DATA")
    if env:
        d = Path(env)
        d.mkdir(parents=True, exist_ok=True)
        _DATA = d
        return d
    d = app_dir() / "Data"
    if not _writable(d):
        d = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "USBMusicManager" / "Data"
        d.mkdir(parents=True, exist_ok=True)
    _DATA = d
    return d


def tmp_dir() -> Path:
    d = data_dir() / "tmp"
    d.mkdir(parents=True, exist_ok=True)
    return d
