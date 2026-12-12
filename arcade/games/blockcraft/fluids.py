"""Running water and running lava.

A source (still water, a pool of lava) spreads running fluid over the ground, one block a step and a little lower
each block: water seven blocks (eight in a line, the source with them), lava three in the Overworld and seven in the
Deep. Over an edge it falls straight down as a full column, and where it lands it spreads again. Running fluid heads
for the nearest way down within a few blocks, and spreads evenly where there is none. Running water with two
sources beside it and something solid (or a source) under it becomes a source itself: a pool two by two never runs
dry. Take a source away and what it fed dries up, step by step from the source's end.

Where they meet: water beside or over running lava cools it to cobblestone, a pool of lava to obsidian, and lava
that falls onto water turns that water to stone.

Nothing is looked at until something changes: the game ``poke``s the cells around every changed block, and a fluid
there takes its step some ticks later (water 5, lava 30, lava in the Deep 10). No tick looks at more than ``BUDGET``
cells (the rest wait for the next one), so a pour across a wide plain costs every frame the same small amount."""

from __future__ import annotations

import numpy as np

from app.arcade.games.blockcraft import blocks as B

SOFT = B.KIND == B.K_CROSS  # what a fluid runs into (water washes it away): air and every plant on land
SOFT[B.AIR] = True
SOFT[B.WATER_PLANTS] = False
SOFT[list(B.DOORS)] = False  # (a door, open or shut, holds water back)
WATER_RATE, LAVA_RATE, DEEP_LAVA_RATE = 5, 30, 10  # game ticks between two steps of each running fluid
BUDGET = 64  # the most fluid cells one tick looks at
RUNNING = (B.FLUID_OF >= 0) & (B.AMOUNT < 8)  # running water and running lava (what an old save may hold)
_SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
_AROUND = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1), (0, 0, 0))
_COOLS = ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (0, -1, 0))  # where water cools lava: beside it, under it
_WARMS = ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (0, 1, 0))  # ... where lava meets that water
_SOFT = [bool(v) for v in SOFT]
_SOLID = [bool(v) for v in B.SOLID]
_KIND = [int(v) for v in B.FLUID_OF]  # -1 none, 0 water, 1 lava
_AMOUNT = [int(v) for v in B.AMOUNT]  # 8 a source (or a water plant), 7..1 running
_SOURCE = (B.WATER, B.LAVA)
_RUN = (B.FLOW, B.LAVA_FLOW)  # + level
_RANK = [0] * B.NB  # which of two things a step puts in one cell stays: the stone, else the most fluid
for _b in range(B.NB):
    _RANK[_b] = 20 if _b in (B.STONE, B.COBBLE, B.OBSIDIAN) else _AMOUNT[_b]


def _put(new: dict, cell: tuple, b: int) -> None:
    old = new.get(cell)
    if old is None or _RANK[b] > _RANK[old]:
        new[cell] = b


class Water:
    """The fluid cells waiting for their next step (the name is older than the lava that runs too)."""

    def __init__(self) -> None:
        self.queue: set[tuple[int, int, int]] = set()  # cells poked since the last tick
        self.due: dict[int, list] = {}  # tick -> the fluid cells that take a step then
        self.when: dict[tuple[int, int, int], int] = {}  # ... and the other way round
        self.cooled: list[tuple[int, int, int]] = []  # where water met lava in the last step (the hiss and the steam)
        self.looked = 0  # cells the last step looked at (for the measures)
        self.shrunk: set[tuple[int, int, int]] = set()  # running cells that dried a little at their last step

    def poke(self, x: int, y: int, z: int) -> None:
        add = self.queue.add
        for dx, dy, dz in _AROUND:
            add((x + dx, y + dy, z + dz))

    def busy(self) -> bool:
        return bool(self.queue or self.when)

    def step(self, world, tick: int = 0, deep: bool = False, budget: int = BUDGET) -> tuple[list, list]:  # noqa: ANN001, C901, PLR0912
        """One tick: (block changes for ``World.set_many``, plants washed away as (x, y, z, block))."""
        get = world.get
        self.cooled = []
        self.looked = 0
        wake = getattr(world, "wake", None)
        if wake:  # running fluid in land just loaded (an old save's): it looks again under these rules
            self.queue.update(wake)
            wake.clear()
        when, due = self.when, self.due
        if self.queue:
            later = (WATER_RATE - 1, (DEEP_LAVA_RATE if deep else LAVA_RATE) - 1)  # (poked the tick before)
            for c in self.queue:
                k = _KIND[get(*c)]
                if k >= 0 and c not in when:
                    t = tick + later[k]
                    when[c] = t
                    due.setdefault(t, []).append(c)
            self.queue = set()
        if not due:
            return [], []
        cells: list = []
        for t in sorted(due):
            if t > tick or len(cells) >= budget:
                break
            group = due[t]
            room = budget - len(cells)
            if len(group) <= room:
                cells += group
                del due[t]
            else:  # (the rest wait for the next tick)
                cells += group[:room]
                due[t] = group[room:]
        for c in cells:
            when.pop(c, None)
        self.looked = len(cells)
        new: dict = {}
        washed = []
        drops = (1, 1 if deep else 2)
        shrunk = self.shrunk
        reach = (4, 4 if deep else 2)
        for x, y, z in cells:
            b = get(x, y, z)
            k = _KIND[b]
            if k < 0:
                continue
            if k == 1:  # lava with water beside or over it cools
                if any(_KIND[get(x + dx, y + dy, z + dz)] == 0 for dx, dy, dz in _WARMS):
                    self._cool(new, (x, y, z), b)
                    continue
            else:  # ... and so does lava beside or under water
                for dx, dy, dz in _COOLS:
                    n = get(x + dx, y + dy, z + dz)
                    if _KIND[n] == 1:
                        self._cool(new, (x + dx, y + dy, z + dz), n)
            amt = _AMOUNT[b]
            fall = _KIND[get(x, y + 1, z)] == k  # (running fluid under more of it falls)
            if amt < 8:  # running fluid holds what its neighbours give it
                want = self._fed(get, x, y, z, k, drops[k], fall)
                nb = _SOURCE[k] if want == 8 else _RUN[k] + want if want else B.AIR
                was = (x, y, z) in shrunk
                if was:
                    shrunk.discard((x, y, z))
                if nb != b:
                    _put(new, (x, y, z), nb)
                    if want < amt:  # drying up: while it shrinks it gives nothing away, so a run dries from its
                        if want:  # source's end and never washes back to where the source stood
                            shrunk.add((x, y, z))
                        continue
                    amt = want
                elif was:
                    continue  # (the step after it shrank: still nothing to give)
            # where it goes: down where it can, else (on the ground, or a source) out to the sides
            if y > 0:
                under = get(x, y - 1, z)
                if _SOFT[under]:
                    _put(new, (x, y - 1, z), _RUN[k] + 7)
                    if k == 0 and under != B.AIR:
                        washed.append((x, y - 1, z, under))
                    continue
                ku = _KIND[under]
                if ku == k and amt < 8:
                    continue  # running onto more of itself: it joins it
                if ku == 0 and k == 1:  # lava falling onto water: that water turns to stone
                    _put(new, (x, y - 1, z), B.STONE)
                    self.cooled.append((x, y - 1, z))
                    continue
            out = (8 if amt == 8 or fall else amt) - drops[k]
            if out <= 0:
                continue
            run = _RUN[k] + out
            room = 0  # the sides it could still run to
            for i, (dx, dz) in enumerate(_SIDES):
                n = get(x + dx, y, z + dz)
                if _SOFT[n] or (_KIND[n] == k and _AMOUNT[n] < out):
                    room |= 1 << i
            if not room:
                continue
            room &= self._ways(get, x, y, z, k, reach[k])
            for i, (dx, dz) in enumerate(_SIDES):
                if room >> i & 1:
                    cell = (x + dx, y, z + dz)
                    _put(new, cell, run)
                    n = get(*cell)
                    if k == 0 and n != B.AIR and _SOFT[n]:
                        washed.append((*cell, n))
        changes = [(x, y, z, b) for (x, y, z), b in new.items() if get(x, y, z) != b]
        for x, y, z, _b in changes:
            self.poke(x, y, z)
        keep = {(x, y, z) for x, y, z, _b in changes}
        return changes, [w for w in washed if w[:3] in keep and new[w[:3]] != w[3]]

    def _cool(self, new: dict, cell: tuple, lava: int) -> None:
        _put(new, cell, B.OBSIDIAN if lava == B.LAVA else B.COBBLE)
        self.cooled.append(cell)

    @staticmethod
    def _fed(get, x: int, y: int, z: int, k: int, drop: int, fall: bool) -> int:  # noqa: ANN001
        """How much a running cell holds now: 8 a new source, 7 falling, else its fullest neighbour's less the drop
        (0: it dries up)."""
        best = sources = 0
        for dx, dz in _SIDES:
            n = get(x + dx, y, z + dz)
            if _KIND[n] != k:
                continue
            a = _AMOUNT[n]
            if a == 8:
                sources += 1
            elif _KIND[get(x + dx, y + 1, z + dz)] == k:
                a = 8  # a falling column feeds its sides as a source does
            best = max(best, a)
        if k == 0 and sources >= 2:
            under = get(x, y - 1, z)
            if _SOLID[under] or (_KIND[under] == 0 and _AMOUNT[under] == 8):
                return 8
        if fall:
            return 7
        return max(best - drop, 0)

    @staticmethod
    def _ways(get, x: int, y: int, z: int, k: int, reach: int) -> int:  # noqa: ANN001
        """The sides (bits of _SIDES) that lead soonest to a way down within ``reach`` blocks; all when none does."""

        def passes(px: int, pz: int) -> bool:
            n = get(px, y, pz)
            return _SOFT[n] or (_KIND[n] == k and _AMOUNT[n] < 8)

        layer: dict = {}
        for i, (dx, dz) in enumerate(_SIDES):
            if passes(x + dx, z + dz):
                layer[(x + dx, z + dz)] = 1 << i
        seen = set(layer)
        seen.add((x, z))
        for depth in range(reach):
            ways = 0
            for (px, pz), bits in layer.items():
                n = get(px, y - 1, pz)
                if _SOFT[n] or _KIND[n] >= 0:
                    ways |= bits
            if ways:
                return ways
            if depth == reach - 1:
                break
            nxt: dict = {}
            for (px, pz), bits in layer.items():
                for dx, dz in _SIDES:
                    q = (px + dx, pz + dz)
                    if q in nxt:
                        nxt[q] |= bits
                    elif q not in seen:
                        seen.add(q)
                        if passes(*q):
                            nxt[q] = bits
            if not nxt:
                break
            layer = nxt
        return 15


__all__ = ["BUDGET", "DEEP_LAVA_RATE", "LAVA_RATE", "RUNNING", "SOFT", "WATER_RATE", "Water", "np"]
