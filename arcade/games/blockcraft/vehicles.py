"""Boats and rail carts, and the rails themselves.

A vehicle is in the list of creatures (so it is drawn, aimed at, saved and sent to joined players like one), but
it is a thing (``E.THINGS``): this module moves it, not the creatures' own tick.

RAILS. A rail joins two of its cell's four sides (``ENDS``); a slope's upper end lies one block higher. A rail set
down takes the shape its neighbours ask for (``VehicleMixin.reshape``); where three tracks meet, a signal on the
rail in the middle throws the switch. A powered rail drives a cart on when it has a signal and brakes it when it
has none; a detector rail gives a signal while a cart is on it; a buffer (any solid block) ends a track.

CARTS run along the rails: a scalar speed along the way through the cell, gravity on slopes, a little friction,
no top speed but ``VMAX``. Past the open end of a track a cart leaves the rails and slides to a stop.

BOATS float at the top of the water, keep their way, turn with A and D, go with the current, and run up a beach
without harm."""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import Qt

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import entities as E
from app.arcade.games.blockcraft import items as I
from app.arcade.games.blockcraft import signals as SG
from app.arcade.games.blockcraft.entities import TICK, Mob
from app.arcade.games.blockcraft.life import realm_key
from app.arcade.games.blockcraft.machines2 import give
from app.arcade.games.blockcraft.play import CREATIVE_REACH, REACH, _ray_box
from app.arcade.games.blockcraft.water2 import flow

CARTS = ("cart", "chest_cart", "furnace_cart", "hopper_cart")
BOATS = ("boat", "chest_boat")
VEHICLES = frozenset((*CARTS, *BOATS))
CARGO = frozenset({"chest_cart", "hopper_cart", "chest_boat"})
CART_ITEM = dict(zip(CARTS, B.CARTS, strict=True))
GRAV = 0.016  # what a slope adds to (or takes from) a cart's speed each tick, times the slope's steepness
FRICTION, DRAG = 0.997, 0.0004  # what every tick takes
BOOST, BRAKE = 0.035, 0.55  # a lit powered rail adds this each tick; an unlit one leaves this share
VMAX = 1.4  # blocks a tick (28 blocks a second)
BOOST_TO = 0.8  # a powered rail drives a cart no faster than this
FURNACE_TO, FUEL_TICKS = 0.35, 1800  # a furnace cart's own speed, and what a piece of coal gives it
BOAT_ACCEL, BOAT_DRAG, BOAT_TURN = 0.02, 0.95, 4.0
# the most a player walking into an empty vehicle gives it (blocks a tick; walking is about 0.21): a cart on its
# rail, a boat on the water, either one on land
PUSH_CART, PUSH_BOAT, PUSH_LAND = 0.22, 0.12, 0.04
COAST = 0.8  # the share of its way a cart only pushed keeps each tick once the push stops: a little way, then it stands
_RISE = ((1, 0), (-1, 0), (0, 1), (0, -1))  # the way a slope of state k rises
_DIRS = _RISE
_CURVE = (((0, 1), (1, 0)), ((-1, 0), (0, 1)), ((0, -1), (-1, 0)), ((1, 0), (0, -1)))
PLAIN = frozenset({*B.RAILS[:2], *B.RAIL_CURVES, *B.RAIL_SLOPES})
POWER = frozenset({*B.POWER_RAILS, *B.POWER_SLOPES})
LIT = frozenset({*B.POWER_RAILS[2:], *B.POWER_SLOPES[4:]})
DETECT = frozenset(B.DETECTOR_RAILS)

# block -> its two ends, each (dx, dy, dz): the side of the cell, and 1 where that end lies a block higher
ENDS: dict[int, tuple] = {}
for _k in range(2):
    _e = (((0, 0, 1), (0, 0, -1)), ((1, 0, 0), (-1, 0, 0)))[_k]
    ENDS[B.RAIL + _k] = _e
    for _on in range(2):
        ENDS[B.POWER_RAIL + _k + 2 * _on] = ENDS[B.DETECTOR_RAIL + _k + 2 * _on] = _e
for _k in range(4):
    (_ax, _az), (_bx, _bz) = _CURVE[_k]
    ENDS[B.RAIL_CURVE + _k] = ((_ax, 0, _az), (_bx, 0, _bz))
    _rx, _rz = _RISE[_k]
    ENDS[B.RAIL_SLOPE + _k] = ENDS[B.POWER_SLOPE + _k] = ENDS[B.POWER_SLOPE + _k + 4] = ((_rx, 1, _rz), (-_rx, 0, -_rz))


def path(cell: tuple, b: int, to: int) -> tuple:
    """The way through a rail cell toward its end ``to``: (where it starts, its direction, its length)."""
    ea, eb = ENDS[b][1 - to], ENDS[b][to]
    x, y, z = cell
    ax, ay, az = x + 0.5 + ea[0] * 0.5, y + ea[1], z + 0.5 + ea[2] * 0.5
    dx, dy, dz = (eb[0] - ea[0]) * 0.5, eb[1] - ea[1], (eb[2] - ea[2]) * 0.5
    n = math.sqrt(dx * dx + dy * dy + dz * dz)
    return (ax, ay, az), (dx / n, dy / n, dz / n), n


def rail_at(get, x: float, y: float, z: float) -> tuple | None:  # noqa: ANN001 - World.get
    """The rail cell a cart at this place stands in (the top of a slope belongs to the cell under it)."""
    cx, cy, cz = math.floor(x), math.floor(y + 0.1), math.floor(z)
    if get(cx, cy, cz) in ENDS:
        return cx, cy, cz
    return (cx, cy - 1, cz) if get(cx, cy - 1, cz) in ENDS else None


def next_rail(get, cell: tuple, b: int, to: int) -> tuple | None:  # noqa: ANN001
    """The rail a cart comes to when it leaves ``cell`` by its end ``to``: (cell, block, the end it heads for
    there), or None where the track ends."""
    dx, dy, dz = ENDS[b][to]
    x, y, z = cell[0] + dx, cell[1] + dy, cell[2] + dz
    for ny, lift in ((y, 0), (y - 1, 1)):  # on the level, or the top of a slope that goes down from here
        nb = get(x, ny, z)
        ends = ENDS.get(nb)
        if ends is not None:
            back = (-dx, lift, -dz)
            if ends[0] == back:
                return (x, ny, z), nb, 1
            if ends[1] == back:
                return (x, ny, z), nb, 0
    return None


# --- what they look like ------------------------------------------------------------------------------------------

def _mean(block: int) -> tuple:
    return tuple(int(v) for v in B.ATLAS[B.FACE_TEX[block, 2]][..., :3].reshape(-1, 3).mean(0))


def _boat_model(wood: tuple, chest: bool) -> list:
    dark = tuple(int(v * 0.72) for v in wood)
    hull, rim = E._box_tex(wood, 951), E._box_tex(dark, 957)
    parts = [((14, 2, 26), (0, 0, 0), (0, 2, 0), None, hull),
             ((2, 6, 28), (0, 0, 0), (-8, 5, 0), None, rim), ((2, 6, 28), (0, 0, 0), (8, 5, 0), None, rim),
             ((14, 6, 2), (0, 0, 0), (0, 5, -13), None, rim), ((10, 5, 3), (0, 0, 0), (0, 5.5, 14), None, rim),
             ((12, 1, 4), (0, 0, 0), (0, 6, 0), None, E._box_tex(dark, 963))]
    if chest:
        box = E._box_tex((150, 104, 52), 969)
        box[4, 3:5, 3:5] = (210, 200, 110)
        parts.append(((10, 8, 8), (0, 0, 0), (0, 7, -7), None, box))
    return parts


def _cart_model(load: str) -> list:
    iron, dark = E._box_tex((126, 130, 138), 971), E._box_tex((58, 60, 66), 977)
    parts = [((14, 2, 18), (0, 0, 0), (0, 4, 0), "head", iron),
             ((2, 7, 18), (0, 0, 0), (-7, 8.5, 0), "head", iron), ((2, 7, 18), (0, 0, 0), (7, 8.5, 0), "head", iron),
             ((12, 7, 2), (0, 0, 0), (0, 8.5, -8), "head", iron), ((12, 7, 2), (0, 0, 0), (0, 8.5, 8), "head", iron)]
    for x in (-6, 6):
        for z in (-5, 5):
            parts.append(((2, 4, 4), (0, 0, 0), (x * 1.1, 2, z), "head", dark))
    if load == "chest":
        box = E._box_tex((150, 104, 52), 983)
        box[4, 3:5, 3:5] = box[5, 3:5, 3:5] = (210, 200, 110)
        parts.append(((11, 9, 13), (0, 0, 0), (0, 10.5, 0), "head", box))
    elif load == "furnace":
        box = E._box_tex((92, 92, 96), 989)
        box[4, 4:7, 2:6] = (250, 150, 40)
        parts.append(((11, 10, 12), (0, 0, 0), (0, 11, 0), "head", box))
        parts.append(((3, 5, 3), (0, 0, 0), (0, 18, -3), "head", dark))
    elif load == "hopper":
        parts.append(((12, 3, 14), (0, 0, 0), (0, 13, 0), "head", dark))
        parts.append(((8, 4, 8), (0, 0, 0), (0, 9.5, 0), "head", dark))
    return parts


_WOODS = (B.OAK_PLANKS, B.BIRCH_PLANKS, B.SPRUCE_PLANKS, B.ACACIA_PLANKS, B.KAPOK_PLANKS,
          getattr(B, "PALE_PLANKS", B.SPRUCE_PLANKS), getattr(B, "MANGROVE_PLANKS", B.ACACIA_PLANKS))
for _k, _w in enumerate(_WOODS):
    _col = _mean(_w)
    if _k == 5:
        _col = (58, 50, 54)  # blackwood
    E.MODELS["boat" if _k == 0 else f"boat~{_k}"] = _boat_model(_col, False)
E.MODELS["chest_boat"] = _boat_model(_mean(B.OAK_PLANKS), True)
for _kind, _load in zip(CARTS, ("", "chest", "furnace", "hopper"), strict=True):
    E.MODELS[_kind] = _cart_model(_load)
    E.MOB_SIZE[_kind] = (0.9, 0.7)
    E.MOB_HEALTH[_kind] = 6
for _kind in BOATS:
    E.MOB_SIZE[_kind] = (1.2, 0.55)
    E.MOB_HEALTH[_kind] = 6
for _kind in VEHICLES:
    E.BRAINS[_kind] = lambda m, world, player, day, events: None  # (never asked: VehicleMixin moves them)
E.THINGS |= VEHICLES


def vehicle_item(m: Mob) -> int:
    if m.kind == "boat":
        return B.BOAT0 + max(0, min(int(m.skin), 6))
    return B.CHEST_BOAT if m.kind == "chest_boat" else CART_ITEM[m.kind]


def _wrap(a: float) -> float:
    return (a + 180.0) % 360.0 - 180.0


class VehicleMixin:
    """Mixed into the game by phase2.py."""

    ride_zoom = 1.0  # the field of view widens at speed (screens.py)
    _railing = False
    _lean = 0.0

    # --- making, breaking, saving -----------------------------------------------------------------------------------

    def new_vehicle(self, kind: str, x: float, y: float, z: float, yaw: float = 0.0, skin: int = 0) -> Mob:
        m = Mob(kind, x, y, z, self.rng)
        m.yaw = m.target_yaw = yaw
        m.skin = skin
        m.rail, m.to, m.t, m.speed = None, 1, 0.0, 0.0
        m.hx, m.hz = -math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
        m.fuel, m.spin, m.rider2, m.cool = 0, 0.0, None, 0
        m.tag = 0
        if kind in CARGO:
            m.tag = int(self.record.get("vtag", 0)) + 1
            self.record["vtag"] = m.tag
            self.chests[(m.tag, -1000, 0)] = [None] * 27
        m.head_pitch = 0.0
        self.mobs.append(m)
        return m

    def place_vehicle(self, item: int, cell: tuple, d: tuple) -> bool:
        """Set a boat down on the water in (or under) ``cell``, a cart on the rail there: True when it stands."""
        get = self.world.get
        x, y, z = cell
        yaw = math.degrees(math.atan2(-d[0], d[2])) if (d[0] or d[2]) else self.player.yaw
        if item in B.CARTS:
            b = get(x, y, z)
            if b not in ENDS:
                return False
            m = self.new_vehicle(CARTS[B.CARTS.index(item)], x + 0.5, y, z + 0.5, yaw)
            self._on_rail(m, (x, y, z), b)
            return True
        if item in B.BOATS:
            if not B.FLUID[get(x, y, z)] and B.FLUID[get(x, y - 1, z)]:
                y -= 1
            if B.SOLID[get(x, y, z)] or B.SOLID[get(x, y + 1, z)] and B.FLUID[get(x, y, z)]:
                return False
            top = y + 0.6 if B.FLUID[get(x, y, z)] else float(y)
            kind, skin = ("chest_boat", 0) if item == B.CHEST_BOAT else ("boat", item - B.BOAT0)
            self.new_vehicle(kind, x + 0.5, top, z + 0.5, yaw, skin)
            return True
        return False

    def break_vehicle(self, m: Mob, drop: bool = True) -> None:
        """Take a vehicle up: it lies there as the thing it was made as, with whatever it carried."""
        if m.gone:
            return
        m.gone = True
        if self.riding is m:
            self.dismount()
        self._let_go(m)
        if m in self.mobs:
            self.mobs.remove(m)
        slots = self.chests.pop((m.tag, -1000, 0), None) if m.tag else None
        for s in slots or ():
            if s is not None:
                self._spawn_drop(m.x, m.y + 0.4, m.z, s, 0.12)
        if self.chest_pos == (m.tag, -1000, 0):
            self.chest_pos = None
        if drop and not self.creative:
            self._spawn_drop(m.x, m.y + 0.3, m.z, I.stack(vehicle_item(m), 1))
        self.sfx.play("break_wood" if m.kind in BOATS else "break_stone", 0.7)

    def _let_go(self, m: Mob) -> None:
        r = getattr(m, "rider2", None)
        if r is not None:
            m.rider2 = None
            r.ridden = False
            r.x, r.z = m.x + 0.9, m.z
            r.home = None

    def _store_extras(self, r: dict) -> None:
        super()._store_extras(r)
        rows = []
        for m in self.mobs:
            if m.kind in VEHICLES and not m.gone:
                rows.append([m.kind, round(m.x, 3), round(m.y, 3), round(m.z, 3), round(m.yaw, 1), int(m.skin),
                             int(m.tag), round(m.speed, 4), round(m.hx, 3), round(m.hz, 3), int(m.fuel),
                             round(m.vx, 4), round(m.vz, 4), int(self.riding is m)])
        r[realm_key("vehicles", self.dim)] = rows[:200]

    def _load_extras(self, r: dict) -> None:
        super()._load_extras(r)
        self.mobs = [m for m in self.mobs if m.kind not in VEHICLES]
        for row in (r.get(realm_key("vehicles", self.dim)) or [])[:200]:
            try:
                kind, x, y, z, yaw, skin, tag, speed, hx, hz, fuel, vx, vz, aboard = row[:14]
                if kind not in VEHICLES:
                    continue
                m = Mob(kind, float(x), float(y), float(z), self.rng)
                m.yaw = m.target_yaw = float(yaw)
                m.skin = max(0, min(int(skin), 6))
                m.rail, m.to, m.t, m.speed = None, 1, 0.0, max(0.0, min(float(speed), VMAX))
                m.hx, m.hz, m.fuel = float(hx), float(hz), max(0, min(int(fuel), FUEL_TICKS * 64))
                m.vx, m.vz = float(vx), float(vz)
                m.spin, m.rider2, m.cool, m.tag, m.head_pitch = 0.0, None, 0, int(tag), 0.0
                if kind in CARGO and (m.tag, -1000, 0) not in self.chests:
                    self.chests[(m.tag, -1000, 0)] = [None] * 27
                self.mobs.append(m)
                if aboard and self.riding is None:
                    self.mount(m, quiet=True)
            except (TypeError, ValueError):
                continue

    # --- the rails ----------------------------------------------------------------------------------------------------

    def _links(self, pos: tuple) -> list:
        """For each of the four sides: None, or (level, does the rail there point back at this cell)."""
        get = self.world.get
        x, y, z = pos
        out = []
        for dx, dz in _DIRS:
            found = None
            for lvl in (0, 1, -1):
                ends = ENDS.get(get(x + dx, y + lvl, z + dz))
                if ends is None:
                    continue
                back = (-dx, 1 if lvl < 0 else 0, -dz)
                found = (lvl, back in ends)
                break
            out.append(found)
        return out

    def reshape(self, pos: tuple, deep: bool = True) -> None:  # noqa: C901, PLR0912
        """Give the rail at ``pos`` the shape its neighbours ask for (and, ``deep``, let them turn to it)."""
        get = self.world.get
        b = get(*pos)
        if b not in ENDS:
            return
        links = self._links(pos)
        ask = [i for i in range(4) if links[i] is not None and links[i][1]]
        other = [i for i in range(4) if links[i] is not None and not links[i][1]]
        mine = [(e[0], e[2]) for e in ENDS[b]]
        ask.sort(key=lambda i: _DIRS[i] not in mine)  # (the ways it goes now come first)
        live = pos in self._m2()["live"]
        if len(ask) >= 3 and b in PLAIN:  # three tracks meet: straight on, or (with a signal) round the bend
            pair = next(((i, j) for i in ask for j in ask if i < j and _DIRS[i][0] == -_DIRS[j][0] and
                         _DIRS[i][1] == -_DIRS[j][1]), None)
            if pair is not None:
                third = next(i for i in ask if i not in pair)
                ask = [third, pair[1]] if live else list(pair)  # (the bend takes the arm toward -x, or -z)
        want = (ask + other)[:2]
        if not want:
            return
        a = want[0]
        c = want[1] if len(want) > 1 else None
        if c is not None and b not in PLAIN and _DIRS[c] != (-_DIRS[a][0], -_DIRS[a][1]):
            c = None  # (a powered rail and a detector rail lie straight)
        up = next((i for i in (a, c) if i is not None and links[i][0] == 1), None)
        axis = 1 if _DIRS[a][0] else 0
        if b in DETECT:
            new = B.DETECTOR_RAIL + axis + (2 if b >= B.DETECTOR_RAIL + 2 else 0)
        elif b in POWER:
            new = (B.POWER_SLOPE + up + (4 if b in LIT else 0)) if up is not None else \
                (B.POWER_RAIL + axis + (2 if b in LIT else 0))
        elif up is not None:
            new = B.RAIL_SLOPE + up
        elif c is None or _DIRS[c] == (-_DIRS[a][0], -_DIRS[a][1]):
            new = B.RAIL + axis
        else:
            pair = {_DIRS[a], _DIRS[c]}
            new = B.RAIL_CURVE + next(k for k in range(4) if set(_CURVE[k]) == pair)
        if new != b:
            self._railing = True
            try:
                self._set_blocks([(*pos, new)])
            finally:
                self._railing = False
        if deep:
            x, y, z = pos
            for i in range(4):
                if links[i] is not None and not links[i][1]:
                    n = (x + _DIRS[i][0], y + links[i][0], z + _DIRS[i][1])
                    if sum(1 for q in self._links(n) if q is not None and q[1]) <= 2 or get(*n) in PLAIN:
                        self.reshape(n, deep=False)

    def blocks_changed(self, changes: list, olds: list) -> None:
        super().blocks_changed(changes, olds)
        if self._railing:
            return
        for (x, y, z, b), old in zip(changes, olds, strict=True):
            if b in ENDS and old not in ENDS:
                self.reshape((x, y, z))

    def rail_power(self, pos: tuple, b: int, on: bool) -> None:  # noqa: ARG002
        if b in POWER:
            self._power_run(pos)
        elif b in PLAIN:
            self.reshape(pos, deep=False)

    def _power_run(self, pos: tuple) -> None:
        """A run of powered rails is lit as one: by a signal on any of them (up to eight rails away)."""
        get = self.world.get
        run = [pos]
        for to in (0, 1):
            cell, b, t = pos, get(*pos), to
            for _ in range(8):
                nxt = next_rail(get, cell, b, t)
                if nxt is None or nxt[1] not in POWER:
                    break
                cell, b, t = nxt
                run.append(cell)
        on = any(SG.powered(get, *q) for q in run)
        changes = []
        for q in run:
            b = get(*q)
            if (b in LIT) != on:
                changes.append((*q, b + (1 if on else -1) * (4 if b in B.POWER_SLOPES else 2)))
        if changes:
            self._railing = True
            try:
                self._set_blocks(changes)
            finally:
                self._railing = False
            self.sfx.play("click", self._near(pos) * 0.5)

    # --- carts --------------------------------------------------------------------------------------------------------

    def _on_rail(self, m: Mob, cell: tuple, b: int) -> None:
        """Put a cart on the rail in ``cell``, heading the way it was going."""
        _a, u, _n = path(cell, b, 1)
        moving = abs(m.vx) + abs(m.vz) > 1e-4
        hx, hz = (m.vx, m.vz) if moving else (m.hx, m.hz)
        m.to = 1 if hx * u[0] + hz * u[2] >= 0 else 0
        a, u, n = path(cell, b, m.to)
        m.t = max(0.0, min(n, (m.x - a[0]) * u[0] + (m.y - a[1]) * u[1] + (m.z - a[2]) * u[2]))
        if moving:
            m.speed = min(VMAX, abs(m.vx * u[0] + m.vy * u[1] + m.vz * u[2]))
        m.rail = cell
        m.fall = 0.0

    def _cart_tick(self, m: Mob, push: float = 0.0) -> None:  # noqa: C901, PLR0912, PLR0915
        get = self.world.get
        cell = m.rail
        b = get(*cell) if cell is not None else 0
        if b not in ENDS:
            cell = rail_at(get, m.x, m.y, m.z)
            if cell is None:
                m.rail = None
                self._cart_free(m)
                return
            b = get(*cell)
            self._on_rail(m, cell, b)
        s = m.speed
        a, u, n = path(cell, b, m.to)
        s -= GRAV * u[1]
        if s < 0:  # it rolls back
            m.to, m.t, s = 1 - m.to, n - m.t, -s
            a, u, n = path(cell, b, m.to)
        if b in POWER:
            if b in LIT:
                if s < 0.02 and next_rail(get, cell, b, m.to) is None:  # against a buffer: away from it
                    m.to, m.t = 1 - m.to, n - m.t
                    a, u, n = path(cell, b, m.to)
                if s < BOOST_TO:
                    s = min(BOOST_TO, s + BOOST)
            else:
                s = max(0.0, s * BRAKE - 0.02)
        if push > 0 and s < 0.12 and b not in POWER:
            s += 0.006  # the rider leans into it
        if m.fuel > 0:
            m.fuel -= 1
            if s < FURNACE_TO:
                s += 0.012
            if m.fuel % 6 == 0:
                self.particles.puff(m.x, m.y + 1.3, m.z, (70, 70, 70), 1, 0.02)
        s = min(VMAX, max(0.0, s * FRICTION - DRAG))
        if getattr(m, "shoved", 0):  # pushed by hand: it rolls a little way on, then stands
            if s > PUSH_CART * 1.25 or b in POWER or u[1] or m.fuel > 0:
                m.shoved = 0  # (a slope, a powered rail or its own fire has it now)
            elif m.shoved != self.tick_count + 1:
                s = s * COAST if s > 0.004 else 0.0
                if s == 0.0:
                    m.shoved = 0
        t = m.t + s
        for _ in range(4):
            if t <= n:
                break
            nxt = next_rail(get, cell, b, m.to)
            if nxt is None:
                e = ENDS[b][m.to]
                if B.SOLID[get(cell[0] + e[0], cell[1] + e[1], cell[2] + e[2])]:  # a buffer: it stops there
                    if s > 0.1:
                        self.sfx.play("clack", self._near(cell))
                    t, s = n, 0.0
                    break
                # the end of the track: off the rails with the way it has
                m.x, m.y, m.z = a[0] + u[0] * t, a[1] + u[1] * t + 0.05, a[2] + u[2] * t
                m.vx, m.vy, m.vz = u[0] * s, u[1] * s, u[2] * s
                m.rail, m.speed = None, 0.0
                return
            t -= n
            cell, b, m.to = nxt
            a, u, n = path(cell, b, m.to)
            if s > 0.08 and (m.ridden or m.age % 0.2 < 0.06):
                self.sfx.play("clack", self._near(cell, 20.0) * min(1.0, 0.3 + s))
        m.rail, m.t, m.speed = cell, min(t, n), s
        m.x, m.y, m.z = a[0] + u[0] * m.t, a[1] + u[1] * m.t, a[2] + u[2] * m.t
        m.vx, m.vy, m.vz = u[0] * s, u[1] * s, u[2] * s
        flat = math.hypot(u[0], u[2])
        if flat > 1e-6:
            m.hx, m.hz = u[0] / flat, u[2] / flat
            want = math.degrees(math.atan2(-u[0], u[2]))
            turn = _wrap(want - m.yaw)
            sign = 1.0
            if abs(turn) > 135:  # (it rolled back: the cart does not turn round, it runs the other way)
                turn, sign = _wrap(turn + 180), -1.0
            m.head_pitch += (sign * math.atan2(u[1], flat) - m.head_pitch) * 0.5
            m.yaw += max(-30.0, min(30.0, turn))
        if b in DETECT:
            off = B.DETECTOR_RAIL + ((b - B.DETECTOR_RAIL) & 1)
            self.pulse(cell, off + 2, off, 8)
        if m.kind == "hopper_cart" and self.tick_count % 4 == 0:
            slots = self.chests.get((m.tag, -1000, 0))
            for d in self.drops:
                if slots is not None and abs(d.x - m.x) < 1.2 and abs(d.z - m.z) < 1.2 and abs(d.y - m.y) < 1.5:
                    while d.item[1] > 0 and give(slots, d.item):
                        d.item[1] -= 1
            self.drops = [d for d in self.drops if d.item[1] > 0]
        if m.kind == "cart" and not m.ridden and self.tick_count % 10 == 0:
            self._cart_guest(m, s)
        r = m.rider2
        if r is not None:
            if r.dead or r not in self.mobs:
                m.rider2 = None
            else:
                r.remember()
                r.x, r.y, r.z, r.vx, r.vy, r.vz, r.fall = m.x, m.y + 0.3, m.z, 0.0, 0.0, 0.0, 0.0

    def _cart_guest(self, m: Mob, s: float) -> None:
        """An animal that walks into an empty cart at rest rides in it."""
        if m.cool > 0:
            m.cool -= 1
            return
        if m.rider2 is not None or s > 0.05:
            return
        for o in self.mobs:
            if o.kind not in E.THINGS and not o.hostile and not o.dead and not o.ridden and o.width <= 1.0 and \
                    abs(o.x - m.x) < 0.7 and abs(o.z - m.z) < 0.7 and abs(o.y - m.y) < 1.0:
                m.rider2, o.ridden = o, True
                break

    def _cart_free(self, m: Mob) -> None:
        """Off the rails: it falls and slides to a stop."""
        w = self.world
        m.check_liquids(w)
        m.vy = (m.vy - 0.06) * 0.98
        m.move(w, m.vx, m.vy, m.vz)
        k = 0.6 if m.on_ground else 0.98
        m.vx *= k
        m.vz *= k
        if m.on_ground:
            m.vy = 0.0
        m.head_pitch *= 0.7
        m.speed = 0.0

    def _bump(self, carts: list) -> None:
        """Carts that touch share their way: one pushes the other, two that meet head-on stop."""
        get = self.world.get
        for i, a in enumerate(carts):
            for c in carts[i + 1:]:
                if abs(a.x - c.x) > 1.0 or abs(a.z - c.z) > 1.0 or abs(a.y - c.y) > 1.0 or a.rail is None or \
                        c.rail is None or (a.x - c.x) ** 2 + (a.y - c.y) ** 2 + (a.z - c.z) ** 2 > 0.98:
                    continue
                dx, dy, dz = c.x - a.x, c.y - a.y, c.z - a.z
                closing = (a.vx - c.vx) * dx + (a.vy - c.vy) * dy + (a.vz - c.vz) * dz
                gap = math.sqrt(dx * dx + dy * dy + dz * dz)
                if gap < 0.9:  # one does not run into the other: the one behind is held back
                    rear = a if a.vx * dx + a.vy * dy + a.vz * dz > 0 else c
                    b = get(*rear.rail)
                    if b in ENDS:
                        p0, u, _n = path(rear.rail, b, rear.to)
                        rear.t = max(0.0, rear.t - (0.9 - gap))
                        rear.x, rear.y, rear.z = p0[0] + u[0] * rear.t, p0[1] + u[1] * rear.t, p0[2] + u[2] * rear.t
                if closing <= 0:
                    continue  # (they are moving apart, or together)
                vx, vy, vz = (a.vx + c.vx) / 2, (a.vy + c.vy) / 2, (a.vz + c.vz) / 2
                for m in (a, c):
                    b = get(*m.rail)
                    if b not in ENDS:
                        continue
                    _p, u, n = path(m.rail, b, m.to)
                    along = vx * u[0] + vy * u[1] + vz * u[2]
                    if along < 0:
                        m.to, m.t, along = 1 - m.to, n - m.t, -along
                        u = (-u[0], -u[1], -u[2])
                    m.speed = along
                    m.vx, m.vy, m.vz = u[0] * along, u[1] * along, u[2] * along

    # --- boats --------------------------------------------------------------------------------------------------------

    def _boat_tick(self, m: Mob, forward: float = 0.0, turn: float = 0.0) -> None:
        w = self.world
        get = w.get
        cx, cz = math.floor(m.x), math.floor(m.z)
        probe = math.floor(m.y + 0.3)
        afloat = bool(B.FLUID[get(cx, probe, cz)])
        m.spin = m.spin * 0.75 + turn * BOAT_TURN * 0.25
        m.yaw += m.spin
        a = math.radians(m.yaw)
        if afloat:
            if B.FLUID[get(cx, probe + 1, cz)]:
                m.vy = min(0.14, m.vy + 0.03)  # under: it comes up
            else:
                rest = probe + 0.6 + math.sin(m.age * 2.2 + m.x * 0.7) * 0.035  # it rides the top, on a little swell
                m.vy = (rest - m.y) * 0.25
            k = BOAT_ACCEL * (forward if forward > 0 else forward * 0.4)
            m.vx += -math.sin(a) * k
            m.vz += math.cos(a) * k
            fx, fz = flow(get, cx, probe, cz)
            m.vx += fx * 0.006
            m.vz += fz * 0.006
            m.vx *= BOAT_DRAG
            m.vz *= BOAT_DRAG
            if forward and self.tick_count % 3 == 0 and abs(m.vx) + abs(m.vz) > 0.08:
                self.particles.puff(m.x + math.sin(a) * 0.7, m.y + 0.35, m.z - math.cos(a) * 0.7, (225, 238, 255), 2,
                                    0.03)
        else:
            m.vy = (m.vy - 0.06) * 0.98
            k = 0.004 * forward  # on the beach it can be shuffled back to the water
            m.vx = (m.vx - math.sin(a) * k) * (0.6 if m.on_ground else 0.98)
            m.vz = (m.vz + math.cos(a) * k) * (0.6 if m.on_ground else 0.98)
        if abs(m.vx) + abs(m.vy) + abs(m.vz) > 1e-4:
            m.move(w, m.vx, m.vy, m.vz)
        m.fall = 0.0
        m.speed = math.hypot(m.vx, m.vz)
        r = m.rider2
        if r is not None:
            if r.dead or r not in self.mobs:
                m.rider2 = None
            else:
                r.remember()
                r.x, r.y, r.z = m.x + math.sin(a) * 0.45, m.y + 0.2, m.z - math.cos(a) * 0.45
                r.vx = r.vy = r.vz = r.fall = 0.0
                r.yaw = r.target_yaw = m.yaw

    # --- every tick -------------------------------------------------------------------------------------------------

    def _stride(self) -> tuple:
        """How the player in hand is walking (blocks a tick): from the last two places they were seen at, so the same
        for a joined player, whose place comes over the network a few ticks at a time, as for the one at the keys."""
        p, now = self.player, self.tick_count
        memo = self.__dict__.setdefault("_strides", {})
        if len(memo) > 64:
            memo.clear()
        x, z, seen, vx, vz, last = memo.get(id(p), (p.x, p.z, now, 0.0, 0.0, now - 1))
        if last == now:
            return vx, vz
        if p.x != x or p.z != z:
            gap = max(1, now - seen)
            vx, vz = (p.x - x) / gap, (p.z - z) / gap
            if gap > 6 or math.hypot(p.x - x, p.z - z) > 2.0 or math.hypot(vx, vz) > 0.6:
                vx = vz = 0.0  # (a jump: a teleport, a respawn; or the first step from a stand, too soon to tell)
            x, z, seen = p.x, p.z, now
        elif now - seen > 6:
            vx = vz = 0.0  # (not seen to move for a while: standing)
        memo[id(p)] = (x, z, seen, vx, vz, now)
        return vx, vz

    def _nudge(self, m: Mob, vx: float, vz: float) -> None:
        """A player walking into an empty vehicle pushes it gently: a cart along its rail (the push laid on the track),
        a boat over the water; on land a boat, or a cart off the rails, hardly moves. Standing against it does not."""
        p = self.player
        if self.riding is not None or m.rider2 is not None or getattr(self, "joined", False):
            return
        hw = (p.width + m.width) / 2
        dx, dz = m.x - p.x, m.z - p.z
        if abs(dx) >= hw or abs(dz) >= hw or p.y >= m.y + m.height or p.y + p.height <= m.y:
            return
        if vx * (dx + vx * 4) + vz * (dz + vz * 4) <= 0:
            return  # (going away from it: it was not ahead of them a few ticks ago, when a joined player last showed)
        get = self.world.get
        b = get(*m.rail) if m.kind in CARTS and m.rail is not None else 0
        if b in ENDS:
            _a, u, n = path(m.rail, b, m.to)
            flat = math.hypot(u[0], u[2])
            if flat < 1e-6:
                return
            push = max(-PUSH_CART, min(PUSH_CART, (vx * u[0] + vz * u[2]) / flat))
            s = m.speed
            if (push > 0 and s < push) or (push < 0 and s > push):
                s += (push - s) * 0.5
                if s < 0:  # pushed back the way it came
                    m.to, m.t, s = 1 - m.to, n - m.t, -s
                m.speed = s
            if abs(push) > 0.01:
                m.shoved = self.tick_count + 1  # (still leaning on it: it does not slow as one let go of)
            return
        sp = math.hypot(vx, vz)
        afloat = m.kind in BOATS and B.FLUID[get(math.floor(m.x), math.floor(m.y + 0.3), math.floor(m.z))]
        want = min(sp, PUSH_BOAT if afloat else PUSH_LAND)
        ux, uz = vx / sp, vz / sp
        along = m.vx * ux + m.vz * uz
        if along < want:
            m.vx += ux * (want - along) * 0.5
            m.vz += uz * (want - along) * 0.5

    def _mob_tick(self) -> None:
        stride = self._stride() if self.player is not None else (0.0, 0.0)
        mine = [m for m in self.mobs if m.kind in VEHICLES]
        if not mine:
            super()._mob_tick()
            return
        self.mobs = [m for m in self.mobs if m.kind not in VEHICLES]
        super()._mob_tick()
        carts = []
        for m in mine:
            if m.gone:
                continue
            if m.dead or m.health <= 0:
                m.dead = False
                self.mobs.append(m)
                self.break_vehicle(m)
                continue
            if m.hurt > 0:
                m.hurt -= TICK
            if not m.ridden:
                m.remember()
                m.age += TICK
                if abs(stride[0]) + abs(stride[1]) > 0.01:  # (walking: a shuffle on the spot pushes nothing)
                    self._nudge(m, *stride)
                if m.kind in BOATS:
                    self._boat_tick(m)
                else:
                    self._cart_tick(m)
            if m.kind in CARTS:
                carts.append(m)
            self.mobs.append(m)
        if len(carts) > 1:
            self._bump(carts)

    # --- riding -----------------------------------------------------------------------------------------------------

    def mount(self, horse: Mob, quiet: bool = False) -> None:
        if horse.kind not in VEHICLES:
            super().mount(horse, quiet)
            return
        p = self.player
        if horse.kind == "cart" and horse.rider2 is not None:
            self._let_go(horse)
        self.riding = horse
        horse.ridden = True
        p.flying = False
        p.vx = p.vy = p.vz = 0.0
        self._seat()
        p.remember()
        self.mining = None
        if horse.kind in BOATS:  # what the rider leads comes aboard
            led = [o for o in self._led() if math.dist((o.x, o.z), (horse.x, horse.z)) < 7 and o.width <= 1.3]
            if led and horse.rider2 is None:
                horse.rider2, led[0].ridden, led[0].lead = led[0], True, None
        if not quiet:
            self.sfx.play("place_wood", 0.6)
            self.say("W and S to row, A and D to turn, Shift to get out" if horse.kind in BOATS else
                     "W to push off, Shift to get out", 5.0)
            self.award("sailor" if horse.kind in BOATS else "railrider")

    def dismount(self) -> None:
        m = self.riding
        super().dismount()
        if m is not None and m.kind in VEHICLES:
            self.ride_zoom, self._lean = 1.0, 0.0
            if m.kind in BOATS:
                self._let_go(m)

    def ride_tick(self, forward: float, strafe: float, jump: bool, sneak: bool) -> None:
        m = self.riding
        if m is None or m.kind not in VEHICLES:
            super().ride_tick(forward, strafe, jump, sneak)
            return
        p = self.player
        if m.gone or sneak or self.health <= 0 or m not in self.mobs:
            self.dismount()
            return
        p.remember()
        m.remember()
        m.age += TICK
        p.prev_walked, p.prev_bob = p.walked, p.bob
        p.bob *= 0.6
        p.sprinting = p.sneaking = p.jumped = p.on_ground = False
        p.landed_fall = 0.0
        yaw0 = m.yaw
        if m.kind in BOATS:
            self._boat_tick(m, forward, -strafe)
        else:
            self._cart_tick(m, forward)
        turn = _wrap(m.yaw - yaw0)
        p.yaw += turn  # the view goes round the bend with the cart (and with the boat)
        if m.kind in CARTS:
            self._lean += (max(-9.0, min(9.0, -turn * 1.2)) - self._lean) * 0.18
            self.ride_zoom = 1.0 + min(0.16, max(0.0, m.speed - 0.3) * 0.25)
            if m.speed > 0.35 and self.tick_count % 12 == 0:
                self.sfx.play("wind", min(1.0, (m.speed - 0.3) * 1.4))
        self._seat()
        p.in_water = False

    def camera(self) -> tuple:
        eye, yaw, pitch, roll = super().camera()
        return eye, yaw, pitch, roll + self._lean

    # --- the use button, the hit ------------------------------------------------------------------------------------

    def use_special(self, fresh: bool) -> bool:
        held = self.inv.held
        item = held[0] if held else 0
        if (item in B.BOATS or item in B.CARTS) and self.target_mob is None:
            if not fresh:
                return True
            cell = d = None
            if item in B.CARTS:
                if self.target is not None and self.world.get(*self.target[0]) in ENDS:
                    cell, d = self.target[0], (0, 0, 0)
            else:
                hit = self.world.raycast(self.eye(), self.look_dir(), 5.0, liquids=True)
                if hit is not None:
                    pos, normal = hit[0], hit[1]
                    wet = bool(B.FLUID[self.world.get(*pos)])
                    cell = pos if wet else (pos[0] + normal[0], pos[1] + normal[1], pos[2] + normal[2])
                    d = (0, 0, 0)
            if cell is not None and self.place_vehicle(item, cell, d):
                if not self.creative:
                    self.inv.take_held(1)
                self.swing = 1.0
                self.sfx.play("place_wood" if item in B.BOATS else "place_stone", 0.7)
                return True
            return item in B.BOATS or (self.target is not None and self.world.get(*self.target[0]) in ENDS)
        return super().use_special(fresh)

    def _update_target(self) -> None:
        """A vehicle is aimed at as far off as a block, and ahead of the rail it stands in: a rail is flat, so the
        cell (its own, or the next one the eye looks over) does not hide what is in it."""
        super()._update_target()
        t = self.target
        if t is not None and self.world.get(*t[0]) not in ENDS and not any(m.kind in VEHICLES for m in self.mobs):
            return
        eye, d = self.eye(), self.look_dir()
        reach = CREATIVE_REACH if self.creative else REACH
        best = self._rail_sight(eye, d, reach)
        near = 5.0 if self.creative else 3.0
        found = None
        for m in self.mobs:
            if m.dead or m.ridden:
                continue
            h = _ray_box(eye, d, m.box())
            if h is not None and h < min(best, reach if m.kind in VEHICLES else near):
                best, found = h, m
        self.target_mob = found

    def _rail_sight(self, eye: tuple, d: tuple, reach: float) -> float:
        """How far the eye sees along a ray: to the first block, where a rail counts only as the flat thing it is."""
        get, gone, o = self.world.get, 0.0, eye
        for _ in range(8):
            hit = self.world.raycast(o, d, reach - gone)
            if hit is None:
                return reach
            (x, y, z), _n, t = hit
            b = get(x, y, z)
            if b not in ENDS:
                return gone + t
            h = _ray_box(o, d, [x, y, z, x + 1, y + (0.5 if any(e[1] for e in ENDS[b]) else 0.125), z + 1])
            if h is not None:
                return gone + h
            out = min(((c + (d[k] > 0) - o[k]) / d[k] for k, c in enumerate((x, y, z)) if abs(d[k]) > 1e-9))
            gone += out + 1e-4
            o = (eye[0] + d[0] * gone, eye[1] + d[1] * gone, eye[2] + d[2] * gone)
        return gone

    def feeds_mob(self, item: int) -> bool:
        m = self.target_mob  # a vehicle looked at: the use button is for it (in you get), not for eating what is held
        return (m is not None and m.kind in VEHICLES and not m.dead) or super().feeds_mob(item)

    def vehicle_hint(self, m: Mob) -> str:
        """The line under the crosshair while it is on a vehicle: what the use button does with that one."""
        if m.kind not in VEHICLES:
            return ""
        if m.kind in ("chest_cart", "hopper_cart"):
            return "Right-click to open"
        if m.kind == "furnace_cart":
            return "Right-click with coal to start it"
        if m.kind == "cart" and getattr(m, "rider2", None) is not None:  # (a joined player's copy does not know)
            return "Right-click to let it out"
        if m.kind == "chest_boat":
            return "Right-click to get in, Shift-right-click to open"
        return "Right-click to get in"

    def use_mob(self, m: Mob, fresh: bool) -> bool:
        if m.kind not in VEHICLES:
            return super().use_mob(m, fresh)
        if not fresh:
            return True
        held = self.inv.held
        item = held[0] if held else 0
        sneak = Qt.Key.Key_Shift in self.keys
        if m.kind == "furnace_cart":
            if I.fuel_time(item) > 0:
                m.fuel = min(m.fuel + FUEL_TICKS, FUEL_TICKS * 8)
                if not self.creative:
                    self.inv.take_held(1)
                d = self.look_dir()
                if m.speed < 0.01:  # it sets off the way the stoker faces
                    m.hx, m.hz, m.rail = d[0], d[2], None
                self.sfx.play("fuse", 0.5)
            else:
                self.say("A furnace cart runs on coal or wood", 2.5)
        elif m.kind in ("chest_cart", "hopper_cart") or (m.kind == "chest_boat" and sneak):
            self.open_chest((m.tag, -1000, 0))
            self.sfx.play("chest_open", 0.6)
        elif m.kind == "cart" and m.rider2 is not None and not sneak:
            self._let_go(m)
            m.cool = 10  # (ten looks: five seconds before another animal gets in)
        elif self.riding is None:
            self.mount(m)
        return True

    def attack(self) -> None:
        m = self.target_mob
        if m is not None and m.kind in VEHICLES and not getattr(self, "joined", False):
            self.swing = 1.0
            self.break_vehicle(m)
            self.target_mob = None
            return
        super().attack()


__all__ = ["BOATS", "CARTS", "ENDS", "VEHICLES", "VehicleMixin", "next_rail", "path", "rail_at", "vehicle_item"]
