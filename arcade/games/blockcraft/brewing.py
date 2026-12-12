"""Brewing (mixed into the game widget): the alembic, bottles, potions you drink or throw, and their effects on
creatures too.

* A glass bottle is filled at water. At an **alembic** (fed ember dust, which the Deep's cinders drop: one is twenty
  brews) a bottle of water and **deepwart** (it grows in the Deep, on cinder soil, and only on cinder soil anywhere)
  make a Plain Brew; a Plain Brew and an ingredient from somewhere in the world make a potion (``BREWS``: pearls from
  the coast, antlers from the woods, reef fish, glowing ink from the deep trench, magma rock from the volcanoes, a sky
  shard from the Sky Isles, a spider's eye ...). Signal dust makes it last longer, glow dust makes it stronger, a
  spoiled eye turns it into its opposite, blast powder makes it a splash potion, a slime ball makes a splash potion
  linger.
  Each brew takes twenty seconds; a hopper over an alembic feeds it, one under it takes the potions out.
* A potion is drunk like food is eaten; milk takes every effect away. A splash potion is thrown: what is near where it
  breaks gets the effect, the nearer the more. A lingering one leaves a cloud for a while.
* The potion's kind is in its damage number: the effect (low five bits), the level less one (two bits), longer (one
  bit), lingering (one bit).
Online the host brews, decides every effect and its time, and throws the potions (they are its shots)."""

from __future__ import annotations

import math

from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QPainter

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import gui as G
from app.arcade.games.blockcraft import items as I
from app.arcade.games.blockcraft import life as _life
from app.arcade.games.blockcraft.bestiary import Shot
from app.arcade.games.blockcraft.effects import EFFECTS
from app.arcade.games.blockcraft.entities import TICK

KINDS = ("", "healing", "regeneration", "speed", "slowness", "strength", "weakness", "leaping", "water_breathing",
         "night_vision", "fire_resistance", "invisibility", "slow_falling", "haste", "poison", "stoneskin", "lodestar")
# seconds a drink of each lasts (0: at once), and the highest level a deep shard takes it to
SECONDS = {"healing": 0, "regeneration": 45, "speed": 180, "slowness": 90, "strength": 180, "weakness": 90,
           "leaping": 180, "water_breathing": 180, "night_vision": 180, "fire_resistance": 180, "invisibility": 180,
           "slow_falling": 90, "haste": 180, "poison": 45, "stoneskin": 120, "lodestar": 180}
TOP = {"healing": 2, "regeneration": 2, "speed": 2, "slowness": 2, "strength": 2, "leaping": 2, "poison": 2,
       "haste": 2, "stoneskin": 2}
# ingredient: the potion it makes of a Plain Brew
BREWS = {B.PEARL: "healing", B.HONEYCOMB: "regeneration", B.SUGAR: "speed", B.ANTLER: "strength", B.HORN: "leaping",
         B.REEF_FISH: "water_breathing", B.GLOW_INK: "night_vision", B.MAGMA: "fire_resistance",
         B.FEATHER: "slow_falling", B.CRYSTAL_SHARD: "haste", B.SPORE: "poison", B.SCUTE: "stoneskin",
         B.SKY_SHARD: "lodestar", B.SPIDER_EYE: "poison"}
BASE_MAKERS = (B.DEEPWART,)  # ... and a bottle of water: a Plain Brew
TURN = {"speed": "slowness", "leaping": "slowness", "strength": "weakness", "healing": "poison",
        "regeneration": "poison", "night_vision": "invisibility"}  # what a spoiled eye makes of a potion
LONGER, STRONGER, TURNER, SPLASHER, LINGERER = B.REDSTONE, B.GLOW_DUST, B.SPOILED_EYE, B.BLAST_POWDER, B.SLIME_BALL
FUEL, FUEL_BREWS, BREW_TIME = B.EMBER_DUST, 20, 20.0
INGREDIENTS = frozenset({*BREWS, *BASE_MAKERS, LONGER, STRONGER, TURNER, SPLASHER, LINGERER})
BOTTLES = frozenset({B.WATER_BOTTLE, B.BASE_BREW, B.POTION, B.SPLASH_POTION})
DRINKS = frozenset({B.POTION, B.WATER_BOTTLE, B.BASE_BREW, B.MILK_BUCKET})
SPLASH_R, CLOUD_R, CLOUD_TIME = 4.0, 2.5, 10.0
WART_GROWS = 0.12  # the chance a random tick takes deepwart an age further
_life.GROWING = _life.GROWING | set(B.DEEPWART_AGES[:3])
Shot.KINDS["potion"] = (B.GLASS, (0.12, 0.12, 0.12), 0.55, 0.03, 0, False)


def potion(kind: str, level: int = 1, long: bool = False, linger: bool = False) -> int:
    """The damage number of a potion."""
    return KINDS.index(kind) | ((max(1, level) - 1) << 5) | (int(long) << 7) | (int(linger) << 8)


def potion_of(damage: int) -> tuple[str, int, bool, bool]:
    """(effect, level, longer, lingering) of a potion's damage number ("" for none)."""
    d = int(damage) & 0xFFFF
    k = d & 0x1F
    return (KINDS[k] if k < len(KINDS) else ""), ((d >> 5) & 3) + 1, bool(d & 0x80), bool(d & 0x100)


def seconds_of(damage: int, splash: bool = False) -> float:
    kind, level, long, _linger = potion_of(damage)
    s = SECONDS.get(kind, 0) * (8 / 3 if long else 1.0) * (0.5 if level > 1 else 1.0)
    return min(480.0, s * (0.75 if splash else 1.0))


def colour_of(damage: int) -> tuple:
    kind = potion_of(damage)[0]
    return EFFECTS[kind][1] if kind in EFFECTS else (90, 120, 230)


def _name(item: int, damage: int) -> str | None:
    if item not in (B.POTION, B.SPLASH_POTION) or not damage:
        return None
    kind, level, long, linger = potion_of(damage)
    if not kind:
        return None
    head = "Potion" if item == B.POTION else ("Lingering Potion" if linger else "Splash Potion")
    tail = (" II" if level > 1 else "") + (" (long)" if long else "")
    return f"{head} of {EFFECTS[kind][0]}{tail}"


B.NAME_HOOKS.append(_name)


def brew(bottle: list | None, ing: int) -> list | None:
    """What a bottle becomes with an ingredient (None: nothing)."""
    if bottle is None:
        return None
    item, dmg = bottle[0], bottle[2]
    if item == B.WATER_BOTTLE:
        if ing in BASE_MAKERS:
            return [B.BASE_BREW, 1, 0]
        if ing == TURNER:
            return [B.POTION, 1, potion("weakness")]
        return None
    if item == B.BASE_BREW:
        return [B.POTION, 1, potion(BREWS[ing])] if ing in BREWS else None
    if item not in (B.POTION, B.SPLASH_POTION):
        return None
    kind, level, long, linger = potion_of(dmg)
    if not kind:
        return None
    if ing == LONGER and not long and SECONDS.get(kind) and level == 1:
        return [item, 1, potion(kind, level, True, linger)]
    if ing == STRONGER and level < TOP.get(kind, 1):
        return [item, 1, potion(kind, level + 1, False, linger)]
    if ing == TURNER and kind in TURN:
        return [item, 1, potion(TURN[kind], 1, long and bool(SECONDS.get(TURN[kind])), linger)]
    if ing == SPLASHER and item == B.POTION:
        return [B.SPLASH_POTION, 1, dmg]
    if ing == LINGERER and item == B.SPLASH_POTION and not linger:
        return [item, 1, potion(kind, level, long, True)]
    return None


def recipes() -> list[tuple[list, int, list]]:
    """Every brew there is, for the recipe book: (bottle, ingredient, result)."""
    out = [([B.WATER_BOTTLE, 1, 0], m, [B.BASE_BREW, 1, 0]) for m in BASE_MAKERS]
    out.append(([B.WATER_BOTTLE, 1, 0], TURNER, [B.POTION, 1, potion("weakness")]))
    for ing, kind in BREWS.items():
        out.append(([B.BASE_BREW, 1, 0], ing, [B.POTION, 1, potion(kind)]))
    for kind in KINDS[1:]:
        base = [B.POTION, 1, potion(kind)]
        for ing in (LONGER, STRONGER, TURNER, SPLASHER):
            r = brew(base, ing)
            if r is not None:
                out.append((base, ing, r))
    out.append(([B.SPLASH_POTION, 1, potion("healing")], LINGERER, [B.SPLASH_POTION, 1, potion("healing", linger=True)]))
    return out


class Alembic:
    """One alembic: three bottles, the ingredient, the fuel; how far the brew is, the brews the fuel has left."""

    def __init__(self) -> None:
        self.slots: list = [None] * 5
        self.time = 0.0
        self.fuel = 0

    def to_json(self) -> list:
        return [list(s) if s else None for s in self.slots] + [round(self.time, 2), self.fuel]

    def load(self, data: list) -> None:
        for k in range(5):
            s = data[k] if k < len(data) else None
            if isinstance(s, list) and len(s) == 3 and all(type(v) is int for v in s) and s[0] in B.NAMES and s[1] > 0:
                self.slots[k] = [s[0], min(s[1], B.max_stack(s[0])), max(0, s[2])]
        if len(data) >= 7:
            self.time = max(0.0, min(float(data[5]), BREW_TIME))
            self.fuel = max(0, min(int(data[6]), FUEL_BREWS))

    def results(self) -> list | None:
        ing = self.slots[3]
        if ing is None:
            return None
        outs = [brew(self.slots[k], ing[0]) for k in range(3)]
        return outs if any(outs) else None

    def tick(self) -> str:
        """One game tick: "" or what happened ("done", "fuel")."""
        outs = self.results()
        ev = ""
        if outs is None:
            self.time = 0.0
            return ev
        if self.fuel <= 0:
            f = self.slots[4]
            if f is None or f[0] != FUEL:
                self.time = 0.0
                return ev
            f[1] -= 1
            if f[1] <= 0:
                self.slots[4] = None
            self.fuel = FUEL_BREWS
            ev = "fuel"
        self.time += TICK
        if self.time >= BREW_TIME:
            self.time = 0.0
            self.fuel -= 1
            for k in range(3):
                if outs[k] is not None:
                    self.slots[k] = outs[k]
            ing = self.slots[3]
            ing[1] -= 1
            if ing[1] <= 0:
                self.slots[3] = None
            ev = "done"
        return ev


class BrewMixin:
    """Alembics, drinking and throwing, the effects on creatures, the lingering clouds."""

    alembic_pos: tuple | None = None

    def _reset_brewing(self) -> None:
        self.alembics: dict = {}

    # --- the alembic -----------------------------------------------------------------------------------------------

    def open_alembic(self, pos: tuple) -> None:
        self.alembic_pos = pos
        self.alembics.setdefault(pos, Alembic())
        self.open_overlay("brew")

    def alembic_slots(self) -> list | None:
        a = self.alembics.get(self.alembic_pos)
        return a.slots if a is not None else None

    def _lay_brew(self, ox: int, oy: int) -> list:
        return [(("alc", 0), ox + 56, oy + 46), (("alc", 1), ox + 79, oy + 53), (("alc", 2), ox + 102, oy + 46),
                (("alc", 3), ox + 79, oy + 17), (("alc", 4), ox + 17, oy + 17)]

    def alembic_takes(self, k: int, item: int) -> bool:
        return item in BOTTLES if k < 3 else (item in INGREDIENTS if k == 3 else item == FUEL)

    def paint_brew(self, p: QPainter, ox: int, oy: int) -> None:
        dark = (64, 64, 64)
        G.draw_text(p, ox + 8, oy + 4, "Alembic", dark, False)
        a = self.alembics.get(self.alembic_pos)
        prog = a.time / BREW_TIME if a is not None else 0.0
        fuel = a.fuel / FUEL_BREWS if a is not None else 0.0
        # the fuel bar under the fuel, the coil down from the ingredient, the bubbles
        p.fillRect(QRect(ox + 16, oy + 37, 20, 4), QColor(60, 50, 40))
        p.fillRect(QRect(ox + 17, oy + 38, int(18 * fuel), 2), QColor(255, 150, 50))
        p.fillRect(QRect(ox + 105, oy + 17, 7, 27), QColor(139, 139, 139))
        if prog > 0:
            h = int(27 * prog)
            p.fillRect(QRect(ox + 106, oy + 17, 5, h), QColor(255, 255, 255))
        for k in range(3):
            lit = prog > 0 and int(self.time * 4 + k) % 3 == 0
            p.fillRect(QRect(ox + 64 + k * 5, oy + 36 - (k % 2) * 3, 2, 2), QColor(200, 230, 255) if lit else QColor(150, 150, 160))
        p.fillRect(QRect(ox + 86, oy + 35, 2, 10), QColor(120, 120, 130))
        p.fillRect(QRect(ox + 64, oy + 44, 47, 2), QColor(120, 120, 130))

    def _alembics_tick(self) -> None:
        for pos, a in list(self.alembics.items()):
            b = self.world.get(*pos)
            if b != B.ALEMBIC:
                if b != B.BORDER:
                    self.alembics.pop(pos, None)
                continue
            ev = a.tick()
            if ev == "done":
                self.sfx.play("brew", self._near_pos(pos))
                if self._near_pos(pos) > 0.5:  # (who stood by it saw it done)
                    self.award("brew")
                    if any(s is not None and s[0] in (B.POTION, B.SPLASH_POTION) and potion_of(s[2])[1] > 1
                           for s in a.slots[:3]):
                        self.award("strong_brew")
                self.particles.puff(pos[0] + 0.5, pos[1] + 0.9, pos[2] + 0.5, (180, 140, 255), 10, 0.06)
            elif a.time > 0 and self.tick_count % 6 == 0:
                self.particles.puff(pos[0] + 0.5, pos[1] + 0.95, pos[2] + 0.5, (220, 220, 240), 1, 0.02)

    def _near_pos(self, pos: tuple) -> float:
        p = self.player
        return max(0.0, 1.0 - math.dist((p.x, p.y, p.z), (pos[0] + 0.5, pos[1] + 0.5, pos[2] + 0.5)) / 16)

    def _store(self, pos: tuple, s: list | None):  # noqa: ANN202 - a hopper puts in and takes out
        if self.world.get(*pos) == B.ALEMBIC:
            a = self.alembics.setdefault(pos, Alembic())
            if s is None:  # (out: only a finished potion, one the waiting ingredient does nothing more to)
                ing = a.slots[3]
                return a.slots, tuple(k for k in range(3) if a.time <= 0 and a.slots[k] is not None and
                                      a.slots[k][0] in (B.POTION, B.SPLASH_POTION) and
                                      (ing is None or brew(a.slots[k], ing[0]) is None))
            return a.slots, tuple(k for k in range(5) if self.alembic_takes(k, s[0]))
        return super()._store(pos, s)

    def _store_more(self, r: dict) -> None:  # (the realm in hand: also one run in the background online)
        super()._store_more(r)
        from app.arcade.games.blockcraft.life import realm_key

        r[realm_key("alem", self.dim)] = [[*pos, *a.to_json()] for pos, a in self.alembics.items()]

    def _load_more(self, r: dict) -> None:
        super()._load_more(r)
        from app.arcade.games.blockcraft.life import realm_key

        self.alembics = {}
        for row in r.get(realm_key("alem", self.dim), []) or []:
            try:
                pos = (int(row[0]), int(row[1]), int(row[2]))
                a = Alembic()
                a.load(list(row[3:]))
                self.alembics[pos] = a
            except (TypeError, ValueError, IndexError):
                continue

    def break_block(self, x: int, y: int, z: int) -> None:
        a = self.alembics.pop((x, y, z), None) if self.world.get(x, y, z) == B.ALEMBIC else None
        super().break_block(x, y, z)
        if a is not None:
            for s in a.slots:
                if s is not None:
                    self._spawn_drop(x + 0.5, y + 0.5, z + 0.5, s, 0.15)

    # --- drinking -----------------------------------------------------------------------------------------------------

    def drinkable(self, held: list | None) -> bool:
        """A drink in hand, and nothing looked at that a right click would use instead."""
        if held is None or held[0] not in DRINKS or self.target_mob is not None:
            return False
        t = self.target
        return t is None or self.world.get(*t[0]) not in B.USE2 and self.world.get(*t[0]) != B.WATER

    def drink(self, held: list) -> None:
        """The last gulp of a potion (or milk): its effect (online the host's to give), the bottle (or bucket) back."""
        item, dmg = held[0], held[2]
        if getattr(self, "joined", False):
            self._say_host({"t": "drink", "i": int(item), "d": int(dmg) & 0xFFFF})
        else:
            self.drink_effect(item, dmg)
        self.sfx.play("burp", 0.5)
        self.particles.puff(self.player.x, self.player.y + 1.0, self.player.z, colour_of(dmg) if item == B.POTION
                            else (240, 240, 240), 8, 0.08)
        if not self.creative:
            self.inv.slots[self.inv.selected] = [B.BUCKET if item == B.MILK_BUCKET else B.GLASS_BOTTLE, 1, 0]

    def drink_effect(self, item: int, dmg: int) -> None:
        if item == B.MILK_BUCKET:
            self.clear_effects()
            self.award("milk_drink")
            return
        kind, level, _long, _linger = potion_of(dmg) if item == B.POTION else ("", 1, False, False)
        if kind:
            self.add_effect(kind, seconds_of(dmg), level)
            self.award("drink")

    # --- throwing ------------------------------------------------------------------------------------------------------

    def use_special(self, fresh: bool) -> bool:
        held = self.inv.held
        if held is not None and held[0] == B.SPLASH_POTION and self.target_mob is None:
            if fresh:
                self.throw_potion(held)
                self.award("splash")
            return True
        if held is not None and held[0] == B.DEEPWART and self.target is not None and self.target_mob is None:
            (x, y, z), _n, _ = self.target
            if self.world.get(x, y, z) == B.CINDER_SOIL and self.world.get(x, y + 1, z) == B.AIR:
                if fresh:  # (deepwart is set down on cinder soil, and on nothing else)
                    self._set_blocks([(x, y + 1, z, B.DEEPWART_CROP)])
                    self.sfx.play("place_grass")
                    self.swing = 1.0
                    self.award("wart")
                    if not self.creative:
                        self.inv.take_held(1)
                return True
        if held is not None and held[0] == B.GLASS_BOTTLE and fresh and self._fill_bottle():
            return True
        t = self.target
        if t is not None and self.world.get(*t[0]) == B.ALEMBIC and not (self._sneak_use() and held):
            if fresh:
                self.open_alembic(t[0])
            return True
        return super().use_special(fresh)

    def _grow(self, x: int, y: int, z: int, b: int, changes: list) -> None:
        if b in B.DEEPWART_AGES:  # on cinder soil, in the dark or the light, slowly
            if b != B.DEEPWART_AGES[3] and self.world.get(x, y - 1, z) == B.CINDER_SOIL and \
                    self.rng.random() < WART_GROWS:
                changes.append((x, y, z, b + 1))
            return
        super()._grow(x, y, z, b, changes)

    def _sneak_use(self) -> bool:
        from PySide6.QtCore import Qt

        return Qt.Key.Key_Shift in self.keys

    def _fill_bottle(self) -> bool:
        """A glass bottle dipped in the water looked at (or stood in): a bottle of water."""
        eye, d = self.eye(), self.look_dir()
        hit = None
        for k in range(1, 11):
            f = k * 0.45
            c = (math.floor(eye[0] + d[0] * f), math.floor(eye[1] + d[1] * f), math.floor(eye[2] + d[2] * f))
            b = self.world.get(*c)
            if b == B.WATER:
                hit = c
                break
            if B.SOLID[b]:
                break
        if hit is None:
            return False
        if not self.creative:
            self.inv.take_held(1)
            left = self.inv.add(B.WATER_BOTTLE, 1)
            if left:
                self._spawn_drop(self.player.x, self.player.y + 1.0, self.player.z, I.stack(B.WATER_BOTTLE, left))
        self.sfx.play("splash", 0.4)
        self.swing = 1.0
        return True

    def throw_potion(self, held: list) -> None:
        eye, d = self.eye(), self.look_dir()
        s = Shot("potion", eye[0] + d[0] * 0.4, eye[1] - 0.1 + d[1] * 0.4, eye[2] + d[2] * 0.4,
                 (eye[0] + d[0] * 30, eye[1] + d[1] * 30 + 2.0, eye[2] + d[2] * 30))
        s.vx, s.vy, s.vz = d[0] * 0.55, d[1] * 0.55 + 0.12, d[2] * 0.55
        s.potion = held[2]
        s.owner = self._lead_id()
        self.shots.append(s)
        del self.shots[:-120]
        if not self.creative:
            self.inv.take_held(1)
        self.sfx.play("bow", 0.5)
        self.swing = 1.0

    def shot_ends(self, s) -> None:  # noqa: ANN001
        if s.kind == "potion":
            self.potion_splash(s.x, s.y, s.z, getattr(s, "potion", 0))
            return
        super().shot_ends(s)

    def potion_splash(self, x: float, y: float, z: float, dmg: int) -> None:  # (not "splash": the title's words)
        """A splash potion broke here: everything near gets its effect, the nearer the more."""
        kind, level, _long, linger = potion_of(dmg)
        col = colour_of(dmg)
        self.particles.puff(x, y + 0.2, z, col, 30, 0.2)
        self.sfx.play("glass", 0.9)
        if not kind or getattr(self, "joined", False):
            return
        if linger:
            self.hazards.append(["cloud", x, y, z, 0.0, CLOUD_TIME, 0.0, float(KINDS.index(kind)), float(level)])
            return
        secs = seconds_of(dmg, True)
        self.effect_near(x, y, z, SPLASH_R, kind, secs, level)

    def effect_near(self, x: float, y: float, z: float, r: float, kind: str, secs: float, level: int) -> None:
        """Give an effect to every player and creature within ``r`` of a point (less, further away)."""
        for a in self._players_here():
            with self._as(a):
                p = self.player
                d = math.dist((p.x, p.y + 0.9, p.z), (x, y, z))
                if d < r and self.health > 0:
                    f = 1.0 - d / r * 0.75
                    if SECONDS.get(kind):
                        self.add_effect(kind, max(1.0, secs * f), level)
                    else:
                        self.add_effect(kind, 0.0, level) if f > 0.5 else self.add_effect(kind, 0.0, 1)
        for m in self.mobs:
            if m.dead or m.kind in ("bobber",) or getattr(m, "ridden", False) and m.kind in ("boat", "cart"):
                continue
            d = math.dist((m.x, m.y + m.height / 2, m.z), (x, y, z))
            if d < r:
                mob_effect(m, kind, secs * (1.0 - d / r * 0.75), level)

    def _players_here(self) -> list:
        return self._cast() if hasattr(self, "_cast") else [None]

    def _as(self, a):  # noqa: ANN001, ANN202
        if hasattr(self, "acting"):
            return self.acting(a)
        from contextlib import nullcontext

        return nullcontext()

    # --- every tick ----------------------------------------------------------------------------------------------------

    def _hazards_tick(self) -> None:
        clouds = [hz for hz in self.hazards if hz[0] == "cloud"]
        if clouds:
            self.hazards = [hz for hz in self.hazards if hz[0] != "cloud"]
        super()._hazards_tick()
        if not clouds:
            return
        t, host = self.tick_count, not getattr(self, "joined", False)
        for hz in clouds:
            k = int(hz[7]) if 0 < hz[7] < len(KINDS) else 1
            col = EFFECTS[KINDS[k]][1]
            for _n in range(3):
                a, rr = float(self.rng.uniform(0, 6.283)), float(self.rng.uniform(0, CLOUD_R))
                self.particles.puff(hz[1] + math.cos(a) * rr, hz[2] + 0.3, hz[3] + math.sin(a) * rr, col, 1, 0.02)
            hz[5] -= TICK
            if host and t % 10 == 0:
                secs = max(4.0, SECONDS.get(KINDS[k], 0) * 0.25)
                self.effect_near(hz[1], hz[2] + 0.5, hz[3], CLOUD_R, KINDS[k], secs, max(1, min(int(hz[8]), 2)))
            if hz[5] > 0:
                self.hazards.append(hz)

    def more_tick(self) -> None:
        super().more_tick()
        if self.alembics:
            self._alembics_tick()
        for m in self.mobs:
            fx = getattr(m, "fx", None)
            if fx:
                _mob_fx_tick(m, self.tick_count)


def mob_effect(m, kind: str, secs: float, level: int) -> None:  # noqa: ANN001
    """An effect on a creature (they take the ones that make sense for them)."""
    if kind == "healing":
        from app.arcade.games.blockcraft.entities import MOB_HEALTH

        m.health = min(float(MOB_HEALTH.get(m.kind, 10)), m.health + 4.0 * level)
        return
    if kind in ("regeneration", "poison", "speed", "slowness", "strength", "weakness", "fire_resistance",
                "slow_falling", "invisibility") and secs > 0:
        fx = getattr(m, "fx", None)
        if fx is None:
            fx = m.fx = {}
        old = fx.get(kind)
        if old is None or level > old[1] or secs > old[0]:
            fx[kind] = [min(secs, 480.0), level]
        _mob_pace(m)


def _mob_pace(m) -> None:  # noqa: ANN001
    fx = m.fx
    m.fx_pace = (1.0 + 0.3 * fx["speed"][1] if "speed" in fx else 1.0) * \
        (max(0.3, 1.0 - 0.25 * fx["slowness"][1]) if "slowness" in fx else 1.0)


def _mob_fx_tick(m, t: int) -> None:  # noqa: ANN001
    fx = m.fx
    if m.dead:
        return
    if "poison" in fx and t % 25 == 0 and m.health > 1:
        m.health -= 1
        m.hurt = 0.3
    if "regeneration" in fx and t % 50 == 0:
        from app.arcade.games.blockcraft.entities import MOB_HEALTH

        m.health = min(float(MOB_HEALTH.get(m.kind, 10)), m.health + 1)
    if "fire_resistance" in fx:
        m.burning = 0.0
    if "slow_falling" in fx:
        m.fall = 0.0
        if m.vy < -0.1:
            m.vy = -0.1
    out = {}
    for name, (left, lv) in fx.items():
        if left - TICK > 0:
            out[name] = [left - TICK, lv]
    m.fx = out
    _mob_pace(m)


__all__ = ["Alembic", "BREWS", "BrewMixin", "KINDS", "brew", "colour_of", "mob_effect", "potion", "potion_of",
           "recipes", "seconds_of"]
