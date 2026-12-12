"""Stage 3 of BlockCraft mixed into the game: the way to the Verge and what happens there, and the smaller things of
the stage that live on the game's side.

* **Strongholds** stand deep under the overworld (worldgen5.py builds them in new worlds; an older world has them
  laid into its saved changes when a player comes near, so that nothing is built where a player can watch). A
  **Verge Seeker**, used, says how far, which way and how deep the nearest one is.
* In each stands a **Verge Gate**: its frame takes the light of the three great ones' relics (the Wyrm's Plume, the
  Ember Heart, the Warden's Bough; each lights a third of the ring and stays in the bearer's hand). With all three
  the gate opens onto the Verge (more.py's portals carry the player; the far side is the landing isle).
* In the Verge's heart the **Gloam Sovereign** rises when a player steps into its arena (fauna3.py: its brain).
  Four anchor stones on pillars shield it (it takes a tenth of every blow while one burns, and mends) in its first
  and third phases; a blow or an arrow breaks one. Rifts open in the floor, gloamlings come, it takes wing, it rages.
  More players near it, more strength. When it falls: a burst of experience, a gate home in the arena, the ending
  and its credits, its crown.
* The **glider wing** (from the Verge's cities): held while falling, the player glides far and fast. The **Crown of
  the Verge**, carried, gives sight in the dark and slow mending.
* Night walkers that burn in daylight sometimes wear an old helmet (``skin`` 1) and do not burn; a blastcap struck
  near by lightning crackles; the Verge has its own creatures, the Deep's bastions their guards, every place its sound.

Kept in the saved record: ``gates`` (the relics in each gate's frame), ``holds`` (the strongholds already laid into an
older world), ``verge_gate`` (the gate last used to go to the Verge), ``sov_dead``. The Sovereign mid-fight is kept
with the other bosses (foes.py), the anchor stones as blocks."""

from __future__ import annotations

import math

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import book
from app.arcade.games.blockcraft import entities as E
from app.arcade.games.blockcraft import extras
from app.arcade.games.blockcraft import fauna3 as F3
from app.arcade.games.blockcraft import gui as G
from app.arcade.games.blockcraft import items2
from app.arcade.games.blockcraft import more as MO
from app.arcade.games.blockcraft import verge as V
from app.arcade.games.blockcraft import worldgen5 as W5
from app.arcade.games.blockcraft.entities import TICK, Mob
from app.arcade.games.blockcraft.life import REALM_NAMES

SOV = F3.SOVEREIGN
KEYS = {B.WYRM_PLUME: "plume", B.EMBER_HEART: "heart", B.WARDEN_BOUGH: "bough"}
KEY_NAMES = {"plume": "the Wyrm's Plume", "heart": "the Ember Heart", "bough": "the Warden's Bough"}
SHIELD = 0.1  # the part of a blow the Sovereign takes while an anchor stone burns
HEAL = 1.5  # strength it mends each second for each anchor stone that burns
CO_OP = 0.6  # each other player near the Sovereign: this much more strength (a blow does less)
RISE_REACH = 22.0  # a player this near the arena's middle wakes the Sovereign
VICTORY_XP = 800
ENDING_SECONDS = 34.0
GLIDE_FALL, GLIDE_SPEED = 0.05, 0.5  # blocks a tick: how fast a glider sinks, how fast it flies
HOLD_NEAR = 240  # an older world: a stronghold this near the player is laid into the saved changes
HOLD_STEP = 900  # blocks of a stronghold laid into the loaded land each tick (the rest go into the saved changes)
BOSS_MARKS = {"wyrm": (0.66, 0.33), "cinder_king": (0.5,), "thornwarden": (0.5,), SOV: F3.PHASE_MARKS}
_PHASE_SAY = ("", "", "The Gloam Sovereign takes wing!", "The arena breaks! Two anchor stones wake again!",
              "The Gloam Sovereign rages!")
CREDITS = (
    ("THE GLOAM SOVEREIGN IS BEATEN", (255, 236, 160), 2), ("", None, 1),
    ("The anchor stones are dark. The Verge is quiet.", (220, 210, 255), 1),
    ("Its crown is yours, and a gate home stands in the arena.", (220, 210, 255), 1), ("", None, 1), ("", None, 1),
    ("BLOCKCRAFT", (140, 220, 120), 2), ("", None, 1),
    ("A world of blocks for the arcade", (200, 200, 200), 1), ("", None, 1),
    ("Lands, caves and realms", (170, 150, 230), 1), ("grown from numbers, a chunk at a time", (200, 200, 200), 1),
    ("", None, 1), ("Creatures, great ones and their fights", (170, 150, 230), 1),
    ("every box and every move written by hand", (200, 200, 200), 1), ("", None, 1),
    ("Sounds and music", (170, 150, 230), 1), ("made from sine waves and noise", (200, 200, 200), 1), ("", None, 1),
    ("Thank you for playing", (255, 236, 160), 1), ("", None, 1),
    ("The world goes on: build, explore, come back.", (200, 200, 200), 1))


# --- the tables of the other parts --------------------------------------------------------------------------------------

MO.PORTAL_KINDS["verge"] = ((B.GATE_FRAME_LIT, B.GATE_FRAME), B.VERGE_PORTAL, -1, "Verge Gate")  # (lit with relics)
MO._PORTAL_OF.update({B.VERGE_PORTAL: "verge", B.VERGE_PORTAL + 1: "verge"})
for _b in (B.VERGE_PORTAL, B.VERGE_PORTAL + 1, B.GATE_FRAME, B.GATE_FRAME_LIT):
    MO._PORTALISH[_b] = True
REALM_NAMES["verge"] = "the Verge"
extras.LOOT["verge"] = ((B.GLIDER, 1, 1, 0.45), (B.DIAMOND, 2, 6, 0.7), (B.VERGE_LAMP, 2, 6, 0.6),
                        (B.GOLD_INGOT, 3, 9, 0.7), (B.GEM, 2, 6, 0.6), (B.RUNE_BOOK, 1, 1, 0.3),
                        (B.GOLDEN_APPLE, 1, 2, 0.35), (B.ARMOR0 + 11, 1, 1, 0.2), (B.RUNE_DUST, 2, 8, 0.6))
items2.FOUND.update({  # where the new land's blocks come from, for the recipe book
    **{_b: items2._WILD for _b in (B.PODZOL, B.PEBBLES, B.MOSS_CARPET, B.HANGING_ROOTS)},
    B.EMBERCAP: ("Grows in the Deep's fungal forests", "pick it"),
    B.DUSKBLOOM: ("Grows in the Verge's meadows", "pick it"),
    B.GLOAM_SAND: ("Found in the Verge's wastes", "dig it with a shovel"),
    B.RIFTSTONE: ("The ground of the Verge's heart", "it cannot be dug"),
})
book.RECIPES[:] = book._recipes()  # (the book was laid out when it was imported: again, with the above)
for _face, _base in W5.FACE_OF.items():  # the faces of a biome have its animals (and a few of their own)
    E.HABITAT[_face] = E.HABITAT.get(_base, ())
for _face, _who in (("flower_forest", ("bee", "bee", "rabbit")), ("snowy_forest", ("snow_fox", "deer", "rabbit")),
                    ("windswept_hills", ("goat", "goat", "sheep")), ("peat_bog", ("frog", "frog")),
                    ("eroded_mesa", ("camel", "goat")), ("wooded_plateau", ("horse", "deer"))):
    E.HABITAT[_face] = (*E.HABITAT.get(_face, ()), *_who)
_GOALS = [
    ("flowers", "In Full Bloom", "Walk through a flower forest", B.POPPY, ()),
    ("bog", "Peat and Pools", "Cross a peat bog", B.MUD, ()),
    ("lavasea", "Fire Sea", "Find the Deep's lava sea", B.BASALT, ()),
    ("fungal", "Cap Country", "Walk under the giant caps of the Deep", B.RED_MUSHROOM, ()),
    ("cloudwood", "Head in the Clouds", "Walk a cloud forest of the isles", B.CLOUD, ()),
    ("stronghold", "Old Stones", "Find a stronghold deep underground", B.GATE_FRAME, ()),
    ("gate_key", "Keyholder", "Set a great one's relic to a Verge Gate", B.GATE_FRAME_LIT, ()),
    ("verge", "Past the Verge", "Step through an open Verge Gate", B.VERGE_STONE, ()),
    ("anchor", "Unmoored", "Break an anchor stone of the Sovereign", B.ANCHOR_OUT, ()),
    ("sovereign", "Last Light", "Beat the Gloam Sovereign", B.CROWN, ()),
    ("glider", "Wings of Dusk", "Find a glider wing in a city of the Verge", B.GLIDER, (B.GLIDER,)),
]
for _g in _GOALS:
    if _g[0] not in book._ADV:
        book.ADVANCEMENTS.append(_g)
        book._ADV[_g[0]] = _g
book.BIOME_ADV.update({"flower_forest": "flowers", "peat_bog": "bog"})
book.REALM_ADV.update({"lava_sea": "lavasea", "fungal_forest": "fungal", "cloud_forest": "cloudwood"})

_damage = E.Mob.damage


def _warded(self, amount: float, from_x: float, from_z: float) -> None:  # noqa: ANN001
    """A blow, less what wards the creature (the Sovereign behind its anchor stones, or with many against it)."""
    _damage(self, amount * self.ward, from_x, from_z)


E.Mob.ward = 1.0
E.Mob.damage = _warded


def _compass(dx: float, dz: float) -> str:
    """The way from a point to another, in words (north: -z, east: +x)."""
    names = ("east", "south-east", "south", "south-west", "west", "north-west", "north", "north-east")
    return names[round(math.atan2(dz, dx) / (math.pi / 4)) % 8]


class Stage3Mixin:
    """See the module docstring."""

    def _reset_extras(self) -> None:
        super()._reset_extras()
        self.ending: float | None = None  # seconds into the ending (None: not showing)
        self._glide_t = 0.0
        self._hold_queue: list = []  # stronghold blocks still to set in the loaded land
        self._holds_seen: list = []  # the strongholds near the player (x, y, z), looked up now and then
        self._verge_music = 30.0

    # --- the hand ---------------------------------------------------------------------------------------------------

    def use_special(self, fresh: bool) -> bool:
        held = self.inv.held
        item = held[0] if held else 0
        if item == B.SEEKER and self.target_mob is None:
            if fresh:
                self._seek()
            return True
        if item == B.CROWN and self.target_mob is None and self.target is None:
            if fresh:
                self.say("The Crown of the Verge: carried, it lets you see in the dark and mend", 5.0)
                self.sfx.play("verge_chime", 0.8)
            return True
        return super().use_special(fresh)

    def use_more(self, pos: tuple, normal: tuple, b: int, fresh: bool) -> bool:
        if b in (B.GATE_FRAME, B.GATE_FRAME_LIT):
            held = self.inv.held
            if fresh:
                self._gate_use(pos, normal, held[0] if held else 0)
            return True
        if b == B.ANCHOR and self.dim == "verge":
            if fresh:
                self._shatter(pos)
                self.swing = 1.0
            return True
        return super().use_more(pos, normal, b, fresh)

    def dig_scale(self, t: float, b: int) -> float:
        if b == B.ANCHOR and self.dim == "verge":
            return 1.0  # (an anchor stone gives way to a second of blows)
        return super().dig_scale(t, b)

    def break_block(self, x: int, y: int, z: int) -> None:
        if self.dim == "verge" and self.world.get(x, y, z) == B.ANCHOR and not self.creative:
            self._shatter((x, y, z))
            return
        super().break_block(x, y, z)

    def shot_lands(self, s) -> None:  # noqa: ANN001 - a Shot
        super().shot_lands(s)
        if self.dim != "verge" or s.kind not in s.STICKS:
            return
        get = self.world.get
        for dx in (-1, 0, 1):  # (an arrow in an anchor stone, or against it)
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    c = (math.floor(s.x + dx * 0.6), math.floor(s.y + dy * 0.6), math.floor(s.z + dz * 0.6))
                    if get(*c) == B.ANCHOR:
                        self._shatter(c)
                        s.dead = True
                        return

    def _seek(self) -> None:
        """The Verge Seeker: the way, the distance and the depth of the nearest stronghold."""
        from app.arcade.games.blockcraft.flatgen import FlatGenerator

        p, gen = self.player, self.world.gen
        self.swing = 1.0
        self.sfx.play("seeker", 0.8)
        if self.dim != "over" or isinstance(gen, FlatGenerator) or not hasattr(gen, "columns"):
            self.say("The seeker's needle only spins: no stronghold lies under this land", 4.0)
            return
        holds = V.strongholds_near(gen, p.x, p.z, 2)
        if not holds:
            self.say("The seeker's needle hangs still: no stronghold within a thousand blocks", 4.0)
            return
        x, y, z = holds[0]
        dx, dz = x + 0.5 - p.x, z + 0.5 - p.z
        d = math.hypot(dx, dz)
        below = max(0, round(p.y - y))
        if d < 12:
            self.say(f"The seeker burns bright: a stronghold right here, {below} blocks down", 5.0)
        else:
            self.say(f"Stronghold: {round(d)} blocks {_compass(dx, dz)}, {below} below", 5.0)
        ux, uz = dx / max(d, 1e-6), dz / max(d, 1e-6)
        for k in range(3, 14, 2):  # a trail of sparks the way to go
            self.particles.puff(p.x + ux * k, p.y + 1.4, p.z + uz * k, (190, 140, 255), 3, 0.04)

    # --- the gate -------------------------------------------------------------------------------------------------

    def _gate_shape(self, pos: tuple, normal: tuple) -> tuple | None:
        """The opening of the Verge Gate whose frame is at ``pos``: (x, y, z of its lowest corner, wide, high, axis)."""
        cells = [(pos[0] + normal[0], pos[1] + normal[1], pos[2] + normal[2])]
        cells += [(pos[0] + d[0], pos[1] + d[1], pos[2] + d[2]) for d in MO._AROUND]
        for c in cells:
            for axis in (0, 1):
                shape = self.portal_shape("verge", c, axis)
                if shape is not None:
                    return (*shape, axis)
        return None

    def _gate_use(self, pos: tuple, normal: tuple, item: int) -> None:
        get = self.world.get
        if any(get(pos[0] + d[0], pos[1] + d[1], pos[2] + d[2]) in MO._PORTAL_OF for d in MO._AROUND):
            self.say("The Verge Gate stands open. Step into it to pass through", 4.0)
            return
        shape = self._gate_shape(pos, normal)
        if shape is None:
            self.say("This frame is broken: a Verge Gate wants a whole ring", 4.0)
            return
        x, y, z, wide, high, axis = shape
        reg = self.record.get("gates")
        if not isinstance(reg, dict):
            reg = self.record["gates"] = {}
        key = f"{x},{y},{z}"
        have = [k for k in reg.get(key, []) if k in KEY_NAMES] if isinstance(reg.get(key), list) else []
        missing = [KEY_NAMES[k] for k in KEY_NAMES if k not in have]
        if item not in KEYS:
            self.say("The Verge Gate wants the light of " + ", ".join(missing), 5.0)
            return
        if KEYS[item] in have:
            self.say(f"The light of {KEY_NAMES[KEYS[item]]} is in this frame already", 4.0)
            return
        have.append(KEYS[item])
        reg[key] = have
        self.swing = 1.0
        self.award("gate_key")
        ux, uz = (1, 0) if axis == 0 else (0, 1)
        ring = [(x + i * ux, y + j, z + i * uz) for i in range(-1, wide + 1) for j in range(-1, high + 1)
                if i in (-1, wide) or j in (-1, high)]
        mx, my = (wide - 1) / 2, (high - 1) / 2
        ring.sort(key=lambda c: math.atan2(c[1] - y - my, (c[0] - x) * ux + (c[2] - z) * uz - mx))
        lit = ring[:round(len(ring) * len(have) / 3)]
        self._set_blocks([(*c, B.GATE_FRAME_LIT) for c in lit if get(*c) == B.GATE_FRAME])
        for c in lit[-4:]:
            self.particles.puff(c[0] + 0.5, c[1] + 0.5, c[2] + 0.5, (200, 160, 255), 6, 0.1)
        self.sfx.play("gate_light")
        if len(have) < 3:
            self.say(f"The frame takes the light of {KEY_NAMES[KEYS[item]]}. Still wanted: " +
                     ", ".join(k for k in missing if k != KEY_NAMES[KEYS[item]]), 6.0)
            return
        pane = B.VERGE_PORTAL + axis
        self._set_blocks([(x + i * ux, y + j, z + i * uz, pane) for i in range(wide) for j in range(high)])
        self._register_portal("verge", x, y, z, axis)
        self.portal_hold = True
        self.sfx.play("portal_light")
        self.say("The Verge Gate opens. Stand in it to pass beyond", 6.0)

    # --- the way there and back -----------------------------------------------------------------------------------

    def portal_route(self, kind: str) -> tuple:
        if kind != "verge":
            return super().portal_route(kind)
        p = self.player
        reg = self.record.get("portals")
        here = reg.get("over") if isinstance(reg, dict) else None
        gates = [e for e in (here if isinstance(here, list) else [])
                 if isinstance(e, list) and len(e) == 5 and all(type(v) is int for v in e[:4]) and e[4] == "verge"]
        if self.dim != "verge":  # in: to the landing isle; the gate stood in is the way home
            near = min(gates, key=lambda e: math.hypot(e[0] - p.x, e[2] - p.z), default=None)
            if near is not None:
                self.record["verge_gate"] = list(near)
            return "verge", V.LANDING[0], V.LANDING[1], None
        last = self.record.get("verge_gate")
        far = next((e for e in gates if e == last), None)
        if far is None:
            sx, _sy, sz = self.spawn
            far = min(gates, key=lambda e: math.hypot(e[0] - sx, e[2] - sz), default=None)
        if far is None:
            return "over", self.spawn[0], self.spawn[2], None
        return "over", far[0] + 0.5, far[2] + 0.5, far

    def portal_landing(self) -> tuple | None:
        goal = self.portal_goal
        if goal is not None and goal[0] == "verge":
            if self.dim == "verge":  # on the landing isle (no gate opens here until the Sovereign falls)
                self.portal_goal = None
                self.award("verge")
                x, z = math.floor(V.LANDING[0]), math.floor(V.LANDING[1])
                top = self.world.top_y(x, z)
                return V.LANDING[0], float(top + 1 if top > 8 else V.VERGE_TOP + 1), V.LANDING[1]
            if goal[3] is None:  # home, with no gate to come out of: the spawn
                self.portal_goal = None
                sx, sy, sz = self.spawn
                return float(sx), float(sy), float(sz)
        return super().portal_landing()

    # --- every tick -------------------------------------------------------------------------------------------------

    def foes_tick(self) -> None:
        super().foes_tick()
        t = self.tick_count
        if self.dim == "verge":
            self._verge_tick(t)
        elif self.dim == "over" and getattr(self, "_bg_now", None) is None and self._actor is None:
            if self._hold_queue:
                step, self._hold_queue = self._hold_queue[:HOLD_STEP], self._hold_queue[HOLD_STEP:]
                self.world.set_many(step, late=True)
            if t % 100 == 37:
                self._holds_tick()
        if t % 6 == 3:
            p = self.player
            for m in self.mobs:  # a charged blastcap crackles with the storm's light
                if m.kind == "blastcap" and m.skin == 1 and abs(m.x - p.x) < 24 and abs(m.z - p.z) < 24:
                    self.particles.puff(m.x, m.y + 0.9, m.z, (140, 190, 255), 2, 0.12)
        if t % 40 == 9:
            for a in self._cast():  # the crown, carried
                with self.acting(a):
                    if self.health > 0 and any(s is not None and s[0] == B.CROWN for s in self.inv.slots):
                        self.add_effect("night_vision", 16.0)
                        self.add_effect("regeneration", 3.0)

    def _bodies(self) -> list:
        return [self.player if a is self._actor else (self._body(a) or self.player) for a in self._cast()]

    def _holds_tick(self) -> None:
        """Strongholds near: the goal for finding one; in an older world, laid into the land before anyone sees."""
        from app.arcade.games.blockcraft.flatgen import FlatGenerator

        gen, p = self.world.gen, self.player
        if isinstance(gen, FlatGenerator) or not hasattr(gen, "columns") or self.joined:
            return
        self._holds_seen = V.strongholds_near(gen, p.x, p.z, 1)
        for x, y, z in self._holds_seen:
            if math.hypot(x - p.x, z - p.z) < 16 and p.y < y + 12:
                self.award("stronghold")
        if type(gen).__name__ == "Generator5":
            return  # (a new world has them from the start)
        done = self.record.get("holds")
        if not isinstance(done, list):
            done = self.record["holds"] = []
        for x, _y, z in self._holds_seen:
            if [x, z] in done or math.hypot(x - p.x, z - p.z) > HOLD_NEAR:
                continue
            done.append([x, z])
            self._lay_hold(x, z, getattr(gen, "salt", gen.seed) & 0xFFFF)

    def _lay_hold(self, x: int, z: int, salt: int) -> None:
        """An older world's stronghold: every block goes into the saved changes (a chunk not here yet takes them as
        it comes); the ones in the land already loaded are set a few hundred a tick."""
        w = self.world
        edits, chunks = w.edits, w.chunks
        for (cx, cy, cz), b in V.stronghold_cells(x, z, salt).items():
            if not 0 < cy < 127:
                continue
            key = (cx >> 4, cz >> 4)
            if key in chunks:
                self._hold_queue.append((cx, cy, cz, int(b)))
            else:
                edits.setdefault(key, {})[((cx & 15) << 11) | ((cz & 15) << 7) | cy] = int(b)

    # --- the Verge and its Sovereign -------------------------------------------------------------------------------

    def _verge_tick(self, t: int) -> None:
        sov = next((m for m in self.mobs if m.kind == SOV), None)
        if sov is not None and sov.dead:
            return  # (it is falling: its end comes as it is gone)
        if sov is None:
            if t % 20 == 7 and not self.record.get("sov_dead") and any(
                    math.hypot(b.x - 0.5, b.z - 0.5) < RISE_REACH and b.y >= V.VERGE_TOP - 1 for b in self._bodies()):
                self._rise_sovereign()
            return
        sov.age = 0.0  # (a boss does not wander off with the years)
        w = self.world
        if t % 10 == 0 or not hasattr(sov, "lit"):
            sov.lit = [(px, V.PYLON_TOP, pz) for px, pz in V.PYLONS if w.get(px, V.PYLON_TOP, pz) == B.ANCHOR]
        lit = sov.lit
        near = sum(1 for b in self._bodies() if math.hypot(b.x - sov.x, b.z - sov.z) < 64)
        shield = bool(lit) and sov.phase in (1, 3)
        sov.ward = (SHIELD if shield else 1.0) / (1.0 + CO_OP * max(0, near - 1))
        if shield and t % 20 == 0:
            cap = F3.SOVEREIGN_HP * (1.0 if sov.phase == 1 else F3.PHASE_MARKS[1]) - (0.0 if sov.phase == 1 else 1.0)
            if sov.health < cap:
                sov.health = min(cap, sov.health + HEAL * len(lit))
        if shield and t % 3 == 0:  # the anchor stones' light runs to it
            f = (t // 3 % 6) / 6
            for px, py, pz in lit:
                self.particles.puff(px + 0.5 + (sov.x - px - 0.5) * f, py + 0.5 + (sov.y + 2.0 - py - 0.5) * f,
                                    pz + 0.5 + (sov.z - pz - 0.5) * f, (190, 150, 255), 1, 0.02)

    def _rise_sovereign(self) -> None:
        get = self.world.get
        self._set_blocks([(px, V.PYLON_TOP, pz, B.ANCHOR) for px, pz in V.PYLONS
                          if get(px, V.PYLON_TOP, pz) != B.ANCHOR])
        m = self.rise_boss(SOV, 0.5, V.VERGE_TOP + 3.0, 0.5, (0.5, V.VERGE_TOP + 1.0, 0.5))
        m.hp_full = float(F3.SOVEREIGN_HP)
        self.say("Four anchor stones shield it: break them (strike or shoot)", 6.0)

    def _shatter(self, pos: tuple) -> None:
        """An anchor stone breaks."""
        if self.world.get(*pos) != B.ANCHOR:
            return
        self._set_blocks([(*pos, B.ANCHOR_OUT)])
        for k in range(3):
            self.particles.puff(pos[0] + 0.5, pos[1] + 0.3 + k * 0.4, pos[2] + 0.5, (200, 160, 255), 10, 0.25)
        self.sfx.play("anchor_break")
        get = self.world.get
        left = sum(1 for px, pz in V.PYLONS if get(px, V.PYLON_TOP, pz) == B.ANCHOR)
        self.say("An anchor stone breaks! " + (f"{left} still burn" if left else "The Sovereign stands unshielded"), 4.0)
        self.award("anchor")
        for m in self.mobs:
            if m.kind == SOV:
                m.lit = [c for c in getattr(m, "lit", []) if c != tuple(pos)]

    def foe_event(self, m: Mob, ev: str, d: float) -> None:
        if m.kind != SOV:
            super().foe_event(m, ev, d)
            return
        near = max(0.2, 1 - d / 40)
        if ev == "summon":
            self._gloam_summon(m)
        elif ev == "orb":
            for k in ((0,) if m.phase < 4 else (-1, 0, 1)):
                self._shoot(m, "orb", k * 0.22)
            self.sfx.play("dusk_orb", near)
        elif ev == "rift_warn":
            self._rifts(m)
            self.sfx.play("sovereign", near * 0.7)
        elif ev == "rift":
            self.sfx.play("slam", near * 0.6)
        elif ev in ("dive", "roar"):
            self.sfx.play("sovereign", near)
        elif ev == "land":
            self.waves.append([m.x, m.y, m.z, 0.8, 9.0, 5.0])
            self.sfx.play("slam", near)
        elif ev == "phase":
            if 2 <= m.phase < len(_PHASE_SAY):
                self.say(_PHASE_SAY[m.phase], 5.0)
                self.sfx.play("sovereign")
            if m.phase == 3:  # two of the anchor stones burn again
                self._set_blocks([(px, V.PYLON_TOP, pz, B.ANCHOR) for px, pz in V.PYLONS[::2]])
                m.lit = [(px, V.PYLON_TOP, pz) for px, pz in V.PYLONS[::2]]
        else:
            super().foe_event(m, ev, d)  # (the slam and its warning: as the other great ones')

    def _rifts(self, m: Mob) -> None:
        ax, ay, az = m.aim
        spots = [(ax, az)] + [(ax + math.cos(a) * 3.0, az + math.sin(a) * 3.0)
                              for a in ((0.6, 2.7, 4.8) if m.phase < 4 else (0.0, 1.26, 2.51, 3.77, 5.03))]
        for x, z in spots:
            y = self._floor(x, ay, z)
            if y is not None:
                self.hazards.append(["rift", x, y, z, 1.1, 1.0, 6.0, 0.0, 0.0])

    def _gloam_summon(self, m: Mob) -> None:
        if sum(1 for o in self.mobs if o.kind == "gloamling" and not o.dead) >= 6:
            return
        hx, hy, hz = (m.home or (m.x, m.y, m.z))[:3]
        u = self.rng.uniform
        for _ in range(2 if m.phase < 4 else 3):
            a, r = u(0, 2 * math.pi), u(6, 12)
            x, z = hx + math.cos(a) * r, hz + math.sin(a) * r
            y = self._floor(x, hy, z)
            if y is not None:
                self.mobs.append(Mob("gloamling", x, y, z, self.rng))
                self.particles.puff(x, y + 0.6, z, (150, 110, 220), 10, 0.15)
        self.sfx.play("gloamling")

    def mob_died(self, m: Mob) -> None:
        super().mob_died(m)
        if m.kind == SOV:
            self._sovereign_falls(m)

    def _sovereign_falls(self, m: Mob) -> None:
        """The end: the gate home, the experience, the goal and the ending for everyone in the Verge."""
        self.record["sov_dead"] = True
        self.hazards.clear()
        self.waves.clear()
        for o in self.mobs:
            if o.kind == "gloamling":
                o.gone = True  # (they fade with it)
                self.particles.puff(o.x, o.y + 0.6, o.z, (150, 110, 220), 8, 0.2)
        self.build_portal("verge", *V.GATE_HOME)
        for k in range(12):
            a = k * math.pi / 6
            self.particles.puff(m.x + math.cos(a) * 2, m.y + 1.0 + k * 0.3, m.z + math.sin(a) * 2, (255, 236, 160), 12,
                                0.3)
        self.sfx.play("levelup")
        for a in self._cast():
            with self.acting(a):
                self.gain_xp(VICTORY_XP)
                self.award("sovereign")
                self.say("The Gloam Sovereign falls! A gate home opens in the arena", 8.0)
            if a is None:
                self.start_ending()
            else:
                self._to(a, {"t": "s3", "k": "end"})

    def _load_foes(self, r: dict) -> None:
        super()._load_foes(r)
        for m in self.mobs:
            if m.kind == SOV:  # (its phase from its strength by its own marks)
                m.hp_full = float(F3.SOVEREIGN_HP)
                m.phase = F3.sovereign_phase(m)
                m.cools.pop("called", None)

    # --- who appears where ----------------------------------------------------------------------------------------

    def spawn_monsters(self, kind: str, x: int, y: int, z: int, top: int) -> None:
        if self.dim == "verge":
            if math.hypot(x, z) < V.ARENA_R + 8:
                return  # (the arena is the Sovereign's)
            u = self.rng.uniform
            if self.rng.random() < 0.25:
                self.mobs.append(Mob("drifter", x + 0.5, y + 1.5, z + 0.5, self.rng))
                return
            for i in range(int(self.rng.integers(2, 4))):  # gloamlings come in packs
                ox, oz = (u(-1.5, 1.5), u(-1.5, 1.5)) if i else (0.0, 0.0)
                self.mobs.append(Mob("gloamling", x + 0.5 + ox, y + 0.1, z + 0.5 + oz, self.rng))
            return
        n0 = len(self.mobs)
        super().spawn_monsters(kind, x, y, z, top)
        for m in self.mobs[n0:]:  # some of the dead of the night wear an old helmet: the sun does not burn them
            if m.kind in E.SUN_BURNS and f"{m.kind}~1" in E.MODELS and self.rng.random() < F3.HELMET_CHANCE:
                m.skin = 1

    def _spawn_more(self) -> None:
        super()._spawn_more()
        if self.dim != "deep" or self.creative:
            return
        p, w = self.player, self.world
        under = w.get(math.floor(p.x), math.floor(p.y - 0.5), math.floor(p.z))
        if under not in (B.STONE_BRICKS, B.OBSIDIAN, B.GOLD_BLOCK) or w.biome_name(p.x, p.z) != "lava_sea" or \
                sum(1 for m in self.mobs if m.kind == "cinder" and abs(m.x - p.x) < 24 and abs(m.z - p.z) < 24) >= 3:
            return
        u = self.rng.uniform  # a bastion's guards
        for _ in range(6):
            x, z = math.floor(p.x + u(-7, 7)), math.floor(p.z + u(-7, 7))
            for y in range(math.floor(p.y) + 4, math.floor(p.y) - 6, -1):
                if w.get(x, y - 1, z) in (B.STONE_BRICKS, B.OBSIDIAN) and w.get(x, y, z) == B.AIR and \
                        w.get(x, y + 1, z) == B.AIR and math.hypot(x - p.x, z - p.z) > 3:
                    self.mobs.append(Mob("cinder", x + 0.5, float(y), z + 0.5, self.rng))
                    return

    # --- the player's own tick: the glider, the ending ------------------------------------------------------------

    def game_tick(self) -> None:
        super().game_tick()
        p, held = self.player, self.inv.held
        if held is not None and held[0] == B.GLIDER and self.health > 0 and p.vy < -GLIDE_FALL and \
                not (p.on_ground or p.flying or p.in_water) and Qt.Key.Key_Shift not in self.keys and \
                self.riding is None:
            p.vy = -GLIDE_FALL
            p.fall = 0.0
            a = math.radians(p.yaw)
            p.vx += (-math.sin(a) * GLIDE_SPEED - p.vx) * 0.25
            p.vz += (math.cos(a) * GLIDE_SPEED - p.vz) * 0.25
            self._glide_t += TICK
            if self._glide_t >= 1.0:
                self._glide_t = 0.0
                if not self.creative and self.inv.damage_held(1):
                    self.sfx.play("break_tool")
        if self.ending is not None:
            self.ending += TICK
            if self.ending >= ENDING_SECONDS:
                self.ending = None
        if self.tick_count % 3 == 0:  # flames on whatever burns near by (the sun's dead of the night most)
            for m in self.mobs:
                if m.burning > 0 and not m.dead and abs(m.x - p.x) < 40 and abs(m.z - p.z) < 40:
                    self.particles.puff(m.x, m.y + m.height * 0.3, m.z, (255, 140, 40), 2, 0.14)

    def start_ending(self) -> None:
        self.ending = 0.0
        self.sfx.play("verge_music")

    def stage2_join_msg(self, t: str, m: dict) -> None:
        if t == "s3":
            if m.get("k") == "end":
                self.start_ending()
            return
        super().stage2_join_msg(t, m)

    # --- what is heard ----------------------------------------------------------------------------------------------

    def _music_tick(self) -> None:
        if self.dim != "verge":
            super()._music_tick()
            return
        self._ambience_tick()
        if not self.opts.get("music", True):
            return
        self._verge_music -= TICK
        if self._verge_music <= 0:  # the Verge has a tune of its own
            self.sfx.play("verge_music", 0.8)
            self._verge_music = float(self.rng.uniform(90, 160))

    def _ambience_tick(self) -> None:
        """Each place its own sound bed (the old places: play.py)."""
        if self.tick_count % 20 == 11:
            w, p, rnd = self.world, self.player, self.rng.random
            biome = w.biome_name(p.x, p.z)
            day = self.env.day
            if self.dim == "verge":
                if rnd() < 0.14:
                    self.sfx.play("verge_hum", 0.5 + 0.5 * rnd())
                elif rnd() < 0.08:
                    self.sfx.play("verge_chime", 0.3 + 0.5 * rnd())
                return
            if self.dim == "deep" and biome in ("lava_sea", "ember_plains") and rnd() < 0.18:
                self.sfx.play("lava_bubble", 0.4 + 0.5 * rnd())
            elif self.dim == "deep" and biome == "fungal_forest" and rnd() < 0.1:
                self.sfx.play(f"drip{int(rnd() * 2)}", 0.5)
            elif self.dim == "isles" and rnd() < 0.1:
                self.sfx.play("wind", 0.4 + 0.4 * rnd())
            elif self.dim == "isles" and biome == "cloud_forest" and day > 0.3 and rnd() < 0.12:
                self.sfx.play(f"bird{int(rnd() * 4)}", 0.3 + 0.4 * rnd())
            elif self.dim == "over" and p.y > w.sea - 4:
                if biome in ("flower_forest", "sparse_forest", "wooded_plateau", "mossy_hills") and day > 0.6 and \
                        rnd() < 0.13:
                    self.sfx.play("bee" if biome == "flower_forest" and rnd() < 0.4 else f"bird{int(rnd() * 4)}",
                                  0.3 + 0.5 * rnd())
                elif biome in ("snowy_forest", "windswept_hills", "eroded_mesa") and rnd() < 0.1:
                    self.sfx.play("wind", 0.4 + 0.5 * rnd())
                elif biome == "peat_bog" and day < 0.4 and rnd() < 0.2:
                    self.sfx.play("frog", 0.25 + 0.4 * rnd())
        super()._ambience_tick()

    # --- the screen -----------------------------------------------------------------------------------------------

    def _paint_hud(self, p, gw: int, gh: int) -> None:  # noqa: ANN001 - a QPainter
        super()._paint_hud(p, gw, gh)
        m = self.boss
        if m is not None and not m.dead and m.kind in BOSS_MARKS and self.boss_info() is not None:
            cx = gw // 2
            for k in BOSS_MARKS[m.kind]:  # where its phases change, on its bar
                p.fillRect(QRect(cx - 90 + round(180 * k), 15, 1, 7), QColor(255, 255, 255, 210))
            if m.kind == SOV and m.phase in (1, 3):
                get = self.world.get
                n = sum(1 for px, pz in V.PYLONS if get(px, V.PYLON_TOP, pz) == B.ANCHOR)
                if n:
                    G.draw_text(p, cx, 24, f"Shielded by {n} anchor stone{'s' if n > 1 else ''}", (200, 170, 255),
                                align="center")
        if self.ending is not None:
            self._paint_ending(p, gw, gh)

    def _paint_ending(self, p, gw: int, gh: int) -> None:  # noqa: ANN001
        t = self.ending
        a = max(0.0, min(1.0, t / 2.0, (ENDING_SECONDS - t) / 1.5))
        p.fillRect(QRect(0, 0, gw + 1, gh + 1), QColor(12, 8, 26, int(230 * a)))
        y = gh * 0.5 + 20 - t * 14
        for text, colour, scale in CREDITS:
            if text and -24 < y < gh + 4:
                G.draw_text(p, gw / 2, y, text, tuple(int(c * a) for c in colour), scale=scale, align="center")
            y += 12 * scale + 4
        if t > 3:
            G.draw_text(p, gw - 4, gh - 12, "Esc: skip", (120, 110, 150), align="right")


__all__ = ["BOSS_MARKS", "CREDITS", "KEYS", "Stage3Mixin"]
