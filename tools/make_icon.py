"""Tạo biểu tượng ứng dụng (assets/app.ico) bằng Qt, không cần thư viện ngoài."""
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen

app = QGuiApplication(sys.argv)
out = Path(__file__).resolve().parents[1] / "assets"
out.mkdir(exist_ok=True)
S = 256
img = QImage(S, S, QImage.Format_ARGB32)
img.fill(Qt.transparent)
p = QPainter(img)
p.setRenderHint(QPainter.Antialiasing)
g = QLinearGradient(0, 0, S, S)
g.setColorAt(0, QColor("#6490ff"))
g.setColorAt(1, QColor("#2b3f99"))
path = QPainterPath()
path.addRoundedRect(QRectF(8, 8, S - 16, S - 16), 52, 52)
p.fillPath(path, QBrush(g))
p.setPen(Qt.NoPen)
p.setBrush(QColor("white"))
# nốt nhạc
p.drawEllipse(QRectF(62, 150, 54, 42))
p.drawEllipse(QRectF(136, 130, 54, 42))
p.drawRect(QRectF(104, 70, 12, 100))
p.drawRect(QRectF(178, 50, 12, 100))
poly = QPainterPath()
poly.moveTo(104, 70); poly.lineTo(190, 50); poly.lineTo(190, 82); poly.lineTo(104, 102); poly.closeSubpath()
p.fillPath(poly, QColor("white"))
p.end()
img.save(str(out / "app.ico"))
img.save(str(out / "app.png"))
print("ok", (out / "app.ico").stat().st_size)
