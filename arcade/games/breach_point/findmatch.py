"""BREACH POINT's FIND MATCH: one button, no host to pick. ``net.Matchmaker`` finds (or opens) a lobby, picks the best
placed player as the host and hands the game a ready ``net.Host`` or ``net.Client``; this wraps it in the usual
``netplay.HostSession`` / ``netplay.ClientSession``. When the host leaves mid-match, the next player in the host
ranking takes over and builds the match again from the last snapshot the host sent (``HostSession.snapshot``): the
score, the round, the sides, everybody's money, guns and record. A round being fought is played again from its buy
phase (it did not count); the others come back to their own actors.
"""

from __future__ import annotations

import random
import time

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPainter

from app.arcade import net

from . import config as C
from . import netplay
from .hud import text
from .maps import MAP_ORDER

FIT_MAPS = ("any",) + tuple(MAP_ORDER)  # what a player may ask for
COUNTDOWN = 20.0  # s from two players in a lobby to the start (sooner when it fills up, or the host says go)
PORTS: list | None = None  # tests: the ports to host on (None: the game's own, net.Matchmaker's default)
BUSY = 15.0  # s the others wait for a host that builds a match (the renderer's warm-up takes 3-7 s)


def begin(g, want: str) -> None:  # noqa: ANN001 - game.BreachPointGame
    """Start looking (from the Find Match page)."""
    g._net_close()
    g.net_error = ""
    g.net_cfg["name"] = g.net_cfg["name"] or "Player"
    ch = g.choice
    g.mm_keep = (ch["map"], ch["rounds"], ch["difficulty"], ch["side"])  # the player's own picks, back afterwards
    g.mm = net.Matchmaker(netplay.GAME_ID, netplay.clean_name(g.net_cfg["name"]), netplay.NET_VERSION, 10,
                          {"map": want if want in FIT_MAPS else "any"}, hello={"pick": ["auto", ch["agent"]]},
                          countdown=COUNTDOWN, ports=PORTS)
    g.mm_note, g.mm_chat = ("", 0.0), None
    g.page = "search"
    g.ui.focus = -1


def stop(g) -> None:  # noqa: ANN001
    """Matchmaking over (left, or failed): its lines closed (the session's too), the player's own picks back."""
    mm, g.mm = g.mm, None
    if mm is not None:
        mm.close()
        ch = g.choice
        ch["map"], ch["rounds"], ch["difficulty"], ch["side"] = g.mm_keep
    g.mm_fast = False


def _say(g, text_: str) -> None:  # noqa: ANN001
    g.mm_note = (text_, time.monotonic() + 5.0)
    if g.net is not None:  # (only here: the others see their own line)
        g.net.chat.append([time.monotonic(), "", -2, 0, 0, text_])


def _pick_map(g, mm, fresh: bool) -> None:  # noqa: ANN001
    """The lobby's map: the one it was made for, or (fresh, as this player starts hosting) one at random."""
    want = mm.lobby_fit.get("map", "any")
    ch = g.choice
    if want in MAP_ORDER:
        ch["map"] = want
    elif fresh:
        ch["map"] = random.choice(MAP_ORDER)
    if fresh:
        ch["rounds"], ch["difficulty"], ch["side"] = C.WIN_ROUNDS, "normal", random.choice(("atk", "def"))


def tick(g) -> None:  # noqa: ANN001
    """Once a frame, before the online session's own service."""
    mm = g.mm
    mm.load = min(g.paint_ms / 16.7, 1.0)  # the share of a frame painting takes: a busy computer hosts worse
    for kind, data in mm.tick():
        if kind == "wait":  # the line moves: the match (if any) stays on screen, still, until it is back
            if g.net is not None:
                g.mm_chat = g.net.chat
                g.net = None  # (never closed here: the matchmaker closes its own lines)
        elif kind == "host":
            _host(g, mm, data)
        elif kind == "client":
            s = netplay.ClientSession("", g.net_cfg["name"], side="auto", agent=g.choice["agent"],
                                      net_client=mm.client)
            if g.mm_chat is not None:
                s.chat = g.mm_chat
            g.net = s
            if data["migrated"]:
                _say(g, f"Host migration: {mm.host_name} is the host now")
                g.mm_fast = True  # (the new host sends the match again: no long loading card for it)
            elif g.screen == "menu":
                g.page, g.ui.focus = "lobby", -1
        elif kind == "start":
            _pick_map(g, mm, False)
            mm.busy(BUSY)  # (building the match: nobody counts this host gone meanwhile)
            g.do(("start",))
        elif kind == "failed":
            g._net_drop(data or "Find Match stopped")  # (stops the matchmaker too)
            g.page = "find"


def _host(g, mm, data: dict) -> None:  # noqa: ANN001
    s = netplay.HostSession(g.net_cfg["name"], internet=mm.relay_mode, net_host=mm.host, rid=mm.rid)
    s.bots = True
    if g.mm_chat is not None:
        s.chat = g.mm_chat
    g.net = s
    mm.snapshot_fn = s.snapshot
    m = g.match
    if not data["migrated"]:
        _pick_map(g, mm, True)
        if g.screen == "menu":
            g.page, g.ui.focus = "lobby", -1
        return
    if not data["playing"] or m is None:  # the host left before the start: this lobby carries on
        _say(g, f"Host migration: {s.name} is the host now")
        g._to_lobby()
        return
    snap = data["snap"]
    new = None
    if isinstance(snap, dict) and snap.get("map") == m.map.key:  # on the map (and renderer) already here
        _clear_walls(m)
        try:
            new = s.restore(m.map, snap, s.name, bool(getattr(m, "autopilot", False)))
        except netplay.BAD:
            new = None
    if new is not None:
        _adopt(g, new)
        s.begin(new)
        again = snap.get("phase") in ("live", "planted")
        _say(g, f"Host migration: {s.name} is the host now" + (". The round is played again" if again else ""))
        return
    g.choice["map"] = m.map.key  # no snapshot yet (or a wrong one): the same map, afresh
    _say(g, "Host migration: the match starts again (the last host sent no state)")
    mm.busy(BUSY)
    g.mm_fast = True
    g.loading = None
    g.screen, g.screen_t, g.loading_ready = "loading", 0.0, False


def _clear_walls(m) -> None:  # noqa: ANN001
    """A joined copy's barricades out of its map (they are cells of the map itself)."""
    for old in list(getattr(m, "walls", {}).values()):
        m.map.restore_cells(old[0])
    if hasattr(m, "walls"):
        m.walls = {}


def _adopt(g, m) -> None:  # noqa: ANN001
    """The game plays ``m`` from now on, on the map and renderer it has (what ``start_match`` resets, reset)."""
    g.match = m
    g.loading, g.overlay, g.recorded, g.spec = None, None, False, 0
    g.noise_marks, g.kill_note, g.once = [], None, {}
    g.hit_t = g.hurt_t = g.in_smoke = 0.0
    g._eye_of, g.eye_z = m.player, m.player.eye
    g.mm_fast = False
    g.screen_t = 0.0


def rejoin(g) -> bool:  # noqa: ANN001
    """Back in after a host migration and the new host sent the match: built on the map and renderer already here,
    so there is no loading card. False: not possible (another map, or nothing here yet), load as usual."""
    s, old = g.net, g.match
    st = s.start
    if old is None or g.renderer is None or old.map.key != st["map"]:
        return False
    _clear_walls(old)
    if old.phase in ("live", "planted"):
        _say(g, "Host migration: the round is played again (it did not count)")
    m = netplay.NetMatch(old.map, st["sq"], st["name"], st["agent"], st["rounds"], st["buy"])
    s.start = None
    s.built(m)
    _adopt(g, m)
    g.screen = "play"
    return True


def paint_notice(g, p: QPainter, w: int, h: int) -> None:  # noqa: ANN001
    """Over the match: "Host migration..." while the line moves, then who hosts now (a few seconds)."""
    mm = g.mm
    if mm is None:
        return
    s = h / 780.0
    line = ""
    if mm.migrating or (g.net is None and mm.state in ("joining", "opening")):
        line = "Host migration" + "." * (1 + int(time.monotonic() * 2) % 3)
    elif time.monotonic() < g.mm_note[1]:
        line = g.mm_note[0]
    if not line:
        return
    r = QRectF(w / 2 - 360 * s, 150 * s, 720 * s, 44 * s)
    p.fillRect(r, QColor(14, 12, 26, 225))
    p.fillRect(QRectF(r.x(), r.y(), 4 * s, r.height()), QColor(255, 200, 80))
    text(p, r, line, 17 * s, QColor(255, 214, 120))
