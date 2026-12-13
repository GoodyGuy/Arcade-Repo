"""EUCHRE's FIND MATCH: one button, no host to pick and no address to type. ``net.Matchmaker`` finds (or opens) a
lobby, elects the best-placed player as the host and hands this game a ready ``net.Host`` or ``net.Client``, which is
wrapped in the usual ``online.HostLink`` / ``online.ClientLink``. The elected host's own opponents (characters, levels,
styles) and table options fill the seats nobody takes.

When the host leaves mid-game, the next player in the host ranking takes over from the last snapshot the host sent
(``HostLink.snapshot``: seats by matchmaking id, the computer's players with their characters, levels and styles, the
options, both scores, the dealer and the hand count; never a card). The hand in progress is dealt again by the same
dealer, the others come back to the new host (each sends their own character again) and everybody is told who hosts
now. A joined game makes a fresh link and scene, since the new host's events count from 1 again.
"""

from __future__ import annotations

import time

from app.arcade import net

from . import online

COUNTDOWN = 20.0  # s from two players in a lobby to the start (sooner when it fills, or when the host says go)
PORTS: list | None = None  # tests: the ports to host on (None: the game's own, net.Matchmaker's default)


def begin(g) -> None:  # noqa: ANN001 - game.EuchreGame
    """Start looking (the FIND MATCH button)."""
    g.net_name = online.clean_name(g.net_name)
    g._leave_link()  # (any other online game, and any matchmaker, goes first)
    g._close_finder()
    g.net_error = ""
    g.table, g.view, g.me = None, None, 0
    g.mm = net.Matchmaker(online.GAME_ID, g.net_name, version=online.VERSION, max_players=4, fit={}, hello={},
                          countdown=COUNTDOWN, ports=PORTS)
    g.mm_note = ("", 0.0)
    g.screen = "lobby"
    g.new_scene()
    g.progress_changed.emit()


def stop(g) -> None:  # noqa: ANN001
    """Matchmaking over (left, or failed): its lines closed with it."""
    mm, g.mm = g.mm, None
    if mm is not None:
        mm.close()


def _say(g, text: str) -> None:  # noqa: ANN001
    g.mm_note = (text, time.monotonic() + 5.0)


def tick(g) -> None:  # noqa: ANN001
    """Once a frame, before the online link's own tick."""
    mm = g.mm
    for kind, data in mm.tick():
        if kind == "wait":  # the line moves: the table stays on screen, still, until the next host has it
            g.link = None  # (never closed here: the matchmaker closes its own lines)
            g.resit = True
        elif kind == "host":
            _host(g, mm, data if isinstance(data, dict) else {})
        elif kind == "client":
            g.link = online.ClientLink("", g.net_name, client=mm.client, look=g.my_look(g.net_name))
            g.resit = True  # (a fresh scene once the host's game comes: its events count from 1 again)
            if isinstance(data, dict) and data.get("migrated"):
                _say(g, f"Host migration: {mm.host_name} is the host now")
        elif kind == "start":  # (the host) the countdown ran out: deal
            if g.link is not None and g.link.is_host:
                mm.busy(5.0)
                g.link.start()
        elif kind == "failed":
            stop(g)
            g.leave_online(str(data or "Find Match stopped"))
            g.toast(g.net_error)
            return


def _host(g, mm, data: dict) -> None:  # noqa: ANN001
    link = online.HostLink(g.net_name, host=mm.host, look=g.my_look(g.net_name), rid=mm.rid)
    link.set_roster([(cid, g.cast.look(cid)) for cid in g.cast.ids()])
    link.use_chairs(g.cast.chairs, g.settings)
    g.link = link
    g.resit = True
    mm.snapshot_fn = link.snapshot
    if not data.get("migrated"):
        return
    if data.get("playing"):
        snap = data.get("snap")
        if not (isinstance(snap, dict) and link.restore(snap)):  # no snapshot yet, or a wrong one: a fresh deal
            link.start()
            link.table.say(f"{link.name} is the host now: a new game is dealt")
    _say(g, f"Host migration: {link.name} is the host now")


def lobby_lines(g) -> list:  # noqa: ANN001
    """What the lobby says about the search: (text, strong) lines."""
    mm = g.mm
    out = [(mm.note or ("Looking for players..." if mm.state in ("searching", "joining", "opening") else ""), True)]
    if mm.scope and mm.scope != mm.note:
        out.append((mm.scope, False))
    if mm.host_name and mm.state in ("host", "client"):
        n = mm.players()
        out.append((f"Host: {mm.host_name}  ·  {n} of 4 at the table" if n else f"Host: {mm.host_name}", False))
    if mm.countdown is not None and not mm.playing:
        out.append((f"The game starts in {int(mm.countdown + 0.999)} s", True))
    elif mm.state == "host" and not mm.playing:
        out.append(("Waiting for another player (Start the game deals with the computer in the empty seats)", False))
    return [x for x in out if x[0]]


def notice(g) -> str:  # noqa: ANN001
    """The line over the table: "Host migration..." while the line moves, then who hosts now (a few seconds)."""
    mm = g.mm
    if mm is None:
        return ""
    if mm.migrating or (g.link is None and mm.playing):
        return "Host migration" + "." * (1 + int(time.monotonic() * 2) % 3)
    if time.monotonic() < g.mm_note[1]:
        return g.mm_note[0]
    return ""
