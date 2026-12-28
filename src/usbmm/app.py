from __future__ import annotations

import shutil
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from . import APP_NAME
from .db import Database
from .paths import data_dir, tmp_dir


def selftest() -> int:
    """Kiểm tra nhanh bản đóng gói: ghi kết quả vào Data/selftest.txt."""
    import tempfile
    from pathlib import Path
    from . import archive
    from .paths import find_7z, is_frozen
    lines = [f"frozen={is_frozen()}", f"data={data_dir()}", f"7z={find_7z()}"]
    ok = True
    try:
        import mutagen  # noqa: F401
        from PySide6.QtMultimedia import QMediaPlayer  # noqa: F401
        tmp = Path(tempfile.mkdtemp())
        (tmp / "a").mkdir()
        (tmp / "a" / "Bài thử.mp3").write_bytes(b"x" * 100)
        z = tmp / "t.zip"
        import subprocess
        subprocess.run([str(find_7z()), "a", "-tzip", "-bd", str(z), str(tmp / "a" / "*")], check=True,
                       capture_output=True, creationflags=archive.CREATE_NO_WINDOW)
        ents, _ = archive.list_entries(z)
        lines.append("entries=" + repr([e.path for e in ents]))
        out = tmp / "out"
        res = archive.extract(z, [ents[0].path], out)
        lines.append("extract=" + repr(res))
        ok = ents[0].path == "Bài thử.mp3" and res[ents[0].path] is None
    except Exception as e:  # noqa: BLE001
        lines.append("ERROR " + repr(e))
        ok = False
    lines.append("RESULT=" + ("OK" if ok else "FAIL"))
    (data_dir() / "selftest.txt").write_text("\n".join(lines), encoding="utf-8")
    return 0 if ok else 1


def main(argv=None) -> int:
    if "--selftest" in (argv or sys.argv):
        return selftest()
    app = QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    from .ui.theme import QSS
    app.setStyleSheet(QSS)
    # dọn thư mục tạm còn sót lại do lần chạy trước bị tắt đột ngột
    for p in tmp_dir().iterdir():
        shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
    try:
        db = Database(data_dir() / "library.db")
    except Exception as e:  # noqa: BLE001
        QMessageBox.critical(None, APP_NAME, f"Không mở được cơ sở dữ liệu:\n{e}")
        return 1
    from .ui.main_window import MainWindow
    w = MainWindow(db, autostart=True)
    w.show()
    return app.exec()
