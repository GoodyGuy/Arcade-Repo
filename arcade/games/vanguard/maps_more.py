"""Vanguard's three newer maps: a harbour market at blue hour (control), an alpine village on a cable-car line
(escort) and a temple court in the jungle (control). Same grid and ``Builder`` as maps.py; each has three ways in (the
main road, a low or covered way round, and a high way with a bridge), packs on the ways round, and a landmark."""

from __future__ import annotations

import math

from . import models as M
from .meshes import load as load_mesh
from .maps import (BRICK, COBBLE, CONCRETE, GRASS, ICE, METAL, PAVING, PLASTER, ROCK, ROOF, SAND, SNOW, STONE, TIMBER,
                   TRIM, WATER, WOOD, Builder, MapData, _h01, track_at)


def _disc(b: Builder, cx: float, cy: float, r: float, h: float, top: tuple, side: tuple | None = None) -> None:
    for y in range(int(cy - r) - 1, int(cy + r) + 2):
        for x in range(int(cx - r) - 1, int(cx + r) + 2):
            if math.hypot(x + 0.5 - cx, y + 0.5 - cy) < r:
                b.fill(x, y, x + 1, y + 1, h, top, side)


def _crates(b: Builder, spots: tuple, cols: tuple) -> None:
    for x, y, h in spots:
        b.crate(x, y, h, cols[(x * 7 + y) % len(cols)])


def _glow(md: MapData, x: float, y: float, z: float, col: tuple, rad: float = 9.0, k: float = 1.0) -> None:
    """A lamp that really lights what is near it (the renderer uses the nearest few each frame)."""
    md.lights.append((x, y, z, (col[0] / 255 * 0.55 * k, col[1] / 255 * 0.55 * k, col[2] / 255 * 0.55 * k), rad))
    md.glows.append((x, y, z, 1.1, col[0], col[1], col[2], 0.5 * k))


def _lamp(b: Builder, x: float, y: float, col: tuple, rad: float = 10.0) -> None:
    z = float(b.md.fh[int(y), int(x)])
    b.add(M.lamp(x, y, z, col))
    _glow(b.md, x, y, z + 3.5, col, rad)


def _done(md: MapData) -> MapData:
    """See-through scenery (smoke, light beams) is drawn with the other see-through things, not with the solid."""
    md.fx_rows = [r for r in md.props if r[21] < 0.99]
    md.props = [r for r in md.props if r[21] >= 0.99]
    return md


# =====================================================================================================================
# LANTERN QUAY - control
# =====================================================================================================================
def lantern_quay() -> MapData:
    md = MapData("lantern", "LANTERN QUAY", "control", 76, 50)
    md.blurb = ("A harbour market just after sunset. Hold the clock on the quay square; the market hall runs behind "
                "it, a footbridge crosses above it and the shallows lie open to the south.")
    md.lights, md.glows = [], []
    b = Builder(md, 11)
    bricks = ((150, 88, 78), (122, 94, 106), (100, 110, 130), (160, 114, 88), (106, 118, 114), (138, 102, 122))
    roofs = ((58, 66, 94), (82, 62, 78), (50, 82, 92))
    for y in range(md.h):
        for x in range(38):
            lx, ly = (x + (4 if (y // 7) % 2 else 0)) // 7, y // 7
            b.fill(x, y, x + 1, y + 1, 8.0 + round(_h01(lx, ly, 21) * 4), (ROOF, roofs[int(_h01(lx, ly, 5) * 2.99)]),
                   (BRICK, bricks[int(_h01(lx, ly, 3) * 5.99)]))
    cobble = (COBBLE, (124, 126, 146))
    paving = (PAVING, (156, 152, 160))
    plank = (WOOD, (150, 112, 84))
    tile = (PAVING, (146, 110, 100))
    conc = (CONCRETE, (140, 142, 154), )
    water = (WATER, (30, 92, 122))
    trim = (TRIM, (214, 208, 196))
    wall = (BRICK, (132, 96, 88))
    # the harbour: knee-deep water inside a breakwater
    b.fill(3, 38, 38, 46, -0.5, water, (CONCRETE, (104, 108, 122)))
    for y in range(46, 50):
        for x in range(38):
            b.fill(x, y, x + 1, y + 1, 2.0 + round(2.5 * _h01(x // 3, y // 2, 5)), (ROCK, (76, 82, 102)))
    # the team's room and its three doors
    b.room(1, 2, 20, 9, 30, 0.0, plank, [(4.5, 22.5, 0.0), (4.5, 25.0, 0.0), (4.5, 27.5, 0.0), (6.5, 23.7, 0.0),
                                         (6.5, 26.3, 0.0)])
    b.door(1, 9, 23, 10, 27, plank)
    b.door(1, 4, 19, 7, 20, plank)
    b.door(1, 4, 30, 7, 31, plank)
    b.fill(10, 21, 27, 29, 0.0, cobble)  # the main street
    b.fill(3, 13, 8, 19, 0.0, cobble)  # north alley
    b.fill(3, 5, 38, 11, 0.0, tile)  # the market hall, right through behind the square
    b.fill(3, 11, 8, 13, 0.0, tile)
    b.fill(11, 11, 14, 21, 0.0, cobble)  # street <-> hall
    b.fill(33, 11, 38, 13, 0.0, tile)  # the hall's great door onto the square
    b.stairs(14, 19, 20, 21, 0.0, 3.0, "x", conc)
    b.fill(20, 13, 27, 21, 3.0, conc, wall)  # the loading deck
    b.fill(27, 13, 38, 38, 0.0, paving)  # the quay square
    b.fill(3, 31, 8, 37, 0.0, cobble)  # south alley
    b.fill(8, 33, 27, 38, 0.0, plank)  # the boardwalk
    b.fill(10, 29, 13, 33, 0.0, cobble)
    b.fill(22, 29, 26, 33, 0.0, cobble)
    b.fill(30, 38, 32, 44, 0.0, plank, (WOOD, (96, 74, 60)))  # a jetty
    b.fill(36, 38, 38, 45, 0.0, plank, (WOOD, (96, 74, 60)))  # the long jetty in the middle
    b.fill(12, 40, 18, 43, 0.7, plank, (WOOD, (110, 70, 60)))  # a moored barge (cover out in the water)
    b.fill(22, 41, 25, 44, 0.7, plank, (WOOD, (70, 96, 110)))
    # the clock's round base and plinth
    _disc(b, 38.0, 25.0, 4.6, 0.4, (PAVING, (198, 186, 168)), trim)
    b.fill(37, 24, 38, 26, 1.5, trim)
    # cover
    for x0, y0, x1, y1, h in ((33, 20, 34, 22, 1.2), (33, 28, 34, 30, 1.2), (29, 24, 30, 26, 1.6)):
        b.fill(x0, y0, x1, y1, h, trim, wall)
    _crates(b, ((16, 22, 1.2), (17, 22, 1.2), (16, 23, 1.7), (20, 27, 1.2), (21, 27, 1.2), (24, 23, 1.2),
                (29, 20, 1.2), (30, 20, 1.7), (31, 35, 1.2), (32, 35, 1.2), (28, 31, 1.2), (14, 35, 1.2),
                (19, 34, 1.2), (20, 34, 1.7), (6, 15, 1.1), (22, 15, 1.1), (25, 19, 1.1), (36, 42, 1.1),
                (14, 41, 1.0), (23, 42, 0.9), (20, 6, 1.2), (21, 6, 1.2), (28, 9, 1.2), (35, 6, 1.2), (8, 9, 1.1)),
            ((190, 144, 92), (112, 140, 168), (168, 96, 84)))
    for x in (10, 17, 24, 31):  # the hall's pillars
        b.fill(x, 7, x + 1, 9, 3.4, trim)
    b.slab(3, 5, 38, 11, 3.4, 4.2, (ROOF, (60, 84, 96)))  # the hall's roof
    for x0, y0, x1, y1 in ((3, 11, 8, 13), (11, 11, 14, 13), (33, 11, 38, 13)):  # lintels over its doors
        b.slab(x0, y0, x1, y1, 3.2, 8.0, wall)
    b.slab(27, 15, 38, 18, 2.6, 3.0, (WOOD, (120, 88, 66)))  # the footbridge, deck to deck
    b.pack(24.5, 15.0)
    b.pack(12.5, 36.0)
    # things to look at
    for x, y in ((10.5, 21.5), (10.5, 28.5), (26.5, 21.5), (26.5, 28.5), (27.5, 37.5), (8.5, 37.4), (18.5, 37.4)):
        _lamp(b, x, y, (255, 196, 120))
    for x, y in ((6.0, 8.0), (13.5, 8.0), (20.5, 8.0), (27.5, 8.0), (34.5, 8.0)):  # lanterns under the hall roof
        b.add(M.paper_lantern(x, y, 2.9, (255, 170, 90), 1.2))
        _glow(md, x, y, 2.6, (255, 170, 90), 9.0)
    b.add(M.lantern_string(10.0, 21.3, 26.8, 21.3, 5.6, 9))
    b.add(M.lantern_string(10.0, 28.7, 26.8, 28.7, 5.6, 9, ((255, 206, 110), (120, 220, 200), (255, 120, 90))))
    b.add(M.lantern_string(27.2, 13.4, 37.8, 22.0, 7.6, 8))
    b.add(M.lantern_string(27.2, 37.0, 37.8, 28.0, 7.6, 8))
    b.add(M.lantern_string(3.4, 13.5, 7.6, 18.5, 4.6, 4))
    b.add(M.lantern_string(3.4, 36.5, 7.6, 31.5, 4.6, 4))
    for x, y, yaw, c in ((27.0, 24.0, math.pi, (240, 96, 80)), (14.5, 21.0, math.pi / 2, (70, 160, 200)),
                         (21.0, 29.0, -math.pi / 2, (250, 190, 70)), (30.0, 13.0, math.pi / 2, (240, 96, 80))):
        b.add(M.awning(x, y, 2.6, yaw, c))
    b.add(M.stall(30.5, 33.0, 0.0, (250, 190, 60)))
    b.add(M.stall(16.5, 8.0, math.pi / 2, (240, 96, 80)))
    b.add(M.stall(26.5, 8.0, math.pi / 2, (70, 160, 200)))
    for x, y, yaw, c, g in ((10.0, 22.5, 0.0, (60, 90, 120), (255, 120, 90)), (27.0, 31.5, math.pi, (120, 70, 80),
                                                                                (120, 230, 210)),
                            (8.0, 16.0, 0.0, (70, 110, 90), (255, 206, 110))):
        b.add(M.hanging_sign(x, y, 3.0, yaw, c, g))
    b.add(M.railing(20.2, 20.8, 26.8, 20.8, 3.0))
    b.add(M.railing(27.0, 15.1, 38.0, 15.1, 3.0, (96, 74, 60)))
    b.add(M.railing(27.0, 17.9, 38.0, 17.9, 3.0, (96, 74, 60)))
    b.add(M.railing(30.1, 38.2, 30.1, 43.8, 0.0, (96, 74, 60), 0.8))
    for x, y in ((9.0, 37.6), (13.0, 37.6), (22.0, 37.6), (26.0, 37.6), (31.0, 43.4), (37.0, 44.4), (33.5, 37.6)):
        b.add(M.bollard(x, y, 0.0))
    for x, y in ((15.2, 36.2), (15.9, 36.6), (24.4, 30.2), (5.2, 34.4), (33.6, 14.4), (12.4, 12.3)):
        b.add(M.barrel(x, y, 0.0, (150, 104, 70) if int(x * 3) % 2 else (86, 110, 130)))
    for x, y in ((12.4, 41.5), (17.6, 41.5), (23.5, 43.6)):  # the barges' lamps
        b.add(M.paper_lantern(x, y, 2.4, (255, 150, 70)))
        b.add([M.inst(x, y, 1.45, 0.08, 1.5, 0.08, (60, 50, 50))])
        _glow(md, x, y, 2.4, (255, 150, 70), 7.0)
    b.add(M.boat(8.0, 43.0, -0.5, 0.35, (60, 120, 150)))
    b.add(M.boat(27.0, 42.0, -0.5, math.pi / 2 + 0.2, (190, 80, 64), sail=(236, 226, 204)))
    b.add(M.boat(20.0, 45.0, -0.5, math.pi - 0.2, (230, 190, 90), (120, 150, 170)))
    b.add(M.boat(33.6, 41.5, -0.5, -math.pi / 2, (70, 90, 130), sail=(214, 96, 80), s=0.8))
    b.add(M.crane(21.5, 3.0, float(md.fh[3, 21]), 0.9))
    b.add(M.chimney_pot(12.0, 16.0, float(md.fh[16, 12])))
    b.add(M.chimney_pot(16.0, 31.0, float(md.fh[31, 16])))
    b.mirror_x()
    # the middle (not mirrored)
    b.pack(38.0, 8.0, True)
    b.pack(38.0, 43.5, True)
    if load_mesh("clock") is not None:
        md.meshes.append(("clock", 38.0, 25.0, 1.5, 0.0, 0.85))
    else:
        b.add(M.clock_tower(38.0, 25.0, 1.5))
    _glow(md, 38.0, 25.0, 9.6, (255, 190, 90), 16.0, 1.5)
    md.lights += [(md.w - x, y, z, c, r) for x, y, z, c, r in md.lights if abs(x - md.w / 2) > 0.6]
    md.glows += [(md.w - g[0], *g[1:]) for g in md.glows if abs(g[0] - md.w / 2) > 0.6]
    b.fill(36, 46, 40, 50, 3.0, (ROCK, (76, 82, 102)))
    b.add(M.lighthouse(38.0, 48.0, 3.0))
    _glow(md, 38.0, 48.0, 20.4, (255, 236, 170), 26.0, 2.0)
    b.add(M.lantern_string(27.5, 38.2, 48.5, 38.2, 5.0, 12))
    md.point = (38.0, 25.0, 5.5)
    md.control_rooms = (1, 2)
    md.sky = {"zenith": (0.05, 0.08, 0.24), "horizon": (0.56, 0.36, 0.50), "sun": (-0.50, 0.50, 0.62),
              "sun_col": (0.52, 0.60, 0.92), "amb_sky": (0.34, 0.40, 0.66), "amb_gnd": (0.36, 0.26, 0.26),
              "fog": (0.30, 0.28, 0.46), "fog_d": 130.0, "kind": 3.0, "cloud": 0.35, "lit": 1.0, "bloom": 0.9,
              "fog_h": (0.0, 0.3), "lift": (0.016, 0.012, 0.045), "gain": (1.0, 0.95, 0.94), "sat": 1.2}
    md.overview = (38.0, 25.0, 34.0)
    return _done(md)


# =====================================================================================================================
# FROSTLINE HALT - escort
# =====================================================================================================================
def frostline_halt() -> MapData:
    md = MapData("frostline", "FROSTLINE HALT", "escort", 130, 58)
    md.blurb = ("A mountain village on a cable-car line, early on a clear morning. Push the generator sled from the "
                "station down the lane, across the square and the gorge bridge, and up to the observatory.")
    md.lights, md.glows = [], []
    b = Builder(md, 5)
    for y in range(md.h):
        for x in range(md.w):
            n = (math.sin(x * 0.19 + 0.7) + math.sin(y * 0.31 + 1.9) + math.sin((x - y) * 0.11)) / 3
            h = 9.0 + round(2.5 * n + 2.5 * _h01(x // 4, y // 4, 6))
            b.fill(x, y, x + 1, y + 1, h, (SNOW, (236, 242, 252)),
                   (ROCK, ((112, 104, 112), (96, 94, 108), (126, 114, 116))[int(_h01(x // 6, y // 6, 3) * 2.99)]))
    road = (SNOW, (214, 222, 238))
    snow = (SNOW, (240, 245, 253))
    stone = (STONE, (170, 174, 186))
    wall = (STONE, (150, 154, 168))
    plank = (WOOD, (156, 116, 84))
    paving = (PAVING, (176, 180, 194))
    ice = (ICE, (170, 214, 238))
    metal = (METAL, (128, 140, 160))
    timber = ((150, 104, 74), (128, 88, 66), (170, 122, 84), (120, 96, 84))
    # (the cart starts 15 m out of the attackers' room: a hero who dies comes back there, never at the cart)
    track = [(22.0, 28.0), (44.0, 28.0), (56.0, 40.0), (78.0, 40.0), (98.0, 40.0), (108.0, 28.0), (119.0, 28.0)]

    def house(x0: int, y0: int, x1: int, y1: int, h: float, k: int, along: str = "x",
              roof: tuple = (150, 70, 60)) -> None:
        b.fill(x0, y0, x1, y1, h, (SNOW, (240, 245, 253)), (TIMBER, timber[k % 4]))
        b.add(M.gable_roof(x0, y0, x1, y1, h, roof, along, snow=True))
        if k % 2 == 0:
            b.add(M.chimney_pot(x0 + 1.5, y0 + 1.5, h + 0.8))

    # --- the station and the lane ---
    b.room(1, 2, 23, 9, 33, 0.0, plank, [(4.5, 25.0, 0.0), (4.5, 28.0, 0.0), (4.5, 31.0, 0.0), (6.5, 26.5, 0.0),
                                         (6.5, 29.5, 0.0)])
    b.door(1, 9, 26, 10, 30, plank)
    b.door(1, 4, 22, 7, 23, plank)
    b.door(1, 4, 33, 7, 34, plank)
    b.fill(10, 23, 48, 33, 0.0, road)
    b.fill(16, 33, 44, 36, 0.0, snow)
    b.fill(3, 14, 10, 22, 0.0, snow)
    b.stairs(10, 16, 16, 19, 0.0, 3.0, "x", stone)
    b.fill(16, 13, 46, 21, 3.0, snow, wall)  # the upper lane
    b.stairs(46, 15, 52, 18, 3.0, 0.0, "x", stone)
    b.fill(52, 13, 58, 21, 0.0, snow)  # the back lane
    b.fill(48, 19, 53, 25, 0.0, snow)
    b.fill(3, 34, 10, 42, 0.0, snow)
    b.stairs(10, 37, 16, 40, 0.0, -3.0, "x", stone)
    b.fill(16, 36, 44, 43, -3.0, snow, (ROCK, (104, 100, 112)))  # the creek bed
    b.fill(18, 38, 42, 41, -3.2, ice)
    b.stairs(44, 38, 50, 41, -3.0, 0.0, "x", stone)
    house(18, 5, 26, 12, 9.0, 0)
    house(28, 6, 35, 12, 8.0, 1, roof=(70, 110, 130))
    house(37, 5, 45, 12, 9.5, 2)
    house(20, 33, 28, 36, 5.5, 3, roof=(70, 110, 130))
    house(34, 33, 41, 36, 5.0, 0)
    house(12, 5, 16, 12, 7.5, 1, "y")
    # --- the square ---
    b.path([track[1], track[2]], 9.0, 0.0, road)
    b.fill(52, 33, 84, 48, 0.0, paving)
    b.fill(53, 27, 82, 33, 3.0, plank, wall)  # the lodge terrace
    b.stairs(53, 21, 56, 27, 0.0, 3.0, "y", stone)
    b.stairs(69, 33, 72, 39, 3.0, 0.0, "y", stone)
    b.fill(76, 21, 82, 27, 3.0, plank, wall)
    house(58, 20, 75, 27, 9.0, 2, roof=(124, 60, 66))
    _disc(b, 66.0, 45.0, 2.3, 0.6, (ICE, (190, 226, 246)), stone)
    b.room(2, 60, 50, 68, 56, 0.0, plank, [(61.0, 55.3, -math.pi / 2), (62.5, 55.3, -math.pi / 2),  # (along
                                           (64.0, 55.3, -math.pi / 2), (65.5, 55.3, -math.pi / 2),  # the back:
                                           (67.0, 55.3, -math.pi / 2)])  # 15 m+ off the rails)
    b.door(2, 62, 49, 66, 50, plank)
    b.door(2, 68, 52, 69, 55, plank)
    b.door(2, 59, 52, 60, 55, plank)
    b.fill(60, 48, 68, 49, 0.0, paving)
    b.fill(69, 50, 76, 56, 0.0, snow)  # out of the east door: on to the gorge steps, or round into the square
    b.fill(74, 48, 76, 50, 0.0, snow)
    b.fill(56, 51, 59, 56, 0.0, snow)  # out of the west door
    b.fill(56, 48, 59, 51, 0.0, snow)
    house(52, 49, 56, 56, 8.0, 1, "y", (70, 110, 130))
    house(69, 48, 74, 50, 4.6, 2)
    house(44, 42, 51, 49, 8.5, 3, roof=(150, 70, 60))
    # --- the gorge and its bridges ---
    b.fill(84, 8, 94, 54, -4.0, snow, (ROCK, (100, 96, 110)))
    b.fill(87, 8, 91, 54, -4.2, ice)
    b.slab(84, 36, 94, 44, -0.7, 0.0, (STONE, (176, 180, 192)))
    b.stairs(76, 50, 84, 53, 0.0, -4.0, "x", stone)
    b.stairs(94, 50, 102, 53, -4.0, 0.0, "x", stone)
    b.slab(84, 22, 94, 24, 2.6, 3.0, (WOOD, (130, 96, 70)))  # the high footbridge
    b.fill(82, 22, 84, 24, 3.0, plank, wall)
    b.fill(94, 18, 99, 26, 3.0, snow, wall)
    b.stairs(96, 26, 99, 32, 3.0, 0.0, "y", stone)
    # --- the observatory yard ---
    b.fill(94, 32, 111, 48, 0.0, paving)
    b.path([track[4], track[5]], 9.0, 0.0, road)
    b.path([track[5], track[6]], 9.0, 0.0, road)
    b.fill(104, 20, 127, 36, 0.0, paving)
    b.fill(102, 48, 110, 54, 0.0, snow)
    b.fill(110, 36, 124, 43, 0.0, paving)
    b.room(3, 100, 8, 108, 16, 0.0, metal, [(102.0, 10.0, math.pi / 2), (104.0, 10.0, math.pi / 2),
                                            (106.0, 10.0, math.pi / 2), (103.0, 12.0, math.pi / 2),
                                            (105.0, 12.0, math.pi / 2)])
    b.door(3, 102, 16, 106, 17, metal)
    b.door(3, 99, 10, 100, 14, metal)
    b.fill(100, 17, 110, 20, 0.0, snow)
    b.stairs(91, 10, 99, 14, -4.0, 0.0, "x", stone)  # the west door's steps down into the gorge
    b.room(4, 112, 44, 122, 50, 0.0, metal, [(114.0, 48.0, -math.pi / 2), (116.0, 48.0, -math.pi / 2),
                                             (118.0, 48.0, -math.pi / 2), (120.0, 48.0, -math.pi / 2),
                                             (117.0, 46.0, -math.pi / 2)])
    b.door(4, 114, 43, 120, 44, metal)
    b.door(4, 115, 50, 119, 51, metal)
    b.fill(108, 51, 123, 55, 0.0, snow)  # the back way round to the yard
    b.fill(114, 6, 126, 18, 6.0, snow, (ROCK, (112, 104, 112)))  # the observatory's rock
    # cover (clear of the sled's way)
    _crates(b, ((20, 24, 1.2), (21, 24, 1.2), (20, 31, 1.2), (28, 25, 1.2), (29, 25, 1.7), (34, 31, 1.2),
                (35, 31, 1.7), (40, 24, 1.2), (24, 15, 1.1), (33, 19, 1.1), (40, 15, 1.1), (24, 37, 1.1),
                (36, 42, 1.1), (56, 35, 1.2), (57, 35, 1.2), (62, 37, 1.2), (74, 43, 1.2), (75, 43, 1.7),
                (58, 45, 1.2), (80, 36, 1.2), (80, 44, 1.2), (62, 29, 1.1), (74, 30, 1.1), (88, 47, 1.1),
                (89, 33, 1.1), (104, 40, 1.2), (105, 40, 1.2), (99, 45, 1.2), (102, 45, 1.2), (103, 45, 1.7),
                (106, 36, 1.2), (112, 23, 1.2), (113, 23, 1.7), (116, 33, 1.2), (117, 33, 1.2), (124, 23, 1.2),
                (112, 40, 1.2), (96, 21, 1.1), (55, 15, 1.1)),
            ((176, 132, 92), (110, 140, 176), (190, 84, 74)))
    b.pack(31.0, 17.0)
    b.pack(30.0, 42.0)
    b.pack(66.0, 30.0, True)
    b.pack(89.0, 46.5, True)
    b.pack(96.5, 20.0)
    b.pack(124.5, 34.0)
    md.track = track
    seg = [math.hypot(bx - ax, by - ay) for (ax, ay), (bx, by) in zip(track, track[1:], strict=False)]
    md.checkpoints = [seg[0] + seg[1], sum(seg[:3]) + 13.0, sum(seg)]  # the second gate stands on the bridge
    md.escort_bonus = 25.0  # the line is longer than Sundown Spur's and climbs to the observatory
    md.phases = [(1, 2), (2, 3), (3, 4)]
    b.add(M.rails(track))
    for d in md.checkpoints[:-1]:
        x, y, yaw = track_at(track, d)
        b.add(M.gate(x, y, yaw, 5.6))
    x, y, yaw = track_at(track, md.checkpoints[-1])
    b.add(M.end_pad(x, y))
    # things to look at
    for x, y in ((12.0, 23.5), (12.0, 32.5), (30.0, 23.4), (46.0, 23.5), (17.0, 20.5), (44.0, 13.5), (52.5, 34.0),
                 (83.5, 34.0), (52.5, 47.5), (83.4, 46.0), (95.0, 33.0), (95.0, 47.0), (105.0, 20.5), (126.0, 35.0),
                 (126.0, 21.0), (60.0, 32.5), (80.0, 27.5)):
        _lamp(b, x, y, (255, 214, 150))
    for x, y, h in ((11.5, 12.5, 5.0), (30.5, 14.0, 4.2), (47.5, 11.5, 5.5), (5.0, 16.0, 4.5), (4.5, 39.5, 5.0),
                    (14.0, 43.5, 6.0), (46.0, 45.0, 5.0), (60.0, 16.0, 5.2), (79.0, 17.0, 6.0), (82.5, 49.0, 4.4),
                    (97.0, 29.0, 4.0), (112.0, 16.5, 5.0), (125.5, 40.0, 5.5), (100.5, 55.0, 5.0), (108.0, 50.5, 4.2),
                    (50.5, 30.5, 4.0), (71.0, 46.5, 4.0), (86.0, 12.0, 4.6), (92.5, 30.0, 4.0), (85.5, 52.0, 3.6)):
        b.add(M.pine(x, y, float(md.fh[int(y), int(x)]), h))
    rng = b.rng
    for _ in range(46):  # pines up on the rock all round
        x, y = rng.uniform(1.5, md.w - 1.5), rng.uniform(1.5, md.h - 1.5)
        z = float(md.fh[int(y), int(x)])
        if z > 7.5 and float(md.fh[max(int(y) - 2, 0), int(x)]) > 7.5:
            b.add(M.pine(x, y, z, rng.uniform(4.0, 7.5)))
    b.add(M.frozen_fountain(66.0, 45.0, 0.6))
    for x, y, yaw in ((42.5, 34.5, 0.4), (58.5, 46.5, 2.0), (108.5, 21.5, 1.2)):
        b.add(M.snowman(x, y, float(md.fh[int(y), int(x)]), yaw))
    for x, y, yaw in ((17.0, 34.5, 0.0), (31.0, 34.6, math.pi / 2), (77.0, 34.0, 0.0), (99.5, 47.0, math.pi / 2),
                      (26.5, 13.6, math.pi / 2)):
        b.add(M.log_pile(x, y, float(md.fh[int(y), int(x)]), yaw))
    for x0, y0, x1, y1, z in ((16.2, 20.8, 45.8, 20.8, 3.0), (53.2, 32.8, 68.8, 32.8, 3.0), (72.2, 32.8, 81.8, 32.8, 3.0),
                              (84.0, 36.1, 94.0, 36.1, 0.0), (84.0, 43.9, 94.0, 43.9, 0.0), (94.2, 26.0, 95.9, 26.0, 3.0)):
        b.add(M.fence(x0, y0, x1, y1, z))
    b.add(M.rope_bridge(82.0, 23.0, 94.0, 23.0, 3.0, 1.9))
    for x, y, w, d in ((14.0, 24.0, 3.0, 2.0), (46.5, 32.0, 2.6, 2.0), (53.0, 44.0, 2.4, 3.0), (83.0, 45.5, 2.0, 3.0),
                       (110.0, 46.5, 2.2, 2.4), (125.5, 24.0, 2.2, 3.0), (20.0, 41.8, 3.0, 2.0), (86.0, 20.0, 2.6, 3.4),
                       (92.5, 50.0, 2.2, 3.0), (30.0, 20.0, 3.0, 1.6)):
        b.add(M.snow_drift(x, y, float(md.fh[int(y), int(x)]), w, d))
    for x, y, yaw, c, g in ((57.5, 27.0, math.pi / 2, (120, 70, 70), (255, 206, 120)),
                            (20.0, 33.0, -math.pi / 2, (60, 100, 120), (140, 230, 255)),
                            (44.0, 44.0, 0.0, (110, 80, 60), (255, 150, 90))):
        b.add(M.hanging_sign(x, y, 3.0, yaw, c, g))
    # the cable-car line: station roof to the peak behind the observatory
    b.add(M.gable_roof(2, 23, 9, 33, float(md.fh[21, 5]), (176, 60, 56), "y", snow=True))
    pyl = ((9.5, 20.5, 12.0), (50.5, 9.5, 12.0), (92.5, 14.0, 13.0))
    tops = [(5.5, 21.0, float(md.fh[21, 5]) + 2.4)]
    for x, y, h in pyl:
        z = float(md.fh[int(y), int(x)])
        b.add(M.cable_pylon(x, y, z, h, math.atan2(-7.0, 40.0)))
        tops.append((x, y, z + h))
    tops.append((128.0, 4.0, 26.0))
    for a, c in zip(tops, tops[1:], strict=False):
        for o in (-1.5, 1.5):
            b.add([M._seg((a[0], a[1] + o, a[2] - 0.2), (c[0], c[1] + o, c[2] - 0.2), 0.08, (40, 44, 56), rad=0.0)])
    for (i, k, o, c) in ((0, 0.55, 1.5, (214, 70, 64)), (1, 0.35, -1.5, (240, 200, 70)), (2, 0.5, 1.5, (70, 150, 200))):
        a, c2 = tops[i + 1], tops[i + 2]
        b.add(M.gondola(a[0] + (c2[0] - a[0]) * k, a[1] + (c2[1] - a[1]) * k + o, a[2] + (c2[2] - a[2]) * k - 2.2,
                        math.atan2(c2[1] - a[1], c2[0] - a[0]), c))
    if load_mesh("dome") is not None:
        md.meshes.append(("dome", 120.0, 12.0, 6.0, 2.45, 1.0))
    else:
        b.add(M.observatory(120.0, 12.0, 6.0))
    _glow(md, 117.0, 16.0, 8.5, (255, 206, 120), 12.0)
    md.sky = {"zenith": (0.16, 0.40, 0.82), "horizon": (0.80, 0.88, 0.96), "sun": (0.58, 0.44, 0.68),
              "sun_col": (1.0, 0.86, 0.66), "amb_sky": (0.50, 0.62, 0.90), "amb_gnd": (0.50, 0.52, 0.62),
              "fog": (0.80, 0.87, 0.97), "fog_d": 170.0, "kind": 4.0, "cloud": 0.3, "lit": 0.35,
              "fog_h": (-4.0, 0.2), "lift": (0.012, 0.016, 0.03), "gain": (0.98, 0.94, 0.9), "sat": 1.2, "snow": 1.0}
    md.overview = (66.0, 30.0, 48.0)
    return _done(md)


# =====================================================================================================================
# MOSSGATE RUINS - control
# =====================================================================================================================
def mossgate_ruins() -> MapData:
    md = MapData("mossgate", "MOSSGATE RUINS", "control", 72, 54)
    md.blurb = ("A temple court deep in the jungle at noon. Hold the altar under the great stone head; a cave runs "
                "round to the temple steps, a rope bridge hangs over the court and the river lies to the south.")
    md.lights, md.glows = [], []
    b = Builder(md, 9)
    cliffs = ((150, 146, 118), (134, 138, 112), (160, 150, 124), (122, 130, 108))
    for y in range(md.h):
        for x in range(36):
            n = (math.sin(x * 0.33 + 0.4) + math.sin(y * 0.24 + 2.2) + math.sin((x + y) * 0.17)) / 3
            h = 9.0 + round(2.0 * n + 2.5 * _h01(x // 4, y // 4, 12))
            b.fill(x, y, x + 1, y + 1, h, (GRASS, (64, 106, 60)), (ROCK, cliffs[int(_h01(x // 5, y // 5, 7) * 3.99)]))
    flag = (STONE, (190, 182, 152))
    block = (STONE, (172, 166, 138))
    dirt = (SAND, (150, 122, 88))
    grass = (GRASS, (104, 132, 70))
    bank = (SAND, (206, 186, 136))
    water = (WATER, (44, 132, 126))
    plank = (WOOD, (140, 104, 72))
    b.room(1, 2, 22, 9, 32, 0.0, flag, [(4.5, 24.5, 0.0), (4.5, 27.0, 0.0), (4.5, 29.5, 0.0), (6.5, 25.7, 0.0),
                                        (6.5, 28.3, 0.0)])
    b.door(1, 9, 25, 10, 29, flag)
    b.door(1, 4, 21, 7, 22, flag)
    b.door(1, 4, 32, 7, 33, flag)
    b.fill(10, 23, 22, 31, 0.0, flag)  # the causeway
    b.fill(22, 16, 36, 38, 0.0, grass)  # the court
    b.fill(24, 20, 36, 34, 0.0, flag)
    b.fill(19, 16, 22, 20, 0.0, grass)
    b.fill(3, 13, 8, 21, 0.0, dirt)  # north path
    b.fill(3, 8, 22, 13, 0.0, dirt)  # the cave
    b.fill(19, 13, 22, 16, 0.0, dirt)
    b.stairs(22, 9, 26, 12, 0.0, 2.0, "x", block)
    b.fill(26, 8, 36, 12, 2.0, flag, block)  # the temple's first step
    b.fill(26, 12, 33, 16, 2.0, flag, block)
    b.stairs(33, 12, 36, 16, 2.0, 0.0, "y", block)
    b.fill(29, 3, 36, 8, 4.0, flag, block)  # its second, where the head sits
    b.fill(3, 33, 8, 41, 0.0, dirt)  # south path
    b.fill(3, 41, 30, 44, 0.0, bank)
    b.fill(24, 38, 36, 44, 0.0, grass)
    b.fill(3, 44, 36, 49, -0.5, water, (ROCK, (120, 126, 104)))  # the river
    b.stairs(11, 31, 17, 33, 0.0, 3.0, "x", block)
    b.fill(17, 31, 24, 38, 3.0, grass, block)  # the ledge the rope bridge starts from
    _disc(b, 36.0, 27.0, 4.6, 0.4, (STONE, (214, 204, 170)), block)
    b.fill(35, 26, 36, 28, 1.4, (STONE, (226, 216, 180)), block)
    for x0, y0, x1, y1, h in ((27, 22, 28, 23, 2.4), (27, 31, 28, 32, 1.4), (31, 20, 32, 21, 1.3), (31, 36, 32, 37, 2.4),
                              (30, 26, 31, 28, 1.2), (14, 24, 15, 25, 2.4), (14, 29, 15, 30, 1.3), (20, 26, 21, 28, 1.2),
                              (24, 17, 26, 18, 1.1), (27, 40, 29, 41, 1.2), (12, 42, 13, 43, 1.1), (20, 42, 22, 43, 1.2),
                              (9, 10, 10, 11, 3.2), (15, 9, 16, 11, 3.2), (29, 10, 30, 11, 1.1), (5, 16, 6, 17, 1.1),
                              (5, 37, 6, 38, 1.1), (19, 35, 20, 36, 1.0)):
        b.fill(x0, y0, x1, y1, h, (STONE, (200, 190, 158)), block)
    b.slab(3, 8, 22, 13, 3.2, 8.5, (ROCK, (128, 132, 108)))  # the cave's roof
    b.slab(19, 13, 22, 16, 3.2, 8.5, (ROCK, (128, 132, 108)))
    b.slab(17, 23, 19, 31, 3.6, 5.2, block)  # the gate the place is named for
    b.slab(24, 33, 36, 35, 2.6, 3.0, plank)  # the rope bridge
    b.pack(12.5, 10.5)
    b.pack(15.5, 42.5)
    # things to look at
    for x, y, h, br in ((10.5, 23.5, 3.0, False), (10.5, 30.5, 3.0, True), (22.5, 21.5, 3.4, False),
                        (22.5, 32.5, 2.0, True), (25.0, 12.5, 2.6, False), (32.5, 16.5, 2.2, True)):
        b.add(M.pillar(x, y, float(md.fh[int(y), int(x)]), h, broken=br))
    for x, y in ((16.5, 22.5), (16.5, 31.5), (19.5, 22.5)):
        b.add(M.pillar(x, y, 0.0, 3.3))
    for x, y in ((23.5, 19.0), (23.5, 35.5), (9.5, 24.0), (9.5, 30.0), (27.0, 9.0), (4.0, 10.5), (18.0, 10.5)):
        z = float(md.fh[int(y), int(x)])
        b.add(M.brazier(x, y, z))
        _glow(md, x, y, z + 1.6, (255, 160, 60), 9.0)
    for x, y, h in ((6.0, 4.0, 9.0), (15.0, 3.0, 10.0), (24.0, 3.5, 8.0), (2.5, 14.0, 9.0), (13.0, 17.5, 8.5),
                    (2.5, 44.0, 9.5), (10.0, 51.0, 10.0), (22.0, 51.5, 9.0), (32.0, 51.0, 10.5), (13.5, 36.5, 8.0),
                    (1.5, 35.0, 9.0), (25.5, 1.5, 9.0)):
        b.add(M.jungle_tree(x, y, float(md.fh[int(y), int(x)]), h, (44, 124, 72) if int(x) % 2 else (60, 140, 70)))
    for x, y, h, lean, yaw in ((26.0, 42.0, 6.5, 0.6, 1.2), (5.5, 42.5, 6.0, 0.5, 0.3), (18.0, 43.0, 7.0, 0.7, 1.9),
                               (22.8, 37.2, 5.5, 0.4, 5.0), (20.0, 17.0, 6.0, 0.5, 4.0), (31.0, 43.0, 6.0, 0.6, 2.0),
                               (4.0, 19.5, 5.5, 0.4, 0.8)):
        b.add(M.palm(x, y, float(md.fh[int(y), int(x)]), h, lean, yaw))
    for i in range(34):
        x, y = b.rng.uniform(3.0, 35.5), b.rng.uniform(8.0, 44.0)
        z = float(md.fh[int(y), int(x)])
        near_wall = max(float(md.fh[int(y) + dy, int(x) + dx]) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))) > z + 2
        if abs(z) < 0.01 and near_wall and md.sb[int(y), int(x)] > 1e8:
            b.add(M.fern(x, y, z, b.rng.uniform(0.8, 1.4)) if i % 3 else
                  M.flower_bush(x, y, z, ((255, 110, 150), (255, 190, 70), (190, 120, 255))[(i // 3) % 3],
                                b.rng.uniform(0.7, 1.0)))
    for x, y, w, h, d, yaw in ((25.5, 24.5, 1.4, 0.8, 1.0, 0.5), (28.5, 36.0, 1.6, 0.9, 1.1, 1.1), (12.0, 27.5, 1.2, 0.7, 0.9, 2.0),
                               (9.0, 42.0, 1.5, 0.8, 1.2, 0.3), (33.0, 22.0, 1.0, 0.6, 0.9, 0.9)):
        b.add(M.stone_block(x, y, float(md.fh[int(y), int(x)]), w, h, d, yaw))
    b.add(M.totem(8.5, 33.5, 0.0, 0.0))
    b.add(M.totem(8.5, 20.5, 0.0, 0.0))
    b.add(M.rope_bridge(24.0, 34.0, 36.0, 34.0, 3.0, 1.9))
    b.add(M.waterfall(3.2, 46.5, -0.5, float(md.fh[46, 1]), 3.4, 0.0))
    b.mirror_x()
    # the middle (not mirrored)
    b.pack(36.0, 10.0, True)
    b.pack(36.0, 41.5, True)
    md.lights += [(md.w - x, y, z, c, r) for x, y, z, c, r in md.lights if abs(x - md.w / 2) > 0.6]
    md.glows += [(md.w - g[0], *g[1:]) for g in md.glows if abs(g[0] - md.w / 2) > 0.6]
    if load_mesh("idol") is not None:
        md.meshes.append(("idol", 36.0, 5.0, 4.0, math.pi / 2, 1.0))
    else:
        b.add(M.idol(36.0, 5.0, 4.0))
    b.add(M.waterfall(36.0, 48.8, -0.5, float(md.fh[52, 35]), 5.0, -math.pi / 2))
    b.add([M.inst(36.0, 27.0, 1.7, 1.3, 0.6, 1.3, (236, 190, 80), rad=0.12),
           M.inst(36.0, 27.0, 2.3, 0.7, 0.7, 0.7, (120, 255, 210), emis=2.0, rad=9.0),
           M.inst(36.0, 27.0, 9.0, 0.9, 13.0, 0.9, (150, 255, 220), emis=0.5, mode=1, alpha=0.12, pat=3)])
    _glow(md, 36.0, 27.0, 2.6, (120, 255, 210), 11.0, 1.3)
    md.point = (36.0, 27.0, 5.5)
    md.control_rooms = (1, 2)
    md.sky = {"zenith": (0.22, 0.52, 0.80), "horizon": (0.80, 0.90, 0.78), "sun": (0.30, 0.86, -0.42),
              "sun_col": (1.0, 0.93, 0.74), "amb_sky": (0.50, 0.60, 0.66), "amb_gnd": (0.42, 0.38, 0.28),
              "fog": (0.76, 0.86, 0.74), "fog_d": 120.0, "kind": 5.0, "cloud": 0.45, "lit": 0.0,
              "fog_h": (-0.5, 0.22), "lift": (0.02, 0.03, 0.02), "gain": (0.98, 0.94, 0.86), "sat": 1.1}
    md.overview = (36.0, 26.0, 34.0)
    return _done(md)


def register(maps: dict, info: dict, by_mode: dict) -> None:
    maps.update({"lantern": lantern_quay, "frostline": frostline_halt, "mossgate": mossgate_ruins})
    info["lantern"] = ("LANTERN QUAY", "control", "A harbour market at blue hour: clock, market hall and footbridge.")
    info["frostline"] = ("FROSTLINE HALT", "escort", "An alpine village: lane, square, gorge bridge, observatory.")
    info["mossgate"] = ("MOSSGATE RUINS", "control", "A jungle temple court: stone head, cave and rope bridge.")
    by_mode["control"] += ["lantern", "mossgate"]
    by_mode["escort"] += ["frostline"]
