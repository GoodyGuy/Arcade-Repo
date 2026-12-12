"""What a player carries and how they are seen: the bow and its arrows, the shield and the off hand, armour put on
with the use button, the view from behind and from the front, and the poses of a player's figure (their own in
third person, the others' online): swimming, shield up, bow drawn, armour and what each hand holds."""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import Qt

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import items as I
from app.arcade.games.blockcraft.bestiary import Shot
from app.arcade.games.blockcraft.entities import TICK
from app.arcade.games.blockcraft.render import Renderer, item_boxes, layers, mob_boxes

OFF = 36  # the inventory slot that is the off hand
VIEWS = ("first person", "from behind", "from the front")
_PUFF = {"quill": (226, 214, 186), "fire": (255, 150, 50), "shard": (170, 220, 250), "boulder": (120, 124, 112),
         "arrow": (200, 180, 150), "frost_arrow": (190, 225, 250), "potion": (200, 120, 230)}
_PLATE = (B.IRON_BLOCK, B.GOLD_BLOCK, B.DIAMOND_BLOCK)  # what the armour of each material is drawn with


def armor_code(inv) -> int:  # noqa: ANN001 - an Inventory: its armour as one number (2 bits a piece: 0 none)
    code = 0
    for k, s in enumerate(inv.armor):
        info = B.armor_info(s[0]) if s else None
        if info is not None:
            code |= (info[0] + 1) << (2 * k)
    return code


class _Held:
    """A thing in a hand, for ``render.item_boxes`` (it draws a dropped item)."""

    def __init__(self, x: float, y: float, z: float, item: int, spin: float) -> None:
        self.at, self.item, self.spin = (x, y, z), [item, 1, 0], spin
        self.age = 0.0

    def lerp(self, _a: float) -> tuple:
        return self.at


class GearMixin:
    """Mixed into the game (after the effects: it slows a player behind a shield)."""

    draw = 0.0  # 0 .. 1: how far the bow is drawn
    blocking = False  # the shield is up
    shield_cool = 0.0  # seconds until a shield knocked aside comes up again
    view3 = 0  # 0 first person, 1 from behind, 2 from the front
    use_charge = 0.0  # online, on the host: how far a joined player had drawn the bow they loose
    _blow_from: tuple | None = None  # where the blow being dealt comes from (x, z)
    _puppet = None

    # --- keys -----------------------------------------------------------------------------------------------------

    def key2(self, key: int, event) -> bool:  # noqa: ANN001
        if key == Qt.Key.Key_F5:
            self.view3 = (self.view3 + 1) % 3
            self.say("View: " + VIEWS[self.view3], 1.5)
            return True
        if key == Qt.Key.Key_F:
            s = self.inv.slots
            s[self.inv.selected], s[OFF] = s[OFF], s[self.inv.selected]
            self.equip = 0.0
            return True
        return super().key2(key, event)

    # --- the hands, frame by frame ----------------------------------------------------------------------------------

    def _shield_slot(self) -> int | None:
        inv = self.inv
        h = inv.held[0] if inv.held else 0
        if h == B.SHIELD:
            return inv.selected
        off = inv.slots[OFF]
        if off is not None and off[0] == B.SHIELD and not (
                h in B.FOOD or h == B.BOW or h in B.AIR_USE or (B.is_block(h) and h in B.PLACEABLE)):
            return OFF
        return None

    def _update_hands(self, dt: float) -> None:
        rmb = self.mouse_buttons & 2
        inv = self.inv
        item = inv.held[0] if inv.held else 0
        self.shield_cool = max(0.0, self.shield_cool - dt)
        self.blocking = bool(rmb and self.shield_cool <= 0 and self._shield_slot() is not None)
        info = B.armor_info(item)
        if rmb and self.use_click and info is not None and self.target_mob is None:  # armour in hand: put on
            self.use_click = False
            self.place_cool = 0.25
            old = inv.armor[info[1]]
            inv.armor[info[1]] = I.stack(item, 1, inv.held[2])
            inv.slots[inv.selected] = old
            self.sfx.play("place_metal", 0.7)
            self.swing = 1.0
            return
        if item == B.BOW and rmb and (self.creative or inv.count(B.ARROW)):
            if self.draw <= 0:
                self.sfx.play("bow_draw", 0.6)
            self.draw = min(1.0, self.draw + dt / 0.9)
        elif self.draw > 0:
            if item == B.BOW and self.draw > 0.12:
                self.loose(self.draw)
            self.draw = 0.0
        super()._update_hands(dt)

    def game_tick(self) -> None:
        p = self.player
        if self.blocking or self.draw > 0:
            p.pace *= 0.45
        p.weight = min(1.0, sum(0.25 for s in self.inv.armor if s))
        p.blocking, p.drawing = self.blocking, self.draw > 0
        super().game_tick()

    # --- the bow ----------------------------------------------------------------------------------------------------

    def _take(self, item: int, n: int = 1) -> bool:
        """Take ``n`` of an item out of the inventory (all or nothing)."""
        if self.inv.count(item) < n:
            return False
        for k, s in enumerate(self.inv.slots):
            if s is not None and s[0] == item and n > 0:
                d = min(n, s[1])
                s[1] -= d
                n -= d
                if s[1] <= 0:
                    self.inv.slots[k] = None
        return True

    def loose(self, charge: float) -> None:
        """Let the arrow fly (``charge`` 0 .. 1: how far the bow was drawn)."""
        charge = min(max(float(charge), 0.1), 1.0)
        if getattr(self, "joined", False):  # the host looses it
            self._act("use", None, extra={"n": [0, 1, 0], "f": True, "k": False, "w": round(charge, 2)})
            self.sfx.play("bow", 0.8)
            self.swing = 1.0
            return
        if not self.creative and not self._take(B.ARROW):
            return
        eye, d = self.eye(), self.look_dir()
        s = Shot("arrow", eye[0] + d[0] * 0.5, eye[1] - 0.12 + d[1] * 0.5, eye[2] + d[2] * 0.5,
                 (eye[0] + d[0] * 60, eye[1] + d[1] * 60, eye[2] + d[2] * 60))
        k = Shot.KINDS["arrow"][2] * (0.3 + 0.7 * charge)  # straight where the player looks (no lob: they aim)
        s.vx, s.vy, s.vz = d[0] * k, d[1] * k, d[2] * k
        s.damage = self.bow_damage(2.0 + 7.0 * charge)
        s.owner = self._lead_id()
        self.shots.append(s)
        del self.shots[:-120]
        if not self.creative:
            self.inv.damage_held(1)
        self.sfx.play("bow", 0.8)
        self.swing = 1.0
        self.award("bow")

    def bow_damage(self, dmg: float) -> float:  # (runes add to it: enchant.py)
        return dmg

    def use_special(self, fresh: bool) -> bool:
        held = self.inv.held
        if held is not None and held[0] == B.BOW and self.target_mob is None:
            if self.use_charge > 0:  # (online: a joined player's arrow)
                c, self.use_charge = self.use_charge, 0.0
                self.loose(c)
            return True
        return super().use_special(fresh)

    # --- what flies ---------------------------------------------------------------------------------------------------

    def _shots_tick(self) -> None:  # noqa: C901, PLR0912
        """Quills, fire, arrows: they strike the player they were sent at, or the creature a player aimed at; an
        arrow that struck a block stays there and is picked up by whoever walks over it."""
        p, w = self.player, self.world
        pb = p.box()
        me = self._lead_id()
        keep = []
        for s in self.shots:
            if s.stuck:
                s.tick(w)
                if not s.dead and s.life < 59.0 and self.health > 0 and abs(s.x - p.x) < 1.2 and \
                        abs(s.z - p.z) < 1.2 and p.y - 0.6 < s.y < p.y + 2.2 and not self.inv.add(B.ARROW, 1):
                    self.sfx.play("pop", 0.5)
                    continue
                if not s.dead:
                    keep.append(s)
                continue
            s.tick(w)
            h = s.half[2] + 0.1
            if s.owner is not None:  # a player's: it strikes creatures
                if not s.dead and not s.stuck:
                    for m in self.mobs:
                        if m.dead or m.perch is not None or m is getattr(self, "riding", None):
                            continue
                        b = m.box()
                        if b[0] - h < s.x < b[3] + h and b[1] - h < s.y < b[4] + h and b[2] - h < s.z < b[5] + h:
                            m.damage(s.damage, s.x - s.vx, s.z - s.vz)
                            if s.owner != 0 and hasattr(self, "ghosts"):
                                m.by = self.ghosts.get(s.owner)
                            self.sfx.play(f"{m.kind}_hurt", 0.8)
                            self.particles.puff(s.x, s.y, s.z, (255, 255, 200), 4, 0.05)
                            if s.owner == me:
                                self.sfx.play("hit_mark", 0.5)
                            s.dead = True
                            break
            elif not s.dead and not s.stuck and self.health > 0 and pb[0] - h < s.x < pb[3] + h and \
                    pb[1] - h < s.y < pb[4] + h and pb[2] - h < s.z < pb[5] + h:
                s.dead = True
                if not self.creative:
                    self._blow_from = (s.x - s.vx * 4, s.z - s.vz * 4)
                    before = self.health
                    self.damage(s.damage, "mob")
                    self._blow_from = None
                    if self.health < before:
                        if s.fire and not self.fireproof():
                            self.fire = max(self.fire, 3.0)
                        if s.kind == "frost_arrow":
                            self.add_effect("slowness", 4.0, 2)
                        p.vx += s.vx * 0.5
                        p.vz += s.vz * 0.5
            if s.dead:
                self.shot_ends(s)
                continue
            if s.kind == "fire" and self.tick_count % 2 == 0:
                self.particles.puff(s.x, s.y, s.z, (255, 170, 70), 1, 0.02)
            keep.append(s)
        self.shots = keep

    def shot_ends(self, s: Shot) -> None:
        self.particles.puff(s.x, s.y, s.z, _PUFF.get(s.kind, (220, 220, 220)), 6, 0.08)

    # --- the shield -------------------------------------------------------------------------------------------------

    def _from_front(self) -> bool:
        p = self.player
        src = self._blow_from
        if src is None:
            best = 36.0
            for m in self.mobs:
                d = (m.x - p.x) ** 2 + (m.z - p.z) ** 2
                if d < best and not m.dead and (m.hostile or m.angry > 0):
                    best, src = d, (m.x, m.z)
        if src is None:
            return True
        a = math.radians(p.yaw)
        return (src[0] - p.x) * -math.sin(a) + (src[1] - p.z) * math.cos(a) > 0

    def damage(self, amount: float, cause: str = "") -> None:
        if self.blocking and cause in ("mob", "explosion") and self.health > 0 and not self.creative and \
                self._from_front():
            slot = self._shield_slot()
            if slot is not None:
                s = self.inv.slots[slot]
                s[2] += 1 + int(amount) // 3
                if B.wear_of(s[2]) >= B.max_wear(s[0], s[2]):
                    self.inv.slots[slot] = None
                    self.sfx.play("break_tool")
                self.sfx.play("shield", 0.8)
                if amount >= 8:  # a heavy blow knocks it aside for a while
                    self.shield_cool = 3.0
                    self.blocking = False
                    self.say("Your shield is knocked aside!", 2.0)
                if cause == "mob":
                    return
                amount *= 0.4  # (a blast: the part the shield does not take)
        super().damage(amount, cause)

    # --- the view ---------------------------------------------------------------------------------------------------

    def camera(self) -> tuple:
        eye, yaw, pitch, roll = super().camera()
        if not self.view3 or self.player is None or self.world is None:
            return eye, yaw, pitch, roll
        d = self.look_dir()
        k = -1.0 if self.view3 == 1 else 1.0
        back = (d[0] * k, d[1] * k, d[2] * k)
        dist = 4.0
        hit = self.world.raycast(eye, back, dist)  # (the camera does not go through a wall)
        if hit is not None:
            dist = max(0.2, hit[2] - 0.3)
        cam = (eye[0] + back[0] * dist, eye[1] + back[1] * dist, eye[2] + back[2] * dist)
        if self.view3 == 2:
            yaw, pitch = (yaw + 180.0) % 360.0, -pitch
        return cam, yaw, pitch, roll

    def _paint_hand(self, p, w: int, h: int) -> None:  # noqa: ANN001
        if self.view3:
            return
        inv = self.inv
        up = self.blocking and self._shield_slot()
        self._hand_xf = (1.0, 0.0, 0.0)
        if self.draw > 0:  # the bow comes up and in as it is drawn
            self._hand_xf = (1.0, -0.12 * self.draw, -0.1 * self.draw)
        elif up == inv.selected and up is not False:
            self._hand_xf = (1.0, -0.16, -0.14)
        super()._paint_hand(p, w, h)
        if inv.slots[OFF] is not None:  # the off hand: the same picture, mirrored to the left
            sel, swing, eat, equip = inv.selected, self.swing, self.eat_time, self.equip
            inv.selected, self.swing, self.eat_time, self.equip = OFF, 0.0, 0.0, 1.0
            self._hand_xf = (-1.0, 0.16, -0.14) if up == OFF else (-1.0, 0.0, 0.0)
            try:
                super()._paint_hand(p, w, h)
            finally:
                inv.selected, self.swing, self.eat_time, self.equip = sel, swing, eat, equip
        self._hand_xf = (1.0, 0.0, 0.0)

    def _entity_boxes(self, a: float, eye: tuple, dist: float):  # noqa: ANN201
        out = super()._entity_boxes(a, eye, dist)
        if not self.view3 or self.player is None or self.health <= 0:
            return out
        from app.arcade.games.blockcraft.online import Remote

        pl, o = self.player, self._puppet
        if o is None:
            o = self._puppet = Remote(0, "", self.rng)
        x, y, z = pl.lerp(a)
        o.x = o.px = x
        o.y = o.py = y
        o.z = o.pz = z
        o.yaw = pl.yaw
        o.head_pitch = math.radians(max(-60.0, min(60.0, pl.pitch)))
        o.held = self.inv.held[0] if self.inv.held else 0
        o.sneak, o.swim, o.block, o.drawing = pl.sneaking, pl.swimming, self.blocking, self.draw > 0
        o.armor, o.off = armor_code(self.inv), (self.inv.slots[OFF][0] if self.inv.slots[OFF] else 0)
        o.attack_anim = self.swing
        o.swing, o.swing_amount = pl.walked * 6.0, min(1.0, pl.bob * 1.2)
        o.hurt = 0.3 if self.hurt_anim > 0.5 else 0.0
        rows = self.player_rows(o, a, eye, Renderer.origin(eye))
        if out is not None:
            rows.insert(0, out)
        return np.concatenate(rows)

    # --- a player's figure ------------------------------------------------------------------------------------------

    def player_rows(self, o, a: float, eye: tuple, origin: tuple) -> list:  # noqa: ANN001, C901 - o: a Remote
        """The boxes of a player: the body in its pose, the armour on it, what each hand holds."""
        light = self._light_rgb(o.x, o.y + 1.2, o.z)
        inst = mob_boxes(o, a, light, origin)
        t = self.time
        swim, block, drawing = getattr(o, "swim", False), getattr(o, "block", False), getattr(o, "drawing", False)
        if o.attack_anim > 0:
            inst[3, 7] = -1.5 * o.attack_anim  # the arm that strikes
        elif o.held:
            inst[3, 7] = -0.35  # ... or holds something out
        if drawing:
            inst[3, 7], inst[2, 7] = -1.5, -1.35  # both arms up along the arrow
        if block:
            inst[2, 7] = -1.1  # the shield arm across the body
        if o.sneak and not swim:
            inst[:, 1] -= 0.14
            inst[(0, 2, 3), 7] += 0.32  # bent forward
        if swim:  # flat in the water: the arms pull one after the other, the legs kick
            inst[2, 7] = -math.pi / 2 + math.sin(t * 5.0) * 1.3
            inst[3, 7] = -math.pi / 2 - math.sin(t * 5.0) * 1.3
            inst[4, 7], inst[5, 7] = math.sin(t * 9.0) * 0.4, -math.sin(t * 9.0) * 0.4
            lean = 1.35
            c, s = math.cos(lean), math.sin(lean)
            py, pz = inst[:, 5] - 0.75, inst[:, 6].copy()  # (about the hips)
            inst[:, 5], inst[:, 6] = 0.75 + py * c - pz * s - 0.45, py * s + pz * c
            inst[:, 7] -= lean
        rows = [inst]
        code = int(getattr(o, "armor", 0))
        if code and o.death <= 0:
            for piece, parts, scale, shift in ((0, (1,), (1.14, 0.36, 1.14), 0.68), (1, (0, 2, 3), (1.12, 1.04, 1.22), 0.0),
                                               (2, (4, 5), (1.1, 0.7, 1.12), 0.3), (3, (4, 5), (1.2, 0.3, 1.2), -0.74)):
                mat = (code >> (2 * piece)) & 3
                if not mat:
                    continue
                plate = inst[list(parts)].copy()
                plate[:, 9] += plate[:, 13] * shift  # (along the part: up the head, down the leg)
                plate[:, 12:15] *= np.array(scale, np.float32)
                plate[:, 20:26] = B.FACE_TEX[_PLATE[mat - 1]]
                rows.append(plate)
        if o.death <= 0:
            yaw = math.radians(o.yaw)
            fx, fz, rx, rz = -math.sin(yaw), math.cos(yaw), -math.cos(yaw), -math.sin(yaw)
            low = 0.58 if o.sneak else 0.72
            for item, side, reach in ((o.held, -0.38, 0.42 + 0.25 * o.attack_anim), (getattr(o, "off", 0), 0.38, 0.42)):
                if item not in B.NAMES:
                    continue
                up = low - 0.12
                if item == B.SHIELD and block:
                    side, reach, up = side * 0.3, 0.55, low + 0.25
                if swim:
                    up, reach = 0.2, 0.9
                held = _Held(o.x + rx * side + fx * reach, o.y + up, o.z + rz * side + fz * reach, item,
                             o.yaw + (90.0 if item == B.SHIELD else 35.0))
                box = item_boxes(held, 0.0, light, origin, 0.0)
                box[:, 12:14] *= 2.2 if item == B.SHIELD else 1.6
                if B.flat_item(item):  # a flat thing shows the side turned to the eye only (the far one is its mirror)
                    spin = math.radians(held.spin)
                    far = (eye[0] - held.at[0]) * math.sin(spin) + (eye[2] - held.at[2]) * math.cos(spin) > 0
                    box[:, 25 if far else 24] = layers().blank
                rows.append(box)
        return rows


__all__ = ["OFF", "GearMixin", "armor_code"]
