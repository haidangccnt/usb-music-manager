from __future__ import annotations

import json

from PySide6.QtCore import QAbstractTableModel, QByteArray, QMimeData, QModelIndex, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QAbstractItemView, QListWidget, QTreeWidget

from ..textutil import fmt_duration, fmt_size, norm

MIME = "application/x-usbmm-track-ids"
COLS = ["Tên bài", "Ca sĩ", "Album", "Thời lượng", "Định dạng", "Dung lượng", "Nguồn"]


class LibraryModel(QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.rows: list = []

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(COLS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return COLS[section]
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        t = self.rows[index.row()]
        c = index.column()
        if role == Qt.DisplayRole:
            if c == 0:
                return ("⚠ " if not t.usable else "") + t.shown_title
            return [None, t.artist, t.album, fmt_duration(t.duration) if t.duration else "—", t.fmt,
                    fmt_size(t.size), t.source_name][c]
        if role == Qt.TextAlignmentRole and c in (3, 5):
            return int(Qt.AlignRight | Qt.AlignVCenter)
        if role == Qt.ForegroundRole and not t.usable:
            return QColor("#f0b429")
        if role == Qt.ToolTipRole:
            return f"{t.source_name}\n{t.inner}"
        return None

    def sort(self, column, order=Qt.AscendingOrder):
        keys = [lambda t: norm(t.shown_title), lambda t: norm(t.artist), lambda t: norm(t.album),
                lambda t: t.duration, lambda t: t.fmt, lambda t: t.size, lambda t: norm(t.source_name)]
        self.layoutAboutToBeChanged.emit()
        self.rows.sort(key=keys[column], reverse=(order == Qt.DescendingOrder))
        self.layoutChanged.emit()

    def flags(self, index):
        f = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if index.isValid():
            f |= Qt.ItemIsDragEnabled
        return f

    def mimeTypes(self):
        return [MIME]

    def mimeData(self, indexes):
        rows = sorted({i.row() for i in indexes})
        md = QMimeData()
        md.setData(MIME, QByteArray(json.dumps([self.rows[r].id for r in rows]).encode()))
        return md

    def track_at(self, row):
        return self.rows[row]


class SourceTree(QTreeWidget):
    """Cây Nguồn › thư mục con. Kéo cả nguồn / thư mục sang Danh sách xuất để thêm toàn bộ bài bên trong
    (theo thứ tự tên tự nhiên như Explorer)."""

    def __init__(self, ids_for_node):
        super().__init__()
        self.ids_for_node = ids_for_node       # (source_id, prefix) -> list[track id]
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragOnly)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setIndentation(14)

    def mimeTypes(self):
        return [MIME]

    def mimeData(self, items):
        ids: list[int] = []
        seen = set()
        for it in items:
            sid, prefix = it.data(0, Qt.UserRole)
            if sid is None:
                continue
            for i in self.ids_for_node(sid, prefix):
                if i not in seen:
                    seen.add(i)
                    ids.append(i)
        md = QMimeData()
        md.setData(MIME, QByteArray(json.dumps(ids).encode()))
        return md


class ExportList(QListWidget):
    """Danh sách xuất: kéo thả để đổi thứ tự, nhận bài kéo từ thư viện."""
    from PySide6.QtCore import Signal
    tracks_dropped = Signal(list, int)
    order_changed = Signal()

    def __init__(self):
        super().__init__()
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)

    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(MIME):
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasFormat(MIME):
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dropEvent(self, e):
        if e.mimeData().hasFormat(MIME):
            ids = json.loads(bytes(e.mimeData().data(MIME)).decode())
            pos = e.position().toPoint()
            idx = self.indexAt(pos)
            row = self.count()
            if idx.isValid():
                row = idx.row()
                if pos.y() > self.visualItemRect(self.item(row)).center().y():
                    row += 1
            self.tracks_dropped.emit(ids, row)
            e.acceptProposedAction()
        else:
            super().dropEvent(e)
            self.order_changed.emit()
