"""BREACH POINT online. One player hosts and stays the judge: its game runs the one real ``Match``; who joins takes a
seat a bot would have had, sends what it wants to do (a ``Cmd`` and its view angles many times a second, one-shot things
as events that are never lost) and is sent the state thirty times a second as a ``net.Mirror`` delta, with the
one-shot things that happened (sounds, tracers, hit marks, banners) beside it.

What a player's side cannot know is not sent: an enemy's position goes out only while somebody of that team could
have it on screen (``HostSession._look``) or it is revealed; sounds go out as a loudness with no place.

The joined side keeps a ``NetMatch``: a ``Match``-shaped copy the scene and the HUD read as they read a real one. Its
own actor walks ahead of the host with the same movement code and is pulled gently to where the host has it; the
others are drawn a moment in the past, between the last two states."""

from __future__ import annotations

import math
import random
import time
from collections import deque

from app.arcade import net

from . import config as C
from .config import AGENTS, WEAPONS
from .maps import M_BARRICADE, MAP_ORDER
from .sim import DEG, Actor, Cmd, Match, note_sound, note_text, view_dir

NET_VERSION = 1  # raise when anything below changes what goes over the wire
GAME_ID = "breach_point"
SNAP_EVERY = 2  # host ticks between two state messages (30 a second)
BACK = 0.055  # s behind the host that the others are drawn at (more than one state message)
HOLD = 0.7  # s an enemy stays sent after the last moment it could be seen
SIDES = ("atk", "def", "auto")
PHASES = ("buy", "live", "planted", "end", "over")
BUYABLE = set(WEAPONS) | set(C.ARMOUR) | {"C", "Q"}
FLAGS = ("walk", "crouch", "jump", "fire", "ads", "use")
PUFFS = ("flash", "shock", "blast")
CHAT_MAX = 120  # characters in a line of chat
CHAT_BURST, CHAT_EVERY = 4, 1.5  # a player may send so many lines at once, and one more every so many seconds
CHAT_KEEP = 40  # lines a game remembers
BAD = (KeyError, IndexError, TypeError, ValueError, AttributeError)  # what a broken message can raise
STAT_KEYS = ("shots", "hits", "heads", "damage", "plants", "defuses", "abilities")
HOWS = ("time", "elimination", "defuse", "detonation")  # how a round can end
q = net.q


def _num(v, lo: float = -1e6, hi: float = 1e6) -> float:  # noqa: ANN001
    """A finite number from the wire, clamped (ValueError for anything else)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (math.inf, -math.inf):
        raise ValueError("not a number")
    return min(max(float(v), lo), hi)


def _int(v, lo: int = 0, hi: int = 1 << 30) -> int:  # noqa: ANN001
    if isinstance(v, bool) or not isinstance(v, int):
        raise ValueError("not a whole number")
    return min(max(v, lo), hi)


def _rgb(v) -> tuple:  # noqa: ANN001
    return (_int(v[0], 0, 255), _int(v[1], 0, 255), _int(v[2], 0, 255))


def clean_name(text, fallback: str = "Player") -> str:  # noqa: ANN001
    s = "".join(ch for ch in str(text) if ch.isprintable())[:14].strip()
    return s or fallback


def clean_chat(text) -> str:  # noqa: ANN001
    """A line of chat from anybody: no control or direction characters, one line, not too long (ValueError if it is
    not text at all)."""
    if not isinstance(text, str):
        raise ValueError("chat")
    return " ".join("".join(ch for ch in text[:4 * CHAT_MAX] if ch.isprintable()).split())[:CHAT_MAX]


def chat_line(v) -> list:  # noqa: ANN001
    """A relayed line as it comes off the wire: [name, squad (-1 nobody's, -2 the game itself), team only, from the
    dead, text], checked."""
    if not isinstance(v, list) or len(v) != 5:
        raise ValueError("chat line")
    text = clean_chat(v[4])
    if not text:
        raise ValueError("empty chat line")
    return [clean_name(v[0], "") if v[0] else "", _int(v[1], -2, 1), _int(v[2], 0, 1), _int(v[3], 0, 1), text]


def _wrap(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


# --- the host ---------------------------------------------------------------------------------------------------------

class Seat:
    """A joined player, as the host knows them."""

    def __init__(self, pid: int, name: str) -> None:
        self.pid, self.name = pid, name
        self.side, self.agent = "auto", C.AGENT_ORDER[0]
        self.idx: int | None = None  # its actor in the match
        self.seated = False  # drives that actor (a late player waits for the next buy phase)
        self.playing = False  # was told the match started
        self.mirror = net.Mirror()
        self.cmd = Cmd()
        self.fire = self.jump = False  # pressed since the host's last tick, though let go again
        self.once: list = []  # one-shot wishes, in order
        self.yaw: float | None = None
        self.pitch = 0.0
        self.seq = 0
        self.view = -1
        self.events: list = []
        self.bad = 0
        self.sent, self.rate, self.rate_t = 0, 0.0, 0.0
        self.chat_n, self.chat_t = float(CHAT_BURST), time.monotonic()  # lines it may still send, as of when
        self.rid = ""  # FIND MATCH: its matchmaking id (a migrated match keeps its actor for it)
        self.kept = False  # takes back its own actor after a host migration: its kit stays as it was


class HostSession:
    role = "host"

    def __init__(self, name: str, password: str = "", internet: bool = False, port: int | None = None,
                 net_host: net.Host | None = None, rid: str = "") -> None:
        self.name = clean_name(name, "Host")
        # FIND MATCH hands over the Host its matchmaker opened (``net_host``) and this player's matchmaking id
        self.host = net_host if net_host is not None else net.Host(
            GAME_ID, self.name, port=port, info={"state": "lobby"}, max_players=10, password=password,
            version=NET_VERSION, internet=internet)
        self.rid = rid
        self.reserve: dict = {}  # after a host migration: matchmaking id -> the actor kept for that player
        self.kit: dict = {}  # actor index -> what it had when the round went live (a migration replays the round)
        self.kit_n = -1
        self.error = self.host.error
        self.internet = internet
        self.seats: dict[int, Seat] = {}
        self.bots = True
        self.match: Match | None = None
        self.ready: set = set()
        self.ready_n = -1
        self.tick_n = 0
        self.lobby_sent = None
        self.lobby_t = 0.0
        self.ids: dict = {}
        self.next_id = 1
        self.seen: dict = {0: {}, 1: {}}  # squad -> enemy index -> when it could last be seen
        self.look_i = 0
        self.ping_cache: dict = {}
        self.ping_t = 0.0
        self.ended = False
        self.note = ""  # the last coming or going, for the lobby
        self.chat: list = []  # what the host's own player is shown: [when, name, squad, team only, from the dead, text]
        self.swapped = False

    def close(self) -> None:
        self.host.close()

    def pings(self) -> dict:
        return {0: 0, **{s.idx: int(self.host.peers[s.pid].ping * 1000) for s in self.seats.values()
                         if s.seated and s.pid in self.host.peers}}

    # --- the lobby ------------------------------------------------------------------------------------------------

    def lobby_state(self, choice: dict) -> dict:
        people = [[0, self.name, choice["side"], choice["agent"], 0]]
        for s in sorted(self.seats.values(), key=lambda s: s.pid):
            peer = self.host.peers.get(s.pid)
            people.append([s.pid, s.name, s.side, s.agent, int(peer.ping * 1000) if peer else 0])
        return {"t": "lobby", "map": choice["map"], "rounds": choice["rounds"], "diff": choice["difficulty"],
                "bots": self.bots, "p": people, "run": self.match is not None}

    def poll(self, choice: dict) -> None:
        """Once a frame, in the lobby and in a match: who came, who went, what they sent."""
        for kind, pid, data in self.host.poll():
            if kind == "join":
                names = {self.name} | {s.name for s in self.seats.values()}
                name = clean_name(data.get("name") if isinstance(data, dict) else "", f"Player {pid}")
                while name in names:
                    name = name[:11] + f" {pid}"
                seat = self.seats[pid] = Seat(pid, name)
                seat.rid = net.clean_rid(data.get("mm")) if isinstance(data, dict) else ""
                self.note = f"{name} joined"
                self.system(self.note)
                self._guarded(seat, data if isinstance(data, dict) else {})
                if self.match is not None and seat.rid and seat.idx is None:  # (back after a host migration)
                    self._late(seat)
            elif kind == "leave":
                self._gone(pid)
            elif pid in self.seats:
                self._guarded(self.seats[pid], data)
        self.error = self.error or self.host.error
        now = time.monotonic()
        state = self.lobby_state(choice)
        key = [state[k] for k in ("map", "rounds", "diff", "bots", "run")] + [p[:4] for p in state["p"]]
        if key != self.lobby_sent or now - self.lobby_t > 1.0:
            self.lobby_sent, self.lobby_t = key, now
            self.host.info = {"state": "match" if self.match else "lobby", "map": choice["map"]}
            for s in self.seats.values():
                if not s.playing:
                    self.host.send(s.pid, state)
        self.host.flush()

    def _guarded(self, seat: Seat, msg) -> None:  # noqa: ANN001
        """A joined player's message: anything that is not as it should be is left out, and never raises."""
        try:
            self._msg(seat, msg)
        except BAD:
            seat.bad += 1
            if seat.bad > 300:
                self.host.kick(seat.pid, "Too many broken messages")
                self._gone(seat.pid)

    def _msg(self, seat: Seat, msg) -> None:  # noqa: ANN001
        if not isinstance(msg, dict):
            raise ValueError("not a message")
        pick = msg.get("pick")
        if pick is not None:
            if pick[0] not in SIDES or pick[1] not in AGENTS:
                raise ValueError("pick")
            if not seat.seated:
                seat.side, seat.agent = pick[0], pick[1]
        if msg.get("go") and self.match is not None and seat.idx is None:
            self._late(seat)
        say = msg.get("chat")
        if say is not None:
            if not isinstance(say, list) or len(say) != 2:
                raise ValueError("chat")
            self.say(bool(say[0]), say[1], seat)
        c = msg.get("c")
        m = self.match
        if c is not None and m is not None and seat.idx is not None:
            if not isinstance(c, list) or len(c) != 8:
                raise ValueError("command")
            seq, sp, flags = _int(c[0]), _int(c[1]), _int(c[4], 0, 63)
            cmd = Cmd()
            cmd.fwd, cmd.side = _num(c[2], -1.0, 1.0), _num(c[3], -1.0, 1.0)
            yaw, pitch = _wrap(_num(c[5], -100.0, 100.0)), _num(c[6], -1.45, 1.45)
            view = _int(c[7], -1, 9)
            for i, name in enumerate(FLAGS):
                setattr(cmd, name, bool(flags >> i & 1))
            if seq > seat.seq:
                seat.seq, seat.cmd, seat.view = seq, cmd, view
                seat.fire |= cmd.fire
                seat.jump |= cmd.jump
                if sp == m.spawn_n and view == seat.idx:  # (not a view from before the round or the seat)
                    seat.yaw, seat.pitch = yaw, pitch
        ev = msg.get("e")
        if ev is not None:
            if not isinstance(ev, list) or len(ev) > 16:
                raise ValueError("events")
            for e in ev:
                kind = e[0]
                ok = ((kind == "slot" and e[1] in ("main", "side", "knife")) or (kind == "ab" and e[1] in "CQEX"
                                                                                 and len(e[1]) == 1)
                      or kind in ("rl", "ready") or (kind in ("buy", "sell") and e[1] in BUYABLE)
                      or (kind == "call" and m is not None and e[1] in m.map.sites))
                if not ok:
                    raise ValueError("event")
                if len(seat.once) < 32:
                    seat.once.append((kind, e[1] if len(e) > 1 else None))

    def _gone(self, pid: int) -> None:
        seat = self.seats.pop(pid, None)
        if seat is None:
            return
        self.note = f"{seat.name} left"
        self.system(self.note)
        m = self.match
        if m is None or seat.idx is None or not seat.seated:
            return
        a = m.actors[seat.idx]  # a bot takes the actor back (bots off: the seat empties, unless the team would too)
        a.human, a.name, a.brain = False, m.bot_names[a.idx], None
        if not self.bots and any(b.human for b in m.actors if b.squad == a.squad):
            m.take_out(a)

    # --- chat -------------------------------------------------------------------------------------------------------

    def _ear(self, seat: Seat | None) -> tuple:
        """(squad or -1, may hear the dead) of the host's own player (None) or a joined one, as the match stands."""
        m = self.match
        idx = 0 if seat is None else seat.idx
        if m is None:
            return -1, True
        if idx is None or (seat is not None and not seat.seated):
            return -1, True  # only watching
        a = m.actors[idx]
        return a.squad, not a.alive or m.phase not in ("live", "planted")

    def say(self, team: bool, text, seat: Seat | None = None) -> bool:  # noqa: ANN001
        """A line from the host's own player (``seat`` None) or a joined one, passed on to whoever may read it: a team
        line to that team only, and while a round is fought a dead player's line only to the dead and those
        watching, so nobody is told from beyond where the enemy stands. False: not sent (empty, or too many)."""
        text = clean_chat(text)
        who = seat or self
        now = time.monotonic()
        n = min(getattr(who, "chat_n", CHAT_BURST) + (now - getattr(who, "chat_t", now)) / CHAT_EVERY, CHAT_BURST)
        who.chat_t = now
        if not text or n < 1.0:
            who.chat_n = n
            return False
        who.chat_n = n - 1.0
        sq, quiet = self._ear(seat)
        m = self.match
        dead = m is not None and m.phase in ("live", "planted") and quiet  # (quiet: dead or watching, see _ear)
        line = [self.name if seat is None else seat.name, sq, 1 if team and sq >= 0 else 0, 1 if dead else 0, text]
        for to in (None, *self.seats.values()):
            ear_sq, ear_dead = self._ear(to)
            if (line[2] and ear_sq != sq) or (dead and not ear_dead):
                continue
            self._deliver(to, line)
        return True

    def system(self, text: str) -> None:
        """A line from the game itself (who came, who went, the sides swapping), to everybody."""
        line = ["", -2, 0, 0, clean_chat(text)]
        for to in (None, *self.seats.values()):
            self._deliver(to, line)

    def _deliver(self, to: Seat | None, line: list) -> None:
        if to is None:
            self.chat.append([time.monotonic(), *line])
            del self.chat[:-CHAT_KEEP]
        elif to.pid in self.host.peers:
            self.host.send(to.pid, {"t": "chat", "l": line})

    # --- seats ------------------------------------------------------------------------------------------------------

    def roster(self, choice: dict) -> dict:
        """Who sits where when a match starts from the lobby: actor index -> (agent, name or None, out)."""
        squads: dict[int, list] = {0: [None], 1: []}  # None: the host
        for s in sorted(self.seats.values(), key=lambda s: s.pid):
            if s.side == "auto":
                want = 0 if len(squads[0]) < len(squads[1]) else 1
            else:
                want = 0 if s.side == choice["side"] else 1
            if len(squads[want]) >= 5:
                want = 1 - want
            s.idx = want * 5 + len(squads[want])
            squads[want].append(s)
        out: dict = {}
        for sq in (0, 1):
            agents = list(C.AGENT_ORDER)
            picks = [choice["agent"] if s is None else s.agent for s in squads[sq]]
            for i, ag in enumerate(picks):  # a person's pick: the bot that had it takes theirs
                j = agents.index(ag, i) if ag in agents[i:] else -1
                if j >= 0:
                    agents[i], agents[j] = agents[j], agents[i]
                else:
                    agents[i] = ag
            for i in range(5):
                person = squads[sq][i] if i < len(squads[sq]) else False
                name = None if person is False else (self.name if person is None else person.name)
                empty = person is False and not self.bots and (len(squads[sq]) > 0 or i > 0)
                out[sq * 5 + i] = (agents[i], name, empty)
        return out

    def begin(self, m: Match) -> None:
        self.match, self.ended = m, False
        self.swapped = m.half_swapped
        self.ready, self.ready_n = set(), -1
        self.seen = {0: {}, 1: {}}
        self.ids = {}
        self.kit, self.kit_n = {}, -1
        for s in list(self.seats.values()):
            if s.idx is not None:
                self._start(s, True)
            elif s.rid:  # came back to a migrated match while it was being built
                self._late(s)

    def _start(self, seat: Seat, seated: bool) -> None:
        m = self.match
        seat.seated, seat.playing = seated, True
        seat.mirror, seat.cmd, seat.once, seat.events = net.Mirror(), Cmd(), [], []
        seat.yaw, seat.seq, seat.view = None, 0, -1
        self.host.send(seat.pid, {"t": "start", "map": m.map.key, "rounds": m.win_rounds, "buy": m.buy_time,
                                  "sq": m.actors[seat.idx].squad, "agent": seat.agent, "name": seat.name})

    def _late(self, seat: Seat) -> None:
        """A player who came while the match runs: a bot's seat on the side asked for (or the one with fewer
        people), theirs to drive from the next buy phase."""
        m = self.match
        taken = {0} | {s.idx for s in self.seats.values() if s.idx is not None}
        own = self.reserve.pop(seat.rid, None) if seat.rid else None
        if own is not None and own not in taken:  # its own actor, kept since the host migration
            seat.idx, seat.kept, seat.agent = own, True, m.actors[own].agent.id
            self._start(seat, False)
            return
        people = [sum(1 for i in taken if i // 5 == sq) for sq in (0, 1)]
        first = m.squad_of(seat.side) if seat.side in ("atk", "def") else (0 if people[0] < people[1] else 1)
        for sq in (first, 1 - first):
            free = [a for a in m.actors if a.squad == sq and a.idx not in taken]
            if free:
                seat.idx = min(free, key=lambda a: (a.out, a.idx)).idx
                self._start(seat, False)
                return

    def _take(self, seat: Seat) -> None:
        m = self.match
        a = m.actors[seat.idx]
        if a.out:
            m.bring_in(a)
        for item, _price in list(a.bought):
            m.sell(a, item)
        if not seat.kept:
            a.agent = AGENTS[seat.agent]
            a.charges = {"C": 0, "Q": 0, "E": a.agent.ability("E").charges, "X": 0}
            a.recharge = 0.0
            a.ult = min(a.ult, a.agent.ability("X").points)
        a.name, a.human, a.brain = seat.name, True, None
        seat.seated, seat.yaw, seat.cmd = True, None, Cmd()

    def finish(self) -> None:
        """The match is over and seen: everybody back to the lobby, together."""
        self.host.broadcast({"t": "end"})
        for s in self.seats.values():
            s.idx, s.seated, s.playing, s.kept = None, False, False, False
        self.match, self.lobby_sent = None, None
        self.reserve = {}

    # --- FIND MATCH: the snapshot a new host carries on from ------------------------------------------------------

    @staticmethod
    def _kit(a: Actor) -> list:
        return [a.credits, a.main, a.sidearm, round(a.armour, 1), round(a.armour_max, 1), a.charges.get("C", 0),
                a.charges.get("Q", 0), a.ult]

    def snapshot(self) -> dict:
        """The match as a new host needs it (JSON, sent to every player each second): the score, the round and the
        sides, and per actor its matchmaking id, agent, money, guns, armour, utility, ultimate and record. During a
        round the money and kit are as they were when it went live: a migration replays that round."""
        m = self.match
        if m is None:
            return {}
        rid = {**{j: r for r, j in self.reserve.items()}, 0: self.rid,
               **{s.idx: s.rid for s in self.seats.values() if s.idx is not None}}
        mid = m.phase in ("live", "planted")
        acts = []
        for a in m.actors:
            kit = self.kit.get(a.idx) if mid else None
            st = a.stats
            acts.append([rid.get(a.idx, ""), a.agent.id, int(a.out), kit or self._kit(a),
                         [a.kills, a.deaths, a.assists], [st[k] for k in STAT_KEYS], int(a.alive),
                         "" if a.human else a.name])  # (a bot's name: it keeps it; a player's comes back with them)
        return {"map": m.map.key, "rounds": m.win_rounds, "buy": m.buy_time, "diff": m.difficulty,
                "score": list(m.score), "streak": list(m.streak), "round": m.round, "sides": [m.sides[0], m.sides[1]],
                "half": int(m.half_swapped), "phase": m.phase, "log": [list(r) for r in m.round_log[-40:]], "a": acts}

    def restore(self, gmap, snap, name: str, autopilot: bool = False) -> Match:  # noqa: ANN001
        """The match again on this computer, the new host, from the last host's ``snapshot`` (untrusted: every field
        is checked; ValueError and the like when it is not right). This player becomes actor 0 of squad 0, so the
        squads swap places when it played for squad 1. The score, rounds, sides, money, guns and records carry on;
        a round that was being fought is played again from its buy phase (it did not count), a round that had just
        ended goes on to the next. The others' actors are kept for them (``reserve``) until they are back."""
        if not isinstance(snap, dict) or snap.get("map") != gmap.key:
            raise ValueError("snapshot map")
        diff = snap["diff"] if snap.get("diff") in C.DIFFICULTY else "normal"
        rounds, buy = _int(snap["rounds"], 1, 30), _num(snap["buy"], 5.0, 60.0)
        score = [_int(v, 0, 60) for v in snap["score"][:2]]
        streak = [_int(v, 0, 60) for v in snap["streak"][:2]]
        sides = list(snap["sides"])
        if sorted(sides) != ["atk", "def"] or len(score) != 2 or len(streak) != 2 or snap["phase"] not in PHASES:
            raise ValueError("snapshot match")
        acts = snap["a"]
        if not isinstance(acts, list) or len(acts) != 10:
            raise ValueError("snapshot actors")
        rows = []
        for v in acts:
            rid, ag, out, kit, rec, st, alive, who = v
            kit = list(kit)
            if ag not in AGENTS or len(kit) != 8 or len(rec) != 3 or len(st) != len(STAT_KEYS):
                raise ValueError("snapshot actor")
            if (kit[1] is not None and kit[1] not in WEAPONS) or kit[2] not in WEAPONS:
                raise ValueError("snapshot guns")
            rows.append((net.clean_rid(rid) if rid else "", ag, bool(out),
                         [_int(kit[0], 0, C.CREDITS_CAP), kit[1], kit[2], _num(kit[3], 0, 200), _num(kit[4], 0, 200),
                          _int(kit[5], 0, 9), _int(kit[6], 0, 9), _int(kit[7], 0, 99)],
                         [_int(x, 0, 9999) for x in rec], [_int(x, 0, 1 << 24) for x in st], bool(alive),
                         clean_name(who, "") if who else ""))
        log = [(_int(r[0], 0, 1), r[1], r[2]) for r in snap["log"][:40] if r[1] in HOWS and r[2] in ("atk", "def")]
        me = next((i for i, r in enumerate(rows) if r[0] and r[0] == self.rid), None)
        if me is None:
            raise ValueError("this player is not in the snapshot")
        sq = me // 5  # actors 0-4 are squad 0, 5-9 squad 1 (a match is always built so)
        order = [me] + [i for i in range(sq * 5, sq * 5 + 5) if i != me] + list(range((1 - sq) * 5, (1 - sq) * 5 + 5))
        roster = {j: (rows[i][1], None, rows[i][2] and j != 0) for j, i in enumerate(order)}
        m = Match(gmap, rows[me][1], diff, rounds, sides[sq], player_name=self.name, autopilot=autopilot,
                  buy_time=buy, roster=roster)
        m.score, m.streak = [score[sq], score[1 - sq]], [streak[sq], streak[1 - sq]]
        m.round = _int(snap["round"], 0, 200)
        m.half_swapped = bool(snap["half"])
        m.round_log = [(0 if w == sq else 1, how, side) for w, how, side in log]
        ended = snap["phase"] in ("end", "over")
        self.reserve = {}
        for j, i in enumerate(order):
            a, (rid, _ag, _out, kit, rec, st, alive, who) = m.actors[j], rows[i]
            if j and who:
                a.name = m.bot_names[j] = who
            a.credits, a.main, a.sidearm, a.armour, a.armour_max = kit[0], kit[1], kit[2], kit[3], kit[4]
            a.charges["C"], a.charges["Q"], a.ult = kit[5], kit[6], min(kit[7], a.agent.ability("X").points)
            a.kills, a.deaths, a.assists = rec
            a.stats.update(zip(STAT_KEYS, st, strict=False))
            a.alive = alive or not ended  # (a replayed round: everybody alive, guns kept)
            if rid and j:
                self.reserve[rid] = j
        taken = [a.name for a in m.actors]
        for j, a in enumerate(m.actors):  # a seat kept for a player: a bot's name nobody else has meanwhile
            if j and not rows[order[j]][7] and taken.count(a.name) > 1:
                a.name = m.bot_names[j] = next((n for n in C.BOT_NAMES if n not in taken), a.name)
                taken[j] = a.name
        if ended:
            m._after_round()  # the next round, the sides' swap or the end, as if nothing had happened
        else:
            ults = [a.ult for a in m.actors]
            m._new_round()
            for a, u in zip(m.actors, ults, strict=False):  # (no round was played: no round's ultimate points)
                a.ult = u
        return m

    # --- a tick of the match --------------------------------------------------------------------------------------

    def before(self, m: Match) -> dict:
        """What every joined player's actor does this tick (their wishes checked as a local player's are)."""
        if m.spawn_n != self.ready_n:
            self.ready_n, self.ready = m.spawn_n, set()
            for seat in self.seats.values():  # everybody stands at their spawn: last round's view is gone
                seat.yaw = None
        cmds: dict = {}
        for seat in self.seats.values():
            if seat.idx is None:
                continue
            if not seat.seated:
                if m.phase == "buy":
                    self._take(seat)
                continue
            a = m.actors[seat.idx]
            c = Cmd()
            src = seat.cmd
            c.fwd, c.side, c.walk, c.crouch, c.ads, c.use = src.fwd, src.side, src.walk, src.crouch, src.ads, src.use
            c.fire, c.jump = src.fire or seat.fire, src.jump or seat.jump
            seat.fire = seat.jump = False
            rest = []
            for kind, arg in seat.once:
                if kind == "slot" and c.slot is None:
                    c.slot = arg
                elif kind == "ab" and c.ability is None:
                    c.ability = arg
                elif kind == "rl":
                    c.reload = True
                elif kind == "buy":
                    m.buy(a, arg)
                elif kind == "sell":
                    if a.alive:
                        m.sell(a, arg)
                elif kind == "ready":
                    self.ready.add(seat.pid)
                elif kind == "call":
                    if a.alive and arg in m.map.sites:
                        m.team_ai[a.squad].set_call(arg)
                        m.note("call", a.idx, a.name, arg, a.squad)
                else:
                    rest.append((kind, arg))
            seat.once = rest
            if a.alive and seat.yaw is not None:
                a.yaw, a.pitch = seat.yaw, seat.pitch
            cmds[a.idx] = c
        people = {0} | {s.pid for s in self.seats.values() if s.seated}
        if m.phase == "buy" and people <= self.ready:
            m.set_ready()
        return cmds

    def _viewer(self, m: Match, seat: Seat) -> Actor:
        """Whose eyes a joined player looks through: their own, or the teammate they said they are watching."""
        a = m.actors[seat.idx]
        if seat.seated and a.alive:
            return a
        if 0 <= seat.view < len(m.actors):
            b = m.actors[seat.view]
            if b.squad == a.squad and b.alive:
                return b
        return next((b for b in m.actors if b.squad == a.squad and b.alive), a)

    def _look(self, m: Match) -> None:
        """Which enemies each team with a joined player could have on screen. One enemy of each team a tick (so each
        is looked at twelve times a second): seen when revealed, close, or when a line from a teammate's eyes (or a
        step to either side of them, for who is about to lean out) reaches any part of it. Wider than the screen
        ever is, so nothing pops in; smoke does not count as cover here, as it is drawn and not a wall."""
        self.look_i += 1
        squads = {m.actors[s.idx].squad for s in self.seats.values() if s.idx is not None}
        mp = self.match.map
        now = m.time
        for sq in squads:
            foes = [b for b in m.actors if b.squad != sq and b.alive]
            if not foes:
                continue
            b = foes[self.look_i % len(foes)]
            eyes = [a for a in m.actors if a.squad == sq and a.alive] or [a for a in m.actors
                                                                         if a.squad == sq and not a.out]
            intel = m.team_ai[sq].intel.get(b.idx) if sq in m.team_ai else None
            seen = b.revealed > 0 or (intel is not None and intel[3])
            for a in eyes:
                if seen:
                    break
                dx, dy = b.x - a.x, b.y - a.y
                d = math.hypot(dx, dy)
                if d < 9.0:
                    seen = True
                    break
                px, py = -dy / d, dx / d
                ez = a.eye
                for ox, oy, tx, ty, tz in ((0.0, 0.0, 0.0, 0.0, b.top - 0.1), (0.0, 0.0, 0.0, 0.0, b.z + 0.9),
                                           (0.0, 0.0, 0.0, 0.0, b.z + 0.15), (0.0, 0.0, px * 0.42, py * 0.42, b.z + 1.1),
                                           (0.0, 0.0, -px * 0.42, -py * 0.42, b.z + 1.1),
                                           (px * 0.45, py * 0.45, 0.0, 0.0, b.z + 1.1),
                                           (-px * 0.45, -py * 0.45, 0.0, 0.0, b.z + 1.1)):
                    if mp.los(a.x + ox, a.y + oy, ez, b.x + tx, b.y + ty, tz):
                        seen = True
                        break
            if seen:
                self.seen[sq][b.idx] = now

    def after(self, m: Match, dt: float) -> None:
        """After the match's tick and before the host's own game empties ``sounds`` / ``fx`` / ``notes``: what each
        joined player hears and is shown of it, and every other tick the state."""
        self._look(m)
        if m.phase == "live" and self.kit_n != m.spawn_n:  # the round went live: what everybody holds now
            self.kit_n = m.spawn_n
            self.kit = {a.idx: self._kit(a) for a in m.actors}
        if m.half_swapped and not self.swapped:
            self.swapped = True
            self.system("The sides swap: attackers defend, defenders attack")
        fresh = dt * 1.01  # tracers and puffs made this tick are exactly one tick old
        shots = [t for t in m.tracers if t[6] <= fresh]
        puffs = [pf for pf in m.puffs if pf[3] <= fresh and pf[4] in PUFFS]
        dust = [pf for pf in m.puffs if pf[3] <= fresh and pf[4] == "dust"]
        owner = {(t[3], t[4], t[5]): t[7] for t in shots}  # where a shot stopped -> whose it was
        for seat in self.seats.values():
            if not seat.playing:
                continue
            v = self._viewer(m, seat)
            own = m.actors[seat.idx]
            sq = own.squad
            ev = seat.events
            heard = 0
            ow = own.weapon
            mine = ("shot_" + ow.cls + ("_q" if ow.quiet else ""), "knife") if seat.seated and own.alive else ()
            for name, x, y, loud in m.sounds:
                if name in mine and abs(x - own.x) < 0.6 and abs(y - own.y) < 0.6:
                    continue  # its own gun: it heard that when it pulled the trigger
                vol = loud / (1.0 + (math.hypot(x - v.x, y - v.y) / 9.0) ** 2)
                if vol > 0.05 and heard < 10:
                    heard += 1
                    ev.append(["s", name, q(min(vol, 1.0), 2)])
            if seat.seated:
                for fx in m.fx:
                    if fx[-1] == seat.idx:
                        ev.append(["f", *(None if x is None else (q(x, 2) if isinstance(x, float) else x)
                                          for x in fx[:-1])])
            for note in m.notes:
                if note[0] in ("pickup", "call") and note[-1] != sq:
                    continue
                ev.append(["o", *note])
            if v.alive:
                for x, y, r, squad, kind, _who in m.noises:
                    if squad != sq and kind in ("step", "shot", "plant", "defuse") and (
                            (x - v.x) ** 2 + (y - v.y) ** 2 < r * r):
                        ev.append(["n", q(x, 1), q(y, 1)])
            seen = self.seen[sq]
            for t in shots:
                who = m.actors[t[7]]
                if (who.squad == sq or m.time - seen.get(who.idx, -9.0) < HOLD
                        or (t[3] - v.x) ** 2 + (t[4] - v.y) ** 2 < 900.0):
                    ev.append(["t", q(t[0], 1), q(t[1], 1), q(t[2], 2), q(t[3], 1), q(t[4], 1), q(t[5], 2), t[7],
                               int(t[8])])
            for pf in puffs:
                ev.append(["p", q(pf[0], 1), q(pf[1], 1), q(pf[2], 1), pf[4]])
            for pf in dust:
                if (pf[0] - v.x) ** 2 + (pf[1] - v.y) ** 2 < 2500.0:
                    ev.append(["d", q(pf[0], 2), q(pf[1], 2), q(pf[2], 2), owner.get((pf[0], pf[1], pf[2]), -1)])
        self.tick_n += 1
        if self.tick_n % SNAP_EVERY == 0:
            self._send(m)

    # --- the state --------------------------------------------------------------------------------------------------

    def _id(self, obj) -> str:  # noqa: ANN001
        n = self.ids.get(id(obj))
        if n is None:
            n = self.ids[id(obj)] = self.next_id
            self.next_id += 1
        return str(n)

    def _world(self, m: Match) -> dict:
        """What is the same for everybody: the round, the score, and what lies and burns in the world."""
        T = m.time
        alive = set()

        def ident(obj) -> str:  # noqa: ANN001
            alive.add(id(obj))
            return self._id(obj)

        w = {"T": q(T, 2), "ph": m.phase, "te": q(T + m.t, 1), "rd": m.round, "sc": list(m.score), "sd": m.sides[0],
             "mw": -1 if m.match_winner is None else m.match_winner, "sp": m.spawn_n,
             "sm": {ident(s): [q(s[0], 1), q(s[1], 1), q(s[2], 1), q(s[3], 1), q(T - s[4], 1), q(s[5], 1), s[6],
                               list(s[7])] for s in m.smokes},
             "zn": {ident(z): [z["kind"], q(z["x"], 1), q(z["y"], 1), q(z["z"], 1), q(z["r"], 1), q(T + z["t"], 1),
                               q(z["dur"], 1), z["squad"], list(z["color"])] for z in m.zones},
             "se": {ident(s): [q(s["x"], 1), q(s["y"], 1), q(s["z"], 1), q(s["r"], 1), s["squad"], q(T + s["t"], 1)]
                    for s in m.sensors},
             "pg": {ident(p): [q(p["x"], 1), q(p["y"], 1), q(p["z"], 1), q(p["r"], 1), p["squad"],
                               q(T - min(p["pulse"], 5.0), 1)] for p in m.pings},
             "pr": {ident(p): [q(p["x"], 2), q(p["y"], 2), q(p["z"], 2), list(p["color"])] for p in m.projectiles},
             "ba": {ident(b): [[list(c) for c in b[2]], q(m.map.hl[b[2][0][1]][b[2][0][0]], 2), q(T - b[3], 1),
                               q(T + b[0], 1)] for b in m.barricades},
             "dr": {ident(d): [q(d[0], 1), q(d[1], 1), d[2]] for d in m.drops},
             "fd": [[e["k"], e["ks"], e["v"], e["vs"], e["how"], bool(e["head"]), bool(e["wall"]), q(e["t"], 1)]
                    for e in m.feed]}
        self.ids = {k: v for k, v in self.ids.items() if k in alive}
        now = time.monotonic()
        if now - self.ping_t > 1.0:
            self.ping_t = now
            self.ping_cache = {str(i): ms - ms % 5 for i, ms in self.pings().items()}
        w["pn"] = self.ping_cache
        return w

    @staticmethod
    def _private(a: Actor) -> dict:
        """What only the actor's own player (and a dead teammate watching through its eyes) is shown."""
        return {"hp": int(math.ceil(a.hp)), "ar": int(a.armour), "am": int(a.armour_max), "cr": a.credits,
                "mn": a.main or "", "sd": a.sidearm, "cu": a.cur,
                "mg": {wid: list(a.ammo.get(wid, (0, 0))) for wid in (a.main, a.sidearm) if wid},
                "rl": q(a.reload_t, 2), "eq": q(a.equip_t, 2), "bl": q(a.bloom, 2), "rp": q(a.rec_p, 2),
                "ry": q(a.rec_y, 2), "cg": [a.charges["C"], a.charges["Q"], a.charges["E"]], "rc": int(a.recharge),
                "ul": a.ult, "bd": q(a.blind, 2), "dz": q(a.daze, 1), "rv": q(a.revealed, 1), "tg": q(a.tag, 1),
                "nt": q(a.near_t, 1), "nr": int(min(a.near_r, 99.0)), "bf": {k: q(b[0], 1) for k, b in a.buffs.items()},
                "sl": q(a.slow, 2), "ds": [q(a.dash[0], 2), q(a.dash[1], 2), q(a.dash[2], 2)] if a.dash else 0,
                "pt": q(a.plant_t, 1), "bo": [list(b) for b in a.bought], "st": list(a.stats.values()),
                "ad": q(a.ads, 1), "y": [q(a.yaw, 3), q(a.pitch, 3)], "og": a.on_ground, "df": a.defusing}

    def _charge(self, m: Match, sq: int) -> list:
        ch = m.charge
        st = ch["state"]
        if st == "dropped":
            if m.sides[sq] != "atk":  # the defenders are told where it lies only while one of them could see it
                mp = m.map
                if not any(mp.los(a.x, a.y, a.eye, ch["x"], ch["y"], 0.3) for a in m.actors
                           if a.squad == sq and a.alive):
                    return ["d"]
            return ["d", q(ch["x"], 1), q(ch["y"], 1)]
        if st == "planted":
            who = ch.get("defuser")
            return ["p", q(ch["x"], 2), q(ch["y"], 2), q(ch["z"], 2), ch["site"], q(m.time + ch["t"], 1),
                    q(ch["defuse"], 1), -1 if who is None else who.idx]
        if st in ("defused", "boom"):
            return [st[0], q(ch["x"], 2), q(ch["y"], 2), q(ch["z"], 2), ch.get("site", "A")]
        return ["c" if st == "carried" else "n"]

    def _send(self, m: Match) -> None:
        world = self._world(m)
        pub, pose, state, priv = {}, {}, {}, {}
        for a in m.actors:
            pub[a.idx] = [a.name, a.agent.id, a.squad, int(a.alive), int(a.out), a.kills, a.deaths, a.assists,
                          a.stats["heads"], a.stats["damage"], int(a.human)]
            pose[a.idx] = [q(a.x, 2), q(a.y, 2), q(a.z, 2), q(a.yaw, 2), q(a.pitch, 2), q(a.crouch, 1)]
            state[a.idx] = a.wid
        now = time.monotonic()
        for seat in self.seats.values():
            if not seat.playing:
                continue
            me = m.actors[seat.idx]
            sq = me.squad
            seen = self.seen[sq]
            intel = m.team_ai[sq].intel if sq in m.team_ai else {}
            watch = self._viewer(m, seat).idx
            actors = {}
            for a in m.actors:
                i = a.idx
                rec: dict = {"i": pub[i]}
                mine = a.squad == sq
                if not a.out and (mine or not a.alive or m.time - seen.get(i, -9.0) < HOLD):
                    rec["p"] = pose[i]
                    it = intel.get(i)
                    rec["s"] = [state[i], (1 if a.has_charge and mine else 0) | (2 if a.revealed > 0 else 0)
                                | (4 if it is not None and it[3] else 0), a.ult if mine else 0]
                if i == watch or (i == seat.idx and seat.seated):
                    if i not in priv:
                        priv[i] = self._private(a)
                    rec["v"] = priv[i]
                actors[str(i)] = rec
            ai = m.team_ai.get(sq)
            tree = dict(world)
            tree.update({"me": seat.idx if seat.seated else -1, "ack": seat.seq, "a": actors,
                         "ch": self._charge(m, sq),
                         "ai": [ai.site, {str(k): v for k, v in ai.ways.items()}] if ai is not None else 0})
            msg: dict = {"t": "s"}
            d = seat.mirror.delta(tree)
            if d is not None:
                msg["d"] = d
            if seat.events:
                msg["e"], seat.events = seat.events, []
            self.host.send(seat.pid, msg)
            peer = self.host.peers.get(seat.pid)
            if peer is not None and now - seat.rate_t >= 1.0:  # bytes a second to this player, for the read-out
                seat.rate = (peer.line.sent - seat.sent) / (now - seat.rate_t) if seat.rate_t else 0.0
                seat.sent, seat.rate_t = peer.line.sent, now
        self.host.flush()


# --- the joined side --------------------------------------------------------------------------------------------------

class _Plan:
    """What the HUD reads of a team's shared head."""

    def __init__(self) -> None:
        self.intel: dict = {}
        self.site = "A"
        self.ways: dict = {}


class NetMatch(Match):
    """The joined player's copy of the host's match. Squad 0 here is always the player's own team (the host's
    numbering is turned round for who sits on its squad 1), so the scene and the HUD need not know."""

    def __init__(self, gmap, squad: int, name: str, agent: str, rounds: int, buy_time: float) -> None:  # noqa: ANN001
        # (no Match.__init__: nothing is simulated here but the player's own steps)
        self.map = gmap
        self.rng = random.Random(1)
        self.flip = squad
        self.difficulty, self.win_rounds, self.buy_time = "normal", rounds, buy_time
        self.actors: list[Actor] = []
        self.by_idx: dict[int, Actor] = {}
        self.ghost = Actor(-1, 0, agent, name, True)  # the player while no actor is theirs yet
        self.ghost.alive, self.ghost.dead_t = False, 99.0
        self.ghost.x, self.ghost.y = gmap.mid
        self.player = self.ghost
        self.me = -1
        self.score, self.sides, self.round = [0, 0], {0: "atk", 1: "def"}, 0
        self.phase, self.t, self.t_end, self.time = "buy", 0.0, 0.0, 0.0
        self.charge: dict = {"state": "none"}
        self.smokes, self.zones, self.sensors, self.pings, self.projectiles = [], [], [], [], []
        self.barricades, self.drops, self.tracers, self.puffs, self.blasts = [], [], [], [], []
        self.sounds, self.noises, self.heard, self.feed, self.fx, self.notes = [], [], [], [], [], []
        self.marks: list = []  # (x, y) noises of the other team heard, for the map
        self.banner: list | None = None
        self.winner, self.win_how, self.match_winner = None, "", None
        self.autopilot = False
        self.team_ai: dict = {0: _Plan()}
        self.round_log: list = []
        self.spawn_n = -1
        self.net_ping: dict = {}
        self.tree = None
        self.clock: float | None = None
        self.seq = 0
        self.hist: deque = deque(maxlen=240)  # [seq, x, y, z] where the player's actor was after each command
        self.err = [0.0, 0.0]  # how far the host has it from there, still to be taken up
        self.buf: deque = deque(maxlen=6)  # (host time, {key: pose}) the last states, to draw between
        self.world: dict = {}
        self.walls: dict = {}  # barricade id -> (old cells, cells, born, end)
        self.dashed = False
        self.fuse_end = 0.0
        self.states = 0
        # the player's own gun, fired here before the host says so
        self.p_cool = 0.0
        self.p_held = False
        self.p_shots = 0  # fired here, not yet counted by the host
        self.p_host = -1  # the host's count of the player's shots at its last state
        self.p_idle = 0.0  # s since the last one fired here
        self.p_rec = [0.0, 0.0]  # their bloom and climb, on top of the host's

    # --- what the host sent ---------------------------------------------------------------------------------------

    def apply(self, msg: dict) -> None:
        d = msg.get("d")
        if d is not None:
            self.tree = net.patch(self.tree, d)
            self._read(self.tree)
            self.states += 1
        for ev in msg.get("e") or ():
            self._event(ev)

    def _read(self, tr: dict) -> None:
        flip = self.flip
        T = _num(tr["T"])
        if self.clock is None or abs(T - self.clock) > 0.5:
            self.clock = T
        else:
            self.clock += (T - self.clock) * 0.1
        if tr["ph"] not in PHASES:
            raise ValueError("phase")
        self.phase, self.t_end, self.round = tr["ph"], _num(tr["te"]), _int(tr["rd"], 0, 99)
        sc = tr["sc"]
        self.score = [_int(sc[flip], 0, 99), _int(sc[1 - flip], 0, 99)]
        first = tr["sd"] if tr["sd"] in ("atk", "def") else "atk"
        other = "def" if first == "atk" else "atk"
        self.sides = {0: other if flip else first, 1: first if flip else other}
        mw = _int(tr["mw"], -1, 1)
        self.match_winner = None if mw < 0 else mw ^ flip
        sp = _int(tr["sp"])
        me = _int(tr["me"], -1, 9)
        poses: dict = {}
        plan = self.team_ai[0]
        for key, rec in tr["a"].items():
            idx = _int(int(key), 0, 9)
            info = rec["i"]
            a = self.by_idx.get(idx)
            if a is None:
                a = self.by_idx[idx] = Actor(idx, _int(info[2], 0, 1) ^ flip, info[1], "")
                a.alive = False
                self.actors.append(a)
                self.actors.sort(key=lambda b: b.idx)
            a.name, a.agent, a.squad = str(info[0])[:24], AGENTS[info[1]], _int(info[2], 0, 1) ^ flip
            alive = bool(info[3])
            a.out = bool(info[4])
            a.kills, a.deaths, a.assists = _int(info[5]), _int(info[6]), _int(info[7])
            a.stats["heads"], a.stats["damage"], a.human = _int(info[8]), _int(info[9]), bool(info[10])
            a.side = self.sides[a.squad]
            p = rec.get("p")
            a.hidden = p is None
            own = idx == me
            if a.alive and not alive:
                a.dead_t = 0.0
            was, a.alive = a.alive, alive
            v = rec.get("v")
            if p is not None:
                pose = (_num(p[0]), _num(p[1]), _num(p[2]), _num(p[3]), _num(p[4]), _num(p[5], 0.0, 1.0))
                if v is not None:  # the one watched: its view to the thousandth
                    pose = (*pose[:3], _num(v["y"][0]), _num(v["y"][1], -1.5, 1.5), pose[5])
                st = rec["s"]
                wid, bits = st[0], _int(st[1], 0, 7)
                w = WEAPONS[wid]
                if wid == "knife":
                    a.cur = "knife"
                elif w.group == "side":
                    a.sidearm, a.cur = wid, "side"
                else:
                    a.main, a.cur = wid, "main"
                a.has_charge = bool(bits & 1)
                a.revealed = 1.0 if bits & 2 else 0.0
                if a.squad != 0:
                    if bits & 4:
                        plan.intel[idx] = [pose[0], pose[1], T, True]
                    else:
                        plan.intel.pop(idx, None)
                else:
                    a.ult = _int(st[2], 0, 99)
                if own and alive:
                    self._own(a, pose, sp, was, _int(tr["ack"]))
                else:
                    poses[idx] = pose
            else:
                plan.intel.pop(idx, None)
            if v is not None:
                self._private(a, v, own)
        if me != self.me:
            self.me = me
            self.player = self.by_idx.get(me, self.ghost) if me >= 0 else self.ghost
            self.hist.clear()
        self.spawn_n = sp
        self._world(tr, T, poses)
        self.buf.append((T, poses))
        ai = tr["ai"]
        if ai:
            if ai[0] not in self.map.sites:
                raise ValueError("site")
            plan.site, plan.ways = ai[0], {int(k): _int(v, 0, 9) for k, v in ai[1].items()}
        self.net_ping = {int(k): _int(v, 0, 9999) for k, v in tr["pn"].items()}

    def _own(self, a: Actor, pose: tuple, sp: int, was: bool, ack: int) -> None:
        """The player's own actor: the host's word on where it is against where it was put here after the same
        command. Far apart (a new round, a dash this side has not heard of): go there. A little: take it up over
        the next frames. The view angles stay the player's, except when a round puts everybody at their spawn."""
        x, y, z = pose[0], pose[1], pose[2]
        if sp != self.spawn_n or not was or a is not self.player:
            a.x, a.y, a.z, a.yaw, a.pitch = x, y, z, pose[3], pose[4]
            a.vx = a.vy = a.vz = 0.0
            a.on_ground = True
            self.hist.clear()
            self.err = [0.0, 0.0]
            return
        while self.hist and self.hist[0][0] < ack:
            self.hist.popleft()
        if not self.hist or self.hist[0][0] != ack:
            return
        h = self.hist[0]
        ex, ey = x - h[1], y - h[2]
        if ex * ex + ey * ey > 4.0 or abs(z - h[3]) > 1.5:
            a.x, a.y, a.z = x, y, z
            a.vz = 0.0
            self.hist.clear()
            self.err = [0.0, 0.0]
        else:
            self.err = [ex, ey]

    def _private(self, a: Actor, v: dict, own: bool) -> None:
        a.hp, a.armour, a.armour_max = _num(v["hp"], 0, 999), _num(v["ar"], 0, 999), _num(v["am"], 0, 999)
        a.credits = _int(v["cr"], 0, 99999)
        main, side, cur = v["mn"], v["sd"], v["cu"]
        if (main and main not in WEAPONS) or side not in WEAPONS or cur not in ("main", "side", "knife"):
            raise ValueError("weapons")
        a.main, a.sidearm, a.cur = main or None, side, cur
        a.ammo = {wid: [_int(mg[0], 0, 999), _int(mg[1], 0, 9999)] for wid, mg in v["mg"].items() if wid in WEAPONS}
        a.reload_t, a.equip_t = _num(v["rl"], 0, 20), _num(v["eq"], 0, 20)
        a.net_rec = (_num(v["bl"], 0, 90), _num(v["rp"], -90, 90), _num(v["ry"], -90, 90))
        cg = v["cg"]
        a.charges = {"C": _int(cg[0], 0, 9), "Q": _int(cg[1], 0, 9), "E": _int(cg[2], 0, 9), "X": 0}
        a.recharge, a.ult = _num(v["rc"], 0, 999), _int(v["ul"], 0, 99)
        a.blind, a.daze, a.revealed, a.tag = _num(v["bd"], 0, 60), _num(v["dz"], 0, 60), _num(v["rv"], 0, 60), _num(
            v["tg"], 0, 60)
        a.near_t, a.near_r, a.slow = _num(v["nt"], 0, 60), _num(v["nr"], 0, 99), _num(v["sl"], 0.05, 1.0)
        buffs = {}
        for key, left in v["bf"].items():
            ab = next(ab for ab in a.agent.abilities if ab.id == key)
            buffs[key] = [_num(left, 0, 99), ab.p]
        a.buffs = buffs
        a.plant_t, a.defusing = _num(v["pt"], 0, 60), bool(v["df"])
        a.bought = [(str(b[0]), _int(b[1], 0, 99999)) for b in v["bo"]]
        for key, val in zip(a.stats, v["st"], strict=True):
            a.stats[key] = _int(val)
        ds = v["ds"]
        if own and a is self.player:
            n = a.stats["shots"]
            w = a.weapon
            if 0 <= self.p_host < n:  # the host has counted some of the shots fired here
                took = min(n - self.p_host, self.p_shots)
                self.p_shots -= took
                self.p_rec = [max(self.p_rec[0] - w.bloom * took, 0.0), max(self.p_rec[1] - w.rv * took, 0.0)]
            self.p_host = n
            mag = a.ammo.get(a.wid)
            if self.p_shots and mag:
                mag[0] = max(mag[0] - self.p_shots, 0)  # the rounds already gone from the magazine here
        if own:
            if ds and not self.dashed:
                a.dash = [_num(ds[0], 0, 2), _num(ds[1], -60, 60), _num(ds[2], -60, 60)]
            self.dashed = bool(ds)
        else:
            a.ads, a.on_ground = _num(v["ad"], 0, 1), bool(v["og"])

    def _world(self, tr: dict, T: float, poses: dict) -> None:
        flip = self.flip
        w = {"sm": [(_num(s[0]), _num(s[1]), _num(s[2]), _num(s[3], 0, 30), _num(s[4]), _num(s[5], 0, 120),
                     _int(s[6], 0, 1) ^ flip, _rgb(s[7])) for s in tr["sm"].values()],
             "zn": [(str(z[0]), _num(z[1]), _num(z[2]), _num(z[3]), _num(z[4], 0, 30), _num(z[5]), _num(z[6], 0.1, 120),
                     _int(z[7], 0, 1) ^ flip, _rgb(z[8])) for z in tr["zn"].values()],
             "se": [(_num(s[0]), _num(s[1]), _num(s[2]), _num(s[3], 0, 30), _int(s[4], 0, 1) ^ flip, _num(s[5]))
                    for s in tr["se"].values()],
             "pg": [(_num(p[0]), _num(p[1]), _num(p[2]), _num(p[3], 0, 60), _int(p[4], 0, 1) ^ flip, _num(p[5]))
                    for p in tr["pg"].values()],
             "pr": [(key, _rgb(p[3])) for key, p in tr["pr"].items()]}
        for key, p in tr["pr"].items():
            poses["r" + key] = (_num(p[0]), _num(p[1]), _num(p[2]))
        self.world = w
        self.drops = [[_num(d[0]), _num(d[1]), d[2], 0, 0] for d in tr["dr"].values() if d[2] in WEAPONS]
        self.feed = [{"k": str(e[0])[:24], "ks": e[1] if e[1] < 0 else _int(e[1], 0, 1) ^ flip, "v": str(e[2])[:24],
                      "vs": _int(e[3], 0, 1) ^ flip, "how": str(e[4])[:16], "head": bool(e[5]), "wall": bool(e[6]),
                      "t": _num(e[7])} for e in tr["fd"]]
        # barricades change the map itself: the player's own steps must meet them
        mp = self.map
        for key in [k for k in self.walls if k not in tr["ba"]]:
            mp.restore_cells(self.walls.pop(key)[0])
        for key, b in tr["ba"].items():
            if key not in self.walls:
                cells = [(_int(c[0], 0, mp.W - 1), _int(c[1], 0, mp.H - 1)) for c in b[0]][:16]
                self.walls[key] = (mp.set_cells(cells, _num(b[1], 0.5, 5.0), M_BARRICADE), cells, _num(b[2]),
                                   _num(b[3]))
        ch = tr["ch"]
        k = ch[0]
        if k == "d" and len(ch) > 2:
            self.charge = {"state": "dropped", "x": _num(ch[1]), "y": _num(ch[2])}
        elif k == "p":
            who = self.by_idx.get(_int(ch[7], -1, 9))
            self.fuse_end = _num(ch[5])
            self.charge = {"state": "planted", "x": _num(ch[1]), "y": _num(ch[2]), "z": _num(ch[3]),
                           "site": str(ch[4])[:1], "t": self.fuse_end - T, "defuse": _num(ch[6], 0, 60),
                           "defuser": who}
        elif k in ("f", "b"):
            state = "defused" if k == "f" else "boom"
            if self.charge.get("state") != state:
                self.charge = {"state": state, "x": _num(ch[1]), "y": _num(ch[2]), "z": _num(ch[3]),
                               "site": str(ch[4])[:1], "boom_t": 0.0, "t": 0.0, "defuse": 0.0}
        else:
            self.charge = {"state": "carried" if k == "c" else "none", "by": None}

    def _event(self, ev: list) -> None:
        k = ev[0]
        if k == "s":
            self.sounds.append((str(ev[1]), None, None, _num(ev[2], 0.0, 1.0)))
        elif k == "t":
            idx = _int(ev[7], 0, 9)
            end = (_num(ev[4]), _num(ev[5]), _num(ev[6]))
            if ev[8]:
                self.puffs.append([*end, 0.0, "blood"])  # (a strike on a wall comes as its own event, exact)
            if idx == self.me and self.player is not self.ghost:
                return  # the player's own shot: drawn when the trigger was pulled
            self.tracers.append([_num(ev[1]), _num(ev[2]), _num(ev[3]), *end, 0.0, idx, bool(ev[8])])
            a = self.by_idx.get(idx)
            if a is not None:
                a.since_shot, a.kick = 0.0, 1.0
        elif k == "d":  # a bullet struck a wall: the puff and the hole, or only the hole under the player's own puff
            mine = _int(ev[4], -1, 9) == self.me and self.player is not self.ghost
            self.puffs.append([_num(ev[1]), _num(ev[2]), _num(ev[3]), 0.0, "hole" if mine else "dust"])
        elif k == "p":
            if ev[4] in PUFFS:
                self.puffs.append([_num(ev[1]), _num(ev[2]), _num(ev[3]), 0.0, ev[4]])
        elif k == "n":
            self.marks.append((_num(ev[1]), _num(ev[2])))
        elif k == "f":
            if ev[1] == "hit":
                self.fx.append(("hit", bool(ev[2]), bool(ev[3]), self.me))
            elif ev[1] == "hurt":
                ang = None if ev[3] is None else _num(ev[3], -7.0, 7.0)
                self.fx.append(("hurt", _num(ev[2], 0, 999), ang, self.me))
                if ang is not None and self.player is not self.ghost:
                    self.player.hit_dirs.append([ang, 1.2])
            elif ev[1] == "kill":
                self.fx.append(("kill", str(ev[2])[:24], bool(ev[3]), _int(ev[4], 0, 9), self.me))
        elif k == "o":
            note = tuple(ev[1:])
            if note[0] in ("round", "go", "end", "over", "swap", "pickup", "planted", "ult", "call"):
                b = note_text(note, self.flip, self.me)
                if b is not None:
                    self.banner = [str(b[0])[:40], str(b[1])[:60], b[2], float(b[3])]
                snd = note_sound(note, self.flip)
                if snd:
                    self.sounds.append((snd, None, None, 1.0))

    # --- every frame ----------------------------------------------------------------------------------------------

    def command(self, cmd: Cmd, dt: float, view: int) -> list:
        """The player's own actor does ``cmd`` here and now (the same steps the host will take with it); the
        message part to send the host."""
        a = self.player
        flags = sum(1 << i for i, name in enumerate(FLAGS) if getattr(cmd, name))
        self.seq += 1
        if a is not self.ghost and a.alive and self.phase != "over":
            a.land_t = max(a.land_t - dt, 0.0)
            self.walk(a, cmd, dt)
            self.sounds = [s for s in self.sounds if s[1] is None]  # its steps are heard when the host says so
            self.noises.clear()
            ex, ey = self.err
            if ex * ex + ey * ey > 0.0064:  # more than 8 cm out: close a part of it now
                k = min(dt * 10.0, 1.0)
                dx, dy = ex * k, ey * k
                a.x += dx
                a.y += dy
                self.err = [ex - dx, ey - dy]
                for h in self.hist:
                    h[1] += dx
                    h[2] += dy
                self._collide(a, None if self.phase != "buy" else self.map.zones[a.side])
            self.hist.append([self.seq, a.x, a.y, a.z])
            self._own_gun(a, cmd, dt)
        return [self.seq, max(self.spawn_n, 0), q(cmd.fwd, 2), q(cmd.side, 2), flags, q(a.yaw, 4), q(a.pitch, 4), view]

    def _own_gun(self, a: Actor, c: Cmd, dt: float) -> None:
        """The player's own trigger, here and now: the round leaves the magazine, the gun kicks, the shot is heard,
        its line and its strike on the wall are drawn. What it hit stays the host's to say."""
        self.p_cool = max(self.p_cool - dt, 0.0)
        self.p_idle += dt
        if self.p_idle > 0.8 and (self.p_shots or self.p_rec[1]):  # the host never counted them: let them go
            self.p_shots, self.p_rec = 0, [0.0, 0.0]
        held, self.p_held = self.p_held, c.fire
        w = a.weapon
        if (not c.fire or self.p_cool > 0 or a.equip_t > 0 or a.reload_t > 0 or a.plant_t > 0 or a.defusing
                or self.phase not in ("live", "planted", "end") or (not w.auto and held)):
            return
        if w.cls == "melee":
            self.p_cool, a.kick = 0.62, 1.0
            self.sounds.append(("knife", None, None, 0.6))
            return
        mag = a.mag()
        if mag[0] <= 0:
            return
        mag[0] -= 1
        first = self.p_shots == 0 and a.rec_p < 0.25
        self.p_shots += 1
        self.p_idle = 0.0
        spread = a.spread() * DEG
        yaw, pitch = a.view()
        ox, oy, oz = a.x, a.y, a.eye
        rng = self.rng
        power = C.PEN_POWER[w.pen]
        for _ in range(w.pellets):
            r = (spread if w.pellets == 1 else spread + w.cone * DEG) * math.sqrt(rng.random())
            th = rng.random() * 2 * math.pi
            dx, dy, dz = view_dir(yaw + r * math.cos(th), pitch + r * math.sin(th))
            stop, solids = self.map.trace(ox, oy, oz, dx, dy, dz, 90.0)
            cost = 0.0
            for t0, t1, res in solids:
                if cost + (t1 - t0) * res > power:
                    stop = t0 + (power - cost) / res
                    break
                cost += (t1 - t0) * res
            body = False
            for b in self.actors:
                if b is a or not b.alive or b.squad == a.squad or b.hidden:
                    continue
                got = self._hit_actor(b, ox, oy, oz, dx, dy, dz)
                if got is not None and got[0] < stop:
                    stop, body = got[0], True
            if not body:  # grit off the wall now; the hole comes with the host's word, where the host has it
                self.puffs.append([ox + dx * stop, oy + dy * stop, oz + dz * stop, 0.0, "grit"])
            self.tracers.append([ox, oy, oz, ox + dx * stop, oy + dy * stop, oz + dz * stop, 0.0, a.idx, False])
        self.p_cool = 1.0 / (w.rps * a.buff("rate"))
        kick = w.rv * (0.55 if first else 1.0) if a.rec_p < w.rmax else 0.0
        self.p_rec = [self.p_rec[0] + w.bloom, self.p_rec[1] + kick]
        a.bloom = min(a.bloom + w.bloom, w.bloom_max)
        a.rec_p += kick
        a.since_shot, a.kick = 0.0, 1.0
        if w.scoped:
            a.ads = 0.0
        self.sounds.append(("shot_" + w.cls + ("_q" if w.quiet else ""), None, None, 1.0))

    def advance(self, dt: float) -> None:
        """The copy moves on a frame: the clock, the others drawn between the last two states, what has an age."""
        if self.clock is None:
            return
        self.clock += dt
        now = self.time = self.clock
        self.t = self.t_end - now
        if self.banner is not None:
            self.banner[3] -= dt
            if self.banner[3] <= 0:
                self.banner = None
        if self.player is self.ghost and self.banner is None and self.phase != "over":
            self.banner = ["", "YOU TAKE YOUR PLACE WHEN THE NEXT ROUND STARTS", "accent", 0.5]
        rt = now - BACK
        older = newer = None
        for entry in self.buf:
            if entry[0] <= rt:
                older = entry
            elif newer is None:
                newer = entry
        if older is None:
            older = newer
        if newer is None:
            newer = older
        k = 0.0
        if older is not None and newer[0] > older[0]:
            k = min(max((rt - older[0]) / (newer[0] - older[0]), 0.0), 1.0)
        own = self.player
        for a in self.actors:
            a.since_shot += dt
            a.kick = max(a.kick - dt * 7.0, 0.0)
            if not a.alive:
                a.dead_t += dt
            rec = getattr(a, "net_rec", None)
            if rec is not None:  # the gun's climb as the host has it, eased between its messages
                e = min(dt * 30.0, 1.0)
                pb, pp = self.p_rec if a is own else (0.0, 0.0)  # the player's own shots the host has yet to count
                a.bloom += (rec[0] + pb - a.bloom) * e
                a.rec_p += (rec[1] + pp - a.rec_p) * e
                a.rec_y += (rec[2] - a.rec_y) * e
            for h in a.hit_dirs:
                h[1] -= dt
            if a.hit_dirs and a.hit_dirs[0][1] <= 0:
                a.hit_dirs = [h for h in a.hit_dirs if h[1] > 0]
            if (a is own and a.alive) or older is None:
                continue
            p1 = newer[1].get(a.idx)
            p0 = older[1].get(a.idx) or p1
            if p1 is None:
                continue
            x, y = p0[0] + (p1[0] - p0[0]) * k, p0[1] + (p1[1] - p0[1]) * k
            if dt > 0 and abs(x - a.x) + abs(y - a.y) < 3.0:
                a.vx, a.vy = (x - a.x) / dt, (y - a.y) / dt
                sp = math.hypot(a.vx, a.vy)
                if sp > 0.5:
                    a.phase += min(sp, 8.0) * dt * 1.9
            else:
                a.vx = a.vy = 0.0
            a.x, a.y, a.z = x, y, p0[2] + (p1[2] - p0[2]) * k
            a.yaw = p0[3] + _wrap(p1[3] - p0[3]) * k
            a.pitch = p0[4] + (p1[4] - p0[4]) * k
            a.crouch = p0[5] + (p1[5] - p0[5]) * k
        w = self.world
        if w:
            self.smokes = [[s[0], s[1], s[2], s[3], now - s[4], s[5], s[6], s[7]] for s in w["sm"]
                           if now - s[4] <= s[5]]
            self.zones = [{"kind": z[0], "x": z[1], "y": z[2], "z": z[3], "r": z[4], "t": z[5] - now, "dur": z[6],
                           "squad": z[7], "color": z[8]} for z in w["zn"] if z[5] > now]
            self.sensors = [{"x": s[0], "y": s[1], "z": s[2], "r": s[3], "squad": s[4], "t": s[5] - now}
                            for s in w["se"] if s[5] > now]
            self.pings = [{"x": p[0], "y": p[1], "z": p[2], "r": p[3], "squad": p[4], "pulse": now - p[5]}
                          for p in w["pg"]]
            shots = []
            for key, col in w["pr"]:
                p1 = newer[1].get("r" + key) if newer else None
                p0 = (older[1].get("r" + key) if older else None) or p1
                if p1 is not None:
                    shots.append({"x": p0[0] + (p1[0] - p0[0]) * k, "y": p0[1] + (p1[1] - p0[1]) * k,
                                  "z": p0[2] + (p1[2] - p0[2]) * k, "color": col, "age": now % 10.0})
            self.projectiles = shots
        self.barricades = [[max(b[3] - now, 0.0), b[0], b[1], max(now - b[2], 0.0)] for b in self.walls.values()]
        if self.charge["state"] == "planted":
            self.charge["t"] = self.fuse_end - now
        self._age(dt)


class ClientSession:
    role = "join"

    def __init__(self, address: str, name: str, password: str = "", side: str = "auto",
                 agent: str = C.AGENT_ORDER[0], net_client: net.Client | None = None) -> None:
        self.name = clean_name(name)
        # FIND MATCH hands over the Client its matchmaker joined with (``net_client``)
        self.client = net_client if net_client is not None else net.Client(
            address, GAME_ID, self.name, password=password, version=NET_VERSION, hello={"pick": [side, agent]})
        self.error = ""
        self.lobby: dict | None = None
        self.start: dict | None = None  # the host started a match: the game builds it and sets ``match``
        self.match: NetMatch | None = None
        self.waiting: list = []  # state messages that came before the match was built
        self.ended = False
        self.bad = 0
        self.tick_n = 0
        self.chat: list = []  # [when, name, squad, team only, from the dead, text], as the host passed them on

    def say(self, team: bool, text: str) -> bool:
        text = clean_chat(text)
        if text:
            self.client.send({"chat": [bool(team), text]})
        return bool(text)

    def close(self) -> None:
        self.client.close()

    @property
    def state(self) -> str:
        return self.client.state

    def pings(self) -> dict:
        return dict(self.match.net_ping) if self.match is not None else {}

    def poll(self) -> None:
        for msg in self.client.poll():
            try:
                self._msg(msg)
            except BAD:  # a host that sends nonsense is left, not followed
                self.bad += 1
                if self.bad > 20:
                    self.client.close()
                    self.error = "The host sent what this game cannot read"
        if self.client.state == "closed" and not self.error:
            self.error = self.client.error or "The connection to the host was lost"

    def _msg(self, msg) -> None:  # noqa: ANN001
        t = msg.get("t")
        if t == "lobby":
            people = [[_int(p[0]), str(p[1])[:24], p[2] if p[2] in SIDES else "auto",
                       p[3] if p[3] in AGENTS else C.AGENT_ORDER[0], _int(p[4], 0, 9999)] for p in msg["p"]][:10]
            if msg["map"] not in MAP_ORDER:
                raise ValueError("map")
            self.lobby = {"map": msg["map"], "rounds": _int(msg["rounds"], 1, 30), "diff": str(msg["diff"])[:12],
                          "bots": bool(msg["bots"]), "p": people, "run": bool(msg["run"])}
        elif t == "start":
            if msg["map"] not in MAP_ORDER or msg["agent"] not in AGENTS:
                raise ValueError("start")
            self.start = {"map": msg["map"], "rounds": _int(msg["rounds"], 1, 30), "buy": _num(msg["buy"], 5, 60),
                          "sq": _int(msg["sq"], 0, 1), "agent": msg["agent"], "name": clean_name(msg["name"])}
            self.match, self.waiting, self.ended = None, [], False
        elif t == "s":
            if self.match is None:
                if len(self.waiting) < 600:
                    self.waiting.append(msg)
            else:
                self.match.apply(msg)
        elif t == "end":
            self.ended = True
        elif t == "chat":
            self.chat.append([time.monotonic(), *chat_line(msg["l"])])
            del self.chat[:-CHAT_KEEP]

    def built(self, m: NetMatch) -> None:
        self.match = m
        for msg in self.waiting:
            m.apply(msg)
        self.waiting = []

    def pick(self, side: str, agent: str) -> None:
        self.client.send({"pick": [side, agent]})

    def go(self) -> None:
        self.client.send({"go": 1})

    def event(self, *ev) -> None:  # noqa: ANN002
        self.client.send({"e": [list(ev)]})

    def command(self, cmd: Cmd, dt: float, view: int) -> None:
        m = self.match
        self.tick_n += 1
        c = m.command(cmd, dt, view)
        if m.player.alive or self.tick_n % 10 == 0:
            self.client.send({"c": c})
        self.client.flush()
