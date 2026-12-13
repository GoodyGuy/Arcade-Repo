"""VANGUARD's FIND MATCH: one button, no host to pick. ``net.Matchmaker`` finds (or opens) a lobby, picks the best
placed player as the host and hands the game a ready ``net.Host`` or ``net.Client``; this wraps it in the usual
``online.HostGame`` / ``online.JoinGame``. When the host leaves mid-match, the next player in the host ranking takes
over: their copy of the map stays, the match is built again from the last snapshot the host sent (scores, the
objective and its clocks, heroes and stats; everybody back at their spawn) and the others come back to it.
"""

from __future__ import annotations

import random
import time

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPainter

from app.arcade import net

from . import maps, online
from .data import MODES
from .hud import A, NOPEN, slant, text

FIT_MODES = ("any",) + tuple(MODES)  # what a player may ask for
COUNTDOWN = 20.0  # s from two players in a lobby to the start (sooner when it fills up, or the host says go)
PORTS: list | None = None  # tests: the ports to host on (None: the game's own, net.Matchmaker's default)


def begin(g, mode: str) -> None:  # noqa: ANN001 - game.VanguardGame
    """Start looking (from the Find Match page)."""
    g.leave_online(quiet=True)
    g.net_error = ""
    g.mm_keep = (g.cfg["mode"], g.cfg["map"])  # the player's own picks, back when matchmaking is over
    g.mm = net.Matchmaker(online.GAME, g.net_name, online.NET_VERSION, online.MAX_PLAYERS,
                          {"mode": mode if mode in FIT_MODES else "any"}, hello={"hero": g.cfg["hero"]},
                          countdown=COUNTDOWN, ports=PORTS)
    g.mm_note, g.mm_chat = ("", 0.0), None
    g.menu.open("search")


def stop(g) -> None:  # noqa: ANN001
    """Matchmaking over (left, or failed): its lines closed, the player's own mode and map back."""
    mm, g.mm = g.mm, None
    if mm is not None:
        mm.close()
        g.cfg["mode"], g.cfg["map"] = g.mm_keep


def _say(g, text: str) -> None:  # noqa: ANN001
    g.mm_note = (text, time.monotonic() + 5.0)
    on = g.online
    if on is not None:
        on.chat.add("", -1, text, "sys")  # (only here: the others see their own line)


def tick(g) -> None:  # noqa: ANN001
    """Once a frame, before the online game's own service."""
    mm = g.mm
    mm.load = min(g.paint_ms / 16.7, 1.0)  # the share of a frame painting takes: a busy computer hosts worse
    for kind, data in mm.tick():
        if kind == "wait":  # the line moves: the match (if any) stays on screen, still, until it is back
            if g.online is not None:
                g.mm_chat = g.online.chat
                g.online = None
        elif kind == "host":
            _host(g, mm, data)
        elif kind == "client":
            on = online.JoinGame(g, mm.host_name or "Find Match", g.net_name, net_client=mm.client)
            if g.mm_chat is not None:
                on.chat = g.mm_chat
            g.online = on
            if data["migrated"]:
                _say(g, f"Host migration: {mm.host_name} is the host now")  # the match comes again (a start)
            elif g.screen == "menu":
                g.menu.open("lobby")
        elif kind == "start":
            want = mm.lobby_fit.get("mode", "any")
            mode = want if want in MODES else random.choice(MODES)
            g.cfg["mode"], g.cfg["map"] = mode, random.choice(maps.MAPS_BY_MODE[mode])
            g.online.changed()
            mm.busy(10.0)  # (building the map: nobody counts this host gone meanwhile)
            g.start_match()
        elif kind == "failed":
            stop(g)
            g.online = None
            g.net_error = data or "Find Match stopped"
            g._drop_match()
            g.menu.open("find")


def _host(g, mm, data: dict) -> None:  # noqa: ANN001
    on = online.HostGame(g, g.net_name, internet=mm.relay_mode, net_host=mm.host, rid=mm.rid)
    if g.mm_chat is not None:
        on.chat = g.mm_chat
    g.online = on
    mm.snapshot_fn = on.snapshot
    m = g.match
    if not data["migrated"]:
        if g.screen == "menu":
            g.menu.open("lobby")
        return
    if not data["playing"] or m is None:  # the host left before the start: this lobby carries on
        _say(g, f"Host migration: {g.net_name} is the host now")
        g._drop_match()
        g.menu.open("lobby")
        return
    try:
        new, reserve = online.restore(m.md, m.world, data["snap"], mm.rid, on.name, g.autopilot)
    except (ValueError, TypeError, KeyError, IndexError):  # no snapshot yet, or a wrong one: the same map, afresh
        g.cfg["mode"], g.cfg["map"] = m.mode, m.md.key
        _say(g, "Host migration: the match starts again (the last host sent no state)")
        g.start_match()
        return
    on.reserve = reserve
    g.adopt_match(new)  # (the bots' routes are worked out first)
    on.begin(new)
    _say(g, f"Host migration: {on.name} is the host now")


def paint_notice(g, p: QPainter, w: int, h: int) -> None:  # noqa: ANN001
    """Over the match: "Host migration..." while the line moves, then who hosts now (a few seconds)."""
    mm = g.mm
    if mm is None:
        return
    s = h / 780.0
    line = ""
    if mm.migrating or (g.online is None and mm.state in ("joining", "opening")):
        line = "Host migration" + "." * (1 + int(time.monotonic() * 2) % 3)
    elif time.monotonic() < g.mm_note[1]:
        line = g.mm_note[0]
    if not line:
        return
    r = QRectF(w / 2 - 330 * s, 118 * s, 660 * s, 46 * s)
    p.setPen(NOPEN)
    p.setBrush(QColor(10, 14, 28, 225))
    p.drawPolygon(slant(r, 0.08))
    text(p, r, line, 20 * s, QColor(255, 214, 90), A.AlignCenter, italic=True)
