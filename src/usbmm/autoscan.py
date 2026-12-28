"""Tự nhận file nén trên USB đang chứa phần mềm, và sửa đường dẫn nguồn khi USB đổi ký tự ổ."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from . import exporter
from .paths import app_dir
from .scanner import is_secondary_volume

_SKIP_NAMES = {"system volume information", "recycler", "found.000"}
_MULTI_FIRST = re.compile(r"\.(7z|zip|rar)\.0*1$", re.I)


def norm_path(p) -> str:
    return os.path.normcase(os.path.abspath(str(p)))


def app_usb_root() -> Path | None:
    """Gốc ổ USB chứa phần mềm, hoặc None nếu phần mềm không chạy từ USB."""
    anchor = Path(app_dir()).anchor
    if not anchor:
        return None
    for d in exporter.list_drives():
        if d.kind == "usb" and d.root.upper() == anchor.upper():
            return Path(d.root)
    return None


def is_archive_name(name: str) -> bool:
    n = name.lower()
    if is_secondary_volume(n):
        return False
    return n.endswith((".zip", ".rar", ".7z")) or bool(_MULTI_FIRST.search(n))


def find_archives(root: Path, skip=(), max_depth: int = 4, limit: int = 1000, cancel=None) -> list[Path]:
    """Tìm file nén (ZIP/RAR/7Z, phần đầu của file nhiều phần) trong root, bỏ qua thư mục `skip`."""
    skip_n = [norm_path(s) for s in skip]
    out: list[Path] = []
    stack = [(Path(root), 0)]
    while stack:
        if cancel is not None and cancel.is_set():
            break
        d, depth = stack.pop()
        try:
            with os.scandir(d) as it:
                entries = sorted(it, key=lambda e: e.name.lower())
        except OSError:
            continue
        for e in entries:
            try:
                if e.is_dir(follow_symlinks=False):
                    nm = e.name.lower()
                    if nm.startswith("$") or nm in _SKIP_NAMES or depth + 1 > max_depth:
                        continue
                    if any(norm_path(e.path) == s or norm_path(e.path).startswith(s + os.sep) for s in skip_n):
                        continue
                    stack.append((Path(e.path), depth + 1))
                elif e.is_file() and is_archive_name(e.name):
                    out.append(Path(e.path))
                    if len(out) >= limit:
                        return out
            except OSError:
                continue
    out.sort(key=lambda p: str(p).lower())
    return out


def _is_output_dir(name: str) -> bool:
    n = name.lower()
    return n == "play" or n.startswith("play.__")


def find_folders(root: Path, skip=(), max_depth: int = 3, limit: int = 300, cancel=None) -> list[Path]:
    """Tìm các thư mục chứa trực tiếp file nhạc (thư mục cao nhất, không đi sâu thêm vì khi quét đã đọc cả thư mục con).
    Bỏ qua thư mục PLAY (nơi xuất ra), thư mục phần mềm và thư mục hệ thống; không lấy chính thư mục gốc."""
    from .scanner import is_audio
    skip_n = [norm_path(s) for s in skip]
    out: list[Path] = []
    stack = [(Path(root), 0)]
    while stack:
        if cancel is not None and cancel.is_set():
            break
        d, depth = stack.pop()
        try:
            with os.scandir(d) as it:
                entries = sorted(it, key=lambda e: e.name.lower())
        except OSError:
            continue
        has_audio = depth > 0 and any(e.is_file() and is_audio(e.name) for e in entries if not e.is_dir())
        if has_audio:
            out.append(d)
            if len(out) >= limit:
                break
            continue
        for e in entries:
            try:
                if not e.is_dir(follow_symlinks=False):
                    continue
                nm = e.name.lower()
                if nm.startswith("$") or nm in _SKIP_NAMES or _is_output_dir(e.name) or depth + 1 > max_depth:
                    continue
                if any(norm_path(e.path) == s or norm_path(e.path).startswith(s + os.sep) for s in skip_n):
                    continue
                stack.append((Path(e.path), depth + 1))
            except OSError:
                continue
    out.sort(key=lambda p: str(p).lower())
    return out


def remap_sources(db, new_root: Path) -> int:
    """Nếu USB được cắm với ký tự ổ khác lần trước, sửa đường dẫn các nguồn nằm trên USB đó."""
    new_anchor = str(new_root)
    prev = db.get_setting("usb_root_prev", "")
    changed = 0
    if prev and prev.upper() != new_anchor.upper():
        for s in db.list_sources():
            p = s["path"]
            if p.upper().startswith(prev.upper()) and not Path(p).exists():
                cand = new_anchor + p[len(prev):]
                if Path(cand).exists():
                    db.set_source_path(s["id"], cand)
                    changed += 1
    db.set_setting("usb_root_prev", new_anchor)
    return changed


def declined(db) -> set[str]:
    try:
        return set(json.loads(db.get_setting("autoscan_declined", "[]")))
    except ValueError:
        return set()


def add_declined(db, paths):
    s = declined(db) | {norm_path(p) for p in paths}
    db.set_setting("autoscan_declined", json.dumps(sorted(s)))


def new_candidates(db, found) -> list[Path]:
    known = {norm_path(s["path"]) for s in db.list_sources()}
    skip = declined(db)
    return [p for p in found if norm_path(p) not in known and norm_path(p) not in skip]
