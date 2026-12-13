"""EUCHRE online, on the arcade's shared layer (app/arcade/net.py): friends take seats at the table and the computer
plays every empty one.

The host is the judge: it keeps the lobby (who sits where, the computer's level in each empty seat, the options) and
then runs the one real game (table.Table, online). A joined player's game sends only requests (a bid, a card, the
discard, ready for the next hand, a chat line); the host checks each against the rules and the seat it came from and
refuses anything illegal or out of turn. Each player is sent only what its seat may see: its own hand, the others as
counts, the up-card while it lies face up, and the public events (who said what, which card was played). Nothing in
the kitty and no dealer's discard ever leaves the host.

Each player is seen as their own character: a joined game sends its look once (ids and colours, and a name that the
host replaces with the seat's), the host checks every field (``avatar.clean_look``: anything unknown or wrong takes the
default's) and sends everybody the four looks at the table. The computer's players are characters the host picks.

A player who leaves mid-game: the computer takes the seat at once and the game goes on; coming back (by the same
matchmaking id under FIND MATCH, else by the same name) gives the seat back with its cards. When the host of a private
table leaves, every joined player is told "The host closed the game"; under FIND MATCH (findmatch.py) another player
takes over from ``snapshot()``.
Online games are not saved. Everything received is JSON (net.py) and is checked field by field: wrong types and
values out of range are ignored, and nothing received can raise out of ``tick``."""

from __future__ import annotations

import logging
import random
import time
import unicodedata

from app.arcade import net

from . import ai, avatar, rooms, rules
from .rules import Euchre
from .table import PACES, TURN_TIMES, Seat, Table

log = logging.getLogger(__name__)
GAME_ID = "euchre"
PORT = net.default_port("euchre")  # 47604
VERSION = 1  # raise when the messages change
SNAP_VERSION = 1  # HostLink.snapshot(): raise when its fields change
NAME_MAX = 14
CHAT_MAX = 120
SEAT_NAMES = ("South", "West", "North", "East")


# --- words from other people ----------------------------------------------------------------------------------------------

def clean(text, limit: int = CHAT_MAX) -> str:  # noqa: ANN001
    """Printable text on one line, runs of spaces made one, cut to ``limit``."""
    if not isinstance(text, str):
        return ""
    out = []
    for ch in text[:limit * 4]:
        cat = unicodedata.category(ch)
        if cat[0] == "C" or cat in ("Zl", "Zp"):
            ch = " "
        out.append(ch)
    return " ".join("".join(out).split())[:limit]


def clean_name(text) -> str:  # noqa: ANN001
    return clean(text, NAME_MAX) or "Player"


def join_address(text: str) -> str:
    """What a player typed, ready for net.Client: a join code as it is, else this game's port added when none was
    typed (net.py does not know this game's port)."""
    text = (text or "").strip()
    if net.as_code(text):
        return net.as_code(text)
    host, sep, tail = text.rpartition(":")
    if sep and tail.isdigit() and "]" not in tail:
        return text
    return f"{text or '127.0.0.1'}:{PORT}"


class Limit:
    """At most BURST lines at once, then one every EVERY seconds (the arcade's chat rate)."""

    BURST, EVERY = 4, 1.5

    def __init__(self) -> None:
        self.tokens = float(self.BURST)
        self.t = time.monotonic()

    def take(self) -> bool:
        now = time.monotonic()
        self.tokens = min(self.BURST, self.tokens + (now - self.t) / self.EVERY)
        self.t = now
        if self.tokens >= 1.0:
            self.tokens -= 1.0
            return True
        return False


class ChatLog:
    KEEP = 40

    def __init__(self) -> None:
        self.lines: list = []  # (name, text, time)

    def add(self, name: str, text: str) -> None:
        self.lines.append((name, text, time.monotonic()))
        del self.lines[:-self.KEEP]


# --- checking what arrives --------------------------------------------------------------------------------------------------

def _i(v, lo: int, hi: int, default: int = -1) -> int:  # noqa: ANN001
    return v if isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi else default


def _card(v) -> int:  # noqa: ANN001
    return _i(v, 0, 23)


def _cards(v, n: int) -> list | None:  # noqa: ANN001
    if not isinstance(v, list) or len(v) > n:
        return None
    out = [_card(c) for c in v]
    return None if -1 in out else out


def clean_action(a) -> tuple | None:  # noqa: ANN001
    """A request's move in the one shape the rules know, or None."""
    if not isinstance(a, list) or not a or not isinstance(a[0], str):
        return None
    k = a[0]
    if k == "pass" and len(a) == 1:
        return ("pass",)
    if k == "order" and len(a) == 2 and isinstance(a[1], bool):
        return ("order", a[1])
    if k == "call" and len(a) == 3 and _i(a[1], 0, 3) >= 0 and isinstance(a[2], bool):
        return ("call", a[1], a[2])
    if k in ("discard", "play") and len(a) == 2 and _card(a[1]) >= 0:
        return (k, a[1])
    return None


def clean_view(v) -> dict | None:  # noqa: ANN001
    """A view from the host, every field checked (None when it is not one)."""
    if not isinstance(v, dict):
        return None
    try:
        phase = v.get("phase")
        if phase not in rules.PHASES:
            return None
        hand = _cards(v.get("hand"), 6)
        counts = v.get("counts")
        if hand is None or not isinstance(counts, list) or len(counts) != 4:
            return None
        counts = [_i(c, 0, 6, 0) for c in counts]
        trick = []
        for t in v.get("trick", []) if isinstance(v.get("trick"), list) else []:
            if isinstance(t, list) and len(t) == 2 and _i(t[0], 0, 3) >= 0 and _card(t[1]) >= 0:
                trick.append([t[0], t[1]])
        played = []
        for p in (v.get("played") or [])[:5] if isinstance(v.get("played"), list) else []:
            if not (isinstance(p, list) and len(p) == 3 and isinstance(p[1], list)):
                return None
            cards = [[t[0], t[1]] for t in p[1][:4] if isinstance(t, list) and len(t) == 2
                     and _i(t[0], 0, 3) >= 0 and _card(t[1]) >= 0]
            played.append([_i(p[0], 0, 3, 0), cards, _i(p[2], 0, 3, 0)])
        res = v.get("result")
        if isinstance(res, dict):
            res = {"kind": res.get("kind") if res.get("kind") in ("made", "march", "alone_march", "euchre", "misdeal")
                   else "made", "team": _i(res.get("team"), -1, 1), "points": _i(res.get("points"), 0, 4, 0),
                   "maker": _i(res.get("maker"), -1, 3), "alone": bool(res.get("alone")),
                   "tricks": [_i(x, 0, 5, 0) for x in (res.get("tricks") or [0, 0])[:2]] + [0] * (2 - len((res.get("tricks") or [0, 0])[:2])),
                   "trump": _i(res.get("trump"), -1, 3)}
        else:
            res = None
        names = v.get("names") if isinstance(v.get("names"), list) and len(v.get("names")) == 4 else ["?"] * 4
        levels = v.get("levels") if isinstance(v.get("levels"), list) and len(v.get("levels")) == 4 else ["normal"] * 4

        def flags(key: str) -> list:
            f = v.get(key)
            return [bool(x) for x in f] if isinstance(f, list) and len(f) == 4 else [False] * 4

        bids = [[_i(b[0], 0, 3, 0), clean(b[1], 24)] for b in (v.get("bids") or [])[:8]
                if isinstance(b, list) and len(b) == 2] if isinstance(v.get("bids"), list) else []
        out = {
            "phase": phase, "dealer": _i(v.get("dealer"), 0, 3, 0), "turn": _i(v.get("turn"), -1, 3),
            "scores": [_i(x, 0, 99, 0) for x in (v.get("scores") or [0, 0])[:2]],
            "target": v.get("target") if v.get("target") in rules.TARGETS else 10, "stick": bool(v.get("stick")),
            "hand_no": _i(v.get("hand_no"), 0, 10 ** 6, 0), "hand": hand, "counts": counts,
            "up": _card(v.get("up")) if _card(v.get("up")) >= 0 else 0, "picked": bool(v.get("picked")),
            "turned_down": _i(v.get("turned_down"), -1, 23), "trump": _i(v.get("trump"), -1, 3),
            "maker": _i(v.get("maker"), -1, 3), "alone": bool(v.get("alone")), "out": _i(v.get("out"), -1, 3),
            "trick": trick[:4], "leader": _i(v.get("leader"), -1, 3),
            "tricks": [_i(x, 0, 5, 0) for x in (v.get("tricks") or [0, 0])[:2]],
            "won": [_i(x, 0, 5, 0) for x in (v.get("won") or [0] * 4)[:4]], "played": played, "bids": bids,
            "result": res, "winner": _i(v.get("winner"), -1, 1), "mine_discard": _i(v.get("mine_discard"), -1, 23),
            "names": [clean_name(n) if isinstance(n, str) else "Player" for n in names],
            "humans": flags("humans"), "away": flags("away"),
            "levels": [lv if lv in ai.LEVELS else "normal" for lv in levels], "busy": bool(v.get("busy")),
            "turn_left": float(v.get("turn_left")) if isinstance(v.get("turn_left"), (int, float))
            and not isinstance(v.get("turn_left"), bool) and -1 <= v.get("turn_left") <= 999 else -1.0,
            "ready": [r for r in (v.get("ready") or [])[:4] if _i(r, 0, 3) >= 0] if isinstance(v.get("ready"), list) else [],
            "hints": bool(v.get("hints")), "serial": _i(v.get("serial"), 0, 10 ** 9, 0),
        }
        if len(out["scores"]) != 2 or len(out["tricks"]) != 2 or len(out["won"]) != 4:
            return None
        return out
    except (TypeError, ValueError, AttributeError, KeyError, IndexError):
        return None


_EVENT_KINDS = ("deal", "bid", "turn_down", "pickup", "discard", "misdeal", "play_start", "play", "trick", "hand",
                "game", "note", "timeout", "new_game", "resume")


def clean_event(e) -> dict | None:  # noqa: ANN001
    """One public event from the host, checked (None when it is not one)."""
    if not isinstance(e, dict) or e.get("k") not in _EVENT_KINDS:
        return None
    k = e["k"]
    out = {"k": k, "i": _i(e.get("i"), 0, 10 ** 9, 0)}
    try:
        if k == "deal":
            packets = []
            for p in (e.get("packets") or [])[:8]:
                if isinstance(p, list) and len(p) == 2 and _i(p[0], 0, 3) >= 0 and _i(p[1], 1, 3) >= 0:
                    packets.append([p[0], p[1]])
            out.update(dealer=_i(e.get("dealer"), 0, 3, 0), packets=packets, up=max(_card(e.get("up")), 0),
                       hand_no=_i(e.get("hand_no"), 0, 10 ** 6, 0))
        elif k == "bid":
            out.update(seat=_i(e.get("seat"), 0, 3, 0), say=clean(e.get("say"), 24) or "Pass",
                       alone=bool(e.get("alone")))
            if e.get("order"):
                out["order"] = True
            if _i(e.get("call"), 0, 3) >= 0:
                out["call"] = e["call"]
        elif k in ("turn_down", "pickup"):
            out.update(card=max(_card(e.get("card")), 0), seat=_i(e.get("seat"), 0, 3, 0))
        elif k in ("discard", "timeout"):
            out["seat"] = _i(e.get("seat"), 0, 3, 0)
        elif k == "play_start":
            out.update(leader=_i(e.get("leader"), 0, 3, 0), trump=_i(e.get("trump"), 0, 3, 0),
                       maker=_i(e.get("maker"), 0, 3, 0), alone=bool(e.get("alone")), out=_i(e.get("out"), -1, 3))
        elif k == "play":
            if _card(e.get("card")) < 0 or _i(e.get("seat"), 0, 3) < 0:
                return None
            out.update(seat=e["seat"], card=e["card"])
        elif k == "trick":
            out.update(winner=_i(e.get("winner"), 0, 3, 0), n=_i(e.get("n"), 0, 5, 0))
        elif k == "hand":
            out.update(kind=e.get("kind") if e.get("kind") in ("made", "march", "alone_march", "euchre") else "made",
                       team=_i(e.get("team"), 0, 1, 0), points=_i(e.get("points"), 0, 4, 0),
                       maker=_i(e.get("maker"), 0, 3, 0), alone=bool(e.get("alone")),
                       scores=[_i(x, 0, 99, 0) for x in (e.get("scores") or [0, 0])[:2]])
        elif k == "game":
            out.update(winner=_i(e.get("winner"), 0, 1, 0))
        elif k == "note":
            out["text"] = clean(e.get("text"))
        return out
    except (TypeError, ValueError, AttributeError):
        return None


def clean_looks(raw) -> list:  # noqa: ANN001
    """The four looks at the table from the host: each checked field by field (None: nobody's yet)."""
    raw = raw if isinstance(raw, list) and len(raw) == 4 else [None] * 4
    return [avatar.clean_look(x) if isinstance(x, dict) else None for x in raw]


def clean_lobby(t) -> dict | None:  # noqa: ANN001
    if not isinstance(t, dict) or not isinstance(t.get("seats"), list) or len(t["seats"]) != 4:
        return None
    seats = []
    for s in t["seats"]:
        if not isinstance(s, dict):
            return None
        seats.append({"name": clean_name(s.get("name")), "human": bool(s.get("human")),
                      "level": s.get("level") if s.get("level") in ai.LEVELS else "normal",
                      "style": s.get("style") if s.get("style") in ai.STYLES else "balanced",
                      "ping": _i(s.get("ping"), 0, 9999, 0)})
    o = t.get("opts") if isinstance(t.get("opts"), dict) else {}
    return {"seats": seats, "you": _i(t.get("you"), -1, 3),
            "opts": {"target": o.get("target") if o.get("target") in rules.TARGETS else 10,
                     "stick": bool(o.get("stick", True)), "hints": bool(o.get("hints", True)),
                     "turn": o.get("turn") if o.get("turn") in TURN_TIMES else 60, "room": rooms.clean(o.get("room"))}}


# --- the host -------------------------------------------------------------------------------------------------------------

class HostLink:
    """The host's game: the lobby, then the judge. The host's own player sits in ``my_seat``."""

    is_host = True

    def __init__(self, name: str, port: int = PORT, internet: bool = False, password: str = "",
                 host: net.Host | None = None, look: dict | None = None, rid: str = "") -> None:
        """``host``: a net.Host already open (a matchmaker's); else one is opened here. ``look``: the host's own
        character. ``rid``: the host's matchmaking id (FIND MATCH: people are told apart by it, not by name)."""
        self.name = clean_name(name)
        self.net = host if host is not None else net.Host(
            GAME_ID, self.name, port=port, info={"seats": 1}, max_players=4, password=clean(password, 24),
            version=VERSION, internet=internet)
        self.error = self.net.error
        self.seats: list = [{"pid": 0, "name": self.name}, {"pid": -1, "name": ""}, {"pid": -1, "name": ""},
                            {"pid": -1, "name": ""}]  # pid 0: the host itself; -1: the computer
        self.levels = ["normal"] * 4
        self.opts = {"target": 10, "stick": True, "hints": True, "turn": 60, "pace": "normal", "room": rooms.DEFAULT}
        self.looks: dict = {0: avatar.clean_look(look)}  # pid -> the character a person sent (checked)
        self.looks[0]["name"] = self.name
        self.roster: dict = {cid: avatar.built_in(cid) for cid in avatar.ROSTER_ORDER}  # the computer's choices
        self.ai = [self._ai(avatar.SEAT_DEFAULTS[i]) for i in range(4)]  # the computer's player in each seat
        self.table: Table | None = None
        self.chat = ChatLog()
        self.limits: dict = {}
        self.look_limits: dict = {}
        self.look_wait: dict = {}  # pid -> the newest look sent, checked, not yet taken in
        self.mirrors: dict = {}
        self.sent: dict = {}
        self.notes: list = []  # lines for the host's lobby screen (somebody sat down, left)
        self.rid = net.clean_rid(rid)
        self.rids: dict = {}  # pid -> the matchmaking id its hello had ("" for none)
        self.seat_rids = [""] * 4  # at the table: whose seat each person's seat is (a matchmaking id), kept while away
        self.refused = 0  # requests refused (tests)

    # --- the lobby ---------------------------------------------------------------------------------------------------

    @property
    def my_seat(self) -> int:
        return self.seat_of(0)

    def seat_of(self, pid: int) -> int:
        if self.table is not None:
            for i, s in enumerate(self.table.seats):
                if s.pid == pid and s.human:
                    return i
            return -1
        for i, s in enumerate(self.seats):
            if s["pid"] == pid:
                return i
        return -1

    def swap(self, a: int, b: int) -> None:
        """Two seats change places (partners are who sit across)."""
        if self.table is None and 0 <= a < 4 and 0 <= b < 4 and a != b:
            self.seats[a], self.seats[b] = self.seats[b], self.seats[a]
            self.levels[a], self.levels[b] = self.levels[b], self.levels[a]
            self.ai[a], self.ai[b] = self.ai[b], self.ai[a]

    def set_level(self, seat: int, level: str) -> None:
        if self.table is None and 0 <= seat < 4 and level in ai.LEVELS:
            self.levels[seat] = level

    def _ai(self, who: str, style: str = "balanced") -> dict:
        look = self.roster.get(who) or avatar.built_in("bill")
        return {"who": who if who in self.roster else "bill", "look": look, "style": style}

    def set_roster(self, entries: list) -> None:
        """The characters the computer's players may be: (id, look) pairs (the host's roster)."""
        got = {cid: avatar.clean_look(lk) for cid, lk in entries if isinstance(cid, str)}
        if got:
            self.roster = got
            self.ai = [self._ai(a["who"], a["style"]) if a["who"] in got else a for a in self.ai]

    def step_ai(self, seat: int, d: int) -> None:
        """The next (or last) character of the roster for the computer's player in ``seat``."""
        if self.table is None and 0 <= seat < 4:
            ids = list(self.roster)
            k = ids.index(self.ai[seat]["who"]) if self.ai[seat]["who"] in ids else -1
            self.ai[seat] = self._ai(ids[(k + (1 if d > 0 else -1)) % len(ids)], self.ai[seat]["style"])

    def set_style(self, seat: int, style: str) -> None:
        if self.table is None and 0 <= seat < 4 and style in ai.STYLES:
            self.ai[seat]["style"] = style

    def use_chairs(self, chairs: list, opts: dict) -> None:
        """The host's own opponents (West, North, East: character, level, style) for the seats nobody takes, and its
        table options (FIND MATCH: the elected host's settings)."""
        for i, ch in enumerate(chairs[:3], start=1):
            if isinstance(ch, dict) and ch.get("who") in self.roster:
                self.ai[i] = self._ai(ch["who"], ch.get("style") if ch.get("style") in ai.STYLES else "balanced")
                self.set_level(i, ch.get("level"))
        for key in ("target", "stick", "hints", "pace"):
            self.set_opt(key, opts.get(key))
        room = opts.get("room")
        self.set_opt("room", rooms.pick(room) if room == rooms.RANDOM else room)

    def _rid_of(self, pid: int) -> str:
        return self.rid if pid == 0 else self.rids.get(pid, "") if pid > 0 else ""

    def _look_of(self, pid: int, name: str) -> dict | None:
        lk = self.looks.get(pid)
        return dict(lk, name=name) if lk is not None else None

    def seat_looks(self) -> list:
        """The character in each seat as everybody sees it (a person's own, the computer's chosen ones)."""
        if self.table is not None:
            return [s.look for s in self.table.seats]
        out = []
        for i, s in enumerate(self.seats):
            out.append(self._look_of(s["pid"], s["name"]) if s["pid"] >= 0 else self.ai[i]["look"])
        return out

    def set_opt(self, key: str, value) -> None:  # noqa: ANN001
        if key == "room":  # (where the table is, for everybody: a room's id; anything else, the parlor)
            if self.table is None:
                self.opts["room"] = rooms.clean(value)
            return
        ok = {"target": rules.TARGETS, "turn": TURN_TIMES, "stick": (True, False), "hints": (True, False),
              "pace": PACES}
        if self.table is None and key in ok and value in ok[key]:
            self.opts[key] = value

    def start(self) -> None:
        if self.table is not None:
            return
        # the computer's players take the names of the characters in their chairs
        seats = [Seat(s["name"], True, self.levels[i], s["pid"], look=self._look_of(s["pid"], s["name"]))
                 if s["pid"] >= 0 else
                 Seat(self.ai[i]["look"]["name"], False, self.levels[i], style=self.ai[i]["style"],
                      look=self.ai[i]["look"]) for i, s in enumerate(self.seats)]
        self.table = Table(seats, self.opts["target"], self.opts["stick"], self.opts["pace"], True, self.opts["turn"],
                           self.opts["hints"])
        self.seat_rids = [self._rid_of(s["pid"]) for s in self.seats]
        self.mirrors.clear()
        self.sent = {pid: 0 for pid in self.net.peers}

    # --- moving the game to another host ------------------------------------------------------------------------

    def snapshot(self) -> dict:
        """What a new host needs to carry the game on when this one leaves: the seats (people by matchmaking id, and
        every seat's character, so a person who is gone still looks like themselves while the computer plays for
        them), the options, both scores, the dealer and the hand count. Never a card: the hand in progress is dealt
        again by the same dealer, so hidden cards never travel. Plain JSON."""
        snap = {"v": SNAP_VERSION, "opts": dict(self.opts)}
        t = self.table
        if t is None or t.game.phase == "over":  # nothing under way: the lobby as it stands
            snap["seats"] = [{"name": s["name"] if s["pid"] >= 0 else "", "human": s["pid"] >= 0,
                              "level": self.levels[i], "style": self.ai[i]["style"]}
                             | ({"rid": self._rid_of(s["pid"]) or None, "look": self._look_of(s["pid"], s["name"])}
                                if s["pid"] >= 0 else {"look": self.ai[i]["look"]})
                             for i, s in enumerate(self.seats)]
            snap["seats"] = [{k: v for k, v in s.items() if v is not None} for s in snap["seats"]]
            return snap
        g = t.game
        dealer, hand_no = g.dealer, g.hand_no
        if g.phase == "done":  # the hand was scored: the next one is the left's to deal
            dealer, hand_no = (dealer + 1) % 4, hand_no + 1
        snap["seats"] = [{"name": s.name, "human": s.human, "level": s.level, "style": s.style}
                         | ({"rid": self.seat_rids[i]} if s.human and self.seat_rids[i] else {})
                         | ({"look": s.look} if s.look else {})
                         for i, s in enumerate(t.seats)]
        snap.update(scores=list(g.scores), dealer=dealer, hand_no=hand_no)
        return snap

    def restore(self, snap) -> bool:  # noqa: ANN001 - it may come from the network
        """Carry on a game from another host's ``snapshot()``: same seats, options, scores and dealer, and the hand
        dealt again. People not here yet are played by the computer until they join (by matchmaking id, else by name,
        as on a rejoin). False (and nothing changes) when the snapshot is not one."""
        if not isinstance(snap, dict) or snap.get("v") != SNAP_VERSION or self.table is not None:
            return False
        raw, opts = snap.get("seats"), snap.get("opts")
        if not isinstance(raw, list) or len(raw) != 4 or not all(isinstance(s, dict) for s in raw) \
                or not isinstance(opts, dict):
            return False
        names = [clean(s.get("name"), NAME_MAX) for s in raw]
        human = [s.get("human") is True and bool(names[i]) for i, s in enumerate(raw)]
        rids = [net.clean_rid(s.get("rid")) if human[i] else "" for i, s in enumerate(raw)]
        levels = [s.get("level") if s.get("level") in ai.LEVELS else "normal" for s in raw]
        for i, s in enumerate(raw):  # the computer's players as they were (any look is checked)
            st = s.get("style") if s.get("style") in ai.STYLES else "balanced"
            lk = s.get("look")
            self.ai[i] = {"who": "", "look": avatar.clean_look(lk), "style": st} \
                if isinstance(lk, dict) and not human[i] else self._ai(avatar.SEAT_DEFAULTS[i], st)
        game = None
        if "scores" in snap:
            sc, dealer, hand_no = snap.get("scores"), snap.get("dealer"), snap.get("hand_no")
            if not (isinstance(sc, list) and len(sc) == 2 and all(_i(x, 0, 99) >= 0 for x in sc)
                    and _i(dealer, 0, 3) >= 0 and _i(hand_no, 1, 9999) >= 0):
                return False
            game = (list(sc), dealer, hand_no)
        target = opts.get("target") if opts.get("target") in rules.TARGETS else self.opts["target"]
        if game is not None and max(game[0]) >= target:
            return False  # a finished game is not carried on
        for key in ("target", "stick", "hints", "turn", "pace", "room"):
            self.set_opt(key, opts.get(key))
        # this host sits where its matchmaking id (else its name) is, or in the first seat nobody has
        mine = next((i for i in range(4) if human[i] and self.rid and rids[i] == self.rid), -1)
        if mine >= 0:
            self.name = names[mine]  # (the name this table knew: "Ann 2" stays "Ann 2")
            self.looks[0]["name"] = self.name
        else:
            mine = next((i for i in range(4) if human[i] and names[i] == self.name and not rids[i]), -1)
        if mine < 0:
            mine = next((i for i in range(4) if not human[i]), 0)
        self.levels = levels
        self.seats = [{"pid": 0, "name": self.name} if i == mine else
                      {"pid": -2, "name": names[i]} if human[i] else {"pid": -1, "name": ""} for i in range(4)]
        if game is None:  # the lobby: people take their seats again as they join
            self.seats = [s if s["pid"] != -2 else {"pid": -1, "name": ""} for s in self.seats]
            return True
        scores, dealer, hand_no = game
        seats = []
        for i, s in enumerate(self.seats):
            if s["pid"] == 0:
                seats.append(Seat(self.name, True, levels[i], 0, look=self._look_of(0, self.name)))
            elif s["pid"] == -2:  # a person still on the way: the computer plays for them until they join
                lk = raw[i].get("look")
                st = Seat(s["name"], True, levels[i], look=dict(avatar.clean_look(lk), name=s["name"])
                          if isinstance(lk, dict) else None)
                st.away = True
                seats.append(st)
            else:
                a = self.ai[i]
                seats.append(Seat(a["look"]["name"], False, levels[i], style=a["style"], look=a["look"]))
        self.seats = [{"pid": -1, "name": ""} if s["pid"] == -2 else s for s in self.seats]
        self.seat_rids = [self.rid if i == mine else rids[i] if human[i] else "" for i in range(4)]
        g = Euchre(self.opts["target"], self.opts["stick"], seed=random.randrange(1 << 30), dealer=dealer)
        g.scores, g.hand_no = scores, hand_no  # the deal above is this hand again, under its own number
        self.table = Table(seats, self.opts["target"], self.opts["stick"], self.opts["pace"], True, self.opts["turn"],
                           self.opts["hints"], game=g)
        self.table.announce_deal()
        self.table.say(f"{self.name} is the host now: the hand is dealt again")
        self.mirrors.clear()
        self.sent = {pid: 0 for pid in self.net.peers}
        return True

    def back_to_lobby(self) -> None:
        """The game is over: everybody back to the lobby, seats as they were."""
        if self.table is not None:
            for i, st in enumerate(self.table.seats):
                if st.human and not st.away:
                    self.seats[i] = {"pid": st.pid, "name": st.name}
                elif st.human:
                    self.seats[i] = {"pid": -1, "name": ""}
            self.table = None
            self.mirrors.clear()

    # --- the frame -----------------------------------------------------------------------------------------------------

    def request(self, act) -> str:  # noqa: ANN001 - the host's own move
        if self.table is None:
            return "No game"
        return self.table.request(self.my_seat, act)

    def ready(self) -> None:
        if self.table is not None:
            self.table.set_ready(self.my_seat)

    def say(self, text: str) -> None:
        text = clean(text)
        if text:
            self.chat.add(self.name, text)
            self.net.broadcast({"t": "chat", "n": self.name, "x": text})

    def tick(self, dt: float) -> None:
        for kind, pid, data in self.net.poll():
            try:
                if kind == "join":
                    self._join(pid, data if isinstance(data, dict) else {})
                elif kind == "leave":
                    self._leave(pid)
                elif kind == "msg":
                    self._message(pid, data)
            except Exception:  # noqa: BLE001 - nothing a peer sends may stop the host
                log.warning("Euchre host: a message was ignored", exc_info=True)
        self._take_looks()
        if self.table is not None:
            self.table.tick(dt)
        self._send()
        self.net.info = {"seats": sum(1 for s in self._seat_list() if s["human"]), "playing": self.table is not None}
        self.net.flush()

    def _note(self, text: str) -> None:
        if self.table is not None:
            self.table.say(text)  # everybody sees it, the host too, as a table event
        else:
            self.notes.append(text)
            del self.notes[:-8]

    def _taken(self) -> set:
        if self.table is not None:
            return {s.name for s in self.table.seats if s.human and not s.away}
        return {s["name"] for s in self.seats if s["pid"] >= 0}

    def _join(self, pid: int, hello: dict) -> None:
        name = clean_name(hello.get("name"))
        rid = net.clean_rid(hello.get("mm"))
        self.rids[pid] = rid
        mine = -1  # (FIND MATCH) the seat kept for this matchmaking id while its person was away
        if self.table is not None and rid:
            mine = next((i for i, s in enumerate(self.table.seats) if s.human and s.away and self.seat_rids[i] == rid),
                        -1)
        if mine >= 0:
            name = self.table.seats[mine].name
        base, k = name, 2
        while mine < 0 and name in self._taken():  # two players of one name: the second is told apart
            name = f"{base[:NAME_MAX - 2]} {k}"
            k += 1
        self.limits[pid] = Limit()
        if self.table is None:
            free = next((i for i, s in enumerate(self.seats) if s["pid"] < 0), -1)
            if free < 0:
                self.net.kick(pid, "The table is full")
                return
            self.seats[free] = {"pid": pid, "name": name}
            self._note(f"{name} sat down")
            return
        seats = self.table.seats
        back = mine if mine >= 0 else next((i for i, s in enumerate(seats) if s.human and s.away and s.name == name
                                            and not self.seat_rids[i]), -1)
        if back < 0:
            back = next((i for i, s in enumerate(seats) if not s.human), -1)
            if back < 0:
                back = next((i for i, s in enumerate(seats) if s.away), -1)
            if back < 0:
                self.net.kick(pid, "The table is full")
                return
            seats[back].name = name
            seats[back].human = True
            self._note(f"{name} takes the {SEAT_NAMES[back]} seat")
        else:
            self._note(f"{name} is back")
        seats[back].away = False
        seats[back].pid = pid
        self.seat_rids[back] = rid
        seats[back].look = self._look_of(pid, seats[back].name)
        self.sent[pid] = self.table.serial  # what came before is in the view (laid out at once)
        self.mirrors.pop(pid, None)

    def _leave(self, pid: int) -> None:
        self.limits.pop(pid, None)
        self.look_limits.pop(pid, None)
        self.look_wait.pop(pid, None)
        self.looks.pop(pid, None)
        self.rids.pop(pid, None)
        self.mirrors.pop(pid, None)
        if self.table is None:
            for i, s in enumerate(self.seats):
                if s["pid"] == pid:
                    self._note(f"{s['name']} left")
                    self.seats[i] = {"pid": -1, "name": ""}
            return
        for s in self.table.seats:
            if s.human and s.pid == pid and not s.away:
                s.away = True
                s.pid = -1
                self._note(f"{s.name} left: the computer plays their seat")

    def _message(self, pid: int, m) -> None:  # noqa: ANN001
        if not isinstance(m, dict) or not isinstance(m.get("t"), str):
            return
        t = m["t"]
        seat = self.seat_of(pid)
        if t == "chat":
            text = clean(m.get("x"))
            lim = self.limits.get(pid)
            if text and lim is not None and lim.take():
                name = self._name_of(pid)
                self.chat.add(name, text)
                self.net.broadcast({"t": "chat", "n": name, "x": text})
            return
        if t == "look":
            if pid in self.net.peers:  # every field checked now; taken in at the look rate (``_take_looks``)
                self.look_wait[pid] = avatar.clean_look(m.get("l"))
            return
        if self.table is None or seat < 0:
            return
        if t == "req":
            act = clean_action(m.get("a"))
            why = "That move is not allowed" if act is None else self.table.request(seat, act)
            if why:
                self.refused += 1
                self.net.send(pid, {"t": "no", "why": why})
        elif t == "ready":
            self.table.set_ready(seat)

    def _take_looks(self) -> None:
        """Take in each person's newest look at the chat's rate (four at once, then one every 1.5 s): a flood of
        looks costs the host nothing, and the last one sent always arrives."""
        for pid in list(self.look_wait):
            lim = self.look_limits.setdefault(pid, Limit())
            if pid not in self.net.peers:
                self.look_wait.pop(pid)
            elif lim.take():
                self.looks[pid] = self.look_wait.pop(pid)
                seat = self.seat_of(pid)
                if self.table is not None and seat >= 0:
                    self.table.seats[seat].look = self._look_of(pid, self.table.seats[seat].name)

    def _name_of(self, pid: int) -> str:
        if pid == 0:
            return self.name
        peer = self.net.peers.get(pid)
        for s in (self.table.seats if self.table is not None else []):
            if s.pid == pid:
                return s.name
        for s in self.seats:
            if s["pid"] == pid:
                return s["name"]
        return clean_name(peer.name if peer is not None else "Player")

    def _seat_list(self) -> list:
        out = []
        for i, s in enumerate(self.seats):
            peer = self.net.peers.get(s["pid"]) if s["pid"] > 0 else None
            out.append({"name": s["name"] if s["pid"] >= 0 else self.ai[i]["look"]["name"], "human": s["pid"] >= 0,
                        "level": self.levels[i], "style": self.ai[i]["style"],
                        "ping": int(peer.ping * 1000) if peer is not None else 0, "pid": s["pid"]})
        return out

    def lobby(self, seat: int) -> dict:
        return {"seats": [{k: v for k, v in s.items() if k != "pid"} for s in self._seat_list()], "opts": dict(self.opts),
                "you": seat}

    def view(self, seat: int) -> dict:
        v = self.table.view(seat)
        v["turn_left"] = float(int(v["turn_left"] + 0.999)) if v["turn_left"] >= 0 else -1.0
        return v

    def _send(self) -> None:
        people = [list(x) for x in self.players()]
        looks = self.seat_looks()
        for pid in list(self.net.peers):
            seat = self.seat_of(pid)
            mirror = self.mirrors.setdefault(pid, net.Mirror())
            if self.table is None:
                tree = {"mode": "lobby", "lobby": self.lobby(seat), "people": people, "looks": looks,
                        "room": self.opts["room"]}
            else:
                evs = [e for e in self.table.since(self.sent.get(pid, 0)) if e["k"] in _EVENT_KINDS]
                if evs:
                    self.sent[pid] = evs[-1]["i"]
                    self._out(pid, {"t": "e", "e": evs})
                tree = {"mode": "game", "view": self.view(seat) if seat >= 0 else None, "you": seat, "people": people,
                        "looks": looks, "room": self.opts["room"]}
            d = mirror.delta(tree)
            if d is not None:
                self._out(pid, {"t": "s", "d": d})

    def _out(self, pid: int, obj: dict) -> None:
        self.net.send(pid, obj)

    def players(self) -> list:
        """(name, ping) of everybody here, the host first: for the list on every screen."""
        out = [(self.name, "host")]
        for pid, peer in self.net.peers.items():
            out.append((self._name_of(pid), f"{int(peer.ping * 1000)} ms"))
        return out

    def close(self) -> None:
        self.net.close()


# --- a joined player ------------------------------------------------------------------------------------------------------

class ClientLink:
    is_host = False

    def __init__(self, address: str, name: str, password: str = "", client: net.Client | None = None,
                 look: dict | None = None) -> None:
        """``client``: a net.Client already joined (a matchmaker's); else one joins ``address`` here. ``look``: this
        player's character (sent once joined)."""
        self.name = clean_name(name)
        self.look = avatar.clean_look(look)
        self._look_sent = False
        self.looks: list = [None] * 4  # the character in each seat, from the host (checked)
        self.net = client if client is not None else net.Client(join_address(address), GAME_ID, self.name,
                                                                clean(password, 24), VERSION)
        self.tree = None
        self.lobby_view: dict | None = None
        self.game_view: dict | None = None
        self.events: list = []  # checked events not yet shown
        self.chat = ChatLog()
        self.limit = Limit()
        self.refusal = ""
        self.received = 0  # bytes of messages (tests)
        self.log: list = []  # every message received, when ``keep`` is set (tests)
        self.keep = False
        self._seat = -1
        self.people: list = []  # (name, ping) of everybody at the table, from the host
        self.room = rooms.DEFAULT  # where the host's table is (checked: an unknown room is the parlor)

    @property
    def state(self) -> str:
        return self.net.state

    @property
    def error(self) -> str:
        return self.net.error

    @property
    def my_seat(self) -> int:
        if self.game_view is not None and self.tree and self.tree.get("mode") == "game":
            return self._seat
        return self.lobby_view["you"] if self.lobby_view else -1

    def tick(self, dt: float) -> None:
        try:
            msgs = self.net.poll()
        except Exception:  # noqa: BLE001 - a broken line is a closed game
            log.warning("Euchre client: the connection broke", exc_info=True)
            self.net.close()
            return
        for m in msgs:
            try:
                self._message(m)
            except Exception:  # noqa: BLE001 - nothing the host sends may stop this game
                log.warning("Euchre client: a message was ignored", exc_info=True)
        if not self._look_sent and self.net.state == "joined":
            self._look_sent = True
            self.net.send({"t": "look", "l": self.look})
        self.net.flush()

    def set_look(self, look: dict) -> None:
        self.look = avatar.clean_look(look)
        self._look_sent = False

    def seat_looks(self) -> list:
        return self.looks

    def _message(self, m) -> None:  # noqa: ANN001
        if self.keep:
            self.log.append(m)
        if not isinstance(m, dict):
            return
        t = m.get("t")
        if t == "s":
            import copy
            tree = net.patch(copy.deepcopy(self.tree) if self.tree is not None else None, m.get("d"))
            if not isinstance(tree, dict):
                return
            self.tree = tree
            self.looks = clean_looks(tree.get("looks"))
            self.room = rooms.clean(tree.get("room"))
            raw = tree.get("people")
            if isinstance(raw, list):
                self.people = [(clean_name(x[0]), clean(x[1], 10)) for x in raw[:8]
                               if isinstance(x, list) and len(x) == 2]
            if tree.get("mode") == "lobby":
                lv = clean_lobby(tree.get("lobby"))
                if lv is not None:
                    self.lobby_view = lv
                    self.game_view = None
            elif tree.get("mode") == "game":
                gv = clean_view(tree.get("view"))
                if gv is not None:
                    self.game_view = gv
                    self._seat = self._find_seat(tree)
        elif t == "e":
            for e in (m.get("e") or [])[:64] if isinstance(m.get("e"), list) else []:
                ce = clean_event(e)
                if ce is not None:
                    self.events.append(ce)
        elif t == "chat":
            text, name = clean(m.get("x")), clean_name(m.get("n"))
            if text:
                self.chat.add(name, text)
        elif t == "no":
            self.refusal = clean(m.get("why"), 60)

    @staticmethod
    def _find_seat(tree: dict) -> int:
        return _i(tree.get("you"), 0, 3, 0)

    def request(self, act) -> str:  # noqa: ANN001
        self.net.send({"t": "req", "a": list(act)})
        return ""

    def ready(self) -> None:
        self.net.send({"t": "ready"})

    def say(self, text: str) -> None:
        text = clean(text)
        if text and self.limit.take():
            self.net.send({"t": "chat", "x": text})

    def close(self) -> None:
        self.net.close()


__all__ = ["CHAT_MAX", "ChatLog", "ClientLink", "HostLink", "Limit", "NAME_MAX", "PORT", "SNAP_VERSION", "VERSION",
           "clean", "clean_action", "clean_event", "clean_lobby", "clean_looks", "clean_name", "clean_view",
           "join_address"]
