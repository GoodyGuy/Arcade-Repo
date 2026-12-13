"""The cards' faces and back, drawn with QPainter for this game (original designs: the court figures, the pips, the
back's lattice and medallion), plus the trump tokens and the dealer chip's face. ``pictures()`` gives them all as
RGBA images of one size, for the renderer's texture array; layer ``n`` is card ``n`` (0..23), then ``BACK``, the four
``TOKEN + suit`` tokens and ``CHIP``."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient, QTransform)

from .rules import RANKS, rank, suit

W, H = 512, 720  # pixels of one picture (the card is 63 x 88 in shape)
BACK, TOKEN, CHIP = 24, 25, 29
LAYERS = 30
INK = QColor(28, 24, 30)
RED = QColor(196, 30, 46)
PAPER = QColor(252, 248, 238)
GOLD = QColor(212, 164, 62)
ROBES = (QColor(40, 104, 70), QColor(204, 96, 44), QColor(170, 34, 56), QColor(38, 60, 120))  # by suit
SKIN = QColor(242, 208, 172)


def suit_colour(s: int) -> QColor:
    return RED if s in (1, 2) else INK


# --- the pips -----------------------------------------------------------------------------------------------------------

def pip_path(s: int) -> QPainterPath:
    """The suit's sign in a box from -0.5 to 0.5 (y down), its weight in the middle."""
    p = QPainterPath()
    if s == 2:  # heart
        p.moveTo(0.0, 0.46)
        p.cubicTo(-0.18, 0.28, -0.5, 0.06, -0.5, -0.17)
        p.cubicTo(-0.5, -0.38, -0.33, -0.48, -0.2, -0.48)
        p.cubicTo(-0.08, -0.48, 0.0, -0.4, 0.0, -0.28)
        p.cubicTo(0.0, -0.4, 0.08, -0.48, 0.2, -0.48)
        p.cubicTo(0.33, -0.48, 0.5, -0.38, 0.5, -0.17)
        p.cubicTo(0.5, 0.06, 0.18, 0.28, 0.0, 0.46)
    elif s == 1:  # diamond, its sides drawn in a little
        p.moveTo(0.0, -0.5)
        p.quadTo(0.16, -0.22, 0.4, 0.0)
        p.quadTo(0.16, 0.22, 0.0, 0.5)
        p.quadTo(-0.16, 0.22, -0.4, 0.0)
        p.quadTo(-0.16, -0.22, 0.0, -0.5)
    elif s == 3:  # spade
        p.moveTo(0.0, -0.5)
        p.cubicTo(0.12, -0.3, 0.5, -0.12, 0.5, 0.1)
        p.cubicTo(0.5, 0.28, 0.36, 0.36, 0.24, 0.36)
        p.cubicTo(0.14, 0.36, 0.06, 0.3, 0.03, 0.22)
        p.cubicTo(0.05, 0.34, 0.12, 0.44, 0.22, 0.5)
        p.lineTo(-0.22, 0.5)
        p.cubicTo(-0.12, 0.44, -0.05, 0.34, -0.03, 0.22)
        p.cubicTo(-0.06, 0.3, -0.14, 0.36, -0.24, 0.36)
        p.cubicTo(-0.36, 0.36, -0.5, 0.28, -0.5, 0.1)
        p.cubicTo(-0.5, -0.12, -0.12, -0.3, 0.0, -0.5)
    else:  # club: three leaves and a flared stem
        p.setFillRule(Qt.FillRule.WindingFill)
        r = 0.215
        for cx, cy in ((0.0, -0.25), (-0.25, 0.06), (0.25, 0.06)):
            p.addEllipse(QPointF(cx, cy), r, r)
        p.addEllipse(QPointF(0.0, -0.02), 0.12, 0.12)
        stem = QPainterPath()
        stem.moveTo(-0.04, 0.0)
        stem.cubicTo(-0.04, 0.3, -0.1, 0.42, -0.22, 0.5)
        stem.lineTo(0.22, 0.5)
        stem.cubicTo(0.1, 0.42, 0.04, 0.3, 0.04, 0.0)
        stem.closeSubpath()
        p = p.united(stem)
    return p


def draw_pip(p: QPainter, s: int, x: float, y: float, size: float, flip: bool = False,
             colour: QColor | None = None) -> None:
    t = QTransform()
    t.translate(x, y)
    if flip:
        t.rotate(180)
    t.scale(size, size)
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(colour or suit_colour(s))
    p.drawPath(t.map(pip_path(s)))
    p.restore()


# --- the card's paper ---------------------------------------------------------------------------------------------------

RADIUS = W * 0.062


def _paper(p: QPainter, fill) -> QRectF:  # noqa: ANN001 - a colour or a brush
    r = QRectF(1.5, 1.5, W - 3, H - 3)
    p.setPen(QPen(QColor(150, 140, 125), 3.0))
    p.setBrush(fill)
    p.drawRoundedRect(r, RADIUS, RADIUS)
    return r


def _index(p: QPainter, c: int) -> None:
    """The corner index: the rank over a small pip, top left and (turned round) bottom right."""
    s, rk = suit(c), RANKS[rank(c)]
    col = suit_colour(s)
    f = QFont("Georgia")
    f.setPixelSize(int(W * (0.17 if rk == "10" else 0.19)))
    f.setBold(True)
    if rk == "10":
        f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 88)
    for flip in (False, True):
        p.save()
        if flip:
            p.translate(W, H)
            p.rotate(180)
        p.setFont(f)
        p.setPen(col)
        box = QRectF(W * 0.015, H * 0.022, W * 0.2, W * 0.2)
        p.drawText(box, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, rk)
        draw_pip(p, s, box.center().x(), H * 0.235, W * 0.12)
        p.restore()


# --- the number cards and aces --------------------------------------------------------------------------------------------

def _pips(p: QPainter, c: int) -> None:
    s, r = suit(c), rank(c)
    x0, x1 = W * 0.33, W * 0.67
    top, bot = H * 0.19, H * 0.81
    rows = [top + (bot - top) * k / 3 for k in range(4)]
    spots = [(x, y) for x in (x0, x1) for y in rows]
    if r == 0:  # nine
        spots.append((W * 0.5, H * 0.5))
    else:  # ten
        spots += [(W * 0.5, top + (bot - top) / 6), (W * 0.5, bot - (bot - top) / 6)]
    for x, y in spots:
        draw_pip(p, s, x, y, W * 0.155, flip=y > H * 0.5 + 1)


def _ace(p: QPainter, c: int) -> None:
    s = suit(c)
    cx, cy = W * 0.5, H * 0.5
    col = suit_colour(s)
    # a fine engraved ring of leaves round the big pip
    p.save()
    p.setPen(QPen(QColor(col.red(), col.green(), col.blue(), 150), 3.0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(cx, cy), W * 0.33, W * 0.33)
    p.setPen(QPen(QColor(col.red(), col.green(), col.blue(), 90), 1.6))
    p.drawEllipse(QPointF(cx, cy), W * 0.355, W * 0.355)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(GOLD.red(), GOLD.green(), GOLD.blue(), 220))
    for k in range(24):
        a = k * math.tau / 24
        p.save()
        p.translate(cx + math.cos(a) * W * 0.343, cy + math.sin(a) * W * 0.343)
        p.rotate(math.degrees(a) + 90 + (20 if k % 2 else -20))
        p.drawEllipse(QPointF(0, 0), W * 0.012, W * 0.03)
        p.restore()
    p.restore()
    draw_pip(p, s, cx, cy, W * (0.42 if s != 1 else 0.46))
    if s == 3:  # the ace of spades keeps a white inlay, as aces of spades tend to
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(PAPER)
        p.drawEllipse(QPointF(cx, cy - W * 0.015), W * 0.05, W * 0.05)
        draw_pip(p, 3, cx, cy - W * 0.015, W * 0.06, colour=RED)
        p.restore()


# --- the court figures ----------------------------------------------------------------------------------------------------

def _outline(w: float = 3.0) -> QPen:
    pen = QPen(INK, w)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    return pen


def _figure(p: QPainter, c: int, box: QRectF) -> None:
    """One half of a court card (the upper; the lower is the same turned round): a bust that ends at the divider."""
    s, r = suit(c), rank(c)  # r: 2 jack, 3 queen, 4 king
    robe = ROBES[s]
    accent = suit_colour(s) if s in (1, 2) else QColor(52, 56, 70)
    x, y, w, h = box.x(), box.y(), box.width(), box.height()  # h is half the panel
    cx = x + w * 0.5
    hx, hy, hr = cx, y + h * 0.38, w * 0.175  # the head
    p.setPen(_outline())
    # the shoulders and robe: as wide as the panel at the divider
    robe_path = QPainterPath()
    robe_path.moveTo(x - 2, y + h + 2)
    robe_path.lineTo(x - 2, y + h * 0.84)
    robe_path.cubicTo(x + w * 0.02, y + h * 0.72, x + w * 0.16, y + h * 0.66, cx - w * 0.13, y + h * 0.64)
    robe_path.lineTo(cx + w * 0.13, y + h * 0.64)
    robe_path.cubicTo(x + w * 0.84, y + h * 0.66, x + w * 0.98, y + h * 0.72, x + w + 2, y + h * 0.84)
    robe_path.lineTo(x + w + 2, y + h + 2)
    robe_path.closeSubpath()
    g = QLinearGradient(QPointF(x, y + h * 0.6), QPointF(x + w, y + h))
    g.setColorAt(0.0, robe.lighter(118))
    g.setColorAt(1.0, robe.darker(115))
    p.setBrush(g)
    p.drawPath(robe_path)
    # the robe's gold borders and pattern
    p.setPen(QPen(GOLD.darker(110), w * 0.022))
    p.setBrush(Qt.BrushStyle.NoBrush)
    for k in (0.32, 0.68):
        p.drawLine(QPointF(x + w * k, y + h * 0.7), QPointF(x + w * (k - 0.06 if k < 0.5 else k + 0.06), y + h))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 236, 190, 150))
    for row in range(3):
        for col in range(6):
            px = x + w * (0.13 + col * 0.15 + (row % 2) * 0.075)
            py = y + h * (0.78 + row * 0.08)
            if abs(px - cx) > w * 0.2:
                p.drawEllipse(QPointF(px, py), w * 0.012, w * 0.012)
    # the collar
    p.setPen(_outline(2.4))
    collar = QPainterPath()
    if r == 2:  # jack: a folded white collar
        collar.moveTo(cx - w * 0.2, y + h * 0.64)
        collar.lineTo(cx, y + h * 0.82)
        collar.lineTo(cx + w * 0.2, y + h * 0.64)
        collar.lineTo(cx + w * 0.12, y + h * 0.6)
        collar.lineTo(cx, y + h * 0.7)
        collar.lineTo(cx - w * 0.12, y + h * 0.6)
        collar.closeSubpath()
        p.setBrush(PAPER)
    elif r == 3:  # queen: a rounded neckline with a gold band
        collar.moveTo(cx - w * 0.2, y + h * 0.63)
        collar.quadTo(cx, y + h * 0.86, cx + w * 0.2, y + h * 0.63)
        collar.quadTo(cx, y + h * 0.74, cx - w * 0.2, y + h * 0.63)
        p.setBrush(GOLD)
    else:  # king: an ermine-like fur collar
        collar.moveTo(cx - w * 0.3, y + h * 0.7)
        collar.quadTo(cx, y + h * 0.58, cx + w * 0.3, y + h * 0.7)
        collar.lineTo(cx + w * 0.26, y + h * 0.8)
        collar.quadTo(cx, y + h * 0.7, cx - w * 0.26, y + h * 0.8)
        collar.closeSubpath()
        p.setBrush(QColor(246, 242, 232))
    p.drawPath(collar)
    if r == 4:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(INK)
        for k in range(-2, 3):
            p.drawEllipse(QPointF(cx + k * w * 0.1, y + h * (0.7 - 0.03 * (2 - abs(k)) * 0.5)), w * 0.012, w * 0.02)
    # the suit as a brooch on the chest
    draw_pip(p, s, cx, y + h * 0.9, w * 0.13, colour=suit_colour(s) if s in (1, 2) else QColor(236, 226, 200))
    # the neck and head
    p.setPen(_outline())
    p.setBrush(SKIN)
    p.drawRect(QRectF(hx - hr * 0.42, hy + hr * 0.6, hr * 0.84, hr * 0.7))
    hair = (QColor(86, 54, 32), QColor(196, 140, 60), QColor(150, 150, 156))[r - 2]
    if s == 0 and r == 2:
        hair = QColor(40, 30, 26)
    if s == 1 and r == 3:
        hair = QColor(120, 50, 30)
    if r == 3:  # the queen's long hair behind the face
        p.setBrush(hair)
        back = QPainterPath()
        back.moveTo(hx - hr * 1.15, hy + hr * 1.6)
        back.cubicTo(hx - hr * 1.5, hy - hr * 0.6, hx - hr * 0.6, hy - hr * 1.35, hx, hy - hr * 1.2)
        back.cubicTo(hx + hr * 0.6, hy - hr * 1.35, hx + hr * 1.5, hy - hr * 0.6, hx + hr * 1.15, hy + hr * 1.6)
        back.closeSubpath()
        p.drawPath(back)
    p.setBrush(SKIN)
    p.drawEllipse(QPointF(hx, hy), hr * 0.92, hr * 1.08)
    # the face: a few strokes
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(INK)
    for sx in (-1, 1):
        p.drawEllipse(QPointF(hx + sx * hr * 0.36, hy - hr * 0.05), hr * 0.085, hr * 0.11)
    p.setBrush(QColor(230, 120, 110, 110))
    for sx in (-1, 1):
        p.drawEllipse(QPointF(hx + sx * hr * 0.52, hy + hr * 0.28), hr * 0.16, hr * 0.1)
    p.setPen(_outline(2.2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    for sx in (-1, 1):
        p.drawLine(QPointF(hx + sx * hr * 0.2, hy - hr * 0.3), QPointF(hx + sx * hr * 0.55, hy - hr * 0.34))
    p.drawLine(QPointF(hx, hy), QPointF(hx - hr * 0.08, hy + hr * 0.3))
    p.drawLine(QPointF(hx - hr * 0.08, hy + hr * 0.3), QPointF(hx + hr * 0.04, hy + hr * 0.32))
    mouth = QPainterPath()
    mouth.moveTo(hx - hr * 0.22, hy + hr * 0.52)
    mouth.quadTo(hx, hy + hr * 0.64, hx + hr * 0.22, hy + hr * 0.52)
    p.setPen(_outline(2.2) if r != 3 else QPen(QColor(170, 40, 50), 4.0))
    p.drawPath(mouth)
    p.setPen(_outline())
    if r == 4:  # the king's beard and moustache
        p.setBrush(hair)
        beard = QPainterPath()
        beard.moveTo(hx - hr * 0.9, hy + hr * 0.1)
        beard.cubicTo(hx - hr * 0.9, hy + hr * 1.2, hx - hr * 0.3, hy + hr * 1.55, hx, hy + hr * 1.6)
        beard.cubicTo(hx + hr * 0.3, hy + hr * 1.55, hx + hr * 0.9, hy + hr * 1.2, hx + hr * 0.9, hy + hr * 0.1)
        beard.cubicTo(hx + hr * 0.6, hy + hr * 0.5, hx + hr * 0.3, hy + hr * 0.75, hx, hy + hr * 0.72)
        beard.cubicTo(hx - hr * 0.3, hy + hr * 0.75, hx - hr * 0.6, hy + hr * 0.5, hx - hr * 0.9, hy + hr * 0.1)
        p.drawPath(beard)
        mo = QPainterPath()
        mo.moveTo(hx, hy + hr * 0.4)
        mo.cubicTo(hx - hr * 0.3, hy + hr * 0.3, hx - hr * 0.55, hy + hr * 0.45, hx - hr * 0.6, hy + hr * 0.6)
        mo.cubicTo(hx - hr * 0.3, hy + hr * 0.5, hx - hr * 0.1, hy + hr * 0.52, hx, hy + hr * 0.5)
        mo.cubicTo(hx + hr * 0.1, hy + hr * 0.52, hx + hr * 0.3, hy + hr * 0.5, hx + hr * 0.6, hy + hr * 0.6)
        mo.cubicTo(hx + hr * 0.55, hy + hr * 0.45, hx + hr * 0.3, hy + hr * 0.3, hx, hy + hr * 0.4)
        p.drawPath(mo)
    # hair on top, then what each wears on the head
    p.setBrush(hair)
    top = QPainterPath()
    top.moveTo(hx - hr * 0.95, hy - hr * 0.05)
    top.cubicTo(hx - hr * 1.0, hy - hr * 1.0, hx - hr * 0.3, hy - hr * 1.2, hx + hr * 0.2, hy - hr * 1.12)
    top.cubicTo(hx + hr * 0.8, hy - hr * 1.05, hx + hr * 1.05, hy - hr * 0.6, hx + hr * 0.95, hy - hr * 0.05)
    top.cubicTo(hx + hr * 0.7, hy - hr * 0.55, hx + hr * 0.2, hy - hr * 0.62, hx - hr * 0.2, hy - hr * 0.5)
    top.cubicTo(hx - hr * 0.5, hy - hr * 0.45, hx - hr * 0.75, hy - hr * 0.35, hx - hr * 0.95, hy - hr * 0.05)
    p.drawPath(top)
    if r == 2:  # jack: a soft cap with a feather
        p.setBrush(accent)
        cap = QPainterPath()
        cap.moveTo(hx - hr * 1.15, hy - hr * 0.55)
        cap.cubicTo(hx - hr * 1.0, hy - hr * 1.5, hx + hr * 0.9, hy - hr * 1.6, hx + hr * 1.2, hy - hr * 0.75)
        cap.quadTo(hx, hy - hr * 0.9, hx - hr * 1.15, hy - hr * 0.55)
        p.drawPath(cap)
        p.setBrush(GOLD)
        p.drawRect(QRectF(hx - hr * 1.0, hy - hr * 0.85, hr * 2.05, hr * 0.18))
        feather = QPainterPath()
        feather.moveTo(hx + hr * 0.7, hy - hr * 1.1)
        feather.cubicTo(hx + hr * 1.4, hy - hr * 2.0, hx + hr * 2.0, hy - hr * 1.9, hx + hr * 2.3, hy - hr * 2.3)
        feather.cubicTo(hx + hr * 1.9, hy - hr * 1.5, hx + hr * 1.4, hy - hr * 1.2, hx + hr * 0.7, hy - hr * 1.1)
        p.setBrush(PAPER)
        p.drawPath(feather)
    else:  # queen and king: a crown, the king's taller
        tall = 0.75 if r == 4 else 0.55
        n = 5 if r == 4 else 3
        crown = QPainterPath()
        base_y = hy - hr * 0.82
        left, right = hx - hr * 0.9, hx + hr * 0.9
        crown.moveTo(left, base_y + hr * 0.2)
        for k in range(n * 2 + 1):
            px = left + (right - left) * k / (n * 2)
            py = base_y - hr * tall if k % 2 == 1 else base_y - hr * tall * 0.35
            crown.lineTo(px, py)
        crown.lineTo(right, base_y + hr * 0.2)
        crown.closeSubpath()
        p.setBrush(GOLD)
        p.drawPath(crown)
        p.setPen(Qt.PenStyle.NoPen)
        for k in range(n):
            px = left + (right - left) * (2 * k + 1) / (n * 2)
            p.setBrush(accent if k % 2 == 0 else QColor(60, 120, 190))
            p.drawEllipse(QPointF(px, base_y - hr * tall - hr * 0.02), hr * 0.1, hr * 0.1)
        p.setBrush(accent)
        p.drawEllipse(QPointF(hx, base_y - hr * 0.05), hr * 0.13, hr * 0.1)
        p.setPen(_outline())
    # what each holds, raised beside the head
    hold_x = x + w * 0.2
    if r == 2:  # a key
        p.setPen(_outline(2.4))
        p.setBrush(GOLD)
        p.drawRect(QRectF(hold_x - w * 0.015, y + h * 0.25, w * 0.03, h * 0.42))
        p.drawEllipse(QPointF(hold_x, y + h * 0.22), w * 0.05, w * 0.05)
        p.setBrush(PAPER)
        p.drawEllipse(QPointF(hold_x, y + h * 0.22), w * 0.02, w * 0.02)
        p.setBrush(GOLD)
        p.drawRect(QRectF(hold_x, y + h * 0.56, w * 0.05, h * 0.03))
        p.drawRect(QRectF(hold_x, y + h * 0.61, w * 0.04, h * 0.03))
    elif r == 3:  # a flower
        p.setPen(QPen(QColor(50, 110, 60), w * 0.016))
        p.drawLine(QPointF(hold_x, y + h * 0.66), QPointF(hold_x, y + h * 0.26))
        p.setPen(_outline(2.0))
        p.setBrush(QColor(60, 130, 70))
        p.drawEllipse(QPointF(hold_x + w * 0.035, y + h * 0.45), w * 0.035, w * 0.016)
        p.setBrush(accent if s in (1, 2) else QColor(200, 70, 110))
        for k in range(6):
            a = k * math.tau / 6
            p.drawEllipse(QPointF(hold_x + math.cos(a) * w * 0.035, y + h * 0.22 + math.sin(a) * w * 0.035),
                          w * 0.03, w * 0.03)
        p.setBrush(GOLD)
        p.drawEllipse(QPointF(hold_x, y + h * 0.22), w * 0.025, w * 0.025)
    else:  # a sceptre with an orb
        p.setPen(_outline(2.4))
        p.setBrush(GOLD)
        p.drawRect(QRectF(hold_x - w * 0.016, y + h * 0.2, w * 0.032, h * 0.48))
        p.setBrush(accent)
        p.drawEllipse(QPointF(hold_x, y + h * 0.17), w * 0.045, w * 0.045)
        p.setBrush(GOLD)
        p.drawRect(QRectF(hold_x - w * 0.006, y + h * 0.06, w * 0.012, h * 0.07))
        p.drawRect(QRectF(hold_x - w * 0.028, y + h * 0.085, w * 0.056, h * 0.018))
    # the hand round it
    p.setPen(_outline(2.4))
    p.setBrush(SKIN)
    p.drawEllipse(QPointF(hold_x, y + h * 0.62), w * 0.045, w * 0.038)


def _court(p: QPainter, c: int) -> None:
    s = suit(c)
    panel = QRectF(W * 0.215, H * 0.115, W * 0.57, H * 0.77)
    # the frame
    p.setPen(QPen(suit_colour(s), 3.0))
    p.setBrush(QColor(248, 240, 222))
    p.drawRect(panel)
    p.save()
    p.setClipRect(panel.adjusted(1.5, 1.5, -1.5, -1.5))
    half = QRectF(panel.x(), panel.y(), panel.width(), panel.height() / 2)
    _figure(p, c, half)
    p.translate(panel.center())
    p.rotate(180)
    p.translate(-panel.center())
    _figure(p, c, half)
    p.restore()
    # the divider: a fine double line on a slant, and the frame again on top
    p.setPen(QPen(GOLD.darker(130), 2.0))
    m = panel.center().y()
    p.drawLine(QPointF(panel.left(), m + 6), QPointF(panel.right(), m - 6))
    p.setPen(QPen(suit_colour(s), 3.0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRect(panel)
    # small pips in the frame's corners, as on old courts
    draw_pip(p, s, panel.left() + W * 0.05, panel.top() + W * 0.055, W * 0.065)
    draw_pip(p, s, panel.right() - W * 0.05, panel.bottom() - W * 0.055, W * 0.065, flip=True)


def face(c: int) -> QImage:
    img = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    g = QLinearGradient(QPointF(0, 0), QPointF(W, H))
    g.setColorAt(0.0, QColor(255, 252, 244))
    g.setColorAt(1.0, QColor(246, 240, 226))
    _paper(p, g)
    r = rank(c)
    if r <= 1:
        _pips(p, c)
    elif r == 5:
        _ace(p, c)
    else:
        _court(p, c)
    _index(p, c)
    p.end()
    return img


def back() -> QImage:
    """The back: a deep teal field under a cream lattice, a white margin, a medallion with an eight-point star."""
    img = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    _paper(p, PAPER)
    field = QRectF(W * 0.07, W * 0.07, W * 0.86, H - W * 0.14)
    teal, deep, cream = QColor(26, 84, 96), QColor(16, 52, 62), QColor(236, 222, 190)
    g = QRadialGradient(field.center(), H * 0.6)
    g.setColorAt(0.0, teal.lighter(112))
    g.setColorAt(1.0, deep)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(field, W * 0.03, W * 0.03)
    p.save()
    p.setClipRect(field.adjusted(4, 4, -4, -4))
    step = W * 0.085
    p.setPen(QPen(QColor(236, 222, 190, 120), 2.2))
    n = int(H / step) + 4
    for k in range(-n, n):
        p.drawLine(QPointF(k * step, 0), QPointF(k * step + H, H))
        p.drawLine(QPointF(k * step, 0), QPointF(k * step - H, H))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(212, 164, 62, 200))
    for i in range(-2, int(W / step) + 3):
        for j in range(-2, int(H / step) + 3):
            cx, cy = field.x() + i * step + (step / 2 if j % 2 else 0), field.y() + j * step / 2
            p.drawEllipse(QPointF(cx, cy), 3.0, 3.0)
    p.restore()
    p.setPen(QPen(cream, 3.0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(field.adjusted(8, 8, -8, -8), W * 0.022, W * 0.022)
    # the medallion
    cx, cy = W / 2, H / 2
    p.setPen(QPen(cream, 4.0))
    p.setBrush(deep)
    p.drawEllipse(QPointF(cx, cy), W * 0.22, W * 0.22)
    p.setPen(QPen(GOLD, 2.0))
    p.drawEllipse(QPointF(cx, cy), W * 0.19, W * 0.19)
    star = QPainterPath()
    for k in range(16):
        a = k * math.tau / 16 - math.pi / 2
        rr = W * (0.17 if k % 2 == 0 else 0.07)
        pt = QPointF(cx + math.cos(a) * rr, cy + math.sin(a) * rr)
        if k == 0:
            star.moveTo(pt)
        else:
            star.lineTo(pt)
    star.closeSubpath()
    p.setPen(QPen(deep, 1.5))
    p.setBrush(cream)
    p.drawPath(star)
    p.setBrush(GOLD)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(cx, cy), W * 0.035, W * 0.035)
    # the four suits round the medallion
    for k, s in enumerate((3, 2, 0, 1)):
        a = k * math.tau / 4 - math.pi / 2
        draw_pip(p, s, cx + math.cos(a) * W * 0.3, cy + math.sin(a) * W * 0.3 * 1.25, W * 0.07, colour=cream)
    p.end()
    return img


def _disc(paint) -> QImage:  # noqa: ANN001
    """A round piece drawn in the middle square of a picture (the rest clear)."""
    img = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(W / 2, H / 2)
    paint(p, W / 2 - 2)
    p.end()
    return img


def token(s: int) -> QImage:
    """The trump marker: a brass token with the suit."""
    def paint(p: QPainter, r: float) -> None:
        g = QRadialGradient(QPointF(-r * 0.3, -r * 0.3), r * 1.6)
        g.setColorAt(0.0, QColor(250, 222, 140))
        g.setColorAt(0.6, QColor(206, 158, 66))
        g.setColorAt(1.0, QColor(140, 96, 34))
        p.setPen(QPen(QColor(110, 74, 26), 6.0))
        p.setBrush(g)
        p.drawEllipse(QPointF(0, 0), r - 3, r - 3)
        p.setPen(QPen(QColor(120, 82, 30, 180), 3.0))
        p.setBrush(QColor(250, 242, 222))
        p.drawEllipse(QPointF(0, 0), r * 0.74, r * 0.74)
        draw_pip(p, s, 0, 0, r * 0.95)
    return _disc(paint)


def chip() -> QImage:
    """The dealer button's top: a red clay chip with DEALER round a big D."""
    def paint(p: QPainter, r: float) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(168, 30, 40))
        p.drawEllipse(QPointF(0, 0), r - 2, r - 2)
        p.setBrush(QColor(246, 238, 220))
        for k in range(8):
            p.save()
            p.rotate(k * 45)
            p.drawRect(QRectF(-r * 0.09, -r + 2, r * 0.18, r * 0.2))
            p.restore()
        p.setPen(QPen(QColor(246, 238, 220), 4.0))
        p.setBrush(QColor(150, 24, 34))
        p.drawEllipse(QPointF(0, 0), r * 0.66, r * 0.66)
        f = QFont("Georgia")
        f.setBold(True)
        f.setPixelSize(int(r * 0.85))
        p.setFont(f)
        p.setPen(QColor(250, 242, 226))
        p.drawText(QRectF(-r, -r * 0.62, 2 * r, r * 1.2), Qt.AlignmentFlag.AlignCenter, "D")
        f.setPixelSize(int(r * 0.17))
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, r * 0.04)
        p.setFont(f)
        p.drawText(QRectF(-r, r * 0.2, 2 * r, r * 0.3), Qt.AlignmentFlag.AlignCenter, "DEALER")
    return _disc(paint)


def pictures() -> list[QImage]:
    """Every layer, in order, as RGBA8888 images W x H."""
    out = [face(c) for c in range(24)] + [back()] + [token(s) for s in range(4)] + [chip()]
    return [im.convertToFormat(QImage.Format.Format_RGBA8888) for im in out]


__all__ = ["BACK", "CHIP", "H", "LAYERS", "TOKEN", "W", "back", "chip", "draw_pip", "face", "pictures", "pip_path",
           "suit_colour", "token"]
