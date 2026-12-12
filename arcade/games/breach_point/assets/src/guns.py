"""The thirteen weapons of BREACH POINT as low-poly meshes (original designs).

    blender -b --factory-startup --python guns.py -- <out folder> [<preview folder>]

Every gun sits as the game holds it: the grip at the origin, the barrel along +z, up +y, metres. Three rigid parts:
``body``, ``mag`` (drops out on a reload) and ``bolt`` (the slide, bolt or pump that kicks back on a shot). Surfaces
of kind ACCENT are white here and take the weapon's own colour in the game."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import ACCENT, GLASS, GLOW, MATTE, METAL, Model, args  # noqa: E402

DARK, STEEL, POLY, WOOD = (0.13, 0.14, 0.17), (0.34, 0.36, 0.4), (0.2, 0.21, 0.24), (0.5, 0.33, 0.19)
BLACK, WHITE, BRASS, RUBBER = (0.07, 0.07, 0.085), (1.0, 1.0, 1.0), (0.78, 0.6, 0.25), (0.1, 0.1, 0.11)
OUT, PREVIEW = args()
Model.skin = {MATTE: "metal", METAL: "metal", ACCENT: "paint", POLY: "polymer", WOOD: "wood", RUBBER: "rubber",
              BLACK: "polymer"}


def new(name: str) -> Model:
    return Model(name, ("body", "mag", "bolt"))


def done(m: Model, muzzle_z: float, muzzle_y: float, sight_y: float) -> None:
    m.meta.update(muzzle=[0.0, muzzle_y, muzzle_z], sight=sight_y)
    m.save(OUT, PREVIEW, ao_reach=0.07)


def grip(m: Model, col: tuple = POLY, w: float = 0.03, h: float = 0.1, rake: float = 0.03, z: float = 0.0) -> None:
    """A raked pistol grip under the origin, with a heel."""
    m.prof([(z - 0.022 - rake, -h), (z + 0.016 - rake, -h - 0.004), (z + 0.03, 0.0), (z - 0.022, 0.0)], w, col=col,
           bev=0.006)
    m.box(w * 0.86, 0.006, 0.042, at=(0, -h - 0.004, z - rake - 0.003), col=BLACK, bev=0.002)


def guard(m: Model, z0: float = 0.028, z1: float = 0.085, y: float = -0.038, col: tuple = DARK) -> None:
    """The trigger guard and the trigger."""
    m.box(0.012, 0.005, z1 - z0, at=(0, y, (z0 + z1) / 2), col=col, bev=0.001)
    m.box(0.012, -y, 0.005, at=(0, y / 2, z1), col=col, bev=0.001)
    m.box(0.006, 0.024, 0.005, at=(0, -0.016, z0 + 0.022), col=STEEL, bev=0.001, rot=(-18, 0, 0), kind=METAL)


def rail(m: Model, z0: float, z1: float, y: float, w: float = 0.02, col: tuple = DARK) -> None:
    """A toothed accessory rail."""
    m.box(w, 0.006, z1 - z0, at=(0, y + 0.003, (z0 + z1) / 2), col=col, bev=0.001)
    n = max(int((z1 - z0) / 0.016), 2)
    for i in range(n):
        m.box(w * 1.12, 0.005, 0.008, at=(0, y + 0.0085, z0 + (i + 0.5) * (z1 - z0) / n), col=col, bev=0.001)


def barrel(m: Model, z0: float, z1: float, y: float, r: float, col: tuple = STEEL, seg: int = 10) -> None:
    m.cyl(r, z1 - z0, at=(0, y, (z0 + z1) / 2), col=col, seg=seg, kind=METAL)
    m.cyl(r * 0.55, 0.004, at=(0, y, z1 + 0.0005), col=BLACK, seg=seg)


def can(m: Model, z0: float, z1: float, y: float, r: float, col: tuple = DARK) -> None:
    """A suppressor: a fat tube with end rings."""
    m.cyl(r, z1 - z0, at=(0, y, (z0 + z1) / 2), col=col, seg=12, bev=0.004)
    for z in (z0 + 0.02, z1 - 0.02):
        m.cyl(r * 1.06, 0.008, at=(0, y, z), col=BLACK, seg=12)
    m.cyl(r * 0.4, 0.004, at=(0, y, z1 + 0.0005), col=BLACK, seg=8)


def scope(m: Model, z0: float, z1: float, y: float, r: float, col: tuple = DARK, mounts: tuple = ()) -> None:
    mid = (z0 + z1) / 2
    m.cyl(r * 0.72, z1 - z0, at=(0, y, mid), col=col, seg=24)
    m.cyl(r, (z1 - z0) * 0.26, at=(0, y, z1 - (z1 - z0) * 0.13), col=col, seg=24, bev=0.003)
    m.cyl(r * 0.92, (z1 - z0) * 0.2, at=(0, y, z0 + (z1 - z0) * 0.1), col=col, seg=24, bev=0.003)
    m.cyl(r * 0.8, 0.003, at=(0, y, z1 + 0.001), col=(0.25, 0.45, 0.6), seg=24, kind=GLASS)
    m.cyl(r * 0.72, 0.003, at=(0, y, z0 - 0.001), col=(0.2, 0.3, 0.4), seg=24, kind=GLASS)
    m.lathe([(r * 0.74, 0.0), (r * 0.95, 0.0), (r * 0.95, 0.012), (r * 0.74, 0.012)], at=(0, y, z0 - 0.012), col=BLACK,
            seg=24, rot=(90, 0, 0))  # the rubber eye cup: a ring proud of the rear glass
    m.cyl(r * 0.42, 0.024, at=(0, y + r * 0.9, mid), axis="y", col=col, seg=8)
    m.cyl(r * 0.42, 0.024, at=(r * 0.9, y, mid), axis="x", col=col, seg=8)
    for z in mounts:  # a ring round the tube on a foot down to the rail
        m.cyl(r * 0.86, 0.018, at=(0, y, z), col=BLACK, seg=24)
        m.box(0.02, y - 0.092, 0.018, at=(0, (y + 0.092) / 2, z), col=BLACK, bev=0.002)


def sights(m: Model, z_rear: float, z_front: float, y: float, col: tuple = BLACK, dot: bool = True) -> None:
    for sx in (-0.008, 0.008):
        m.box(0.005, 0.012, 0.01, at=(sx, y + 0.006, z_rear), col=col, bev=0.001)
    m.box(0.004, 0.014, 0.008, at=(0, y + 0.007, z_front), col=col, bev=0.001)
    if dot:
        m.box(0.0045, 0.004, 0.002, at=(0, y + 0.011, z_front - 0.005), col=(0.3, 1.0, 0.5), bev=0.0, kind=GLOW)


def stripe(m: Model, z0: float, z1: float, y: float, w: float, h: float = 0.006) -> None:
    """The weapon's colour: a band proud of both flanks."""
    m.box(w, h, z1 - z0, at=(0, y, (z0 + z1) / 2), col=WHITE, bev=0.001, kind=ACCENT)


def magazine(m: Model, z: float, top: float, h: float, depth: float = 0.03, w: float = 0.022, lean: float = 0.0,
             curve: float = 0.0, col: tuple = STEEL) -> None:
    m.on("mag")
    if curve:
        m.prof([(z - depth / 2, top), (z + depth / 2, top), (z + depth / 2 + lean * 0.5 + curve * 0.3, top - h * 0.5),
                (z + depth / 2 + lean + curve, top - h), (z - depth / 2 + lean + curve, top - h - 0.006),
                (z - depth / 2 + lean * 0.5 + curve * 0.2, top - h * 0.5)], w, col=col, bev=0.003)
    else:
        m.prof([(z - depth / 2, top), (z + depth / 2, top), (z + depth / 2 + lean, top - h),
                (z - depth / 2 + lean, top - h)], w, col=col, bev=0.003)
    m.box(w * 1.12, 0.008, depth * 1.08, at=(0, top - h - 0.002, z + lean + curve), col=BLACK, bev=0.002)
    m.on("body")


def stock_frame(m: Model, z0: float, z1: float, y_top: float, y_bot: float, col: tuple = POLY, w: float = 0.026,
                pad: bool = True) -> None:
    """A skeleton stock: a top bar, a strut, a butt plate."""
    m.box(w * 0.7, 0.016, z1 - z0, at=(0, y_top - 0.008, (z0 + z1) / 2), col=col, bev=0.004)
    m.prof([(z0, y_top - 0.016), (z0 + 0.03, y_top - 0.016), (z1 - 0.02, y_bot + 0.012), (z1 - 0.05, y_bot + 0.012)],
           w * 0.55, col=col, bev=0.003)
    m.box(w, y_top - y_bot + 0.006, 0.022, at=(0, (y_top + y_bot) / 2, z0 + 0.011), col=col, bev=0.005)
    if pad:
        m.box(w * 1.05, y_top - y_bot + 0.012, 0.008, at=(0, (y_top + y_bot) / 2, z0 - 0.002), col=RUBBER, bev=0.003)


def stock_solid(m: Model, z0: float, z1: float, y_top: float, y_bot: float, col: tuple, w: float = 0.03,
                drop: float = 0.02) -> None:
    m.prof([(z1, y_top), (z0, y_top - drop), (z0, y_bot - drop), (z0 + 0.05, y_bot - drop), (z1, y_bot + 0.03)], w,
           col=col, bev=0.007)
    m.box(w * 1.04, y_top - y_bot + 0.004, 0.008, at=(0, (y_top + y_bot) / 2 - drop, z0 - 0.003), col=RUBBER,
          bev=0.003)


def bipod(m: Model, z: float, y: float, col: tuple = DARK) -> None:
    m.box(0.03, 0.014, 0.024, at=(0, y, z), col=col, bev=0.003)
    for sx in (-1, 1):
        m.bar((sx * 0.012, y - 0.004, z), (sx * 0.02, y - 0.012, z - 0.17), 0.0045, col=col)
        m.box(0.012, 0.008, 0.016, at=(sx * 0.02, y - 0.012, z - 0.175), col=RUBBER, bev=0.002)


def knife() -> None:
    m = new("knife")
    m.prof([(-0.03, -0.014), (0.075, -0.016), (0.08, 0.016), (-0.03, 0.012)], 0.024, col=POLY, bev=0.006)
    for z in (0.0, 0.02, 0.04):
        m.box(0.026, 0.03, 0.004, at=(0, 0.0, z), col=BLACK, bev=0.001)
    m.box(0.034, 0.05, 0.01, at=(0, 0.0, 0.085), col=STEEL, bev=0.003, kind=METAL)
    m.prof([(0.09, -0.016), (0.2, -0.014), (0.262, 0.012), (0.2, 0.022), (0.09, 0.02)], 0.005, col=(0.62, 0.64, 0.68),
           bev=0.0018, kind=METAL)
    m.box(0.007, 0.004, 0.1, at=(0, 0.012, 0.15), col=WHITE, bev=0.001, kind=ACCENT)
    m.cyl(0.006, 0.028, at=(0, 0.0, -0.036), axis="x", col=STEEL, seg=8, kind=METAL)
    done(m, 0.26, 0.0, 0.03)


def pistol(name: str, ln: float, quiet: bool = False) -> None:
    m = new(name)
    grip(m, POLY, 0.03, 0.098, 0.028)
    m.prof([(-0.03, 0.0), (ln - 0.01, 0.0), (ln, 0.012), (ln, 0.028), (-0.03, 0.028)], 0.027, col=POLY, bev=0.004)
    guard(m, 0.03, 0.082, -0.036, POLY)
    rail(m, 0.07, ln - 0.012, -0.008, 0.016, POLY) if not quiet else None
    for z in (-0.005, 0.006, 0.017):  # the grip's ribs
        m.box(0.032, 0.05, 0.004, at=(0, -0.05, z - 0.012), col=BLACK, bev=0.001, rot=(16, 0, 0))
    m.on("bolt")
    m.prof([(-0.045, 0.028), (ln, 0.028), (ln, 0.06), (ln - 0.012, 0.07), (-0.045, 0.07)], 0.029, col=DARK, bev=0.004)
    for i in range(5):
        m.box(0.031, 0.03, 0.004, at=(0, 0.05, -0.036 + i * 0.008), col=BLACK, bev=0.001, rot=(0, 0, 0))
    m.box(0.031, 0.014, 0.04, at=(0, 0.052, 0.05), col=BLACK, bev=0.001)  # the port
    sights(m, -0.035, ln - 0.012, 0.07)
    stripe(m, 0.02, ln - 0.02, 0.036, 0.031, 0.005)
    m.on("body")
    barrel(m, ln - 0.01, ln + 0.012, 0.05, 0.0085, STEEL, 8)
    if quiet:
        can(m, ln + 0.008, ln + 0.15, 0.05, 0.019)
        m.cyl(0.0205, 0.012, at=(0, 0.05, ln + 0.08), col=WHITE, seg=12, kind=ACCENT)
    magazine(m, -0.012, -0.02, 0.082, 0.032, 0.02, lean=-0.026)
    done(m, ln + (0.15 if quiet else 0.012), 0.05, 0.08)


def maul() -> None:
    m = new("maul")
    m.prof([(-0.03, -0.1), (0.008, -0.108), (0.03, -0.02), (0.02, 0.01), (-0.03, 0.01), (-0.045, -0.03)], 0.034,
           col=WOOD, bev=0.008)
    m.box(0.036, 0.012, 0.012, at=(0, -0.05, -0.008), col=BRASS, bev=0.002, kind=METAL)
    m.prof([(-0.035, 0.005), (0.11, 0.005), (0.11, 0.03), (0.07, 0.03), (0.07, 0.078), (-0.02, 0.078),
            (-0.04, 0.05)], 0.03, col=STEEL, bev=0.004, kind=METAL)
    guard(m, 0.03, 0.085, -0.034, STEEL)
    m.prof([(0.068, 0.03), (0.26, 0.036), (0.26, 0.05), (0.068, 0.05)], 0.02, col=STEEL, bev=0.004, kind=METAL)
    m.cyl(0.0145, 0.2, at=(0, 0.062, 0.168), col=STEEL, seg=10, kind=METAL)
    m.cyl(0.008, 0.004, at=(0, 0.062, 0.2695), col=BLACK, seg=8)
    m.box(0.012, 0.008, 0.18, at=(0, 0.08, 0.17), col=DARK, bev=0.002)
    m.box(0.005, 0.014, 0.01, at=(0, 0.088, 0.25), col=WHITE, bev=0.001, kind=ACCENT)
    m.box(0.016, 0.01, 0.012, at=(0, 0.084, -0.01), col=BLACK, bev=0.002)
    stripe(m, 0.09, 0.24, 0.043, 0.022, 0.004)
    m.on("mag")
    m.cyl(0.027, 0.05, at=(0, 0.052, 0.036), col=(0.26, 0.27, 0.31), seg=12, bev=0.003, kind=METAL)
    for i in range(6):
        import math
        a = i * math.pi / 3 + 0.52
        m.cyl(0.0075, 0.04, at=(math.cos(a) * 0.0235, 0.052 + math.sin(a) * 0.0235, 0.036), col=BLACK, seg=6)
    m.on("bolt")
    m.prof([(-0.04, 0.06), (-0.025, 0.06), (-0.03, 0.095), (-0.052, 0.09)], 0.01, col=DARK, bev=0.002)
    done(m, 0.27, 0.062, 0.095)


def wasp() -> None:
    m = new("wasp")
    grip(m, POLY, 0.03, 0.095, 0.02)
    guard(m, 0.03, 0.08, -0.034)
    m.prof([(-0.1, 0.0), (0.2, 0.0), (0.2, 0.012), (0.27, 0.03), (0.27, 0.085), (0.23, 0.095), (-0.1, 0.095)], 0.042,
           col=DARK, bev=0.006)
    m.prof([(0.09, -0.05), (0.14, -0.05), (0.14, 0.0), (0.09, 0.0)], 0.03, col=POLY, bev=0.004)  # the well
    rail(m, -0.06, 0.2, 0.095, 0.02)
    barrel(m, 0.27, 0.33, 0.055, 0.011)
    m.cyl(0.015, 0.03, at=(0, 0.055, 0.32), col=BLACK, seg=8, bev=0.003)
    for i in range(4):
        m.box(0.044, 0.012, 0.006, at=(0, 0.062, 0.2 + i * 0.016), col=BLACK, bev=0.001)
    m.box(0.044, 0.02, 0.05, at=(0, 0.062, 0.03), col=BLACK, bev=0.002)
    stripe(m, -0.08, 0.17, 0.028, 0.044, 0.008)
    for sx in (-1, 1):  # the wire stock, folded along the flanks to its plate
        m.bar((sx * 0.024, 0.075, -0.09), (sx * 0.024, 0.075, -0.3), 0.004, col=STEEL, kind=METAL)
    m.box(0.058, 0.07, 0.008, at=(0, 0.05, -0.302), col=RUBBER, bev=0.003)
    m.box(0.05, 0.006, 0.006, at=(0, 0.075, -0.298), col=STEEL, bev=0.001)
    sights(m, -0.07, 0.18, 0.106)
    m.on("bolt")
    m.cyl(0.006, 0.03, at=(-0.028, 0.075, 0.12), axis="x", col=STEEL, seg=8, kind=METAL)
    magazine(m, 0.115, -0.045, 0.13, 0.03, 0.02, lean=0.012)
    done(m, 0.335, 0.055, 0.115)


def lynx() -> None:
    m = new("lynx")
    grip(m, POLY, 0.03, 0.095, 0.03)
    guard(m, 0.03, 0.08, -0.034)
    m.cyl(0.026, 0.34, at=(0, 0.055, 0.07), col=DARK, seg=12, bev=0.004)  # a tube receiver
    m.prof([(-0.06, 0.0), (0.2, 0.0), (0.2, 0.04), (-0.06, 0.04)], 0.036, col=POLY, bev=0.005)
    m.prof([(0.1, -0.04), (0.16, -0.04), (0.16, 0.0), (0.1, 0.0)], 0.03, col=POLY, bev=0.004)
    can(m, 0.24, 0.5, 0.055, 0.024)
    m.cyl(0.0255, 0.016, at=(0, 0.055, 0.3), col=WHITE, seg=12, kind=ACCENT)
    rail(m, -0.04, 0.2, 0.08, 0.018)
    m.prof([(-0.02, 0.09), (0.03, 0.09), (0.03, 0.125), (-0.02, 0.118)], 0.026, col=BLACK, bev=0.004)  # a reflex sight
    m.box(0.02, 0.022, 0.002, at=(0, 0.108, 0.031), col=(0.3, 0.9, 0.6), bev=0.0, kind=GLASS)
    stock_frame(m, -0.34, -0.1, 0.08, 0.0, POLY, 0.026)
    m.on("bolt")
    m.cyl(0.006, 0.03, at=(-0.032, 0.06, 0.14), axis="x", col=STEEL, seg=8, kind=METAL)
    m.box(0.004, 0.018, 0.06, at=(0.0265, 0.058, 0.1), col=BLACK, bev=0.001)
    magazine(m, 0.13, -0.035, 0.17, 0.034, 0.02, curve=0.035)
    done(m, 0.505, 0.055, 0.125)


def brace() -> None:
    m = new("brace")
    m.prof([(-0.1, 0.005), (0.22, 0.005), (0.22, 0.09), (0.18, 0.098), (-0.1, 0.098), (-0.12, 0.06)], 0.044, col=DARK,
           bev=0.006)
    grip(m, WOOD, 0.032, 0.095, 0.034)
    guard(m, 0.03, 0.085, -0.03)
    barrel(m, 0.22, 0.72, 0.074, 0.014)
    m.cyl(0.0125, 0.4, at=(0, 0.04, 0.42), col=DARK, seg=10)  # the tube under it
    m.cyl(0.014, 0.012, at=(0, 0.04, 0.625), col=STEEL, seg=10, kind=METAL)
    m.box(0.012, 0.05, 0.016, at=(0, 0.057, 0.6), col=DARK, bev=0.002)
    m.box(0.005, 0.01, 0.006, at=(0, 0.092, 0.705), col=BRASS, bev=0.001, kind=METAL)
    m.box(0.046, 0.03, 0.07, at=(0.001, 0.06, 0.06), col=BLACK, bev=0.002)
    stock_solid(m, -0.36, -0.1, 0.085, 0.0, WOOD, 0.036, 0.03)
    stripe(m, -0.08, 0.2, 0.03, 0.046, 0.007)
    rail(m, -0.04, 0.1, 0.098, 0.018)
    m.on("bolt")  # the pump
    m.cyl(0.026, 0.17, at=(0, 0.042, 0.4), col=WOOD, seg=10, bev=0.006)
    for i in range(5):
        m.cyl(0.0268, 0.008, at=(0, 0.042, 0.34 + i * 0.03), col=(0.36, 0.23, 0.13), seg=10)
    done(m, 0.725, 0.074, 0.105)


def lancer() -> None:
    m = new("lancer")
    m.prof([(-0.44, 0.04), (-0.44, -0.05), (-0.4, -0.06), (-0.12, -0.012), (-0.03, -0.012), (-0.045, -0.085),
            (0.0, -0.09), (0.035, 0.0), (0.42, 0.012), (0.42, 0.04), (0.1, 0.05), (-0.14, 0.062), (-0.36, 0.062)],
           0.04, col=WOOD, bev=0.009)
    m.box(0.042, 0.1, 0.008, at=(0, -0.005, -0.443), col=RUBBER, bev=0.003)
    m.cyl(0.02, 0.34, at=(0, 0.07, 0.04), col=DARK, seg=10, bev=0.003)  # the action
    barrel(m, 0.2, 0.86, 0.07, 0.0095)
    m.cyl(0.013, 0.03, at=(0, 0.07, 0.85), col=BLACK, seg=8, bev=0.002)
    guard(m, 0.04, 0.095, -0.03, STEEL)
    scope(m, -0.06, 0.2, 0.128, 0.022, DARK, mounts=(-0.01, 0.12))
    m.cyl(0.0235, 0.012, at=(0, 0.128, 0.165), col=WHITE, seg=12, kind=ACCENT)
    m.box(0.042, 0.006, 0.2, at=(0, 0.018, 0.25), col=WHITE, bev=0.001, kind=ACCENT)
    m.on("bolt")
    m.cyl(0.006, 0.05, at=(0.04, 0.062, -0.02), axis="x", col=STEEL, seg=8, rot=(0, 0, -35), kind=METAL)
    m.sph(0.012, at=(0.062, 0.046, -0.02), col=BLACK, seg=8, rings=6)
    magazine(m, 0.13, 0.0, 0.04, 0.06, 0.028, col=DARK)
    done(m, 0.865, 0.07, 0.128)


def rifle(name: str) -> None:
    """KESTREL (hard-hitting, slab-sided, a folding stock with a window) and SENTRY (its long marksman sister)."""
    long = name == "sentry"
    m = new(name)
    grip(m, POLY, 0.03, 0.1, 0.032)
    guard(m, 0.03, 0.085, -0.036)
    m.prof([(-0.1, 0.0), (0.22, 0.0), (0.22, 0.045), (-0.1, 0.045)], 0.04, col=POLY, bev=0.005)  # the lower
    m.prof([(-0.11, 0.045), (0.3, 0.045), (0.3, 0.092), (0.26, 0.102), (-0.11, 0.102)], 0.044, col=DARK, bev=0.006)
    m.prof([(0.12, -0.03), (0.2, -0.03), (0.2, 0.0), (0.12, 0.0)], 0.034, col=POLY, bev=0.004)  # the well
    m.box(0.046, 0.024, 0.07, at=(0.001, 0.07, 0.1), col=BLACK, bev=0.002)  # the port
    hg = 0.62 if long else 0.52
    m.prof([(0.3, 0.035), (hg, 0.04), (hg, 0.094), (0.3, 0.1)], 0.042, col=POLY if not long else DARK, bev=0.008)
    for i in range(4 if long else 3):
        m.box(0.044, 0.012, 0.05, at=(0, 0.068, 0.345 + i * 0.066), col=BLACK, bev=0.004)
    end = 0.92 if long else 0.74
    barrel(m, hg, end, 0.068, 0.0105)
    if long:
        m.box(0.03, 0.026, 0.06, at=(0, 0.068, end - 0.02), col=BLACK, bev=0.005)
        m.box(0.032, 0.012, 0.012, at=(0, 0.068, end - 0.03), col=STEEL, bev=0.002, kind=METAL)
        m.box(0.032, 0.012, 0.012, at=(0, 0.068, end - 0.008), col=STEEL, bev=0.002, kind=METAL)
        stock_frame(m, -0.4, -0.11, 0.098, -0.01, POLY, 0.03)
        m.box(0.03, 0.02, 0.12, at=(0, 0.108, -0.25), col=BLACK, bev=0.006)  # the cheek rest
        scope(m, 0.0, 0.2, 0.15, 0.02, DARK, mounts=(0.04, 0.16))
        m.cyl(0.0215, 0.012, at=(0, 0.15, 0.17), col=WHITE, seg=12, kind=ACCENT)
        rail(m, -0.08, 0.28, 0.102, 0.02)
        bipod(m, 0.56, 0.036)
    else:
        m.prof([(end - 0.05, 0.052), (end + 0.01, 0.058), (end + 0.01, 0.084), (end - 0.05, 0.084)], 0.026, col=BLACK,
               bev=0.004)  # a slant brake
        m.prof([(-0.11, 0.095), (-0.38, 0.085), (-0.38, 0.0), (-0.33, -0.005), (-0.11, 0.05)], 0.03, col=POLY,
               bev=0.007)
        m.box(0.034, 0.03, 0.13, at=(0, 0.052, -0.25), col=BLACK, bev=0.008)  # the stock's window
        m.box(0.032, 0.094, 0.008, at=(0, 0.042, -0.383), col=RUBBER, bev=0.003)
        rail(m, -0.08, 0.26, 0.102, 0.02)
        m.prof([(0.42, 0.094), (0.47, 0.094), (0.46, 0.13), (0.435, 0.13)], 0.012, col=BLACK, bev=0.002)
        m.prof([(-0.06, 0.11), (-0.02, 0.11), (-0.025, 0.134), (-0.055, 0.134)], 0.024, col=BLACK, bev=0.003)
        m.box(0.004, 0.004, 0.002, at=(0, 0.127, 0.434), col=(0.3, 1.0, 0.5), bev=0.0, kind=GLOW)
    stripe(m, -0.09, 0.28, 0.05, 0.046, 0.007)
    m.box(0.046, 0.02, 0.02, at=(0, 0.02, -0.07), col=WHITE, bev=0.003, kind=ACCENT)
    m.on("bolt")
    m.cyl(0.0055, 0.03, at=(0.03, 0.078, 0.16), axis="x", col=STEEL, seg=8, kind=METAL)
    if long:
        magazine(m, 0.16, -0.025, 0.1, 0.06, 0.024, lean=0.01, col=DARK)
    else:
        magazine(m, 0.16, -0.025, 0.17, 0.06, 0.024, curve=0.05)
    done(m, end + 0.012, 0.068, 0.15 if long else 0.134)


def mistral() -> None:
    """A bullpup: the magazine behind the grip, one long shroud, a can built in."""
    m = new("mistral")
    grip(m, POLY, 0.03, 0.098, 0.03)
    guard(m, 0.03, 0.1, -0.04, POLY)
    m.prof([(-0.36, 0.0), (-0.36, 0.1), (-0.3, 0.112), (0.36, 0.1), (0.5, 0.086), (0.5, 0.045), (0.36, 0.03),
            (0.1, 0.0)], 0.046, col=DARK, bev=0.008)
    m.prof([(0.1, 0.0), (0.36, 0.03), (0.36, 0.045), (0.06, 0.02)], 0.05, col=POLY, bev=0.005)
    m.box(0.05, 0.098, 0.008, at=(0, 0.052, -0.364), col=RUBBER, bev=0.003)
    m.prof([(-0.2, -0.03), (-0.1, -0.03), (-0.1, 0.0), (-0.2, 0.0)], 0.036, col=POLY, bev=0.004)
    can(m, 0.5, 0.74, 0.066, 0.021)
    m.cyl(0.0225, 0.014, at=(0, 0.066, 0.56), col=WHITE, seg=12, kind=ACCENT)
    rail(m, -0.1, 0.3, 0.104, 0.02)
    m.prof([(0.02, 0.114), (0.1, 0.114), (0.1, 0.152), (0.02, 0.146)], 0.028, col=BLACK, bev=0.004)
    m.box(0.022, 0.024, 0.002, at=(0, 0.132, 0.101), col=(0.35, 0.6, 0.95), bev=0.0, kind=GLASS)
    m.box(0.048, 0.022, 0.07, at=(0.001, 0.072, -0.16), col=BLACK, bev=0.002)
    stripe(m, -0.32, 0.3, 0.03, 0.048, 0.007)
    for i in range(3):
        m.box(0.048, 0.01, 0.05, at=(0, 0.07, 0.2 + i * 0.07), col=BLACK, bev=0.004)
    m.on("bolt")
    m.cyl(0.0055, 0.03, at=(-0.03, 0.085, 0.16), axis="x", col=STEEL, seg=8, kind=METAL)
    magazine(m, -0.15, -0.025, 0.15, 0.06, 0.024, curve=0.035)
    done(m, 0.745, 0.066, 0.152)


def bastion() -> None:
    m = new("bastion")
    grip(m, POLY, 0.032, 0.1, 0.03)
    guard(m, 0.03, 0.09, -0.036)
    m.prof([(-0.14, 0.0), (0.34, 0.0), (0.34, 0.1), (0.3, 0.112), (-0.14, 0.112)], 0.058, col=DARK, bev=0.007)
    m.box(0.062, 0.01, 0.3, at=(0, 0.112, 0.1), col=POLY, bev=0.003)  # the feed cover
    m.box(0.04, 0.02, 0.03, at=(0, 0.118, -0.04), col=BLACK, bev=0.004)
    barrel(m, 0.34, 0.9, 0.068, 0.014)
    m.prof([(0.34, 0.045), (0.66, 0.05), (0.66, 0.096), (0.34, 0.1)], 0.044, col=POLY, bev=0.006)  # the heat shield
    for i in range(6):
        m.box(0.046, 0.014, 0.022, at=(0, 0.09, 0.375 + i * 0.05), col=BLACK, bev=0.004)
    m.cyl(0.019, 0.05, at=(0, 0.068, 0.885), col=BLACK, seg=8, bev=0.004)
    for sx in (-1, 1):  # the carry handle
        m.bar((sx * 0.0, 0.112, 0.24), (0.03, 0.165, 0.22), 0.005, col=DARK)
    m.bar((0.03, 0.165, 0.22), (0.03, 0.165, 0.1), 0.007, col=DARK)
    m.bar((0.03, 0.165, 0.1), (0.0, 0.112, 0.08), 0.005, col=DARK)
    stock_solid(m, -0.42, -0.14, 0.1, 0.01, POLY, 0.036, 0.015)
    m.box(0.02, 0.008, 0.1, at=(0, 0.103, -0.3), col=BLACK, bev=0.002)
    bipod(m, 0.62, 0.04)
    sights(m, -0.1, 0.64, 0.1)
    stripe(m, -0.12, 0.3, 0.085, 0.06, 0.006)
    m.on("bolt")
    m.cyl(0.006, 0.034, at=(0.04, 0.06, 0.2), axis="x", col=STEEL, seg=8, kind=METAL)
    m.on("mag")  # the box of belt
    m.box(0.1, 0.105, 0.13, at=(-0.012, -0.058, 0.17), col=WHITE, bev=0.01, kind=ACCENT)
    m.box(0.104, 0.012, 0.134, at=(-0.012, -0.008, 0.17), col=DARK, bev=0.004)
    m.box(0.07, 0.05, 0.006, at=(-0.012, -0.06, 0.237), col=DARK, bev=0.002)
    m.box(0.03, 0.02, 0.05, at=(-0.04, 0.02, 0.17), col=BRASS, bev=0.003, kind=METAL)
    done(m, 0.915, 0.068, 0.115)


def longbow() -> None:
    m = new("longbow")
    grip(m, POLY, 0.032, 0.1, 0.026)
    guard(m, 0.03, 0.09, -0.036)
    m.prof([(-0.12, 0.0), (0.4, 0.008), (0.4, 0.05), (-0.12, 0.05)], 0.042, col=POLY, bev=0.006)  # the chassis
    m.prof([(-0.14, 0.05), (0.3, 0.05), (0.3, 0.1), (-0.14, 0.1)], 0.046, col=DARK, bev=0.007)
    m.prof([(0.3, 0.05), (0.56, 0.054), (0.56, 0.086), (0.3, 0.096)], 0.04, col=DARK, bev=0.007)
    barrel(m, 0.56, 1.04, 0.07, 0.013)
    for i in range(5):  # flutes
        import math
        a = i * math.tau / 5
        m.box(0.004, 0.004, 0.36, at=(math.cos(a) * 0.0125, 0.07 + math.sin(a) * 0.0125, 0.78), col=BLACK, bev=0.0)
    m.box(0.05, 0.032, 0.07, at=(0, 0.07, 1.06), col=BLACK, bev=0.006)  # the brake
    for z in (1.04, 1.06, 1.08):
        m.box(0.052, 0.014, 0.008, at=(0, 0.07, z), col=STEEL, bev=0.001, kind=METAL)
    stock_frame(m, -0.46, -0.14, 0.096, -0.02, POLY, 0.034)
    m.box(0.034, 0.026, 0.14, at=(0, 0.11, -0.28), col=WHITE, bev=0.008, kind=ACCENT)  # the cheek riser
    m.bar((0, -0.02, -0.4), (0, -0.07, -0.4), 0.006, col=STEEL, kind=METAL)  # the monopod
    scope(m, -0.08, 0.26, 0.152, 0.027, DARK, mounts=(-0.01, 0.17))
    m.cyl(0.0285, 0.014, at=(0, 0.152, 0.215), col=WHITE, seg=12, kind=ACCENT)
    rail(m, -0.1, 0.5, 0.1, 0.02)
    bipod(m, 0.5, 0.045)
    stripe(m, -0.1, 0.36, 0.03, 0.044, 0.007)
    m.on("bolt")
    m.cyl(0.0065, 0.055, at=(0.045, 0.07, -0.04), axis="x", col=STEEL, seg=8, rot=(0, 0, -30), kind=METAL)
    m.sph(0.013, at=(0.07, 0.055, -0.04), col=BLACK, seg=8, rings=6)
    magazine(m, 0.14, 0.0, 0.085, 0.085, 0.03, lean=0.008, col=DARK)
    done(m, 1.1, 0.07, 0.152)


knife()
pistol("tack", 0.14)
pistol("vesper", 0.15, quiet=True)
maul()
wasp()
lynx()
brace()
lancer()
rifle("kestrel")
rifle("sentry")
mistral()
bastion()
longbow()
