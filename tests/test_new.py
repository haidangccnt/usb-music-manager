import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from helpers import make_archive, make_wav
from usbmm import autoscan, scanner
from usbmm.db import Database


def test_find_archives_on_usb(tmp_path):
    usb = tmp_path / "USB"
    app = usb / "USBMusicManager"
    app.mkdir(parents=True)
    (app / "tools.zip").write_bytes(b"x")                  # nằm trong thư mục phần mềm: bỏ qua
    (usb / "Nhac").mkdir()
    (usb / "Nhac" / "a.zip").write_bytes(b"x")
    (usb / "Nhac" / "b.7z").write_bytes(b"x")
    (usb / "Nhac" / "c.part1.rar").write_bytes(b"x")
    (usb / "Nhac" / "c.part2.rar").write_bytes(b"x")       # phần phụ: bỏ qua
    (usb / "Nhac" / "d.7z.001").write_bytes(b"x")
    (usb / "Nhac" / "d.7z.002").write_bytes(b"x")
    (usb / "Nhac" / "bai.mp3").write_bytes(b"x")
    (usb / "$RECYCLE.BIN").mkdir()
    (usb / "$RECYCLE.BIN" / "z.zip").write_bytes(b"x")
    deep = usb / "1" / "2" / "3" / "4" / "5"
    deep.mkdir(parents=True)
    (deep / "xa.zip").write_bytes(b"x")                     # quá sâu
    names = sorted(p.name for p in autoscan.find_archives(usb, [app]))
    assert names == ["a.zip", "b.7z", "c.part1.rar", "d.7z.001"]


def test_find_music_folders_on_usb(tmp_path):
    usb = tmp_path / "USB"
    app = usb / "USBMusicManager"
    (app).mkdir(parents=True)
    (app / "x.mp3").write_bytes(b"x")                                  # thư mục phần mềm: bỏ qua
    for d in ("Bolero", "Nhac/Pop", "Nhac/Pop/Sub", "PLAY", "PLAY.__tmp", "$RECYCLE.BIN", "Trong"):
        (usb / d).mkdir(parents=True, exist_ok=True)
    for f in ("Bolero/a.mp3", "Nhac/Pop/b.flac", "Nhac/Pop/Sub/c.mp3", "PLAY/001 - a.mp3", "PLAY.__tmp/1.mp3",
              "$RECYCLE.BIN/z.mp3", "Trong/ghi chu.txt"):
        (usb / f).write_bytes(b"x")
    (usb / "loose.mp3").write_bytes(b"x")                               # file lẻ ở gốc USB: không lấy gốc làm nguồn
    got = sorted(str(p.relative_to(usb)).replace("\\", "/") for p in autoscan.find_folders(usb, [app]))
    assert got == ["Bolero", "Nhac/Pop"]          # Pop/Sub nằm trong Pop; PLAY và thư mục phần mềm bị loại


def test_candidates_and_declined(db, tmp_path):
    a, b = tmp_path / "a.zip", tmp_path / "b.zip"
    for p in (a, b):
        p.write_bytes(b"x")
    db.add_source(str(a), "archive")
    assert autoscan.new_candidates(db, [a, b]) == [b]      # a đã có trong thư viện
    autoscan.add_declined(db, [b])
    assert autoscan.new_candidates(db, [a, b]) == []


def test_remap_when_drive_letter_changes(db, tmp_path):
    new_root = tmp_path / "F"
    (new_root / "Nhac").mkdir(parents=True)
    (new_root / "Nhac" / "a.zip").write_bytes(b"x")
    db.set_setting("usb_root_prev", str(tmp_path / "E"))
    sid = db.add_source(str(tmp_path / "E" / "Nhac" / "a.zip"), "archive")
    # root giả lập kết thúc bằng dấu phân cách như "F:\\"
    n = autoscan.remap_sources(db, new_root)
    assert n == 1
    assert Path(db.get_source(sid)["path"]) == new_root / "Nhac" / "a.zip"
    assert db.get_setting("usb_root_prev") == str(new_root)


@pytest.fixture(scope="module")
def app():
    from usbmm.ui.theme import QSS
    a = QApplication.instance() or QApplication([])
    a.setStyle("Fusion")
    a.setStyleSheet(QSS)
    return a


def test_folder_tree_and_drag_whole_folder(app, tmp_path):
    from usbmm.ui.main_window import MainWindow
    from usbmm.ui.models import MIME
    src = tmp_path / "Nhạc"
    for n in ("Bài 10", "Bài 2", "Bài 1"):
        make_wav(src / "Bolero" / f"{n}.wav", 0.2, title=n)
    make_wav(src / "Bolero" / "Nhạc con" / "Sâu.wav", 0.2, title="Sâu")
    make_wav(src / "Pop" / "P1.wav", 0.2, title="P1")
    make_wav(src / "Pop" / "P2.wav", 0.2, title="P2")
    z = tmp_path / "zb"
    make_wav(z / "Rock" / "R1.wav", 0.2, title="R1")
    make_archive(tmp_path / "Z.7z", z)
    db = Database(tmp_path / "lib.db")
    scanner.scan_source(db, db.add_source(str(src), "folder"))
    scanner.scan_source(db, db.add_source(str(tmp_path / "Z.7z"), "archive"))
    w = MainWindow(db)
    root = w.tree.topLevelItem(0)
    assert root.childCount() == 2
    nsrc = root.child(0)
    assert nsrc.text(0).endswith("(6)")
    folders = {nsrc.child(i).text(0): nsrc.child(i) for i in range(nsrc.childCount())}
    assert any("Bolero" in k and "(4)" in k for k in folders)
    bolero = next(v for k, v in folders.items() if "Bolero" in k)
    assert bolero.childCount() == 1                         # thư mục con "Con"
    # chọn thư mục thì bảng chỉ hiện bài của thư mục đó (gồm cả thư mục con)
    w.tree.setCurrentItem(bolero)
    assert sorted(t.shown_title for t in w.model.rows) == ["Bài 1", "Bài 10", "Bài 2", "Sâu"]
    # kéo cả thư mục: mime chứa toàn bộ bài theo thứ tự tự nhiên (Bài 2 trước Bài 10)
    md = w.tree.mimeData([bolero])
    ids = json.loads(bytes(md.data(MIME)).decode())
    assert [w.tcache[i].shown_title for i in ids] == ["Bài 1", "Bài 2", "Bài 10", "Sâu"]
    # thả vào Danh sách xuất
    w.insert_tracks(ids, 0)
    assert [w.tcache[i].shown_title for i in w.current_ids()] == ["Bài 1", "Bài 2", "Bài 10", "Sâu"]
    # nhấp đúp vào nguồn là thêm cả nguồn; nguồn file nén cũng có cây thư mục
    arch = root.child(1)
    assert arch.child(0).text(0).startswith("📂 Rock")
    w.add_node(arch.child(0))
    assert [w.tcache[i].shown_title for i in w.current_ids()][-1] == "R1"
    # kéo nhiều thư mục cùng lúc, không trùng bài
    md = w.tree.mimeData([bolero, nsrc])
    ids = json.loads(bytes(md.data(MIME)).decode())
    assert len(ids) == len(set(ids)) == 6
    # tìm kiếm kết hợp với thư mục đang chọn
    w.search.setText("sau")
    w.refresh_library()
    assert [t.shown_title for t in w.model.rows] == ["Sâu"]
    # thư mục có ký tự đặc biệt của LIKE
    make_wav(src / "100%_Hit [x]" / "h.wav", 0.2, title="H")
    scanner.scan_source(db, 1)
    w.refresh_all()
    nsrc = w.tree.topLevelItem(0).child(0)
    node = next(nsrc.child(i) for i in range(nsrc.childCount()) if "100%_Hit" in nsrc.child(i).text(0))
    assert [w.tcache[i].shown_title for i in w.tree.ids_for_node(*node.data(0, 0x100))] == ["H"]



def test_open_from_usb_fills_library_automatically(app, tmp_path, monkeypatch):
    """Mở phần mềm từ USB: tự thấy thư mục + file nén trong thư viện, không hỏi gì; gỡ nguồn rồi mở lại không bị thêm lại."""
    import time
    from usbmm.ui import main_window as mw
    usb = tmp_path / "USB"
    appdir = usb / "USBMusicManager"
    appdir.mkdir(parents=True)
    make_wav(usb / "Bolero" / "Đêm Sài Gòn.wav", 0.2, title="Đêm Sài Gòn")
    make_wav(usb / "PLAY" / "001 - cu.wav", 0.2)                      # kết quả xuất cũ: không được lấy làm nguồn
    z = tmp_path / "zb"
    make_wav(z / "Lạc trôi.wav", 0.2, title="Lạc trôi")
    (usb / "Kho").mkdir()
    make_archive(usb / "Kho" / "Tuyen tap.7z", z)
    monkeypatch.setattr(autoscan, "app_usb_root", lambda: usb)
    monkeypatch.setattr(mw, "app_dir", lambda: appdir)
    db = Database(tmp_path / "lib.db")
    w = mw.MainWindow(db, autostart=True)

    def pump(seconds, until=None):
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            time.sleep(0.05)
            if until and until():
                break
        app.processEvents()

    pump(15, lambda: w.scan_worker is None and getattr(w, "_auto_worker", None) is None and db.count_tracks() >= 2)
    assert sorted(t.shown_title for t in w.model.rows) == ["Lạc trôi", "Đêm Sài Gòn"]
    top = w.tree.topLevelItem(0)
    assert top.childCount() == 2
    # gỡ một nguồn rồi mở lại: không bị tự thêm lại
    sid = next(s["id"] for s in db.list_sources() if s["path"].endswith("Bolero"))
    w.remove_source(sid)
    w.close()
    w2 = mw.MainWindow(db, autostart=True)
    pump(3)
    assert [Path(s["path"]).name for s in db.list_sources()] == ["Tuyen tap.7z"]


def test_usb_status_label_cleared_when_nothing_new(app, tmp_path, monkeypatch):
    """Lỗi người dùng gặp: USB đã có nguồn trong thư viện -> dòng 'Đang tìm nhạc trên USB…' không được kẹt mãi."""
    import time
    from usbmm.ui import main_window as mw
    usb = tmp_path / "USB"
    appdir = usb / "USBMusicManager"
    appdir.mkdir(parents=True)
    z = tmp_path / "zb"
    z.mkdir()
    (z / "ghi chu.txt").write_text("khong co nhac")
    make_archive(usb / "USB.7z", z)                      # file nén không có bài nhạc nào
    monkeypatch.setattr(autoscan, "app_usb_root", lambda: usb)
    monkeypatch.setattr(mw, "app_dir", lambda: appdir)
    db = Database(tmp_path / "lib.db")
    db.add_source(str(usb / "USB.7z"), "archive")        # đã có sẵn trong thư viện
    w = mw.MainWindow(db, autostart=True)
    end = time.time() + 15
    while time.time() < end and (getattr(w, "_auto_worker", 1) is not None or w.scan_worker is not None):
        app.processEvents()
        time.sleep(0.05)
    app.processEvents()
    assert "Đang tìm" not in w.sb_label.text()          # không kẹt ở dòng cũ
    assert w.db.list_sources()[0]["status"] == "ok"      # nguồn chưa quét xong lần trước đã được quét tiếp
    assert "không có bài nhạc" in w.tree.topLevelItem(0).child(0).text(0)


def test_usb_find_phase_shows_progress_bar_and_can_cancel(app, tmp_path, monkeypatch):
    import threading, time
    from usbmm.ui import main_window as mw
    usb = tmp_path / "USB"
    appdir = usb / "USBMusicManager"
    appdir.mkdir(parents=True)
    make_wav(usb / "Nhac" / "a.wav", 0.2)
    gate = threading.Event()
    real = autoscan.find_archives

    def slow(root, skip=(), **kw):
        gate.wait(10)                        # giả lập USB dò chậm
        return real(root, skip, **kw)
    monkeypatch.setattr(autoscan, "find_archives", slow)
    monkeypatch.setattr(autoscan, "app_usb_root", lambda: usb)
    monkeypatch.setattr(mw, "app_dir", lambda: appdir)
    db = Database(tmp_path / "lib.db")
    w = mw.MainWindow(db, autostart=True)
    w.show()
    end = time.time() + 5
    while time.time() < end and getattr(w, "_auto_worker", None) is None:
        app.processEvents(); time.sleep(0.02)
    assert w.sb_bar.isVisible() and w.sb_cancel.isVisible()      # có thanh tiến độ + nút Hủy khi đang dò
    assert w.sb_bar.maximum() == 0                                # dạng chạy qua lại
    w.cancel_scan()
    gate.set()
    end = time.time() + 10
    while time.time() < end and getattr(w, "_auto_worker", None) is not None:
        app.processEvents(); time.sleep(0.02)
    app.processEvents()
    assert not w.sb_bar.isVisible() and not w.sb_cancel.isVisible()
    assert db.list_sources() == []                                # hủy thì không tự thêm nguồn nào
    assert "hủy" in w.sb_label.text().lower()
    w.close()


def test_archive_scan_lists_tracks_first_then_reads_tags_resumable(tmp_path):
    z = tmp_path / "z"
    make_wav(z / "Album" / "01 file.wav", 0.2, title="Tên Trong Tag")
    make_wav(z / "Album" / "02 file.wav", 0.2, title="Tag Hai")
    make_archive(tmp_path / "A.7z", z)
    db = Database(tmp_path / "lib.db")
    sid = db.add_source(str(tmp_path / "A.7z"), "archive")
    import threading
    cancel = threading.Event()
    seen = []

    def prog(d, t, msg):
        seen.append(msg)
        if msg == "__listed__":
            cancel.set()                       # hủy ngay sau bước ghi nhanh
    r = scanner.scan_source(db, sid, progress=prog, cancel=cancel)
    assert "__listed__" in seen and r.cancelled
    rows = sorted(t.shown_title for t in db.search("", None, ""))
    assert rows == ["01 file", "02 file"]      # đã có bài dùng được, tên lấy từ tên file
    assert db.get_source(sid)["status"] == "partial"
    # quét lại: đọc tiếp tag, không đếm bài hai lần
    r2 = scanner.scan_source(db, sid)
    assert sorted(t.shown_title for t in db.search("", None, "")) == ["Tag Hai", "Tên Trong Tag"]
    assert db.count_tracks() == 2 and db.get_source(sid)["status"] == "ok"


def test_name_column_is_wide_enough(app, tmp_path):
    from usbmm.ui.main_window import MainWindow
    w = MainWindow(Database(tmp_path / "lib.db"))
    w.resize(1100, 700)
    w.show()
    for _ in range(5):
        app.processEvents()
    h = w.table.horizontalHeader()
    assert h.sectionSize(0) >= 220, h.sectionSize(0)
    assert w.table.isColumnHidden(2)           # Album ẩn mặc định
    w.close()


def test_tree_double_click_does_not_add_songs(app, tmp_path):
    from usbmm.ui.main_window import MainWindow
    src = tmp_path / "S"
    make_wav(src / "A" / "a.wav", 0.2)
    make_wav(src / "B" / "b.wav", 0.2)
    db = Database(tmp_path / "lib.db")
    scanner.scan_source(db, db.add_source(str(src), "folder"))
    w = MainWindow(db)
    node = w.tree.topLevelItem(0).child(0).child(0)
    w.tree.itemDoubleClicked.emit(node, 0)                 # nhấp đúp để mở thư mục
    assert w.list.count() == 0                              # không được tự thêm bài
    w.add_node(node)                                        # thêm chủ động (kéo thả / chuột phải)
    assert w.list.count() == 1


def test_export_not_blocked_by_background_tag_reading(app, tmp_path, monkeypatch):
    from usbmm.ui import main_window as mw
    src = tmp_path / "S"
    make_wav(src / "a.wav", 0.2)
    db = Database(tmp_path / "lib.db")
    scanner.scan_source(db, db.add_source(str(src), "folder"))
    w = mw.MainWindow(db)
    w.insert_tracks([t.id for t in db.search("")], 0)

    class FakeScan:
        cancelled = False
        def cancel(self): self.cancelled = True
        def wait(self, ms): w.scan_worker = None          # luồng quét dừng sau khi bị hủy
    fake = FakeScan()
    w.scan_worker = fake
    opened = []
    monkeypatch.setattr(mw, "ExportDialog", lambda win, tracks: type("D", (), {"exec": lambda s: opened.append(len(tracks))})())
    w.export_dialog()
    assert fake.cancelled and opened == [1]                # đã tạm dừng đọc chi tiết và mở hộp thoại xuất


def test_exported_dialog_lists_play_folder_in_order(app, tmp_path, monkeypatch):
    from usbmm.ui import dialogs
    db = Database(tmp_path / "lib.db")
    usb = tmp_path / "USB"
    (usb / "PLAY").mkdir(parents=True)
    for n in ("002 - B.mp3", "001 - A.mp3", "010 - C.mp3"):
        (usb / "PLAY" / n).write_bytes(b"x" * 100)
    (usb / "PLAY" / ".usbmm_staging").write_text("x")           # file ẩn của phần mềm: không hiện
    from usbmm.ui.main_window import MainWindow
    monkeypatch.setattr(dialogs.exporter, "list_drives", lambda: [])
    d = dialogs.ExportedDialog(MainWindow(db), usb, "PLAY")
    items = [d.lst.item(i).text().split("  ")[0] for i in range(d.lst.count())]
    assert items == ["001 - A.mp3", "002 - B.mp3", "010 - C.mp3"]
    assert "3 file" in d.summary.text()
    d.folder.setText("KHONG_CO")
    d.reload()
    assert d.lst.count() == 0 and "Chưa có thư mục" in d.summary.text()
