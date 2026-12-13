"""Light and geometry of BlockCraft chunks (numpy only: this also runs in the helper processes).

``light_volume`` floods sky light and block light (0..15) through a box of blocks; ``build_mesh`` turns one chunk of
it into the renderer's *face instances*: 16 bytes per visible block face (position, face shape, texture, and the
smooth light and ambient occlusion of its four corners). Faces between two solid blocks are never made."""

from __future__ import annotations

import numpy as np

from app.arcade.games.blockcraft import blocks as B

FACE_BYTES = 16
# --- face shapes: (origin, U edge, V edge, (u0, v0, du, dv) of the texture, shade) -----------------------------------
# faces 0..5 are a cube's (+x, -x, top, bottom, +z, -z), with U x V pointing out of the block
_t, _h, _l = 1 / 16, 10 / 16, 14 / 16
SHAPES = [
    ((1, 0, 1), (0, 0, -1), (0, 1, 0), (0, 0, 1, 1), 0.6),
    ((0, 0, 0), (0, 0, 1), (0, 1, 0), (0, 0, 1, 1), 0.6),
    ((0, 1, 1), (1, 0, 0), (0, 0, -1), (0, 0, 1, 1), 1.0),
    ((0, 0, 0), (1, 0, 0), (0, 0, 1), (0, 0, 1, 1), 0.5),
    ((0, 0, 1), (1, 0, 0), (0, 1, 0), (0, 0, 1, 1), 0.8),
    ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, 0, 1, 1), 0.8),
    # 6..9: the two crossed planes of a plant, each seen from both sides
    ((0.15, 0, 0.15), (0.7, 0, 0.7), (0, 1, 0), (0, 0, 1, 1), 0.95),
    ((0.85, 0, 0.85), (-0.7, 0, -0.7), (0, 1, 0), (1, 0, -1, 1), 0.95),
    ((0.15, 0, 0.85), (0.7, 0, -0.7), (0, 1, 0), (0, 0, 1, 1), 0.95),
    ((0.85, 0, 0.15), (-0.7, 0, 0.7), (0, 1, 0), (1, 0, -1, 1), 0.95),
    # 10..14: a torch (a 2 x 10 x 2 pixel post): +x, -x, +z, -z, top
    ((9 * _t, 0, 9 * _t), (0, 0, -2 * _t), (0, _h, 0), (7 * _t, 0, 2 * _t, _h), 1.0),
    ((7 * _t, 0, 7 * _t), (0, 0, 2 * _t), (0, _h, 0), (7 * _t, 0, 2 * _t, _h), 1.0),
    ((7 * _t, 0, 9 * _t), (2 * _t, 0, 0), (0, _h, 0), (7 * _t, 0, 2 * _t, _h), 1.0),
    ((9 * _t, 0, 7 * _t), (-2 * _t, 0, 0), (0, _h, 0), (7 * _t, 0, 2 * _t, _h), 1.0),
    ((7 * _t, _h, 9 * _t), (2 * _t, 0, 0), (0, 0, -2 * _t), (7 * _t, 8 * _t, 2 * _t, 2 * _t), 1.0),
    # 15: the surface of water (a little below the block's top); 16..19: its sides, as low
    ((0, _l, 1), (1, 0, 0), (0, 0, -1), (0, 0, 1, 1), 1.0),
    ((1, 0, 1), (0, 0, -1), (0, _l, 0), (0, 0, 1, _l), 0.6),
    ((0, 0, 0), (0, 0, 1), (0, _l, 0), (0, 0, 1, _l), 0.6),
    ((0, 0, 1), (1, 0, 0), (0, _l, 0), (0, 0, 1, _l), 0.8),
    ((1, 0, 0), (-1, 0, 0), (0, _l, 0), (0, 0, 1, _l), 0.8),
]
# 20..49: running water, 1/8 to 6/8 of a block deep: its surface and four sides for each depth
for _lv in range(1, 7):
    _d = _lv / 8
    SHAPES += [((0, _d, 1), (1, 0, 0), (0, 0, -1), (0, 0, 1, 1), 1.0),
               ((1, 0, 1), (0, 0, -1), (0, _d, 0), (0, 0, 1, _d), 0.6),
               ((0, 0, 0), (0, 0, 1), (0, _d, 0), (0, 0, 1, _d), 0.6),
               ((0, 0, 1), (1, 0, 0), (0, _d, 0), (0, 0, 1, _d), 0.8),
               ((1, 0, 0), (-1, 0, 0), (0, _d, 0), (0, 0, 1, _d), 0.8)]
# 50, 51: a leaf lying flat on water, seen from above and from below
SHAPES += [((0, -0.11, 1), (1, 0, 0), (0, 0, -1), (0, 0, 1, 1), 1.0),
           ((0, -0.11, 0), (1, 0, 0), (0, 0, 1), (0, 0, 1, 1), 0.6)]
# 52: signal dust, flat on the ground; 53..57: a button (a 6 x 2 x 6 pixel stud): +x, -x, top, +z, -z
_a, _b6, _s6, _h2 = 5 / 16, 11 / 16, 6 / 16, 2 / 16
SHAPES += [((0, 1 / 32, 1), (1, 0, 0), (0, 0, -1), (0, 0, 1, 1), 1.0),
           ((_b6, 0, _b6), (0, 0, -_s6), (0, _h2, 0), (_a, _a, _s6, _h2), 0.6),
           ((_a, 0, _a), (0, 0, _s6), (0, _h2, 0), (_a, _a, _s6, _h2), 0.6),
           ((_a, _h2, _b6), (_s6, 0, 0), (0, 0, -_s6), (_a, _a, _s6, _s6), 1.0),
           ((_a, 0, _b6), (_s6, 0, 0), (0, _h2, 0), (_a, _a, _s6, _h2), 0.8),
           ((_b6, 0, _a), (-_s6, 0, 0), (0, _h2, 0), (_a, _a, _s6, _h2), 0.8)]
# 58..77: a door leaf (3 pixels thick), five faces each (+x, -x, +z, -z, top): shut across the middle of its block
# along x, swung open against the block's west side, shut along z, swung open against its north side
DOOR_SHAPE0 = len(SHAPES)
for _x0, _x1, _z0, _z1 in ((0, 1, 6.5 / 16, 9.5 / 16), (0, 3 / 16, 0, 1), (6.5 / 16, 9.5 / 16, 0, 1),
                           (0, 1, 0, 3 / 16)):
    _dx, _dz = _x1 - _x0, _z1 - _z0
    SHAPES += [((_x1, 0, _z1), (0, 0, -_dz), (0, 1, 0), (0, 0, _dz, 1), 0.6),
               ((_x0, 0, _z0), (0, 0, _dz), (0, 1, 0), (0, 0, _dz, 1), 0.6),
               ((_x0, 0, _z1), (_dx, 0, 0), (0, 1, 0), (0, 0, _dx, 1), 0.8),
               ((_x1, 0, _z0), (-_dx, 0, 0), (0, 1, 0), (0, 0, _dx, 1), 0.8),
               ((_x0, 1, _z1), (_dx, 0, 0), (0, 0, -_dz), (0, 0, _dx, _dz), 1.0)]
F_FLIP, F_ANIM, F_WAVE, F_GLOW = 1, 2, 4, 8  # flag bits of a face
F_TINT = 128  # (stage 4) grass, ferns and leaves take their biome's green (render.py)
F_FLOW, F_FLUID, F_SLOW = 16, 32, 64  # ... a fluid's: it runs (its picture moves), its corners stand at the fluid's
# heights (render.py), it is lava (that moves more slowly)


def _box_faces(lo: tuple, hi: tuple, skip: tuple = ()) -> list:
    """The six faces (a cube's order: +x, -x, top, bottom, +z, -z) of a box inside a block, but for ``skip``."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    faces = [((x1, y0, z1), (0, 0, -dz), (0, dy, 0), (0, 0, dz, dy), 0.6),
             ((x0, y0, z0), (0, 0, dz), (0, dy, 0), (0, 0, dz, dy), 0.6),
             ((x0, y1, z1), (dx, 0, 0), (0, 0, -dz), (0, 0, dx, dz), 1.0),
             ((x0, y0, z0), (dx, 0, 0), (0, 0, dz), (0, 0, dx, dz), 0.5),
             ((x0, y0, z1), (dx, 0, 0), (0, dy, 0), (0, 0, dx, dy), 0.8),
             ((x1, y0, z0), (-dx, 0, 0), (0, dy, 0), (0, 0, dx, dy), 0.8)]
    return [f for k, f in enumerate(faces) if k not in skip]


# a pressure plate (a 14 x 1 x 14 pixel slab): +x, -x, top, +z, -z
PLATE_SHAPE0 = len(SHAPES)
SHAPES += _box_faces((1 / 16, 0, 1 / 16), (15 / 16, 1 / 16, 15 / 16), skip=(3,))
# a repeater (a slab two pixels high) for each way its signal runs (+x, -x, +z, -z): its top, turned so that the
# top of its picture is at the end the signal leaves by, then its four sides
REPEATER_SHAPE0 = len(SHAPES)
for _vx, _vz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
    _ux, _uz = -_vz, _vx
    SHAPES += [((0.5 - _ux / 2 - _vx / 2, 2 / 16, 0.5 - _uz / 2 - _vz / 2), (_ux, 0, _uz), (_vx, 0, _vz), (0, 0, 1, 1), 1.0)]
    SHAPES += _box_faces((0, 0, 0), (1, 2 / 16, 1), skip=(2, 3))
# the arm of a piston for each way it faces (blocks.FACING): a plate at its far end (six faces), the shaft to it (four)
HEAD_SHAPE0 = len(SHAPES)
HEAD_SLOTS = []  # which of the block's six pictures each of those faces takes: the plate's two flat sides its "top"
for _d in B.FACING:
    _ax = next(k for k in range(3) if _d[k])
    _lo, _hi = [0.0, 0.0, 0.0], [1.0, 1.0, 1.0]
    _lo[_ax], _hi[_ax] = (12 / 16, 1.0) if _d[_ax] > 0 else (0.0, 4 / 16)
    SHAPES += _box_faces(tuple(_lo), tuple(_hi))
    _ends = {0: (0, 1), 1: (2, 3), 2: (4, 5)}[_ax]  # the faces across the axis
    HEAD_SLOTS += [2 if k in _ends else 4 for k in range(6)]
    _lo, _hi = [6 / 16] * 3, [10 / 16] * 3
    _lo[_ax], _hi[_ax] = (0.0, 12 / 16) if _d[_ax] > 0 else (4 / 16, 1.0)
    SHAPES += _box_faces(tuple(_lo), tuple(_hi), skip=_ends)
    HEAD_SLOTS += [4] * 4
# the pane of a portal, seen from both sides: along x, along z
PORTAL_SHAPE0 = len(SHAPES)
SHAPES += [((0, 0, 0.5), (1, 0, 0), (0, 1, 0), (0, 0, 1, 1), 1.0), ((1, 0, 0.5), (-1, 0, 0), (0, 1, 0), (0, 0, 1, 1), 1.0),
           ((0.5, 0, 1), (0, 0, -1), (0, 1, 0), (0, 0, 1, 1), 1.0), ((0.5, 0, 0), (0, 0, 1), (0, 1, 0), (0, 0, 1, 1), 1.0)]
assert len(SHAPES) < 256

DIRS = ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1), (0, 1, 0), (0, -1, 0))  # (dx, dz, dy) the faces 0..5 look
_KU, _KV, _KD = np.array([1, 7, 1, 7]), np.array([3, 3, 5, 5]), np.array([0, 6, 2, 8])  # patch cells beside a corner
# a fluid's faces (water, lava) are a cube's, but its top corners stand as high as the fluid there: each the weighted
# mean of the (up to) four blocks around it, so the surface slopes smoothly from a source to the end of its run. The
# four heights ride in the face's ao byte and the high byte of its picture (render.py raises the corners)
_FL_OF = B.FLUID_OF.copy()  # -1 none, 0 water (a water plant too), 1 lava
_FL_HIGH = B.AMOUNT.astype(np.float32) / 9  # how high a fluid block stands with nothing over it (a source: 8/9)
_FL_FACES = B.FLUID | B.LAVAS  # the blocks that show a fluid's faces (a water plant shows its own)
_OFF3 = np.array([-1, 0, 1])
_CORNERS = ((0, 0), (1, 0), (0, 1), (1, 1))  # (x0, z0), (x1, z0), (x0, z1), (x1, z1): their 2 x 2 blocks
assert int(B.FACE_TEX[_FL_FACES].max()) < 256  # (the picture's high byte holds heights)

OPAQUE = B.OPAQUE.copy()
OPAQUE[B.BORDER] = True
OPAQUE[B.LAVAS] = False  # (lava hides what is beside it only where more lava stands over it: build_mesh)
LIGHT_OPAQUE = B.OPAQUE.copy()
LIGHT_OPAQUE[B.LAVAS] = True
LIGHT_OPAQUE[B.BORDER] = True
_HOLDS = B.SOLID | OPAQUE  # what no fluid gets into: no part of the mean at a corner
CUBE = (B.KIND == B.K_OPAQUE) | (B.KIND == B.K_CUTOUT) | (B.KIND == B.K_WATER)
CUBE[B.BORDER] = False
SELF_CULL = np.zeros(B.NB, bool)  # no faces between two of the same block
SELF_CULL[[B.GLASS, B.ICE, B.PACKED_ICE, *B.DENSE_LEAVES]] = True
_OCC16 = (OPAQUE.astype(np.uint16) << 8)
_OCC16[B.BORDER] = 0
_FLAGS = np.zeros(B.NB, np.uint8)
_FLAGS[list(B.GLOWING)] = F_GLOW
_FLAGS[B.GLOWSTONE] |= F_GLOW
_FLAGS[B.FLUID] = F_ANIM | F_FLUID
_FLAGS[B.LAVAS] = F_ANIM | F_GLOW | F_FLUID | F_SLOW
_FLAGS[_FL_FACES & (B.AMOUNT < 8)] |= F_FLOW
_TINT_FACE = np.zeros((B.NB, 6), np.uint8)  # (stage 4) the faces that take the biome's green: grass on top, leaves
_TINT_FACE[B.GRASS, 2] = F_TINT
_TINT_FACE[[B.OAK_LEAVES, B.BIRCH_LEAVES, B.SPRUCE_LEAVES, B.ACACIA_LEAVES, B.KAPOK_LEAVES, B.MANGROVE_LEAVES,
            *(b for b in B.LEAVES[-2:])], :] = F_TINT
_COST = (B.LIGHT_ATT.astype(np.int16) + 1)
_PLANT_SHAPES = np.array([6, 7, 8, 9], np.uint8)
_TORCH_SHAPES = np.array([10, 11, 12, 13, 14], np.uint8)
_FLAT_SHAPES = np.array([50, 51], np.uint8)
_PLANT_FLAGS = np.full(B.NB, F_WAVE, np.uint8)  # plants sway, but for the stiff ones; some glow
_PLANT_FLAGS[list(B.STIFF)] = 0
_PLANT_FLAGS[list(B.GLOW_PLANTS)] |= F_GLOW
_PLANT_FLAGS[B.TORCH] = F_GLOW
_PLANT_GROUP = np.zeros(B.NB, np.uint8)  # 0 crossed planes, 1 a torch, 2 flat on water, 3 dust, 4 a button, 5..8 doors
_PLANT_GROUP[B.TORCH] = 1
_PLANT_GROUP[list(B.FLAT)] = 2
_PLANT_GROUP[list(B.DUST_LEVELS)] = 3
_PLANT_GROUP[[B.BUTTON, B.BUTTON_ON]] = 4
for _i, _b in enumerate((*B.DOORS, *B.IRON_DOORS)):  # (axis * 4 + open * 2 + top) -> the leaf: axis * 2 + open
    _PLANT_GROUP[_b] = 5 + ((_i & 7) >> 1)
_GROUP_SHAPES = (_PLANT_SHAPES, _TORCH_SHAPES, _FLAT_SHAPES, np.array([52], np.uint8),
                 np.arange(53, 58, dtype=np.uint8),
                 *(np.arange(DOOR_SHAPE0 + 5 * _k, DOOR_SHAPE0 + 5 * _k + 5, dtype=np.uint8) for _k in range(4)))
# 9 a pressure plate, 10..13 repeaters, 14..19 the arms of pistons, 20 and 21 portals (and a signal torch is a torch)
_PLANT_GROUP[[B.SIGNAL_TORCH, B.SIGNAL_TORCH_OFF]] = 1
_PLANT_GROUP[list(B.PLATES)] = 9
for _i, _b in enumerate(B.REPEATERS):
    _PLANT_GROUP[_b] = 10 + (_i & 3)
for _i, _b in enumerate(B.PISTON_HEADS):
    _PLANT_GROUP[_b] = 14 + _i
for _i, _b in enumerate(B.PORTALS):
    _PLANT_GROUP[_b] = 20 + (_i & 1)
    _PLANT_FLAGS[_b] = F_ANIM | F_GLOW
_GROUP_SHAPES += (np.arange(PLATE_SHAPE0, PLATE_SHAPE0 + 5, dtype=np.uint8),
                  *(np.arange(REPEATER_SHAPE0 + 5 * _k, REPEATER_SHAPE0 + 5 * _k + 5, dtype=np.uint8) for _k in range(4)),
                  *(np.arange(HEAD_SHAPE0 + 10 * _k, HEAD_SHAPE0 + 10 * _k + 10, dtype=np.uint8) for _k in range(6)),
                  np.arange(PORTAL_SHAPE0, PORTAL_SHAPE0 + 2, dtype=np.uint8),
                  np.arange(PORTAL_SHAPE0 + 2, PORTAL_SHAPE0 + 4, dtype=np.uint8))
# which of a block's six pictures each face of a group takes (the south one, but for the arms of pistons)
_GROUP_SLOTS = [np.full(len(_s), 4, np.intp) for _s in _GROUP_SHAPES]
for _k in range(6):
    _GROUP_SLOTS[14 + _k] = np.array(HEAD_SLOTS[10 * _k:10 * _k + 10], np.intp)
# the thin things of the second page (blocks2.py): each kind brings its own list of faces
_seen = {}
_named = {}
for _name, _faces in B.SHAPES2.items():
    _ids = []
    for _f in _faces:
        if _f not in _seen:
            _seen[_f] = len(SHAPES)
            SHAPES.append(_f)
        _ids.append(_seen[_f])
    _named[_name] = len(_GROUP_SHAPES)
    _GROUP_SHAPES += (np.array(_ids, np.uint16),)  # (past 255: the ninth bit rides in the top bit of y)
    _GROUP_SLOTS.append(np.array(B.SLOTS2.get(_name, [4] * len(_ids)), np.intp))
for _b, _name in B.THIN2.items():
    _PLANT_GROUP[_b] = _named[_name]
_PEBBLE_GROUPS = np.array([_named[f"pebbles{_k}"] for _k in range(4)], np.uint8)  # (blocks4.py: four heaps)
_PLANT_FLAGS[list(B.ANIMATED2)] = F_ANIM | F_GLOW
_PLANT_FLAGS[[B.TALL_GRASS, B.FERN, B.VINE]] |= F_TINT
assert len(SHAPES) < 512 and len(_GROUP_SHAPES) < 256  # (a shape's number: a byte, and the top bit of y's byte)


# --- light -----------------------------------------------------------------------------------------------------------

def sky_columns(blk: np.ndarray) -> np.ndarray:
    """Sunlight straight down each column (last axis is y, up): 15 until the first opaque block, less through
    leaves and water."""
    op = LIGHT_OPAQUE[blk][..., ::-1]
    blocked = np.logical_or.accumulate(op, axis=-1)[..., ::-1]
    att = np.cumsum(B.LIGHT_ATT[blk][..., ::-1], axis=-1, dtype=np.int16)[..., ::-1]
    return np.where(blocked, 0, np.clip(15 - att, 0, 15)).astype(np.uint8)


def _flood(light: np.ndarray, trans: np.ndarray, cost: np.ndarray) -> None:
    """Spread light through a padded volume in place: a voxel gets its brightest neighbour's light minus its own
    cost. Level by level from the brightest, so every voxel is written once with its final value."""
    front = np.flatnonzero(light.reshape(-1) > 1)
    if not front.size:
        return
    if front.size * 8 > light.size:  # much of it is lit (the sky): only what has light to give is a source
        L16 = light.astype(np.int16)
        want = np.where(trans, L16 + cost, 127)  # a neighbour brighter than this has light to give
        need = np.zeros(light.shape, bool)
        for axis in range(3):
            lo = [slice(None)] * 3
            hi = [slice(None)] * 3
            lo[axis], hi[axis] = slice(1, None), slice(None, -1)
            lo, hi = tuple(lo), tuple(hi)
            need[lo] |= L16[lo] > want[hi]
            need[hi] |= L16[hi] > want[lo]
        front = np.flatnonzero(need)
        if not front.size:
            return
    sx, sz = light.shape[1] * light.shape[2], light.shape[2]
    offs = (sx, -sx, sz, -sz, 1, -1)
    flat, tflat, cflat = light.reshape(-1), trans.reshape(-1), cost.reshape(-1)
    lv = flat[front]
    buckets: list[list[np.ndarray]] = [[] for _ in range(16)]
    for level in range(2, 16):
        sel = front[lv == level]
        if sel.size:
            buckets[level].append(sel)
    for level in range(15, 1, -1):
        parts = buckets[level]
        if not parts:
            continue
        src = parts[0] if len(parts) == 1 else np.concatenate(parts)
        src = src[flat[src] == level]
        if not src.size:
            continue
        for off in offs:
            nb = src + off
            new = level - cflat[nb]
            ok = tflat[nb] & (flat[nb] < new)
            if not ok.any():
                continue
            nb, new = nb[ok], new[ok]
            flat[nb] = new
            lo_, hi_ = int(new.min()), int(new.max())
            if lo_ == hi_:
                if lo_ > 1:
                    buckets[lo_].append(nb)
            else:
                for v in range(max(lo_, 2), hi_ + 1):
                    sel = nb[new == v]
                    if sel.size:
                        buckets[v].append(sel)


def light_volume(blk: np.ndarray, sky0: np.ndarray | None = None, bl0: np.ndarray | None = None,
                 sky_too: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """(sky light, block light) of a box of blocks indexed [x, z, y] (the top of the box is open sky).

    With ``sky0`` / ``bl0`` (the light the box had), the outer ring of columns keeps that light and feeds it in:
    for relighting the middle of a box after a block changed there. Without ``sky_too`` the sky light is ``sky0``
    as it was (only glows changed)."""
    X, Z, Y = blk.shape
    shape = (X + 2, Z + 2, Y + 2)
    inner = (slice(1, X + 1), slice(1, Z + 1), slice(1, Y + 1))
    trans = np.zeros(shape, bool)
    trans[inner] = ~LIGHT_OPAQUE[blk]
    cost = np.ones(shape, np.int16)
    cost[inner] = _COST[blk]
    sky = np.zeros(shape, np.uint8)
    if sky_too or sky0 is None:
        sky[inner] = sky_columns(blk)
    else:
        sky[inner] = sky0
    emit = B.EMIT[blk]
    has_block_light = bool(emit.any()) or (bl0 is not None and bool(bl0.any()))
    bl = np.zeros(shape, np.uint8)
    if has_block_light:
        bl[inner] = emit
    if sky0 is not None:
        ring = np.zeros((X, Z), bool)
        ring[[0, -1], :] = True
        ring[:, [0, -1]] = True
        sky[inner][ring] = sky0[ring]
        if has_block_light and bl0 is not None:
            bl[inner][ring] = bl0[ring]
        trans[inner][ring] = False  # the ring gives light and takes none
    if sky_too or sky0 is None:
        _flood(sky, trans, cost)
    if has_block_light:
        _flood(bl, trans, cost)
    return sky[inner], bl[inner]


# --- geometry --------------------------------------------------------------------------------------------------------

def _fluid_corners(P: np.ndarray, xs: np.ndarray, zs: np.ndarray, ys: np.ndarray, kinds: np.ndarray,
                   ) -> tuple[np.ndarray, np.ndarray]:
    """How high the four top corners of fluid blocks stand (0..15: 15 the whole block), two to a byte:
    (x0 z0 | x1 z0 << 4, x0 z1 | x1 z1 << 4). A block with the same fluid over it is whole, and so is a source under
    a block; a whole block makes its corners whole; else a corner takes the mean of the fluid around it (the fuller
    ten times over), with an open cell beside it as nought and a solid one left out."""
    X = (xs + 1)[:, None, None] + _OFF3[None, :, None]
    Z = (zs + 1)[:, None, None] + _OFF3[None, None, :]
    Yv = (ys + 1)[:, None, None]
    ids, up = P[X, Z, Yv], P[X, Z, Yv + 1]
    k = kinds[:, None, None]
    same = _FL_OF[ids] == k
    h = np.where(same, _FL_HIGH[ids], np.where(_HOLDS[ids], -1.0, 0.0))
    h = np.where(same & ((_FL_OF[up] == k) | ((B.AMOUNT[ids] == 8) & OPAQUE[up])), 1.0, h)
    q = []
    for a, c in _CORNERS:
        win = h[:, a:a + 2, c:c + 2].reshape(-1, 4)
        w = np.where(win >= 0.8, 10.0, np.where(win >= 0.0, 1.0, 0.0))
        mean = (np.maximum(win, 0.0) * w).sum(1) / np.maximum(w.sum(1), 1.0)
        q.append(np.rint(np.where((win >= 1.0).any(1), 1.0, mean) * 15).astype(np.uint8))
    return q[0] | (q[1] << 4), q[2] | (q[3] << 4)


def build_mesh(blk: np.ndarray, sky: np.ndarray, bl: np.ndarray, x0: int, z0: int, smooth: bool = True,
               ) -> tuple[bytes, bytes]:
    """The face instances of the chunk at [x0:x0+16, z0:z0+16] of a box of blocks (which reaches at least one
    block further on every side): (everything solid, the water)."""
    Y = blk.shape[2]
    SY = Y + 2
    P = np.zeros((18, 18, SY), np.uint16)
    P[:, :, 1:Y + 1] = blk[x0 - 1:x0 + 17, z0 - 1:z0 + 17]
    P[:, :, 0] = B.BEDROCK
    packed = np.zeros((18, 18, SY), np.uint16)
    packed[:, :, 1:Y + 1] = sky[x0 - 1:x0 + 17, z0 - 1:z0 + 17] | (bl[x0 - 1:x0 + 17, z0 - 1:z0 + 17].astype(np.uint16)
                                                                 << 4)
    packed[:, :, Y + 1] = 15
    packed |= _OCC16[P]
    C = P[1:17, 1:17, 1:Y + 1]
    fluid = _FL_FACES[C]
    cube = CUBE[C] & ~fluid
    self_cull = SELF_CULL[C]
    kind = _FL_OF[P]
    kC = kind[1:17, 1:17, 1:Y + 1]
    occ = OPAQUE[P]
    lava = kind == 1
    if lava.any():  # lava under more lava fills its block: it hides what is beside it
        occ = occ.copy()
        occ[:, :, :-1] |= lava[:, :, :-1] & lava[:, :, 1:]
    vis = np.empty((6, 16, 16, Y), bool)
    for d, (dx, dz, dy) in enumerate(DIRS):
        box = (slice(1 + dx, 17 + dx), slice(1 + dz, 17 + dz), slice(1 + dy, Y + 1 + dy))
        N = P[box]
        open_ = ~occ[box]
        # a fluid shows a face wherever none of the same fluid follows (its surface runs on across its neighbours)
        vis[d] = (cube & open_ & ~(self_cull & (N == C))) | (fluid & open_ & (kind[box] != kC))
    face, xs, zs, ys = np.nonzero(vis)
    SX = 18 * SY
    pflat = packed.reshape(-1)
    n = len(face)
    out = np.zeros((n, FACE_BYTES), np.uint8)
    b = C[xs, zs, ys]
    if n:
        step = np.array([SX, -SX, 1, -1, SY, -SY], np.int64)  # to the voxel each face looks into
        u_step = np.array([-SY, SY, SX, SX, SX, -SX], np.int64)
        v_step = np.array([1, 1, -SY, SY, 1, 1], np.int64)
        ci = (xs + 1) * SX + (zs + 1) * SY + (ys + 1)
        ni = ci + step[face]
        du = np.array([-1, -1, -1, 0, 0, 0, 1, 1, 1], np.int64)
        dv = np.array([-1, 0, 1, -1, 0, 1, -1, 0, 1], np.int64)
        patch = u_step[face][:, None] * du[None, :] + v_step[face][:, None] * dv[None, :]
        pp = pflat[ni[:, None] + patch]  # (n, 9) light words around every face
        s9 = (pp & 15).astype(np.uint16)
        b9 = ((pp >> 4) & 15).astype(np.uint16)
        if smooth:
            occ = (pp >> 8).astype(bool)
            ou, ov, od = occ[:, _KU], occ[:, _KV], occ[:, _KD]
            ao = np.where(ou & ov, 0, 3 - (ou.astype(np.uint8) + ov + od)).astype(np.uint8)
            blocked = od | (ou & ov)

            def corners(L: np.ndarray) -> np.ndarray:
                c = L[:, 4:5]
                total = c + np.where(ou, c, L[:, _KU]) + np.where(ov, c, L[:, _KV]) + np.where(blocked, c, L[:, _KD])
                return (total * 17 + 2) // 4

            cs, cb = corners(s9), corners(b9)
            m = ao.astype(np.uint16) * 24 + np.maximum(cs, cb)
            flip = (m[:, 0] + m[:, 3]) > (m[:, 1] + m[:, 2])
        else:
            cs = np.repeat(s9[:, 4:5] * 17, 4, 1)
            cb = np.repeat(b9[:, 4:5] * 17, 4, 1)
            ao = np.full((n, 4), 3, np.uint8)
            flip = np.zeros(n, bool)
        shape = face.astype(np.uint8)
        water = B.FLUID[b]
        out[:, 0], out[:, 1], out[:, 2], out[:, 3] = xs, ys, zs, shape
        tex = B.FACE_TEX[b, face]
        out[:, 4], out[:, 7] = tex & 255, tex >> 8  # (the picture's number: 16 bits)
        out[:, 5] = _FLAGS[b] | flip | _TINT_FACE[b, face]
        out[:, 6] = ao[:, 0] | (ao[:, 1] << 2) | (ao[:, 2] << 4) | (ao[:, 3] << 6)
        fl = _FL_FACES[b]
        if fl.any():  # a fluid's faces carry the heights of its corners in place of ao and a high picture byte
            out[fl, 6], out[fl, 7] = _fluid_corners(P, xs[fl], zs[fl], ys[fl], _FL_OF[b[fl]])
        out[:, 8:12] = cs
        out[:, 12:16] = cb
        solid, wet = out[~water], out[water]
    else:
        solid, wet = out, out
    # plants and torches
    kind = B.KIND[C]
    px, pz, py = np.nonzero(kind == B.K_CROSS)
    if len(px):
        pb = C[px, pz, py]
        w = pflat[(px + 1) * SX + (pz + 1) * SY + (py + 1)]
        ls = ((w & 15) * 17).astype(np.uint8)
        lb = (((w >> 4) & 15) * 17).astype(np.uint8)
        parts = [solid]
        group = _PLANT_GROUP[pb]
        peb = pb == B.PEBBLES
        if peb.any():  # pebbles: one of four heaps, picked by where they lie (the same heap there every time)
            qx, qz, qy = (v[peb].astype(np.int64) for v in (px, pz, py))
            group[peb] = _PEBBLE_GROUPS[(qx * 5 + qz * 11 + qy * 3 + ((qx ^ qz) >> 1)) & 3]
        simple = not group.any()  # (nearly always: nothing but plants)
        for g in ((0,) if simple else np.flatnonzero(np.bincount(group)).tolist()):  # (the groups it has)
            shapes = _GROUP_SHAPES[g]
            sel = group == g
            k = int(sel.sum())
            if not k:
                continue
            m = len(shapes)
            rec = np.zeros((k, m, FACE_BYTES), np.uint8)
            rec[:, :, 0], rec[:, :, 2] = px[sel][:, None], pz[sel][:, None]
            rec[:, :, 1] = py[sel][:, None] | ((shapes >> 8) << 7).astype(np.uint8)[None, :]  # (y < 128)
            rec[:, :, 3] = (shapes & 255).astype(np.uint8)[None, :]
            tex = B.FACE_TEX[pb[sel]][:, _GROUP_SLOTS[g]]
            rec[:, :, 4], rec[:, :, 7] = tex & 255, tex >> 8
            rec[:, :, 5] = _PLANT_FLAGS[pb[sel]][:, None]
            rec[:, :, 6] = 255
            rec[:, :, 8:12] = ls[sel][:, None, None]
            rec[:, :, 12:16] = lb[sel][:, None, None]
            parts.append(rec.reshape(-1, FACE_BYTES))
        solid = np.concatenate(parts)
    return solid.tobytes(), wet.tobytes()


def light_and_mesh(vol: np.ndarray, smooth: bool = True) -> tuple[np.ndarray, np.ndarray | None, bytes, bytes]:
    """A helper's whole job for one chunk: ``vol`` is the 3 x 3 chunks around it (48, 48, Y). Gives the chunk's sky
    light and block light (None when there is none) and its two meshes."""
    sky, bl = light_volume(vol)
    solid, wet = build_mesh(vol, sky, bl, 16, 16, smooth)
    csky = np.ascontiguousarray(sky[16:32, 16:32])
    cbl = np.ascontiguousarray(bl[16:32, 16:32])
    return csky, (cbl if cbl.any() else None), solid, wet
