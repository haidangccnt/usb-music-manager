from __future__ import annotations

import threading
import traceback

from PySide6.QtCore import QThread, Signal


class Worker(QThread):
    """Chạy một hàm nền: fn(progress, cancel_event) -> kết quả."""
    progress = Signal(int, int, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn
        self.cancel_event = threading.Event()

    def cancel(self):
        self.cancel_event.set()

    def _progress(self, d, t, msg):
        self.progress.emit(int(d), int(t), str(msg))

    def run(self):
        try:
            res = self.fn(self._progress, self.cancel_event)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self.failed.emit(str(e) or e.__class__.__name__)
            return
        self.done.emit(res)
