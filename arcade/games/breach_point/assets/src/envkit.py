"""The building kit of BREACH POINT's maps (original designs): the trim that turns a stack of boxes into walls --
plinths, cornices, corner stones, door frames, windows, shutters, drain pipes, vents and chimney stacks. The game
(dressing.py) sets them along the map's walls by rule; none of them has any weight in the match.

    blender -b --factory-startup --python envkit.py -- <out folder> [<preview folder>]

A wall piece is one metre long: x along the wall, y up, the wall's face at z = 0 and the piece out towards +z. A corner
piece has the wall in the quarter x < 0, z < 0. Light grey (NEUT) takes the colour of the wall it is set on."""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import GLASS, GLOW, MATTE, METAL, Model, args  # noqa: E402

OUT, PREVIEW = args()
NEUT = (0.8, 0.8, 0.8)
DARK, IRON, WOOD, TEAL, BRICK, CLAY = (0.13, 0.14, 0.16), (0.24, 0.27, 0.3), (0.4, 0.27, 0.17), (0.2, 0.42, 0.44), (
    0.5, 0.27, 0.2), (0.62, 0.36, 0.24)
PANE, LIT = (0.1, 0.13, 0.17), (1.0, 0.78, 0.46)
YELLOW, RUST = (0.86, 0.6, 0.12), (0.42, 0.24, 0.16)
Model.skin = {MATTE: "stone", METAL: "metal", WOOD: "wood", TEAL: "wood", DARK: "paint", IRON: "metal", BRICK: "stone",
              CLAY: "stone", YELLOW: "paint", RUST: "metal"}
L = 1.004  # a hair over the metre: no light between two pieces


def save(m: Model, reach: float = 0.0) -> None:
    m.save(OUT, PREVIEW, ao_reach=reach)


def plinth() -> None:
    m = Model("kit_plinth")
    m.prof([(0.0, 0.0), (0.09, 0.0), (0.09, 0.24), (0.05, 0.32), (0.0, 0.32)], L, col=NEUT, bev=0.0)
    save(m)
    m = Model("kit_plinth_corner")
    m.box(0.09, 0.24, 0.09, at=(0.045, 0.12, 0.045), col=NEUT, bev=0.0)
    m.box(0.05, 0.08, 0.05, at=(0.025, 0.28, 0.025), col=NEUT, bev=0.0)
    save(m)


CORNICE = ((0.05, -0.38, -0.28), (0.11, -0.28, -0.14), (0.17, -0.14, 0.06))  # out, from, to (the wall's top is y = 0)


def cornice() -> None:
    m = Model("kit_cornice")
    m.prof([(0.0, -0.38), (0.05, -0.38), (0.05, -0.3), (0.11, -0.22), (0.11, -0.16), (0.17, -0.08), (0.17, 0.06),
            (0.0, 0.06)], L, col=NEUT, bev=0.0)
    save(m)
    m = Model("kit_cornice_corner")
    for out, y0, y1 in CORNICE:
        m.box(out, y1 - y0, out, at=(out / 2, (y0 + y1) / 2, out / 2), col=NEUT, bev=0.0)
    save(m)


def quoin() -> None:
    """Corner stones, long and short by turns, up a five-metre wall."""
    m = Model("kit_quoin")
    for i in range(10):
        a, b = (0.52, 0.3) if i % 2 else (0.3, 0.52)
        y = i * 0.5 + 0.25
        m.box(a + 0.035, 0.46, 0.035, at=((0.035 - a) / 2, y, 0.0175), col=NEUT, bev=0.0)
        m.box(0.035, 0.46, b + 0.035, at=(0.0175, y, (0.035 - b) / 2), col=NEUT, bev=0.0)
    save(m)


def window(name: str, pane: tuple, kind: int, shut: bool = False) -> None:
    """An upper window: a stone surround with a sill, a frame in it, glass or closed louvred shutters."""
    m = Model(name)
    w, h = 1.1, 1.5
    m.box(w + 0.24, 0.07, 0.17, at=(0, 0.035, 0.085), col=NEUT, bev=0.012)  # the sill
    m.box(w + 0.16, 0.12, 0.1, at=(0, h + 0.13, 0.05), col=NEUT, bev=0.012)  # the head
    for sx in (-1, 1):
        m.box(0.09, h, 0.07, at=(sx * (w / 2 + 0.035), 0.07 + h / 2, 0.035), col=NEUT, bev=0.01)
    if shut:
        for sx in (-1, 1):
            m.box(w / 2 - 0.015, h - 0.02, 0.035, at=(sx * w / 4, 0.07 + h / 2, 0.03), col=TEAL, bev=0.006)
            for i in range(9):
                m.box(w / 2 - 0.1, 0.05, 0.03, at=(sx * w / 4, 0.2 + i * 0.155, 0.055), col=TEAL, bev=0.0,
                      rot=(28, 0, 0))
            m.box(0.03, 0.1, 0.02, at=(sx * 0.04, 0.07 + h / 2, 0.06), col=DARK, bev=0.0, kind=METAL)
    else:
        m.box(w, h, 0.012, at=(0, 0.07 + h / 2, 0.012), col=pane, bev=0.0, kind=kind)
        m.box(0.045, h, 0.04, at=(0, 0.07 + h / 2, 0.03), col=DARK, bev=0.0)  # the frame's bars
        for y in (0.33, 0.66):
            m.box(w, 0.04, 0.04, at=(0, 0.07 + h * y, 0.03), col=DARK, bev=0.0)
        for sx in (-1, 1):
            m.box(0.04, h, 0.045, at=(sx * (w / 2 - 0.02), 0.07 + h / 2, 0.03), col=DARK, bev=0.0)
        for y in (0.02, h - 0.02):
            m.box(w, 0.04, 0.045, at=(0, 0.07 + y, 0.03), col=DARK, bev=0.0)
    save(m, 0.12)


def pipe() -> None:
    """A drain pipe down a five-metre wall: a hopper under the gutter, brackets, a shoe at the foot."""
    m = Model("kit_pipe")
    m.cyl(0.05, 4.3, at=(0, 2.35, 0.1), axis="y", col=IRON, seg=8, kind=METAL)
    m.box(0.22, 0.2, 0.18, at=(0, 4.56, 0.1), col=IRON, bev=0.02, kind=METAL, top=(1.25, 1.25))
    for y in (0.7, 2.0, 3.3):
        m.box(0.17, 0.05, 0.12, at=(0, y, 0.06), col=DARK, bev=0.006, kind=METAL)
    m.bar((0, 0.22, 0.1), (0, 0.06, 0.24), 0.05, col=IRON, seg=8, kind=METAL)
    save(m, 0.1)


def vent() -> None:
    """A wall unit: a louvred box on two brackets with a round grille."""
    m = Model("kit_vent")
    m.box(0.8, 0.56, 0.3, at=(0, 0.28, 0.17), col=(0.62, 0.64, 0.66), bev=0.02, kind=METAL)
    for i in range(6):
        m.box(0.3, 0.03, 0.02, at=(0.2, 0.1 + i * 0.075, 0.325), col=DARK, bev=0.0, kind=METAL)
    m.cyl(0.19, 0.02, at=(-0.17, 0.28, 0.325), axis="z", col=DARK, seg=14, kind=METAL)
    m.cyl(0.05, 0.03, at=(-0.17, 0.28, 0.33), axis="z", col=IRON, seg=8, kind=METAL)
    for sx in (-1, 1):
        m.box(0.04, 0.04, 0.3, at=(sx * 0.3, -0.02, 0.15), col=DARK, bev=0.0, kind=METAL)
    m.bar((0.3, 0.5, 0.02), (0.3, 1.5, 0.03), 0.018, col=DARK, seg=6, kind=METAL)  # its line up the wall
    save(m, 0.12)


def portal() -> None:
    """A doorway's frame: a post against the end of the wall (as wide as the wall is thick), and a metre of the beam
    across the top, which stands over the middle of its cell."""
    m = Model("kit_post")
    m.box(1.05, 2.7, 0.09, at=(0, 1.35, 0.045), col=NEUT, bev=0.012)
    m.box(1.11, 0.3, 0.13, at=(0, 0.15, 0.065), col=NEUT, bev=0.014)
    m.box(1.11, 0.16, 0.14, at=(0, 2.62, 0.07), col=NEUT, bev=0.014)
    save(m, 0.1)
    m = Model("kit_beam")
    m.box(L, 0.3, 1.05, at=(0, 2.85, 0), col=NEUT, bev=0.0)
    m.box(L, 0.07, 1.12, at=(0, 2.985, 0), col=NEUT, bev=0.0)
    save(m)


def chimney() -> None:
    """A stack on a roof: brick, a stone cap, two clay pots."""
    m = Model("kit_chimney")
    m.box(0.9, 1.7, 0.6, at=(0, 0.6, 0), col=BRICK, bev=0.012)
    m.box(1.04, 0.12, 0.74, at=(0, 1.5, 0), col=NEUT, bev=0.02)
    for sx in (-0.22, 0.22):
        m.lathe([(0.1, 1.56), (0.13, 1.6), (0.11, 1.86), (0.13, 1.9), (0.09, 1.9), (0.09, 1.56)], at=(sx, 0, 0),
                col=CLAY, seg=10)
    save(m, 0.2)


def nosing() -> None:
    """The lip of a step: a rounded edge a metre long, set on the step's top edge."""
    m = Model("kit_nosing")
    m.cyl(0.022, L, at=(0, -0.022, 0.012), axis="x", col=NEUT, seg=8)
    m.box(L, 0.012, 0.09, at=(0, -0.004, -0.03), col=NEUT, bev=0.0)
    save(m)


def kiln_stack() -> None:
    """Kilnyard's landmark: a tall brick kiln chimney, banded in iron, on a square base."""
    m = Model("kiln_stack")
    m.box(2.6, 1.6, 2.6, at=(0, 0.8, 0), col=BRICK, bev=0.03)
    m.box(2.8, 0.2, 2.8, at=(0, 1.7, 0), col=NEUT, bev=0.03)
    m.lathe([(1.05, 1.8), (0.62, 15.0), (0.72, 15.2), (0.72, 15.7), (0.6, 15.8), (0.5, 15.8), (0.5, 15.2)],
            col=BRICK, seg=16)
    for y in (4.5, 8.0, 11.5, 14.4):
        r = 1.05 - (y - 1.8) / 13.2 * 0.43 + 0.012
        m.lathe([(r, y - 0.07), (r, y + 0.07)], col=IRON, seg=16, kind=METAL)
    for i in range(22):  # the rungs up its side
        y = 2.4 + i * 0.58
        r = 1.05 - (y - 1.8) / 13.2 * 0.43
        m.box(0.32, 0.025, 0.1, at=(0, y, r + 0.03), col=DARK, bev=0.0, kind=METAL)
    save(m, 0.6)


def crane() -> None:
    """Cold Harbor's landmark: a dock crane on four legs, its jib out over the water, a cab and a hook."""
    m = Model("crane")
    for sx in (-1, 1):
        for sz in (-1, 1):
            m.bar((sx * 1.8, 0, sz * 1.8), (sx * 0.8, 7.0, sz * 0.8), 0.14, col=YELLOW, seg=6, kind=METAL)
        for y0, y1 in ((0.4, 3.4), (3.6, 6.6)):
            k0, k1 = 1.8 - y0 / 7.0, 1.8 - y1 / 7.0
            m.bar((sx * k0, y0, -k0), (sx * k1, y1, k1), 0.05, col=YELLOW, seg=5, kind=METAL)
            m.bar((-k0, y0, sx * k0), (k1, y1, sx * k1), 0.05, col=YELLOW, seg=5, kind=METAL)
    m.box(2.4, 0.3, 2.4, at=(0, 7.1, 0), col=IRON, bev=0.03, kind=METAL)
    m.cyl(0.9, 0.4, at=(0, 7.45, 0), axis="y", col=DARK, seg=14, kind=METAL)
    m.box(2.2, 1.8, 3.0, at=(0, 8.55, -0.6), col=YELLOW, bev=0.05, kind=METAL)  # the machinery house
    m.box(1.2, 1.0, 0.03, at=(0, 8.8, 0.91), col=PANE, bev=0.0, kind=GLASS)
    m.box(2.3, 0.1, 3.1, at=(0, 9.5, -0.6), col=IRON, bev=0.02, kind=METAL)
    tip = (0.0, 13.5, 11.0)
    for sx in (-1, 1):  # the jib: two chords and a top chord, laced
        m.bar((sx * 0.7, 8.2, 0.9), (sx * 0.15, tip[1] - 0.3, tip[2]), 0.07, col=YELLOW, seg=5, kind=METAL)
    m.bar((0, 9.6, 0.6), tip, 0.06, col=YELLOW, seg=5, kind=METAL)
    for i in range(8):
        t0, t1 = i / 8, (i + 1) / 8
        for sx in (-1, 1):
            a = (sx * (0.7 - 0.55 * t0), 8.2 + (tip[1] - 8.5) * t0, 0.9 + (tip[2] - 0.9) * t0)
            b = (0.0, 9.6 + (tip[1] - 9.6) * t1, 0.6 + (tip[2] - 0.6) * t1)
            m.bar(a, b, 0.03, col=YELLOW, seg=4, kind=METAL)
    m.bar((0, 11.5, -1.6), tip, 0.02, col=DARK, seg=4, kind=METAL)  # the stays
    m.bar((0, 9.5, -1.6), (0, 11.5, -1.6), 0.08, col=YELLOW, seg=5, kind=METAL)
    m.bar(tip, (0, 6.0, tip[2]), 0.015, col=DARK, seg=4, kind=METAL)  # the fall, the block, the hook
    m.box(0.3, 0.4, 0.2, at=(0, 5.8, tip[2]), col=RUST, bev=0.03, kind=METAL)
    m.lathe([(0.03, 5.2), (0.03, 5.6)], at=(0, 0, tip[2]), col=DARK, seg=6, kind=METAL)
    m.box(1.0, 0.8, 0.9, at=(0, 8.0, -2.3), col=RUST, bev=0.04, kind=METAL)  # the counterweight
    save(m, 0.6)


plinth()
cornice()
kiln_stack()
crane()
quoin()
window("kit_window", PANE, GLASS)
window("kit_window_lit", LIT, GLOW)
window("kit_shutters", PANE, GLASS, shut=True)
pipe()
vent()
portal()
chimney()
nosing()
_ = math
