"""The newer machines and tools: the hopper, the dropper, the note block, the daylight sensor, the target, the
compost bin, the barrel, the bell and the trough; ladders, rails and fences set down properly (and gone with what
held them); the fishing rod and the compass.

Things in boxes are kept as a chest keeps them (``game.chests``: a barrel, a hopper and a dropper are 27 slots
each). The machines that take a signal are told by signals.py (``("power", pos, on)``); the ones that give one are
blocks of their own (a lit sensor, a struck target) that signals.py treats as it treats a power block."""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import Qt

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import entities as E
from app.arcade.games.blockcraft import gui as G
from app.arcade.games.blockcraft import items as I
from app.arcade.games.blockcraft import signals as SG
from app.arcade.games.blockcraft.bestiary import Shot
from app.arcade.games.blockcraft.entities import TICK, Mob
from app.arcade.games.blockcraft.life import realm_key
from app.arcade.games.blockcraft.sounds import material_of

FLOORED = frozenset({*B.RAILS, B.CAMPFIRE, B.CAMPFIRE_OUT})  # stand on a solid block, and go when it goes
_WALLS = ((-1, 0), (1, 0), (0, -1), (0, 1))  # where the wall of each ladder is (B.LADDERS in this order)
_SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))  # the bits of a fence's arms, in order
_AROUND = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
_FACE_WALL = {(1, 0, 0): 0, (-1, 0, 0): 1, (0, 0, 1): 2, (0, 0, -1): 3}  # the side clicked -> the wall it hangs on
HOPPER_TICKS = 8  # a hopper moves one thing every so many ticks
PULSE = 20  # ticks a struck target (or a detector rail a cart has left) stays lit
NOTES = 12
COMPOSTABLE = {B.WHEAT_SEEDS: 0.3, B.WHEAT_ITEM: 0.65, B.APPLE: 0.65, B.BREAD: 0.85, B.BERRIES: 0.3, B.SUGAR_CANE: 0.5,
               B.KELP: 0.3, B.SEAGRASS: 0.3, B.TALL_GRASS: 0.3, B.FERN: 0.3, B.PUMPKIN: 0.65, B.BAMBOO: 0.3,
               B.ROTTEN_FLESH: 0.5, B.COCONUT: 0.65, B.HAY: 1.0, B.PETALS: 0.3, B.CATTAIL: 0.3, B.RED_MUSHROOM: 0.65,
               B.BROWN_MUSHROOM: 0.65, B.OAK_SAPLING: 0.3, B.SPORE: 0.5, B.HONEYCOMB: 0.3,
               **dict.fromkeys((*B.LEAVES, *B.FLOWERS, *B.FLOWERS2), 0.4)}
# what a line brings up: (item, weight)
CATCH = ((B.FISH, 58), (B.REEF_FISH, 12), (B.STRING, 6), (B.BONE, 5), (B.STICK, 5), (B.LILY_PAD, 4), (B.INK, 4),
         (B.PEARL, 3), (B.GLASS_BOTTLE, 2), (B.SADDLE, 1))
_NOTE_COLOURS = [(int(128 + 120 * math.cos(k / NOTES * 6.283)), int(128 + 120 * math.cos(k / NOTES * 6.283 + 2.1)),
                  int(128 + 120 * math.cos(k / NOTES * 6.283 + 4.2))) for k in range(NOTES)]

SG.extend(react=(*B.RAILS[:2], *B.RAIL_CURVES, *B.POWER_RAILS, *B.POWER_SLOPES, *B.DROPPERS, B.NOTE_BLOCK, B.HOPPER),
          sources=(B.TARGET_ON, B.DAY_SENSOR_ON, *B.DETECTOR_RAILS[2:]), containers=tuple(B.CONTAINERS2))


def give(slots: list, s: list, where=None) -> bool:  # noqa: ANN001 - the slots it may go into (all of them)
    """One of the stack ``s`` into ``slots`` (onto more of its kind first): True when it went in."""
    item, cap = s[0], B.max_stack(s[0])
    where = range(len(slots)) if where is None else where
    if cap > 1:
        for i in where:
            t = slots[i]
            if t is not None and t[0] == item and t[1] < cap and t[2] == s[2]:
                t[1] += 1
                return True
    for i in where:
        if slots[i] is None:
            slots[i] = I.stack(item, 1, s[2])
            return True
    return False


def _bobber_brain(m: Mob, world, player, day: float, events: list) -> None:  # noqa: ANN001, ARG001
    """A float on a line: it flies, lies on the water, and dips when something takes the bait."""
    m.check_liquids(world)
    if m.in_water:
        m.vx *= 0.5
        m.vz *= 0.5
        m.vy = m.vy * 0.5 + 0.03
        m.wander -= TICK
        if m.mode == "bite":
            m.vy -= 0.035  # pulled under
            if m.wander <= 0:
                m.mode, m.wander = "wait", float(m.rng.uniform(4, 12))
        elif m.wander <= 0:
            m.mode, m.wander = "bite", 1.6
            events.append("bite")
    else:
        m.vy = (m.vy - 0.04) * 0.98
        m.vx *= 0.98
        m.vz *= 0.98
        if m.on_ground:
            m.vx = m.vz = 0.0
    m.move(world, m.vx, m.vy, m.vz)
    if m.age > 120:
        m.gone = True


_red, _white = E._box_tex((204, 44, 40), 901), E._box_tex((240, 240, 236), 902)
E.MODELS["bobber"] = [((3, 2, 3), (0, 2, 0), (0, 1, 0), None, _red), ((3, 2, 3), (0, 0, 0), (0, 1, 0), None, _white)]
E.MOB_SIZE["bobber"] = (0.2, 0.25)
E.MOB_HEALTH["bobber"] = 1
E.BRAINS["bobber"] = _bobber_brain
E.THINGS.add("bobber")  # (in the list of creatures, but a thing)


class MachinesMixin:
    """Mixed into the game by phase2.py."""

    bobber: Mob | None = None  # the float of the line this player has out
    waypoint: tuple | None = None  # where the compass points (None: home)
    _fixing = False

    def _m2(self) -> dict:
        """What these machines remember in this realm (saved with it)."""
        st = self.__dict__.get("_m2_state")
        if st is None:
            st = self.__dict__["_m2_state"] = {"notes": {}, "sensors": set(), "night": set(), "pulses": {},
                                               "live": set(), "troughs": {}}
        return st

    # --- saving -----------------------------------------------------------------------------------------------------

    def _store_extras(self, r: dict) -> None:
        super()._store_extras(r)
        st = self._m2()
        r[realm_key("machines2", self.dim)] = {
            "notes": [[*pos, n] for pos, n in st["notes"].items()],
            "sensors": [[*pos, int(pos in st["night"])] for pos in sorted(st["sensors"])],
            "troughs": [[*pos, *v] for pos, v in st["troughs"].items()]}
        if self.waypoint is not None:
            r["waypoint"] = [round(self.waypoint[0], 1), round(self.waypoint[1], 1)]

    def _load_extras(self, r: dict) -> None:
        super()._load_extras(r)
        self.__dict__.pop("_m2_state", None)
        st = self._m2()
        data = r.get(realm_key("machines2", self.dim))
        data = data if isinstance(data, dict) else {}
        try:
            for x, y, z, n in data.get("notes", [])[:4096]:
                st["notes"][(int(x), int(y), int(z))] = int(n) % NOTES
            for x, y, z, night in data.get("sensors", [])[:4096]:
                st["sensors"].add((int(x), int(y), int(z)))
                if night:
                    st["night"].add((int(x), int(y), int(z)))
            for x, y, z, item, n in data.get("troughs", [])[:1024]:
                st["troughs"][(int(x), int(y), int(z))] = [int(item), max(0, min(int(n), 64))]
            wp = r.get("waypoint")
            self.waypoint = (float(wp[0]), float(wp[1])) if isinstance(wp, list) and len(wp) == 2 else None
        except (TypeError, ValueError):
            pass
        self.bobber = None

    # --- setting down, and what goes when its hold goes -----------------------------------------------------------

    def plant_ok(self, block: int, x: int, y: int, z: int, pos: tuple) -> bool:
        w = self.world
        if block in B.WALL_PIECES:  # a torch, a lever or a button on a wall: the wall has to be a whole block
            dx, _dy, dz = B.ATTACH[block]
            return bool(B.OPAQUE[w.get(x + dx, y, z + dz)])
        if block in FLOORED:
            return w.get(x, y, z) == B.AIR and bool(B.SOLID[w.get(x, y - 1, z)]) and w.get(x, y - 1, z) not in B.FENCES
        if block in B.FENCES or block == B.FIRE:
            return w.get(x, y, z) == B.AIR
        if block in B.LADDERS:
            dx, dz = _WALLS[block - B.LADDER]
            return w.get(x, y, z) == B.AIR and bool(B.OPAQUE[w.get(x + dx, y, z + dz)])
        if block == B.BAMBOO:
            return w.get(x, y, z) == B.AIR and (w.get(x, y - 1, z) == B.BAMBOO or w.get(x, y - 1, z) in B.SOILS)
        return super().plant_ok(block, x, y, z, pos)

    def place_block(self, pos: tuple, normal: tuple, item: int) -> bool:
        if item in B.ON_WALL:
            item = self._hang(pos, tuple(normal), item)
            if item is None:
                return False
        if item == B.LADDER:  # on the wall that was clicked (or any wall there is, set down on a floor)
            k = {(1, 0, 0): 0, (-1, 0, 0): 1, (0, 0, 1): 2, (0, 0, -1): 3}.get(tuple(normal))
            if k is None:
                x, y, z = pos[0] + normal[0], pos[1] + normal[1], pos[2] + normal[2]
                k = next((i for i, (dx, dz) in enumerate(_WALLS) if B.OPAQUE[self.world.get(x + dx, y, z + dz)]), 0)
            item = B.LADDER + k
        return super().place_block(pos, normal, item)

    def _hang(self, pos: tuple, normal: tuple, item: int) -> int | None:
        """A torch, a lever or a button set down: on the side that was clicked it hangs there, touching it; on top
        of a block it stands; under one it goes to the floor if there is one, else to a wall beside it."""
        get = self.world.get
        k = _FACE_WALL.get(normal)
        if B.KIND[get(*pos)] == B.K_CROSS:  # (into a tuft of grass: where the grass stood)
            return item
        if k is not None:
            return B.ON_WALL[item] + k
        x, y, z = pos[0] + normal[0], pos[1] + normal[1], pos[2] + normal[2]
        if normal[1] > 0 or B.SOLID[get(x, y - 1, z)]:
            return item
        k = next((i for i, (dx, dz) in enumerate(_WALLS) if B.OPAQUE[get(x + dx, y, z + dz)]), None)
        return None if k is None else B.ON_WALL[item] + k

    def blocks_changed(self, changes: list, olds: list) -> None:  # noqa: C901, PLR0912
        super().blocks_changed(changes, olds)
        if self._fixing or self.world is None:
            return
        get, st = self.world.get, self._m2()
        fix: dict = {}
        gone = []  # cells that no longer hold up what stands or hangs on them
        for (x, y, z, b), old in zip(changes, olds, strict=True):
            if b == old:
                continue
            pos = (x, y, z)
            if old in B.CONTAINERS2 and b not in B.CONTAINERS2:
                self.spill_chest(pos, old)
            elif b in B.CONTAINERS2 and old not in B.CONTAINERS2:
                self.chest_slots(pos)  # (a hopper works from the moment it stands)
            if b == B.DAY_SENSOR and old != B.DAY_SENSOR_ON:
                st["sensors"].add(pos)
            if old == B.NOTE_BLOCK:
                st["notes"].pop(pos, None)
            if old == B.TROUGH and pos in st["troughs"]:
                item, n = st["troughs"].pop(pos)
                if n > 0:
                    self._spawn_drop(x + 0.5, y + 0.5, z + 0.5, I.stack(item, n))
            if not B.OPAQUE[b] or b in B.FENCES:  # what stood or hung on it goes with it
                gone.append((pos, b))
            for cx, cz in ((x, z), (x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):  # fences join what is beside them
                f = b if (cx, cz) == (x, z) else get(cx, y, cz)
                if f in B.FENCES and (cx, y, cz) not in fix:
                    mask = 0
                    for bit, (dx, dz) in enumerate(_SIDES):
                        n = b if (cx + dx, cz + dz) == (x, z) else get(cx + dx, y, cz + dz)
                        if n in B.FENCES or B.OPAQUE[n]:
                            mask |= 1 << bit
                    if B.FENCE + mask != f:
                        fix[(cx, y, cz)] = B.FENCE + mask
        while gone and len(fix) < 256:  # (and what stood on that, and so on: a stalk of cane, a vine)
            (x, y, z), b = gone.pop()
            for dx, dy, dz in _AROUND:
                n = (x + dx, y + dy, z + dz)
                nb = get(*n)
                if n in fix or B.ATTACH.get(nb) != (-dx, -dy, -dz):
                    continue
                if dy:  # on top of it (or hanging under it): a solid block holds it; a fence holds no rail
                    held = B.SOLID[b] and not (b in B.FENCES and nb in FLOORED)
                else:  # on its side: only a whole block
                    held = B.OPAQUE[b]
                if not held:
                    fix[n] = B.AIR
                    gone.append((n, B.AIR))
        if fix:
            for (x, y, z), b in fix.items():
                if b == B.AIR and not self.creative:
                    for item, n in B.drops(get(x, y, z), 0, self.rng):
                        self._spawn_drop(x + 0.5, y + 0.3, z + 0.5, I.stack(item, n))
            self._fixing = True
            try:
                self._set_blocks([(*pos, b) for pos, b in fix.items()])
            finally:
                self._fixing = False

    # --- the use button ---------------------------------------------------------------------------------------------

    def use_special(self, fresh: bool) -> bool:  # noqa: C901, PLR0911, PLR0912
        held, t = self.inv.held, self.target
        item = held[0] if held else 0
        if self.target_mob is None and t is not None:
            pos = t[0]
            b = self.world.get(*pos)
            if not (Qt.Key.Key_Shift in self.keys and held):
                if b in B.CONTAINERS2:
                    if fresh:
                        self.open_chest(pos)
                        self.sfx.play("chest_open" if b == B.BARREL else "click", 0.6)
                    return True
                if b == B.NOTE_BLOCK:
                    if fresh:
                        notes = self._m2()["notes"]
                        notes[pos] = (notes.get(pos, 0) + 1) % NOTES
                        self.play_note(pos)
                    return True
                if b in (B.DAY_SENSOR, B.DAY_SENSOR_ON):
                    if fresh:
                        st = self._m2()
                        st["sensors"].add(pos)
                        st["night"] ^= {pos}
                        self.say("Daylight sensor: lit by " + ("night" if pos in st["night"] else "day"), 2.5)
                        self.sfx.play("click", 0.6)
                        self._sensors()
                    return True
                if b in B.COMPOSTERS and (b == B.COMPOSTERS[3] or item in COMPOSTABLE):
                    if fresh or self.tick_count % 4 == 0:
                        self.compost(pos, item, by_hand=True)
                    return True
                if b == B.BELL:
                    if fresh:
                        self.ring_bell(pos)
                    return True
                if b == B.TROUGH and item in _FEEDS:
                    if fresh:
                        self._fill_trough(pos, item)
                    return True
            if item == B.COMPOST:
                return not fresh or self._spread(pos, b)
        if item == B.FISHING_ROD:
            return not fresh or self.fish()
        if item == B.COMPASS:
            return True  # (the waypoint is set by the hand that holds it: _update_hands)
        return super().use_special(fresh)

    def _update_hands(self, dt: float) -> None:
        held = self.inv.held
        if held is not None and held[0] == B.COMPASS and self.use_click and self.overlay is None:
            p = self.player
            if Qt.Key.Key_Shift in self.keys:
                self.waypoint = None
                self.say("Compass: pointing home again", 2.5)
            else:
                self.waypoint = (p.x, p.z)
                self.say(f"Compass: waypoint set here ({math.floor(p.x)}, {math.floor(p.z)})", 2.5)
            self.sfx.play("click", 0.6)
        super()._update_hands(dt)

    # --- the hopper and the dropper ---------------------------------------------------------------------------------

    def _store(self, pos: tuple, s: list | None):  # noqa: ANN202
        """(slots, the ones in question) of whatever holds things at ``pos``: to put the stack ``s`` in, or
        (``s`` None) to take one out; None where nothing does."""
        b = self.world.get(*pos)
        if B.FURNACE <= b < B.FURNACE + 8:
            f = self.furnaces.setdefault(pos, I.Furnace())
            if s is None:
                return f.slots, (2,)
            return f.slots, ((0,) if s[0] in I.SMELT else (1,) if I.fuel_time(s[0]) > 0 else ())
        if B.CHEST <= b <= B.OLD_CHEST or b in B.CONTAINERS2:
            slots = self.chest_slots(pos)
            return slots, range(len(slots))
        return None

    def _hoppers(self) -> None:
        get, live = self.world.get, self._m2()["live"]
        for pos, slots in list(self.chests.items()):
            if pos[1] < 0 or get(*pos) != B.HOPPER or pos in live:  # (a hopper with a signal on it holds still)
                continue
            x, y, z = pos
            # one thing in: what lies on it, or out of what stands on it
            took = False
            for d in self.drops:
                if d.item[1] > 0 and abs(d.x - x - 0.5) < 0.75 and abs(d.z - z - 0.5) < 0.75 and y + 0.5 < d.y < y + 1.7 \
                        and give(slots, d.item):
                    d.item[1] -= 1
                    took = True
                    break
            if took:
                self.drops = [d for d in self.drops if d.item[1] > 0]
            else:
                up = (x, y + 1, z)
                if get(*up) == B.COMPOSTERS[3]:
                    if give(slots, I.stack(B.COMPOST, 1)):
                        self._set_blocks([(*up, B.COMPOSTER)])
                else:
                    src = self._store(up, None)
                    if src is not None:
                        for i in src[1]:
                            s = src[0][i]
                            if s is not None and give(slots, s):
                                s[1] -= 1
                                if s[1] <= 0:
                                    src[0][i] = None
                                break
            # one thing out: into what stands under it
            down = (x, y - 1, z)
            below = get(*down)
            for i, s in enumerate(slots):
                if s is None:
                    continue
                if below in B.COMPOSTERS[:3] and s[0] in COMPOSTABLE:
                    ok = self.compost(down, s[0])
                else:
                    dst = self._store(down, s)
                    ok = dst is not None and give(dst[0], s, dst[1])
                if ok:
                    s[1] -= 1
                    if s[1] <= 0:
                        slots[i] = None
                    break

    def _drop_out(self, pos: tuple, b: int) -> None:  # noqa: C901
        """A dropper got a signal: one of the things in it goes out of its mouth."""
        slots = self.chest_slots(pos)
        full = [i for i, s in enumerate(slots or ()) if s is not None]
        d = B.FACING[b - B.DROPPER]
        self.sfx.play("click", self._near(pos))
        if not full:
            return
        i = full[int(self.rng.integers(len(full)))]
        s = slots[i]
        item, one = s[0], I.stack(s[0], 1, s[2])
        front = (pos[0] + d[0], pos[1] + d[1], pos[2] + d[2])
        fb = self.world.get(*front)
        cx, cy, cz = pos[0] + 0.5 + d[0] * 0.7, pos[1] + 0.5 + d[1] * 0.7, pos[2] + 0.5 + d[2] * 0.7
        dst = self._store(front, one)
        if dst is not None:
            if not give(dst[0], one, dst[1]):
                return
        elif item == B.ARROW:  # shot, as from a bow drawn half
            sh = Shot("arrow", cx, cy, cz, (cx + d[0], cy + d[1], cz + d[2]))
            v = Shot.KINDS["arrow"][2] * 0.75
            sh.vx, sh.vy, sh.vz, sh.owner = d[0] * v, d[1] * v + 0.02, d[2] * v, -1
            self.shots.append(sh)
        elif item == B.FLINT_STEEL:
            self.light_fire(front)
            return
        elif item == B.WATER_BUCKET and (fb == B.AIR or B.KIND[fb] == B.K_CROSS):
            self._set_blocks([(*front, B.WATER)])
            slots[i] = I.stack(B.BUCKET, 1)
            return
        elif (item in B.BOATS or item in B.CARTS) and self.place_vehicle(item, front, d):
            pass
        else:
            self._spawn_drop(cx, cy - 0.15, cz, one, v=(d[0] * 0.22, d[1] * 0.22 + 0.08, d[2] * 0.22), delay=0.6)
        s[1] -= 1
        if s[1] <= 0:
            slots[i] = None

    def light_fire(self, cell: tuple) -> bool:  # noqa: ARG002 - fire.py lights it
        return False

    def place_vehicle(self, item: int, cell: tuple, d: tuple) -> bool:  # noqa: ARG002 - vehicles.py sets it down
        return False

    def _near(self, pos: tuple, reach: float = 24.0) -> float:
        """How loud something at ``pos`` is to the player."""
        p = self.player
        return max(0.0, 1.0 - math.dist((p.x, p.y, p.z), (pos[0] + 0.5, pos[1] + 0.5, pos[2] + 0.5)) / reach)

    def machine_event(self, ev: tuple, changes: list) -> None:
        if ev[0] != "power":
            super().machine_event(ev, changes)
            return
        pos, on = ev[1], bool(ev[2])
        b = self.world.get(*pos)
        live = self._m2()["live"]
        was = pos in live
        if on:
            live.add(pos)
        else:
            live.discard(pos)
        if b in B.RAILS:
            self.rail_power(pos, b, on)
        elif on and not was:
            if b in B.DROPPERS:
                self._drop_out(pos, b)
            elif b == B.NOTE_BLOCK:
                self.play_note(pos)

    def rail_power(self, pos: tuple, b: int, on: bool) -> None:  # noqa: ARG002 - vehicles.py: a rail that got a signal
        return

    # --- the note block, the bell, the sensor, the target ------------------------------------------------------------

    def play_note(self, pos: tuple) -> None:
        n = self._m2()["notes"].get(pos, 0)
        mat = material_of(self.world.get(pos[0], pos[1] - 1, pos[2]))
        voice = {"wood": "bass", "stone": "drum", "sand": "drum", "gravel": "drum", "glass": "chime",
                 "metal": "chime"}.get(mat, "harp")
        self.sfx.play(f"note_{voice}{n}", self._near(pos, 40.0))
        self.particles.puff(pos[0] + 0.5, pos[1] + 1.25, pos[2] + 0.5, _NOTE_COLOURS[n], 2, 0.03)

    def ring_bell(self, pos: tuple) -> None:
        """A bell is heard a long way: every monster near shows itself for a moment."""
        self.sfx.play("bell", self._near(pos, 64.0))
        n = 0
        for m in self.mobs:
            if m.hostile and not m.dead and math.dist((m.x, m.z), (pos[0], pos[2])) < 32:
                n += 1
                self.particles.puff(m.x, m.y + m.height + 0.4, m.z, (255, 230, 120), 6, 0.06)
        self.say("The bell rings: " + ("no monsters near" if n == 0 else f"{n} monster{'s' if n > 1 else ''} near"), 3.0)

    def _sensors(self) -> None:
        st, w = self._m2(), self.world
        day = self.dim == "over" and self.env.day > 0.5
        changes = []
        for pos in list(st["sensors"]):
            b = w.get(*pos)
            if b == B.BORDER:
                continue
            if b not in (B.DAY_SENSOR, B.DAY_SENSOR_ON):
                st["sensors"].discard(pos)
                st["night"].discard(pos)
                continue
            lit = (day and w.light_at(pos[0], pos[1] + 1, pos[2])[0] >= 12) != (pos in st["night"])
            if lit != (b == B.DAY_SENSOR_ON):
                changes.append((*pos, B.DAY_SENSOR_ON if lit else B.DAY_SENSOR))
        if changes:
            self._set_blocks(changes)

    def pulse(self, pos: tuple, on: int, off: int, ticks: int = PULSE) -> None:
        """Light a block that gives a signal for a moment (a struck target, a rail under a cart)."""
        if self.world.get(*pos) != on:
            self._set_blocks([(*pos, on)])
        self._m2()["pulses"][pos] = [ticks, on, off]

    def _pulses(self) -> None:
        pulses = self._m2()["pulses"]
        done = []
        for pos, v in pulses.items():
            v[0] -= 1
            if v[0] <= 0:
                done.append(pos)
        changes = []
        for pos in done:
            _t, on, off = pulses.pop(pos)
            if self.world.get(*pos) == on:
                changes.append((*pos, off))
        if changes:
            self._set_blocks(changes)

    def shot_lands(self, s: Shot) -> None:
        super().shot_lands(s)
        pos = (math.floor(s.x + s.vx * 30), math.floor(s.y + s.vy * 30), math.floor(s.z + s.vz * 30))
        if self.world.get(*pos) in (B.TARGET, B.TARGET_ON):
            self.pulse(pos, B.TARGET_ON, B.TARGET)
            self.sfx.play("target", self._near(pos))
            if s.owner == self._lead_id():
                self.award("bullseye")

    # --- compost ------------------------------------------------------------------------------------------------------

    def compost(self, pos: tuple, item: int, by_hand: bool = False) -> bool:
        """One ``item`` into the bin at ``pos`` (by hand: a full bin gives its compost instead)."""
        b = self.world.get(*pos)
        if b not in B.COMPOSTERS:
            return False
        x, y, z = pos
        if b == B.COMPOSTERS[3]:
            if by_hand:
                self._set_blocks([(*pos, B.COMPOSTER)])
                self._spawn_drop(x + 0.5, y + 1.1, z + 0.5, I.stack(B.COMPOST, 1), 0.04)
                self.sfx.play("pop", 0.6)
                self.award("compost")
            return by_hand
        chance = COMPOSTABLE.get(item)
        if chance is None:
            return False
        if by_hand:
            if not self.creative:
                self.inv.take_held(1)
            self.swing = 1.0
        if self.rng.random() < chance:
            self._set_blocks([(*pos, b + 1)])
            self.particles.puff(x + 0.5, y + 1.0, z + 0.5, (120, 200, 80), 6, 0.05)
        self.sfx.play("place_grass", 0.5 * (1.0 if by_hand else self._near(pos)))
        return True

    def _spread(self, pos: tuple, b: int) -> bool:
        """Compost on a growing thing: it comes on at once."""
        x, y, z = pos
        changes: list = []
        if B.WHEAT <= b < B.WHEAT + 3:
            changes.append((x, y, z, b + 1))
        elif b == B.BERRY_BUSH:
            changes.append((x, y, z, B.BERRY_BUSH_RIPE))
        elif b in (B.OAK_SAPLING, B.BAMBOO, B.SUGAR_CANE):
            for _ in range(300):  # (its own chance, until it takes)
                self._grow(x, y, z, b, changes)
                if changes:
                    break
        if not changes:
            return False
        self._set_blocks(changes)
        self.particles.puff(x + 0.5, y + 0.5, z + 0.5, (120, 220, 90), 10, 0.08)
        self.sfx.play("place_grass", 0.6)
        if not self.creative:
            self.inv.take_held(1)
        self.swing = 1.0
        return True

    # --- the trough ---------------------------------------------------------------------------------------------------

    def _fill_trough(self, pos: tuple, item: int) -> None:
        tr = self._m2()["troughs"]
        have = tr.get(pos)
        if have is not None and have[1] > 0 and have[0] != item:
            self.say(f"This trough holds {B.NAMES[have[0]]}", 2.5)
            return
        n = 0 if have is None else have[1]
        if n >= 16:
            self.say("The trough is full", 2.0)
            return
        tr[pos] = [item, n + 1]
        if not self.creative:
            self.inv.take_held(1)
        self.swing = 1.0
        self.sfx.play("place_grass", 0.5)
        self.say(f"Trough: {n + 1} {B.NAMES[item]}", 2.0)

    def _troughs(self) -> None:
        """Now and then an animal near a filled trough eats from it: a grown one looks for a mate, a young one grows."""
        tr = self._m2()["troughs"]
        for pos, (item, n) in list(tr.items()):
            if n <= 0 or self.world.get(*pos) != B.TROUGH:
                if self.world.get(*pos) != B.BORDER:
                    tr.pop(pos, None)
                continue
            for m in self.mobs:
                if m.dead or item not in E.FOOD_OF.get(m.kind, ()) or abs(m.x - pos[0]) > 6 or abs(m.z - pos[2]) > 6 or \
                        abs(m.y - pos[1]) > 3:
                    continue
                if m.baby > 0:
                    m.baby = max(1.0, m.baby - 30.0)
                elif m.love <= 0 and m.breed_rest <= 0:
                    m.love = E.LOVE_TIME
                else:
                    continue
                self.particles.hearts(m.x, m.y + m.height, m.z, m.yaw, 2)
                tr[pos][1] -= 1
                break

    # --- the rod ------------------------------------------------------------------------------------------------------

    def bite_time(self, t: float) -> float:  # (Quickbite: sooner; enchants.py)
        return t

    def fish_catch(self, luck: int = 0) -> list:
        """What comes up on a line (``luck``, Lucky Line: the rarer things come oftener, the commoner less)."""
        table = [(it, wgt * (1 + luck) if wgt <= 4 else max(1, wgt - 8 * luck)) for it, wgt in CATCH]
        roll = float(self.rng.uniform(0, sum(wgt for _i, wgt in table)))
        for it, wgt in table:
            roll -= wgt
            if roll < 0:
                return I.stack(it, 1)
        return I.stack(table[-1][0], 1)

    def fish(self) -> bool:
        """The use button with a rod: cast the float, or pull it in (with whatever is on it)."""
        p, bob = self.player, self.bobber
        self.swing = 1.0
        if bob is not None and bob in self.mobs and not bob.gone:
            bob.gone = True
            self.bobber = None
            if bob.mode == "bite":
                catch = self.fish_catch()
                dx, dy, dz = p.x - bob.x, p.y + 1.0 - bob.y, p.z - bob.z
                dist = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
                self._spawn_drop(bob.x, bob.y + 0.3, bob.z, catch, delay=0.2,
                                 v=(dx / dist * 0.1 * min(dist, 6), 0.32, dz / dist * 0.1 * min(dist, 6)))
                self.gain_xp(int(self.rng.integers(1, 4)))
                self.sfx.play("splash_out", 0.6)
                self.award("fish")
            if not self.creative and self.inv.damage_held(1):
                self.sfx.play("break_tool")
            return True
        d, eye = self.look_dir(), self.eye()
        bob = Mob("bobber", eye[0] + d[0] * 0.5, eye[1] - 0.2 + d[1] * 0.5, eye[2] + d[2] * 0.5, self.rng)
        bob.vx, bob.vy, bob.vz = d[0] * 0.7, d[1] * 0.7 + 0.18, d[2] * 0.7
        bob.mode, bob.wander = "wait", self.bite_time(float(self.rng.uniform(4, 12)) * (0.6 if self.rain > 0.3 else 1.0))
        self.mobs.append(bob)
        self.bobber = bob
        self.sfx.play("bow", 0.4)
        return True

    def foe_event(self, m: Mob, ev: str, d: float) -> None:
        if ev == "bite":
            self.sfx.play("splash", max(0.2, 1 - d / 20) * 0.7)
            self.particles.puff(m.x, m.y + 0.2, m.z, (200, 220, 255), 10, 0.1)
        else:
            super().foe_event(m, ev, d)

    # --- every tick ---------------------------------------------------------------------------------------------------

    def more_tick(self) -> None:
        super().more_tick()
        t = self.tick_count
        if t % HOPPER_TICKS == 3:
            self._hoppers()
        if t % 20 == 7:
            self._sensors()
        if self._m2()["pulses"]:
            self._pulses()
        if t % 200 == 11 and self._m2()["troughs"]:
            self._troughs()
        bob = self.bobber
        if bob is not None:
            held = self.inv.held
            p = self.player
            if bob.gone or bob not in self.mobs or held is None or held[0] != B.FISHING_ROD or \
                    math.dist((bob.x, bob.z), (p.x, p.z)) > 28:
                bob.gone = True
                self.bobber = None

    # --- the compass on the screen ------------------------------------------------------------------------------------

    def _paint_hud(self, p, gw: int, gh: int) -> None:  # noqa: ANN001
        super()._paint_hud(p, gw, gh)
        inv = self.inv
        off = inv.slots[36] if len(inv.slots) > 36 else None
        if not ((inv.held and inv.held[0] == B.COMPASS) or (off and off[0] == B.COMPASS)) or self.overlay is not None:
            return
        pl = self.player
        tx, tz = self.waypoint if self.waypoint is not None else (self.spawn[0], self.spawn[2])
        cx = gw // 2
        marks = [("S", 0.0), ("W", 90.0), ("N", 180.0), ("E", -90.0),
                 ("*", math.degrees(math.atan2(-(tx - pl.x), tz - pl.z)))]
        for label, a in marks:
            da = (a - pl.yaw + 180.0) % 360.0 - 180.0
            if label == "*":
                da = max(-58.0, min(58.0, da))
            if abs(da) <= 58:
                G.draw_text(p, cx + int(da * 0.9), 3, label, (255, 214, 90) if label == "*" else (255, 255, 255),
                            align="center")
        dist = math.hypot(tx - pl.x, tz - pl.z)
        what = "Waypoint" if self.waypoint is not None else "Home"
        G.draw_text(p, cx, 13, f"{what} {dist:.0f} m   X {math.floor(pl.x)} Y {math.floor(pl.y)} Z {math.floor(pl.z)}",
                    (230, 230, 230), align="center")


_FEEDS = frozenset(i for foods in E.FOOD_OF.values() for i in foods)

__all__ = ["CATCH", "COMPOSTABLE", "FLOORED", "MachinesMixin", "give"]
