"""Dressing for the maps: the environment kit (assets/env_*.npz, made by assets/src/envkit.py) laid over the plain
boxes the maps are built from, so walls get cornices, tiled eaves, plinths, round corners, window casings with depth,
shutters, flower boxes and balconies, steps and kerbs get rounded edges, cliffs get boulders and trees are trees.

Only looked at: nothing here is in the collision grid, so every piece hugs the box it decorates (a casing stands
0.08 m off its wall, a boulder 0.3 m; a balcony hangs above head height). The windows are placed exactly where the
wall shader paints its glass (same bay, storey and offsets as gfx.py), so each painted pane gets its frame.

``apply(md)`` is called by the renderer when it uploads a map: it returns the map's instance rows without the
kit markers (a tree is a marker row, see models.tree) and the name of one mesh holding every piece, baked in numpy.
"""
from __future__ import annotations

import logging
import math

import numpy as np

from . import meshes as MESH

log = logging.getLogger(__name__)
PIECES = ("cornice", "eave", "eave_corner", "coping", "plinth", "nosing", "quoin", "win", "win_arch", "win_chalet",
          "shutter", "flowerbox", "balcony", "rock_a", "rock_b", "rock_c", "tree_a", "tree_big", "pine")
MARK = 100.0  # an instance row whose flag is MARK + the piece's number is a kit piece, not a box
PLASTER, ROOF, CRATE, ROCK, CONCRETE, TRIM, M13, BRICK, SNOW, WATER, OLD_STONE, ICE, TIMBER = \
    0, 7, 8, 9, 10, 11, 13, 14, 15, 16, 17, 18, 19
TALL = 2.6  # a drop this high is a building's wall
SHUTTER_COLS = ((70, 122, 112), (156, 74, 62), (62, 96, 146), (206, 178, 110), (96, 118, 84))
MAX_TRIS = 320_000
GLASS = 5  # the mesh shader's surface kind for glass (it rides on the glow: glow + 16 * kind)
PANES = ("pane_p", "pane_a", "pane_c")  # the glass of a town house's, a warehouse's, a chalet's window


def ready() -> bool:
    """True when every piece of the kit is there."""
    return all(MESH.load("env_" + p) is not None for p in PIECES)


def marker(piece: str, x: float, y: float, z: float, scale: float, col: tuple) -> list:
    """An instance row that stands for a kit piece at map (x, y), height z (it draws nothing itself)."""
    from .models import inst
    return inst(x, y, z, 0.0, 0.0, 0.0, col, emis=scale, flag=MARK + PIECES.index(piece))


def _h(*v: int) -> float:
    n = 1469598103
    for i in v:
        n = ((n ^ (int(i) & 0xFFFFFFFF)) * 16777619) & 0xFFFFFFFF
    n ^= n >> 15
    n = (n * 2246822519) & 0xFFFFFFFF
    n ^= n >> 13
    return (n & 0xFFFF) / 65535.0


def _glsl_hash(x: float, y: float) -> float:
    """The wall shader's hash(vec2), in the same single precision."""
    f = np.float32
    px, py = f(x) * f(123.34), f(y) * f(456.21)
    px, py = px - np.floor(px), py - np.floor(py)
    d = px * (px + f(45.32)) + py * (py + f(45.32))
    px, py = px + d, py + d
    v = px * py
    return float(v - np.floor(v))


def _pane(outline: list, glow: float) -> np.ndarray:
    """A window's glass as a piece of the kit: a fan over ``outline`` (right, up) 2 cm off the wall, dark below and
    sky-light above, or warm and glowing when the room behind is lit (``glow`` > 0). Wound both ways round."""
    lo, hi = min(p[1] for p in outline), max(p[1] for p in outline)
    mid = (sum(p[0] for p in outline) / len(outline), sum(p[1] for p in outline) / len(outline))

    def vert(p: tuple) -> list:
        k = (p[1] - lo) / (hi - lo)
        col = (1.0, 0.74 + 0.06 * k, 0.42) if glow > 0.0 else (0.16 + 0.34 * k, 0.24 + 0.44 * k, 0.36 + 0.48 * k)
        return [p[0], p[1], 0.02, 0.0, 0.0, 1.0, *col, 0.92, 0.0, 0.6, glow + 16.0 * GLASS]

    tris = []
    for a, b in zip(outline, outline[1:] + outline[:1], strict=True):
        tris += [vert(mid), vert(a), vert(b), vert(mid), vert(b), vert(a)]
    return np.asarray(tris, np.float32)


def _panes(glow: float) -> dict:
    """The glass pieces, dark and lit (name + "_lit"): each fills its casing (envkit.py) to the inside of the frame."""
    arch = [(-0.6, -1.0), (0.6, -1.0)] + [(0.6 * math.cos(a), 0.4 + 0.6 * math.sin(a))
                                           for a in [math.pi * i / 10 for i in range(11)]]
    shapes = {"pane_p": [(-0.51, -0.65), (0.51, -0.65), (0.51, 0.65), (-0.51, 0.65)], "pane_a": arch,
              "pane_c": [(-0.42, -0.56), (0.42, -0.56), (0.42, 0.56), (-0.42, 0.56)]}
    out = {}
    for name, shape in shapes.items():
        out[name], out[name + "_lit"] = _pane(shape, 0.0), _pane(shape, glow)
    return out


class _Out:
    def __init__(self) -> None:
        self.rows: dict = {p: [] for p in PIECES}
        self.rows.update({p + s: [] for p in PANES for s in ("", "_lit")})

    def add(self, piece: str, x: float, y: float, z: float, yaw: float, col: tuple = (255, 255, 255),
            sx: float = 1.0, sy: float = 1.0, sz: float = 1.0, right: float = 0.0, fwd: float = 0.0) -> None:
        """``right`` / ``fwd``: moved this far along / out of the wall."""
        c, s = math.cos(yaw), math.sin(yaw)
        self.rows[piece].append((x - s * right + c * fwd, y + c * right + s * fwd, z, yaw, sx, sy, sz,
                                 col[0] / 255.0, col[1] / 255.0, col[2] / 255.0))


def _shade(col, k: float) -> tuple:  # noqa: ANN001
    return tuple(min(float(c) * k, 255.0) for c in col)


def _walked(md) -> np.ndarray:  # noqa: ANN001
    """The cells somebody can walk to from a spawn room (steps up to 0.6 m, any drop)."""
    H, W = md.h, md.w
    fh = md.fh
    seen = np.zeros((H, W), bool)
    todo = [(int(x), int(y)) for room in md.rooms.values() for x, y, _yaw in room.get("spawns", ())]
    for x, y in todo:
        seen[y, x] = True
    while todo:
        x, y = todo.pop()
        h = fh[y, x]
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < W and 0 <= ny < H and not seen[ny, nx] and fh[ny, nx] <= h + 0.61:
                seen[ny, nx] = True
                todo.append((nx, ny))
    return seen


def _walls(md, out: _Out, lit: float) -> None:  # noqa: ANN001
    H, W = md.h, md.w
    fh = md.fh.astype(np.float64)
    walked = _walked(md)
    pad = np.full((H + 2, W + 2), 30.0)
    pad[1:-1, 1:-1] = fh

    def hgt(x: int, y: int) -> float:
        return float(pad[y + 1, x + 1]) if -1 <= x <= W and -1 <= y <= H else 30.0

    for d, (dx, dy) in enumerate(((1, 0), (-1, 0), (0, 1), (0, -1))):
        yaw = math.atan2(dy, dx)
        tx, ty = -dy, dx  # along the wall ("right" of somebody looking out of it)
        lines: dict = {}  # the walls of one straight line: line -> {place along it: (hi, lo, material, x, y)}
        for y in range(H):
            for x in range(W):
                hi, lo = float(fh[y, x]), hgt(x + dx, y + dy)
                drop = hi - lo
                if drop < 0.12:
                    continue
                mat, col = int(md.side_mat[y, x]), md.side_col[y, x]
                top_mat, top_col = int(md.top_mat[y, x]), md.top_col[y, x]
                cx, cy = x + 0.5 + dx * 0.5, y + 0.5 + dy * 0.5  # the middle of the wall's foot
                key = _h(x, y, d, 77)
                if mat == ROCK:
                    # every face that rises from ground somebody can stand on; one in eight of the far steps
                    near = 0 <= x + dx < W and 0 <= y + dy < H and bool(walked[y + dy, x + dx])
                    if drop >= 0.9 and (near or _h(x, y, d, 21) < 0.12):
                        piece = ("rock_a", "rock_b", "rock_c")[int(key * 2.999)]
                        k = 0.85 + 0.4 * _h(x, y, d, 5)
                        out.add(piece, cx, cy, lo - 0.08, yaw, _shade(col, 0.92 + 0.16 * _h(x, y, d, 9)), k,
                                min(k, drop / 1.0), 1.0, right=(_h(x, y, d, 3) - 0.5) * 0.5)
                        if drop > 2.6 and near:  # a second at the foot of a cliff, on the ground like the first
                            k2 = 0.55 + 0.4 * key  # (it used to hang half way up the face, on nothing)
                            out.add("rock_c" if piece != "rock_c" else "rock_a", cx, cy, lo - 0.08, yaw,
                                    _shade(col, 0.96 + 0.12 * key), k2, k2 * 1.25, 0.8,
                                    right=0.36 if _h(x, y, d, 3) < 0.5 else -0.36, fwd=0.1)
                    continue
                if drop < TALL:
                    if mat != CRATE and top_mat not in (WATER, ICE):
                        r = 0.035 if drop < 0.8 else 0.06
                        tint = _shade(top_col, 1.1) if drop < 0.8 else _shade(col, 1.12)
                        out.add("nosing", cx, cy, hi - r, yaw, tint, 1.0, r, r)
                    continue
                # a building's wall: is each end an outside corner (the wall stops there)?
                ends = [hgt(x + s * tx, y + s * ty) < hi - 1.0 for s in (-1, 1)]
                if top_mat == ROOF:
                    out.add("eave", cx, cy, hi, yaw, top_col)
                elif top_mat == SNOW:
                    out.add("nosing", cx, cy, hi - 0.11, yaw, _shade(top_col, 1.04), 1.0, 0.16, 0.2)
                elif mat in (PLASTER, BRICK, CONCRETE, M13, TRIM, OLD_STONE):
                    ext = [0.09 if e else 0.0 for e in ends]
                    out.add("coping", cx, cy, hi, yaw, (238, 230, 214) if mat == PLASTER else _shade(col, 1.14),
                            1.0 + ext[0] + ext[1], right=(ext[1] - ext[0]) / 2)
                if mat in (PLASTER, BRICK):
                    ext = [0.21 if e else 0.0 for e in ends]
                    out.add("cornice", cx, cy, hi - (0.0 if top_mat == ROOF else 0.02), yaw,
                            (250, 246, 238) if mat == PLASTER else (196, 190, 184),
                            1.0 + ext[0] + ext[1], right=(ext[1] - ext[0]) / 2)
                    if mat == PLASTER:
                        out.add("plinth", cx, cy, lo, yaw, _shade(col, 0.8))
                    else:
                        out.add("plinth", cx, cy, lo, yaw, (122, 122, 138), sy=0.6 / 0.44)
                if mat in (PLASTER, BRICK, TIMBER) and drop > 4.4:
                    lines.setdefault((d, x if dx else y), {})[y if dx else x] = (hi, lo, mat, x, y)
        for (_d, line), cells in lines.items():
            _windows(out, cells, line, dx, dy, yaw, d, lit)


def _windows(out: _Out, cells: dict, line: int, dx: int, dy: int, yaw: float, d: int, lit: float) -> None:
    """The windows of one straight line of wall: casing and glass (a share ``lit`` of them with a light on inside),
    in the bays where the wall shader would paint one (it paints none while the kit is on the map)."""
    plane = line + (1 if (dx > 0 or dy > 0) else 0)  # where the wall stands
    for mat, bay, storey, off, hw, hh in ((PLASTER, 2.4, 3.0, 0.0, 0.648, 0.81), (BRICK, 3.4, 3.6, 1.2, 0.7, 1.1),
                                          (TIMBER, 2.6, 2.9, 0.7, 0.52, 0.66)):
        places = sorted(p for p, c in cells.items() if c[2] == mat)
        if not places:
            continue
        for k in range(int(places[0] // bay) - 1, int(places[-1] // bay) + 2):
            wc = (k + 0.5) * bay  # the middle of the bay, as the shader has it (a world coordinate)
            reach = hw + (0.36 if mat == TIMBER else 0.1)
            span = range(math.floor(wc - reach), math.floor(wc + reach) + 1)
            got = [cells.get(p) for p in span]
            if any(c is None or c[2] != mat for c in got):
                continue
            hi, lo = got[0][0], got[0][1]
            if any(abs(c[0] - hi) > 0.01 or abs(c[1] - lo) > 0.01 for c in got):
                continue
            x, y = (plane, wc) if dx else (wc, plane)
            j = 0
            while True:
                zc = lo + off + (j + 0.56) * storey
                if zc + hh > hi - 0.9:
                    break
                key = _h(k, j, d, line)
                on = "_lit" if _h(k, j, d, line, 3) < lit else ""
                if mat == PLASTER:
                    out.add("win", x, y, zc, yaw)
                    out.add("pane_p" + on, x, y, zc, yaw)
                    if _h(k // 3, line, d, 41) < 0.45:  # a run of shuttered windows, one colour
                        col = SHUTTER_COLS[int(_h(k // 3, line, d, 43) * 4.999)]
                        for s in (-1, 1):
                            out.add("shutter", x, y, zc, yaw, col, 0.56, 1.6, 1.0, right=s * 0.96, fwd=0.01)
                    if j >= 1 and key < 0.14:
                        out.add("balcony", x, y, zc - 0.88, yaw)
                    elif key > 0.7:
                        out.add("flowerbox", x, y, zc - 0.7, yaw, fwd=0.1)
                elif mat == TIMBER:
                    out.add("win_chalet", x, y, zc, yaw)
                    out.add("pane_c" + on, x, y, zc, yaw)
                    col = ((62, 118, 100), (160, 60, 54))[int(_h(k // 4, j, line, 3) * 1.999)]
                    for s in (-1, 1):
                        out.add("shutter", x, y, zc, yaw, col, 0.32, 1.24, 1.0, right=s * 0.66, fwd=0.005)
                    out.add("flowerbox", x, y, zc - 0.62, yaw, sx=1.16 / 1.2, fwd=0.02)
                else:
                    hsh = _glsl_hash(k + 11.0, j + 11.0)  # the shader leaves some bays blind
                    if hsh > 0.23:
                        out.add("win_arch", x, y, zc, yaw)
                        out.add("pane_a" + on, x, y, zc, yaw)
                j += 1


def _corners(md, out: _Out) -> None:  # noqa: ANN001
    """Round posts and roof hips on the outside corners of buildings."""
    H, W = md.h, md.w
    fh = md.fh
    for vy in range(1, H):
        for vx in range(1, W):
            cells = ((vx - 1, vy - 1), (vx, vy - 1), (vx - 1, vy), (vx, vy))
            hs = [float(fh[y, x]) for x, y in cells]
            i = max(range(4), key=lambda q: hs[q])
            rest = max(h for q, h in enumerate(hs) if q != i)
            if hs[i] - rest < TALL:
                continue
            x, y = cells[i]
            mat = int(md.side_mat[y, x])
            if mat == ROCK:
                continue
            sx, sy = (1 if x == vx else -1), (1 if y == vy else -1)  # where the building lies, seen from the corner
            if int(md.top_mat[y, x]) == ROOF:
                yaw = math.atan2(0.0, -sx) if sx == sy else math.atan2(-sy, 0.0)
                out.add("eave_corner", vx, vy, hs[i], yaw, md.top_col[y, x])
            if mat in (PLASTER, BRICK, CONCRETE, M13, OLD_STONE):
                col = (246, 240, 228) if mat == PLASTER else _shade(md.side_col[y, x], 1.16)
                out.add("quoin", vx, vy, rest, 0.0, col, 1.0, hs[i] - rest - (0.3 if mat in (PLASTER, BRICK) else 0.0))


def _bake(v: np.ndarray, rows: list) -> np.ndarray:
    """One piece at every place in ``rows``, as vertices in the frame of a mesh standing at the map's origin."""
    r = np.asarray(rows, np.float32)
    k, n = len(r), len(v)
    out = np.empty((k, n, MESH.STRIDE), np.float32)
    out[:] = v[None]
    c, s = np.cos(r[:, 3])[:, None], np.sin(r[:, 3])[:, None]
    for a, scale in ((0, r[:, None, 4:7]), (3, 1.0 / np.maximum(r[:, None, 4:7], 1e-3))):
        p = v[None, :, a:a + 3] * scale
        if a:
            p = p / np.maximum(np.linalg.norm(p, axis=2, keepdims=True), 1e-6)
        mx = p[:, :, 0] * -s + p[:, :, 2] * c
        my = p[:, :, 0] * c + p[:, :, 2] * s
        if a == 0:
            mx, my = mx + r[:, 0:1], my + r[:, 1:2]
            out[:, :, 1] = p[:, :, 1] + r[:, 2:3]
        else:
            out[:, :, 4] = p[:, :, 1]
        out[:, :, a], out[:, :, a + 2] = my, mx  # a mesh's right is the map's y, its forward the map's x
    # the tint is for the piece's white and grey parts: bark, flowers and iron keep their own colours
    grey = (v[:, 6:9].max(axis=1) - v[:, 6:9].min(axis=1)) < 0.07 * np.maximum(v[:, 6:9].max(axis=1), 1e-3)
    out[:, grey, 6:9] *= r[:, None, 7:10]
    return out.reshape(-1, MESH.STRIDE)


def apply(md) -> tuple[list, str | None]:  # noqa: ANN001
    """(the map's instance rows without the kit markers, the name of its dressing mesh or None)."""
    rows = [r for r in md.props if r[20] < MARK - 0.5]
    if not ready():
        return rows, None
    name = "dress:" + md.key
    if MESH._cache.get(name) is not None:
        return rows, name
    out = _Out()
    for r in md.props:
        if r[20] >= MARK - 0.5:
            piece = PIECES[min(int(r[20] - MARK + 0.5), len(PIECES) - 1)]
            out.add(piece, r[0], r[2], r[1], _h(int(r[0] * 8), int(r[2] * 8)) * math.tau,
                    (r[16] * 255, r[17] * 255, r[18] * 255), r[19], r[19], r[19])
    dusk = float(md.sky.get("lit", 1.0 if md.sky.get("kind") == 1.0 else 0.0))  # (as the renderer's u_dusk)
    if md.key != "showroom":
        _walls(md, out, 0.1 + 0.48 * dusk)
        _corners(md, out)
    glass = _panes(0.1 + 0.8 * dusk)
    parts = [_bake(glass[p] if p in glass else MESH.load("env_" + p)["v"], rws) for p, rws in out.rows.items() if rws]
    if not parts:
        return rows, None
    v = np.concatenate(parts)
    if len(v) > MAX_TRIS * 3:  # (never yet: a map would have to be far bigger)
        log.warning("Vanguard dressing for %s cut from %d triangles", md.key, len(v) // 3)
        v = v[:MAX_TRIS * 3]
    MESH._cache[name] = {"v": np.ascontiguousarray(v), "piv": np.zeros((1, 3), np.float32), "name": name,
                         "count": {p: len(rws) for p, rws in out.rows.items() if rws}}
    return rows, name
