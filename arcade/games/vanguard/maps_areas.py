"""Control maps as three walled-off sections, one per round.

A control map is its own arena (the one with the landmark: maps.py / maps_more.py build it) plus two more places of
the same town, each a whole arena with its own pair of spawn rooms, its own main road, way round and high way, its own
cover and health packs. ``compose`` stacks the three on one grid (rows one after the other), so there is one world, one
set of coordinates and one walking graph, and tells the map which rows, rooms, packs and scenery belong to which place
(``MapData.sections``). Only the place in play is drawn and can be walked (``MapData.use_area``); the closed town gates
in each place's walls are where the other two lie.

Every place is built for its west half and mirrored, like the arenas before it."""

from __future__ import annotations

import math

from . import models as M
from .maps import AREAS as NAMES
from .maps import (BRICK, COBBLE, CONCRETE, CRATE, GRASS, PAVING, PLASTER, ROCK, ROOF, SAND, STONE, TRIM, WATER, WOOD,
                   Builder, MapData, _h01)
from .maps_more import _crates, _done, _glow, _lamp
from .meshes import load as load_mesh

_GRID = ("fh", "top_mat", "top_col", "side_mat", "side_col", "sb", "st", "slab_mat", "slab_col")
_SPAWNS = ((4.5, -2.5), (4.5, 0.0), (4.5, 2.5), (6.5, -1.3), (6.5, 1.3))


# --- shared pieces ---------------------------------------------------------------------------------------------------
def _room(b: Builder, yc: int, top: tuple) -> None:
    """The west team's room (x 2..9, ten deep round row ``yc``) with a door on three sides, as in every arena."""
    b.room(1, 2, yc - 5, 9, yc + 5, 0.0, top, [(x, yc + dy, 0.0) for x, dy in _SPAWNS])
    b.door(1, 9, yc - 2, 10, yc + 2, top)
    b.door(1, 4, yc - 6, 7, yc - 5, top)
    b.door(1, 4, yc + 5, 7, yc + 6, top)


def _gate(b: Builder, x: float, y: int, wide: float, tall: float, frame: tuple, leaf: tuple, south: bool = True,
          lamp: tuple | None = None) -> None:
    """A closed town gate in the wall whose face is the line y = ``y`` (the wall stands north of it when ``south``:
    the gate then looks south). The wall behind it becomes a plain gatehouse bay, with no windows."""
    md = b.md
    row = y - 1 if south else y
    for cx in range(int(x - wide / 2 - 0.6), int(x + wide / 2 + 0.6) + 1):
        if md.fh[row, cx] > tall + 1.0:
            md.side_mat[row, cx] = TRIM
            md.side_col[row, cx] = frame
    b.add(gate_rows(x, float(y), float(md.fh[y if south else y - 1, int(x)]), math.pi / 2 if south else -math.pi / 2,
                    wide, tall, frame, leaf, lamp))


def gate_rows(x: float, y: float, z: float, yaw: float, wide: float, tall: float, frame: tuple, leaf: tuple,
              lamp: tuple | None = None) -> list:
    """Two shut leaves with iron bands in a stone frame, flat against a wall; ``yaw`` is the way it looks."""
    nx, ny = math.cos(yaw), math.sin(yaw)
    rx, ry = -math.sin(yaw), math.cos(yaw)
    iron = (58, 60, 70)
    rows = []

    def at(side: float, out: float, zz: float, sx: float, sy: float, sz: float, col: tuple, **kw) -> None:  # noqa: ANN003
        rows.append(M.inst(x + rx * side + nx * out, y + ry * side + ny * out, z + zz, sx, sy, sz, col, yaw, **kw))

    for s in (-1.0, 1.0):
        at(s * (wide / 2 + 0.24), 0.17, tall / 2 + 0.2, 0.5, tall + 0.4, 0.36, frame)  # a post
        at(s * wide / 4, 0.07, tall / 2, wide / 2 - 0.03, tall, 0.14, leaf, rad=0.02)  # a leaf
        for k in (0.2, 0.72):
            at(s * wide / 4, 0.15, tall * k, wide / 2 - 0.14, 0.15, 0.05, iron, mode=1)
        for k in (-0.3, 0.3):  # planks
            at(s * (wide / 4 + k * wide / 4), 0.145, tall / 2, 0.04, tall - 0.2, 0.02, M.shade(leaf, 0.7))
        at(s * 0.26, 0.2, 1.15, 0.16, 0.22, 0.07, (206, 172, 92), mode=1)  # a ring
    at(0.0, 0.19, tall + 0.42, wide + 1.4, 0.5, 0.42, frame)  # the lintel
    at(0.0, 0.21, tall + 0.86, wide * 0.46, 0.4, 0.4, M.shade(frame, 0.92))  # and its crest
    at(0.0, 0.16, tall / 2, 0.05, tall, 0.03, iron, mode=1)  # where the leaves meet
    if lamp is not None:
        at(0.0, 0.5, tall + 0.2, 0.3, 0.34, 0.3, lamp, emis=1.4, rad=0.1)
        at(0.0, 0.3, tall + 0.45, 0.05, 0.05, 0.5, iron, mode=1)
    return rows


def _mirror_lights(md: MapData) -> None:
    md.lights += [(md.w - x, y, z, c, r) for x, y, z, c, r in md.lights if abs(x - md.w / 2) > 0.6]
    md.glows += [(md.w - g[0], *g[1:]) for g in md.glows if abs(g[0] - md.w / 2) > 0.6]


def _blocks(b: Builder, spots: tuple, top: tuple, side: tuple | None = None) -> None:
    for x0, y0, x1, y1, h in spots:
        b.fill(x0, y0, x1, y1, float(b.md.fh[y0, x0]) + h, top, side)


# =====================================================================================================================
# MARIGOLD MARKET
# =====================================================================================================================
_M_WALLS = ((236, 178, 96), (232, 120, 96), (244, 214, 150), (150, 196, 190), (238, 154, 120), (226, 200, 170),
            (176, 150, 200))
_M_ROOFS = ((70, 150, 150), (196, 96, 70), (90, 110, 160))
_M_FRAME, _M_LEAF = (240, 232, 214), (64, 128, 116)


def _marigold_town(b: Builder, salt: int) -> None:
    md = b.md
    for y in range(md.h):
        for x in range(md.w // 2):
            lx, ly = (x + (3 if (y // 6) % 2 else 0)) // 6, y // 6
            b.fill(x, y, x + 1, y + 1, 7.0 + round(_h01(lx, ly, salt) * 5),
                   (ROOF, _M_ROOFS[int(_h01(lx, ly, salt + 5) * 2.99)]),
                   (PLASTER, _M_WALLS[int(_h01(lx, ly, salt + 3) * 6.99)]))


def _marigold_sky(md: MapData) -> None:
    md.sky = {"zenith": (0.20, 0.47, 0.86), "horizon": (0.74, 0.86, 0.94), "sun": (0.46, 0.74, -0.49),
              "sun_col": (1.0, 0.93, 0.78), "amb_sky": (0.50, 0.60, 0.74), "amb_gnd": (0.36, 0.31, 0.27),
              "fog": (0.76, 0.85, 0.92), "fog_d": 120.0, "kind": 0.0, "cloud": 0.55}


def marigold_arcade() -> MapData:
    """A shopping arcade under a ribbed roof that opens into a rotunda (the point). Main: down the arcade. Round:
    the back lane to the north, into the rotunda's side. High: the gallery to the south, onto a balcony over it."""
    md = MapData("marigold_b", "THE ARCADE", "control", 64, 38)
    b = Builder(md, 17)
    _marigold_town(b, 31)
    tile = (PAVING, (202, 132, 100))
    plaza = (PAVING, (226, 210, 176))
    street = (COBBLE, (182, 166, 148))
    wood = (WOOD, (176, 126, 84))
    stone = (PAVING, (230, 220, 198))
    trim = (TRIM, (240, 232, 214))
    _room(b, 20, wood)
    b.fill(10, 16, 27, 24, 0.0, tile)  # the arcade
    b.fill(3, 9, 8, 14, 0.0, street)  # up to the back lane
    b.fill(3, 5, 32, 9, 0.0, street)  # the back lane, right across
    b.fill(16, 9, 19, 16, 0.0, street)  # lane <-> arcade
    b.fill(29, 9, 32, 13, 0.0, street)  # lane -> rotunda
    b.fill(3, 26, 8, 32, 0.0, street)  # down to the gallery stairs
    b.stairs(8, 28, 14, 31, 0.0, 3.0, "x", stone)
    b.fill(14, 26, 32, 31, 3.0, stone, (PLASTER, (226, 200, 170)))  # the gallery
    for y in range(11, 29):  # the rotunda
        for x in range(23, 32):
            if math.hypot(x + 0.5 - 32, y + 0.5 - 20) < 7.7:
                under = md.fh[y, x] == 3.0
                b.fill(x, y, x + 1, y + 1, 0.0, plaza)
                if under or (y >= 24 and x >= 26):  # the gallery's balcony over the south of it
                    b.slab(x, y, x + 1, y + 1, 2.6, 3.0, stone)
    # cover
    b.fill(19, 19, 21, 21, 2.7, (ROOF, (196, 96, 70)), (PLASTER, (244, 214, 150)))  # a kiosk in the arcade
    _blocks(b, ((13, 17, 14, 19, 1.1), (24, 21, 25, 23, 1.1), (27, 14, 28, 15, 1.1), (16, 28, 17, 30, 1.1),
                (23, 26, 25, 27, 1.1)), (GRASS, (96, 160, 84)), trim)
    b.fill(26, 16, 27, 17, 5.6, trim)  # the rotunda's columns
    b.fill(26, 23, 27, 24, 5.6, trim)
    _crates(b, ((12, 6, 1.2), (21, 7, 1.2), (22, 7, 1.7), (27, 5, 1.2), (16, 12, 1.1), (5, 11, 1.1), (30, 28, 1.2),
                (5, 29, 1.1)), ((200, 152, 92), (150, 170, 190)))
    for x in range(10, 27, 3):  # the arcade's ribs
        b.slab(x, 16, x + 1, 24, 5.4, 5.8, trim)
    b.pack(14.5, 7.0)
    b.pack(20.5, 29.5)
    # things to look at
    _gate(b, 9.5, 5, 3.2, 3.6, _M_FRAME, _M_LEAF)
    for x, y, yaw, c in ((12.0, 16.0, math.pi / 2, (240, 96, 80)), (16.5, 24.0, -math.pi / 2, (70, 160, 200)),
                         (23.0, 16.0, math.pi / 2, (250, 190, 60)), (11.5, 24.0, -math.pi / 2, (240, 96, 80)),
                         (22.0, 24.0, -math.pi / 2, (120, 190, 110)), (8.0, 11.5, math.pi, (70, 160, 200))):
        b.add(M.awning(x, y, 2.5, yaw, c))
    for x, y in ((10.5, 16.5), (10.5, 23.5), (18.5, 16.5), (18.5, 23.5), (24.5, 9.5), (9.5, 8.5), (14.5, 30.5)):
        b.add(M.lamp(x, y, float(md.fh[int(y), int(x)]), (255, 214, 130)))
    b.add(M.bunting(10.2, 16.4, 26.6, 23.6, 5.0, 12))
    b.add(M.bunting(10.2, 23.6, 26.6, 16.4, 5.0, 12))
    b.add(M.bunting(3.4, 7.0, 31.5, 7.0, 5.6, 16))
    b.add(M.stall(24.0, 7.5, math.pi / 2, (250, 190, 60)))
    b.add(M.stall(17.5, 6.2, math.pi / 2, (240, 96, 80)))
    for x, y in ((17.0, 29.0), (24.0, 26.5)):
        b.add(M.tree(x + 0.0, y + 0.0, 4.1, 2.6, (86, 170, 90)))
    for x, y in ((13.5, 18.0), (24.5, 22.0), (27.5, 14.5)):
        b.add(M.flower_bush(x, y, 1.1, (255, 190, 70), 0.8))
    b.add(M.railing(14.2, 26.1, 26.0, 26.1, 3.0, (240, 232, 214)))
    b.mirror_x()
    # the middle: the rotunda's dome of ribs and its lantern
    ribs = []
    for i in range(12):
        a = i * math.tau / 12 + 0.26
        ribs.append(M._seg((32 + math.cos(a) * 7.6, 20 + math.sin(a) * 7.6, 6.0),
                           (32 + math.cos(a) * 1.2, 20 + math.sin(a) * 1.2, 10.4), 0.22, (240, 232, 214)))
        ribs.append(M._seg((32 + math.cos(a) * 7.6, 20 + math.sin(a) * 7.6, 6.0),
                           (32 + math.cos(a + math.tau / 12) * 7.6, 20 + math.sin(a + math.tau / 12) * 7.6, 6.0),
                           0.3, (240, 232, 214)))
    ribs += [M.inst(32.0, 20.0, 10.7, 1.6, 0.9, 1.6, (70, 150, 150), rad=0.2),
             M.inst(32.0, 20.0, 8.9, 0.06, 2.6, 0.06, (58, 60, 70), mode=1),
             M.inst(32.0, 20.0, 7.4, 0.8, 0.9, 0.8, (255, 214, 130), emis=1.2, rad=0.25)]
    b.add(ribs)
    b.pack(32.0, 7.0, True)
    b.add(M.windmill(32.0, 2.5, float(md.fh[2, 31]), (246, 236, 214), (196, 96, 70)))
    md.point = (32.0, 20.0, 5.0)
    _marigold_sky(md)
    return _done(md)


def marigold_terrace() -> MapData:
    """A garden in three terraces. Main: the promenade and its broad steps up to the fountain terrace (the point).
    Round: the low garden path to the south, up the back steps. High: the upper lawn to the north, above it."""
    md = MapData("marigold_c", "THE TERRACE", "control", 64, 42)
    b = Builder(md, 23)
    _marigold_town(b, 47)
    plaza = (PAVING, (226, 210, 176))
    street = (COBBLE, (182, 166, 148))
    wood = (WOOD, (176, 126, 84))
    stone = (PAVING, (230, 220, 198))
    grass = (GRASS, (124, 176, 92))
    hedge = (GRASS, (78, 140, 74))
    trim = (TRIM, (236, 226, 204))
    _room(b, 25, wood)
    b.fill(10, 21, 24, 29, 0.0, street)  # the promenade
    b.fill(27, 15, 32, 33, 1.5, plaza, trim)  # the fountain terrace
    b.stairs(24, 20, 27, 30, 0.0, 1.5, "x", stone)
    b.fill(3, 31, 8, 37, 0.0, street)  # south: the garden path
    b.fill(8, 33, 32, 38, 0.0, grass)
    b.stairs(29, 31, 32, 34, 1.5, 0.0, "y", stone)
    b.fill(10, 29, 27, 33, 3.4, hedge)  # the tall hedge between the promenade and the garden
    b.fill(3, 11, 8, 19, 0.0, street)  # north: up to the lawn
    b.stairs(8, 11, 16, 14, 0.0, 4.0, "x", stone)
    b.fill(16, 7, 32, 14, 4.0, grass, trim)  # the upper lawn
    b.fill(27, 14, 32, 15, 4.0, stone, trim)  # its edge over the terrace
    # cover
    b.fill(31, 16, 32, 19, 2.7, (WATER, (70, 150, 170)), trim)  # the fountain's basin (mirrored: two cells wide)
    _blocks(b, ((28, 21, 29, 22, 1.1), (28, 26, 29, 27, 1.1), (28, 30, 29, 32, 1.2), (14, 22, 15, 25, 1.4),
                (19, 25, 20, 28, 1.4), (22, 22, 23, 23, 1.1), (13, 35, 14, 37, 1.3), (20, 33, 22, 34, 1.3),
                (26, 36, 27, 38, 1.3), (21, 8, 22, 10, 1.2), (28, 10, 29, 12, 1.2), (30, 7, 31, 9, 1.2),
                (5, 34, 6, 35, 1.1), (5, 14, 6, 15, 1.1)), hedge, trim)
    b.pack(18.5, 10.0)
    b.pack(16.5, 36.0)
    # things to look at
    _gate(b, 13.0, 21, 3.4, 3.8, _M_FRAME, _M_LEAF)
    for x, y, h in ((12.0, 31.5, 3.0), (17.5, 31.5, 3.4), (23.5, 31.5, 3.0)):
        b.add(M.tree(x, y, 3.4, h, (240, 170, 70)))
    for x, y, h in ((18.0, 8.5, 3.6), (24.0, 8.5, 3.2), (26.5, 9.0, 3.0)):
        b.add(M.tree(x, y, 4.0, h, (86, 170, 90)))
    for x, y in ((9.0, 34.0), (16.5, 34.0), (24.5, 37.4), (11.0, 37.4)):
        b.add(M.tree(x, y, 0.0, 3.6, (240, 170, 70) if int(x) % 2 else (86, 170, 90)))
    for x, y, c in ((28.5, 21.5, (255, 110, 150)), (28.5, 26.5, (255, 190, 70)), (22.5, 22.5, (190, 120, 255)),
                    (14.5, 23.5, (255, 110, 150)), (19.5, 26.5, (255, 190, 70))):
        b.add(M.flower_bush(x, y, float(md.fh[int(y), int(x)]), c, 0.8))
    for x, y in ((10.5, 21.5), (10.5, 28.5), (23.5, 21.5), (23.5, 28.5), (27.5, 15.5), (27.5, 32.5), (16.5, 13.5),
                 (8.5, 37.5)):
        b.add(M.lamp(x, y, float(md.fh[int(y), int(x)]), (255, 214, 130)))
    # a pergola along the lawn's edge
    for x in (17.0, 20.0, 23.0, 26.0):
        b.add([M.inst(x, 13.6, 5.2, 0.16, 2.4, 0.16, (240, 232, 214)), M.inst(x, 11.4, 5.2, 0.16, 2.4, 0.16, (240, 232, 214)),
               M.inst(x, 12.5, 6.45, 0.14, 0.14, 2.8, (176, 126, 84), math.pi / 2)])
    b.add([M.inst(21.5, 13.6, 6.36, 9.6, 0.14, 0.14, (176, 126, 84), math.pi / 2),
           M.inst(21.5, 11.4, 6.36, 9.6, 0.14, 0.14, (176, 126, 84), math.pi / 2)])
    b.add(M.railing(27.1, 14.9, 31.9, 14.9, 4.0, (240, 232, 214)))
    b.add(M.bunting(10.0, 21.4, 23.8, 28.6, 5.2, 11))
    b.add(M.stall(12.5, 27.5, 0.0, (250, 190, 60)))
    b.mirror_x()
    # the middle: the fountain's jet, a windmill on the hill behind the lawn
    b.add([M.inst(32.0, 17.5, 3.5, 0.5, 1.6, 0.5, (236, 226, 204), rad=0.2),
           M.inst(32.0, 17.5, 4.5, 1.1, 0.24, 1.1, (236, 226, 204), rad=0.3),
           M.inst(32.0, 17.5, 5.1, 0.24, 1.1, 0.24, (190, 230, 240), emis=0.4, mode=1, alpha=0.6, pat=3)])
    b.pack(32.0, 36.0, True)
    b.pack(32.0, 9.5, True)
    b.add(M.windmill(32.0, 3.0, float(md.fh[3, 31]), (246, 236, 214), (90, 110, 160)))
    md.point = (32.0, 24.0, 5.0)
    _marigold_sky(md)
    return _done(md)


# =====================================================================================================================
# LANTERN QUAY
# =====================================================================================================================
_L_BRICKS = ((150, 88, 78), (122, 94, 106), (100, 110, 130), (160, 114, 88), (106, 118, 114), (138, 102, 122))
_L_ROOFS = ((58, 66, 94), (82, 62, 78), (50, 82, 92))
_L_FRAME, _L_LEAF = (150, 146, 150), (74, 62, 70)
_L_LAMP = (255, 196, 120)


def _lantern_town(b: Builder, salt: int) -> None:
    md = b.md
    for y in range(md.h):
        for x in range(md.w // 2):
            lx, ly = (x + (4 if (y // 7) % 2 else 0)) // 7, y // 7
            b.fill(x, y, x + 1, y + 1, 8.0 + round(_h01(lx, ly, salt) * 4),
                   (ROOF, _L_ROOFS[int(_h01(lx, ly, salt + 5) * 2.99)]),
                   (BRICK, _L_BRICKS[int(_h01(lx, ly, salt + 3) * 5.99)]))


def _lantern_sky(md: MapData) -> None:
    md.sky = {"zenith": (0.05, 0.08, 0.24), "horizon": (0.56, 0.36, 0.50), "sun": (-0.50, 0.50, 0.62),
              "sun_col": (0.52, 0.60, 0.92), "amb_sky": (0.34, 0.40, 0.66), "amb_gnd": (0.36, 0.26, 0.26),
              "fog": (0.30, 0.28, 0.46), "fog_d": 130.0, "kind": 3.0, "cloud": 0.35, "lit": 1.0, "bloom": 0.9,
              "fog_h": (0.0, 0.3), "lift": (0.016, 0.012, 0.045), "gain": (1.0, 0.95, 0.94), "sat": 1.2}


def lantern_hall() -> MapData:
    """The fish market's great hall (the point is its middle, under the roof). Main: the street through its front
    door. Round: the canal quay to the south, in by the side door. High: the loading deck and the catwalk along the
    hall's north wall."""
    md = MapData("lantern_b", "MARKET HALL", "control", 76, 44)
    md.lights, md.glows = [], []
    b = Builder(md, 29)
    _lantern_town(b, 61)
    cobble = (COBBLE, (124, 126, 146))
    paving = (PAVING, (156, 152, 160))
    plank = (WOOD, (150, 112, 84))
    tile = (PAVING, (146, 110, 100))
    conc = (CONCRETE, (140, 142, 154))
    water = (WATER, (30, 92, 122))
    trim = (TRIM, (214, 208, 196))
    wall = (BRICK, (132, 96, 88))
    _room(b, 21, plank)
    b.fill(10, 17, 22, 25, 0.0, cobble)  # the street
    b.fill(22, 10, 38, 32, 0.0, tile)  # the hall
    b.fill(3, 9, 8, 15, 0.0, cobble)  # north alley
    b.stairs(8, 9, 14, 12, 0.0, 3.0, "x", conc)
    b.fill(14, 6, 22, 13, 3.0, conc, wall)  # the loading deck
    b.fill(3, 27, 8, 34, 0.0, cobble)  # south alley
    b.fill(3, 34, 38, 37, 0.0, plank)  # the canal quay
    b.fill(3, 37, 38, 40, -0.5, water, (CONCRETE, (104, 108, 122)))  # the canal
    b.fill(31, 32, 35, 34, 0.0, paving)  # the hall's side door
    # cover: pillars that hold the roof, stalls between them
    for x, y in ((26, 14), (26, 27), (32, 14), (32, 27), (27, 20), (27, 21)):
        b.fill(x, y, x + 1, y + 1, 6.0, trim)
    _crates(b, ((24, 17, 1.2), (24, 18, 1.7), (30, 24, 1.2), (31, 24, 1.2), (29, 17, 1.2), (34, 29, 1.2),
                (35, 16, 1.2), (35, 17, 1.7), (23, 29, 1.2), (24, 29, 1.2), (13, 19, 1.2), (17, 22, 1.2),
                (18, 22, 1.7), (16, 8, 1.1), (19, 11, 1.1), (10, 35, 1.1), (20, 35, 1.2), (21, 35, 1.2),
                (27, 34, 1.1), (5, 12, 1.1), (5, 31, 1.1)),
            ((190, 144, 92), (112, 140, 168), (168, 96, 84)))
    b.slab(22, 10, 38, 32, 6.0, 6.6, (ROOF, (60, 84, 96)))  # the hall's roof
    md.sb[13:17, 28:31] = 1.0e9  # two skylights a side
    md.st[13:17, 28:31] = -1.0e9
    md.sb[25:29, 28:31] = 1.0e9
    md.st[25:29, 28:31] = -1.0e9
    b.slab(21, 17, 22, 25, 4.2, 9.0, wall)  # the wall over its front door
    b.slab(31, 32, 35, 34, 3.4, 9.0, wall)  # and over the side door
    b.slab(22, 10, 38, 13, 2.6, 3.0, plank)  # the catwalk
    b.pack(17.5, 8.0)
    b.pack(14.5, 35.5)
    # things to look at
    _gate(b, 14.0, 17, 3.2, 3.6, _L_FRAME, _L_LEAF, lamp=(255, 170, 90))
    for x, y in ((10.5, 17.5), (10.5, 24.5), (20.5, 17.5), (20.5, 24.5), (8.5, 36.4), (18.5, 36.4), (28.5, 36.4),
                 (14.5, 12.5)):
        _lamp(b, x, y, _L_LAMP)
    for x, y in ((25.0, 16.0), (25.0, 26.0), (30.0, 21.0), (35.0, 26.0), (35.0, 12.0), (29.0, 30.0)):
        b.add(M.paper_lantern(x, y, 5.0, (255, 170, 90), 1.3))
        b.add([M.inst(x, y, 5.75, 0.04, 0.5, 0.04, (60, 50, 50))])
        _glow(md, x, y, 4.6, (255, 170, 90), 10.0)
    b.add(M.lantern_string(10.0, 17.3, 21.8, 17.3, 5.6, 8))
    b.add(M.lantern_string(10.0, 24.7, 21.8, 24.7, 5.6, 8, ((255, 206, 110), (120, 220, 200), (255, 120, 90))))
    b.add(M.lantern_string(3.4, 34.2, 37.8, 34.2, 4.8, 18))
    for x, y, yaw, c in ((27.5, 17.5, 0.0, (240, 96, 80)), (33.0, 23.5, math.pi / 2, (70, 160, 200)),
                         (25.0, 30.0, math.pi / 2, (250, 190, 60)), (34.0, 14.5, math.pi / 2, (240, 96, 80))):
        b.add(M.stall(x, y, yaw, c))
    for x, y, yaw, c, g in ((10.0, 18.5, 0.0, (60, 90, 120), (255, 120, 90)),
                            (22.0, 26.5, 0.0, (120, 70, 80), (120, 230, 210)),
                            (8.0, 30.0, 0.0, (70, 110, 90), (255, 206, 110))):
        b.add(M.hanging_sign(x, y, 3.0, yaw, c, g))
    b.add(M.railing(22.0, 13.0, 38.0, 13.0, 3.0, (96, 74, 60)))
    b.add(M.railing(14.1, 12.9, 21.9, 12.9, 3.0))
    for x, y in ((6.0, 36.6), (12.0, 36.6), (24.0, 36.6), (33.0, 36.6)):
        b.add(M.bollard(x, y, 0.0))
    for x, y in ((23.4, 11.6), (36.2, 30.4), (12.4, 24.3), (25.6, 35.2), (6.4, 33.2)):
        b.add(M.barrel(x, y, 0.0, (150, 104, 70) if int(x * 3) % 2 else (86, 110, 130)))
    b.add(M.boat(12.0, 38.5, -0.5, 0.0, (60, 120, 150), s=0.7))
    b.add(M.boat(26.0, 38.5, -0.5, math.pi, (190, 80, 64), sail=(236, 226, 204), s=0.7))
    b.add(M.crane(17.0, 3.5, float(md.fh[3, 17]), 1.2))
    b.add(M.chimney_pot(30.0, 5.0, float(md.fh[5, 30])))
    b.mirror_x()
    _mirror_lights(md)
    b.pack(38.0, 35.5, True)
    b.add(M.paper_lantern(38.0, 21.0, 4.6, (255, 206, 110), 2.2))  # the great lantern over the point
    b.add([M.inst(38.0, 21.0, 5.6, 0.06, 0.8, 0.06, (60, 50, 50))])
    _glow(md, 38.0, 21.0, 4.4, (255, 206, 110), 16.0, 1.5)
    b.add(M.boat(38.0, 38.5, -0.5, 0.0, (230, 190, 90), (120, 150, 170), s=0.7))
    md.point = (38.0, 21.0, 5.5)
    _lantern_sky(md)
    return _done(md)


def lantern_pier() -> MapData:
    """The long pier and the pavilion at its middle (the point). Main: along the boardwalk. Round: down the slipway
    and through the shallows to the south, up the pier's steps. High: the warehouse deck to the north, over it."""
    md = MapData("lantern_c", "THE PIER", "control", 76, 40)
    md.lights, md.glows = [], []
    b = Builder(md, 37)
    _lantern_town(b, 83)
    cobble = (COBBLE, (124, 126, 146))
    plank = (WOOD, (150, 112, 84))
    dark = (WOOD, (96, 74, 60))
    conc = (CONCRETE, (140, 142, 154))
    water = (WATER, (30, 92, 122))
    trim = (TRIM, (214, 208, 196))
    wall = (BRICK, (132, 96, 88))
    quay = (CONCRETE, (104, 108, 122))
    for y in range(35, 40):  # the breakwater
        for x in range(38):
            b.fill(x, y, x + 1, y + 1, 2.0 + round(2.5 * _h01(x // 3, y // 2, 15)), (ROCK, (76, 82, 102)))
    _room(b, 19, plank)
    b.fill(10, 15, 20, 23, 0.0, cobble)  # the quay street
    b.fill(20, 15, 38, 23, 0.0, plank, dark)  # the pier
    b.fill(12, 27, 38, 35, -0.5, water, quay)  # the shallows
    b.fill(20, 23, 38, 27, -0.5, water, quay)
    b.fill(3, 25, 8, 31, 0.0, cobble)  # south alley
    b.stairs(8, 27, 12, 31, 0.0, -0.5, "x", conc)  # the slipway
    b.fill(3, 7, 8, 13, 0.0, cobble)  # north alley
    b.stairs(8, 7, 14, 10, 0.0, 3.0, "x", conc)
    b.fill(14, 6, 32, 15, 3.0, conc, wall)  # the warehouse deck
    b.fill(32, 6, 38, 15, -0.5, water, quay)  # the basin behind the pavilion
    # cover
    for x in list(range(20, 29)) + list(range(33, 37)):  # cargo along the pier's south edge; the gap is its steps
        b.fill(x, 22, x + 1, 23, 1.1 + 0.5 * (x % 3 == 0), (CRATE, ((190, 144, 92), (112, 140, 168), (168, 96, 84))[x % 3]))
    b.fill(34, 16, 35, 17, 4.0, trim)  # the pavilion's posts
    b.fill(34, 21, 35, 22, 4.0, trim)
    _blocks(b, ((15, 29, 19, 32, 1.2), (24, 30, 27, 33, 1.2), (30, 27, 32, 29, 1.2)), plank, (WOOD, (110, 70, 60)))
    b.fill(17, 33, 20, 35, 0.0, plank, dark)  # pontoons
    b.fill(36, 28, 38, 31, 0.0, plank, dark)
    _crates(b, ((13, 17, 1.2), (16, 20, 1.2), (17, 20, 1.7), (24, 17, 1.2), (28, 19, 1.2), (29, 19, 1.2),
                (17, 8, 1.1), (22, 12, 1.2), (23, 12, 1.7), (28, 8, 1.2), (30, 13, 1.1), (5, 10, 1.1), (5, 28, 1.1)),
            ((190, 144, 92), (112, 140, 168), (168, 96, 84)))
    b.slab(34, 16, 38, 22, 4.0, 4.4, (ROOF, (60, 84, 96)))  # the pavilion's roof
    b.pack(20.5, 9.5)
    b.pack(18.5, 34.0)
    # things to look at
    _gate(b, 12.0, 15, 2.6, 3.4, _L_FRAME, _L_LEAF, lamp=(255, 170, 90))
    for x, y in ((10.5, 15.5), (10.5, 22.5), (19.5, 15.5), (26.5, 15.5), (14.5, 14.5), (24.5, 14.5), (8.5, 30.5)):
        _lamp(b, x, y, _L_LAMP)
    b.add(M.lantern_string(20.0, 15.2, 37.8, 15.2, 4.6, 10))
    b.add(M.lantern_string(20.0, 22.8, 37.8, 22.8, 4.6, 10, ((255, 206, 110), (120, 220, 200), (255, 120, 90))))
    b.add(M.lantern_string(10.0, 15.3, 19.8, 22.7, 5.4, 7))
    for x, y in ((16.0, 30.5), (25.5, 31.5)):  # the barges' lamps
        b.add(M.paper_lantern(x, y, 2.9, (255, 150, 70)))
        b.add([M.inst(x, y, 1.95, 0.08, 1.5, 0.08, (60, 50, 50))])
        _glow(md, x, y, 2.9, (255, 150, 70), 7.0)
    b.add(M.railing(14.1, 14.9, 31.9, 14.9, 3.0))
    b.add(M.railing(32.2, 15.1, 37.8, 15.1, 0.0, (96, 74, 60), 0.8))
    for x, y in ((21.0, 22.9), (29.4, 22.9), (32.6, 22.9), (37.0, 22.9), (17.2, 34.8), (36.2, 30.8)):
        b.add(M.bollard(x, y, 0.0))
    for x, y in ((12.4, 22.2), (18.4, 16.2), (26.2, 10.4), (15.6, 13.2)):
        b.add(M.barrel(x, y, float(md.fh[int(y), int(x)]), (150, 104, 70) if int(x * 3) % 2 else (86, 110, 130)))
    b.add(M.boat(23.0, 25.2, -0.5, 0.0, (60, 120, 150), s=0.8))
    b.add(M.boat(30.0, 33.0, -0.5, math.pi / 2 + 0.3, (190, 80, 64), sail=(236, 226, 204)))
    b.add(M.boat(35.0, 10.0, -0.5, math.pi / 2, (70, 90, 130), sail=(214, 96, 80), s=0.8))
    b.add(M.crane(22.0, 3.0, float(md.fh[3, 22]), 0.9))
    b.add(M.hanging_sign(10.0, 16.5, 3.0, 0.0, (60, 90, 120), (255, 120, 90)))
    b.mirror_x()
    _mirror_lights(md)
    b.pack(38.0, 29.5, True)
    b.add(M.paper_lantern(38.0, 19.0, 3.3, (255, 206, 110), 1.8))  # under the pavilion's roof
    _glow(md, 38.0, 19.0, 3.2, (255, 206, 110), 14.0, 1.4)
    b.add([M.inst(38.0, 19.0, 4.75, 1.4, 0.7, 1.4, (60, 84, 96), rad=0.2),
           M.inst(38.0, 19.0, 5.5, 0.12, 0.9, 0.12, (58, 60, 70), mode=1)])
    b.fill(36, 35, 40, 40, 3.0, (ROCK, (76, 82, 102)))
    b.add(M.lighthouse(38.0, 37.5, 3.0))
    _glow(md, 38.0, 37.5, 20.4, (255, 236, 170), 26.0, 2.0)
    b.add(M.lantern_string(27.5, 23.1, 48.5, 23.1, 3.6, 12))
    md.point = (38.0, 19.0, 5.0)
    _lantern_sky(md)
    return _done(md)


# =====================================================================================================================
# MOSSGATE RUINS
# =====================================================================================================================
_G_CLIFFS = ((150, 146, 118), (134, 138, 112), (160, 150, 124), (122, 130, 108))
_G_FRAME, _G_LEAF = (190, 182, 152), (128, 132, 108)


def _mossgate_cliffs(b: Builder, salt: float) -> None:
    md = b.md
    for y in range(md.h):
        for x in range(md.w // 2):
            n = (math.sin(x * 0.33 + 0.4 + salt) + math.sin(y * 0.24 + 2.2 - salt) + math.sin((x + y) * 0.17 + salt)) / 3
            h = 9.0 + round(2.0 * n + 2.5 * _h01(x // 4, y // 4, 12 + int(salt * 10)))
            b.fill(x, y, x + 1, y + 1, h, (GRASS, (64, 106, 60)),
                   (ROCK, _G_CLIFFS[int(_h01(x // 5, y // 5, 7 + int(salt * 10)) * 3.99)]))


def _mossgate_sky(md: MapData) -> None:
    md.sky = {"zenith": (0.22, 0.52, 0.80), "horizon": (0.80, 0.90, 0.78), "sun": (0.30, 0.86, -0.42),
              "sun_col": (1.0, 0.93, 0.74), "amb_sky": (0.50, 0.60, 0.66), "amb_gnd": (0.42, 0.38, 0.28),
              "fog": (0.76, 0.86, 0.74), "fog_d": 120.0, "kind": 5.0, "cloud": 0.45, "lit": 0.0,
              "fog_h": (-0.5, 0.22), "lift": (0.02, 0.03, 0.02), "gain": (0.98, 0.94, 0.86), "sat": 1.1}


def _greens(b: Builder, n: int, x0: float, y0: float, x1: float, y1: float) -> None:
    """Ferns and flowers at the foot of the cliffs."""
    md = b.md
    for i in range(n):
        x, y = b.rng.uniform(x0, x1), b.rng.uniform(y0, y1)
        z = float(md.fh[int(y), int(x)])
        near = max(float(md.fh[int(y) + dy, int(x) + dx]) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))) > z + 2
        if -0.01 < z < 4.6 and near and md.sb[int(y), int(x)] > 1e8 and not md.room[int(y), int(x)]:
            b.add(M.fern(x, y, z, b.rng.uniform(0.8, 1.4)) if i % 3 else
                  M.flower_bush(x, y, z, ((255, 110, 150), (255, 190, 70), (190, 120, 255))[(i // 3) % 3],
                                b.rng.uniform(0.7, 1.0)))


def mossgate_temple() -> MapData:
    """A temple's forecourt on a raised terrace (the point). Main: the causeway and the great steps. Round: the
    undercroft to the south, up its back stair. High: the ledge under the small stone head to the north."""
    md = MapData("mossgate_b", "TEMPLE TERRACE", "control", 72, 44)
    md.lights, md.glows = [], []
    b = Builder(md, 41)
    _mossgate_cliffs(b, 1.7)
    flag = (STONE, (190, 182, 152))
    block = (STONE, (172, 166, 138))
    dirt = (SAND, (150, 122, 88))
    grass = (GRASS, (104, 132, 70))
    _room(b, 22, flag)
    b.fill(10, 18, 20, 26, 0.0, flag)  # the causeway
    b.fill(24, 14, 36, 30, 2.0, flag, block)  # the terrace
    b.stairs(20, 16, 24, 28, 0.0, 2.0, "x", block)  # the great steps
    b.fill(3, 28, 8, 36, 0.0, dirt)  # south path
    b.fill(3, 34, 36, 39, 0.0, dirt)  # the undercroft
    b.stairs(30, 30, 34, 34, 2.0, 0.0, "y", block)  # its back stair
    b.fill(3, 9, 8, 16, 0.0, dirt)  # north path
    b.stairs(8, 9, 16, 12, 0.0, 4.0, "x", block)
    b.fill(16, 6, 36, 12, 4.0, grass, block)  # the ledge
    b.fill(24, 12, 36, 14, 4.0, flag, block)  # its edge over the terrace
    b.fill(33, 2, 36, 6, 6.0, flag, block)  # the small head's plinth
    # cover
    _blocks(b, ((27, 17, 28, 18, 2.4), (27, 26, 28, 27, 1.4), (30, 21, 31, 23, 1.2), (33, 15, 34, 16, 1.3),
                (32, 28, 33, 29, 2.4), (13, 20, 14, 21, 2.4), (16, 24, 17, 25, 1.3), (12, 35, 13, 36, 1.4),
                (20, 37, 22, 38, 1.4), (27, 35, 28, 37, 1.4), (20, 8, 21, 9, 1.2), (26, 10, 27, 12, 1.2),
                (31, 7, 32, 8, 1.2), (5, 12, 6, 13, 1.1), (5, 31, 6, 32, 1.1)), (STONE, (200, 190, 158)), block)
    b.slab(8, 34, 36, 39, 3.2, 8.5, (ROCK, (128, 132, 108)))  # the undercroft's roof
    b.slab(17, 18, 19, 26, 3.6, 5.2, block)  # the gate over the causeway
    b.pack(19.5, 9.0)
    b.pack(15.5, 36.5)
    # things to look at
    _gate(b, 13.5, 18, 3.0, 3.4, _G_FRAME, _G_LEAF)
    for x, y, h, br in ((10.5, 18.5, 3.0, False), (10.5, 25.5, 3.0, True), (24.5, 14.5, 3.4, False),
                        (24.5, 29.5, 2.2, True), (29.5, 14.5, 3.0, False), (29.5, 29.5, 3.4, False),
                        (34.5, 29.5, 2.0, True), (17.0, 11.5, 2.4, True)):
        b.add(M.pillar(x, y, float(md.fh[int(y), int(x)]), h, broken=br))
    for x, y in ((16.5, 17.5), (16.5, 26.5), (19.5, 17.5), (19.5, 26.5)):
        b.add(M.pillar(x, y, 0.0, 3.3))
    for x, y in ((20.5, 16.5), (20.5, 27.5), (25.0, 21.0), (9.5, 19.0), (9.5, 25.0), (10.0, 36.5), (24.0, 36.5),
                 (33.5, 36.5), (24.5, 12.5)):
        z = float(md.fh[int(y), int(x)])
        b.add(M.brazier(x, y, z))
        _glow(md, x, y, z + 1.6, (255, 160, 60), 9.0)
    for x, y, h in ((6.0, 4.0, 9.0), (14.0, 3.0, 10.0), (24.0, 2.5, 8.5), (2.5, 13.0, 9.0), (13.0, 14.5, 8.5),
                    (2.5, 40.5, 9.5), (12.0, 41.5, 10.0), (23.0, 42.0, 9.0), (33.0, 41.5, 10.5), (14.0, 30.5, 8.0),
                    (1.5, 33.0, 9.0), (21.5, 31.0, 8.5)):
        b.add(M.jungle_tree(x, y, float(md.fh[int(y), int(x)]), h, (44, 124, 72) if int(x) % 2 else (60, 140, 70)))
    for x, y, h, lean, yaw in ((18.0, 7.5, 6.0, 0.5, 1.2), (28.0, 7.0, 6.5, 0.6, 0.3), (4.0, 14.5, 5.5, 0.4, 0.8),
                               (22.5, 13.5, 5.5, 0.4, 5.0)):
        b.add(M.palm(x, y, float(md.fh[int(y), int(x)]), h, lean, yaw))
    _greens(b, 40, 3.0, 6.0, 35.5, 39.0)
    for x, y, w, h, d, yaw in ((26.5, 19.5, 1.4, 0.8, 1.0, 0.5), (12.0, 23.5, 1.2, 0.7, 0.9, 2.0),
                               (33.0, 25.0, 1.0, 0.6, 0.9, 0.9), (17.0, 36.0, 1.5, 0.8, 1.2, 0.3)):
        b.add(M.stone_block(x, y, float(md.fh[int(y), int(x)]), w, h, d, yaw))
    b.add(M.totem(8.5, 28.5, 0.0, 0.0))
    b.add(M.totem(8.5, 15.5, 0.0, 0.0))
    b.mirror_x()
    _mirror_lights(md)
    b.pack(36.0, 36.5, True)
    b.pack(36.0, 9.0, True)
    if load_mesh("idol") is not None:
        md.meshes.append(("idol", 36.0, 4.0, 6.0, math.pi / 2, 0.55))
    else:
        b.add(M.idol(36.0, 4.0, 6.0, 0.55))
    b.add([M.inst(36.0, 22.0, 5.2, 0.9, 6.0, 0.9, (150, 255, 220), emis=0.5, mode=1, alpha=0.1, pat=3)])
    md.point = (36.0, 22.0, 5.5)
    _mossgate_sky(md)
    return _done(md)


def mossgate_river() -> MapData:
    """The ford across the river (the point). Main: the jungle path to the ford. Round: the beach to the south and
    up the river bed. High: the ledge to the north and its rope bridge over the water."""
    md = MapData("mossgate_c", "RIVER BANK", "control", 72, 44)
    md.lights, md.glows = [], []
    b = Builder(md, 43)
    _mossgate_cliffs(b, 3.1)
    flag = (STONE, (190, 182, 152))
    block = (STONE, (172, 166, 138))
    dirt = (SAND, (150, 122, 88))
    grass = (GRASS, (104, 132, 70))
    bank = (SAND, (206, 186, 136))
    water = (WATER, (44, 132, 126))
    plank = (WOOD, (140, 104, 72))
    rock = (ROCK, (120, 126, 104))
    _room(b, 22, flag)
    b.fill(10, 18, 27, 26, 0.0, dirt)  # the jungle path
    b.fill(27, 16, 31, 28, 0.0, bank)  # the river bank
    b.fill(31, 4, 36, 41, -0.5, water, rock)  # the river
    b.fill(31, 17, 36, 27, 0.0, flag, block)  # the ford
    b.fill(3, 28, 8, 36, 0.0, dirt)  # south path
    b.fill(3, 33, 31, 40, 0.0, bank)  # the beach
    b.fill(3, 8, 8, 16, 0.0, dirt)  # north path
    b.stairs(8, 8, 14, 11, 0.0, 3.0, "x", block)
    b.fill(14, 5, 31, 12, 3.0, grass, rock)  # the ledge
    b.fill(27, 12, 31, 16, 3.0, grass, rock)  # its end over the bank
    b.fill(34, 33, 36, 36, 0.0, bank)  # a sandbar
    # cover
    _blocks(b, ((32, 19, 33, 20, 1.3), (33, 24, 34, 26, 1.2), (28, 21, 29, 23, 1.2), (14, 20, 15, 21, 2.4),
                (19, 23, 20, 25, 1.3), (23, 19, 24, 20, 1.2), (13, 36, 15, 37, 1.2), (21, 37, 22, 39, 1.3),
                (26, 34, 27, 35, 1.2), (33, 30, 34, 31, 1.6), (32, 38, 33, 39, 1.6), (33, 13, 34, 14, 1.7),
                (19, 7, 20, 9, 1.2), (25, 9, 26, 10, 1.2), (5, 11, 6, 12, 1.1), (5, 31, 6, 32, 1.1)),
            (STONE, (200, 190, 158)), block)
    b.slab(31, 7, 36, 10, 2.6, 3.0, plank)  # the rope bridge
    b.pack(18.5, 6.5)
    b.pack(16.5, 38.0)
    # things to look at
    _gate(b, 14.5, 18, 3.0, 3.4, _G_FRAME, _G_LEAF)
    for x, y, h, br in ((10.5, 18.5, 3.0, False), (10.5, 25.5, 3.0, True), (30.5, 17.5, 2.6, False),
                        (30.5, 26.5, 2.0, True)):
        b.add(M.pillar(x, y, 0.0, h, broken=br))
    for x, y in ((26.5, 17.0), (26.5, 27.0), (9.5, 19.0), (9.5, 25.0), (30.0, 11.0), (9.0, 34.0)):
        z = float(md.fh[int(y), int(x)])
        b.add(M.brazier(x, y, z))
        _glow(md, x, y, z + 1.6, (255, 160, 60), 9.0)
    for x, y, h in ((6.0, 3.5, 9.0), (15.0, 2.5, 10.0), (25.0, 2.5, 8.5), (2.5, 13.0, 9.0), (13.0, 14.5, 8.5),
                    (2.5, 41.5, 9.5), (12.0, 42.0, 10.0), (23.0, 42.5, 9.0), (29.5, 42.0, 10.5), (14.0, 30.0, 8.0),
                    (1.5, 31.0, 9.0), (22.0, 29.5, 8.5), (20.0, 15.0, 9.0)):
        b.add(M.jungle_tree(x, y, float(md.fh[int(y), int(x)]), h, (44, 124, 72) if int(x) % 2 else (60, 140, 70)))
    for x, y, h, lean, yaw in ((11.0, 39.0, 6.5, 0.6, 1.2), (19.0, 39.3, 6.0, 0.5, 0.3), (27.0, 38.5, 7.0, 0.7, 1.9),
                               (29.5, 34.0, 5.5, 0.4, 5.0), (28.0, 27.4, 6.0, 0.5, 4.0), (16.0, 6.0, 6.0, 0.6, 2.0),
                               (24.0, 11.0, 5.5, 0.4, 0.8), (28.5, 16.6, 5.5, 0.5, 2.6)):
        b.add(M.palm(x, y, float(md.fh[int(y), int(x)]), h, lean, yaw))
    _greens(b, 44, 3.0, 5.0, 30.5, 40.0)
    for x, y, w, h, d, yaw in ((24.5, 24.5, 1.4, 0.8, 1.0, 0.5), (12.0, 22.5, 1.2, 0.7, 0.9, 2.0),
                               (17.0, 35.0, 1.6, 0.9, 1.1, 1.1), (23.0, 36.5, 1.5, 0.8, 1.2, 0.3)):
        b.add(M.stone_block(x, y, float(md.fh[int(y), int(x)]), w, h, d, yaw))
    b.add(M.log_pile(10.5, 37.5, 0.0, 0.4))
    b.add(M.totem(8.5, 28.5, 0.0, 0.0))
    b.add(M.totem(8.5, 15.5, 0.0, 0.0))
    b.mirror_x()
    _mirror_lights(md)
    b.pack(36.0, 34.5, True)
    b.add(M.rope_bridge(31.0, 8.5, 41.0, 8.5, 3.0, 2.9))
    b.add(M.waterfall(36.0, 4.2, -0.5, float(md.fh[2, 35]), 9.0, math.pi / 2))
    b.add([M.inst(36.0, 22.0, 0.5, 1.2, 0.9, 1.2, (226, 216, 180), rad=0.12),
           M.inst(36.0, 22.0, 1.3, 0.6, 0.6, 0.6, (120, 255, 210), emis=2.0, rad=9.0)])
    _glow(md, 36.0, 22.0, 1.6, (120, 255, 210), 10.0, 1.2)
    md.point = (36.0, 22.0, 5.0)
    _mossgate_sky(md)
    return _done(md)


SECTIONS = {"marigold": (marigold_arcade, marigold_terrace), "lantern": (lantern_hall, lantern_pier),
            "mossgate": (mossgate_temple, mossgate_river)}
# the old arena's own gates to the two new places: (x, the wall's line y, wide, tall), looking south
_OLD_GATES = {"marigold": ((14.5, 5, 3.0, 2.6, _M_FRAME, _M_LEAF, None),),
              "lantern": ((14.0, 5, 3.0, 2.6, _L_FRAME, _L_LEAF, None),),
              "mossgate": ((12.5, 8, 3.0, 2.5, _G_FRAME, _G_LEAF, None),)}


def _shift_row(r: list, oy: float) -> list:
    return [*r[:2], r[2] + oy, *r[3:]]


def compose(base: MapData) -> MapData:
    """The map with its three places one under the other; the first is ``base`` as it always was."""
    key = base.key
    for x, y, wide, tall, frame, leaf, lamp in _OLD_GATES.get(key, ()):
        bb = Builder(base)
        n0 = len(base.props)
        _gate(bb, x, y, wide, tall, frame, leaf, lamp=lamp)
        base.props += [M.mirror_row(r, base.w) for r in base.props[n0:]]
        for cx in range(int(x - wide / 2 - 0.6), int(x + wide / 2 + 0.6) + 1):  # the same bay on the east side
            base.side_mat[y - 1, base.w - 1 - cx] = base.side_mat[y - 1, cx]
            base.side_col[y - 1, base.w - 1 - cx] = base.side_col[y - 1, cx]
    secs = [base] + [fn() for fn in SECTIONS[key]]
    md = MapData(key, base.name, base.mode, base.w, sum(s.h for s in secs))
    md.blurb, md.sky, md.overview = base.blurb, base.sky, base.overview
    oy = 0
    for i, s in enumerate(secs):
        if s.w != md.w:
            raise ValueError(f"{s.key}: every place of a map is as wide as the map")
        for k in _GRID:
            getattr(md, k)[oy:oy + s.h] = getattr(s, k)
        for k in ("room", "door"):
            a = getattr(s, k).copy()
            a[a > 0] += 2 * i
            getattr(md, k)[oy:oy + s.h] = a
        for rid, r in s.rooms.items():
            x0, y0, x1, y1 = r["rect"]
            md.rooms[rid + 2 * i] = {"spawns": [(x, y + oy, yaw) for x, y, yaw in r["spawns"]],
                                     "doors": [(a, b + oy, c, d + oy, h) for a, b, c, d, h in r["doors"]],
                                     "rect": (x0, y0 + oy, x1, y1 + oy), "h": r["h"]}
        point = (s.point[0], s.point[1] + oy, s.point[2])
        md.sections.append({
            "name": NAMES[key][i], "point": point, "rooms": (1 + 2 * i, 2 + 2 * i), "rows": (oy, oy + s.h),
            "props": [_shift_row(r, oy) for r in s.props], "fx_rows": [_shift_row(r, oy) for r in s.fx_rows],
            "packs": [(x, y + oy, big) for x, y, big in s.packs],
            "lights": [(x, y + oy, z, c, r) for x, y, z, c, r in s.lights],
            "glows": [(g[0], g[1] + oy, *g[2:]) for g in s.glows],
            "meshes": [(m[0], m[1], m[2] + oy, *m[3:]) for m in s.meshes]})
        md.areas.append((NAMES[key][i], point))
        oy += s.h
    md.use_area(0)
    return md
