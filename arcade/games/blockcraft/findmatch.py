"""BlockCraft's FIND MATCH, on the Multiplayer page: one button, no address to type. ``net.Matchmaker`` looks for a
world a friend has opened with Find Match (the same version, room for one more) and joins it; when none is open, it
opens this player's own world to others: the one selected in the world list, or a new one.

A world lives on its owner's computer, so its owner is always the host. Once the matchmaker has joined a world or
opened one, it hands its line (a ``net.Host`` or a ``net.Client``) to the game and is closed. From then on it is an
ordinary online game (online.py): no hand-over to a better placed host, and no host migration. When the owner
leaves, the others are told so and go back to the title, as with any world opened to friends. An open world stays
findable while it has room: its host answers the local network with the card the matchmaker gave it (the players
counted as they are), and a relay keeps it listed until it is full or closed.
"""

from __future__ import annotations

from app.arcade import net
from app.arcade.games.blockcraft.flatgen import GEN_NOW
from app.arcade.games.blockcraft.online import GAME_ID, MAX_PLAYERS, VERSION, clean_text

PORTS: list | None = None  # tests: the ports a world opened this way may take (None: the matchmaker's own)
YELLOW, DIM = (255, 255, 120), (170, 170, 170)


def begin(g) -> None:  # noqa: ANN001 - game.BlockCraftGame
    """FIND MATCH pressed: start looking (the Multiplayer page says how it stands)."""
    stop(g)
    g.net_error = g.net_notice = ""
    g.progress_changed.emit()  # (the name typed is kept)
    g.mm = net.Matchmaker(GAME_ID, g.my_name(), VERSION, MAX_PLAYERS, ports=PORTS)


def stop(g) -> None:  # noqa: ANN001
    """Stop looking (Cancel, Back, the game closing): the lines the matchmaker still has are closed."""
    mm, h = getattr(g, "mm", None), getattr(g, "mm_host", None)
    g.mm = g.mm_host = None
    if mm is not None:
        mm.close()
    if h is not None:
        h.close()


def searching(g) -> bool:  # noqa: ANN001
    return getattr(g, "mm", None) is not None


def own_world(g) -> dict | None:  # noqa: ANN001
    """The world this player opens when no friend's is open: the one selected in the world list (None: a new one)."""
    return g.worlds[g.sel_world] if 0 <= g.sel_world < len(g.worlds) else None


def status(g) -> tuple[str, tuple]:  # noqa: ANN001
    """What the Multiplayer page says beside the button: how the search stands, or what it would do."""
    if searching(g):
        return "Find Match: " + (g.mm.note or "looking for a friend's world..."), YELLOW
    rec = own_world(g)
    mine = f"'{clean_text(rec.get('name'), 32) or 'World'}'" if rec is not None else "a new world"
    return f"Find Match: join a friend's open world, or open {mine} to others", DIM


def tick(g) -> None:  # noqa: ANN001
    """Once a frame (from the lobby's tick)."""
    h = getattr(g, "mm_host", None)
    if h is not None:  # this player's world is loading: it opens to others once it stands
        if g.screen == "game" and g.player is not None:
            g.mm_host = None
            if g.host_open(net_host=h):
                g.chat_add(f"Find Match: '{clean_text(g.record.get('name'), 32)}' is open to others", YELLOW)
            else:
                h.close()
                g.say(g.net_error or "Could not open the world to others", 8.0)
        elif g.screen not in ("game", "generating"):
            g.mm_host = None
            h.close()
        else:  # (through a relay: its "still here" keeps the code and the listing while a big world is built)
            h._pump_relay()
    mm = getattr(g, "mm", None)
    if mm is None:
        return
    for kind, data in mm.tick():
        if kind == "client":  # a friend's world: in it from here (its owner hosts it for as long as it is open)
            c, mm.client = mm.client, None
            c.mm = None  # (no matchmaker on either side from now on)
            stop(g)
            info = c.info if isinstance(c.info, dict) else {}
            world = clean_text(info.get("world"), 32) or "World"
            g.join_start("", net_client=c)
            g.chat_add(f"Find Match: in {clean_text(c.host_name, 24) or 'a friend'}'s world '{world}'", YELLOW)
            return
        if kind == "host":  # no friend's world open: this player's own opens to others when it stands
            h, mm.host = mm.host, None
            h.mm = None
            stop(g)
            g.mm_host = h
            if own_world(g) is not None:
                g.play_world(g.sel_world)
            else:
                n = len(g.worlds) + 1
                g.new_name = "New World" if n == 1 else f"New World ({n})"
                g.new_seed, g.new_mode, g.new_grief, g.new_rules = "", "survival", False, {"gen": GEN_NOW}
                g.create_world()
            return
        if kind == "failed":
            stop(g)
            g.net_error = clean_text(str(data or "Find Match stopped"), 120)
            return
