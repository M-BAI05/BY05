from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF


def make_icon(name: str, color: str, size: int = 20) -> QIcon:
    dpr = 2
    px = size * dpr
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(dpr)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    c = QColor(color)
    pen = QPen(c, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)
    m = s * 0.16
    w = s - 2 * m

    if name == "terminal":
        p.drawRoundedRect(QRectF(m, m + 1, w, w - 2), 2.5, 2.5)
        p.drawLine(QPointF(m + w * 0.22, m + w * 0.36), QPointF(m + w * 0.42, m + w * 0.52))
        p.drawLine(QPointF(m + w * 0.42, m + w * 0.52), QPointF(m + w * 0.22, m + w * 0.68))
        p.drawLine(QPointF(m + w * 0.52, m + w * 0.68), QPointF(m + w * 0.76, m + w * 0.68))
    elif name == "chart":
        p.drawLine(QPointF(m, m + w), QPointF(m + w, m + w))
        p.drawLine(QPointF(m, m), QPointF(m, m + w))
        pts = QPolygonF([
            QPointF(m + w * 0.08, m + w * 0.72),
            QPointF(m + w * 0.30, m + w * 0.35),
            QPointF(m + w * 0.54, m + w * 0.60),
            QPointF(m + w * 0.78, m + w * 0.18),
            QPointF(m + w * 0.96, m + w * 0.42),
        ])
        p.drawPolyline(pts)
    elif name == "commands":
        for idx, y_off in enumerate((0.22, 0.50, 0.78)):
            y = m + w * y_off
            p.drawLine(QPointF(m + w * 0.30, y), QPointF(m + w * 0.95, y))
            p.setBrush(c)
            p.drawEllipse(QPointF(m + w * 0.12, y), 1.4, 1.4)
            p.setBrush(Qt.BrushStyle.NoBrush)
    elif name == "protocol":
        cx, cy = s / 2.0, s * 0.68
        p.setBrush(c)
        p.drawEllipse(QPointF(cx, cy), 1.8, 1.8)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(cx, cy + 1.8), QPointF(cx, s - m))
        for r in (w * 0.26, w * 0.46):
            rect = QRectF(cx - r, cy - r, 2 * r, 2 * r)
            p.drawArc(rect, 35 * 16, 110 * 16)
    elif name == "tools":
        p.drawLine(QPointF(m + w * 0.20, m + w * 0.80), QPointF(m + w * 0.78, m + w * 0.22))
        p.drawEllipse(QPointF(m + w * 0.76, m + w * 0.24), w * 0.18, w * 0.18)
        p.drawLine(QPointF(m + w * 0.20, m + w * 0.24), QPointF(m + w * 0.78, m + w * 0.80))
    elif name == "settings":
        cx, cy = s / 2.0, s / 2.0
        p.drawEllipse(QPointF(cx, cy), w * 0.20, w * 0.20)
        p.drawEllipse(QPointF(cx, cy), w * 0.40, w * 0.40)
    elif name == "plug":
        p.drawLine(QPointF(m + w * 0.35, m + w * 0.15), QPointF(m + w * 0.35, m + w * 0.38))
        p.drawLine(QPointF(m + w * 0.65, m + w * 0.15), QPointF(m + w * 0.65, m + w * 0.38))
        p.drawRoundedRect(QRectF(m + w * 0.22, m + w * 0.38, w * 0.56, w * 0.34), 2.5, 2.5)
        p.drawLine(QPointF(s / 2.0, m + w * 0.72), QPointF(s / 2.0, m + w * 0.94))
    elif name == "refresh":
        rect = QRectF(m + 1, m + 1, w - 2, w - 2)
        p.drawArc(rect, 30 * 16, 280 * 16)
        p.drawLine(QPointF(m + w * 0.78, m + w * 0.12), QPointF(m + w * 0.88, m + w * 0.34))
        p.drawLine(QPointF(m + w * 0.88, m + w * 0.34), QPointF(m + w * 0.65, m + w * 0.36))
    elif name == "zoom_in":
        p.drawEllipse(QPointF(m + w * 0.42, m + w * 0.42), w * 0.32, w * 0.32)
        p.drawLine(QPointF(m + w * 0.66, m + w * 0.66), QPointF(m + w * 0.92, m + w * 0.92))
        p.drawLine(QPointF(m + w * 0.28, m + w * 0.42), QPointF(m + w * 0.56, m + w * 0.42))
        p.drawLine(QPointF(m + w * 0.42, m + w * 0.28), QPointF(m + w * 0.42, m + w * 0.56))
    elif name == "zoom_out":
        p.drawEllipse(QPointF(m + w * 0.42, m + w * 0.42), w * 0.32, w * 0.32)
        p.drawLine(QPointF(m + w * 0.66, m + w * 0.66), QPointF(m + w * 0.92, m + w * 0.92))
        p.drawLine(QPointF(m + w * 0.28, m + w * 0.42), QPointF(m + w * 0.56, m + w * 0.42))
    elif name == "send":
        poly = QPolygonF([
            QPointF(m, m + w * 0.20),
            QPointF(m + w, s / 2.0),
            QPointF(m, m + w * 0.80),
            QPointF(m + w * 0.22, s / 2.0),
        ])
        p.drawPolygon(poly)
    else:
        p.drawEllipse(QRectF(m, m, w, w))

    p.end()
    return QIcon(pm)
