"""Quét nguồn nhạc (thư mục / file nén) vào cơ sở dữ liệu, theo kiểu gia tăng."""
from __future__ import annotations

import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path, PureWindowsPath

from . import archive
from .archive import ArchiveError, Cancelled, PasswordRequired, WrongPassword
from .paths import tmp_dir
from .tags import read_tags

AUDIO_EXTS = {
    # phổ biến
    ".mp3", ".aac", ".m4a", ".m4b", ".ogg", ".oga", ".opus", ".wma", ".flac", ".alac",
    ".wav", ".wave", ".aiff", ".aif", ".aifc", ".pcm",
    # DSD, tín hiệu thoại, MIDI, đa kênh
    ".dsf", ".dff", ".dsd", ".amr", ".awb", ".mid", ".midi", ".kar", ".ac3", ".eac3", ".dts", ".dtshd",
    # khác
    ".ape", ".wv", ".mp2", ".mka", ".tta", ".mpc", ".spx", ".caf", ".au", ".snd", ".weba", ".ra",
}
ARCHIVE_EXTS = {".zip", ".rar", ".7z", ".001", ".tar", ".gz", ".tgz", ".z01"}


class SourceMissing(ArchiveError):
    pass


@dataclass
class ScanResult:
    added: int = 0
    updated: int = 0
    removed: int = 0
    skipped: bool = False
    cancelled: bool = False
    errors: list = field(default_factory=list)


def is_audio(name: str) -> bool:
    return PureWindowsPath(name).suffix.lower() in AUDIO_EXTS


def is_secondary_volume(name: str) -> bool:
    """Phần thứ 2 trở đi của file nén nhiều phần (chỉ cần thêm phần đầu)."""
    n = name.lower()
    import re
    if re.search(r"\.part0*([2-9]|[1-9]\d+)\.rar$", n):
        return True
    if re.search(r"\.(0*[2-9]|0*[1-9]\d+)$", n) and re.search(r"\.(7z|zip|rar)\.\d+$", n):
        return True
    if re.search(r"\.z(0[2-9]|[1-9]\d)$", n):
        return True
    return False


def _tag_row(inner: str, local: Path | None, size: int, stamp: str) -> dict:
    row = {"inner": inner, "size": size, "stamp": stamp,
           "fmt": PureWindowsPath(inner).suffix.lstrip(".").upper(),
           "title": "", "artist": "", "album": "", "duration": 0.0}
    if local is not None:
        t = read_tags(local)
        codec = t.pop("codec", "")
        row.update(t)
        if codec == "alac":
            row["fmt"] = "ALAC"
    if not row["title"]:
        row["title"] = PureWindowsPath(inner).stem
    return row


def _walk(root: Path):
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            stack.append(Path(e.path))
                        elif e.is_file() and is_audio(e.name):
                            st = e.stat()
                            yield Path(e.path), st.st_size, f"{st.st_size}|{st.st_mtime_ns}"
                    except OSError:
                        continue
        except OSError:
            continue


def scan_source(db, sid: int, password=None, progress=None, cancel=None, force=False) -> ScanResult:
    src = db.get_source(sid)
    path = Path(src["path"])
    res = ScanResult()
    if not path.exists():
        db.set_source_status(sid, "missing", "Không tìm thấy nguồn (đã di chuyển hoặc xóa?)")
        raise SourceMissing("Không tìm thấy: " + str(path))
    progress = progress or (lambda *a: None)
    kind = src["kind"]
    if kind == "archive":
        st = path.stat()
        if (not force and src["status"] == "ok" and src["size"] == st.st_size and abs(src["mtime"] - st.st_mtime) < 1):
            res.skipped = True
            return res

    found: dict[str, tuple[int, str, Path | None]] = {}
    enc = False
    entries = []
    if kind == "folder":
        progress(0, 0, f"Đang tìm nhạc trong {path.name}...")
        for p, size, stamp in _walk(path):
            found[str(p.relative_to(path))] = (size, stamp, p)
            if cancel is not None and cancel.is_set():
                res.cancelled = True
                return res
    else:
        progress(0, 0, f"Đang đọc danh sách trong {path.name}...")
        entries, enc = archive.list_entries(path, password, cancel)
        audio = [e for e in entries if is_audio(e.path)]
        if enc and audio:
            target = next((e for e in audio if e.encrypted), audio[0])
            if not password:
                raise PasswordRequired("File nén cần mật khẩu.")
            archive.verify_password(path, password, target.path, cancel)
        for e in audio:
            found[e.path] = (e.size, e.stamp, None)

    existing = db.track_stamps(sid)
    todo = [k for k, (size, stamp, _) in found.items()
            if k not in existing or existing[k][2] != stamp or existing[k][3]]
    total = len(todo)
    done = 0

    seen: set[str] = set()      # bài đã ghi trong lần quét này (tránh đếm hai lần ở bước ghi nhanh + đọc tag)

    def commit(rows):
        new = sum(1 for r in rows if r["inner"] not in existing and r["inner"] not in seen)
        db.upsert_tracks(sid, rows)
        seen.update(r["inner"] for r in rows)
        res.added += new
        res.updated += len(rows) - new

    try:
        if kind == "folder":
            batch = []
            for k in todo:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                size, stamp, local = found[k]
                batch.append(_tag_row(k, local, size, stamp))
                done += 1
                progress(done, total, f"Đọc thông tin: {PureWindowsPath(k).name}")
                if len(batch) >= 200:
                    commit(batch)
                    batch = []
            if batch:
                commit(batch)
        else:
            # Bước 1 (nhanh): ghi ngay toàn bộ bài theo danh sách trong file nén, tên bài lấy từ tên file.
            # Thư viện dùng được ngay, không phải đợi giải nén. Dấu "|q" ở stamp = chưa đọc thông tin chi tiết,
            # nên lần quét sau (hoặc sau khi hủy) sẽ đọc tiếp.
            for j in range(0, total, 2000):
                commit([_tag_row(k, None, found[k][0], found[k][1] + "|q") for k in todo[j:j + 2000]])
            if total:
                progress(0, 0, "__listed__")
            # Bước 2 (chậm, chạy nền): giải nén tạm từng nhóm để đọc tag (ca sĩ, album, thời lượng).
            i = 0
            while i < total:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                chunk, acc = [], 0
                while i < total and len(chunk) < 60 and (acc < 600 * 1024 * 1024 or not chunk):
                    chunk.append(todo[i])
                    acc += found[todo[i]][0]
                    i += 1
                tmp = Path(tempfile.mkdtemp(dir=str(tmp_dir()), prefix="scan_"))
                try:
                    result = archive.extract(path, chunk, tmp, password, cancel)
                    rows = []
                    for k in chunk:
                        size, stamp, _ = found[k]
                        err = result.get(k)
                        if err:
                            res.errors.append(f"{PureWindowsPath(k).name}: {err}")
                            rows.append(_tag_row(k, None, size, stamp))
                        else:
                            rows.append(_tag_row(k, tmp / k, size, stamp))
                        done += 1
                        progress(done, total, f"Đọc thông tin: {PureWindowsPath(k).name}")
                    commit(rows)
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
    except Cancelled:
        res.cancelled = True
        db.set_source_status(sid, "partial", "Chưa đọc xong thông tin chi tiết (ca sĩ, thời lượng); các bài vẫn dùng được. Chọn 'Quét lại' để đọc tiếp.")
        return res

    absent = [k for k in existing if k not in found and not existing[k][3]]
    if absent:
        db.mark_missing(sid, absent)
        res.removed = len(absent)
    extra = {"encrypted": 1 if enc else 0, "scanned_at": __import__("time").time()}
    if kind == "archive":
        st = path.stat()
        extra.update(size=st.st_size, mtime=st.st_mtime)
    msg = f"{len(found)} bài" + (f", {len(res.errors)} lỗi" if res.errors else "")
    db.set_source_status(sid, "ok", msg, **extra)
    return res
