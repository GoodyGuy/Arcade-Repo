"""The rules of euchre (standard North American), with no Qt: a deal, the two rounds of bidding, the dealer's
discard, going alone, tricks with the bowers, scoring and the game. Tests and the AI use it headless.

Seats go round to the left: 0 south, 1 west, 2 north, 3 east. Partners sit across: team 0 is seats 0 and 2, team 1
seats 1 and 3. A card is a number 0..23: ``suit * 6 + rank``, suits clubs, diamonds, hearts, spades (0..3), ranks
nine, ten, jack, queen, king, ace (0..5). The suit of the same colour as ``s`` is ``3 - s``.

``Euchre.apply(action)`` takes one of ``legal()`` for the seat whose turn it is and returns what happened as a list
of events (plain dicts that only ever hold what every player may know):

    ("pass",)  ("order", alone)  ("call", suit, alone)  ("discard", card)  ("play", card)
"""

from __future__ import annotations

import random

SUITS = "CDHS"
SUIT_NAMES = ("Clubs", "Diamonds", "Hearts", "Spades")
SUIT_ONE = ("Club", "Diamond", "Heart", "Spade")
RANKS = ("9", "10", "J", "Q", "K", "A")
RANK_NAMES = ("Nine", "Ten", "Jack", "Queen", "King", "Ace")
JACK = 2
SEAT_NAMES = ("South", "West", "North", "East")
TEAM_NAMES = ("North/South", "East/West")
PHASES = ("bid1", "discard", "bid2", "play", "done", "over")
TARGETS = (5, 7, 10)
# the deal goes out in two rounds from the dealer's left: three-two-three-two, then two-three-two-three
PATTERN = ((3, 2, 3, 2), (2, 3, 2, 3))


def suit(c: int) -> int:
    return c // 6


def rank(c: int) -> int:
    return c % 6


def name(c: int) -> str:
    return f"{RANKS[rank(c)]}{'♣♦♥♠'[suit(c)]}"


def long_name(c: int) -> str:
    return f"{RANK_NAMES[rank(c)]} of {SUIT_NAMES[suit(c)]}"


def is_red(s: int) -> bool:
    return s in (1, 2)


def is_right(c: int, trump: int) -> bool:
    return trump >= 0 and c == trump * 6 + JACK


def is_left(c: int, trump: int) -> bool:
    return trump >= 0 and c == (3 - trump) * 6 + JACK


def eff_suit(c: int, trump: int) -> int:
    """The suit a card counts as: the left bower is trump."""
    return trump if is_left(c, trump) else suit(c)


def power(c: int, trump: int, led: int) -> int:
    """How strong a card is in a trick led in suit ``led`` (0: it cannot win)."""
    s = eff_suit(c, trump)
    if s == trump:
        if is_right(c, trump):
            return 100
        if is_left(c, trump):
            return 99
        return 80 + rank(c)
    if s == led:
        return 40 + rank(c)
    return 0


def legal_cards(hand: list, trick: list, trump: int) -> list:
    """The cards of ``hand`` that may go on ``trick`` ([(seat, card), ...]): the led suit if the hand has one."""
    if not trick:
        return list(hand)
    led = eff_suit(trick[0][1], trump)
    follow = [c for c in hand if eff_suit(c, trump) == led]
    return follow or list(hand)


def trick_winner(trick: list, trump: int) -> int:
    """The seat that takes the trick: the highest trump, otherwise the highest card of the suit led."""
    led = eff_suit(trick[0][1], trump)
    return max(trick, key=lambda sc: power(sc[1], trump, led))[0]


def team(seat: int) -> int:
    return seat % 2


def partner(seat: int) -> int:
    return (seat + 2) % 4


class Euchre:
    """One game: the deal, the bidding, the play and the score (see the module docstring)."""

    def __init__(self, target: int = 10, stick: bool = True, seed: int | None = None, dealer: int | None = None,
                 deck: list | None = None) -> None:
        self.rng = random.Random(seed)
        self.target = target if target in TARGETS else 10
        self.stick = bool(stick)
        self.scores = [0, 0]
        self.dealer = self.rng.randrange(4) if dealer is None else dealer % 4
        self.hand_no = 0
        self.winner = -1
        self.history: list = []  # the results of the hands so far
        self.deal(deck)

    # --- the deal -------------------------------------------------------------------------------------------------

    def deal(self, deck: list | None = None) -> list:
        if deck is None:
            deck = list(range(24))
            self.rng.shuffle(deck)
        assert sorted(deck) == list(range(24)), "a deck holds each of the 24 cards once"
        self.hands: list = [[], [], [], []]
        self.packets: list = []  # [seat, how many] in the order they were dealt
        i = 0
        for sizes in PATTERN:
            for k in range(4):
                seat = (self.dealer + 1 + k) % 4
                n = sizes[k]
                self.hands[seat] += deck[i:i + n]
                self.packets.append([seat, n])
                i += n
        self.kitty = deck[20:24]  # the top card (index 0) is turned up
        self.up = self.kitty[0]
        self.phase = "bid1"
        self.turn = (self.dealer + 1) % 4
        self.passes = 0
        self.trump = -1
        self.maker = -1
        self.alone = False
        self.out = -1  # the maker's partner while the maker goes alone
        self.turned_down = -1  # the up-card, once everybody passed it
        self.picked = False  # the dealer took the up-card
        self.discarded = -1  # what the dealer put down in its place (only the dealer knows)
        self.trick: list = []
        self.leader = -1
        self.tricks = [0, 0]
        self.won = [0, 0, 0, 0]
        self.played: list = []  # [leader, [[seat, card], ...], winner] of every finished trick
        self.bids: list = []  # [seat, what was said]
        self.result: dict | None = None
        self.hand_no += 1
        return [{"k": "deal", "dealer": self.dealer, "packets": [list(p) for p in self.packets], "up": self.up,
                 "hand_no": self.hand_no}]

    def next_hand(self, deck: list | None = None) -> list:
        """The deal passes to the left (after a hand is scored or a misdeal)."""
        if self.phase != "done":
            raise ValueError("the hand is not over")
        self.dealer = (self.dealer + 1) % 4
        return self.deal(deck)

    # --- what may be done -----------------------------------------------------------------------------------------

    def active(self, seat: int) -> bool:
        return seat != self.out

    def next_seat(self, seat: int) -> int:
        """The next seat to the left that is playing this hand."""
        s = (seat + 1) % 4
        return s if self.active(s) else (s + 1) % 4

    def legal(self) -> list:
        ph = self.phase
        if ph == "bid1":
            return [("pass",), ("order", False), ("order", True)]
        if ph == "bid2":
            acts = [("call", s, a) for s in range(4) if s != suit(self.turned_down) for a in (False, True)]
            if not (self.stick and self.turn == self.dealer):
                acts.insert(0, ("pass",))
            return acts
        if ph == "discard":
            return [("discard", c) for c in self.hands[self.dealer]]
        if ph == "play":
            return [("play", c) for c in legal_cards(self.hands[self.turn], self.trick, self.trump)]
        return []

    def is_legal(self, action) -> bool:  # noqa: ANN001
        try:
            return tuple(action) in self.legal()
        except TypeError:
            return False

    # --- doing it -------------------------------------------------------------------------------------------------

    def apply(self, action) -> list:  # noqa: ANN001
        action = tuple(action)
        if action not in self.legal():
            raise ValueError(f"not a legal move now: {action!r} ({self.phase}, seat {self.turn})")
        seat = self.turn
        kind = action[0]
        ev: list = []
        if self.phase == "bid1":
            if kind == "pass":
                self.bids.append([seat, "Pass"])
                ev.append({"k": "bid", "seat": seat, "say": "Pass"})
                self.passes += 1
                if self.passes == 4:
                    self.turned_down = self.up
                    self.phase, self.passes = "bid2", 0
                    self.turn = (self.dealer + 1) % 4
                    ev.append({"k": "turn_down", "card": self.up})
                else:
                    self.turn = (seat + 1) % 4
                return ev
            alone = bool(action[1])
            say = ("I'll take it" if seat == self.dealer else "Pick it up") + (", alone" if alone else "")
            self.bids.append([seat, say])
            ev.append({"k": "bid", "seat": seat, "say": say, "order": True, "alone": alone})
            self._make(seat, suit(self.up), alone)
            if self.active(self.dealer):  # (a dealer whose partner goes alone sits out and leaves the card)
                self.hands[self.dealer].append(self.up)
                self.kitty = self.kitty[1:]
                self.picked = True
                self.phase, self.turn = "discard", self.dealer
                ev.append({"k": "pickup", "seat": self.dealer, "card": self.up})
            else:
                self._start_play(ev)
            return ev
        if self.phase == "discard":
            c = action[1]
            self.hands[seat].remove(c)
            self.discarded = c
            self.kitty.insert(0, c)
            ev.append({"k": "discard", "seat": seat})  # face down: which card stays the dealer's secret
            self._start_play(ev)
            return ev
        if self.phase == "bid2":
            if kind == "pass":
                self.bids.append([seat, "Pass"])
                ev.append({"k": "bid", "seat": seat, "say": "Pass"})
                self.passes += 1
                if self.passes == 4:  # only without stick-the-dealer: a misdeal, the deal passes on
                    self.result = {"kind": "misdeal", "team": -1, "points": 0, "maker": -1, "alone": False,
                                   "tricks": [0, 0], "trump": -1}
                    self.phase = "done"
                    self.history.append(dict(self.result))
                    ev.append({"k": "misdeal"})
                else:
                    self.turn = (seat + 1) % 4
                return ev
            s, alone = action[1], bool(action[2])
            say = SUIT_NAMES[s] + (", alone" if alone else "")
            self.bids.append([seat, say])
            ev.append({"k": "bid", "seat": seat, "say": say, "call": s, "alone": alone})
            self._make(seat, s, alone)
            self._start_play(ev)
            return ev
        # play
        c = action[1]
        self.hands[seat].remove(c)
        self.trick.append([seat, c])
        ev.append({"k": "play", "seat": seat, "card": c})
        if len(self.trick) == (3 if self.alone else 4):
            win = trick_winner(self.trick, self.trump)
            self.tricks[team(win)] += 1
            self.won[win] += 1
            self.played.append([self.leader, [list(t) for t in self.trick], win])
            ev.append({"k": "trick", "winner": win, "cards": [list(t) for t in self.trick], "n": len(self.played)})
            self.trick = []
            if len(self.played) == 5:
                self._score(ev)
            else:
                self.leader = self.turn = win
        else:
            self.turn = self.next_seat(seat)
        return ev

    def _make(self, seat: int, s: int, alone: bool) -> None:
        self.maker, self.trump, self.alone = seat, s, alone
        self.out = partner(seat) if alone else -1

    def _start_play(self, ev: list) -> None:
        self.phase = "play"
        self.leader = self.turn = self.next_seat(self.dealer)
        ev.append({"k": "play_start", "leader": self.leader, "trump": self.trump, "maker": self.maker,
                   "alone": self.alone, "out": self.out})

    def _score(self, ev: list) -> None:
        m = team(self.maker)
        got = self.tricks[m]
        if got >= 3:
            pts = 1 if got < 5 else (4 if self.alone else 2)
            kind = "made" if got < 5 else ("alone_march" if self.alone else "march")
            win = m
        else:
            pts, kind, win = 2, "euchre", 1 - m
        self.scores[win] += pts
        self.result = {"kind": kind, "team": win, "points": pts, "maker": self.maker, "alone": self.alone,
                       "tricks": list(self.tricks), "trump": self.trump}
        self.history.append(dict(self.result))
        ev.append({"k": "hand", **self.result, "scores": list(self.scores)})
        if self.scores[win] >= self.target:
            self.phase, self.winner = "over", win
            ev.append({"k": "game", "winner": win, "scores": list(self.scores)})
        else:
            self.phase = "done"
        self.turn = -1

    # --- what one seat may know -----------------------------------------------------------------------------------

    def view(self, seat: int) -> dict:
        """Everything ``seat`` may see, as JSON data: its own hand, everybody else's as a count, the up-card only
        while it lies face up (and as a fact everybody saw), the tricks, the score. Never another hand, never the
        kitty, never the dealer's discard (except to the dealer)."""
        v = {
            "phase": self.phase, "dealer": self.dealer, "turn": self.turn, "scores": list(self.scores),
            "target": self.target, "stick": self.stick, "hand_no": self.hand_no,
            "hand": sorted(self.hands[seat]) if 0 <= seat < 4 else [],
            "counts": [len(h) for h in self.hands], "up": self.up, "picked": self.picked,
            "turned_down": self.turned_down, "trump": self.trump, "maker": self.maker, "alone": self.alone,
            "out": self.out, "trick": [list(t) for t in self.trick], "leader": self.leader,
            "tricks": list(self.tricks), "won": list(self.won),
            "played": [[p[0], [list(t) for t in p[1]], p[2]] for p in self.played], "bids": [list(b) for b in self.bids],
            "result": dict(self.result) if self.result else None, "winner": self.winner,
            "mine_discard": self.discarded if seat == self.dealer and self.discarded >= 0 else -1,
        }
        return v

    # --- saving -----------------------------------------------------------------------------------------------------

    def to_dict(self) -> dict:
        return {"v": 1, "target": self.target, "stick": self.stick, "scores": list(self.scores), "dealer": self.dealer,
                "hand_no": self.hand_no, "winner": self.winner, "history": [dict(h) for h in self.history[-40:]],
                "hands": [list(h) for h in self.hands], "kitty": list(self.kitty), "up": self.up,
                "phase": self.phase, "turn": self.turn, "passes": self.passes, "trump": self.trump,
                "maker": self.maker, "alone": self.alone, "out": self.out, "turned_down": self.turned_down,
                "picked": self.picked, "discarded": self.discarded, "trick": [list(t) for t in self.trick],
                "leader": self.leader, "tricks": list(self.tricks), "won": list(self.won),
                "played": [[p[0], [list(t) for t in p[1]], p[2]] for p in self.played],
                "bids": [list(b) for b in self.bids], "result": dict(self.result) if self.result else None,
                "packets": [list(p) for p in self.packets]}

    @classmethod
    def from_dict(cls, d: dict, seed: int | None = None) -> "Euchre":
        """A game back from ``to_dict`` data; ValueError when anything in it is wrong or inconsistent."""
        try:
            return cls._from(d, seed)
        except (KeyError, IndexError, TypeError, AttributeError, AssertionError) as exc:
            raise ValueError(f"not a saved euchre game: {exc!r}") from exc

    @classmethod
    def _from(cls, d: dict, seed: int | None) -> "Euchre":
        def i(v, lo: int, hi: int) -> int:  # noqa: ANN001
            if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
                raise ValueError(f"bad number {v!r}")
            return v

        def cards(v, n: int = 24) -> list:  # noqa: ANN001
            if not isinstance(v, list) or len(v) > n:
                raise ValueError("bad cards")
            return [i(c, 0, 23) for c in v]

        g = cls.__new__(cls)
        g.rng = random.Random(seed)
        g.target = i(d["target"], 5, 10)
        if g.target not in TARGETS:
            raise ValueError("bad target")
        g.stick = bool(d["stick"])
        g.scores = [i(x, 0, 99) for x in d["scores"]][:2]
        g.dealer = i(d["dealer"], 0, 3)
        g.hand_no = i(d["hand_no"], 0, 100000)
        g.winner = i(d["winner"], -1, 1)
        g.history = [dict(h) for h in d.get("history", []) if isinstance(h, dict)][-40:]
        g.hands = [cards(h, 6) for h in d["hands"]]
        if len(g.hands) != 4:
            raise ValueError("four hands")
        g.kitty = cards(d["kitty"], 4)
        g.up = i(d["up"], 0, 23)
        g.phase = d["phase"]
        if g.phase not in PHASES:
            raise ValueError("bad phase")
        g.turn = i(d["turn"], -1, 3)
        g.passes = i(d["passes"], 0, 4)
        g.trump = i(d["trump"], -1, 3)
        g.maker = i(d["maker"], -1, 3)
        g.alone = bool(d["alone"])
        g.out = i(d["out"], -1, 3)
        g.turned_down = i(d["turned_down"], -1, 23)
        g.picked = bool(d["picked"])
        g.discarded = i(d["discarded"], -1, 23)
        g.trick = [[i(s, 0, 3), i(c, 0, 23)] for s, c in d["trick"]]
        g.leader = i(d["leader"], -1, 3)
        g.tricks = [i(x, 0, 5) for x in d["tricks"]][:2]
        g.won = [i(x, 0, 5) for x in d["won"]][:4]
        g.played = [[i(p[0], 0, 3), [[i(s, 0, 3), i(c, 0, 23)] for s, c in p[1]], i(p[2], 0, 3)] for p in d["played"]]
        g.bids = [[i(b[0], 0, 3), str(b[1])[:40]] for b in d["bids"]][:16]
        r = d.get("result")
        g.result = dict(r) if isinstance(r, dict) else None
        g.packets = [[i(p[0], 0, 3), i(p[1], 2, 3)] for p in d.get("packets", [])][:8]
        # every card exactly once: in a hand, the kitty, a trick or a finished trick
        seen = [c for h in g.hands for c in h] + list(g.kitty) + [c for _s, c in g.trick] + \
            [c for p in g.played for _s, c in p[1]]
        if sorted(seen) != list(range(24)):
            raise ValueError("the cards do not add up to one deck")
        if len(g.scores) != 2 or len(g.tricks) != 2 or len(g.won) != 4 or len(g.played) > 5:
            raise ValueError("bad counts")
        if g.phase in ("play", "discard") and not 0 <= g.trump <= 3:
            raise ValueError("no trump in play")
        if g.phase in ("bid1", "bid2", "play", "discard") and not 0 <= g.turn <= 3:
            raise ValueError("nobody's turn")
        if g.phase == "play" and (sum(g.tricks) != len(g.played) or not g.legal()):
            raise ValueError("bad play state")
        if g.phase == "discard" and len(g.hands[g.dealer]) != 6:
            raise ValueError("bad discard state")
        return g


__all__ = ["Euchre", "JACK", "PHASES", "RANKS", "SEAT_NAMES", "SUITS", "SUIT_NAMES", "TARGETS", "TEAM_NAMES",
           "eff_suit", "is_left", "is_right", "legal_cards", "long_name", "name", "partner", "power", "rank", "suit",
           "team", "trick_winner"]
