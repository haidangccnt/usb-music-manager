from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QListWidget, QMessageBox, QProgressBar, QPushButton, QRadioButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QAbstractItemView)

from .. import exporter, update
from ..paths import app_dir, tmp_dir
from ..provider import Provider
from ..textutil import fmt_duration, fmt_size
from .workers import Worker

STATUS_VI = {"new": "Chưa quét", "ok": "Sẵn sàng", "missing": "⚠ Thiếu nguồn", "partial": "⚠ Quét chưa xong",
             "password": "🔒 Cần mật khẩu", "error": "⚠ Lỗi"}


class SourcesDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Nguồn nhạc")
        self.resize(900, 440)
        lay = QVBoxLayout(self)
        hint = QLabel("Phần mềm chỉ ĐỌC các nguồn này. Gỡ nguồn chỉ xóa khỏi thư viện của phần mềm, "
                      "file nhạc gốc không bao giờ bị xóa hay sửa.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Nguồn", "Loại", "Số bài", "Trạng thái", "Đường dẫn"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 220)
        self.table.setColumnWidth(3, 200)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        for text, fn, tip in [
            ("＋ File nén…", self.add_archives, "Thêm file ZIP / RAR / 7Z (chọn được nhiều file)"),
            ("＋ Thư mục…", self.add_folder, "Thêm thư mục nhạc thông thường"),
            ("⟳ Quét lại", self.rescan, "Quét lại nguồn đang chọn (chỉ đọc thêm bài mới)"),
            ("📍 Chỉ định lại đường dẫn…", self.relocate, "Khi nguồn đã được di chuyển sang chỗ khác"),
            ("✕ Gỡ khỏi thư viện", self.remove, "Không xóa file gốc"),
        ]:
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        close = QPushButton("Đóng")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)
        self.refresh()

    def refresh(self):
        rows = self.win.db.list_sources()
        self.table.setRowCount(len(rows))
        self.ids = []
        for i, s in enumerate(rows):
            self.ids.append(s["id"])
            st = STATUS_VI.get(s["status"], s["status"])
            if s["message"] and s["status"] in ("ok", "error", "missing", "partial"):
                st += " — " + s["message"]
            vals = [Path(s["path"]).name or s["path"], "Thư mục" if s["kind"] == "folder" else "File nén",
                    str(s["n"]), st, s["path"]]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setToolTip(v)
                self.table.setItem(i, c, it)

    def _sel(self):
        r = self.table.currentRow()
        return self.ids[r] if 0 <= r < len(self.ids) else None

    def add_archives(self):
        if self.win.add_archives_dialog():
            self.accept()

    def add_folder(self):
        if self.win.add_folder_dialog():
            self.accept()

    def rescan(self):
        sid = self._sel()
        if sid:
            self.win.start_scan([sid], force=True)
            self.accept()

    def relocate(self):
        sid = self._sel()
        if not sid:
            return
        src = self.win.db.get_source(sid)
        if src["kind"] == "folder":
            p = QFileDialog.getExistingDirectory(self, "Chọn vị trí mới của thư mục")
        else:
            p, _ = QFileDialog.getOpenFileName(self, "Chọn vị trí mới của file nén", "", "File nén (*.zip *.rar *.7z *.001);;Tất cả (*.*)")
        if p:
            self.win.relocate_source(sid, p)
            self.accept()

    def remove(self):
        sid = self._sel()
        if not sid:
            return
        s = self.win.db.get_source(sid)
        if QMessageBox.question(
                self, "Gỡ nguồn",
                f"Gỡ «{Path(s['path']).name}» khỏi thư viện?\n\nFile gốc KHÔNG bị xóa. Các bài của nguồn này sẽ bị "
                "bỏ khỏi mọi danh sách đã lưu.") == QMessageBox.Yes:
            self.win.remove_source(sid)
            self.refresh()


class AutoSourcesDialog(QDialog):
    """Gợi ý thêm các file nén tìm thấy trên USB chứa phần mềm."""

    def __init__(self, parent, root, paths):
        super().__init__(parent)
        self.setWindowTitle("Tìm thấy file nén trên USB")
        self.resize(640, 420)
        self.paths = paths
        lay = QVBoxLayout(self)
        l = QLabel(f"Tìm thấy {len(paths)} file nén chưa có trong thư viện trên USB chứa phần mềm ({root}).\n"
                   "Chọn những file muốn thêm làm nguồn nhạc (chỉ đọc, file gốc không bị thay đổi):")
        l.setWordWrap(True)
        lay.addWidget(l)
        self.lst = QListWidget()
        from PySide6.QtWidgets import QListWidgetItem
        for p in paths:
            it = QListWidgetItem(str(p.relative_to(root)) if str(p).startswith(str(root)) else str(p))
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked)
            self.lst.addItem(it)
        lay.addWidget(self.lst, 1)
        self.never = QCheckBox("Đừng hỏi lại về những file không được chọn")
        self.never.setChecked(True)
        lay.addWidget(self.never)
        row = QHBoxLayout()
        row.addStretch(1)
        b0 = QPushButton("Không thêm")
        b0.clicked.connect(self.reject)
        b1 = QPushButton("Thêm các file đã chọn")
        b1.setObjectName("primary")
        b1.clicked.connect(self.accept)
        row.addWidget(b0)
        row.addWidget(b1)
        lay.addLayout(row)

    def chosen(self):
        return [p for i, p in enumerate(self.paths) if self.lst.item(i).checkState() == Qt.Checked]

    def unchosen(self):
        return [p for i, p in enumerate(self.paths) if self.lst.item(i).checkState() != Qt.Checked]


class ExportDialog(QDialog):
    def __init__(self, win, tracks):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Xuất ra USB")
        self.resize(760, 640)
        self.tracks = tracks
        self.exportable, self.skipped = exporter.classify(tracks)
        self.worker = None
        self.custom_root: Path | None = None
        self.drives: list = []

        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        t = QLabel("Xuất danh sách ra USB")
        t.setObjectName("title")
        lay.addWidget(t)

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Thiết bị đích:"))
        self.drive = QComboBox()
        self.drive.setMinimumWidth(360)
        self.drive.currentIndexChanged.connect(self.update_preview)
        r1.addWidget(self.drive, 1)
        b = QPushButton("⟳")
        b.setObjectName("icon")
        b.setToolTip("Quét lại các USB đang cắm")
        b.clicked.connect(lambda: self.refresh_drives())
        r1.addWidget(b)
        b2 = QPushButton("Chọn thư mục khác…")
        b2.clicked.connect(self.browse)
        r1.addWidget(b2)
        lay.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Tên thư mục trên USB:"))
        self.folder = QLineEdit("PLAY")
        self.folder.setMaximumWidth(160)
        self.folder.textChanged.connect(self.update_preview)
        r2.addWidget(self.folder)
        self.ascii = QCheckBox("Bỏ dấu tiếng Việt trong tên file (loa cũ hiển thị tốt hơn)")
        self.ascii.setChecked(True)
        self.ascii.stateChanged.connect(self.update_preview)
        r2.addWidget(self.ascii)
        r2.addStretch(1)
        lay.addLayout(r2)

        # Cách xuất: chỉ hiện khi thư mục đích đã có bản xuất do phần mềm tạo
        self.plan = None
        self.mode_box = QFrame()
        mb = QVBoxLayout(self.mode_box)
        mb.setContentsMargins(0, 0, 0, 0)
        mb.setSpacing(4)
        self.mode_fast = QRadioButton("⚡ Cập nhật nhanh: chỉ chép bài mới, bỏ bài đã xóa khỏi danh sách, đánh số lại")
        self.mode_full = QRadioButton("Xuất lại toàn bộ (chậm hơn, nhưng thứ tự ghi trên USB luôn đúng thứ tự danh sách)")
        self.mode_fast.setChecked(True)
        self.mode_fast.toggled.connect(self.update_preview)
        self.mode_info = QLabel()
        self.mode_info.setWordWrap(True)
        self.mode_info.setTextFormat(Qt.RichText)
        mb.addWidget(self.mode_fast)
        mb.addWidget(self.mode_full)
        mb.addWidget(self.mode_info)
        self.mode_box.setVisible(False)
        lay.addWidget(self.mode_box)

        self.summary = QLabel()
        self.summary.setObjectName("muted")
        lay.addWidget(self.summary)
        lay.addWidget(QLabel("Thiết bị sẽ thấy thư mục và các file theo đúng thứ tự này:"))
        self.preview = QListWidget()
        self.preview.setAlternatingRowColors(True)
        lay.addWidget(self.preview, 1)
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        self.msg.setTextFormat(Qt.RichText)
        lay.addWidget(self.msg)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        lay.addWidget(self.bar)
        self.status = QLabel()
        self.status.setObjectName("hint")
        lay.addWidget(self.status)
        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_cancel = QPushButton("Đóng")
        self.btn_cancel.clicked.connect(self.on_cancel)
        self.btn_go = QPushButton("Xuất ra USB")
        self.btn_go.setObjectName("primary")
        self.btn_go.clicked.connect(self.start)
        row.addWidget(self.btn_cancel)
        row.addWidget(self.btn_go)
        lay.addLayout(row)
        self.refresh_drives(initial=True)

    # ---- chọn thiết bị
    def refresh_drives(self, initial=False):
        keep = self.current_root()
        self.drive.blockSignals(True)
        self.drive.clear()
        self.drives = exporter.list_drives()
        for d in self.drives:
            kind = "USB" if d.kind == "usb" else "Ổ đĩa ngoài/cố định"
            label = d.label or "Không tên"
            self.drive.addItem(f"{d.letter}  {label}  ·  {d.fs}  ·  {fmt_size(d.free)} trống / {fmt_size(d.total)}  ·  {kind}",
                               d.root)
        if self.custom_root:
            self.drive.addItem(f"Thư mục: {self.custom_root}", str(self.custom_root))
        if not self.drive.count():
            self.drive.addItem("(Chưa thấy USB nào — hãy cắm USB rồi bấm ⟳)", "")
        # Mặc định: ổ chứa chính phần mềm (khi chạy từ USB); nếu không thì giữ lựa chọn cũ / USB đầu tiên.
        want = None
        if initial:
            app_root = Path(app_dir()).anchor.upper()
            for i in range(self.drive.count()):
                if (self.drive.itemData(i) or "").upper() == app_root:
                    want = i
                    break
            if want is None:
                for i, d in enumerate(self.drives):
                    if d.kind == "usb":
                        want = i
                        break
        elif keep:
            for i in range(self.drive.count()):
                if self.drive.itemData(i) == str(keep):
                    want = i
        if want is not None:
            self.drive.setCurrentIndex(want)
        self.drive.blockSignals(False)
        self.update_preview()

    def browse(self):
        p = QFileDialog.getExistingDirectory(self, "Chọn ổ đĩa hoặc thư mục đích")
        if p:
            self.custom_root = Path(p)
            self.refresh_drives()
            self.drive.setCurrentIndex(self.drive.count() - 1)

    def current_root(self) -> Path | None:
        v = self.drive.currentData()
        return Path(v) if v else None

    def options(self) -> exporter.Options:
        return exporter.Options(folder=self.folder.text().strip(), ascii_names=self.ascii.isChecked())

    # ---- xem trước
    def update_preview(self, *_):
        if self.worker:
            return
        opts = self.options()
        n = len(self.exportable)
        width = max(3, len(str(n)))
        self.preview.clear()
        for i, t in enumerate(self.exportable, 1):
            self.preview.addItem(exporter.dest_name(i, width, t, opts))
        for t, why in self.skipped:
            self.preview.addItem(f"⚠ BỎ QUA: {t.shown_title} — {why}")
        dur = sum(t.duration for t in self.exportable)
        size = sum(t.size for t in self.exportable)
        self.summary.setText(f"{opts.folder or '…'}/ — {n} file · {fmt_duration(dur)} · {fmt_size(size)}")
        root = self.current_root()
        if root is None:
            self.msg.setText('<span style="color:#ff6b6b">Chưa chọn thiết bị đích.</span>')
            self.btn_go.setEnabled(False)
            return
        srcs = [s["path"] for s in self.win.db.list_sources()]
        self.plan = update.plan_update(self.exportable, root, opts) if self.exportable and opts.folder else None
        self.mode_box.setVisible(self.plan is not None)
        fast = self.plan is not None and self.mode_fast.isChecked()
        if self.plan is not None:
            p = self.plan
            info = (f"Giữ nguyên {len(p.reuse)} bài · thêm {len(p.new)} bài mới · bỏ {len(p.remove)} bài · "
                    f"đổi số thứ tự {p.renames} bài.")
            if p.unknown:
                info += f" ({len(p.unknown)} file lạ trong thư mục sẽ không bị đụng tới.)"
            if fast and not p.append_only:
                info += ('<br><span style="color:#f0b429">⚠ Có bài bị bỏ/chèn/đổi thứ tự: tên file vẫn đúng số thứ tự, '
                         'nhưng thứ tự ghi trên USB có thể không khớp. Loa phát theo thứ tự ghi (không theo tên) có thể '
                         'phát lệch; chọn «Xuất lại toàn bộ» nếu cần chắc chắn.</span>')
            elif fast:
                info += '<br><span style="color:#5fd38d">✔ Chỉ thêm vào cuối: thứ tự ghi trên USB vẫn đúng.</span>'
            self.mode_info.setText(info)
        chk = exporter.check_target(self.exportable, self.skipped, root, opts, srcs,
                                    only_new_size=self.plan.new_size if fast else None)
        lines = [f'<span style="color:#ff6b6b">✖ {e}</span>' for e in chk.errors]
        lines += [f'<span style="color:#f0b429">⚠ {w}</span>' for w in chk.warnings]
        if chk.fs:
            lines.append(f'<span style="color:#8b93a7">Hệ thống file: {chk.fs} · Trống: {fmt_size(chk.free)}</span>')
        self.msg.setText("<br>".join(lines))
        self.btn_go.setEnabled(not chk.errors)

    # ---- thực hiện
    def start(self):
        root = self.current_root()
        opts = self.options()
        ids = {t.source_id for t in self.exportable}
        if not self.win.ensure_passwords(ids):
            return
        if self.plan is not None and self.mode_fast.isChecked():
            p = self.plan
            if QMessageBox.question(self, "Cập nhật thư mục trên USB",
                                    f"Giữ nguyên {len(p.reuse)} bài, thêm {len(p.new)} bài mới, bỏ {len(p.remove)} bài, "
                                    f"đổi số thứ tự {p.renames} bài.\n\nTiếp tục?") != QMessageBox.Yes:
                return
            fast_job = True
        else:
            fast_job = False
        if not fast_job and (root / opts.folder).exists():
            if QMessageBox.question(self, "Thay thế thư mục",
                                    f"Thư mục «{opts.folder}» trên USB đã có. Nội dung cũ sẽ được thay thế bằng "
                                    "danh sách này sau khi xuất thành công (nếu lỗi, bản cũ vẫn giữ nguyên).\n\nTiếp tục?") != QMessageBox.Yes:
                return
        provider = Provider(tmp_dir(), self.win.passwords)
        ok, sk = self.exportable, self.skipped

        def job(progress, cancel):
            fn = update.update if fast_job else exporter.export
            return fn(ok, sk, root, opts, provider, progress, cancel)

        self.worker = Worker(job, self)
        self.worker.progress.connect(self.on_progress)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(lambda m: self.on_done(exporter.Result(status="failed", message=m)))
        for w in (self.drive, self.folder, self.ascii, self.btn_go):
            w.setEnabled(False)
        self.btn_cancel.setText("Hủy")
        self.bar.setVisible(True)
        self.bar.setRange(0, max(1, len(ok)))
        self.worker.start()

    def on_progress(self, d, t, msg):
        self.bar.setMaximum(max(1, t))
        self.bar.setValue(d)
        self.status.setText(f"{d}/{t} — {msg}")

    def on_done(self, res: exporter.Result):
        self.worker = None
        self.bar.setVisible(False)
        self.btn_cancel.setText("Đóng")
        for w in (self.drive, self.folder, self.ascii, self.btn_go):
            w.setEnabled(True)
        lines = [res.message]
        if res.failed:
            lines.append(f"\nKhông xuất được {len(res.failed)} bài:")
            lines += [f" • {t.shown_title}: {why}" for t, why in res.failed[:30]]
        if res.skipped:
            lines.append(f"\nBị bỏ qua {len(res.skipped)} bài (nguồn thiếu):")
            lines += [f" • {t.shown_title}: {why}" for t, why in res.skipped[:30]]
        lines += ["\n" + w for w in res.warnings]
        if res.status == "ok":
            lines.append(f"\nHoàn tất trong {res.seconds:.1f} giây. Hãy 'Eject' USB trước khi rút.")
        box = QMessageBox.information if res.status == "ok" else QMessageBox.warning
        box(self, "Kết quả xuất USB" if res.status == "ok" else "Xuất USB không hoàn tất", "\n".join(lines))
        if res.status == "ok":
            root = self.current_root()
            folder = self.folder.text().strip()
            if root:
                self.win.db.set_setting("last_export", json.dumps({"root": str(root), "folder": folder}))
                ExportedDialog(self.win, root, folder).exec()      # cho xem ngay các file vừa xuất
        self.status.setText("")
        self.refresh_drives()

    def on_cancel(self):
        if self.worker:
            self.worker.cancel()
            self.status.setText("Đang hủy…")
        else:
            self.reject()

    def reject(self):
        if self.worker:
            self.on_cancel()
        else:
            super().reject()

    def closeEvent(self, e):
        if self.worker:
            e.ignore()
            self.on_cancel()
        else:
            super().closeEvent(e)


class ExportedDialog(QDialog):
    """Xem lại các file đã xuất trên USB (thư mục PLAY): đúng thứ tự thiết bị sẽ thấy."""

    def __init__(self, win, root: Path | None = None, folder: str | None = None):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Danh sách đã xuất trên USB")
        self.resize(700, 560)
        last = {}
        try:
            last = json.loads(win.db.get_setting("last_export", "{}") or "{}")
        except ValueError:
            pass
        self.extra_root = root or (Path(last["root"]) if last.get("root") else None)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        t = QLabel("Danh sách đã xuất trên USB")
        t.setObjectName("title")
        lay.addWidget(t)
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Thiết bị:"))
        self.drive = QComboBox()
        self.drive.setMinimumWidth(320)
        r1.addWidget(self.drive, 1)
        r1.addWidget(QLabel("Thư mục:"))
        self.folder = QLineEdit(folder or last.get("folder") or "PLAY")
        self.folder.setMaximumWidth(140)
        r1.addWidget(self.folder)
        b = QPushButton("⟳ Làm mới")
        b.clicked.connect(self.reload)
        r1.addWidget(b)
        lay.addLayout(r1)
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        self.lst = QListWidget()
        self.lst.setAlternatingRowColors(True)
        lay.addWidget(self.lst, 1)
        row = QHBoxLayout()
        self.btn_open = QPushButton("📂 Mở thư mục")
        self.btn_open.clicked.connect(self.open_folder)
        row.addWidget(self.btn_open)
        row.addStretch(1)
        c = QPushButton("Đóng")
        c.clicked.connect(self.accept)
        row.addWidget(c)
        lay.addLayout(row)
        self.drive.currentIndexChanged.connect(self.reload)
        self.folder.editingFinished.connect(self.reload)
        self.fill_drives(root or (Path(last["root"]) if last.get("root") else None))

    def fill_drives(self, want: Path | None):
        self.drive.blockSignals(True)
        self.drive.clear()
        for d in exporter.list_drives():
            self.drive.addItem(f"{d.letter}  {d.label or 'Không tên'}  ·  {'USB' if d.kind == 'usb' else 'Ổ đĩa'}", d.root)
        if want and not any(str(want).upper() == (self.drive.itemData(i) or "").upper() for i in range(self.drive.count())):
            self.drive.addItem(f"Thư mục: {want}", str(want))
        idx = -1
        anchors = [str(want).upper()] if want else [Path(app_dir()).anchor.upper()]
        for i in range(self.drive.count()):
            if (self.drive.itemData(i) or "").upper() in anchors:
                idx = i
        if idx < 0:
            for i, d in enumerate(exporter.list_drives()):
                if d.kind == "usb":
                    idx = i
                    break
        if idx >= 0:
            self.drive.setCurrentIndex(idx)
        if not self.drive.count():
            self.drive.addItem("(Chưa thấy USB nào)", "")
        self.drive.blockSignals(False)
        self.reload()

    def target(self) -> Path | None:
        v = self.drive.currentData()
        name = self.folder.text().strip()
        return Path(v) / name if v and name else None

    def reload(self, *_):
        self.lst.clear()
        d = self.target()
        if d is None or not d.is_dir():
            self.summary.setText("Chưa có thư mục này trên thiết bị (chưa xuất lần nào, hoặc chưa cắm USB).")
            self.btn_open.setEnabled(False)
            return
        self.btn_open.setEnabled(True)
        try:
            files = sorted((p for p in d.iterdir() if p.is_file() and not p.name.startswith(".")), key=lambda p: p.name.lower())
        except OSError as e:
            self.summary.setText(f"Không đọc được thư mục: {e}")
            return
        total = 0
        for p in files:
            try:
                sz = p.stat().st_size
            except OSError:
                sz = 0
            total += sz
            self.lst.addItem(f"{p.name}      {fmt_size(sz)}")
        self.summary.setText(f"{d}  ·  {len(files)} file  ·  {fmt_size(total)}" if files else f"{d}  ·  thư mục trống.")

    def open_folder(self):
        d = self.target()
        if d and d.is_dir():
            os.startfile(str(d))  # noqa: S606 - mở thư mục bằng Explorer
