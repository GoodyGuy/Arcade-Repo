"""Creatures and the great ones of a BlockCraft world, on the game's side (mixed into the game widget; the creatures
themselves are in bestiary.py): who appears where, what their words in a tick's events turn into (quills, fire, a
blast, a ring running over the ground, roots along a line, fire vents), a tamed hound's orders, the three bosses
(how each is called, its arena, its end and what it leaves), and the things only the bosses leave:

* the **Wyrm's Plume**: held in the hand, the bearer sinks slowly through the air and lands unharmed;
* the **Ember Heart**: carried, neither fire nor lava burns;
* the **Warden's Bough**: a sapling is a tree at once, a field of wheat ripe (more.py).

Nothing here changes blocks except a blastcap's burst (only where the world's record says ``grief``), and that goes
through ``explode`` and so ``_set_blocks``. Kept in the saved record: the bosses alive in each realm (``bosses``,
``bosses_deep``, ``bosses_isles``), tamed hounds with the other animals (``mobs``), ``grief`` and ``wyrm_dead``.
Shots, rings and vents in the air when the world is saved are not kept."""

from __future__ import annotations

import math

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft.bestiary import BOSS_COLOUR, BOSSES, MEAT, SPLITS, Shot
from app.arcade.games.blockcraft.entities import MOB_DAMAGE, MOB_HEALTH, MOUNTS, TICK, Mob
from app.arcade.games.blockcraft.life import realm_key

MAX_MONSTERS = 8  # (play.py's cap on the monsters around the player)
MAX_STORMLINGS = 4
MAX_SNAPJAWS = 2
HOUND_HEALTH = 24.0
ALTAR_CHARGE = 18.0  # seconds until the Storm Altar may be struck again
_SHOT_OF = {"quillback": "quill", "emberwisp": "fire"}
_PUFF = {"quill": (226, 214, 186), "fire": (255, 150, 50), "shard": (170, 220, 250), "boulder": (120, 124, 112),
         "orb": (190, 150, 255)}
# the floor where a hazard is about to break out, and the hazard itself (roots have their own line of dust)
_WARN = {"vent": (90, 80, 80), "bolt": (250, 240, 130), "rift": (120, 70, 200)}
_LIVE = {"vent": (255, 150, 50), "bolt": (255, 250, 190), "rift": (200, 150, 255)}
_PLAIN = ("zombie", "spider", "slime")  # the monsters of anywhere: others may come in their place
_PHASE_SAY = {"wyrm": ("", "The Sky Wyrm calls the storm!", "The Sky Wyrm is wild with rage!"),
              "cinder_king": ("", "The hall splits: fire vents open!"),
              "thornwarden": ("", "The Thornwarden rouses the forest!")}


class FoesMixin:
    """See the module docstring."""

    def _reset_foes(self) -> None:
        self.shots: list[Shot] = []
        self.waves: list = []  # rings running out over the ground: [x, y, z, radius, how far, damage]
        self.hazards: list = []  # [kind, x, y, z, seconds of warning left, seconds it lasts, damage, x2, z2]
        self.altar_charge = 0.0  # seconds the Storm Altar has gathered itself
        self.boss: Mob | None = None  # the great one whose strength the screen shows

    def _store_foes(self, r: dict) -> None:
        r[realm_key("bosses", self.dim)] = [
            [m.kind, round(m.x, 2), round(m.y, 2), round(m.z, 2), round(m.health, 1),
             *(round(float(v), 2) for v in (m.home or (m.x, m.y, m.z))[:3])]
            for m in self.mobs if m.kind in BOSSES and not m.dead]

    def _load_foes(self, r: dict) -> None:
        rows = r.get(realm_key("bosses", self.dim))
        for e in rows if isinstance(rows, list) else []:
            try:
                kind, x, y, z, hp, hx, hy, hz = e[0], *(float(v) for v in e[1:8])
            except (TypeError, ValueError, IndexError):
                continue
            if isinstance(kind, str) and kind in BOSSES and hp > 0 and all(abs(v) < 1e6 for v in (x, y, z, hx, hy, hz)) and \
                    not any(m.kind == kind for m in self.mobs):
                m = Mob(kind, x, y, z, self.rng)
                m.health = min(hp, float(MOB_HEALTH[kind]))
                m.home = (hx, hy, hz, 0)
                frac = m.health / MOB_HEALTH[kind]
                m.phase = 1 + sum(frac <= k for k in ((0.66, 0.33) if kind == "wyrm" else (0.5,)))
                if m.phase >= 2 and kind != "wyrm":
                    m.cools["called"] = 1e9
                self.mobs.append(m)

    # --- every tick ---------------------------------------------------------------------------------------------

    def foes_tick(self) -> None:
        t = self.tick_count
        if self.shots:
            self._shots_tick()
        if self.waves or self.hazards:
            self._hazards_tick()
        p = self.player
        held = self.inv.held
        if held is not None and held[0] == B.WYRM_PLUME and p.vy < -0.12 and not (p.on_ground or p.flying or p.in_water):
            p.vy = -0.12  # the Wyrm's Plume: down like a feather
            p.fall = 0.0
        if t % 10 == 4:
            self._hounds_tick()
        if t % 20 == 5:
            self._boss_watch()
        if t % 40 == 20 and not self.creative:
            self._spawn_more()

    def fireproof(self) -> bool:
        """Does the player carry the Ember Heart?"""
        return any(s is not None and s[0] == B.EMBER_HEART for s in self.inv.slots)

    # --- who appears where ------------------------------------------------------------------------------------

    def spawn_monsters(self, kind: str, x: int, y: int, z: int, top: int) -> None:
        """A monster is to appear on the dark floor at (x, y, z) (``top``: the ground's height there; ``kind``: what
        the old rule would send). Which one it is depends on the realm, the biome, and whether it is a cave."""
        rnd, w = self.rng.random, self.world
        n, up = 1, 0.0
        if self.dim == "deep":
            r = rnd()
            if r < 0.25 and w.get(x, y + 3, z) == B.AIR:
                kind, up = "emberwisp", 2.5
            elif r < 0.4:
                kind = "blastcap"
        elif self.dim == "over" and kind in _PLAIN:
            r = rnd()
            if y >= top:  # out in the night
                marsh = w.biome_name(x, z) == "marsh"
                if marsh and r < 0.7:
                    kind = "slime"  # the marsh at night is theirs
                elif kind == "slime" and not marsh:
                    kind = "zombie"
                if r > 0.88:
                    kind, n = "prowler", 3  # a pack
                elif r > 0.76:
                    kind = "quillback"
                elif r > 0.68:
                    kind = "blastcap"
            else:
                slimy = y < 44 and (((x >> 4) * 73856093) ^ ((z >> 4) * 19349663) ^ w.seed) % 7 == 0
                if slimy and r < 0.7:
                    kind = "slime"  # one cave in seven is a slime cave
                elif kind == "slime":
                    kind = "zombie"
                elif r > 0.82 and w.get(x, y + 2, z) == B.AIR:
                    kind, n, up = "gloomwing", 2, 1.0
                elif r > 0.72:
                    kind = "blastcap"
        if kind == "slime":
            r = rnd()
            kind = "slime_big" if r < 0.25 and w.get(x, y + 2, z) == B.AIR else ("slime" if r < 0.75 else "slime_small")
        u = self.rng.uniform
        n = min(n, max(1, MAX_MONSTERS - sum(1 for m in self.mobs if m.hostile)))  # a pack does not break the cap
        for i in range(n):
            ox, oz = (u(-1.5, 1.5), u(-1.5, 1.5)) if i else (0.0, 0.0)
            if i and (w.get(math.floor(x + 0.5 + ox), y, math.floor(z + 0.5 + oz)) != B.AIR or
                      not B.SOLID[w.get(math.floor(x + 0.5 + ox), y - 1, math.floor(z + 0.5 + oz))]):
                continue
            self.mobs.append(Mob(kind, x + 0.5 + ox, y + up, z + 0.5 + oz, self.rng))

    def _spawn_more(self) -> None:
        """The ones the dark-floor rule does not reach: stormlings over the Sky Isles, snapjaws in deep water."""
        p, w, u = self.player, self.world, self.rng.uniform
        ang, r = u(0, 2 * math.pi), u(14, 26)
        x, z = math.floor(p.x + math.cos(ang) * r), math.floor(p.z + math.sin(ang) * r)
        day = self.env.day
        if self.dim == "isles":
            if (day < 0.35 or self.rng.random() < 0.12) and \
                    sum(1 for m in self.mobs if m.kind == "stormling") < MAX_STORMLINGS:
                top = w.top_y(x, z)
                if top > 8 and w.get(x, top + 3, z) == B.AIR:
                    self.mobs.append(Mob("stormling", x + 0.5, top + 3.0, z + 0.5, self.rng))
        elif self.dim == "over" and (p.in_water or self.rng.random() < 0.3) and \
                sum(1 for m in self.mobs if m.kind == "snapjaw") < MAX_SNAPJAWS:
            sea = w.sea
            if all(w.get(x, sea - k, z) == B.WATER for k in (1, 2, 3)):
                self.mobs.append(Mob("snapjaw", x + 0.5, sea - 2.5, z + 0.5, self.rng))

    def mob_died(self, m: Mob) -> None:
        """A creature is gone for good (its drops fall): a slime leaves smaller ones, a boss its fame."""
        kid = SPLITS.get(m.kind)
        if kid is not None:
            u = self.rng.uniform
            for _ in range(int(self.rng.integers(2, 5))):
                k = Mob(kid, m.x + u(-0.4, 0.4), m.y + 0.15, m.z + u(-0.4, 0.4), self.rng)
                k.vx, k.vy, k.vz = u(-0.2, 0.2), 0.3, u(-0.2, 0.2)
                self.mobs.append(k)
            self.sfx.play("slime", 0.8)
        if m.kind in ("cinder_king", "thornwarden"):
            self.gain_xp(150)
            self.sfx.play("levelup")
            self.say(f"The {BOSSES[m.kind]} is beaten!", 8.0)
            self.award("king" if m.kind == "cinder_king" else "warden")
            self.hazards.clear()
        if m.kind in BOSSES:
            for k in range(5):
                self.particles.puff(m.x, m.y + 0.5 + k * 0.6, m.z, BOSS_COLOUR[m.kind], 14, 0.3)

    # --- what the creatures do ----------------------------------------------------------------------------------

    def foe_event(self, m: Mob, ev: str, d: float) -> None:
        """A word from a creature's tick that the old game does not know (``d``: how far it is from the player)."""
        near = max(0.15, 1 - d / 28)
        if ev == "shoot":
            self._shoot(m, _SHOT_OF.get(m.kind, "quill"))
            self.sfx.play("quill" if m.kind == "quillback" else "fireball", near)
        elif ev == "burst":
            m.gone = True
            charged = m.kind == "blastcap" and m.skin == 1  # (struck near by lightning: stage 3)
            self.particles.puff(m.x, m.y + 0.6, m.z, (92, 150, 240) if charged else (196, 62, 40), 40 if charged else 24, 0.3)
            self.explode(m.x, m.y + 0.6, m.z, 5.0 if charged else 3.0, blocks=bool(self.record.get("grief")))
        elif ev == "hiss":
            self.sfx.play("fuse", near * 0.7)
        elif ev in ("zap", "roar"):
            self.sfx.play(m.kind, near)
        elif ev == "shard":
            self._shoot(m, "shard")
            self.sfx.play("quill", near)
        elif ev == "fire":
            for k in range(3 if m.phase == 1 else 5):
                self._shoot(m, "fire", (k - (1 if m.phase == 1 else 2)) * 0.2)
            self.sfx.play("fireball", near)
        elif ev == "boulder":
            self._shoot(m, "boulder")
            self.sfx.play("attack", near)
        elif ev == "slam":
            self.waves.append([m.x, m.y, m.z, 0.8, 10.0, 6.0])
            self.sfx.play("slam", near)
        elif ev == "roots_warn":
            ax, az = m.aim[0] - m.x, m.aim[2] - m.z
            a0 = math.atan2(az, ax)
            for k in ((0,) if m.phase == 1 else (-1, 0, 1)):
                a = a0 + k * 0.42
                self.hazards.append(["roots", m.x, m.y, m.z, 1.0, 0.4, 6.0, m.x + math.cos(a) * 13, m.z + math.sin(a) * 13])
            self.sfx.play(m.kind, near)
        elif ev in ("slam_warn", "fire_warn", "boulder_warn", "spring"):
            self.sfx.play(m.kind, near)
        elif ev == "roots":
            self.sfx.play("dig_wood", near)
        elif ev == "vents":
            self._vents(m)
        elif ev == "summon":
            self._summon(m)
        elif ev == "phase" and m.phase > 1:
            says = _PHASE_SAY.get(m.kind, ())
            if m.phase - 1 < len(says):
                self.say(says[m.phase - 1], 5.0)
            self.sfx.play(m.kind)

    def _shoot(self, m: Mob, kind: str, spread: float = 0.0) -> None:
        a = math.radians(m.yaw)
        reach = m.width / 2 + 0.3
        self.shots.append(Shot(kind, m.x - math.sin(a) * reach, m.y + m.height * 0.7, m.z + math.cos(a) * reach,
                               m.aim, spread))
        del self.shots[:-80]

    def _shots_tick(self) -> None:
        p, w = self.player, self.world
        pb = p.box()
        keep = []
        for s in self.shots:
            s.tick(w)
            h = s.half[2] + 0.1
            if not s.dead and self.health > 0 and pb[0] - h < s.x < pb[3] + h and pb[1] - h < s.y < pb[4] + h and \
                    pb[2] - h < s.z < pb[5] + h:
                s.dead = True
                if not self.creative:
                    self.damage(s.damage, "mob")
                    if s.fire and not self.fireproof():
                        self.fire = max(self.fire, 3.0)
                    p.vx += s.vx * 0.5
                    p.vz += s.vz * 0.5
            if s.dead:
                self.particles.puff(s.x, s.y, s.z, _PUFF.get(s.kind, (220, 220, 220)), 6, 0.08)
                continue
            if s.kind == "fire" and self.tick_count % 2 == 0:
                self.particles.puff(s.x, s.y, s.z, (255, 170, 70), 1, 0.02)
            keep.append(s)
        self.shots = keep

    def _hazards_tick(self) -> None:
        """The rings, the roots and the vents: each shows where it will be before it hurts."""
        p, puff, t = self.player, self.particles.puff, self.tick_count
        hurt = self.health > 0 and not self.creative
        for wv in self.waves:
            wv[3] += 0.45
            x, y, z, r = wv[:4]
            for k in range(0, 360, 20):
                a = math.radians(k + t * 7)
                puff(x + math.cos(a) * r, y + 0.2, z + math.sin(a) * r, (255, 140, 50), 1, 0.03)
            if hurt and wv[5] and p.on_ground and abs(math.hypot(p.x - x, p.z - z) - r) < 0.6 and abs(p.y - y) < 2.0:
                self.damage(wv[5], "mob")  # (in the air the ring passes under the feet)
                p.vy = 0.45
                wv[5] = 0.0
        self.waves = [wv for wv in self.waves if wv[3] < wv[4]]
        keep = []
        for hz in self.hazards:
            kind, x, y, z, warn, live, dmg, x2, z2 = hz
            if warn > 0:
                hz[4] -= TICK
                if kind == "roots":
                    for k in range(0, 14, 2):
                        f = (k + (t % 2)) / 13
                        puff(x + (x2 - x) * f, y + 0.15, z + (z2 - z) * f, (110, 86, 50), 1, 0.02)
                elif t % 3 == 0:
                    puff(x, y + 0.2, z, _WARN.get(kind, (250, 240, 130)), 2, 0.05)
                if hz[4] <= 0 and kind == "bolt":
                    self.flash = 1.0
                    self.sfx.play("thunder", 0.8)
            else:
                hz[5] -= TICK
                if kind == "roots":
                    for k in range(14):
                        f = k / 13
                        puff(x + (x2 - x) * f, y + 0.3, z + (z2 - z) * f, (96, 150, 60), 2, 0.12)
                    ux, uz = x2 - x, z2 - z
                    f = max(0.0, min(1.0, ((p.x - x) * ux + (p.z - z) * uz) / (ux * ux + uz * uz)))
                    hit = math.hypot(p.x - x - ux * f, p.z - z - uz * f) < 0.9 and abs(p.y - y) < 2.0
                else:
                    puff(x, y + 0.3, z, _LIVE.get(kind, (255, 250, 190)), 4, 0.25)
                    hit = math.hypot(p.x - x, p.z - z) < 1.3 and -1.0 < p.y - y < 3.5
                if hurt and hit and hz[6] and (kind != "vent" or t % 10 == 0):
                    self.damage(hz[6], "mob")
                    if kind == "vent" and not self.fireproof():
                        self.fire = max(self.fire, 3.0)
                    elif kind in ("roots", "rift"):  # (thrown up once; the line or the rift stays a moment)
                        p.vy = 0.5
                        hz[6] = 0.0
            if hz[5] > 0:
                keep.append(hz)
        self.hazards = keep

    def _floor(self, x: float, y: float, z: float) -> float | None:
        """The floor nearest to height y at (x, z) on which something could stand (None: there is none near)."""
        get = self.world.get
        bx, bz, by = math.floor(x), math.floor(z), math.floor(y)
        for dy in (0, 1, -1, 2, -2, 3, -3):
            if B.SOLID[get(bx, by + dy - 1, bz)] and not B.SOLID[get(bx, by + dy, bz)]:
                return float(by + dy)
        return None

    def _vents(self, m: Mob) -> None:
        """The Cinder King's hall: fire breaks out of the floor in six places around where he rose."""
        hx, hy, hz = (m.home or (m.x, m.y, m.z))[:3]
        u = self.rng.uniform
        p = self.player
        for k in range(6):
            x, z = (p.x + u(-2, 2), p.z + u(-2, 2)) if k == 0 else (hx + u(-10, 10), hz + u(-10, 10))
            y = self._floor(x, m.y, z)
            if y is not None:
                self.hazards.append(["vent", x, y, z, 1.5, 3.0, 3.0, 0.0, 0.0])
        self.sfx.play("fire")

    def _summon(self, m: Mob) -> None:
        kind = {"wyrm": "stormling", "cinder_king": "cinder", "thornwarden": "blastcap"}[m.kind]
        hx, hy, hz = (m.home or (m.x, m.y, m.z))[:3]
        u = self.rng.uniform
        if sum(1 for o in self.mobs if o.kind == kind) >= 4:
            return
        for _ in range(2):
            x, z = hx + u(-6, 6), hz + u(-6, 6)
            y = self._floor(x, hy, z) if kind != "stormling" else hy + 4.0
            if y is not None:
                self.mobs.append(Mob(kind, x, y, z, self.rng))
                self.particles.puff(x, y + 0.5, z, BOSS_COLOUR[m.kind], 10, 0.15)
        self.sfx.play(m.kind)

    # --- the bosses ---------------------------------------------------------------------------------------------

    def rise_boss(self, kind: str, x: float, y: float, z: float, home: tuple) -> Mob:
        m = Mob(kind, x, y, z, self.rng)
        m.home = (float(home[0]), float(home[1]), float(home[2]), 0)
        m.phase_t = 2.5  # a breath before its first blow
        self._unbury(m)
        self.mobs.append(m)
        for k in range(4):
            self.particles.puff(x, y + 0.4 + k * 0.7, z, BOSS_COLOUR[kind], 14, 0.25)
        self.say(f"The {BOSSES[kind]} rises!", 5.0)
        self.sfx.play(f"boss_{kind}")
        return m

    def rise_warden(self, pos: tuple) -> None:
        """A planted Heartseed has stirred long enough: the Thornwarden stands where it grew."""
        if any(m.kind == "thornwarden" and not m.dead for m in self.mobs):
            return
        self._set_blocks([(*pos, B.AIR)])
        self.rise_boss("thornwarden", pos[0] + 0.5, float(pos[1]), pos[2] + 0.5, pos)

    def use_foes(self, pos: tuple, b: int, item: int, fresh: bool) -> bool:
        """The use button on an altar: True when that was it."""
        if b == B.EMBER_ALTAR:
            if fresh:
                self._ember_altar(pos, item)
            return True
        if b == B.STORM_ALTAR:
            if fresh:
                self._storm_altar(pos)
            return True
        return False

    def _ember_altar(self, pos: tuple, item: int) -> None:
        p = self.player
        if self.dim != "deep":
            self.say("The altar is cold. It wakes only in the Deep")
        elif any(m.kind == "cinder_king" and not m.dead for m in self.mobs):
            self.say("The Cinder King is already here")
        elif item != B.DEEP_CRYSTAL:
            self.say("The altar wants a Deep Crystal laid on it")
        else:
            if not self.creative:
                self.inv.take_held(1)
            dx, dz = pos[0] + 0.5 - p.x, pos[2] + 0.5 - p.z
            d = math.hypot(dx, dz) or 1.0
            x, z = pos[0] + 0.5 + dx / d * 3.0, pos[2] + 0.5 + dz / d * 3.0  # beyond the altar, away from the caller
            y = self._floor(x, pos[1], z)
            self.rise_boss("cinder_king", x, pos[1] + 1.0 if y is None else y, z, pos)
            self.swing = 1.0

    def _storm_altar(self, pos: tuple) -> None:
        wyrm = next((m for m in self.mobs if m.kind == "wyrm" and not m.dead), None)
        if wyrm is None:
            self.say("The Storm Altar is quiet")
        elif self.altar_charge < ALTAR_CHARGE:
            self.say("The Storm Altar is still gathering itself...")
        else:  # its bolt strikes the wyrm out of the sky
            self.altar_charge = 0.0
            wyrm.damage(14.0, wyrm.x, wyrm.z)
            wyrm.mode, wyrm.phase_t, wyrm.flash = "down", 5.0, 0.0
            self.flash = 1.0
            self.sfx.play("thunder")
            for k in range(8):
                f = k / 7
                self.particles.puff(pos[0] + 0.5 + (wyrm.x - pos[0] - 0.5) * f, pos[1] + 1 + (wyrm.y - pos[1] - 1) * f,
                                    pos[2] + 0.5 + (wyrm.z - pos[2] - 0.5) * f, (250, 245, 170), 5, 0.1)
            self.say("The altar's bolt strikes the Sky Wyrm down!", 4.0)
            self.swing = 1.0

    def _boss_watch(self) -> None:
        """Once a second: which boss the screen shows, the Sky Wyrm's storm and its altar."""
        p = self.player
        near = [m for m in self.mobs if m.kind in BOSSES and not m.dead and math.dist((m.x, m.z), (p.x, p.z)) < 64]
        boss = min(near, key=lambda m: math.dist((m.x, m.z), (p.x, p.z)), default=None)
        if boss is not None and boss is not self.boss and self.boss is None:
            self.sfx.play(f"boss_{boss.kind}")  # its cue, as the fight begins
        self.boss = boss
        if boss is None or boss.kind != "wyrm":
            return
        hx, hy, hz = boss.home[:3] if boss.home else (0.5, p.y, 0.5)
        was = self.altar_charge
        self.altar_charge = min(ALTAR_CHARGE, was + 1.0)
        if self.altar_charge >= ALTAR_CHARGE:
            if was < ALTAR_CHARGE:
                self.say("The Storm Altar hums. Strike it (use) to call its bolt on the wyrm", 5.0)
            for k in range(4):
                self.particles.puff(hx, hy + 1.0 + k, hz, (250, 245, 170), 3, 0.06)
        if boss.phase >= 2 and self.tick_count % 120 == 5 and self.health > 0:  # its storm: bolts where the dust rises
            u = self.rng.uniform
            for k in range(boss.phase + 1):
                x, z = (p.x, p.z) if k == 0 else (p.x + u(-6, 6), p.z + u(-6, 6))
                y = self._floor(x, p.y, z)
                if y is not None:
                    self.hazards.append(["bolt", x, y, z, 1.6, 0.2, 5.0, 0.0, 0.0])

    def boss_info(self) -> tuple | None:
        """(name, how much of its strength is left 0..1, the colour of its bar, its phase) of the boss near by."""
        m = self.boss
        if m is None or m.dead or m not in self.mobs:
            return None
        return BOSSES[m.kind], max(0.0, m.health / MOB_HEALTH[m.kind]), BOSS_COLOUR[m.kind], m.phase

    # --- a hound of one's own ---------------------------------------------------------------------------------

    def use_hound(self, m: Mob, fresh: bool) -> bool:
        """The use button on a hound: meat tames a wild one (not always at once) and heals a tame one; an empty
        hand tells a tame one to sit or to follow."""
        held = self.inv.held
        item = held[0] if held else 0
        if not m.tame:
            if item not in MEAT or m.baby > 0:
                return False
            if fresh:
                if not self.creative:
                    self.inv.take_held(1)
                self.sfx.play("eat", 0.6)
                self.swing = 1.0
                if self.rng.random() < 0.4:
                    m.tame, m.health = True, HOUND_HEALTH
                    m.home = None
                    self.particles.hearts(m.x, m.y + m.height, m.z, self.player.yaw)
                    self.say("The hound is yours. Use it to tell it: sit / follow. Meat heals it", 6.0)
                    self.sfx.play("hound")
                    self.award("tame")
                else:
                    self.particles.puff(m.x, m.y + m.height, m.z, (120, 120, 120), 5, 0.05)
            return True
        if item in MEAT:
            if m.health >= HOUND_HEALTH:
                return False  # (fed for young, like any animal)
            if fresh:
                m.health = min(HOUND_HEALTH, m.health + 8.0)
                if not self.creative:
                    self.inv.take_held(1)
                self.particles.hearts(m.x, m.y + m.height, m.z, self.player.yaw)
                self.sfx.play("eat", 0.6)
                self.swing = 1.0
            return True
        if fresh:
            m.sitting = not m.sitting
            m.foe = None
            self.say("The hound sits and waits" if m.sitting else "The hound follows you", 2.5)
            self.sfx.play("hound", 0.6)
        return True

    def _hounds_tick(self) -> None:
        """Twice a second: every tame hound that is not sitting goes for the nearest monster close to its owner,
        and is back at their side when it has fallen far behind."""
        p = self.player
        hounds = [m for m in self.mobs if m.tame and not m.dead and m.kind not in MOUNTS]  # (a tame horse stays put)
        if not hounds:
            return
        monsters = [m for m in self.mobs if m.hostile and not m.dead and math.dist((m.x, m.z), (p.x, p.z)) < 10 and
                    abs(m.y - p.y) < 5]
        for h in hounds:
            if h.sitting:
                continue
            h.foe = min(monsters, key=lambda m: math.dist((m.x, m.z), (h.x, h.z)), default=None)
            if math.dist((h.x, h.z), (p.x, p.z)) > 24 and p.on_ground and self.health > 0:
                h.x, h.y, h.z = p.x, p.y, p.z
                h.vx = h.vy = h.vz = h.fall = 0.0
                h.remember()


__all__ = ["FoesMixin", "MOB_DAMAGE"]
