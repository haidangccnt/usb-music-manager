import threading
from pathlib import Path

import pytest

from helpers import make_archive, make_wav
from usbmm import exporter, manifest, scanner, update
from usbmm.paths import tmp_dir
from usbmm.provider import Provider


class Spy(Provider):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.seen = []

    def materialize(self, tracks, cancel=None):
        self.seen += [t.shown_title for t in tracks]
        return super().materialize(tracks, cancel)


@pytest.fixture
def lib(db, tmp_path):
    src = tmp_path / "S"
    for i in range(1, 9):
        make_wav(src / f"b{i}.wav", 0.1, freq=300 + i * 20, title=f"B{i}")
    scanner.scan_source(db, db.add_source(str(src), "folder"))
    by = {t.shown_title: t for t in db.search("")}
    return by, src


def files(usb):
    return sorted(p.name for p in (usb / "PLAY").iterdir() if not p.name.startswith("."))


def full(tracks, usb):
    ok, sk = exporter.classify(tracks)
    return exporter.export(ok, sk, usb, exporter.Options(), Provider(tmp_dir()))


def upd(tracks, usb, cancel=None):
    ok, sk = exporter.classify(tracks)
    prov = Spy(tmp_dir())
    return update.update(ok, sk, usb, exporter.Options(), prov, None, cancel), prov


def test_full_export_writes_manifest(lib, tmp_path):
    by, _ = lib
    usb = tmp_path / "USB"; usb.mkdir()
    assert full([by["B1"], by["B2"], by["B3"]], usb).status == "ok"
    m = manifest.read_manifest(usb / "PLAY")
    assert [f["name"] for f in m] == ["001 - B1.wav", "002 - B2.wav", "003 - B3.wav"]


def test_append_only_copies_just_new_and_keeps_old_files(lib, tmp_path):
    by, _ = lib
    usb = tmp_path / "USB"; usb.mkdir()
    full([by["B1"], by["B2"], by["B3"]], usb)
    old = (usb / "PLAY" / "002 - B2.wav")
    mt = old.stat().st_mtime_ns
    ok, _ = exporter.classify([by["B1"], by["B2"], by["B3"], by["B4"], by["B5"]])
    plan = update.plan_update(ok, usb, exporter.Options())
    assert plan.append_only and len(plan.new) == 2 and not plan.remove
    res, prov = upd([by["B1"], by["B2"], by["B3"], by["B4"], by["B5"]], usb)
    assert res.status == "ok", res.message
    assert files(usb) == ["001 - B1.wav", "002 - B2.wav", "003 - B3.wav", "004 - B4.wav", "005 - B5.wav"]
    assert prov.seen == ["B4", "B5"]                       # chỉ lấy bài mới
    assert old.stat().st_mtime_ns == mt                     # file cũ không bị ghi lại
    assert (usb / "PLAY" / "005 - B5.wav").read_bytes() == (Path(by["B5"].spath) / by["B5"].inner).read_bytes()


def test_remove_insert_reorder_renumbers_correctly(lib, tmp_path):
    by, _ = lib
    usb = tmp_path / "USB"; usb.mkdir()
    full([by[f"B{i}"] for i in range(1, 6)], usb)
    want = [by["B5"], by["B7"], by["B1"], by["B3"], by["B7"]]    # bỏ B2,B4; chèn B7 (2 lần); đổi thứ tự
    res, prov = upd(want, usb)
    assert res.status == "ok", res.message
    assert files(usb) == ["001 - B5.wav", "002 - B7.wav", "003 - B1.wav", "004 - B3.wav", "005 - B7.wav"]
    assert sorted(prov.seen) == ["B7", "B7"]               # B1,B3,B5 giữ lại, không chép lại
    for p in (usb / "PLAY").iterdir():
        if p.name.startswith("."):
            continue
        title = p.name.split(" - ", 1)[1][:-4]
        t = by[title]
        assert p.read_bytes() == (Path(t.spath) / t.inner).read_bytes()
    assert not [p for p in (usb / "PLAY").iterdir() if p.name.startswith("~") or p.name == manifest.PENDING]
    m = manifest.read_manifest(usb / "PLAY")
    assert [f["name"] for f in m] == files(usb)
    # cập nhật lần hai không có gì đổi: không chép gì
    res2, prov2 = upd(want, usb)
    assert res2.status == "ok" and prov2.seen == []


def test_update_without_manifest_is_refused(lib, tmp_path):
    by, _ = lib
    usb = tmp_path / "USB"
    (usb / "PLAY").mkdir(parents=True)
    (usb / "PLAY" / "001 - la.mp3").write_bytes(b"x")
    res, _ = upd([by["B1"]], usb)
    assert res.status == "failed" and (usb / "PLAY" / "001 - la.mp3").exists()


def test_cancel_during_update_changes_nothing(lib, tmp_path, monkeypatch):
    by, _ = lib
    usb = tmp_path / "USB"; usb.mkdir()
    full([by["B1"], by["B2"], by["B3"]], usb)
    before = files(usb)
    cancel = threading.Event()
    real = exporter._copy
    n = {"c": 0}

    def cp(src, dst, c):
        n["c"] += 1
        if n["c"] == 2:
            cancel.set()
        return real(src, dst, c)
    monkeypatch.setattr(exporter, "_copy", cp)
    res, _ = upd([by["B3"], by["B4"], by["B5"], by["B6"]], usb, cancel)    # bỏ B1,B2 + 3 bài mới
    assert res.status == "cancelled"
    assert files(usb) == before
    assert [f["name"] for f in manifest.read_manifest(usb / "PLAY")] == before


def test_disk_error_during_update_changes_nothing(lib, tmp_path, monkeypatch):
    import errno
    by, _ = lib
    usb = tmp_path / "USB"; usb.mkdir()
    full([by["B1"], by["B2"]], usb)
    before = files(usb)
    real = exporter._copy
    n = {"c": 0}

    def cp(src, dst, c):
        n["c"] += 1
        if n["c"] == 2:
            raise OSError(errno.EIO, "mất thiết bị")
        return real(src, dst, c)
    monkeypatch.setattr(exporter, "_copy", cp)
    res, _ = upd([by["B2"], by["B3"], by["B4"]], usb)
    assert res.status == "failed" and files(usb) == before


def test_interrupted_update_resumes_from_journal(lib, tmp_path, monkeypatch):
    by, _ = lib
    usb = tmp_path / "USB"; usb.mkdir()
    full([by["B1"], by["B2"], by["B3"]], usb)
    folder = usb / "PLAY"
    # giả lập: đã ghi nhật ký và mới dời được một nửa số file sang tên tạm thì mất điện
    entries = [{"name": "001 - B3.wav", "key": manifest.track_key(by["B3"]), "size": (folder / "003 - B3.wav").stat().st_size},
               {"name": "002 - B1.wav", "key": manifest.track_key(by["B1"]), "size": (folder / "001 - B1.wav").stat().st_size}]
    journal = {"ops": [["003 - B3.wav", "001 - B3.wav"], ["001 - B1.wav", "002 - B1.wav"]],
               "delete": ["002 - B2.wav"], "manifest": entries}
    manifest.write_pending(folder, journal)
    (folder / "003 - B3.wav").replace(folder / "~t0")        # lượt 1 mới làm xong một phần
    assert update.recover_pending(folder)
    assert files(usb) == ["001 - B3.wav", "002 - B1.wav"]
    assert not (folder / manifest.PENDING).exists()
    assert (folder / "001 - B3.wav").read_bytes() == (Path(by["B3"].spath) / by["B3"].inner).read_bytes()


def test_load_from_folder_maps_back_to_library_tracks(lib, db, tmp_path):
    by, _ = lib
    usb = tmp_path / "USB"; usb.mkdir()
    full([by["B4"], by["B2"], by["B6"]], usb)
    tracks, unmatched = update.load_from_folder(db, usb, "PLAY")
    assert [t.shown_title for t in tracks] == ["B4", "B2", "B6"] and unmatched == 0
    db.remove_source(by["B4"].source_id)                      # nguồn bị gỡ khỏi thư viện
    tracks, unmatched = update.load_from_folder(db, usb, "PLAY")
    assert tracks == [] and unmatched == 3
    assert update.load_from_folder(db, usb, "KHONG_CO") is None


def _app():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from usbmm.ui.theme import QSS
    a = QApplication.instance() or QApplication([])
    a.setStyle("Fusion")
    a.setStyleSheet(QSS)
    return a


def _pump(app, seconds, until):
    import time
    end = time.time() + seconds
    while time.time() < end and not until():
        app.processEvents()
        time.sleep(0.03)
    app.processEvents()


def test_open_from_usb_autoloads_export_list_from_play(db, tmp_path, monkeypatch):
    from usbmm import autoscan
    from usbmm.ui import main_window as mw
    app = _app()
    usb = tmp_path / "USB"
    appdir = usb / "USBMusicManager"
    appdir.mkdir(parents=True)
    for i in range(1, 5):
        make_wav(usb / "Nhac" / f"b{i}.wav", 0.1, freq=300 + 25 * i, title=f"B{i}")
    scanner.scan_source(db, db.add_source(str(usb / "Nhac"), "folder"))
    by = {t.shown_title: t for t in db.search("")}
    full([by["B3"], by["B1"], by["B4"]], usb)                # đã xuất từ trước, thứ tự B3, B1, B4
    monkeypatch.setattr(autoscan, "app_usb_root", lambda: usb)
    monkeypatch.setattr(mw, "app_dir", lambda: appdir)
    w = mw.MainWindow(db, autostart=True)
    _pump(app, 15, lambda: w.list.count() > 0)
    assert [w.tcache[i].shown_title for i in w.current_ids()] == ["B3", "B1", "B4"]   # danh sách phải = những gì có trong PLAY
    w.close()


def test_export_dialog_fast_update_flow(db, tmp_path, monkeypatch):
    from usbmm.ui import dialogs
    from usbmm.ui.main_window import MainWindow
    app = _app()
    src = tmp_path / "S"
    for i in range(1, 6):
        make_wav(src / f"b{i}.wav", 0.1, freq=300 + 20 * i, title=f"B{i}")
    scanner.scan_source(db, db.add_source(str(src), "folder"))
    by = {t.shown_title: t for t in db.search("")}
    usb = tmp_path / "USB"; usb.mkdir()
    full([by["B1"], by["B2"], by["B3"]], usb)
    monkeypatch.setattr(dialogs.exporter, "list_drives", lambda: [])
    monkeypatch.setattr(dialogs.QMessageBox, "question", lambda *a, **k: dialogs.QMessageBox.Yes)
    monkeypatch.setattr(dialogs.QMessageBox, "information", lambda *a, **k: None)
    w = MainWindow(db)
    d = dialogs.ExportDialog(w, [by["B1"], by["B2"], by["B3"], by["B4"], by["B5"]])
    d.custom_root = usb
    d.refresh_drives()
    d.drive.setCurrentIndex(d.drive.count() - 1)
    d.update_preview()
    assert d.plan is not None and not d.mode_box.isHidden()
    assert len(d.plan.reuse) == 3 and len(d.plan.new) == 2 and d.plan.append_only
    assert d.mode_fast.isChecked() and d.btn_go.isEnabled()
    d.start()
    _pump(app, 20, lambda: d.worker is None)
    assert files(usb) == ["001 - B1.wav", "002 - B2.wav", "003 - B3.wav", "004 - B4.wav", "005 - B5.wav"]
    # sau khi xuất, danh sách bên phải = đúng các file đang có trong PLAY (không mở cửa sổ nào khác)
    assert [w.tcache[i].shown_title for i in w.current_ids()] == ["B1", "B2", "B3", "B4", "B5"]
    d.close()


def test_load_from_folder_recognises_folder_exported_by_old_version(lib, db, tmp_path):
    """PLAY xuất bằng bản cũ (không có danh mục): nhận diện theo dung lượng + tên bài, rồi ghi danh mục để cập nhật nhanh."""
    by, _ = lib
    usb = tmp_path / "USB"; usb.mkdir()
    full([by["B2"], by["B5"], by["B1"]], usb)
    (usb / "PLAY" / manifest.MANIFEST).unlink()                      # giả lập bản cũ
    (usb / "PLAY" / "999 - la.mp3").write_bytes(b"khong co trong thu vien")
    tracks, unmatched = update.load_from_folder(db, usb, "PLAY")
    assert [t.shown_title for t in tracks] == ["B2", "B5", "B1"] and unmatched == 1
    assert manifest.read_manifest(usb / "PLAY") is not None          # đã ghi danh mục
    res, prov = upd([by["B2"], by["B5"], by["B1"], by["B3"]], usb)   # thêm 1 bài vào cuối: chỉ chép bài mới
    assert res.status == "ok" and prov.seen == ["B3"]
    assert (usb / "PLAY" / "999 - la.mp3").exists()                  # file lạ không bị đụng tới


def test_device_selector_in_export_panel(db, tmp_path, monkeypatch):
    from pathlib import Path as P
    from usbmm import exporter as ex
    from usbmm.ui import main_window as mw, dialogs
    app = _app()
    src = tmp_path / "S"
    for i in range(1, 5):
        make_wav(src / f"b{i}.wav", 0.1, freq=300 + 20 * i, title=f"B{i}")
    scanner.scan_source(db, db.add_source(str(src), "folder"))
    by = {t.shown_title: t for t in db.search("")}
    usb_e, usb_f = tmp_path / "E", tmp_path / "F"
    usb_e.mkdir(); usb_f.mkdir()
    full([by["B3"], by["B1"]], usb_e)                                  # USB E đã có PLAY (B3, B1)
    fake = [ex.DriveInfo(str(usb_e), "USB E", "FAT32", "usb", 10 ** 10, 9 * 10 ** 9),
            ex.DriveInfo(str(usb_f), "USB F", "exFAT", "usb", 10 ** 10, 9 * 10 ** 9)]
    monkeypatch.setattr(ex, "list_drives", lambda: fake)
    monkeypatch.setattr(mw, "app_dir", lambda: P("C:\ngoai"))
    w = mw.MainWindow(db)
    assert w.dev_combo.count() == 2                                    # danh sách thiết bị nằm ngay trong cột bên phải
    w.insert_tracks([by["B2"].id, by["B4"].id], 0)                     # người dùng đã soạn sẵn B2, B4
    monkeypatch.setattr(mw.QMessageBox, "question", lambda *a, **k: mw.QMessageBox.No)
    w.dev_combo.setCurrentIndex(0)                                     # chọn USB E, giữ danh sách đang soạn
    assert [w.tcache[i].shown_title for i in w.current_ids()] == ["B2", "B4"]
    monkeypatch.setattr(mw.QMessageBox, "question", lambda *a, **k: mw.QMessageBox.Yes)
    w.dev_combo.setCurrentIndex(1)
    w.dev_combo.setCurrentIndex(0)                                     # chọn lại E, đồng ý thay: danh sách = PLAY của E
    assert [w.tcache[i].shown_title for i in w.current_ids()] == ["B3", "B1"]
    w.dev_combo.setCurrentIndex(1)                                     # F chưa có PLAY: giữ danh sách, xuất mới vào F
    assert [w.tcache[i].shown_title for i in w.current_ids()] == ["B3", "B1"]
    d = dialogs.ExportDialog(w, db.tracks_by_ids(w.current_ids()))
    assert d.current_root() == P(str(usb_f))                           # hộp thoại xuất lấy sẵn thiết bị đang chọn
    w.close()


def test_list_marks_exported_pending_and_play_only(db, tmp_path, monkeypatch):
    """Danh sách bên phải phân biệt: đã có trong PLAY (✓), chưa xuất (＋) và bài chỉ có trong PLAY (✗); không ghi gì vào PLAY."""
    from pathlib import Path as P
    from usbmm import exporter as ex
    from usbmm.ui import main_window as mw
    _app()
    src = tmp_path / "S"
    for i in range(1, 6):
        make_wav(src / f"b{i}.wav", 0.1, freq=300 + 20 * i, title=f"B{i}")
    scanner.scan_source(db, db.add_source(str(src), "folder"))
    by = {t.shown_title: t for t in db.search("")}
    usb = tmp_path / "E"; usb.mkdir()
    full([by["B3"], by["B1"], by["B5"]], usb)
    (usb / "PLAY" / "777 - file la.mp3").write_bytes(b"khong phai nhac trong thu vien")
    fake = [ex.DriveInfo(str(usb), "USB E", "FAT32", "usb", 10 ** 10, 9 * 10 ** 9)]
    monkeypatch.setattr(ex, "list_drives", lambda: fake)
    monkeypatch.setattr(mw, "app_dir", lambda: P("C:\ngoai"))
    monkeypatch.setattr(mw.QMessageBox, "question", lambda *a, **k: mw.QMessageBox.No)
    w = mw.MainWindow(db)
    before = sorted((p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in (usb / "PLAY").iterdir())
    w.insert_tracks([by["B3"].id, by["B2"].id, by["B1"].id], 0)        # B3, B1 đã xuất; B2 chưa; B5 chỉ có trong PLAY
    w.refresh_play_state()
    texts = [w.list.item(i).text() for i in range(w.list.count())]
    assert "✓" in texts[0] and "B3" in texts[0]
    assert "＋" in texts[1] and "B2" in texts[1]
    assert "✓" in texts[2] and "B1" in texts[2]
    extra = [w.extra_list.item(i).text() for i in range(w.extra_list.count())]
    assert len(extra) == 2 and any("003 - B5" in e for e in extra) and any("file la" in e for e in extra)
    assert not w.extra_list.isHidden() or not w.isVisible()            # (cửa sổ chưa show: chỉ kiểm tra có dòng)
    assert "2" in w.legend.text() and "1" in w.legend.text()
    # thêm B5 vào danh sách -> không còn là "chỉ có trong PLAY"
    w.insert_tracks([by["B5"].id], w.list.count())
    extra = [w.extra_list.item(i).text() for i in range(w.extra_list.count())]
    assert len(extra) == 1 and "file la" in extra[0]
    assert sorted((p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in (usb / "PLAY").iterdir()) == before   # PLAY không bị đổi
    # PLAY xuất bằng bản cũ (không danh mục): vẫn đánh dấu được và KHÔNG ghi danh mục
    (usb / "PLAY" / manifest.MANIFEST).unlink()
    w.refresh_play_state()
    assert "✓" in w.list.item(0).text()
    assert not (usb / "PLAY" / manifest.MANIFEST).exists()
    # USB không có PLAY: không đánh dấu gì
    import shutil
    shutil.rmtree(usb / "PLAY")
    w.refresh_play_state()
    assert "✓" not in w.list.item(0).text() and "＋" not in w.list.item(0).text() and w.extra_list.count() == 0
    w.close()
