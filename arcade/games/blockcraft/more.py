"""Machines and portals of a BlockCraft world (mixed into the game widget beside extras.py).

* **Machines**: what the game does around signals.py: pistons, observers and repeaters are placed the way the player
  looks, pressure plates feel who stands on them, what a piston pushes takes the player, the creatures and the
  dropped things in its way along, a moved chest keeps what it holds. Everything a machine *is* stands in the world
  as blocks; what it is about to do (signals.py: its queue, its timers, the delays of its repeaters) is saved with
  the realm under ``sig`` / ``sig_deep`` / ``sig_isles``.
* **Portals**: a standing ring of the right stone, lit with the right thing, fills with a glowing pane; stand in it a
  few seconds and it carries the player to its realm (or home from there). Where portals are is kept in the world's
  record under ``portals`` (a list for each realm), so that two portals close together lead to the same far one.

Every change to the world made here goes through ``_set_blocks`` (or, for a machine's own step, ``machine_set``)."""

from __future__ import annotations

import math

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import items as I
from app.arcade.games.blockcraft.entities import TICK, BlockEntity
from app.arcade.games.blockcraft.life import REALM_NAMES, realm_key
from app.arcade.games.blockcraft.signals import PLATE_STEPS

FACED = frozenset({B.PISTON, B.STICKY_PISTON, B.OBSERVER, B.REPEATER, B.DROPPER, B.DISPENSER})  # set the way looked
_PISTON = [(b - B.PISTON) % 6 if b in B.PISTONS or b in B.STICKY_PISTONS else -1 for b in range(B.NB)]
_SIGNALLY = [b in B.SIGNAL_BLOCKS or b in B.MACHINE_BLOCKS for b in range(B.NB)]
_PLATE = [b in B.PLATES for b in range(B.NB)]
_WOOD_PLATE = [b in (B.WOOD_PLATE, B.WOOD_PLATE_ON) for b in range(B.NB)]
# a portal: the stones its ring may be built of, the first of its two pane blocks, what lights it, what to call it
PORTAL_KINDS = {
    "deep": ((B.GLOOMSTONE, B.DEEPSTONE), B.DEEP_PORTAL, B.FLINT_STEEL, "Deep Portal"),
    "isles": ((B.WINDSTONE,), B.SKY_PORTAL, B.FEATHER, "Sky Portal"),
}
_PORTAL_OF = {B.DEEP_PORTAL: "deep", B.DEEP_PORTAL + 1: "deep", B.SKY_PORTAL: "isles", B.SKY_PORTAL + 1: "isles"}
_PORTALISH = [b in B.PORTALS or any(b in k[0] for k in PORTAL_KINDS.values()) for b in range(B.NB)]
PORTAL_TIME = 3.0  # seconds to stand in a portal before it takes the player (creative: one)
PORTAL_SCALE = 4  # one block in another realm is this many in the overworld
PORTAL_NEAR = 48  # a portal within this many blocks of where the player would come out is the one they come out of
PORTAL_MIN, PORTAL_MAX = (2, 3), (6, 6)  # the opening of a ring: (width, height), smallest and largest
SKY_CLEAR = 60.0  # no portal opens nearer than this to the middle of the middle isle (the Sky Wyrm's)
_AROUND = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
_GROWS = frozenset({B.OAK_SAPLING, B.WHEAT, B.WHEAT + 1, B.WHEAT + 2})


class MoreMixin:
    """See the module docstring."""

    def _reset_more(self) -> None:
        self.portal_time = 0.0  # seconds stood in a portal
        self.portal_hold = True  # just arrived: the player has to step out of a portal before one takes them again
        self.portal_goal: tuple | None = None  # on the way through a portal: (kind, x, z, the far portal or None)
        self.heartseeds: dict[tuple, float] = {}  # a planted Heartseed -> seconds until the Thornwarden rises
        self._reset_foes()

    def _store_more(self, r: dict) -> None:
        r[realm_key("sig", self.dim)] = self.signals.to_json()
        self._store_foes(r)

    def _load_more(self, r: dict) -> None:
        self.signals.load(r.get(realm_key("sig", self.dim)))
        self.signals.height = self.world.height
        self._load_foes(r)

    def more_tick(self) -> None:
        self._portal_tick()
        if self.heartseeds:
            self._heartseed_tick()
        self.foes_tick()

    # --- machines ---------------------------------------------------------------------------------------------

    def faced_block(self, item: int) -> int:
        """A piston, an observer or a repeater as it stands when the player sets it down: turned the way they look."""
        d = self.look_dir()
        if item == B.REPEATER:
            return item + ((0 if d[0] > 0 else 1) if abs(d[0]) >= abs(d[2]) else (2 if d[2] > 0 else 3))
        k = max(range(3), key=lambda i: abs(d[i]))
        return item + 2 * k + (0 if d[k] > 0 else 1)

    def container_full(self, pos: tuple) -> bool:
        """Does the chest or furnace here hold anything (a piston leaves it where it is, then)?"""
        b = self.world.get(*pos)
        if b == B.OLD_CHEST:
            return True
        box = self.chests.get(pos)
        f = self.furnaces.get(pos)
        return bool(box and any(s is not None for s in box)) or bool(f is not None and any(s is not None for s in f.slots))

    def machine_break(self, x: int, y: int, z: int, b: int, changes: list) -> int:
        """A machine block is being broken: a piston and its arm go as one. Gives the block that was broken."""
        get = self.world.get
        f = _PISTON[b]
        if f >= 0:
            d = B.FACING[f]
            if get(x + d[0], y + d[1], z + d[2]) == B.PISTON_HEAD + f:
                changes.append((x + d[0], y + d[1], z + d[2], B.AIR))
        elif b in B.PISTON_HEADS:
            f = b - B.PISTON_HEAD
            d = B.FACING[f]
            base = get(x - d[0], y - d[1], z - d[2])
            if _PISTON[base] == f:
                changes.append((x - d[0], y - d[1], z - d[2], B.AIR))
                return base
        elif b in B.REPEATERS:
            self.signals.delays.pop((x, y, z), None)
            self.signals.timers.pop((x, y, z), None)
        return b

    def machine_set(self, changes: list) -> None:
        """Set the blocks a step of the machines changed (the signals were told by the step itself)."""
        w = self.world
        get = w.get
        olds = [get(c[0], c[1], c[2]) for c in changes]
        w.set_many(changes, late=True)  # (the light and the meshes follow over the next frames: world.py)
        poke = self.water.poke
        for c, old in zip(changes, olds, strict=True):
            if not (_SIGNALLY[old] and _SIGNALLY[c[3]]):  # a block came or went (not a lamp lighting): water may run
                poke(c[0], c[1], c[2])
        self.blocks_changed(changes, olds)

    def plates_tick(self) -> None:
        """Who stands on a pressure plate: the player and the creatures (on a wooden one, dropped things too)."""
        get = self.world.get
        p = self.player
        fl = math.floor
        if self.health > 0:
            c = (fl(p.x), fl(p.y + 0.01), fl(p.z))
            b = get(*c)
            if _PLATE[b]:
                self._press_plate(c, b)
        for m in self.mobs:
            c = (fl(m.x), fl(m.y + 0.01), fl(m.z))
            b = get(*c)
            if _PLATE[b] and not m.dead:
                self._press_plate(c, b)
        if self.drops and self.tick_count % 4 == 0:
            for d in self.drops:
                c = (fl(d.x), fl(d.y + 0.01), fl(d.z))
                b = get(*c)
                if _WOOD_PLATE[b]:
                    self._press_plate(c, b)

    def _press_plate(self, c: tuple, b: int) -> None:
        if b in (B.PLATE, B.WOOD_PLATE):
            self._set_blocks([(*c, b + 1)])
            self.signals.edge(self.world.get, *c)
            self.sfx.play("click", 0.5)
        self.signals.press(c, PLATE_STEPS)

    def machine_event(self, ev: tuple, changes: list) -> None:
        """Something a step of the machines did (see ``Signals.step``)."""
        kind, pos = ev[0], ev[1]
        if kind == "push":
            self._shove(pos, ev[2])
        elif kind == "moved":
            dst = ev[2]
            if pos in self.chests:
                self.chests[dst] = self.chests.pop(pos)
                if self.chest_pos == pos:
                    self.chest_pos = dst
            if pos in self.furnaces:
                self.furnaces[dst] = self.furnaces.pop(pos)
                if self.furnace_pos == pos:
                    self.furnace_pos = dst
        elif kind == "piston":
            p = self.player
            d = math.dist((p.x, p.y, p.z), pos)
            if d < 24:
                self.sfx.play("piston", max(0.15, 1 - d / 24))
            if ev[2]:
                self.award("piston")
        elif kind == "tnt":
            self.falling.append(BlockEntity(pos[0] + 0.5, float(pos[1]), pos[2] + 0.5, B.TNT, fuse=4.0))
            self.sfx.play("fuse")
        elif kind == "clock":
            self.award("clock")
        elif kind == "slime":
            self.award("slime_push")
        elif kind == "fly":
            self.award("flyer")

    def _shove(self, cells: list, d: tuple) -> None:
        """Blocks moved into ``cells``: whoever stands there is pushed along."""
        cs = set(cells)
        dx, dy, dz = d
        fl = math.floor
        p = self.player
        for body in (p, *self.mobs, *self.drops, *self.falling):
            b = body.box()
            if not any((x, y, z) in cs for x in range(fl(b[0] + 0.01), fl(b[3] - 0.01) + 1)
                       for y in range(fl(b[1] + 0.01), fl(b[4] - 0.01) + 1)
                       for z in range(fl(b[2] + 0.01), fl(b[5] - 0.01) + 1)):
                continue
            body.x += dx
            body.y += dy
            body.z += dz
            if dy > 0:
                body.vy = max(body.vy, 0.0)
                body.fall = 0.0
            if body is p or body in self.mobs:
                self._unbury(body)  # (squeezed against a wall: up and out)

    # --- things in the hand ------------------------------------------------------------------------------------

    def use_more(self, pos: tuple, normal: tuple, b: int, fresh: bool) -> bool:
        """The use button on a repeater, a ring of portal stone, an altar ...: True when that was it."""
        held = self.inv.held
        item = held[0] if held else 0
        if b in B.REPEATERS:
            if fresh:
                n = self.signals.turn_delay(pos)
                self.signals.poke(self.world.get, *pos)
                self.say(f"Repeater delay: {n} step{'s' if n > 1 else ''} ({n / 10:.1f} s)", 2.0)
                self.sfx.play("click", 0.6)
                self.swing = 1.0
            return True
        for kind, (frames, _pane, lighter, _name) in PORTAL_KINDS.items():
            if item == lighter and b in frames:
                if fresh and self.light_portal(kind, (pos[0] + normal[0], pos[1] + normal[1], pos[2] + normal[2])):
                    if not self.creative:
                        if lighter == B.FLINT_STEEL:
                            self.inv.damage_held(1)
                        else:
                            self.inv.take_held(1)
                    self.swing = 1.0
                    return True
                return lighter != B.FLINT_STEEL  # (nothing else to do with a feather)
        if b == B.HEARTSEED:
            if fresh and (pos not in self.heartseeds):
                self.heartseeds[pos] = 4.0
                self.say("The Heartseed stirs...", 3.0)
            return True
        if item == B.WARDEN_BOUGH and b in _GROWS:
            if fresh:
                self._bough(pos, b)
            return True
        return self.use_foes(pos, b, item, fresh)

    def _bough(self, pos: tuple, b: int) -> None:
        """The Warden's Bough: a sapling is a tree at once, a field of wheat is ripe."""
        x, y, z = pos
        changes: list = []
        if b == B.OAK_SAPLING:
            self._grow_tree(x, y, z, changes)
        else:
            get = self.world.get
            changes = [(x + dx, y, z + dz, B.WHEAT + 3) for dx in (-1, 0, 1) for dz in (-1, 0, 1)
                       if get(x + dx, y, z + dz) in (B.WHEAT, B.WHEAT + 1, B.WHEAT + 2)]
        if not changes:
            return
        self._set_blocks(changes)
        self.particles.puff(x + 0.5, y + 0.6, z + 0.5, (120, 230, 110), 14, 0.12)
        self.sfx.play("orb", 0.5)
        self.swing = 1.0
        if not self.creative and self.inv.damage_held(1):
            self.sfx.play("break_tool")

    def _heartseed_tick(self) -> None:
        get = self.world.get
        for pos in list(self.heartseeds):
            if get(*pos) != B.HEARTSEED:
                del self.heartseeds[pos]
                continue
            self.heartseeds[pos] -= TICK
            if self.tick_count % 4 == 0:
                self.particles.puff(pos[0] + 0.5, pos[1] + 0.4, pos[2] + 0.5, (110, 220, 100), 2, 0.05)
            if self.heartseeds[pos] <= 0:
                del self.heartseeds[pos]
                self.rise_warden(pos)

    # --- portals ----------------------------------------------------------------------------------------------

    def blocks_changed(self, changes: list, olds: list) -> None:
        """After blocks were set: a portal whose ring was broken goes out; a planted Heartseed starts to stir."""
        hit = None
        for c, old in zip(changes, olds, strict=True):
            if c[3] == B.HEARTSEED and old != B.HEARTSEED:
                self.heartseeds[(c[0], c[1], c[2])] = 6.0
            elif _PORTALISH[old] and c[3] != old:
                hit = hit or []
                hit.append(c)
        if not hit:
            return
        get = self.world.get
        seen: set = set()
        gone: list = []
        for c in hit:
            for dx, dy, dz in _AROUND:
                n = (c[0] + dx, c[1] + dy, c[2] + dz)
                b = get(*n)
                if b in _PORTAL_OF and n not in seen:
                    pane, sound = self._pane(n, b)
                    seen |= pane
                    if not sound:
                        gone += pane
        if gone:
            cells = set(gone)
            reg = self.record.get("portals")
            if isinstance(reg, dict) and isinstance(reg.get(self.dim), list):
                reg[self.dim] = [e for e in reg[self.dim] if not _entry_in(e, cells)]
            self._set_blocks([(x, y, z, B.AIR) for x, y, z in cells])
            self.sfx.play("dig_glass", 0.8)

    def _pane(self, cell: tuple, b: int) -> tuple[set, bool]:
        """The whole pane of portal that ``cell`` is part of, and whether its ring still holds it."""
        get = self.world.get
        frames = PORTAL_KINDS[_PORTAL_OF[b]][0]
        ux, uz = (1, 0) if b == PORTAL_KINDS[_PORTAL_OF[b]][1] else (0, 1)  # (the first pane block: along x)
        pane, todo, sound = {cell}, [cell], True
        while todo and len(pane) <= 64:
            x, y, z = todo.pop()
            for n in ((x + ux, y, z + uz), (x - ux, y, z - uz), (x, y + 1, z), (x, y - 1, z)):
                nb = get(*n)
                if nb == b:
                    if n not in pane:
                        pane.add(n)
                        todo.append(n)
                elif nb not in frames:
                    sound = False
        return pane, sound

    def portal_shape(self, kind: str, cell: tuple, axis: int) -> tuple | None:
        """The opening of a ring of portal stone around the empty ``cell`` (``axis`` 0: the ring stands along x,
        1: along z): (x, y, z of its lowest corner, width, height), or None when there is no whole ring."""
        get = self.world.get
        frames = PORTAL_KINDS[kind][0]
        ux, uz = (1, 0) if axis == 0 else (0, 1)
        x, y, z = cell
        if get(x, y, z) != B.AIR:
            return None
        for _ in range(PORTAL_MAX[1]):
            if get(x, y - 1, z) != B.AIR:
                break
            y -= 1
        for _ in range(PORTAL_MAX[0]):
            if get(x - ux, y, z - uz) != B.AIR:
                break
            x, z = x - ux, z - uz
        wide = next((i for i in range(PORTAL_MAX[0] + 1) if get(x + i * ux, y, z + i * uz) != B.AIR), 99)
        high = next((j for j in range(PORTAL_MAX[1] + 1) if get(x, y + j, z) != B.AIR), 99)
        if not (PORTAL_MIN[0] <= wide <= PORTAL_MAX[0] and PORTAL_MIN[1] <= high <= PORTAL_MAX[1]):
            return None
        for i in range(wide):
            cx, cz = x + i * ux, z + i * uz
            if get(cx, y - 1, cz) not in frames or get(cx, y + high, cz) not in frames or \
                    any(get(cx, y + j, cz) != B.AIR for j in range(high)):
                return None
        for j in range(high):
            if get(x - ux, y + j, z - uz) not in frames or get(x + wide * ux, y + j, z + wide * uz) not in frames:
                return None
        return x, y, z, wide, high

    def light_portal(self, kind: str, cell: tuple) -> bool:
        """Light the ring of portal stone around ``cell``: True when there was one."""
        for axis in (0, 1):
            shape = self.portal_shape(kind, cell, axis)
            if shape is None:
                continue
            x, y, z, wide, high = shape
            ux, uz = (1, 0) if axis == 0 else (0, 1)
            pane = PORTAL_KINDS[kind][1] + axis
            self._set_blocks([(x + i * ux, y + j, z + i * uz, pane) for i in range(wide) for j in range(high)])
            self._register_portal(kind, x, y, z, axis)
            self.portal_hold = True
            self.sfx.play("portal_light")
            self.say(f"The {PORTAL_KINDS[kind][3]} wakes. Stand in it to pass through.", 5.0)
            self.award(f"portal_{kind}")
            return True
        return False

    def _register_portal(self, kind: str, x: int, y: int, z: int, axis: int) -> None:
        reg = self.record.get("portals")
        if not isinstance(reg, dict):
            reg = self.record["portals"] = {}
        here = reg.get(self.dim)
        if not isinstance(here, list):
            here = reg[self.dim] = []
        here.append([int(x), int(y), int(z), int(axis), kind])
        del here[:-64]

    def _portal_tick(self) -> None:
        p = self.player
        get = self.world.get
        x, z = math.floor(p.x), math.floor(p.z)
        b = get(x, math.floor(p.y + 0.2), z)
        if b not in _PORTAL_OF:
            b = get(x, math.floor(p.y + 1.2), z)
        if b not in _PORTAL_OF or self.health <= 0:
            self.portal_hold = False
            self.portal_time = max(0.0, self.portal_time - 3 * TICK)
            return
        if self.portal_hold:
            return
        if self.portal_time == 0.0:
            self.sfx.play("portal")
        self.portal_kind = _PORTAL_OF[b]
        self.portal_time += TICK
        if self.portal_time >= (1.0 if self.creative else PORTAL_TIME):
            self.portal_travel(_PORTAL_OF[b])

    def portal_travel(self, kind: str) -> None:
        """Through a portal of ``kind``: to its realm, or home from there, coming out of the portal that stands
        nearest to the matching place (one is built when there is none)."""
        p = self.player
        dest, gx, gz, far = self.portal_route(kind)
        self.sfx.play("portal_travel")
        self.travel(dest)
        self.portal_goal = (kind, gx, gz, far)
        p.x, p.z = gx, gz
        self.gen_at = (gx, gz)

    def portal_route(self, kind: str) -> tuple:
        """Where a portal of ``kind`` leads from where the player stands: (realm, x, z, the far portal's entry in
        the register or None)."""
        p = self.player
        src = self.dim
        dest = "over" if src == kind else kind
        k = (1 / PORTAL_SCALE if src == "over" else 1.0) * (PORTAL_SCALE if dest == "over" else 1.0)
        tx, tz = p.x * k, p.z * k
        if dest == "isles" and math.hypot(tx, tz) < SKY_CLEAR:  # not into the Sky Wyrm's own isle
            r = math.hypot(tx, tz)
            tx, tz = (SKY_CLEAR, 0.0) if r < 1 else (tx / r * SKY_CLEAR, tz / r * SKY_CLEAR)
        reach = PORTAL_NEAR * (PORTAL_SCALE if dest == "over" else 1)
        if dest == "over" and kind == "isles":  # (the push away from the wyrm's isle is undone on the way home)
            reach += SKY_CLEAR * PORTAL_SCALE
        far = None
        reg = self.record.get("portals")
        here = reg.get(dest) if isinstance(reg, dict) else None
        for e in here if isinstance(here, list) else []:
            if not (isinstance(e, list) and len(e) == 5 and all(type(v) is int for v in e[:4])):
                continue  # (a save somebody edited)
            d = math.hypot(e[0] - tx, e[2] - tz)
            if e[4] == kind and d <= reach and (far is None or d < far[0]):
                far = (d, e)
        gx, gz = (far[1][0] + 0.5, far[1][2] + 0.5) if far else (tx, tz)
        return dest, gx, gz, far[1] if far else None

    def portal_landing(self) -> tuple | None:
        """The realm stands (``_arrive``): where the player comes out of the portal they went through (None: they
        did not come through one)."""
        goal, self.portal_goal = self.portal_goal, None
        if goal is None:
            return None
        kind, gx, gz, far = goal
        get = self.world.get
        pane = PORTAL_KINDS[kind][1]
        if far is not None:
            x, y, z, axis = (int(v) for v in far[:4])
            if get(x, y, z) == pane + axis:
                return (x + 1.0, float(y), z + 0.5) if axis == 0 else (x + 0.5, float(y), z + 1.0)
            reg = self.record["portals"][self.dim]  # it was broken while the player was away
            reg[:] = [e for e in reg if e is not far]
        x, y, z = self._portal_site(math.floor(gx), math.floor(gz))
        self.build_portal(kind, x, y, z)
        return x + 1.0, float(y), z + 0.5

    def _portal_site(self, x: int, z: int) -> tuple[int, int, int]:
        """Where a new portal may stand near (x, z): the lowest corner of its opening."""
        w = self.world
        if self.dim == "deep":
            return self._landing(x, z)
        rough = (*I.LOGS, B.ICE)
        near = ((0, 0), (4, 0), (-4, 0), (0, 4), (0, -4), (4, 4), (-4, -4), (8, 0), (0, 8), (-8, 0), (0, -8))
        if self.dim == "isles":
            from app.arcade.games.blockcraft.realms import ISLE_TOP

            for dx, dz in near:  # (stage 4) on an isle's ground near by, not on a tree's crown
                top = w.top_y(x + dx, z + dz)
                b = w.get(x + dx, top, z + dz)
                if top > 8 and b not in rough and B.KIND[b] == B.K_OPAQUE:
                    return x + dx, top + 1, z + dz
            top = w.top_y(x, z)
            return x, (top + 1 if top > 8 else ISLE_TOP + 1), z
        best = None
        for dx, dz in near:
            top = w.top_y(x + dx, z + dz)
            if top < 1:
                continue
            spot = (x + dx, max(top + 1, w.sea + 1), z + dz)
            if best is None:
                best = spot
            b = w.get(x + dx, top, z + dz)
            if b not in rough and B.KIND[b] == B.K_OPAQUE and top >= w.sea:
                return spot
        return best or (x, w.sea + 1, z)

    def build_portal(self, kind: str, x: int, y: int, z: int) -> None:
        """A lit portal of ``kind`` with its opening (two wide, three high, along x) at (x, y, z), a floor under it
        and room to step out on both sides."""
        get = self.world.get
        frames, pane, _lighter, _name = PORTAL_KINDS[kind]
        ring = frames[0]
        changes = []
        for dx in range(-1, 3):
            for dz in (-1, 0, 1):
                if dz == 0 or not B.SOLID[get(x + dx, y - 1, z + dz)]:
                    changes.append((x + dx, y - 1, z + dz, ring))
                for k in range(4):
                    here = get(x + dx, y + k, z + dz)
                    if dz == 0:
                        changes.append((x + dx, y + k, z, ring if dx in (-1, 2) or k == 3 else pane))
                    elif k < 3 and here != B.AIR:
                        changes.append((x + dx, y + k, z + dz, B.AIR))
        self._set_blocks(changes)
        self._register_portal(kind, x, y, z, 0)

    def portal_swirl(self) -> float:
        """0..1: how far the portal the player stands in has taken hold (the screen swims by so much)."""
        return min(1.0, self.portal_time / (1.0 if self.creative else PORTAL_TIME))

    def paint_swirl(self, p, w: int, h: int) -> None:  # noqa: ANN001 - a QPainter over the 3D view
        """The portal taking hold: its colour over the view, and rings turning in towards the middle."""
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QColor, QPen

        s = self.portal_swirl()
        r, g, b = (255, 120, 40) if getattr(self, "portal_kind", "deep") == "deep" else (150, 220, 255)
        p.fillRect(self.rect(), QColor(r, g, b, int(150 * s)))
        p.save()
        p.translate(w / 2, h / 2)
        t = self.tick_count * 0.09
        for k in range(7):
            f = ((k / 7 + t * 0.12) % 1.0)  # 1 at the rim, 0 in the middle
            p.rotate(28 + t * 9)
            p.setPen(QPen(QColor(min(255, r + 70), min(255, g + 70), min(255, b + 120), int(210 * s * f)), 2 + 5 * f))
            rad = f * max(w, h) * 0.6
            p.drawEllipse(QPointF(0, 0), rad, rad * 0.72)
        p.restore()


def _entry_in(e, cells: set) -> bool:  # noqa: ANN001 - a saved portal
    try:
        return (int(e[0]), int(e[1]), int(e[2])) in cells
    except (TypeError, ValueError, IndexError):
        return True


__all__ = ["FACED", "PORTAL_KINDS", "REALM_NAMES", "MoreMixin"]
