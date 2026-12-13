"""The euchre players the computer runs, at three levels. An AI only ever gets one seat's ``Euchre.view`` (its own
hand and what was played in the open): it never sees another hand or the kitty.

* Easy bids on the number of trumps it holds and plays a lot of its cards without much thought.
* Normal judges a hand (bowers, trump count, off aces, voids, its seat, whose up-card it is, the score), plays the
  cheapest card that does the job, never over-trumps a partner who is winning, leads the right bower when its side
  made trump, trumps in when void, throws off low, and keeps track of the cards played and of who is void in what.
* Hard bids and plays by trying each choice in many deals of the unseen cards that fit everything it knows (the
  voids it saw, the up-card in the dealer's hand) and playing those out with Normal's play.

Each player also has a style. Cautious wants a stronger hand to order up or call and to go alone, and leads trump only
with the top one; Bold calls on less, goes alone on less, and leads its best trump as soon as it made trump with two.
A style changes how a hand is judged, never what the player can see.
"""

from __future__ import annotations

import random

from .rules import JACK, eff_suit, is_left, is_right, legal_cards, partner, power, rank, suit, team, trick_winner

LEVELS = ("easy", "normal", "hard")
LEVEL_NAMES = {"easy": "Easy", "normal": "Normal", "hard": "Hard"}
STYLES = ("cautious", "balanced", "bold")
STYLE_NAMES = {"cautious": "Cautious", "balanced": "Balanced", "bold": "Bold"}
BID_SHIFT = {"cautious": 0.6, "balanced": 0.0, "bold": -0.6}  # added to the hand value a call needs (Normal)
EV_SHIFT = {"cautious": 0.3, "balanced": 0.0, "bold": -0.25}  # added to the points a call must be worth (Hard)
ALONE_MARGIN = {"cautious": 0.4, "balanced": 0.15, "bold": -0.1}  # how much better alone must be than with a partner


# --- what a seat knows ------------------------------------------------------------------------------------------------

class Know:
    """What one seat knows about the hand being played: the cards out of the game, who is void in what."""

    __slots__ = ("dealer_has_up", "gone", "seat", "trump", "voids")

    def __init__(self, v: dict, seat: int) -> None:
        self.seat = seat
        self.trump = v["trump"]
        gone = set(v["hand"])
        voids = [set(), set(), set(), set()]
        for _lead, cards, _win in v["played"]:
            self._see(cards, voids, gone)
        self._see(v["trick"], voids, gone)
        if v["turned_down"] >= 0:
            gone.add(v["turned_down"])
        if v.get("mine_discard", -1) >= 0:
            gone.add(v["mine_discard"])
        self.gone, self.voids = gone, voids
        # the dealer picked the up-card: it holds it until it plays it (it may have thrown it away; it never does)
        up = v["up"]
        self.dealer_has_up = v["picked"] and up not in gone and v["dealer"] != seat

    def _see(self, cards: list, voids: list, gone: set) -> None:
        if cards:
            led = eff_suit(cards[0][1], self.trump)
            for s, c in cards:
                gone.add(c)
                if eff_suit(c, self.trump) != led:
                    voids[s].add(led)

    def unseen(self) -> list:
        return [c for c in range(24) if c not in self.gone]


def boss(c: int, trump: int, gone: set, hand: list) -> bool:
    """Nothing still out (not gone, not in ``hand``) beats ``c`` in its own suit."""
    s = eff_suit(c, trump)
    p = power(c, trump, s)
    for o in range(24):
        if o in gone or o in hand or o == c:
            continue
        if eff_suit(o, trump) == s and power(o, trump, s) > p:
            return False
    return True


def worth(c: int, trump: int) -> float:
    """How much a card is worth keeping (low: throw it off first)."""
    if eff_suit(c, trump) == trump:
        return 20 + power(c, trump, trump) - 80
    return rank(c) + (3 if rank(c) == 5 else 0)


# --- play -----------------------------------------------------------------------------------------------------------

def normal_play(seat: int, hand: list, trick: list, trump: int, maker: int, alone: bool, out: int, know: Know,
                style: str = "balanced") -> int:
    """Normal's card (see the module docstring)."""
    legal = legal_cards(hand, trick, trump)
    if len(legal) == 1:
        return legal[0]
    gone = know.gone
    mine = team(seat) == team(maker)
    if not trick:  # leading
        trumps = sorted((c for c in legal if eff_suit(c, trump) == trump), key=lambda c: -power(c, trump, trump))
        others = [c for c in legal if eff_suit(c, trump) != trump]
        foes_trump = _foes_may_have_trump(seat, trump, know, hand)
        if mine and trumps and foes_trump:
            top = trumps[0]
            if is_right(top, trump) or boss(top, trump, gone, hand):
                return top  # the right bower first (or the best trump left), to draw the others' trumps
            if seat == maker and len(trumps) >= (2 if style == "bold" else 3) and style != "cautious":
                return top
            if seat != maker and maker != seat and partner(seat) == maker and style != "cautious":
                return trumps[-1]  # lead trump back to a partner who called it
        bosses = [c for c in others if boss(c, trump, gone, hand)]
        if bosses:
            return max(bosses, key=lambda c: rank(c))
        if not mine and others:  # defending: lead where the partner is void (it can trump), else low from short
            pv = know.voids[partner(seat)] if partner(seat) != out else set()
            for c in sorted(others, key=lambda c: rank(c)):
                if suit(c) in pv and trump not in pv:
                    return c
        if others:
            counts = {}
            for c in others:
                counts[suit(c)] = counts.get(suit(c), 0) + 1
            return min(others, key=lambda c: (counts[suit(c)], rank(c)))
        return trumps[0] if mine else trumps[-1]
    led = eff_suit(trick[0][1], trump)
    win_seat = trick_winner(trick, trump)
    win_card = next(c for s, c in trick if s == win_seat)
    best = power(win_card, trump, led)
    n_active = 3 if alone else 4
    last = len(trick) == n_active - 1
    beat = sorted((c for c in legal if power(c, trump, led) > best), key=lambda c: power(c, trump, led))
    low = min(legal, key=lambda c: (worth(c, trump), rank(c)))
    if win_seat == partner(seat):  # never take the trick from a partner who has it
        if last or boss(win_card, trump, gone, hand) or not _later_can_beat(seat, trick, trump, know, hand, n_active):
            return low
        follow_boss = [c for c in beat if eff_suit(c, trump) == led and led != trump and boss(c, trump, gone, hand)]
        return follow_boss[0] if follow_boss else low
    if beat:
        if last:
            return beat[0]  # the cheapest card that wins
        safe = [c for c in beat if boss(c, trump, gone, hand)]
        if eff_suit(beat[0], trump) == trump and led != trump:  # trumping in: the lowest trump that still wins
            return beat[0] if not safe or power(safe[0], trump, led) - power(beat[0], trump, led) > 3 else safe[0]
        return safe[0] if safe else beat[0]
    return low


def _foes_may_have_trump(seat: int, trump: int, know: Know, hand: list) -> bool:
    out_trumps = [c for c in know.unseen() if c not in hand and eff_suit(c, trump) == trump]
    if not out_trumps:
        return False
    foes = [(seat + 1) % 4, (seat + 3) % 4]
    return not all(trump in know.voids[f] for f in foes)


def _later_can_beat(seat: int, trick: list, trump: int, know: Know, hand: list, n_active: int) -> bool:
    """Somebody still to play after this seat may hold something better than the trick's best card."""
    played = {s for s, _c in trick}
    later = [s for s in range(4) if s != seat and s not in played and s % 2 != seat % 2]
    if not later:
        return False
    led = eff_suit(trick[0][1], trump)
    best = max(power(c, trump, led) for _s, c in trick)
    for c in know.unseen():
        if c in hand:
            continue
        if power(c, trump, led) > best:
            cs = eff_suit(c, trump)
            if any(cs not in know.voids[s] and (cs == led or led in know.voids[s]) for s in later):
                return True
    return False


def easy_play(seat: int, hand: list, trick: list, trump: int, rng: random.Random) -> int:
    legal = legal_cards(hand, trick, trump)
    if rng.random() < 0.45 or not trick:
        return rng.choice(legal)
    led = eff_suit(trick[0][1], trump)
    best = max(power(c, trump, led) for _s, c in trick)
    beat = [c for c in legal if power(c, trump, led) > best]
    if beat:
        return max(beat, key=lambda c: power(c, trump, led))
    return min(legal, key=lambda c: power(c, trump, led) + rank(c) * 0.01)


# --- judging a hand ---------------------------------------------------------------------------------------------------

TRUMP_VAL = {5: 2.0, 4: 1.55, 3: 1.35, 1: 1.1, 0: 1.0}


def hand_value(hand: list, trump: int) -> float:
    """Points for how well ``hand`` would play with ``trump`` (about 7 is a sound call)."""
    v = 0.0
    n_trump = 0
    suits_held = set()
    for c in hand:
        if is_right(c, trump):
            v += 3.2
            n_trump += 1
        elif is_left(c, trump):
            v += 2.7
            n_trump += 1
        elif suit(c) == trump:
            v += TRUMP_VAL[rank(c)]
            n_trump += 1
        else:
            suits_held.add(suit(c))
            if rank(c) == 5:
                v += 1.0 if sum(1 for o in hand if suit(o) == suit(c) and eff_suit(o, trump) != trump) <= 2 else 0.7
            elif rank(c) == 4 and any(suit(o) == suit(c) and rank(o) == 5 for o in hand):
                v += 0.4
    off = [s for s in range(4) if s != trump]
    voids = sum(1 for s in off if s not in suits_held)
    if n_trump >= 2:
        v += 0.55 * voids
    v += max(n_trump - 2, 0) * 0.45
    return v


def best_discard(hand: list, trump: int) -> int:
    """The card a dealer throws away after taking the up-card: the weakest, keeping aces and making a void."""
    off = [c for c in hand if eff_suit(c, trump) != trump]
    if not off:
        return min(hand, key=lambda c: power(c, trump, trump))
    counts = {}
    for c in off:
        counts[suit(c)] = counts.get(suit(c), 0) + 1
    # a lone low card makes a void; never an ace if anything else will do
    return min(off, key=lambda c: (rank(c) == 5, 0 if counts[suit(c)] == 1 and rank(c) < 4 else 1, rank(c)))


def _with_up(hand: list, up: int, trump: int) -> list:
    h = hand + [up]
    h.remove(best_discard(h, trump))
    return h


def alone_strong(hand: list, trump: int, style: str = "balanced") -> bool:
    """Good enough to take all five without a partner: the top trumps and nothing that loses (by the style)."""
    trumps = sorted((c for c in hand if eff_suit(c, trump) == trump), key=lambda c: -power(c, trump, trump))
    if len(trumps) < 3:
        return False
    tops = [power(c, trump, trump) for c in trumps]
    losers = [c for c in hand if eff_suit(c, trump) != trump and rank(c) != 5]
    if style == "cautious":  # all five, or four with both bowers and an ace
        return len(trumps) == 5 and 100 in tops or len(trumps) == 4 and 100 in tops and 99 in tops and not losers
    if style == "bold":  # a bower and two more trumps, with at most one card that may lose
        return (100 in tops or 99 in tops) and len(losers) <= (1 if len(trumps) >= 4 or 85 in tops else 0)
    if len(trumps) >= 4 and 100 in tops and 99 in tops:
        return len(losers) <= 1
    if len(trumps) == 5:
        return 100 in tops
    return 100 in tops and 99 in tops and 85 in tops and not losers


def _score_lean(v: dict, seat: int) -> float:
    """Lower the bar a little when the other side is about to win, raise it when this side is."""
    us, them = v["scores"][team(seat)], v["scores"][1 - team(seat)]
    lean = 0.0
    if them >= v["target"] - 2:
        lean -= 0.5
    if us >= v["target"] - 1:
        lean += 0.3
    return lean


def normal_bid(v: dict, seat: int, noise: float = 0.0, rng: random.Random | None = None,
               style: str = "balanced") -> tuple:
    hand, dealer, up = list(v["hand"]), v["dealer"], v["up"]
    rnd = rng or random
    jitter = (rnd.random() - 0.5) * 2 * noise
    lean = _score_lean(v, seat) + BID_SHIFT.get(style, 0.0)
    pos = (seat - dealer - 1) % 4  # 0 first to speak ... 3 the dealer
    if v["phase"] == "bid1":
        t = suit(up)
        if seat == dealer:
            h = _with_up(hand, up, t)
            val = hand_value(h, t)
            need = 6.4
        else:
            h = hand
            val = hand_value(h, t)
            upv = 1.7 if (is_right(up, t) or is_left(up, t)) else (0.9 if rank(up) >= 4 else 0.6)
            if partner(seat) == dealer:
                val += upv * 0.75  # the partner gets the card
                need = 6.6
            else:
                val -= upv * 0.8  # an opponent gets it
                need = 7.3 if pos == 0 else 7.0
        val += jitter
        if val >= need + lean:
            alone = alone_strong(h, t, style) and v["scores"][team(seat)] + 2 < v["target"]
            return ("order", alone)
        return ("pass",)
    # round two: the best suit that is not the one turned down
    down = suit(v["turned_down"])
    best_s, best_v = -1, -99.0
    for s in range(4):
        if s == down:
            continue
        val = hand_value(hand, s) + jitter
        if is_left(v["turned_down"], s):
            val -= 0.3  # its bower lies face down in the kitty: that suit is weaker for everybody
        if val > best_v:
            best_s, best_v = s, val
    need = 6.6 if pos == 0 else 7.0  # the first seat after a turn-down leads: next suit is a fair call
    if pos == 0 and best_s == 3 - down:
        need -= 0.4
    must = v["stick"] and seat == dealer
    if best_v >= need + lean or must:
        alone = alone_strong(hand, best_s, style) and v["scores"][team(seat)] + 2 < v["target"]
        return ("call", best_s, alone)
    return ("pass",)


def easy_bid(v: dict, seat: int, rng: random.Random, style: str = "balanced") -> tuple:
    hand, dealer, up = list(v["hand"]), v["dealer"], v["up"]
    need = {"cautious": 4, "bold": 2}.get(style, 3)  # trumps it wants
    wild = {"cautious": 0.02, "bold": 0.12}.get(style, 0.06)  # the odd call on nothing
    if v["phase"] == "bid1":
        t = suit(up)
        h = hand + [up] if seat == dealer else hand
        n = sum(1 for c in h if eff_suit(c, t) == t)
        if n >= need or (n >= need - 1 and any(is_right(c, t) for c in h)) or rng.random() < wild:
            return ("order", style == "bold" and n >= 4)
        return ("pass",)
    down = suit(v["turned_down"])
    counts = [(sum(1 for c in hand if eff_suit(c, s) == s), s) for s in range(4) if s != down]
    n, s = max(counts)
    if n >= need or (v["stick"] and seat == dealer) or rng.random() < wild:
        return ("call", s, style == "bold" and n >= 4)
    return ("pass",)


# --- Hard: try it in the deals that could be ----------------------------------------------------------------------------

def _deal_unseen(v: dict, seat: int, know: Know, rng: random.Random, extra_gone: set | None = None) -> list | None:
    """One way the unseen cards could lie that fits what ``seat`` knows: four hands (its own as it is)."""
    trump = v["trump"]
    counts = list(v["counts"])
    hands = [None, None, None, None]
    hands[seat] = list(v["hand"])
    pool = [c for c in know.unseen() if not extra_gone or c not in extra_gone]
    fixed: dict = {}
    if know.dealer_has_up and v["phase"] == "play":
        fixed[v["dealer"]] = [v["up"]]
        if v["up"] in pool:
            pool.remove(v["up"])
    others = [s for s in range(4) if s != seat]
    maker_need = v["phase"] == "play" and v["maker"] not in (seat, -1) and v["maker"] != v["out"]
    maker_played = sum(1 for p in v["played"] for s, c in p[1] if s == v["maker"] and eff_suit(c, trump) == trump) + \
        sum(1 for s, c in v["trick"] if s == v["maker"] and eff_suit(c, trump) == trump)
    for _try in range(12):
        rng.shuffle(pool)
        left = list(pool)
        ok = True
        # the seats that may hold the least first
        order = sorted(others, key=lambda s: -len(know.voids[s]))
        for s in order:
            need = counts[s] - len(fixed.get(s, []))
            if need < 0:
                ok = False
                break
            got = list(fixed.get(s, []))
            for c in list(left):
                if len(got) - len(fixed.get(s, [])) >= need:
                    break
                if trump >= 0 and eff_suit(c, trump) in know.voids[s]:
                    continue
                got.append(c)
                left.remove(c)
            if len(got) != counts[s]:
                ok = False
                break
            hands[s] = got
        if ok and maker_need and _try < 10:  # the maker called trump: it most likely held two or more
            m = v["maker"]
            had = sum(1 for c in hands[m] if eff_suit(c, trump) == trump) + maker_played
            if had < 2:
                continue
        if ok:
            return hands
    # nothing fitted quickly: drop the voids
    rng.shuffle(pool)
    left = list(pool)
    for s in others:
        got = list(fixed.get(s, []))
        while len(got) < counts[s] and left:
            got.append(left.pop())
        hands[s] = got
    return hands


def _playout(hands: list, trick: list, played_n: int, leader_next: int, trump: int, maker: int, alone: bool,
             out: int, tricks: list, gone: set, voids: list) -> list:
    """Play the rest of the hand with Normal's play for everybody; the tricks of each team at the end."""
    hands = [list(h) for h in hands]
    trick = [list(t) for t in trick]
    tricks = list(tricks)
    gone = set(gone)
    voids = [set(x) for x in voids]
    n_active = 3 if alone else 4
    turn = leader_next
    know = Know.__new__(Know)
    know.trump = trump
    know.dealer_has_up = False
    while played_n < 5:
        while len(trick) < n_active:
            s = turn
            know.seat, know.gone, know.voids = s, gone, voids
            c = normal_play(s, hands[s], trick, trump, maker, alone, out, know)
            if trick and eff_suit(c, trump) != eff_suit(trick[0][1], trump):
                voids[s].add(eff_suit(trick[0][1], trump))
            hands[s].remove(c)
            trick.append([s, c])
            gone.add(c)
            turn = (s + 1) % 4
            if turn == out:
                turn = (turn + 1) % 4
        w = trick_winner(trick, trump)
        tricks[team(w)] += 1
        played_n += 1
        trick = []
        turn = w
    return tricks


def hand_points(tricks: list, maker: int, alone: bool, me: int) -> float:
    """What a hand's tricks are worth to ``me``'s team (minus what the other team gets)."""
    m = team(maker)
    got = tricks[m]
    if got >= 3:
        pts, win = (1 if got < 5 else (4 if alone else 2)), m
    else:
        pts, win = 2, 1 - m
    return pts if win == team(me) else -pts


def hard_play(v: dict, seat: int, rng: random.Random, samples: int = 20, style: str = "balanced") -> int:
    hand = list(v["hand"])
    trump, trick = v["trump"], v["trick"]
    legal = legal_cards(hand, trick, trump)
    know = Know(v, seat)
    first = normal_play(seat, hand, trick, trump, v["maker"], v["alone"], v["out"], know, style)
    if len(legal) == 1:
        return legal[0]
    totals = {c: 0.0 for c in legal}
    n_active = 3 if v["alone"] else 4
    for _ in range(samples):
        hands = _deal_unseen(v, seat, know, rng)
        if hands is None:
            break
        for c in legal:
            hs = [list(h) for h in hands]
            hs[seat].remove(c)
            t2 = [list(t) for t in trick] + [[seat, c]]
            gone = set(know.gone) | {c}
            voids = [set(x) for x in know.voids]
            if trick and eff_suit(c, trump) != eff_suit(trick[0][1], trump):
                voids[seat].add(eff_suit(trick[0][1], trump))
            tricks = list(v["tricks"])
            played_n = len(v["played"])
            if len(t2) == n_active:
                w = trick_winner(t2, trump)
                tricks[team(w)] += 1
                played_n += 1
                t2, nxt = [], w
            else:
                nxt = (seat + 1) % 4
                if nxt == v["out"]:
                    nxt = (nxt + 1) % 4
            res = _playout(hs, t2, played_n, nxt, trump, v["maker"], v["alone"], v["out"], tricks, gone, voids)
            totals[c] += hand_points(res, v["maker"], v["alone"], seat) + 0.03 * res[team(seat)]
    best = max(totals.values())
    if totals[first] >= best - 1e-9:
        return first
    return max(legal, key=lambda c: totals[c])


def _bid_ev(v: dict, seat: int, trump: int, alone: bool, rng: random.Random, samples: int,
            dealer_takes_up: bool) -> float:
    """What calling ``trump`` (alone or not) from ``seat`` is worth on average over deals of the unseen cards."""
    dealer = v["dealer"]
    hand = list(v["hand"])
    up = v["up"]
    known = set(hand)
    known.add(up)
    if v["turned_down"] >= 0:
        known.add(v["turned_down"])
    pool = [c for c in range(24) if c not in known]
    total = 0.0
    out = partner(seat) if alone else -1
    for _ in range(samples):
        rng.shuffle(pool)
        hands = [None, None, None, None]
        hands[seat] = list(hand)
        k = 0
        for s in range(4):
            if s == seat:
                continue
            hands[s] = pool[k:k + 5]
            k += 5
        if dealer_takes_up and dealer != out:
            h = hands[dealer] + [up]
            h.remove(best_discard(h, trump))
            hands[dealer] = h
        leader = (dealer + 1) % 4
        if leader == out:
            leader = (leader + 1) % 4
        gone = set()
        res = _playout(hands, [], 0, leader, trump, seat, alone, out, [0, 0], gone, [set(), set(), set(), set()])
        total += hand_points(res, seat, alone, seat)
    return total / samples


def hard_bid(v: dict, seat: int, rng: random.Random, samples: int = 36, style: str = "balanced") -> tuple:
    base = normal_bid(v, seat, style=style)
    dealer = v["dealer"]
    lean = _score_lean(v, seat) * 0.3 + EV_SHIFT.get(style, 0.0)
    margin = ALONE_MARGIN.get(style, 0.15)
    if v["phase"] == "bid1":
        t = suit(v["up"])
        ev = _bid_ev(v, seat, t, False, rng, samples, True)
        pos = (seat - dealer - 1) % 4
        # passing is worth something too: later seats (and the partner) may still make it; the first seat least
        bar = (0.15, 0.25, 0.2, 0.05)[pos] + lean
        if ev > bar:
            alone = False
            if alone_strong(_with_up(list(v["hand"]), v["up"], t) if seat == dealer else list(v["hand"]), t, style) \
                    and v["scores"][team(seat)] + 2 < v["target"]:
                alone = _bid_ev(v, seat, t, True, rng, samples, True) > ev + margin
            return ("order", alone)
        return ("pass",)
    down = suit(v["turned_down"])
    best_s, best_ev = -1, -99.0
    for s in range(4):
        if s == down:
            continue
        if hand_value(list(v["hand"]), s) < 4.5 and not (v["stick"] and seat == dealer):
            continue  # not worth the time
        ev = _bid_ev(v, seat, s, False, rng, samples, False)
        if ev > best_ev:
            best_s, best_ev = s, ev
    must = v["stick"] and seat == dealer
    if best_s < 0:
        return base if base[0] == "call" or not must else ("call", max((s for s in range(4) if s != down),
                                                                         key=lambda s: hand_value(v["hand"], s)), False)
    if best_ev > 0.1 + lean or must:
        alone = False
        if alone_strong(list(v["hand"]), best_s, style) and v["scores"][team(seat)] + 2 < v["target"]:
            alone = _bid_ev(v, seat, best_s, True, rng, samples, False) > best_ev + margin
        return ("call", best_s, alone)
    return ("pass",)


# --- the one entry point ------------------------------------------------------------------------------------------------

def choose(v: dict, seat: int, level: str = "normal", rng: random.Random | None = None,
           style: str = "balanced") -> tuple:
    """The move ``seat`` makes now (one of the engine's legal actions), from its own view ``v`` only."""
    rng = rng or random.Random()
    style = style if style in STYLES else "balanced"
    ph = v["phase"]
    if ph in ("bid1", "bid2"):
        if level == "easy":
            act = easy_bid(v, seat, rng, style)
        elif level == "hard":
            act = hard_bid(v, seat, rng, style=style)
        else:
            act = normal_bid(v, seat, 0.35, rng, style)
        if act[0] == "pass" and ph == "bid2" and v["stick"] and seat == v["dealer"]:
            act = normal_bid(v, seat)
        return act
    if ph == "discard":
        trump = v["trump"]
        if level == "easy" and rng.random() < 0.3:
            return ("discard", rng.choice(v["hand"]))
        return ("discard", best_discard(list(v["hand"]), trump))
    if ph == "play":
        if level == "easy":
            return ("play", easy_play(seat, list(v["hand"]), v["trick"], v["trump"], rng))
        if level == "hard":
            return ("play", hard_play(v, seat, rng, style=style))
        know = Know(v, seat)
        return ("play", normal_play(seat, list(v["hand"]), v["trick"], v["trump"], v["maker"], v["alone"], v["out"],
                                    know, style))
    raise ValueError(f"nothing to choose in phase {ph}")


__all__ = ["LEVELS", "LEVEL_NAMES", "STYLES", "STYLE_NAMES", "Know", "choose", "hand_value"]
