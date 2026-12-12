"""Enchanting, grown out of the runes (mixed into the game widget).

* **Enchants**: twenty-four, levels I to V where it makes sense, four at most on one thing, kept in its damage number
  (blocks.py ``enchants_of``); the six old runes are the first six at level I, so old items keep theirs.
* **The rune bench** is the enchanting table: lay a thing (or a blank rune book) and trade gems on it; bookshelves
  round it, a block away, raise what it offers. Three offers of rising cost, one enchant of each shown, the rest
  hidden. They are rolled from the player's own seed, which only changes when they enchant: shutting and opening
  the bench does not roll again (online the host keeps the seed of every joined player).
* **The smith's block** joins two of a kind (wear and enchants), puts a rune book's enchants on a thing, mends with
  the thing's own material and gives a name, for experience levels. **The whetwheel** grinds enchants off for
  experience, or joins two worn things into one.
* What each enchant does is here too (``EnchantMixin``), where the game asks for it."""

from __future__ import annotations

import math
import random

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import gui as G
from app.arcade.games.blockcraft import items as I

ARMOUR = ("helmet", "chest", "legs", "boots")
WEARS = ("pick", "axe", "shovel", "sword", "hoe", *ARMOUR, "bow", "rod", "shield", "shears")
# number: (key, name, highest level, what it goes on, how often it comes, what it does)
ENCHANTS = {
    1: ("swift", "Swift", 5, ("pick", "axe", "shovel", "shears", "hoe"), 10, "digs faster"),
    2: ("lasting", "Lasting", 3, WEARS, 5, "wears more slowly"),
    3: ("bounty", "Bounty", 3, ("pick", "axe", "shovel"), 2, "more coal, gems and seeds"),
    4: ("keen", "Keen", 5, ("sword", "axe"), 10, "strikes harder"),
    5: ("ward", "Ward", 4, ARMOUR, 10, "softens every blow"),
    6: ("lightfoot", "Lightfoot", 4, ("boots",), 5, "softer falls"),
    7: ("shove", "Shove", 2, ("sword",), 5, "knocks foes back"),
    8: ("whole", "Whole", 1, ("pick", "axe", "shovel"), 1, "takes the block itself"),
    9: ("kindle", "Kindle", 2, ("sword",), 2, "sets foes alight"),
    10: ("plunder", "Plunder", 3, ("sword",), 2, "creatures drop more"),
    11: ("tidegill", "Tidegill", 3, ("helmet",), 2, "breath lasts longer"),
    12: ("flameguard", "Flameguard", 4, ARMOUR, 5, "less harm from fire"),
    13: ("blastguard", "Blastguard", 4, ARMOUR, 2, "less harm from blasts"),
    14: ("arrowguard", "Arrowguard", 4, ARMOUR, 5, "less harm from shots"),
    15: ("thornhide", "Thornhide", 3, ("chest",), 1, "hurts what hurts you"),
    16: ("mending", "Mending", 1, WEARS, 2, "experience mends it"),
    17: ("draw", "Draw", 5, ("bow",), 10, "arrows strike harder"),
    18: ("flamebolt", "Flamebolt", 1, ("bow",), 2, "arrows set things alight"),
    19: ("endless", "Endless", 1, ("bow",), 1, "one arrow is enough"),
    20: ("luckyline", "Lucky Line", 3, ("rod",), 2, "better catches"),
    21: ("quickbite", "Quickbite", 3, ("rod",), 2, "fish bite sooner"),
    22: ("seafoot", "Seafoot", 3, ("boots",), 2, "swims faster"),
    23: ("steadfast", "Steadfast", 3, ("shield",), 5, "the shield wears less and holds more"),
    24: ("quickdraw", "Quickdraw", 3, ("bow",), 5, "the bow draws faster"),
}
E = {v[0]: k for k, v in ENCHANTS.items()}  # key -> number
EXCLUSIVE = (frozenset({E["bounty"], E["whole"]}),
             frozenset({E["ward"], E["flameguard"], E["blastguard"], E["arrowguard"]}),
             frozenset({E["mending"], E["endless"]}))
ROMAN = ("", "I", "II", "III", "IV", "V", "VI", "VII", "VIII")
BENCH_COLS = 3  # offers at the bench
SHELF_MAX = 15
# what mends a thing at the smith's block
_TOOL_MEND = (frozenset(I.PLANKS), frozenset({B.COBBLE}), frozenset({B.IRON_INGOT}), frozenset({B.GOLD_INGOT}),
              frozenset({B.DIAMOND}))
_ARMOUR_MEND = (B.IRON_INGOT, B.GOLD_INGOT, B.DIAMOND)
_WORDS = ("kor", "vel", "ith", "an", "sul", "dra", "mo", "rin", "tes", "ul", "far", "nok", "ere", "zal", "ov", "qua")


def cat_of(item: int) -> str:
    """What sort of thing an item is to the enchants ("" for none)."""
    info = B.tool_info(item)
    if info is not None:
        return ("pick", "axe", "shovel", "sword")[info[1]]
    if B.hoe_material(item) is not None:
        return "hoe"
    arm = B.armor_info(item)
    if arm is not None:
        return ARMOUR[arm[1]]
    return {B.BOW: "bow", B.FISHING_ROD: "rod", B.SHIELD: "shield", B.SHEARS: "shears", B.RUNE_BOOK: "book"}.get(item, "")


def can_bear(item: int, eid: int) -> bool:
    c = cat_of(item)
    return eid in ENCHANTS and (c == "book" or c in ENCHANTS[eid][3])


def clash(a: int, b: int) -> bool:
    """Two enchants that may not be on one thing together."""
    return a != b and any(a in g and b in g for g in EXCLUSIVE)


def ench_text(eid: int, lv: int) -> str:
    name, top = ENCHANTS[eid][1], ENCHANTS[eid][2]
    return name if top == 1 else f"{name} {ROMAN[min(lv, 8)]}"


def tooltip_lines(item: int, damage: int) -> list[str]:
    """The name of a thing and, under it, what it bears."""
    lines = [B.item_name(item, damage)]
    if cat_of(item):
        lines += [ench_text(e, lv) for e, lv in B.enchants_of(damage) if e in ENCHANTS]
    return lines


def shimmers(item: int, damage: int) -> bool:
    return bool(damage) and bool(cat_of(item)) and bool(B.enchants_of(damage))


def shelves_near(get, pos: tuple) -> int:  # noqa: ANN001 - get(x, y, z)
    """Bookshelves round a bench, one block away from it (in the ring two out), on its level and the one above."""
    x, y, z = pos
    n = 0
    for dx in range(-2, 3):
        for dz in range(-2, 3):
            if max(abs(dx), abs(dz)) == 2:
                n += (get(x + dx, y, z + dz) == B.BOOKSHELF) + (get(x + dx, y + 1, z + dz) == B.BOOKSHELF)
    return min(n, SHELF_MAX)


def _level_for(power: int, top: int) -> int:
    return max(1, min(top, 1 + (power - 1) * top // 30))


def roll(seed: int, item: int, shelves: int) -> list[tuple[int, list]]:
    """The bench's three offers for an item: [(levels it costs, [(enchant, level), ...])]. Always the same for the
    same seed, item and shelves."""
    if not cat_of(item):
        return []
    rnd = random.Random(f"bench:{int(seed)}:{int(item)}:{int(shelves)}")
    base = rnd.randint(1, 8) + shelves // 2 + rnd.randint(0, shelves)
    costs = [max(base // 3, 1), base * 2 // 3 + 1, max(base, shelves * 2)]
    for k in range(BENCH_COLS):  # (rising, and never less than the levels an offer takes)
        costs[k] = max(costs[k], k + 1, costs[k - 1] + 1 if k else 0)
    pool = [e for e in ENCHANTS if can_bear(item, e)]
    out = []
    for cost in costs:
        power = cost + 1 + rnd.randint(0, 4)
        picked: list = []
        while True:
            free = [e for e in pool if all(e != p and not clash(e, p) for p, _l in picked)]
            if not free:
                break
            total = sum(ENCHANTS[e][4] for e in free)
            r = rnd.uniform(0, total)
            for e in free:
                r -= ENCHANTS[e][4]
                if r <= 0:
                    break
            picked.append((e, _level_for(power, ENCHANTS[e][2])))
            if len(picked) >= B.ENCH_SLOTS or rnd.random() >= (power + 1) / 50:
                break
            power //= 2
        out.append((cost, picked))
    return out


def random_book(rng, power: int) -> list:  # noqa: ANN001 - a numpy Generator
    """A rune book with one enchant on it (from a chest, a line, a scholar), the higher ``power`` the better."""
    eids = sorted(ENCHANTS)
    weights = [ENCHANTS[e][4] for e in eids]
    e = eids[int(rng.choice(len(eids), p=[w / sum(weights) for w in weights]))]
    lv = _level_for(int(rng.integers(1, max(2, power) + 1)), ENCHANTS[e][2])
    return [B.RUNE_BOOK, 1, B.with_enchants(0, [(e, lv)])]


def words(seed: int, k: int) -> str:
    rnd = random.Random(f"words:{seed}:{k}")
    return " ".join(rnd.choice(_WORDS) for _ in range(3))


def merge(base: list, extra: list, item: int) -> tuple[list | None, str]:
    """Enchants of two things made one (the smith's block): (the result, or None and why not)."""
    out = list(base)
    for e, lv in extra:
        if e not in ENCHANTS or not can_bear(item, e):
            continue
        for p, _l in out:
            if clash(e, p):
                return None, f"{ENCHANTS[e][1]} and {ENCHANTS[p][1]} do not go together"
        for k, (p, pl) in enumerate(out):
            if p == e:
                out[k] = (e, min(ENCHANTS[e][2], pl + 1 if pl == lv else max(pl, lv)))
                break
        else:
            out.append((e, lv))
    if len(out) > B.ENCH_SLOTS:
        return None, "No room for more enchants"
    return out, ""


def mend_with(item: int) -> frozenset:
    info = B.tool_info(item)
    if info is not None:
        return _TOOL_MEND[info[0]]
    m = B.hoe_material(item)
    if m is not None:
        return _TOOL_MEND[m]
    arm = B.armor_info(item)
    if arm is not None:
        return frozenset({_ARMOUR_MEND[arm[0]]})
    return {B.BOW: frozenset({B.STRING}), B.FISHING_ROD: frozenset({B.STRING}), B.SHIELD: frozenset(I.PLANKS),
            B.SHEARS: frozenset({B.IRON_INGOT})}.get(item, frozenset())


def smith(a: list | None, b: list | None, name: str) -> tuple[list | None, int, int, str]:
    """What the smith's block makes of ``a`` (left) and ``b`` (right) with a new name: (result, levels, how many of
    ``b`` it takes, why not)."""
    if a is None:
        return None, 0, 0, ""
    item, dmg = a[0], a[2]
    md = B.max_damage(item)
    out, cost, take = [item, a[1], dmg], 0, 0
    if b is not None:
        if b[0] == item and (md or item == B.RUNE_BOOK):
            ench, why = merge(B.enchants_of(dmg), B.enchants_of(b[2]), item)
            if ench is None:
                return None, 0, 0, why
            wear = B.wear_of(dmg)
            if md:
                mw = B.max_wear(item, dmg)
                wear = max(0, wear - (mw - B.wear_of(b[2])) - mw * 12 // 100)
                cost += 2
            out[2] = B.with_enchants((dmg & ~0xFFFF) | wear, ench)
            cost += sum(lv for _e, lv in B.enchants_of(b[2])) * 2
            take = 1
        elif b[0] == B.RUNE_BOOK and B.enchants_of(b[2]) and cat_of(item):
            ench, why = merge(B.enchants_of(dmg), B.enchants_of(b[2]), item)
            if ench is None:
                return None, 0, 0, why
            if ench == B.enchants_of(dmg):
                return None, 0, 0, "Nothing on that book fits this"
            out[2] = B.with_enchants(dmg, ench)
            cost += sum(lv for _e, lv in B.enchants_of(b[2])) * 2
            take = 1
        elif md and b[0] in mend_with(item) and B.wear_of(dmg) > 0:
            mw = B.max_wear(item, dmg)
            per = max(1, mw // 4)
            take = min(b[1], math.ceil(B.wear_of(dmg) / per))
            out[2] = (dmg & ~0xFFFF) | max(0, B.wear_of(dmg) - per * take)
            cost += take
        else:
            return None, 0, 0, "These do not go together"
    name = "".join(ch for ch in name if ch in B.NAME_CHARS)[:B.NAME_MAX].strip()
    if name != B.name_of(dmg) and (name or B.name_of(dmg)):
        out[2] = B.with_name(out[2], name)
        cost += 1
    if out == [item, a[1], dmg]:
        return None, 0, 0, ""
    return out, max(cost, 1), take, ""


def grind(a: list | None, b: list | None) -> tuple[list | None, int]:
    """What the whetwheel makes of one or two things: (result, experience points it gives back)."""
    if a is None and b is None:
        return None, 0
    if a is None or b is None:
        s = a or b
        ench = B.enchants_of(s[2]) if cat_of(s[0]) else []
        if not ench:
            return None, 0
        xp = sum(lv * 4 + 2 for _e, lv in ench)
        return [s[0], s[1], B.with_enchants(s[2], [])], xp
    if a[0] != b[0] or not B.max_damage(a[0]):
        return None, 0
    md = B.max_damage(a[0])
    wear = max(0, md - (md - B.wear_of(a[2])) - (md - B.wear_of(b[2])) - md * 5 // 100)
    xp = sum(lv * 4 + 2 for s in (a, b) for _e, lv in B.enchants_of(s[2]))
    return [a[0], 1, B.with_name(wear, B.name_of(a[2]))], xp


class EnchantMixin:
    """The bench, the smith's block, the whetwheel, and what enchants do."""

    bench_pos: tuple | None = None
    smith_name = ""
    smith_typing = False
    _ench_seed = 0

    def _reset_enchants(self) -> None:
        self.sta_slots: list = [None, None]  # the smith's block or the whetwheel: what lies on it
        self.smith_name, self.smith_typing, self.smith_why = "", False, ""

    # --- what the player bears ---------------------------------------------------------------------------------------

    def held_ench(self, key: str) -> int:
        s = self.inv.held
        return B.ench_level(s[2], E[key]) if s and s[2] and cat_of(s[0]) not in ("", "book") else 0

    def worn_ench(self, key: str) -> int:
        """The levels of an enchant over all the armour worn."""
        e = E[key]
        return sum(B.ench_level(s[2], e) for s in self.inv.armor if s is not None and s[2])

    def piece_ench(self, piece: int, key: str) -> int:
        s = self.inv.armor[piece]
        return B.ench_level(s[2], E[key]) if s is not None and s[2] else 0

    # --- the seed the bench rolls from ---------------------------------------------------------------------------------

    def ench_seed(self) -> int:
        if getattr(self, "joined", False):
            return self._ench_seed  # (the host's word; 0 while it is asked for)
        if not self._ench_seed:
            r = self.record if isinstance(getattr(self, "record", None), dict) else {}
            s = r.get("ench_seed")
            self._ench_seed = s if type(s) is int and 0 < s < (1 << 31) else int(self.rng.integers(1, 1 << 30))
            r["ench_seed"] = self._ench_seed
        return self._ench_seed

    def new_ench_seed(self) -> None:
        if getattr(self, "joined", False):  # the host rolls it on and says what it is now
            self._ench_seed = 0
            self._say_host({"t": "ench", "n": 1})
            return
        self._ench_seed = int(self.rng.integers(1, 1 << 30))
        if isinstance(getattr(self, "record", None), dict) and getattr(self, "_actor", None) is None:
            self.record["ench_seed"] = self._ench_seed

    # --- the bench ---------------------------------------------------------------------------------------------------

    def bench_shelves(self) -> int:
        return shelves_near(self.world.get, self.bench_pos) if self.bench_pos is not None and self.world else 0

    def rune_slot_takes(self, k: int, item: int) -> bool:
        return item == B.GEM if k == 1 else bool(cat_of(item))

    def rune_rows(self) -> list:
        """The bench's offers for what lies on it: (levels, enchants, can it be paid for now)."""
        s, gem = self.rune_slots
        if s is None or B.enchants_of(s[2]) or s[1] != 1:
            return []
        lvl = self.level()[0]
        gems = gem[1] if gem is not None and gem[0] == B.GEM else 0
        seed = self.ench_seed()
        return [(cost, ench, self.creative or (lvl >= cost and gems >= k + 1))
                for k, (cost, ench) in enumerate(roll(seed, s[0], self.bench_shelves()) if seed else [])]

    def apply_rune(self, k: int) -> bool:
        """Put the k-th offer on the thing on the bench."""
        rows = self.rune_rows()
        if not 0 <= k < len(rows) or not rows[k][1]:
            return False
        cost, ench, ok = rows[k]
        if not ok:
            self.sfx.play("click", 0.4)
            return False
        s = self.rune_slots[0]
        if not self.creative:
            self.spend_levels(k + 1)
            gem = self.rune_slots[1]
            gem[1] -= k + 1
            if gem[1] <= 0:
                self.rune_slots[1] = None
        s[2] = B.with_enchants(s[2], ench)
        self.new_ench_seed()
        self.sfx.play("enchant", 0.8)
        self.particles.puff(self.player.x, self.player.y + 1.4, self.player.z, (190, 120, 255), 16, 0.12)
        self.award("rune")
        return True

    def rune_row_rect(self, k: int) -> QRect:
        ox, oy = self.panel_origin()
        return QRect(ox + 60, oy + 14 + k * 20, 108, 19)

    def rune_row_at(self, gx: float, gy: float) -> int | None:
        for k in range(len(self.rune_rows())):
            if self.rune_row_rect(k).contains(int(gx), int(gy)):
                return k
        return None

    def paint_bench(self, p: QPainter, ox: int, oy: int) -> list | None:
        """The right side of the bench: three offers. The hint (lines) for the row under the mouse."""
        dark = (64, 64, 64)
        G.draw_text(p, ox + 8, oy + 4, "Rune Bench", dark, False)
        shelves = self.bench_shelves()
        G.draw_text(p, ox + 168, oy + 4, f"Level {self.level()[0]}", (40, 110, 40), False, align="right")
        G.draw_text(p, ox + 22, oy + 39, "+", dark, False, align="center")
        G.draw_text(p, ox + 8, oy + 70, f"{shelves} shelves", (96, 80, 120), False)
        rows = self.rune_rows()
        if not rows:
            for i, line in enumerate(("Lay a tool, a weapon, armour", "or a blank rune book on it,", "and trade gems under it.")):
                G.draw_text(p, ox + 114, oy + 22 + i * 11, line, (96, 96, 96), False, align="center")
            return None
        mx, my = self.mouse_gui
        hint = None
        seed = self.ench_seed()
        for k, (cost, ench, ok) in enumerate(rows):
            r = self.rune_row_rect(k)
            hover = r.contains(int(mx), int(my))
            p.fillRect(r, QColor(92, 74, 130) if hover and ok else QColor(110, 104, 118))
            p.fillRect(r.adjusted(1, 1, -1, -1), QColor(66, 44, 104) if ok else QColor(88, 84, 92))
            G.draw_text(p, r.x() + 4, r.y() + 2, words(seed, k), (200, 170, 255) if ok else (150, 140, 160), False)
            G.draw_text(p, r.x() + r.width() - 4, r.y() + 10, str(cost), (128, 255, 32) if ok else (176, 96, 88), False,
                        align="right")
            for d in range(k + 1):  # the gems it takes
                p.fillRect(QRectF(r.x() + 4 + d * 4, r.y() + 13, 3, 3), QColor(60, 220, 150))
            if hover:
                e, lv = ench[0]
                hint = [f"{ench_text(e, lv)} . . . ?" if len(ench) > 1 else f"{ench_text(e, lv)} ?",
                        f"needs level {cost}; takes {k + 1} level{'s' if k else ''} and {k + 1} gem{'s' if k else ''}"]
                if not ok:
                    hint.append("not enough levels or gems" if not self.creative else "")
        return hint

    # --- the smith's block and the whetwheel ----------------------------------------------------------------------

    def station_result(self) -> tuple[list | None, int, int]:
        a, b = self.sta_slots
        if self.overlay == "smith":
            out, cost, take, why = smith(a, b, self.smith_name)
            self.smith_why = why
            return out, cost, take
        out, xp = grind(a, b)
        return out, xp, 1

    def _lay_smith(self, ox: int, oy: int) -> list:
        return [(("sta", 0), ox + 27, oy + 47), (("sta", 1), ox + 76, oy + 47), (("sto",), ox + 134, oy + 47)]

    def _lay_whet(self, ox: int, oy: int) -> list:
        return [(("sta", 0), ox + 49, oy + 19), (("sta", 1), ox + 49, oy + 40), (("sto",), ox + 129, oy + 30)]

    def station_take(self, shift: bool) -> None:
        """The thing made, out of the smith's block or the whetwheel: paid for, what made it used up."""
        out, n, take = self.station_result()
        if out is None or (self.cursor is not None and not shift):
            return
        if self.overlay == "smith":
            if not self.creative and self.level()[0] < n:
                self.sfx.play("click", 0.4)
                return
            if not self.creative:
                self.spend_levels(n)
            a, b = self.sta_slots
            self.sta_slots[0] = None
            if b is not None and take:
                b[1] -= take
                if b[1] <= 0:
                    self.sta_slots[1] = None
            self.smith_name = ""
            self.sfx.play("smith", 0.8)
            self.award("smith")
        else:
            self.sta_slots = [None, None]
            self.gain_xp(n)
            self.sfx.play("whet", 0.8)
            self.award("grind")
        if shift:
            left = self.inv.add(*out)
            if left:
                self._spawn_drop(self.player.x, self.player.y + 1.2, self.player.z, [out[0], left, out[2]])
        else:
            self.cursor = out

    def paint_station(self, p: QPainter, ox: int, oy: int) -> list | None:
        dark = (64, 64, 64)
        out, n, _take = self.station_result()
        if self.overlay == "smith":
            G.draw_text(p, ox + 8, oy + 4, "Smith's Block", dark, False)
            G.draw_text(p, ox + 168, oy + 4, f"Level {self.level()[0]}", (40, 110, 40), False, align="right")
            box = QRect(ox + 60, oy + 18, 108, 13)
            p.fillRect(box, QColor(160, 160, 160) if self.smith_typing else QColor(110, 110, 110))
            p.fillRect(box.adjusted(1, 1, -1, -1), QColor(20, 20, 20))
            shown = self.smith_name or ("" if self.smith_typing else "Name ...")
            cur = "_" if self.smith_typing and int(self.time * 2) % 2 == 0 else ""
            G.draw_text(p, box.x() + 4, box.y() + 3, shown + cur,
                        (255, 255, 255) if self.smith_name else (130, 130, 130), False)
            G.draw_text(p, ox + 59, oy + 51, "+", dark, False, align="center")
            self._paint_arrow(p, ox + 101, oy + 46, 1.0, faint=out is None)
            if out is not None:
                ok = self.creative or self.level()[0] >= n
                G.draw_text(p, ox + 168, oy + 68, f"Cost: {n} level{'s' if n != 1 else ''}",
                            (128, 255, 32) if ok else (230, 90, 80), True, align="right")
            elif self.smith_why:
                G.draw_text(p, ox + 88, oy + 68, self.smith_why, (200, 60, 50), False, align="center")
        else:
            G.draw_text(p, ox + 8, oy + 4, "Whetwheel", dark, False)
            self._paint_arrow(p, ox + 92, oy + 30, 1.0, faint=out is None)
            if out is not None and n:
                G.draw_text(p, ox + 168, oy + 62, f"+{n} experience", (128, 255, 32), True, align="right")
        return None

    def station_key(self, key: int, event) -> bool:  # noqa: ANN001
        """Typing a name at the smith's block: True when the key was taken for it."""
        if self.overlay != "smith" or not self.smith_typing:
            return False
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.smith_typing = False
        elif key == Qt.Key.Key_Backspace:
            self.smith_name = self.smith_name[:-1]
        elif key == Qt.Key.Key_Escape:
            self.smith_typing = False
        else:
            text = event.text() if event is not None else ""
            if text and all(ch in B.NAME_CHARS for ch in text):
                self.smith_name = (self.smith_name + text)[:B.NAME_MAX]
        return True

    def station_box_click(self, gx: float, gy: float) -> bool:
        if self.overlay == "smith":
            ox, oy = self.panel_origin()
            self.smith_typing = QRect(ox + 60, oy + 18, 108, 13).contains(int(gx), int(gy))
            return self.smith_typing
        return False

    # --- what the enchants do --------------------------------------------------------------------------------------

    def dig_scale(self, t: float, b: int) -> float:
        k = self.held_ench("swift")
        if k and t > 0 and math.isfinite(t):
            t = max(0.05, math.ceil(t / (1.0 + 0.5 * k) * 20 - 1e-6) / 20)
        return super().dig_scale(t, b)

    def blow(self, dmg: float, m) -> float:  # noqa: ANN001
        k = self.held_ench("keen")
        return super().blow(dmg + (1.0 + 1.0 * k if k else 0.0), m)

    def bow_damage(self, dmg: float) -> float:
        k = self.held_ench("draw")
        return super().bow_damage(dmg * (1.0 + 0.25 * k) if k else dmg)

    def draw_seconds(self) -> float:
        return 0.9 * (1.0 - 0.2 * self.held_ench("quickdraw"))

    def arrow_spared(self) -> bool:
        """Endless: a bow that keeps its arrow (one must be carried)."""
        return self.held_ench("endless") > 0 and self.inv.count(B.ARROW) > 0

    def arrow_fire(self) -> bool:
        return self.held_ench("flamebolt") > 0

    def attack(self) -> None:
        m = self.target_mob
        before = m.health if m is not None else 0.0
        shove, kindle, plunder = self.held_ench("shove"), self.held_ench("kindle"), self.held_ench("plunder")
        super().attack()
        if m is None or m.health >= before:
            return
        if plunder:
            m.plunder = plunder
        if kindle and not m.dead:
            m.burning = max(m.burning, 4.0 * kindle)
        if shove and not m.dead:
            p = self.player
            dx, dz = m.x - p.x, m.z - p.z
            d = math.hypot(dx, dz) or 1.0
            m.vx += dx / d * 0.5 * shove
            m.vz += dz / d * 0.5 * shove
            m.vy = max(m.vy, 0.25)

    def _mob_drops(self, m) -> None:  # noqa: ANN001
        super()._mob_drops(m)
        k = getattr(m, "plunder", 0)
        if k and m.baby <= 0:
            from app.arcade.games.blockcraft.entities import MOB_DROPS

            for item, _lo, hi in MOB_DROPS.get(m.kind, []):
                extra = int(self.rng.integers(0, k + 1)) if hi > 0 else 0
                if extra:
                    self._spawn_drop(m.x, m.y + 0.5, m.z, I.stack(item, extra))

    def guard_cut(self, cause: str) -> float:
        """What the armour's guarding enchants take off a blow of this kind (0..0.8); Ward, which softens every blow
        of a creature or a blast, is reckoned with the armour itself (play.py)."""
        key = {"fire": "flameguard", "lava": "flameguard", "explosion": "blastguard", "shot": "arrowguard"}.get(cause)
        return min(0.8, 0.08 * self.worn_ench(key)) if key else 0.0

    def damage(self, amount: float, cause: str = "") -> None:
        amount *= 1.0 - self.guard_cut(cause)
        super().damage(amount, "mob" if cause == "shot" else cause)

    def thorns(self, m) -> None:  # noqa: ANN001 - a creature has just struck the player
        k = self.piece_ench(1, "thornhide")
        if k and m is not None and not m.dead and self.rng.random() < 0.15 * k + 0.15:
            m.damage(1.0 + int(self.rng.integers(0, 2 + k)), self.player.x, self.player.z)
            self.sfx.play("attack", 0.5)

    def fall_after(self, fall: float) -> float:
        k = self.piece_ench(3, "lightfoot")
        return max(0.0, fall - 1.5 * k) * (1.0 - 0.12 * k) if k else fall

    def gain_xp(self, points: int) -> None:
        # Mending: what is gathered goes first to mend what is held or worn (two wear a point)
        if points > 0 and not self.creative:
            for s in [self.inv.held, *self.inv.armor, self.inv.slots[36] if len(self.inv.slots) > 36 else None]:
                if s is not None and s[2] and B.ench_level(s[2], E["mending"]) and B.wear_of(s[2]) > 0 and points > 0:
                    use = min(points, (B.wear_of(s[2]) + 1) // 2)
                    s[2] -= min(B.wear_of(s[2]), use * 2)
                    points -= use
        super().gain_xp(points)

    def shield_wear(self, amount: float) -> tuple[int, float]:
        """(the wear a blocked blow puts on the shield, how heavy a blow knocks it aside)."""
        k = 0
        for s in (self.inv.held, self.inv.slots[36] if len(self.inv.slots) > 36 else None):
            if s is not None and s[0] == B.SHIELD and s[2]:
                k = max(k, B.ench_level(s[2], E["steadfast"]))
        return max(1, (1 + int(amount) // 3) - k), 8.0 + 3.0 * k

    def bite_time(self, t: float) -> float:
        return super().bite_time(t * (1.0 - 0.2 * self.held_ench("quickbite")))

    def fish_catch(self, luck: int = 0) -> list:
        luck = max(luck, self.held_ench("luckyline"))
        if self.rng.random() < 0.008 + 0.012 * luck:  # now and then a rune book comes up, enchanted
            self.award("book")
            return random_book(self.rng, 8 + 6 * luck)
        return super().fish_catch(luck)

    def game_tick(self) -> None:
        p = self.player
        if p is not None:
            p.swim_boost = 1.0 + 0.35 * self.piece_ench(3, "seafoot")
        air = self.air
        super().game_tick()
        k = self.piece_ench(0, "tidegill")
        if k and self.air == air - 1 and self.tick_count % (k + 1):
            self.air = air  # Tidegill: under water, only one tick in (level + 1) takes breath


__all__ = ["E", "ENCHANTS", "EXCLUSIVE", "EnchantMixin", "can_bear", "cat_of", "clash", "ench_text", "grind",
           "merge", "roll", "shelves_near", "shimmers", "smith", "tooltip_lines"]
