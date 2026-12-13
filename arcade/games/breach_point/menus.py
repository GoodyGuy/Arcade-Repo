"""BREACH POINT's menus: the title, match set-up (map, agent, difficulty, length, side), the agents explained, options,
the service record, the pause menu and the loading card. Every screen paints itself and registers what can be clicked
with ``UI``; the game widget turns a click (or Enter on the focused item) into an action."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPolygonF

from . import config as C
from .hud import (ACCENT, ALLY, CROSS_COLOURS, DIM, ENEMY, INK, PAPER, ability_pix, draw_chat, minimap_pix, rgba, snap,
                  text, weapon_pix)
from .maps import MAP_INFO, MAP_ORDER

AL = Qt.AlignmentFlag


class UI:
    """What was painted that can be clicked: (rectangle, action)."""

    def __init__(self) -> None:
        self.items: list = []
        self.mouse = QPointF(-10, -10)
        self.focus = -1
        self.use_keys = False

    def begin(self) -> None:
        self.items = []

    def hover(self, r: QRectF) -> bool:
        return not self.use_keys and r.contains(self.mouse)

    def button(self, r: QRectF, action: tuple) -> bool:
        self.items.append((QRectF(r), action))
        if self.use_keys:
            return len(self.items) - 1 == self.focus
        return r.contains(self.mouse)

    def at(self, pos: QPointF) -> tuple | None:
        for r, action in reversed(self.items):
            if r.contains(pos):
                return action
        return None

    def step(self, d: int) -> None:
        if self.items:
            self.use_keys = True
            self.focus = (self.focus + d) % len(self.items) if self.focus >= 0 else 0

    def focused(self) -> tuple | None:
        if self.use_keys and 0 <= self.focus < len(self.items):
            return self.items[self.focus][1]
        return None

    def moved(self, pos: QPointF) -> None:
        self.mouse = pos
        self.use_keys = False


def backdrop(p: QPainter, w: int, h: int, t: float) -> None:
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0.0, QColor(26, 22, 44))
    g.setColorAt(1.0, QColor(12, 11, 22))
    p.fillRect(QRectF(0, 0, w, h), g)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(Qt.PenStyle.NoPen)
    s = h / 780
    drift = (t * 14) % (160 * s)
    p.setBrush(QColor(255, 198, 46, 14))
    for i in range(-2, 14):
        x = i * 160 * s + drift
        p.drawPolygon(QPolygonF([QPointF(x, h), QPointF(x + 60 * s, h), QPointF(x + 60 * s + h * 0.5, 0),
                                 QPointF(x + h * 0.5, 0)]))
    p.setBrush(QColor(255, 198, 46, 235))
    p.drawPolygon(QPolygonF([QPointF(w * 0.6, 0), QPointF(w * 0.6 + 26 * s, 0), QPointF(w * 0.6 - h * 0.42 + 26 * s, h),
                             QPointF(w * 0.6 - h * 0.42, h)]))
    p.setBrush(QColor(255, 61, 139, 200))
    p.drawPolygon(QPolygonF([QPointF(w * 0.6 + 40 * s, 0), QPointF(w * 0.6 + 48 * s, 0),
                             QPointF(w * 0.6 - h * 0.42 + 48 * s, h), QPointF(w * 0.6 - h * 0.42 + 40 * s, h)]))
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)


def _button(p: QPainter, ui: UI, r: QRectF, label: str, action: tuple, s: float, big: bool = False,
            on: bool = False, sub: str = "") -> bool:
    hov = ui.button(r, action)
    bg = QColor(255, 198, 46) if hov else (QColor(60, 54, 92, 235) if on else QColor(30, 27, 48, 225))
    p.fillRect(r, bg)
    if on and not hov:
        p.fillRect(QRectF(r.x(), r.y(), 4 * s, r.height()), ACCENT)
    col = INK if hov else PAPER
    if sub:
        text(p, QRectF(r.x() + 16 * s, r.y() + 4 * s, r.width() - 24 * s, r.height() * 0.55), label,
             (20 if big else 14) * s, col, AL.AlignLeft | AL.AlignVCenter)
        text(p, QRectF(r.x() + 16 * s, r.y() + r.height() * 0.52, r.width() - 24 * s, r.height() * 0.4), sub, 10 * s,
             INK if hov else DIM, AL.AlignLeft | AL.AlignVCenter, False)
    else:
        text(p, QRectF(r.x() + 16 * s, r.y(), r.width() - 24 * s, r.height()), label, (20 if big else 13) * s, col,
             AL.AlignLeft | AL.AlignVCenter)
    return hov


def _title(p: QPainter, w: int, s: float, label: str, sub: str = "") -> None:
    text(p, QRectF(60 * s, 34 * s, w, 50 * s), label, 38 * s, PAPER, AL.AlignLeft | AL.AlignVCenter)
    p.fillRect(QRectF(60 * s, 88 * s, 90 * s, 4 * s), ACCENT)
    if sub:
        text(p, QRectF(60 * s, 96 * s, w, 22 * s), sub, 12 * s, DIM, AL.AlignLeft | AL.AlignVCenter, False)


def paint_main(p: QPainter, w: int, h: int, g) -> None:  # noqa: ANN001
    s = h / 780
    ui = g.ui
    text(p, QRectF(60 * s, 120 * s, w, 96 * s), "BREACH", 92 * s, PAPER, AL.AlignLeft | AL.AlignVCenter)
    text(p, QRectF(60 * s, 204 * s, w, 96 * s), "POINT", 92 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
    text(p, QRectF(64 * s, 300 * s, w, 24 * s), "FIVE AGAINST FIVE  ·  ONE LIFE A ROUND  ·  PLANT IT OR STOP IT", 13 * s,
         DIM, AL.AlignLeft | AL.AlignVCenter)
    rows = (("PLAY", ("page", "play"), "Against bots: pick a map, an agent and a side"),
            ("FIND MATCH", ("page", "find"), "Online: one button, the game finds the players and the host"),
            ("PRIVATE MATCH", ("page", "private"), "Online: host your own game, or join one by its address or code"),
            ("AGENTS", ("page", "agents"), "Five kits, explained"),
            ("OPTIONS", ("page", "options"), "View, crosshair, controls"),
            ("RECORD", ("page", "stats"), "What you have done so far"),
            ("BACK TO THE ARCADE", ("exit",), ""))
    y = 336 * s
    for label, action, sub in rows:
        _button(p, ui, QRectF(60 * s, y, 360 * s, 52 * s), label, action, s, True, sub=sub)
        y += 59 * s
    st = g.stats
    if st["matches"]:
        text(p, QRectF(w - 420 * s, h - 60 * s, 380 * s, 20 * s),
             f"{st['wins']} WON  ·  {st['losses']} LOST  ·  {st['kills']} KILLS", 12 * s, DIM,
             AL.AlignRight | AL.AlignVCenter)


def paint_play(p: QPainter, w: int, h: int, g) -> None:  # noqa: ANN001
    s = h / 780
    ui = g.ui
    ch = g.choice
    _title(p, w, s, "NEW MATCH", "First to the round count wins. Sides swap one round before that.")
    x = 60 * s
    y = 134 * s
    text(p, QRectF(x, y, 300 * s, 20 * s), "MAP", 12 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
    n = len(MAP_ORDER)
    cw = min((w - 2 * x - (n - 1) * 12 * s) / n, 330 * s)
    for i, key in enumerate(MAP_ORDER):  # a card each: the map from above, its name; the chosen one's words beneath
        r = QRectF(x + i * (cw + 12 * s), y + 24 * s, cw, 132 * s)
        on = ch["map"] == key
        hov = ui.button(r, ("set", "map", key))
        p.fillRect(r, QColor(60, 54, 92, 235) if on else (QColor(44, 40, 66, 235) if hov else QColor(30, 27, 48, 225)))
        if on:
            p.fillRect(QRectF(r.x(), r.y(), r.width(), 4 * s), ACCENT)
        pm = g.map_preview(key, 92 * s)
        if pm is not None:
            pw = pm.width() / pm.devicePixelRatio()
            p.drawPixmap(QPointF(snap(r.center().x() - pw / 2), snap(r.y() + 10 * s)), pm)
        text(p, QRectF(r.x(), r.y() + 104 * s, cw, 24 * s), MAP_INFO[key][0], 14 * s, PAPER if on or hov else DIM)
    text(p, QRectF(x, y + 160 * s, w - 2 * x, 20 * s), MAP_INFO[ch["map"]][1], 11.5 * s, PAPER,
         AL.AlignLeft | AL.AlignVCenter, False)
    y += 190 * s
    text(p, QRectF(x, y, 300 * s, 20 * s), "AGENT", 12 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
    aw = 200 * s
    for i, key in enumerate(C.AGENT_ORDER):
        ag = C.AGENTS[key]
        r = QRectF(x + i * (aw + 10 * s), y + 24 * s, aw, 132 * s)
        on = ch["agent"] == key
        hov = ui.button(r, ("set", "agent", key))
        p.fillRect(r, QColor(60, 54, 92, 235) if on else (QColor(44, 40, 66, 235) if hov else QColor(30, 27, 48, 225)))
        p.fillRect(QRectF(r.x(), r.y(), r.width(), 5 * s), rgba(ag.color, 255 if on else 150))
        text(p, QRectF(r.x() + 12 * s, r.y() + 12 * s, aw, 26 * s), ag.name, 20 * s, rgba(ag.color),
             AL.AlignLeft | AL.AlignVCenter)
        text(p, QRectF(r.x() + 12 * s, r.y() + 38 * s, aw, 16 * s), ag.role.upper(), 10 * s, PAPER,
             AL.AlignLeft | AL.AlignVCenter)
        for k, ab in enumerate(ag.abilities):
            p.drawPixmap(QPointF(r.x() + 10 * s + k * 46 * s, r.y() + 60 * s),
                         ability_pix(ab.kind, int(40 * s), ag.color if on or hov else (150, 150, 165)))
        text(p, QRectF(r.x() + 12 * s, r.y() + 106 * s, aw - 20 * s, 18 * s), f'"{ag.line}"', 9.5 * s, DIM,
             AL.AlignLeft | AL.AlignVCenter, False)
    y += 176 * s
    groups = (("DIFFICULTY", "difficulty", [(k, v["label"]) for k, v in C.DIFFICULTY.items()]),
              ("FIRST TO", "rounds", [(n, f"{n} ROUNDS") for n in C.MATCH_LENGTHS]),
              ("START AS", "side", [("atk", "ATTACK"), ("def", "DEFENCE")]))
    gx = x
    for label, key, opts in groups:
        text(p, QRectF(gx, y, 300 * s, 20 * s), label, 12 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
        bw = 104 * s
        for i, (val, name) in enumerate(opts):
            _button(p, ui, QRectF(gx + i * (bw + 6 * s), y + 24 * s, bw, 40 * s), name, ("set", key, val), s,
                    on=ch[key] == val)
        gx += len(opts) * (bw + 6 * s) + 26 * s
    y += 92 * s
    _button(p, ui, QRectF(x, y, 300 * s, 60 * s), "START MATCH", ("start",), s, True)
    _button(p, ui, QRectF(x + 316 * s, y, 160 * s, 60 * s), "BACK", ("page", "main"), s, True)


def paint_agents(p: QPainter, w: int, h: int, g) -> None:  # noqa: ANN001
    s = h / 780
    ui = g.ui
    _title(p, w, s, "AGENTS", "Two abilities you buy, one that comes back on its own, one ultimate earned by points.")
    x, y = 60 * s, 136 * s
    for i, key in enumerate(C.AGENT_ORDER):
        ag = C.AGENTS[key]
        r = QRectF(x, y + i * 62 * s, 230 * s, 54 * s)
        on = g.agent_page == key
        hov = ui.button(r, ("agent_page", key))
        p.fillRect(r, QColor(60, 54, 92, 235) if on else (QColor(44, 40, 66, 235) if hov else QColor(30, 27, 48, 225)))
        p.fillRect(QRectF(r.x(), r.y(), 5 * s, r.height()), rgba(ag.color))
        text(p, QRectF(r.x() + 18 * s, r.y() + 4 * s, 200 * s, 28 * s), ag.name, 19 * s, rgba(ag.color),
             AL.AlignLeft | AL.AlignVCenter)
        text(p, QRectF(r.x() + 18 * s, r.y() + 30 * s, 200 * s, 18 * s), ag.role.upper(), 10 * s, DIM,
             AL.AlignLeft | AL.AlignVCenter)
    _button(p, ui, QRectF(x, y + 5 * 62 * s + 14 * s, 230 * s, 46 * s), "BACK", ("page", "main"), s, True)
    ag = C.AGENTS[g.agent_page]
    px = x + 260 * s
    pw = w - px - 60 * s
    p.fillRect(QRectF(px, y, pw, 560 * s), QColor(24, 22, 40, 225))
    p.fillRect(QRectF(px, y, pw, 5 * s), rgba(ag.color))
    text(p, QRectF(px + 24 * s, y + 16 * s, pw, 50 * s), ag.name, 44 * s, rgba(ag.color),
         AL.AlignLeft | AL.AlignVCenter)
    text(p, QRectF(px + 24 * s, y + 66 * s, pw, 20 * s), f"{ag.role.upper()}  ·  {C.ROLES[ag.role]}", 12 * s, PAPER,
         AL.AlignLeft | AL.AlignVCenter)
    text(p, QRectF(px + 24 * s, y + 92 * s, pw - 48 * s, 44 * s), ag.about, 11.5 * s, DIM,
         AL.AlignLeft | AL.AlignTop | Qt.TextFlag.TextWordWrap, False)
    yy = y + 150 * s
    for ab in ag.abilities:
        r = QRectF(px + 24 * s, yy, pw - 48 * s, 90 * s)
        p.fillRect(r, QColor(34, 31, 54, 235))
        p.drawPixmap(QPointF(r.x() + 12 * s, r.y() + 13 * s), ability_pix(ab.kind, int(64 * s), ag.color))
        text(p, QRectF(r.x() + 92 * s, r.y() + 10 * s, 400 * s, 24 * s), ab.name, 17 * s, PAPER,
             AL.AlignLeft | AL.AlignVCenter)
        if ab.slot == "X":
            note = f"ULTIMATE  ·  {ab.points} POINTS  (a kill, a plant, a defuse, and one each round)"
        elif ab.slot == "E":
            note = f"FREE  ·  RETURNS EVERY {int(ab.recharge)} S" + (f"  ·  HOLDS {ab.charges}" if ab.charges > 1 else "")
        else:
            note = f"BOUGHT  ·  ¤ {ab.cost}" + (f"  ·  UP TO {ab.charges}" if ab.charges > 1 else "")
        text(p, QRectF(r.x() + 92 * s, r.y() + 34 * s, r.width() - 100 * s, 18 * s),
             f"[{g.key_label(ab.slot)}]  {note}", 10 * s, rgba(ag.color), AL.AlignLeft | AL.AlignVCenter)
        text(p, QRectF(r.x() + 92 * s, r.y() + 54 * s, r.width() - 104 * s, 34 * s), ab.desc, 11 * s, DIM,
             AL.AlignLeft | AL.AlignTop | Qt.TextFlag.TextWordWrap, False)
        yy += 98 * s


def option_rows(g) -> list:  # noqa: ANN001
    st = g.settings
    return [("FIELD OF VIEW", f"{st['fov']}°", "fov"),
            ("CROSSHAIR COLOUR", CROSS_COLOURS[st["cross_colour"] % len(CROSS_COLOURS)][0], "cross_colour"),
            ("CROSSHAIR SIZE", str(st["cross_size"]), "cross_size"),
            ("CROSSHAIR GAP", str(st["cross_gap"]), "cross_gap"),
            ("CENTRE DOT", "ON" if st["cross_dot"] else "OFF", "cross_dot"),
            ("CROSSHAIR SHOWS SPREAD", "ON" if st["cross_dynamic"] else "OFF", "cross_dynamic"),
            ("AIM DOWN SIGHTS", "TOGGLE" if st["ads_toggle"] else "HOLD", "ads_toggle"),
            ("CROUCH", "TOGGLE" if st["crouch_toggle"] else "HOLD", "crouch_toggle"),
            ("BUY PHASE", f"{st['buy_time']} S", "buy_time"),
            ("GRAPHICS", ("LOW", "MEDIUM", "HIGH")[st["quality"]], "quality")]


def paint_options(p: QPainter, w: int, h: int, g, back: tuple) -> None:  # noqa: ANN001
    s = h / 780
    ui = g.ui
    _title(p, w, s, "OPTIONS", "Mouse speed and key bindings are in the arcade's Controls panel.")
    x, y = 60 * s, 136 * s
    for label, value, key in option_rows(g):
        r = QRectF(x, y, 560 * s, 40 * s)
        p.fillRect(r, QColor(30, 27, 48, 225))
        text(p, QRectF(x + 16 * s, y, 300 * s, 40 * s), label, 13 * s, PAPER, AL.AlignLeft | AL.AlignVCenter)
        _button(p, ui, QRectF(x + 330 * s, y + 4 * s, 36 * s, 32 * s), "‹", ("opt", key, -1), s)
        text(p, QRectF(x + 370 * s, y, 130 * s, 40 * s), value, 13 * s, ACCENT)
        _button(p, ui, QRectF(x + 504 * s, y + 4 * s, 36 * s, 32 * s), "›", ("opt", key, 1), s)
        y += 46 * s
    text(p, QRectF(x, y, 560 * s, 30 * s), "Graphics: LOW is for old or built-in graphics chips (smaller, harder "
         "shadows, no smoothing of edges, no bloom).", 9.5 * s, DIM, AL.AlignLeft | AL.AlignVCenter, False)
    y += 34 * s
    _button(p, ui, QRectF(x, y, 270 * s, 50 * s), "CONTROLS…", ("controls",), s, True)
    _button(p, ui, QRectF(x + 290 * s, y, 270 * s, 50 * s), "BACK", back, s, True)
    # a crosshair to look at
    cx, cy = x + 760 * s, 300 * s
    p.fillRect(QRectF(cx - 130 * s, cy - 110 * s, 260 * s, 220 * s), QColor(110, 96, 90))
    p.fillRect(QRectF(cx - 130 * s, cy + 30 * s, 260 * s, 80 * s), QColor(70, 66, 72))
    st = g.settings
    col = QColor(*CROSS_COLOURS[st["cross_colour"] % len(CROSS_COLOURS)][1])
    ln = (4 + st["cross_size"] * 2) * s
    th = max(2.0 * s, 1.5) if st["cross_size"] < 4 else 3.0 * s
    gap = (2 + st["cross_gap"] * 1.5) * s
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        if dx:
            r = QRectF(cx + dx * gap if dx > 0 else cx - gap - ln, cy - th / 2, ln, th)
        else:
            r = QRectF(cx - th / 2, cy + dy * gap if dy > 0 else cy - gap - ln, th, ln)
        p.fillRect(r.adjusted(-1, -1, 1, 1), QColor(0, 0, 0, 150))
        p.fillRect(r, col)
    if st["cross_dot"]:
        p.fillRect(QRectF(cx - th / 2, cy - th / 2, th, th), col)


def paint_stats(p: QPainter, w: int, h: int, g) -> None:  # noqa: ANN001
    s = h / 780
    ui = g.ui
    st = g.stats
    _title(p, w, s, "RECORD")
    x, y = 60 * s, 136 * s
    kd = st["kills"] / max(st["deaths"], 1)
    acc = 100 * st["hits"] / max(st["shots"], 1)
    hs = 100 * st["heads"] / max(st["kills"], 1)
    cells = (("MATCHES", st["matches"]), ("WON", st["wins"]), ("LOST", st["losses"]),
             ("ROUNDS WON", st["rounds_won"]), ("ROUNDS LOST", st["rounds_lost"]), ("KILLS", st["kills"]),
             ("DEATHS", st["deaths"]), ("ASSISTS", st["assists"]), ("K / D", f"{kd:.2f}"),
             ("HEADSHOT KILLS", f"{hs:.0f}%"), ("ACCURACY", f"{acc:.0f}%"), ("PLANTS", st["plants"]),
             ("DEFUSES", st["defuses"]), ("MOST KILLS IN A MATCH", st["best_kills"]), ("DAMAGE", f"{st['damage']:,}"))
    cw, chh = 222 * s, 84 * s
    for i, (label, val) in enumerate(cells):
        r = QRectF(x + (i % 5) * (cw + 10 * s), y + (i // 5) * (chh + 10 * s), cw, chh)
        p.fillRect(r, QColor(30, 27, 48, 225))
        text(p, QRectF(r.x() + 14 * s, r.y() + 8 * s, cw, 44 * s), str(val), 30 * s, PAPER,
             AL.AlignLeft | AL.AlignVCenter)
        text(p, QRectF(r.x() + 14 * s, r.y() + 54 * s, cw, 20 * s), label, 10 * s, DIM, AL.AlignLeft | AL.AlignVCenter)
    y += 3 * (chh + 10 * s) + 16 * s
    text(p, QRectF(x, y, 300 * s, 20 * s), "BY AGENT  (played · won)", 12 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
    for i, key in enumerate(C.AGENT_ORDER):
        ag = C.AGENTS[key]
        pl, wn = st["agents"].get(key, [0, 0])
        r = QRectF(x + i * (cw + 10 * s), y + 26 * s, cw, 54 * s)
        p.fillRect(r, QColor(30, 27, 48, 225))
        p.fillRect(QRectF(r.x(), r.y(), 4 * s, r.height()), rgba(ag.color))
        text(p, QRectF(r.x() + 14 * s, r.y(), cw, 54 * s), ag.name, 15 * s, rgba(ag.color),
             AL.AlignLeft | AL.AlignVCenter)
        text(p, QRectF(r.x(), r.y(), cw - 14 * s, 54 * s), f"{pl} · {wn}", 15 * s, PAPER,
             AL.AlignRight | AL.AlignVCenter)
    y += 96 * s
    text(p, QRectF(x, y, 300 * s, 20 * s), "BY MAP  (played · won)", 12 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
    for i, key in enumerate(MAP_ORDER):
        pl, wn = st["maps"].get(key, [0, 0])
        r = QRectF(x + i * (cw + 10 * s), y + 26 * s, cw, 44 * s)
        p.fillRect(r, QColor(30, 27, 48, 225))
        text(p, QRectF(r.x() + 14 * s, r.y(), cw, 44 * s), MAP_INFO[key][0], 13 * s, PAPER,
             AL.AlignLeft | AL.AlignVCenter)
        text(p, QRectF(r.x(), r.y(), cw - 14 * s, 44 * s), f"{pl} · {wn}", 14 * s, PAPER,
             AL.AlignRight | AL.AlignVCenter)
    _button(p, ui, QRectF(x, h - 86 * s, 230 * s, 50 * s), "BACK", ("page", "main"), s, True)


def paint_pause(p: QPainter, w: int, h: int, g) -> None:  # noqa: ANN001
    s = h / 780
    ui = g.ui
    p.fillRect(QRectF(0, 0, w, h), QColor(10, 9, 18, 200))
    text(p, QRectF(0, 150 * s, w, 60 * s), "PAUSED", 46 * s, PAPER)
    m = g.match
    text(p, QRectF(0, 210 * s, w, 24 * s), f"{m.map.name}  ·  {m.score[0]} - {m.score[1]}", 14 * s, DIM)
    leave = "LEAVE THE MATCH" if g.net is None else ("CLOSE THE GAME FOR EVERYBODY" if g.net.role == "host"
                                                      else "LEAVE THE GAME")
    rows = (("RESUME", ("resume",)), ("OPTIONS", ("overlay", "options")), ("CONTROLS…", ("controls",)),
            (leave, ("leave",)))
    if g.net is not None:
        text(p, QRectF(0, 236 * s, w, 20 * s), "ONLINE: THE MATCH GOES ON WHILE THIS MENU IS OPEN", 11 * s, ACCENT)
    y = 270 * s
    for label, action in rows:
        _button(p, ui, QRectF(w / 2 - 170 * s, y, 340 * s, 54 * s), label, action, s, True)
        y += 64 * s
    tips = ("Stand still to shoot straight. The crosshair opens when you move.",
            "Shift walks without a sound. Running is heard through walls.",
            "Thin boards, crates and barricades can be shot through; brick cannot.",
            "A defuse keeps its first half if you have to let go.")
    text(p, QRectF(0, h - 90 * s, w, 22 * s), tips[int(g.time / 5) % len(tips)], 12 * s, ACCENT)


def paint_loading(p: QPainter, w: int, h: int, g, ready: bool) -> None:  # noqa: ANN001
    s = h / 780
    backdrop(p, w, h, g.time)
    ch = g.loading or g.choice  # (joined: what the host started)
    key = ch["map"]
    name, blurb = MAP_INFO[key]
    ag = C.AGENTS[ch["agent"]]
    text(p, QRectF(60 * s, 150 * s, w, 80 * s), name, 72 * s, PAPER, AL.AlignLeft | AL.AlignVCenter)
    text(p, QRectF(64 * s, 236 * s, w * 0.5, 50 * s), blurb, 14 * s, DIM,
         AL.AlignLeft | AL.AlignTop | Qt.TextFlag.TextWordWrap, False)
    text(p, QRectF(64 * s, 320 * s, w, 30 * s), f"YOU ARE  {ag.name}  ·  {ag.role.upper()}", 18 * s, rgba(ag.color),
         AL.AlignLeft | AL.AlignVCenter)
    lines = ("Attackers carry the charge to site A or B, plant it and keep it alive until it goes off.",
             "Defenders stop the plant, or defuse the charge in time.",
             "One life a round. Credits buy guns, armour and abilities before each round.",
             f"First to {ch['rounds']} rounds. Sides swap after round {ch['rounds'] - 1}.")
    for i, ln in enumerate(lines):
        text(p, QRectF(64 * s, (380 + i * 26) * s, w, 22 * s), "·  " + ln, 12.5 * s, PAPER,
             AL.AlignLeft | AL.AlignVCenter, False)
    dots = "." * (1 + int(g.time * 3) % 3)
    text(p, QRectF(64 * s, h - 110 * s, w, 30 * s), "READY" if ready else f"BUILDING THE MAP{dots}", 16 * s, ACCENT,
         AL.AlignLeft | AL.AlignVCenter)
    _ = (ALLY, ENEMY, math, minimap_pix, weapon_pix)


# --- online: host, join, the lobby -----------------------------------------------------------------------------------

def _field(p: QPainter, g, r: QRectF, label: str, key: str, s: float, hint: str = "") -> None:  # noqa: ANN001
    """A line of text the player types into (click it; Enter or a click elsewhere ends it; Ctrl+V pastes)."""
    on = g.typing == key
    hov = g.ui.button(r, ("net_field", key))
    text(p, QRectF(r.x(), r.y() - 20 * s, r.width(), 18 * s), label, 11 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
    p.fillRect(r, QColor(52, 47, 80, 240) if on else (QColor(44, 40, 66, 235) if hov else QColor(30, 27, 48, 225)))
    p.fillRect(QRectF(r.x(), r.bottom() - 2 * s, r.width(), 2 * s), ACCENT if on else QColor(90, 86, 110))
    val = g.net_pass if key == "password" else g.net_cfg[key]
    shown = "•" * len(val) if key == "password" else val
    if on and int(g.time * 2.4) % 2 == 0:
        shown += "|"
    if shown:
        text(p, QRectF(r.x() + 14 * s, r.y(), r.width() - 20 * s, r.height()), shown, 16 * s, PAPER,
             AL.AlignLeft | AL.AlignVCenter)
    elif hint:
        text(p, QRectF(r.x() + 14 * s, r.y(), r.width() - 20 * s, r.height()), hint, 12 * s, DIM,
             AL.AlignLeft | AL.AlignVCenter, False)


def _error(p: QPainter, g, x: float, y: float, w: float, s: float) -> None:  # noqa: ANN001
    if g.net_error:
        p.fillRect(QRectF(x, y, w, 36 * s), QColor(90, 24, 50, 235))
        p.fillRect(QRectF(x, y, 4 * s, 36 * s), ENEMY)
        text(p, QRectF(x + 16 * s, y, w - 24 * s, 36 * s), g.net_error, 12.5 * s, PAPER, AL.AlignLeft | AL.AlignVCenter)


def paint_private(p: QPainter, w: int, h: int, g) -> None:  # noqa: ANN001
    """PRIVATE MATCH: the host-or-join choice FIND MATCH does for you."""
    s = h / 780
    _title(p, w, s, "PRIVATE MATCH", "Host a game your friends join, or join a friend's.")
    y = 160 * s
    for label, action, sub in (("HOST A GAME", ("net_page", "host"), "Others join your match"),
                               ("JOIN A GAME", ("net_page", "join"), "By the list, an address or a join code"),
                               ("BACK", ("page", "main"), "")):
        _button(p, g.ui, QRectF(60 * s, y, 360 * s, 52 * s), label, action, s, True, sub=sub)
        y += 59 * s


def _scope() -> str:
    from app.arcade import net as arcade_net

    return ("Searching through the arcade's relay" if arcade_net.relay() else
            "No relay set: searching this network only")


def paint_find(p: QPainter, w: int, h: int, g) -> None:  # noqa: ANN001
    """FIND MATCH: a name, a map (or any) and one button."""
    s = h / 780
    ui = g.ui
    _title(p, w, s, "FIND MATCH", "One button: the game finds players, picks the best placed one as the host and "
                                  "fills empty seats with bots.")
    x, y = 60 * s, 160 * s
    _field(p, g, QRectF(x, y, 420 * s, 46 * s), "YOUR NAME", "name", s)
    y += 84 * s
    text(p, QRectF(x, y - 20 * s, 400 * s, 18 * s), "MAP", 11 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
    opts = [("any", "ANY")] + [(k, MAP_INFO[k][0]) for k in MAP_ORDER]
    bw = 128 * s
    for i, (key, label) in enumerate(opts):
        _button(p, ui, QRectF(x + i * (bw + 6 * s), y, bw, 42 * s), label, ("find_map", key), s, on=g.find_map == key)
    y += 66 * s
    text(p, QRectF(x, y, 760 * s, 18 * s), _scope(), 11.5 * s, DIM, AL.AlignLeft | AL.AlignVCenter, False)
    y += 34 * s
    _button(p, ui, QRectF(x, y, 300 * s, 60 * s), "SEARCH", ("mm_search",), s, True)
    _button(p, ui, QRectF(x + 316 * s, y, 160 * s, 60 * s), "BACK", ("page", "main"), s, True)
    _error(p, g, x, y + 76 * s, 760 * s, s)


def paint_search(p: QPainter, w: int, h: int, g) -> None:  # noqa: ANN001
    """Looking for a lobby (or opening one): what the matchmaker is doing, and CANCEL."""
    s = h / 780
    mm = g.mm
    _title(p, w, s, "FINDING A MATCH" + "." * (1 + int(g.time * 2) % 3))
    note = mm.note if mm is not None else ""
    text(p, QRectF(60 * s, 150 * s, w - 120 * s, 40 * s), note or "Looking for players", 20 * s, PAPER,
         AL.AlignLeft | AL.AlignVCenter)
    scope = mm.scope if mm is not None else ""
    if scope and scope != note:
        text(p, QRectF(60 * s, 192 * s, w - 120 * s, 22 * s), scope, 12 * s, DIM, AL.AlignLeft | AL.AlignVCenter,
             False)
    _button(p, g.ui, QRectF(60 * s, 250 * s, 220 * s, 58 * s), "CANCEL", ("net_leave",), s, True)


def _mm_card(p: QPainter, g, x: float, y: float, lw: float, s: float) -> float:  # noqa: ANN001
    """The matchmade lobby's card: who hosts, and when the match starts. Gives the height used."""
    mm, net = g.mm, g.net
    name = net.name if net.role == "host" else (mm.host_name or "?")
    p.fillRect(QRectF(x, y, lw, 98 * s), QColor(24, 22, 40, 235))
    text(p, QRectF(x + 14 * s, y + 6 * s, lw, 18 * s), "FIND MATCH  ·  THE BEST PLACED PLAYER HOSTS", 10 * s, DIM,
         AL.AlignLeft | AL.AlignVCenter)
    text(p, QRectF(x + 14 * s, y + 24 * s, lw - 20 * s, 40 * s), f"HOST: {name.upper()}", 28 * s, ACCENT,
         AL.AlignLeft | AL.AlignVCenter)
    cd = mm.countdown
    line = f"Match starts in {max(int(cd + 0.99), 0)}" if cd is not None else "Waiting for players"
    text(p, QRectF(x + 14 * s, y + 66 * s, lw - 20 * s, 24 * s), line, 13 * s, PAPER, AL.AlignLeft | AL.AlignVCenter)
    return 106 * s


def paint_host(p: QPainter, w: int, h: int, g) -> None:  # noqa: ANN001
    s = h / 780
    ui = g.ui
    _title(p, w, s, "HOST A GAME", "Your game runs the match and is its judge. The others join you; bots fill the rest.")
    x, y = 60 * s, 160 * s
    _field(p, g, QRectF(x, y, 420 * s, 46 * s), "YOUR NAME", "name", s)
    _field(p, g, QRectF(x, y + 84 * s, 420 * s, 46 * s), "PASSWORD  (leave empty for none)", "password", s,
           "no password")
    y += 168 * s
    text(p, QRectF(x, y - 20 * s, 400 * s, 18 * s), "WHO CAN JOIN", 11 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
    net = g.net_cfg["internet"]
    _button(p, ui, QRectF(x, y, 204 * s, 46 * s), "LOCAL NETWORK", ("net_toggle", "internet", False), s, on=not net)
    _button(p, ui, QRectF(x + 216 * s, y, 204 * s, 46 * s), "OPEN TO THE INTERNET", ("net_toggle", "internet", True), s,
            on=net)
    port = g.net_port()
    lines = (("Players on the same network (the same house or office) see the game in their list, or type this "
              "computer's address.", "Nothing outside that network can reach it.") if not net else
             (f"Also reachable from other houses: uses the arcade's relay when one is set up, otherwise asks your "
              f"router to open port {port}.", "The lobby then shows what friends on the internet type to join."))
    for i, ln in enumerate(lines):
        text(p, QRectF(x, y + (56 + i * 20) * s, 760 * s, 18 * s), ln, 11.5 * s, DIM, AL.AlignLeft | AL.AlignVCenter,
             False)
    y += 124 * s
    _button(p, ui, QRectF(x, y, 300 * s, 60 * s), "OPEN THE LOBBY", ("net_open",), s, True)
    _button(p, ui, QRectF(x + 316 * s, y, 160 * s, 60 * s), "BACK", ("net_leave",), s, True)
    _error(p, g, x, y + 76 * s, 760 * s, s)


def paint_join(p: QPainter, w: int, h: int, g) -> None:  # noqa: ANN001
    s = h / 780
    ui = g.ui
    _title(p, w, s, "JOIN A GAME", "Pick a game on your network, or type what the host gave you.")
    x, y = 60 * s, 160 * s
    _field(p, g, QRectF(x, y, 420 * s, 46 * s), "YOUR NAME", "name", s)
    _field(p, g, QRectF(x, y + 84 * s, 420 * s, 46 * s), "ADDRESS OR JOIN CODE", "address", s,
           "address or join code  ·  Ctrl+V pastes")
    _field(p, g, QRectF(x, y + 168 * s, 420 * s, 46 * s), "PASSWORD  (only when the game has one)", "password", s,
           "no password")
    y += 238 * s
    net = g.net
    if net is not None and net.state == "connecting":
        dots = "." * (1 + int(g.time * 3) % 3)
        text(p, QRectF(x, y, 420 * s, 60 * s), f"CONNECTING{dots}", 18 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
    else:
        _button(p, ui, QRectF(x, y, 244 * s, 60 * s), "JOIN", ("net_join",), s, True)
    _button(p, ui, QRectF(x + 260 * s, y, 160 * s, 60 * s), "BACK", ("net_leave",), s, True)
    _error(p, g, x, y + 76 * s, 600 * s, s)
    # the games found on this network (asked for again every second)
    lx = x + 480 * s
    lw = w - lx - 60 * s
    text(p, QRectF(lx, 140 * s, lw, 18 * s), "GAMES ON THIS NETWORK", 11 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
    yy = 160 * s
    if not g.found:
        p.fillRect(QRectF(lx, yy, lw, 64 * s), QColor(30, 27, 48, 160))
        dots = "." * (1 + int(g.time * 2) % 3)
        text(p, QRectF(lx + 16 * s, yy, lw, 64 * s), f"LOOKING{dots}   none found yet", 12 * s, DIM,
             AL.AlignLeft | AL.AlignVCenter, False)
    for card in g.found[:7]:
        r = QRectF(lx, yy, lw, 64 * s)
        info = card.get("info") if isinstance(card.get("info"), dict) else {}
        name = "".join(c for c in str(card.get("name", "")) if c.isprintable())[:24]
        key = info.get("map")
        where = MAP_INFO[key][0] if key in MAP_INFO else "?"
        state = "MATCH RUNNING · JOIN AT THE NEXT ROUND" if info.get("state") == "match" else "IN THE LOBBY"
        lock = "  ·  PASSWORD" if card.get("locked") else ""
        hov = ui.button(r, ("net_join", str(card.get("address", ""))))
        p.fillRect(r, ACCENT if hov else QColor(30, 27, 48, 225))
        text(p, QRectF(r.x() + 16 * s, r.y() + 6 * s, lw - 150 * s, 28 * s), name, 17 * s, INK if hov else PAPER,
             AL.AlignLeft | AL.AlignVCenter)
        text(p, QRectF(r.x() + 16 * s, r.y() + 34 * s, lw - 30 * s, 22 * s),
             f"{where}  ·  {state}{lock}  ·  {card.get('address', '')}", 10.5 * s, INK if hov else DIM,
             AL.AlignLeft | AL.AlignVCenter, False)
        text(p, QRectF(r.x(), r.y(), lw - 16 * s, 64 * s), f"{card.get('players', '?')} / {card.get('max', '?')}",
             18 * s, INK if hov else ACCENT, AL.AlignRight | AL.AlignVCenter)
        yy += 72 * s


def paint_lobby(p: QPainter, w: int, h: int, g) -> None:  # noqa: ANN001
    """The lobby, the host's and a joined player's: who is here, the match as the host set it, your side and agent."""
    s = h / 780
    ui = g.ui
    net = g.net
    host = net.role == "host"
    mm = g.mm
    edit = host and mm is None  # (a matchmade lobby is set by the matchmaker, not by its host)
    ch = g.choice
    lob = net.lobby_state(ch) if host else net.lobby
    if mm is not None:
        n = len(lob["p"]) if lob else 1
        _title(p, w, s, "LOBBY", f"Host: {net.name if host else (mm.host_name or '?')}  ·  {n} of 10 players  ·  "
                                 "bots fill the empty seats")
    else:
        _title(p, w, s, "LOBBY", "You are the host: set the match and start it." if host else
               f"Joined to {net.client.host_name or 'the host'}. The host sets the match and starts it.")
    x, y = 60 * s, 134 * s
    lw = 470 * s
    if mm is not None:
        y += _mm_card(p, g, x, y, lw, s)
    elif host:
        from app.arcade import net as arcade_net

        addr = arcade_net.local_ip() + ("" if net.host.port == arcade_net.default_port("breach_point")
                                        else f":{net.host.port}")
        p.fillRect(QRectF(x, y, lw, 78 * s), QColor(24, 22, 40, 235))
        text(p, QRectF(x + 14 * s, y + 6 * s, lw, 18 * s), "FRIENDS ON THIS NETWORK TYPE THIS TO JOIN", 10 * s, DIM,
             AL.AlignLeft | AL.AlignVCenter)
        text(p, QRectF(x + 14 * s, y + 24 * s, lw - 20 * s, 48 * s), addr, 34 * s, ACCENT,
             AL.AlignLeft | AL.AlignVCenter)
        y += 86 * s
        if net.internet:
            p.fillRect(QRectF(x, y, lw, 98 * s), QColor(24, 22, 40, 235))
            text(p, QRectF(x + 14 * s, y + 6 * s, lw, 18 * s), "FRIENDS ON THE INTERNET TYPE THIS TO JOIN", 10 * s, DIM,
                 AL.AlignLeft | AL.AlignVCenter)
            text(p, QRectF(x + 14 * s, y + 24 * s, lw - 20 * s, 46 * s), net.host.public or "· · ·",
                 (34 if len(net.host.public) < 18 else 24) * s, ACCENT if net.host.public else DIM,
                 AL.AlignLeft | AL.AlignVCenter)
            text(p, QRectF(x + 14 * s, y + 72 * s, lw - 20 * s, 20 * s), net.host.upnp, 10.5 * s, PAPER,
                 AL.AlignLeft | AL.AlignVCenter, False)
            y += 106 * s
    if lob is None:
        text(p, QRectF(x, y, lw, 40 * s), "WAITING FOR THE HOST...", 14 * s, DIM, AL.AlignLeft | AL.AlignVCenter)
        _button(p, ui, QRectF(x, h - 96 * s, 200 * s, 56 * s), "LEAVE", ("net_leave",), s, True)
        return
    people = lob["p"]
    text(p, QRectF(x, y, lw, 20 * s), f"PLAYERS  ·  {len(people)} OF 10", 12 * s, ACCENT,
         AL.AlignLeft | AL.AlignVCenter)
    yy = y + 24 * s
    me = 0 if host else net.client.pid
    side_name = {"atk": "ATTACK", "def": "DEFENCE", "auto": "ANY SIDE"}
    for pid, name, side, agent, ping in people:
        r = QRectF(x, yy, lw, 34 * s)
        ag = C.AGENTS[agent]
        p.fillRect(r, QColor(52, 47, 80, 235) if pid == me else QColor(30, 27, 48, 225))
        p.fillRect(QRectF(r.x(), r.y(), 4 * s, r.height()), rgba(ag.color))
        tag = "  · HOST" if pid == 0 else ""
        text(p, QRectF(r.x() + 14 * s, yy, 200 * s, 34 * s), name + tag, 13 * s, PAPER, AL.AlignLeft | AL.AlignVCenter)
        text(p, QRectF(r.x() + 214 * s, yy, 90 * s, 34 * s), ag.name, 12 * s, rgba(ag.color),
             AL.AlignLeft | AL.AlignVCenter)
        text(p, QRectF(r.x() + 300 * s, yy, 96 * s, 34 * s), side_name[side], 10.5 * s, DIM,
             AL.AlignLeft | AL.AlignVCenter)
        text(p, QRectF(r.x(), yy, lw - 12 * s, 34 * s), "" if pid == 0 else f"{ping} ms", 10.5 * s, ACCENT,
             AL.AlignRight | AL.AlignVCenter, False)
        yy += 38 * s
    # chat: under the players, down to the foot of the column (shortcut: with nine or ten players and the internet
    # card above them it covers the last rows; give the list a second column if lobbies get that full)
    foot = h - 122 * s
    rows = max(int((foot - 30 * s - yy - 8 * s) / (19 * s)), 3)
    box = draw_chat(p, g, s, x, foot, lw, min(rows, 9), True)
    if g.chat_on is None:
        ui.button(box, ("chat",))
    # the match, on the right
    rx = x + lw + 40 * s
    rw = w - rx - 60 * s
    ry = 134 * s
    text(p, QRectF(rx, ry, 300 * s, 20 * s), "MAP", 12 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
    key = lob["map"]
    n = len(MAP_ORDER)
    bw = (rw - (n - 1) * 6 * s) / n
    for i, k in enumerate(MAP_ORDER):
        r = QRectF(rx + i * (bw + 6 * s), ry + 24 * s, bw, 38 * s)
        if edit:
            _button(p, ui, r, MAP_INFO[k][0], ("set", "map", k), s, on=k == key)
        else:
            p.fillRect(r, QColor(60, 54, 92, 235) if k == key else QColor(30, 27, 48, 140))
            text(p, r, MAP_INFO[k][0], 11.5 * s, PAPER if k == key else DIM)
    ph = 124 * s
    pm = g.map_preview(key, ph)
    pw = pm.width() / pm.devicePixelRatio()
    p.drawPixmap(QPointF(snap(rx), snap(ry + 72 * s)), pm)
    text(p, QRectF(rx + pw + 16 * s, ry + 72 * s, rw - pw - 16 * s, 26 * s), MAP_INFO[key][0], 20 * s, PAPER,
         AL.AlignLeft | AL.AlignVCenter)
    text(p, QRectF(rx + pw + 16 * s, ry + 102 * s, rw - pw - 20 * s, 92 * s), MAP_INFO[key][1], 10.5 * s, DIM,
         AL.AlignLeft | AL.AlignTop | Qt.TextFlag.TextWordWrap, False)
    ry += 212 * s
    groups = [("FIRST TO", "rounds", [(k, f"{k} ROUNDS") for k in C.MATCH_LENGTHS], lob["rounds"]),
              ("BOTS", "difficulty", [(k, v["label"]) for k, v in C.DIFFICULTY.items()], lob["diff"])]
    gx = rx
    for label, gkey, opts, cur in groups:
        text(p, QRectF(gx, ry, 300 * s, 20 * s), label, 12 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
        b2 = 96 * s
        for i, (val, name) in enumerate(opts):
            r = QRectF(gx + i * (b2 + 6 * s), ry + 24 * s, b2, 38 * s)
            if edit:
                _button(p, ui, r, name, ("set", gkey, val), s, on=cur == val)
            else:
                p.fillRect(r, QColor(60, 54, 92, 235) if cur == val else QColor(30, 27, 48, 140))
                text(p, r, name, 11 * s, PAPER if cur == val else DIM)
        gx += len(opts) * (b2 + 6 * s) + 22 * s
    r = QRectF(gx, ry + 24 * s, 150 * s, 38 * s)
    text(p, QRectF(gx, ry, 300 * s, 20 * s), "EMPTY SEATS", 12 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
    label = "FILLED BY BOTS" if lob["bots"] else "LEFT EMPTY"
    if edit:
        _button(p, ui, r, label, ("net_toggle", "bots", not lob["bots"]), s, on=lob["bots"])
    else:
        p.fillRect(r, QColor(60, 54, 92, 235))
        text(p, r, label, 11 * s, PAPER)
    ry += 82 * s
    if mm is None:  # (matchmade: the sides are dealt out)
        text(p, QRectF(rx, ry, 300 * s, 20 * s), "YOUR SIDE", 12 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
        mine = ch["side"] if host else g.net_side
        opts = [("atk", "ATTACK FIRST"), ("def", "DEFEND FIRST")] + ([] if host else [("auto", "ANY SIDE")])
        for i, (val, name) in enumerate(opts):
            _button(p, ui, QRectF(rx + i * 150 * s, ry + 24 * s, 144 * s, 38 * s), name,
                    ("set", "side", val) if host else ("net_side", val), s, on=mine == val)
    ry += 82 * s
    text(p, QRectF(rx, ry, 300 * s, 20 * s), "YOUR AGENT", 12 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
    aw = (rw - 4 * 6 * s) / 5
    for i, k in enumerate(C.AGENT_ORDER):
        ag = C.AGENTS[k]
        r = QRectF(rx + i * (aw + 6 * s), ry + 24 * s, aw, 64 * s)
        on = ch["agent"] == k
        hov = ui.button(r, ("set", "agent", k))
        p.fillRect(r, QColor(60, 54, 92, 235) if on else (QColor(44, 40, 66, 235) if hov else QColor(30, 27, 48, 225)))
        p.fillRect(QRectF(r.x(), r.y(), r.width(), 4 * s), rgba(ag.color, 255 if on else 150))
        text(p, QRectF(r.x() + 10 * s, r.y() + 8 * s, aw, 24 * s), ag.name, 16 * s, rgba(ag.color),
             AL.AlignLeft | AL.AlignVCenter)
        text(p, QRectF(r.x() + 10 * s, r.y() + 34 * s, aw, 18 * s), ag.role.upper(), 9.5 * s, PAPER if on else DIM,
             AL.AlignLeft | AL.AlignVCenter)
    by = h - 96 * s
    if mm is not None:
        if host:
            _button(p, ui, QRectF(rx, by, 300 * s, 56 * s), "START NOW", ("mm_start",), s, True,
                    sub="Or wait: it starts by itself")
        else:
            cd = mm.countdown
            text(p, QRectF(rx, by, 300 * s, 56 * s), f"MATCH STARTS IN {max(int(cd + 0.99), 0)}" if cd is not None
                 else "WAITING FOR PLAYERS" + "." * (1 + int(g.time * 2) % 3), 13 * s, ACCENT,
                 AL.AlignLeft | AL.AlignVCenter)
        _button(p, ui, QRectF(rx + 316 * s, by, 160 * s, 56 * s), "LEAVE", ("net_leave",), s, True)
    elif host:
        _button(p, ui, QRectF(rx, by, 300 * s, 56 * s), "START THE MATCH", ("start",), s, True)
        _button(p, ui, QRectF(rx + 316 * s, by, 220 * s, 56 * s), "CLOSE THE GAME", ("net_leave",), s, True)
    else:
        if lob["run"]:
            _button(p, ui, QRectF(rx, by, 300 * s, 56 * s), "JOIN THE MATCH", ("net_go",), s, True,
                    sub="A match is running: you play from its next round")
        else:
            text(p, QRectF(rx, by, 300 * s, 56 * s), "WAITING FOR THE HOST TO START" + "." * (1 + int(g.time * 2) % 3),
                 13 * s, ACCENT, AL.AlignLeft | AL.AlignVCenter)
        _button(p, ui, QRectF(rx + 316 * s, by, 160 * s, 56 * s), "LEAVE", ("net_leave",), s, True)
    if not host:
        text(p, QRectF(x, by + 18 * s, lw, 20 * s), f"PING  {int(net.client.ping * 1000)} MS", 11 * s, DIM,
             AL.AlignLeft | AL.AlignVCenter)


def paint_net_error(p: QPainter, w: int, h: int, g) -> None:  # noqa: ANN001
    s = h / 780
    _title(p, w, s, "DISCONNECTED")
    text(p, QRectF(60 * s, 150 * s, w - 120 * s, 60 * s), g.net_error or "The connection was lost", 20 * s, PAPER,
         AL.AlignLeft | AL.AlignVCenter | Qt.TextFlag.TextWordWrap)
    text(p, QRectF(60 * s, 214 * s, w - 120 * s, 24 * s), "The match went on without you, or ended with its host.",
         12 * s, DIM, AL.AlignLeft | AL.AlignVCenter, False)
    _button(p, g.ui, QRectF(60 * s, 270 * s, 300 * s, 58 * s), "BACK TO THE MENU", ("net_leave",), s, True)
