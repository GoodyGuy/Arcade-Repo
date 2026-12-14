"""What makes BREACH POINT's maps more than stacked boxes, worked out from each map's height field: pitched roofs over
every block of wall, and the building kit (assets/src/envkit.py) set along the walls -- plinths, cornices, corner
stones, door frames, upper windows, shutters, drain pipes, vents, chimneys, the lips of steps.

None of it has weight in the match: the walls stay the plain boxes the bullets and the feet know. So everything here
keeps out of the way of both -- trim stands no further off a wall than a player's shoulder can come, windows and
vents hang above head height, a doorway's beam is above a jump, and the roofs begin where the walls end."""

from __future__ import annotations

import math

import numpy as np

from .config import ROOF, WALL

M_PITCH = 23  # the world's material for a pitched roof (the map's scene["roof"]: its texture and its colour)
SLOPE, RISE = 0.5, 3  # metres up for each metre in from the wall's face, for so many metres
# per map, out of 100 straight outdoor wall faces: dark windows, lit windows, shutters, pipes, vents
STYLE = {"kilnyard": (22, 6, 0, 8, 6), "cold_harbor": (16, 5, 0, 9, 10), "saltwind": (8, 3, 30, 6, 0),
         "relay_nine": (10, 9, 0, 8, 12), "lantern_row": (8, 20, 12, 6, 6)}


def _walls(gmap) -> np.ndarray:  # noqa: ANN001 - maps.GameMap
    return np.asarray(gmap.hl, np.float32) >= 4.9


def roof_heights(gmap) -> dict:  # noqa: ANN001
    """For each height the map's walls stand to: for every corner of the grid (H + 1 by W + 1), how far a roof on a
    wall of that height has risen there above the wall's top -- 0 where the block ends (at open ground or at a lower
    wall), more the deeper into the block, as a hipped roof does; against a taller wall it leans on."""
    hl = np.asarray(gmap.hl, np.float32)
    H, W = hl.shape
    out = {}
    for level in sorted({round(float(h), 2) for h in hl[hl >= 4.9].ravel()}):
        full = np.ones((H + 2, W + 2), bool)  # beyond the map it is all wall
        full[1:-1, 1:-1] = hl >= level - 0.01
        edge = ~(full[:-1, :-1] & full[1:, :-1] & full[:-1, 1:] & full[1:, 1:])  # a corner where the block ends
        d = np.where(edge, 0.0, float(RISE))
        for _ in range(RISE):
            p = np.pad(d, 1, constant_values=float(RISE))
            near = np.minimum.reduce([p[1 + j:1 + j + H + 1, 1 + i:1 + i + W + 1] for j in (-1, 0, 1)
                                      for i in (-1, 0, 1)])
            d = np.minimum(d, near + 1.0)
        out[level] = d * SLOPE
    return out


def on_roof(gmap, levels: dict, x: float, y: float, z: float) -> float:  # noqa: ANN001
    """The height a prop set at (x, y, z) stands at: one meant for the top of a wall stands on the roof there."""
    cx, cy = int(x), int(y)
    if z < WALL - 0.01 or not (0 <= cx < gmap.W and 0 <= cy < gmap.H) or gmap.hl[cy][cx] < 4.9:
        return z
    h = float(gmap.hl[cy][cx])
    return max(z, h + float(levels[round(h, 2)][cy:cy + 2, cx:cx + 2].min()))


def roofs(gmap, quad) -> None:  # noqa: ANN001
    """The roofs as triangles through gfx.build_world's own ``quad`` (four corners, a normal, uv, info)."""
    hl = gmap.hl
    levels = roof_heights(gmap)
    for y in range(gmap.H):
        for x in range(gmap.W):
            h = hl[y][x]
            if h < 4.9:
                continue
            rise = levels[round(float(h), 2)]
            c = [(x, h + float(rise[y, x]), y), (x + 1, h + float(rise[y, x + 1]), y),
                 (x + 1, h + float(rise[y + 1, x + 1]), y + 1), (x, h + float(rise[y + 1, x]), y + 1)]
            # split along the diagonal the ridge or the hip runs on: each half is then flat
            if abs(c[0][1] - c[2][1]) > abs(c[1][1] - c[3][1]):
                c = c[1:] + c[:1]
            for tri in ((c[0], c[1], c[2]), (c[0], c[2], c[3])):
                a, b, d = (np.asarray(p, np.float32) for p in tri)
                n = np.cross(d - a, b - a)
                n = n / (float(np.linalg.norm(n)) or 1.0)
                if n[1] < 0:
                    n = -n
                quad([tri[0], tri[1], tri[2], tri[2]], (float(n[0]), float(n[1]), float(n[2])),
                     [(p[0], p[2]) for p in (tri[0], tri[1], tri[2], tri[2])], (M_PITCH, 0.0, h))


def _tint(col: tuple, k: float) -> tuple:
    return tuple(min(c * k / 0.8, 1.0) for c in col)  # (the kit's own grey is 0.8)


def kit(gmap) -> list:  # noqa: ANN001
    """The kit's pieces for this map: (mesh, x, y, z, yaw, scale, colour for its light grey or None)."""
    hl, roofed = gmap.hl, gmap.roofl
    W, H = gmap.W, gmap.H
    mat = gmap.mat.tolist()
    pal = gmap.scene.get("pal", {})
    levels = roof_heights(gmap)
    style = STYLE.get(gmap.key, (10, 4, 6, 6, 6))
    out: list = []

    def wall(x: int, y: int) -> bool:
        return not (0 <= x < W and 0 <= y < H) or hl[y][x] >= 4.9

    def colour(x: int, y: int) -> tuple:
        return pal.get(mat[y][x], (0.6, 0.6, 0.6)) if 0 <= x < W and 0 <= y < H else (0.6, 0.6, 0.6)

    def faces(x: int, y: int, dx: int, dy: int) -> bool:
        """The wall cell (x, y) shows a face to open ground on its (dx, dy) side."""
        return 0 <= x < W and 0 <= y < H and hl[y][x] >= 4.9 and not wall(x + dx, y + dy) and hl[y + dy][x + dx] <= 1.3

    for y in range(H):
        for x in range(W):
            h = hl[y][x]
            if h < 4.9:
                continue
            for k, (dx, dy) in enumerate(((1, 0), (-1, 0), (0, 1), (0, -1))):
                if not faces(x, y, dx, dy):
                    continue
                nx, ny = x + dx, y + dy
                fx, fy, yaw = x + 0.5 + dx * 0.5, y + 0.5 + dy * 0.5, math.atan2(dy, dx)
                base, inside = hl[ny][nx], roofed[ny][nx]
                col = colour(x, y)
                out.append(("kit_plinth", fx, fy, base, yaw, 1.0, _tint(col, 0.8)))
                out.append(("kit_cornice", fx, fy, ROOF if inside else h, yaw, 1.0, _tint(col, 1.1)))
                if inside or base > 0.05:
                    continue
                # a straight run of outside wall: every other face may carry something, well above head height
                tx, ty = -dy, dx
                if not (faces(x + tx, y + ty, dx, dy) and faces(x - tx, y - ty, dx, dy)) or (x * tx + y * ty) % 2:
                    continue
                r = (x * 73856093 ^ y * 19349663 ^ k * 83492791) % 100
                dark, lit, shut, pipe, vent = style
                if r < dark:
                    out.append(("kit_window", fx, fy, 2.75, yaw, 1.0, _tint(col, 0.9)))
                elif r < dark + lit:
                    out.append(("kit_window_lit", fx, fy, 2.75, yaw, 1.0, _tint(col, 0.9)))
                elif r < dark + lit + shut:
                    out.append(("kit_shutters", fx, fy, 2.75, yaw, 1.0, _tint(col, 0.9)))
                elif r < dark + lit + shut + pipe:
                    if h <= WALL + 1.0:  # (the pipe is as long as a plain wall is tall)
                        out.append(("kit_pipe", fx, fy, h - WALL, yaw, 1.0, None))
                elif r < dark + lit + shut + pipe + vent:
                    out.append(("kit_vent", fx, fy, 3.1, yaw, 1.0, None))
    # outside corners: the stones, and the plinth and the cornice carried round
    for j in range(1, H):
        for i in range(1, W):
            cells = [(i + qx, j + qy, 2 * qx + 1, 2 * qy + 1) for qy in (-1, 0) for qx in (-1, 0)]
            solid = [c for c in cells if wall(c[0], c[1])]
            if len(solid) != 1:
                continue
            cx, cy, qx, qy = solid[0]
            open_ = [c for c in cells if c is not solid[0]]
            base = min(hl[c[1]][c[0]] for c in open_)
            if max(hl[c[1]][c[0]] for c in open_) > 1.3:
                continue
            f = (-qx, 0) if qx == qy else (0, -qy)
            yaw = math.atan2(f[1], f[0])
            inside = all(roofed[c[1]][c[0]] for c in open_)
            col = colour(cx, cy)
            top = ROOF if inside else hl[cy][cx]
            out.append(("kit_plinth_corner", i, j, base, yaw, 1.0, _tint(col, 0.8)))
            out.append(("kit_cornice_corner", i, j, top, yaw, 1.0, _tint(col, 1.1)))
            if not inside:  # (the stones are cut for a plain wall: a taller one takes them larger)
                out.append(("kit_quoin", i, j, base, yaw, (hl[cy][cx] - base) / WALL, _tint(col, 1.25)))
    # doorways: a way through a wall one or two cells thick, and the mouth of a covered passage, get a frame
    for across in (True, False):
        n_line, n_run = (H, W) if across else (W, H)

        def flat(a: int, line: int) -> bool:
            x, y = (a, line) if across else (line, a)  # noqa: B023 - called in this pass of the loop only
            return 0 <= x < W and 0 <= y < H and hl[y][x] <= 0.05

        def run(a: int, line: int) -> tuple | None:
            """The run of flat floor through (a, line) between two walls, if it has them."""
            if not flat(a, line):
                return None
            a0 = a1 = a
            while flat(a0 - 1, line):
                a0 -= 1
            while flat(a1 + 1, line):
                a1 += 1
            ends = ((a0 - 1, line), (a1 + 1, line)) if across else ((line, a0 - 1), (line, a1 + 1))  # noqa: B023 - called in this pass of the loop only
            return (a0, a1 + 1) if all(wall(*e) and 0 <= e[0] < W and 0 <= e[1] < H for e in ends) else None

        for line in range(1, n_line - 1):
            a = 0
            while a < n_run:
                got = run(a, line)
                if got is None:
                    a += 1
                    continue
                a0, a1 = got
                a = a1 + 1
                if a1 - a0 > 4:
                    continue
                mid = (a0 + a1) // 2

                def lid(ln: int) -> bool:
                    x, y = (mid, ln) if across else (ln, mid)  # noqa: B023 - called in this pass of the loop only
                    return bool(roofed[y][x])

                first = run(mid, line - 1) != got
                deep = 1
                while run(mid, line + deep) == got:
                    deep += 1
                door = first and deep <= 2 and a1 - a0 <= 3 and flat(mid, line - 1) and flat(mid, line + deep)
                mouth = flat(mid, line - 1) and flat(mid, line + 1) and lid(line) and (
                    not lid(line - 1) or (not lid(line + 1) and run(mid, line + 1) != got))
                if not (door or mouth):
                    continue
                ends = ((a0 - 1, line), (a1, line)) if across else ((line, a0 - 1), (line, a1))
                col = _tint(colour(*ends[0]), 1.15)
                for b in range(a0, a1):
                    x, y = (b + 0.5, line + 0.5) if across else (line + 0.5, b + 0.5)
                    out.append(("kit_beam", x, y, 0.0, -math.pi / 2 if across else 0.0, 1.0, col))
                for b, face in ((a0, 0.0 if across else math.pi / 2), (a1, math.pi if across else -math.pi / 2)):
                    x, y = (b, line + 0.5) if across else (line + 0.5, b)
                    out.append(("kit_post", x, y, 0.0, face, 1.0, col))
    # the lips of steps: where a low top drops a step's height to its neighbour
    for y in range(H):
        for x in range(W):
            h = hl[y][x]
            if not 0.2 < h <= 1.3:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < W and 0 <= ny < H and 0.2 < h - hl[ny][nx] < 0.45:
                    out.append(("kit_nosing", x + 0.5 + dx * 0.5, y + 0.5 + dy * 0.5, h, math.atan2(dy, dx), 1.0,
                                _tint(colour(x, y), 1.1)))
    # chimneys on the flat of the roofs, a few
    top = float(RISE) * SLOPE
    for y in range(1, H - 1):
        for x in range(1, W - 1):
            if hl[y][x] >= 4.9 and float(levels[round(float(hl[y][x]), 2)][y:y + 2, x:x + 2].min()) >= top - 0.01:
                if (x * 2654435761 ^ y * 40503) % 31 == 0:
                    out.append(("kit_chimney", x + 0.5, y + 0.5, hl[y][x] + top, (x + y) % 2 * math.pi / 2, 1.0,
                                _tint(colour(x, y), 0.9)))
    return out


__all__ = ["M_PITCH", "kit", "on_roof", "roof_heights", "roofs"]
