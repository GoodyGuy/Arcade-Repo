"""Vanguard's menus, painted over the showroom (the game draws the 3D behind them): the main menu, the match
set-up, the hero gallery with every kit explained, options, statistics and the pause menu."""

from __future__ import annotations

import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QApplication

from app.arcade import net

from . import findmatch, hud, online
from .data import (DIFFICULTIES, GOLD, HERO_ORDER, HEROES, MODE_BLURB, MODE_LABEL, MODES, ROLE_BLURB, ROLE_LABEL,
                   ROLE_RGB)
from .hud import A, NOPEN, col, icon, slant, text
from .maps import MAP_INFO, MAPS_BY_MODE
from .meshes import ASSETS

K = Qt.Key
SHADOWS = ("Off", "Soft", "Sharp")
QUALITY = ("Low", "Medium", "High")
_previews: dict = {}


def map_preview(key: str) -> QImage | None:
    """The picture of a map for the set-up screens (assets/preview_<key>.png), read once."""
    if key not in _previews:
        img = QImage(os.path.join(ASSETS, f"preview_{key}.png"))
        _previews[key] = None if img.isNull() else img
    return _previews[key]


def draw_preview(p: QPainter, r: QRectF, key: str, s: float) -> None:
    """A map's picture in a frame with its name and mode along the bottom."""
    img = map_preview(key)
    p.setPen(NOPEN)
    p.setBrush(QColor(10, 14, 28, 230))
    p.drawRect(r)
    if img is not None:
        p.drawImage(r, img)
    name, mode, _blurb = MAP_INFO[key]
    p.setBrush(QColor(8, 12, 26, 200))
    p.drawRect(QRectF(r.left(), r.bottom() - 30 * s, r.width(), 30 * s))
    text(p, QRectF(r.left() + 10 * s, r.bottom() - 30 * s, r.width() - 20 * s, 30 * s), name, 16 * s,
         QColor(255, 255, 255), A.AlignLeft | A.AlignVCenter, italic=True)
    text(p, QRectF(r.left() + 10 * s, r.bottom() - 30 * s, r.width() - 20 * s, 30 * s), MODE_LABEL.get(mode, ""),
         12 * s, col(GOLD), A.AlignRight | A.AlignVCenter)
    p.setPen(QPen(QColor(255, 255, 255, 70), 2 * s))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRect(r)
CROSS = (("White", (255, 255, 255)), ("Green", (110, 255, 140)), ("Cyan", (110, 240, 255)),
         ("Yellow", (255, 230, 90)), ("Pink", (255, 130, 220)))
MAIN = (("play", "PLAY", "Pick a mode, a map and a hero"),
        ("find", "FIND MATCH", "Online: the arcade finds a game and picks the host"),
        ("private", "PRIVATE MATCH", "Host a game for friends, or join one by address or code"),
        ("heroes", "HEROES", "Every hero and what they do"),
        ("stats", "STATISTICS", "Your record"), ("options", "OPTIONS", "View and picture"),
        ("controls", "CONTROLS", "Keys and mouse"))
PAUSE = (("resume", "RESUME", ""), ("swap", "CHANGE HERO", "In your spawn room or while you wait to respawn"),
         ("options", "OPTIONS", ""), ("controls", "CONTROLS", ""), ("leave", "LEAVE MATCH", "It counts as a loss"))
PAUSE_HOST = PAUSE[:4] + (("leave", "END MATCH", "Everybody goes back to the lobby"),
                          ("quit_online", "CLOSE GAME", "Everybody is sent home"))
PAUSE_JOIN = PAUSE[:4] + (("quit_online", "LEAVE GAME", "A bot takes over your hero"),)
PAUSE_MM = PAUSE[:4] + (("quit_online", "LEAVE MATCH", "The others play on: a bot takes over your hero"),)
PRIVATE = (("host", "HOST GAME", "Open a game friends can join"), ("join", "JOIN GAME", "Play in a friend's game"))
FIND_ROWS = ("fmode", "name", "search")
HOST_ROWS = ("name", "pass", "internet", "open")
JOIN_ROWS = ("name", "addr", "pass", "connect")
FIELD_MAX = {"name": 16, "addr": 64, "pass": 24}
PLAY_ROWS = ("mode", "map", "side", "halves", "difficulty", "hero", "start")
OPTION_ROWS = ("fov", "quality", "shadows", "outlines", "cross", "names")


class Menu:
    def __init__(self, g) -> None:  # noqa: ANN001 - game.VanguardGame
        self.g = g
        self.page = "main"
        self.sel = 0
        self.rects: list = []  # [(id, value, QRectF)] of what can be clicked, made while painting
        self.hover_id = None
        self.paused = False  # the pause menu of a match (not the main menu)
        self.back_to = "main"
        self.field: str | None = None  # the text box being typed in: name | addr | pass
        self.password = ""
        self.internet = False
        self.finder: net.Finder | None = None  # looks for games on the local network while the Join page is up
        self.found: list = []
        self.find_mode = "any"  # FIND MATCH: the mode asked for

    @property
    def active(self) -> bool:
        return self.g.screen == "menu" or self.paused

    def open(self, page: str) -> None:
        self.page = page
        self.sel = 0
        self.field = None
        if page == "heroes":
            self.sel = HERO_ORDER.index(self.g.cfg["hero"])
        if page == "join" and self.finder is None:
            self.finder, self.found = net.Finder(online.GAME), []
        elif page != "join" and self.finder is not None:
            self.finder.close()
            self.finder = None
        self.rects = []

    def _pause_items(self) -> tuple:
        on = self.g.online
        if self.g.mm is not None:
            return PAUSE_MM
        return PAUSE if on is None else (PAUSE_HOST if on.is_host else PAUSE_JOIN)

    def open_pause(self) -> None:
        self.paused = True
        self.open("pause")

    def close(self) -> None:
        self.paused = False

    # --- what the rows are ----------------------------------------------------------------------------------------
    def _rows(self) -> tuple:
        if self.page == "main":
            return tuple(i[0] for i in MAIN)
        if self.page == "pause":
            return tuple(i[0] for i in self._pause_items())
        if self.page == "play":
            return tuple(r for r in PLAY_ROWS if r not in ("side", "halves") or self.g.cfg["mode"] != "control")
        if self.page == "private":
            return tuple(i[0] for i in PRIVATE)
        if self.page == "find":
            return FIND_ROWS
        if self.page == "search":
            return ("quit_online",)
        if self.page == "host":
            return HOST_ROWS
        if self.page == "join":
            return JOIN_ROWS
        if self.page == "lobby":
            on = self.g.online
            if on is None or not on.is_host:
                return ("team", "hero") if on is not None and on.info else ()
            if self.g.mm is not None:  # FIND MATCH: the mode and the map are picked at the start
                return ("hero", "start")
            return tuple(r for r in PLAY_ROWS if r != "halves" and (r != "side" or self.g.cfg["mode"] != "control"))
        if self.page == "options":
            return OPTION_ROWS
        if self.page == "heroes":
            return HERO_ORDER
        return ()

    def _choices(self, row: str) -> list:
        cfg = self.g.cfg
        if row == "mode":
            return list(MODES)
        if row == "map":
            return MAPS_BY_MODE[cfg["mode"]]
        if row == "side":
            return ["attack", "defend"]
        if row == "halves":
            return ["two", "one"]
        if row == "difficulty":
            return list(DIFFICULTIES) + (["Off"] if self.page == "lobby" else [])
        if row == "hero":
            return list(HERO_ORDER)
        if row == "team":
            return [-1, 0, 1]
        if row == "fmode":
            return list(findmatch.FIT_MODES)
        return []

    def _value(self, row: str):  # noqa: ANN202
        on = self.g.online
        if row == "team":
            return on.team if on is not None and not on.is_host else 0
        if row == "fmode":
            return self.find_mode
        if row == "difficulty" and self.page == "lobby" and on is not None and on.is_host and not on.bots:
            return "Off"
        return self.g.cfg[row]

    def _set(self, row: str, value) -> None:  # noqa: ANN001
        g = self.g
        on = g.online
        if row == "team":
            if on is not None and not on.is_host:
                on.pick(int(value), on.hero)
        elif row == "fmode":
            self.find_mode = value
        elif row == "difficulty" and on is not None and on.is_host and self.page == "lobby":
            on.bots = value != "Off"
            if on.bots:
                g.cfg[row] = value
        elif row in ("mode", "map", "side", "halves", "difficulty", "hero"):
            g.cfg[row] = value
            if row == "mode" and g.cfg["map"] not in MAPS_BY_MODE[value]:
                g.cfg["map"] = MAPS_BY_MODE[value][0]
            if row == "hero" and on is not None and not on.is_host:
                on.pick(on.team, value)
        elif row == "fov":
            g.settings["fov"] = int(min(max(value, 70), 110))
        elif row == "shadows":
            g.settings["shadows"] = int(value) % 3
        elif row == "quality":
            g.settings["quality"] = int(value) % 3
        elif row == "outlines":
            g.settings["outlines"] = bool(value)
        elif row == "cross":
            g.settings["cross"] = int(value) % len(CROSS)
        elif row == "names":
            g.settings["names"] = bool(value)
        if on is not None and on.is_host:
            on.changed()
        g.apply_settings()
        g.progress_changed.emit()

    def _step(self, row: str, d: int) -> None:
        g = self.g
        ch = self._choices(row)
        if row == "internet":
            self.internet = not self.internet
        elif ch:
            self._set(row, ch[(ch.index(self._value(row)) + d) % len(ch)])
        elif row == "fov":
            self._set(row, g.settings["fov"] + d * 5)
        elif row in ("shadows", "cross", "quality"):
            self._set(row, g.settings[row] + d)
        elif row in ("outlines", "names"):
            self._set(row, not g.settings[row])
        g.sfx.play("ui_move")

    def _activate(self, rid: str) -> None:
        g = self.g
        if rid in ("heroes", "stats", "options", "play", "find", "private") \
                or (rid in ("host", "join") and self.page == "private"):
            self.back_to = self.page
            if rid in ("host", "join"):
                g.net_error = ""
            self.open(rid)
            g.sfx.play("ui_ok")
        elif rid in FIELD_MAX:
            self.field = rid
            g.sfx.play("ui_move")
        elif rid == "internet":
            self._step(rid, 1)
        elif rid == "open":
            g.sfx.play("ui_ok")
            g.host_game(self.password, self.internet)
        elif rid == "connect":
            if g.net_addr.strip():
                g.sfx.play("ui_ok")
                g.join_game(g.net_addr, self.password)
            else:
                g.net_error = "Type the address or the join code the host gave you"
        elif rid == "quit_online":
            self.close()
            g.leave_online()
        elif rid == "controls":
            g.open_controls()
        elif rid == "search":
            g.sfx.play("ui_ok")
            findmatch.begin(g, self.find_mode)
        elif rid == "start":
            g.sfx.play("ui_ok")
            if g.mm is not None:
                g.mm.start_now()  # (the countdown drops to three seconds)
            else:
                g.start_match()
        elif rid == "resume":
            self.close()
            g.sfx.play("ui_back")
        elif rid == "swap":
            self.close()
            g.open_picker()
        elif rid == "leave":
            self.close()
            g.leave_match()
        elif rid == "back":
            self.escape()
        elif self.page in ("play", "options", "lobby") and rid in self._rows():
            self._step(rid, 1)

    # --- typing (the name, the address, the password) ------------------------------------------------------------------
    def _text(self, rid: str) -> str:
        return {"name": self.g.net_name, "addr": self.g.net_addr, "pass": self.password}[rid]

    def _put(self, rid: str, value: str) -> None:
        value = "".join(ch for ch in value if ch.isprintable())[:FIELD_MAX[rid]]
        if rid == "name":
            self.g.net_name = value
        elif rid == "addr":
            self.g.net_addr = value
        else:
            self.password = value

    def _leave_field(self) -> None:
        if self.field == "name":
            self.g.net_name = online.clean_name(self.g.net_name)
        self.field = None
        self.g.progress_changed.emit()  # the name and the address are kept in the save

    def _type(self, key: int, event) -> None:  # noqa: ANN001
        rid = self.field
        cur = self._text(rid)
        if key in (K.Key_Return, K.Key_Enter, K.Key_Tab, K.Key_Down, K.Key_Up):
            self._leave_field()
            rows = self._rows()
            if key != K.Key_Up and rid in rows:
                self.sel = min(rows.index(rid) + 1, len(rows) - 1)
            return
        if key == K.Key_Backspace:
            cur = cur[:-1]
        elif event is not None and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if key == K.Key_V:
                clip = QApplication.clipboard().text() or ""
                cur += clip.strip().splitlines()[0] if clip.strip() else ""
        elif event is not None:
            cur += event.text()
        self._put(rid, cur)

    # --- input ----------------------------------------------------------------------------------------------------
    def escape(self) -> bool:
        """Esc: back one page; False at the main menu's top (the arcade then pauses)."""
        if self.field is not None:
            self._leave_field()
            return True
        if self.page in ("lobby", "search") and not self.paused:
            self.g.leave_online()
            return True
        if self.page == "pause":
            self.close()
            self.g.sfx.play("ui_back")
            return True
        if self.page == "main":
            return False
        self.open("pause" if self.paused else "main")
        if self.back_to in ("play",) and not self.paused and self.page != self.back_to:
            pass
        self.g.sfx.play("ui_back")
        return True

    def key(self, key: int, event=None) -> None:  # noqa: ANN001
        if self.field is not None:
            self._type(key, event)
            return
        rows = self._rows()
        g = self.g
        if key in (K.Key_Backspace,):
            self.escape()
            return
        if self.page == "stats":
            if key in (K.Key_Return, K.Key_Enter, K.Key_Space):
                self.escape()
            return
        if not rows:
            return
        if self.page == "heroes":
            if key in (K.Key_Up, K.Key_W, K.Key_Left, K.Key_A):
                self.sel = (self.sel - 1) % len(rows)
                g.sfx.play("ui_move")
            elif key in (K.Key_Down, K.Key_S, K.Key_Right, K.Key_D):
                self.sel = (self.sel + 1) % len(rows)
                g.sfx.play("ui_move")
            elif key in (K.Key_Return, K.Key_Enter, K.Key_Space):
                g.cfg["hero"] = rows[self.sel]
                g.sfx.play("ui_ok")
                self.open("play")
            return
        self.sel %= len(rows)
        if key in (K.Key_Up, K.Key_W):
            self.sel = (self.sel - 1) % len(rows)
            g.sfx.play("ui_move")
        elif key in (K.Key_Down, K.Key_S):
            self.sel = (self.sel + 1) % len(rows)
            g.sfx.play("ui_move")
        elif key in (K.Key_Left, K.Key_A) and (self.page in ("play", "options", "lobby", "find")
                                               or rows[self.sel] == "internet"):
            self._step(rows[self.sel], -1)
        elif key in (K.Key_Right, K.Key_D) and (self.page in ("play", "options", "lobby", "find")
                                                or rows[self.sel] == "internet"):
            self._step(rows[self.sel], 1)
        elif key in (K.Key_Return, K.Key_Enter, K.Key_Space):
            if self.page == "play" and rows[self.sel] != "start":
                self.sel = len(rows) - 1
                g.sfx.play("ui_move")
            else:
                self._activate(rows[self.sel])

    def _at(self, pos: QPointF):  # noqa: ANN202
        for rid, value, r in reversed(self.rects):
            if r.contains(pos):
                return rid, value
        return None

    def hover(self, pos: QPointF) -> None:
        hit = self._at(pos)
        self.hover_id = hit
        rows = self._rows()
        if hit is not None and hit[0] in rows and self.page != "heroes":
            self.sel = rows.index(hit[0])

    def click(self, pos: QPointF) -> None:
        hit = self._at(pos)
        if hit is None:
            return
        rid, value = hit
        g = self.g
        if self.field is not None:
            self._leave_field()
        if rid == "found":  # a game on the local network
            g.sfx.play("ui_ok")
            g.join_game(value, self.password)
        elif rid == "pick":  # a hero in the gallery list
            self.sel = HERO_ORDER.index(value)
            g.sfx.play("ui_move")
        elif rid == "use":
            g.cfg["hero"] = HERO_ORDER[self.sel]
            g.progress_changed.emit()
            g.sfx.play("ui_ok")
            self.open("play")
        elif value is not None:
            self._set(rid, value)
            g.sfx.play("ui_move")
        else:
            self._activate(rid)

    def wheel(self, steps: int) -> None:
        if self.page == "heroes":
            self.sel = (self.sel - steps) % len(HERO_ORDER)

    def featured(self) -> str | None:
        """The hero the showroom should put forward (None: the whole line-up)."""
        if self.page == "heroes":
            return HERO_ORDER[self.sel % len(HERO_ORDER)]
        if self.page == "play":
            return self.g.cfg["hero"]
        return None

    # --- painting -------------------------------------------------------------------------------------------------
    def paint(self, p: QPainter, w: int, h: int, t: float) -> None:
        self.rects = []
        s = h / 780.0
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        if self.paused:
            p.fillRect(QRectF(0, 0, w, h), QColor(8, 12, 24, 170))
        getattr(self, "_paint_" + self.page)(p, w, h, s, t)

    def _title(self, p: QPainter, s: float, title: str, sub: str = "") -> None:
        text(p, QRectF(54 * s, 36 * s, 900 * s, 60 * s), title, 52 * s, QColor(255, 255, 255), italic=True)
        p.setPen(NOPEN)
        p.setBrush(col(GOLD))
        p.drawPolygon(slant(QRectF(54 * s, 98 * s, 150 * s, 6 * s), 0.9))
        if sub:
            text(p, QRectF(56 * s, 108 * s, 900 * s, 24 * s), sub, 16 * s, QColor(255, 255, 255, 200), bold=False)

    def _button(self, p: QPainter, r: QRectF, s: float, label: str, on: bool, rid: str, value=None,  # noqa: ANN001
                size: float = 22, accent: tuple = GOLD) -> None:
        hov = self.hover_id == (rid, value)
        p.setPen(NOPEN)
        p.setBrush(col(accent, 240) if on else (QColor(60, 70, 100, 230) if hov else QColor(22, 28, 46, 215)))
        p.drawPolygon(slant(r, 0.18))
        text(p, r, label, size * s, QColor(16, 20, 34) if on else QColor(255, 255, 255), A.AlignCenter, italic=True,
             shadow=not on)
        self.rects.append((rid, value, r))

    def _back(self, p: QPainter, w: int, h: int, s: float) -> None:
        self._button(p, QRectF(54 * s, h - 66 * s, 150 * s, 38 * s), s, "BACK", False, "back", None, 18)
        text(p, QRectF(216 * s, h - 66 * s, 300 * s, 38 * s), "Esc", 13 * s, QColor(255, 255, 255, 150), bold=False)

    def _list(self, p: QPainter, w: int, h: int, s: float, items: tuple, y0: float) -> None:
        y = y0
        for i, (rid, label, sub) in enumerate(items):
            on = i == self.sel
            r = QRectF(54 * s, y, 330 * s, 52 * s)
            self._button(p, r, s, label, on, rid, None, 26)
            if sub and on:
                text(p, QRectF(r.right() + 16 * s, y, 420 * s, 52 * s), sub, 15 * s, QColor(255, 255, 255, 210),
                     bold=False)
            y += 62 * s

    def _paint_main(self, p: QPainter, w: int, h: int, s: float, t: float) -> None:
        g = QLinearGradient(0, 0, w * 0.6, 0)
        g.setColorAt(0, QColor(8, 12, 26, 210))
        g.setColorAt(1, QColor(8, 12, 26, 0))
        p.fillRect(QRectF(0, 0, w * 0.6, h), g)
        text(p, QRectF(50 * s, 50 * s, 900 * s, 110 * s), "VANGUARD", 104 * s, QColor(255, 255, 255), italic=True)
        p.setPen(NOPEN)
        p.setBrush(col(GOLD))
        p.drawPolygon(slant(QRectF(56 * s, 160 * s, 300 * s, 8 * s), 0.9))
        text(p, QRectF(58 * s, 174 * s, 700 * s, 26 * s), "FIVE AGAINST FIVE   ·   SEVEN HEROES   ·   TWO OBJECTIVES",
             16 * s, QColor(255, 255, 255, 210))
        self._list(p, w, h, s, MAIN, 250 * s)
        st = self.g.stats
        if st["matches"]:
            text(p, QRectF(58 * s, h - 80 * s, 600 * s, 22 * s),
                 f"{st['wins']} wins of {st['matches']} matches   ·   {st['elims']} eliminations", 15 * s,
                 QColor(255, 255, 255, 190), bold=False)
        text(p, QRectF(58 * s, h - 52 * s, 700 * s, 20 * s), "↑ ↓ / mouse: choose   ·   Enter: open   ·   Esc: "
             "the arcade's menu", 13 * s, QColor(255, 255, 255, 150), bold=False)

    def _paint_pause(self, p: QPainter, w: int, h: int, s: float, t: float) -> None:
        where = f"{self.g.match.md.name}  ·  {MODE_LABEL[self.g.match.mode]}"
        if self.g.online is None:
            self._title(p, s, "PAUSED", where)
        else:
            self._title(p, s, "MENU", where + "  ·  online: the match goes on behind this menu")
        self._list(p, w, h, s, self._pause_items(), 190 * s)

    # --- online: host, join, lobby --------------------------------------------------------------------------------------
    def _field(self, p: QPainter, s: float, y: float, rid: str, label: str, hint: str, on: bool, t: float,
               secret: bool = False) -> None:
        """A labelled text box (click or Enter to type in it)."""
        text(p, QRectF(54 * s, y, 150 * s, 44 * s), label, 16 * s, col(GOLD) if on else QColor(255, 255, 255, 190))
        r = QRectF(210 * s, y, 420 * s, 44 * s)
        typing = self.field == rid
        p.setPen(QPen(col(GOLD), 2 * s) if typing else NOPEN)
        p.setBrush(QColor(52, 60, 92, 240) if (on or typing) else QColor(22, 28, 46, 225))
        p.drawRect(r)
        value = self._text(rid)
        shown = "•" * len(value) if secret else value
        inner = QRectF(r.left() + 14 * s, y, r.width() - 28 * s, 44 * s)
        if shown or typing:
            caret = "|" if typing and int(t * 2.5) % 2 == 0 else ""
            text(p, inner, shown + caret, 20 * s, QColor(255, 255, 255), bold=False)
        else:
            text(p, inner, hint, 15 * s, QColor(255, 255, 255, 110), bold=False)
        self.rects.append((rid, None, r))

    def _shade(self, p: QPainter, w: int, h: int) -> None:
        g = QLinearGradient(0, 0, w * 0.78, 0)
        g.setColorAt(0, QColor(8, 12, 26, 240))
        g.setColorAt(0.8, QColor(8, 12, 26, 205))
        g.setColorAt(1, QColor(8, 12, 26, 0))
        p.fillRect(QRectF(0, 0, w * 0.78, h), g)

    def _error(self, p: QPainter, s: float, y: float) -> None:
        if self.g.net_error:
            text(p, QRectF(54 * s, y, 800 * s, 26 * s), self.g.net_error, 17 * s, QColor(255, 120, 100))

    def _paint_private(self, p: QPainter, w: int, h: int, s: float, t: float) -> None:
        self._shade(p, w, h)
        self._title(p, s, "PRIVATE MATCH", "You pick who hosts: you, or a friend whose address or code you have")
        self._list(p, w, h, s, PRIVATE, 160 * s)
        self._back(p, w, h, s)

    def _paint_find(self, p: QPainter, w: int, h: int, s: float, t: float) -> None:
        self._shade(p, w, h)
        self._title(p, s, "FIND MATCH", "One button: the arcade finds a game, or opens one, and picks the best host")
        rows = self._rows()
        sel = rows[self.sel % len(rows)]
        text(p, QRectF(54 * s, 160 * s, 150 * s, 40 * s), "MODE", 16 * s,
             col(GOLD) if sel == "fmode" else QColor(255, 255, 255, 190))
        x = 210 * s
        for m in findmatch.FIT_MODES:
            label = "ANY" if m == "any" else MODE_LABEL[m]
            p.setFont(hud.fnt(18 * s, True, True))
            bw = max(p.fontMetrics().horizontalAdvance(label) + 40 * s, 110 * s)
            self._button(p, QRectF(x, 160 * s, bw, 40 * s), s, label, self.find_mode == m, "fmode", m, 18,
                         GOLD if sel == "fmode" else (255, 255, 255))
            x += bw + 8 * s
        text(p, QRectF(210 * s, 204 * s, 700 * s, 22 * s), "ANY plays whatever the lobby you land in plays: the "
             "quickest way into a match", 13 * s, QColor(255, 255, 255, 170), bold=False)
        self._field(p, s, 240 * s, "name", "YOUR NAME", "Player", sel == "name", t)
        self._button(p, QRectF(54 * s, 310 * s, 300 * s, 54 * s), s, "SEARCH", sel == "search", "search", None, 26)
        scope = "searches this network and, when the arcade has a relay set up, the internet" if net.relay() \
            else "No relay set: searching this network only"
        text(p, QRectF(370 * s, 310 * s, 560 * s, 54 * s), scope, 13 * s, QColor(255, 255, 255, 150), bold=False)
        self._error(p, s, 380 * s)
        self._back(p, w, h, s)

    def _paint_search(self, p: QPainter, w: int, h: int, s: float, t: float) -> None:
        self._shade(p, w, h)
        mm = self.g.mm
        dots = "." * (1 + int(t * 2) % 3)
        self._title(p, s, "FINDING A MATCH", "Mode: " + ("ANY" if self.find_mode == "any" else
                                                         MODE_LABEL.get(self.find_mode, "")))
        note = (mm.note if mm is not None else "") or "Searching"
        text(p, QRectF(54 * s, 170 * s, 900 * s, 36 * s), note.rstrip(".") + dots, 24 * s, QColor(255, 255, 255),
             italic=True)
        if mm is not None and mm.scope and mm.scope != mm.note:
            text(p, QRectF(54 * s, 214 * s, 900 * s, 24 * s), mm.scope, 15 * s, QColor(255, 214, 90), bold=False)
        text(p, QRectF(54 * s, 250 * s, 900 * s, 44 * s), "When nobody is looking yet, a lobby of your own opens and "
             "waits for others; the best placed player hosts the match.", 14 * s, QColor(255, 255, 255, 170),
             A.AlignLeft | A.AlignTop | Qt.TextFlag.TextWordWrap, bold=False)
        self._button(p, QRectF(54 * s, h - 66 * s, 190 * s, 38 * s), s, "CANCEL", True, "quit_online", None, 18)
        text(p, QRectF(256 * s, h - 66 * s, 300 * s, 38 * s), "Esc", 13 * s, QColor(255, 255, 255, 150), bold=False)

    def _paint_host(self, p: QPainter, w: int, h: int, s: float, t: float) -> None:
        self._shade(p, w, h)
        self._title(p, s, "HOST GAME", "You run the match; friends join it and take the place of bots")
        rows = self._rows()
        sel = rows[self.sel % len(rows)]
        self._field(p, s, 160 * s, "name", "YOUR NAME", "Player", sel == "name", t)
        self._field(p, s, 220 * s, "pass", "PASSWORD", "none: anybody may join", sel == "pass", t, True)
        text(p, QRectF(54 * s, 280 * s, 150 * s, 44 * s), "WHO CAN JOIN", 16 * s,
             col(GOLD) if sel == "internet" else QColor(255, 255, 255, 190))
        x = 210 * s
        for value, label in ((False, "LOCAL NETWORK"), (True, "OPEN TO THE INTERNET")):
            p.setFont(hud.fnt(18 * s, True, True))
            bw = p.fontMetrics().horizontalAdvance(label) + 40 * s
            self._button(p, QRectF(x, 282 * s, bw, 40 * s), s, label, self.internet == value, "internet", None, 18,
                         GOLD if sel == "internet" else (255, 255, 255))
            x += bw + 8 * s
        port = net.default_port(online.GAME)
        note = (f"Open to the internet: uses the arcade's relay when one is set up, otherwise asks your router to open "
                f"port {port}." if self.internet else
                f"Local network: anybody on your network (or VPN) joins at your address, port {port}.")
        text(p, QRectF(210 * s, 326 * s, 700 * s, 22 * s), note, 13 * s, QColor(255, 255, 255, 190), bold=False)
        self._button(p, QRectF(54 * s, 380 * s, 300 * s, 54 * s), s, "OPEN LOBBY", sel == "open", "open", None, 26)
        text(p, QRectF(370 * s, 380 * s, 520 * s, 54 * s), "You pick the map, the mode and the bots in the lobby",
             13 * s, QColor(255, 255, 255, 150), bold=False)
        self._error(p, s, 450 * s)
        self._back(p, w, h, s)

    def _paint_join(self, p: QPainter, w: int, h: int, s: float, t: float) -> None:
        self._shade(p, w, h)
        self._title(p, s, "JOIN GAME", "Pick a game on your network, or type what the host gave you")
        rows = self._rows()
        sel = rows[self.sel % len(rows)]
        self._field(p, s, 160 * s, "name", "YOUR NAME", "Player", sel == "name", t)
        self._field(p, s, 220 * s, "addr", "JOIN AT", "address or join code", sel == "addr", t)
        self._field(p, s, 280 * s, "pass", "PASSWORD", "only if the host set one", sel == "pass", t, True)
        self._button(p, QRectF(54 * s, 344 * s, 300 * s, 54 * s), s, "JOIN", sel == "connect", "connect", None, 26)
        text(p, QRectF(370 * s, 344 * s, 520 * s, 54 * s), "Ctrl+V pastes into a box", 13 * s,
             QColor(255, 255, 255, 150), bold=False)
        self._error(p, s, 410 * s)
        # games found on the local network (asked for again every second)
        if self.finder is not None:
            self.found = self.finder.poll()
        y = 456 * s
        text(p, QRectF(54 * s, y, 600 * s, 22 * s), "GAMES ON YOUR NETWORK", 13 * s, col(GOLD))
        y += 28 * s
        if not self.found:
            dots = "." * (1 + int(t * 2) % 3)
            text(p, QRectF(54 * s, y, 600 * s, 24 * s), f"Looking{dots}   (none found yet)", 15 * s,
                 QColor(255, 255, 255, 160), bold=False)
        seen = set()
        for card in self.found:
            try:
                key = (card.get("name"), card.get("port"))
                if key in seen or len(seen) >= 4:  # (this computer's own game answers twice: once is enough)
                    continue
                seen.add(key)
                addr = str(card.get("address", ""))[:64]
                info = card.get("info") if isinstance(card.get("info"), dict) else {}
                line = (f"{online.clean_name(card.get('name'), 'Game')}   ·   {int(card.get('players', 0))} / "
                        f"{int(card.get('max', 0))}   ·   {str(info.get('map', ''))[:24]}   ·   "
                        f"{'in a match' if info.get('state') == 'playing' else 'in the lobby'}"
                        f"{'   ·   password' if card.get('locked') else ''}")
            except (TypeError, ValueError):
                continue
            r = QRectF(54 * s, y, 720 * s, 40 * s)
            hov = self.hover_id == ("found", addr)
            p.setPen(NOPEN)
            p.setBrush(QColor(60, 70, 100, 235) if hov else QColor(22, 28, 46, 225))
            p.drawPolygon(slant(r, 0.1))
            text(p, QRectF(r.left() + 22 * s, y, 520 * s, 40 * s), line, 15 * s, QColor(255, 255, 255))
            text(p, QRectF(r.left() + 22 * s, y, r.width() - 44 * s, 40 * s), addr, 13 * s, QColor(255, 255, 255, 150),
                 A.AlignRight | A.AlignVCenter, bold=False)
            self.rects.append(("found", addr, r))
            y += 46 * s
        self._back(p, w, h, s)

    def _paint_lobby(self, p: QPainter, w: int, h: int, s: float, t: float) -> None:
        self._shade(p, w, h)
        g = self.g
        on = g.online
        if on is None:
            return
        host = on.is_host
        info = on.lobby() if host else on.info
        if info is None:  # joining: no answer yet
            self._title(p, s, "JOINING", f"Reaching {on.address} ...")
            text(p, QRectF(54 * s, 180 * s, 800 * s, 30 * s), "Connecting" + "." * (1 + int(t * 2) % 3), 22 * s,
                 QColor(255, 255, 255))
            self._button(p, QRectF(54 * s, h - 66 * s, 190 * s, 38 * s), s, "CANCEL", False, "quit_online", None, 18)
            return
        people = info["pl"]
        host_name = people[0][1] if people else "?"
        mm = g.mm
        if mm is not None:
            host_name = mm.host_name or host_name
            self._title(p, s, "LOBBY", f"Host: {host_name}   ·   {len(people)} of {online.MAX_PLAYERS} players   ·   "
                        "empty places are played by bots")
        else:
            self._title(p, s, "LOBBY", f"{host_name}'s game   ·   {len(people)} of {online.MAX_PLAYERS} players   ·   "
                        "empty places are played by bots" if info["bots"] else
                        f"{host_name}'s game   ·   {len(people)} of {online.MAX_PLAYERS} players   ·   no bots")
        rows = self._rows()
        sel = rows[self.sel % len(rows)] if rows else ""
        y = 146 * s
        labels = {"mode": "MODE", "map": "MAP", "side": "HOST'S SIDE", "difficulty": "BOTS", "team": "YOUR TEAM"}
        shown = ("mode", "map") + (("side",) if info["mode"] != "control" else ()) + ("difficulty",) \
            + (() if host else ("team",))
        if mm is not None:  # FIND MATCH: who hosts and when it starts; the mode and the map come at the start
            want = mm.lobby_fit.get("mode", "any")
            text(p, QRectF(54 * s, y, 900 * s, 30 * s), f"HOST: {host_name.upper()}", 26 * s, col(GOLD), italic=True)
            y += 40 * s
            text(p, QRectF(54 * s, y, 900 * s, 24 * s), ("ANY MODE" if want == "any" else MODE_LABEL.get(want, ""))
                 + "   ·   the map is picked at the start   ·   the best placed player hosts", 15 * s,
                 QColor(255, 255, 255, 200), bold=False)
            y += 40 * s
            shown = () if host else ("team",)
        for row in shown:
            lit = row == sel
            text(p, QRectF(54 * s, y, 116 * s, 40 * s), labels[row], 15 * s,
                 col(GOLD) if lit else QColor(255, 255, 255, 190))
            x = 170 * s
            mine = host or row == "team"  # what this player may change
            if row == "team":
                choices, cur = [-1, 0, 1], on.team
            elif row == "difficulty":
                choices = list(DIFFICULTIES) + ["Off"]
                cur = info["diff"] if info["bots"] else "Off"
            else:
                choices = MAPS_BY_MODE[info["mode"]] if row == "map" else self._choices(row)
                cur = info[row]
            for ch in choices:
                label = {"mode": MODE_LABEL.get(ch, ""), "map": MAP_INFO.get(ch, ("",))[0],
                         "team": {-1: "EITHER", 0: online.TEAM_NAMES[0] + "  (THE HOST'S)",
                                  1: online.TEAM_NAMES[1]}.get(ch, "")}.get(row, str(ch).upper())
                if not mine and ch != cur:
                    continue  # a joined player is shown what the host chose, nothing to click
                p.setFont(hud.fnt(17 * s, True, True))
                bw = max(p.fontMetrics().horizontalAdvance(label) + 36 * s, 100 * s)
                r = QRectF(x, y, bw, 38 * s)
                if mine:
                    self._button(p, r, s, label, cur == ch, row, ch, 17, GOLD if lit else (255, 255, 255))
                else:
                    p.setPen(NOPEN)
                    p.setBrush(QColor(22, 28, 46, 215))
                    p.drawPolygon(slant(r, 0.18))
                    text(p, r, label, 17 * s, QColor(255, 255, 255), A.AlignCenter, italic=True)
                x += bw + 8 * s
            if row == "map":
                ph = min(h - 560 * s, 190 * s)  # the map's picture, in the gap above the buttons
                if ph > 90 * s:
                    draw_preview(p, QRectF(54 * s, h - 140 * s - ph, ph * 16 / 9, ph), info["map"], s)
                text(p, QRectF(x + 8 * s, y, 520 * s, 38 * s), MAP_INFO[info["map"]][2], 12 * s,
                     QColor(255, 255, 255, 170), A.AlignLeft | A.AlignVCenter | Qt.TextFlag.TextWordWrap, bold=False)
            y += 52 * s
        # the hero
        lit = sel == "hero"
        text(p, QRectF(54 * s, y, 116 * s, 40 * s), "YOUR HERO", 15 * s,
             col(GOLD) if lit else QColor(255, 255, 255, 190))
        x = 170 * s
        for hid in HERO_ORDER:
            hero = HEROES[hid]
            r = QRectF(x, y - 2 * s, 78 * s, 96 * s)
            cur = g.cfg["hero"] == hid
            hov = self.hover_id == ("hero", hid)
            p.setPen(QPen(col(GOLD), 3 * s) if cur else NOPEN)
            p.setBrush(QColor(52, 60, 92, 240) if (cur or hov) else QColor(22, 28, 46, 215))
            p.drawPolygon(slant(r, 0.07))
            img = g.portrait(hid, True, False, 96)
            if img is not None:
                p.drawImage(QRectF(r.left() + 13 * s, r.top() + 6 * s, 52 * s, 52 * s), img)
            text(p, QRectF(r.left(), r.top() + 58 * s, r.width(), 18 * s), hero.name, 13 * s, QColor(255, 255, 255),
                 A.AlignCenter, italic=True)
            icon(p, hero.role, QRectF(r.center().x() - 7 * s, r.top() + 77 * s, 14 * s, 14 * s),
                 col(ROLE_RGB[hero.role]))
            self.rects.append(("hero", hid, r))
            x += 86 * s
        hero = HEROES[g.cfg["hero"]]
        text(p, QRectF(170 * s, y + 98 * s, 600 * s, 22 * s),
             f"{hero.name}  ·  {hero.title}  ·  {ROLE_LABEL[hero.role]}: {ROLE_BLURB[hero.role]}", 13 * s,
             QColor(255, 255, 255, 215), bold=False)
        # start, or wait
        if mm is not None:
            cd = mm.countdown
            line = "The match is running: loading it..." if info["st"] == "match" else (
                f"Match starts in {int(cd) + 1}" if cd is not None else
                "Waiting for players" + "." * (1 + int(t * 2) % 3))
            x0 = 54 * s
            if host and info["st"] != "match":
                self._button(p, QRectF(54 * s, h - 128 * s, 250 * s, 54 * s), s, "START NOW", sel == "start", "start",
                             None, 24)
                x0 = 320 * s
            text(p, QRectF(x0, h - 128 * s, 800 * s, 54 * s), line, 22 * s, QColor(255, 255, 255), italic=True)
        elif host:
            self._button(p, QRectF(54 * s, h - 128 * s, 300 * s, 54 * s), s, "START MATCH", sel == "start", "start",
                         None, 26)
            text(p, QRectF(370 * s, h - 128 * s, 520 * s, 54 * s), "Friends can also join while the match runs",
                 13 * s, QColor(255, 255, 255, 150), bold=False)
        else:
            line = "The match is running: loading it..." if info["st"] == "match" else \
                f"Waiting for {host_name} to start the match" + "." * (1 + int(t * 2) % 3)
            text(p, QRectF(54 * s, h - 128 * s, 800 * s, 54 * s), line, 22 * s, QColor(255, 255, 255), italic=True)
        self._button(p, QRectF(54 * s, h - 66 * s, 190 * s, 38 * s), s, "CLOSE GAME" if host else "LEAVE GAME", False,
                     "quit_online", None, 18)
        text(p, QRectF(256 * s, h - 66 * s, 300 * s, 38 * s), "Esc", 13 * s, QColor(255, 255, 255, 150), bold=False)
        # on the right: how to get in, and who is in
        px = w - 430 * s
        pw = 402 * s
        p.setPen(NOPEN)
        p.setBrush(QColor(10, 14, 28, 228))
        p.drawRect(QRectF(px, 28 * s, pw, h - 56 * s))
        p.setBrush(col(GOLD))
        p.drawRect(QRectF(px, 28 * s, pw, 5 * s))
        x, tw = px + 20 * s, pw - 40 * s
        y = 44 * s
        wrap = A.AlignLeft | A.AlignTop | Qt.TextFlag.TextWordWrap
        if mm is not None:
            text(p, QRectF(x, y, tw, 18 * s), "FIND MATCH", 12 * s, col(GOLD))
            text(p, QRectF(x, y + 18 * s, tw, 34 * s), f"Host: {host_name}", 22 * s, QColor(255, 255, 255), italic=True)
            text(p, QRectF(x, y + 54 * s, tw, 36 * s), mm.scope or "Through the relay and this network", 12 * s,
                 QColor(255, 255, 255, 170), wrap, bold=False)
            y += 94 * s
        elif host:
            text(p, QRectF(x, y, tw, 18 * s), "FRIENDS ON YOUR NETWORK TYPE THIS TO JOIN", 12 * s, col(GOLD))
            text(p, QRectF(x, y + 18 * s, tw, 40 * s), on.lan, 30 * s, QColor(255, 255, 255), italic=True)
            y += 66 * s
            if on.internet:
                text(p, QRectF(x, y, tw, 18 * s), "FRIENDS ON THE INTERNET TYPE THIS TO JOIN", 12 * s, col(GOLD))
                public = on.net.public or "..."
                text(p, QRectF(x, y + 18 * s, tw, 46 * s), public, (38 if len(public) < 12 else 26) * s,
                     QColor(255, 255, 255), italic=True)
                text(p, QRectF(x, y + 66 * s, tw, 36 * s), on.net.upnp, 13 * s, QColor(255, 255, 255, 200), wrap,
                     bold=False)
                y += 106 * s
            else:
                text(p, QRectF(x, y, tw, 34 * s), "Local network only. For friends elsewhere, close this game and "
                     "host it again open to the internet.", 12 * s, QColor(255, 255, 255, 160), wrap, bold=False)
                y += 44 * s
            if on.net.password:
                text(p, QRectF(x, y, tw, 18 * s), "They will be asked for the password.", 12 * s,
                     QColor(255, 255, 255, 160), bold=False)
                y += 24 * s
        else:
            text(p, QRectF(x, y, tw, 18 * s), "JOINED AT", 12 * s, col(GOLD))
            text(p, QRectF(x, y + 18 * s, tw, 34 * s), on.address, 22 * s, QColor(255, 255, 255), italic=True)
            text(p, QRectF(x, y + 54 * s, tw, 18 * s), f"ping {int(on.ping() * 1000)} ms", 13 * s,
                 QColor(255, 255, 255, 200), bold=False)
            y += 84 * s
        text(p, QRectF(x, y, tw, 18 * s), "PLAYERS", 12 * s, col(GOLD))
        y += 24 * s
        for pid, name, team, hid, ping in people:
            p.setPen(NOPEN)
            p.setBrush(QColor(30, 38, 62, 230))
            p.drawRect(QRectF(x, y, tw, 34 * s))
            img = g.portrait(hid, True, False, 96)
            if img is not None:
                p.drawImage(QRectF(x + 4 * s, y + 3 * s, 28 * s, 28 * s), img)
            text(p, QRectF(x + 40 * s, y, 150 * s, 34 * s), name, 16 * s, QColor(255, 255, 255))
            tl = online.TEAM_NAMES[team] if team in (0, 1) else "EITHER TEAM"
            text(p, QRectF(x + 190 * s, y, 110 * s, 34 * s), tl, 12 * s, QColor(255, 255, 255, 190), bold=False)
            text(p, QRectF(x, y, tw - 8 * s, 34 * s), "host" if pid == 0 else f"{ping} ms", 12 * s,
                 QColor(255, 255, 255, 170), A.AlignRight | A.AlignVCenter, bold=False)
            y += 38 * s
        # chat, at the foot of the panel
        mine = on.team if not host else 0
        if not g.chat.open:
            text(p, QRectF(x, h - 58 * s, tw, 18 * s), "Enter: chat", 12 * s, QColor(255, 255, 255, 150), bold=False)
        hud.chat(p, h, g, x, h - (64 if g.chat.open else 62) * s, tw, mine, top=y + 6 * s, keep=True)

    def _paint_play(self, p: QPainter, w: int, h: int, s: float, t: float) -> None:
        g = QLinearGradient(0, 0, w * 0.72, 0)
        g.setColorAt(0, QColor(8, 12, 26, 225))
        g.setColorAt(0.8, QColor(8, 12, 26, 150))
        g.setColorAt(1, QColor(8, 12, 26, 0))
        p.fillRect(QRectF(0, 0, w * 0.72, h), g)
        self._title(p, s, "PLAY", "You and four bots against five bots")
        cfg = self.g.cfg
        rows = self._rows()
        y = 150 * s
        labels = {"mode": "MODE", "map": "MAP", "side": "FIRST SIDE", "halves": "HALVES", "difficulty": "BOTS", "hero": "HERO"}
        for i, row in enumerate(rows):
            on = i == self.sel
            if row == "start":
                self._button(p, QRectF(54 * s, h - 128 * s, 300 * s, 54 * s), s, "START MATCH", on, "start", None, 26)
                continue
            text(p, QRectF(54 * s, y, 110 * s, 40 * s), labels[row], 16 * s,
                 col(GOLD) if on else QColor(255, 255, 255, 190))
            x = 170 * s
            if row == "hero":
                for hid in HERO_ORDER:
                    hero = HEROES[hid]
                    r = QRectF(x, y - 4 * s, 78 * s, 96 * s)
                    cur = cfg["hero"] == hid
                    hov = self.hover_id == ("hero", hid)
                    p.setPen(QPen(col(GOLD), 3 * s) if cur else NOPEN)
                    p.setBrush(QColor(52, 60, 92, 240) if (cur or hov) else QColor(22, 28, 46, 215))
                    p.drawPolygon(slant(r, 0.07))
                    img = self.g.portrait(hid, True, False, 96)
                    if img is not None:
                        p.drawImage(QRectF(r.left() + 13 * s, r.top() + 6 * s, 52 * s, 52 * s), img)
                    text(p, QRectF(r.left(), r.top() + 58 * s, r.width(), 18 * s), hero.name, 13 * s,
                         QColor(255, 255, 255), A.AlignCenter, italic=True)
                    icon(p, hero.role, QRectF(r.center().x() - 7 * s, r.top() + 77 * s, 14 * s, 14 * s),
                         col(ROLE_RGB[hero.role]))
                    self.rects.append(("hero", hid, r))
                    x += 86 * s
                hero = HEROES[cfg["hero"]]
                text(p, QRectF(170 * s, y + 98 * s, 600 * s, 22 * s),
                     f"{hero.name}  ·  {hero.title}  ·  {ROLE_LABEL[hero.role]}: {ROLE_BLURB[hero.role]}", 14 * s,
                     QColor(255, 255, 255, 215), bold=False)
                y += 130 * s
                continue
            for ch in self._choices(row):
                label = {"mode": MODE_LABEL.get(ch, ""), "map": MAP_INFO.get(ch, ("",))[0]}.get(row, str(ch).upper())
                p.setFont(hud.fnt(18 * s, True, True))
                bw = max(p.fontMetrics().horizontalAdvance(label) + 40 * s, 110 * s)
                self._button(p, QRectF(x, y, bw, 40 * s), s, label, cfg[row] == ch, row, ch, 18,
                             (255, 255, 255) if not on else GOLD)
                x += bw + 8 * s
            note = {"mode": MODE_BLURB[cfg["mode"]], "map": MAP_INFO[cfg["map"]][2],
                    "side": "Attackers push the cart. Defenders hold it back until the clock runs out.",
                    "halves": "Two: the teams swap sides at half time and the better push wins. One: a single push.",
                    "difficulty": "How well the enemy bots aim, react and use their abilities."}[row]
            text(p, QRectF(170 * s, y + 42 * s, 640 * s, 20 * s), note, 13 * s, QColor(255, 255, 255, 180),
                 bold=False)
            y += 74 * s
        self._back(p, w, h, s)
        pw = min(400 * s, w - 900 * s)
        if pw > 200 * s:  # the chosen map's picture, where there is room beside the rows
            draw_preview(p, QRectF(w - pw - 40 * s, 150 * s, pw, pw * 9 / 16), cfg["map"], s)
        text(p, QRectF(370 * s, h - 128 * s, 500 * s, 54 * s), "← →: change   ·   Enter: start", 13 * s,
             QColor(255, 255, 255, 150), bold=False)

    def _paint_heroes(self, p: QPainter, w: int, h: int, s: float, t: float) -> None:
        self._title(p, s, "HEROES")
        y = 150 * s
        for i, hid in enumerate(HERO_ORDER):
            hero = HEROES[hid]
            on = i == self.sel
            r = QRectF(54 * s, y, 210 * s, 50 * s)
            hov = self.hover_id == ("pick", hid)
            p.setPen(NOPEN)
            p.setBrush(col(GOLD, 240) if on else (QColor(60, 70, 100, 230) if hov else QColor(22, 28, 46, 215)))
            p.drawPolygon(slant(r, 0.16))
            img = self.g.portrait(hid, True, False, 96)
            if img is not None:
                p.drawImage(QRectF(r.left() + 14 * s, r.top() + 5 * s, 40 * s, 40 * s), img)
            text(p, QRectF(r.left() + 62 * s, r.top(), 110 * s, r.height()), hero.name, 20 * s,
                 QColor(16, 20, 34) if on else QColor(255, 255, 255), italic=True, shadow=not on)
            icon(p, hero.role, QRectF(r.right() - 38 * s, r.top() + 17 * s, 16 * s, 16 * s),
                 QColor(16, 20, 34) if on else col(ROLE_RGB[hero.role]))
            self.rects.append(("pick", hid, r))
            y += 58 * s
        # the kit
        hero = HEROES[HERO_ORDER[self.sel % len(HERO_ORDER)]]
        px = w - 560 * s
        panel = QRectF(px, 28 * s, 532 * s, h - 56 * s)
        p.setPen(NOPEN)
        p.setBrush(QColor(10, 14, 28, 225))
        p.drawRect(panel)
        p.setBrush(col(hero.color))
        p.drawRect(QRectF(px, 28 * s, 532 * s, 6 * s))
        x = px + 24 * s
        tw = 484 * s
        text(p, QRectF(x, 44 * s, tw, 50 * s), hero.name, 46 * s, QColor(255, 255, 255), italic=True)
        icon(p, hero.role, QRectF(x, 100 * s, 18 * s, 18 * s), col(ROLE_RGB[hero.role]))
        text(p, QRectF(x + 26 * s, 98 * s, tw, 22 * s), f"{ROLE_LABEL[hero.role]}   ·   {hero.title}", 15 * s,
             col(ROLE_RGB[hero.role]))
        stars = "●" * hero.stars + "○" * (3 - hero.stars)
        text(p, QRectF(x, 98 * s, tw, 22 * s), f"difficulty  {stars}", 13 * s, QColor(255, 255, 255, 190),
             A.AlignRight | A.AlignVCenter, bold=False)
        wrap = A.AlignLeft | A.AlignTop | Qt.TextFlag.TextWordWrap
        text(p, QRectF(x, 128 * s, tw, 64 * s), hero.blurb, 14 * s, QColor(255, 255, 255, 225), wrap, bold=False)
        # health
        y = 198 * s
        bar = QRectF(x, y, tw, 12 * s)
        k = tw / 700.0
        xx = bar.left()
        for amount, c in ((hero.hp, QColor(245, 245, 245)), (hero.armor, QColor(255, 170, 60)),
                          (hero.shield, QColor(90, 190, 255))):
            if amount:
                p.setBrush(c)
                p.drawRect(QRectF(xx, y, amount * k - 2 * s, 12 * s))
                xx += amount * k
        parts = [f"{hero.hp} health"] + ([f"{hero.armor} armour"] if hero.armor else []) + \
            ([f"{hero.shield} shields"] if hero.shield else [])
        text(p, QRectF(x, y + 14 * s, tw, 20 * s), "  +  ".join(parts) + f"   ·   speed {hero.speed:g} m/s", 13 * s,
             QColor(255, 255, 255, 200), bold=False)
        y += 44 * s
        g = self.g
        wpn = hero.weapon
        entries = [("melee" if False else None, wpn.name, "LMB", f"{wpn.mag} in the magazine" if wpn.kind != "cone"
                    else "tank of 100", wpn.desc),
                   (hero.a1.id, hero.a1.name, g.key_name("Ability 1"),
                    f"{hero.a1.cd:g} s" + (f"  ·  {hero.a1.charges} charges" if hero.a1.charges > 1 else ""),
                    hero.a1.desc),
                   (hero.a2.id, hero.a2.name, g.key_name("Ability 2"), f"{hero.a2.cd:g} s", hero.a2.desc),
                   (hero.ult.id, hero.ult.name, g.key_name("Ultimate"), f"ultimate  ·  {hero.ult.cost} charge",
                    hero.ult.desc)]
        for ic, name, key, meta, desc in entries:
            box = QRectF(x, y, 46 * s, 46 * s)
            ult = ic == hero.ult.id
            p.setPen(NOPEN)
            p.setBrush(col(GOLD) if ult else col(hero.glow))
            p.drawPolygon(slant(box, 0.14))
            if ic:
                icon(p, ic, QRectF(box.left() + 8 * s, box.top() + 8 * s, 30 * s, 30 * s), QColor(16, 20, 34))
            else:
                text(p, box, "◎", 26 * s, QColor(16, 20, 34), A.AlignCenter, shadow=False)
            text(p, QRectF(x + 58 * s, y - 2 * s, tw - 58 * s, 22 * s), name, 18 * s, QColor(255, 255, 255),
                 italic=True)
            text(p, QRectF(x + 58 * s, y - 2 * s, tw - 58 * s, 22 * s), f"[{key}]   {meta}", 12 * s,
                 col(GOLD) if ult else QColor(255, 255, 255, 170), A.AlignRight | A.AlignVCenter, bold=False)
            text(p, QRectF(x + 58 * s, y + 20 * s, tw - 58 * s, 54 * s), desc, 13 * s, QColor(255, 255, 255, 215),
                 wrap, bold=False)
            y += 78 * s
        if hero.tips:
            text(p, QRectF(x, y, tw, 18 * s), "TIPS", 12 * s, col(GOLD))
            text(p, QRectF(x, y + 18 * s, tw, 60 * s), "\n".join("·  " + tip for tip in hero.tips), 13 * s,
                 QColor(255, 255, 255, 215), wrap, bold=False)
        self._button(p, QRectF(panel.right() - 224 * s, panel.bottom() - 54 * s, 200 * s, 40 * s), s,
                     "PLAY THIS HERO", False, "use", None, 17)
        self._back(p, w, h, s)

    def _paint_options(self, p: QPainter, w: int, h: int, s: float, t: float) -> None:
        if not self.paused:
            p.fillRect(QRectF(0, 0, w, h), QColor(8, 12, 26, 150))
        self._title(p, s, "OPTIONS", "Mouse speed and keys are under Controls")
        st = self.g.settings
        rows = (("fov", "FIELD OF VIEW", f"{st['fov']}°", "How wide you see (70 to 110)."),
                ("quality", "GRAPHICS", QUALITY[st["quality"]],
                 "High: bloom, soft shadow edges, smooth edges. Low is the fastest."),
                ("shadows", "SHADOWS", SHADOWS[st["shadows"]], "Sharp looks best; Off is fastest."),
                ("outlines", "TEAM OUTLINES", "On" if st["outlines"] else "Off",
                 "Red round enemies, blue round your team."),
                ("cross", "CROSSHAIR", CROSS[st["cross"]][0], "Its colour."),
                ("names", "NAME PLATES", "On" if st["names"] else "Off", "Names and health over heads."))
        y = 170 * s
        for i, (rid, label, value, note) in enumerate(rows):
            on = i == self.sel
            r = QRectF(54 * s, y, 620 * s, 50 * s)
            p.setPen(NOPEN)
            p.setBrush(QColor(52, 60, 92, 235) if on else QColor(22, 28, 46, 215))
            p.drawPolygon(slant(r, 0.1))
            text(p, QRectF(r.left() + 26 * s, y, 280 * s, 50 * s), label, 19 * s, QColor(255, 255, 255), italic=True)
            text(p, QRectF(r.left() + 300 * s, y, 290 * s, 50 * s), f"◂  {value}  ▸", 19 * s,
                 col(CROSS[st["cross"]][1]) if rid == "cross" else col(GOLD), A.AlignRight | A.AlignVCenter)
            if on:
                text(p, QRectF(r.right() + 14 * s, y, 420 * s, 50 * s), note, 14 * s, QColor(255, 255, 255, 200),
                     bold=False)
            self.rects.append((rid, None, r))
            y += 60 * s
        self._back(p, w, h, s)

    def _paint_stats(self, p: QPainter, w: int, h: int, s: float, t: float) -> None:
        p.fillRect(QRectF(0, 0, w, h), QColor(8, 12, 26, 190))
        self._title(p, s, "STATISTICS")
        st = self.g.stats
        n = max(st["matches"], 1)
        mins = st["time"] / 60.0
        cells = (("MATCHES", f"{st['matches']}"), ("WINS", f"{st['wins']}"),
                 ("WIN RATE", f"{100 * st['wins'] // n}%" if st["matches"] else "-"),
                 ("ELIMINATIONS", f"{st['elims']:,}"), ("FINAL BLOWS", f"{st['final']:,}"),
                 ("DEATHS", f"{st['deaths']:,}"), ("DAMAGE", f"{st['damage']:,}"), ("HEALING", f"{st['healing']:,}"),
                 ("ULTIMATES", f"{st['ults']:,}"), ("BEST ELIMS", f"{st['best_elims']}"),
                 ("TIME PLAYED", f"{int(mins // 60)}h {int(mins % 60):02d}m"),
                 ("CONTROL W-L", f"{st['modes']['control'][0]}-{st['modes']['control'][1]}"),
                 ("ESCORT W-L", f"{st['modes']['escort'][0]}-{st['modes']['escort'][1]}"),
                 ("HYBRID W-L", f"{st['modes']['hybrid'][0]}-{st['modes']['hybrid'][1]}"))
        x, y = 54 * s, 140 * s
        for i, (label, value) in enumerate(cells):
            r = QRectF(x + (i % 5) * 180 * s, y + (i // 5) * 84 * s, 168 * s, 72 * s)
            p.setPen(NOPEN)
            p.setBrush(QColor(22, 28, 46, 225))
            p.drawPolygon(slant(r, 0.1))
            text(p, QRectF(r.left() + 20 * s, r.top() + 6 * s, r.width(), 18 * s), label, 12 * s,
                 QColor(255, 255, 255, 170))
            text(p, QRectF(r.left() + 20 * s, r.top() + 24 * s, r.width(), 42 * s), value, 32 * s,
                 QColor(255, 255, 255), italic=True)
        y += 3 * 84 * s + 10 * s
        heads = (("HERO", 0), ("MATCHES", 250), ("WINS", 340), ("TIME", 430), ("ELIMS", 520), ("DEATHS", 610),
                 ("ELIMS / LIFE", 720))
        for label, dx in heads:
            text(p, QRectF(x + dx * s, y, 150 * s, 20 * s), label, 12 * s, QColor(255, 255, 255, 170))
        y += 22 * s
        for hid in HERO_ORDER:
            hero = HEROES[hid]
            hs = st["heroes"].get(hid, {})
            img = self.g.portrait(hid, True, False, 96)
            if img is not None:
                p.drawImage(QRectF(x, y, 26 * s, 26 * s), img)
            text(p, QRectF(x + 34 * s, y, 150 * s, 26 * s), hero.name, 16 * s, QColor(255, 255, 255), italic=True)
            icon(p, hero.role, QRectF(x + 150 * s, y + 6 * s, 14 * s, 14 * s), col(ROLE_RGB[hero.role]))
            tm = hs.get("time", 0.0) / 60.0
            kd = hs.get("elims", 0) / max(hs.get("deaths", 0), 1)
            for (_label, dx), v in zip(heads[1:], (hs.get("matches", 0), hs.get("wins", 0), f"{int(tm)} min",
                                                  hs.get("elims", 0), hs.get("deaths", 0), f"{kd:.1f}"),
                                      strict=True):
                text(p, QRectF(x + dx * s, y, 150 * s, 26 * s), f"{v}", 15 * s, QColor(255, 255, 255, 225),
                     bold=False)
            y += 30 * s
        self._back(p, w, h, s)

    def paint_loading(self, p: QPainter, w: int, h: int, t: float, key: str, mode: str, tip: str) -> None:
        s = h / 780.0
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0, QColor(18, 28, 60))
        g.setColorAt(1, QColor(8, 10, 22))
        p.fillRect(QRectF(0, 0, w, h), g)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        name, _mode, blurb = MAP_INFO[key]
        text(p, QRectF(60 * s, h * 0.34, w, 30 * s), MODE_LABEL[mode], 24 * s, col(GOLD), italic=True)
        text(p, QRectF(58 * s, h * 0.34 + 30 * s, w, 80 * s), name, 72 * s, QColor(255, 255, 255), italic=True)
        text(p, QRectF(60 * s, h * 0.34 + 116 * s, w * 0.8, 26 * s), blurb, 18 * s, QColor(255, 255, 255, 220),
             bold=False)
        text(p, QRectF(60 * s, h * 0.34 + 150 * s, w * 0.8, 26 * s), MODE_BLURB[mode], 15 * s,
             QColor(255, 255, 255, 180), bold=False)
        text(p, QRectF(60 * s, h - 90 * s, w * 0.8, 24 * s), "TIP   " + tip, 15 * s, QColor(255, 255, 255, 200),
             bold=False)
        p.setPen(NOPEN)
        p.setBrush(col(GOLD))
        k = (t * 0.9) % 1.0
        p.drawPolygon(slant(QRectF(60 * s + k * 300 * s, h - 56 * s, 80 * s, 6 * s), 0.9))
