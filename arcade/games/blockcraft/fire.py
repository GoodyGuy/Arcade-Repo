"""Fire: a block that eats what burns beside it and creeps on; flint and steel, lava and lightning start it; rain
and water put it out; what it leaves is charred trunks and ash. Players and creatures that stand in it burn. The
campfire cooks and gives light without spreading.

Each fire is looked at about four times a second, a share of them a tick, so a burning forest costs a tick little.
The world rule "fire" (False: fire neither spreads nor eats anything) is the host's; a joined game only sees the
blocks change."""

from __future__ import annotations

import math

from PySide6.QtCore import Qt

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import entities as E
from app.arcade.games.blockcraft import items as I
from app.arcade.games.blockcraft import life as _life
from app.arcade.games.blockcraft.entities import BlockEntity
from app.arcade.games.blockcraft.life import realm_key
from app.arcade.games.blockcraft.more import PORTAL_KINDS

MAX_FIRES = 400  # more than this and nothing new catches (the frame rate comes first)
STEP_TICKS, SHARE = 5, 60  # every so many ticks, so many fires are looked at
COOK_SECONDS = 15.0
_AROUND = ((0, 1, 0), (1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (0, -1, 0))
# block -> (how readily it catches: the chance in a second, the seconds it burns)
FLAMMABLE: dict[int, tuple[float, float]] = {}
for _b in (*I.LOGS, B.PALM_LOG, B.REDWOOD_LOG, B.VERGE_LOG, B.MUSHROOM_STEM):
    FLAMMABLE[_b] = (0.3, 9.0)
for _b in (*I.PLANKS, B.REDWOOD_PLANKS, B.BOOKSHELF, B.CRAFTING_TABLE, B.NOTE_BLOCK, B.BARREL, B.TROUGH, B.MAP_TABLE,
           B.READING_DESK, B.DAY_SENSOR, B.DAY_SENSOR_ON, *B.COMPOSTERS, *B.FENCES, *B.LADDERS, B.HIVE, B.HIVE_FULL):
    FLAMMABLE[_b] = (0.45, 5.0)
for _b in (*B.LEAVES, B.VERGE_LEAVES, *range(B.WOOL, B.WOOL + 16), B.HAY, B.TARGET, B.TARGET_ON, B.RED_CAP,
           B.BROWN_CAP):
    FLAMMABLE[_b] = (0.9, 2.0)
for _b in (B.TALL_GRASS, B.FERN, B.DEAD_BUSH, B.DRY_TUFT, B.SUGAR_CANE, B.BAMBOO, B.VINE, B.OAK_SAPLING, B.PETALS,
           B.BERRY_BUSH, B.BERRY_BUSH_RIPE, B.CATTAIL, *B.FLOWERS, *B.FLOWERS2, B.WHEAT, B.WHEAT + 1, B.WHEAT + 2,
           B.WHEAT + 3):
    FLAMMABLE[_b] = (1.2, 1.0)
FLAMMABLE[B.TNT] = (0.6, 1.0)
_TRUNKS = frozenset({*I.LOGS, B.PALM_LOG, B.REDWOOD_LOG, B.VERGE_LOG})
_ETERNAL = frozenset({B.MAGMA, B.SCORIA})  # fire on these never dies of itself
_GREEN = frozenset({B.GRASS, B.DRY_GRASS, B.MARSH_GRASS, B.SNOWY_GRASS, B.MYCELIUM})
_SOFT = frozenset({B.AIR, B.TALL_GRASS, B.FERN, B.DEAD_BUSH, B.DRY_TUFT, B.PETALS})  # fire takes the place of these
FIREPROOF = {"cinder", "cinder_king"}  # creatures that fire does nothing to
_COOKS = {raw: done for raw, done in I.SMELT.items() if done in B.FOOD}
_PORTAL_STONE = frozenset(b for frames, *_rest in PORTAL_KINDS.values() for b in frames)  # flint lights a gate there
_life.GROWING = _life.GROWING | B.LAVA_SET | {B.CAMPFIRE}


class FireMixin:
    """Mixed into the game by phase2.py."""

    _thunder_seen = False

    def _fires(self) -> dict:
        st = self.__dict__.get("_fire_state")
        if st is None:
            st = self.__dict__["_fire_state"] = {"fires": {}, "camps": {}, "turn": 0}
        return st

    @property
    def fire_spreads(self) -> bool:
        return self.rules.get("fire") is not False

    # --- saving -----------------------------------------------------------------------------------------------------

    def _store_extras(self, r: dict) -> None:
        super()._store_extras(r)
        st = self._fires()
        r[realm_key("fires", self.dim)] = [list(pos) for pos in list(st["fires"])[:MAX_FIRES]]
        r[realm_key("camps", self.dim)] = [[*pos, [[i, round(t, 1)] for i, t in food]] for pos, food in st["camps"].items()
                                           if food][:256]

    def _load_extras(self, r: dict) -> None:
        super()._load_extras(r)
        self.__dict__.pop("_fire_state", None)
        st = self._fires()
        try:
            for x, y, z in (r.get(realm_key("fires", self.dim)) or [])[:MAX_FIRES]:
                st["fires"][(int(x), int(y), int(z))] = [0.0, self.world_time]
            for x, y, z, food in (r.get(realm_key("camps", self.dim)) or [])[:256]:
                st["camps"][(int(x), int(y), int(z))] = [[int(i), float(t)] for i, t in food[:4] if int(i) in _COOKS]
        except (TypeError, ValueError):
            pass

    # --- lighting and putting out -------------------------------------------------------------------------------------

    def _doused(self, x: int, y: int, z: int) -> bool:
        get = self.world.get
        return any(B.FLUID[get(x + dx, y + dy, z + dz)] for dx, dy, dz in _AROUND) or \
            (self.rain > 0.3 and self.raining_at(x, y, z))

    def light_fire(self, cell: tuple) -> bool:
        """Fire in an open cell (not in the wet): True when it burns there now."""
        x, y, z = cell
        w, st = self.world, self._fires()
        b = w.get(x, y, z)
        if b == B.CAMPFIRE_OUT:
            self._set_blocks([(x, y, z, B.CAMPFIRE)])
            return True
        if b not in _SOFT or not w.inside(x, y, z) or len(st["fires"]) >= MAX_FIRES:
            return False
        if self._doused(x, y, z):
            self.particles.puff(x + 0.5, y + 0.3, z + 0.5, (200, 200, 200), 5, 0.04)
            self.sfx.play("fizz", self._near(cell))
            return False
        self._set_blocks([(x, y, z, B.FIRE)])
        st["fires"][cell] = [0.0, self.world_time]
        return True

    def use_special(self, fresh: bool) -> bool:  # noqa: C901, PLR0911
        held, t = self.inv.held, self.target
        item = held[0] if held else 0
        if self.target_mob is None and t is not None:
            pos, normal, _ = t
            b = self.world.get(*pos)
            if item == B.FLINT_STEEL and b != B.TNT and b not in _PORTAL_STONE:
                if fresh:
                    cell = pos if b in (B.CAMPFIRE_OUT, *_SOFT) else (pos[0] + normal[0], pos[1] + normal[1],
                                                                       pos[2] + normal[2])
                    lit = self.light_fire(cell)
                    self.sfx.play("fuse" if lit else "click", 0.5)
                    self.swing = 1.0
                    if lit:
                        if not self.creative and self.inv.damage_held(1):
                            self.sfx.play("break_tool")
                        self.award("firestarter")
                return True
            if b == B.CAMPFIRE and not (Qt.Key.Key_Shift in self.keys and held):
                if item in _COOKS:
                    food = self._fires()["camps"].setdefault(pos, [])
                    if fresh and len(food) < 4:
                        food.append([item, COOK_SECONDS])
                        if not self.creative:
                            self.inv.take_held(1)
                        self.sfx.play("place_wood", 0.5)
                        self.swing = 1.0
                    return True
                info = B.tool_info(item)
                if info is not None and info[1] == 2:  # a shovel smothers it
                    if fresh:
                        self._set_blocks([(*pos, B.CAMPFIRE_OUT)])
                        self.sfx.play("fizz", 0.6)
                        self.swing = 1.0
                    return True
        return super().use_special(fresh)

    def shot_lands(self, s) -> None:  # noqa: ANN001 - a Shot
        super().shot_lands(s)
        if s.fire:  # (its point is in the block: the fire starts in the open cell it came through)
            k = 0.7 / (math.sqrt(s.vx * s.vx + s.vy * s.vy + s.vz * s.vz) or 1.0)
            self.light_fire((math.floor(s.x - s.vx * k), math.floor(s.y - s.vy * k), math.floor(s.z - s.vz * k)))

    def blocks_changed(self, changes: list, olds: list) -> None:
        super().blocks_changed(changes, olds)
        st = self._fires()
        for (x, y, z, b), old in zip(changes, olds, strict=True):
            if old == B.CAMPFIRE and b != B.CAMPFIRE:
                for item, _t in st["camps"].pop((x, y, z), ()):
                    self._spawn_drop(x + 0.5, y + 0.5, z + 0.5, I.stack(item, 1))
            if b == B.FIRE and (x, y, z) not in st["fires"]:
                st["fires"][(x, y, z)] = [0.0, self.world_time]

    def _grow(self, x: int, y: int, z: int, b: int, changes: list) -> None:
        if B.LAVAS[b]:  # lava, still or running, sets light to what burns beside or over it
            if self.fire_spreads and self.rng.random() < 0.3:
                get = self.world.get
                dx, dy, dz = (int(v) for v in self.rng.integers(-1, 2, 3))
                cx, cy, cz = x + dx, y + 1 + (dy > 0), z + dz
                if get(cx, cy, cz) in _SOFT and any(get(cx + ax, cy + ay, cz + az) in FLAMMABLE
                                                    for ax, ay, az in _AROUND):
                    self.light_fire((cx, cy, cz))
        elif b == B.CAMPFIRE:
            self._fires()["camps"].setdefault((x, y, z), [])
        else:
            super()._grow(x, y, z, b, changes)

    # --- burning --------------------------------------------------------------------------------------------------------

    def _fire_step(self) -> None:  # noqa: C901, PLR0912, PLR0915
        st = self._fires()
        fires = st["fires"]
        if not fires:
            return
        w, rnd, now = self.world, self.rng.random, self.world_time
        get = w.get
        spread = self.fire_spreads
        keys = list(fires)
        start = st["turn"] % len(keys)
        st["turn"] = start + SHARE
        changes: dict = {}
        heard = False
        for pos in (keys[start:start + SHARE] + keys[:max(0, start + SHARE - len(keys))])[:len(keys)]:
            x, y, z = pos
            b = changes.get(pos, get(x, y, z))
            if b != B.FIRE:
                if b != B.BORDER:
                    del fires[pos]
                continue
            f = fires[pos]
            dt = min(max(now - f[1], 0.05), 2.0)
            f[0] += dt
            f[1] = now
            below = get(x, y - 1, z)
            if self._doused(x, y, z):
                changes[pos] = B.AIR
                self.particles.puff(x + 0.5, y + 0.3, z + 0.5, (210, 210, 210), 4, 0.04)
                heard = True
                continue
            fuel = []
            for dx, dy, dz in _AROUND:
                n = (x + dx, y + dy, z + dz)
                nb = changes.get(n, get(*n))
                if nb in FLAMMABLE:
                    fuel.append((n, nb))
            if not fuel or not spread:
                # nothing to eat (or it may not eat): it dies of itself, soon on bare ground
                if below not in _ETERNAL and rnd() < dt * (0.6 if not fuel else 0.08):
                    changes[pos] = B.AIR
                    if below in _GREEN and rnd() < 0.5:
                        changes[(x, y - 1, z)] = B.ASH
                continue
            for n, nb in fuel:
                life = FLAMMABLE[nb][1]
                if rnd() < dt / life:  # burnt up: a trunk stays as charcoal, the rest is gone (the fire moves in)
                    if nb == B.TNT:
                        changes[n] = B.AIR
                        self.falling.append(BlockEntity(n[0] + 0.5, float(n[1]), n[2] + 0.5, B.TNT, fuse=2.0))
                    elif nb in _TRUNKS:
                        changes[n] = B.CHARRED_LOG
                        up = (n[0], n[1] + 1, n[2])  # the fire climbs: the trunk over it catches on one side
                        if changes.get(up, get(*up)) in FLAMMABLE and len(fires) < MAX_FIRES:
                            for dx, _dy, dz in _AROUND[1:5]:
                                a = (up[0] + dx, up[1], up[2] + dz)
                                if changes.get(a, get(*a)) in _SOFT:
                                    changes[a] = B.FIRE
                                    fires[a] = [0.0, now]
                                    break
                    else:
                        changes[n] = B.FIRE if len(fires) < MAX_FIRES else B.AIR
                        if changes[n] == B.FIRE:
                            fires[n] = [0.0, now]
            for _ in range(2):  # it reaches for an open place near it (more above than below) that has something to eat
                if len(fires) >= MAX_FIRES:
                    break
                a = (x + int(rnd() * 3) - 1, y + int(rnd() * 4) - 1, z + int(rnd() * 3) - 1)
                if changes.get(a, get(*a)) not in _SOFT:
                    continue
                catch = 0.0
                for dx, dy, dz in _AROUND:
                    hit = FLAMMABLE.get(changes.get((a[0] + dx, a[1] + dy, a[2] + dz), get(a[0] + dx, a[1] + dy, a[2] + dz)))
                    if hit is not None and hit[0] > catch:
                        catch = hit[0]
                if catch and rnd() < catch * dt:
                    changes[a] = B.FIRE
                    fires[a] = [0.0, now]
        if changes:
            sig = self.signals
            rows = [(*pos, b) for pos, b in changes.items()]
            self.machine_set(rows)  # (light and meshes over the next frames: a big fire must not stall one)
            for x, y, z, _b in rows:
                sig.poke(get, x, y, z)
        if heard:
            self.sfx.play("fizz", 0.5)
        if self.tick_count % 40 < STEP_TICKS:
            p = self.player
            near = min((math.dist((p.x, p.y, p.z), k) for k in keys[:40]), default=99.0)
            if near < 24:
                self.sfx.play("fire", max(0.15, 1 - near / 24))

    def _burn_bodies(self) -> None:
        """Whoever stands in fire catches it (and runs); water puts a burning creature out."""
        get, floor = self.world.get, math.floor
        p = self.player
        if not self.creative and self.health > 0:
            here = get(floor(p.x), floor(p.y + 0.1), floor(p.z))
            if here == B.FIRE or here == B.CAMPFIRE or get(floor(p.x), floor(p.y + 1.0), floor(p.z)) == B.FIRE:
                self.fire = max(self.fire, 2.0 if here == B.CAMPFIRE else 5.0)
        if self.tick_count % 5:
            return
        things = E.THINGS
        for m in self.mobs:
            if m.dead or m.kind in FIREPROOF or m.kind in things:
                continue
            if m.burning > 0 and m.in_water:
                m.burning = 0.0
            elif get(floor(m.x), floor(m.y + 0.1), floor(m.z)) in (B.FIRE, B.CAMPFIRE):
                m.burning = max(m.burning, 4.0)
            if m.burning > 0 and not m.hostile:
                m.panic = max(m.panic, 2.0)

    def _campfires(self) -> None:
        st = self._fires()
        get = self.world.get
        p = self.player
        for pos, food in list(st["camps"].items()):
            b = get(*pos)
            if b == B.BORDER:
                continue
            x, y, z = pos
            if b != B.CAMPFIRE:
                if b != B.CAMPFIRE_OUT or not food:
                    del st["camps"][pos]
                continue
            if any(B.FLUID[get(x + dx, y + dy, z + dz)] for dx, dy, dz in _AROUND):
                self._set_blocks([(x, y, z, B.CAMPFIRE_OUT)])
                self.sfx.play("fizz", self._near(pos))
                continue
            if abs(p.x - x) < 40 and abs(p.z - z) < 40:  # its smoke stands over it
                self.particles.puff(x + 0.5, y + 1.1 + (self.tick_count % 30) * 0.05, z + 0.5, (120, 120, 120), 1, 0.012)
            for entry in food:
                entry[1] -= 0.5
            for entry in [e for e in food if e[1] <= 0]:
                food.remove(entry)
                self._spawn_drop(x + 0.5, y + 0.6, z + 0.5, I.stack(_COOKS[entry[0]], 1), 0.05)
                self.sfx.play("pop", self._near(pos))
                self.award("campcook")

    def _lightning(self) -> None:
        """A flash of the storm now and then comes down near the player and sets light to what it strikes."""
        if self.rng.random() > 0.35:
            return
        p = self.player
        caps = [m for m in self.mobs if m.kind == "blastcap" and m.skin == 0 and math.dist((m.x, m.z), (p.x, p.z)) < 40]
        if caps and self.rng.random() < 0.5:  # (a bolt goes for what stands out: a blastcap out in the storm)
            m = caps[int(self.rng.integers(len(caps)))]
            x, z = math.floor(m.x), math.floor(m.z)
        else:
            a, r = float(self.rng.uniform(0, 6.283)), float(self.rng.uniform(8, 40))
            x, z = math.floor(p.x + math.cos(a) * r), math.floor(p.z + math.sin(a) * r)
        self.strike(x, z)

    def strike(self, x: int, z: int) -> None:
        """A bolt comes down at (x, z): a blastcap within four blocks of it is charged (stage 3); what burns there is lit
        when fire spreads in this world."""
        w = self.world
        y = w.top_y(x, z)
        self.particles.puff(x + 0.5, y + 1.5, z + 0.5, (230, 240, 255), 12, 0.25)
        for m in self.mobs:
            if m.kind == "blastcap" and m.skin == 0 and math.dist((m.x, m.z), (x + 0.5, z + 0.5)) < 4.0:
                m.skin = 1
                m.health = float(E.MOB_HEALTH["blastcap"])
                self.particles.puff(m.x, m.y + 0.8, m.z, (120, 180, 255), 24, 0.3)
        if not self.fire_spreads:
            return
        if w.get(x, y, z) in FLAMMABLE or w.get(x, y - 1, z) in FLAMMABLE or w.get(x, y, z) in _GREEN:
            cell = (x, y + 1, z)
            if w.get(*cell) in _SOFT and len(self._fires()["fires"]) < MAX_FIRES:  # (a bolt lights even in the rain)
                self._set_blocks([(*cell, B.FIRE)])
                self.particles.puff(x + 0.5, y + 1.5, z + 0.5, (255, 255, 220), 20, 0.3)

    def _shots_tick(self) -> None:
        get, floor = self.world.get, math.floor
        for s in self.shots:  # an arrow through fire carries it on
            if s.kind == "arrow" and not s.stuck:
                n = get(floor(s.x), floor(s.y), floor(s.z))
                if not s.fire and (n == B.FIRE or B.LAVAS[n]):
                    s.fire = True
                elif s.fire and self.tick_count % 2 == 0:
                    self.particles.puff(s.x, s.y, s.z, (255, 170, 70), 1, 0.02)
        super()._shots_tick()

    def more_tick(self) -> None:
        super().more_tick()
        t = self.tick_count
        if t % STEP_TICKS == 2:
            self._fire_step()
        if t % 10 == 6 and self._fires()["camps"]:
            self._campfires()
        self._burn_bodies()
        flash = getattr(self, "flash", 0.0) >= 1.0
        if flash and not self._thunder_seen and self.dim == "over":
            self._lightning()
        self._thunder_seen = flash


__all__ = ["FIREPROOF", "FLAMMABLE", "MAX_FIRES", "FireMixin"]
