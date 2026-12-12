"""Vanguard's environment kit: the pieces that dress the maps' plain walls (see ../../dress.py). Headless Blender:

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup
        --python app/arcade/games/vanguard/assets/src/envkit.py -- [out folder] [picture folder]

Writes env_<piece>.npz into the game's assets folder and one turntable picture. Every piece is the game's own design.
Axes: right (along the wall), up, forward (out of the wall), in metres; a piece's origin lies on the wall. Most pieces
are white or light so the game can tint them with the colour of the wall, roof or tree they belong to."""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
from kit import Kit, _v, shade, turntable  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = args[0] if args else os.path.join(HERE, "..")
PICS = args[1] if len(args) > 1 else OUT
METAL = 3
PLASTER, WOOD, STONE, TILE, ROCK, LEAF = 8, 9, 10, 11, 12, 13  # surface kinds of the scenery (gfx.py, the mesh shader)
W = (255, 255, 255)


def extrude(K, prof, x0, x1, col, gloss=0.15):
    """The closed outline ``prof`` [(forward, up), ...] pulled from right = x0 to x1, with both ends closed."""
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(prof, prof[1:] + prof[:1]))
    sgn = 1.0 if area > 0 else -1.0
    ends = [[K.bm.verts.new(_v((x, u, f))) for f, u in prof] for x in (x0, x1)]
    out = []
    n = len(prof)
    for i in range(n):
        (f0, u0), (f1, u1) = prof[i], prof[(i + 1) % n]
        nf, nu = (u1 - u0) * sgn, -(f1 - f0) * sgn
        out.append(K._quad([ends[0][i], ends[0][(i + 1) % n], ends[1][(i + 1) % n], ends[1][i]], _v((0, nu, nf)), col,
                           gloss, 0.0))
    out.append(K._quad(ends[0], _v((-1, 0, 0)), col, gloss, 0.0))
    out.append(K._quad(ends[1], _v((1, 0, 0)), col, gloss, 0.0))
    K._faces([f for f in out if f], col, gloss, 0.0)
    return K


def lump(seed, amount=0.2):
    """A deform for a blob: lumps and flats, the same every run."""
    a, b, c = 1.3 + seed * 0.71, 2.1 + seed * 1.37, 0.4 + seed * 2.3

    def f(x, y, z):
        k = 1.0 + amount * (math.sin(2.9 * x + a) * math.sin(2.3 * z + b) + 0.6 * math.sin(3.7 * y + c + 1.7 * x)
                            + 0.4 * math.sin(5.1 * z + a + 2.2 * y))
        return x * k, y * (0.92 + 0.5 * amount * math.sin(2.0 * x + c)), z * k
    return f


# --- the pieces ------------------------------------------------------------------------------------------------------
def cornice():
    """One metre of moulding under the roof line (its top is the top of the wall)."""
    K = Kit().m(PLASTER)
    return extrude(K, [(0.0, -0.44), (0.045, -0.44), (0.05, -0.36), (0.11, -0.29), (0.115, -0.2), (0.2, -0.1),
                       (0.21, 0.0), (0.0, 0.0)], -0.5, 0.5, W)


def eave():
    """One metre of tiled eave: it hangs 0.42 m over the wall and climbs back over the roof's edge."""
    K = Kit().m(TILE)
    extrude(K, [(0.0, -0.03), (0.4, -0.075), (0.43, 0.0), (-0.5, 0.34), (-0.5, 0.0)], -0.5, 0.5, shade(W, 0.9), gloss=0.3)
    for x in (-0.333, 0.0, 0.333):  # the cover tiles
        K.rod((x, 0.345, -0.5), (x, 0.012, 0.44), 0.06, W, n=4, gloss=0.35)
    K.rod((-0.5, -0.01, 0.43), (0.5, -0.01, 0.43), 0.045, shade(W, 0.82), n=5, gloss=0.3)
    return K


def eave_corner():
    """The hip that closes two eaves at an outside corner (the building lies at right < 0, forward < 0)."""
    K = Kit().m(TILE)
    e, s, lo = 0.43, 0.34 / 0.93, -0.06
    col = shade(W, 0.9)
    p = {k: K.bm.verts.new(_v(v)) for k, v in {
        "o": (0, e * s, 0), "x": (e, 0, 0), "f": (0, 0, e), "c": (e, 0, e),
        "ol": (0, lo, 0), "xl": (e, lo, 0), "fl": (0, lo, e), "cl": (e, lo, e)}.items()}
    faces = [K._quad([p["o"], p["x"], p["c"]], _v((0.4, 1, 0)), col, 0.3, 0.0),
             K._quad([p["o"], p["c"], p["f"]], _v((0, 1, 0.4)), col, 0.3, 0.0),
             K._quad([p["x"], p["xl"], p["cl"], p["c"]], _v((1, 0, 0)), col, 0.3, 0.0),
             K._quad([p["f"], p["fl"], p["cl"], p["c"]], _v((0, 0, 1)), col, 0.3, 0.0),
             K._quad([p["ol"], p["xl"], p["cl"], p["fl"]], _v((0, -1, 0)), col, 0.3, 0.0)]
    K._faces([f for f in faces if f], col, 0.3, 0.0)
    K.rod((0, e * s + 0.01, 0), (e, 0.012, e), 0.06, W, n=5, gloss=0.35)  # the hip tile
    K.rod((0, -0.01, e), (e, -0.01, e), 0.045, shade(W, 0.82), n=6, gloss=0.3)
    K.rod((e, -0.01, 0), (e, -0.01, e), 0.045, shade(W, 0.82), n=6, gloss=0.3)
    return K


def coping():
    """One metre of coping stone along the top of a wall with no tiled roof."""
    K = Kit().m(STONE)
    return extrude(K, [(-0.14, 0.0), (0.07, 0.0), (0.09, 0.03), (0.09, 0.13), (0.06, 0.165), (-0.14, 0.165)],
                   -0.5, 0.5, W)


def plinth():
    """One metre of base course (0.44 m high; the game stretches it to the wall's own plinth)."""
    K = Kit().m(STONE)
    return extrude(K, [(0.0, 0.0), (0.07, 0.0), (0.07, 0.35), (0.035, 0.44), (0.0, 0.44)], -0.5, 0.5, W)


def nosing():
    """One metre of rounded edge for a step, a kerb or a low wall (the game scales its thickness)."""
    K = Kit().m(STONE)
    K.rod((-0.5, 0.0, 0.0), (0.5, 0.0, 0.0), 1.0, W, n=8)
    return K


def quoin():
    """One metre of round corner post (stretched to the height of the corner it softens)."""
    K = Kit().m(STONE)
    K.tube([(0, 0, 0), (0, 1, 0)], [0.13, 0.13], W, n=10)
    return K


def win():
    """The casing of a town house window (1.3 x 1.62 m of painted glass behind it): jambs, head, sill, hood, bars."""
    K = Kit().m(PLASTER)
    c = (250, 246, 236)
    for sx in (-1, 1):
        K.box((sx * 0.578, 0, 0.04), (0.145, 1.62, 0.08), c, bevel=0.0)
    K.box((0, 0.728, 0.04), (1.3, 0.165, 0.08), c, bevel=0.0)
    K.box((0, -0.728, 0.04), (1.3, 0.165, 0.08), c, bevel=0.0)
    K.box((0, -0.87, 0.085), (1.52, 0.1, 0.17), c, bevel=0.025)  # sill
    K.box((0, 0.875, 0.075), (1.48, 0.085, 0.15), c, bevel=0.025)  # hood
    K.box((0, 0, 0.022), (0.05, 1.3, 0.044), c, bevel=0.0)
    K.box((0, 0.2, 0.022), (1.02, 0.05, 0.044), c, bevel=0.0)
    return K


def win_arch():
    """The stone surround of a warehouse's arched light (1.2 wide, 2 high, a half-round head)."""
    K = Kit().m(STONE)
    c = (206, 202, 196)
    r = 0.66
    pts = [(-r, -1.0, 0.045), (-r, 0.4, 0.045)]
    pts += [(-r * math.cos(a), 0.4 + r * math.sin(a), 0.045) for a in [math.pi * i / 10 for i in range(1, 10)]]
    pts += [(r, 0.4, 0.045), (r, -1.0, 0.045)]
    K.tube(pts, [0.075] * len(pts), c, n=6, side=(0, 0, 1))
    K.box((0, -1.07, 0.08), (1.56, 0.13, 0.17), c, bevel=0.03)
    K.box((0, 1.08, 0.08), (0.2, 0.26, 0.15), shade(c, 1.08), bevel=0.02, taper=(1.35, 1.0))  # keystone
    K.m(METAL)
    K.box((0, -0.1, 0.02), (0.045, 1.9, 0.04), (58, 60, 70), bevel=0.0)
    for u in (-0.45, 0.2):
        K.box((0, u, 0.02), (1.2, 0.045, 0.04), (58, 60, 70), bevel=0.0)
    return K


def win_chalet():
    """The casing of a timber house's small window (0.84 x 1.12 m of painted glass)."""
    K = Kit().m(WOOD)
    c = (244, 238, 226)
    for sx in (-1, 1):
        K.box((sx * 0.47, 0, 0.035), (0.1, 1.32, 0.07), c, bevel=0.015)
    for su in (-1, 1):
        K.box((0, su * 0.61, 0.035), (1.04, 0.1, 0.07), c, bevel=0.015)
    K.box((0, 0, 0.02), (0.04, 1.12, 0.04), c, bevel=0.0)
    K.box((0, 0.17, 0.02), (0.84, 0.04, 0.04), c, bevel=0.0)
    return K


def shutter():
    """One louvred shutter leaf, 1 x 1 (the game sizes it to the window)."""
    K = Kit().m(WOOD)
    K.box((0, 0, 0.03), (1.0, 1.0, 0.05), shade(W, 0.86), bevel=0.0)
    for sx in (-1, 1):
        K.box((sx * 0.44, 0, 0.065), (0.12, 1.0, 0.03), W, bevel=0.0)
    for su in (-1, 1):
        K.box((0, su * 0.465, 0.065), (0.76, 0.07, 0.03), W, bevel=0.0)
    for i in range(5):
        K.box((0, -0.34 + i * 0.17, 0.062), (0.76, 0.1, 0.022), W, bevel=0.0, rot=(0.55, 0, 0))
    return K


def flowerbox():
    """A window box, 1.2 m, planted."""
    K = Kit().m(WOOD)
    K.box((0, -0.1, 0.13), (1.2, 0.2, 0.22), (150, 104, 72), bevel=0.02)
    K.box((0, 0.0, 0.13), (1.12, 0.03, 0.16), (70, 52, 44), bevel=0.0)
    K.m(LEAF)
    for i in range(4):
        x = -0.44 + i * 0.29
        K.blob((x, 0.09 + 0.03 * (i % 2), 0.13 + 0.03 * ((i * 3) % 2)), (0.19, 0.11, 0.12), (86, 150, 80), k=2,
               deform=lump(i, 0.25))
    for i, c in enumerate(((236, 70, 90), (250, 200, 80), (240, 110, 160), (236, 70, 90), (250, 236, 220),
                           (250, 200, 80), (240, 110, 160))):
        x = -0.5 + i * 0.165
        K.ball((x, 0.2 + 0.035 * ((i * 5) % 3), 0.15 + 0.05 * ((i * 2) % 3 - 1)), 0.055, c, seg=5, rings=3, emis=0.08)
    return K


def balcony():
    """A small stone balcony with an iron rail: 1.9 m wide, 0.8 deep; its floor is at height 0."""
    K = Kit().m(STONE)
    c = (236, 230, 216)
    K.box((0, -0.06, 0.4), (1.9, 0.12, 0.8), c, bevel=0.03)
    for sx in (-1, 1):
        K.box((sx * 0.72, -0.27, 0.22), (0.15, 0.32, 0.4), shade(c, 0.94), bevel=0.03, taper=(1.0, 1.7))
    K.m(METAL)
    iron = (52, 54, 64)
    f, h, w = 0.75, 0.95, 0.9
    for a, b in (((-w, h, f), (w, h, f)), ((-w, h, 0.02), (-w, h, f)), ((w, h, 0.02), (w, h, f)),
                 ((-w, 0.12, f), (w, 0.12, f))):
        K.rod(a, b, 0.028, iron, n=5, gloss=0.5)
    for i in range(9):
        x = -w + i * (2 * w / 8)
        K.rod((x, 0.0, f), (x, h, f), 0.016, iron, n=4, gloss=0.5)
    for sx in (-1, 1):
        for q in (0.26, 0.5):
            K.rod((sx * w, 0.0, q), (sx * w, h, q), 0.016, iron, n=4, gloss=0.5)
    return K


def rock(seed, size):
    """A rounded boulder, its flat back in the wall: (width, height, depth)."""
    def make():
        K = Kit().m(ROCK)
        K.blob((0, size[1] * 0.42, 0.0), (size[0] / 2, size[1] * 0.58, size[2]), W, p=2.6, k=3, deform=lump(seed, 0.17),
               colf=lambda x, y, z: shade(W, 0.86 + 0.14 * max(y, 0.0) + 0.06 * math.sin(7 * x + seed)))
        return K
    return make


def tree_a():
    """A town tree, 3.6 m: a leaning trunk, two boughs and a crown of soft clumps (the crown takes the tint)."""
    K = Kit().m(WOOD)
    bark = (128, 96, 70)
    K.tube([(0, 0, 0), (0.04, 0.7, 0.02), (-0.03, 1.5, 0.0), (0.02, 2.3, 0.03)], [0.2, 0.15, 0.13, 0.09], bark, n=8)
    K.tube([(-0.02, 1.4, 0.0), (-0.45, 1.95, 0.1), (-0.8, 2.3, 0.15)], [0.09, 0.07, 0.04], bark, n=6)
    K.tube([(0.0, 1.6, 0.0), (0.4, 2.1, -0.2), (0.7, 2.4, -0.35)], [0.08, 0.06, 0.04], bark, n=6)
    for q in range(5):  # root flare
        a = q * math.tau / 5 + 0.3
        K.tube([(math.cos(a) * 0.34, 0.0, math.sin(a) * 0.34), (math.cos(a) * 0.12, 0.3, math.sin(a) * 0.12)],
               [0.07, 0.05], bark, n=5)
    K.m(LEAF)
    for i, (x, u, f, s, k) in enumerate(((0.0, 2.95, 0.0, 1.05, 1.0), (-0.8, 2.6, 0.2, 0.72, 0.9),
                                         (0.75, 2.65, -0.3, 0.76, 1.08), (0.1, 2.6, 0.75, 0.66, 1.12),
                                         (-0.15, 2.7, -0.75, 0.68, 0.94), (0.45, 3.3, 0.25, 0.6, 1.16),
                                         (-0.45, 3.25, -0.2, 0.62, 1.05))):
        K.blob((x, u, f), (s, s * 0.8, s), shade(W, 0.8 * k), p=2.2, k=4, deform=lump(i + 3, 0.2),
               colf=lambda x, y, z, k=k: shade(W, k * (0.74 + 0.22 * max(y, -0.4))))
    return K


def tree_big():
    """A forest giant, 9 m: buttress roots, a thick trunk and a wide layered crown."""
    K = Kit().m(WOOD)
    bark = (112, 92, 72)
    K.tube([(0, 0, 0), (0.1, 2.0, 0.05), (-0.08, 4.4, 0.0), (0.05, 6.4, 0.06)], [0.62, 0.46, 0.38, 0.26], bark, n=10)
    for q in range(6):
        a = q * math.tau / 6 + 0.4
        K.tube([(math.cos(a) * 1.35, 0.0, math.sin(a) * 1.35), (math.cos(a) * 0.5, 0.8, math.sin(a) * 0.5),
                (math.cos(a) * 0.3, 1.8, math.sin(a) * 0.3)], [(0.12, 0.2), (0.16, 0.3), (0.1, 0.14)], bark, n=6)
    for a, b, c in (((-0.05, 4.2, 0), (-1.5, 5.6, 0.4), (-2.6, 6.2, 0.7)), ((0, 4.6, 0), (1.4, 5.9, -0.7), (2.4, 6.5, -1.2)),
                    ((0, 5.0, 0), (0.3, 6.2, 1.5), (0.5, 6.8, 2.4))):
        K.tube([a, b, c], [0.2, 0.14, 0.08], bark, n=6)
    K.m(LEAF)
    for i, (x, u, f, s, k) in enumerate(((0.0, 7.6, 0.0, 2.9, 1.0), (-2.4, 6.7, 0.8, 1.9, 0.88),
                                         (2.2, 6.9, -1.1, 2.0, 1.1), (0.5, 6.9, 2.4, 1.8, 1.16),
                                         (-0.7, 7.1, -2.3, 1.8, 0.94), (1.5, 8.4, 1.0, 1.5, 1.22),
                                         (-1.3, 8.3, -0.6, 1.6, 1.08))):
        K.blob((x, u, f), (s, s * 0.6, s), shade(W, 0.8 * k), p=2.2, k=4, deform=lump(i + 11, 0.2),
               colf=lambda x, y, z, k=k: shade(W, k * (0.72 + 0.24 * max(y, -0.4))))
    return K


def pine():
    """A mountain pine, 5 m: skirts of boughs that droop, each lighter on top (the game tints them)."""
    K = Kit().m(WOOD)
    K.tube([(0, 0, 0), (0, 1.6, 0), (0, 4.4, 0)], [0.17, 0.13, 0.04], (104, 76, 60), n=7)
    K.m(LEAF)
    for i in range(5):
        k = i / 4
        r, u = 1.35 - 0.95 * k, 0.95 + 0.82 * i
        cols = [shade(W, 0.66 + 0.08 * i), shade(W, 0.8 + 0.08 * i), shade(W, 0.98 + 0.06 * i)]
        K.tube([(0, u - 0.12, 0), (0, u + 0.12, 0), (0, u + 1.05 - 0.2 * k, 0)], [r, r * 0.86, 0.05], W, n=9, cols=cols,
               caps=(True, False))
    K.ball((0, 5.0, 0), (0.09, 0.2, 0.09), W, seg=6, rings=4)
    return K


PIECES = [("cornice", cornice, None), ("eave", eave, None), ("eave_corner", eave_corner, None),
          ("coping", coping, None), ("plinth", plinth, None), ("nosing", nosing, None), ("quoin", quoin, None),
          ("win", win, None), ("win_arch", win_arch, None), ("win_chalet", win_chalet, None), ("shutter", shutter, None),
          ("flowerbox", flowerbox, None), ("balcony", balcony, None),
          ("rock_a", rock(1, (1.5, 1.1, 0.3)), 0.0), ("rock_b", rock(2, (1.1, 1.5, 0.26)), 0.0),
          ("rock_c", rock(3, (2.0, 0.8, 0.34)), 0.0),
          ("tree_a", tree_a, 0.0), ("tree_big", tree_big, 0.0), ("pine", pine, 0.0)]

for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
obs = []
for name, make, floor in PIECES:
    obs.append(make().save(os.path.join(OUT, "env_" + name + ".npz"), "env_" + name, floor=floor, ao_reach=0.6))
turntable(obs, os.path.join(PICS, "turntable_envkit.png"), height=3.4, per_row=5)
print("done")
