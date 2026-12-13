"""EUCHRE's meshes (original designs): the room, the round table, a chair and the pendant lamp. (The players it made
before are still here as the reference parts.py was built from; the game puts its players together from parts.py.)

    blender -b --factory-startup --python models.py -- <out folder> [<preview folder>]

World units are metres, y up; the table's middle is the origin and its top is at ``TABLE_Y``. A player is nine
rigid parts, each modelled round its own joint so the game can pose it with one matrix a part (the arms by IK):
``legs`` round the hips, ``torso`` round the waist, ``head`` round the top of the neck, an upper arm, forearm and
hand hanging down (-y) from the shoulder, elbow and wrist. A player faces +z; +x is its left. Joint places are kept
in ``meta`` for the game."""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import (CLOTH, DARKWOOD, FLOOR, GLOSS, GLOW, HAIR, KNIT, MATTE, METAL, PAPER, PLAID, SHADE, SKIN,  # noqa: E402
                 WOOD, Model, args)

OUT, PREVIEW = args()
TABLE_Y, TABLE_R = 0.76, 0.62
SEAT_Y = 0.46
ROOM = 3.4  # half the room's width
CEIL = 2.8

WOOD_COL = (0.44, 0.26, 0.14)
DARK_COL = (0.28, 0.15, 0.08)


# --- the room ---------------------------------------------------------------------------------------------------------

def room() -> Model:
    m = Model("room")
    m.on("body")
    n = 28
    m.grid(ROOM * 2, ROOM * 2, n, n, at=(0, 0, 0), col=(0.42, 0.25, 0.13), kind=FLOOR)
    m.grid(ROOM * 2, ROOM * 2, 10, 10, at=(0, CEIL, 0), col=(0.36, 0.32, 0.28), rot=(180, 0, 0), kind=MATTE)
    # the rug under the table: rings of colour
    for r0, r1, col, y in ((0.0, 1.55, (0.46, 0.12, 0.1), 0.006), (1.55, 1.72, (0.78, 0.6, 0.32), 0.006),
                           (1.72, 1.82, (0.3, 0.08, 0.07), 0.006), (1.2, 1.3, (0.78, 0.6, 0.32), 0.0075)):
        pts = [(r0, y), (r1, y)] if r0 > 0 else [(0.0, y), (r1, y)]
        m.lathe(pts, col=col, seg=64, kind=CLOTH, smooth=False)
        m.lathe([(r1, y), (r1 + 0.004, 0.0)], col=col, seg=64, kind=CLOTH, smooth=False)
    # four walls: wainscot, chair rail, wallpaper, skirting
    for k in range(4):
        _wall(m, k, (0.50, 0.40, 0.30) if k % 2 == 0 else (0.48, 0.39, 0.30))
    # the window behind North, with its curtains and the night beyond
    wz = -ROOM + 0.02
    m.box(1.5, 1.6, 0.04, at=(0, 1.75, wz), col=(0.05, 0.08, 0.17), kind=GLOW, bev=0.0)
    for x in (-0.75, 0.75):
        m.box(0.08, 1.72, 0.1, at=(x, 1.75, wz + 0.03), col=(0.86, 0.82, 0.74), kind=MATTE, bev=0.01)
    for y in (0.95, 2.55):
        m.box(1.62, 0.09, 0.12, at=(0, y, wz + 0.04), col=(0.86, 0.82, 0.74), kind=MATTE, bev=0.01)
    m.box(1.62, 0.05, 0.2, at=(0, 0.92, wz + 0.1), col=(0.86, 0.82, 0.74), kind=MATTE, bev=0.01)  # the sill
    m.box(0.035, 1.55, 0.05, at=(0, 1.75, wz + 0.03), col=(0.86, 0.82, 0.74), kind=MATTE, bev=0.006)
    m.box(1.5, 0.035, 0.05, at=(0, 1.9, wz + 0.03), col=(0.86, 0.82, 0.74), kind=MATTE, bev=0.006)
    for side in (-1, 1):  # curtains: a few soft folds each side
        for f in range(5):
            x = side * (0.95 + f * 0.1)
            m.cyl(0.07, 2.35, at=(x, 1.42, wz + 0.12 + (f % 2) * 0.03), axis="y", col=(0.42, 0.1, 0.12), seg=10,
                  kind=CLOTH)
    m.cyl(0.018, 2.6, at=(0, 2.62, wz + 0.16), axis="x", col=(0.55, 0.42, 0.22), kind=METAL, seg=8)
    # West: a bookshelf
    bx = -ROOM + 0.2
    m.box(0.36, 2.0, 1.7, at=(bx, 1.0, 0.4), col=DARK_COL, kind=DARKWOOD, bev=0.01)
    import random
    rnd = random.Random(4)
    for shelf in range(4):
        y0 = 0.22 + shelf * 0.46
        m.box(0.3, 0.025, 1.6, at=(bx + 0.04, y0, 0.4), col=DARK_COL, kind=DARKWOOD, bev=0.004)
        z = -0.36
        while z < 1.12:
            w = rnd.uniform(0.025, 0.05)
            h = rnd.uniform(0.24, 0.36)
            col = rnd.choice(((0.45, 0.12, 0.1), (0.15, 0.25, 0.4), (0.2, 0.35, 0.22), (0.6, 0.48, 0.3),
                              (0.3, 0.2, 0.15), (0.55, 0.36, 0.14), (0.12, 0.12, 0.14)))
            lean = 0.0 if rnd.random() > 0.08 else 12.0
            m.box(0.22, h, w, at=(bx + 0.07, y0 + 0.0125 + h / 2, z + w / 2), col=col, kind=CLOTH, bev=0.004,
                  rot=(lean, 0, 0))
            z += w + rnd.uniform(0.0, 0.01)
            if rnd.random() < 0.06:
                z += 0.12
    # East: a sideboard, its little lamp and a picture
    sx = ROOM - 0.25
    m.box(0.48, 0.86, 1.7, at=(sx, 0.43, -0.2), col=DARK_COL, kind=DARKWOOD, bev=0.012)
    m.box(0.52, 0.035, 1.76, at=(sx - 0.01, 0.875, -0.2), col=(0.32, 0.17, 0.09), kind=DARKWOOD, bev=0.008)
    for zz in (-0.62, -0.2, 0.22):
        m.box(0.02, 0.62, 0.38, at=(sx - 0.245, 0.45, zz), col=(0.33, 0.18, 0.1), kind=DARKWOOD, bev=0.006)
        m.sph(0.015, at=(sx - 0.26, 0.6, zz + 0.12), col=(0.75, 0.6, 0.3), kind=METAL)
    lz = -0.65
    m.lathe([(0.07, 0.89), (0.07, 0.91), (0.03, 0.95), (0.025, 1.2), (0.04, 1.22)], at=(sx, 0, lz),
            col=(0.62, 0.48, 0.28), kind=METAL)
    m.lathe([(0.15, 1.2), (0.09, 1.42), (0.0, 1.42)], at=(sx, 0, lz), col=(0.98, 0.78, 0.5), kind=SHADE, seg=20)
    m.lathe([(0.0, 1.2), (0.15, 1.2)], at=(sx, 0, lz), col=(1.0, 0.85, 0.6), kind=GLOW, seg=20)
    m.box(0.04, 0.62, 0.86, at=(ROOM - 0.03, 1.62, -0.2), col=(0.5, 0.36, 0.16), kind=METAL, bev=0.01)
    for i, col in enumerate(((0.2, 0.3, 0.32), (0.52, 0.42, 0.28), (0.3, 0.42, 0.3), (0.62, 0.5, 0.36))):
        m.box(0.012, 0.13, 0.76, at=(ROOM - 0.055, 1.43 + i * 0.125, -0.2), col=col, kind=MATTE, bev=0.0)
    m.box(0.02, 0.06, 0.25, at=(ROOM - 0.06, 1.56, -0.12), col=(0.75, 0.55, 0.3), kind=MATTE, bev=0.0)
    # a ceiling rose for the lamp
    m.lathe([(0.12, CEIL), (0.1, CEIL - 0.03), (0.0, CEIL - 0.04)], col=(0.8, 0.76, 0.68), kind=MATTE)
    return m


def _wall(m: Model, k: int, paper: tuple) -> None:
    """Wall k (0 north, 1 east, 2 south, 3 west), built facing +z at z = -ROOM and turned round y."""
    from mathutils import Euler, Vector

    turn = Euler((0.0, math.radians(-90.0 * k), 0.0), "XYZ").to_matrix()
    start = len(m.tris)
    L = ROOM * 2
    # wallpaper: a grid facing +z
    m.grid(L, CEIL - 0.95, 16, 8, at=(0, 0.95 + (CEIL - 0.95) / 2, -ROOM), col=paper, rot=(90, 0, 0), kind=PAPER)
    # wainscot panels below a rail
    m.grid(L, 0.95, 16, 3, at=(0, 0.475, -ROOM), col=(0.36, 0.2, 0.11), rot=(90, 0, 0), kind=DARKWOOD)
    np_ = 9
    for i in range(np_):
        x = -L / 2 + L * (i + 0.5) / np_
        m.box(L / np_ - 0.12, 0.5, 0.02, at=(x, 0.5, -ROOM + 0.01), col=(0.4, 0.23, 0.12), kind=DARKWOOD,
              bev=0.012)
    m.box(L, 0.05, 0.04, at=(0, 0.95, -ROOM + 0.02), col=(0.42, 0.24, 0.13), kind=DARKWOOD, bev=0.01)
    m.box(L, 0.12, 0.025, at=(0, 0.06, -ROOM + 0.012), col=(0.3, 0.16, 0.09), kind=DARKWOOD, bev=0.006)
    m.box(L, 0.07, 0.05, at=(0, CEIL - 0.035, -ROOM + 0.025), col=(0.82, 0.78, 0.7), kind=MATTE, bev=0.01)
    for i in range(start, len(m.tris)):
        t = m.tris[i]
        ps = [tuple(turn @ Vector(p)) for p in t[:3]]
        ns = [tuple(turn @ Vector(n)) for n in t[3:6]]
        m.tris[i] = (*ps, *ns, *t[6:])


# --- the table, a chair, the lamp -------------------------------------------------------------------------------------------

def table() -> Model:
    m = Model("table")
    m.on("body", WOOD)
    t, r = TABLE_Y, TABLE_R
    # the top: a flat face cut in rings (for the shade under the cards) and a rounded edge
    # a green baize inlay (the cards read best on it) in a polished rim
    m.lathe([(0.0, t), (0.2, t), (0.4, t), (0.52, t)], col=(0.11, 0.27, 0.2), seg=72, smooth=False, kind=CLOTH)
    m.lathe([(0.52, t), (0.522, t + 0.002), (0.53, t + 0.003), (r - 0.02, t)], col=WOOD_COL, seg=72, smooth=False)
    m.lathe([(r - 0.02, t), (r, t - 0.008), (r + 0.004, t - 0.02), (r, t - 0.032), (r - 0.015, t - 0.04),
             (r - 0.06, t - 0.04)], col=WOOD_COL, seg=72)
    m.lathe([(r - 0.06, t - 0.04), (0.0, t - 0.04)], col=(0.36, 0.2, 0.1), seg=36, smooth=False)
    # the apron and the pedestal
    m.lathe([(r - 0.09, t - 0.04), (r - 0.09, t - 0.13), (r - 0.11, t - 0.135)], col=WOOD_COL, seg=60)
    m.lathe([(0.0, 0.08), (0.14, 0.08), (0.13, 0.12), (0.075, 0.16), (0.07, 0.24), (0.095, 0.3), (0.06, 0.38),
             (0.05, 0.56), (0.075, 0.62), (0.06, 0.66), (0.11, t - 0.04)], col=WOOD_COL, seg=28)
    for k in range(4):
        a = math.radians(45 + 90 * k)
        ca, sa = math.cos(a), math.sin(a)
        m.box(0.08, 0.07, 0.46, at=(ca * 0.25, 0.05, sa * 0.25), col=WOOD_COL, bev=0.02, seg=2,
              rot=(0, -math.degrees(a) + 90, 0), top=(0.85, 1.0))
        m.sph(0.045, at=(ca * 0.47, 0.035, sa * 0.47), col=DARK_COL, scale=(1.0, 0.75, 1.0))
    return m


def chair() -> Model:
    """A spindle-back chair; its seat's middle above the origin; the sitter faces +z (the back at -z)."""
    m = Model("chair")
    m.on("body", WOOD)
    col = (0.4, 0.22, 0.12)
    w, d = 0.46, 0.44
    m.box(w, 0.045, d, at=(0, SEAT_Y - 0.03, 0), col=col, bev=0.012, seg=2)
    m.box(w - 0.05, 0.05, d - 0.06, at=(0, SEAT_Y + 0.005, 0.005), col=(0.32, 0.12, 0.12), kind=CLOTH, bev=0.02,
          seg=2)
    for sx in (-1, 1):
        for sz in (-1, 1):
            x, z = sx * (w / 2 - 0.035), sz * (d / 2 - 0.035)
            m.bar((x, 0.0, z), (x, SEAT_Y - 0.05, z), 0.022, col=col, r2=0.018, seg=10)
        m.bar((sx * (w / 2 - 0.035), 0.16, -d / 2 + 0.035), (sx * (w / 2 - 0.035), 0.16, d / 2 - 0.035), 0.012,
              col=col, seg=8)
        # the back posts
        m.bar((sx * (w / 2 - 0.035), SEAT_Y - 0.04, -d / 2 + 0.03), (sx * (w / 2 - 0.05), 1.0, -d / 2 - 0.02), 0.02,
              col=col, seg=10)
    m.box(w - 0.02, 0.08, 0.035, at=(0, 0.98, -d / 2 - 0.02), col=col, bev=0.012, seg=2, rot=(-6, 0, 0))
    m.box(w - 0.06, 0.035, 0.03, at=(0, 0.64, -d / 2 + 0.005), col=col, bev=0.01, rot=(-6, 0, 0))
    for k in range(5):
        x = -0.14 + k * 0.07
        m.bar((x, 0.66, -d / 2 + 0.002), (x, 0.95, -d / 2 - 0.016), 0.011, col=col, seg=8)
    return m


def lamp() -> Model:
    m = Model("lamp")
    m.on("body", METAL)
    m.cyl(0.006, CEIL - 1.78, at=(0, (CEIL + 1.78) / 2, 0), axis="y", col=(0.1, 0.1, 0.1), seg=6, kind=MATTE)
    m.lathe([(0.025, 1.76), (0.03, 1.79), (0.018, 1.82)], col=(0.65, 0.5, 0.26), seg=16)
    prof = [(0.03, 1.76), (0.06, 1.75), (0.12, 1.72), (0.19, 1.66), (0.245, 1.58), (0.27, 1.5), (0.275, 1.47)]
    m.lathe(prof, col=(0.12, 0.26, 0.2), seg=40)  # green enamel outside
    m.lathe([(0.275, 1.47), (0.282, 1.465), (0.27, 1.462)], col=(0.68, 0.54, 0.28), seg=40)  # a brass rim
    inner = Model("tmp")
    inner.on("body", SHADE)
    inner.lathe([(r - 0.006, y - 0.004) for r, y in prof], col=(0.98, 0.9, 0.76), seg=40)
    for t in inner.tris:  # the inside faces in
        m.tris.append((t[0], t[2], t[1], tuple(-v for v in t[3]), tuple(-v for v in t[5]), tuple(-v for v in t[4]),
                       t[6], SHADE, 0))
    m.cyl(0.022, 0.05, at=(0, 1.72, 0), axis="y", col=(0.68, 0.54, 0.28), seg=14)
    m.sph(0.045, at=(0, 1.645, 0), col=(1.0, 0.88, 0.62), kind=GLOW, scale=(1.0, 1.15, 1.0))
    return m


# --- the players ------------------------------------------------------------------------------------------------------------

PARTS = ("legs", "torso", "head", "uarm_l", "farm_l", "hand_l", "uarm_r", "farm_r", "hand_r")
HIP = (0.0, SEAT_Y + 0.08, -0.03)  # the hip joint above the chair's origin
WAIST = (0.0, SEAT_Y + 0.13, -0.05)
UA, FA = 0.27, 0.25


def _face(m: Model, skin: tuple, hy: float, eye_col=(0.16, 0.11, 0.08), brow=(0.3, 0.2, 0.12),
          lips=(0.62, 0.3, 0.28), wide: float = 1.0) -> None:
    """Eyes, brows, nose, mouth, cheeks and ears on a head of radius ~0.11 centred at (0, hy, 0)."""
    zf = 0.1
    for sx in (-1, 1):
        x = sx * 0.04 * wide
        m.sph(0.017, at=(x, hy + 0.008, zf - 0.006), col=(0.96, 0.95, 0.92), kind=GLOSS, scale=(1.0, 1.1, 0.7),
              seg=12, rings=8)
        m.sph(0.0105, at=(x, hy + 0.007, zf + 0.0035), col=eye_col, kind=GLOSS, scale=(1.0, 1.15, 0.55), seg=10,
              rings=6)
        m.box(0.034, 0.008, 0.01, at=(x + sx * 0.002, hy + 0.038, zf - 0.004), col=brow, kind=HAIR, bev=0.003,
              rot=(0, 0, -sx * 8))
        m.sph(0.017, at=(sx * 0.055 * wide, hy - 0.022, zf - 0.024), col=(min(skin[0] * 1.05, 1), skin[1] * 0.78,
              skin[2] * 0.76), kind=SKIN, scale=(1.0, 0.7, 0.5), seg=10, rings=6)
        m.sph(0.022, at=(sx * 0.104 * wide, hy, -0.005), col=skin, kind=SKIN, scale=(0.45, 1.0, 0.75), seg=10, rings=6)
    m.sph(0.018, at=(0, hy - 0.012, zf + 0.008), col=skin, kind=SKIN, scale=(0.85, 1.0, 1.0), seg=10, rings=6)
    m.sph(0.022, at=(0, hy - 0.05, zf - 0.008), col=lips, kind=SKIN, scale=(1.0, 0.32, 0.45), seg=12, rings=6)


def _hand(m: Model, part: str, skin: tuple, cuff: tuple | None = None, cuff_kind: int = CLOTH) -> None:
    m.on(part, SKIN)
    m.box(0.07, 0.075, 0.03, at=(0, -0.042, 0), col=skin, bev=0.012, seg=2)
    m.box(0.064, 0.05, 0.026, at=(0, -0.1, 0.002), col=skin, bev=0.011, seg=2, rot=(8, 0, 0))
    m.loft([(0.0, 0.012, 0.011), (-0.03, 0.012, 0.011), (-0.055, 0.01, 0.01)], at=(0.036, -0.03, 0.012),
           col=skin, seg=8, rot=(0, 0, 30))
    if cuff:
        m.lathe([(0.04, 0.006), (0.042, -0.012), (0.04, -0.018)], col=cuff, seg=12, kind=cuff_kind)


def player(name: str) -> Model:
    L = LOOK[name]
    m = Model(name, PARTS)
    skin, top, top_kind, low = L["skin"], L["top"], L["top_kind"], L["low"]
    wide = L.get("wide", 1.0)
    sh = 0.185 * wide
    m.meta.update(hip=HIP, waist=WAIST, neck=(0.0, 0.47, 0.0), shoulder=(sh, 0.405, -0.005), ua=UA, fa=FA,
                  hand=0.12, title=L["title"])
    m.rest = {"legs": HIP, "torso": WAIST, "head": (WAIST[0], WAIST[1] + 0.47, WAIST[2]),
              "uarm_l": (sh, WAIST[1] + 0.405, WAIST[2]), "farm_l": (sh, WAIST[1] + 0.405 - UA, WAIST[2]),
              "hand_l": (sh, WAIST[1] + 0.405 - UA - FA, WAIST[2]),
              "uarm_r": (-sh, WAIST[1] + 0.405, WAIST[2]), "farm_r": (-sh, WAIST[1] + 0.405 - UA, WAIST[2]),
              "hand_r": (-sh, WAIST[1] + 0.405 - UA - FA, WAIST[2])}
    # --- legs: seated, thighs forward, shins down to the floor ---
    m.on("legs", CLOTH)
    m.loft([(-0.05, 0.15 * wide, 0.1), (0.0, 0.17 * wide, 0.12), (0.06, 0.165 * wide, 0.12)], col=low, seg=16)
    n = len(m.tris)
    tz = 0.42
    m.loft([(0.0, 0.075, 0.078), (-0.2, 0.068, 0.07), (-tz, 0.055, 0.058)], at=(0.085 * wide, 0.0, 0.0),
           col=low, seg=12, rot=(-90, 0, 0))
    m.sph(0.058, at=(0.085 * wide, 0.0, tz), col=low)
    m.loft([(0.0, 0.054, 0.056), (-0.2, 0.05, 0.055), (-0.44, 0.042, 0.045)], at=(0.085 * wide, 0.0, tz),
           col=low, seg=12)
    m.box(0.09, 0.07, 0.24, at=(0.085 * wide, -HIP[1] + 0.04, tz + 0.06), col=L["shoe"], kind=GLOSS, bev=0.025, seg=2)
    m.mirror_x(n)
    # --- torso: waist to shoulders, the neck on top ---
    m.on("torso", top_kind)
    belly = L.get("belly", 0.0)
    m.loft([(0.0, 0.16 * wide + belly * 0.5, 0.11 + belly), (0.12, 0.165 * wide + belly * 0.4, 0.115 + belly),
            (0.26, 0.18 * wide, 0.12 + belly * 0.4), (0.36, 0.19 * wide, 0.11), (0.42, 0.16 * wide, 0.085),
            (0.45, 0.07, 0.06)], col=top, seg=18)
    for sx in (-1, 1):
        m.sph(0.06, at=(sx * sh * 0.95, 0.395, -0.005), col=top, scale=(1.0, 0.8, 1.0))
    m.on("torso", SKIN)
    m.cyl(0.045, 0.1, at=(0, 0.47, 0.0), axis="y", col=skin, seg=12)
    for spec in L.get("torso_extra", ()):
        spec(m)
    # --- head ---
    m.on("head", SKIN)
    hy = 0.13
    m.sph(0.108, at=(0, hy, 0.0), col=skin, scale=(0.94 * L.get("head_w", 1.0), 1.12, 1.0), seg=22, rings=14)
    m.sph(0.07, at=(0, hy - 0.06, 0.03), col=skin, scale=(1.0, 0.8, 1.0), seg=16, rings=10)  # jaw and chin
    _face(m, skin, hy, L.get("eyes", (0.16, 0.11, 0.08)), L.get("brow", L["hair"]), L.get("lips", (0.6, 0.3, 0.28)))
    for spec in L.get("head_extra", ()):
        spec(m, hy)
    # --- arms ---
    sleeve, fsleeve = L.get("sleeve", top), L.get("fsleeve", top)
    for side, sx in (("l", 1), ("r", -1)):
        m.on("uarm_" + side, L.get("sleeve_kind", top_kind))
        m.loft([(0.02, 0.058, 0.058), (-0.12, 0.056, 0.055), (-UA, 0.048, 0.048)], col=sleeve, seg=12)
        m.on("farm_" + side, L.get("fsleeve_kind", L.get("sleeve_kind", top_kind)))
        m.sph(0.048, col=fsleeve, seg=12, rings=8)
        m.loft([(0.0, 0.046, 0.046), (-0.12, 0.042, 0.04), (-FA + 0.01, 0.034, 0.032)], col=fsleeve, seg=12)
        _hand(m, "hand_" + side, skin, L.get("cuff"), L.get("cuff_kind", CLOTH))
    return m


# the looks of the four (original characters)
def _mabel_head(m: Model, hy: float) -> None:
    grey = (0.8, 0.79, 0.77)
    m.on("head", HAIR)
    m.lathe([(0.0, 0.124), (0.05, 0.12), (0.09, 0.1), (0.114, 0.062), (0.122, 0.02), (0.12, -0.02)],
            at=(0, hy + 0.002, -0.01), col=grey, rot=(-34, 0, 0), seg=24)
    m.sph(0.052, at=(0, hy + 0.1, -0.075), col=grey, seg=14, rings=10)  # the bun
    m.ring(0.03, 0.006, at=(0, hy + 0.12, -0.06), col=(0.7, 0.68, 0.66), rot=(60, 0, 0))
    m.on("head", METAL)
    gold = (0.72, 0.58, 0.3)
    for sx in (-1, 1):
        m.ring(0.024, 0.0028, at=(sx * 0.04, hy + 0.008, 0.115), col=gold, rot=(90, 0, 0), seg=18)
        m.bar((sx * 0.064, hy + 0.012, 0.112), (sx * 0.1, hy + 0.012, 0.01), 0.0022, col=gold, seg=5)
    m.bar((-0.016, hy + 0.012, 0.118), (0.016, hy + 0.012, 0.118), 0.0022, col=gold, seg=5)
    m.on("head", GLOSS)
    for sx in (-1, 1):
        m.sph(0.008, at=(sx * 0.107, hy - 0.03, 0.0), col=(0.95, 0.93, 0.88))


def _mabel_torso(m: Model) -> None:
    m.on("torso", CLOTH)
    m.lathe([(0.058, 0.415), (0.066, 0.44), (0.062, 0.462), (0.05, 0.466)], col=(0.94, 0.9, 0.82), seg=16)  # blouse
    m.on("torso", GLOSS)
    for k in range(13):
        a = math.radians(-60 + k * 10)
        m.sph(0.0085, at=(math.sin(a) * 0.07, 0.4 - math.cos(a) * 0.035, 0.065 + math.cos(a) * 0.035),
              col=(0.95, 0.93, 0.88), seg=8, rings=6)
    m.on("torso", MATTE)
    for k in range(4):
        m.sph(0.009, at=(0.0, 0.33 - k * 0.075, 0.125 - k * 0.004), col=(0.85, 0.75, 0.5), scale=(1, 1, 0.5))


def _bill_head(m: Model, hy: float) -> None:
    hair = (0.42, 0.34, 0.27)
    m.on("head", HAIR)
    m.lathe([(0.0, 0.118), (0.06, 0.112), (0.1, 0.085), (0.118, 0.04), (0.12, -0.01), (0.115, -0.05)],
            at=(0, hy - 0.005, -0.02), col=hair, rot=(-45, 0, 0), seg=24)
    m.sph(0.085, at=(0, hy - 0.075, 0.045), col=hair, scale=(1.18, 0.95, 0.85), seg=18, rings=12)  # the beard
    m.sph(0.03, at=(0, hy - 0.035, 0.1), col=(0.38, 0.3, 0.24), scale=(1.6, 0.6, 0.7), seg=12, rings=8)
    for sx in (-1, 1):
        m.box(0.04, 0.014, 0.014, at=(sx * 0.042, hy + 0.04, 0.1), col=(0.36, 0.28, 0.22), bev=0.005,
              rot=(0, 0, -sx * 10))
    m.on("head", CLOTH)
    cap = (0.3, 0.27, 0.22)
    m.sph(0.122, at=(0, hy + 0.075, -0.005), col=cap, scale=(1.02, 0.5, 1.08), seg=22, rings=12)
    m.box(0.16, 0.016, 0.07, at=(0, hy + 0.06, 0.12), col=(0.26, 0.23, 0.19), bev=0.007, rot=(-8, 0, 0), top=(0.9, 1))
    m.sph(0.012, at=(0, hy + 0.135, 0.0), col=(0.24, 0.21, 0.18))


def _bill_torso(m: Model) -> None:
    m.on("torso", CLOTH)
    for sx in (-1, 1):  # braces over the shirt
        m.box(0.035, 0.44, 0.012, at=(sx * 0.075, 0.2, 0.135), col=(0.2, 0.18, 0.16), bev=0.004, rot=(-4, 0, 0))
    m.loft([(0.4, 0.075, 0.06, 0.0, 0.04), (0.45, 0.06, 0.05, 0.0, 0.02)], col=(0.56, 0.1, 0.09), seg=12)


def _rosa_head(m: Model, hy: float) -> None:
    hair = (0.13, 0.08, 0.06)
    m.on("head", HAIR)
    m.lathe([(0.0, 0.126), (0.06, 0.121), (0.1, 0.097), (0.121, 0.05), (0.125, 0.0), (0.12, -0.035)],
            at=(0, hy + 0.002, -0.01), col=hair, rot=(-36, 0, 0), seg=24)
    m.sph(0.06, at=(0.035, hy + 0.088, 0.062), col=hair, scale=(1.25, 0.4, 0.55), seg=14, rings=8, rot=(0, 0, -14))
    m.loft([(0.0, 0.035, 0.035), (-0.08, 0.045, 0.04, 0.0, -0.03), (-0.2, 0.035, 0.03, 0.0, -0.05),
            (-0.28, 0.015, 0.015, 0.0, -0.04)], at=(0, hy + 0.12, -0.08), col=hair, seg=12, rot=(-35, 0, 0))
    m.on("head", METAL)
    m.ring(0.03, 0.006, at=(0, hy + 0.125, -0.085), col=(0.8, 0.62, 0.25), rot=(-30, 0, 0))
    for sx in (-1, 1):
        m.ring(0.018, 0.0028, at=(sx * 0.106, hy - 0.05, 0.0), col=(0.88, 0.7, 0.3), rot=(0, 0, 90), seg=16)


def _rosa_torso(m: Model) -> None:
    m.on("torso", KNIT)
    m.lathe([(0.06, 0.4), (0.062, 0.45), (0.058, 0.52), (0.05, 0.525)], col=(0.8, 0.58, 0.16), seg=16)


def _theo_head(m: Model, hy: float) -> None:
    hair = (0.1, 0.07, 0.05)
    m.on("head", HAIR)
    m.lathe([(0.0, 0.122), (0.06, 0.118), (0.1, 0.092), (0.118, 0.05), (0.12, 0.0)], at=(0, hy + 0.004, -0.012),
            col=hair, rot=(-30, 0, 0), seg=22)
    import random
    rnd = random.Random(7)
    for _ in range(26):  # curls
        a, b = rnd.uniform(0, math.tau), rnd.uniform(0.0, 1.25)
        x, y, z = math.sin(b) * math.cos(a), math.cos(b), math.sin(b) * math.sin(a)
        if (z > 0.35 and y < 0.8) or y < 0.25:
            continue
        m.sph(0.03, at=(x * 0.115, hy + 0.02 + y * 0.115, -0.015 + z * 0.115), col=hair, seg=8, rings=6)


def _theo_torso(m: Model) -> None:
    m.on("torso", CLOTH)
    m.lathe([(0.058, 0.415), (0.066, 0.44), (0.062, 0.462), (0.05, 0.466)], col=(0.93, 0.93, 0.9), seg=16)
    m.box(0.07, 0.09, 0.02, at=(0.0, 0.385, 0.078), col=(0.93, 0.93, 0.9), bev=0.006, rot=(-30, 0, 0))
    m.box(0.022, 0.1, 0.01, at=(0.0, 0.35, 0.11), col=(0.55, 0.16, 0.14), bev=0.003, rot=(-18, 0, 0))


LOOK = {
    "mabel": dict(title="Mabel", skin=(0.93, 0.76, 0.66), top=(0.16, 0.42, 0.44), top_kind=KNIT,
                  low=(0.3, 0.28, 0.32), shoe=(0.2, 0.12, 0.1), hair=(0.8, 0.79, 0.77), brow=(0.62, 0.6, 0.58),
                  wide=0.93, lips=(0.7, 0.36, 0.4), head_extra=(_mabel_head,), torso_extra=(_mabel_torso,),
                  cuff=(0.14, 0.38, 0.4), cuff_kind=KNIT),
    "bill": dict(title="Bill", skin=(0.86, 0.6, 0.47), top=(0.6, 0.13, 0.1), top_kind=PLAID, low=(0.2, 0.26, 0.38),
                shoe=(0.25, 0.15, 0.08), hair=(0.42, 0.34, 0.27), wide=1.12, belly=0.035, head_w=1.06,
                lips=(0.55, 0.3, 0.26), head_extra=(_bill_head,), torso_extra=(_bill_torso,), cuff=(0.55, 0.12, 0.1),
                cuff_kind=PLAID),
    "rosa": dict(title="Rosa", skin=(0.72, 0.5, 0.36), top=(0.82, 0.6, 0.17), top_kind=KNIT, low=(0.16, 0.15, 0.18),
                 shoe=(0.1, 0.08, 0.08), hair=(0.13, 0.08, 0.06), wide=0.95, lips=(0.62, 0.18, 0.2),
                 eyes=(0.12, 0.07, 0.04), head_extra=(_rosa_head,), torso_extra=(_rosa_torso,),
                 cuff=(0.78, 0.56, 0.15), cuff_kind=KNIT),
    "theo": dict(title="Theo", skin=(0.95, 0.8, 0.68), top=(0.22, 0.38, 0.26), top_kind=KNIT, low=(0.5, 0.42, 0.3),
                 shoe=(0.3, 0.18, 0.1), hair=(0.1, 0.07, 0.05), lips=(0.66, 0.38, 0.34), sleeve=(0.93, 0.93, 0.9),
                 sleeve_kind=CLOTH, fsleeve=(0.95, 0.8, 0.68), fsleeve_kind=SKIN, head_extra=(_theo_head,),
                 torso_extra=(_theo_torso,), cuff=(0.93, 0.93, 0.9)),
}


if __name__ == "__main__":
    which = sys.argv[sys.argv.index("--") + 3:] if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 3 \
        else ["room", "table", "chair", "lamp"]  # (the game's players are made from parts.py's modules now)
    for name in which:
        if name == "room":
            room().save(OUT, PREVIEW, ao_reach=0.7, ao_strength=0.7)
        elif name == "table":
            table().save(OUT, PREVIEW, ao_reach=0.25)
        elif name == "chair":
            chair().save(OUT, PREVIEW, ao_reach=0.15)
        elif name == "lamp":
            lamp().save(OUT, PREVIEW, ao_reach=0.12, ao_strength=0.5)
        else:
            player(name).save(OUT, PREVIEW, ao_reach=0.06, ao_each_part=True, ao_strength=0.75)
