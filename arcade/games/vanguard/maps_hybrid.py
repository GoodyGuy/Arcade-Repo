"""Vanguard's map built for hybrid: Amberfield Mill, a mill town in autumn. The attackers take the point in the
walled brewery yard (main: the west gate; round: the north lane and its door; high: the terrace and the wall's upper
doorway onto a balcony), then walk the cart out of the east gate, across the green, down the high street (round: the
covered passage behind the shops, the back lane; high: the gallery) to the gate half way, and on into the mill yard
under the windmill. Same grid and ``Builder`` as the other maps."""

from __future__ import annotations

import math

from . import models as M
from .maps import (BRICK, COBBLE, GRASS, GRAVEL, PAVING, PLASTER, ROCK, ROOF, STONE, TIMBER, WOOD, Builder,
                   MapData, _h01, track_at)
from .maps_more import _crates, _disc, _done, _glow, _lamp
from .meshes import load as load_mesh

PLASTERS = ((238, 214, 160), (226, 176, 120), (244, 226, 190), (214, 150, 110), (232, 196, 150))
BRICKS = ((170, 92, 70), (150, 84, 72), (184, 108, 78))
TIMBERS = ((140, 100, 70), (120, 86, 64), (156, 112, 76))
ROOFS = ((150, 70, 50), (120, 78, 60), (96, 84, 76), (170, 96, 56))
LEAVES = ((232, 140, 50), (214, 92, 48), (240, 190, 70), (190, 120, 50), (224, 160, 60))


def amberfield() -> MapData:
    md = MapData("amberfield", "AMBERFIELD MILL", "hybrid", 128, 62)
    md.blurb = ("A mill town on an autumn afternoon. Take the brewery yard behind its walls, then walk the cart out "
                "of the east gate, down the high street and into the mill yard under the windmill.")
    md.lights, md.glows = [], []
    b = Builder(md, 23)
    for y in range(md.h):  # the downs all round: gold grass on brown rock
        for x in range(md.w):
            n = (math.sin(x * 0.17 + 2.1) + math.sin(y * 0.29 + 0.6) + math.sin((x + y) * 0.12)) / 3
            h = 9.0 + round(2.5 * n + 2.0 * _h01(x // 5, y // 5, 13))
            b.fill(x, y, x + 1, y + 1, h,
                   (GRASS, ((206, 170, 84), (196, 156, 76), (216, 182, 96))[int(_h01(x // 3, y // 3, 4) * 2.99)]),
                   (ROCK, ((150, 128, 104), (134, 116, 100), (166, 140, 110))[int(_h01(x // 6, y // 6, 7) * 2.99)]))
    road = (COBBLE, (184, 168, 146))
    dirt = (GRAVEL, (196, 166, 122))
    flag = (PAVING, (204, 190, 166))
    green = (GRASS, (168, 164, 86))
    plank = (WOOD, (164, 120, 82))
    board = (WOOD, (182, 138, 94))
    stone = (STONE, (190, 178, 158))
    wall = (STONE, (176, 164, 146))
    track = [(45.0, 30.0), (63.0, 30.0), (73.0, 21.0), (93.0, 21.0), (103.0, 33.0), (117.0, 33.0)]
    k_house = [0]

    def house(x0: int, y0: int, x1: int, y1: int, h: float, along: str = "x", kind: int = -1,
              cut: bool = False) -> None:
        """A building where the downs still stand (it never covers ground already cut for walking, so it can fill
        an odd corner); ``cut``: on open ground. A whole block gets a pitched roof."""
        k = k_house[0] = k_house[0] + 1
        kind = k % 3 if kind < 0 else kind
        side = ((PLASTER, PLASTERS[k % 5]), (BRICK, BRICKS[k % 3]), (TIMBER, TIMBERS[k % 3]))[kind]
        roof = ROOFS[(k * 3 + kind) % 4]
        cells = [(x, y) for y in range(y0, y1) for x in range(x0, x1) if cut or float(md.fh[y, x]) > 6.4]
        assert cells, ("no room for a house", x0, y0, x1, y1)
        for x, y in cells:
            b.fill(x, y, x + 1, y + 1, h, (ROOF, roof), side)
        if len(cells) < (x1 - x0) * (y1 - y0):
            return
        b.add(M.gable_roof(x0, y0, x1, y1, h, roof, along))
        if k % 2:
            cx, cy = (x0 + 1.5, y0 + 1.5) if k % 4 == 1 else (x1 - 1.5, y1 - 1.5)
            b.add(M.chimney_pot(cx, cy, h + 0.9, (130, 92, 80), smoke=k % 4 == 1))

    def hall(rid: int, x0: int, y0: int, x1: int, y1: int, spawns: list, col: tuple, along: str) -> None:
        """A team's room: a hall with a roof over it (its walls are the cells round the room)."""
        b.fill(x0 - 1, y0 - 1, x1 + 1, y1 + 1, 5.0, (ROOF, col), (TIMBER, TIMBERS[rid % 3]))
        b.room(rid, x0, y0, x1, y1, 0.0, plank, spawns)
        b.add(M.gable_roof(x0 - 1, y0 - 1, x1 + 1, y1 + 1, 5.0, col, along))

    # ----------------------------------------------------------------------------------------- the west end -------
    hall(1, 2, 26, 9, 36, [(4.5, 28.0, 0.0), (4.5, 31.0, 0.0), (4.5, 34.0, 0.0), (6.5, 29.5, 0.0), (6.5, 32.5, 0.0)],
         (150, 70, 50), "y")
    b.door(1, 9, 29, 10, 33, plank)
    b.door(1, 4, 25, 7, 26, plank)
    b.door(1, 4, 36, 7, 37, plank)
    b.fill(10, 24, 30, 38, 0.0, road)  # the fore-court: the main way, to the west gate
    b.fill(3, 12, 9, 25, 0.0, dirt)  # out of the north door: up to the lane behind the houses
    b.fill(9, 11, 48, 16, 0.0, dirt)  # the north lane, along the yard's wall to its door
    b.fill(20, 16, 22, 24, 0.0, dirt)  # an alley between the lane and the fore-court
    b.fill(3, 37, 9, 47, 0.0, dirt)  # out of the south door: to the terrace steps
    b.fill(10, 38, 30, 47, 3.0, flag, wall)  # the terrace: the high way
    b.stairs(9, 43, 15, 46, 0.0, 3.0, "x", stone)
    b.fill(9, 37, 10, 43, 4.2, stone, wall)
    # ----------------------------------------------------------------------------------- the brewery yard ---------
    b.fill(30, 16, 60, 44, 5.0, stone, wall)  # its walls
    b.fill(32, 18, 58, 42, 0.0, road)
    b.fill(30, 28, 32, 33, 0.0, road)  # the west gate
    b.slab(30, 28, 32, 33, 3.6, 5.0, wall)
    b.fill(38, 16, 41, 18, 0.0, road)  # the north door
    b.slab(38, 16, 41, 18, 3.0, 5.0, wall)
    b.fill(58, 27, 60, 34, 0.0, road)  # the east gate: the cart's way out
    b.slab(58, 27, 60, 34, 4.0, 5.0, wall)
    b.fill(50, 42, 54, 44, 0.0, road)  # the south door, to the lane behind
    b.slab(50, 42, 54, 44, 3.0, 5.0, wall)
    b.fill(30, 38, 32, 41, 3.0, board, wall)  # the upper doorway from the terrace
    b.fill(32, 36, 40, 42, 3.0, board, wall)  # onto the balcony
    b.stairs(40, 38, 46, 41, 3.0, 0.0, "x", stone)
    b.fill(47, 24, 51, 25, 1.1, stone, wall)  # low walls by the point
    b.fill(40, 34, 44, 35, 1.1, stone, wall)
    _disc(b, 37.0, 22.5, 1.6, 0.9, (STONE, (150, 140, 128)), wall)  # the well
    # ------------------------------------------------------------------------- the lane behind, the second room ---
    b.fill(46, 44, 63, 50, 0.0, dirt)
    hall(2, 64, 40, 72, 47, [(66.0, 45.0, -math.pi / 2), (68.0, 45.0, -math.pi / 2), (70.0, 45.0, -math.pi / 2),
                             (67.0, 46.4, -math.pi / 2), (69.0, 46.4, -math.pi / 2)], (120, 78, 60), "x")  # 15 m+ off
    b.door(2, 66, 39, 70, 40, plank)
    b.door(2, 63, 44, 64, 47, plank)
    b.door(2, 72, 42, 73, 45, plank)
    # ------------------------------------------------------------------------------ the green, the high street ----
    b.fill(60, 22, 74, 39, 0.0, green)
    b.path([track[1], track[2]], 9.0, 0.0, road)
    b.fill(72, 15, 96, 27, 0.0, road)
    b.fill(76, 7, 94, 11, 0.0, plank)  # the covered passage behind the shops
    b.fill(77, 11, 80, 15, 0.0, plank)
    b.fill(89, 11, 92, 15, 0.0, plank)
    b.slab(76, 7, 94, 11, 3.2, 3.6, (WOOD, (140, 100, 70)))
    b.slab(77, 11, 80, 15, 3.2, 3.6, (WOOD, (140, 100, 70)))
    b.slab(89, 11, 92, 15, 3.2, 3.6, (WOOD, (140, 100, 70)))
    b.fill(94, 7, 97, 11, 0.0, plank)  # and on to the third room's side door
    b.fill(76, 27, 90, 30, 3.0, board, (TIMBER, TIMBERS[0]))  # the gallery: the high way
    b.stairs(70, 27, 76, 30, 0.0, 3.0, "x", stone)
    b.stairs(90, 27, 96, 30, 3.0, 0.0, "x", stone)
    b.fill(84, 30, 87, 36, 3.0, board, (TIMBER, TIMBERS[0]))  # through the houses, down to the back lane
    b.slab(84, 31, 87, 36, 6.0, 6.5, (ROOF, ROOFS[1]))
    b.fill(73, 40, 96, 46, 0.0, dirt)  # the back lane
    b.stairs(84, 36, 87, 42, 3.0, 0.0, "y", stone)
    # ------------------------------------------------------------------------------------------ the mill yard -----
    b.fill(96, 14, 125, 46, 0.0, road)
    b.path([track[3], track[4]], 9.0, 0.0, road)
    hall(3, 98, 5, 106, 13, [(100.0, 7.0, math.pi / 2), (102.0, 7.0, math.pi / 2), (104.0, 7.0, math.pi / 2),
                             (101.0, 5.6, math.pi / 2), (103.0, 5.6, math.pi / 2)], (96, 84, 76), "x")  # the rails
    b.door(3, 100, 13, 104, 14, plank)
    b.door(3, 97, 8, 98, 11, plank)
    b.door(3, 106, 8, 107, 11, plank)
    b.fill(107, 11, 125, 20, 4.0, green, (ROCK, (150, 128, 104)))  # the mill's mound
    b.fill(115, 5, 125, 11, 4.0, green, (ROCK, (150, 128, 104)))
    b.stairs(107, 8, 115, 11, 0.0, 4.0, "x", stone)  # up from the third room's east door
    b.stairs(117, 20, 120, 28, 4.0, 0.0, "y", stone)  # and down into the yard
    _disc(b, 120.0, 12.0, 2.6, 4.9, (STONE, (150, 132, 112)), (STONE, (150, 132, 112)))  # (inside the windmill)
    _disc(b, 120.0, 12.0, 2.0, 10.0, (STONE, (224, 210, 182)), (STONE, (224, 210, 182)))
    hall(4, 108, 50, 118, 56, [(110.0, 54.0, -math.pi / 2), (112.0, 54.0, -math.pi / 2), (114.0, 54.0, -math.pi / 2),
                               (116.0, 54.0, -math.pi / 2), (113.0, 52.0, -math.pi / 2)], (150, 70, 50), "x")
    b.door(4, 111, 49, 115, 50, plank)
    b.door(4, 107, 51, 108, 54, plank)
    b.door(4, 118, 51, 119, 54, plank)
    b.fill(109, 46, 117, 49, 0.0, road)
    b.fill(100, 50, 107, 57, 0.0, dirt)  # out of the west door: the wood yard, round the barn's end
    b.fill(100, 46, 104, 50, 0.0, dirt)
    b.fill(119, 50, 125, 57, 0.0, plank)  # out of the east door: the cart shed
    b.fill(122, 46, 125, 50, 0.0, plank)
    b.slab(119, 50, 125, 57, 3.2, 3.6, (WOOD, (140, 100, 70)))
    # ------------------------------------------------------------------------------------------- the houses -------
    house(10, 16, 20, 24, 7.0)
    house(9, 16, 10, 25, 5.0, kind=2)
    house(22, 16, 30, 24, 8.0)
    house(12, 5, 20, 11, 8.0)
    house(23, 4, 33, 11, 9.0)
    house(36, 5, 46, 11, 8.0)
    house(48, 7, 60, 16, 9.0)
    house(60, 12, 66, 22, 8.0, "y")
    house(66, 9, 72, 22, 7.0, "y", 1)
    house(72, 5, 76, 15, 8.0, "y")
    house(76, 11, 77, 15, 8.0, kind=0)
    house(76, 4, 97, 7, 9.0)
    house(80, 11, 89, 15, 6.5, kind=1)
    house(92, 11, 97, 15, 7.0, "y")
    house(74, 30, 84, 40, 8.0)
    house(87, 30, 96, 40, 7.5)
    house(73, 39, 74, 40, 5.0, kind=2)
    house(60, 39, 63, 44, 5.0, kind=1)
    house(104, 46, 109, 50, 5.0, kind=2)
    house(117, 46, 122, 50, 5.0, kind=2)
    house(98, 38, 106, 44, 7.0, kind=2, cut=True)  # the barn
    house(33, 46, 44, 52, 8.0)
    house(12, 49, 24, 55, 8.0)
    house(76, 48, 88, 54, 8.0)
    # ---------------------------------------------------------------------------------------------- cover ---------
    hay = ((218, 186, 96), (204, 168, 84))
    _crates(b, ((14, 27, 1.2), (15, 27, 1.2), (18, 34, 1.2), (19, 34, 1.7), (24, 26, 1.2), (25, 31, 1.2),
                (25, 32, 1.7), (27, 36, 1.2), (16, 13, 1.1), (30, 12, 1.1), (31, 12, 1.1), (43, 14, 1.1),
                (18, 41, 1.1), (26, 44, 1.1), (27, 44, 1.1), (36, 26, 1.2), (36, 32, 1.2), (36, 33, 1.7),
                (43, 20, 1.2), (44, 20, 1.2), (52, 22, 1.2), (53, 22, 1.7), (54, 36, 1.2), (55, 36, 1.2),
                (48, 38, 1.2), (36, 38, 1.1), (56, 46, 1.1), (49, 48, 1.1), (62, 25, 1.2), (63, 25, 1.2),
                (66, 35, 1.2), (67, 35, 1.7), (71, 33, 1.2), (62, 36, 1.2), (78, 17, 1.2), (79, 17, 1.7),
                (86, 25, 1.2), (87, 25, 1.2), (74, 25, 1.2), (93, 16, 1.2), (84, 9, 1.1), (80, 43, 1.1),
                (90, 41, 1.1), (80, 28, 1.1), (98, 19, 1.2), (99, 19, 1.2), (106, 24, 1.2), (107, 24, 1.7),
                (110, 30, 1.2), (110, 37, 1.2), (111, 37, 1.2), (121, 37, 1.2), (122, 30, 1.2), (122, 31, 1.7),
                (114, 42, 1.2), (115, 42, 1.2), (108, 43, 1.2), (97, 30, 1.2), (112, 16, 1.1), (122, 18, 1.1),
                (103, 53, 1.1), (122, 53, 1.1)),
            ((188, 142, 90), (120, 140, 150)) + hay)
    b.pack(25.5, 13.5)
    b.pack(22.5, 45.0)
    b.pack(34.5, 40.0, True)
    b.pack(57.0, 47.5, True)
    b.pack(67.5, 24.5)
    b.pack(86.0, 9.0, True)
    b.pack(78.0, 43.5)
    b.pack(121.0, 8.0)
    b.pack(102.0, 48.0, True)
    b.pack(123.5, 42.0)
    # --------------------------------------------------------------------------- the track, gate and end ----------
    md.point = (45.0, 30.0, 5.5)
    md.track = track
    seg = [math.hypot(bx - ax, by - ay) for (ax, ay), (bx, by) in zip(track, track[1:], strict=False)]
    md.checkpoints = [seg[0] + seg[1] + 10.0, sum(seg)]  # the gate half way down the high street; the mill yard
    md.phases = [(1, 2), (2, 3), (3, 4)]
    md.cart_rate = 0.86  # at full speed bot teams brought the cart home in 22 halves of 32
    b.add(M.rails(track))
    x, y, yaw = track_at(track, md.checkpoints[0])
    b.add(M.gate(x, y, yaw, 5.6))
    x, y, yaw = track_at(track, md.checkpoints[-1])
    b.add(M.end_pad(x, y))
    # ------------------------------------------------------------------------------------ things to look at -------
    if load_mesh("mill") is not None:
        md.meshes.append(("mill", 120.0, 12.0, 4.0, math.pi / 2 + 0.5, 1.0))
        md.posts.append((120.0, 12.0, 3.3, 10.0))  # its round foot (3.35 m), which the cells inside only part fill
    else:
        b.add(M.windmill(120.0, 12.0, 4.0, (224, 210, 182), (170, 70, 52)))
    _glow(md, 120.0, 15.5, 6.5, (255, 204, 120), 12.0)
    for x, y in ((10.6, 24.6), (10.6, 37.4), (29.4, 27.4), (29.4, 33.6), (21.0, 16.6), (37.4, 15.4), (47.0, 11.6),
                 (33.0, 19.0), (57.0, 19.0), (57.0, 41.0), (45.0, 41.0), (29.0, 46.4), (11.0, 46.4), (61.0, 26.4),
                 (61.0, 34.6), (72.6, 38.4), (62.4, 49.4), (73.0, 15.6), (84.5, 15.6), (95.4, 26.4), (74.6, 45.4),
                 (95.0, 45.4), (97.0, 15.0), (124.0, 27.0), (124.0, 45.0), (97.0, 45.0), (108.0, 45.0),
                 (116.0, 19.0), (106.0, 55.0)):
        _lamp(b, x, y, (255, 206, 130))
    for x, y in ((85.0, 9.0), (78.5, 9.0), (91.5, 9.0), (122.0, 53.5)):  # under the roofs
        b.add(M.paper_lantern(x, y, 2.6, (255, 196, 110), 1.2))
        _glow(md, x, y, 2.5, (255, 196, 110), 7.0)
    rng = b.rng
    for x, y, h in ((12.5, 25.5, 4.2), (28.5, 25.5, 3.8), (5.0, 14.0, 4.6), (5.5, 45.0, 4.4), (28.5, 45.5, 3.6),
                    (33.5, 20.0, 4.0), (56.5, 39.5, 4.4), (61.5, 37.5, 4.6), (72.5, 24.0, 3.8), (64.0, 23.0, 4.2),
                    (60.5, 48.5, 4.0), (75.0, 44.5, 4.0), (94.5, 41.0, 4.4), (97.5, 27.0, 4.2), (123.5, 22.0, 4.0),
                    (123.5, 38.0, 4.6), (108.5, 14.5, 3.6), (116.5, 7.0, 4.4), (124.0, 16.0, 3.8), (101.0, 55.5, 4.2),
                    (46.5, 12.5, 4.0), (10.5, 12.5, 4.2)):
        b.add(M.tree(x, y, float(md.fh[int(y), int(x)]), h, LEAVES[int(x * 3 + y) % 5]))
    for _ in range(64):  # and up on the downs all round
        x, y = rng.uniform(1.5, md.w - 1.5), rng.uniform(1.5, md.h - 1.5)
        z = float(md.fh[int(y), int(x)])
        if z > 7.6 and int(md.top_mat[int(y), int(x)]) == GRASS and float(md.fh[max(int(y) - 2, 0), int(x)]) > 7.6:
            b.add(M.tree(x, y, z, rng.uniform(3.6, 6.0), LEAVES[rng.randrange(5)]))
    for x0, y0, x1, y1, z in ((15.2, 38.2, 29.8, 38.2, 3.0), (10.2, 38.2, 14.8, 38.2, 3.0),
                              (32.2, 36.2, 39.8, 36.2, 3.0), (76.2, 27.2, 89.8, 27.2, 3.0), (107.2, 20.0, 116.8, 20.0, 4.0),
                              (120.2, 20.0, 124.8, 20.0, 4.0), (107.2, 11.2, 107.2, 19.8, 4.0)):
        b.add(M.fence(x0, y0, x1, y1, z))
    for x, y, yaw, c in ((80.5, 15.0, math.pi / 2, (200, 90, 60)), (84.5, 15.0, math.pi / 2, (236, 190, 100)),
                         (88.0, 15.0, math.pi / 2, (200, 90, 60)), (15.0, 24.0, math.pi / 2, (236, 190, 100)),
                         (26.0, 24.0, math.pi / 2, (120, 150, 110)), (66.0, 22.0, math.pi / 2, (200, 90, 60))):
        b.add(M.awning(x, y, 2.6, yaw, c))
    for x, y, yaw, c, g in ((74.0, 22.0, math.pi, (120, 70, 50), (255, 200, 110)),
                            (96.0, 18.0, 0.0, (70, 100, 90), (255, 220, 150)),
                            (60.0, 30.0, 0.0, (110, 80, 60), (255, 170, 90))):
        b.add(M.hanging_sign(x, y, 3.2, yaw, c, g))
    b.add(M.stall(68.5, 32.5, math.pi / 2, (226, 120, 60)))
    b.add(M.stall(69.5, 36.0, 0.0, (240, 196, 90)))
    for x, y in ((34.0, 34.6), (34.9, 34.9), (56.4, 24.0), (56.6, 25.0), (97.4, 35.2), (62.0, 38.2), (77.0, 8.0),
                 (93.2, 10.2), (120.5, 55.5), (121.4, 55.9), (13.0, 36.8), (47.4, 19.0), (48.3, 19.2)):
        b.add(M.barrel(x, y, float(md.fh[int(y), int(x)])))
    for x, y, yaw in ((101.0, 56.0, 0.0), (104.5, 56.0, 0.0), (12.0, 15.2, 0.0), (94.0, 44.8, 0.0),
                      (47.0, 49.0, 0.0), (123.6, 35.0, math.pi / 2)):
        b.add(M.log_pile(x, y, float(md.fh[int(y), int(x)]), yaw))
    b.add(M.bunting(72.5, 15.5, 95.5, 26.5, 5.6, 14))
    b.add(M.bunting(72.5, 26.5, 95.5, 15.5, 5.6, 14))
    b.add(M.bunting(32.5, 18.5, 57.5, 41.5, 6.2, 16))
    b.add(M.bunting(60.5, 22.5, 73.5, 38.5, 5.4, 10))
    md.sky = {"zenith": (0.30, 0.46, 0.76), "horizon": (0.98, 0.84, 0.62), "sun": (-0.50, 0.54, 0.68),
              "sun_col": (1.0, 0.85, 0.62), "amb_sky": (0.54, 0.56, 0.68), "amb_gnd": (0.44, 0.36, 0.26),
              "fog": (0.96, 0.84, 0.66), "fog_d": 160.0, "kind": 0.0, "cloud": 0.5, "lit": 0.3,
              "lift": (0.02, 0.014, 0.006), "gain": (1.0, 0.95, 0.86), "sat": 1.12}
    md.overview = (64.0, 30.0, 52.0)
    return _done(md)


def register(maps: dict, info: dict, by_mode: dict) -> None:
    maps["amberfield"] = amberfield
    info["amberfield"] = ("AMBERFIELD MILL", "hybrid",
                          "Built for hybrid: a walled brewery yard, the high street, the windmill.")
    by_mode.setdefault("hybrid", []).insert(0, "amberfield")
