"""Water that moves things: running water carries the player, creatures, dropped items and boats along (``flow``;
running lava does too, more weakly), a swimmer leaves a wake and a diver a trail of bubbles, and everything sounds
dull with the ears under water.

(The swimming itself is in entities.py ``Player.tick``; the breath and the drowning in play.py.)"""

from __future__ import annotations

import math

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import entities as E

_SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
_KIND = [int(v) for v in B.FLUID_OF]  # -1 none, 0 water, 1 lava (fluids.py)
_AMOUNT = [int(v) for v in B.AMOUNT]
_OPEN = [bool(v) for v in (B.KIND == B.K_CROSS) & ~B.WATERY]  # (what a fluid runs over the edge through)
_OPEN[B.AIR] = True
PUSH_PLAYER, PUSH_MOB, PUSH_ITEM = 0.014, 0.012, 0.02  # blocks a tick, each tick, in a full current
LAVA_PUSH = 0.35  # running lava pushes this much as hard as water
MUFFLE = 0.35  # how loud the world is with the ears under water


def flow(get, x: int, y: int, z: int) -> tuple[float, float]:  # noqa: ANN001 - World.get
    """Which way the water (or lava) in a cell runs: a unit (dx, dz), or (0, 0) where it is still and out of it."""
    b = get(x, y, z)
    k = _KIND[b]
    if k < 0:
        return 0.0, 0.0
    here = _AMOUNT[b]
    fx = fz = 0.0
    for dx, dz in _SIDES:
        n = get(x + dx, y, z + dz)
        if _KIND[n] == k:
            d = here - _AMOUNT[n]
        elif _OPEN[n] and here < 8:  # it runs out over an edge
            d = here
        else:
            continue
        fx += dx * d
        fz += dz * d
    size = math.hypot(fx, fz)
    return (fx / size, fz / size) if size > 0.01 else (0.0, 0.0)


class WaterMixin:
    """Mixed into the game by phase2.py."""

    _ears_under = False

    def game_tick(self) -> None:
        p, w = self.player, self.world
        if w is not None and p is not None and (p.in_water or p.in_lava) and not p.flying and self.riding is None:
            fx, fz = flow(w.get, math.floor(p.x), math.floor(p.y + 0.3), math.floor(p.z))
            if fx or fz:  # (before the body's own tick, so that its walls stop the push)
                push = PUSH_PLAYER if p.in_water else PUSH_PLAYER * LAVA_PUSH
                p.vx += fx * push
                p.vz += fz * push
        super().game_tick()
        if w is None or p is None:
            return
        eye = self.eye()
        under = bool(B.WATERY[w.get(math.floor(eye[0]), math.floor(eye[1]), math.floor(eye[2]))])
        if under != self._ears_under:
            self._ears_under = under
            self.sfx.muffle = MUFFLE if under else 1.0
        t = self.tick_count
        if under and t % 24 == 5 and not self.creative:  # breath going up
            self.particles.puff(eye[0], eye[1] + 0.15, eye[2], (210, 230, 255), 3, 0.03)
        elif p.in_water and not under and t % 4 == 0 and math.hypot(p.x - p.px, p.z - p.pz) > 0.06:
            self.particles.puff(p.px, eye[1] - 0.35, p.pz, (225, 238, 255), 2, 0.03)  # a wake behind a swimmer

    def more_tick(self) -> None:
        super().more_tick()
        if self.tick_count % 2:
            return
        get, floor = self.world.get, math.floor
        things = E.THINGS
        for m in self.mobs:
            if (m.in_water or m.in_lava) and not m.dead and not m.ridden and m.kind not in E.SWIMMERS and \
                    m.kind not in things:
                fx, fz = flow(get, floor(m.x), floor(m.y + 0.3), floor(m.z))
                push = PUSH_MOB * 2 * (1.0 if m.in_water else LAVA_PUSH)
                m.vx += fx * push
                m.vz += fz * push
        for d in self.drops:
            if d.in_water:
                fx, fz = flow(get, floor(d.x), floor(d.y + 0.1), floor(d.z))
                d.vx += fx * PUSH_ITEM * 2
                d.vz += fz * PUSH_ITEM * 2


__all__ = ["WaterMixin", "flow"]
