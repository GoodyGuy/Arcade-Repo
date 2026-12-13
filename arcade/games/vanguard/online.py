"""VANGUARD online. One player hosts and runs the one real ``Match``; everybody else sends their controls and view
angles many times a second and is sent the match back: the state as a tree the arcade's ``net.Mirror`` cuts down to
what changed, and the one-shot things (sounds, tracers, banners, hit markers) as events beside it. A joined player
keeps a ``MirrorMatch``: the same shape as a ``Match``, so the scene and the HUD draw it unchanged; it moves the
player's own hero at once with the match's own movement code and nudges it towards where the host says it is.

Everything a peer sends is checked field by field (``_num``, ``_int``, ``_str``): a wrong message is dropped and
counted, never raised.
"""

from __future__ import annotations

import math
import random
import time

from app.arcade import net

from . import chat as CH
from . import maps
from .data import BOT_NAMES, DIFFICULTIES, HERO_ORDER, HEROES, MODES
from .sim import Barrier, Controls, Fx, Gadget, Match, Projectile, Zone

NET_VERSION = 1  # raise whenever a message changes: a host and a joiner of different versions refuse each other
GAME = "vanguard"
SEND_HZ = 30.0  # states a second to every joined player
MAX_PLAYERS = 10
B_FIRE, B_ALT, B_JUMP, B_RELOAD, B_A1, B_A2, B_ULT, B_MELEE = 1, 2, 4, 8, 16, 32, 64, 128
EDGES = ((B_A1, "a1", "p_a1"), (B_A2, "a2", "p_a2"), (B_ULT, "ult", "p_ult"), (B_MELEE, "melee", "p_melee"))
FX_KINDS = frozenset(("tracer", "streak", "rain", "boom", "ring", "warn", "flare", "heal", "spark", "puff"))
SHOT_KINDS = frozenset(("rivet", "charge", "slag", "flare", "mine", "flask"))
GADGET_KINDS = frozenset(("pylon", "lighthouse", "mine"))
PHASES = ("prep", "live", "between", "over")
TEAM_NAMES = ("TEAM A", "TEAM B")
TAU = 2 * math.pi


class Bad(ValueError):
    """A field of a message is not what it must be."""


def _num(v, lo: float, hi: float) -> float:  # noqa: ANN001
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        raise Bad
    return min(max(float(v), lo), hi)


def _int(v, lo: int, hi: int) -> int:  # noqa: ANN001
    if isinstance(v, bool) or not isinstance(v, int):
        raise Bad
    return min(max(v, lo), hi)


def _str(v, n: int = 40) -> str:  # noqa: ANN001
    if not isinstance(v, str):
        raise Bad
    return "".join(ch for ch in v[:n] if ch.isprintable())


def _list(v, n: int) -> list:  # noqa: ANN001
    if not isinstance(v, list) or len(v) != n:
        raise Bad
    return v


def _vec(v) -> tuple:  # noqa: ANN001
    return tuple(_num(c, -1e4, 1e4) for c in _list(v, 3))


def _rgb(v) -> tuple:  # noqa: ANN001
    return tuple(int(_num(c, 0, 255)) for c in _list(v, 3))


def clean_name(v, default: str = "Player") -> str:  # noqa: ANN001
    try:
        return _str(v, 16).strip() or default
    except Bad:
        return default


# --- the host -------------------------------------------------------------------------------------------------------

class Seat:
    """A joined player, as the host keeps them."""

    def __init__(self, pid: int, name: str, hero: str) -> None:
        self.pid, self.name = pid, name
        self.team, self.hero = -1, hero  # what they asked for (-1: either team)
        self.idx: int | None = None  # the hero they play in the match, once their copy of the map is up
        self.ready = False
        self.mirror: net.Mirror | None = None
        self.bits = self.once = 0
        self.mf = self.ms = self.yaw = self.pitch = 0.0
        self.tp = -1  # the last spawn they have seen: older view angles are not taken
        self.seq = 0
        self.heard = time.monotonic()
        self.ev: list = []
        self.bps = 0.0  # bytes a second sent to them (measured every second)
        self._sent, self._at = 0, time.monotonic()
        self.talk = CH.Limit()  # how fast they may chat
        self.rid = ""  # FIND MATCH: their matchmaking id (net.Matchmaker)


class HostGame:
    def __init__(self, g, name: str, password: str = "", internet: bool = False, port: int | None = None,  # noqa: ANN001
                 net_host: net.Host | None = None, rid: str = "") -> None:
        self.g = g
        self.name = clean_name(name, "Host")
        self.bots = True
        # FIND MATCH hands over the Host its matchmaker opened (``net_host``) and this player's matchmaking id
        self.net = net_host if net_host is not None else net.Host(
            GAME, self.name, port=port, info={}, max_players=MAX_PLAYERS, password=password, version=NET_VERSION,
            internet=internet)
        self.rid = rid
        self.reserve: dict = {}  # after a host migration: matchmaking id -> the hero that player had (theirs again)
        self.internet = internet
        self.error = self.net.error
        self.lan = f"{net.local_ip()}:{self.net.port}"  # what friends on the same network type to join
        self.seats: dict[int, Seat] = {}
        self.m: Match | None = None
        self.bad = 0  # messages dropped for being wrong
        self.dirty = True
        self._lobby_t = 0.0
        self._lobby_sent = None
        self._acc = 0.0
        self._n = 0
        self._ends: dict = {}
        self._shots: dict = {}
        self._slow: dict = {}
        self._nid = 0
        self.chat = CH.Log()
        self.dropped = 0  # chat lines not passed on: too fast, or empty once cleaned
        self._info()

    is_host = True

    # --- chat -----------------------------------------------------------------------------------------------------
    def _team(self, seat: Seat | None) -> int:
        """The team a player talks to: the one they play in, else the one they asked for (the host: team A)."""
        if seat is None:
            return self.m.player.team if self.m is not None else 0
        if self.m is not None and seat.idx is not None:
            return self.m.actors[seat.idx].team
        return seat.team

    def _relay(self, name: str, team: int, text: str, scope: str) -> None:
        """One line to everybody it is for: a team line only to that team."""
        msg = {"t": "chat", "n": name, "tm": team, "x": text, "to": scope}
        if scope != "team" or self._team(None) == team:
            self.chat.add(name, team, text, scope)
        for s in self.seats.values():
            if scope != "team" or self._team(s) == team:
                self.net.send(s.pid, msg)

    def say(self, text: str, scope: str) -> None:
        """The host's own line."""
        text = CH.clean(text)
        if text:
            self._relay(self.name, self._team(None), text, "team" if scope == "team" else "all")

    def system(self, text: str) -> None:
        self._relay("", -1, CH.clean(text), "sys")

    # --- the lobby ------------------------------------------------------------------------------------------------
    def _info(self) -> None:
        cfg = self.g.cfg
        self.net.info = {"map": maps.MAP_INFO[cfg["map"]][0], "mode": cfg["mode"],
                         "state": "playing" if self.m is not None else "lobby"}

    def lobby(self) -> dict:
        """The game as everybody's lobby screen shows it."""
        cfg = self.g.cfg
        pl = [[0, self.name, 0, cfg["hero"], 0]]
        for s in self.seats.values():
            peer = self.net.peers.get(s.pid)
            team = s.team if s.idx is None or self.m is None else self.m.actors[s.idx].team
            pl.append([s.pid, s.name, team, s.hero, int(min((peer.ping if peer else 0.0) * 100, 99)) * 10])
        return {"t": "lobby", "st": "match" if self.m is not None else "lobby", "map": cfg["map"], "mode": cfg["mode"],
                "diff": cfg["difficulty"], "side": cfg["side"], "bots": self.bots, "pl": pl}

    def changed(self) -> None:
        """The host changed the set-up: tell everybody (soon)."""
        self.dirty = True

    def ping(self) -> float:
        return 0.0

    def people(self) -> list:
        return self.lobby()["pl"]

    # --- every frame, whatever is on screen ---------------------------------------------------------------------------
    def service(self, dt: float) -> None:
        for kind, pid, data in self.net.poll():
            if kind == "join":
                hello = data if isinstance(data, dict) else {}
                hero = hello.get("hero") if hello.get("hero") in HEROES else "flint"
                taken = {self.name.lower()} | {s.name.lower() for s in self.seats.values()}
                name = base = clean_name(hello.get("name"))
                n = 2
                while name.lower() in taken:
                    name = f"{base[:13]} {n}"
                    n += 1
                self.seats[pid] = Seat(pid, name, hero)
                self.seats[pid].rid = net.clean_rid(hello.get("mm"))
                self.dirty = True
                self.system(f"{name} joined")
                if self.m is not None:
                    self.net.send(pid, self._start_msg())
            elif kind == "leave":
                seat = self.seats.pop(pid, None)
                if seat is not None:
                    self._free(seat)
                    self.dirty = True
                    self.system(f"{seat.name} left")
            elif kind == "msg":
                seat = self.seats.get(pid)
                if seat is None:
                    continue
                try:
                    self._msg(seat, data)
                except Exception:  # noqa: BLE001 - whatever a peer sends, the host plays on
                    self.bad += 1
        self._lobby_t -= dt
        if self.dirty or self._lobby_t <= 0.0:
            self._lobby_t = 1.0
            self.dirty = False
            lob = self.lobby()
            if lob != self._lobby_sent:
                self._lobby_sent = lob
                self._info()
                self.net.broadcast(lob)
        if self.m is not None:
            self._inputs()
        else:
            self.net.flush()

    def _msg(self, seat: Seat, msg) -> None:  # noqa: ANN001
        if not isinstance(msg, dict):
            raise Bad
        t = msg.get("t")
        if t == "i":
            seq, bits = _int(msg.get("s"), 0, 1 << 40), _int(msg.get("b"), 0, 255)
            once, tp = _int(msg.get("o", 0), 0, 255), _int(msg.get("tp", -1), -1, 1 << 40)
            mf, ms = _num(msg.get("f"), -1.0, 1.0), _num(msg.get("m"), -1.0, 1.0)
            yaw, pitch = _num(msg.get("y"), -1e3, 1e3) % TAU, _num(msg.get("p"), -1.45, 1.45)
            seat.seq, seat.bits, seat.once, seat.tp = seq, bits, seat.once | once, tp
            seat.mf, seat.ms, seat.yaw, seat.pitch = mf, ms, yaw, pitch
            seat.heard = time.monotonic()
        elif t == "pick":
            team, hero = _int(msg.get("team"), -1, 1), msg.get("hero")
            if not isinstance(hero, str) or hero not in HEROES:
                raise Bad
            if hero != seat.hero and seat.talk.take():  # (limited like chat: nobody floods the others with it)
                self.system(f"{seat.name} switched to {HEROES[hero].name}")
            seat.team, seat.hero = team, hero
            self.dirty = True
            m = self.m
            if m is not None and seat.idx is not None and m.phase != "over":
                if team in (0, 1) and team != m.actors[seat.idx].team and self._room(team):
                    self._free(seat)
                    self._take(seat)
                a = m.actors[seat.idx]
                if (a.next_hero or a.hero).id != hero:
                    m.swap_hero(a, hero)
        elif t == "chat":
            text = CH.clean(msg.get("x"))
            if not text or not seat.talk.take():
                self.dropped += 1
                return
            self._relay(seat.name, self._team(seat), text, "team" if msg.get("to") == "team" else "all")
        elif t == "ready":
            if self.m is None:
                return
            seat.mirror = net.Mirror()  # (again: a joined player whose copy went wrong asks for the whole state)
            if not seat.ready:
                seat.ready = True
                self._take(seat)
                self.dirty = True
        else:
            raise Bad

    # --- the match ------------------------------------------------------------------------------------------------
    def _start_msg(self) -> dict:
        m = self.m
        return {"t": "start", "map": m.md.key, "mode": m.mode, "diff": m.difficulty, "attack": m.attack_team == 0,
                "hi": m.player.idx}  # (the host's hero: the scoreboard marks it)

    def begin(self, m: Match) -> None:
        """The host's match is built: the bots leave if they are turned off, and everybody is told to load the map."""
        self.m = m
        m.player.name = m.player.bot_name = self.name
        self._ends, self._shots, self._slow = {}, {}, {}
        self._acc, self._n = 0.0, 0
        if not self.bots:
            for a in m.actors:
                if not a.is_player:
                    m.seat_out(a)
        for s in self.seats.values():
            s.idx, s.ready, s.mirror, s.ev = None, False, None, []
            s.bits = s.once = 0
        self.dirty = True
        self.net.broadcast(self._start_msg())

    def end(self) -> None:
        """Back to the lobby, with the same people."""
        self.m = None
        for s in self.seats.values():
            s.idx, s.ready, s.mirror, s.ev = None, False, None, []
        self.dirty = True

    def close(self) -> None:
        self.net.close()

    def _room(self, team: int) -> bool:
        return any(a.team == team and not a.is_player and not a.remote for a in self.m.actors)

    def _take(self, seat: Seat) -> None:
        """Give the joined player a hero: one a bot plays (or an empty seat), on the team they asked for if it has
        room, else on the team with fewer people."""
        m = self.m
        idx = self.reserve.pop(seat.rid, None) if seat.rid else None
        if idx is not None and not m.actors[idx].is_player and not m.actors[idx].remote:
            a = m.actors[idx]  # back after a host migration: their own hero, as it was
            m.seat_human(a, seat.name)
            seat.idx, seat.tp, seat.bits, seat.once = a.idx, -1, 0, 0
            return
        humans = [1, 0]
        for s in self.seats.values():
            if s.idx is not None:
                humans[m.actors[s.idx].team] += 1
        first = seat.team if seat.team in (0, 1) else (1 if humans[1] < humans[0] else 0)
        for team in (first, 1 - first):
            free = [a for a in m.actors if a.team == team and not a.is_player and not a.remote]
            if not free:
                continue
            role = HEROES[seat.hero].role
            a = min(free, key=lambda a: (a.hero.id != seat.hero, a.hero.role != role, a.idx))
            m.seat_human(a, seat.name)
            seat.idx, seat.tp, seat.bits, seat.once = a.idx, -1, 0, 0
            if (a.next_hero or a.hero).id != seat.hero:
                m.swap_hero(a, seat.hero)
            return

    def _free(self, seat: Seat) -> None:
        m = self.m
        if m is not None and seat.idx is not None:
            a = m.actors[seat.idx]
            if self.bots:
                m.seat_bot(a)
            else:
                m.seat_out(a)
        seat.idx = None

    def _inputs(self) -> None:
        """Each joined player's controls into their hero, as a bot's brain would put them (before the match's frame)."""
        m = self.m
        now = time.monotonic()
        for s in self.seats.values():
            if s.idx is None:
                continue
            a = m.actors[s.idx]
            if not a.alive or m.phase == "over" or now - s.heard > 1.5:
                a.c = Controls()
                s.once = 0
                continue
            c = a.c
            if s.tp == a.tp:  # (older angles were sent before they saw themselves respawn)
                a.yaw, a.pitch = s.yaw, s.pitch
            b, o = s.bits, s.once
            c.mf, c.ms = s.mf, s.ms
            c.fire, c.alt = bool((b | o) & B_FIRE), bool(b & B_ALT)
            c.jump, c.reload = bool((b | o) & B_JUMP), bool((b | o) & B_RELOAD)
            keep = 0
            for flag, name, prev in EDGES:  # a press must be seen as one: a frame of "up" first if it was held
                if o & flag and getattr(a, prev):
                    setattr(c, name, False)
                    keep |= flag
                else:
                    setattr(c, name, bool((b | o) & flag))
            s.once = keep

    def after(self, dt: float) -> None:
        """After the match's frame: the events to whom they are for, and thirty times a second the state."""
        m = self.m
        if m is None:
            return
        ready = [s for s in self.seats.values() if s.ready and s.mirror is not None]
        if m.wire:
            for ev in m.wire:
                to, kind = ev[0], ev[1]
                if kind == "s":
                    out = ["s", ev[2], None if ev[3] is None else round(ev[3], 1),
                           None if ev[4] is None else round(ev[4], 1), round(ev[5], 2), ev[6]]
                elif kind == "fx":
                    out = ["fx", ev[2], [round(v, 2) for v in ev[3]], [round(v, 2) for v in ev[4]] if ev[4] else 0,
                           list(ev[5]), round(ev[6], 2), round(ev[7], 2), ev[8]]
                else:
                    out = list(ev[1:])
                for s in ready:
                    if to is not None and to != s.idx:
                        continue
                    if kind == "s" and ev[3] is not None and s.idx is not None:
                        a = m.actors[s.idx]
                        if abs(ev[3] - a.x) + abs(ev[4] - a.y) > 80.0:
                            continue  # too far to hear
                    s.ev.append(out)
        m.wire = [] if ready else None
        self._acc += dt
        state = self._acc >= 1.0 / SEND_HZ
        tree = None
        if state:
            self._acc = min(self._acc - 1.0 / SEND_HZ, 1.0 / SEND_HZ)
            self._n += 1
            if ready:
                tree = self._tree()
        now = time.monotonic()
        for s in ready:
            if tree is not None:
                msg = {"t": "s", "c": round(m.time, 3), "u": -1 if s.idx is None else s.idx, "k": s.seq}
                d = s.mirror.delta(tree)
                if d is not None:
                    msg["d"] = d
                if s.ev:
                    msg["e"], s.ev = s.ev, []
                self.net.send(s.pid, msg)
            elif s.ev:
                msg, s.ev = {"t": "e", "e": s.ev}, []
                self.net.send(s.pid, msg)
            if now - s._at >= 1.0:
                peer = self.net.peers.get(s.pid)
                if peer is not None:
                    s.bps = (peer.line.sent - s._sent) / (now - s._at)
                    s._sent, s._at = peer.line.sent, now
        self.net.flush()

    def _end(self, key, left: float) -> float:  # noqa: ANN001
        """When a timer that counts down runs out, as a time of the match: a number that stays the same while it
        counts, so it is sent once."""
        if left <= 0.0:
            self._ends.pop(key, None)
            return 0
        e = self.m.time + left
        old = self._ends.get(key)
        if old is None or abs(old - e) > 0.08:
            old = self._ends[key] = round(e, 2)
        return old

    def _tree(self) -> dict:
        m = self.m
        t = m.time
        end = self._end
        slow = self._n % 30 == 1  # once a second: the numbers nobody needs sooner
        pings = {s.idx: s for s in self.seats.values() if s.idx is not None}
        A = {}
        for a in m.actors:
            i = a.idx
            if slow or i not in self._slow:
                st = a.stats
                peer = self.net.peers.get(pings[i].pid) if i in pings else None
                self._slow[i] = ([st.elims, st.assists, st.deaths, int(st.damage), int(st.healing), st.final],
                                 int(min(peer.ping * 100, 99)) * 10 if peer else 0)
            cost = a.hero.ult.cost
            e = {"n": a.name, "h": a.hero.id, "nh": a.next_hero.id if a.next_hero is not None else "",
                 "k": (1 if a.remote or (a.is_player and a.brain is None) else 0) | (2 if a.out else 0),
                 "p": [round(a.x * 100), round(a.y * 100), round(a.z * 100), round((a.yaw % TAU) * 100),
                       round(a.pitch * 100)],
                 "v": (1 if a.alive else 0) | (2 if a.on_ground else 0) | (4 if a.firing else 0)
                 | (8 if a.protected else 0) | (16 if a.dash_t > 0.0 else 0) | (32 if a.zoom > 0.5 else 0),
                 "tp": a.tp,
                 "hp": [math.ceil(a.hp), math.ceil(a.armor), math.ceil(a.shield), math.ceil(a.overhp)],
                 "am": math.ceil(a.ammo),
                 "rs": end(("rs", i), 0.0 if a.alive else a.respawn_t), "rl": end(("rl", i), a.reload_t),
                 "mc": end(("mc", i), a.melee_cd),
                 "cd": [end(("c0", i), a.cd[0]), end(("c1", i), a.cd[1])], "cg": [a.chg[0], a.chg[1]],
                 "ul": 100 if a.ult >= cost else min(int(a.ult * 100 / max(cost, 1)), 99),
                 "fx": {k: end((k, i), v) for k, v in a.fx.items()},
                 "st": self._slow[i][0], "pg": self._slow[i][1]}
            if "slow" in a.fx:
                e["sf"] = round(a.slow_f, 2)
            if "haste" in a.fx:
                e["hm"] = round(a.haste_m, 2)
            if a.sink_store > 0.0:
                e["ss"] = int(a.sink_store)
            A[str(i)] = e
        # shots in flight: where and how they were launched, once (the joined side flies them itself)
        shots = {}
        for p in m.projectiles:
            if not p.nid:
                self._nid += 1
                p.nid = self._nid
            rec = self._shots.get(p.nid)
            if rec is not None:
                dt = t - rec[9]
                if abs(rec[2] + rec[5] * dt - p.x) + abs(rec[3] + rec[6] * dt - p.y) \
                        + abs(rec[4] + rec[7] * dt - 0.5 * rec[8] * dt * dt - p.z) > 0.7:
                    rec = None  # it is not where that launch would have it: say again
            if rec is None:
                rec = [p.kind, p.team, round(p.x, 2), round(p.y, 2), round(p.z, 2), round(p.vx, 2), round(p.vy, 2),
                       round(p.vz, 2), round(p.g, 2), round(t, 3)]
            shots[p.nid] = rec
        self._shots = shots
        walls, gadgets, zones = {}, {}, {}
        for b in m.barriers:
            if not b.nid:
                self._nid += 1
                b.nid = self._nid
            walls[str(b.nid)] = [b.team, round(b.x, 2), round(b.y, 2), round(b.z, 2), round(b.yaw, 3), b.w, b.h,
                                 max(int(b.hp), 0), int(b.max_hp), end(("b", b.nid), b.life)]
        for g in m.gadgets:
            if not g.nid:
                self._nid += 1
                g.nid = self._nid
            gadgets[str(g.nid)] = [g.kind, g.owner.idx, round(g.x, 2), round(g.y, 2), round(g.z, 2), max(int(g.hp), 0),
                                   int(g.max_hp), end(("g", g.nid), g.life - g.age), g.life, g.hit_r, g.height]
        for z in m.zones:
            if not z.nid:
                self._nid += 1
                z.nid = self._nid
            zones[str(z.nid)] = [z.kind, z.owner.idx, round(z.x, 2), round(z.y, 2), round(z.z, 2), z.r,
                                 end(("z", z.nid), z.life - z.age), z.life]
        return {"a": A, "pr": {str(k): v for k, v in shots.items()}, "ba": walls, "ga": gadgets, "zo": zones,
                "pk": [end(("pk", i), pk["t"]) for i, pk in enumerate(m.packs)], "o": self._obj()}

    def _obj(self) -> dict:
        """The objective and its clocks (the clocks as the match times they run out at)."""
        m = self.m
        end = self._end
        live = m.phase == "live"
        counting = live and m.mode != "control" and not m.overtime
        o = {"ph": PHASES.index(m.phase), "pe": end("pe", m.phase_t if m.phase in ("prep", "between") else 0.0),
             "lt": [1, round(self._live0(), 2)] if live else [0, round(m.live_t, 1)],
             "ow": m.owner, "ct": m.cap_team, "cap": round(m.cap, 2), "sc": [int(m.score[0]), int(m.score[1])],
             "wi": list(m.wins), "rd": m.round, "ot": m.overtime, "on": list(m.on_point), "co": m.contested,
             "cd": round(m.cart_d, 2), "cp": m.cp, "te": [1, end("te", m.time_left)] if counting
             else [0, round(m.time_left, 1)], "pu": m.pushers, "cm": round(m.cart_moving, 2),
             "wn": -1 if m.winner is None else m.winner,
             "at": m.attack_team, "hf": m.half, "hs": m.halves, "pp": int(m.point_phase), "cl": round(m.cap_lock, 2),
             "ar": m.area, "bd": round(m.best_d, 1), "hl": [list(h) for h in m.half_log],
             "rl": [list(r) for r in m.round_log]}
        return o

    def snapshot(self) -> dict | None:
        """FIND MATCH: the match as whoever takes over after this host leaves needs it (``net.Matchmaker`` sends it
        to every player each second, so any of them can): the map and mode, the objective with its clocks, and per
        hero who plays it (by matchmaking id), the hero, the stats and the ultimate's charge. Nothing that flies or
        stands about: the next host starts everybody at their spawn."""
        m = self.m
        if m is None:
            return None
        who = {s.idx: s.rid for s in self.seats.values() if s.idx is not None and s.rid}
        who[m.player.idx] = self.rid
        acts = []
        for a in m.actors:
            st = a.stats
            acts.append([who.get(a.idx, ""), (a.next_hero or a.hero).id, int(a.out),
                         [st.elims, st.assists, st.deaths, int(st.damage), int(st.healing), st.final],
                         round(min(a.ult / max(a.hero.ult.cost, 1), 1.0), 3), a.bot_name])
        start = self._start_msg()
        return {"map": start["map"], "mode": start["mode"], "diff": start["diff"], "attack": start["attack"],
                "mt": round(m.time, 2), "o": self._obj(), "a": acts, "b": int(self.bots)}

    def _live0(self) -> float:
        """The match time at which the round went live (steady while it is live)."""
        m = self.m
        e = m.time - m.live_t
        old = self._ends.get("l0")
        if old is None or abs(old - e) > 0.08:
            old = self._ends["l0"] = e
        return old


def restore(md, world, snap, rid: str, name: str, autopilot: bool = False) -> tuple:  # noqa: ANN001
    """FIND MATCH, the host left mid-match and this player hosts now: the match again on ``md`` / ``world`` (the map
    already built here) from the last ``HostGame.snapshot`` it sent. That came over the network: every field is
    checked, and ``Bad`` (or another ValueError) is raised when it does not fit. Every hero starts at their spawn.
    Gives ``(match, {matchmaking id: hero index})``: the other players' heroes, theirs again when they are back."""
    if not isinstance(snap, dict) or snap.get("map") != md.key or snap.get("mode") != md.mode:
        raise Bad
    diff = snap.get("diff") if snap.get("diff") in DIFFICULTIES else DIFFICULTIES[0]
    m = Match(md, world, md.mode, "flint", diff, bool(snap.get("attack")), None, autopilot, online=True)
    acts = _list(snap.get("a"), len(m.actors))
    m.time = _num(snap.get("mt"), 0, 1e7)
    MirrorMatch._objective(m, snap.get("o"))  # (the same checks a joined player's copy makes)
    m.phase_t = max(m.t_phase - m.time, 0.0)
    m.live_t = max(m.time - m.t_live, 0.0) if m.live_on else m.t_live
    m.time_left = max(m.t_left - m.time, 0.0) if m.left_on else m.t_left
    reserve, me = {}, None
    for a, e in zip(m.actors, acts, strict=True):
        e = _list(e, 6) if isinstance(e, list) and len(e) == 6 else _list(e, 5) + [None]  # (5: no bot names yet)
        who, hid = net.clean_rid(e[0]), e[1]
        if not isinstance(hid, str) or hid not in HEROES:
            raise Bad
        if hid != a.hero.id:
            a.set_hero(HEROES[hid])
        st = [_num(c, 0, 1e7) for c in _list(e[3], 6)]
        s = a.stats
        s.elims, s.assists, s.deaths, s.damage, s.healing, s.final = int(st[0]), int(st[1]), int(st[2]), st[3], st[4], \
            int(st[5])
        a.ult = a.hero.ult.cost * _num(e[4], 0, 1)
        if e[5] in BOT_NAMES:
            a.bot_name = e[5]
        if who and who == rid:
            me = a
        elif who:
            reserve[who] = a.idx
        if e[2] and who != rid:
            m.seat_out(a)  # (the bots were turned off)
    if me is None:
        raise Bad
    taken: set = set()
    for a in m.actors:  # a bot keeps its name; a seat whose name was a player's ("YOU", the old host's) gets a free one
        if a.bot_name not in BOT_NAMES or a.bot_name in taken:
            a.bot_name = next(n for n in BOT_NAMES if n not in taken and all(b.bot_name != n for b in m.actors))
        taken.add(a.bot_name)
        if not a.is_player:
            a.name = a.bot_name
    if me is not m.player:  # this player's own hero becomes the one played here; a bot takes the first one
        old, ult = m.player, me.ult
        old.is_player = False
        m.seat_bot(old)
        if autopilot:
            m.seat_bot(me)
        else:
            m.seat_human(me, name, remote=False)
        me.is_player, me.ult = True, ult
        m.player = me
    me.name = name
    m.lists()
    for a in m.actors:
        if not a.out:
            m.spawn(a)
    return m, reserve


# --- a joined player ------------------------------------------------------------------------------------------------

class MirrorMatch(Match):
    """The host's match as a joined player has it: drawn like any match, never the judge of anything."""

    def __init__(self, md, world, mode: str, difficulty: str, attack: bool) -> None:  # noqa: ANN001
        super().__init__(md, world, mode, "flint", difficulty, attack, 1, online=True)
        for a in self.actors:
            a.brain, a.is_player, a.alive = None, False, False
            a.death_t = 99.0
            a.fx_end = {}
            a.t_rs = a.t_rl = a.t_mc = 0.0
            a.t_cd = [0.0, 0.0]
            a.frm = a.to = (a.x, a.y, a.z, a.yaw, a.pitch)
            a.lerp = 1.0
            a.human, a.ping, a.dash, a.tp = False, 0, False, -1
        self.sounds.clear()
        self.banners.clear()
        self.you = -1  # which hero is the player's (the host says)
        self.auth = (0.0, 0.0, 0.0)  # where the host has the player's hero
        self.hist: dict = {}  # the number of a controls message -> where the hero was when it was sent
        self.seen_tp = -1
        self.gap = 1.0 / SEND_HZ  # seconds between the host's states, as they come
        self._got = 0.0
        self.auto = None  # tests: a bot's brain plays the player's hero from here
        # the player's own shots, shown at once (see _predict)
        self.p_cd = self.p_bt = 0.0
        self.p_burst = 0
        self.p_echo = self.p_hit = -1.0  # until when the host's word of the same shot / hit is not played again
        self.predicted = 0  # rounds shown before the host said so
        self.p_tick = self.p_spray = 0.0  # a stream weapon: until its next sound, its next tracer
        self._prng = random.Random(5)  # where in its cone a predicted tracer goes (only looked at)
        self._shots: dict = {}
        self._walls: dict = {}
        self._gadgets: dict = {}
        self._zones: dict = {}
        self.t_phase = self.t_live = self.t_left = 0.0
        self.live_on = self.left_on = False
        self.t_packs = [0.0] * len(self.packs)
        self.has_state = False

    # --- what the host sent ---------------------------------------------------------------------------------------
    def apply(self, tree: dict, you: int, host_time: float, ack: int) -> None:
        """The whole state tree, after a change. Raises ``Bad`` (or anything else) when it is not a state."""
        if abs(host_time - self.time) > 0.25 or not self.has_state:
            self.time = host_time
        else:
            self.time += (host_time - self.time) * 0.1
        now = time.perf_counter()
        if self.has_state:
            self.gap += (min(max(now - self._got, 0.01), 0.25) - self.gap) * 0.15
        self._got = now
        you = _int(you, -1, len(self.actors) - 1)
        if you != self.you:
            self.player.is_player = False
            self.you = you
            self.player = self.actors[max(you, 0)]
            self.player.is_player = you >= 0
            self.hist.clear()
        acts = tree.get("a")
        if not isinstance(acts, dict):
            raise Bad
        relist = False
        for a in self.actors:
            relist |= self._actor(a, acts.get(str(a.idx)), ack)
        if relist:
            self.lists()
        self._objective(tree.get("o"))
        owner0, owner1 = self.actors[0], self.actors[len(self.actors) // 2]
        t = self.time

        def sync(src, have: dict, make, limit: int = 64):  # noqa: ANN001, ANN202
            if not isinstance(src, dict):
                raise Bad
            out = {}
            for k, rec in list(src.items())[:limit]:
                obj = have.get(k)
                try:
                    out[k] = make(obj, rec)
                except (Bad, TypeError, ValueError, IndexError):
                    continue
            return out

        def shot(obj, r):  # noqa: ANN001, ANN202
            r = _list(r, 10)
            if r[0] not in SHOT_KINDS:
                raise Bad
            rec = (r[0], _int(r[1], 0, 1), *(_num(v, -1e4, 1e4) for v in r[2:9]), _num(r[9], 0, 1e7))
            if obj is None:
                obj = Projectile(owner1 if rec[1] else owner0, rec[0], rec[2:5], rec[5:8], rec[8], 0.0)
            obj.launch = rec
            return obj

        def wall(obj, r):  # noqa: ANN001, ANN202
            r = _list(r, 10)
            team, hp = _int(r[0], 0, 1), _num(r[7], 0, 1e5)
            if obj is None:
                obj = Barrier(owner1 if team else owner0, _num(r[1], -1e4, 1e4), _num(r[2], -1e4, 1e4),
                              _num(r[3], -1e4, 1e4), _num(r[4], -100, 100), _num(r[5], 0.1, 40), _num(r[6], 0.1, 40),
                              max(_num(r[8], 1, 1e5), 1.0), 1.0)
            elif hp < obj.hp - 0.5:
                obj.flash = 0.12
            obj.hp, obj.t_end = hp, _num(r[9], 0, 1e7)
            return obj

        def gadget(obj, r):  # noqa: ANN001, ANN202
            r = _list(r, 11)
            if r[0] not in GADGET_KINDS:
                raise Bad
            hp = _num(r[5], 0, 1e5)
            if obj is None:
                obj = Gadget(self.actors[_int(r[1], 0, len(self.actors) - 1)], r[0], _num(r[2], -1e4, 1e4),
                             _num(r[3], -1e4, 1e4), _num(r[4], -1e4, 1e4), max(_num(r[6], 1, 1e5), 1.0),
                             _num(r[8], 0.1, 1e4), _num(r[9], 0.05, 5), _num(r[10], 0.05, 10))
            elif hp < obj.hp - 0.5:
                obj.flash = 0.12
            obj.hp, obj.t_end = hp, _num(r[7], 0, 1e7)
            return obj

        def zone(obj, r):  # noqa: ANN001, ANN202
            r = _list(r, 8)
            if obj is None:
                obj = Zone(self.actors[_int(r[1], 0, len(self.actors) - 1)], _str(r[0], 12), _num(r[2], -1e4, 1e4),
                           _num(r[3], -1e4, 1e4), _num(r[4], -1e4, 1e4), _num(r[5], 0.1, 60), _num(r[7], 0.1, 1e4))
            obj.t_end = _num(r[6], 0, 1e7)
            return obj

        self._shots = sync(tree.get("pr"), self._shots, shot, 200)
        self._walls = sync(tree.get("ba"), self._walls, wall)
        self._gadgets = sync(tree.get("ga"), self._gadgets, gadget)
        self._zones = sync(tree.get("zo"), self._zones, zone)
        self.projectiles = list(self._shots.values())
        self.barriers = list(self._walls.values())
        self.gadgets = list(self._gadgets.values())
        self.zones = list(self._zones.values())
        pk = tree.get("pk")
        if isinstance(pk, list) and len(pk) == len(self.packs):
            self.t_packs = [_num(v, 0, 1e7) for v in pk]
        self.has_state = True
        self._timers(t)

    def _actor(self, a, e, ack: int) -> bool:  # noqa: ANN001
        """One hero of the state; True when the teams' lists must be made again."""
        if not isinstance(e, dict):
            raise Bad
        me = a is self.player and self.you >= 0
        hid = e.get("h")
        if isinstance(hid, str) and hid in HEROES and hid != a.hero.id:
            a.set_hero(HEROES[hid])
            a.fx_end = {}
        nh = e.get("nh")
        a.next_hero = HEROES[nh] if isinstance(nh, str) and nh in HEROES else None
        a.name = _str(e.get("n"), 24)
        k = _int(e.get("k"), 0, 3)
        a.human = bool(k & 1)
        relist = bool(k & 2) != a.out
        a.out = bool(k & 2)
        x, y, z, yaw, pitch = (_num(v, -1e6, 1e6) / 100.0 for v in _list(e.get("p"), 5))
        pitch = min(max(pitch, -1.5), 1.5)
        v = _int(e.get("v"), 0, 63)
        alive, tp = bool(v & 1), _int(e.get("tp"), 0, 1 << 40)
        hp, armor, shield, over = (_num(c, 0, 1e5) for c in _list(e.get("hp"), 4))
        if a.alive and alive:
            if hp + armor + shield + over < a.total - 0.5:
                a.hurt_t, a.flash = self.time, 0.14
            if hp + armor > a.hp + a.armor + 0.5:
                a.healed_t = self.time
        a.hp, a.armor, a.shield, a.overhp = hp, armor, shield, over
        if a.alive and not alive:
            a.death_t = 0.0
            a.fx_end = {}
            if me:
                a.hurt_dirs.clear()
        moved = tp != a.tp or (alive and not a.alive)
        a.alive, a.tp = alive, tp
        a.ammo = _num(e.get("am"), 0, 9999)
        a.t_rs, a.t_rl, a.t_mc = _num(e.get("rs"), 0, 1e7), _num(e.get("rl"), 0, 1e7), _num(e.get("mc"), 0, 1e7)
        a.t_cd = [_num(c, 0, 1e7) for c in _list(e.get("cd"), 2)]
        a.chg = [_int(c, 0, 9) for c in _list(e.get("cg"), 2)]
        a.ult = a.hero.ult.cost * _int(e.get("ul"), 0, 100) / 100.0
        fx = e.get("fx")
        if not isinstance(fx, dict):
            raise Bad
        a.fx_end = {str(key)[:12]: _num(val, 0, 1e7) for key, val in list(fx.items())[:16]}
        a.slow_f, a.haste_m = _num(e.get("sf", 1.0), 0.05, 1.0), _num(e.get("hm", 1.0), 1.0, 3.0)
        a.sink_store = _num(e.get("ss", 0), 0, 1e5)
        st = [_num(c, 0, 1e7) for c in _list(e.get("st"), 6)]
        s = a.stats
        s.elims, s.assists, s.deaths, s.damage, s.healing, s.final = int(st[0]), int(st[1]), int(st[2]), st[3], st[4], \
            int(st[5])
        a.ping = _int(e.get("pg", 0), 0, 9999)
        a.protected, a.dash, a.firing = bool(v & 8), bool(v & 16), bool(v & 4)
        if not me:
            a.on_ground, a.zoom = bool(v & 2), (1.0 if v & 32 else 0.0)
            if moved or abs(x - a.x) + abs(y - a.y) > 8.0:
                a.x, a.y, a.z, a.yaw, a.pitch = x, y, z, yaw, pitch
                a.view_z = z
                a.frm = a.to = (x, y, z, yaw, pitch)
                a.lerp = 1.0
            else:
                a.frm, a.to, a.lerp = (a.x, a.y, a.z, a.yaw, a.pitch), (x, y, z, yaw, pitch), 0.0
            return relist
        self.auth = (x, y, z)
        if moved:  # a spawn: the one time the host says where the player looks
            a.x, a.y, a.z, a.yaw, a.pitch = x, y, z, yaw, pitch
            a.view_z = z
            a.vx = a.vy = a.vz = 0.0
            a.on_ground = True
            self.hist.clear()
            self.seen_tp = tp
            return relist
        self.seen_tp = tp
        h = self.hist.get(ack)
        for key in [key for key in self.hist if key < ack]:
            del self.hist[key]
        if h is None:
            if abs(x - a.x) + abs(y - a.y) + abs(z - a.z) > 4.0:
                a.x, a.y, a.z, a.view_z = x, y, z, z
            return relist
        ex, ey, ez = x - h[0], y - h[1], z - h[2]
        d = math.sqrt(ex * ex + ey * ey + ez * ez)
        if d > 3.5:  # far off (thrown, pushed, a wall the host has and we do not): be where the host says
            a.x, a.y, a.z = x, y, z
            a.vz = 0.0
            self.hist.clear()
            return relist
        band = 0.06 + 0.24 * min(math.hypot(a.vx, a.vy) / 5.5, 1.0)
        if d > band:  # softly: a third of what is over the slack, each state
            k = (d - band) / d * 0.35
            cx, cy, cz = ex * k, ey * k, ez * k
            a.x, a.y, a.z = a.x + cx, a.y + cy, a.z + cz
            for rec in self.hist.values():
                rec[0] += cx
                rec[1] += cy
                rec[2] += cz
        return relist

    def _objective(self, o) -> None:  # noqa: ANN001
        if not isinstance(o, dict):
            raise Bad
        phase = PHASES[_int(o.get("ph"), 0, 3)]
        cp = _int(o.get("cp"), 0, max(len(self.md.checkpoints) - 1, 0))
        at, pp = _int(o.get("at"), 0, 1), bool(o.get("pp")) and self.mode == "hybrid"
        ar = _int(o.get("ar"), -1, len(self.areas) - 1)
        if ar >= 0 and ar != self.area:  # control: this round's point is somewhere else
            self.set_area(ar)
            self.t_packs = [0.0] * len(self.packs)  # (that section's own packs)
            self._set_rooms()
        if phase != self.phase or cp != self.cp or at != self.attack_team or pp != self.point_phase:
            if phase == "over" and self.phase != "over":
                self.over_t = 0.0
            self.phase, self.cp, self.attack_team, self.point_phase = phase, cp, at, pp
            self._set_rooms()
        self.half, self.halves = _int(o.get("hf"), 1, 2), _int(o.get("hs"), 1, 2)
        self.cap_lock, self.best_d = _num(o.get("cl"), 0, 1), _num(o.get("bd"), 0, 1e5)
        rl = o.get("rl")
        self.round_log = [[_int(r[0], 0, max(len(self.areas) - 1, 0)), _int(r[1], 0, 1)]
                          for r in (rl if isinstance(rl, list) else [])[:5] if isinstance(r, list) and len(r) == 2]
        hl = o.get("hl")
        self.half_log = [[_int(h[0], 0, 1), bool(h[1]), _num(h[2], 0, 1e5), _num(h[3], 0, 1e5)]
                         for h in (hl if isinstance(hl, list) else [])[:2] if isinstance(h, list) and len(h) == 4]
        self.t_phase = _num(o.get("pe"), 0, 1e7)
        lt, te = _list(o.get("lt"), 2), _list(o.get("te"), 2)
        self.live_on, self.t_live = bool(lt[0]), _num(lt[1], -1e7, 1e7)
        self.left_on, self.t_left = bool(te[0]), _num(te[1], 0, 1e7)
        self.owner, self.cap_team = _int(o.get("ow"), -1, 1), _int(o.get("ct"), -1, 1)
        self.cap = _num(o.get("cap"), 0, 1)
        self.score = [_num(c, 0, 100) for c in _list(o.get("sc"), 2)]
        self.wins = [_int(c, 0, 99) for c in _list(o.get("wi"), 2)]
        self.round = _int(o.get("rd"), 1, 99)
        self.overtime, self.contested = bool(o.get("ot")), bool(o.get("co"))
        self.on_point = [_int(c, 0, 10) for c in _list(o.get("on"), 2)]
        self.cart_d = _num(o.get("cd"), 0, max(self.cart_len, 0.0))
        self.pushers, self.cart_moving = _int(o.get("pu"), 0, 10), _num(o.get("cm"), -20, 20)
        wn = _int(o.get("wn"), -1, 1)
        self.winner = None if wn < 0 else wn

    def _timers(self, t: float) -> None:
        """Everything that counts down, from the times it ends at."""
        self.phase_t = max(self.t_phase - t, 0.0)
        self.live_t = max(t - self.t_live, 0.0) if self.live_on else self.t_live
        self.time_left = max(self.t_left - t, 0.0) if self.left_on else self.t_left
        for a in self.actors:
            a.fx = {k: e - t for k, e in a.fx_end.items() if e > t}
            a.respawn_t, a.reload_t, a.melee_cd = max(a.t_rs - t, 0.0), max(a.t_rl - t, 0.0), max(a.t_mc - t, 0.0)
            a.cd = [max(a.t_cd[0] - t, 0.0), max(a.t_cd[1] - t, 0.0)]
        for p in self.projectiles:
            r = p.launch
            p.age = age = max(t - r[9], 0.0)
            p.x, p.y, p.z = r[2] + r[5] * age, r[3] + r[6] * age, r[4] + r[7] * age - 0.5 * r[8] * age * age
            p.vz = r[7] - r[8] * age
        for b in self.barriers:
            b.life = max(b.t_end - t, 0.01)
        for g in self.gadgets:
            g.age = max(g.life - max(g.t_end - t, 0.0), 0.0)
        for z in self.zones:
            z.age = max(z.life - max(z.t_end - t, 0.0), 0.0)
        for pk, e in zip(self.packs, self.t_packs, strict=True):
            pk["t"] = max(e - t, 0.0)

    def event(self, ev) -> None:  # noqa: ANN001
        """One of the host's one-shot things. Raises on anything that is not one."""
        if not isinstance(ev, list) or not ev:
            raise Bad
        kind = ev[0]
        me = self.player
        n = len(self.actors)
        if kind == "s":
            name, vol, who = _str(_list(ev, 6)[1], 24), _num(ev[4], 0, 1.5), _int(ev[5], -1, n - 1)
            x = None if ev[2] is None else _num(ev[2], -1e4, 1e4)
            y = None if ev[3] is None else _num(ev[3], -1e4, 1e4)
            if who >= 0:
                a = self.actors[who]
                if name == a.hero.weapon.sound and a.hero.weapon.kind == "cone" and who == self.you:
                    return  # our own stream: heard from the trigger (see _predict)
                if name == a.hero.weapon.sound and a.hero.weapon.kind != "cone":
                    if who == self.you and self.time < self.p_echo:
                        return  # our own round: heard when the trigger was pulled
                    a.kick = 1.0
                if a is me:
                    vol = min(vol * 1.33, 1.0)
            self.sounds.append((name, x, None if x is None else y, vol))
        elif kind == "fx":
            fk = _list(ev, 8)[1]
            if fk not in FX_KINDS:
                raise Bad
            who = _int(ev[7], -1, n - 1)
            if fk == "tracer" and who == self.you and self.time < self.p_echo:
                return  # our own round: drawn when the trigger was pulled
            if len(self.fx) < 220:
                self.fx.append(Fx("ptracer" if fk == "tracer" and who == self.you else fk, _vec(ev[2]),
                                  _vec(ev[3]) if ev[3] else None, _rgb(ev[4]), _num(ev[5], 0.01, 6), _num(ev[6], 0, 40)))
        elif kind == "an":
            a = self.actors[_int(_list(ev, 3)[1], 0, n - 1)]
            if ev[2] == "c":
                a.cast_anim = 1.0
            elif ev[2] == "m":
                a.melee_anim = 0.3
        elif kind == "banner":
            _list(ev, 5)
            self.banners.append([_str(ev[1], 48), _str(ev[2], 64), _rgb(ev[3]), _num(ev[4], 0.2, 12),
                                 _num(ev[4], 0.2, 12)])
            del self.banners[:-3]
        elif kind == "feed":
            e = _list(ev, 2)[1]
            if not isinstance(e, dict):
                raise Bad
            self.feed.append({"k": _str(e.get("k"), 24), "kt": _int(e.get("kt"), -1, 1), "kh": _str(e.get("kh"), 16),
                              "v": _str(e.get("v"), 24), "vt": _int(e.get("vt"), 0, 1), "vh": _str(e.get("vh"), 16),
                              "how": _str(e.get("how"), 32), "head": bool(e.get("head")), "t": self.time})
            del self.feed[:-6]
        elif kind == "hit":
            # (the host confirms: the marker again, the sound only when it was not already played on our own word)
            self.note("hit", bool(_list(ev, 3)[1]), 0.0 if self.time < self.p_hit else _num(ev[2], 0, 1.5))
        elif kind == "hurt":
            self.note("hurt", _num(_list(ev, 3)[1], -10, 10), bool(ev[2]))
        elif kind in ("healed", "kill"):
            self.note(kind)
        elif kind == "text":
            self.note("text", _str(_list(ev, 3)[1], 48), _num(ev[2], 0.2, 10))
        elif kind == "snd":
            self.note("snd", _str(_list(ev, 3)[1], 24), _num(ev[2], 0, 1.5))
        elif kind == "sided":
            _list(ev, 5)

            def ban(b):  # noqa: ANN001, ANN202
                if not b:
                    return None
                _list(b, 4)
                return _str(b[0], 48), _str(b[1], 64), _rgb(b[2]), _num(b[3], 0.2, 12)

            snd = _list(ev[4], 2)
            self.note("sided", _int(ev[1], 0, 1), ban(ev[2]), ban(ev[3]), (_str(snd[0], 24), _str(snd[1], 24)))
        elif kind == "call":
            self.note("call", _int(_list(ev, 3)[1], 0, 1), _str(ev[2], 48))
        else:
            raise Bad

    # --- every frame ----------------------------------------------------------------------------------------------
    def update(self, dt: float) -> None:
        self.time += dt
        self._fade(dt)
        for f in self.fx:
            f.t += dt
        self.fx = [f for f in self.fx if f.t < f.life]
        for b in self.barriers:
            b.flash = max(b.flash - dt, 0.0)
        for g in self.gadgets:
            g.flash = max(g.flash - dt, 0.0)
        if not self.has_state:
            return
        if self.phase == "over":
            self.over_t += dt
        elif self.cart_moving and self.mode != "control" and not self.point_phase:  # the cart rolls on between states
            self.cart_d = min(max(self.cart_d + self.cart_moving * dt, 0.0), self.cart_len)
        self._timers(self.time)
        me = self.player if self.you >= 0 else None
        rate = dt / max(self.gap, 0.01)
        for a in self.actors:
            if a.out:
                continue
            if not a.alive:
                a.death_t += dt
            if a is me:
                self._own(a, dt)
            else:
                a.lerp = min(a.lerp + rate, 1.0)
                k, f, to = a.lerp, a.frm, a.to
                a.x, a.y, a.z = f[0] + (to[0] - f[0]) * k, f[1] + (to[1] - f[1]) * k, f[2] + (to[2] - f[2]) * k
                a.yaw = f[3] + ((to[3] - f[3] + math.pi) % TAU - math.pi) * k
                a.pitch = f[4] + (to[4] - f[4]) * k
                if k < 1.0 and a.alive:
                    a.vx, a.vy = (to[0] - f[0]) / self.gap, (to[1] - f[1]) / self.gap
                else:
                    a.vx = a.vy = 0.0
            if a.alive:
                self._looks(a, dt)

    def _own(self, a, dt: float) -> None:  # noqa: ANN001
        """The player's own hero: moved here and now by the match's own movement code (the host does the same with
        the controls it is sent, and ``_actor`` pulls the two together)."""
        x, y, z = self.auth
        if not a.alive or self.phase == "over" or a.dash:
            k = min(dt * 20.0, 1.0)  # dead, or thrown along by an ability: where the host says
            a.x, a.y, a.z = a.x + (x - a.x) * k, a.y + (y - a.y) * k, a.z + (z - a.z) * k
            a.vx = a.vy = a.vz = 0.0
            self.hist.clear()
            return
        if self.auto is not None:
            self.auto.update(self, dt)
        fx = a.fx
        frozen = "stun" in fx or "windup" in fx
        want = 1.0 if (a.c.alt and a.hero.id == "flint" and not frozen) else 0.0
        a.zoom += (want - a.zoom) * min(dt * 14.0, 1.0)
        self._move(a, dt, frozen)
        self._predict(a, dt, frozen)

    def _predict(self, a, dt: float, frozen: bool) -> None:  # noqa: ANN001
        """The player's own shots, seen and heard the moment the trigger is pulled, not a ping later: the sound, the
        kick, and for a hit-scan weapon the tracer and the hit marker. The host still decides what was hit (its
        hit event confirms the marker); its own word of the same round is then not played a second time."""
        w = a.hero.weapon
        fx = a.fx
        if w.kind == "cone":
            # a stream. The host's word that we are firing comes a ping late, so the trigger decides here: the stream
            # is drawn at once (and stops at once), its sound comes at the host's beat, and every tenth of a second
            # (the host's damage tick) a tracer goes out somewhere inside the weapon's cone, with the hit marker when
            # an enemy stands in it. The host still decides the damage; its hit notes then stay silent.
            on = a.c.fire and not frozen and a.alive and self.phase in ("prep", "live") and "bulldoze" not in fx \
                and a.reload_t <= 0.0 and a.ammo > 0.0
            a.firing = on
            if not on:
                self.p_tick = self.p_spray = 0.0
                return
            self.p_tick -= dt
            if self.p_tick <= 0.0:
                self.p_tick = 0.22
                self.predicted += 1
                self.sounds.append((w.sound, None, None, 0.9))
            self.p_spray -= dt
            if self.p_spray <= 0.0:
                self.p_spray += 0.1
                self._cone_shown(a, w)
            return
        rate = 1.5 if "rush" in fx else (1.6 if "deadline" in fx else 1.0)
        self.p_cd -= dt
        rounds = 0
        if self.p_burst > 0:
            self.p_bt -= dt * rate
            while self.p_burst > 0 and self.p_bt <= 0.0:
                self.p_burst -= 1
                self.p_bt += w.burst_gap
                rounds += 1
        elif a.c.fire and not frozen and self.phase in ("prep", "live") and "bulldoze" not in fx \
                and self.p_cd <= 0.0 and a.reload_t <= 0.0 and a.ammo > 0.0:
            self.p_cd = 1.0 / (w.rate * rate)
            rounds = 1
            if w.burst > 1:
                self.p_burst, self.p_bt = w.burst - 1, w.burst_gap
        for _ in range(rounds):
            self.predicted += 1
            self.p_echo = self.time + 0.6
            a.kick = 1.0
            self.sounds.append((w.sound, None, None, 1.0))
            if w.kind != "hitscan":
                continue
            dx, dy, dz = a.aim()
            ox, oy, oz = a.eye_pos()
            d = self.world.raycast(ox, oy, oz, dx, dy, dz, w.rng)
            for b in self.barriers:
                if b.team != a.team:
                    t = b.ray(ox, oy, oz, dx, dy, dz, d)
                    if t is not None:
                        d = t
            hit = None
            for t in self.actors:
                if t is a or not t.alive or t.out or t.team == a.team or t.protected:
                    continue
                res = self.ray_body(t, ox, oy, oz, dx, dy, dz, d)
                if res is not None:
                    d, hit = res
            if hit is not None and self.phase == "live":
                self.hit_t, self.hit_head = 0.2, hit
                self.sounds.append(("hit_head" if hit else "hit", None, None, 1.0))
                self.p_hit = self.time + 0.35
            if len(self.fx) < 220:
                self.fx.append(Fx("ptracer", self.muzzle(a), (ox + dx * d, oy + dy * d, oz + dz * d),
                                  (255, 255, 255) if "deadline" in fx else w.tracer, 0.09,
                                  0.05 if w.dmg < 20 else 0.08))


    def _cone_shown(self, a, w) -> None:  # noqa: ANN001
        """One predicted tick of a stream weapon: a tracer inside its cone, the hit marker if it touches an enemy."""
        dx, dy, dz = a.aim()
        ox, oy, oz = a.eye_pos()
        # a direction inside the cone, even over its disc: two unit vectors across the aim
        ux, uy = (-dy, dx) if abs(dz) < 0.99 else (1.0, 0.0)
        n = math.hypot(ux, uy)
        ux, uy = ux / n, uy / n
        vx, vy, vz = dy * 0.0 - dz * uy, dz * ux - dx * 0.0, dx * uy - dy * ux
        r = math.tan(math.radians(w.cone)) * math.sqrt(self._prng.random())
        q = self._prng.random() * math.tau
        sx, sy, sz = dx + (ux * math.cos(q) + vx * math.sin(q)) * r, dy + (uy * math.cos(q) + vy * math.sin(q)) * r, \
            dz + vz * math.sin(q) * r
        n = math.sqrt(sx * sx + sy * sy + sz * sz)
        sx, sy, sz = sx / n, sy / n, sz / n
        d = self.world.raycast(ox, oy, oz, sx, sy, sz, w.rng)
        if len(self.fx) < 220:
            self.fx.append(Fx("ptracer", self.muzzle(a), (ox + sx * d, oy + sy * d, oz + sz * d), w.tracer, 0.12, 0.04))
        if self.phase != "live":
            return
        for t in self.actors:  # (the host's own test, sim._cone_tick)
            if t is a or not t.alive or t.out or t.team == a.team or t.protected:
                continue
            tx, ty, tz = t.chest()
            wx, wy, wz = tx - ox, ty - oy, tz - oz
            dist = math.sqrt(wx * wx + wy * wy + wz * wz)
            if dist > w.rng + t.hit_r:
                continue
            if dist > 0.3 and (wx * dx + wy * dy + wz * dz) / dist < math.cos(math.radians(w.cone)
                                                                              + math.atan2(t.hit_r, dist)):
                continue
            if not self.visible(a, t):
                continue
            if any(b.team != a.team and b.ray(ox, oy, oz, wx / dist, wy / dist, wz / dist, dist) is not None
                   for b in self.barriers):
                continue
            self.hit_t, self.hit_head = 0.2, False
            self.sounds.append(("hit", None, None, 0.6))
            self.p_hit = self.time + 0.35
            return


class JoinGame:
    """A joined player's line to the host."""

    is_host = False

    def __init__(self, g, address: str, name: str, password: str = "", net_client: net.Client | None = None) -> None:  # noqa: ANN001
        self.g = g
        self.address = address
        self.hero = g.cfg["hero"]
        self.team = -1
        # FIND MATCH hands over the Client its matchmaker joined with (``net_client``)
        self.net = net_client if net_client is not None else net.Client(
            address, GAME, clean_name(name), password=password, version=NET_VERSION, hello={"hero": self.hero})
        self.host_idx = 0  # the host's hero (the scoreboard marks it)
        self.info: dict | None = None  # the lobby, as the host last described it
        self.start: dict | None = None  # the match to load
        self.m: MirrorMatch | None = None
        self.tree: dict | None = None
        self.bad = 0  # messages dropped for being wrong
        self.why = ""
        self.seq = 0
        self._bits = -1
        self._press = 0
        self._send_t = 0.0
        self._resync = 0.0
        self.bps = 0.0  # bytes a second from the host
        self._rx, self._at = 0, time.monotonic()
        self.chat = CH.Log()

    @property
    def state(self) -> str:
        return self.net.state

    @property
    def error(self) -> str:
        return self.net.error

    def ping(self) -> float:
        return self.net.ping

    def people(self) -> list:
        return self.info["pl"] if self.info else []

    def close(self) -> None:
        self.net.close()

    def say(self, text: str, scope: str) -> None:
        """A chat line to the host, who passes it on (to us too: we show it when it comes back)."""
        text = CH.clean(text)
        if text:
            self.net.send({"t": "chat", "x": text, "to": "team" if scope == "team" else "all"})

    def pick(self, team: int, hero: str) -> None:
        self.team, self.hero = team, hero
        self.net.send({"t": "pick", "team": team, "hero": hero})

    def service(self, dt: float) -> None:
        for msg in self.net.poll():
            try:
                self._msg(msg)
            except Exception as exc:  # noqa: BLE001 - whatever the host sends, the game goes on
                self.bad += 1
                self.why = repr(exc)
                if isinstance(msg, dict) and msg.get("t") == "s" and self.m is not None \
                        and time.monotonic() > self._resync:
                    self._resync = time.monotonic() + 1.0
                    self.tree = None
                    self.net.send({"t": "ready"})  # our copy may be wrong now: the whole state again, please
        now = time.monotonic()
        line = self.net._line
        if line is not None and now - self._at >= 1.0:
            self.bps = (line.received - self._rx) / (now - self._at)
            self._rx, self._at = line.received, now

    def _msg(self, msg) -> None:  # noqa: ANN001
        if not isinstance(msg, dict):
            raise Bad
        t = msg.get("t")
        if t == "s":
            m = self.m
            if m is None:
                return
            d = msg.get("d")
            if d is not None:
                if isinstance(d, dict) and "=" in d:
                    self.tree = d["="]
                elif self.tree is None:
                    return  # (the whole state has been asked for again)
                else:
                    self.tree = net.patch(self.tree, d)
            if not isinstance(self.tree, dict):
                raise Bad
            m.apply(self.tree, msg.get("u"), _num(msg.get("c"), 0, 1e7), _int(msg.get("k"), 0, 1 << 40))
            self._events(msg.get("e"))
        elif t == "e":
            if self.m is not None:
                self._events(msg.get("e"))
        elif t == "lobby":
            pl = []
            if not isinstance(msg.get("pl"), list):
                raise Bad
            for rec in msg["pl"][:MAX_PLAYERS]:
                _list(rec, 5)
                hero = rec[3] if isinstance(rec[3], str) and rec[3] in HEROES else HERO_ORDER[0]
                pl.append([_int(rec[0], 0, 1 << 30), clean_name(rec[1]), _int(rec[2], -1, 1), hero,
                           _int(rec[4], 0, 9999)])
            key, mode = msg.get("map"), msg.get("mode")
            if not isinstance(key, str) or key not in maps.MAPS or mode not in MODES:
                raise Bad
            self.info = {"st": "match" if msg.get("st") == "match" else "lobby", "map": key, "mode": mode,
                         "diff": msg.get("diff") if msg.get("diff") in DIFFICULTIES else DIFFICULTIES[0],
                         "side": "defend" if msg.get("side") == "defend" else "attack", "bots": bool(msg.get("bots")),
                         "pl": pl}
            if self.info["st"] == "lobby" and (self.m is not None or self.start is not None):
                self.m = self.start = self.tree = None
                self.g.online_to_lobby()
        elif t == "start":
            key, mode = msg.get("map"), msg.get("mode")
            if not isinstance(key, str) or key not in maps.MAPS or maps.MAP_INFO[key][1] != mode:
                raise Bad
            self.start = {"map": key, "mode": mode, "attack": bool(msg.get("attack")),
                          "diff": msg.get("diff") if msg.get("diff") in DIFFICULTIES else DIFFICULTIES[0]}
            hi = msg.get("hi", 0)  # (missing from older hosts: theirs is the first)
            self.host_idx = hi if type(hi) is int and 0 <= hi < 64 else 0
            self.m = self.tree = None
            self.g.online_load()
        elif t == "chat":
            text, scope = CH.clean(msg.get("x")), msg.get("to")
            if not text or scope not in CH.SCOPES:
                raise Bad
            self.chat.add(clean_name(msg.get("n"), "") if scope != "sys" else "", _int(msg.get("tm"), -1, 1), text, scope)
        else:
            raise Bad

    def _events(self, evs) -> None:  # noqa: ANN001
        if evs is None:
            return
        if not isinstance(evs, list):
            raise Bad
        for ev in evs[:400]:
            try:
                self.m.event(ev)
            except Exception as exc:  # noqa: BLE001
                self.bad += 1
                self.why = repr(exc)

    def built(self, m: MirrorMatch) -> None:
        """Our copy of the map is up: the host may send the match."""
        self.m, self.tree = m, None
        self.seq, self._bits, self._press = 0, -1, 0
        self.net.send({"t": "ready"})

    def after(self, dt: float) -> None:
        """After the frame: the player's controls and view angles to the host (thirty times a second, and at once
        when a button changes; a press is sent as a press, so none is lost between two messages)."""
        m = self.m
        if m is None or m.you < 0:
            self.net.flush()
            return
        a = m.player
        c = a.c
        bits = (B_FIRE if c.fire else 0) | (B_ALT if c.alt else 0) | (B_JUMP if c.jump else 0) \
            | (B_RELOAD if c.reload else 0) | (B_A1 if c.a1 else 0) | (B_A2 if c.a2 else 0) \
            | (B_ULT if c.ult else 0) | (B_MELEE if c.melee else 0)
        if self._bits >= 0:
            self._press |= bits & ~self._bits
        self._send_t -= dt
        if bits != self._bits or self._send_t <= 0.0:
            self._send_t = 1.0 / 30.0
            self._bits = bits
            self.seq += 1
            m.hist[self.seq] = [a.x, a.y, a.z]
            if len(m.hist) > 240:
                m.hist.clear()
            self.net.send({"t": "i", "s": self.seq, "b": bits, "o": self._press, "f": round(c.mf, 2),
                           "m": round(c.ms, 2), "y": round(a.yaw, 4), "p": round(a.pitch, 4), "tp": m.seen_tp})
            self._press = 0
        self.net.flush()
