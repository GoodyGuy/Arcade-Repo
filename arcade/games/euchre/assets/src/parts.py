"""EUCHRE's character parts (original designs): every face shape, feature, hair style, beard, hat, pair of glasses,
top and extra the character creator offers, as separate modules in one file the game puts together and colours.

    blender -b --factory-startup --python parts.py -- <out folder>

The modules use the players' nine rigid parts and joints (see models.py: ``legs`` round the hips, ``torso`` round the
waist, ``head`` round the top of the neck, the arms hanging from the shoulder, elbow and wrist). Each triangle carries a
colour channel: 0 keeps the colour it was made with (eye whites, buttons, gold); any other channel is coloured by the
game from the character's choices (skin, hair, the top's two colours, ...), the colour made here being a shade
multiplier (1 = the chosen colour). Triangles of kind ``PATTERN`` take the kind of the top's pattern (plain, plaid,
stripes, knit, dots). The file holds the corners of every module one after another and a table of where each starts;
``meta`` keeps what the game needs to fit modules to one another (how far each face's front and sides are)."""

import json
import math
import os
import random
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import CLOTH, GLOSS, HAIR, KNIT, MATTE, METAL, SKIN, Model, args  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

OUT, _PREVIEW = args()
PARTS = ("legs", "torso", "head", "uarm_l", "farm_l", "hand_l", "uarm_r", "farm_r", "hand_r")
SEAT_Y, TABLE_Y = 0.46, 0.76
HIP = (0.0, SEAT_Y + 0.08, -0.03)
UA, FA = 0.27, 0.25
HY = 0.13  # the middle of the head above the top of the neck
ZF = 0.1  # the front of the face
PATTERN = 31  # kind: the top's own pattern, chosen in the game

# colour channels (avatar.py knows them by the same numbers)
FIXED, SKINC, HAIRC, EYEC, TOP, TOP2, LOW, ACC, HAT, LIPS, CHEEK, FRECKLE, LINE, BROW, STUBBLE = range(15)

GOLD = (0.78, 0.6, 0.3)
WHITE = (0.96, 0.95, 0.92)
DARK = (0.05, 0.045, 0.045)

MODS: dict = {}


def mod(name: str) -> Model:
    m = Model(name, PARTS)
    MODS[name] = m
    return m


def put(m: Model, part: str, kind: int, chan: int) -> Model:
    m.on(part, kind)
    m.chan = chan
    return m


def keep(m: Model, start: int, test) -> None:  # noqa: ANN001
    """Drop the triangles made since ``start`` whose middle fails ``test(x, y, z)``."""
    tail = [t for t in m.tris[start:] if test(*[(t[0][i] + t[1][i] + t[2][i]) / 3 for i in range(3)])]
    del m.tris[start:]
    m.tris.extend(tail)


def warp(m: Model, start: int, fn) -> None:  # noqa: ANN001
    """Move the corners made since ``start``: fn((x, y, z)) -> (x, y, z) (the shading normals are kept)."""
    for i in range(start, len(m.tris)):
        t = m.tris[i]
        m.tris[i] = (fn(t[0]), fn(t[1]), fn(t[2]), *t[3:])


def bars(m: Model, pts: list, r: float, col: tuple = (1, 1, 1), r_end: float | None = None, seg: int = 6) -> None:
    """A bent rod through the points (with a ball at each joint)."""
    n = len(pts) - 1
    for i in range(n):
        ra = r + ((r_end if r_end is not None else r) - r) * i / n
        rb = r + ((r_end if r_end is not None else r) - r) * (i + 1) / n
        m.bar(pts[i], pts[i + 1], ra, col=col, r2=rb, seg=seg)
        if i:
            m.sph(ra, at=pts[i], col=col, seg=seg, rings=4)


# --- the faces -------------------------------------------------------------------------------------------------------------

FACES = {  # head ellipsoid (scale x, y, z, raise) and jaw (scale x, y, z, raise, forward)
    "oval": ((0.94, 1.12, 1.0, 0.0), (1.0, 0.8, 1.0, 0.0, 0.0)),
    "round": ((1.03, 1.06, 1.02, 0.0), (1.2, 0.8, 1.02, 0.004, 0.0)),
    "square": ((0.98, 1.08, 1.0, 0.0), None),
    "long": ((0.9, 1.17, 0.98, -0.004), (0.92, 1.0, 0.98, -0.014, -0.002)),
    "heart": ((0.99, 1.1, 1.0, 0.004), (0.74, 0.92, 0.94, -0.006, 0.002)),
}


def face(name: str) -> Model:
    (sx, sy, sz, up), jaw = FACES[name]
    m = put(mod("face." + name), "head", SKIN, SKINC)
    m.sph(0.108, at=(0, HY + up, 0.0), scale=(sx, sy, sz), seg=24, rings=16)
    if jaw is None:  # a square jaw: a rounded block
        m.box(0.15, 0.085, 0.13, at=(0, HY - 0.062, 0.034), bev=0.034, seg=3)
    else:
        jx, jy, jz, jup, jfw = jaw
        m.sph(0.07, at=(0, HY - 0.06 + jup, 0.03 + jfw), scale=(jx, jy, jz), seg=18, rings=12)
    return m


def tree_of(m: Model) -> BVHTree:
    vs = [Vector(q) for t in m.tris for q in t[:3]]
    return BVHTree.FromPolygons(vs, [(k, k + 1, k + 2) for k in range(0, len(vs), 3)])


def surface(tree: BVHTree, x: float, y: float) -> tuple:
    """The front of the face at (x, y): (point, normal)."""
    hit = tree.ray_cast(Vector((x, y, 0.4)), Vector((0, 0, -1)), 1.0)
    if hit[0] is None:
        return (x, y, 0.05), (0.0, 0.0, 1.0)
    n = hit[1] if hit[1].z > 0 else -hit[1]
    return tuple(hit[0]), tuple(n.normalized())


def side(tree: BVHTree, y: float, z: float) -> float:
    hit = tree.ray_cast(Vector((0.4, y, z)), Vector((-1, 0, 0)), 1.0)
    return hit[0].x if hit[0] is not None else 0.1


def on_skin(tree: BVHTree, x: float, y: float, lift: float = 0.0008) -> tuple:
    p, n = surface(tree, x, y)
    return tuple(p[i] + n[i] * lift for i in range(3))


def spot(m: Model, tree: BVHTree, x: float, y: float, r: float, flat: float = 0.4, sy: float = 1.0) -> None:
    """A small round mark lying on the skin at (x, y)."""
    p, n = surface(tree, x, y)
    ax = -math.degrees(math.asin(max(-1.0, min(1.0, n[1]))))
    ay = math.degrees(math.atan2(n[0], n[2]))
    m.sph(r, at=tuple(p[i] + n[i] * r * flat * 0.2 for i in range(3)), scale=(1.0, sy, flat), rot=(ax, ay, 0), seg=8,
          rings=5)


def face_extras(name: str, tree: BVHTree) -> None:
    """The marks that lie on a face's own skin: blush, freckles, age lines, stubble and a short beard."""
    m = put(mod(f"blush.{name}"), "head", SKIN, CHEEK)
    for sx in (-1, 1):
        spot(m, tree, sx * 0.058, HY - 0.026, 0.021, flat=0.35, sy=0.7)
    m = put(mod(f"freckles.{name}"), "head", SKIN, FRECKLE)
    rnd = random.Random(11)
    for _ in range(26):
        sx = rnd.choice((-1, 1))
        x = sx * rnd.uniform(0.012, 0.07)
        y = HY - 0.03 + rnd.uniform(0.0, 0.028) + (0.012 if abs(x) < 0.02 else 0.0)
        spot(m, tree, x, y, rnd.uniform(0.0024, 0.0034), flat=0.3)
    for lots in (False, True):
        m = put(mod(f"age{'2' if lots else '1'}.{name}"), "head", SKIN, LINE)
        for sx in (-1, 1):
            for a in (-0.35, 0.0, 0.35) if lots else (-0.25, 0.2):  # lines at the eyes' outer corners
                x0, y0 = sx * 0.066, HY + 0.006
                pts = [on_skin(tree, x0 + sx * 0.022 * k * math.cos(a), y0 + 0.022 * k * math.sin(a)) for k in (0.0, 0.5, 1.0)]
                bars(m, pts, 0.0011, r_end=0.0006, seg=4)
            if lots:  # from the nose to the corners of the mouth
                pts = [on_skin(tree, sx * (0.024 + 0.012 * k), HY - 0.022 - 0.034 * k) for k in (0.0, 0.33, 0.66, 1.0)]
                bars(m, pts, 0.0014, r_end=0.0008, seg=4)
        for row, yy in enumerate((0.064, 0.077) if lots else (0.07,)):  # the forehead
            pts = [on_skin(tree, x, HY + yy + 0.004 * math.cos(x * 30)) for x in np.linspace(-0.045, 0.045, 7)]
            bars(m, pts, 0.0011, seg=4)
    # stubble and a short beard: shells round the jaw and lower cheeks, the lips left bare
    (sx_, sy_, sz_, up), jaw = FACES[name]
    for tag, grow, chan, kind in (("stubble", 1.022, STUBBLE, SKIN), ("shortbeard", 1.075, HAIRC, HAIR)):
        m = put(mod(f"{tag}.{name}"), "head", kind, chan)
        s0 = len(m.tris)
        m.sph(0.108 * grow, at=(0, HY + up, 0.0), scale=(sx_, sy_, sz_), seg=24, rings=16)
        if jaw is None:
            m.box(0.15 * grow, 0.085 * grow, 0.13 * grow, at=(0, HY - 0.062, 0.034), bev=0.034 * grow, seg=3)
        else:
            jx, jy, jz, jup, jfw = jaw
            m.sph(0.07 * grow, at=(0, HY - 0.06 + jup, 0.03 + jfw), scale=(jx, jy, jz), seg=18, rings=12)
        top = HY - 0.018 if tag == "stubble" else HY - 0.03

        def beard_zone(x, y, z, top=top):  # noqa: ANN001, ANN202
            lips = abs(x) < 0.03 and HY - 0.064 < y < HY - 0.04 and z > 0.05
            nose = abs(x) < 0.016 and y > HY - 0.036
            return y < top and z > -0.045 and not lips and not nose and not (abs(x) > 0.085 and y > HY - 0.06)
        keep(m, s0, beard_zone)


# --- the features ----------------------------------------------------------------------------------------------------------

def eyes() -> None:
    for name in ("round", "almond", "narrow", "wide", "sleepy"):
        m = mod("eyes." + name)
        big = 0.019 if name == "wide" else 0.017
        ws = {"almond": (1.25, 0.82, 0.7), "narrow": (1.15, 0.7, 0.7)}.get(name, (1.0, 1.1, 0.7))
        for sx in (-1, 1):
            x = sx * 0.04
            put(m, "head", GLOSS, FIXED).sph(big, at=(x, HY + 0.008, ZF - 0.006), col=WHITE, scale=ws, seg=12, rings=8)
            ir = 0.0115 if name == "wide" else 0.0105
            put(m, "head", GLOSS, EYEC).sph(ir, at=(x, HY + 0.007, ZF + 0.0035), scale=(1.0, 1.15, 0.55), seg=10,
                                            rings=6)
            put(m, "head", GLOSS, FIXED).sph(0.0048, at=(x, HY + 0.007, ZF + 0.0088), col=DARK, scale=(1.0, 1.1, 0.5),
                                             seg=8, rings=5)
            if name in ("narrow", "sleepy"):  # heavy upper lids
                s0 = len(m.tris)
                put(m, "head", SKIN, SKINC).sph(0.0182, at=(x, HY + 0.011, ZF - 0.0045), scale=(1.18, 0.95, 0.76),
                                               col=(0.97, 0.93, 0.92), seg=12, rings=8)
                cut = HY + (0.012 if name == "narrow" else 0.0075)
                keep(m, s0, lambda x_, y, z, cut=cut: y > cut)
            if name == "almond":
                put(m, "head", MATTE, FIXED).box(0.036, 0.0032, 0.004, at=(x + sx * 0.002, HY + 0.019, ZF + 0.004),
                                                  col=(0.12, 0.08, 0.06), bev=0.001, rot=(0, 0, -sx * 7))


def brows() -> None:
    for name in ("straight", "arched", "thick", "thin", "bushy"):
        m = put(mod("brows." + name), "head", HAIR, BROW)
        for sx in (-1, 1):
            x, y, z = sx * 0.042, HY + 0.038, ZF - 0.004
            if name == "straight":
                m.box(0.034, 0.008, 0.01, at=(x, y, z), bev=0.003, rot=(0, 0, -sx * 3))
            elif name == "thick":
                m.box(0.04, 0.014, 0.012, at=(x, y + 0.001, z), bev=0.005, rot=(0, 0, -sx * 6))
            elif name == "thin":
                m.box(0.032, 0.0045, 0.008, at=(x, y, z), bev=0.0018, rot=(0, 0, -sx * 9))
            elif name == "arched":
                pts = [(sx * (0.024 + 0.034 * k), y - 0.004 + 0.011 * math.sin(math.pi * min(k * 1.25, 1.0)),
                        z - 0.004 * k) for k in (0.0, 0.25, 0.5, 0.75, 1.0)]
                bars(m, pts, 0.0045, r_end=0.0025, seg=6)
            else:
                rnd = random.Random(3)
                for k in range(6):
                    m.sph(0.0075, at=(sx * (0.026 + 0.006 * k), y + rnd.uniform(-0.002, 0.003), z),
                          scale=(1.2, 0.9, 0.8), seg=8, rings=5)


def noses() -> None:
    for name in ("button", "long", "broad", "pointed", "round"):
        m = put(mod("nose." + name), "head", SKIN, SKINC)
        if name == "button":
            m.sph(0.018, at=(0, HY - 0.012, ZF + 0.008), scale=(0.85, 1.0, 1.0), seg=10, rings=6)
        elif name == "long":
            m.bar((0, HY + 0.02, ZF + 0.002), (0, HY - 0.016, ZF + 0.014), 0.008, r2=0.011, seg=10)
            m.sph(0.014, at=(0, HY - 0.02, ZF + 0.012), scale=(1.0, 1.0, 1.0), seg=10, rings=6)
        elif name == "broad":
            m.sph(0.02, at=(0, HY - 0.016, ZF + 0.006), scale=(1.3, 0.85, 0.95), seg=12, rings=7)
            for sx in (-1, 1):
                m.sph(0.01, at=(sx * 0.017, HY - 0.022, ZF + 0.0), seg=8, rings=5)
        elif name == "pointed":
            m.bar((0, HY + 0.02, ZF + 0.0), (0, HY - 0.008, ZF + 0.016), 0.007, r2=0.009, seg=10)
            m.sph(0.011, at=(0, HY - 0.014, ZF + 0.016), scale=(0.9, 1.0, 1.15), seg=10, rings=6)
        else:
            m.sph(0.022, at=(0, HY - 0.014, ZF + 0.004), seg=12, rings=8)


def mouths() -> None:
    for name in ("neutral", "smile", "grin", "small", "full"):
        m = put(mod("mouth." + name), "head", SKIN, LIPS)
        y, z = HY - 0.05, ZF - 0.008
        if name == "neutral":
            m.sph(0.022, at=(0, y, z), scale=(1.0, 0.32, 0.45), seg=12, rings=6)
        elif name == "small":
            m.sph(0.016, at=(0, y, z), scale=(1.0, 0.38, 0.45), seg=12, rings=6)
        elif name == "smile":
            m.sph(0.017, at=(0, y - 0.002, z + 0.001), scale=(1.0, 0.32, 0.45), seg=12, rings=6)
            for sx in (-1, 1):
                m.sph(0.011, at=(sx * 0.018, y + 0.004, z - 0.003), scale=(1.25, 0.42, 0.5), rot=(0, 0, sx * 28),
                      seg=10, rings=5)
        elif name == "grin":
            put(m, "head", MATTE, FIXED).sph(0.021, at=(0, y, z + 0.002), col=(0.3, 0.09, 0.09),
                                             scale=(1.15, 0.5, 0.36), seg=12, rings=6)
            # teeth set back behind the lips and a little off-white, so they read as a grin and not a white bar
            put(m, "head", GLOSS, FIXED).box(0.026, 0.007, 0.004, at=(0, y + 0.003, z + 0.005), col=(0.86, 0.84, 0.78),
                                             bev=0.0015)
            put(m, "head", SKIN, LIPS)
            m.sph(0.022, at=(0, y + 0.009, z + 0.001), scale=(1.1, 0.16, 0.42), seg=12, rings=5)
            m.sph(0.02, at=(0, y - 0.01, z + 0.001), scale=(1.05, 0.2, 0.45), seg=12, rings=5)
        else:
            m.sph(0.022, at=(0, y + 0.004, z + 0.001), scale=(1.0, 0.26, 0.45), seg=12, rings=6)
            m.sph(0.02, at=(0, y - 0.006, z + 0.001), scale=(0.95, 0.36, 0.5), seg=12, rings=6)


def ears() -> None:
    for name, r in (("small", 0.018), ("normal", 0.022), ("large", 0.028)):
        m = put(mod("ears." + name), "head", SKIN, SKINC)
        for sx in (-1, 1):
            m.sph(r, at=(sx * 0.104, HY, -0.005), scale=(0.45, 1.0, 0.75), seg=10, rings=6)


# --- hair ------------------------------------------------------------------------------------------------------------------

def _cap(m: Model, kind: str = "short") -> None:
    if kind == "bun":
        m.lathe([(0.0, 0.124), (0.05, 0.12), (0.09, 0.1), (0.114, 0.062), (0.122, 0.02), (0.12, -0.02)],
                at=(0, HY + 0.002, -0.01), rot=(-34, 0, 0), seg=24)
    elif kind == "combed":
        m.lathe([(0.0, 0.118), (0.06, 0.112), (0.1, 0.085), (0.118, 0.04), (0.12, -0.01), (0.115, -0.05)],
                at=(0, HY - 0.005, -0.02), rot=(-45, 0, 0), seg=24)
    elif kind == "full":
        m.lathe([(0.0, 0.126), (0.06, 0.121), (0.1, 0.097), (0.121, 0.05), (0.125, 0.0), (0.12, -0.035)],
                at=(0, HY + 0.002, -0.01), rot=(-36, 0, 0), seg=24)
    else:
        m.lathe([(0.0, 0.12), (0.06, 0.116), (0.1, 0.09), (0.116, 0.05), (0.118, 0.0), (0.112, -0.03)],
                at=(0, HY + 0.004, -0.012), rot=(-30, 0, 0), seg=22)


def _out(c: tuple, d: Vector, a: float, b: float) -> tuple:
    return (Vector(c) + d * a)[:], (Vector(c) + d * b)[:]


def hair() -> None:
    C = (0.0, HY + 0.01, -0.012)
    m = put(mod("hair.receding"), "head", HAIR, HAIRC)
    s0 = len(m.tris)
    m.lathe([(0.112, -0.035), (0.12, -0.005), (0.121, 0.03), (0.112, 0.06), (0.09, 0.075)], at=(0, HY, -0.012),
            rot=(-24, 0, 0), seg=24)
    keep(m, s0, lambda x, y, z: z < -0.005 or (abs(x) > 0.09 and y < HY + 0.045))

    m = put(mod("hair.short"), "head", HAIR, HAIRC)
    _cap(m)

    m = put(mod("hair.combed"), "head", HAIR, HAIRC)
    _cap(m, "combed")
    m.sph(0.06, at=(0.028, HY + 0.088, 0.06), scale=(1.3, 0.4, 0.62), rot=(0, 0, -12), seg=14, rings=8)
    m.sph(0.05, at=(-0.04, HY + 0.095, 0.035), scale=(1.1, 0.35, 0.8), rot=(0, 0, 10), seg=12, rings=8)

    m = put(mod("hair.messy"), "head", HAIR, HAIRC)
    _cap(m)
    rnd = random.Random(21)
    for _ in range(34):
        a, b = rnd.uniform(0, math.tau), rnd.uniform(0.0, 1.35)
        d = Vector((math.sin(b) * math.cos(a), math.cos(b), math.sin(b) * math.sin(a)))
        if (d.z > 0.45 and d.y < 0.55) or d.y < 0.1:
            continue
        p0, p1 = _out(C, d, 0.09, 0.15 + rnd.uniform(0.0, 0.02))
        m.bar(p0, p1, 0.02, r2=0.003, seg=6)

    m = put(mod("hair.curly"), "head", HAIR, HAIRC)
    _cap(m, "full")
    rnd = random.Random(7)
    for _ in range(48):
        a, b = rnd.uniform(0, math.tau), rnd.uniform(0.0, 1.45)
        x, y, z = math.sin(b) * math.cos(a), math.cos(b), math.sin(b) * math.sin(a)
        if (z > 0.4 and y < 0.75) or y < 0.05:
            continue
        m.sph(0.029, at=(x * 0.118, HY + 0.02 + y * 0.115, -0.015 + z * 0.118), seg=8, rings=6)

    m = put(mod("hair.mohawk"), "head", HAIR, HAIRC)
    for k in range(9):
        a = math.radians(-60 + k * 17)
        d = Vector((0.0, math.cos(a), math.sin(a)))
        p0, p1 = _out((0.0, HY + 0.005, -0.012), d, 0.1, 0.165 + 0.012 * math.sin(k * 0.9))
        m.bar(p0, p1, 0.028, r2=0.004, seg=7)
    m.lathe([(0.0, 0.122), (0.02, 0.121), (0.03, 0.118)], at=(0, HY + 0.004, -0.012), rot=(-30, 0, 0), seg=12)

    for name, rings_ in (("bob", [(0.0, 0.128), (0.06, 0.123), (0.1, 0.1), (0.123, 0.05), (0.128, 0.0), (0.128, -0.06),
                                  (0.122, -0.09), (0.1, -0.1)]),
                         ("long", [(0.0, 0.128), (0.06, 0.123), (0.1, 0.1), (0.123, 0.05), (0.128, 0.0),
                                   (0.13, -0.08), (0.128, -0.16), (0.118, -0.24), (0.1, -0.255)])):
        m = put(mod("hair." + name), "head", HAIR, HAIRC)
        s0 = len(m.tris)
        m.lathe(rings_, at=(0, HY, -0.012), rot=(-10, 0, 0), seg=28)
        if name == "long":
            warp(m, s0, lambda p: (p[0], p[1], p[2] - max(0.0, HY - 0.06 - p[1]) * 0.25))
        keep(m, s0, lambda x, y, z: not (z > 0.02 and y < HY + 0.055) and not (z > -0.03 and y < HY - 0.085))
        m.sph(0.05, at=(0.0, HY + 0.085, 0.07), scale=(1.6, 0.42, 0.62), seg=16, rings=8)  # the fringe

    m = put(mod("hair.ponytail"), "head", HAIR, HAIRC)
    _cap(m, "full")
    m.sph(0.06, at=(0.035, HY + 0.088, 0.062), scale=(1.25, 0.4, 0.55), seg=14, rings=8, rot=(0, 0, -14))
    m.loft([(0.0, 0.035, 0.035), (-0.08, 0.045, 0.04, 0.0, -0.03), (-0.2, 0.035, 0.03, 0.0, -0.05),
            (-0.28, 0.015, 0.015, 0.0, -0.04)], at=(0, HY + 0.12, -0.08), seg=12, rot=(-35, 0, 0))
    put(m, "head", CLOTH, FIXED).ring(0.03, 0.006, at=(0, HY + 0.125, -0.085), col=(0.16, 0.12, 0.12), rot=(-30, 0, 0))

    m = put(mod("hair.bun"), "head", HAIR, HAIRC)
    _cap(m, "bun")
    m.sph(0.052, at=(0, HY + 0.1, -0.075), seg=14, rings=10)
    m.ring(0.03, 0.006, at=(0, HY + 0.12, -0.06), col=(0.85, 0.85, 0.85), rot=(60, 0, 0))

    m = put(mod("hair.braids"), "head", HAIR, HAIRC)
    _cap(m)
    m.box(0.004, 0.004, 0.1, at=(0, HY + 0.123, 0.0), col=(0.6, 0.6, 0.6), bev=0.0015, rot=(-20, 0, 0))  # the parting
    for sx in (-1, 1):
        path = [(sx * 0.098, HY - 0.025, -0.01), (sx * 0.108, HY - 0.075, 0.02), (sx * 0.112, HY - 0.13, 0.07),
                (sx * 0.11, HY - 0.19, 0.115), (sx * 0.104, HY - 0.25, 0.135)]
        pts = []
        for a, b in zip(path, path[1:]):
            for k in range(3):
                u = k / 3
                pts.append(tuple(a[i] + (b[i] - a[i]) * u for i in range(3)))
        for k, p in enumerate(pts):
            r = 0.022 - 0.008 * k / len(pts)
            m.sph(r, at=(p[0] + sx * (0.005 if k % 2 else -0.005), p[1], p[2]), scale=(1.0, 0.95, 0.9), seg=8, rings=6)
        put(m, "head", CLOTH, FIXED).ring(0.012, 0.004, at=(path[-1][0], path[-1][1] - 0.012, path[-1][2]),
                                          col=(0.85, 0.2, 0.25), seg=12)
        put(m, "head", HAIR, HAIRC).sph(0.012, at=(path[-1][0], path[-1][1] - 0.028, path[-1][2]),
                                        scale=(1.0, 1.5, 1.0), seg=8, rings=6)


# --- facial hair -----------------------------------------------------------------------------------------------------------

def _tache(m: Model, size: float = 1.0) -> None:
    m.sph(0.03 * size, at=(0, HY - 0.035, ZF), scale=(1.6, 0.6, 0.7), seg=12, rings=8)


def beards() -> None:
    m = put(mod("beard.moustache"), "head", HAIR, HAIRC)
    _tache(m)
    m = put(mod("beard.handlebar"), "head", HAIR, HAIRC)
    for sx in (-1, 1):
        bars(m, [(0.0, HY - 0.034, ZF + 0.006), (sx * 0.024, HY - 0.037, ZF + 0.002), (sx * 0.046, HY - 0.038, ZF - 0.01),
                 (sx * 0.06, HY - 0.026, ZF - 0.022), (sx * 0.058, HY - 0.012, ZF - 0.024)], 0.008, r_end=0.0025, seg=8)
    m = put(mod("beard.goatee"), "head", HAIR, HAIRC)
    _tache(m, 0.75)
    m.sph(0.026, at=(0, HY - 0.088, ZF - 0.012), scale=(1.0, 1.35, 0.75), seg=12, rings=8)
    for sx in (-1, 1):
        m.bar((sx * 0.024, HY - 0.04, ZF - 0.006), (sx * 0.016, HY - 0.075, ZF - 0.01), 0.006, seg=6)
    m = put(mod("beard.full"), "head", HAIR, HAIRC)
    m.sph(0.085, at=(0, HY - 0.075, 0.045), scale=(1.18, 0.95, 0.85), seg=18, rings=12)
    m.sph(0.03, at=(0, HY - 0.035, ZF), col=(0.9, 0.9, 0.9), scale=(1.6, 0.6, 0.7), seg=12, rings=8)
    m = put(mod("beard.chops"), "head", HAIR, HAIRC)
    _tache(m, 0.9)
    for sx in (-1, 1):
        m.sph(0.036, at=(sx * 0.078, HY - 0.048, 0.042), scale=(0.42, 1.3, 1.0), seg=12, rings=8)
        m.bar((sx * 0.04, HY - 0.036, ZF - 0.01), (sx * 0.072, HY - 0.058, 0.062), 0.01, r2=0.013, seg=8)


# --- headwear --------------------------------------------------------------------------------------------------------------

def hats() -> None:
    m = put(mod("hat.flatcap"), "head", CLOTH, HAT)
    m.sph(0.122, at=(0, HY + 0.075, -0.005), scale=(1.02, 0.5, 1.08), seg=22, rings=12)
    m.box(0.16, 0.016, 0.07, at=(0, HY + 0.06, 0.12), col=(0.86, 0.86, 0.86), bev=0.007, rot=(-8, 0, 0), top=(0.9, 1))
    m.sph(0.012, at=(0, HY + 0.135, 0.0), col=(0.8, 0.8, 0.8))

    m = put(mod("hat.beanie"), "head", KNIT, HAT)
    m.lathe([(0.0, 0.146), (0.06, 0.14), (0.1, 0.115), (0.124, 0.075), (0.13, 0.035)], at=(0, HY, -0.008),
            rot=(-12, 0, 0), seg=26)
    m.lathe([(0.133, 0.012), (0.137, 0.035), (0.133, 0.058), (0.128, 0.06)], at=(0, HY, -0.008), rot=(-12, 0, 0),
            col=(0.85, 0.85, 0.85), seg=26)
    put(m, "head", HAIR, HAT).sph(0.03, at=(0, HY + 0.155, -0.03), col=(0.95, 0.95, 0.95), seg=10, rings=8)

    m = put(mod("hat.cowboy"), "head", CLOTH, HAT)
    s0 = len(m.tris)
    m.lathe([(0.0, 0.16), (0.05, 0.168), (0.095, 0.158), (0.118, 0.12), (0.126, 0.07), (0.128, 0.045)],
            at=(0, HY, -0.005), rot=(-8, 0, 0), seg=26)
    m.lathe([(0.128, 0.045), (0.18, 0.047), (0.205, 0.055), (0.2, 0.05), (0.18, 0.04), (0.128, 0.038)],
            at=(0, HY, -0.005), rot=(-8, 0, 0), col=(0.92, 0.92, 0.92), seg=32)
    warp(m, s0, lambda p: (p[0], p[1] + max(0.0, abs(p[0]) - 0.13) * 0.7 - (0.012 if abs(p[0]) < 0.05 and p[1] > HY + 0.15 else 0.0),
                           p[2] * 1.05))
    put(m, "head", CLOTH, FIXED).lathe([(0.129, 0.05), (0.13, 0.072)], at=(0, HY, -0.005), rot=(-8, 0, 0),
                                       col=(0.16, 0.1, 0.07), seg=26)

    m = put(mod("hat.baseball"), "head", CLOTH, HAT)
    m.lathe([(0.0, 0.135), (0.06, 0.13), (0.1, 0.106), (0.122, 0.066), (0.128, 0.035), (0.128, 0.028)],
            at=(0, HY, -0.004), rot=(-6, 0, 0), seg=26)
    m.box(0.17, 0.012, 0.11, at=(0, HY + 0.038, 0.155), col=(0.9, 0.9, 0.9), bev=0.02, seg=2, rot=(-8, 0, 0),
          top=(0.85, 1.0))
    m.sph(0.012, at=(0, HY + 0.14, -0.01), col=(0.85, 0.85, 0.85))

    m = put(mod("hat.sunhat"), "head", KNIT, HAT)
    m.lathe([(0.0, 0.15), (0.07, 0.145), (0.11, 0.12), (0.128, 0.075), (0.13, 0.04)], at=(0, HY, -0.006),
            rot=(-8, 0, 0), seg=28)
    m.lathe([(0.13, 0.04), (0.2, 0.03), (0.27, 0.005), (0.275, -0.002), (0.2, 0.024), (0.13, 0.034)],
            at=(0, HY, -0.006), rot=(-8, 0, 0), col=(0.95, 0.95, 0.95), seg=36)
    put(m, "head", CLOTH, FIXED).lathe([(0.131, 0.042), (0.132, 0.065)], at=(0, HY, -0.006), rot=(-8, 0, 0),
                                       col=(0.6, 0.18, 0.2), seg=28)

    m = put(mod("hat.crown"), "head", METAL, FIXED)
    m.lathe([(0.112, 0.075), (0.117, 0.078), (0.121, 0.11), (0.116, 0.112)], at=(0, HY, -0.01), rot=(-10, 0, 0),
            col=GOLD, seg=28, smooth=False)
    for k in range(7):
        a = math.tau * k / 7 + math.pi / 2
        x, z = math.cos(a) * 0.118, math.sin(a) * 0.118 - 0.01
        tilt = math.sin(math.radians(10)) * z
        m.bar((x, HY + 0.105 + tilt, z), (x * 1.05, HY + 0.155 + tilt, z * 1.05), 0.014, r2=0.002, col=GOLD, seg=6)
        put(m, "head", GLOSS, FIXED).sph(0.007, at=(x * 1.06, HY + 0.16 + tilt, z * 1.06), col=WHITE, seg=8, rings=5)
        put(m, "head", METAL, FIXED)
    for k, col in enumerate(((0.75, 0.08, 0.1), (0.1, 0.25, 0.7), (0.1, 0.5, 0.25))):
        a = math.pi / 2 + (k - 1) * 0.55
        put(m, "head", GLOSS, FIXED).sph(0.01, at=(math.cos(a) * 0.122, HY + 0.095 + 0.02 * math.sin(a) * 0.17,
                                                   math.sin(a) * 0.122 - 0.01), col=col, seg=8, rings=6)

    m = put(mod("hat.headband"), "head", CLOTH, HAT)
    m.lathe([(0.121, 0.052), (0.1265, 0.058), (0.1265, 0.074), (0.121, 0.08)], at=(0, HY, -0.012), rot=(-20, 0, 0),
            seg=28)


# --- glasses ---------------------------------------------------------------------------------------------------------------

def _rect(m: Model, cx: float, cy: float, z: float, w: float, h: float, r: float, col: tuple) -> None:
    x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        m.bar((a[0], a[1], z), (b[0], b[1], z), r, col=col, seg=6)
        m.sph(r, at=(a[0], a[1], z), col=col, seg=6, rings=4)


def glasses() -> None:
    for name in ("round", "square", "sun", "halfmoon"):
        m = mod("glasses." + name)
        if name in ("round", "halfmoon"):
            put(m, "head", METAL, FIXED)
            y = HY + (0.008 if name == "round" else -0.006)
            for sx in (-1, 1):
                s0 = len(m.tris)
                m.ring(0.024 if name == "round" else 0.021, 0.0028, at=(sx * 0.04, y, ZF + 0.016), col=GOLD,
                       rot=(90, 0, 0), seg=20)
                if name == "halfmoon":
                    keep(m, s0, lambda x, yy, z, y=y: yy < y + 0.002)
                    m.bar((sx * 0.019, y + 0.001, ZF + 0.016), (sx * 0.061, y + 0.001, ZF + 0.016), 0.0026, col=GOLD,
                          seg=5)
                m.bar((sx * 0.064, y + 0.004, ZF + 0.013), (sx * 0.1, HY + 0.012, 0.01), 0.0022, col=GOLD, seg=5)
            m.bar((-0.016, y + 0.004, ZF + 0.018), (0.016, y + 0.004, ZF + 0.018), 0.0022, col=GOLD, seg=5)
        else:
            col = (0.16, 0.09, 0.05) if name == "square" else (0.04, 0.04, 0.045)
            r = 0.0032 if name == "square" else 0.0042
            put(m, "head", GLOSS, FIXED)
            for sx in (-1, 1):
                _rect(m, sx * 0.041, HY + 0.008, ZF + 0.016, 0.048, 0.034 if name == "square" else 0.036, r, col)
                m.bar((sx * 0.065, HY + 0.016, ZF + 0.013), (sx * 0.1, HY + 0.014, 0.01), r * 0.8, col=col, seg=5)
                if name == "sun":
                    m.box(0.047, 0.035, 0.002, at=(sx * 0.041, HY + 0.008, ZF + 0.017), col=(0.03, 0.035, 0.05),
                          bev=0.0008)
            m.bar((-0.017, HY + 0.014, ZF + 0.018), (0.017, HY + 0.014, ZF + 0.018), r * 0.9, col=col, seg=5)


# --- the body: legs, neck, hands, the tops -----------------------------------------------------------------------------

TORSO = [(0.0, 0.16, 0.11), (0.12, 0.165, 0.115), (0.26, 0.18, 0.12), (0.36, 0.19, 0.11), (0.42, 0.16, 0.085),
         (0.45, 0.07, 0.06)]
SH = 0.185


def front_z(y: float, k: float = 1.0) -> float:
    for (y0, _, z0), (y1, _, z1) in zip(TORSO, TORSO[1:]):
        if y0 <= y <= y1:
            return (z0 + (z1 - z0) * (y - y0) / (y1 - y0)) * k
    return TORSO[-1][2] * k


def body() -> None:
    m = put(mod("legs"), "legs", CLOTH, LOW)
    m.loft([(-0.05, 0.15, 0.1), (0.0, 0.17, 0.12), (0.06, 0.165, 0.12)], seg=16)
    n = len(m.tris)
    tz = 0.42
    m.loft([(0.0, 0.075, 0.078), (-0.2, 0.068, 0.07), (-tz, 0.055, 0.058)], at=(0.085, 0.0, 0.0), seg=12,
           rot=(-90, 0, 0))
    m.sph(0.058, at=(0.085, 0.0, tz))
    m.loft([(0.0, 0.054, 0.056), (-0.2, 0.05, 0.055), (-0.44, 0.042, 0.045)], at=(0.085, 0.0, tz), seg=12)
    put(m, "legs", GLOSS, FIXED).box(0.09, 0.07, 0.24, at=(0.085, -HIP[1] + 0.04, tz + 0.06), col=(0.2, 0.12, 0.08),
                                     bev=0.025, seg=2)
    m.mirror_x(n)
    m = put(mod("neck"), "torso", SKIN, SKINC)
    m.cyl(0.045, 0.1, at=(0, 0.47, 0.0), axis="y", seg=14)
    m = mod("hands")
    for side in ("l", "r"):
        put(m, "hand_" + side, SKIN, SKINC)
        m.box(0.07, 0.075, 0.03, at=(0, -0.042, 0), bev=0.012, seg=2)
        m.box(0.064, 0.05, 0.026, at=(0, -0.1, 0.002), bev=0.011, seg=2, rot=(8, 0, 0))
        m.loft([(0.0, 0.012, 0.011), (-0.03, 0.012, 0.011), (-0.055, 0.01, 0.01)], at=(0.036, -0.03, 0.012), seg=8,
               rot=(0, 0, 30))


def _shell(m: Model, k: float = 1.0, belly_rings: list | None = None) -> None:
    rings_ = belly_rings or TORSO
    m.loft([(y, rx * k, rz * k) for y, rx, rz in rings_], seg=20)
    for sx in (-1, 1):
        m.sph(0.06 * k, at=(sx * SH * 0.95, 0.395, -0.005), scale=(1.0, 0.8, 1.0), seg=14, rings=8)


def _sleeves(m: Model, upper: int, lower: int, cuff: int | None, kind_u: int = PATTERN, kind_l: int = PATTERN,
             short: bool = False, rolled: int | None = None) -> None:
    """Both arms: the upper sleeves in channel ``upper``, the forearms in ``lower`` (SKINC: bare), a cuff."""
    for side in ("l", "r"):
        if short:
            put(m, "uarm_" + side, kind_u, upper).loft([(0.025, 0.062, 0.062), (-0.06, 0.062, 0.06),
                                                        (-0.12, 0.06, 0.058)], seg=14)
            put(m, "uarm_" + side, SKIN, SKINC).loft([(-0.08, 0.05, 0.05), (-UA, 0.046, 0.046)], seg=12)
        else:
            put(m, "uarm_" + side, kind_u, upper).loft([(0.02, 0.058, 0.058), (-0.12, 0.056, 0.055),
                                                        (-UA, 0.048, 0.048)], seg=14)
        kl = SKIN if lower == SKINC else kind_l
        put(m, "farm_" + side, kl, lower).sph(0.048, seg=12, rings=8)
        m.loft([(0.0, 0.046, 0.046), (-0.12, 0.042, 0.04), (-FA + 0.01, 0.034, 0.032)], seg=12)
        if rolled is not None:  # sleeves rolled up above the elbow
            put(m, "farm_" + side, CLOTH, rolled).lathe([(0.05, 0.03), (0.056, 0.012), (0.056, -0.012), (0.05, -0.03)],
                                                        seg=14)
        if cuff is not None:
            put(m, "hand_" + side, CLOTH if cuff != TOP else PATTERN, cuff).lathe(
                [(0.04, 0.006), (0.042, -0.012), (0.04, -0.018)], seg=14)


def _buttons(m: Model, ys: list, x: float = 0.0, r: float = 0.008, col: tuple = (0.9, 0.88, 0.8), k: float = 1.0) -> None:
    put(m, "torso", GLOSS, FIXED)
    for y in ys:
        m.sph(r, at=(x, y, front_z(y, k) + 0.003), col=col, scale=(1, 1, 0.5), seg=8, rings=5)


def _collar_ring(m: Model, chan: int, kind: int = CLOTH, tall: bool = False) -> None:
    put(m, "torso", kind, chan)
    if tall:
        m.lathe([(0.06, 0.4), (0.062, 0.45), (0.058, 0.52), (0.05, 0.525)], seg=18)
    else:
        m.lathe([(0.058, 0.415), (0.066, 0.44), (0.062, 0.462), (0.05, 0.466)], seg=18)


def _v(m: Model, chan: int, y0: float, y1: float, w: float, kind: int = CLOTH, col: tuple = (1, 1, 1)) -> None:
    """A narrow V of another cloth showing at the front, from the neck (y1) down to y0."""
    put(m, "torso", kind, chan)
    mid = min(0.36, (y0 + y1) / 2) if y0 < 0.34 else (y0 + y1) / 2
    for ya, yb in ((y0, mid), (mid, y1)):  # two flat pieces following the chest, the V widening upward
        za, zb = front_z(ya) + 0.003, front_z(yb) + 0.003
        wa, wb = 0.006 + w * (ya - y0) / (y1 - y0), 0.006 + w * (yb - y0) / (y1 - y0)
        m.box(wa, math.hypot(yb - ya, zb - za) + 0.004, 0.003, at=(0, (ya + yb) / 2, (za + zb) / 2), col=col,
              bev=0.001, rot=(math.degrees(math.atan2(zb - za, yb - ya)), 0, 0), top=(wb / wa, 1.0))


def tops() -> None:
    # a sweater: ribbed collar and cuffs
    m = put(mod("top.sweater"), "torso", PATTERN, TOP)
    _shell(m)
    _collar_ring(m, TOP, KNIT)
    put(m, "torso", KNIT, TOP).lathe([(0.163, -0.01), (0.168, 0.02), (0.165, 0.05), (0.158, 0.052)], seg=20)
    _sleeves(m, TOP, TOP, TOP)
    # a turtleneck
    m = put(mod("top.turtleneck"), "torso", PATTERN, TOP)
    _shell(m)
    _collar_ring(m, TOP, KNIT, tall=True)
    _sleeves(m, TOP, TOP, TOP)
    # a shirt with a collar and buttons (plaid by default)
    m = put(mod("top.plaid"), "torso", PATTERN, TOP)
    _shell(m)
    put(m, "torso", PATTERN, TOP)
    for sx in (-1, 1):
        m.box(0.06, 0.012, 0.045, at=(sx * 0.04, 0.438, 0.052), bev=0.004, rot=(-55, sx * 32, sx * 18))
    m.lathe([(0.055, 0.425), (0.064, 0.445), (0.06, 0.462), (0.05, 0.466)], seg=18)
    put(m, "torso", PATTERN, TOP).box(0.026, 0.4, 0.006, at=(0, 0.2, front_z(0.2) + 0.003), col=(0.92, 0.92, 0.92),
                                      bev=0.002)
    _buttons(m, [0.06, 0.15, 0.24, 0.33], col=(0.92, 0.9, 0.84))
    _sleeves(m, TOP, TOP, TOP)
    # a cardigan open over a blouse
    m = put(mod("top.cardigan"), "torso", PATTERN, TOP)
    _shell(m)
    _v(m, TOP2, 0.18, 0.44, 0.07, CLOTH)
    _collar_ring(m, TOP2, CLOTH)
    put(m, "torso", KNIT, TOP)
    for sx in (-1, 1):
        m.bar((sx * 0.044, 0.0, front_z(0.0) + 0.003), (sx * 0.044, 0.18, front_z(0.18) + 0.004), 0.009, col=(0.9, 0.9, 0.9),
              seg=6)
        m.bar((sx * 0.044, 0.18, front_z(0.18) + 0.004), (sx * 0.055, 0.42, front_z(0.42) + 0.006), 0.008,
              col=(0.9, 0.9, 0.9), seg=6)
    _buttons(m, [0.03, 0.1, 0.17], x=0.044, r=0.009, col=(0.85, 0.75, 0.5))
    _sleeves(m, TOP, TOP, TOP)
    # a hoodie: the hood at the back, a pocket, strings
    m = put(mod("top.hoodie"), "torso", PATTERN, TOP)
    _shell(m)
    m.ring(0.085, 0.03, at=(0, 0.44, -0.035), rot=(-25, 0, 0), seg=20)
    m.sph(0.1, at=(0, 0.43, -0.09), scale=(1.1, 0.7, 0.55), seg=16, rings=10)
    m.box(0.2, 0.11, 0.012, at=(0, 0.11, front_z(0.11) + 0.004), col=(0.88, 0.88, 0.88), bev=0.008, top=(0.8, 1.0))
    put(m, "torso", CLOTH, FIXED)
    for sx in (-1, 1):
        m.bar((sx * 0.03, 0.43, 0.075), (sx * 0.034, 0.3, front_z(0.3) + 0.01), 0.0035, col=WHITE, seg=5)
    _sleeves(m, TOP, TOP, TOP)
    # a suit jacket: lapels, the shirt and its collar, two buttons
    m = put(mod("top.suit"), "torso", PATTERN, TOP)
    _shell(m)
    _v(m, TOP2, 0.2, 0.44, 0.08, CLOTH)
    _collar_ring(m, TOP2, CLOTH)
    put(m, "torso", PATTERN, TOP)
    for sx in (-1, 1):
        m.box(0.045, 0.2, 0.008, at=(sx * 0.052, 0.33, front_z(0.33) + 0.006), col=(0.82, 0.82, 0.82), bev=0.003,
              rot=(-12, 0, sx * 18))
    _buttons(m, [0.12, 0.2], r=0.008, col=(0.12, 0.1, 0.1))
    _sleeves(m, TOP, TOP, TOP2)
    # a t-shirt
    m = put(mod("top.tshirt"), "torso", PATTERN, TOP)
    _shell(m)
    _collar_ring(m, TOP, CLOTH)
    _sleeves(m, TOP, SKINC, None, short=True)
    # a sweater vest over a shirt, its sleeves rolled up
    m = put(mod("top.vest"), "torso", PATTERN, TOP)
    _shell(m)
    _v(m, TOP2, 0.27, 0.45, 0.09, CLOTH)
    put(m, "torso", CLOTH, TOP2)
    m.lathe([(0.058, 0.415), (0.066, 0.44), (0.062, 0.462), (0.05, 0.466)], seg=18)
    m.box(0.07, 0.09, 0.02, at=(0.0, 0.385, 0.078), bev=0.006, rot=(-30, 0, 0))
    put(m, "torso", CLOTH, ACC).box(0.022, 0.12, 0.008, at=(0.0, 0.36, front_z(0.36) + 0.012), bev=0.003,
                                    rot=(-14, 0, 0))
    _sleeves(m, TOP2, SKINC, None, kind_u=CLOTH, rolled=TOP2)


# --- extras ----------------------------------------------------------------------------------------------------------------

def extras() -> None:
    m = put(mod("x.earrings"), "head", METAL, FIXED)
    for sx in (-1, 1):
        m.ring(0.013, 0.0024, at=(sx * 0.106, HY - 0.036, -0.002), col=GOLD, rot=(0, 0, 90), seg=16)
    m = put(mod("x.necklace"), "torso", GLOSS, FIXED)
    for k in range(15):
        a = math.radians(-70 + k * 10)
        m.sph(0.0085, at=(math.sin(a) * 0.075, 0.405 - math.cos(a) * 0.04, 0.07 + math.cos(a) * 0.035),
              col=(0.95, 0.93, 0.88), seg=8, rings=6)
    m = put(mod("x.scarf"), "torso", KNIT, ACC)
    m.loft([(0.4, 0.078, 0.064, 0.0, 0.04), (0.45, 0.062, 0.052, 0.0, 0.02)], seg=14)
    m.box(0.05, 0.05, 0.012, at=(0.0, 0.395, front_z(0.395) + 0.03), bev=0.006, rot=(-18, 0, 45))
    m = put(mod("x.bowtie"), "torso", CLOTH, ACC)
    z = 0.07
    for sx in (-1, 1):
        m.box(0.034, 0.026, 0.012, at=(sx * 0.02, 0.432, z), bev=0.005, rot=(0, 0, sx * 8), top=(0.6, 1.0))
    m.box(0.014, 0.016, 0.014, at=(0, 0.432, z + 0.002), col=(0.85, 0.85, 0.85), bev=0.004)
    m = mod("x.watch")
    put(m, "hand_l", CLOTH, FIXED).ring(0.038, 0.0055, at=(0, 0.024, 0.0), col=(0.22, 0.13, 0.07), seg=18)
    put(m, "hand_l", GLOSS, FIXED).cyl(0.014, 0.006, at=(0, 0.024, 0.042), axis="z", col=WHITE, seg=14)
    put(m, "hand_l", METAL, FIXED).ring(0.0145, 0.0022, at=(0, 0.024, 0.045), col=GOLD, rot=(90, 0, 0), seg=16)
    m = put(mod("x.bracelet"), "hand_r", METAL, ACC)  # beads round the right wrist, in the accessories' colour
    for k in range(14):
        a = math.radians(k * 360 / 14)
        m.sph(0.0062, at=(math.cos(a) * 0.035, 0.02, math.sin(a) * 0.035), seg=8, rings=5)
    m = put(mod("x.braces"), "torso", CLOTH, FIXED)
    for sx in (-1, 1):
        m.box(0.035, 0.44, 0.012, at=(sx * 0.075, 0.2, 0.135), col=(0.2, 0.18, 0.16), bev=0.004, rot=(-4, 0, 0))
        m.box(0.035, 0.3, 0.012, at=(sx * 0.07, 0.26, -0.125), col=(0.2, 0.18, 0.16), bev=0.004, rot=(6, 0, 0))
    # a mug on the table in front of the seat, by the sitter's right hand (held in the legs' frame, which never moves)
    m = put(mod("x.mug"), "legs", GLOSS, ACC)
    mx, my, mz = -0.27, TABLE_Y - HIP[1], 0.43
    m.lathe([(0.0, 0.0), (0.034, 0.0), (0.038, 0.004), (0.039, 0.085), (0.036, 0.088), (0.034, 0.08)],
            at=(mx, my, mz), seg=20)
    s0 = len(m.tris)
    m.ring(0.024, 0.0065, at=(mx - 0.036, my + 0.046, mz), rot=(90, 0, 0), seg=16)
    keep(m, s0, lambda x, y, z: x < mx - 0.034)
    put(m, "legs", GLOSS, FIXED).cyl(0.034, 0.003, at=(mx, my + 0.074, mz), axis="y", col=(0.2, 0.1, 0.05), seg=20)


# --- out -------------------------------------------------------------------------------------------------------------------

def ref_body() -> Model:
    """What shades the extras: a plain head, neck, sweater, legs and hands (not written out)."""
    r = Model("ref", PARTS)
    for name in ("face.oval", "ears.normal", "neck", "top.sweater", "legs", "hands"):
        r.tris.extend(MODS[name].tris)
    return r


def main() -> None:
    meta = {"faces": {}}
    for name in FACES:
        m = face(name)
        tree = tree_of(m)
        meta["faces"][name] = {"front": surface(tree, 0.04, HY + 0.008)[0][2], "mouth": surface(tree, 0.0, HY - 0.05)[0][2],
                               "side": side(tree, HY, -0.005)}
        face_extras(name, tree)
    eyes()
    brows()
    noses()
    mouths()
    ears()
    hair()
    beards()
    hats()
    glasses()
    body()
    tops()
    extras()
    ref = ref_body()
    base = {n for n in MODS if n.startswith(("face.", "top.")) or n in ("legs", "neck", "hands")}
    arrays, names, first, count = [], [], [], []
    at = 0
    for name, m in MODS.items():
        if not m.tris:
            continue
        A = m.arrays(ao_reach=0.05, ao_each_part=True, ao_strength=0.7, extra=None if name in base else ref.tris)
        arrays.append(A)
        names.append(name)
        first.append(at)
        count.append(len(A["pos"]))
        at += len(A["pos"])
        print(f"PART {name}: {len(A['pos']) // 3} triangles", flush=True)
    out = {k: np.concatenate([A[k] for A in arrays]) for k in ("pos", "nrm", "col", "ao", "kind", "part", "chan")}
    out.update(names=np.array(names), first=np.array(first, np.int32), count=np.array(count, np.int32),
               parts=np.array(PARTS), meta=np.array(json.dumps(meta)))
    os.makedirs(OUT, exist_ok=True)
    np.savez_compressed(os.path.join(OUT, "parts.npz"), **out)
    print(f"PARTS: {len(names)} modules, {at // 3} triangles, meta {meta}", flush=True)


main()
