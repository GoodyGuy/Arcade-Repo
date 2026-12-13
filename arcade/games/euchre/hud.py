"""Everything EUCHRE paints over the 3D view with QPainter, in the widget's own (logical) pixels so the text is sharp at
any display scaling: the title and seat screen, the online pages and the lobby, and at the table the score, trump,
name tags, speech bubbles, the bidding buttons, the hand's summary, the game's end, notes and chat. The character
screens (the creator, the roster, the choice of opponents) are in screens.py.

``layout`` lists the buttons of the screen as it is now (rectangle, what it does, its words, how it looks); the
widget uses the same list to know what was clicked, so painting and clicking can never disagree."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen

from app.arcade.base import font

from . import ai, cardart, findmatch, rooms, rules
from .scene import TABLE_Y, ease, sdir

GOLD = QColor(226, 182, 92)
CREAM = QColor(244, 236, 220)
DIM = QColor(190, 176, 150)
PANEL = QColor(24, 19, 15, 226)
RED = QColor(232, 96, 84)
GREEN = QColor(120, 200, 140)
SUIT_SYM = ("♣", "♦", "♥", "♠")
TEAM_SHORT = ("N/S", "E/W")


def serif(size: float, bold: bool = True) -> QFont:
    return font(size, bold, "Georgia")


def _summary_rect(w: float, h: float, s: float) -> QRectF:
    """The hand's (and the game's) summary: low down, so the view from above shows the table and you over it."""
    return QRectF(w / 2 - 330 * s, h - 360 * s, 660 * s, 330 * s)


class Button:
    __slots__ = ("id", "kind", "label", "on", "rect")

    def __init__(self, rect: QRectF, bid: str, label: str, kind: str = "plain", on: bool = False) -> None:
        self.rect, self.id, self.label, self.kind, self.on = rect, bid, label, kind, on


def rounded(p: QPainter, r: QRectF, radius: float, fill, pen=None) -> None:  # noqa: ANN001
    path = QPainterPath()
    path.addRoundedRect(r, radius, radius)
    p.setPen(pen if pen is not None else Qt.PenStyle.NoPen)
    p.setBrush(fill)
    p.drawPath(path)


def text(p: QPainter, r: QRectF, s: str, f: QFont, col: QColor, align=Qt.AlignmentFlag.AlignCenter,  # noqa: ANN001
         shadow: bool = False) -> None:
    p.setFont(f)
    if shadow:
        p.setPen(QColor(0, 0, 0, 170))
        p.drawText(r.translated(1.5, 1.5), int(align), s)
    p.setPen(col)
    p.drawText(r, int(align), s)


def suit_colour(s: int) -> QColor:
    return QColor(214, 58, 52) if rules.is_red(s) else QColor(30, 30, 34)


TITLE_H = 784  # the title panel's height (unscaled)
ROOM_RANDOM_BLURB = "A different place every game"


def room_name(choice: str) -> str:
    """A room choice as the title screen and the picker name it."""
    return "Random" if choice == rooms.RANDOM else rooms.ROOMS[rooms.clean(choice)]["title"]


TAG_R = 0.7  # m from the table's middle: where a seat's name tag sits in the view from above (the table's edge)


class Hud:
    def __init__(self) -> None:
        self.buttons: list = []
        self.hover = ""
        self._faces: dict = {}  # (card, width) -> its picture at that size (the last-trick panel)
        self._room_pics: dict = {}  # room id -> its picture for the picker (None: there is none)

    # --- buttons ---------------------------------------------------------------------------------------------------------

    def hit(self, x: float, y: float) -> str:
        for b in reversed(self.buttons):
            if b.rect.contains(QPointF(x, y)) and b.kind not in ("label", "disabled"):
                return b.id
        return ""

    def _btn(self, p: QPainter, b: Button, s: float) -> None:
        hov = self.hover == b.id
        r = b.rect
        if b.kind in ("card", "area"):  # (painted by screens.py)
            return
        if b.kind == "roomtile":
            self._room_tile(p, b, s, hov)
            return
        if b.kind == "swatch":
            rounded(p, r.adjusted(2 * s, 2 * s, -2 * s, -2 * s), 6 * s, QColor(b.label),
                    QPen(GOLD if b.on else (CREAM if hov else QColor(20, 16, 12)), (3.0 if b.on else 1.4) * s))
            return
        if b.kind == "opt":
            fill = QColor(226, 182, 92, 235) if b.on else (QColor(70, 58, 44, 235) if hov else QColor(40, 33, 26, 235))
            rounded(p, r, 6 * s, fill, QPen(QColor(150, 118, 64) if not b.on else GOLD, 1.2 * s))
            text(p, r, b.label, font(15 * s, b.on), QColor(40, 26, 10) if b.on else CREAM)
            return
        if b.kind == "field":
            rounded(p, r, 6 * s, QColor(12, 10, 8, 235), QPen(GOLD if b.on else QColor(120, 100, 70), 1.6 * s))
            shown = b.label
            if b.on and int(time.monotonic() * 2.4) % 2 == 0:
                shown += "|"
            text(p, r.adjusted(12 * s, 0, -8 * s, 0), shown, font(19 * s), CREAM if b.label or b.on else DIM,
                 Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
            return
        if b.kind == "primary":
            g = QLinearGradient(r.topLeft(), r.bottomLeft())
            g.setColorAt(0, QColor(236, 196, 104) if not hov else QColor(250, 214, 126))
            g.setColorAt(1, QColor(186, 134, 52) if not hov else QColor(206, 152, 64))
            rounded(p, r, 8 * s, g, QPen(QColor(110, 74, 26), 1.4 * s))
            text(p, r, b.label, font(21 * s, True), QColor(40, 26, 10))
            return
        if b.kind == "seg":
            fill = QColor(226, 182, 92, 235) if b.on else (QColor(70, 58, 44, 235) if hov else QColor(40, 33, 26, 235))
            rounded(p, r, 6 * s, fill, QPen(QColor(150, 118, 64) if not b.on else GOLD, 1.2 * s))
            text(p, r, b.label, font(17 * s, b.on), QColor(40, 26, 10) if b.on else CREAM)
            return
        if b.kind == "suit":
            fill = QColor(250, 244, 230) if not hov else QColor(255, 252, 240)
            rounded(p, r, 8 * s, fill, QPen(GOLD if (hov or b.on) else QColor(120, 100, 70), (3.0 if b.on else 1.4) * s))
            st = int(b.id.split(":")[1])
            sym_r = QRectF(r.left(), r.top(), r.height() * 1.05, r.height())
            text(p, sym_r.adjusted(6 * s, 0, 0, 0), SUIT_SYM[st], font(30 * s, True), suit_colour(st))
            text(p, r.adjusted(r.height() * 0.95, 0, -6 * s, 0), b.label, font(18 * s, True), QColor(40, 30, 20),
                 Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
            return
        if b.kind == "toggle":
            fill = QColor(120, 40, 36, 240) if b.on else (QColor(70, 58, 44, 240) if hov else QColor(40, 33, 26, 240))
            rounded(p, r, 8 * s, fill, QPen(RED if b.on else QColor(150, 118, 64), (2.2 if b.on else 1.2) * s))
            text(p, r, b.label, font(18 * s, True), CREAM)
            return
        if b.kind == "row":
            fill = QColor(70, 58, 44, 230) if hov else QColor(36, 30, 24, 230)
            rounded(p, r, 6 * s, fill, QPen(QColor(120, 100, 70), 1.0 * s))
            text(p, r.adjusted(12 * s, 0, -12 * s, 0), b.label, font(17 * s), CREAM,
                 Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
            return
        if b.kind == "disabled":
            rounded(p, r, 8 * s, QColor(40, 34, 28, 200), QPen(QColor(90, 76, 56), 1.0 * s))
            text(p, r, b.label, font(19 * s), QColor(130, 118, 98))
            return
        fill = QColor(76, 62, 46, 245) if hov else QColor(46, 38, 30, 245)
        rounded(p, r, 8 * s, fill, QPen(GOLD if (hov or b.on) else QColor(150, 118, 64), (2.4 if b.on else 1.3) * s))
        text(p, r, b.label, font(19 * s, True), CREAM)

    # --- the layout of each screen -------------------------------------------------------------------------------------

    def layout(self, g, w: float, h: float) -> list:  # noqa: ANN001 - the game
        s = g.ui_scale()
        B = []
        scr = g.screen
        if scr == "title":
            B = self._title_buttons(g, w, h, s)
        elif scr == "rooms":
            B = self._rooms_buttons(g, w, h, s)
        elif scr == "online":
            B = self._online_buttons(g, w, h, s)
        elif scr == "lobby":
            B = self._lobby_buttons(g, w, h, s)
        elif scr == "table":
            B = self._table_buttons(g, w, h, s)
        else:
            from . import screens
            B = screens.layout(g, w, h, s)
        self.buttons = B
        return B

    def _panel_rect(self, w: float, h: float, pw: float, ph: float) -> QRectF:
        return QRectF((w - pw) / 2, max((h - ph) / 2, 8), pw, ph)

    def _rows(self, x: float, y: float, s: float, label_w: float, rows: list, out: list, seg_w: float = 104) -> float:
        """Rows of (label, [(id, text, on), ...]) as segmented choices; the y below them."""
        for label, opts in rows:
            out.append(Button(QRectF(x, y, label_w, 40 * s), "", label, "label"))
            bx = x + label_w
            for bid, t, on in opts:
                r = QRectF(bx, y + 2 * s, seg_w * s, 36 * s)
                out.append(Button(r, bid, t, "seg", on))
                bx += (seg_w + 6) * s
            y += 46 * s
        return y

    def _title_buttons(self, g, w, h, s) -> list:  # noqa: ANN001
        st = g.settings
        pw, ph = 640 * s, TITLE_H * s
        P = self._panel_rect(w, h, pw, ph)
        out = []
        x, y = P.left() + 36 * s, P.top() + 150 * s
        out.append(Button(QRectF(x, y, 200 * s, 42 * s), "", "Your name", "label"))
        out.append(Button(QRectF(x + 200 * s, y, 330 * s, 42 * s), "field:name", st["name"], "field",
                          g.focus == "name"))
        y += 54 * s
        out.append(Button(QRectF(x, y, 200 * s, 42 * s), "", "Characters", "label"))
        out.append(Button(QRectF(x + 200 * s, y, 160 * s, 42 * s), "t_do:me", "My character"))
        out.append(Button(QRectF(x + 370 * s, y, 160 * s, 42 * s), "t_do:roster", "All characters"))
        y += 52 * s
        opp = ", ".join(g.cast.name(ch["who"]) for ch in g.cast.chairs)
        out.append(Button(QRectF(x, y, 200 * s, 42 * s), "", "Opponents", "label"))
        out.append(Button(QRectF(x + 200 * s, y, 330 * s, 42 * s), "t_do:setup",
                          opp if len(opp) <= 28 else "Choose opponents"))
        y += 52 * s
        out.append(Button(QRectF(x, y, 200 * s, 42 * s), "", "Room", "label"))
        out.append(Button(QRectF(x + 200 * s, y, 330 * s, 42 * s), "rooms", room_name(st["room"])))
        y += 56 * s
        rows = [
            ("Game to", [(f"target:{t}", f"{t} points", st["target"] == t) for t in (5, 7, 10)]),
            ("Stick the dealer", [("stick:1", "On", st["stick"]), ("stick:0", "Off", not st["stick"])]),
            ("Computer speed", [(f"pace:{k}", k.capitalize(), st["pace"] == k) for k in ("relaxed", "normal", "quick")]),
            ("Hints", [("hints:1", "On", st["hints"]), ("hints:0", "Off", not st["hints"])]),
            ("Graphics", [(f"quality:{i}", n, st["quality"] == i) for i, n in enumerate(("Low", "Medium", "High"))]),
        ]
        y = self._rows(x, y, s, 200 * s, rows, out)
        y += 18 * s
        bw = (pw - 72 * s - 24 * s) / 3
        out.append(Button(QRectF(x, y, bw, 54 * s), "deal", "Deal me in", "primary"))
        out.append(Button(QRectF(x + bw + 12 * s, y, bw, 54 * s), "continue", "Continue game",
                          "plain" if g.saved_table else "disabled"))
        out.append(Button(QRectF(x + 2 * (bw + 12 * s), y, bw, 54 * s), "online", "Play online"))
        return out

    def _online_buttons(self, g, w, h, s) -> list:  # noqa: ANN001
        pw, ph = 760 * s, 700 * s
        P = self._panel_rect(w, h, pw, ph)
        out = []
        x, y = P.left() + 36 * s, P.top() + 110 * s
        out.append(Button(QRectF(x, y, 180 * s, 42 * s), "", "Your name", "label"))
        out.append(Button(QRectF(x + 180 * s, y, 320 * s, 42 * s), "field:net_name", g.net_name, "field",
                          g.focus == "net_name"))
        out.append(Button(QRectF(x + 520 * s, y, 168 * s, 42 * s), "find", "Find Match", "primary"))
        y += 70 * s
        out.append(Button(QRectF(x, y, 300 * s, 30 * s), "", "Host a table", "label"))
        y += 36 * s
        out.append(Button(QRectF(x, y, 180 * s, 40 * s), "", "Open to the internet", "label"))
        out.append(Button(QRectF(x + 180 * s, y + 2 * s, 90 * s, 36 * s), "internet:1", "Yes", "seg", g.net_internet))
        out.append(Button(QRectF(x + 276 * s, y + 2 * s, 90 * s, 36 * s), "internet:0", "No", "seg", not g.net_internet))
        y += 48 * s
        out.append(Button(QRectF(x, y, 180 * s, 42 * s), "", "Password", "label"))
        out.append(Button(QRectF(x + 180 * s, y, 320 * s, 42 * s), "field:net_pass", g.net_pass, "field",
                          g.focus == "net_pass"))
        out.append(Button(QRectF(x + 520 * s, y, 168 * s, 42 * s), "host", "Host a table", "primary"))
        y += 76 * s
        out.append(Button(QRectF(x, y, 400 * s, 30 * s), "", "Join a table", "label"))
        y += 36 * s
        out.append(Button(QRectF(x, y, 180 * s, 42 * s), "", "Address or code", "label"))
        out.append(Button(QRectF(x + 180 * s, y, 320 * s, 42 * s), "field:net_addr", g.net_addr, "field",
                          g.focus == "net_addr"))
        out.append(Button(QRectF(x + 520 * s, y, 168 * s, 42 * s), "join", "Join", "primary"))
        y += 60 * s
        out.append(Button(QRectF(x, y, 500 * s, 28 * s), "", "Tables on your network", "label"))
        y += 32 * s
        for i, card in enumerate(g.lan[:4]):
            out.append(Button(QRectF(x, y, pw - 72 * s, 36 * s), f"lan:{i}",
                              f"{card.get('name', '?')}  ·  {card.get('address', '')}  ·  "
                              f"{card.get('players', 1)} at the table", "row"))
            y += 40 * s
        out.append(Button(QRectF(P.right() - 36 * s - 150 * s, P.bottom() - 66 * s, 150 * s, 46 * s), "back", "Back"))
        return out

    def _lobby_seat_rects(self, w: float, h: float, s: float) -> list:
        cx, cy = w / 2, h * 0.43
        bw, bh = 270 * s, 112 * s
        dx, dy = 230 * s, 130 * s
        # seats by compass: South bottom, West left, North top, East right
        return [QRectF(cx - bw / 2, cy + dy - bh / 2, bw, bh), QRectF(cx - dx - bw, cy - bh / 2, bw, bh),
                QRectF(cx - bw / 2, cy - dy - bh / 2, bw, bh), QRectF(cx + dx, cy - bh / 2, bw, bh)]

    def _lobby_buttons(self, g, w, h, s) -> list:  # noqa: ANN001
        out = []
        link = g.link
        host = link is not None and link.is_host
        lv = g.lobby_now()
        if lv is None:
            out.append(Button(QRectF(w / 2 - 80 * s, h * 0.8, 160 * s, 46 * s), "leave", "Leave"))
            return out
        rects = self._lobby_seat_rects(w, h, s)
        for i, r in enumerate(rects):
            st = lv["seats"][i]
            out.append(Button(r, f"seat:{i}" if host else "", "", "label"))
            if not st["human"] and host:  # the computer's player: who, how well and how boldly it plays
                out.append(Button(QRectF(r.left() + 8 * s, r.top() + 30 * s, 34 * s, 30 * s), f"who:{i}:-1", "◀"))
                out.append(Button(QRectF(r.right() - 42 * s, r.top() + 30 * s, 34 * s, 30 * s), f"who:{i}:1", "▶"))
                out.append(Button(QRectF(r.left() + 8 * s, r.bottom() - 38 * s, 34 * s, 30 * s), f"lvdown:{i}",
                                  "◀"))
                out.append(Button(QRectF(r.left() + 130 * s, r.bottom() - 38 * s, 34 * s, 30 * s), f"lvup:{i}",
                                  "▶"))
                out.append(Button(QRectF(r.left() + 172 * s, r.bottom() - 38 * s, r.width() - 180 * s, 30 * s),
                                  f"sty:{i}", ai.STYLE_NAMES[st.get("style", "balanced")], "opt"))
        o = lv["opts"]
        x, y = w / 2 - 360 * s, h * 0.43 + 230 * s
        rows = [("Game to", [(f"o_target:{t}", str(t), o["target"] == t) for t in rules.TARGETS]),
                ("Stick the dealer", [("o_stick:1", "On", o["stick"]), ("o_stick:0", "Off", not o["stick"])]),
                ("Hints allowed", [("o_hints:1", "On", o["hints"]), ("o_hints:0", "Off", not o["hints"])]),
                ("Turn timer", [(f"o_turn:{t}", f"{t} s", o["turn"] == t) for t in (30, 60, 90, 120)])]
        if not host:
            rows = [(lab, [("", t, on) for _bid, t, on in opts]) for lab, opts in rows]
        self._rows(x, y, s, 170 * s, rows, out, seg_w = 80)
        out.append(Button(QRectF(x, y + 4 * 46 * s, 500 * s, 36 * s), "",
                          f"Room: {rooms.ROOMS[g.room_now()]['title']}", "label"))  # (the host's, for everybody)
        if not host:
            for b in out:
                if b.kind == "seg":
                    b.kind = "seg"  # shown, but not clickable (no id)
        bx = w / 2 + 230 * s
        if host:
            out.append(Button(QRectF(bx, y + 40 * s, 200 * s, 56 * s), "start", "Start the game", "primary"))
        out.append(Button(QRectF(bx, y + 110 * s, 200 * s, 46 * s), "leave", "Leave"))
        return out

    def _table_buttons(self, g, w, h, s) -> list:  # noqa: ANN001
        out = []
        v = g.view
        if v is None:
            return out
        me = g.me
        ph = v["phase"]
        cy = h * 0.63
        out += self._view_buttons(g, w, h, s)
        if g.summary_shown():
            return out + self._summary_buttons(g, w, h, s)
        if ph in ("done", "over"):
            return out
        if v["turn"] != me or v.get("busy") or g.scene_busy():
            return out
        hint = g.hint_action()
        if ph == "bid1":
            dealer = v["dealer"] == me
            words = ("Pick it up" if dealer else "Order it up")
            bw = 190 * s
            x0 = w / 2 - (bw * 3 + 24 * s) / 2
            out.append(Button(QRectF(x0, cy, bw, 52 * s), "bid:pass", "Pass  (P)", "plain", hint == ("pass",)))
            out.append(Button(QRectF(x0 + bw + 12 * s, cy, bw, 52 * s), "bid:order", f"{words}  (O)", "primary",
                              hint is not None and hint[0] == "order"))
            out.append(Button(QRectF(x0 + 2 * (bw + 12 * s), cy, bw, 52 * s), "bid:alone",
                              "Go alone  (A)" + ("  ✓" if g.alone else ""), "toggle", g.alone))
        elif ph == "bid2":
            suits = [st for st in range(4) if st != rules.suit(v["turned_down"])]
            stuck = v["stick"] and v["dealer"] == me
            n = len(suits) + (0 if stuck else 1) + 1
            bw = 168 * s
            x0 = w / 2 - (bw * n + 12 * s * (n - 1)) / 2
            x = x0
            for st in suits:
                on = hint is not None and hint[0] == "call" and hint[1] == st
                out.append(Button(QRectF(x, cy, bw, 52 * s), f"call:{st}", f"{rules.SUIT_NAMES[st]} ({'CDHS'[st]})",
                                  "suit", on))
                x += bw + 12 * s
            if not stuck:
                out.append(Button(QRectF(x, cy, bw, 52 * s), "bid:pass", "Pass  (P)", "plain", hint == ("pass",)))
                x += bw + 12 * s
            out.append(Button(QRectF(x, cy, bw, 52 * s), "bid:alone", "Alone  (A)" + ("  ✓" if g.alone else ""),
                              "toggle", g.alone))
        return out

    def _view_buttons(self, g, w, h, s) -> list:  # noqa: ANN001
        """Bottom right (online: above the chat): the view from above, and the last trick."""
        bw, bh = 200 * s, 38 * s
        x = w - 18 * s - bw
        y = h - 18 * s - bh - (236 * s if g.link is not None else 0)
        out = [Button(QRectF(x, y, bw, bh), "top", "View from above  (V)", "opt", g.settings["top"])]
        if g.can_peek():
            out.append(Button(QRectF(x, y - bh - 8 * s, bw, bh), "peek", "Last trick  (L)", "opt", g.peek_click))
        return out

    def _summary_buttons(self, g, w, h, s) -> list:  # noqa: ANN001
        out = []
        v = g.view
        P = _summary_rect(w, h, s)
        y = P.bottom() - 74 * s
        if v["phase"] == "over":
            if g.link is None or g.link.is_host:
                out.append(Button(QRectF(P.center().x() - 250 * s, y, 240 * s, 54 * s), "again", "Play again",
                                  "primary"))
                out.append(Button(QRectF(P.center().x() + 10 * s, y, 240 * s, 54 * s), "quit",
                                  "Back to the lobby" if g.link is not None else "Title screen"))
            else:
                out.append(Button(QRectF(P.center().x() - 120 * s, y, 240 * s, 54 * s), "quit", "Leave the table"))
        elif g.me not in v.get("ready", []):
            out.append(Button(QRectF(P.center().x() - 130 * s, y, 260 * s, 54 * s), "next", "Next hand  (Space)",
                              "primary"))
        return out

    # --- painting ----------------------------------------------------------------------------------------------------

    def paint(self, p: QPainter, g, w: float, h: float) -> None:  # noqa: ANN001
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        s = g.ui_scale()
        self.layout(g, w, h)
        scr = g.screen
        from . import screens
        if scr == "table":
            self._table(p, g, w, h, s)
        else:
            if scr != "creator":  # (the creator's character is shown as it is)
                p.fillRect(QRectF(0, 0, w, h), QColor(8, 6, 5, 120))
            if scr == "title":
                self._title(p, g, w, h, s)
            elif scr == "rooms":
                self._rooms(p, g, w, h, s)
            elif scr == "online":
                self._online(p, g, w, h, s)
            elif scr == "lobby":
                self._lobby(p, g, w, h, s)
            else:
                screens.paint(p, g, w, h, s)
        for b in self.buttons:
            if b.kind != "label":
                self._btn(p, b, s)
            elif b.label:
                text(p, b.rect, b.label, font(18 * s), DIM, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        if scr in ("creator", "roster", "setup"):
            screens.paint_over(p, self, g, w, h, s)
        self._toasts(p, g, w, h, s)
        if g.link is not None:
            self._chat(p, g, w, h, s)
        line = findmatch.notice(g)
        if line:  # FIND MATCH: the host is moving (or just moved)
            f = font(20 * s, True)
            tw = QFontMetricsF(f).horizontalAdvance(line) + 48 * s
            r = QRectF((w - tw) / 2, 110 * s, tw, 44 * s)
            rounded(p, r, 10 * s, QColor(24, 19, 15, 235), QPen(GOLD, 1.6 * s))
            text(p, r, line, f, GOLD)

    def _title(self, p: QPainter, g, w, h, s) -> None:  # noqa: ANN001
        P = self._panel_rect(w, h, 640 * s, TITLE_H * s)
        rounded(p, P, 14 * s, PANEL, QPen(QColor(150, 118, 64, 200), 1.5 * s))
        text(p, QRectF(P.left(), P.top() + 24 * s, P.width(), 70 * s), "EUCHRE", serif(60 * s), GOLD, shadow=True)
        partner = g.cast.name(g.cast.chairs[1]["who"])
        text(p, QRectF(P.left(), P.top() + 92 * s, P.width(), 30 * s),
             f"Four at a round table. {partner}, across from you, is your partner.", font(18 * s, False), DIM)
        st = g.stats
        if st.get("played"):
            text(p, QRectF(P.left(), P.bottom() - 46 * s, P.width(), 30 * s),
                 f"Games won: {st.get('won', 0)} of {st.get('played', 0)}", font(16 * s), DIM)
        else:
            text(p, QRectF(P.left(), P.bottom() - 46 * s, P.width(), 30 * s),
                 "Click a card to play it  ·  1-5 also play  ·  Esc pauses", font(16 * s), DIM)

    # --- the room picker ------------------------------------------------------------------------------------------------

    def _rooms_grid(self, w: float, h: float, s: float) -> list:
        """The tiles' places: four across, two down (every room and "random")."""
        tw, th, gap = 300 * s, 196 * s, 18 * s
        cols = 4
        ids = list(rooms.ORDER) + [rooms.RANDOM]
        rows_n = (len(ids) + cols - 1) // cols
        x0 = (w - (cols * tw + (cols - 1) * gap)) / 2
        y0 = max((h - (rows_n * th + (rows_n - 1) * gap)) / 2, 120 * s)
        return [(rid, QRectF(x0 + (i % cols) * (tw + gap), y0 + (i // cols) * (th + gap), tw, th))
                for i, rid in enumerate(ids)]

    def _rooms_buttons(self, g, w, h, s) -> list:  # noqa: ANN001
        out = [Button(r, f"room:{rid}", room_name(rid), "roomtile", g.settings["room"] == rid)
               for rid, r in self._rooms_grid(w, h, s)]
        last = out[-1].rect
        out.append(Button(QRectF(w / 2 - 80 * s, last.bottom() + 70 * s, 160 * s, 46 * s), "back", "Back"))
        return out

    def _room_pic(self, rid: str):  # noqa: ANN202
        if rid not in self._room_pics:
            img = QImage(str(rooms.files(rid)["thumb"])) if rid in rooms.ROOMS else QImage()
            self._room_pics[rid] = None if img.isNull() else img
        return self._room_pics[rid]

    def _room_tile(self, p: QPainter, b: Button, s: float, hov: bool) -> None:
        r = b.rect
        rid = b.id.partition(":")[2]
        pic_r = QRectF(r.left(), r.top(), r.width(), r.height() - 34 * s)
        path = QPainterPath()
        path.addRoundedRect(r, 10 * s, 10 * s)
        p.save()
        p.setClipPath(path)
        p.fillRect(r, QColor(30, 25, 20, 245))
        img = self._room_pic(rid)
        if img is not None:
            p.drawImage(pic_r, img)
        else:  # "random" (or a room without its picture): a big question mark
            text(p, pic_r, "?" if rid == rooms.RANDOM else "", serif(72 * s), GOLD)
        p.fillRect(QRectF(r.left(), pic_r.bottom(), r.width(), 34 * s), QColor(20, 16, 12, 235))
        p.restore()
        text(p, QRectF(r.left(), pic_r.bottom(), r.width(), 34 * s), b.label, font(17 * s, b.on), GOLD if b.on else CREAM)
        rounded(p, r, 10 * s, QColor(0, 0, 0, 0), QPen(GOLD if (b.on or hov) else QColor(120, 100, 70),
                                                       (3.0 if b.on else 2.0 if hov else 1.2) * s))

    def _rooms(self, p: QPainter, g, w, h, s) -> None:  # noqa: ANN001
        grid = self._rooms_grid(w, h, s)
        top = grid[0][1].top()
        bottom = grid[-1][1].bottom()
        P = QRectF(grid[0][1].left() - 28 * s, top - 120 * s, grid[-1][1].right() - grid[0][1].left() + 56 * s,
                   bottom - top + 270 * s)
        rounded(p, P, 14 * s, PANEL, QPen(QColor(150, 118, 64, 200), 1.5 * s))
        text(p, QRectF(0, top - 104 * s, w, 60 * s), "WHERE TO PLAY", serif(44 * s), GOLD, shadow=True)
        hov = self.hover.partition(":")[2] if self.hover.startswith("room:") else g.settings["room"]
        blurb = ROOM_RANDOM_BLURB if hov == rooms.RANDOM else rooms.ROOMS[rooms.clean(hov)]["blurb"]
        text(p, QRectF(0, bottom + 18 * s, w, 34 * s), blurb, font(19 * s), CREAM, shadow=True)

    def _online(self, p: QPainter, g, w, h, s) -> None:  # noqa: ANN001
        P = self._panel_rect(w, h, 760 * s, 700 * s)
        rounded(p, P, 14 * s, PANEL, QPen(QColor(150, 118, 64, 200), 1.5 * s))
        text(p, QRectF(P.left(), P.top() + 22 * s, P.width(), 60 * s), "PLAY ONLINE", serif(40 * s), GOLD, shadow=True)
        text(p, QRectF(P.left() + 36 * s, P.top() + 156 * s, P.width() - 72 * s, 22 * s),
             "Find Match: no address to type; the best-placed player hosts, and another takes over if they leave",
             font(14 * s), DIM, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if g.net_error:
            text(p, QRectF(P.left() + 36 * s, P.bottom() - 120 * s, P.width() - 72 * s, 44 * s), g.net_error,
                 font(17 * s, True), RED, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                 | Qt.TextFlag.TextWordWrap)
        if not g.lan:
            text(p, QRectF(P.left() + 36 * s, P.top() + 520 * s, P.width() - 72 * s, 30 * s),
                 "None found yet (still looking)", font(16 * s, False), DIM,
                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

    def _lobby(self, p: QPainter, g, w, h, s) -> None:  # noqa: ANN001
        link = g.link
        lv = g.lobby_now()
        text(p, QRectF(0, 24 * s, w, 56 * s), "FIND MATCH" if g.mm is not None else "THE TABLE", serif(42 * s), GOLD,
             shadow=True)
        if g.mm is not None:  # how the search stands, under the title (the seats below once a host has them)
            y = h * 0.4 if lv is None else 80 * s
            for i, (line, strong) in enumerate(findmatch.lobby_lines(g)):
                big = lv is None and i == 0
                text(p, QRectF(0, y, w, (40 if big else 26) * s), line, font((26 if big else 17) * s, strong),
                     CREAM if strong else DIM, shadow=True)
                y += (44 if big else 26) * s
            if lv is None:
                return
        elif lv is None:
            what = "Joining..." if link is not None and link.state == "connecting" else "Waiting for the host..."
            text(p, QRectF(0, h * 0.4, w, 50 * s), what, font(26 * s, True), CREAM, shadow=True)
            return
        if g.mm is None and link.is_host:
            hostn = link.net
            from app.arcade import net as _net
            local = f"{_net.local_ip()}:{hostn.port}"
            text(p, QRectF(0, 80 * s, w, 28 * s), f"Friends on your network join at  {local}", font(18 * s), CREAM,
                 shadow=True)
            if hostn.public or hostn.upnp:
                if hostn.public:
                    text(p, QRectF(0, 112 * s, w, 26 * s), "Friends on the internet type this to join", font(17 * s),
                         DIM, shadow=True)
                    text(p, QRectF(0, 136 * s, w, 50 * s), hostn.public, serif(40 * s), GOLD, shadow=True)
                text(p, QRectF(0, 188 * s, w, 24 * s), hostn.upnp, font(15 * s), DIM, shadow=True)
        elif g.mm is None:
            text(p, QRectF(0, 84 * s, w, 28 * s), "The host seats everybody and starts the game", font(18 * s),
                 CREAM, shadow=True)
        rects = self._lobby_seat_rects(w, h, s)
        sel = g.lobby_pick
        for i, r in enumerate(rects):
            st = lv["seats"][i]
            mine = i == lv["you"]
            edge = GOLD if (sel == i or mine) else QColor(150, 118, 64)
            rounded(p, r, 10 * s, QColor(30, 24, 18, 236) if st["human"] else QColor(22, 26, 24, 230),
                    QPen(edge, (3.0 if sel == i else 1.5) * s))
            seat_name = ("South", "West", "North", "East")[i]
            text(p, QRectF(r.left() + 12 * s, r.top() + 6 * s, r.width() - 24 * s, 22 * s),
                 f"{seat_name}  ·  {'N/S' if i % 2 == 0 else 'E/W'}", font(14 * s), DIM,
                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            if st["human"]:
                who = st["name"] + ("  (you)" if mine else "")
                text(p, QRectF(r.left(), r.top() + 28 * s, r.width(), 34 * s), who, font(22 * s, True), CREAM)
                if st.get("ping") and not mine:
                    text(p, QRectF(r.left(), r.bottom() - 30 * s, r.width() - 12 * s, 24 * s), f"{st['ping']} ms",
                         font(14 * s), DIM, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            else:
                text(p, QRectF(r.left(), r.top() + 30 * s, r.width(), 30 * s), f"{st['name']} (computer)",
                     font(19 * s, True), QColor(170, 200, 180))
                if link.is_host:
                    text(p, QRectF(r.left() + 42 * s, r.bottom() - 38 * s, 88 * s, 30 * s), st["level"].title(),
                         font(16 * s), CREAM)
                else:
                    text(p, QRectF(r.left(), r.bottom() - 38 * s, r.width(), 30 * s),
                         f"AI: {st['level'].title()}, {ai.STYLE_NAMES[st.get('style', 'balanced')]}", font(16 * s),
                         CREAM)
        text(p, QRectF(0, h * 0.43 - 16 * s, w, 32 * s), "Partners sit across", font(15 * s), DIM, shadow=True)
        if link.is_host:
            tip = "Click a seat, then another, to swap them" if sel < 0 else "Now click the seat to swap with"
            text(p, QRectF(0, h * 0.43 + 196 * s, w, 26 * s), tip, font(15 * s), DIM, shadow=True)
        else:
            text(p, QRectF(0, h * 0.43 + 196 * s, w, 26 * s), "Waiting for the host to start the game", font(16 * s),
                 CREAM, shadow=True)
        self._people(p, g, 18 * s, h - 18 * s, s)  # who is here, and their ping

    # --- at the table ----------------------------------------------------------------------------------------------------

    def _table(self, p: QPainter, g, w, h, s) -> None:  # noqa: ANN001
        v = g.view
        if v is None:
            text(p, QRectF(0, h * 0.45, w, 40 * s), "Joining the table...", font(26 * s, True), CREAM, shadow=True)
            return
        me = g.me
        self._score(p, g, v, w, h, s)
        self._tags(p, g, v, w, h, s)
        self._trick_words(p, g, v, w, h, s)
        self._bubbles(p, g, v, w, h, s)
        self._status(p, g, v, w, h, s)
        if g.summary_shown():
            self._summary(p, g, v, w, h, s)
        if g.link is not None:  # who is at the table, and their ping, above the score
            self._people(p, g, 18 * s, h - (18 + 132 + 10 + 64 + 10) * s, s)
        self._peek(p, g, v, w, h, s)
        del me

    def _pill(self, p: QPainter, cx: float, cy: float, words: str, f: QFont, col: QColor, edge: QColor,
              s: float) -> None:
        tw = QFontMetricsF(f).horizontalAdvance(words) + 26 * s
        th = QFontMetricsF(f).height() + 10 * s
        r = QRectF(cx - tw / 2, cy - th / 2, tw, th)
        rounded(p, r, th / 2, QColor(24, 19, 15, 225), QPen(edge, 1.5 * s))
        text(p, r, words, f, col)

    def _trick_words(self, p: QPainter, g, v, w, h, s) -> None:  # noqa: ANN001
        """Who played each card of the trick (from above), and who takes it while the finished trick is shown."""
        sc = g.scene
        names = v["names"]
        e = ease(sc.top)
        mark = sc.take_mark()
        win = sc.take[0] if mark > 0.0 else -1
        lying = sc.trick_now()
        if e > 0.05:
            p.setOpacity(e)
            for seat, c in lying:
                if seat == win:
                    continue
                pt = sc.project(c.p + sdir(sc.pos(seat)) * 0.105)
                if pt is not None:
                    self._pill(p, pt[0], pt[1], "You" if seat == g.me else names[seat], font(14 * s, True), CREAM,
                               QColor(150, 118, 64, 200), s)
            p.setOpacity(1.0)
        if win < 0:
            return
        words = "You take it" if win == g.me else f"{names[win]} takes it"
        f = font(19 * s, True)
        card = sc.take[1]
        if e >= 0.5:  # from above: in place of the winner's name, by its card
            pt = sc.project(card.p + sdir(sc.pos(win)) * 0.135)  # (its card is drawn larger now)
            if pt is None:
                return
            cx, cy = pt
        else:  # seated: just over the trick (it hides no card)
            box = sc.screen_box([c for _seat, c in lying] + [card])
            if box is None:
                return
            cx, cy = (box[0] + box[2]) / 2, box[1] - 26 * s
        p.setOpacity(mark)
        self._pill(p, cx, cy, words, f, GOLD, GOLD, s)
        p.setOpacity(1.0)

    def _face(self, c: int, cw: float) -> object:
        key = (c, int(cw))
        img = self._faces.get(key)
        if img is None:
            if len(self._faces) > 48:
                self._faces.clear()
            img = cardart.face(c).scaledToWidth(max(int(cw * 2), 8), Qt.TransformationMode.SmoothTransformation)
            self._faces[key] = img
        return img

    def _peek(self, p: QPainter, g, v, w, h, s) -> None:  # noqa: ANN001
        """The last trick (L held, or its button): its cards as they were played, and who played each."""
        got = g.peek()
        if not got:
            return
        cards, win = got
        names = v["names"]
        cw, ch = 100 * s, 140 * s
        gap = 22 * s
        pw = len(cards) * cw + (len(cards) - 1) * gap + 64 * s
        P = QRectF((w - pw) / 2, h * 0.13, pw, ch + 126 * s)
        rounded(p, P, 14 * s, QColor(24, 19, 15), QPen(GOLD, 1.6 * s))
        who = "you" if win == g.me else names[win]
        text(p, QRectF(P.left(), P.top() + 10 * s, P.width(), 34 * s), f"Last trick: {who} took it", font(20 * s, True),
             GOLD)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for i, (seat, c) in enumerate(cards):
            r = QRectF(P.left() + 32 * s + i * (cw + gap), P.top() + 50 * s, cw, ch)
            if seat == win:
                rounded(p, r.adjusted(-5 * s, -5 * s, 5 * s, 5 * s), 10 * s, QColor(226, 182, 92, 90), QPen(GOLD, 2.2 * s))
            p.drawImage(r, self._face(c, cw))
            name = "You" if seat == g.me else names[seat]
            text(p, QRectF(r.left() - gap / 2, r.bottom() + 8 * s, cw + gap, 24 * s), name, font(16 * s, True),
                 GOLD if seat == win else CREAM)
            text(p, QRectF(r.left() - gap / 2, r.bottom() + 32 * s, cw + gap, 20 * s), "led" if i == 0 else f"{i + 1}.",
                 font(13 * s), DIM)

    def _people(self, p: QPainter, g, x: float, bottom: float, s: float) -> None:  # noqa: ANN001
        names = g.people()
        ph = (len(names) + 1) * 24 * s + 14 * s
        y = bottom - ph
        rounded(p, QRectF(x, y, 330 * s, ph), 10 * s, PANEL, QPen(QColor(150, 118, 64, 160), 1.2 * s))
        text(p, QRectF(x + 14 * s, y + 6 * s, 300 * s, 22 * s), "At the table (online)", font(14 * s, True), GOLD,
             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for name, note in names:
            y += 24 * s
            text(p, QRectF(x + 14 * s, y + 6 * s, 300 * s, 22 * s), name, font(15 * s), CREAM,
                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            text(p, QRectF(x + 14 * s, y + 6 * s, 302 * s, 22 * s), note, font(14 * s), DIM,
                 Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

    def _score(self, p: QPainter, g, v, w, h, s) -> None:  # noqa: ANN001
        me = g.me
        names = v["names"]
        pw, ph = 330 * s, 132 * s
        x, y = 18 * s, h - 18 * s - ph  # bottom left: the top corners show the players' faces
        rounded(p, QRectF(x, y, pw, ph), 10 * s, PANEL, QPen(QColor(150, 118, 64, 160), 1.2 * s))
        mine = rules.team(me)
        rows = [mine, 1 - mine]
        for k, team in enumerate(rows):
            ry = y + 12 * s + k * 52 * s
            a, b = (0, 2) if team == 0 else (1, 3)
            who = " & ".join("You" if i == me else names[i] for i in ((a, b) if a == me or b != me else (b, a)))
            if me in (a, b):
                other = b if a == me else a
                who = f"You & {names[other]}"
            text(p, QRectF(x + 14 * s, ry, 220 * s, 24 * s), who, font(18 * s, True), CREAM if k == 0 else DIM,
                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            text(p, QRectF(x + 14 * s, ry + 22 * s, 220 * s, 20 * s), rules.TEAM_NAMES[team], font(13 * s), DIM,
                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            text(p, QRectF(x + pw - 86 * s, ry - 4 * s, 70 * s, 46 * s), str(v["scores"][team]), font(34 * s, True),
                 GOLD if k == 0 else CREAM, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if v["phase"] == "play" or v["phase"] in ("done",):
                got = v["tricks"][team]
                for i in range(5):
                    c = QPointF(x + 150 * s + i * 15 * s, ry + 32 * s)
                    p.setPen(QPen(GOLD, 1.2 * s))
                    p.setBrush(GOLD if i < got else Qt.BrushStyle.NoBrush)
                    p.drawEllipse(c, 5 * s, 5 * s)
        text(p, QRectF(x, y + ph - 26 * s, pw - 14 * s, 22 * s), f"Game to {v['target']}", font(13 * s), DIM,
             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        # trump, or the up-card while it is bid on
        tx, ty, tw, th = x, y - 74 * s, pw, 64 * s
        tr = v["trump"]
        if tr >= 0 and v["phase"] in ("play", "done"):
            rounded(p, QRectF(tx, ty, tw, th), 10 * s, PANEL, QPen(QColor(150, 118, 64, 160), 1.2 * s))
            rounded(p, QRectF(tx + 10 * s, ty + 8 * s, 48 * s, 48 * s), 24 * s, QColor(250, 244, 230))
            text(p, QRectF(tx + 10 * s, ty + 6 * s, 48 * s, 48 * s), SUIT_SYM[tr], font(32 * s, True), suit_colour(tr))
            mk = v["maker"]
            who = "you" if mk == me else names[mk]
            text(p, QRectF(tx + 70 * s, ty + 6 * s, tw - 80 * s, 26 * s), f"Trump: {rules.SUIT_NAMES[tr]}",
                 font(19 * s, True), CREAM, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            text(p, QRectF(tx + 70 * s, ty + 32 * s, tw - 80 * s, 24 * s),
                 f"made by {who}" + ("  ·  going alone" if v["alone"] else ""), font(15 * s),
                 GOLD if v["alone"] else DIM, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        elif v["phase"] in ("bid1", "bid2"):
            rounded(p, QRectF(tx, ty, tw, th), 10 * s, PANEL, QPen(QColor(150, 118, 64, 160), 1.2 * s))
            dn = "you" if v["dealer"] == me else names[v["dealer"]]
            if v["phase"] == "bid1" and g.scene_busy():  # (the up-card is not turned yet)
                line1 = f"{dn.capitalize() if dn == 'you' else dn} deal{'' if dn == 'you' else 's'}"
                line2 = "Click or Space: skip the deal"
                sym, col = "?", CREAM
            elif v["phase"] == "bid1":
                up = v["up"]
                line1 = f"Up-card: {rules.long_name(up)}"
                line2 = f"{dn.capitalize() if dn == 'you' else dn} dealt  ·  order it up, or pass"
                sym, col = SUIT_SYM[rules.suit(up)], suit_colour(rules.suit(up))
            else:
                td = v["turned_down"]
                line1 = "Name a suit"
                line2 = f"not {rules.SUIT_NAMES[rules.suit(td)]} (turned down)" + (
                    "  ·  the dealer must call" if v["stick"] else "")
                sym, col = "?", CREAM
            rounded(p, QRectF(tx + 10 * s, ty + 8 * s, 48 * s, 48 * s), 24 * s,
                    QColor(250, 244, 230) if sym != "?" else QColor(60, 50, 40))
            text(p, QRectF(tx + 10 * s, ty + 6 * s, 48 * s, 48 * s), sym, font(30 * s, True), col)
            text(p, QRectF(tx + 70 * s, ty + 6 * s, tw - 80 * s, 26 * s), line1, font(18 * s, True), CREAM,
                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            text(p, QRectF(tx + 70 * s, ty + 32 * s, tw - 80 * s, 24 * s), line2, font(14 * s), DIM,
                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

    def _tags(self, p: QPainter, g, v, w, h, s) -> None:  # noqa: ANN001
        sc = g.scene
        e = ease(sc.top)
        for seat in range(4):
            pt = sc.head_at(seat)  # (your own only at the overview, where your whole body is drawn)
            rim = sc.seat_point(seat, TAG_R, TABLE_Y) if e > 0.0 else None  # (from above: the table's edge)
            if pt is None and (rim is None or e < 0.5) or seat == g.me and e > 0.0:
                continue  # (from above, your own cards at the bottom say where you are)
            name = v["names"][seat]
            human = v["humans"][seat]
            f = font(17 * s, True)
            fm = QFontMetricsF(f)
            extra = []
            if v["dealer"] == seat:
                extra.append("dealer")
            if v["out"] == seat:
                extra.append("sitting out")
            if v["away"][seat]:
                extra.append("away: computer plays")
            if e >= 0.5 and v["phase"] in ("play", "done"):  # from above: the tricks each player has taken
                n = sum(1 for t in v.get("played", []) if t[2] == seat)
                extra.append(f"{n} trick{'' if n == 1 else 's'}")
            turn = v["turn"] == seat and v["phase"] in ("bid1", "bid2", "discard", "play") and not g.scene_busy() \
                and sc.t >= sc.gather_end  # (not while the deal or a finished trick is shown)
            label = ""
            if turn:
                left = v.get("turn_left", -1)
                label = "thinking..." if not human else (f"{int(left)} s to play" if left >= 0 else "to play...")
                extra.append(label)
            sub = "  ·  ".join(extra)
            tw = max(fm.horizontalAdvance(name) + (22 * s if human else 0),
                     QFontMetricsF(font(13 * s)).horizontalAdvance(sub)) + 28 * s
            th = 30 * s + (18 * s if sub else 0)
            xy = (pt[0] - tw / 2, pt[1] - 74 * s - th) if pt is not None else None  # just above the head
            xe = (rim[0] - tw / 2, rim[1] - th / 2) if rim is not None else None
            if xy is not None and xe is not None:
                xy = (xy[0] + (xe[0] - xy[0]) * e, xy[1] + (xe[1] - xy[1]) * e)
            x, y = xy if xy is not None else xe
            y = min(max(y, 8 * s), h - th - 8 * s)
            x = min(max(x, 8 * s), w - tw - 8 * s)
            edge = GOLD if turn else QColor(150, 118, 64, 150)
            rounded(p, QRectF(x, y, tw, th), 8 * s, QColor(24, 19, 15, 200), QPen(edge, (2.2 if turn else 1.0) * s))
            nw = fm.horizontalAdvance(name)
            text(p, QRectF(x + (11 * s if human else 0), y + 2 * s, tw, 28 * s), name, f,
                 CREAM if human else QColor(214, 226, 214))
            if human:  # a friend: a small green mark before the name
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(GREEN)
                p.drawEllipse(QPointF(x + tw / 2 - nw / 2 + 1 * s, y + 17 * s), 4 * s, 4 * s)
            if sub:
                text(p, QRectF(x, y + 26 * s, tw, 18 * s), sub, font(13 * s), GOLD if turn or v["dealer"] == seat else DIM)

    def _bubbles(self, p: QPainter, g, v, w, h, s) -> None:  # noqa: ANN001
        now = g.scene.t
        for seat, (words, t0) in list(g.bubbles.items()):
            age = now - t0
            if age > 2.8:
                continue
            a = min(1.0, age * 6.0) * min(1.0, (2.8 - age) * 3.0)
            if seat == g.me:
                pt = (w / 2, h * 0.6)
            else:
                pt = g.scene.head_at(seat) if g.scene.top < 0.5 else g.scene.seat_point(seat, TAG_R, TABLE_Y)
                if pt is None:
                    continue
            f = serif(24 * s)
            fm = QFontMetricsF(f)
            bw = fm.horizontalAdvance(words) + 36 * s
            bh = 46 * s
            x = pt[0] + (64 * s if seat != g.me else -bw / 2)
            y = pt[1] - 60 * s - bh if seat != g.me else pt[1]
            if x + bw > w - 8 * s:
                x = pt[0] - bw - 64 * s
            x = max(8 * s, x)
            y = max(8 * s, y)
            p.setOpacity(a)
            path = QPainterPath()
            path.addRoundedRect(QRectF(x, y, bw, bh), 16 * s, 16 * s)
            if seat != g.me:
                tail = QPainterPath()
                ax = x + 18 * s if x > pt[0] else x + bw - 18 * s
                tail.moveTo(ax - 9 * s, y + bh - 2 * s)
                tail.lineTo(pt[0] + (24 if x > pt[0] else -24) * s, pt[1] - 30 * s)
                tail.lineTo(ax + 9 * s, y + bh - 2 * s)
                tail.closeSubpath()
                path = path.united(tail)
            p.setPen(QPen(QColor(90, 70, 40), 1.5 * s))
            p.setBrush(QColor(252, 247, 236))
            p.drawPath(path)
            text(p, QRectF(x, y, bw, bh), words, f, QColor(40, 30, 22))
            p.setOpacity(1.0)

    def _status(self, p: QPainter, g, v, w, h, s) -> None:  # noqa: ANN001
        line = g.status_line()
        if not line:
            return
        f = font(20 * s, True)
        fm = QFontMetricsF(f)
        tw = fm.horizontalAdvance(line) + 40 * s
        r = QRectF((w - tw) / 2, h * 0.69, tw, 40 * s)  # just above my cards
        mine = v["turn"] == g.me and v["phase"] in ("bid1", "bid2", "discard", "play")
        rounded(p, r, 20 * s, QColor(24, 19, 15, 215), QPen(GOLD if mine else QColor(150, 118, 64, 150), 1.4 * s))
        text(p, r, line, f, GOLD if mine else CREAM)
        left = v.get("turn_left", -1)
        if mine and left >= 0 and g.link is not None:
            frac = max(0.0, min(1.0, left / max(g.turn_time(), 1)))
            bar = QRectF(r.left() + 20 * s, r.bottom() - 6 * s, (r.width() - 40 * s) * frac, 3 * s)
            p.fillRect(bar, RED if left < 10 else GOLD)

    def _summary(self, p: QPainter, g, v, w, h, s) -> None:  # noqa: ANN001
        P = _summary_rect(w, h, s)
        rounded(p, P, 16 * s, QColor(24, 19, 15, 238), QPen(GOLD, 1.8 * s))
        res = v.get("result") or {}
        names = v["names"]
        me = g.me
        if v["phase"] == "over":
            win = v["winner"]
            mine = rules.team(me) == win
            head = "You win the game!" if mine else "They win the game"
            a, b = (0, 2) if win == 0 else (1, 3)
            sub = f"{rules.TEAM_NAMES[win]}: {names[a] if a != me else 'you'} and {names[b] if b != me else 'you'}"
            text(p, QRectF(P.left(), P.top() + 26 * s, P.width(), 60 * s), head, serif(44 * s), GOLD if mine else CREAM,
                 shadow=True)
            text(p, QRectF(P.left(), P.top() + 92 * s, P.width(), 30 * s), sub, font(19 * s), DIM)
        else:
            head, sub = g.hand_words(res)
            text(p, QRectF(P.left(), P.top() + 26 * s, P.width(), 56 * s), head, serif(34 * s), GOLD, shadow=True)
            text(p, QRectF(P.left() + 20 * s, P.top() + 88 * s, P.width() - 40 * s, 30 * s), sub, font(18 * s), DIM)
        mine = rules.team(me)
        for k, team in enumerate((mine, 1 - mine)):
            ty = P.top() + 136 * s
            cx = P.center().x() + (-120 if k == 0 else 120) * s
            text(p, QRectF(cx - 120 * s, ty, 240 * s, 26 * s), rules.TEAM_NAMES[team], font(17 * s, True),
                 CREAM if k == 0 else DIM)
            text(p, QRectF(cx - 120 * s, ty + 24 * s, 240 * s, 64 * s), str(v["scores"][team]), font(50 * s, True),
                 GOLD if k == 0 else CREAM)
        if v["phase"] == "done":
            ready = v.get("ready", [])
            waiting = [names[i] for i in range(4) if v["humans"][i] and i not in ready and i != me]
            if g.me in ready and waiting:
                text(p, QRectF(P.left(), P.bottom() - 64 * s, P.width(), 30 * s),
                     "Waiting for " + ", ".join(waiting), font(17 * s), DIM)
        elif v["phase"] == "over" and g.link is not None and not g.link.is_host:
            text(p, QRectF(P.left(), P.bottom() - 108 * s, P.width(), 26 * s), "The host can start another game",
                 font(16 * s), DIM)

    def _toasts(self, p: QPainter, g, w, h, s) -> None:  # noqa: ANN001
        now = time.monotonic()
        y = h * 0.36  # below the face across the table, above the cards
        for words, t0 in g.toasts[-3:]:
            age = now - t0
            if age > 5.0:
                continue
            p.setOpacity(min(1.0, (5.0 - age) * 2.0))
            f = font(17 * s, True)
            tw = QFontMetricsF(f).horizontalAdvance(words) + 32 * s
            r = QRectF((w - tw) / 2, y, tw, 34 * s)
            rounded(p, r, 17 * s, QColor(40, 30, 20, 230), QPen(QColor(150, 118, 64), 1.0 * s))
            text(p, r, words, f, CREAM)
            p.setOpacity(1.0)
            y += 40 * s

    def _chat(self, p: QPainter, g, w, h, s) -> None:  # noqa: ANN001
        now = time.monotonic()
        lines = g.link.chat.lines[-6:]
        right = w - 18 * s  # bottom right: the score sits bottom left
        y = h - 66 * s - len(lines) * 24 * s
        for name, words, t0 in lines:
            age = now - t0
            if age > 9.0 and not g.chat_open:
                y += 24 * s
                continue
            a = 1.0 if g.chat_open else min(1.0, (9.0 - age) / 1.5)
            p.setOpacity(max(a, 0.0))
            f = font(16 * s, True)
            fm = QFontMetricsF(f)
            full = f"{name}: {words}"
            tw = min(fm.horizontalAdvance(full) + 20 * s, w * 0.4)
            x = right - tw
            rounded(p, QRectF(x, y, tw, 22 * s), 6 * s, QColor(20, 16, 12, 170))
            p.setFont(f)
            p.setPen(GOLD)
            p.drawText(QRectF(x + 10 * s, y, tw - 14 * s, 22 * s), int(Qt.AlignmentFlag.AlignVCenter), f"{name}:")
            nw = fm.horizontalAdvance(f"{name}: ")
            p.setFont(font(16 * s))
            p.setPen(CREAM)
            p.drawText(QRectF(x + 10 * s + nw, y, tw - 14 * s - nw, 22 * s), int(Qt.AlignmentFlag.AlignVCenter), words)
            p.setOpacity(1.0)
            y += 24 * s
        cw = min(520 * s, w * 0.4)
        r = QRectF(right - cw, h - 52 * s, cw, 36 * s)
        if g.chat_open:
            rounded(p, r, 8 * s, QColor(12, 10, 8, 235), QPen(GOLD, 1.5 * s))
            caret = "|" if int(now * 2.4) % 2 == 0 else ""
            text(p, r.adjusted(12 * s, 0, -8 * s, 0), "Say: " + g.chat_text + caret, font(17 * s), CREAM,
                 Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        elif g.screen in ("table", "lobby"):
            text(p, r.adjusted(0, 0, -4 * s, 0), "T: chat", font(14 * s), DIM,
                 Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, shadow=True)


def thumbnail(p: QPainter, rect: QRectF, t: float, cache: dict) -> None:
    """The game's art on the arcade's home screen: three cards fanned on green baize under a warm light."""
    from PySide6.QtGui import QImage, QRadialGradient

    g = QRadialGradient(rect.center() - QPointF(0, rect.height() * 0.2), rect.width() * 0.75)
    g.setColorAt(0.0, QColor(46, 104, 72))
    g.setColorAt(0.7, QColor(18, 52, 36))
    g.setColorAt(1.0, QColor(8, 22, 16))
    p.fillRect(rect, g)
    if "cards" not in cache:
        cache["cards"] = [cardart.face(c).scaledToHeight(220, Qt.TransformationMode.SmoothTransformation)
                          for c in (8, 17, 14)]  # hearts trump: the left bower, the ace and the right bower
    cards: list = cache["cards"]
    ch = rect.height() * 0.62
    p.save()
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    cx, cy = rect.center().x(), rect.top() + rect.height() * 0.6
    for i, img in enumerate(cards):
        a = (i - 1) * 14 + math.sin(t * 1.3 + i) * 1.5
        p.save()
        p.translate(cx, cy + ch * 0.55)
        p.rotate(a)
        cw = ch * img.width() / img.height()
        p.setOpacity(0.35)
        p.fillRect(QRectF(-cw / 2 + 4, -ch * 1.05 + 6, cw, ch), QColor(0, 0, 0))
        p.setOpacity(1.0)
        p.drawImage(QRectF(-cw / 2, -ch * 1.05, cw, ch), img)
        p.restore()
    p.restore()
    p.setPen(QColor(0, 0, 0, 160))
    p.setFont(serif(rect.height() * 0.13))
    r = QRectF(rect.left(), rect.top() + rect.height() * 0.04, rect.width(), rect.height() * 0.2)
    p.drawText(r.translated(2, 2), int(Qt.AlignmentFlag.AlignCenter), "EUCHRE")
    p.setPen(GOLD)
    p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), "EUCHRE")
    del QImage


__all__ = ["Button", "Hud", "thumbnail"]
