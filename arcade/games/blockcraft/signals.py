"""Signals: a lever, a button or a pressure plate gives one; signal dust laid on the ground carries it fifteen blocks,
a little weaker each block (and up or down a step); a signal lamp beside it lights, a door beside it opens.

Machines are built of a few more parts:

* a **signal torch** stands on a block and is lit until that block gets a signal (an inverter), a step late;
* a **repeater** passes a signal one way at full strength, one to four steps late (``delays``);
* a **power block** always gives a signal; an **observer** gives a short pulse out of its back when the block before
  its face changes;
* an ordinary solid block *carries* a signal: dust that runs into it or lies on it, a repeater that faces it, a torch
  under it or a lever on it power the block, and the block powers the lamps, pistons, doors and torches beside it
  (and, unless it only got its signal from dust, the dust beside it);
* a **piston** pushes the row of blocks before it (twelve at most) when it gets a signal and draws back when it loses
  it; a sticky one pulls the block back with it; a moving **slime block** takes every block it touches along.

The state of every machine is the blocks themselves (sixteen blocks of dust for the sixteen strengths, a lit and an
unlit torch, a piston's arm standing before it ...). What is still to happen lives here and is saved with the world
(``to_json`` / ``load``): the cells waiting to be looked at, the timers of buttons, torches, repeaters and observers,
and each repeater's delay.

Like the water (fluids.py), nothing is worked out until something changes: the game ``poke``s the cells around
every changed block; ``step`` (ten times a second) looks at the poked cells only, and at no more than ``CAP`` of
them: the rest wait for the next step, so a huge circuit settles over a few steps instead of stalling one."""

from __future__ import annotations

from app.arcade.games.blockcraft import blocks as B

CAP = 256  # cells looked at in one step, at most
REACH = 15  # blocks of dust a signal runs along
BUTTON_STEPS = 10  # steps a pressed button stays in (a second)
PLATE_STEPS = 3  # steps a pressure plate stays down after the last thing left it
PUSH_LIMIT = 12  # blocks a piston moves, at most
OBSERVER_DELAY, OBSERVER_PULSE = 1, 2  # steps before an observer's pulse, and how long it lasts
CLOCK_FLIPS, CLOCK_STEPS = 6, 100  # a torch or repeater that turns this often in so many steps is a clock
_LEVEL = [-1] * B.NB  # the signal in a block of dust (-1: not dust)
for _i, _b in enumerate(B.DUST_LEVELS):
    _LEVEL[_b] = _i
_ONTOP = [b in (B.LEVER_ON, B.BUTTON_ON, B.PLATE_ON, B.WOOD_PLATE_ON) for b in range(B.NB)]  # power what they stand on
_SOURCE = [_ONTOP[b] or b == B.POWER_BLOCK for b in range(B.NB)]  # give a signal to everything beside them
_TORCH = [b in (B.SIGNAL_TORCH, B.SIGNAL_TORCH_OFF) for b in range(B.NB)]
_TORCH_ON = [b == B.SIGNAL_TORCH for b in range(B.NB)]
_REP = [b - B.REPEATER if b in B.REPEATERS else -1 for b in range(B.NB)]  # direction, + 4 when on
_OBS = [b - B.OBSERVER if b in B.OBSERVERS else -1 for b in range(B.NB)]  # facing, + 6 while it pulses
_PIS = [(b - B.PISTON) % 6 if b in B.PISTONS or b in B.STICKY_PISTONS else -1 for b in range(B.NB)]  # facing
_HEAD = [b - B.PISTON_HEAD if b in B.PISTON_HEADS else -1 for b in range(B.NB)]
_SIGNAL = [b in B.SIGNAL_BLOCKS or b in B.MACHINE_BLOCKS for b in range(B.NB)]  # what the queue looks at
_SOLID = [bool(v) for v in B.SOLID]
_STANDS = [b in (B.LEVER, B.LEVER_ON, B.BUTTON, B.BUTTON_ON, *B.PLATES) for b in range(B.NB)]
_LAMP = [b in (B.LAMP, B.LAMP_ON) for b in range(B.NB)]
_DOOR = [b in B.DOORS for b in range(B.NB)]
_MACHINES = {*B.PISTONS, *B.STICKY_PISTONS, *B.OBSERVERS, B.POWER_BLOCK, B.SLIME_BLOCK, B.LAMP, B.LAMP_ON, B.TNT,
             B.BORDER}
_PLAIN = [bool(B.OPAQUE[b]) and b not in _MACHINES for b in range(B.NB)]  # a solid block that carries a signal
# what powers a block when it changes: the cells beside *that* block have to look again too
_EMITS = [_ONTOP[b] or b in (B.LEVER, B.BUTTON, B.PLATE, B.WOOD_PLATE) or _LEVEL[b] >= 0 or _TORCH[b] or _REP[b] >= 0
          or _OBS[b] >= 0 for b in range(B.NB)]
_JOINS = [_EMITS[b] or b == B.POWER_BLOCK for b in range(B.NB)]  # what a line of dust turns towards
# pistons: what gives way (and what of that is lost as an item), what never moves, what has things in it
_OPEN = [b == B.AIR or b == B.LAVA or bool(B.FLUID[b]) for b in range(B.NB)]
_FRAGILE = [B.KIND[b] == B.K_CROSS and b not in B.PISTON_HEADS and b not in B.DOORS and b not in B.PORTALS
            for b in range(B.NB)]
_FIXED = [b in (B.BEDROCK, B.OBSIDIAN, B.BORDER, B.RUNE_BENCH, B.DEEP_GATE, B.SKY_GATE, B.STORM_ALTAR, B.EMBER_ALTAR,
                B.BED, *B.PISTON_HEADS, *B.DOORS, *B.PORTALS) for b in range(B.NB)]
_CONTAINER = [B.CHEST <= b <= B.OLD_CHEST or B.FURNACE <= b < B.FURNACE + 8 for b in range(B.NB)]
_AROUND = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
_SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
_FACING = B.FACING
_REP_DIR = B.REPEATER_DIRS
# where dust joins dust: beside it, and one step up or down
_WIRE = _AROUND[:2] + _AROUND[4:] + tuple((dx, dy, dz) for dy in (1, -1) for dx, _, dz in _AROUND[:2] + _AROUND[4:])
_NEAR = tuple(dict.fromkeys(_AROUND + _WIRE + ((0, 0, 0),)))
_FAR = _NEAR[6:]


def _into(get, x: int, y: int, z: int, dx: int, dy: int, dz: int) -> bool:  # noqa: ANN001, PLR0913
    """Does the repeater or observer at (x, y, z) + (dx, dy, dz) give its signal into (x, y, z)?"""
    b = get(x + dx, y + dy, z + dz)
    r = _REP[b]
    if r >= 4:
        return _REP_DIR[r & 3] == (-dx, -dy, -dz)
    o = _OBS[b]
    return o >= 6 and _FACING[o - 6] == (dx, dy, dz)


def _strong(get, x: int, y: int, z: int) -> bool:  # noqa: ANN001
    """Is the solid block here powered by more than dust (so that it lights the dust beside it)?"""
    if _TORCH_ON[get(x, y - 1, z)] or _ONTOP[get(x, y + 1, z)]:
        return True
    return any(_into(get, x, y, z, dx, dy, dz) for dx, dy, dz in _AROUND)


def _points(get, x: int, y: int, z: int, dx: int, dz: int) -> bool:  # noqa: ANN001, PLR0913
    """Does the dust here run towards (dx, dz)? Not when it turns aside to something on either hand."""
    for px, pz in ((dz, dx), (-dz, -dx)):
        nx, nz = x + px, z + pz
        if _JOINS[get(nx, y, nz)] or _LEVEL[get(nx, y + 1, nz)] >= 0 or _LEVEL[get(nx, y - 1, nz)] >= 0:
            return False
    return True


def _weak(get, x: int, y: int, z: int) -> bool:  # noqa: ANN001
    """Is the solid block here powered at all: as ``_strong``, or by live dust on it or running into it?"""
    if _LEVEL[get(x, y + 1, z)] > 0 or _strong(get, x, y, z):
        return True
    return any(_LEVEL[get(x + dx, y, z + dz)] > 0 and _points(get, x + dx, y, z + dz, -dx, -dz) for dx, dz in _SIDES)


def powered(get, x: int, y: int, z: int, skip: tuple | None = None) -> bool:  # noqa: ANN001
    """Does the lamp, door or piston here get a signal from anything beside it (but from ``skip``'s side)?"""
    for d in _AROUND:
        if d == skip:
            continue
        dx, dy, dz = d
        b = get(x + dx, y + dy, z + dz)
        if _SOURCE[b] or _LEVEL[b] > 0 or (_TORCH_ON[b] and dy != 1):  # (a torch does not power what it stands on)
            return True
        if (_REP[b] >= 4 or _OBS[b] >= 6) and _into(get, x, y, z, dx, dy, dz):
            return True
        if _PLAIN[b] and _weak(get, x + dx, y + dy, z + dz):
            return True
    return False


class Signals:
    """The cells whose signal may have to change, and what is timed."""

    def __init__(self) -> None:
        self.queue: set[tuple[int, int, int]] = set()
        self.edges: set[tuple[int, int, int]] = set()  # ... because a signal beside them went on or off
        # position -> [steps left, what it turns to]: pressed buttons and plates, torches, repeaters, observers
        self.timers: dict[tuple[int, int, int], list] = {}
        self.delays: dict[tuple[int, int, int], int] = {}  # repeaters set to more than one step
        self.full = None  # game: does the chest or furnace at a position hold anything? (None: all of them do)
        self.height = 256
        self.work = 0  # cells looked at in the last step
        self.steps = 0
        self._flips: dict[tuple, list] = {}  # (not saved) position -> [turns, the step of the first]
        self._moved_pistons = 0

    # --- what is saved with the world -----------------------------------------------------------------------------

    def to_json(self) -> dict:
        return {"q": [list(p) for p in sorted(self.queue)], "e": [list(p) for p in sorted(self.edges)],
                "t": [[*p, int(v[0]), int(v[1])] for p, v in sorted(self.timers.items())],
                "d": [[*p, int(n)] for p, n in sorted(self.delays.items())]}

    def load(self, data) -> None:  # noqa: ANN001 - whatever the save holds
        if not isinstance(data, dict):
            return

        def cells(key: str, n: int) -> list:
            out = []
            rows = data.get(key)
            for row in rows[:4096] if isinstance(rows, list) else []:
                try:
                    vals = [int(v) for v in row[:n]]
                except (TypeError, ValueError):
                    continue
                if len(vals) == n:
                    out.append(vals)
            return out

        self.queue = {tuple(v) for v in cells("q", 3)}
        self.edges = {tuple(v) for v in cells("e", 3)} & self.queue
        self.timers = {tuple(v[:3]): [max(1, min(v[3], 100)), v[4] & 255] for v in cells("t", 5)}
        self.delays = {tuple(v[:3]): min(max(v[3], 1), 4) for v in cells("d", 4)}

    # --- what the game tells --------------------------------------------------------------------------------------

    def poke(self, get, x: int, y: int, z: int, deep: bool = False) -> None:  # noqa: ANN001 - World.get
        """A block changed here: whatever signal block is near has to look again (``deep``: the block that changed
        gives or gave a signal, so what stands beside the solid blocks around it has to look too)."""
        add, timers = self.queue.add, self.timers
        for dx, dy, dz in _AROUND:
            n = (x + dx, y + dy, z + dz)
            b = get(*n)
            if _SIGNAL[b]:
                add(n)
            o = _OBS[b]
            if 0 <= o < 6:
                if _FACING[o] == (-dx, -dy, -dz) and n not in timers:
                    timers[n] = [OBSERVER_DELAY, 1]  # an observer saw it
            elif deep and _PLAIN[b]:
                for ex, ey, ez in _AROUND:
                    m = (n[0] + ex, n[1] + ey, n[2] + ez)
                    if _SIGNAL[get(*m)]:
                        add(m)
        for dx, dy, dz in _FAR:
            if _SIGNAL[get(x + dx, y + dy, z + dz)]:
                add((x + dx, y + dy, z + dz))

    @staticmethod
    def emits(block: int) -> bool:
        """Is this a block that gives a signal to others (``poke`` wants ``deep`` when one comes or goes)?"""
        return _EMITS[block]

    def edge(self, get, x: int, y: int, z: int) -> None:  # noqa: ANN001
        """A signal went on or off here (a lever thrown, a button pressed): doors beside it follow it."""
        for dx, dy, dz in _AROUND:
            p = (x + dx, y + dy, z + dz)
            if _SIGNAL[get(*p)]:
                self.queue.add(p)
                self.edges.add(p)

    def press(self, pos: tuple, steps: int = BUTTON_STEPS) -> None:
        """A button was pressed, or something stands on a pressure plate: it springs back in ``steps``."""
        self.timers[pos] = [steps, 0]

    def delay(self, pos: tuple) -> int:
        return self.delays.get(pos, 1)

    def turn_delay(self, pos: tuple) -> int:
        """Set a repeater one step slower (four at most, then one again); gives the new delay."""
        n = self.delays.get(pos, 1) % 4 + 1
        if n == 1:
            self.delays.pop(pos, None)
        else:
            self.delays[pos] = n
        return n

    powered = staticmethod(powered)

    # --- one step -------------------------------------------------------------------------------------------------

    def step(self, world, limit: int = CAP) -> tuple[list, list]:  # noqa: ANN001 - a World
        """One step: (block changes for ``World.set_many``, what happened: ("drop", pos, item), ("door", pos, open),
        ("lamp", pos, lit), ("click", pos), ("tnt", pos), ("piston", pos, out), ("push", cells, (dx, dy, dz)): what
        stands in those cells is shoved that way, ("moved", from, to): a block went from one cell to another,
        ("clock", pos), ("slime", pos), ("fly", pos))."""
        self.work = 0
        if not (self.queue or self.timers):
            return [], []
        self.steps += 1
        self.height = getattr(world, "height", self.height)
        pending: dict[tuple[int, int, int], int] = {}
        events: list = []
        wget = world.get
        queue, edges, timers = self.queue, self.edges, self.timers

        def get(x: int, y: int, z: int) -> int:
            b = pending.get((x, y, z))
            return wget(x, y, z) if b is None else b

        def put(pos: tuple, block: int, deep: bool | None = None) -> None:
            if deep is None:
                deep = _EMITS[block] or _EMITS[get(*pos)]
            pending[pos] = block
            self.poke(get, *pos, deep)

        for pos in sorted(timers):
            t = timers[pos]
            t[0] -= 1
            if t[0] <= 0:
                del timers[pos]
                self._ring(get, put, pos, t[1], events)
        acts: set = set()
        budget = limit
        while queue and budget > 0:
            pos = queue.pop()
            budget -= 1
            is_edge = pos in edges
            edges.discard(pos)
            self._look(get, put, pos, is_edge, events, acts)
        for _retract, pos in sorted(acts):  # pistons move last (drawing back first), in a fixed order
            self._act(get, put, pos, events)
        self.work = limit - budget
        return [(x, y, z, b) for (x, y, z), b in pending.items()], events

    def _turned(self, pos: tuple, events: list) -> None:
        """Count how often something turns on and off here: a clock is something that keeps doing it."""
        if self.steps % CLOCK_STEPS == 0:
            self._flips.clear()
        rec = self._flips.setdefault(pos, [0, self.steps])
        rec[0] += 1
        if rec[0] == CLOCK_FLIPS:
            events.append(("clock", pos))

    def _ring(self, get, put, pos: tuple, target: int, events: list) -> None:  # noqa: ANN001
        """A timer ran out at ``pos``."""
        x, y, z = pos
        b = get(x, y, z)
        if b == B.BUTTON_ON or b in (B.PLATE_ON, B.WOOD_PLATE_ON):
            put(pos, b - 1)
            self.edge(get, x, y, z)
            events.append(("click", pos))
        elif _TORCH[b]:  # lit unless the block it stands on has a signal
            below = get(x, y - 1, z)
            lit = not (below == B.POWER_BLOCK or (_PLAIN[below] and _weak(get, x, y - 1, z)))
            if lit != _TORCH_ON[b]:
                put(pos, B.SIGNAL_TORCH if lit else B.SIGNAL_TORCH_OFF)
                self.edge(get, x, y, z)
                self._turned(pos, events)
        elif _REP[b] >= 0:
            r = _REP[b]
            if (r >= 4) != bool(target):
                put(pos, B.REPEATER + (r & 3) + (4 if target else 0))
                self.edge(get, x, y, z)
                self._turned(pos, events)
            self.queue.add(pos)  # (its input may have turned again meanwhile)
        elif _OBS[b] >= 0:
            o = _OBS[b]
            if target and o < 6:
                put(pos, b + 6, True)
                self.edge(get, x, y, z)
                self.timers[pos] = [OBSERVER_PULSE, 0]
            elif not target and o >= 6:
                put(pos, b - 6, True)
                self.edge(get, x, y, z)

    def _look(self, get, put, pos: tuple, is_edge: bool, events: list, acts: set) -> None:  # noqa: ANN001, PLR0913
        """Work out the cell at ``pos`` again."""
        x, y, z = pos
        b = get(x, y, z)
        lv = _LEVEL[b]
        if lv >= 0:  # dust: as strong as the strongest dust it touches, less one; full beside a source
            if not _SOLID[get(x, y - 1, z)]:
                put(pos, B.AIR)  # nothing under it any more
                events.append(("drop", pos, B.REDSTONE))
                if lv:
                    self.edge(get, x, y, z)
                return
            want = 0
            for dx, dy, dz in _AROUND:
                n = get(x + dx, y + dy, z + dz)
                if _SOURCE[n] or _TORCH_ON[n] or ((_REP[n] >= 4 or _OBS[n] >= 6) and _into(get, x, y, z, dx, dy, dz)) \
                        or (_PLAIN[n] and _strong(get, x + dx, y + dy, z + dz)):
                    want = REACH
                    break
            else:
                for dx, dy, dz in _WIRE:
                    n = _LEVEL[get(x + dx, y + dy, z + dz)] - 1
                    if n > want:
                        want = n
            if want != lv:
                flipped = (want > 0) != (lv > 0)
                put(pos, B.DUST_LEVELS[want], flipped)
                if flipped:
                    self.edge(get, x, y, z)
        elif _STANDS[b]:  # a lever, a button or a plate: gone with the block it stood on
            if not _SOLID[get(x, y - 1, z)]:
                put(pos, B.AIR)
                events.append(("drop", pos, B.base_block(b)))
                self.timers.pop(pos, None)
                self.edge(get, x, y, z)
            elif b == B.BUTTON_ON and pos not in self.timers:
                self.timers[pos] = [BUTTON_STEPS, 0]
            elif b in (B.PLATE_ON, B.WOOD_PLATE_ON) and pos not in self.timers:
                self.timers[pos] = [PLATE_STEPS, 0]
        elif _LAMP[b]:
            lit = powered(get, x, y, z)
            if lit != (b == B.LAMP_ON):
                put(pos, B.LAMP_ON if lit else B.LAMP)
                events.append(("lamp", pos, lit))
        elif _DOOR[b]:  # both halves as one: open while either has a signal beside it
            k = b - B.DOOR
            oy = y - 1 if k & 1 else y + 1
            other = get(x, oy, z)
            if not _DOOR[other] or (other - B.DOOR) & 1 == k & 1:
                put(pos, B.AIR)  # half a door is no door
                if not k & 1:
                    events.append(("drop", pos, B.DOOR))
                return
            if not k & 1 and not _SOLID[get(x, y - 1, z)]:
                put(pos, B.AIR)
                put((x, oy, z), B.AIR)
                events.append(("drop", pos, B.DOOR))
                return
            live = powered(get, x, y, z) or powered(get, x, oy, z)
            is_open = bool(k & 2)
            if (is_edge and live != is_open) or (live and not is_open):
                nk = (k & ~2) | (2 if live else 0)
                put(pos, B.DOOR + nk)
                put((x, oy, z), B.DOOR + (nk ^ 1))
                events.append(("door", pos, live))
        elif _TORCH[b]:
            below = get(x, y - 1, z)
            if not _SOLID[below]:
                put(pos, B.AIR)
                events.append(("drop", pos, B.SIGNAL_TORCH))
                self.timers.pop(pos, None)
                self.edge(get, x, y, z)
            elif pos not in self.timers:
                lit = not (below == B.POWER_BLOCK or (_PLAIN[below] and _weak(get, x, y - 1, z)))
                if lit != _TORCH_ON[b]:
                    self.timers[pos] = [1, 0]  # it turns a step late
        elif _REP[b] >= 0:
            r = _REP[b]
            dx, _dy, dz = _REP_DIR[r & 3]
            if not _SOLID[get(x, y - 1, z)]:
                put(pos, B.AIR)
                events.append(("drop", pos, B.REPEATER))
                self.timers.pop(pos, None)
                self.delays.pop(pos, None)
                self.edge(get, x, y, z)
            elif pos not in self.timers:
                n = get(x - dx, y, z - dz)  # what is behind it
                live = _SOURCE[n] or _LEVEL[n] > 0 or _TORCH_ON[n] or \
                    ((_REP[n] >= 4 or _OBS[n] >= 6) and _into(get, x, y, z, -dx, 0, -dz)) or \
                    (_PLAIN[n] and _weak(get, x - dx, y, z - dz))
                if live != (r >= 4):
                    self.timers[pos] = [self.delays.get(pos, 1), int(live)]
        elif _PIS[b] >= 0:
            f = _PIS[b]
            d = _FACING[f]
            out = get(x + d[0], y + d[1], z + d[2]) == B.PISTON_HEAD + f
            if powered(get, x, y, z, d) != out:
                acts.add((0 if out else 1, pos))
        elif _HEAD[b] >= 0:  # the arm of a piston that is gone
            d = _FACING[_HEAD[b]]
            if _PIS[get(x - d[0], y - d[1], z - d[2])] != _HEAD[b]:
                put(pos, B.AIR)
        elif b == B.TNT:
            if powered(get, x, y, z):
                put(pos, B.AIR)
                events.append(("tnt", pos))

    # --- pistons --------------------------------------------------------------------------------------------------

    def _act(self, get, put, pos: tuple, events: list) -> None:  # noqa: ANN001
        """The piston at ``pos`` goes out or draws back, if it still has to."""
        x, y, z = pos
        b = get(x, y, z)
        f = _PIS[b]
        if f < 0:
            return
        d = _FACING[f]
        h = (x + d[0], y + d[1], z + d[2])
        out = get(*h) == B.PISTON_HEAD + f
        live = powered(get, x, y, z, d)
        if live and not out:
            if not 0 <= h[1] < self.height:
                return
            group = self._gather(get, h, d, pos)
            if group is None:
                return  # something will not move: it stays in (and tries again when something near it changes)
            self._shift(get, put, group, d, events)
            self._crush(get, h, events)
            put(h, B.PISTON_HEAD + f)
            events.append(("push", [h], d))
            events.append(("piston", pos, True))
        elif out and not live:
            put(h, B.AIR)
            if b in B.STICKY_PISTONS:
                back = (-d[0], -d[1], -d[2])
                group = self._gather(get, (h[0] + d[0], h[1] + d[1], h[2] + d[2]), back, pos)
                if group:
                    self._shift(get, put, group, back, events)
            events.append(("piston", pos, False))

    def _gather(self, get, start: tuple, d: tuple, base: tuple) -> list | None:  # noqa: ANN001
        """The blocks that move when the block at ``start`` is pushed along ``d``: the row before it, and whatever
        touches a slime block among them. None when one of them will not move, or there are more than twelve."""
        group: list = []
        seen: set = set()
        todo = [(start, True)]
        while todo:
            c, push = todo.pop()
            if c in seen:
                continue
            b = get(*c)
            if _OPEN[b] or _FRAGILE[b]:
                continue  # nothing there to move (a plant or a torch there is crushed by what arrives)
            p = _PIS[b]
            if c == base or _FIXED[b] or (_CONTAINER[b] and (self.full is None or self.full(c))) or \
                    (p >= 0 and get(c[0] + _FACING[p][0], c[1] + _FACING[p][1], c[2] + _FACING[p][2]) ==
                     B.PISTON_HEAD + p):
                if push:
                    return None
                continue  # (a slime block lets go of what will not move)
            if not 0 <= c[1] + d[1] < self.height:
                return None
            seen.add(c)
            group.append(c)
            if len(group) > PUSH_LIMIT:
                return None
            todo.append(((c[0] + d[0], c[1] + d[1], c[2] + d[2]), True))
            if b == B.SLIME_BLOCK:
                todo.extend(((c[0] + ax, c[1] + ay, c[2] + az), False) for ax, ay, az in _AROUND if (ax, ay, az) != d)
        return group

    def _crush(self, get, cell: tuple, events: list) -> None:  # noqa: ANN001
        b = get(*cell)
        if _FRAGILE[b]:
            events.append(("drop", cell, B.base_block(b)))
            self.timers.pop(cell, None)
            self.delays.pop(cell, None)

    def _shift(self, get, put, group: list, d: tuple, events: list) -> None:  # noqa: ANN001, PLR0913
        """Move every block of ``group`` one cell along ``d`` (the furthest first)."""
        blocks = {c: get(*c) for c in group}
        dests = []
        for c in sorted(group, key=lambda c: -(c[0] * d[0] + c[1] * d[1] + c[2] * d[2])):
            t = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
            b = blocks[c]
            if t not in blocks:
                self._crush(get, t, events)
            put(t, b, True)
            dests.append(t)
            if c in self.timers:
                self.timers[t] = self.timers.pop(c)
            if c in self.delays:
                self.delays[t] = self.delays.pop(c)
            if 0 <= _OBS[b] < 6 and t not in self.timers:
                self.timers[t] = [OBSERVER_DELAY, 1]  # an observer that was moved gives its pulse
            events.append(("moved", c, t))
        gone = set(dests)
        for c in group:
            if c not in gone:
                put(c, B.AIR, True)
        events.append(("push", dests, d))
        kinds = set(blocks.values())
        if B.SLIME_BLOCK in kinds:
            events.append(("slime", dests[0]))
        if any(_PIS[b] >= 0 for b in kinds):  # a piston that is carried along: the heart of a flying machine
            self._moved_pistons += 1
            if self._moved_pistons == 4:
                events.append(("fly", dests[0]))


__all__ = ["CAP", "PUSH_LIMIT", "REACH", "Signals", "powered"]
