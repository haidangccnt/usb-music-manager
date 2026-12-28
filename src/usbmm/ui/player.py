from __future__ import annotations

import shutil

from PySide6.QtCore import QUrl, Qt, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSlider, QWidget

from ..textutil import fmt_duration
from .workers import Worker


class PlayerBar(QFrame):
    """Nghe thử: giải nén bài được chọn ra thư mục tạm rồi phát."""
    finished = Signal()

    def __init__(self, provider):
        super().__init__()
        self.setObjectName("playerbar")
        self.provider = provider
        self.batch = None
        self.token = 0
        self.worker = None
        self.out = QAudioOutput()
        self.out.setVolume(0.7)
        self.mp = QMediaPlayer()
        self.mp.setAudioOutput(self.out)
        self.mp.positionChanged.connect(self._pos)
        self.mp.durationChanged.connect(self._dur)
        self.mp.mediaStatusChanged.connect(self._status)
        self.mp.errorOccurred.connect(self._err)
        self.mp.playbackStateChanged.connect(self._state)

        self.btn_play = QPushButton("▶")
        self.btn_play.setObjectName("icon")
        self.btn_play.setToolTip("Phát / tạm dừng")
        self.btn_play.clicked.connect(self.toggle)
        self.btn_stop = QPushButton("⏹")
        self.btn_stop.setObjectName("icon")
        self.btn_stop.setToolTip("Dừng")
        self.btn_stop.clicked.connect(self.stop)
        self.lbl = QLabel("Chọn một bài rồi bấm ▶ hoặc nhấp đúp để nghe thử")
        self.lbl.setMinimumWidth(260)
        self.lbl_t = QLabel("0:00")
        self.lbl_r = QLabel("-0:00")
        self.seek = QSlider(Qt.Horizontal)
        self.seek.setToolTip("Tua đến vị trí mong muốn")
        self.seek.sliderMoved.connect(self.mp.setPosition)
        self.vol = QSlider(Qt.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.setValue(70)
        self.vol.setFixedWidth(100)
        self.vol.setToolTip("Âm lượng")
        self.vol.valueChanged.connect(lambda v: self.out.setVolume(v / 100))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 8, 14, 8)
        lay.setSpacing(10)
        for w in (self.btn_play, self.btn_stop, self.lbl, self.lbl_t, self.seek, self.lbl_r, QLabel("🔊"), self.vol):
            lay.addWidget(w)
        lay.setStretchFactor(self.seek, 1)

    # ---- điều khiển
    def play_track(self, track):
        self.token += 1
        tok = self.token
        self._release()
        self.lbl.setText(f"Đang chuẩn bị: {track.shown_title}…")
        label = track.shown_title + (f" — {track.artist}" if track.artist else "")

        def job(progress, cancel):
            return self.provider.materialize([track])

        w = Worker(job, self)
        self.worker = w

        def done(batch):
            if tok != self.token:
                batch.cleanup()
                return
            self.batch = batch
            if track.id in batch.errors:
                self.lbl.setText("⚠ " + batch.errors[track.id])
                return
            self.lbl.setText(label)
            self.mp.setSource(QUrl.fromLocalFile(str(batch.paths[track.id])))
            self.mp.play()

        w.done.connect(done)
        w.failed.connect(lambda m: self.lbl.setText("⚠ " + m))
        w.start()

    def _release(self):
        self.mp.stop()
        self.mp.setSource(QUrl())
        if self.batch is not None:
            self.batch.cleanup()
            self.batch = None

    def toggle(self):
        if self.mp.playbackState() == QMediaPlayer.PlayingState:
            self.mp.pause()
        else:
            self.mp.play()

    def stop(self):
        self.token += 1
        self._release()
        self.lbl.setText("Đã dừng")

    def shutdown(self):
        self.token += 1
        self._release()

    # ---- tín hiệu
    def _pos(self, p):
        if not self.seek.isSliderDown():
            self.seek.setValue(p)
        d = self.mp.duration()
        self.lbl_t.setText(fmt_duration(p / 1000))
        self.lbl_r.setText("-" + fmt_duration(max(0, d - p) / 1000))

    def _dur(self, d):
        self.seek.setRange(0, d)

    def _state(self, s):
        self.btn_play.setText("⏸" if s == QMediaPlayer.PlayingState else "▶")

    def _status(self, s):
        if s == QMediaPlayer.EndOfMedia:
            self.finished.emit()

    def _err(self, err, msg=""):
        self.lbl.setText("⚠ Không phát được file này" + (f": {msg}" if msg else ""))
