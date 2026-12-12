"""The scenery of BREACH POINT's maps as low-poly meshes (original designs): landmarks and dressing with no weight in
the match. They stand on what is already solid in the map, so what you see is what stops a bullet.

    blender -b --factory-startup --python props.py -- <out folder> [<preview folder>]

A prop stands on its origin, x right, y up, +z its front (a wall-hung thing has the wall's face at z = 0.4, because the
map names the middle of the wall's cell... less 0.1). Colours are baked; GLOW surfaces shine."""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import GLASS, GLOW, MATTE, METAL, Model, args  # noqa: E402

OUT, PREVIEW = args()
WHITE, PLASTER, BLUE, RED = (0.93, 0.92, 0.88), (0.86, 0.83, 0.76), (0.2, 0.42, 0.62), (0.72, 0.22, 0.18)
DARK, STEEL, RUST, WOOD, WOOD2 = (0.15, 0.16, 0.19), (0.42, 0.44, 0.48), (0.5, 0.3, 0.2), (0.45, 0.3, 0.18), (0.3, 0.2, 0.13)
LEAF, LEAF2, SNOW, ROPE, BRASS = (0.22, 0.42, 0.2), (0.3, 0.52, 0.24), (0.9, 0.93, 0.97), (0.55, 0.47, 0.33), (0.8, 0.62, 0.25)
WARM, PINK, CYAN, AMBER = (1.0, 0.82, 0.5), (1.0, 0.3, 0.6), (0.3, 0.9, 1.0), (1.0, 0.65, 0.2)


Model.skin = {MATTE: "paint", METAL: "metal", WOOD: "wood", WOOD2: "wood", LEAF: "leaf", LEAF2: "leaf", SNOW: "",
              ROPE: "weave", PLASTER: "stone", WHITE: "paint", RUST: "metal",
              (0.5, 0.42, 0.32): "bark", (0.3, 0.22, 0.16): "bark", (0.3, 0.22, 0.17): "bark", (0.4, 0.28, 0.15): "bark",
              (0.13, 0.3, 0.22): "leaf", (0.2, 0.36, 0.25): "leaf", (0.25, 0.42, 0.26): "leaf", (0.23, 0.4, 0.27): "leaf"}


def save(m: Model, reach: float = 0.0) -> None:
    m.save(OUT, PREVIEW, ao_reach=reach)


def lighthouse() -> None:
    """The top of Saltwind's light: a gallery, a glazed lantern room with its lamp, a cap. It stands on the tower."""
    m = Model("lighthouse")
    m.lathe([(2.3, -0.5), (2.7, -0.2), (2.7, 0.0), (0.0, 0.0)], col=WHITE, seg=16)  # the corbel
    m.cyl(2.75, 0.12, at=(0, 0.06, 0), axis="y", col=(0.3, 0.3, 0.33), seg=16)
    for i in range(16):
        a = i * math.tau / 16
        m.bar((math.cos(a) * 2.6, 0.1, math.sin(a) * 2.6), (math.cos(a) * 2.6, 1.0, math.sin(a) * 2.6), 0.03, col=DARK)
    m.lathe([(2.63, 0.96), (2.63, 1.02)], col=DARK, seg=16)
    m.lathe([(2.63, 0.5), (2.63, 0.54)], col=DARK, seg=16)
    m.cyl(1.55, 0.7, at=(0, 0.45, 0), axis="y", col=RED, seg=12)
    m.cyl(1.45, 1.7, at=(0, 1.65, 0), axis="y", col=(0.75, 0.9, 0.95), seg=12, kind=GLASS)
    for i in range(12):
        a = i * math.tau / 12
        m.bar((math.cos(a) * 1.5, 0.8, math.sin(a) * 1.5), (math.cos(a) * 1.5, 2.5, math.sin(a) * 1.5), 0.045, col=DARK)
    m.cyl(0.5, 1.1, at=(0, 1.6, 0), axis="y", col=(1.0, 0.92, 0.6), seg=10, kind=GLOW)
    m.lathe([(1.75, 2.5), (1.7, 2.62), (0.9, 3.3), (0.25, 3.6), (0.0, 3.62)], col=RED, seg=12)
    m.cyl(0.14, 0.5, at=(0, 3.8, 0), axis="y", col=DARK, seg=8)
    m.sph(0.2, at=(0, 4.1, 0), col=BRASS, seg=8, rings=6, kind=METAL)
    for y in (-3.2, -6.4):  # bands round the tower would be the map's; these are its two window hoods
        m.box(0.9, 0.12, 0.5, at=(0, y, 2.1), col=BLUE, bev=0.03)
        m.box(0.7, 0.9, 0.06, at=(0, y - 0.55, 2.02), col=(0.2, 0.26, 0.32), bev=0.0, kind=GLASS)
    save(m, 1.2)


def bell() -> None:
    """The bell frame on Saltwind's arch."""
    m = Model("bell")
    for sx in (-1, 1):
        m.box(0.4, 2.0, 0.4, at=(sx * 1.2, 1.0, 0), col=PLASTER, bev=0.05)
        m.box(0.5, 0.14, 0.5, at=(sx * 1.2, 2.05, 0), col=WHITE, bev=0.03)
    m.prof([(-0.3, 2.1), (0.3, 2.1), (0.0, 2.8)], 3.0, col=WHITE, bev=0.04)
    m.prof([(-0.4, 2.1), (-0.32, 2.05), (0.0, 2.84), (0.0, 2.95)], 3.2, col=BLUE, bev=0.02)
    m.prof([(0.4, 2.1), (0.0, 2.95), (0.0, 2.84), (0.32, 2.05)], 3.2, col=BLUE, bev=0.02)
    m.bar((-1.1, 1.85, 0), (1.1, 1.85, 0), 0.06, col=WOOD2)
    m.lathe([(0.0, 1.75), (0.16, 1.72), (0.3, 1.4), (0.36, 1.05), (0.46, 0.92), (0.44, 0.88), (0.0, 0.9)], col=BRASS,
            seg=12, kind=METAL)
    m.sph(0.08, at=(0, 0.8, 0), col=DARK, seg=6, rings=4)
    m.bar((0, 0.8, 0), (0.05, 0.2, 0.0), 0.015, col=ROPE)
    save(m, 0.6)


def boat() -> None:
    """A fishing skiff hauled out, keel down on its block."""
    m = Model("boat")
    hull = [(-1.6, 0.55), (-1.5, 0.12), (-0.9, 0.0), (0.9, 0.0), (1.7, 0.25), (2.0, 0.62)]
    for sx, w in ((0, 0.9), (-0.52, 0.16), (0.52, 0.16)):
        m.prof(hull if sx == 0 else [(-1.55, 0.6), (-1.45, 0.3), (0.9, 0.3), (1.6, 0.42), (1.85, 0.66)], w, col=WHITE
               if sx == 0 else BLUE, bev=0.03, at=(sx, 0, 0))
    m.box(1.02, 0.06, 3.3, at=(0, 0.62, 0.1), col=WOOD, bev=0.02)  # the gunwale
    m.box(0.86, 0.05, 2.9, at=(0, 0.6, 0.1), col=(0.2, 0.3, 0.38), bev=0.0)  # inside: dark
    for z in (-0.7, 0.4):
        m.box(0.9, 0.05, 0.22, at=(0, 0.52, z), col=WOOD, bev=0.01)  # thwarts
    m.bar((0.0, 0.5, 1.2), (0.0, 1.5, 1.2), 0.035, col=WOOD2)
    m.box(0.5, 0.3, 0.6, at=(0.0, 0.7, -1.1), col=RED, bev=0.05)  # a crate of nets
    m.bar((-0.55, 0.66, 0.9), (-0.7, 0.3, -1.3), 0.025, col=WOOD)  # an oar
    m.box(0.03, 0.14, 0.4, at=(-0.7, 0.3, -1.4), col=WOOD, bev=0.01)
    save(m, 0.5)


def tree(name: str, kind: str) -> None:
    m = Model(name)
    if kind == "palm":
        pts = [(0.0, 0.0, 0.0), (0.12, 1.3, 0.05), (0.3, 2.6, 0.08), (0.55, 3.8, 0.05), (0.85, 4.7, 0.0)]
        for a, b in zip(pts, pts[1:]):
            m.bar(a, b, 0.13, col=(0.5, 0.42, 0.32), seg=7)
        top = pts[-1]
        for i in range(8):
            a = i * math.tau / 8 + 0.3
            d = (math.cos(a), math.sin(a))
            mid = (top[0] + d[0] * 1.0, top[1] + 0.35, top[2] + d[1] * 1.0)
            end = (top[0] + d[0] * 2.1, top[1] - 0.55, top[2] + d[1] * 2.1)
            m.at(*mid, rot=(0, -math.degrees(a), 18)).box(1.3, 0.04, 0.42, col=LEAF2 if i % 2 else LEAF, bev=0.0)
            m.at(*[(mid[k] + end[k]) / 2 + (0.26 if k == 0 else 0) * d[0] + (0.26 if k == 2 else 0) * d[1]
                   for k in range(3)], rot=(0, -math.degrees(a), -32)).box(1.25, 0.04, 0.3, col=LEAF, bev=0.0)
        m.at()
        for i in range(3):
            m.sph(0.14, at=(top[0] + math.cos(i * 2.1) * 0.2, top[1] - 0.2, top[2] + math.sin(i * 2.1) * 0.2),
                  col=(0.4, 0.28, 0.15), seg=6, rings=4)
    elif kind == "pine":
        m.cyl(0.14, 1.4, at=(0, 0.7, 0), axis="y", col=(0.3, 0.22, 0.16), seg=7)
        for i, (r, y, h) in enumerate(((1.5, 0.9, 1.5), (1.15, 1.8, 1.4), (0.8, 2.7, 1.3), (0.45, 3.5, 1.1))):
            m.lathe([(r, y), (r * 0.5, y + h * 0.5), (0.0, y + h)], col=(0.13, 0.3, 0.22), seg=8, smooth=False,
                    rot=(0, i * 20, 0))
            m.lathe([(r * 0.72, y + h * 0.3), (r * 0.3, y + h * 0.72), (0.0, y + h + 0.02)], col=SNOW, seg=8,
                    smooth=False, rot=(0, i * 20, 0), at=(0, 0.03, 0))
    else:  # an old broadleaf: a leaning trunk, three boughs, clouds of leaf with lanterns under
        m.bar((0, 0, 0), (0.15, 1.5, 0.1), 0.26, col=(0.3, 0.22, 0.17), seg=8)
        for i, (dx, dz) in enumerate(((1.2, 0.3), (-0.9, 0.8), (-0.2, -1.2))):
            m.bar((0.15, 1.4, 0.1), (dx, 2.7, dz), 0.13, col=(0.3, 0.22, 0.17), seg=6)
            m.sph(1.25, at=(dx, 3.2, dz), col=(0.2, 0.36, 0.25) if i % 2 else (0.25, 0.42, 0.26), scale=(1.1, 0.75, 1.1),
                  seg=9, rings=6)
            m.bar((dx * 0.8, 2.6, dz * 0.8), (dx * 0.8, 2.1, dz * 0.8), 0.01, col=DARK)
            m.sph(0.16, at=(dx * 0.8, 2.0, dz * 0.8), col=WARM, scale=(1, 1.2, 1), seg=8, rings=6, kind=GLOW)
        m.sph(1.4, at=(0.1, 3.9, 0.0), col=(0.23, 0.4, 0.27), scale=(1.2, 0.8, 1.2), seg=9, rings=6)
    save(m, 0.9)


def barrel() -> None:
    m = Model("barrel")
    m.lathe([(0.0, 0.0), (0.3, 0.0), (0.37, 0.25), (0.39, 0.45), (0.37, 0.65), (0.3, 0.9), (0.0, 0.9)], col=WOOD, seg=12)
    for y in (0.14, 0.76):
        m.lathe([(0.345, y - 0.03), (0.36, y + 0.03)], col=DARK, seg=12)
    m.cyl(0.26, 0.02, at=(0, 0.9, 0), axis="y", col=WOOD2, seg=12)
    m.box(0.5, 0.4, 0.5, at=(0.55, 0.2, 0.2), col=(0.55, 0.45, 0.3), bev=0.03, rot=(0, 20, 0))  # a fish box beside it
    m.box(0.44, 0.04, 0.44, at=(0.55, 0.4, 0.2), col=(0.75, 0.8, 0.85), bev=0.0, rot=(0, 20, 0), kind=METAL)
    save(m, 0.3)


def awning(name: str = "awning", a: tuple = BLUE, b: tuple = WHITE) -> None:
    """A striped shop awning out from a wall (the wall's face at z = 0.4)."""
    m = Model(name)
    n = 6
    for i in range(n):
        x = -1.5 + (i + 0.5) * 3.0 / n
        m.prof([(0.4, 0.0), (0.4, 0.06), (1.7, -0.5), (1.7, -0.56)], 3.0 / n, col=a if i % 2 else b, bev=0.0,
               at=(x, 0, 0))
        m.box(3.0 / n, 0.2, 0.03, at=(x, -0.64, 1.7), col=a if i % 2 else b, bev=0.0)
    for sx in (-1.5, 1.5):
        m.bar((sx, -0.52, 1.68), (sx, -0.9, 0.42), 0.025, col=DARK)
    m.bar((-1.5, -0.52, 1.68), (1.5, -0.52, 1.68), 0.025, col=DARK)
    save(m, 0.5)


def sacks() -> None:
    m = Model("sacks")
    for i, (x, y, z, r) in enumerate(((0, 0.18, 0, 0), (0.55, 0.18, 0.1, 30), (0.25, 0.5, 0.05, 70), (-0.5, 0.18, 0.3, -20),
                                      (-0.2, 0.5, 0.35, 10))):
        m.sph(0.36, at=(x, y, z), col=(0.78, 0.72, 0.58) if i % 2 else (0.7, 0.64, 0.5), scale=(1.0, 0.5, 0.68), seg=8,
              rings=6, rot=(0, r, 0))
    m.box(0.04, 0.9, 0.3, at=(0.8, 0.45, -0.3), col=WOOD, bev=0.01, rot=(0, 0, -12))  # a salt shovel
    save(m, 0.4)


def lamp_post() -> None:
    m = Model("lamp_post")
    m.cyl(0.14, 0.3, at=(0, 0.15, 0), axis="y", col=DARK, seg=8)
    m.cyl(0.06, 3.2, at=(0, 1.75, 0), axis="y", col=DARK, seg=8)
    m.bar((0, 3.3, 0), (0, 3.6, 0.7), 0.045, col=DARK)
    m.lathe([(0.0, 3.62), (0.3, 3.5), (0.34, 3.4), (0.0, 3.42)], col=DARK, seg=8, at=(0, 0, 0.8))
    m.sph(0.17, at=(0, 3.36, 0.8), col=WARM, seg=8, rings=6, kind=GLOW)
    save(m, 0.4)


def sign(name: str, board: tuple, band: tuple) -> None:
    """A painted board on a bracket, square to the wall."""
    m = Model(name)
    m.bar((0, 0.5, 0.4), (0, 0.5, 1.5), 0.03, col=DARK)
    m.bar((0, 0.5, 1.2), (0, 0.9, 0.4), 0.02, col=DARK)
    m.box(0.07, 0.7, 0.95, at=(0, 0.08, 0.98), col=board, bev=0.02)
    m.box(0.085, 0.16, 0.8, at=(0, 0.2, 0.98), col=band, bev=0.01)
    m.box(0.085, 0.2, 0.2, at=(0, -0.1, 0.8), col=band, bev=0.03)
    m.box(0.085, 0.06, 0.4, at=(0, -0.12, 1.12), col=WHITE, bev=0.01)
    save(m, 0.3)


def dish() -> None:
    """Relay Nine's dish on its pedestal mount, tilted at the sky."""
    m = Model("dish")
    m.cyl(0.9, 0.4, at=(0, 0.2, 0), axis="y", col=STEEL, seg=10)
    m.cyl(0.4, 1.8, at=(0, 1.3, 0), axis="y", col=(0.8, 0.82, 0.85), seg=10)
    m.box(1.1, 0.7, 0.9, at=(0, 2.4, 0), col=DARK, bev=0.08)
    m.at(0, 2.9, 0.3, rot=(-52, 0, 0))
    m.lathe([(0.0, 0.0), (1.4, 0.12), (2.6, 0.5), (3.3, 1.0), (3.36, 1.0), (2.6, 0.42), (1.4, 0.04), (0.0, -0.1)],
            col=(0.88, 0.9, 0.93), seg=18)
    for i in range(3):
        a = i * math.tau / 3 + 0.5
        m.bar((math.cos(a) * 3.0, 0.8, math.sin(a) * 3.0), (0, 2.5, 0), 0.05, col=STEEL)
    m.cyl(0.25, 0.5, at=(0, 2.6, 0), axis="y", col=DARK, seg=8)
    m.sph(0.12, at=(0, 2.9, 0), col=(1.0, 0.2, 0.15), seg=6, rings=4, kind=GLOW)
    for i in range(6):
        a = i * math.tau / 6
        m.bar((math.cos(a) * 0.5, -0.05, math.sin(a) * 0.5), (math.cos(a) * 3.2, 0.9, math.sin(a) * 3.2), 0.035,
              col=STEEL)
    m.at()
    save(m, 1.0)


def lattice(m: Model, h: float, w0: float, w1: float, col: tuple, rungs: int) -> None:
    """A four-legged lattice mast from y = 0 to h."""
    for sx in (-1, 1):
        for sz in (-1, 1):
            m.bar((sx * w0, 0, sz * w0), (sx * w1, h, sz * w1), 0.05, col=col, seg=5)
    for i in range(rungs):
        k0, k1 = i / rungs, (i + 1) / rungs
        a, b = w0 + (w1 - w0) * k0, w0 + (w1 - w0) * k1
        y0, y1 = h * k0, h * k1
        for s in (-1, 1):
            m.bar((-a, y0, s * a), (b, y1, s * b), 0.028, col=col, seg=4)
            m.bar((s * a, y0, -a), (s * b, y1, b), 0.028, col=col, seg=4)
            m.bar((-b, y1, s * b), (b, y1, s * b), 0.028, col=col, seg=4)
            m.bar((s * b, y1, -b), (s * b, y1, b), 0.028, col=col, seg=4)


def mast() -> None:
    """The relay mast: red and white lattice, drums and panels, a beacon."""
    m = Model("mast")
    for i in range(4):
        m.at(0, i * 3.5, 0)
        lattice(m, 3.5, 1.5 - i * 0.3, 1.2 - i * 0.3, (0.85, 0.2, 0.16) if i % 2 == 0 else WHITE, 3)
    m.at()
    m.cyl(0.07, 3.0, at=(0, 15.5, 0), axis="y", col=STEEL, seg=6)
    m.sph(0.2, at=(0, 17.1, 0), col=(1.0, 0.2, 0.15), seg=8, rings=6, kind=GLOW)
    for y, a in ((9.0, 0.4), (11.5, 2.6), (12.5, 4.4)):
        m.cyl(0.55, 0.3, at=(math.cos(a) * 1.0, y, math.sin(a) * 1.0), col=WHITE, seg=10, rot=(0, -math.degrees(a) + 90, 0))
    for a in (1.2, 3.3, 5.4):
        m.box(0.3, 1.6, 0.12, at=(math.cos(a) * 0.8, 13.2, math.sin(a) * 0.8), col=(0.8, 0.82, 0.85), bev=0.03,
              rot=(0, -math.degrees(a) + 90, 0))
    m.box(1.6, 0.1, 1.6, at=(0, 7.0, 0), col=STEEL, bev=0.02)  # a platform with a rail
    for sx, sz in ((-0.8, 0), (0.8, 0), (0, -0.8), (0, 0.8)):
        m.bar((sx - sz, 7.6, sz - sx), (sx + sz, 7.6, sz + sx), 0.03, col=DARK)
    save(m, 0.8)


def antenna() -> None:
    m = Model("antenna")
    m.box(0.5, 0.3, 0.5, at=(0, 0.15, 0), col=DARK, bev=0.04)
    m.cyl(0.05, 3.6, at=(0, 2.1, 0), axis="y", col=STEEL, seg=6)
    for y, w in ((2.2, 1.1), (2.7, 0.9), (3.2, 0.7), (3.7, 0.5)):
        m.bar((-w / 2, y, 0), (w / 2, y, 0), 0.02, col=STEEL, seg=4)
    m.bar((0, 0.3, 0), (0.9, 0.0, 0.9), 0.012, col=DARK, seg=4)
    m.bar((0, 0.3, 0), (-0.9, 0.0, 0.6), 0.012, col=DARK, seg=4)
    m.sph(0.07, at=(0, 3.95, 0), col=(1.0, 0.2, 0.15), seg=6, rings=4, kind=GLOW)
    m.cyl(0.3, 0.12, at=(0.35, 1.2, 0), col=WHITE, seg=10, rot=(0, 90, -20))
    save(m, 0.5)


def pylon() -> None:
    """A cable-car pylon head with its sheaves; the cables run off toward the valley."""
    m = Model("pylon")
    lattice(m, 4.0, 0.9, 0.5, (0.3, 0.34, 0.38), 3)
    m.box(4.4, 0.3, 0.5, at=(0, 4.15, 0), col=(0.3, 0.34, 0.38), bev=0.06)
    for sx in (-2.0, 2.0):
        for sz in (-0.5, 0.5):
            m.cyl(0.3, 0.1, at=(sx, 3.85, sz), axis="x", col=DARK, seg=10)
        m.bar((sx, 3.6, -14.0), (sx, 3.55, 0.0), 0.03, col=DARK, seg=4)
        m.bar((sx, 3.55, 0.0), (sx, 3.0, 9.0), 0.03, col=DARK, seg=4)
    m.box(4.5, 0.08, 0.6, at=(0, 4.34, 0), col=SNOW, bev=0.03)
    save(m, 0.6)


def tank() -> None:
    """What sits on a generator: a saddle tank, a stack, a fan cowl."""
    m = Model("tank")
    m.cyl(0.55, 2.0, at=(0, 0.75, -0.3), axis="x", col=(0.75, 0.6, 0.2), seg=12, bev=0.1)
    for sx in (-0.6, 0.6):
        m.box(0.12, 0.5, 1.0, at=(sx, 0.25, -0.3), col=DARK, bev=0.03)
        m.lathe([(0.57, -0.04), (0.57, 0.04)], col=DARK, seg=12, rot=(0, 0, 90), at=(sx, 0.75, -0.3))
    m.cyl(0.16, 1.9, at=(1.0, 0.95, 0.9), axis="y", col=STEEL, seg=8)
    m.lathe([(0.17, 1.9), (0.26, 2.0), (0.0, 2.25)], col=DARK, seg=8, at=(1.0, 0, 0.9))
    m.cyl(0.6, 0.35, at=(-0.5, 0.18, 0.8), axis="y", col=(0.4, 0.44, 0.48), seg=12, bev=0.05)
    m.cyl(0.5, 0.02, at=(-0.5, 0.36, 0.8), axis="y", col=DARK, seg=12)
    m.bar((0.9, 0.75, -0.3), (1.0, 0.75, 0.9), 0.05, col=STEEL)
    m.box(2.6, 0.06, 2.6, at=(0, 0.0, 0.1), col=SNOW, bev=0.0)
    save(m, 0.6)


def tram(name: str, ln: float, h: float) -> None:
    """A street tram, a touch bigger all round than the block it stands for (``ln`` by 2 by ``h``)."""
    m = Model(name)
    w = 1.04
    body = (0.78, 0.25, 0.2)
    m.box(w * 2, 1.15, ln + 0.06, at=(0, 0.95, 0), col=body, bev=0.12)  # the skirt and the waist
    m.box(w * 2 + 0.02, 0.16, ln + 0.08, at=(0, 1.42, 0), col=(0.93, 0.88, 0.75), bev=0.04)
    m.box(w * 2 - 0.06, h - 1.9, ln - 0.1, at=(0, 1.5 + (h - 1.9) / 2, 0), col=(0.9, 0.86, 0.74), bev=0.1)  # the cabin
    m.box(w * 2 + 0.08, 0.3, ln + 0.1, at=(0, h - 0.2, 0), col=(0.3, 0.3, 0.33), bev=0.12, top=(0.8, 0.98))  # the roof
    n = int(ln / 1.5)
    for i in range(n):
        z = -ln / 2 + (i + 0.5) * ln / n
        for sx in (-1, 1):
            m.box(0.03, h - 2.35, ln / n - 0.3, at=(sx * (w - 0.015), 1.62 + (h - 2.35) / 2, z),
                  col=(1.0, 0.85, 0.55) if (i * 7 + int(ln)) % 3 else (0.2, 0.26, 0.32), bev=0.0,
                  kind=GLOW if (i * 7 + int(ln)) % 3 else GLASS)
    for sz in (-1, 1):
        m.box(1.5, h - 2.45, 0.03, at=(0, 1.62 + (h - 2.45) / 2, sz * (ln / 2 - 0.035)), col=(0.2, 0.26, 0.32), bev=0.0,
              kind=GLASS)
        m.box(1.0, 0.2, 0.05, at=(0, h - 0.52, sz * (ln / 2 - 0.02)), col=AMBER, bev=0.02, kind=GLOW)  # the route board
        for sx in (-0.7, 0.7):
            m.cyl(0.13, 0.06, at=(sx, 0.85, sz * (ln / 2 + 0.03)), col=WARM if sz > 0 else (1.0, 0.2, 0.15), seg=8,
                  kind=GLOW)
        m.box(w * 2 + 0.1, 0.22, 0.16, at=(0, 0.42, sz * (ln / 2 + 0.03)), col=DARK, bev=0.05)  # the bumper
    m.box(w * 2 - 0.2, 0.36, ln - 0.6, at=(0, 0.18, 0), col=DARK, bev=0.04)  # the trucks
    m.box(0.5, 0.14, 1.4, at=(0, h + 0.02, 0), col=DARK, bev=0.03)
    m.bar((0, h + 0.05, -0.5), (0, h + 0.75, 0.6), 0.035, col=STEEL)  # the pantograph
    m.bar((0, h + 0.75, 0.6), (0, h + 0.05, 1.3), 0.035, col=STEEL)
    m.bar((-0.6, h + 0.76, 0.6), (0.6, h + 0.76, 0.6), 0.03, col=STEEL)
    for sx in (-1, 1):
        m.box(0.04, 0.08, ln - 0.4, at=(sx * (w + 0.005), 0.72, 0), col=(0.95, 0.8, 0.3), bev=0.0)
    save(m, 0.7)


def pagoda_roof() -> None:
    """The tea pavilion's roof: two tiers of swept eaves on beams, long along z."""
    m = Model("pagoda_roof")
    tile, beam = (0.2, 0.34, 0.33), (0.55, 0.16, 0.13)
    for y, hx, hz, rise in ((0.0, 2.6, 4.1, 0.9), (1.0, 1.6, 2.9, 0.8)):
        m.box(hx * 1.5, 0.2, hz * 1.6, at=(0, y - 0.05, 0), col=beam, bev=0.04)
        m.prof([(-hz, y), (hz, y), (hz * 0.55, y + rise), (-hz * 0.55, y + rise)], hx * 1.1, col=tile, bev=0.03)
        for sx in (-1, 1):
            m.prof([(-hz, y), (hz, y), (hz * 0.55, y + rise * 0.5), (-hz * 0.55, y + rise * 0.5)], hx * 0.5, col=tile,
                   bev=0.03, at=(sx * hx * 0.76, 0, 0), rot=(0, 0, -sx * 16))
        for sx in (-1, 1):
            for sz in (-1, 1):  # the turned-up corners, each with a lantern
                m.bar((sx * hx * 0.85, y + 0.05, sz * hz * 0.9), (sx * (hx + 0.35), y + 0.4, sz * (hz + 0.35)), 0.06,
                      col=beam)
                if y == 0.0:
                    m.bar((sx * (hx + 0.2), y + 0.2, sz * (hz + 0.2)), (sx * (hx + 0.2), y - 0.3, sz * (hz + 0.2)),
                          0.012, col=DARK)
                    m.sph(0.17, at=(sx * (hx + 0.2), y - 0.45, sz * (hz + 0.2)), col=(1.0, 0.45, 0.25),
                          scale=(1, 1.25, 1), seg=8, rings=6, kind=GLOW)
    m.box(0.16, 0.16, 3.4, at=(0, 1.86, 0), col=beam, bev=0.03)
    m.sph(0.2, at=(0, 2.05, 0), col=BRASS, seg=8, rings=6, kind=METAL)
    save(m, 0.9)


def stall() -> None:
    """A market stall, a touch bigger than its 2 by 2 by 2.6 block: a shuttered box, a counter, a lit canopy."""
    m = Model("stall")
    m.box(2.06, 2.62, 2.06, at=(0, 1.31, 0), col=(0.28, 0.3, 0.34), bev=0.03)
    for i in range(8):
        m.box(1.7, 0.05, 0.03, at=(0, 0.5 + i * 0.22, 1.035), col=(0.4, 0.42, 0.46), bev=0.0)  # the shutter
    m.box(2.5, 0.1, 0.5, at=(0, 0.95, 1.25), col=WOOD, bev=0.02)  # the counter
    for sx in (-1.1, 1.1):
        m.box(0.08, 0.95, 0.08, at=(sx, 0.47, 1.44), col=WOOD2, bev=0.01)
    for i, c in enumerate(((0.9, 0.35, 0.2), (0.95, 0.75, 0.25), (0.35, 0.6, 0.3), (0.85, 0.85, 0.8))):
        m.box(0.42, 0.16, 0.34, at=(-0.84 + i * 0.56, 1.08, 1.25), col=c, bev=0.04)  # trays of goods
    n = 5
    for i in range(n):
        x = -1.3 + (i + 0.5) * 2.6 / n
        m.prof([(1.0, 2.7), (1.0, 2.76), (2.0, 2.3), (2.0, 2.24)], 2.6 / n, col=RED if i % 2 else (0.92, 0.9, 0.84),
               bev=0.0, at=(x, 0, 0))
    m.box(1.5, 0.36, 0.06, at=(0, 2.95, 1.04), col=(0.12, 0.12, 0.15), bev=0.02)
    m.box(1.3, 0.2, 0.03, at=(0, 2.95, 1.08), col=AMBER, bev=0.02, kind=GLOW)  # the lit name board
    for sx in (-0.8, 0.0, 0.8):
        m.bar((sx, 2.45, 1.7), (sx, 2.2, 1.7), 0.01, col=DARK)
        m.sph(0.1, at=(sx, 2.1, 1.7), col=WARM, seg=6, rings=4, kind=GLOW)
    m.box(0.5, 0.6, 0.4, at=(-0.7, 2.92, -0.3), col=STEEL, bev=0.04)  # a cooler on the roof
    save(m, 0.5)


def water_tower() -> None:
    m = Model("water_tower")
    for sx in (-1, 1):
        for sz in (-1, 1):
            m.bar((sx * 1.1, 0, sz * 1.1), (sx * 0.9, 2.2, sz * 0.9), 0.07, col=DARK, seg=5)
        m.bar((sx * 1.1, 0.2, -1.1), (sx * 0.9, 2.0, 0.9), 0.03, col=DARK, seg=4)
        m.bar((-1.1, 0.2, sx * 1.1), (0.9, 2.0, sx * 0.9), 0.03, col=DARK, seg=4)
    m.cyl(1.35, 2.2, at=(0, 3.3, 0), axis="y", col=(0.5, 0.36, 0.26), seg=14)
    for y in (2.5, 3.3, 4.1):
        m.lathe([(1.37, y - 0.05), (1.37, y + 0.05)], col=DARK, seg=14)
    m.lathe([(1.5, 4.4), (0.0, 5.2)], col=(0.25, 0.26, 0.3), seg=14)
    m.box(1.6, 0.5, 0.05, at=(0, 3.4, 1.37), col=(0.1, 0.1, 0.12), bev=0.02)
    m.box(1.4, 0.3, 0.03, at=(0, 3.4, 1.4), col=CYAN, bev=0.02, kind=GLOW)
    save(m, 0.7)


def neon(name: str, a: tuple, b: tuple, style: int) -> None:
    """A neon shop sign standing off a wall (its face at z = 0.4)."""
    m = Model(name)
    back = (0.09, 0.09, 0.12)
    if style == 0:  # a tall blade sign
        m.box(0.14, 2.2, 0.7, at=(0, 0.6, 0.85), col=back, bev=0.03)
        for sx in (-1, 1):
            for i in range(4):
                m.box(0.03, 0.34, 0.4, at=(sx * 0.08, 1.4 - i * 0.5, 0.85), col=a if i % 2 == 0 else b, bev=0.04, kind=GLOW)
        m.bar((0, 1.5, 0.4), (0, 1.5, 0.6), 0.03, col=DARK)
        m.bar((0, -0.3, 0.4), (0, -0.3, 0.6), 0.03, col=DARK)
    elif style == 1:  # a wide board with a ring and a bar
        m.box(2.2, 0.9, 0.1, at=(0, 0.5, 0.46), col=back, bev=0.03)
        m.lathe([(0.26, -0.03), (0.34, -0.03), (0.34, 0.03), (0.26, 0.03), (0.26, -0.03)], col=a, seg=12, kind=GLOW,
                rot=(90, 0, 0), at=(-0.7, 0.5, 0.53))
        m.box(1.1, 0.1, 0.04, at=(0.35, 0.62, 0.53), col=b, bev=0.02, kind=GLOW)
        m.box(0.8, 0.1, 0.04, at=(0.2, 0.38, 0.53), col=a, bev=0.02, kind=GLOW)
    else:  # an arrow and three bars
        m.box(1.5, 1.3, 0.1, at=(0, 0.5, 0.46), col=back, bev=0.03)
        m.box(0.9, 0.1, 0.04, at=(0, 0.95, 0.53), col=a, bev=0.02, kind=GLOW)
        m.box(0.42, 0.42, 0.04, at=(0, 0.5, 0.53), col=a, bev=0.0, kind=GLOW, rot=(0, 0, 45))
        for i in range(3):
            m.box(1.2, 0.07, 0.04, at=(0, -0.02 - i * 0.14, 0.53), col=b, bev=0.02, kind=GLOW)
    save(m, 0.4)


def van() -> None:
    """A delivery van, a touch bigger than its 4 by 2 by 2.6 block, nose toward +z."""
    m = Model("van")
    body = (0.82, 0.84, 0.86)
    m.box(2.08, 2.0, 2.9, at=(0, 1.62, -0.6), col=body, bev=0.1)  # the box
    m.prof([(0.85, 0.45), (2.04, 0.45), (2.04, 1.3), (1.75, 1.45), (1.35, 2.3), (0.85, 2.4)], 2.04, col=(0.25, 0.42, 0.6),
           bev=0.08)  # the cab
    m.prof([(1.36, 1.5), (1.72, 1.5), (1.4, 2.22), (1.36, 2.22)], 2.06, col=(0.2, 0.26, 0.32), bev=0.0, kind=GLASS)
    m.box(1.7, 0.62, 0.04, at=(0, 1.86, 1.57), col=(0.2, 0.26, 0.32), bev=0.0, kind=GLASS, rot=(-25, 0, 0))
    m.box(2.0, 0.35, 4.0, at=(0, 0.55, 0), col=(0.14, 0.15, 0.18), bev=0.05)  # the chassis
    for sz in (-1.3, 1.35):
        for sx in (-1, 1):
            m.cyl(0.42, 0.28, at=(sx * 0.92, 0.42, sz), axis="x", col=(0.08, 0.08, 0.09), seg=12, bev=0.05)
            m.cyl(0.2, 0.3, at=(sx * 0.92, 0.42, sz), axis="x", col=STEEL, seg=8)
    for sx in (-0.7, 0.7):
        m.box(0.3, 0.16, 0.04, at=(sx, 0.95, 2.05), col=WARM, bev=0.02, kind=GLOW)
        m.box(0.2, 0.3, 0.04, at=(sx * 1.2, 1.0, -2.06), col=(1.0, 0.2, 0.15), bev=0.02, kind=GLOW)
    m.box(2.1, 0.5, 1.6, at=(0, 1.5, -0.6), col=(0.9, 0.5, 0.2), bev=0.0)  # the livery band
    m.box(1.0, 1.7, 0.03, at=(-0.5, 1.6, -2.06), col=(0.7, 0.72, 0.75), bev=0.02)
    m.box(1.0, 1.7, 0.03, at=(0.52, 1.6, -2.06), col=(0.74, 0.76, 0.79), bev=0.02)
    save(m, 0.5)


def lantern_string() -> None:
    """Twelve metres of line (along z) with paper lanterns, sagging between its ends."""
    m = Model("lantern_string")
    n = 12
    pts = [(0.0, -1.1 * (1 - ((i / n) * 2 - 1) ** 2), -6.0 + 12.0 * i / n) for i in range(n + 1)]
    for a, b in zip(pts, pts[1:]):
        m.bar(a, b, 0.012, col=DARK, seg=3)
    for i, p in enumerate(pts[1:-1]):
        c = ((1.0, 0.35, 0.2), (1.0, 0.75, 0.35), (1.0, 0.5, 0.25))[i % 3]
        m.lathe([(0.0, -0.1), (0.09, -0.12), (0.17, -0.25), (0.17, -0.38), (0.09, -0.5), (0.0, -0.52)], col=c, seg=8,
                kind=GLOW, at=p)
        m.cyl(0.07, 0.03, at=(p[0], p[1] - 0.1, p[2]), axis="y", col=DARK, seg=8)
        m.cyl(0.07, 0.03, at=(p[0], p[1] - 0.52, p[2]), axis="y", col=DARK, seg=8)
    save(m, 0.3)


lighthouse()
bell()
boat()
tree("palm", "palm")
tree("pine", "pine")
tree("tree", "tree")
barrel()
awning("awning", BLUE, WHITE)
awning("awning_b", RED, WHITE)
sacks()
lamp_post()
sign("sign", (0.2, 0.3, 0.42), (0.9, 0.75, 0.3))
sign("sign_b", (0.55, 0.2, 0.16), (0.92, 0.9, 0.84))
dish()
mast()
antenna()
pylon()
tank()
tram("tram", 12.0, 3.2)
tram("tram_short", 10.0, 3.0)
pagoda_roof()
stall()
water_tower()
neon("neon", PINK, CYAN, 0)
neon("neon_b", CYAN, AMBER, 1)
neon("neon_c", AMBER, PINK, 2)
lantern_string()
van()
