"""Horses, donkeys and mules in the game (their models and numbers: equines.py).

* **Taming**: climb on a wild one with an empty hand. It puts up with you for a moment, then either lets you stay
  (it is yours: hearts) or throws you off (a snort and a puff of dust). Each try, and each bite of food from the hand,
  makes the next try likelier: wheat, sugar or an apple a little, hay more, a golden apple most.
* **Riding**: a saddle (on a tame one) lets you steer. Holding jump gathers a leap, shown in a bar over the hotbar
  while you ride; letting go jumps, higher the longer it was held and the better the mount jumps.
* **Gear**: barding of leather, iron, gold or diamond on a horse (fewer hurts it); a chest on a donkey or a mule
  (fifteen slots). Shift and use a tame one: its pack screen (saddle, barding, chest).
* **Young**: a golden apple each for two tame ones of a kind; the foal's speed, jump and health are the mean of both
  parents' and one drawn fresh. A horse and a donkey have a mule, and a mule has no young.
* **Name tags** (named at a Smith's Block) give any creature a name, shown over it; a named creature stays.
* Online the host is the judge, as for carts and boats: what a joined player does to a mount is done on the host as
  them, the chest is a view like a chest's (``"pak"``: online.py), and the leap is gathered from the jump key the
  host hears held."""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPainter

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import entities as E
from app.arcade.games.blockcraft import gui as G
from app.arcade.games.blockcraft.entities import BABY_TIME, BREED_REST, LOVE_TIME, TICK, Mob
from app.arcade.games.blockcraft.equines import (CHEST_SLOTS, FEED, MOUNTS, PACKERS, jump_height, max_hp, mixed_stats,
                                                 new_stats, speed_of, stats_line)

CHARGE_TIME = 0.8  # seconds of holding jump for a full leap
LABEL_RANGE = 12.0  # how near a named creature's name shows
DUST = (222, 206, 178)  # the puff a wild one kicks up as it throws its rider


def _name(m: Mob) -> str:
    return m.label or m.kind.replace("_", " ")


class HorseMixin:
    """See the module docstring."""

    pack_mob: Mob | None = None  # the mount whose pack screen is open here
    pack_pos: tuple | None = None  # (its number on the wire, 0, 0): the view's key, as a chest's is its place

    def _reset_horses(self) -> None:
        self.pack_mob, self.pack_pos = None, None
        self._pack_views: dict = {}  # (a joined player) the packs the host showed: key -> slots
        self.label_spots: list = []

    # --- new ones ----------------------------------------------------------------------------------------------------

    def _dress(self, m: Mob) -> None:
        super()._dress(m)
        if m.kind in MOUNTS:
            new_stats(m, self.rng)

    # --- the use button on one ---------------------------------------------------------------------------------------

    def use_special(self, fresh: bool) -> bool:
        m, held = self.target_mob, self.inv.held
        if m is not None and held is not None and held[0] == B.NAME_TAG and not m.dead:
            if fresh:
                self._name_tag(m, held)
            return True
        return super().use_special(fresh)

    def _name_tag(self, m: Mob, held: list) -> None:
        name = B.name_of(held[2])
        if not name:
            self.say("Name the tag at a Smith's Block first", 3.0)
        elif m.kind in E.THINGS or m.kind == "player":
            self.say("That takes no name", 2.5)
        elif m.label == name:
            self.say(f"It is {name} already", 2.5)
        else:
            m.label = name
            if not self.creative:
                self.inv.take_held(1)
            self.sfx.play("place_cloth")
            self.swing = 1.0
            self.say(f"This {m.kind.replace('_', ' ')} is {name} now", 3.0)
            self.award("named")

    def use_mob(self, m: Mob, fresh: bool) -> bool:  # noqa: C901, PLR0911, PLR0912 - one rule a line
        if m.dead or m.kind not in MOUNTS:
            return super().use_mob(m, fresh)
        held = self.inv.held
        item = held[0] if held else 0
        kind = m.kind
        if item == B.LEAD or m.lead is not None:
            return super().use_mob(m, fresh)  # (leads as for any animal: faunamix.py)
        if Qt.Key.Key_Shift in self.keys and m.tame and m.baby <= 0 and self.riding is None:
            if fresh:
                self.open_pack(m)
            return True
        if item in FEED:
            if fresh:
                self._feed_mount(m, item)
            return True
        if item == B.SADDLE and not m.saddled:
            if fresh:
                if m.baby > 0:
                    self.say(f"This {kind} is too young for a saddle", 2.5)
                elif not m.tame:
                    self.say(f"This {kind} is too wild for a saddle: climb on until it lets you stay", 3.5)
                else:
                    m.saddled = True
                    m.home, m.leash = (m.x, m.y, m.z, -1), 6.0  # (a saddled one waits where it is left)
                    if not self.creative:
                        self.inv.take_held(1)
                    self.sfx.play("place_cloth")
                    self.swing = 1.0
                    self.say(f"Saddled. Use the {kind} again to ride it", 3.0)
            return True
        if item in B.BARDINGS:
            if fresh:
                if kind != "horse":
                    self.say("Only a horse wears barding", 2.5)
                elif not m.tame or m.baby > 0:
                    self.say("Barding fits a tame, grown horse", 2.5)
                elif m.barding == item - B.BARDING0 + 1:
                    self.say("It wears that barding already", 2.5)
                else:
                    old = m.barding
                    m.barding = item - B.BARDING0 + 1
                    if not self.creative:
                        self.inv.take_held(1)
                        if old:
                            self.inv.add(B.BARDING0 + old - 1, 1)
                    self.sfx.play("barding", 0.8)
                    self.swing = 1.0
                    self.award("barding")
            return True
        if item == B.CHEST and kind in PACKERS:
            if fresh:
                if not m.tame or m.baby > 0:
                    self.say(f"A chest goes on a tame, grown {kind}", 2.5)
                elif m.packs is not None:
                    self.say(f"This {kind} carries a chest already: Shift and use it to open it", 3.0)
                else:
                    m.packs = [None] * CHEST_SLOTS
                    if not self.creative:
                        self.inv.take_held(1)
                    self.sfx.play("place_wood")
                    self.swing = 1.0
                    self.say("A chest on its back: Shift and use it to open it", 3.5)
                    self.award("packer")
            return True
        if self.riding is None and (held is None or not m.tame):
            if m.baby > 0:
                if fresh:
                    self.say(f"This {kind} is too young to ride", 2.5)
                return True
            if not m.tame:
                if fresh:
                    m.buck_t = float(self.rng.uniform(1.4, 3.2))  # (how long it puts up with a rider before it decides)
                    self.mount(m, quiet=True)
                    if self.riding is m:
                        self.sfx.play(kind, 0.7)
                        self.say(f"Hold on: this {kind} has never had a rider", 3.0)
                return True
        return super().use_mob(m, fresh)  # (saddled: up you get; not saddled: it says so: extras.py)

    def _feed_mount(self, m: Mob, item: int) -> None:
        temper, heal = FEED[item]
        did = False
        if m.health < max_hp(m):
            m.health = min(max_hp(m), m.health + heal)
            did = True
        if m.baby > 0:
            m.baby = max(1.0, m.baby - BABY_TIME * 0.1)  # the young grow faster for it
            did = True
        if not m.tame and m.baby <= 0 and m.temper < 100:
            m.temper = min(100, m.temper + temper)
            did = True
        if item == B.GOLDEN_APPLE and m.tame and m.baby <= 0:
            if m.kind == "mule":
                self.say("A mule has no young", 2.5)
            elif m.love <= 0 and m.breed_rest <= 0:
                m.love = LOVE_TIME
                self.particles.hearts(m.x, m.y + m.height, m.z, self.player.yaw)
                did = True
        if not did:
            self.say(f"This {m.kind} is not hungry now", 2.5)
            return
        if not self.creative:
            self.inv.take_held(1)
        self.sfx.play("eat", 0.6)
        self.swing = 1.0

    # --- riding: taming, steering, the leap ------------------------------------------------------------------------

    def ride_tick(self, forward: float, strafe: float, jump: bool, sneak: bool) -> None:
        m = self.riding
        if m is None or m.kind not in MOUNTS:
            super().ride_tick(forward, strafe, jump, sneak)
            return
        if not m.tame:
            self._taming(m, sneak)
            return
        if not m.saddled:  # sat on, not steered
            forward, strafe, jump = 0.0, 0.0, False
        leap = self.charge_tick(m, jump)
        m.jump_v = 0.32 + 0.44 * m.leap * leap
        super().ride_tick(forward, strafe, leap > 0, sneak)

    def charge_tick(self, m: Mob, jump: bool) -> float:
        """Jump held: the leap gathers; let go: how much of a leap it was (0: none this tick)."""
        if jump and (m.on_ground or m.charge > 0):
            m.charge = min(1.0, m.charge + TICK / CHARGE_TIME)
            return 0.0
        leap, m.charge = m.charge, 0.0
        return leap if leap >= 0.08 else 0.0

    def _taming(self, m: Mob, sneak: bool) -> None:
        """A wild one with a rider: it stamps and turns about, and after a moment lets the rider stay or throws
        them off."""
        if sneak or m.dead or self.health <= 0 or m not in self.mobs:
            self.dismount()
            return
        if self.tick_count % 6 == 0:
            m.yaw += float(self.rng.uniform(-30, 30))
        if m.on_ground and self.rng.random() < 0.03:
            m.vy = 0.3  # a little rear
        super().ride_tick(0.0, 0.0, False, False)
        if self.riding is not m:
            return
        m.buck_t = getattr(m, "buck_t", 2.0) - TICK
        if m.buck_t > 0:
            return
        if self.creative or self.rng.integers(0, 100) < m.temper:
            m.tame, m.home, m.panic = True, None, 0.0
            self.particles.hearts(m.x, m.y + m.height, m.z, self.player.yaw, 6)
            self.sfx.play(m.kind, 0.8)
            self.say(f"The {m.kind} lets you stay: it is yours. A saddle lets you steer it", 4.0)
            self.award("tamer")
            return
        m.temper = min(100, m.temper + 5)
        self.sfx.play("horse_angry", 0.9)
        a = math.radians(m.yaw)
        self.particles.puff(m.x, m.y + 0.05, m.z, DUST, 16, 0.26)  # (dust from its hooves, a snort from its nose)
        self.particles.puff(m.x - math.sin(a) * m.width * 0.9, m.y + m.height * 0.75, m.z + math.cos(a) * m.width * 0.9,
                            (236, 236, 240), 6, 0.16)
        self.dismount()
        if getattr(self, "_actor", None) is None:  # (the host's own player; a joined one is set down beside it)
            p = self.player
            p.vx, p.vz, p.vy = math.sin(a) * 0.35, -math.cos(a) * 0.35, 0.42  # (back off its tail)
        self.say(f"The {m.kind} throws you off. Try again, or bring it something to eat", 3.0)
        m.vy = 0.42  # it rears
        m.panic = 2.0

    # --- breeding ----------------------------------------------------------------------------------------------------

    def _breed_tick(self) -> None:
        mobs = self.mobs
        lovers = [m for m in mobs if m.love > 0 and not m.dead and m.baby <= 0 and m.kind in ("horse", "donkey")]
        near = lambda a, b, r: (a.x - b.x) ** 2 + (a.z - b.z) ** 2 < r * r  # noqa: E731
        for a in lovers:  # a horse with no horse of its own near takes a donkey: they have a mule
            if a.kind != "horse" or a.love <= 0:
                continue
            b = a.mate
            if b is None or b.dead or b.love <= 0 or b.kind != "donkey":
                if any(o is not a and o.kind == "horse" and o.love > 0 and near(a, o, 12) for o in lovers):
                    continue
                b = min((o for o in lovers if o.kind == "donkey" and o.love > 0 and o.mate in (None, a) and
                         near(a, o, 12)), key=lambda o: (o.x - a.x) ** 2 + (o.z - a.z) ** 2, default=None)
                if b is None:
                    continue
                a.mate, b.mate = b, a
            if math.dist((a.x, a.y, a.z), (b.x, b.y, b.z)) > 1.5 + a.width:
                continue
            young = Mob("mule", (a.x + b.x) / 2, max(a.y, b.y), (a.z + b.z) / 2, self.rng)
            young.make_baby()
            young.parent = a
            mixed_stats(young, a, b, self.rng)
            young.tame = a.tame and b.tame
            mobs.append(young)
            for o in (a, b):
                o.love, o.breed_rest, o.mate = 0.0, BREED_REST, None
            self.particles.hearts(young.x, young.y + a.height, young.z, self.player.yaw, 4)
            self.sfx.play("mule", 0.7)
            self.gain_xp(int(self.rng.integers(1, 8)))
            self.award("breed")
            self.award("mule")
        grown = [m for m in mobs if m.love > 0 and m.kind in MOUNTS]
        before = len(mobs)
        super()._breed_tick()
        for young in mobs[before:]:
            if young.kind not in MOUNTS:
                continue
            pair = sorted((m for m in grown if m.kind == young.kind and m.love <= 0 and near(m, young, 4)),
                          key=lambda m: (m.x - young.x) ** 2 + (m.z - young.z) ** 2)[:2]
            a = pair[0] if pair else (young.parent or young)
            b = pair[1] if len(pair) > 1 else a
            mixed_stats(young, a, b, self.rng)
            young.tame = a.tame and b.tame

    def mob_died(self, m: Mob) -> None:
        super().mob_died(m)
        if m.kind in MOUNTS:  # what it wore and carried falls where it fell
            if m.barding:
                self._spawn_drop(m.x, m.y + 0.5, m.z, [B.BARDING0 + m.barding - 1, 1, 0])
            if m.packs is not None:
                for s in [[B.CHEST, 1, 0], *m.packs]:
                    if s is not None:
                        self._spawn_drop(m.x, m.y + 0.5, m.z, list(s))
                m.packs = None

    # --- the pack screen: saddle, barding, chest --------------------------------------------------------------------

    def open_pack(self, m: Mob) -> None:
        self.pack_mob = m
        self.pack_pos = (int(self._nid(m)) if hasattr(self, "_nid") else 0, 0, 0)
        self.open_overlay("pack")

    @staticmethod
    def pack_view_of(m: Mob) -> list:
        """A mount's gear as slots: the saddle, the barding, then its chest's (when it has one)."""
        out = [[B.SADDLE, 1, 0] if m.saddled else None,
               [B.BARDING0 + m.barding - 1, 1, 0] if m.barding else None]
        return out + (m.packs if m.packs is not None else [])

    @staticmethod
    def pack_apply(m: Mob, slots: list) -> None:
        """Slots back onto the mount (what does not fit where it was put is dropped from the view)."""
        s0, s1 = slots[0], slots[1]
        m.saddled = s0 is not None and s0[0] == B.SADDLE
        m.barding = s1[0] - B.BARDING0 + 1 if s1 is not None and s1[0] in B.BARDINGS and m.kind == "horse" else 0
        if m.saddled:
            m.home, m.leash = (m.x, m.y, m.z, -1), 6.0
        if m.packs is not None and len(slots) == 2 + CHEST_SLOTS:
            m.packs[:] = slots[2:]

    def pack_slots(self) -> list | None:
        if getattr(self, "joined", False):
            return self._pack_views.get(self.pack_pos)
        m = self.pack_mob
        if m is None:
            return None
        return self.pack_view_of(m)

    def pack_slots_at(self, pos: tuple) -> list | None:
        """(online) The pack known on the wire by ``pos``: (the mount's number, 0, 0)."""
        if getattr(self, "joined", False):
            return self._pack_views.get(pos)
        m = self._pack_mob_at(pos)
        return self.pack_view_of(m) if m is not None else None

    def pack_apply_at(self, pos: tuple, slots: list) -> None:
        m = self._pack_mob_at(pos)
        if m is not None:
            self.pack_apply(m, slots)

    def _pack_mob_at(self, pos: tuple) -> Mob | None:
        return next((m for m in self.mobs if getattr(m, "nid", 0) == pos[0] and m.kind in MOUNTS and m.tame and
                     not m.dead), None)

    def charge_seen(self, m: Mob, jump: bool) -> None:
        """(a joined player) The leap gathered, for the bar: the host gathers its own from the key it hears held."""
        m.charge = min(1.0, m.charge + TICK / CHARGE_TIME) if jump and m.tame and m.saddled else 0.0

    def pack_mob_here(self) -> Mob | None:
        """The mount whose pack is open (a joined player: the copy here of the host's)."""
        if not getattr(self, "joined", False):
            return self.pack_mob
        nid = self.pack_pos[0] if self.pack_pos else 0
        return next((m for m in self.mobs if getattr(m, "nid", 0) == nid), None)

    def pack_get(self, k: int) -> list | None:
        slots = self.pack_slots()
        return slots[k] if slots is not None and 0 <= k < len(slots) else None

    def pack_set(self, k: int, s: list | None) -> None:
        slots = self.pack_slots()
        if slots is None or not 0 <= k < len(slots):
            return
        slots[k] = s
        if not getattr(self, "joined", False) and self.pack_mob is not None:
            self.pack_apply(self.pack_mob, slots)

    def pack_takes(self, k: int, item: int) -> bool:
        m = self.pack_mob_here()
        if k == 0:
            return item == B.SADDLE
        if k == 1:
            return item in B.BARDINGS and m is not None and m.kind == "horse"
        return True

    def _lay_pack(self, ox: int, oy: int) -> list:
        slots = self.pack_slots()
        if slots is None:
            return []
        m = self.pack_mob_here()
        out = [(("pak", 0), ox + 8, oy + 18)]
        if m is not None and m.kind == "horse":
            out.append((("pak", 1), ox + 8, oy + 36))
        if len(slots) == 2 + CHEST_SLOTS:
            out += [(("pak", 2 + k), ox + 80 + (k % 5) * 18, oy + 18 + (k // 5) * 18) for k in range(CHEST_SLOTS)]
        return out

    def paint_pack(self, p: QPainter, ox: int, oy: int) -> None:
        dark = (64, 64, 64)
        m = self.pack_mob_here()
        if m is None:
            return
        G.draw_text(p, ox + 8, oy + 6, _name(m).capitalize(), dark, False)
        x = ox + 30
        for k, line in enumerate((f"Speed {speed_of(m.pace):.1f}", f"Jump {jump_height(m.leap):.1f}",
                                  f"HP {math.ceil(m.health)}/{round(max_hp(m))}")):  # (fits before the chest)
            G.draw_text(p, x, oy + 20 + k * 12, line, dark, False)
        for k, s in ((0, B.SADDLE), (1, B.BARDING0 + 1)):  # a faint picture of what goes in an empty one
            if k == 1 and m.kind != "horse":
                continue
            if self.pack_get(k) is None:
                y = oy + 18 + k * 18
                G.draw_item(p, ox + 8, y, s, 1, 0, self.gs())
                p.fillRect(QRect(ox + 8, y, 16, 16), QColor(139, 139, 139, 190))

    def pack_closed(self) -> None:
        self.pack_mob = None  # (a joined player's copy of the pack is let go by online.py once the host has been told
        self.pack_pos = None  # the last slots changed and that it is shut: dropped here, a change made just before was lost)

    def _packs_tick(self) -> None:
        """The pack screen shuts when its mount is gone or left behind."""
        if self.overlay != "pack" or getattr(self, "joined", False):
            return
        m, p = self.pack_mob, self.player
        if m is None or m.dead or m not in self.mobs or math.dist((m.x, m.y, m.z), (p.x, p.y, p.z)) > 8:
            self.close_container()

    # --- what shows: the leap, the numbers of the one looked at, names ----------------------------------------------

    def mob_labels(self, eye: tuple, M: np.ndarray, fov: float, w: int, h: int) -> None:
        """Where on the screen the names of named creatures near go (drawn with the HUD)."""
        out = []
        tan = math.tan(math.radians(fov) / 2)
        aspect = w / max(h, 1)
        s = self.gs()
        o = np.array(eye)
        for m in self.mobs:
            if not m.label or m.dead or abs(m.x - eye[0]) > LABEL_RANGE or abs(m.z - eye[2]) > LABEL_RANGE:
                continue
            q = M @ (np.array((m.x, m.y + m.height + 0.35, m.z)) - o)
            if q[2] < 0.2 or q[2] > LABEL_RANGE:
                continue
            out.append(((q[0] / q[2] / (tan * aspect) + 1) / 2 * w / s, (1 - q[1] / q[2] / tan) / 2 * h / s, m.label,
                        q[2]))
        self.label_spots = sorted(out, key=lambda r: -r[3])

    def paint_mount_hud(self, p: QPainter, cx: int, gh: int) -> None:
        for x, y, text, _d in getattr(self, "label_spots", ()):
            tw = G.text_width(text)
            p.fillRect(QRect(int(x - tw / 2 - 2), int(y - 1), tw + 3, 10), QColor(0, 0, 0, 96))
            G.draw_text(p, x, y, text, (255, 255, 255), False, align="center")
        m = self.riding
        if m is not None and m.kind in MOUNTS and m.tame and m.saddled:  # the leap gathered, over the hotbar
            x0, y = cx - 91, gh - 29
            p.fillRect(QRect(x0, y, 182, 5), QColor(0, 0, 0))
            p.fillRect(QRect(x0 + 1, y + 1, 180, 3), QColor(40, 34, 60))
            c = m.charge
            if c > 0:  # yellow while it gathers, orange to red at full stretch
                w = max(1, int(180 * c))
                p.fillRect(QRect(x0 + 1, y + 1, w, 3), QColor(246, int(214 - 130 * c), 36))
                p.fillRect(QRect(x0 + 1, y + 1, w, 1), QColor(255, int(240 - 90 * c), 120))
            G.draw_text(p, cx, gh - 59 if not self.creative else gh - 35,
                        f"{_name(m).capitalize()}  {math.ceil(m.health)}/{round(max_hp(m))}", (226, 200, 160),
                        align="center")
            return
        t = self.target_mob
        if t is not None and t.kind in MOUNTS and not t.dead and self.overlay is None:
            G.draw_text(p, cx, gh // 2 + 10, stats_line(t), (230, 230, 230), align="center")
        elif t is not None and not t.dead and self.overlay is None and m is None:
            hint = self.vehicle_hint(t)  # (a cart or a boat: how to get in, or open it: vehicles.py)
            if hint:
                G.draw_text(p, cx, gh // 2 + 10, hint, (230, 230, 230), align="center")

    def more_tick(self) -> None:
        super().more_tick()
        self._packs_tick()


__all__ = ["CHARGE_TIME", "HorseMixin"]
