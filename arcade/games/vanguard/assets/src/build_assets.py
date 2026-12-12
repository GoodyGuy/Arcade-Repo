"""Builds every Vanguard mesh. Run headless from the program root (rig.json first, see export_rig.py):

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup
        --python app/arcade/games/vanguard/assets/src/build_assets.py -- [out folder] [picture folder] [names ...]

Writes hero_<id>.npz (seven heroes, each with its weapon on the GUN joint; the light model the game draws at a
distance), hero_<id>_hi.npz (the near model: hands with fingers, modelled faces, folds, kit; group heroes_hi), view_<id>.npz (the weapon and both hands as
the player sees them; both come from heroes.py), cart.npz and the landmarks clock.npz, dome.npz, idol.npz, mill.npz into the game's assets folder, and one
turntable picture per group into the picture folder so the shapes can be looked at. All designs are the game's own.
Axes: right, up, forward, in metres; a hero stands 1.8 tall before the game scales it."""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
from kit import TEAM, Kit, mix, shade, turntable  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = args[0] if args else os.path.join(HERE, "..")
PICS = args[1] if len(args) > 1 else OUT
ONLY = set(args[2:])  # groups (heroes, views, cart, landmarks) and single names (hero_wren) to build; none: everything
from heroes import RIGS, hero, view  # noqa: E402

RIG = RIGS["heroes"]
DARK = (34, 36, 44)


def clear():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


# --- the escort cart and the landmarks ------------------------------------------------------------------------------
def cart():
    """A brass pressure tank on a hover flatcar, 2 m wide and 3.8 m long, its front toward +forward."""
    st, br, dk, gl, cy = (84, 90, 108), (214, 160, 84), (50, 54, 66), (255, 200, 90), (120, 220, 255)
    K = Kit()
    K.box((0, 0.5, 0), (2.0, 0.24, 3.8), st, bevel=0.07, gloss=0.5)
    K.box((0, 0.33, 0), (1.5, 0.2, 3.3), dk, bevel=0.05)
    K.box((0, 0.635, 0), (1.7, 0.04, 3.5), (120, 90, 66), bevel=0.01)  # the deck's planks
    for f in (-1, 1):
        K.box((0, 0.5, f * 1.95), (1.5, 0.18, 0.14), dk, bevel=0.04)  # buffers
        for sx in (-1, 1):
            K.tube([(sx * 0.55, 0.5, f * 1.98), (sx * 0.55, 0.5, f * 2.12)], [0.1, 0.13], st, n=10, gloss=0.7)
            K.box((sx * 0.8, 0.27, f * 1.3), (0.5, 0.2, 0.95), dk, bevel=0.08)  # hover pods
            K.box((sx * 0.8, 0.155, f * 1.3), (0.32, 0.05, 0.66), cy, bevel=0.02, emis=1.8)
            K.rod((sx * 0.62, 0.62, f * 0.75), (sx * 0.62, 1.0, f * 0.75), 0.05, dk, n=8)  # cradle posts
        K.tube([(-0.62, 1.0, f * 0.75), (0.62, 1.0, f * 0.75)], [(0.06, 0.09)] * 2, dk, n=6, power=4)
    K.tube([(0, 1.4, -1.25), (0, 1.4, 1.25)], [0.74, 0.74], br, n=18, gloss=0.85)
    for f in (-1, 1):
        K.ball((0, 1.4, f * 1.25), (0.74, 0.74, 0.42), shade(br, 0.95), gloss=0.85, seg=18, rings=8)
        K.tube([(0, 1.4, f * 0.62 - 0.05), (0, 1.4, f * 0.62 + 0.05)], [0.775, 0.775], dk, n=18)
    for i in range(10):
        a = i * math.pi / 5
        K.ball((math.cos(a) * 0.5, 1.4 + math.sin(a) * 0.5, 1.6), 0.035, dk, seg=6, rings=4)  # rivets on the dome
    K.tube([(0, 2.1, 0), (0, 2.34, 0), (0, 2.34, 0), (0, 2.4, 0)], [0.2, 0.2, 0.26, 0.26], dk, n=12)
    K.ball((0, 2.46, 0), (0.15, 0.13, 0.15), TEAM, seg=12, rings=8)
    K.tube([(0.3, 2.05, -0.6), (0.3, 2.5, -0.6), (0.3, 2.56, -0.6)], [0.07, 0.07, 0.1], dk, n=8)  # the valve stack
    K.tube([(0, 1.4, 1.64), (0, 1.4, 1.7)], [0.2, 0.2], (240, 240, 230), n=14, emis=0.5)  # the gauge
    K.box((0, 1.47, 1.71), (0.02, 0.14, 0.01), (200, 40, 40), bevel=0.0, rot=(0, 0.6, 0))
    for sx in (-1, 1):
        K.box((sx * 0.99, 0.66, 0), (0.05, 0.07, 3.5), gl, bevel=0.015, emis=0.9)
        K.box((sx * 0.9, 0.9, 1.75), (0.14, 0.2, 0.14), dk, bevel=0.03)
        K.ball((sx * 0.9, 0.9, 1.83), (0.05, 0.07, 0.02), gl, emis=2.2)
        K.tube([(sx * 0.3, 1.9, 0.9), (sx * 0.62, 1.6, 0.9), (sx * 0.7, 1.0, 0.9)], [0.04] * 3, (160, 110, 70), n=6,
               gloss=0.8)
    return K


def clock():
    """Lantern Quay's harbour clock: 11.6 m of brick and stone with four lit faces and a lantern under its cap."""
    stone, brick, dark, gold, cu = (214, 208, 196), (170, 96, 82), (52, 60, 84), (255, 190, 90), (96, 168, 150)
    K = Kit()
    K.box((0, 0.3, 0), (2.4, 0.6, 2.4), stone, bevel=0.08)
    K.box((0, 0.8, 0), (2.0, 0.5, 2.0), shade(stone, 0.92), bevel=0.06)
    K.tube([(0, 1.0, 0), (0, 4.9, 0)], [(0.82, 0.82), (0.7, 0.7)], brick, n=4, power=8.0, caps=(False, False))
    for sx in (-1, 1):
        for sz in (-1, 1):
            K.tube([(sx * 0.8, 1.0, sz * 0.8), (sx * 0.69, 4.9, sz * 0.69)], [0.13, 0.11], stone, n=6)  # quoins
    for q in range(4):
        a = q * math.pi / 2
        c, s = math.cos(a), math.sin(a)
        for u in (2.0, 3.4):
            K.box((c * 0.76, u, s * 0.76), (0.34, 0.7, 0.08), (255, 214, 130), bevel=0.02, rot=(0, 0, a + math.pi / 2),
                  emis=1.1)
            K.box((c * 0.78, u + 0.4, s * 0.78), (0.44, 0.1, 0.1), stone, bevel=0.03, rot=(0, 0, a + math.pi / 2))
        K.tube([(c * 0.9, 6.0, s * 0.9), (c * 0.97, 6.0, s * 0.97)], [0.62, 0.62], dark, n=16)
        K.tube([(c * 0.96, 6.0, s * 0.96), (c * 0.99, 6.0, s * 0.99)], [0.54, 0.54], (250, 244, 224), n=16, emis=1.0)
        K.box((c * 1.0, 6.17, s * 1.0), (0.05, 0.36, 0.03), dark, bevel=0.0, rot=(0, 0, a + math.pi / 2))
        K.box((c * 1.0, 6.0, s * 1.0), (0.3, 0.05, 0.03), dark, bevel=0.0, rot=(0, 0, a + math.pi / 2))
        K.rod((c * 0.8 - s * 0.8, 7.25, s * 0.8 + c * 0.8), (c * 0.8 - s * 0.8, 9.1, s * 0.8 + c * 0.8), 0.07, dark)
    K.box((0, 4.98, 0), (1.9, 0.26, 1.9), dark, bevel=0.06)
    K.box((0, 6.0, 0), (1.75, 1.9, 1.75), stone, bevel=0.08)
    K.box((0, 7.1, 0), (2.15, 0.26, 2.15), dark, bevel=0.06)
    K.ball((0, 8.15, 0), (0.6, 0.72, 0.6), gold, emis=1.5, seg=12, rings=8)  # the lantern
    for u in (7.55, 8.75):
        K.tube([(0, u, 0), (0, u + 0.08, 0)], [0.34, 0.34], dark, n=12)
    K.tube([(0, 9.1, 0), (0, 9.3, 0), (0, 10.1, 0), (0, 10.5, 0)], [(1.45, 1.45), (1.3, 1.3), (0.5, 0.5), (0.08, 0.08)],
           cu, n=4, power=6.0, gloss=0.7)
    K.rod((0, 10.4, 0), (0, 11.4, 0), 0.04, dark)
    K.box((0, 11.1, 0.1), (0.04, 0.3, 0.7), gold, bevel=0.01, emis=0.6)  # the weather vane
    return K


def dome():
    """Frostline's observatory: a 5 m drum and dome with its shutter open and the telescope looking out (+forward)."""
    white, steel, wall = (236, 240, 248), (96, 106, 126), (206, 212, 226)
    K = Kit()
    r = 5.0
    K.tube([(0, 0, 0), (0, 3.2, 0)], [r, r], wall, n=28, caps=(False, True))
    K.tube([(0, 3.15, 0), (0, 3.45, 0)], [r * 1.05, r * 1.05], steel, n=28)
    K.ball((0, 3.4, 0), r * 0.98, white, gloss=0.6, seg=28, rings=14, cut=0.0)
    for sx in (-1, 1):  # the shutter's rails and the dark slot between them
        K.tube([(sx * 1.0, 3.4 + r * 1.0 * math.sin(q), r * 1.0 * math.cos(q)) for q in
                [i * math.pi / 16 for i in range(1, 14)]], [0.16] * 13, steel, n=6)
    K.tube([(0, 3.4 + r * 0.99 * math.sin(q), r * 0.99 * math.cos(q)) for q in [i * math.pi / 16 for i in range(1, 9)]],
           [(0.95, 0.06)] * 8, (30, 36, 56), n=4, power=8.0)
    K.tube([(0, 4.4, 0.6), (0, 6.6, 3.4), (0, 7.2, 4.2)], [0.62, 0.62, 0.72], (220, 226, 240), n=14, gloss=0.7)
    K.tube([(0, 7.18, 4.18), (0, 7.22, 4.23)], [0.6, 0.6], (120, 200, 255), n=14, emis=1.0)
    for q in range(8):
        a = q * math.pi / 4 + 0.4
        if abs(math.sin(a)) < 0.3 and math.cos(a) > 0:
            continue
        K.box((math.sin(a) * r * 1.0, 1.9, math.cos(a) * r * 1.0), (0.9, 1.3, 0.12), (255, 206, 120), bevel=0.03,
              rot=(0, 0, math.pi / 2 - a), emis=1.0)
    K.box((0, 1.2, r * 1.0), (1.5, 2.4, 0.2), steel, bevel=0.05)  # the door
    K.box((0, 2.55, r * 1.02), (1.9, 0.3, 0.5), (236, 240, 248), bevel=0.1)
    K.rod((r * 0.7, 0, -r * 0.8), (r * 0.7, 5.4, -r * 0.8), 0.05, steel)
    K.ball((r * 0.7, 5.4, -r * 0.8), 0.16, (255, 80, 70), emis=2.0, seg=8, rings=6)
    return K


def idol():
    """Mossgate's great stone head, 10.4 m tall, looking +forward, moss on its brow and jewels in its eyes."""
    st, dk, moss, jade, gold = (190, 180, 150), (140, 132, 112), (84, 140, 78), (120, 255, 210), (236, 190, 80)
    K = Kit()
    K.box((0, 1.0, 0), (7.4, 2.0, 5.0), dk, bevel=0.35, taper=(0.86, 0.9))  # shoulders
    K.tube([(0, 1.9, 0), (0, 3.0, 0.1), (0, 5.2, 0.25), (0, 7.4, 0.1), (0, 8.3, 0)],
           [(2.3, 1.9), (2.7, 2.2), (2.85, 2.35), (2.7, 2.25), (2.5, 2.1)], st, n=14, power=3.2,
           cols=[shade(st, 0.8), st, st, st, shade(st, 0.9)])
    K.box((0, 8.9, 0), (6.2, 1.4, 5.0), dk, bevel=0.3)  # the crown, in three steps
    K.box((0, 9.9, 0), (4.6, 0.9, 3.8), st, bevel=0.25)
    K.box((0, 10.5, 0), (2.6, 0.5, 2.4), dk, bevel=0.2)
    for i in range(7):
        K.box(((i - 3) * 0.86, 8.9, 2.52), (0.5, 0.9, 0.16), shade(st, 1.05), bevel=0.08)
    K.box((0, 7.25, 2.3), (5.2, 0.75, 0.8), dk, bevel=0.22, rot=(0.2, 0, 0))  # brow
    K.tube([(0, 6.9, 2.4), (0, 5.4, 2.95), (0, 4.5, 3.05), (0, 4.3, 2.5)], [(0.42, 0.3), (0.56, 0.4), (0.8, 0.45),
                                                                           (0.7, 0.3)], st, n=8, power=3.0)  # nose
    K.tube([(-1.5, 3.5, 2.42), (0, 3.3, 2.62), (1.5, 3.5, 2.42)], [(0.25, 0.3)] * 3, dk, n=6, power=3.0)  # mouth
    K.box((0, 2.55, 2.3), (3.2, 1.0, 0.8), st, bevel=0.3)  # chin
    for sx in (-1, 1):
        K.box((sx * 1.45, 6.3, 2.42), (1.25, 0.72, 0.4), (40, 36, 40), bevel=0.15)
        K.ball((sx * 1.45, 6.3, 2.6), (0.34, 0.24, 0.12), jade, emis=2.4, seg=10, rings=6)
        K.tube([(sx * 2.9, 6.9, 0.2), (sx * 3.25, 5.2, 0.3), (sx * 3.1, 3.3, 0.3)], [(0.4, 0.8), (0.5, 0.95), (0.4, 0.6)],
               dk, n=8, power=3.0)  # ears
        K.ball((sx * 3.15, 2.8, 0.35), 0.5, gold, gloss=0.9, seg=10, rings=7)
        K.tube([(sx * 2.0, 6.0, 2.25), (sx * 2.2, 4.4, 2.2)], [(0.12, 0.05)] * 2, shade(st, 0.72), n=4)  # weathering
    for dx, du, dz, w in ((-1.7, 9.7, 0.6, 1.3), (1.3, 10.42, 0.3, 1.1), (2.5, 9.66, 1.2, 0.9), (-2.7, 7.75, 2.2, 0.7),
                          (0.4, 9.66, 2.1, 0.8), (-3.2, 2.1, 1.6, 1.0), (3.0, 2.1, 0.8, 1.2)):
        K.ball((dx, du, dz), (w, 0.28, w * 0.9), moss, seg=8, rings=5)
    return K


def mill():
    """Amberfield's windmill: a 9.4 m stone tower that narrows upward, a timber gallery round it, a red boat cap and
    four lattice sails (13 m across) on its +forward face, the tail pole down the back."""
    stone, dk, wood, red, cloth, gold = (224, 210, 182), (150, 132, 112), (136, 94, 62), (170, 70, 52), \
        (244, 236, 216), (255, 204, 120)
    K = Kit()
    K.tube([(0, 0, 0), (0, 0.9, 0)], [3.35, 3.2], dk, n=12)
    K.tube([(0, 0.9, 0), (0, 5.0, 0), (0, 9.3, 0)], [3.0, 2.5, 2.0], stone, n=12, caps=(False, True),
           cols=[shade(stone, 0.86), stone, shade(stone, 1.04)])
    K.tube([(0, 5.0, 0), (0, 5.12, 0)], [2.58, 2.58], dk, n=12)  # a string course
    K.tube([(0, 3.5, 0), (0, 3.68, 0)], [4.1, 4.1], wood, n=12)  # the gallery, its struts, posts and rail
    for i in range(12):
        a = i * math.tau / 12 + math.pi / 12
        s, c = math.sin(a), math.cos(a)
        K.rod((s * 2.6, 2.3, c * 2.6), (s * 3.9, 3.5, c * 3.9), 0.07, shade(wood, 0.8))
        K.rod((s * 3.95, 3.68, c * 3.95), (s * 3.95, 4.62, c * 3.95), 0.055, wood)
        a2 = a + math.tau / 12
        for u in (4.62, 4.15):
            K.rod((s * 3.95, u, c * 3.95), (math.sin(a2) * 3.95, u, math.cos(a2) * 3.95), 0.04, wood)
    K.box((0, 1.15, 3.0), (1.3, 2.3, 0.3), shade(wood, 0.75), bevel=0.05)  # the door and its stone frame
    K.box((0, 2.42, 3.0), (1.8, 0.28, 0.42), dk, bevel=0.06)
    K.box((0, 4.72, 2.62), (1.0, 1.9, 0.24), shade(wood, 0.75), bevel=0.05)  # the gallery door
    for a, u, r in ((1.2, 6.4, 2.36), (-1.2, 6.4, 2.36), (2.6, 2.2, 2.9), (-2.6, 2.2, 2.9), (0.0, 7.6, 2.24),
                    (math.pi, 6.9, 2.3), (2.0, 4.9, 2.56), (-2.0, 4.9, 2.56)):
        s, c = math.sin(a), math.cos(a)
        K.box((s * r, u, c * r), (0.62, 0.9, 0.16), gold, bevel=0.03, rot=(0, 0, -a), emis=1.0)
        K.box((s * (r + 0.03), u + 0.52, c * (r + 0.03)), (0.84, 0.16, 0.22), dk, bevel=0.03, rot=(0, 0, -a))
        K.box((s * (r + 0.03), u - 0.5, c * (r + 0.03)), (0.8, 0.1, 0.26), dk, bevel=0.03, rot=(0, 0, -a))
    K.tube([(0, 9.25, 0), (0, 9.5, 0)], [2.3, 2.3], dk, n=12)  # the cap on its curb
    K.ball((0, 9.5, -0.2), (2.25, 2.1, 2.75), red, gloss=0.35, seg=14, rings=10, cut=0.0)
    K.ball((0, 11.62, -0.2), 0.2, gold, seg=8, rings=6, gloss=0.8)
    K.tube([(0, 10.2, 1.4), (0, 10.2, 3.0)], [0.36, 0.29], dk, n=10)  # the wind shaft
    H = (0.0, 10.2, 3.12)
    K.piv = [(0.0, 0.0, 0.0), H]
    K.part(1)  # the hub and the sails turn together about the shaft (the game spins joint 1 about its forward axis)
    K.tube([(0, 10.2, 2.98), (0, 10.2, 3.25)], [0.3, 0.27], dk, n=10)
    K.ball((0, 10.2, 3.3), 0.3, gold, seg=8, rings=6, gloss=0.8)
    for i in range(4):  # the sails: a stock, a lattice on its trailing side, cloth on the inner half
        q = 0.42 + i * math.pi / 2
        d = (math.sin(q), math.cos(q))
        p = (math.cos(q), -math.sin(q))

        def at(r, w, z=0.0):
            return (H[0] + d[0] * r + p[0] * w, H[1] + d[1] * r + p[1] * w, H[2] + z)

        K.rod(at(-0.5, 0), at(6.5, 0), 0.1, wood)
        K.rod(at(1.3, 1.45), at(6.4, 1.45), 0.045, wood)
        K.rod(at(1.3, -0.4), at(6.4, -0.4), 0.04, wood)
        for k in range(8):
            r = 1.3 + k * 5.1 / 7
            K.rod(at(r, -0.4), at(r, 1.45), 0.035, wood)
        K.box(at(2.75, 0.74, 0.03), (1.36, 2.8, 0.03), cloth, bevel=0.0, rot=(0, q, 0))
    K.part(0)
    K.rod((0, 9.9, -2.6), (0, 4.6, -5.4), 0.09, wood)  # the tail pole that turns the cap, and its braces
    for sx in (-1, 1):
        K.rod((sx * 1.7, 9.7, -1.2), (0, 6.6, -4.35), 0.06, wood)
    K.rod((0, 4.6, -5.4), (0, 3.68, -4.0), 0.06, wood)
    return K


JOBS = {"heroes": [("hero_" + h, lambda h=h: hero(h), 2.1) for h in RIG],
        "heroes_hi": [("hero_" + h + "_hi", lambda h=h: hero(h, hi=True), 2.1) for h in RIG],
        "views": [("view_" + h, lambda h=h: view(h), 1.2) for h in RIG],
        "cart": [("cart", cart, 4.4)],
        "landmarks": [("clock", clock, 12.5), ("dome", dome, 12.5), ("idol", idol, 12.5), ("mill", mill, 19.0)]}

for group, jobs in JOBS.items():
    jobs = [j for j in jobs if not ONLY or group in ONLY or j[0] in ONLY]
    if not jobs:
        continue
    clear()
    print(group)
    obs = []
    for name, make, _h in jobs:
        K = make()
        big = group in ("landmarks", "cart")
        obs.append(K.save(os.path.join(OUT, name + ".npz"), name, floor=0.0 if group != "views" else None,
                          ao_reach=(1.6 if group == "landmarks" else 0.8) if big else 0.45))
    turntable(obs, os.path.join(PICS, f"turntable_{group}.png"), height=jobs[0][2], per_row=4 if len(jobs) > 3 else 3,
              aspect=0.62 if group == "heroes" else 1.0)
print("done")
