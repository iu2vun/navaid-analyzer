"""
gui/indicators.py — strumenti grafici: rosa VOR, croce CDI/GS dell'ILS,
spie dei marker. QWidget con paintEvent, senza dipendenze extra.
"""
from __future__ import annotations
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPainter, QPen, QBrush, QColor, QFont
from PySide6.QtWidgets import QWidget


class VORCompass(QWidget):
    """Rosa dei venti con ago sulla radiale corrente."""
    def __init__(self):
        super().__init__()
        self.radial = 0.0
        self.setMinimumSize(130, 130)
        self.setMaximumSize(180, 180)

    def set_radial(self, deg: float):
        self.radial = deg % 360.0
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy, r = w / 2, h / 2, min(w, h) / 2 - 16
        p.setPen(QPen(QColor("#445"), 2))
        p.setBrush(QColor("#0d1117"))
        p.drawEllipse(QPointF(cx, cy), r, r)
        # tacche ogni 30 deg
        p.save(); p.translate(cx, cy)
        for a in range(0, 360, 30):
            p.save(); p.rotate(a)
            p.setPen(QPen(QColor("#789"), 2))
            p.drawLine(0, int(-r), 0, int(-r + 12))
            p.setPen(QColor("#9ab")); p.setFont(QFont("monospace", 8))
            lbl = {0: "N", 90: "E", 180: "S", 270: "W"}.get(a, str(a))
            p.drawText(QRectF(-15, -r + 14, 30, 14), Qt.AlignCenter, lbl)
            p.restore()
        # ago radiale
        p.rotate(self.radial)
        p.setPen(QPen(QColor("#2ecc71"), 4))
        p.drawLine(0, 0, 0, int(-r + 18))
        p.setBrush(QColor("#2ecc71")); p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(0, 0), 5, 5)
        p.restore()
        p.setPen(QColor("#2ecc71")); p.setFont(QFont("monospace", 16, QFont.Bold))
        p.drawText(QRectF(0, h - 24, w, 22), Qt.AlignCenter, f"{self.radial:05.1f}\u00b0")


class CDIIndicator(QWidget):
    """Croce CDI (verticale = localizer) + ago glideslope (orizzontale)."""
    def __init__(self):
        super().__init__()
        self.loc = 0.0   # -1..+1
        self.gs = 0.0    # -1..+1
        self.setMinimumSize(130, 130)
        self.setMaximumSize(180, 180)

    def set_deflection(self, loc: float, gs: float):
        self.loc = max(-1.2, min(1.2, loc))
        self.gs = max(-1.2, min(1.2, gs))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy, r = w / 2, h / 2, min(w, h) / 2 - 16
        p.setPen(QPen(QColor("#445"), 2)); p.setBrush(QColor("#0d1117"))
        p.drawEllipse(QPointF(cx, cy), r, r)
        # punti di scala
        p.setPen(QPen(QColor("#566"), 1))
        for k in (-1, -0.5, 0.5, 1):
            p.drawEllipse(QPointF(cx + k * r * 0.8, cy), 3, 3)
            p.drawEllipse(QPointF(cx, cy + k * r * 0.8), 3, 3)
        # ago localizer (verticale, si sposta in orizzontale)
        x = cx + self.loc * r * 0.8
        p.setPen(QPen(QColor("#3498db"), 4))
        p.drawLine(int(x), int(cy - r * 0.7), int(x), int(cy + r * 0.7))
        # ago glideslope (orizzontale, si sposta in verticale)
        y = cy - self.gs * r * 0.8
        p.setPen(QPen(QColor("#e67e22"), 4))
        p.drawLine(int(cx - r * 0.7), int(y), int(cx + r * 0.7), int(y))


class MarkerLamps(QWidget):
    """Tre spie marker: OM (blu) / MM (ambra) / IM (bianco)."""
    COLS = {"OM": "#2980d9", "MM": "#e8a300", "IM": "#dddddd"}

    def __init__(self):
        super().__init__()
        self.active = ""
        self.setMinimumSize(170, 70)
        self.setMaximumHeight(80)

    def set_active(self, marker: str):
        self.active = marker
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        n = 3; gap = w / n
        for i, mk in enumerate(("OM", "MM", "IM")):
            cx = gap * (i + 0.5); cy = h / 2; r = min(gap, h) / 2 - 12
            on = (self.active == mk)
            col = QColor(self.COLS[mk]) if on else QColor("#222831")
            p.setBrush(QBrush(col)); p.setPen(QPen(QColor("#566"), 2))
            p.drawEllipse(QPointF(cx, cy - 6), r, r)
            p.setPen(QColor("#9ab") if not on else QColor("#fff"))
            p.setFont(QFont("monospace", 9, QFont.Bold))
            p.drawText(QRectF(cx - gap / 2, cy + r - 4, gap, 16),
                       Qt.AlignCenter, mk)
