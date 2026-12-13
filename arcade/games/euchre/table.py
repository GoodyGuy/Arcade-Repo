"""The table: who sits where (a person or the computer), the pace of play, and the one real game. It is the judge
in every game: alone at the table it runs inside the player's own game; online it runs on the host only and the
others send it requests. No Qt and no sockets here.

``request(seat, action)`` checks a person's move against the rules and the seat that sent it and refuses anything
illegal or out of turn. ``tick(dt)`` lets the computer's players think (a short, human-like pause) and act, holds
play while a finished trick or a deal is shown, and online plays for a person whose time ran out. Everything that
happens is put in ``log`` as public events (numbered, so each player's screen can follow from where it was);
``view(seat)`` is what one seat may see (its own cards only).
"""

from __future__ import annotations

import random

from . import ai, avatar
from .rules import Euchre

PACES = ("relaxed", "normal", "quick")  # the computer's pace (the title screen's choice; online: the host's)
# s: how long the computer looks at its cards before it bids or plays, by pace; THINK_FORCED when it has one card it
# may play (quicker, never at once). Quick is the pace of the first version.
THINK = {"relaxed": (1.6, 2.6), "normal": (1.0, 1.8), "quick": (0.4, 1.2)}
THINK_FORCED = {"relaxed": (1.0, 1.5), "normal": (0.6, 1.0), "quick": (0.3, 0.5)}
# s the table waits after an event before anybody acts again (the screen shows it meanwhile). "deal": the cards go
# round in packets (scene.py's deal); "trick": the last card lands, the trick is held up to read, then gathered.
PACE = {"deal": 6.6, "bid": 0.5, "order": 0.9, "pickup": 0.9, "discard": 0.6, "play_start": 0.35, "play": 0.5,
        "trick": 2.75, "hand": 0.8, "misdeal": 0.8, "turn_down": 0.6}
PACE_X = {"relaxed": 1.3, "normal": 1.0, "quick": 1.0}  # x the pause after a bid or a card
READY_AUTO = 15.0  # s online before the next hand is dealt without everybody's word
TURN_TIMES = (30, 60, 90, 120)
LOG_KEEP = 300


def pace_of(v) -> str:  # noqa: ANN001 - a setting, a save's or a peer's
    """A pace from anything: an old save's "fast" (True: quick, else normal) or a pace's name."""
    if isinstance(v, bool):
        return "quick" if v else "normal"
    return v if v in PACES else "normal"


class Seat:
    __slots__ = ("away", "human", "level", "look", "name", "pid", "style")

    def __init__(self, name: str, human: bool = False, level: str = "normal", pid: int = -1,
                 style: str = "balanced", look: dict | None = None) -> None:
        self.name, self.human, self.level, self.pid = name, human, level if level in ai.LEVELS else "normal", pid
        self.style = style if style in ai.STYLES else "balanced"
        self.look = look  # the character (avatar.clean_look's), None: the chair's usual one
        self.away = False  # a person who left: the computer plays the seat until they come back

    @property
    def computer(self) -> bool:
        return not self.human or self.away

    def to_dict(self) -> dict:
        d = {"name": self.name, "human": self.human, "level": self.level, "away": self.away, "style": self.style}
        if self.look:
            d["look"] = self.look
        return d


class Table:
    def __init__(self, seats: list, target: int = 10, stick: bool = True, pace: str = "normal", online: bool = False,
                 turn_time: int = 60, hints: bool = True, seed: int | None = None, game: Euchre | None = None) -> None:
        self.seats = seats
        self.pace, self.online, self.hints = pace_of(pace), bool(online), bool(hints)
        self.turn_time = turn_time if turn_time in TURN_TIMES else 60
        self.rng = random.Random(seed)
        self.log: list = []
        self.serial = 0
        self.wait = 0.0
        self.think: float | None = None
        self.turn_left = float(self.turn_time)
        self._turn_key = None
        self.ready: set = set()
        self.ready_t = 0.0
        self.rejected = 0  # requests refused (tests)
        if game is None:
            self.game = Euchre(target, stick, seed=self.rng.randrange(1 << 30))
            self._emit(self._deal_event())
        else:
            self.game = game

    # --- events -----------------------------------------------------------------------------------------------------

    def _deal_event(self) -> dict:
        g = self.game
        return {"k": "deal", "dealer": g.dealer, "packets": [list(p) for p in g.packets], "up": g.up,
                "hand_no": g.hand_no}

    def _emit(self, ev: dict) -> None:
        self.serial += 1
        ev = dict(ev, i=self.serial)
        self.log.append(ev)
        del self.log[:-LOG_KEEP]
        self.wait = max(self.wait, PACE.get(ev["k"], 0.0) * (PACE_X[self.pace] if ev["k"] in ("bid", "play") else 1.0))
        if ev["k"] == "bid" and (ev.get("order") or "call" in ev):
            self.wait = max(self.wait, PACE["order"])

    def announce_deal(self) -> None:
        """Show the hand already dealt in ``game`` (a table rebuilt from a host's snapshot)."""
        self._emit(self._deal_event())

    def say(self, text: str) -> None:
        """A line from the table itself (somebody left, came back, ran out of time)."""
        self._emit({"k": "note", "text": str(text)[:120]})

    def since(self, serial: int) -> list:
        return [e for e in self.log if e["i"] > serial]

    # --- moves --------------------------------------------------------------------------------------------------------

    def _do(self, seat: int, act: tuple) -> None:
        for ev in self.game.apply(act):
            self._emit(ev)
        self.think = None

    def request(self, seat: int, act) -> str:  # noqa: ANN001 - whatever a person (or a peer) sent
        """A person's move. "" when it was made, else why it was refused (nothing changes then)."""
        why = self._check(seat, act)
        if why:
            self.rejected += 1
            return why
        self._do(seat, tuple(act))
        return ""

    def _check(self, seat, act) -> str:  # noqa: ANN001
        g = self.game
        if not isinstance(seat, int) or not 0 <= seat < 4:
            return "No such seat"
        st = self.seats[seat]
        if not st.human or st.away:
            return "That seat is played by the computer"
        if g.phase not in ("bid1", "bid2", "discard", "play"):
            return "Nothing to do now"
        if g.turn != seat:
            return "It is not your turn"
        if self.wait > 0:
            return "Wait a moment"
        if not isinstance(act, (list, tuple)) or not act or not g.is_legal(tuple(act)):
            return "That move is not allowed"
        return ""

    def skip_deal(self) -> None:
        """The deal shown at once (alone at the table: the player clicked through it)."""
        if self.log and self.log[-1]["k"] == "deal":
            self.wait = 0.0

    def set_ready(self, seat: int) -> None:
        if 0 <= seat < 4 and self.game.phase == "done":
            self.ready.add(seat)

    def restart(self) -> None:
        """A new game at the same table (same seats and options)."""
        g = self.game
        self.game = Euchre(g.target, g.stick, seed=self.rng.randrange(1 << 30))
        self.ready.clear()
        self.wait = 0.0
        self._emit({"k": "new_game"})
        self._emit(self._deal_event())

    # --- time ---------------------------------------------------------------------------------------------------------

    def tick(self, dt: float) -> None:
        g = self.game
        if self.wait > 0:
            self.wait -= dt
            return
        if g.phase == "done":
            self.ready_t += dt
            people = [i for i, s in enumerate(self.seats) if s.human and not s.away]
            if all(i in self.ready for i in people) or (self.online and self.ready_t >= READY_AUTO):
                self.ready.clear()
                self.ready_t = 0.0
                g.next_hand()
                self._emit(self._deal_event())
            return
        self.ready_t = 0.0
        if g.phase == "over":
            return
        seat = g.turn
        key = (g.hand_no, g.phase, seat, len(g.played), len(g.trick))
        if key != self._turn_key:
            self._turn_key = key
            self.turn_left = float(self.turn_time)
            self.think = None
        st = self.seats[seat]
        if st.computer:
            if self.think is None:
                self.think = self.rng.uniform(*(THINK_FORCED if len(g.legal()) == 1 else THINK)[self.pace])
            self.think -= dt
            if self.think <= 0:
                self._do(seat, ai.choose(g.view(seat), seat, st.level, self.rng, st.style))
            return
        if self.online:
            self.turn_left -= dt
            if self.turn_left <= 0:  # time ran out: the computer moves for the person, and says so
                self._emit({"k": "timeout", "seat": seat})
                self._do(seat, ai.choose(g.view(seat), seat, "normal", self.rng))

    # --- what a seat sees ---------------------------------------------------------------------------------------------

    def view(self, seat: int) -> dict:
        v = self.game.view(seat)
        v["names"] = [s.name for s in self.seats]
        v["humans"] = [bool(s.human and not s.away) for s in self.seats]
        v["away"] = [bool(s.away) for s in self.seats]
        v["levels"] = [s.level for s in self.seats]
        v["busy"] = self.wait > 0
        v["turn_left"] = round(max(self.turn_left, 0.0), 1) if self.online else -1.0
        v["ready"] = sorted(self.ready)
        v["hints"] = self.hints
        v["serial"] = self.serial
        return v

    # --- saving (games alone at the table only) -----------------------------------------------------------------------

    def to_dict(self) -> dict:
        return {"game": self.game.to_dict(), "seats": [s.to_dict() for s in self.seats], "pace": self.pace,
                "hints": self.hints}

    @classmethod
    def from_dict(cls, d: dict) -> "Table":
        """ValueError for anything wrong (an old or damaged save)."""
        if not isinstance(d, dict):
            raise ValueError("not a table")
        game = Euchre.from_dict(d.get("game"))
        raw = d.get("seats")
        if not isinstance(raw, list) or len(raw) != 4 or not all(isinstance(s, dict) for s in raw):
            raise ValueError("bad seats")
        seats = []
        for s in raw:
            name = avatar.clean_text(s.get("name")) or "Player"
            if name == "Gus" and not s.get("human"):
                name = "Bill"  # the old name of the man in the flat cap
            look = s.get("look")
            seats.append(Seat(name, bool(s.get("human", False)), str(s.get("level", "normal")),
                              style=str(s.get("style", "balanced")),
                              look=avatar.clean_look(look) if isinstance(look, dict) else None))
        t = cls(seats, game.target, game.stick, pace_of(d.get("pace", d.get("fast", False))),
                hints=bool(d.get("hints", True)), game=game)
        t._emit({"k": "resume"})
        return t


__all__ = ["PACE", "PACES", "READY_AUTO", "Seat", "THINK", "THINK_FORCED", "TURN_TIMES", "Table", "pace_of"]
