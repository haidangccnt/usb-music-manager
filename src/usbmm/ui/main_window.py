from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
import re

from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QInputDialog,
                               QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QProgressBar, QPushButton,
                               QListWidget, QListWidgetItem, QSplitter, QTableView, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import APP_NAME, archive, autoscan, exporter, manifest, scanner, update
from ..db import Database
from ..paths import app_dir, data_dir, tmp_dir
from ..provider import Provider
from ..textutil import fmt_duration, fmt_size, natural_key
from .dialogs import ExportDialog, SourcesDialog
from .models import ExportList, LibraryModel, SourceTree
from .player import PlayerBar
from .workers import Worker

ID_ROLE = Qt.UserRole


def panel() -> QFrame:
    f = QFrame()
    f.setObjectName("panel")
    return f


class MainWindow(QMainWindow):
    pw_request = Signal(int, str, bool)

    def __init__(self, db: Database, autostart: bool = False):
        super().__init__()
        self.db = db
        self.passwords: dict[int, str] = {}
        self.provider = Provider(tmp_dir(), self.passwords)
        self.tcache: dict[int, object] = {}
        self.cur_pid = 0
        self.scan_worker: Worker | None = None
        self._autoload_done = False
        self._play_present = None      # các file đang có trong PLAY của USB đang chọn (None = chưa biết)
        self._play_other: list[str] = []
        self._pw_event = threading.Event()
        self._pw_result = None
        self.playing_from_list = -1
        self.cur_node = (None, "")
        self.setWindowTitle(APP_NAME)
        self.resize(1360, 820)
        self.setAcceptDrops(True)
        self.pw_request.connect(self._ask_password_slot)

        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        split = QSplitter(Qt.Horizontal)
        split.setContentsMargins(12, 12, 12, 8)
        split.setChildrenCollapsible(False)
        split.addWidget(self._build_library())
        split.addWidget(self._build_list())
        split.setStretchFactor(0, 6)
        split.setStretchFactor(1, 4)
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(12, 12, 12, 8)
        wl.addWidget(split)
        outer.addWidget(wrap, 1)

        self.player = PlayerBar(self.provider)
        self.player.finished.connect(self.on_track_finished)
        outer.addWidget(self.player)

        sb = self.statusBar()
        self.sb_label = QLabel("")
        self.sb_bar = QProgressBar()
        self.sb_bar.setFixedWidth(260)
        self.sb_bar.setVisible(False)
        self.sb_cancel = QPushButton("Hủy")
        self.sb_cancel.setVisible(False)
        self.sb_cancel.clicked.connect(self.cancel_scan)
        sb.addWidget(self.sb_label, 1)
        sb.addPermanentWidget(self.sb_bar)
        sb.addPermanentWidget(self.sb_cancel)

        self._load_playlists()
        self._dev_syncing = False
        self._dev_sig = None
        self.refresh_devices(initial=True)
        self.refresh_play_state()
        self.refresh_all()
        self._dev_timer = QTimer(self)                       # tự nhận USB mới cắm
        self._dev_timer.timeout.connect(self._poll_devices)
        self._dev_timer.start(3000)
        if autostart:
            QTimer.singleShot(500, self.autoscan_usb)

    # ------------------------------------------------------------------ nguồn tự nhận từ USB chứa phần mềm
    def autoscan_usb(self):
        """Khi phần mềm chạy từ USB: sửa đường dẫn nếu USB đổi ký tự ổ, và gợi ý các file nén có trên USB."""
        root = autoscan.app_usb_root()
        if root is None or self.scan_worker is not None:
            return
        n = autoscan.remap_sources(self.db, root)
        if n:
            self.refresh_all()
            self.sb_label.setText(f"USB đổi ký tự ổ: đã cập nhật đường dẫn {n} nguồn.")
        skip = [app_dir()]

        def job(progress, cancel):
            return (autoscan.find_archives(root, skip, cancel=cancel) +
                    autoscan.find_folders(root, skip, cancel=cancel))

        w = Worker(job, self)
        self._auto_worker = w

        def finish_find():
            self._auto_worker = None
            if self.scan_worker is None:
                self.sb_bar.setVisible(False)
                self.sb_cancel.setVisible(False)

        def done(found):
            finish_find()
            if w.cancel_event.is_set():
                self.sb_label.setText("Đã hủy dò USB.")
                return
            cands = autoscan.new_candidates(self.db, found)
            # nguồn đã có nhưng chưa quét xong lần trước (đóng phần mềm giữa chừng...): quét tiếp
            pending = [x["id"] for x in self.db.list_sources()
                       if x["status"] in ("new", "partial") and Path(x["path"]).exists()]
            if cands:
                self.sb_label.setText(f"Tự thêm {len(cands)} nguồn nhạc tìm thấy trên USB…")
                if not self.add_paths([str(p) for p in cands]) and pending:   # thêm và quét luôn, không hỏi
                    self.start_scan(pending)
            elif pending:
                self.sb_label.setText("Đang quét tiếp các nguồn chưa quét xong…")
                self.start_scan(pending)
            else:
                n_src = len(self.db.list_sources())
                self.sb_label.setText(
                    f"Đã dò xong USB: không có nguồn mới. Thư viện có {n_src} nguồn, {self.db.count_tracks()} bài."
                    if n_src else "Đã dò xong USB: không tìm thấy file nén hay thư mục nhạc nào.")
                self._autoload_play()

        w.done.connect(done)
        def failed(m):
            finish_find()
            self.sb_label.setText("Không quét được USB: " + m)

        w.failed.connect(failed)
        self.sb_label.setText("Đang tìm nhạc trên USB…")
        self.sb_bar.setRange(0, 0)        # thanh chạy qua lại: chưa biết trước số lượng
        self.sb_bar.setVisible(True)
        self.sb_cancel.setVisible(True)
        w.start()

    # ------------------------------------------------------------------ dựng giao diện
    def _build_library(self) -> QWidget:
        box = panel()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(14, 12, 14, 12)
        head = QHBoxLayout()
        t = QLabel("Thư viện")
        t.setObjectName("title")
        head.addWidget(t)
        head.addStretch(1)
        b1 = QPushButton("＋ Thêm file nén…")
        b1.setToolTip("Thêm file ZIP / RAR / 7Z (chọn được nhiều file một lúc). Cũng có thể kéo thả vào cửa sổ.")
        b1.clicked.connect(self.add_archives_dialog)
        b2 = QPushButton("＋ Thêm thư mục…")
        b2.setToolTip("Thêm thư mục nhạc thông thường")
        b2.clicked.connect(self.add_folder_dialog)
        b3 = QPushButton("🗂 Nguồn nhạc")
        b3.setToolTip("Xem, quét lại, đổi đường dẫn hoặc gỡ nguồn")
        b3.clicked.connect(self.open_sources)
        for b in (b1, b2, b3):
            head.addWidget(b)
        lay.addLayout(head)
        sr = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔍  Tìm tên bài, ca sĩ, album, nguồn… (không cần gõ dấu)")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda: self._debounce.start(220))
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.timeout.connect(self.refresh_library)
        sr.addWidget(self.search, 1)
        lay.addLayout(sr)

        self.tree = SourceTree(self.ids_for_node)
        self.tree.setMinimumWidth(170)
        self.tree.setToolTip("Nguồn và thư mục con. Kéo cả nguồn / thư mục sang Danh sách xuất để thêm toàn bộ bài bên trong "
                             "(hoặc nhấp đúp).")
        self.tree.currentItemChanged.connect(self.on_node_changed)
        # Nhấp đúp chỉ mở/đóng thư mục (không tự thêm bài). Thêm cả thư mục: kéo thả hoặc chuột phải.
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.tree_menu)

        self.model = LibraryModel()
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.setDragEnabled(True)
        self.table.setDragDropMode(QAbstractItemView.DragOnly)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(30)
        h = self.table.horizontalHeader()
        h.setStretchLastSection(False)
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for i, w in enumerate((0, 100, 80, 86, 80, 90, 80)):
            if i:
                self.table.setColumnWidth(i, w)
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for i in range(1, 7):
            h.setSectionResizeMode(i, QHeaderView.Interactive)
        h.setMinimumSectionSize(40)
        for c in (2, 6):                                # Album và Nguồn ẩn mặc định để tên bài rộng rãi (chuột phải tiêu đề để bật)
            self.table.setColumnHidden(c, True)
        h.setContextMenuPolicy(Qt.CustomContextMenu)
        h.customContextMenuRequested.connect(self._header_menu)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideRight)
        self.table.doubleClicked.connect(lambda *_: self.add_selected())
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.lib_menu)
        sp = QSplitter(Qt.Horizontal)
        sp.setChildrenCollapsible(False)
        sp.addWidget(self.tree)
        sp.addWidget(self.table)
        sp.setStretchFactor(0, 2)
        sp.setStretchFactor(1, 5)
        sp.setSizes([210, 700])
        lay.addWidget(sp, 1)

        foot = QHBoxLayout()
        self.lib_info = QLabel("")
        self.lib_info.setObjectName("hint")
        foot.addWidget(self.lib_info, 1)
        bp = QPushButton("▶ Nghe thử")
        bp.setToolTip("Nghe thử bài đang chọn")
        bp.clicked.connect(self.play_selected_lib)
        ba = QPushButton("Thêm vào danh sách xuất  ➜")
        ba.setObjectName("primary")
        ba.setToolTip("Thêm các bài đang chọn vào cuối danh sách xuất (hoặc nhấp đúp / kéo thả)")
        ba.clicked.connect(self.add_selected)
        foot.addWidget(bp)
        foot.addWidget(ba)
        lay.addLayout(foot)
        return box

    def _build_list(self) -> QWidget:
        box = panel()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(14, 12, 14, 12)
        t = QLabel("Danh sách xuất  (thư mục PLAY, thứ tự phát)")
        t.setObjectName("title")
        lay.addWidget(t)
        dr = QHBoxLayout()
        self.dev_combo = QComboBox()
        self.dev_combo.setToolTip("USB sẽ xuất ra. Danh sách bên dưới là các bài đang có trong thư mục PLAY của USB này.")
        self.dev_combo.currentIndexChanged.connect(self.on_device_changed)
        dr.addWidget(self.dev_combo, 1)
        bdev = QPushButton("⟳")
        bdev.setObjectName("icon")
        bdev.setToolTip("Quét lại các USB đang cắm")
        bdev.clicked.connect(lambda: self.refresh_devices())
        dr.addWidget(bdev)
        lay.addLayout(dr)
        mid = QHBoxLayout()
        self.list = ExportList()
        self.list.setAlternatingRowColors(True)
        self.list.tracks_dropped.connect(self.insert_tracks)
        self.list.order_changed.connect(self.after_change)
        self.list.itemDoubleClicked.connect(self.play_list_item)
        mid.addWidget(self.list, 1)
        col = QVBoxLayout()
        for text, fn, tip in [("⤒", lambda: self.move("top"), "Đưa lên đầu"), ("↑", lambda: self.move("up"), "Lên một vị trí"),
                              ("↓", lambda: self.move("down"), "Xuống một vị trí"), ("⤓", lambda: self.move("bottom"), "Đưa xuống cuối"),
                              ("✕", self.remove_selected, "Xóa khỏi danh sách (không xóa file nhạc)"),
                              ("▶", self.play_list_selected, "Nghe thử bài đang chọn")]:
            b = QPushButton(text)
            b.setObjectName("icon")
            b.setToolTip(tip)
            b.clicked.connect(fn)
            col.addWidget(b)
        col.addStretch(1)
        mid.addLayout(col)
        lay.addLayout(mid, 1)
        self.summary = QLabel("")
        self.summary.setObjectName("hint")
        lay.addWidget(self.summary)
        self.legend = QLabel("")
        self.legend.setTextFormat(Qt.RichText)
        self.legend.setWordWrap(True)
        self.legend.setObjectName("hint")
        lay.addWidget(self.legend)
        self.extra_lbl = QLabel("")
        self.extra_lbl.setWordWrap(True)
        self.extra_lbl.setObjectName("hint")
        lay.addWidget(self.extra_lbl)
        self.extra_list = QListWidget()
        self.extra_list.setSelectionMode(QAbstractItemView.NoSelection)
        self.extra_list.setFocusPolicy(Qt.NoFocus)
        self.extra_list.setMaximumHeight(110)
        lay.addWidget(self.extra_list)
        self.extra_lbl.hide()
        self.extra_list.hide()
        row = QHBoxLayout()
        bc = QPushButton("Xóa tất cả")
        bc.clicked.connect(self.clear_list)
        row.addWidget(bc)
        bl = QPushButton("⬇ Lấy từ USB")
        bl.setToolTip("Nạp vào danh sách xuất các bài đang có trong thư mục PLAY trên USB, để thêm bớt rồi cập nhật nhanh")
        bl.clicked.connect(lambda: self.load_from_usb(ask=True))
        row.addWidget(bl)
        row.addStretch(1)
        self.btn_export = QPushButton("💾  Xuất ra USB…")
        self.btn_export.setObjectName("primary")
        self.btn_export.setToolTip("Xem trước và xuất danh sách ra USB thành các file đánh số 001, 002, 003…")
        self.btn_export.clicked.connect(self.export_dialog)
        row.addWidget(self.btn_export)
        lay.addLayout(row)
        return box

    # ------------------------------------------------------------------ thư viện
    def refresh_all(self):
        self._rebuild_tree()
        self.refresh_library()

    def ids_for_node(self, sid, prefix) -> list[int]:
        """Mọi bài trong một nguồn / thư mục con, theo thứ tự tên tự nhiên."""
        ts = self.db.search("", sid, prefix)
        ts.sort(key=lambda t: natural_key(t.inner))
        for t in ts:
            self.tcache[t.id] = t
        return [t.id for t in ts]

    def _rebuild_tree(self):
        want = self.cur_node
        self.tree.blockSignals(True)
        self.tree.clear()
        root = QTreeWidgetItem(["Tất cả nguồn"])
        root.setData(0, Qt.UserRole, (None, ""))
        root.setFlags(root.flags() & ~Qt.ItemIsDragEnabled)
        self.tree.addTopLevelItem(root)
        nodes: dict = {}
        counts: dict = {}
        names: dict = {}
        for s in self.db.list_sources():
            mark = "⚠ " if s["status"] in ("missing", "error", "password", "partial") else ""
            icon = "📁" if s["kind"] == "folder" else "📦"
            names[(s["id"], "")] = f"{mark}{icon} {Path(s['path']).name or s['path']}"
            it = QTreeWidgetItem(root)
            it.setData(0, Qt.UserRole, (s["id"], ""))
            it.setToolTip(0, s["path"] + ((chr(10) + s["message"]) if s["message"] else ""))
            nodes[(s["id"], "")] = it
            counts[(s["id"], "")] = 0
        rows = sorted(self.db.all_inners(), key=lambda r: (r[0], natural_key(r[1])))
        for sid, inner in rows:
            if (sid, "") not in nodes:
                continue
            parts = re.split(r"[\\/]", inner)[:-1]
            counts[(sid, "")] += 1
            prefix = ""
            parent = nodes[(sid, "")]
            for p in parts:
                prefix = prefix + "\\" + p if prefix else p
                key = (sid, prefix)
                if key not in nodes:
                    it = QTreeWidgetItem(parent)
                    it.setData(0, Qt.UserRole, key)
                    nodes[key] = it
                    counts[key] = 0
                    names[key] = "📂 " + p
                counts[key] += 1
                parent = nodes[key]
        why = {}
        for s in self.db.list_sources():
            if counts.get((s["id"], ""), 0) == 0:
                st = s["status"]
                why[(s["id"], "")] = (" — " + (s["message"] or "lỗi")) if st in ("error", "password", "partial", "missing")                     else (" — chưa quét xong" if st == "new" else " — không có bài nhạc nào")
        for key, it in nodes.items():
            it.setText(0, f"{names.get(key, '')} ({counts[key]}){why.get(key, '')}")
        root.setExpanded(True)
        sel = nodes.get(want, root) if want != (None, "") else root
        self.tree.setCurrentItem(sel)
        self.tree.blockSignals(False)
        self.cur_node = sel.data(0, Qt.UserRole)

    def on_node_changed(self, cur, _prev):
        if cur is not None:
            self.cur_node = cur.data(0, Qt.UserRole)
            self.refresh_library()

    def add_node(self, item, _col=0):
        sid, prefix = item.data(0, Qt.UserRole)
        if sid is None:
            return
        ids = self.ids_for_node(sid, prefix)
        if ids:
            self.insert_tracks(ids, self.list.count())
            self.list.scrollToBottom()

    def tree_menu(self, pos):
        item = self.tree.itemAt(pos)
        if item is None or item.data(0, Qt.UserRole)[0] is None:
            return
        m = QMenu(self)
        m.addAction("➜ Thêm cả thư mục này vào cuối danh sách xuất", lambda: self.add_node(item))
        m.exec(self.tree.viewport().mapToGlobal(pos))

    # ---- chọn thiết bị ngay trong cột Danh sách xuất
    def current_device(self):
        v = self.dev_combo.currentData()
        return Path(v) if v else None

    def refresh_devices(self, initial=False):
        keep = self.current_device()
        drives = exporter.list_drives()
        self._dev_sig = tuple(d.root for d in drives)
        self.dev_combo.blockSignals(True)
        self.dev_combo.clear()
        for d in drives:
            kind = "USB" if d.kind == "usb" else "Ổ đĩa"
            self.dev_combo.addItem(f"{d.letter}  {d.label or 'Không tên'}  ·  {d.fs}  ·  {fmt_size(d.free)} trống / {fmt_size(d.total)}  ·  {kind}", d.root)
        if not self.dev_combo.count():
            self.dev_combo.addItem("(Chưa thấy USB nào — hãy cắm USB rồi bấm ⟳)", "")
        want = None
        if initial:
            app_root = Path(app_dir()).anchor.upper()
            for i in range(self.dev_combo.count()):
                if (self.dev_combo.itemData(i) or "").upper() == app_root:
                    want = i
                    break
            if want is None:
                for i, d in enumerate(drives):
                    if d.kind == "usb":
                        want = i
                        break
        elif keep:
            for i in range(self.dev_combo.count()):
                if self.dev_combo.itemData(i) == str(keep):
                    want = i
        if want is not None:
            self.dev_combo.setCurrentIndex(want)
        self.dev_combo.blockSignals(False)

    def _poll_devices(self):
        if self.scan_worker is not None and self.scan_worker.isRunning():
            return
        sig = tuple(d.root for d in exporter.list_drives())
        if sig != self._dev_sig:
            self.refresh_devices()

    def on_device_changed(self, *_):
        """Người dùng chọn USB khác: danh sách bên phải = các bài đang có trong PLAY của USB đó."""
        root = self.current_device()
        self.refresh_play_state()
        if root is None:
            return
        got = update.load_from_folder(self.db, root, "PLAY")
        if got is None or not got[0]:
            self.sb_label.setText(f"{root} chưa có thư mục PLAY nhận diện được: danh sách hiện tại sẽ được xuất mới vào USB này.")
            return
        tracks, unmatched = got
        if [t.id for t in tracks] == self.current_ids():
            self.refresh_play_state()
            return
        if self.list.count() and QMessageBox.question(
                self, "Đổi USB", f"Thay danh sách xuất hiện tại bằng {len(tracks)} bài đang có trong PLAY trên {root}?\n\n"
                "(Chọn «No» để giữ danh sách hiện tại và xuất nó vào USB này.)") != QMessageBox.Yes:
            return
        self.sync_list_from(root, "PLAY")

    def _usb_roots(self):
        """Các ổ có thể chứa thư mục PLAY: ổ đang chọn, ổ chứa phần mềm (nếu là USB) rồi các USB khác."""
        roots = []
        cur = self.current_device() if hasattr(self, "dev_combo") else None
        if cur is not None:
            roots.append(cur)
        r = autoscan.app_usb_root()
        if r is not None and Path(r) not in roots:
            roots.append(Path(r))
        for d in exporter.list_drives():
            if d.kind == "usb" and Path(d.root) not in roots:
                roots.append(Path(d.root))
        return roots

    def sync_list_from(self, root, folder) -> bool:
        """Đồng bộ danh sách xuất theo đúng các file đang có trong thư mục đã xuất (không hỏi, không báo)."""
        ok = self.load_from_usb(silent=True, only=(Path(root), folder))
        self.refresh_play_state()
        return ok

    def refresh_play_state(self):
        """Đọc (chỉ đọc, không ghi) các file đang có trong PLAY của USB đang chọn để đánh dấu trạng thái từng bài."""
        root = self.current_device() if hasattr(self, "dev_combo") else None
        got = None
        if root is not None:
            try:
                got = update.read_play_files(self.db, root / "PLAY")
            except Exception:  # noqa: BLE001 - USB rút giữa chừng...
                got = None
        self._play_present, self._play_other = (got[0], got[1]) if got else (None, [])
        self._relabel()

    def load_from_usb(self, ask=False, silent=False, only=None) -> bool:
        """Nạp danh sách xuất từ thư mục PLAY trên USB (nhận diện theo danh mục hoặc theo dung lượng + tên bài)."""
        folder = "PLAY"
        got = None
        cands = [only[0]] if only else self._usb_roots()
        if only:
            folder = only[1]
        for root in cands:
            got = update.load_from_folder(self.db, root, folder)
            if got is not None:
                break
        if got is None:
            if not silent:
                QMessageBox.information(self, "Lấy từ USB", "Chưa thấy thư mục PLAY có bài nhận diện được trên USB nào "
                                        "(cần cắm USB đã xuất bằng phần mềm này, và nguồn nhạc đó có trong thư viện).")
            return False
        tracks, unmatched = got
        if self.list.count() and ask:
            if QMessageBox.question(self, "Lấy từ USB", f"Thay danh sách xuất hiện tại bằng {len(tracks)} bài đang có trên USB?") != QMessageBox.Yes:
                return False
        for t in tracks:
            self.tcache[t.id] = t
        self.refresh_play_state()
        self._set_items([t.id for t in tracks])
        self.after_change()
        msg = f"Danh sách xuất ={len(tracks)} bài đang có trong {folder} trên USB."
        if unmatched:
            msg += f" {unmatched} file trên USB không khớp nguồn nào trong thư viện nên không hiện (sẽ bị bỏ nếu cập nhật nhanh)."
            if not silent:
                QMessageBox.warning(self, "Lấy từ USB", msg)
        self.sb_label.setText(msg)
        return True

    def _autoload_play(self):
        """Mở từ USB mà danh sách xuất đang trống: nạp luôn các bài đang có trong PLAY."""
        if self._autoload_done or self.list.count() or autoscan.app_usb_root() is None:
            return
        self._autoload_done = True
        self.load_from_usb(silent=True)

    def refresh_library(self):
        sid, prefix = self.cur_node
        rows = self.db.search(self.search.text(), sid, prefix)
        for t in rows:
            self.tcache[t.id] = t
        self.model.set_rows(rows)
        sort_col = self.table.horizontalHeader().sortIndicatorSection()
        if self.table.horizontalHeader().isSortIndicatorShown() and self.table.isSortingEnabled() and sort_col >= 0:
            self.model.sort(sort_col, self.table.horizontalHeader().sortIndicatorOrder())
        total = self.db.count_tracks()
        self.lib_info.setText(f"{len(rows)} bài hiển thị · {total} bài trong thư viện" if total else
                              "Thư viện trống — hãy thêm file nén hoặc thư mục nhạc (hoặc kéo thả vào đây).")

    def selected_lib_ids(self) -> list[int]:
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        return [self.model.track_at(r).id for r in rows]

    def lib_menu(self, pos):
        m = QMenu(self)
        m.addAction("▶ Nghe thử", self.play_selected_lib)
        m.addAction("➜ Thêm vào cuối danh sách xuất", self.add_selected)
        m.exec(self.table.viewport().mapToGlobal(pos))

    def play_selected_lib(self):
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        if rows:
            self.playing_from_list = -1
            self.player.play_track(self.model.track_at(rows[0]))

    # ------------------------------------------------------------------ nguồn nhạc
    def add_archives_dialog(self) -> bool:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Chọn file nén (chọn được nhiều file)", "",
            "File nén (*.zip *.rar *.7z *.001 *.z01 *.tar *.gz);;Tất cả (*.*)")
        return self.add_paths(files)

    def add_folder_dialog(self) -> bool:
        p = QFileDialog.getExistingDirectory(self, "Chọn thư mục nhạc")
        return self.add_paths([p] if p else [])

    def add_paths(self, paths) -> bool:
        ids, skipped = [], []
        for p in paths:
            pp = Path(p)
            if pp.is_dir():
                ids.append(self.db.add_source(str(pp), "folder"))
            elif pp.is_file():
                if scanner.is_secondary_volume(pp.name):
                    continue  # chỉ cần phần đầu của file nén nhiều phần
                if scanner.is_audio(pp.name):
                    skipped.append(pp.name)
                    continue
                ids.append(self.db.add_source(str(pp), "archive"))
        if skipped:
            QMessageBox.information(self, "Thêm nguồn",
                                    "Chỉ thêm được file nén hoặc thư mục. Nếu có file nhạc lẻ, hãy đặt vào một thư mục rồi thêm thư mục đó:\n" + "\n".join(skipped[:10]))
        if ids:
            self.start_scan(ids)
            return True
        return False

    def open_sources(self):
        SourcesDialog(self).exec()
        self.refresh_all()

    def relocate_source(self, sid, path):
        kind = "folder" if Path(path).is_dir() else "archive"
        self.db.update_source_path(sid, path, kind)
        self.start_scan([sid], force=True)

    def remove_source(self, sid):
        s = self.db.get_source(sid)
        if s:
            autoscan.add_declined(self.db, [s["path"]])   # không tự thêm lại lần sau
        self.db.remove_source(sid)
        self.tcache.clear()
        self.refresh_all()
        self._reload_current_playlist()

    # ---- quét nền
    def start_scan(self, ids, force=False):
        if self.scan_worker is not None:
            QMessageBox.information(self, "Đang quét", "Phần mềm đang quét nguồn khác, vui lòng đợi hoặc bấm Hủy.")
            return

        def job(progress, cancel):
            out = []
            for sid in ids:
                if cancel.is_set():
                    break
                src = self.db.get_source(sid)
                name = Path(src["path"]).name
                tries = 0
                while True:
                    try:
                        r = scanner.scan_source(self.db, sid, self.passwords.get(sid), progress, cancel, force)
                        out.append((name, r, None))
                        break
                    except (archive.PasswordRequired, archive.WrongPassword) as e:
                        wrong = isinstance(e, archive.WrongPassword)
                        pw = self._ask_password_blocking(sid, name, wrong)
                        tries += 1
                        if pw is None or tries > 5:
                            self.db.set_source_status(sid, "password", "Chưa nhập mật khẩu")
                            out.append((name, None, "Cần mật khẩu"))
                            break
                        self.passwords[sid] = pw
                    except archive.Cancelled:
                        break
                    except Exception as e:  # noqa: BLE001
                        if not isinstance(e, scanner.SourceMissing):
                            self.db.set_source_status(sid, "error", str(e))
                        out.append((name, None, str(e)))
                        break
            return out

        w = Worker(job, self)
        self.scan_worker = w
        w.progress.connect(self.on_scan_progress)
        w.done.connect(self.on_scan_done)
        w.failed.connect(lambda m: self.on_scan_done([("", None, m)]))
        self.sb_bar.setVisible(True)
        self.sb_cancel.setVisible(True)
        self.sb_bar.setRange(0, 0)
        w.start()

    def on_scan_progress(self, d, t, msg):
        if msg == "__listed__":          # danh sách bài trong file nén đã ghi xong: hiện ngay lên thư viện
            self.refresh_all()
            self.sb_label.setText("Đã có danh sách bài. Đang đọc thông tin chi tiết (ca sĩ, thời lượng) ở nền…")
            return
        if t:
            self.sb_bar.setRange(0, t)
            self.sb_bar.setValue(d)
        else:
            self.sb_bar.setRange(0, 0)
        self.sb_label.setText(msg)

    def _header_menu(self, pos):
        """Chuột phải vào tiêu đề cột: bật/tắt cột."""
        m = QMenu(self)
        for i in range(1, self.model.columnCount()):
            a = m.addAction(str(self.model.headerData(i, Qt.Horizontal, Qt.DisplayRole)))
            a.setCheckable(True)
            a.setChecked(not self.table.isColumnHidden(i))
            a.triggered.connect(lambda chk, c=i: self.table.setColumnHidden(c, not chk))
        m.exec(self.table.horizontalHeader().mapToGlobal(pos))

    def cancel_scan(self):
        aw = getattr(self, "_auto_worker", None)
        if aw is not None:
            aw.cancel()
            self.sb_label.setText("Đang hủy dò USB…")
        if self.scan_worker:
            self.scan_worker.cancel()
            self.sb_label.setText("Đang hủy…")

    def on_scan_done(self, out):
        self.scan_worker = None
        self.sb_bar.setVisible(False)
        self.sb_cancel.setVisible(False)
        self.refresh_all()
        self._reload_current_playlist()
        added = sum(r.added for _, r, _e in out if r)
        errs = [f"{n}: {e}" for n, r, e in out if e]
        for n, r, _e in out:
            if r:
                errs += [f"{n} / {x}" for x in r.errors[:5]]
        self.sb_label.setText(f"Đã quét xong: thêm {added} bài mới." if not errs else f"Quét xong, có {len(errs)} cảnh báo.")
        if getattr(self, "_auto_worker", None) is None:
            self._autoload_play()
        if errs:
            QMessageBox.warning(self, "Một số nguồn có vấn đề", "\n".join(errs[:15]))

    def _ask_password_blocking(self, sid, name, wrong):
        self._pw_event.clear()
        self._pw_result = None
        self.pw_request.emit(sid, name, wrong)
        self._pw_event.wait()
        return self._pw_result

    def _ask_password_slot(self, sid, name, wrong):
        text, ok = QInputDialog.getText(
            self, "Cần mật khẩu",
            (f"Mật khẩu chưa đúng. Nhập lại cho «{name}»:" if wrong else f"«{name}» được bảo vệ bằng mật khẩu.\nNhập mật khẩu (chỉ dùng trong phiên làm việc này, không được lưu):"),
            QLineEdit.Password)
        self._pw_result = text if ok and text else None
        self._pw_event.set()

    def ensure_passwords(self, source_ids) -> bool:
        """Đảm bảo có mật khẩu cho mọi file nén mã hóa trước khi xuất."""
        for sid in source_ids:
            s = self.db.get_source(sid)
            if not s or not s["encrypted"] or sid in self.passwords:
                continue
            name = Path(s["path"]).name
            wrong = False
            for _ in range(5):
                text, ok = QInputDialog.getText(self, "Cần mật khẩu",
                                                ("Mật khẩu chưa đúng. " if wrong else "") + f"Nhập mật khẩu cho «{name}»:",
                                                QLineEdit.Password)
                if not ok or not text:
                    return False
                try:
                    ents, _ = archive.list_entries(s["path"], text)
                    tgt = next((e for e in ents if e.encrypted and scanner.is_audio(e.path)), None)
                    if tgt:
                        archive.verify_password(s["path"], text, tgt.path)
                    self.passwords[sid] = text
                    break
                except archive.ArchiveError:
                    wrong = True
            else:
                return False
        return True

    # ------------------------------------------------------------------ danh sách xuất
    def _load_playlists(self):
        """Chỉ dùng MỘT danh sách xuất (tương ứng thư mục PLAY trên USB)."""
        pls = self.db.list_playlists()
        if not pls:
            self.db.create_playlist("Danh sách xuất")
            pls = self.db.list_playlists()
        self.cur_pid = pls[0]["id"]
        self._reload_current_playlist()

    def _reload_current_playlist(self):
        ids = self.db.playlist_ids(self.cur_pid) if self.cur_pid else []
        tracks = self.db.tracks_by_ids(ids)
        for t in tracks:
            self.tcache[t.id] = t
        self._set_items([t.id for t in tracks])

    def _set_items(self, ids, select=()):
        self.list.blockSignals(True)
        self.list.clear()
        for i in ids:
            it = QListWidgetItem()
            it.setData(ID_ROLE, i)
            self.list.addItem(it)
        self.list.blockSignals(False)
        self._relabel()
        for r in select:
            self.list.item(r).setSelected(True)
        self._summary()

    C_IN, C_NEW, C_EXTRA = "#5fd38d", "#f0b429", "#ff8a8a"

    def _relabel(self):
        """Ghi lại chữ từng dòng và đánh dấu trạng thái so với thư mục PLAY của USB đang chọn:
        ✓ đã có trong PLAY · ＋ có trong danh sách nhưng chưa xuất · (danh sách phụ bên dưới) có trong PLAY nhưng không nằm trong danh sách."""
        from PySide6.QtGui import QBrush, QColor
        pool: dict[str, list] = {}
        known = self._play_present is not None
        if known:
            for f in self._play_present:
                pool.setdefault(f["key"], []).append(f)
        n_in = n_new = 0
        for r in range(self.list.count()):
            it = self.list.item(r)
            t = self.tcache.get(it.data(ID_ROLE))
            if t is None:
                continue
            warn = "" if t.usable else "⚠ "
            who = f" — {t.artist}" if t.artist else ""
            mark, tip, color = "", "", None
            if known:
                lst = pool.get(manifest.track_key(t))
                if lst:
                    lst.pop(0)
                    mark, tip, color = "✓  ", "\nĐã có trong thư mục PLAY trên USB", self.C_IN
                    n_in += 1
                else:
                    mark, tip, color = "＋  ", "\nChưa xuất: chưa có trong thư mục PLAY trên USB", self.C_NEW
                    n_new += 1
            it.setText(f"{r + 1:>3}.  {mark}{warn}{t.shown_title}{who}   [{fmt_duration(t.duration) if t.duration else '—'}]")
            it.setToolTip(f"{t.source_name}\n{t.inner}" + ("" if t.usable else "\nNguồn bị thiếu hoặc bài đã bị xóa khỏi nguồn") + tip)
            it.setForeground(QBrush(QColor(color)) if color else QBrush())
        # bài có trong PLAY nhưng không nằm trong danh sách
        extras = [f["name"] for lst in pool.values() for f in lst] + list(self._play_other) if known else []
        extras.sort(key=str.lower)
        self.extra_list.clear()
        for name in extras:
            it = QListWidgetItem(f"✗  {name}")
            it.setForeground(QBrush(QColor(self.C_EXTRA)))
            it.setToolTip("Có trong thư mục PLAY trên USB nhưng không nằm trong danh sách xuất bên trên.\n"
                          "Xuất lại toàn bộ hoặc cập nhật nhanh sẽ bỏ file này; thư mục PLAY chưa bị thay đổi gì.")
            self.extra_list.addItem(it)
        self.extra_lbl.setVisible(bool(extras))
        self.extra_list.setVisible(bool(extras))
        if extras:
            self.extra_lbl.setText(f"<b style='color:{self.C_EXTRA}'>✗ Có trong PLAY nhưng không nằm trong danh sách ({len(extras)})</b>")
            self.extra_lbl.setTextFormat(Qt.RichText)
        if known:
            self.legend.setText(
                f"<span style='color:{self.C_IN}'>✓ {n_in} đã có trong PLAY</span> &nbsp;·&nbsp; "
                f"<span style='color:{self.C_NEW}'>＋ {n_new} chưa xuất</span> &nbsp;·&nbsp; "
                f"<span style='color:{self.C_EXTRA}'>✗ {len(extras)} chỉ có trong PLAY</span>")
        else:
            self.legend.setText("Chọn USB có thư mục PLAY để xem bài nào đã xuất." if not self.current_device() else
                                "USB này chưa có thư mục PLAY: tất cả bài trong danh sách sẽ được xuất mới.")

    def current_ids(self) -> list[int]:
        return [self.list.item(i).data(ID_ROLE) for i in range(self.list.count())]

    def _summary(self):
        ts = [self.tcache[i] for i in self.current_ids() if i in self.tcache]
        bad = sum(1 for t in ts if not t.usable)
        s = f"{len(ts)} bài · {fmt_duration(sum(t.duration for t in ts))} · {fmt_size(sum(t.size for t in ts))}"
        if bad:
            s += f" · ⚠ {bad} bài thiếu nguồn"
        self.summary.setText(s)

    def after_change(self):
        self._relabel()
        self._summary()
        if self.cur_pid:
            self.db.set_playlist_items(self.cur_pid, self.current_ids())

    def add_selected(self):
        ids = self.selected_lib_ids()
        if ids:
            self.insert_tracks(ids, self.list.count())
            self.list.scrollToBottom()

    def insert_tracks(self, ids, row):
        have = self.current_ids()
        new = have[:row] + list(ids) + have[row:]
        for t in self.db.tracks_by_ids(list(ids)):
            self.tcache[t.id] = t
        self._set_items(new, select=range(row, row + len(ids)))
        self.after_change()

    def remove_selected(self):
        sel = {i.row() for i in self.list.selectedIndexes()}
        if not sel:
            return
        ids = [x for r, x in enumerate(self.current_ids()) if r not in sel]
        self._set_items(ids)
        self.after_change()

    def clear_list(self):
        if self.list.count() and QMessageBox.question(self, "Xóa danh sách", "Xóa tất cả bài khỏi danh sách xuất?\n(File nhạc gốc không bị ảnh hưởng.)") == QMessageBox.Yes:
            self._set_items([])
            self.after_change()

    def move(self, mode):
        ids = self.current_ids()
        n = len(ids)
        flags = [False] * n
        for i in self.list.selectedIndexes():
            flags[i.row()] = True
        if not any(flags):
            return
        order = list(range(n))
        if mode in ("top", "bottom"):
            sel = [i for i in order if flags[i]]
            rest = [i for i in order if not flags[i]]
            order = sel + rest if mode == "top" else rest + sel
            flags = [True] * len(sel) + [False] * len(rest) if mode == "top" else [False] * len(rest) + [True] * len(sel)
        elif mode == "up":
            for i in range(1, n):
                if flags[i] and not flags[i - 1]:
                    order[i], order[i - 1] = order[i - 1], order[i]
                    flags[i], flags[i - 1] = flags[i - 1], flags[i]
        else:
            for i in range(n - 2, -1, -1):
                if flags[i] and not flags[i + 1]:
                    order[i], order[i + 1] = order[i + 1], order[i]
                    flags[i], flags[i + 1] = flags[i + 1], flags[i]
        self._set_items([ids[o] for o in order], select=[i for i, f in enumerate(flags) if f])
        self.after_change()
        first = next(i for i, f in enumerate(flags) if f)
        self.list.scrollToItem(self.list.item(first))

    # ---- nghe thử từ danh sách
    def play_list_item(self, item):
        self._play_row(self.list.row(item))

    def play_list_selected(self):
        rows = sorted({i.row() for i in self.list.selectedIndexes()})
        if rows:
            self._play_row(rows[0])

    def _play_row(self, r):
        t = self.tcache.get(self.list.item(r).data(ID_ROLE))
        if t:
            self.playing_from_list = r
            self.player.play_track(t)

    def on_track_finished(self):
        r = self.playing_from_list
        if 0 <= r < self.list.count() - 1:
            self._play_row(r + 1)

    # ------------------------------------------------------------------ xuất USB
    def export_dialog(self):
        ids = self.current_ids()
        if not ids:
            QMessageBox.information(self, "Danh sách trống", "Hãy thêm bài vào danh sách xuất trước.")
            return
        if self.scan_worker is not None:
            # Danh sách bài đã có sẵn trong thư viện, chỉ còn đọc thông tin chi tiết (ca sĩ, thời lượng):
            # tạm dừng để xuất ngay; lần mở sau phần mềm tự đọc tiếp.
            self.scan_worker.cancel()
            self.scan_worker.wait(8000)
            QApplication.processEvents()
            if self.scan_worker is not None:
                QMessageBox.information(self, "Đang quét", "Phần mềm chưa dừng kịp việc quét, hãy thử lại sau vài giây.")
                return
            self.sb_label.setText("Đã tạm dừng đọc thông tin chi tiết để xuất; sẽ đọc tiếp ở lần mở sau.")
        tracks = self.db.tracks_by_ids(ids)
        ExportDialog(self, tracks).exec()

    # ------------------------------------------------------------------ kéo thả file/thư mục vào cửa sổ
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        if e.mimeData().hasUrls():
            self.add_paths([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
            e.acceptProposedAction()

    def closeEvent(self, e):
        if self.scan_worker:
            self.scan_worker.cancel()
            self.scan_worker.wait(5000)
        self.player.shutdown()
        e.accept()
