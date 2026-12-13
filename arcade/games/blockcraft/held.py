"""What a player holds, as solid 3D models, and the outline of the block looked at (numpy only; render.py draws them).

``item_mesh`` builds an item once and keeps it: a flat thing (a tool, a weapon, food, a bucket, a potion, a book, a
flower, a rail ...) is its own picture extruded, each opaque pixel a little block one pixel thick with sides where
its neighbour is empty; a block is a cube with its six pictures; a block of another shape (a torch, a fence, a
campfire, pebbles ...) is the faces the world draws it with. Vertices are ten floats: position (one unit a block,
the middle of the thing at nought), the picture's u and v and its layer in the atlas (-1: no picture, the colour
alone), how bright the face is, and a colour. ``outline_edges`` gives the edges of a block's own shape (a fence:
its post and arms; a pebble cluster: the low box round it), for the outline drawn with the depth test (render.py),
so that whatever hides a part of the block hides that part of its outline too."""

from __future__ import annotations

import math

import numpy as np

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import mesher as Ms

F32 = np.float32
VERT = 10  # floats a vertex
_CORNERS = np.array([(0, 0), (1, 0), (0, 1), (0, 1), (1, 0), (1, 1)], F32)  # two triangles a quad
_SHADE = {"+x": 0.6, "-x": 0.6, "+y": 1.0, "-y": 0.5, "+z": 0.8, "-z": 0.8}  # (as the boxes of the world)
_FLAT = {"+x": 0.62, "-x": 0.62, "+y": 0.82, "-y": 0.5, "+z": 1.0, "-z": 1.0}  # a picture made solid: its faces full
_meshes: dict = {}
_edges: dict = {}
SKIN, SLEEVE, STRIPE = (196, 150, 110), (255, 120, 20), (235, 235, 210)  # the bare arm (screens.py)


def _quads(O: np.ndarray, U: np.ndarray, V: np.ndarray, uv: np.ndarray, layer: np.ndarray, shade: np.ndarray,
           rgb: np.ndarray) -> np.ndarray:
    """Two triangles for each quad: corners O, O + U, O + V, O + U + V; ``uv`` the picture's (u0, v0, du, dv) as the
    world's faces give it (mesher.SHAPES), so a face looks in the hand as it does on the ground."""
    n = len(O)
    cu, cv = _CORNERS[:, 0], _CORNERS[:, 1]
    out = np.empty((n, 6, VERT), F32)
    out[:, :, 0:3] = O[:, None, :] + U[:, None, :] * cu[None, :, None] + V[:, None, :] * cv[None, :, None]
    out[:, :, 3] = uv[:, None, 0] + cu[None, :] * uv[:, None, 2]
    out[:, :, 4] = 1.0 - (uv[:, None, 1] + cv[None, :] * uv[:, None, 3])
    out[:, :, 5] = layer[:, None]
    out[:, :, 6] = shade[:, None]
    out[:, :, 7:10] = rgb[:, None, :]
    return out.reshape(-1, VERT)


def _faces(faces: list, layers: list, offset: float = -0.5) -> np.ndarray:
    """mesher-style faces (origin, U, V, uv, shade) with the picture each takes, moved so the block's middle is 0."""
    O = np.array([f[0] for f in faces], F32) + offset
    U = np.array([f[1] for f in faces], F32)
    V = np.array([f[2] for f in faces], F32)
    uv = np.array([f[3] for f in faces], F32)
    shade = np.array([f[4] for f in faces], F32)
    n = len(faces)
    return _quads(O, U, V, uv, np.array(layers, F32), shade, np.ones((n, 3), F32))


def _boxes(boxes: list) -> np.ndarray:
    """Plain coloured boxes ((x0, y0, z0), (x1, y1, z1), rgb): the arm."""
    out = []
    for lo, hi, rgb in boxes:
        (x0, y0, z0), (x1, y1, z1) = lo, hi
        dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
        faces = [((x1, y0, z1), (0, 0, -dz), (0, dy, 0), _SHADE["+x"]),
                 ((x0, y0, z0), (0, 0, dz), (0, dy, 0), _SHADE["-x"]),
                 ((x0, y1, z1), (dx, 0, 0), (0, 0, -dz), _SHADE["+y"]),
                 ((x0, y0, z0), (dx, 0, 0), (0, 0, dz), _SHADE["-y"]),
                 ((x0, y0, z1), (dx, 0, 0), (0, dy, 0), _SHADE["+z"]),
                 ((x1, y0, z0), (-dx, 0, 0), (0, dy, 0), _SHADE["-z"])]
        n = len(faces)
        out.append(_quads(np.array([f[0] for f in faces], F32), np.array([f[1] for f in faces], F32),
                          np.array([f[2] for f in faces], F32), np.zeros((n, 4), F32), np.full(n, -1.0, F32),
                          np.array([f[3] for f in faces], F32), np.tile(np.array(rgb, F32) / 255.0, (n, 1))))
    return np.concatenate(out)


def extrude(rgba: np.ndarray) -> np.ndarray:
    """A 16 x 16 picture as a solid: each opaque pixel a block 1/16 across and 1/16 thick (its front and back, and a
    side wherever the pixel next to it is empty), coloured as the pixel. x right, y up, the front toward +z."""
    a = rgba[..., 3] > 127
    rows, cols = np.nonzero(a)
    if not len(rows):
        return np.zeros((0, VERT), F32)
    t = 1 / 16
    x0 = (cols - 8).astype(F32) * t
    y1 = (8 - rows).astype(F32) * t
    rgb = rgba[rows, cols, :3].astype(F32) / 255.0
    pad = np.pad(a, 1)
    r1, c1 = rows + 1, cols + 1
    h = t / 2
    sides = (  # (which pixels have this face, origin, U, V, shade)
        (np.ones(len(rows), bool), lambda: np.stack([x0, y1 - t, np.full_like(x0, h)], 1), (t, 0, 0), (0, t, 0), "+z"),
        (np.ones(len(rows), bool), lambda: np.stack([x0 + t, y1 - t, np.full_like(x0, -h)], 1), (-t, 0, 0), (0, t, 0),
         "-z"),
        (~pad[r1, c1 + 1], lambda: np.stack([x0 + t, y1 - t, np.full_like(x0, h)], 1), (0, 0, -2 * h), (0, t, 0), "+x"),
        (~pad[r1, c1 - 1], lambda: np.stack([x0, y1 - t, np.full_like(x0, -h)], 1), (0, 0, 2 * h), (0, t, 0), "-x"),
        (~pad[r1 - 1, c1], lambda: np.stack([x0, y1, np.full_like(x0, h)], 1), (t, 0, 0), (0, 0, -2 * h), "+y"),
        (~pad[r1 + 1, c1], lambda: np.stack([x0, y1 - t, np.full_like(x0, -h)], 1), (t, 0, 0), (0, 0, 2 * h), "-y"),
    )
    out = []
    for sel, origin, u, v, face in sides:
        k = int(sel.sum())
        if not k:
            continue
        O = origin()[sel]
        out.append(_quads(O, np.tile(np.array(u, F32), (k, 1)), np.tile(np.array(v, F32), (k, 1)),
                          np.zeros((k, 4), F32), np.full(k, -1.0, F32), np.full(k, _FLAT[face], F32), rgb[sel]))
    return np.concatenate(out)


def _group(b: int) -> int:
    return int(Ms._PLANT_GROUP[b]) if B.KIND[b] == B.K_CROSS else -1


def _group_faces(g: int) -> list:
    return [Ms.SHAPES[int(s)] for s in Ms._GROUP_SHAPES[g]]


def _flat_group(g: int) -> bool:
    """A shape drawn flat (crossed planes, a picture on the ground or a wall, a rail on a slope): held as its
    picture, extruded."""
    if g == 0:
        return True
    faces = _group_faces(g)
    n = [np.cross(f[1], f[2]) for f in faces]
    n = [v / (np.linalg.norm(v) or 1.0) for v in n]
    return all(abs(abs(float(np.dot(n[0], v))) - 1.0) < 1e-3 for v in n)


def kind(item: int) -> str:
    """How a thing is held: "block" (a cube), "shape" (a block of its own shape) or "flat" (its picture extruded)."""
    if not B.is_block(item) or item == B.PEBBLES:  # (pebbles: a handful, held as their picture)
        return "flat"
    g = _group(item)
    if g < 0:
        return "block"
    return "flat" if _flat_group(g) else "shape"


def _potion_sprite(item: int, colour: tuple) -> np.ndarray:
    """A potion's bottle with its colour in it (as gui.item_glint lays it over the picture)."""
    s = B.item_sprite(item).astype(F32)
    fill = (s[..., 0] > 232) & (s[..., 1] > 232) & (s[..., 2] > 232) & (s[..., 3] > 127)
    s[fill, :3] = np.array(colour, F32) * (s[fill, :3] / 255.0)
    return s.astype(np.uint8)


def item_mesh(key) -> np.ndarray:  # noqa: ANN001 - an item, or ("potion", item, colour), or "arm"
    """The model of a held thing (built the first time, then kept)."""
    mesh = _meshes.get(key)
    if mesh is not None:
        return mesh
    if key == "arm":  # the bare arm, a sleeve at the shoulder with a light stripe round it
        mesh = _boxes([((-0.12, -0.12, -0.45), (0.12, 0.12, 0.45), SKIN),
                       ((-0.135, -0.135, -0.5), (0.135, 0.135, -0.22), SLEEVE),
                       ((-0.137, -0.137, -0.4), (0.137, 0.137, -0.36), STRIPE)])
    elif isinstance(key, tuple) and key[0] == "potion":
        mesh = extrude(_potion_sprite(key[1], key[2]))
    else:
        item = int(key)
        how = kind(item)
        if how == "flat":
            mesh = extrude(B.item_sprite(item))
        elif how == "block":
            b = item + 2 if item in (B.FURNACE, B.CHEST) else item  # (the way they face in the hand)
            mesh = _faces([Ms.SHAPES[k] for k in range(6)], [int(B.FACE_TEX[b, k]) for k in range(6)])
        else:
            g = _group(item)
            slots = Ms._GROUP_SLOTS[g]
            mesh = _faces(_group_faces(g), [int(B.FACE_TEX[item, s]) for s in slots])
    mesh = np.ascontiguousarray(mesh, F32)
    _meshes[key] = mesh
    return mesh


# --- how it is held ---------------------------------------------------------------------------------------------------

def model_key(item: int, damage: int = 0):  # noqa: ANN201 - an item, or ("potion", item, colour)
    """The model a held stack shows: its item's, or a potion's bottle in the colour of what is in it."""
    if item in (B.POTION, B.SPLASH_POTION) and damage:
        from app.arcade.games.blockcraft.brewing import colour_of

        return "potion", int(item), tuple(int(v) for v in colour_of(damage))
    return int(item)


def sheen(item: int, damage: int, t: float) -> float:
    """How strongly an enchanted thing shimmers now (0: not enchanted; as gui.item_glint)."""
    if item in (B.POTION, B.SPLASH_POTION) or not (int(damage) >> 16) & 0xFFFFFFFF:
        return 0.0
    if not (B.max_damage(item) or item == B.RUNE_BOOK):
        return 0.0
    return 0.32 + 0.14 * math.sin(t * 3.0)


def rotation(yaw: float, pitch: float, roll: float) -> np.ndarray:
    """Turn about y, then x, then z (degrees; the hand view's own, screens.py)."""
    a, b, c = (math.radians(v) for v in (yaw, pitch, roll))
    ry = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    rx = np.array([[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]])
    rz = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    return ry @ rx @ rz


def matrix(pos: tuple, R: np.ndarray, scale: float) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3] = R * scale
    m[:3, 3] = pos
    return m.astype(F32)


def _tool(item: int) -> bool:
    """Held by the end of its handle, pointing on: a tool, a weapon, a rod."""
    return B.tool_info(item) is not None or B.hoe_material(item) is not None or item in (
        B.STICK, B.FISHING_ROD, B.FLINT_STEEL, B.SHEARS)


def hand_model(item: int, damage: int, x: float, y: float, z: float, s1: float, s2: float,
               eat: float | None = None) -> tuple:
    """(model key, matrix into the camera's space: x right, y up, z ahead) for what the right hand holds, the hand
    at (x, y, z); ``s1``, ``s2``: how far through a swing; ``eat``: the bob of a bite (None: not eating). Nothing
    held: the bare arm. A tool or a flat thing slants up and away, the far end toward the middle of the view (its
    picture seen from the right); a bow stands upright; a block is a little cube turned to show two sides and its
    top; a block of its own shape is held the same, larger."""
    if not item:
        return "arm", matrix((x + 0.02, y - 0.12, z - 0.25), rotation(-22 - s2 * 20, -22 + s1 * 25, 0), 1.0)
    key, how = model_key(item, damage), kind(item)
    if how == "flat":
        if eat is not None:
            return key, matrix((x - 0.38, y + 0.18 - eat, z - 0.25), rotation(-120, 0, 10), 0.6)
        if item == B.BOW:
            return key, matrix((x - 0.02, y + 0.18, z), rotation(-100 + s2 * 10, s1 * 20, 0), 0.52)
        if item == B.SHIELD:
            return key, matrix((x - 0.06, y + 0.1, z + 0.05), rotation(-160 + s2 * 10, s1 * 20, 0), 0.62)
        if _tool(item):
            return key, matrix((x + 0.02, y + 0.13, z), rotation(-118 + s2 * 10, s1 * 25, 20 - s2 * 25), 0.52)
        return key, matrix((x + 0.02, y + 0.06, z), rotation(-118 + s2 * 10, s1 * 25, 20 - s2 * 25), 0.5)
    if how == "shape":
        return key, matrix((x - 0.04, y + 0.18, z + 0.15), rotation(45 + s2 * 15, -18 - s1 * 25, 0), 0.44)
    return key, matrix((x - 0.02, y + 0.14, z + 0.15), rotation(45 + s2 * 15, -18 - s1 * 25, 0), 0.29)


def world_model(item: int, at: tuple, yaw: float, origin: tuple, block: bool = False) -> np.ndarray:
    """The matrix of what a player (another, or oneself seen from behind) holds at ``at``, facing ``yaw`` degrees
    (the boxes' turn, render.py): a tool slants forward and up from the hand; a bow stands upright along the arm; a
    shield faces out to the side (``block``: in front); anything else stands half turned out."""
    def turn(deg: float) -> np.ndarray:
        a = math.radians(deg)
        return np.array([[math.cos(a), 0, -math.sin(a)], [0, 1, 0], [math.sin(a), 0, math.cos(a)]])

    a = math.radians(yaw)
    f = np.array([-math.sin(a), 0.0, math.cos(a)])
    pos = np.array(at, float) - np.array(origin, float)
    how = kind(item)
    if how != "flat":
        return matrix(pos, turn(yaw + 35.0), 0.4 if how == "block" else 0.5)
    if item == B.SHIELD:
        return matrix(pos, turn(yaw + (0.0 if block else 90.0)), 0.88)
    if item == B.BOW:
        return matrix(pos + f * 0.08, turn(yaw - 90.0 + 15.0), 0.7)
    if _tool(item):  # (the handle in the hand: the middle a little ahead of it, up and out; the tip out a little)
        out = np.array([math.cos(a), 0.0, math.sin(a)])
        return matrix(pos + f * 0.06 + out * 0.16 + np.array([0.0, 0.18, 0.0]), turn(yaw + 25.0), 0.68)
    return matrix(pos, turn(yaw + 35.0), 0.56)


# --- the outline -----------------------------------------------------------------------------------------------------

def _box_edges(lo: tuple, hi: tuple) -> list:
    out = []
    for i in range(8):
        for axis in range(3):
            j = i | (1 << axis)
            if j != i:
                a = tuple(hi[k] if i >> k & 1 else lo[k] for k in range(3))
                c = tuple(hi[k] if j >> k & 1 else lo[k] for k in range(3))
                out.append((a, c))
    return out


def outline_edges(b: int) -> np.ndarray:
    """The edges of block ``b``'s outline, (k, 2, 3) inside its block (0..1): a whole block's twelve, a thing on a
    wall its own box, a plant a box round it, a shaped block (a torch, a fence, a button, a door) the edges of the
    faces it is drawn with, each once (where two faces meet at an edge, and where an arm meets a post)."""
    out = _edges.get(b)
    if out is not None:
        return out
    if b in B.OUTLINE:
        edges = _box_edges(*B.OUTLINE[b])
    elif b in B.DUST_LEVELS:
        edges = _box_edges((0, 0, 0), (1, 0.07, 1))
    else:
        g = _group(b)
        if g < 0:
            edges = _box_edges((0, 0, 0), (1, 1, 1))
        elif g == 0:  # crossed planes: a box round the plant
            edges = _box_edges((0.2, 0, 0.2), (0.8, 0.8, 0.8))
        else:
            faces = _group_faces(g)
            square = all(sum(1 for c in (*f[1], *f[2]) if abs(c) > 1e-6) == 2 for f in faces)
            if not square:  # (a slope: the box round it)
                pts = np.array([np.add(f[0], c) for f in faces for c in ((0, 0, 0), f[1], f[2], np.add(f[1], f[2]))])
                edges = _box_edges(tuple(pts.min(0)), tuple(pts.max(0)))
            else:
                seen, edges = set(), []
                for o, u, v, _uv, _s in faces:
                    o, u, v = np.array(o, float), np.array(u, float), np.array(v, float)
                    for a, c in ((o, o + u), (o, o + v), (o + u, o + u + v), (o + v, o + u + v)):
                        k = tuple(sorted((tuple(np.round(a, 4)), tuple(np.round(c, 4)))))
                        if k not in seen and k[0] != k[1]:
                            seen.add(k)
                            edges.append(k)
    out = np.array(edges, F32).reshape(-1, 2, 3)
    _edges[b] = out
    return out


def outline_segments(b: int, pos: tuple, origin: tuple, e: float = 0.002) -> np.ndarray:
    """The outline of the block at ``pos`` in the renderer's coordinates (relative to ``origin``), (k, 2, 4): each
    corner set ``e`` out from the middle of the shape along every axis (off the faces it lies on); the fourth number
    of each end names a face that meets at the edge, +-(axis + 1) (its outward axis; 0: none)."""
    edges = outline_edges(b)
    mid = (edges.reshape(-1, 3).min(0) + edges.reshape(-1, 3).max(0)) / 2
    side = np.sign(np.round(edges - mid, 5))
    out = np.zeros((len(edges), 2, 4), F32)
    out[:, :, :3] = edges + side * e + np.array((pos[0] - origin[0], pos[1] - origin[1], pos[2] - origin[2]), F32)
    along = np.abs(edges[:, 1] - edges[:, 0]) > 1e-6  # (the axis the edge runs along)
    for k in range(len(edges)):
        across = [i for i in range(3) if not along[k, i]][:2]
        for j, i in enumerate(across):
            out[k, j, 3] = side[k, 0, i] * (i + 1)
    return out


__all__ = ["VERT", "extrude", "hand_model", "item_mesh", "kind", "matrix", "model_key", "outline_edges",
           "outline_segments", "rotation", "sheen", "world_model"]
