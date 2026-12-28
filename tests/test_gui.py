import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QMimeData, QPoint, Qt, QByteArray
from PySide6.QtWidgets import QApplication

from helpers import make_archive, make_wav
from usbmm import scanner
from usbmm.db import Database
from usbmm.ui.models import MIME

SHOT = os.environ.get("USBMM_SHOT")


@pytest.fixture(scope="module")
def app():
    from usbmm.ui.theme import QSS
    a = QApplication.instance() or QApplication([])
    a.setStyle("Fusion")
    a.setStyleSheet(QSS)
    return a


def build(tmp_path):
    src = tmp_path / "Nhạc Việt"
    names = ["Em của ngày hôm qua", "Nơi này có anh", "Lạc trôi", "Chúng ta của hiện tại", "Hãy trao cho anh"]
    for i, n in enumerate(names):
        make_wav(src / f"{n}.wav", 200 + i * 20, title=n, artist="Sơn Tùng M-TP")
    z = tmp_path / "z"
    make_wav(z / "Đêm Sài Gòn.wav", 180, title="Đêm Sài Gòn", artist="Hồng Nhung")
    make_archive(tmp_path / "Bolero.7z", z)
    db = Database(tmp_path / "lib.db")
    scanner.scan_source(db, db.add_source(str(src), "folder"))
    scanner.scan_source(db, db.add_source(str(tmp_path / "Bolero.7z"), "archive"))
    return db


def test_gui_flow(app, tmp_path):
    from usbmm.ui.main_window import MainWindow
    db = build(tmp_path)
    w = MainWindow(db)
    w.show()
    assert w.model.rowCount() == 6
    # tìm không dấu
    w.search.setText("DEM SAI GON")
    w._debounce.stop()
    w.refresh_library()
    assert w.model.rowCount() == 1
    w.search.setText("")
    w.refresh_library()
    # thêm bài bằng "kéo thả" (mime) theo thứ tự tùy ý
    titles = {w.model.track_at(r).shown_title: w.model.track_at(r).id for r in range(w.model.rowCount())}
    order = ["Lạc trôi", "Đêm Sài Gòn", "Em của ngày hôm qua", "Nơi này có anh"]
    w.insert_tracks([titles[t] for t in order], 0)
    assert w.list.count() == 4
    assert [w.tcache[i].shown_title for i in w.current_ids()] == order
    # chèn vào giữa
    w.insert_tracks([titles["Hãy trao cho anh"]], 1)
    assert [w.tcache[i].shown_title for i in w.current_ids()][1] == "Hãy trao cho anh"
    w.insert_tracks([titles["Chúng ta của hiện tại"]], w.list.count())
    cur = [w.tcache[i].shown_title for i in w.current_ids()]
    assert cur == ["Lạc trôi", "Hãy trao cho anh", "Đêm Sài Gòn", "Em của ngày hôm qua", "Nơi này có anh", "Chúng ta của hiện tại"]
    # di chuyển nhiều bài, giữ thứ tự tương đối
    w.list.clearSelection()
    for r in (2, 4):
        w.list.item(r).setSelected(True)
    w.move("top")
    cur = [w.tcache[i].shown_title for i in w.current_ids()]
    assert cur[:2] == ["Đêm Sài Gòn", "Nơi này có anh"]
    w.move("down")
    cur = [w.tcache[i].shown_title for i in w.current_ids()]
    assert cur[1] == "Đêm Sài Gòn" and cur[2] == "Nơi này có anh"
    w.move("bottom")
    cur = [w.tcache[i].shown_title for i in w.current_ids()]
    assert cur[-2:] == ["Đêm Sài Gòn", "Nơi này có anh"]
    w.move("up")
    cur2 = [w.tcache[i].shown_title for i in w.current_ids()]
    assert cur2[-3:-1] == ["Đêm Sài Gòn", "Nơi này có anh"]
    # kéo thả nội bộ để đổi thứ tự (giả lập qua model)
    # xóa
    w.list.clearSelection()
    w.list.item(0).setSelected(True)
    removed = w.tcache[w.current_ids()[0]].shown_title
    w.remove_selected()
    assert removed not in [w.tcache[i].shown_title for i in w.current_ids()]
    final = [w.tcache[i].shown_title for i in w.current_ids()]
    # lưu tự động & mở lại
    w.pl_new.__func__  # tồn tại
    w.close()
    db.close()
    db2 = Database(tmp_path / "lib.db")
    w2 = MainWindow(db2)
    assert [w2.tcache[i].shown_title for i in w2.current_ids()] == final
    # nhiều danh sách độc lập
    w2._create("Danh sách tiệc", w2.current_ids()[:2])
    assert w2.pl_combo.count() == 2 and w2.list.count() == 2
    w2.pl_combo.setCurrentIndex(0)
    assert w2.list.count() == len(final)
    if SHOT:
        w2.resize(1360, 820)
        w2.show()
        app.processEvents()
        w2.grab().save(SHOT)
    w2.close()


def test_export_dialog_default_drive_is_app_drive(app, tmp_path, monkeypatch):
    from usbmm import exporter
    from usbmm.ui.dialogs import ExportDialog
    from usbmm.ui import dialogs
    from usbmm.ui.main_window import MainWindow
    db = build(tmp_path)
    w = MainWindow(db)
    fake = [exporter.DriveInfo("E:\\", "NHAC", "FAT32", "usb", 10 ** 10, 9 * 10 ** 9),
            exporter.DriveInfo("F:\\", "KHAC", "exFAT", "usb", 10 ** 10, 9 * 10 ** 9)]
    monkeypatch.setattr(exporter, "list_drives", lambda: fake)
    monkeypatch.setattr(dialogs, "app_dir", lambda: __import__("pathlib").Path("F:\\USBMusicManager"))
    d = ExportDialog(w, db.tracks_by_ids([t.id for t in db.search("")][:3]))
    assert d.current_root() == __import__("pathlib").Path("F:\\")      # ổ chứa phần mềm được chọn sẵn
    d.drive.setCurrentIndex(0)                                          # người dùng vẫn đổi được
    assert d.current_root() == __import__("pathlib").Path("E:\\")
    monkeypatch.setattr(dialogs, "app_dir", lambda: __import__("pathlib").Path("D:\\x"))
    d2 = ExportDialog(w, db.tracks_by_ids([t.id for t in db.search("")][:3]))
    assert d2.current_root() == __import__("pathlib").Path("E:\\")     # không thì chọn USB đầu tiên
