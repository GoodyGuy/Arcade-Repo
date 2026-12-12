"""Three more maps of BREACH POINT, built the way maps.py builds its two.

SALTWIND: a whitewashed fishing village at noon. A market square stepped up a terrace under a bell arch, a lighthouse
yard to the west, a roofed salt store to the east.
RELAY NINE: a relay station on a mountain at blue dusk. A dish on its pad in the snow, a generator hall, a field of
antennas and one tall mast between them.
LANTERN ROW: a market street at night after rain. One long street of stalls with a tram stopped in it, a tea court at
one end and a tram shed at the other, three alleys up from the canal.

Scenery that has no weight in the match (``props``: meshes from assets/) stands only on cells that are already solid, so
what blocks a walker or a bullet is always what the height field says."""

from __future__ import annotations

import math

from .config import WALL
from .maps import (F_CONC, F_GRAVEL, F_PAVE, F_PLATE, F_SITE, F_SOFT, F_TILE, F_WOOD, M_BARRICADE, M_CRATE, M_DECK,
                   M_HEDGE, M_LOW, M_PANEL, M_PLASTER, M_RIB, M_ROCK, M_ROOF, M_STEEL, M_STONE, M_TRIM, M_WALL,
                   M_WALL2, GameMap, Site)

UP, DOWN = -math.pi / 2, math.pi / 2  # facing north (smaller y), south


def _saltwind() -> GameMap:
    m = GameMap("saltwind", "SALTWIND", 62, 52)
    m.blurb = "A fishing village at noon. A stepped market under a bell arch, a lighthouse yard and a salt store."
    R = m.room
    R(23, 45, 39, 51, F_SOFT, False, "Boat Beach")
    R(8, 43, 23, 47, F_PAVE, False, "Quay Road")
    R(39, 43, 59, 47, F_PAVE, False, "Cliff Road")
    R(3, 22, 8, 47, F_PAVE, False, "Sea Wall")
    R(54, 20, 59, 43, F_PAVE, False, "Cliff Walk")
    R(29, 32, 33, 45, F_PAVE, False, "Net Lane")
    R(24, 12, 38, 32, F_PAVE, False, "Market Steps")
    R(29, 7, 33, 12, F_TILE, True, "Chapel Steps")
    R(24, 1, 38, 7, F_TILE, False, "Chapel Square")
    R(10, 2, 24, 6, F_TILE, True, "West Cloister")
    R(38, 2, 52, 6, F_TILE, True, "East Cloister")
    R(12, 6, 16, 10, F_TILE, True, "Bell Door")
    R(46, 6, 50, 8, F_TILE, True, "Store Door")
    R(3, 10, 20, 22, F_SITE, False, "Lighthouse Yard")
    R(42, 8, 59, 20, F_SITE, True, "Salt Store")
    R(20, 13, 24, 16, F_TILE, True, "The Arch")
    R(38, 13, 42, 16, F_TILE, True, "Blue Door")
    R(14, 22, 18, 40, F_PAVE, False, "Net Alley")
    R(18, 36, 29, 40, F_PAVE, False, "Fish Lane")
    R(43, 20, 47, 40, F_TILE, True, "Wine Cellar")
    R(33, 36, 43, 40, F_TILE, True, "Wine Cellar")
    m.mat[:, :] = M_PLASTER
    m.skin(41, 7, 60, 21, M_WALL)  # the salt store is brick
    m.skin(32, 19, 48, 41, M_STONE)  # the cellar is cut stone
    m.skin(0, 21, 3, 52, M_STONE)  # the sea wall
    B = m.block
    # the market: a terrace across its north half, the bell arch in the middle
    B(24, 12, 38, 19, 0.9, M_STONE)
    m.stairs([(25, 19, 28, 20), (25, 20, 28, 21), (34, 19, 37, 20), (34, 20, 37, 21)], [0.6, 0.3, 0.6, 0.3], M_STONE)
    m.stairs([(29, 11, 33, 12), (29, 10, 33, 11), (29, 9, 33, 10)], [0.9, 0.6, 0.3], M_STONE)
    m.stairs([(22, 13, 24, 16), (21, 13, 22, 16), (20, 13, 21, 16)], [0.9, 0.6, 0.3], M_STONE)
    m.stairs([(38, 13, 40, 16), (40, 13, 41, 16), (41, 13, 42, 16)], [0.9, 0.6, 0.3], M_STONE)
    B(29, 22, 33, 26, WALL + 3.0, M_STONE)  # the bell arch
    B(30, 18, 32, 19, 2.0, M_LOW)
    B(25, 14, 26, 16, 2.0, M_CRATE)
    B(36, 16, 37, 18, 2.0, M_CRATE)
    B(24, 28, 26, 30, 1.2, M_CRATE)
    B(35, 24, 37, 26, 1.0, M_CRATE)
    B(34, 30, 36, 31, 1.1, M_LOW)
    B(26, 23, 27, 25, 1.0, M_HEDGE)
    # the lighthouse yard (A)
    B(4, 13, 12, 20, 0.3, M_STONE)  # two steps of plinth round the tower
    B(5, 14, 11, 19, 0.6, M_STONE)
    B(6, 15, 10, 18, WALL + 9.0, M_PLASTER)  # the lighthouse
    B(4, 10, 8, 12, 1.2, M_DECK)
    m.stairs([(8, 10, 9, 12), (9, 10, 10, 12), (10, 10, 11, 12)], [0.9, 0.6, 0.3])
    B(16, 11, 18, 13, 1.3, M_CRATE)
    B(16, 19, 18, 21, 2.2, M_CRATE)
    B(13, 15, 14, 17, 1.1, M_LOW)
    B(10, 21, 13, 22, 1.1, M_PANEL)
    B(18, 16, 19, 18, 1.0, M_HEDGE)
    # the salt store (B)
    for px, py in ((47, 11), (53, 11), (47, 16), (53, 16)):
        B(px, py, px + 1, py + 1, WALL, M_WALL)
    B(55, 8, 59, 14, 0.9, M_DECK)
    m.stairs([(55, 14, 59, 15), (55, 15, 59, 16)], [0.6, 0.3])
    B(49, 13, 52, 15, 1.4, M_HEDGE)  # a heap of salt
    B(44, 17, 46, 19, 1.2, M_CRATE)
    B(50, 9, 52, 10, 1.1, M_LOW)
    B(56, 17, 58, 19, 1.3, M_CRATE)
    B(42, 10, 43, 12, 1.0, M_CRATE)
    B(51, 17, 52, 20, 2.4, M_PANEL)
    # the lanes
    B(3, 27, 6, 28, WALL, M_STONE)
    B(3, 31, 5, 32, 1.0, M_CRATE)
    B(6, 37, 8, 39, 1.2, M_CRATE)
    B(14, 28, 15, 30, 1.0, M_CRATE)
    B(17, 33, 18, 35, 1.1, M_LOW)
    B(22, 36, 24, 37, 1.2, M_CRATE)
    B(57, 28, 59, 31, 1.6, M_RIB)
    B(54, 36, 56, 37, 1.0, M_CRATE)
    B(54, 24, 55, 26, 1.0, M_HEDGE)
    B(46, 26, 47, 28, 1.0, M_CRATE)
    B(43, 32, 44, 34, 1.2, M_CRATE)
    B(38, 39, 40, 40, 1.1, M_CRATE)
    B(12, 45, 14, 47, 1.2, M_PANEL)
    B(46, 43, 48, 45, 1.2, M_CRATE)
    B(26, 46, 27, 47, WALL, M_STONE)
    B(35, 46, 36, 47, WALL, M_STONE)
    B(30, 2, 32, 3, 1.1, M_LOW)
    B(12, 3, 13, 5, 1.0, M_CRATE)
    B(49, 3, 50, 5, 1.0, M_CRATE)
    B(31, 37, 33, 38, 1.1, M_CRATE)
    m.sites["A"] = Site("A", "Lighthouse Yard", (4, 11, 19, 21),
                        [("Sea Wall", 5.5, 23.5, 5.5, 34.0), ("Net Alley", 16.0, 23.5, 16.0, 32.0),
                         ("The Arch", 21.0, 14.5, 27.5, 29.5)],
                        [("Bell Door", 14.0, 9.0)], [(14.0, 11.5), (19.5, 14.5)])
    m.sites["B"] = Site("B", "Salt Store", (43, 9, 58, 19),
                        [("Cliff Walk", 56.5, 21.5, 56.5, 33.0), ("Wine Cellar", 45.0, 21.5, 45.0, 30.0),
                         ("Blue Door", 41.0, 14.5, 34.5, 27.5)],
                        [("Store Door", 48.0, 7.5)], [(48.0, 9.5), (42.5, 14.5)])
    m.spawns = {"atk": [(25.0, 49.0), (28.5, 47.5), (31.0, 49.0), (33.5, 47.5), (37.0, 49.0)],
                "def": [(27.0, 3.5), (28.5, 4.8), (31.0, 4.8), (33.5, 4.8), (35.0, 3.5)]}
    m.spawn_yaw = {"atk": UP, "def": DOWN}
    m.zones = {"atk": m.zone_mask([(23, 45, 39, 51), (8, 43, 23, 47), (39, 43, 54, 47), (29, 38, 33, 45)]),
               "def": m.zone_mask([(0, 0, 62, 22), (24, 12, 38, 22)])}
    m.mid = (31.0, 15.5)
    m.lamps = [(17, 4, 3.6, (1.0, 0.9, 0.7), 8), (45, 4, 3.6, (1.0, 0.9, 0.7), 8), (31, 9.5, 3.4, (1.0, 0.85, 0.6), 6),
               (14, 8, 3.2, (1.0, 0.85, 0.6), 4), (48, 7, 3.2, (1.0, 0.85, 0.6), 4),
               (46, 12, 3.6, (1.0, 0.92, 0.76), 9), (55, 16, 3.6, (1.0, 0.92, 0.76), 9),
               (50.5, 17.5, 3.6, (1.0, 0.92, 0.76), 7), (45, 27, 3.4, (1.0, 0.7, 0.4), 7),
               (45, 37, 3.4, (1.0, 0.7, 0.4), 7), (37, 38, 3.4, (1.0, 0.7, 0.4), 7),
               (22, 14.5, 3.3, (1.0, 0.8, 0.55), 4), (40, 14.5, 3.3, (0.6, 0.8, 1.0), 4)]
    m.props = [("lighthouse", 8.0, 16.5, WALL + 9.0, 0.0, 1.0), ("bell", 31.0, 24.0, WALL + 3.0, 0.0, 1.0),
               ("boat", 11.5, 21.5, 1.1, 0.0, 1.0), ("boat", 13.0, 46.0, 1.2, 0.4, 1.0),
               ("palm", 26.5, 24.0, 1.0, 0.0, 1.0), ("palm", 18.5, 17.0, 1.0, 1.3, 0.9),
               ("palm", 54.5, 25.0, 1.0, 2.2, 1.1), ("barrel", 46.5, 27.0, 1.0, 0.0, 1.0),
               ("barrel", 43.5, 33.0, 1.2, 0.7, 1.0), ("awning", 24.4, 17.0, 3.0, math.pi, 1.0),
               ("awning", 37.6, 15.0, 3.0, 0.0, 1.0), ("awning", 28.6, 34.0, 2.6, math.pi, 1.0),
               ("awning", 33.4, 41.0, 2.6, 0.0, 1.0), ("sacks", 50.5, 14.0, 1.4, 0.0, 1.0),
               ("lamp_post", 26.5, 46.5, WALL, 0.0, 0.5), ("lamp_post", 35.5, 46.5, WALL, 0.0, 0.5),
               ("sign", 28.6, 40.0, 2.9, math.pi, 1.0), ("sign", 8.4, 30.0, 2.9, 0.0, 1.0),
               ("sign", 53.6, 30.0, 2.9, math.pi, 1.0), ("sign", 18.4, 26.0, 2.9, 0.0, 1.0)]
    m.scene = dict(
        roof=('slate', (0.74, 0.4, 0.26)),
        sun=(0.38, -0.86, 0.34), sun_col=(1.0, 0.96, 0.86), sun_k=1.28, amb_sky=(0.56, 0.68, 0.86),
        amb_gnd=(0.5, 0.46, 0.4), amb_in=(0.44, 0.42, 0.4), fog=(0.74, 0.84, 0.94), fog_d=190.0,
        sky_top=(0.16, 0.42, 0.82), sky_low=(0.66, 0.84, 0.96), sun_disc=(1.0, 0.98, 0.9), accent=(0.1, 0.42, 0.78),
        clouds=0.35, grade=(1.03, 1.0, 0.96),
        pal={F_CONC: (0.62, 0.6, 0.56), F_TILE: (0.72, 0.5, 0.36), F_WOOD: (0.52, 0.4, 0.28),
             F_PLATE: (0.42, 0.44, 0.46), F_GRAVEL: (0.6, 0.55, 0.46), F_SITE: (0.7, 0.66, 0.58),
             F_SOFT: (0.86, 0.78, 0.58), F_PAVE: (0.66, 0.62, 0.56),
             M_WALL: (0.72, 0.42, 0.3), M_WALL2: (0.9, 0.86, 0.78), M_PANEL: (0.2, 0.44, 0.62),
             M_CRATE: (0.72, 0.56, 0.34), M_STEEL: (0.24, 0.34, 0.42), M_TRIM: (0.4, 0.38, 0.36),
             M_DECK: (0.5, 0.42, 0.34), M_ROOF: (0.5, 0.36, 0.26), M_LOW: (0.84, 0.82, 0.76),
             M_BARRICADE: (0.35, 0.6, 1.0), M_PLASTER: (0.93, 0.91, 0.86), M_STONE: (0.74, 0.69, 0.6),
             M_RIB: (0.82, 0.36, 0.2), M_HEDGE: (0.9, 0.9, 0.88), M_ROCK: (0.6, 0.56, 0.5)})
    m.finish()
    return m


def _relay_nine() -> GameMap:
    m = GameMap("relay_nine", "RELAY NINE", 64, 54)
    m.blurb = "A relay station in the snow at dusk. A dish on its pad, a generator hall, a mast over the antenna field."
    R = m.room
    R(22, 46, 40, 53, F_SOFT, False, "Cable Car")
    R(8, 44, 22, 48, F_SOFT, False, "Lower Path")
    R(40, 44, 61, 48, F_CONC, False, "Tank Road")
    R(3, 22, 8, 48, F_SOFT, False, "Ridge Path")
    R(56, 24, 61, 44, F_CONC, False, "Tank Road")
    R(30, 34, 34, 46, F_SOFT, False, "Cable Walk")
    R(25, 14, 39, 34, F_SOFT, False, "Antenna Field")
    R(30, 7, 34, 14, F_PLATE, True, "Airlock")
    R(25, 1, 39, 7, F_TILE, True, "Bunkhouse")
    R(11, 2, 25, 6, F_TILE, True, "West Corridor")
    R(39, 2, 53, 6, F_TILE, True, "East Corridor")
    R(13, 6, 17, 8, F_PLATE, True, "Pad Hatch")
    R(47, 6, 51, 10, F_PLATE, True, "Hall Hatch")
    R(3, 8, 21, 22, F_SITE, False, "Dish Pad")
    R(44, 10, 61, 24, F_SITE, True, "Generator Hall")
    R(21, 16, 25, 19, F_CONC, False, "Pipe Gap")
    R(39, 16, 44, 19, F_PLATE, True, "Fuel Door")
    R(14, 22, 18, 38, F_SOFT, False, "Snow Trench")
    R(18, 34, 30, 38, F_SOFT, False, "Snow Trench")
    R(45, 24, 49, 38, F_PLATE, True, "Boiler Tunnel")
    R(34, 34, 45, 38, F_PLATE, True, "Boiler Tunnel")
    m.mat[:, :] = M_ROCK
    m.skin(10, 0, 54, 9, M_WALL2)  # the station's own walls: painted panels
    m.skin(29, 6, 35, 15, M_WALL2)
    m.skin(43, 9, 62, 25, M_WALL2)
    m.skin(38, 15, 45, 20, M_WALL2)
    m.skin(33, 23, 50, 39, M_TRIM)  # the tunnel: concrete blocks
    B = m.block
    # the ridge: the west path climbs over a hump that looks down on the pad
    B(3, 24, 8, 30, 0.9, M_ROCK)
    m.stairs([(3, 22, 8, 23), (3, 23, 8, 24), (3, 30, 8, 31), (3, 31, 8, 32)], [0.3, 0.6, 0.6, 0.3], M_ROCK)
    B(3, 26, 5, 27, 2.0, M_HEDGE)
    # the antenna field
    B(30, 20, 34, 24, WALL + 8.0, M_STEEL)  # the mast's foot
    B(26, 26, 28, 28, 1.2, M_CRATE)
    B(35, 27, 37, 29, 1.0, M_CRATE)
    B(25, 18, 27, 19, 1.1, M_HEDGE)
    B(37, 18, 39, 19, 1.1, M_HEDGE)
    B(27, 15, 28, 16, WALL, M_STEEL)  # antenna posts
    B(36, 15, 37, 16, WALL, M_STEEL)
    B(27, 31, 28, 32, WALL, M_STEEL)
    B(36, 31, 37, 32, WALL, M_STEEL)
    B(31, 28, 33, 29, 1.1, M_LOW)
    # the dish pad (A)
    B(6, 12, 11, 17, WALL + 3.0, M_TRIM)  # the dish's pedestal
    B(4, 8, 9, 11, 1.2, M_DECK)
    m.stairs([(9, 8, 10, 11), (10, 8, 11, 11), (11, 8, 12, 11)], [0.9, 0.6, 0.3])
    B(16, 9, 18, 11, 1.3, M_CRATE)
    B(17, 17, 19, 20, 2.6, M_RIB)
    B(4, 18, 6, 19, 1.0, M_LOW)
    B(11, 19, 13, 20, 1.1, M_HEDGE)
    B(14, 13, 15, 15, 1.1, M_LOW)
    # the generator hall (B)
    B(48, 15, 51, 18, 2.6, M_STEEL)
    B(54, 15, 57, 18, 2.6, M_STEEL)
    B(53, 10, 61, 12, 1.2, M_DECK)
    m.stairs([(52, 10, 53, 12), (51, 10, 52, 12), (50, 10, 51, 12)], [0.9, 0.6, 0.3])
    B(45, 21, 47, 23, 1.2, M_CRATE)
    B(58, 20, 60, 22, 1.3, M_CRATE)
    B(44, 12, 45, 14, 1.0, M_CRATE)
    B(52, 21, 53, 24, 2.4, M_PANEL)
    B(51, 13, 53, 14, 1.1, M_LOW)
    B(59, 14, 60, 16, 1.0, M_CRATE)
    # the lanes
    B(6, 38, 8, 40, 1.2, M_CRATE)
    B(3, 41, 5, 42, 1.0, M_HEDGE)
    B(14, 28, 15, 30, 1.0, M_CRATE)
    B(17, 32, 18, 34, 1.1, M_HEDGE)
    B(23, 34, 25, 35, 1.2, M_CRATE)
    B(59, 29, 61, 33, 2.6, M_RIB)
    B(56, 38, 58, 39, 1.0, M_CRATE)
    B(56, 26, 57, 28, 1.0, M_CRATE)
    B(48, 28, 49, 30, 1.0, M_CRATE)
    B(45, 33, 46, 35, 1.2, M_CRATE)
    B(39, 37, 41, 38, 1.1, M_CRATE)
    B(12, 46, 14, 48, 1.2, M_CRATE)
    B(48, 44, 52, 46, 2.6, M_RIB)
    B(25, 47, 26, 48, WALL, M_STEEL)  # the cable car's pylons
    B(36, 47, 37, 48, WALL, M_STEEL)
    B(31, 2, 33, 3, 1.1, M_LOW)
    B(13, 3, 14, 5, 1.0, M_CRATE)
    B(50, 3, 51, 5, 1.0, M_CRATE)
    B(32, 39, 34, 40, 1.1, M_HEDGE)
    m.sites["A"] = Site("A", "Dish Pad", (4, 9, 20, 21),
                        [("Ridge Path", 5.5, 23.0, 5.5, 34.5), ("Snow Trench", 16.0, 23.5, 16.0, 31.0),
                         ("Pipe Gap", 22.5, 17.5, 29.0, 29.0)],
                        [("Pad Hatch", 15.0, 7.0)], [(15.0, 9.0), (20.5, 17.5)])
    m.sites["B"] = Site("B", "Generator Hall", (45, 11, 60, 23),
                        [("Tank Road", 58.5, 25.5, 58.5, 36.0), ("Boiler Tunnel", 47.0, 25.5, 47.0, 32.0),
                         ("Fuel Door", 42.0, 17.5, 35.0, 30.0)],
                        [("Hall Hatch", 49.0, 8.5)], [(49.0, 10.5), (44.5, 17.5)])
    m.spawns = {"atk": [(26.0, 50.0), (28.5, 48.8), (31.0, 50.2), (33.5, 48.8), (35.5, 50.0)],
                "def": [(28.0, 3.5), (30.0, 4.8), (32.0, 4.8), (34.0, 4.8), (36.0, 3.5)]}
    m.spawn_yaw = {"atk": UP, "def": DOWN}
    m.zones = {"atk": m.zone_mask([(22, 46, 40, 53), (8, 44, 22, 48), (40, 44, 56, 48), (30, 40, 34, 46)]),
               "def": m.zone_mask([(0, 0, 64, 25), (25, 14, 39, 26)])}
    m.mid = (32.0, 15.5)
    m.lamps = [(32, 4, 3.6, (1.0, 0.82, 0.56), 10), (18, 4, 3.6, (1.0, 0.8, 0.5), 8), (46, 4, 3.6, (1.0, 0.8, 0.5), 8),
               (32, 10.5, 3.4, (1.0, 0.72, 0.4), 6), (15, 7, 3.2, (1.0, 0.72, 0.4), 4), (49, 8, 3.4, (1.0, 0.72, 0.4), 5),
               (47, 13, 3.7, (1.0, 0.84, 0.6), 9), (57, 19, 3.7, (1.0, 0.84, 0.6), 9), (52.5, 19.5, 3.7, (1.0, 0.84, 0.6), 8),
               (41.5, 17.5, 3.3, (1.0, 0.5, 0.2), 5), (47, 30, 3.4, (1.0, 0.5, 0.2), 7),
               (40, 36, 3.4, (1.0, 0.5, 0.2), 7), (11.5, 19.5, 2.4, (0.4, 0.8, 1.0), 6), (23, 17.5, 2.6, (0.4, 0.8, 1.0), 5),
               (32, 25.5, 2.6, (1.0, 0.25, 0.2), 6), (5.5, 27, 2.6, (0.4, 0.8, 1.0), 5)]
    m.props = [("dish", 8.5, 14.5, WALL + 3.0, 0.6, 1.0), ("mast", 32.0, 22.0, WALL + 8.0, 0.0, 1.0),
               ("antenna", 27.5, 15.5, WALL, 0.0, 1.0), ("antenna", 36.5, 15.5, WALL, 1.0, 1.0),
               ("antenna", 27.5, 31.5, WALL, 2.0, 1.0), ("antenna", 36.5, 31.5, WALL, 3.0, 1.0),
               ("pylon", 25.5, 47.5, WALL, 0.0, 1.0), ("pylon", 36.5, 47.5, WALL, 0.0, 1.0),
               ("pine", 3.5, 26.5, 2.0, 0.0, 1.0), ("pine", 4.5, 26.5, 2.0, 1.7, 0.8), ("pine", 3.5, 41.5, 1.0, 0.5, 1.1),
               ("pine", 17.5, 33.0, 1.1, 2.1, 0.9), ("pine", 33.0, 39.5, 1.1, 0.9, 0.8),
               ("pine", 12.0, 19.5, 1.1, 1.1, 0.7), ("tank", 49.5, 16.5, 2.6, 0.0, 1.0), ("tank", 55.5, 16.5, 2.6, 0.0, 1.0),
               ("barrel", 48.5, 29.0, 1.0, 0.0, 1.0), ("barrel", 45.5, 34.0, 1.2, 0.6, 1.0),
               ("sign", 29.6, 38.0, 2.9, math.pi, 1.0), ("sign", 8.4, 35.0, 2.9, 0.0, 1.0),
               ("sign", 55.6, 34.0, 2.9, math.pi, 1.0)]
    m.scene = dict(
        roof=('snow', (0.9, 0.93, 0.97)),
        sun=(-0.62, -0.42, 0.66), sun_col=(1.0, 0.62, 0.5), sun_k=0.78, amb_sky=(0.36, 0.46, 0.72),
        amb_gnd=(0.42, 0.46, 0.6), amb_in=(0.34, 0.33, 0.36), fog=(0.5, 0.56, 0.74), fog_d=120.0,
        sky_top=(0.1, 0.16, 0.4), sky_low=(0.94, 0.56, 0.5), sun_disc=(1.0, 0.72, 0.5), accent=(1.0, 0.46, 0.12),
        clouds=0.5, stars=0.35, grade=(0.96, 1.0, 1.06), lamp_k=1.25,
        pal={F_CONC: (0.46, 0.48, 0.52), F_TILE: (0.5, 0.52, 0.56), F_WOOD: (0.42, 0.34, 0.3),
             F_PLATE: (0.34, 0.37, 0.42), F_GRAVEL: (0.5, 0.52, 0.56), F_SITE: (0.58, 0.6, 0.64),
             F_SOFT: (0.86, 0.9, 0.96), F_PAVE: (0.5, 0.52, 0.56),
             M_WALL: (0.5, 0.52, 0.56), M_WALL2: (0.74, 0.76, 0.76), M_PANEL: (0.82, 0.46, 0.16),
             M_CRATE: (0.56, 0.6, 0.42), M_STEEL: (0.3, 0.34, 0.4), M_TRIM: (0.5, 0.5, 0.52),
             M_DECK: (0.36, 0.38, 0.42), M_ROOF: (0.26, 0.28, 0.32), M_LOW: (0.62, 0.64, 0.66),
             M_BARRICADE: (0.35, 0.6, 1.0), M_PLASTER: (0.78, 0.78, 0.76), M_STONE: (0.55, 0.56, 0.6),
             M_RIB: (0.2, 0.42, 0.5), M_HEDGE: (0.9, 0.93, 0.98), M_ROCK: (0.4, 0.42, 0.5)})
    m.finish()
    return m


def _lantern_row() -> GameMap:
    m = GameMap("lantern_row", "LANTERN ROW", 66, 50)
    m.blurb = "A market street at night, after rain. A tram stopped among the stalls, a tea court and a tram shed."
    R = m.room
    R(24, 43, 42, 49, F_PAVE, False, "Night Bus")
    R(5, 43, 24, 47, F_CONC, False, "Canal Street")
    R(42, 43, 61, 47, F_CONC, False, "Canal Street")
    R(5, 27, 10, 43, F_PAVE, False, "Umbrella Alley")
    R(56, 27, 61, 43, F_PAVE, False, "Neon Alley")
    R(30, 27, 34, 43, F_PAVE, False, "Noodle Lane")
    R(5, 21, 61, 27, F_CONC, False, "Lantern Row")
    R(26, 1, 42, 7, F_WOOD, True, "Lantern House")
    R(32, 7, 36, 21, F_PAVE, False, "Pawn Passage")
    R(12, 2, 26, 6, F_WOOD, True, "West Gallery")
    R(42, 2, 56, 6, F_WOOD, True, "East Gallery")
    R(14, 6, 18, 8, F_WOOD, True, "Court Stair")
    R(50, 6, 54, 8, F_WOOD, True, "Shed Stair")
    R(4, 8, 22, 19, F_SITE, False, "Tea Court")
    R(44, 8, 62, 19, F_SITE, True, "Tram Shed")
    R(5, 19, 9, 21, F_PAVE, True, "Paper Gate")
    R(16, 19, 19, 21, F_TILE, True, "Tea Arcade")
    R(57, 19, 61, 21, F_PLATE, True, "Depot Gate")
    R(47, 19, 50, 21, F_TILE, True, "Ticket Hall")
    R(22, 12, 32, 15, F_WOOD, True, "Back Room")
    R(36, 12, 44, 15, F_PLATE, True, "Workshop")
    m.mat[:, :] = M_WALL
    m.skin(3, 7, 23, 20, M_PLASTER)  # the tea court's walls
    m.skin(43, 7, 63, 20, M_TRIM)  # the shed: concrete blocks
    m.skin(11, 0, 57, 8, M_WALL2)
    m.skin(21, 11, 45, 16, M_WALL2)
    B = m.block
    # the street: the tram and four stalls break its length
    B(27, 23, 39, 25, 3.2, M_RIB)  # the tram
    B(23, 21, 25, 23, 2.6, M_PANEL)
    B(41, 21, 43, 23, 2.6, M_PANEL)
    B(18, 25, 20, 27, 2.6, M_PANEL)
    B(46, 25, 48, 27, 2.6, M_PANEL)
    B(12, 24, 14, 25, 1.1, M_CRATE)
    B(52, 23, 54, 24, 1.1, M_CRATE)
    B(10, 21, 11, 23, 1.0, M_HEDGE)
    B(55, 25, 56, 27, 1.0, M_HEDGE)
    B(34, 21, 36, 22, 1.1, M_LOW)
    # the noodle lane: a raised bar down its west side
    B(30, 33, 32, 36, 0.9, M_DECK)
    m.stairs([(30, 32, 32, 33), (30, 31, 32, 32), (30, 36, 32, 37), (30, 37, 32, 38)], [0.6, 0.3, 0.6, 0.3])
    B(33, 40, 34, 42, 1.1, M_CRATE)
    B(30, 28, 31, 30, 1.0, M_CRATE)
    # the tea court (A)
    B(10, 9, 16, 12, 0.9, M_DECK)  # the pavilion's floor
    m.stairs([(10, 12, 16, 13), (10, 13, 16, 14)], [0.6, 0.3])
    B(10, 9, 11, 10, WALL, M_TRIM)  # its four posts
    B(15, 9, 16, 10, WALL, M_TRIM)
    B(17, 14, 19, 16, 2.6, M_HEDGE)  # the old tree's planter
    B(5, 10, 7, 12, 1.2, M_CRATE)
    B(19, 9, 21, 11, 1.3, M_CRATE)
    B(12, 16, 14, 17, 1.1, M_LOW)
    B(6, 16, 8, 17, 1.0, M_CRATE)
    B(20, 17, 21, 19, 2.4, M_PANEL)
    B(7, 14, 12, 15, 2.6, M_PANEL)  # a painted screen: the way in from the gates has cover, as the shed's tram gives
    # the tram shed (B)
    B(47, 13, 57, 15, 3.0, M_RIB)  # a tram on the rails
    B(56, 8, 62, 10, 1.2, M_DECK)
    m.stairs([(55, 8, 56, 10), (54, 8, 55, 10), (53, 8, 54, 10)], [0.9, 0.6, 0.3])
    B(45, 9, 47, 11, 1.2, M_CRATE)
    B(59, 13, 61, 15, 1.3, M_CRATE)
    B(52, 17, 54, 18, 1.1, M_LOW)
    B(45, 16, 46, 18, 1.0, M_CRATE)
    B(55, 16, 56, 19, 2.4, M_PANEL)
    B(50, 10, 51, 11, WALL, M_TRIM)
    # the alleys and the canal street
    B(5, 31, 7, 32, 1.0, M_CRATE)
    B(8, 36, 10, 38, 1.2, M_CRATE)
    B(5, 39, 6, 41, 1.0, M_HEDGE)
    B(59, 31, 61, 33, 1.3, M_CRATE)
    B(56, 37, 58, 38, 1.0, M_CRATE)
    B(14, 45, 18, 47, 2.6, M_RIB)
    B(48, 43, 52, 45, 2.6, M_RIB)
    B(27, 44, 28, 45, WALL, M_TRIM)
    B(38, 44, 39, 45, WALL, M_TRIM)
    B(33, 2, 35, 3, 1.1, M_LOW)
    B(14, 3, 15, 5, 1.0, M_CRATE)
    B(53, 3, 54, 5, 1.0, M_CRATE)
    B(33, 10, 34, 12, 1.0, M_CRATE)
    B(35, 16, 36, 18, 1.0, M_CRATE)
    B(26, 12, 27, 13, 1.0, M_CRATE)
    B(40, 14, 41, 15, 1.0, M_CRATE)
    m.sites["A"] = Site("A", "Tea Court", (5, 9, 21, 18),
                        [("Paper Gate", 7.0, 20.0, 7.5, 33.0), ("Tea Arcade", 17.5, 20.0, 21.5, 24.5),
                         ("Back Room", 23.0, 13.5, 33.0, 30.5)],
                        [("Court Stair", 16.0, 7.0)], [(16.0, 8.8), (21.5, 13.5)])
    m.sites["B"] = Site("B", "Tram Shed", (45, 9, 61, 18),
                        [("Depot Gate", 59.0, 20.0, 58.5, 34.5), ("Ticket Hall", 48.5, 20.0, 44.5, 24.5),
                         ("Workshop", 43.0, 13.5, 33.0, 28.5)],
                        [("Shed Stair", 52.0, 7.0)], [(52.0, 8.8), (44.5, 13.5)])
    m.spawns = {"atk": [(29.5, 46.5), (31.5, 45.5), (33.0, 47.0), (34.5, 45.5), (36.5, 46.5)],
                "def": [(29.0, 3.5), (31.0, 4.8), (34.0, 4.8), (37.0, 4.8), (39.0, 3.5)]}
    m.spawn_yaw = {"atk": UP, "def": DOWN}
    m.zones = {"atk": m.zone_mask([(24, 43, 42, 49), (10, 43, 24, 47), (42, 43, 56, 47), (30, 38, 34, 43)]),
               "def": m.zone_mask([(0, 0, 66, 20), (32, 7, 36, 21)])}
    m.mid = (34.0, 18.5)
    lantern, neon_p, neon_c = (1.0, 0.56, 0.22), (1.0, 0.25, 0.6), (0.2, 0.85, 1.0)
    m.lamps = [(34, 4, 3.6, (1.0, 0.8, 0.5), 10), (19, 4, 3.6, (1.0, 0.8, 0.5), 8), (49, 4, 3.6, (1.0, 0.8, 0.5), 8),
               (16, 7, 3.2, lantern, 4), (52, 7, 3.2, lantern, 4), (27, 13.5, 3.4, lantern, 6),
               (40, 13.5, 3.4, (0.8, 0.9, 1.0), 6), (48, 11, 3.7, (0.8, 0.9, 1.0), 9), (58, 16, 3.7, (0.8, 0.9, 1.0), 9),
               (52, 16.5, 3.7, (0.8, 0.9, 1.0), 8), (13, 10.5, 3.0, lantern, 7), (7, 17, 2.8, lantern, 6),
               (19.5, 12.5, 2.8, neon_p, 6), (7, 20, 3.2, lantern, 4), (17.5, 20, 3.2, neon_c, 4),
               (59, 20, 3.2, neon_c, 4), (48.5, 20, 3.2, neon_p, 4), (10, 24, 3.0, lantern, 8), (21, 24, 3.0, neon_p, 8),
               (33, 22, 3.0, lantern, 8), (33, 26, 3.0, neon_c, 8), (45, 24, 3.0, lantern, 8), (56, 24, 3.0, neon_p, 8),
               (7.5, 31, 3.0, neon_c, 7), (7.5, 39, 3.0, lantern, 7), (58.5, 31, 3.0, neon_p, 7),
               (58.5, 39, 3.0, lantern, 7), (32, 30, 3.0, lantern, 6), (32, 40, 3.0, neon_p, 6),
               (34, 10, 3.0, lantern, 6), (34, 17, 3.0, neon_c, 6), (14, 44.5, 3.2, lantern, 8),
               (52, 45.5, 3.2, lantern, 8), (33, 46, 3.4, (0.9, 0.95, 1.0), 9)]
    m.props = [("tram", 33.0, 24.0, 0.0, 0.0, 1.0), ("tram_short", 52.0, 14.0, 0.0, 0.0, 1.0),
               ("pagoda_roof", 13.0, 10.5, 4.2, 0.0, 1.0), ("tree", 18.0, 15.0, 2.6, 0.0, 1.0),
               ("stall", 24.0, 22.0, 0.0, 0.0, 1.0), ("stall", 42.0, 22.0, 0.0, 0.0, 1.0),
               ("stall", 19.0, 26.0, 0.0, math.pi, 1.0), ("stall", 47.0, 26.0, 0.0, math.pi, 1.0),
               ("water_tower", 39.5, 30.0, WALL, 0.0, 1.0), ("neon", 4.6, 35.0, 2.6, 0.0, 1.0),
               ("neon", 61.4, 35.0, 2.6, math.pi, 1.0), ("neon", 29.6, 40.0, 2.6, math.pi, 1.0),
               ("neon", 34.4, 34.0, 2.6, 0.0, 1.0), ("neon", 31.6, 10.0, 2.6, math.pi, 1.0),
               ("neon", 36.4, 17.0, 2.6, 0.0, 1.0), ("neon", 14.0, 20.6, 2.9, math.pi / 2, 1.0),
               ("neon", 53.0, 20.6, 2.9, math.pi / 2, 1.0), ("neon", 26.0, 27.4, 2.9, -math.pi / 2, 1.0),
               ("neon", 41.0, 27.4, 2.9, -math.pi / 2, 1.0),
               ("lantern_string", 8.0, 24.0, 3.3, 0.0, 1.0), ("lantern_string", 20.0, 24.0, 3.3, 0.0, 1.0),
               ("lantern_string", 44.0, 24.0, 3.3, 0.0, 1.0), ("lantern_string", 55.0, 24.0, 3.3, 0.0, 1.0),
               ("lantern_string", 34.0, 13.0, 3.3, math.pi / 2, 0.33), ("lantern_string", 32.0, 34.0, 3.3, math.pi / 2, 0.33),
               ("lantern_string", 7.5, 34.0, 3.3, math.pi / 2, 0.4), ("lantern_string", 58.5, 34.0, 3.3, math.pi / 2, 0.4),
               ("barrel", 33.5, 41.0, 1.1, 0.0, 1.0), ("barrel", 33.5, 11.0, 1.0, 0.5, 1.0),
               ("van", 16.0, 46.0, 0.0, 0.0, 1.0), ("van", 50.0, 44.0, 0.0, math.pi, 1.0),
               ("lamp_post", 27.5, 44.5, WALL, 0.0, 0.5), ("lamp_post", 38.5, 44.5, WALL, 0.0, 0.5)]
    m.scene = dict(
        roof=('slate', (0.2, 0.24, 0.32)),
        sun=(0.3, -0.8, -0.5), sun_col=(0.56, 0.66, 1.0), sun_k=0.34, amb_sky=(0.2, 0.24, 0.42),
        amb_gnd=(0.24, 0.18, 0.26), amb_in=(0.26, 0.24, 0.26), fog=(0.13, 0.12, 0.24), fog_d=95.0,
        sky_top=(0.02, 0.03, 0.1), sky_low=(0.24, 0.16, 0.36), sun_disc=(0.86, 0.9, 1.0), accent=(1.0, 0.3, 0.55),
        clouds=0.55, stars=1.0, night=1.0, wet=0.6, grade=(1.02, 0.98, 1.08), lamp_k=1.9,
        pal={F_CONC: (0.36, 0.37, 0.42), F_TILE: (0.5, 0.36, 0.34), F_WOOD: (0.46, 0.3, 0.22),
             F_PLATE: (0.34, 0.36, 0.4), F_GRAVEL: (0.4, 0.4, 0.42), F_SITE: (0.5, 0.48, 0.5),
             F_SOFT: (0.3, 0.42, 0.3), F_PAVE: (0.42, 0.4, 0.44),
             M_WALL: (0.5, 0.34, 0.34), M_WALL2: (0.62, 0.58, 0.54), M_PANEL: (0.62, 0.2, 0.22),
             M_CRATE: (0.66, 0.5, 0.3), M_STEEL: (0.26, 0.3, 0.38), M_TRIM: (0.44, 0.44, 0.48),
             M_DECK: (0.42, 0.3, 0.24), M_ROOF: (0.22, 0.2, 0.22), M_LOW: (0.56, 0.56, 0.6),
             M_BARRICADE: (0.35, 0.6, 1.0), M_PLASTER: (0.74, 0.68, 0.6), M_STONE: (0.5, 0.5, 0.54),
             M_RIB: (0.78, 0.62, 0.2), M_HEDGE: (0.24, 0.42, 0.26), M_ROCK: (0.4, 0.4, 0.44)})
    m.finish()
    return m


MAPS = {"saltwind": _saltwind, "relay_nine": _relay_nine, "lantern_row": _lantern_row}
INFO = {"saltwind": ("SALTWIND", "A fishing village at noon. A stepped market, a lighthouse yard and a salt store."),
        "relay_nine": ("RELAY NINE", "A relay station in the snow at dusk. A dish pad and a generator hall."),
        "lantern_row": ("LANTERN ROW", "A market street at night after rain. A tea court and a tram shed.")}
__all__ = ["INFO", "MAPS", "F_GRAVEL", "M_BARRICADE", "M_ROOF"]
