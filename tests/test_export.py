import errno
import threading
from pathlib import Path

import pytest

from helpers import make_archive, make_wav
from test_core import file_hash, tree_hash
from usbmm import exporter, scanner
from usbmm.paths import tmp_dir
from usbmm.provider import Provider


def setup_lib(db, tmp_path, n=6):
    a = tmp_path / "srcA"
    b = tmp_path / "srcB"
    for i in range(n):
        make_wav(a / f"Bài {i}.wav", 0.3, title=f"Bài số {i}")
    # cùng tên bài ở nguồn khác (khác nội dung)
    make_wav(b / "Bài 0.wav", 0.5, freq=880, title="Bài số 0")
    zdir = tmp_path / "zbase"
    make_wav(zdir / "Trong zip.wav", 0.4, title="Trong zip: đặc biệt?*")
    arch = tmp_path / "lib.7z"
    make_archive(arch, zdir)
    for p, k in ((a, "folder"), (b, "folder"), (arch, "archive")):
        scanner.scan_source(db, db.add_source(str(p), k))
    return a, b, arch


def pf(usb):
    """Các file trong PLAY, bỏ qua file danh mục ẩn (.usbmm_manifest.json)."""
    return [p for p in (usb / "PLAY").iterdir() if not p.name.startswith(".")]


def by_title(db, title, source_name=None):
    ts = [t for t in db.search("") if t.title == title and (source_name is None or t.source_name == source_name)]
    assert ts
    return ts[0]


def run(plan_tracks, usb, opts=None, cancel=None):
    opts = opts or exporter.Options()
    ok, sk = exporter.classify(plan_tracks)
    return exporter.export(ok, sk, usb, opts, Provider(tmp_dir()), None, cancel), ok


def test_export_order_names_and_sources_untouched(db, tmp_path):
    a, b, arch = setup_lib(db, tmp_path)
    usb = tmp_path / "USB"
    usb.mkdir()
    h = (tree_hash(a), tree_hash(b), file_hash(arch))
    order = [by_title(db, "Bài số 3"), by_title(db, "Trong zip: đặc biệt?*"), by_title(db, "Bài số 0", "srcB"),
             by_title(db, "Bài số 1"), by_title(db, "Bài số 0", "srcA"), by_title(db, "Bài số 3")]  # lặp lại 1 bài
    res, _ = run(order, usb)
    assert res.status == "ok", res.message
    files = sorted(p.name for p in pf(usb))
    assert files == ["001 - Bai so 3.wav", "002 - Trong zip - dac biet.wav", "003 - Bai so 0.wav",
                     "004 - Bai so 1.wav", "005 - Bai so 0.wav", "006 - Bai so 3.wav"]
    assert [n for n, _, _ in res.exported] == [1, 2, 3, 4, 5, 6]
    # nội dung đúng nguồn: 003 là bản srcB (880Hz, 0.5s), 005 là srcA (0.3s)
    assert (usb / "PLAY" / files[2]).read_bytes() == (b / "Bài 0.wav").read_bytes()
    assert (usb / "PLAY" / files[4]).read_bytes() == (a / "Bài 0.wav").read_bytes()
    assert not (usb / "PLAY" / exporter.MARKER).exists()
    assert not (usb / "PLAY.__tmp").exists() and not (usb / "PLAY.__old").exists()
    assert (tree_hash(a), tree_hash(b), file_hash(arch)) == h
    # tên có dấu khi tắt tùy chọn bỏ dấu
    res2, _ = run(order[:1], usb, exporter.Options(ascii_names=False))
    assert [p.name for p in pf(usb)] == ["001 - Bài số 3.wav"]


def test_large_export_keeps_order(db, tmp_path):
    src = tmp_path / "big"
    for i in range(1200):
        (src).mkdir(exist_ok=True)
        (src / f"s{i:04d}.mp3").write_bytes(b"ID3" + bytes([i % 256]) * 50)
    scanner.scan_source(db, db.add_source(str(src), "folder"))
    tracks = db.search("")
    assert len(tracks) == 1200
    import random
    random.Random(1).shuffle(tracks)
    usb = tmp_path / "USB"
    usb.mkdir()
    res, _ = run(tracks, usb)
    assert res.status == "ok" and len(res.exported) == 1200
    names = sorted(p.name for p in pf(usb))
    assert names[0].startswith("0001 - ") and len(names) == 1200
    for i, n in enumerate(names):
        assert n.startswith(f"{i + 1:04d} - ")
        assert (usb / "PLAY" / n).read_bytes() == (src / tracks[i].file_name).read_bytes()


def test_old_play_replaced_only_on_success_and_cancel(db, tmp_path):
    setup_lib(db, tmp_path)
    usb = tmp_path / "USB"
    (usb / "PLAY").mkdir(parents=True)
    (usb / "PLAY" / "cu.mp3").write_bytes(b"old")
    tracks = db.search("")[:3]
    ev = threading.Event()
    ev.set()
    res, _ = run(tracks, usb, cancel=ev)
    assert res.status == "cancelled"
    assert [p.name for p in pf(usb)] == ["cu.mp3"]
    assert not (usb / "PLAY.__tmp").exists()
    res, _ = run(tracks, usb)
    assert res.status == "ok"
    assert len(list(pf(usb))) == 3 and not (usb / "PLAY" / "cu.mp3").exists()


def test_usb_unplugged_mid_export(db, tmp_path, monkeypatch):
    setup_lib(db, tmp_path)
    usb = tmp_path / "USB"
    (usb / "PLAY").mkdir(parents=True)
    (usb / "PLAY" / "cu.mp3").write_bytes(b"old")
    real = exporter._copy
    calls = {"n": 0}

    def flaky(src, dst, cancel):
        calls["n"] += 1
        if calls["n"] == 3:
            raise OSError(errno.EIO, "Thiết bị không còn")
        return real(src, dst, cancel)

    monkeypatch.setattr(exporter, "_copy", flaky)
    res, _ = run(db.search("")[:5], usb)
    assert res.status == "failed" and "USB" in res.message
    assert [p.name for p in pf(usb)] == ["cu.mp3"]
    assert (usb / "PLAY" / "cu.mp3").read_bytes() == b"old"
    assert not (usb / "PLAY.__tmp").exists()


def test_disk_full_and_leftover_stage_cleanup(db, tmp_path, monkeypatch):
    setup_lib(db, tmp_path)
    usb = tmp_path / "USB"
    usb.mkdir()
    real = exporter._copy

    def full(src, dst, cancel):
        raise OSError(errno.ENOSPC, "No space")

    monkeypatch.setattr(exporter, "_copy", full)
    res, _ = run(db.search("")[:2], usb)
    assert res.status == "failed" and "dung lượng" in res.message
    assert not (usb / "PLAY").exists()
    monkeypatch.setattr(exporter, "_copy", real)
    # giả lập thư mục tạm dở dang do USB bị rút đột ngột
    stage = usb / "PLAY.__tmp"
    stage.mkdir()
    (stage / exporter.MARKER).write_text("x")
    (stage / "001 - dodang.wav").write_bytes(b"x")
    res, _ = run(db.search("")[:2], usb)
    assert res.status == "ok" and len(list(pf(usb))) == 2
    assert not stage.exists()


def test_recover_between_renames(tmp_path):
    usb = tmp_path / "USB"
    (usb / "PLAY.__old").mkdir(parents=True)
    (usb / "PLAY.__old" / "a.mp3").write_bytes(b"1")
    exporter.recover(usb, "PLAY")
    assert (usb / "PLAY" / "a.mp3").exists()


def test_missing_source_reported(db, tmp_path):
    a, b, arch = setup_lib(db, tmp_path)
    tracks = [by_title(db, "Bài số 1"), by_title(db, "Trong zip: đặc biệt?*"), by_title(db, "Bài số 2")]
    (a / "Bài 1.wav").unlink()   # file bị xóa
    arch.rename(tmp_path / "lib_moved.7z")  # file nén bị di chuyển
    usb = tmp_path / "USB"
    usb.mkdir()
    res, ok = run(tracks, usb)
    assert res.status == "ok" and len(res.exported) == 1
    assert len(res.skipped) == 2
    assert [p.name for p in pf(usb)] == ["001 - Bai so 2.wav"]  # đánh số liên tục


def test_check_target(db, tmp_path):
    a, b, arch = setup_lib(db, tmp_path)
    tracks = db.search("")
    ok, sk = exporter.classify(tracks)
    c = exporter.check_target(ok, sk, tmp_path / "khong_co", exporter.Options())
    assert any("USB" in e for e in c.errors)
    usb = tmp_path / "USB"
    usb.mkdir()
    c = exporter.check_target(ok, sk, usb, exporter.Options())
    assert not c.errors
    c = exporter.check_target(ok, sk, a / "x", exporter.Options(), [a])   # đích nằm trong nguồn
    assert c.errors
    for t in ok:
        t.size = 10 ** 15
    c = exporter.check_target(ok, sk, usb, exporter.Options())
    assert any("dung lượng" in e for e in c.errors)


def _big_archive_lib(db, tmp_path, n=60):
    z = tmp_path / "zbig"
    for i in range(n):
        make_wav(z / f"{i:03d}.wav", 0.05, freq=300 + i, title=f"B{i:03d}")
    arch = tmp_path / "big.7z"
    make_archive(arch, z)
    scanner.scan_source(db, db.add_source(str(arch), "archive"))
    return sorted(db.search(""), key=lambda t: t.inner)


def test_pipelined_export_many_windows_order_and_content(db, tmp_path):
    tracks = _big_archive_lib(db, tmp_path)          # 60 bài = 3 nhóm giải nén nền
    usb = tmp_path / "USB"
    usb.mkdir()
    threads0 = threading.active_count()
    res, ok = run(tracks, usb)
    assert res.status == "ok" and len(res.exported) == 60
    names = sorted(p.name for p in pf(usb))
    assert names[0] == "001 - B000.wav" and names[-1] == "060 - B059.wav"
    assert (usb / "PLAY" / "031 - B030.wav").read_bytes() == _src_bytes(tmp_path, "030.wav")
    assert not any(tmp_dir().iterdir())
    assert threading.active_count() <= threads0


def _src_bytes(tmp_path, name):
    return (tmp_path / "zbig" / name).read_bytes()


def test_pipelined_export_abort_and_cancel_clean_everything(db, tmp_path, monkeypatch):
    tracks = _big_archive_lib(db, tmp_path)
    usb = tmp_path / "USB"
    (usb / "PLAY").mkdir(parents=True)
    (usb / "PLAY" / "cu.mp3").write_bytes(b"old")
    threads0 = threading.active_count()
    real = exporter._copy
    calls = {"n": 0}

    def flaky(src, dst, cancel):
        calls["n"] += 1
        if calls["n"] == 30:                          # đang ở nhóm 2, nhóm 3 có thể đang giải nén nền
            raise OSError(errno.EIO, "Thiết bị không còn")
        return real(src, dst, cancel)

    monkeypatch.setattr(exporter, "_copy", flaky)
    res, _ = run(tracks, usb)
    assert res.status == "failed"
    assert (usb / "PLAY" / "cu.mp3").read_bytes() == b"old" and not (usb / "PLAY.__tmp").exists()
    assert not any(tmp_dir().iterdir()) and threading.active_count() <= threads0
    # hủy giữa chừng
    monkeypatch.setattr(exporter, "_copy", real)
    cancel = threading.Event()
    n = {"c": 0}

    def cancelling(src, dst, c):
        n["c"] += 1
        if n["c"] == 5:
            cancel.set()
        return real(src, dst, c)

    monkeypatch.setattr(exporter, "_copy", cancelling)
    res, _ = run(tracks, usb, cancel=cancel)
    assert res.status == "cancelled"
    assert (usb / "PLAY" / "cu.mp3").read_bytes() == b"old" and not (usb / "PLAY.__tmp").exists()
    assert not any(tmp_dir().iterdir()) and threading.active_count() <= threads0
