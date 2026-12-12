"""The machines of the second stage: the dispenser, the comparator, the iron door and the trapdoors (the blocks are
blocks3.py's; what a signal does to the comparator and the doors is signals.py's).

* A **dispenser** is a dropper that uses what it holds: it shoots an arrow, throws a splash potion, pours water or
  lava from a bucket and takes it up again with an empty one, strikes fire with flint and steel (and lights TNT),
  sets a boat on water or a cart on a rail, sets lit TNT down, and dresses whoever stands before it in a piece of
  armour; anything else it drops, as a dropper does. One thing each time a signal reaches it.
* A **comparator** reads how full the box behind it is (``comparator_fill``: chests, barrels, hoppers, droppers and
  dispensers, furnaces, alembics, compost bins). The use button sets it to compare or to subtract.
* A **wooden trapdoor** opens by hand or with a signal; an **iron door** and an **iron trapdoor** only with a
  signal. A trapdoor is hinged on the side of the block that was clicked (on a floor or a ceiling: the side nearest
  the player); it lies at the foot of its block when set on a floor or on the lower half of a side, at the top when
  set under a ceiling or on the upper half of a side (over a hole, flush with the floor round it).

Like every machine, a dispenser works on the host only (the host is the judge online): what it shoots, throws,
pours and sets down reaches the others as everything else does. A joined player it dresses gets the piece at their
feet instead (their inventory is their own)."""

from __future__ import annotations

from PySide6.QtCore import Qt

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import items as I
from app.arcade.games.blockcraft import signals as SG
from app.arcade.games.blockcraft.bestiary import Shot
from app.arcade.games.blockcraft.extras import is_chest
from app.arcade.games.blockcraft.machines2 import give
from app.arcade.games.blockcraft.entities import BlockEntity

SG.extend(react=B.DISPENSERS, containers=B.DISPENSERS)
_HINGE = {(-1, 0, 0): 0, (1, 0, 0): 1, (0, 0, -1): 2, (0, 0, 1): 3}  # the side of the cell (blocks3.WALLS) -> number
_POURS = {B.WATER_BUCKET: B.WATER, B.LAVA_BUCKET: B.LAVA}
_FILLS = {B.WATER: B.WATER_BUCKET, B.LAVA: B.LAVA_BUCKET}


class Machines3Mixin:
    """See the module docstring."""

    def _reset_machines3(self) -> None:
        self.signals.fill = self.comparator_fill

    # --- the comparator's reading -------------------------------------------------------------------------------------

    def comparator_fill(self, pos: tuple) -> int | None:
        """How full the box at ``pos`` is, 0..15 (None: it is no box)."""
        b = self.world.get(*pos)
        if b in B.COMPOSTERS:
            return (0, 5, 10, 15)[b - B.COMPOSTER]
        if b == B.ALEMBIC:
            a = self.alembics.get(pos)
            slots = a.slots if a is not None else [None] * 5
        elif B.FURNACE <= b < B.FURNACE + 8:
            f = self.furnaces.get(pos)
            slots = f.slots if f is not None else [None] * 3
        elif is_chest(b):
            if b == B.OLD_CHEST and pos not in self.chests:
                return 15  # (an old chest not yet opened: full of what it was left with)
            slots = self.chests.get(pos) or [None] * 27
        else:
            return None
        total = sum(s[1] / max(B.max_stack(s[0]), 1) for s in slots if s is not None)
        return 0 if total <= 0 else 1 + int(14 * min(total / max(len(slots), 1), 1.0))

    # --- the dispenser --------------------------------------------------------------------------------------------------

    def machine_event(self, ev: tuple, changes: list) -> None:
        if ev[0] == "power" and self.world.get(*ev[1]) in B.DISPENSERS:
            pos, on = ev[1], bool(ev[2])
            live = self._m2()["live"]
            was = pos in live
            if on:
                live.add(pos)
            else:
                live.discard(pos)
            if on and not was:
                self.dispense(pos, self.world.get(*pos))
            return
        super().machine_event(ev, changes)

    def dispense(self, pos: tuple, b: int) -> None:  # noqa: C901, PLR0912, PLR0915 - one thing after the other
        """A dispenser got a signal: one of the things in it is used (or, if it is nothing it can use, dropped)."""
        slots = self.chest_slots(pos)
        full = [i for i, s in enumerate(slots or ()) if s is not None]
        d = B.FACING[b - B.DISPENSER]
        near = self._near(pos)
        if not full:
            self.sfx.play("click", near * 0.6)
            return
        i = full[int(self.rng.integers(len(full)))]
        s = slots[i]
        item = s[0]
        w = self.world
        front = (pos[0] + d[0], pos[1] + d[1], pos[2] + d[2])
        fb = w.get(*front)
        cx, cy, cz = pos[0] + 0.5 + d[0] * 0.7, pos[1] + 0.5 + d[1] * 0.7, pos[2] + 0.5 + d[2] * 0.7
        open_cell = fb == B.AIR or (B.KIND[fb] == B.K_CROSS and not B.SOLID[fb] and fb not in B.DOORS)
        if item == B.ARROW:
            sh = Shot("arrow", cx, cy, cz, (cx + d[0], cy + d[1], cz + d[2]))
            v = Shot.KINDS["arrow"][2]
            sh.vx, sh.vy, sh.vz, sh.owner = d[0] * v, d[1] * v + 0.03, d[2] * v, -1
            self.shots.append(sh)
            self.sfx.play("bow", near)
            self._dispensed(near)
        elif item == B.SPLASH_POTION:
            sh = Shot("potion", cx, cy, cz, (cx + d[0] * 30, cy + d[1] * 30 + 2.0, cz + d[2] * 30))
            sh.vx, sh.vy, sh.vz = d[0] * 0.5, d[1] * 0.5 + 0.1, d[2] * 0.5
            sh.potion, sh.owner = s[2], -1
            self.shots.append(sh)
            del self.shots[:-120]
            self.sfx.play("bow", near * 0.7)
            self._dispensed(near)
        elif item in _POURS:
            if not (open_cell or ((B.FLUID[fb] or B.LAVAS[fb]) and fb != _POURS[item])) or not w.inside(*front):
                self._drop_one(slots, i, s, cx, cy, cz, d)
                return
            self._set_blocks([(*front, _POURS[item])])
            slots[i] = I.stack(B.BUCKET, 1)
            self.sfx.play("splash", near * 0.6)
            return
        elif item == B.BUCKET:
            if fb not in _FILLS:
                self._drop_one(slots, i, s, cx, cy, cz, d)
                return
            self._set_blocks([(*front, B.AIR)])
            filled = I.stack(_FILLS[fb], 1)
            s[1] -= 1
            if s[1] <= 0:
                slots[i] = filled
            elif not give(slots, filled):
                self._spawn_drop(cx, cy - 0.15, cz, filled, v=(d[0] * 0.2, 0.1, d[2] * 0.2), delay=0.6)
            self.sfx.play("splash", near * 0.6)
            return
        elif item == B.FLINT_STEEL:
            if fb == B.TNT:
                self._set_blocks([(*front, B.AIR)])
                self.falling.append(BlockEntity(front[0] + 0.5, float(front[1]), front[2] + 0.5, B.TNT, fuse=4.0))
                self.sfx.play("fuse", near)
            elif not self.light_fire(front):
                self.sfx.play("click", near * 0.6)
                return
            s[2] += 1  # (worn, not used up)
            if s[2] >= B.max_damage(item):
                slots[i] = None
                self.sfx.play("break_tool", near * 0.6)
            return
        elif item == B.TNT and open_cell:
            self.falling.append(BlockEntity(front[0] + 0.5, float(front[1]), front[2] + 0.5, B.TNT, fuse=4.0))
            self.sfx.play("fuse", near)
        elif item in B.BOATS or item in B.CARTS:
            if not self.place_vehicle(item, front, d):
                self._drop_one(slots, i, s, cx, cy, cz, d)
                return
        elif B.armor_info(item) is not None and self._armour_on(front, s):
            pass
        else:
            self._drop_one(slots, i, s, cx, cy, cz, d)
            return
        s[1] -= 1  # (one of the stack used up)
        if s[1] <= 0:
            slots[i] = None

    def _drop_one(self, slots: list, i: int, s: list, cx: float, cy: float, cz: float, d: tuple) -> None:  # noqa: PLR0913
        """What a dispenser cannot use comes out as a dropper's would."""
        self.sfx.play("click", self._near((int(cx), int(cy), int(cz))))
        self._spawn_drop(cx, cy - 0.15, cz, I.stack(s[0], 1, s[2]), v=(d[0] * 0.22, d[1] * 0.22 + 0.08, d[2] * 0.22),
                         delay=0.6)
        s[1] -= 1
        if s[1] <= 0:
            slots[i] = None

    def _dispensed(self, near: float) -> None:
        if near > 0.3:
            self.award("dispense")

    def _armour_on(self, cell: tuple, s: list) -> bool:
        """A piece of armour put on whoever stands in ``cell`` (the player here; a joined one gets it at their feet)."""
        slot = B.armor_info(s[0])[1]
        box = (cell[0], cell[1], cell[2], cell[0] + 1, cell[1] + 1, cell[2] + 1)

        def inside(pb: tuple) -> bool:
            return pb[0] < box[3] and pb[3] > box[0] and pb[1] < box[4] and pb[4] > box[1] and pb[2] < box[5] and \
                pb[5] > box[2]

        p = self.player
        if p is not None and inside(p.box()) and self.inv.armor[slot] is None:
            self.inv.armor[slot] = I.stack(s[0], 1, s[2])
            self.sfx.play("place_metal", 0.7)
            return True
        for g in (getattr(self, "ghosts", None) or {}).values():  # (online, on the host: a joined player there)
            body = getattr(g, "body", None)
            if body is not None and g.dim == self.dim and not g.away and inside(body.box()):
                self._spawn_drop(body.x, body.y + 0.2, body.z, I.stack(s[0], 1, s[2]))
                return True
        return False

    # --- setting them down, and the use button ---------------------------------------------------------------------

    def place_block(self, pos: tuple, normal: tuple, item: int) -> bool:
        if item in (B.COMPARATOR, B.IRON_DOOR, B.TRAPDOOR, B.IRON_TRAPDOOR):
            return self._place3(pos, tuple(normal), item)
        return super().place_block(pos, normal, item)

    def _place3(self, pos: tuple, normal: tuple, item: int) -> bool:
        from app.arcade.games.blockcraft.play import REPLACEABLE

        w = self.world
        x, y, z = pos if w.get(*pos) in REPLACEABLE else (pos[0] + normal[0], pos[1] + normal[1], pos[2] + normal[2])
        if not w.inside(x, y, z) or w.get(x, y, z) not in REPLACEABLE or B.FLUID[w.get(x, y, z)]:
            return False
        d = self.look_dir()
        if item == B.COMPARATOR:
            if not B.SOLID[w.get(x, y - 1, z)]:
                return False
            k = (0 if d[0] > 0 else 1) if abs(d[0]) >= abs(d[2]) else (2 if d[2] > 0 else 3)
            changes = [(x, y, z, B.COMPARATOR + k)]
            self.award("compare")
        elif item == B.IRON_DOOR:
            if not B.SOLID[w.get(x, y - 1, z)] or w.get(x, y + 1, z) not in REPLACEABLE or \
                    B.FLUID[w.get(x, y + 1, z)] or y + 1 >= w.height:
                return False
            axis = 0 if int(round(self.player.yaw / 90)) % 2 == 0 else 1  # (as a wooden door)
            changes = [(x, y, z, B.IRON_DOOR + axis * 4), (x, y + 1, z, B.IRON_DOOR + axis * 4 + 1)]
        else:  # a trapdoor: hinged on the block clicked, or (on a floor or a ceiling) on the side nearest the player
            side = (-normal[0], -normal[1], -normal[2])
            if normal[1]:
                top = normal[1] < 0
            else:  # on a side: where on it the click went
                t = self.target
                hit = self.eye()[1] + d[1] * t[2] if t is not None and tuple(t[0]) == tuple(pos) else pos[1]
                top = hit - pos[1] >= 0.5
            if side not in _HINGE:
                side = (-1 if d[0] > 0 else 1, 0, 0) if abs(d[0]) >= abs(d[2]) else (0, 0, -1 if d[2] > 0 else 1)
            changes = [(x, y, z, item + _HINGE[side] + (8 if top else 0))]
        p = self.player
        pb = p.box()
        for cx, cy, cz, block in changes:
            if B.SOLID[block] and pb[0] < cx + 1 and pb[3] > cx and pb[1] < cy + 1 and pb[4] > cy and \
                    pb[2] < cz + 1 and pb[5] > cz:
                return False
        self._set_blocks(changes)
        self.sfx.play(f"place_{B.MATERIAL.get(changes[0][3], 'stone')}")
        self.swing = 1.0
        if not self.creative:
            self.inv.take_held(1)
        return True

    def use_special(self, fresh: bool) -> bool:
        held, t = self.inv.held, self.target
        if t is not None and self.target_mob is None and not (Qt.Key.Key_Shift in self.keys and held):
            pos = t[0]
            b = self.world.get(*pos)
            if b in B.COMPARATORS:
                if fresh:  # compare <-> subtract
                    self._set_blocks([(*pos, B.COMPARATOR + ((b - B.COMPARATOR) ^ 4))])
                    self.sfx.play("click", 0.7)
                    self.swing = 1.0
                return True
            if b in B.TRAPDOORS:
                if fresh:  # by hand: it stays as it was set (a signal turns it again when the signal turns)
                    k = (b - B.TRAPDOOR) ^ 4
                    if self.world.set_many([(*pos, B.TRAPDOOR + k)]):
                        self.edit_time = self.world_time
                        self.water.poke(*pos)
                    self.sfx.play("door", 0.7)
                    self.swing = 1.0
                    if k & 4:
                        self.award("trapdoor")
                return True
        if held is not None and held[0] == B.BUCKET and fresh and self.target_mob is None:
            hit = self.world.raycast(self.eye(), self.look_dir(), 8.0, liquids=True)
            if hit is not None and self.world.get(*hit[0]) == B.LAVA:  # lava up into the bucket (water: play.py)
                self._set_blocks([(*hit[0], B.AIR)])
                if not self.creative:
                    self.inv.take_held(1)
                    if self.inv.add(B.LAVA_BUCKET, 1):
                        self._spawn_drop(self.player.x, self.player.y + 1.0, self.player.z, I.stack(B.LAVA_BUCKET, 1))
                self.sfx.play("splash", 0.6)
                self.swing = 1.0
                return True
        if held is not None and held[0] == B.LAVA_BUCKET and self.target_mob is None:
            if fresh and t is not None:
                from app.arcade.games.blockcraft.play import SOFT

                w = self.world
                pos, normal, _ = t
                x, y, z = pos if SOFT[w.get(*pos)] else (pos[0] + normal[0], pos[1] + normal[1], pos[2] + normal[2])
                there = w.get(x, y, z)
                if w.inside(x, y, z) and (SOFT[there] or B.FLUID[there] or B.LAVAS[there] and there != B.LAVA):
                    self._set_blocks([(x, y, z, B.LAVA)])
                    if not self.creative:
                        self.inv.slots[self.inv.selected] = I.stack(B.BUCKET, 1)
                    self.sfx.play("splash", 0.6)
                    self.swing = 1.0
            return True
        return super().use_special(fresh)

    def break_block(self, x: int, y: int, z: int) -> None:
        """An iron door goes as one (and drops as one, whichever half was struck)."""
        w = self.world
        b = w.get(x, y, z)
        if b in B.IRON_DOORS:
            top = (b - B.IRON_DOOR) & 1
            oy = y - 1 if top else y + 1
            if w.get(x, oy, z) in B.IRON_DOORS:
                if top:
                    self._set_blocks([(x, y, z, B.AIR)])
                    super().break_block(x, oy, z)
                    return
                self._set_blocks([(x, oy, z, B.AIR)])
        super().break_block(x, y, z)


__all__ = ["Machines3Mixin"]
