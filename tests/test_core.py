import hashlib
import threading
from pathlib import Path

import pytest

from helpers import make_archive, make_wav
from usbmm import scanner
from usbmm.archive import PasswordRequired, WrongPassword
from usbmm.textutil import norm, sanitize_filename


def tree_hash(root: Path):
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(root)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def file_hash(p: Path):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_text_helpers():
    assert norm("Nhạc TRẺ Đêm") == "nhac tre dem"
    assert sanitize_filename('Ai đó: "x"/y?*') == "Ai đó - 'x'-y"
    assert sanitize_filename("CON") == "_CON"
    assert sanitize_filename("...  ") == "Khong ten"
    assert sanitize_filename("Đêm Sài Gòn", ascii_names=True) == "Dem Sai Gon"
    assert len(sanitize_filename("a" * 300, 80)) == 80


def test_scan_folder_tags_and_fallback(db, tmp_path):
    src = tmp_path / "Nhạc [Tuyển tập]"
    make_wav(src / "Có tag.wav", 1.5, title="Em ơi", artist="Ca sĩ Á")
    make_wav(src / "sub" / "Không tag - tên file.wav", 1.0)
    (src / "ghi chu.txt").write_text("x")
    sid = db.add_source(str(src), "folder")
    r = scanner.scan_source(db, sid)
    assert r.added == 2
    tr = {t.title: t for t in db.search("")}
    assert "Em ơi" in tr and tr["Em ơi"].artist == "Ca sĩ Á"
    assert abs(tr["Em ơi"].duration - 1.5) < 0.1
    assert "Không tag - tên file" in tr  # lấy tên file làm tên bài
    # tìm không dấu, không phân biệt hoa thường
    assert len(db.search("EM OI")) == 1
    assert len(db.search("ca si a")) == 1
    assert len(db.search("khong tag")) == 1
    # quét lại: không thêm gì mới
    r2 = scanner.scan_source(db, sid)
    assert r2.added == 0 and r2.updated == 0


def test_incremental_and_missing(db, tmp_path):
    src = tmp_path / "m"
    make_wav(src / "a.wav")
    make_wav(src / "b.wav")
    sid = db.add_source(str(src), "folder")
    scanner.scan_source(db, sid)
    make_wav(src / "c.wav")
    (src / "a.wav").unlink()
    r = scanner.scan_source(db, sid)
    assert r.added == 1 and r.removed == 1
    names = sorted(t.title for t in db.search(""))
    assert names == ["b", "c"]


def test_archives_zip_7z_encrypted(db, tmp_path):
    base = tmp_path / "base"
    make_wav(base / "Bài hát Việt.wav", 1.2, title="Nơi này có anh", artist="Sơn Tùng")
    make_wav(base / "dir" / "song [1] (2).wav", 0.8)
    out = tmp_path / "arch"
    out.mkdir()
    make_archive(out / "a.zip", base, kind="zip")
    make_archive(out / "b.7z", base, kind="7z")
    make_archive(out / "c.7z", base, password="mk123", header_enc=True)
    make_archive(out / "d.zip", base, password="mk123", kind="zip")
    before = tree_hash(out)
    ids = {}
    for n in ("a.zip", "b.7z"):
        ids[n] = db.add_source(str(out / n), "archive")
        r = scanner.scan_source(db, ids[n])
        assert r.added == 2 and not r.errors, n
    ts = db.search("noi nay co anh")
    assert len(ts) == 2  # cùng bài ở 2 nguồn khác nhau
    assert {t.source_name for t in ts} == {"a.zip", "b.7z"}
    assert ts[0].artist == "Sơn Tùng"
    # mã hóa
    for n in ("c.7z", "d.zip"):
        sid = db.add_source(str(out / n), "archive")
        with pytest.raises(PasswordRequired):
            scanner.scan_source(db, sid)
        with pytest.raises(WrongPassword):
            scanner.scan_source(db, sid, "sai")
        r = scanner.scan_source(db, sid, "mk123")
        assert r.added == 2, n
    assert tree_hash(out) == before  # file nén gốc không bị thay đổi
    # không quét lại khi file nén không đổi
    assert scanner.scan_source(db, ids["a.zip"]).skipped


def test_source_missing(db, tmp_path):
    src = tmp_path / "gone"
    make_wav(src / "a.wav")
    sid = db.add_source(str(src), "folder")
    scanner.scan_source(db, sid)
    import shutil
    shutil.rmtree(src)
    with pytest.raises(scanner.SourceMissing):
        scanner.scan_source(db, sid)
    assert db.get_source(sid)["status"] == "missing"
    assert len(db.search("")) == 1  # bài vẫn còn trong thư viện, chỉ báo thiếu nguồn


def test_cancel_scan(db, tmp_path):
    src = tmp_path / "c"
    for i in range(5):
        make_wav(src / f"{i}.wav", 0.2)
    sid = db.add_source(str(src), "folder")
    ev = threading.Event()
    ev.set()
    r = scanner.scan_source(db, sid, cancel=ev)
    assert r.cancelled


def test_all_requested_formats_recognised():
    for ext in ("mp3 aac m4a ogg opus wma flac alac wav aiff pcm dsf dff amr mid midi ac3 dts "
                "eac3 dtshd ape wv").split():
        assert scanner.is_audio(f"Bài hát.{ext.upper()}"), ext
    assert not scanner.is_audio("ghi chu.txt") and not scanner.is_audio("anh.jpg")


def test_secondary_volume():
    assert scanner.is_secondary_volume("x.part2.rar")
    assert not scanner.is_secondary_volume("x.part1.rar")
    assert scanner.is_secondary_volume("x.7z.002")
    assert not scanner.is_secondary_volume("x.7z.001")
    assert not scanner.is_secondary_volume("x.zip")
