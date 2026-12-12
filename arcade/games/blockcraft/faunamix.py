"""The game's side of the newer animals (fauna.py): who appears where, coats and what passes to the young, shearing,
milk, eggs, honey, taming, leads, the shoulder bird, and what their ticks ask for (arrows, ink, a goat's ram).

Everything here runs where the world runs: alone, or on the host for every player (online.py makes "the player"
whoever is nearest, and sends what moves to the joined games)."""

from __future__ import annotations

import math

from PySide6.QtCore import Qt

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import entities as E
from app.arcade.games.blockcraft import items as I
from app.arcade.games.blockcraft import life as _life
from app.arcade.games.blockcraft.entities import BABY_TIME, TICK, Mob
from app.arcade.games.blockcraft.fauna import ARCHERS, PACED, SEA_LIFE, SKINS, TAME_FOOD

MAX_SEA = 26  # creatures of the sea near one player
MAX_FIREFLIES = 10
WOOL_BACK = 150.0  # seconds until a shorn sheep has its wool again
LAY_EVERY = (300.0, 600.0)  # seconds between a hen's eggs
LEAD_LEN = 6.0
_FLOWERS = frozenset((*B.FLOWERS, *B.FLOWERS2))
_SEA_KINDS = frozenset(k for row in SEA_LIFE.values() for k, _, _ in row)
_life.GROWING = _life.GROWING | {B.HIVE, B.BERRY_BUSH, B.BAMBOO}


class FaunaMixin:
    """Mixed into the game (before the mixins whose hooks it takes over)."""

    # --- who appears where --------------------------------------------------------------------------------------

    def _dress(self, m: Mob) -> None:
        """A coat (and a pace) for an animal that has just appeared."""
        n = SKINS.get(m.kind, 1)
        if n > 1 and self.rng.random() < 0.45:
            m.skin = int(self.rng.integers(1, n))
        if m.kind in PACED:
            m.pace = float(self.rng.uniform(0.85, 1.2))

    def _spawn_animals(self, near: float = 24.0, far: float = 60.0) -> None:
        before = len(self.mobs)
        super()._spawn_animals(near, far)
        for m in self.mobs[before:]:
            self._dress(m)

    def spawn_monsters(self, kind: str, x: int, y: int, z: int, top: int) -> None:
        """The newer night creatures take the place of some of the old ones, each in its own lands."""
        if self.dim == "over" and y >= top:
            biome, r = self.world.biome_name(x, z), self.rng.random()
            if biome in ("jungle", "bamboo_jungle", "rainforest") and r < 0.35:
                kind = "shadecat"
            elif biome in E.DRY_BIOMES and r < 0.3:
                kind = "scorpion"
            elif r < 0.55 and kind in ("zombie", "mummy", "wight"):
                kind = "dust_archer" if biome in E.DRY_BIOMES else ("frost_archer" if biome in E.COLD_BIOMES else kind)
                if kind in ("zombie", "mummy", "wight") and r < 0.2:
                    kind = "archer"
        elif self.dim == "over" and kind == "zombie" and self.rng.random() < 0.15:
            kind = "archer"  # in the caves too
        super().spawn_monsters(kind, x, y, z, top)

    def _spawn_more(self) -> None:
        super()._spawn_more()
        if self.dim != "over":
            return
        p, w, u = self.player, self.world, self.rng.uniform
        ang, r = u(0, 2 * math.pi), u(10, 34)
        x, z = math.floor(p.x + math.cos(ang) * r), math.floor(p.z + math.sin(ang) * r)
        sea = w.sea
        if w.get(x, sea - 1, z) == B.WATER and w.get(x, sea - 3, z) == B.WATER:
            self._spawn_sea(x, z, w.biome_name(x, z))
        elif self.env.day < 0.3 and sum(1 for m in self.mobs if m.kind == "firefly") < MAX_FIREFLIES:
            top = w.top_y(x, z)
            if top > sea - 1 and w.biome_name(x, z) in ("marsh", "mangrove_swamp", "jungle", "blossom_grove", "forest",
                                                       "flower_plains", "sunflower_meadow", "bamboo_jungle"):
                for _ in range(3):
                    self.mobs.append(Mob("firefly", x + u(-3, 3), top + u(1.5, 3.0), z + u(-3, 3), self.rng))

    def _spawn_sea(self, x: int, z: int, biome: str) -> None:
        table = SEA_LIFE.get(biome)
        if table is None or sum(1 for m in self.mobs if m.kind in _SEA_KINDS) >= MAX_SEA:
            return
        w = self.world
        kind, cap, school = table[int(self.rng.integers(0, len(table)))]
        if sum(1 for m in self.mobs if m.kind == kind) >= cap:
            return
        floor = w.sea - 1
        while floor > 2 and B.WATERY[w.get(x, floor, z)]:
            floor -= 1
        depth = w.sea - floor
        if depth < (7 if kind in ("whale", "shark") else 3):
            return
        deep = kind in ("angler", "glow_squid")
        y = floor + 2.0 + (0.0 if deep else float(self.rng.uniform(0, max(depth - 4, 0.1))))
        first = None
        for _ in range(int(self.rng.integers(max(1, school // 2), school + 1))):
            m = Mob(kind, x + self.rng.uniform(0.2, 0.8) + (self.rng.uniform(-2, 2) if first else 0), y,
                    z + self.rng.uniform(0.2, 0.8) + (self.rng.uniform(-2, 2) if first else 0), self.rng)
            if kind == "turtle":
                m.home, m.leash = (m.x, m.y, m.z, -1), 30.0
            if first is None:
                first = m
                self._dress(m)
            else:
                m.parent, m.skin = first, first.skin  # a school: one colour, one way
            self.mobs.append(m)

    # --- what their ticks ask for -------------------------------------------------------------------------------

    def foe_event(self, m: Mob, ev: str, d: float) -> None:
        near = max(0.15, 1 - d / 28)
        p = self.player
        if ev == "arrow":
            self._shoot(m, "frost_arrow" if m.kind == "frost_archer" else "arrow", float(self.rng.uniform(-0.04, 0.04)))
            self.sfx.play("bow", near)
        elif ev == "sting":
            if self.health > 0 and not self.creative:
                self.damage(E.MOB_DAMAGE.get(m.kind, 1), "mob")
                self.add_effect("poison", 7.0 if m.kind == "scorpion" else 3.0)
            self.sfx.play(m.kind, near)
        elif ev == "ram":
            if self.health > 0 and not self.creative:
                self.damage(E.MOB_DAMAGE.get(m.kind, 3), "mob")
            dx, dz = p.x - m.x, p.z - m.z
            dd = math.hypot(dx, dz) or 1.0
            p.vx += dx / dd * 1.1  # (a long way)
            p.vz += dz / dd * 1.1
            p.vy = 0.42
            self.sfx.play("attack", near)
        elif ev == "ink":
            for k in range(3):
                self.particles.puff(m.x, m.y + 0.3 * k, m.z, (14, 12, 22) if m.kind == "squid" else (60, 230, 200), 16, 0.12)
            if d < 4.5 and p.in_water and m.kind == "squid":
                self.add_effect("blind", 3.5)
            self.sfx.play("splash", near * 0.6)
        elif ev == "leap":
            self.particles.puff(m.x, m.y + 0.6, m.z, (200, 226, 250), 10, 0.15)
            self.sfx.play("splash", near * 0.5)
        elif ev == "chomp":
            self.particles.puff(m.x, m.y + 0.3, m.z, (190, 60, 60), 6, 0.08)
        else:
            super().foe_event(m, ev, d)

    def _mob_tick(self) -> None:
        super()._mob_tick()
        self._fauna_tick()

    def _fauna_tick(self) -> None:  # noqa: C901, PLR0912 - one small rule an animal
        p, w, t, rnd = self.player, self.world, self.tick_count, self.rng.random
        sneaking = getattr(p, "sneaking", False)
        fish = None
        for m in self.mobs:
            if m.dead:
                continue
            kind = m.kind
            if m.shorn > 0:
                m.shorn = max(0.0, m.shorn - TICK)
            if m.lead is not None:
                self._lead_tick(m)
            if kind == "chicken" and m.baby <= 0:
                if m.lay <= 0:
                    m.lay = float(self.rng.uniform(*LAY_EVERY))
                m.lay -= TICK
                if m.lay <= 0:
                    self._spawn_drop(m.x, m.y + 0.2, m.z, I.stack(B.EGG, 1), 0.02)
            elif kind == "deer":
                if not sneaking and m.panic <= 0 and (m.x - p.x) ** 2 + (m.z - p.z) ** 2 < 49 and not m.love:
                    m.panic = 3.0  # off it goes (creep up on it)
                    m.target_yaw = math.degrees(math.atan2(-(m.x - p.x), m.z - p.z))
            elif kind == "goat":
                if m.angry <= 0 and m.baby <= 0 and not self.creative and rnd() < 0.0015 and \
                        9 < (m.x - p.x) ** 2 + (m.z - p.z) ** 2 < 64:
                    m.angry = 3.0  # it lowers its head ...
                    self.sfx.play("goat", 0.6)
            elif kind == "monkey":
                if m.hit_wall and m.on_ground is False or (m.hit_wall and rnd() < 0.5):
                    a = math.radians(m.yaw)
                    b = w.get(math.floor(m.x - math.sin(a) * 0.7), math.floor(m.y + 0.5), math.floor(m.z + math.cos(a) * 0.7))
                    if b in B.LEAVES or b in I.LOGS or b in (B.PALM_LOG, B.REDWOOD_LOG, B.VINE):  # (LEAVES: a tuple of ids)
                        m.vy = 0.24  # up the tree
                        m.fall = 0.0
            elif kind == "shark" and t % 20 == 3 and (m.foe is None or m.foe.dead):
                if fish is None:
                    fish = [f for f in self.mobs if f.kind in ("fish", "reef_fish") and not f.dead]
                near = [f for f in fish if (f.x - m.x) ** 2 + (f.z - m.z) ** 2 < 100]
                if near and rnd() < 0.3:
                    m.foe = min(near, key=lambda f: (f.x - m.x) ** 2 + (f.z - m.z) ** 2)
            elif kind == "turtle" and m.baby > 0 and m.baby <= TICK * 1.5:
                self._spawn_drop(m.x, m.y + 0.3, m.z, I.stack(B.SCUTE, 1), 0.02)  # the young one's shell, outgrown
            elif kind == "whale" and t % 160 == 0 and m.in_water and \
                    not B.WATERY[w.get(math.floor(m.x), math.floor(m.y + 2.6), math.floor(m.z))]:
                for k in range(5):
                    self.particles.puff(m.x, m.y + 2.4 + k * 0.4, m.z, (226, 240, 250), 6, 0.1)
            if m.perch is not None:  # the bird on a shoulder goes where its player goes
                b = self._perch_body(m.perch)
                if b is None or b.in_water or b.sneaking:  # (sneaking sets it down)
                    m.perch, m.ridden, m.vy = None, False, 0.2
                else:
                    a = math.radians(b.yaw)
                    m.remember()
                    m.x, m.y, m.z = b.x + math.cos(a) * 0.36, b.y + 1.42, b.z + math.sin(a) * 0.36
                    m.yaw, m.swing_amount, m.fall = b.yaw, 0.0, 0.0

    # --- a lead ------------------------------------------------------------------------------------------------

    def _lead_tick(self, m: Mob) -> None:
        lead = m.lead
        if lead[0] == "p":
            if lead[1] != self._lead_id():
                return  # (another player holds it: their turn does this)
            tx, ty, tz = self.player.x, self.player.y, self.player.z
        else:
            tx, ty, tz = lead[1] + 0.5, lead[2], lead[3] + 0.5
            if self.world.get(lead[1], lead[2], lead[3]) not in B.FENCES:
                m.lead = None  # the post is gone
                self._spawn_drop(m.x, m.y + 0.5, m.z, I.stack(B.LEAD, 1))
                return
        dx, dz = tx - m.x, tz - m.z
        d = math.hypot(dx, dz)
        if d > LEAD_LEN * 2.5 or abs(ty - m.y) > 12:
            m.lead = None  # it snapped
            self._spawn_drop(m.x, m.y + 0.5, m.z, I.stack(B.LEAD, 1))
        elif d > LEAD_LEN:
            k = min(0.08, (d - LEAD_LEN) * 0.03)
            m.vx += dx / d * k
            m.vz += dz / d * k
            m.target_yaw, m.panic = math.degrees(math.atan2(-dx, dz)), 0.0
            if m.hit_wall and m.on_ground:
                m.vy = 0.42

    def _lead_id(self) -> int:
        a = getattr(self, "_actor", None)
        return a.pid if a is not None else 0

    def _led(self) -> list:
        me = ("p", self._lead_id())
        return [m for m in self.mobs if m.lead == me and not m.dead]

    def use_fence(self, pos: tuple) -> bool:
        """The use button on a fence: whatever the player leads is tied to it."""
        led = self._led()
        for m in led:
            m.lead = ("f", *pos)
            m.home, m.leash = None, 9.0
        if led:
            self.sfx.play("place_cloth")
            self.swing = 1.0
        return bool(led)

    def use_special(self, fresh: bool) -> bool:
        held, t = self.inv.held, self.target
        if self.target_mob is None and t is not None:
            pos, normal, _ = t
            b = self.world.get(*pos)
            if not (Qt.Key.Key_Shift in self.keys and held):
                if b in B.FENCES and fresh and self.use_fence(pos):
                    return True
                if b == B.HIVE_FULL:
                    return not fresh or self.use_hive(pos, b)
                if b == B.BERRY_BUSH_RIPE:
                    return not fresh or self.use_bush(pos)
            if held is not None and held[0] == B.EGG:
                return not fresh or self.throw_egg((pos[0] + normal[0], pos[1] + normal[1], pos[2] + normal[2]))
        return super().use_special(fresh)

    # --- the use button on an animal ------------------------------------------------------------------------------

    def _perch_body(self, pid: int):  # noqa: ANN202 - the body of the player ``pid`` (None: no longer in the game)
        if pid == self._lead_id():
            return self.player if self.health > 0 else None
        if getattr(self, "net_role", "") == "host":
            for a in self._cast():
                if (a.pid if a is not None else 0) == pid:
                    return self._body(a)
        return None

    def use_mob(self, m: Mob, fresh: bool) -> bool:  # noqa: C901, PLR0911, PLR0912
        held = self.inv.held
        item = held[0] if held else 0
        kind = m.kind
        if m.dead:
            return super().use_mob(m, fresh)
        if m.lead is not None and item != B.LEAD:  # take the lead off (from a fence: into the hand again)
            if fresh:
                if m.lead[0] == "f":
                    m.lead = ("p", self._lead_id())
                else:
                    m.lead = None
                    if not self.creative:
                        self._spawn_drop(m.x, m.y + 0.5, m.z, I.stack(B.LEAD, 1))
                self.sfx.play("place_cloth")
            return True
        if item == B.LEAD and not m.hostile and kind not in E.SWIMMERS and kind not in E.BRAINS:
            if fresh and m.lead is None:
                m.lead = ("p", self._lead_id())
                if not self.creative:
                    self.inv.take_held(1)
                self.sfx.play("place_cloth")
                self.swing = 1.0
                self.say("On the lead. Use a fence to tie it up; use the animal to let it go")
                self.award("lead")
            return True
        if item == B.SHEARS and kind == "sheep":
            if fresh:
                if m.baby > 0 or m.shorn > 0:
                    self.say("Nothing to shear yet")
                    return True
                m.shorn = WOOL_BACK
                colour = (0, 7, 12, 15)[m.skin] if m.skin < 4 else 0
                for _ in range(int(self.rng.integers(1, 4))):
                    self._spawn_drop(m.x, m.y + 0.8, m.z, I.stack(B.WOOL + colour, 1))
                if not self.creative:
                    self.inv.damage_held(1)
                self.sfx.play("shear")
                self.swing = 1.0
                self.award("shear")
            return True
        if item == B.BUCKET and kind in ("cow", "goat", "bison"):
            if fresh:
                if m.baby > 0:
                    self.say("Too young to milk")
                    return True
                if not self.creative:
                    self.inv.take_held(1)
                if self.inv.add(B.MILK_BUCKET, 1):
                    self._spawn_drop(m.x, m.y + 0.8, m.z, I.stack(B.MILK_BUCKET, 1))
                self.sfx.play("milk")
                self.swing = 1.0
                self.award("milk")
            return True
        food = TAME_FOOD.get(kind)
        if food is not None:
            if not m.tame:
                if item in food and m.baby <= 0:
                    if fresh:
                        if not self.creative:
                            self.inv.take_held(1)
                        self.sfx.play("eat", 0.6)
                        self.swing = 1.0
                        if self.rng.random() < 0.4:
                            m.tame, m.home, m.panic = True, None, 0.0
                            self.particles.hearts(m.x, m.y + m.height, m.z, self.player.yaw)
                            self.say(f"The {kind.replace('_', ' ')} is yours. Use it with an empty hand: " +
                                     ("onto your shoulder (sneak sets it down)" if kind == "parrot" else "stay / follow"),
                                     6.0)
                            self.sfx.play(kind)
                            self.award("tame")
                        else:
                            self.particles.puff(m.x, m.y + m.height, m.z, (120, 120, 120), 5, 0.05)
                    return True
            elif held is None:
                if fresh:
                    if kind == "parrot":
                        me = self._lead_id()
                        if m.perch is None and not any(o.perch == me for o in self.mobs):
                            m.perch, m.ridden, m.sitting = me, True, False
                    else:
                        m.sitting = not m.sitting
                        self.say("It stays" if m.sitting else "It follows")
                    self.sfx.play(kind, 0.6)
                return True
        return super().use_mob(m, fresh)

    def _breed_tick(self) -> None:
        """What passes from the pair to the young: the coat of one of them (seldom a new one), and a mount's pace."""
        before = len(self.mobs)
        grown = [m for m in self.mobs if m.love > 0]
        super()._breed_tick()
        for young in self.mobs[before:]:
            pair = [m for m in grown if m.kind == young.kind and m.love <= 0 and
                    (m.x - young.x) ** 2 + (m.z - young.z) ** 2 < 16] or [young.parent or young]
            n = SKINS.get(young.kind, 1)
            young.skin = pair[int(self.rng.integers(0, len(pair)))].skin
            if n > 1 and self.rng.random() < 0.06:
                young.skin = int(self.rng.integers(0, n))
            pace = sum(m.pace for m in pair) / len(pair) + float(self.rng.uniform(-0.06, 0.08))
            young.pace = max(0.75, min(1.35, pace))

    # --- eggs, hives, berries: the use button on a block or with an item ------------------------------------------

    def throw_egg(self, cell: tuple) -> bool:
        """An egg set down on the ground: now and then a chick comes out of it."""
        x, y, z = cell
        if not self.creative:
            self.inv.take_held(1)
        self.particles.puff(x + 0.5, y + 0.2, z + 0.5, (244, 236, 214), 8, 0.08)
        self.sfx.play("place_stone", 0.5)
        if self.rng.random() < 0.34:
            chick = Mob("chicken", x + 0.5, y + 0.05, z + 0.5, self.rng)
            chick.make_baby(BABY_TIME)
            self.mobs.append(chick)
            self.award("hatch")
        return True

    def use_hive(self, pos: tuple, b: int) -> bool:
        held = self.inv.held
        item = held[0] if held else 0
        if b != B.HIVE_FULL or item not in (B.GLASS_BOTTLE, B.SHEARS):
            if b == B.HIVE_FULL:
                self.say("Honey: take it with a glass bottle, or cut the comb with shears")
            return b == B.HIVE_FULL
        x, y, z = pos
        if item == B.GLASS_BOTTLE:
            if not self.creative:
                self.inv.take_held(1)
            if self.inv.add(B.HONEY_BOTTLE, 1):
                self._spawn_drop(x + 0.5, y + 0.5, z + 0.5, I.stack(B.HONEY_BOTTLE, 1))
        else:
            for _ in range(3):
                self._spawn_drop(x + 0.5, y - 0.2, z + 0.5, I.stack(B.HONEYCOMB, 1))
            if not self.creative:
                self.inv.damage_held(1)
        self._set_blocks([(x, y, z, B.HIVE)])
        self.sfx.play("shear")
        self.swing = 1.0
        self.award("honey")
        smoke = any(self.world.get(x + dx, y - dy, z + dz) == B.CAMPFIRE for dy in range(1, 6) for dx in (-1, 0, 1)
                    for dz in (-1, 0, 1))
        if not smoke:  # no smoke under the hive: its bees take it badly
            for m in self.mobs:
                if m.kind == "bee" and (m.x - x) ** 2 + (m.z - z) ** 2 < 144:
                    m.angry = 12.0
        return True

    def use_bush(self, pos: tuple) -> bool:
        x, y, z = pos
        self._set_blocks([(x, y, z, B.BERRY_BUSH)])
        self._spawn_drop(x + 0.5, y + 0.4, z + 0.5, I.stack(B.BERRIES, int(self.rng.integers(1, 4))))
        self.sfx.play("dig_grass", 0.7)
        self.swing = 1.0
        return True

    def _grow(self, x: int, y: int, z: int, b: int, changes: list) -> None:
        w, rnd = self.world, self.rng.random
        if b == B.HIVE:
            bees = sum(1 for m in self.mobs if m.kind == "bee" and (m.x - x) ** 2 + (m.z - z) ** 2 < 256)
            if bees < 3 and rnd() < 0.5 and w.get(x, y - 1, z) == B.AIR:
                bee = Mob("bee", x + 0.5, y - 0.8, z + 0.5, self.rng)
                bee.home = (x + 0.5, y - 1.0, z + 0.5, -1)
                self.mobs.append(bee)
            flowers = any(w.get(x + dx, y + dy, z + dz) in _FLOWERS for dx in range(-5, 6, 1) for dz in range(-5, 6, 1)
                          for dy in range(-6, 1))
            if flowers and rnd() < 0.3:
                changes.append((x, y, z, B.HIVE_FULL))
        elif b == B.BERRY_BUSH:
            if rnd() < 0.3:
                changes.append((x, y, z, B.BERRY_BUSH_RIPE))
        elif b == B.BAMBOO:
            if w.get(x, y + 1, z) == B.AIR and rnd() < 0.4:
                h = 1
                while w.get(x, y - h, z) == B.BAMBOO:
                    h += 1
                if h < 12:
                    changes.append((x, y + 1, z, B.BAMBOO))
        else:
            super()._grow(x, y, z, b, changes)


__all__ = ["ARCHERS", "FaunaMixin"]
