"""The five agents of BREACH POINT, the hands of the player's own view and the charge, as low-poly meshes (original
designs).

    blender -b --factory-startup --python agents.py -- <out folder> [<preview folder>]

An agent is fifteen rigid parts, each modelled round its own joint (x right, y up, z forward, metres) so the game can
pose it with one transform a part: the pelvis and the chest round their middles, the head round its middle, a limb
hanging down (-y) from its upper joint, a foot round the ankle, a hand round what it holds. ACCENT surfaces take the
agent's colour in the game, TEAM surfaces the side's."""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import ACCENT, GLASS, GLOW, MATTE, METAL, TEAM, Model, args  # noqa: E402

OUT, PREVIEW = args()
Model.skin = {MATTE: "weave", METAL: "metal", TEAM: "polymer", ACCENT: "weave", (0.85, 0.65, 0.52): "",
              (0.78, 0.58, 0.46): "", (0.07, 0.07, 0.085): "rubber", (0.1, 0.1, 0.12): "leather",
              (0.14, 0.15, 0.18): "polymer", (0.36, 0.38, 0.42): "metal"}
PARTS = ("pelvis", "chest", "head", "thigh_r", "shin_r", "foot_r", "thigh_l", "shin_l", "foot_l", "uarm_r", "farm_r",
         "hand_r", "uarm_l", "farm_l", "hand_l")
THIGH, SHIN, UARM, FARM = 0.46, 0.44, 0.235, 0.25
SKIN, BLACK, DARK, STEEL, WHITE = (0.85, 0.65, 0.52), (0.07, 0.07, 0.085), (0.14, 0.15, 0.18), (0.36, 0.38, 0.42), (1, 1, 1)
BOOT, BRASS, STRAP = (0.1, 0.1, 0.12), (0.78, 0.6, 0.25), (0.2, 0.19, 0.17)
LOOK = {  # suit, second suit tone, armour, shoulder width
    "kite": ((0.5, 0.44, 0.34), (0.3, 0.29, 0.27), (0.2, 0.21, 0.24), 0.2),
    "fuse": ((0.27, 0.29, 0.22), (0.38, 0.36, 0.26), (0.17, 0.17, 0.16), 0.21),
    "murk": ((0.2, 0.19, 0.25), (0.13, 0.13, 0.17), (0.11, 0.11, 0.14), 0.2),
    "echo": ((0.2, 0.26, 0.3), (0.29, 0.34, 0.37), (0.13, 0.16, 0.19), 0.195),
    "bulwark": ((0.2, 0.23, 0.31), (0.3, 0.33, 0.4), (0.24, 0.26, 0.31), 0.235),
}


# the shape of each limb down its length: (how far down, wider, deeper, set forward) -- muscle, not a tube
SHAPE = {"thigh": ((0.0, 0.94, 1.0, 0.0), (0.14, 1.06, 1.12, 0.004), (0.45, 1.0, 1.1, 0.008), (0.8, 0.97, 1.0, 0.004),
                   (1.0, 1.0, 1.02, 0.0)),
         "shin": ((0.0, 1.0, 1.04, 0.0), (0.22, 1.1, 1.26, -0.014), (0.5, 1.04, 1.12, -0.01), (0.82, 0.96, 0.98, 0.0),
                  (1.0, 1.0, 1.04, 0.0)),
         "uarm": ((0.0, 1.0, 1.04, 0.0), (0.3, 1.06, 1.16, 0.004), (0.7, 1.0, 1.04, 0.0), (1.0, 1.0, 1.0, 0.0)),
         "farm": ((0.0, 1.0, 1.0, 0.0), (0.22, 1.12, 1.1, 0.0), (0.65, 1.0, 0.94, 0.0), (1.0, 1.02, 0.86, 0.0))}


def limb(m: Model, part: str, other: str, ln: float, r0: float, r1: float, col: tuple, extra=None) -> None:  # noqa: ANN001
    """A limb hanging from the origin, shaped like one, with a round joint at its top so a bend shows no gap;
    ``extra(m)`` adds what it wears; then the same mirrored for the left."""
    n = len(m.tris)
    m.on(part)
    rings = []
    for t, kx, kz, fz in SHAPE[part.split("_")[0]]:
        r = r0 + (r1 - r0) * t
        rings.append((-ln * t, r * kx, r * kz, 0.0, fz))
    m.loft(rings, col=col, seg=12)
    m.sph(r0 * 0.98, col=col, seg=12, rings=8)
    if extra:
        extra(m)
    m.mirror_x(n, other)


def body(name: str) -> Model:
    suit, suit2, arm, wide = LOOK[name]
    m = Model(name, PARTS)
    m.meta.update(thigh=THIGH, shin=SHIN, uarm=UARM, farm=FARM, wide=wide)
    big = name == "bulwark"
    # --- pelvis (round the hip joint) ---
    m.on("pelvis")
    m.loft([(-0.05, 0.13, 0.09), (0.0, 0.168, 0.106), (0.07, 0.172, 0.106), (0.135, 0.158, 0.1)], col=suit, seg=14)
    m.box(0.345, 0.05, 0.215, at=(0, 0.115, 0), col=STRAP, bev=0.01)  # the belt
    m.box(0.06, 0.04, 0.02, at=(0, 0.115, 0.108), col=STEEL, bev=0.004, kind=METAL)
    for sx in (-1, 1):
        m.box(0.06, 0.085, 0.045, at=(sx * 0.12, 0.085, 0.105), col=arm, bev=0.01)
        m.box(0.045, 0.1, 0.09, at=(sx * 0.185, 0.07, -0.01), col=arm, bev=0.012)
    m.box(0.13, 0.09, 0.05, at=(0, 0.08, -0.11), col=arm, bev=0.012)
    # --- chest (round its middle; the neck is at +0.25) ---
    m.on("chest")
    m.loft([(-0.25, wide * 0.78, 0.098), (-0.15, wide * 0.76, 0.094), (-0.06, wide * 0.86, 0.108)], col=suit,
           seg=14)  # the waist
    m.loft([(-0.08, wide * 0.84, 0.106), (0.02, wide * 0.99, 0.124, 0.0, 0.004), (0.12, wide * 1.02, 0.126, 0.0, 0.002),
            (0.19, wide * 0.96, 0.108), (0.225, wide * 0.62, 0.078)], col=suit2, seg=14)  # the ribs and shoulders
    m.cyl(0.055, 0.09, at=(0, 0.245, -0.005), axis="y", col=SKIN if name not in ("murk", "bulwark") else arm, seg=9)
    m.box(wide * 1.5, 0.27, 0.05, at=(0, 0.045, 0.118), col=arm, bev=0.016, top=(1.08, 1.0))  # the front plate
    m.box(wide * 1.18, 0.12, 0.012, at=(0, 0.09, 0.146), col=WHITE, bev=0.004, kind=ACCENT)
    m.box(wide * 1.45, 0.25, 0.045, at=(0, 0.05, -0.118), col=arm, bev=0.016)
    for sx in (-1, 1):
        m.box(0.05, 0.022, 0.24, at=(sx * wide * 0.62, 0.215, 0.0), col=STRAP, bev=0.006)  # shoulder straps
        m.box(0.13, 0.062, 0.19, at=(sx * (wide + 0.035), 0.19, 0), col=WHITE, bev=0.022, kind=TEAM)  # shoulder: the side
        m.box(0.07, 0.07, 0.04, at=(sx * 0.07, -0.12, 0.118), col=suit if big else STRAP, bev=0.01)  # pouches
    # --- head (round its middle) ---
    m.on("head")
    m.sph(0.105, at=(0, 0.0, 0.0), col=SKIN, scale=(0.95, 1.12, 1.02), seg=12, rings=8)
    m.box(0.05, 0.03, 0.03, at=(0, -0.03, 0.1), col=(0.78, 0.58, 0.46), bev=0.01)  # a nose and a jaw line
    # --- legs ---
    def thigh_wear(m: Model) -> None:
        m.box(0.07, 0.16, 0.13, at=(0.075, -0.2, 0.0), col=arm, bev=0.014)
        m.box(0.02, 0.05, 0.14, at=(0.0, -0.13, 0.0), col=STRAP, bev=0.004)
        m.box(0.165, 0.022, 0.17, at=(0.0, -0.13, 0.0), col=STRAP, bev=0.006)

    def shin_wear(m: Model) -> None:
        m.box(0.115, 0.12, 0.06, at=(0, 0.0, 0.06), col=arm, bev=0.02)  # the knee pad
        m.box(0.105, 0.2, 0.04, at=(0, -0.2, 0.052), col=arm, bev=0.014)
        m.lathe([(0.066, -SHIN + 0.02), (0.07, -SHIN + 0.14), (0.064, -SHIN + 0.16)], col=BOOT, seg=9)

    limb(m, "thigh_r", "thigh_l", THIGH, 0.092 if not big else 0.1, 0.07, suit, thigh_wear)
    limb(m, "shin_r", "shin_l", SHIN, 0.068, 0.055, suit2, shin_wear)
    n = len(m.tris)
    m.on("foot_r")
    m.prof([(-0.075, -0.012), (0.165, -0.012), (0.175, 0.012), (0.13, 0.055), (0.04, 0.085), (-0.07, 0.09)], 0.115,
           col=BOOT, bev=0.016)
    m.box(0.12, 0.016, 0.255, at=(0, -0.008, 0.048), col=BLACK, bev=0.004)
    m.mirror_x(n, "foot_l")
    # --- arms ---
    def farm_wear(m: Model) -> None:
        m.box(0.085, 0.15, 0.03, at=(0.0, -0.12, 0.04), col=arm, bev=0.01)
        m.lathe([(0.047, -FARM + 0.045), (0.05, -FARM + 0.005)], col=BLACK, seg=9)

    def uarm_wear(m: Model) -> None:
        m.sph(0.066 if not big else 0.075, at=(0, 0.0, 0), col=suit2, seg=10, rings=6)
        m.box(0.02, 0.07, 0.1, at=(0.052, -0.1, 0), col=WHITE, bev=0.006, kind=TEAM)

    limb(m, "uarm_r", "uarm_l", UARM, 0.058 if not big else 0.066, 0.047, suit, uarm_wear)
    limb(m, "farm_r", "farm_l", FARM, 0.05, 0.04, suit2, farm_wear)
    n = len(m.tris)
    m.on("hand_r")
    m.box(0.075, 0.085, 0.09, at=(0, 0.0, 0.0), col=BLACK, bev=0.022)
    m.box(0.08, 0.03, 0.05, at=(0, 0.035, -0.01), col=arm, bev=0.008)
    m.box(0.028, 0.05, 0.05, at=(-0.04, 0.02, 0.03), col=BLACK, bev=0.01)  # the thumb
    m.mirror_x(n, "hand_l")
    return m


def finish(m: Model) -> None:
    w = m.meta["wide"] + 0.02
    m.rest = {"pelvis": (0, 0.92, 0), "chest": (0, 1.28, 0), "head": (0, 1.66, 0), "thigh_r": (0.1, 0.92, 0),
              "shin_r": (0.1, 0.46, 0), "foot_r": (0.1, 0.012, 0), "thigh_l": (-0.1, 0.92, 0), "shin_l": (-0.1, 0.46, 0),
              "foot_l": (-0.1, 0.012, 0), "uarm_r": (w, 1.45, 0), "farm_r": (w, 1.215, 0), "hand_r": (w, 0.93, 0),
              "uarm_l": (-w, 1.45, 0), "farm_l": (-w, 1.215, 0), "hand_l": (-w, 0.93, 0)}
    m.save(OUT, PREVIEW, ao_reach=0.16, ao_each_part=True)


def kite() -> None:
    """The runner: a peaked cap, flying goggles, a scarf out behind, a lift unit on the back."""
    m = body("kite")
    m.on("head")
    m.lathe([(0.112, 0.03), (0.108, 0.075), (0.075, 0.125), (0.0, 0.14)], col=(0.24, 0.23, 0.22), seg=12)
    m.box(0.17, 0.014, 0.1, at=(0, 0.04, 0.13), col=(0.2, 0.19, 0.18), bev=0.005, rot=(10, 0, 0))
    for sx in (-1, 1):
        m.cyl(0.036, 0.03, at=(sx * 0.045, 0.01, 0.098), col=DARK, seg=10, bev=0.004)
        m.cyl(0.028, 0.004, at=(sx * 0.045, 0.01, 0.114), col=(1.0, 0.7, 0.3), seg=10, kind=GLASS)
    m.box(0.215, 0.026, 0.2, at=(0, 0.012, -0.005), col=WHITE, bev=0.008, kind=ACCENT)  # the goggle strap
    m.on("chest")
    m.lathe([(0.085, 0.2), (0.1, 0.235), (0.09, 0.275), (0.07, 0.285)], col=WHITE, seg=10, kind=ACCENT)  # the scarf
    m.prof([(-0.1, 0.26), (-0.3, 0.2), (-0.42, 0.05), (-0.4, 0.03), (-0.27, 0.12), (-0.1, 0.19)], 0.09, col=WHITE,
           bev=0.006, kind=ACCENT, at=(0.05, 0, 0))
    m.box(0.2, 0.22, 0.09, at=(0, 0.04, -0.18), col=DARK, bev=0.025)  # the lift unit
    for sx in (-1, 1):
        m.cyl(0.04, 0.2, at=(sx * 0.07, 0.0, -0.2), axis="y", col=STEEL, seg=10, bev=0.008, kind=METAL)
        m.cyl(0.03, 0.01, at=(sx * 0.07, -0.103, -0.2), axis="y", col=WHITE, seg=10, kind=GLOW)
    finish(m)


def fuse() -> None:
    """The breacher: a blast helmet with a wide visor, charges across the chest, tanks on the back."""
    m = body("fuse")
    m.on("head")
    m.lathe([(0.118, -0.06), (0.126, 0.02), (0.112, 0.09), (0.07, 0.135), (0.0, 0.15)], col=(0.3, 0.3, 0.26), seg=12)
    m.box(0.19, 0.085, 0.03, at=(0, 0.01, 0.108), col=(1.0, 0.85, 0.3), bev=0.012, kind=GLASS)
    m.box(0.215, 0.022, 0.05, at=(0, 0.062, 0.105), col=WHITE, bev=0.006, kind=ACCENT)
    m.box(0.16, 0.06, 0.06, at=(0, -0.075, 0.085), col=DARK, bev=0.016)  # the chin guard
    for sx in (-1, 1):
        m.cyl(0.03, 0.03, at=(sx * 0.12, -0.02, 0.0), axis="x", col=DARK, seg=8)
    m.on("chest")
    m.box(0.07, 0.42, 0.03, at=(0, 0.02, 0.15), col=STRAP, bev=0.006, rot=(0, 0, 38))  # the bandolier
    for i in range(5):
        k = -0.14 + i * 0.07
        m.box(0.05, 0.05, 0.035, at=(k * math.sin(math.radians(38)) * -1.0, 0.02 + k * math.cos(math.radians(38)),
                                     0.168), col=WHITE, bev=0.008, rot=(0, 0, 38), kind=ACCENT)
    m.box(0.27, 0.3, 0.1, at=(0, 0.02, -0.185), col=(0.3, 0.27, 0.2), bev=0.03)
    for sx in (-1, 1):
        m.cyl(0.05, 0.3, at=(sx * 0.075, 0.04, -0.25), axis="y", col=(0.4, 0.38, 0.3), seg=10, bev=0.012)
        m.cyl(0.052, 0.03, at=(sx * 0.075, 0.12, -0.25), axis="y", col=WHITE, seg=10, kind=ACCENT)
        m.cyl(0.018, 0.04, at=(sx * 0.075, 0.2, -0.25), axis="y", col=BRASS, seg=8, kind=METAL)
    finish(m)


def murk() -> None:
    """The fog-layer: a deep hood, a two-filter mask with lit lenses, long coat tails."""
    m = body("murk")
    m.on("head")
    m.lathe([(0.1, -0.13), (0.135, -0.06), (0.14, 0.03), (0.118, 0.105), (0.06, 0.15), (0.0, 0.16)], col=WHITE, seg=12,
            kind=ACCENT, arc=250.0, rot=(0, -125 + 90, 0))
    m.sph(0.125, at=(0, 0.02, -0.03), col=WHITE, scale=(1.0, 1.1, 1.0), seg=12, rings=8, kind=ACCENT)
    m.box(0.13, 0.1, 0.06, at=(0, -0.045, 0.085), col=DARK, bev=0.022)  # the mask
    for sx in (-1, 1):
        m.cyl(0.034, 0.05, at=(sx * 0.07, -0.06, 0.09), col=BLACK, seg=10, bev=0.006, rot=(0, sx * 35, 0))
        m.cyl(0.02, 0.012, at=(sx * 0.04, 0.02, 0.1), col=WHITE, seg=8, kind=GLOW)
    m.on("pelvis")
    for sx in (-1, 1):  # the coat's tails
        m.prof([(-0.1, 0.12), (0.06, 0.12), (0.03, -0.38), (-0.12, -0.42)], 0.022, col=LOOK["murk"][0], bev=0.008,
               at=(sx * 0.18, 0, 0))
    m.box(0.3, 0.5, 0.022, at=(0, -0.15, -0.115), col=LOOK["murk"][0], bev=0.008, rot=(6, 0, 0))
    m.cyl(0.035, 0.1, at=(0.13, 0.04, -0.13), axis="y", col=STEEL, seg=10, bev=0.008, kind=METAL)
    m.cyl(0.036, 0.02, at=(0.13, 0.06, -0.13), axis="y", col=WHITE, seg=10, kind=ACCENT)
    m.on("chest")
    m.lathe([(0.11, 0.17), (0.15, 0.2), (0.13, 0.26), (0.085, 0.27)], col=WHITE, seg=12, kind=ACCENT)  # the cowl
    finish(m)


def echo() -> None:
    """The listener: a lit visor band, a headset with a mast, a radio pack with a whip aerial."""
    m = body("echo")
    m.on("head")
    m.lathe([(0.108, 0.02), (0.106, 0.07), (0.075, 0.12), (0.0, 0.132)], col=(0.12, 0.13, 0.15), seg=12)  # cropped hair
    m.box(0.2, 0.04, 0.05, at=(0, 0.015, 0.095), col=WHITE, bev=0.014, kind=GLOW)  # the visor
    m.box(0.215, 0.06, 0.1, at=(0, 0.015, 0.05), col=DARK, bev=0.016)
    m.box(0.235, 0.022, 0.03, at=(0, 0.12, -0.01), col=DARK, bev=0.008)  # the band over the top
    for sx in (-1, 1):
        m.cyl(0.042, 0.036, at=(sx * 0.108, 0.0, -0.01), axis="x", col=DARK, seg=10, bev=0.008)
        m.cyl(0.02, 0.008, at=(sx * 0.128, 0.0, -0.01), axis="x", col=WHITE, seg=8, kind=ACCENT)
        m.bar((sx * 0.108, 0.03, -0.01), (sx * 0.108, 0.125, -0.01), 0.008, col=DARK)
    m.bar((-0.12, 0.02, -0.02), (-0.13, 0.2, -0.05), 0.004, col=STEEL, kind=METAL)
    m.on("chest")
    m.box(0.2, 0.26, 0.08, at=(0, 0.04, -0.175), col=DARK, bev=0.022)  # the radio
    m.box(0.12, 0.05, 0.012, at=(0, 0.1, -0.218), col=WHITE, bev=0.004, kind=GLOW)
    m.box(0.03, 0.03, 0.012, at=(-0.06, 0.0, -0.218), col=WHITE, bev=0.004, kind=ACCENT)
    m.bar((0.07, 0.15, -0.19), (0.1, 0.72, -0.24), 0.005, col=STEEL, kind=METAL)
    m.sph(0.012, at=(0.1, 0.72, -0.24), col=WHITE, seg=6, rings=4, kind=GLOW)
    m.box(0.012, 0.3, 0.012, at=(0.0, 0.03, 0.146), col=WHITE, bev=0.003, kind=GLOW, rot=(0, 0, 0))
    m.on("pelvis")
    for sx in (-1, 1):
        m.cyl(0.03, 0.02, at=(sx * 0.1, 0.03, 0.118), col=DARK, seg=10, bev=0.004)
        m.cyl(0.014, 0.004, at=(sx * 0.1, 0.03, 0.13), col=WHITE, seg=8, kind=GLOW)
    finish(m)


def bulwark() -> None:
    """The anchor: a sealed helm with a lit slit, a gorget, slab pauldrons, a guard plate on the left forearm."""
    m = body("bulwark")
    m.on("head")
    m.sph(0.132, at=(0, 0.02, -0.005), col=LOOK["bulwark"][2], scale=(1.0, 1.08, 1.06), seg=12, rings=8)
    m.box(0.18, 0.2, 0.05, at=(0, -0.02, 0.118), col=(0.17, 0.19, 0.23), bev=0.02, top=(0.9, 1.0))  # the face plate
    m.box(0.14, 0.018, 0.012, at=(0, 0.02, 0.146), col=WHITE, bev=0.003, kind=GLOW)
    m.box(0.016, 0.07, 0.012, at=(0, -0.03, 0.146), col=WHITE, bev=0.003, kind=GLOW)
    m.box(0.05, 0.1, 0.24, at=(0, 0.115, -0.01), col=WHITE, bev=0.014, kind=ACCENT)  # the crest
    m.on("chest")
    m.lathe([(0.12, 0.19), (0.15, 0.215), (0.14, 0.27), (0.11, 0.275)], col=LOOK["bulwark"][2], seg=12)  # the gorget
    for sx in (-1, 1):
        m.box(0.19, 0.09, 0.25, at=(sx * 0.275, 0.215, 0), col=WHITE, bev=0.03, kind=ACCENT, rot=(0, 0, -sx * 14))
        m.box(0.2, 0.03, 0.26, at=(sx * 0.27, 0.165, 0), col=LOOK["bulwark"][2], bev=0.01, rot=(0, 0, -sx * 14))
    m.box(0.34, 0.2, 0.06, at=(0, 0.06, 0.135), col=LOOK["bulwark"][2], bev=0.02)
    m.box(0.3, 0.3, 0.08, at=(0, 0.04, -0.17), col=LOOK["bulwark"][2], bev=0.025)
    m.on("farm_l")
    m.box(0.03, 0.3, 0.2, at=(-0.06, -0.12, 0.0), col=WHITE, bev=0.012, kind=ACCENT)
    m.box(0.034, 0.2, 0.1, at=(-0.064, -0.12, 0.0), col=LOOK["bulwark"][2], bev=0.01)
    finish(m)


def hands() -> None:
    """What the player sees of its own agent: two sleeves (hanging -y from the elbow) and two gloves."""
    m = Model("hands", ("farm_r", "hand_r", "farm_l", "hand_l"))
    n = len(m.tris)
    m.on("farm_r")
    m.loft([(0.0, 0.05, 0.05), (-0.09, 0.056, 0.054), (-0.26, 0.047, 0.043), (-0.4, 0.04, 0.034)],
           col=(0.24, 0.26, 0.31), seg=16)
    m.lathe([(0.0435, -0.33), (0.0445, -0.345)], col=(0.2, 0.19, 0.17), seg=14)  # the cuff strap
    m.box(0.07, 0.2, 0.026, at=(0, -0.24, 0.036), col=DARK, bev=0.008)
    m.box(0.074, 0.02, 0.03, at=(0, -0.2, 0.036), col=WHITE, bev=0.004, kind=ACCENT)
    m.lathe([(0.041, -0.36), (0.044, -0.4)], col=BLACK, seg=10)
    m.mirror_x(n, "farm_l")
    n = len(m.tris)
    m.on("hand_r")
    m.loft([(-0.05, 0.03, 0.03), (-0.02, 0.034, 0.036), (0.03, 0.034, 0.037), (0.048, 0.028, 0.03)], col=BLACK,
           seg=12)  # the palm and the back of the hand
    m.box(0.062, 0.03, 0.04, at=(0, 0.034, -0.014), col=DARK, bev=0.009)  # the knuckle guard
    for i in range(4):  # fingers round the grip: two joints each, the tips tucked back
        y = 0.033 - i * 0.0205
        m.cyl(0.0098, 0.05, at=(0.002, y, 0.04), axis="x", col=BLACK, seg=8, bev=0.003)
        m.cyl(0.0092, 0.046, at=(0.002, y - 0.002, 0.056), axis="x", col=BLACK, seg=8, bev=0.003)
        m.box(0.012, 0.012, 0.012, at=(0.0, y, 0.046), col=DARK, bev=0.003, rot=(0, 0, 0))
    m.cyl(0.011, 0.05, at=(-0.034, 0.03, 0.022), axis="z", col=BLACK, seg=8, bev=0.003)  # the thumb, along the gun
    m.mirror_x(n, "hand_l")
    m.meta.update(farm=0.4)
    m.rest = {"farm_r": (0.15, 0.4, 0), "hand_r": (0.15, -0.06, 0), "farm_l": (-0.15, 0.4, 0), "hand_l": (-0.15, -0.06, 0)}
    m.save(OUT, PREVIEW, ao_reach=0.08, ao_each_part=True)


def charge() -> None:
    """The charge: a cased block on feet, a keypad and a display, a lamp, an aerial. It stands on the origin."""
    m = Model("charge", ("body", "lamp"))
    m.box(0.42, 0.15, 0.27, at=(0, 0.1, 0), col=(0.17, 0.18, 0.21), bev=0.03)
    for sx in (-1, 1):
        m.box(0.03, 0.17, 0.29, at=(sx * 0.15, 0.1, 0), col=(0.3, 0.31, 0.35), bev=0.008, kind=METAL)  # the bands
        for sz in (-1, 1):
            m.box(0.06, 0.03, 0.05, at=(sx * 0.16, 0.012, sz * 0.09), col=BLACK, bev=0.008)
        m.cyl(0.03, 0.2, at=(sx * 0.215, 0.1, 0.0), col=(0.78, 0.33, 0.2), seg=10, bev=0.008)  # the sticks on its flanks
        m.cyl(0.032, 0.02, at=(sx * 0.215, 0.1, 0.06), col=BLACK, seg=10)
        m.cyl(0.032, 0.02, at=(sx * 0.215, 0.1, -0.06), col=BLACK, seg=10)
    m.box(0.22, 0.03, 0.15, at=(-0.02, 0.185, 0), col=(0.26, 0.27, 0.31), bev=0.008)  # the console
    m.box(0.1, 0.008, 0.05, at=(-0.05, 0.203, 0.035), col=(0.25, 0.9, 0.55), bev=0.002, kind=GLOW)  # the display
    for i in range(3):
        for j in range(2):
            m.box(0.022, 0.008, 0.02, at=(-0.085 + i * 0.03, 0.203, -0.02 - j * 0.028), col=(0.6, 0.62, 0.66), bev=0.003)
    m.bar((0.16, 0.17, -0.08), (0.17, 0.46, -0.1), 0.006, col=STEEL, kind=METAL)
    m.bar((-0.1, 0.19, 0.06), (0.09, 0.2, 0.07), 0.006, col=(0.8, 0.2, 0.2))  # a wire
    m.bar((0.09, 0.2, 0.07), (0.215, 0.13, 0.06), 0.006, col=(0.8, 0.2, 0.2))
    m.box(0.07, 0.02, 0.07, at=(0.09, 0.19, -0.01), col=BLACK, bev=0.006)
    m.on("lamp", GLOW)
    m.cyl(0.026, 0.03, at=(0.09, 0.21, -0.01), axis="y", col=WHITE, seg=10, bev=0.008)
    m.save(OUT, PREVIEW, ao_reach=0.12)


kite()
fuse()
murk()
echo()
bulwark()
hands()
charge()
