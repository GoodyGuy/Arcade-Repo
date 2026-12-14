"""The third page of blocks: what the villages are built of (stage 2), and what hangs on a wall. Added to blocks.py
as it finishes loading.

* **Trodden Path**: packed earth the settlers walk; the ways between the houses.
* **Thatch**: bundled straw for roofs (plains, savanna, jungle).
* **Adobe**: sun-dried bricks of clay and straw (the dry lands).
* **Daub Wall**: woven sticks pressed with clay, between timbers (the old hamlets of the hills and the north).

A torch, a signal torch, a lever and a button set against the side of a block hang on that side (four numbers each, the
wall at -x, +x, -z, +z, as the ladders): the torch leans out from the wall with its foot on it, the lever and the
button sit flat on it. ``ATTACH`` says, for everything that stands or hangs on another block, which way that block is:
when it goes (broken, blown up, or moved by a piston) what it held drops as an item.

Machines: the **Dispenser** (six ways; what it holds it uses: shoots arrows, throws splash potions, pours and takes up
water and lava, strikes fire, sets boats and carts down, dresses whoever stands before it in armour); the
**Comparator** (four ways, compare or subtract, lit or not: what a box behind it holds, or the signal behind it, set
against the signals at its sides); the **Iron Door** (eight states as the wooden one; only a signal opens it); the
**Trapdoor** and the **Iron Trapdoor** (a hatch at the top or the foot of its block, hinged on one of four sides, shut
or open).

For brewing (from the Deep): **Cinder Soil**, the dark ash where the Deep's wart grows; **Deepwart**, that wart (four
ages; planted only on cinder soil); **Glow Dust** from broken glowstone; a **Spider Eye** from spiders, and the
**Spoiled Eye** made of it with sugar and a brown mushroom."""

from __future__ import annotations

import numpy as np

BLOCKS = dict(TRODDEN_PATH=656, THATCH=657, ADOBE=658, DAUB=659)  # (after the eight states of the powered slope)
NAMES = {"TRODDEN_PATH": "Trodden Path", "THATCH": "Thatch", "ADOBE": "Adobe", "DAUB": "Daub Wall"}
_WHOLE = {"TRODDEN_PATH": (0.6, 2, 0, "gravel"), "THATCH": (0.5, 0, 0, "grass"), "ADOBE": (1.2, 0, 1, "stone"),
          "DAUB": (1.0, 1, 0, "wood")}


def _hexc(c: str) -> np.ndarray:
    return np.array([int(c[k:k + 2], 16) for k in (0, 2, 4)], np.uint8)


def _textures(B) -> dict:  # noqa: ANN001
    T: dict[str, np.ndarray] = {}
    R = np.random.default_rng
    # the path: packed earth, lighter where feet go, a few small stones
    top = B._pick(R(9101), ["9a7a52", "8a6c48", "a8885c", "7c603e"], [5, 4, 3, 2])
    rng = R(9102)
    for _ in range(9):
        y, x = int(rng.integers(0, 16)), int(rng.integers(0, 16))
        top[y, x] = _hexc("8c8c86") if rng.random() < 0.6 else _hexc("6a6a64")
    T["trodden_path_top"] = B._rgba(top)
    side = B._pick(R(9103), ["866043", "966c4a", "79553a", "593d29"], [34, 26, 26, 7])
    side[:3] = top[:3]
    T["trodden_path_side"] = B._rgba(side)
    # thatch: straw laid in rows, darker in the gaps between them
    th = B._pick(R(9104), ["d8b45a", "c8a048", "e4c46c", "b08a38"], [4, 4, 2, 2])
    rows = np.arange(16)[:, None] % 4 == 3
    th[np.broadcast_to(rows, (16, 16))] = (th[np.broadcast_to(rows, (16, 16))] * 0.68).astype(np.uint8)
    rng = R(9105)
    for _ in range(14):  # loose stalks
        y, x = int(rng.integers(0, 16)), int(rng.integers(0, 15))
        th[y, x:x + 2] = _hexc("f0d488")
    T["thatch"] = B._rgba(th)
    # adobe: warm clay bricks, long and low, with pale mortar
    ad = B._pick(R(9106), ["c89064", "b88058", "d49c70", "a87250"], [4, 4, 2, 2])
    ad[::4] = _hexc("e0c8a4")
    for k in range(4):
        off = 0 if k % 2 == 0 else 4
        for x in range(off, 16, 8):
            ad[k * 4:k * 4 + 4, x] = _hexc("e0c8a4")
    T["adobe"] = B._rgba(ad)
    # daub: pale clay, the dark timbers round it and across it
    db = B._pick(R(9107), ["e2d8bc", "d6caa8", "ece4cc", "c8bc98"], [4, 4, 2, 1])
    timber = B._pick(R(9108), ["5a4026", "4a3420", "6a4c2e"], [3, 2, 2])
    frame = np.zeros((16, 16), bool)
    frame[:2], frame[14:], frame[:, :2], frame[:, 14:] = True, True, True, True
    for k in range(16):
        frame[k, max(0, min(15, k)):max(0, min(16, k + 2))] = True  # a brace corner to corner
    db[frame] = timber[frame]
    T["daub"] = B._rgba(db)
    # cinder soil: soot-dark ash, hollows pressed in it, a few embers still glowing
    cs = B._pick(R(9111), ["4a3c34", "3e322c", "564640", "2e2622"], [4, 4, 2, 2])
    rng = R(9112)
    for _ in range(5):
        y, x = int(rng.integers(1, 14)), int(rng.integers(1, 14))
        cs[y:y + 2, x:x + 2] = _hexc("1e1714")
        cs[y + 2 if y < 13 else y, x:x + 2] = _hexc("6a5a50")
    for _ in range(4):
        y, x = int(rng.integers(0, 16)), int(rng.integers(0, 16))
        cs[y, x] = _hexc("e0642a")
    T["cinder_soil"] = B._rgba(cs)
    from app.arcade.games.blockcraft.blocks2 import _art
    wart = {"h": "b8283a", "l": "f07070", "d": "6a1020", "s": "7a2a2a"}
    ages = (["......h..h......", ".....hhs.hh.....", "......s..s......", "......s..s......"],
            [".....hh...hh....", "....hhhh.hhhh...", ".....hs...sh....", "......s...s.....", "......s..s......",
             ".......s.s......", ".......s.s......"],
            ["..hh......hh....", ".hhhh....hhhh...", ".hhdh..h.hdhh...", "..hs..hhh.sh....", "...s..hdh.s.....",
             "...s...s..s.....", "....s..s.s......", "....s..s.s......", ".....s.ss.......", ".....s.s........"],
            ["...hh.....hhh...", "..hlhh...hlhhh..", "..hhdh...hhhdh..", "...hh.hh..hhh...", "...s.hlhh..s....",
             "...s.hhdh..s....", "....s.hh..s.....", "....s..s..s..hh.", ".hh.s..s.s..hlh.", "hlhh.s.s.s.hhd..",
             "hhdh.s.sss..s...", ".hh...ss.s.s....", "..s...s..ss.....", "...s..s..s......"])
    for k, rows in enumerate(ages):
        T[f"deepwart{k}"] = _art(rows, wart, 16 - len(rows))
    _machine_textures(B, T)
    return T


def _machine_textures(B, T: dict) -> None:  # noqa: ANN001
    yy, xx = np.mgrid[0:16, 0:16]
    # the dispenser's face: cobble, a round mouth with a worn rim, the tip of a bow's arms either side
    front = B._TEX["cobblestone"].copy()
    ring = np.hypot(yy - 7.5, xx - 7.5)
    front[(ring >= 3.2) & (ring < 4.6), :3] = _hexc("9a9a94")
    front[(ring >= 4.6) & (ring < 5.4), :3] = _hexc("4a4a48")
    front[ring < 3.2, :3] = _hexc("141416")
    front[ring < 1.4, :3] = _hexc("2a2a2e")
    for y in range(2, 14):  # the bow, drawn across the mouth
        x = 3 if y in (2, 13) else (2 if y in (3, 12) else 1)
        front[y, x, :3] = front[y, 15 - x, :3] = _hexc("7a5430")
    T["dispenser_front"] = front
    # the comparator's top: a stone plate, two sockets at the back, a red line, a lit or dark tip at the front
    for name, line in (("comparator", "5a1410"), ("comparator_on", "ff3a2a")):
        cp = B._pick(np.random.default_rng(9120), ["a8a8a8", "9c9c9c", "b2b2b2"], [4, 3, 2]).astype(np.float32)
        cp[0, :] = cp[15, :] = cp[:, 0] = cp[:, 15] = _hexc("6a6a6a")
        cp[3:13, 7:9] = _hexc(line)
        cp[12:14, 3:6] = cp[12:14, 10:13] = _hexc(line)  # (the two torches at the back stand here)
        cp[11, 4] = cp[11, 11] = _hexc("ffb070" if name == "comparator_on" else "7a3a2a")
        for k in range(3):  # the arrow head, at the end the signal leaves by (the top of the picture)
            cp[1 + k, 7 - k:9 + k] = _hexc(line)
        T[name] = B._rgba(cp)
    # the iron door: two riveted plates, a slot of a window in the upper half
    plate = B._TEX["iron_block"].copy()
    plate[..., :3] = (plate[..., :3].astype(np.float32) * 0.92).astype(np.uint8)
    for half in ("bottom", "top"):
        d = plate.copy()
        d[:, 0, :3] = d[:, 15, :3] = _hexc("7a7a7a")
        d[0 if half == "top" else 15, :, :3] = _hexc("7a7a7a")
        for y in (2, 13):
            for x in (2, 13):
                d[y, x, :3] = _hexc("f4f4f4")
                d[y + 1, x + 1, :3] = _hexc("8a8a8a")
        if half == "top":
            d[4:11, 4:12, :3] = _hexc("2a2e34")
            d[4:11, 7:9, :3] = _hexc("b8b8b8")
            d[7, 4:12, :3] = _hexc("b8b8b8")
        else:
            d[6:8, 11:14, :3] = _hexc("5a5a5a")  # (the handle)
        T[f"iron_door_{half}"] = d
    # the trapdoor: planks with a frame and a cross of battens, two holes to see through
    planks = B._TEX["oak_planks"].copy()
    hatch = planks.copy()
    hatch[0:2, :, :3] = hatch[14:16, :, :3] = hatch[:, 0:2, :3] = hatch[:, 14:16, :3] = _hexc("6e4a26")
    hatch[7:9, :, :3] = _hexc("7a5430")
    hatch[3:6, 4:7, 3] = hatch[3:6, 9:12, 3] = 0
    hatch[10:13, 4:7, 3] = hatch[10:13, 9:12, 3] = 0
    T["trapdoor"] = hatch
    grid = B._TEX["iron_block"].copy()
    for k in range(1, 16, 5):
        grid[k:k + 3, 2:14, 3] = 0
    grid[:, 0:2, :3] = grid[:, 14:16, :3] = grid[0, :, :3] = grid[15, :, :3] = _hexc("9a9a9a")
    T["iron_trapdoor"] = grid


def register(B) -> None:  # noqa: ANN001
    """Add this page to blocks.py."""
    for name, n in BLOCKS.items():
        assert n not in B.NAMES, n  # (a number nothing else has)
        setattr(B, name, n)
        B.NAMES[n] = NAMES[name]
    K, H, TL, TR, M = B.KIND, B.HARDNESS, B.TOOL, B.TIER, B.MATERIAL
    for name, (hard, tool, tier, mat) in _WHOLE.items():
        b = BLOCKS[name]
        K[b], H[b], TL[b], TR[b], M[b] = B.K_OPAQUE, hard, tool, tier, mat
        B.OPAQUE[b] = True
        B.SOLID[b] = True
    B.PLACEABLE |= set(BLOCKS.values())
    B.CREATIVE_ITEMS += list(BLOCKS.values())
    for name, img in _textures(B).items():
        B._add(name, img)
    B.TEX_INDEX = {name: i for i, name in enumerate(B.TEXTURES)}
    B.ATLAS = np.stack([B._TEX[n] for n in B.TEXTURES])
    B.ATLAS_RGB = B.ATLAS[..., :3].astype(np.float32)
    B.ATLAS_ALPHA = B.ATLAS[..., 3] > 127
    F = B._faces
    F(B.TRODDEN_PATH, "trodden_path_side", "trodden_path_top", "dirt")
    F(B.THATCH, "thatch")
    F(B.ADOBE, "adobe")
    F(B.DAUB, "daub")
    _register_machines(B)
    _register_walls(B)
    _register_brew(B)
    _register_lava(B)
    _register_trades(B)
    _register_items3(B)
    _register_decor(B)
    from app.arcade.games.blockcraft import blocks4  # (stage 3: the reworked lands' cover, the Verge's own)

    blocks4.register(B)


# --- what hangs on a wall ---------------------------------------------------------------------------------------------
WALL = dict(WALL_TORCH=660, WALL_SIGNAL_TORCH=664, WALL_SIGNAL_TORCH_OFF=668, WALL_LEVER=672, WALL_LEVER_ON=676,
            WALL_BUTTON=680, WALL_BUTTON_ON=684)  # four each: on the wall at -x, +x, -z, +z
WALLS = ((-1, 0, 0), (1, 0, 0), (0, 0, -1), (0, 0, 1))  # (the side of the cell its block is on)
_T = 1 / 16


def _turn(k: int, p: tuple, vec: bool = False) -> tuple:
    """A point (``vec``: a direction) drawn for the wall at -x, turned to wall ``k`` (a turn, never a mirror)."""
    x, y, z = p
    c = 0 if vec else 1
    return ((x, y, z), (c - x, y, c - z), (c - z, y, x), (z, y, c - x))[k]


def _quad(o: tuple, u: tuple, v: tuple, uv: tuple, shade: float, out: tuple) -> tuple:
    """A face, turned so that its drawn side (u x v) looks along ``out``."""
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    if sum(a * b for a, b in zip(n, out, strict=False)) < 0:
        o, u, uv = tuple(a + b for a, b in zip(o, u, strict=False)), tuple(-a for a in u), (uv[0] + uv[2], uv[1], -uv[2], uv[3])
    return (tuple(round(a, 5) for a in o), tuple(round(a, 5) for a in u), tuple(round(a, 5) for a in v),
            tuple(round(a, 5) for a in uv), shade)


def _post(c: tuple, a: tuple, b: tuple, w: tuple, side_uv: tuple, top_uv: tuple, foot_uv: tuple) -> list:
    """A post: its foot the square about ``c`` with half sides ``a`` and ``b``, its length ``w`` (it may lean)."""
    def add(*vs: tuple) -> tuple:
        return tuple(sum(t) for t in zip(*vs, strict=False))

    def mul(s: float, v: tuple) -> tuple:
        return tuple(s * t for t in v)

    faces = [_quad(add(c, p, q), mul(-2, q), w, side_uv, 1.0, p)
             for p, q in ((a, b), (b, mul(-1, a)), (mul(-1, a), mul(-1, b)), (mul(-1, b), a))]
    faces.append(_quad(add(c, w, mul(-1, a), mul(-1, b)), mul(2, a), mul(2, b), top_uv, 1.0, w))
    faces.append(_quad(add(c, mul(-1, a), mul(-1, b)), mul(2, a), mul(2, b), foot_uv, 0.5, mul(-1, w)))
    return faces


def _plate(lo: tuple, hi: tuple, uv0: tuple) -> list:
    """A box against the wall at -x (no face on the wall itself); its pictures start at ``uv0``."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    u0, v0 = uv0
    return [_quad((x1, y0, z1), (0, 0, -dz), (0, dy, 0), (u0, v0, dz, dy), 1.0, (1, 0, 0)),
            _quad((x0, y1, z1), (dx, 0, 0), (0, 0, -dz), (u0, v0, dx, dz), 0.9, (0, 1, 0)),
            _quad((x0, y0, z0), (dx, 0, 0), (0, 0, dz), (u0, v0, dx, dz), 0.5, (0, -1, 0)),
            _quad((x0, y0, z1), (dx, 0, 0), (0, dy, 0), (u0, v0, dx, dy), 0.75, (0, 0, 1)),
            _quad((x1, y0, z0), (-dx, 0, 0), (0, dy, 0), (u0, v0, dx, dy), 0.75, (0, 0, -1))]


def _wall_shapes() -> tuple[dict, dict, dict]:
    """(face lists, picture slots, outline boxes) of the things on walls, drawn for the wall at -x and turned."""
    t = _T
    wood = (7 * t, 0, 2 * t, 7 * t)  # (the stick of the torch's picture, below its flame)
    torch = _post((t, 3 * t, 8 * t), (t, 0, 0), (0, 0, t), (4 * t, 10 * t, 0), (7 * t, 0, 2 * t, 10 * t),
                  (7 * t, 8 * t, 2 * t, 2 * t), (7 * t, 0, 2 * t, 2 * t))
    base = _plate((0, 4 * t, 5 * t), (3 * t, 12 * t, 11 * t), (0, 0))
    handle = {on: _post((3 * t, 8 * t, 8 * t), (0, t, 0), (0, 0, t), (7 * t, (-5 if on else 5) * t, 0), wood,
                        (7 * t, 0, 2 * t, 2 * t), (7 * t, 0, 2 * t, 2 * t)) for on in (False, True)}
    button = {on: _plate((0, 6 * t, 5 * t), ((1 if on else 2) * t, 10 * t, 11 * t), (5 * t, 5 * t))
              for on in (False, True)}
    local = {"torch": (torch, None, ((0, 3 * t, 6 * t), (6 * t, 13 * t, 10 * t))),
             "lever": (base + handle[False], [0] * 5 + [1] * 6, ((0, 3 * t, 5 * t), (10 * t, 13 * t, 11 * t))),
             "lever_on": (base + handle[True], [0] * 5 + [1] * 6, ((0, 3 * t, 5 * t), (10 * t, 13 * t, 11 * t))),
             "button": (button[False], None, ((0, 6 * t, 5 * t), (2 * t, 10 * t, 11 * t))),
             "button_on": (button[True], None, ((0, 6 * t, 5 * t), (t, 10 * t, 11 * t)))}
    shapes, slots, boxes = {}, {}, {}
    for name, (faces, sl, (lo, hi)) in local.items():
        for k in range(4):
            shapes[f"w{name}{k}"] = [(_turn(k, o), _turn(k, u, True), _turn(k, v, True), uv, s)
                                     for o, u, v, uv, s in faces]
            if sl:
                slots[f"w{name}{k}"] = sl
            a, b = _turn(k, lo), _turn(k, hi)
            boxes[(name, k)] = (tuple(min(p, q) for p, q in zip(a, b, strict=False)), tuple(max(p, q) for p, q in zip(a, b, strict=False)))
    return shapes, slots, boxes


def _register_walls(B) -> None:  # noqa: ANN001, C901
    floor = {"WALL_TORCH": B.TORCH, "WALL_SIGNAL_TORCH": B.SIGNAL_TORCH, "WALL_SIGNAL_TORCH_OFF": B.SIGNAL_TORCH_OFF,
             "WALL_LEVER": B.LEVER, "WALL_LEVER_ON": B.LEVER_ON, "WALL_BUTTON": B.BUTTON, "WALL_BUTTON_ON": B.BUTTON_ON}
    look = {"WALL_TORCH": "torch", "WALL_SIGNAL_TORCH": "torch", "WALL_SIGNAL_TORCH_OFF": "torch",
            "WALL_LEVER": "lever", "WALL_LEVER_ON": "lever_on", "WALL_BUTTON": "button", "WALL_BUTTON_ON": "button_on"}
    shapes, slots, boxes = _wall_shapes()
    K, H, TL, TR, M = B.KIND, B.HARDNESS, B.TOOL, B.TIER, B.MATERIAL
    B.ATTACH = {}
    B.OUTLINE = getattr(B, "OUTLINE", {})
    every = []
    for name, n in WALL.items():
        assert all(b not in B.NAMES for b in range(n, n + 4)), n
        on = floor[name]
        setattr(B, name, n)
        setattr(B, name + "S", tuple(range(n, n + 4)))
        for k in range(4):
            b = n + k
            every.append(b)
            B.NAMES[b] = B.NAMES[on]
            K[b], H[b], TL[b], TR[b], M[b] = B.K_CROSS, H[on], TL[on], TR[on], M[on]
            B.EMIT[b] = B.EMIT[on]
            B.FACE_TEX[b] = B.FACE_TEX[on]
            B.AVG_COLOUR[b] = B.AVG_COLOUR[on]
            B._BASE[b] = B.base_block(on)
            B.ATTACH[b] = WALLS[k]
            B.THIN2[b] = f"w{look[name]}{k}"
            B.OUTLINE[b] = boxes[(look[name], k)]
        if look[name].startswith("lever"):  # the lever's foot is stone, its handle the stick of a torch
            B.FACE_TEX[n:n + 4, 0] = B.TEX_INDEX["cobblestone"]
            B.FACE_TEX[n:n + 4, 1] = B.TEX_INDEX["torch"]
    B.SHAPES2.update(shapes)
    B.SLOTS2.update(slots)
    B.WALL_PIECES = frozenset(every)
    B.ON_WALL = {B.TORCH: B.WALL_TORCH, B.SIGNAL_TORCH: B.WALL_SIGNAL_TORCH, B.LEVER: B.WALL_LEVER,
                 B.BUTTON: B.WALL_BUTTON}  # (what is set down against a wall: + the wall's number)
    B.STIFF = B.STIFF + tuple(every)
    B.GLOW_PLANTS = B.GLOW_PLANTS + B.WALL_TORCHS + B.WALL_SIGNAL_TORCHS + B.WALL_BUTTON_ONS
    B.SIGNAL_BLOCKS = B.SIGNAL_BLOCKS + B.WALL_LEVERS + B.WALL_LEVER_ONS + B.WALL_BUTTONS + B.WALL_BUTTON_ONS
    B.MACHINE_BLOCKS = B.MACHINE_BLOCKS + B.WALL_SIGNAL_TORCHS + B.WALL_SIGNAL_TORCH_OFFS
    # a lever thrown, a button pressed and let go, a signal torch lit and put out
    B.FLIP = {B.LEVER: B.LEVER_ON, B.LEVER_ON: B.LEVER}
    B.PRESSED = {B.BUTTON: B.BUTTON_ON, B.BUTTON_ON: B.BUTTON_ON}
    B.RELEASED = {B.BUTTON_ON: B.BUTTON, B.PLATE_ON: B.PLATE, B.WOOD_PLATE_ON: B.WOOD_PLATE}
    B.TORCH_FLIP = {B.SIGNAL_TORCH: B.SIGNAL_TORCH_OFF, B.SIGNAL_TORCH_OFF: B.SIGNAL_TORCH}
    for k in range(4):
        B.FLIP[B.WALL_LEVER + k], B.FLIP[B.WALL_LEVER_ON + k] = B.WALL_LEVER_ON + k, B.WALL_LEVER + k
        B.PRESSED[B.WALL_BUTTON + k] = B.PRESSED[B.WALL_BUTTON_ON + k] = B.WALL_BUTTON_ON + k
        B.RELEASED[B.WALL_BUTTON_ON + k] = B.WALL_BUTTON + k
        B.TORCH_FLIP[B.WALL_SIGNAL_TORCH + k] = B.WALL_SIGNAL_TORCH_OFF + k
        B.TORCH_FLIP[B.WALL_SIGNAL_TORCH_OFF + k] = B.WALL_SIGNAL_TORCH + k
    # what everything else thin stands on (the block under it), or hangs from (above it)
    loose = {*B.PISTON_HEADS, *B.DOORS, *B.PORTALS, *B.VERGE_PORTALS, *B.FENCES, *B.FLAT, B.FIRE, B.CRYSTAL_SHARD,
             *B.IRON_DOORS, *B.TRAPDOORS, *B.IRON_TRAPDOORS}
    for k, b in enumerate(B.LADDERS):
        B.ATTACH[b] = WALLS[k]
    for b in range(B.NB):
        if K[b] == B.K_CROSS and b not in loose and b not in B.ATTACH and not B.WATERY[b]:
            B.ATTACH[b] = (0, 1, 0) if b in B.HANGING else (0, -1, 0)


# --- brewing from the Deep ----------------------------------------------------------------------------------------------
BREW_BLOCKS = dict(CINDER_SOIL=688, DEEPWART_CROP=689)  # (the wart: four ages, 689..692)
BREW_ITEMS = dict(GLOW_DUST=387, DEEPWART=388, SPIDER_EYE=389, SPOILED_EYE=390)
BREW_NAMES = {"CINDER_SOIL": "Cinder Soil", "DEEPWART_CROP": "Deepwart", "GLOW_DUST": "Glow Dust",
              "DEEPWART": "Deepwart", "SPIDER_EYE": "Spider Eye", "SPOILED_EYE": "Spoiled Eye"}


def _brew_sprites() -> dict:
    from app.arcade.games.blockcraft.blocks2 import _art, _shade
    A, S = _art, _shade
    P = {}
    P["GLOW_DUST"] = S(A(["....m.....", "...mmmm.d.", "..mmdmmm..", ".mmmmmmdm.", ".mdmmmmmm.", "..mmmmmm..", "d..mmmm..."],
                         {"m": "f0d050", "d": "fff8c0"}, 5, 3))
    wart = {"h": "b8283a", "l": "f07070", "d": "6a1020", "s": "7a2a2a"}
    P["DEEPWART"] = S(A(["..hh..hh..", ".hlhhhlhh.", ".hhdhhhdh.", "hlhhhhhhh.", "hhhdhlhh..", ".hhhhhdh..", "..hhhhh...",
                         "....ss...."], wart, 4, 3))
    eye = ["...rrrr...", "..rrrrrr..", ".rrwwrrrr.", ".rrwkkrrr.", ".rrkkkkrr.", ".rrrkkrrr.", "..rrrrrr..", "...rrrr..."]
    P["SPIDER_EYE"] = S(A(eye, {"r": "a8283a", "w": "ffffff", "k": "1a0a10"}, 4, 3))
    spoiled = ["...rrrr...", "..rsrrrr..", ".rrwwrrsr.", ".rrwkkrrr.", ".srkkkkrr.", ".rrrkkrsr.", "..rrsrrr..", "...rrrr..."]
    P["SPOILED_EYE"] = S(A(spoiled, {"r": "7a4a6a", "s": "c8b078", "w": "d8d0c0", "k": "2a1020"}, 4, 3))
    return P


def _register_brew(B) -> None:  # noqa: ANN001
    for name, n in {**BREW_BLOCKS, **BREW_ITEMS}.items():
        assert n not in B.NAMES, n
        setattr(B, name, n)
        B.NAMES[n] = BREW_NAMES[name]
    B.DEEPWART_AGES = tuple(range(B.DEEPWART_CROP, B.DEEPWART_CROP + 4))
    for b in B.DEEPWART_AGES[1:]:
        B.NAMES[b] = "Deepwart"
    K, H, TL, TR, M = B.KIND, B.HARDNESS, B.TOOL, B.TIER, B.MATERIAL
    b = B.CINDER_SOIL
    K[b], H[b], TL[b], TR[b], M[b] = B.K_OPAQUE, 0.5, 2, 0, "sand"
    B.OPAQUE[b] = B.SOLID[b] = True
    B._faces(b, "cinder_soil")
    for k, b in enumerate(B.DEEPWART_AGES):
        K[b], H[b], M[b] = B.K_CROSS, 0.0, "grass"
        B._faces(b, f"deepwart{k}")
        B.ATTACH[b] = (0, -1, 0)
        B._BASE[b] = B.DEEPWART
    for b in (B.CINDER_SOIL, *B.DEEPWART_AGES):
        t = B.FACE_TEX[b, 4]
        a = B.ATLAS_ALPHA[t]
        B.AVG_COLOUR[b] = B.ATLAS_RGB[t][a].mean(0) if a.any() else (128, 128, 128)
    B.STIFF = B.STIFF + B.DEEPWART_AGES
    B.DROPS2.update({b: [(B.DEEPWART, 1)] for b in B.DEEPWART_AGES[:3]})
    B.DROPS2[B.DEEPWART_AGES[3]] = [(B.DEEPWART, 3)]
    B.DROPS2[B.GLOWSTONE] = [(B.GLOW_DUST, 3)]  # (four make the block again)
    B.PLACEABLE.add(B.CINDER_SOIL)
    B.CREATIVE_ITEMS += [B.CINDER_SOIL, *BREW_ITEMS.values()]
    for name, img in _brew_sprites().items():
        B._SPRITES[BREW_ITEMS[name]] = img


# --- the machines of stage 2 ----------------------------------------------------------------------------------------
MACHINES = dict(DISPENSER=693, COMPARATOR=699, IRON_DOOR=715, TRAPDOOR=723, IRON_TRAPDOOR=739)
_STATES = {"DISPENSER": 6, "COMPARATOR": 16, "IRON_DOOR": 8, "TRAPDOOR": 16, "IRON_TRAPDOOR": 16}
MACHINE_NAMES = {"DISPENSER": "Dispenser", "COMPARATOR": "Comparator", "IRON_DOOR": "Iron Door", "TRAPDOOR": "Trapdoor",
                 "IRON_TRAPDOOR": "Iron Trapdoor"}


def _box6(lo: tuple, hi: tuple, uv_x: tuple, uv_y: tuple, uv_z: tuple) -> list:
    """A box's six faces, with the pictures of the faces across x, y and z (a thin box: the whole picture on its two
    big faces, a strip of it on its edges)."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    return [_quad((x1, y0, z1), (0, 0, -dz), (0, dy, 0), uv_x, 0.75, (1, 0, 0)),
            _quad((x0, y0, z0), (0, 0, dz), (0, dy, 0), uv_x, 0.75, (-1, 0, 0)),
            _quad((x0, y1, z1), (dx, 0, 0), (0, 0, -dz), uv_y, 1.0, (0, 1, 0)),
            _quad((x0, y0, z0), (dx, 0, 0), (0, 0, dz), uv_y, 0.5, (0, -1, 0)),
            _quad((x0, y0, z1), (dx, 0, 0), (0, dy, 0), uv_z, 0.85, (0, 0, 1)),
            _quad((x1, y0, z0), (-dx, 0, 0), (0, dy, 0), uv_z, 0.85, (0, 0, -1))]


def _machine_shapes() -> tuple[dict, dict, dict]:
    """(faces, picture slots, outline boxes) of the comparator (made for a signal leaving by +x, then turned) and the
    trapdoors (shut: a hatch at the top or the foot of the block; open: against the side it is hinged on, made for
    -x)."""
    t = _T
    shapes, slots, boxes = {}, {}, {}
    plate = [_quad((0, 2 * t, 0), (0, 0, 1), (1, 0, 0), (0, 0, 1, 1), 1.0, (0, 1, 0)),
             _quad((1, 0, 1), (0, 0, -1), (0, 2 * t, 0), (0, 0, 1, 2 * t), 0.8, (1, 0, 0)),
             _quad((0, 0, 0), (0, 0, 1), (0, 2 * t, 0), (0, 0, 1, 2 * t), 0.8, (-1, 0, 0)),
             _quad((0, 0, 1), (1, 0, 0), (0, 2 * t, 0), (0, 0, 1, 2 * t), 0.7, (0, 0, 1)),
             _quad((1, 0, 0), (-1, 0, 0), (0, 2 * t, 0), (0, 0, 1, 2 * t), 0.7, (0, 0, -1))]
    tip = _post((12 * t, 2 * t, 8 * t), (t, 0, 0), (0, 0, t), (0, 4 * t, 0), (7 * t, 5 * t, 2 * t, 5 * t),
                (7 * t, 8 * t, 2 * t, 2 * t), (7 * t, 0, 2 * t, 2 * t))[:5]  # (the front torch: lit when it subtracts)
    for k in range(4):
        shapes[f"cmp{k}"] = [(_turn(k, o), _turn(k, u, True), _turn(k, v, True), uv, s) for o, u, v, uv, s in plate + tip]
        slots[f"cmp{k}"] = [2] * 5 + [3] * 5
    shapes["hatch"] = _box6((0, 13 * t, 0), (1, 1, 1), (0, 0, 1, 3 * t), (0, 0, 1, 1), (0, 0, 1, 3 * t))
    boxes["hatch"] = ((0, 13 * t, 0), (1, 1, 1))
    shapes["hatch_low"] = _box6((0, 0, 0), (1, 3 * t, 1), (0, 0, 1, 3 * t), (0, 0, 1, 1), (0, 0, 1, 3 * t))
    boxes["hatch_low"] = ((0, 0, 0), (1, 3 * t, 1))
    side = _box6((0, 0, 0), (3 * t, 1, 1), (0, 0, 1, 1), (0, 0, 3 * t, 1), (0, 0, 3 * t, 1))
    for k in range(4):
        shapes[f"hatch_open{k}"] = [(_turn(k, o), _turn(k, u, True), _turn(k, v, True), uv, s) for o, u, v, uv, s in side]
        a, b = _turn(k, (0, 0, 0)), _turn(k, (3 * t, 1, 1))
        boxes[f"hatch_open{k}"] = (tuple(min(p, q) for p, q in zip(a, b, strict=False)), tuple(max(p, q) for p, q in zip(a, b, strict=False)))
    return shapes, slots, boxes


def _register_machines(B) -> None:  # noqa: ANN001
    for name, n in MACHINES.items():
        count = _STATES[name]
        assert all(b not in B.NAMES for b in range(n, n + count)), n
        setattr(B, name, n)
        setattr(B, name + "S", tuple(range(n, n + count)))
        for b in range(n, n + count):
            B.NAMES[b] = MACHINE_NAMES[name]
            B._BASE[b] = n
    K, H, TL, TR, M = B.KIND, B.HARDNESS, B.TOOL, B.TIER, B.MATERIAL
    F = B._faces
    for k, b in enumerate(B.DISPENSERS):  # (its mouth on the side it faces: blocks.FACING, as a dropper's)
        K[b], H[b], TL[b], TR[b], M[b] = B.K_OPAQUE, 3.5, 0, 1, "stone"
        B.OPAQUE[b] = B.SOLID[b] = True
        F(b, "cobblestone")
        B.FACE_TEX[b, k] = B.TEX_INDEX["dispenser_front"]
    shapes, slots, boxes = _machine_shapes()
    B.OUTLINE = getattr(B, "OUTLINE", {})
    B.SHAPES2.update(shapes)
    B.SLOTS2.update(slots)
    for i, b in enumerate(B.COMPARATORS):  # direction (as a repeater's) + 4 subtracting + 8 lit
        K[b], H[b], M[b] = B.K_CROSS, 0.0, "stone"
        F(b, "comparator_on" if i & 8 else "comparator")
        B.FACE_TEX[b, 3] = B.TEX_INDEX["signal_torch" if i & 4 else "signal_torch_off"]
        B.THIN2[b] = f"cmp{i & 3}"
        B.OUTLINE[b] = ((0, 0, 0), (1, 2 * _T, 1))
        B.EMIT[b] = 4 if i & 4 else 0
    for i, b in enumerate(B.IRON_DOORS):  # (axis * 4 + open * 2 + top, as a wooden door's)
        K[b], H[b], TL[b], TR[b], M[b] = B.K_CROSS, 5.0, 0, 1, "metal"
        F(b, "iron_door_top" if i & 1 else "iron_door_bottom")
    B.SOLID[[B.IRON_DOOR, B.IRON_DOOR + 1, B.IRON_DOOR + 4, B.IRON_DOOR + 5]] = True  # (shut, as a wooden one)
    for base, pic, mat, hard in ((B.TRAPDOOR, "trapdoor", "wood", 3.0), (B.IRON_TRAPDOOR, "iron_trapdoor", "metal", 5.0)):
        for i in range(16):  # hinged on side i & 3 (blocks3.WALLS), + 4 open, + 8 at the top of its block
            b = base + i
            K[b], H[b], M[b] = B.K_CROSS, hard, mat
            TL[b], TR[b] = (1, 0) if mat == "wood" else (0, 1)
            F(b, pic)
            shape = f"hatch_open{i & 3}" if i & 4 else ("hatch" if i & 8 else "hatch_low")
            B.THIN2[b] = shape
            B.OUTLINE[b] = boxes[shape]
            # shut at the top (over a hole): walked on, and as a shut door the whole block stops what runs into it;
            # shut at the foot it lies on the floor as a mat does
            B.SOLID[b] = (i & 12) == 8
    for b in (*B.COMPARATORS, *B.IRON_DOORS, *B.TRAPDOORS, *B.IRON_TRAPDOORS, *B.DISPENSERS):
        t = B.FACE_TEX[b, 4]
        a = B.ATLAS_ALPHA[t]
        B.AVG_COLOUR[b] = B.ATLAS_RGB[t][a].mean(0) if a.any() else (128, 128, 128)
    B.DROPS2.update({b: [] for b in B.IRON_DOORS if (b - B.IRON_DOOR) & 1})  # (the upper half: the lower is the door)
    B.STIFF = B.STIFF + B.COMPARATORS + B.IRON_DOORS + B.TRAPDOORS + B.IRON_TRAPDOORS
    B.GLOW_PLANTS = B.GLOW_PLANTS + B.COMPARATORS[8:]
    B.SIGNAL_BLOCKS = B.SIGNAL_BLOCKS + B.IRON_DOORS + B.TRAPDOORS + B.IRON_TRAPDOORS
    B.MACHINE_BLOCKS = B.MACHINE_BLOCKS + B.COMPARATORS
    B.PLACEABLE |= {B.DISPENSER, B.COMPARATOR, B.IRON_DOOR, B.TRAPDOOR, B.IRON_TRAPDOOR}
    B.CREATIVE_ITEMS += [B.DISPENSER, B.COMPARATOR, B.IRON_DOOR, B.TRAPDOOR, B.IRON_TRAPDOOR]
    B.USE2 = frozenset({*B.USE2, *B.DISPENSERS, *B.COMPARATORS, *B.TRAPDOORS})
    B.CONTAINERS2 = frozenset({*B.CONTAINERS2, *B.DISPENSERS})
    # the lava bucket (a dispenser takes lava up as it takes water)
    B.LAVA_BUCKET = 391
    assert B.LAVA_BUCKET not in B.NAMES
    B.NAMES[B.LAVA_BUCKET] = "Lava Bucket"
    B.UNSTACKED2 = B.UNSTACKED2 | {B.LAVA_BUCKET}
    B.CREATIVE_ITEMS += [B.LAVA_BUCKET]
    from app.arcade.games.blockcraft.blocks2 import _art, _shade
    B._SPRITES[B.LAVA_BUCKET] = _shade(_art(
        ["..mmmmmmmmmm..", ".mlllllllllllm.", ".mlooyooooyolm.", "..mooooyoooom..", "..m.oooooooom..",
         "..mmmmmmmmmmm..", "...mmmmmmmmm...", "...mmmmmmmmm...", "....mmmmmmm....", "....mmmmmmm...."],
        {"m": "c8c8c8", "l": "e8e8e8", "o": "f06a1a", "y": "ffd040"}, 4, 1))


# --- running lava: lava runs like water (fluids.py), less far and more slowly -----------------------------------------
LAVA_FLOW = 754  # LAVA_FLOW + level (1..7) is running lava (754 itself is the last of the iron hatches)


def _register_lava(B) -> None:  # noqa: ANN001
    """Running lava, and the tables both fluids share: FLUID_OF (-1 none, 0 water, 1 lava) and AMOUNT (8 a source or
    a water plant, 7..1 running)."""
    runs = list(range(LAVA_FLOW + 1, LAVA_FLOW + 8))
    B.LAVA_FLOW = LAVA_FLOW
    for b in runs:
        assert b not in B.NAMES, b
        B.NAMES[b] = B.NAMES[B.LAVA]
        B.MATERIAL[b] = B.MATERIAL[B.LAVA]
    for table in (B.KIND, B.HARDNESS, B.TOOL, B.TIER, B.EMIT, B.LIGHT_ATT, B.FACE_TEX):
        table[runs] = table[B.LAVA]
    B.OPAQUE[runs] = False
    B.SOLID[runs] = False
    B.LAVAS = np.zeros(B.NB, bool)  # a pool of lava, or lava running
    B.LAVAS[[B.LAVA, *runs]] = True
    B.LAVA_SET = frozenset((B.LAVA, *runs))
    B.LAVA_LEVEL = np.zeros(B.NB, np.int8)
    B.LAVA_LEVEL[B.LAVA] = 8
    B.LAVA_LEVEL[runs] = np.arange(1, 8)
    B.LIGHT_ATT[B.FLOW + 1:B.FLOW + 8] = 0  # (a film of running water dims nothing: no new light as it runs)
    B.FLUID_OF = np.full(B.NB, -1, np.int8)
    B.FLUID_OF[B.WATERY] = 0
    B.FLUID_OF[B.LAVAS] = 1
    B.AMOUNT = np.where(B.WATERY, np.where(B.FLUID, B.LEVEL, 8), B.LAVA_LEVEL).astype(np.int8)


# --- the work blocks of the trades stage 2 E added, and emerald ore ---------------------------------------------------
TRADE_BLOCKS = dict(EMERALD_ORE=762, FLETCHING_BENCH=763, SMOKEHOUSE=764, TANNING_RACK=765, TOOL_BENCH=766)
TRADE_NAMES = {"EMERALD_ORE": "Emerald Ore", "FLETCHING_BENCH": "Fletching Bench", "SMOKEHOUSE": "Smokehouse",
               "TANNING_RACK": "Tanning Rack", "TOOL_BENCH": "Tool Bench"}
_TRADE_WHOLE = {"EMERALD_ORE": (3.0, 0, 3, "stone"), "FLETCHING_BENCH": (2.5, 1, 0, "wood"),
                "SMOKEHOUSE": (3.5, 0, 1, "stone"), "TANNING_RACK": (2.5, 1, 0, "wood"), "TOOL_BENCH": (2.5, 1, 0, "wood")}


def _trade_textures(B) -> dict:  # noqa: ANN001
    T: dict[str, np.ndarray] = {}
    R = np.random.default_rng
    hx = _hexc
    # emerald ore: grey stone, a few green crystals with a bright face and a dark edge
    ore = B._TEX["stone"].copy()
    for cy, cx in ((3, 4), (5, 11), (10, 3), (12, 10), (8, 7)):
        for dy, dx, c in ((0, 0, "2ac46a"), (-1, 0, "8af0b0"), (1, 0, "13753a"), (0, -1, "52dc8a"), (0, 1, "1b9a4c"),
                          (-1, -1, "b8ffd4"), (1, 1, "0e5a2c")):
            y, x = cy + dy, cx + dx
            if 0 <= y < 16 and 0 <= x < 16:
                ore[y, x, :3] = hx(c)
    T["emerald_ore"] = ore
    # the fletching bench: birch boards on top, two arrows across them; the sides a bundle of shafts in a rack
    top = B._TEX["birch_planks"].copy()
    for k in range(10):  # two arrows, corner to corner
        for _off, y0 in ((0, 3), (0, 8)):
            y, x = y0 + k // 2, 3 + k
            if y < 16 and x < 16:
                top[y, x, :3] = hx("8a6a3a")
        top[3 + k // 2, 3 + k, :3] = hx("8a6a3a")
    top[2:5, 2:4, :3] = hx("e8e8e0")  # the fletchings (white feathers)
    top[7:10, 2:4, :3] = hx("d84a3a")  # (and red ones)
    top[7, 13:15, :3] = top[12, 13:15, :3] = hx("6a6a70")  # the flint heads
    top[0, :, :3] = top[15, :, :3] = top[:, 0, :3] = top[:, 15, :3] = hx("7a6440")
    T["fletching_bench_top"] = top
    side = B._TEX["oak_planks"].copy()
    side[1:3, :, :3] = side[13:15, :, :3] = hx("5a4026")
    for x in range(2, 15, 3):
        side[3:13, x, :3] = hx("a8844e")
        side[3, x, :3] = hx("70707a")
        side[11:13, x, :3] = hx("e8e8e0") if x % 2 else hx("d84a3a")
    T["fletching_bench"] = side
    # the smokehouse: a stone hearth, a dark iron door with a glowing slot, a smoke-black grill on top
    sm = B._TEX["cobblestone"].copy()
    sm[3:14, 3:13, :3] = hx("2e2a28")
    sm[3, 3:13, :3] = sm[13, 3:13, :3] = sm[3:14, 3, :3] = sm[3:14, 12, :3] = hx("5a5450")
    sm[10:12, 5:11, :3] = hx("e07030")
    sm[10, 6:10, :3] = hx("ffc060")
    sm[5:8, 6, :3] = sm[5:8, 9, :3] = hx("8a3a2a")  # meat on its hooks
    sm[5, 6, :3] = sm[5, 9, :3] = hx("b0b0b0")
    T["smokehouse"] = sm
    grill = B._pick(R(9131), ["3a3634", "2e2a28", "464240"], [3, 3, 2])
    grill[::3, :] = hx("6a6460")
    grill[:, ::3] = hx("6a6460")
    grill[6:10, 6:10] = hx("1a1716")  # the vent
    T["smokehouse_top"] = B._rgba(grill)
    # the tanning rack: a spruce frame, a hide stretched in it with lacing to the frame
    tr = B._TEX["spruce_planks"].copy()
    hide = B._pick(R(9132), ["c49a64", "b88c58", "d2a872", "a87c4a"], [4, 3, 2, 2])
    tr[3:13, 3:13, :3] = hide[3:13, 3:13]
    tr[2, 2:14, :3] = tr[13, 2:14, :3] = tr[2:14, 2, :3] = tr[2:14, 13, :3] = hx("4a3420")
    for k in range(4, 13, 2):  # the lacing
        tr[3, k, :3] = tr[12, k, :3] = tr[k, 3, :3] = tr[k, 12, :3] = hx("e8dcc0")
    T["tanning_rack"] = tr
    trt = B._TEX["spruce_planks"].copy()
    trt[6:10, 3:13, :3] = hx("c49a64")
    trt[7, 4:12, :3] = hx("d2a872")
    trt[11:13, 5:11, :3] = hx("8a8a90")  # a scraper
    T["tanning_rack_top"] = trt
    # the tool bench: a dark top with a hammer, tongs and a file on it; iron straps and a vice on the sides
    tb = B._pick(R(9133), ["4a3a2a", "54422e", "3e3022"], [3, 3, 2])
    tb[::5, :] = hx("2e241a")
    tb[2:4, 2:7] = hx("9a9aa2")  # the hammer's head
    tb[4:13, 4] = hx("7a5430")
    tb[3:13, 9] = tb[3:13, 11] = hx("6a6a72")  # the tongs
    tb[3, 10] = tb[12, 10] = hx("6a6a72")
    tb[10:14, 13:15] = hx("8a8a92")  # the file
    T["tool_bench_top"] = B._rgba(tb)
    ts = B._TEX["oak_planks"].copy()
    ts[2:4, :, :3] = ts[12:14, :, :3] = hx("6a6a72")
    for x in (2, 7, 13):
        ts[2:4, x, :3] = ts[12:14, x, :3] = hx("b0b0b8")
    ts[5:10, 6:10, :3] = hx("5a5a62")  # the vice
    ts[6:8, 10:14, :3] = hx("7a7a84")
    T["tool_bench"] = ts
    return T


def _register_trades(B) -> None:  # noqa: ANN001
    for name, n in TRADE_BLOCKS.items():
        assert n not in B.NAMES, n
        setattr(B, name, n)
        B.NAMES[n] = TRADE_NAMES[name]
    K, H, TL, TR, M = B.KIND, B.HARDNESS, B.TOOL, B.TIER, B.MATERIAL
    for name, (hard, tool, tier, mat) in _TRADE_WHOLE.items():
        b = TRADE_BLOCKS[name]
        K[b], H[b], TL[b], TR[b], M[b] = B.K_OPAQUE, hard, tool, tier, mat
        B.OPAQUE[b] = B.SOLID[b] = True
    for name, img in _trade_textures(B).items():
        B._add(name, img)
    B.TEX_INDEX = {name: i for i, name in enumerate(B.TEXTURES)}
    B.ATLAS = np.stack([B._TEX[n] for n in B.TEXTURES])
    B.ATLAS_RGB = B.ATLAS[..., :3].astype(np.float32)
    B.ATLAS_ALPHA = B.ATLAS[..., 3] > 127
    F = B._faces
    F(B.EMERALD_ORE, "emerald_ore")
    F(B.FLETCHING_BENCH, "fletching_bench", "fletching_bench_top", "oak_planks")
    F(B.SMOKEHOUSE, "smokehouse", "smokehouse_top", "cobblestone")
    F(B.TANNING_RACK, "tanning_rack", "tanning_rack_top", "spruce_planks")
    F(B.TOOL_BENCH, "tool_bench", "tool_bench_top", "oak_planks")
    for b in TRADE_BLOCKS.values():
        t = B.FACE_TEX[b, 4]
        B.AVG_COLOUR[b] = B.ATLAS_RGB[t][B.ATLAS_ALPHA[t]].mean(0)
    B.DROPS2[B.EMERALD_ORE] = [(B.GEM, 1)]
    B.PLACEABLE |= set(TRADE_BLOCKS.values())
    B.CREATIVE_ITEMS += list(TRADE_BLOCKS.values())


# --- the things of stage 2 D and F: golden food, name tags, barding (horse armour) ----------------------------------
ITEMS3 = dict(GOLDEN_APPLE=392, NAME_TAG=393, BARDING0=394)  # four bardings: leather, iron, gold, diamond (394-397)
ITEM3_NAMES = {392: "Golden Apple", 393: "Name Tag", 394: "Leather Barding", 395: "Iron Barding",
               396: "Golden Barding", 397: "Diamond Barding"}
BARDING_KINDS = ("leather", "iron", "gold", "diamond")
BARDING_COLOURS = {"leather": ("9a6a3a", "6a4422"), "iron": ("d8d8dc", "8a8a94"), "gold": ("f4cc3a", "a8801c"),
                   "diamond": ("6ae4e0", "1a8a8a")}
BARDING_WARD = (3, 5, 7, 11)  # armour points each gives its horse


def _register_items3(B) -> None:  # noqa: ANN001
    from app.arcade.games.blockcraft.blocks2 import _art, _shade

    for n, name in ITEM3_NAMES.items():
        assert n not in B.NAMES, n
        B.NAMES[n] = name
    B.GOLDEN_APPLE, B.NAME_TAG, B.BARDING0 = 392, 393, 394
    B.BARDINGS = tuple(range(394, 398))
    B.UNSTACKED2 = B.UNSTACKED2 | set(B.BARDINGS)
    B.FOOD[B.GOLDEN_APPLE] = (4, 9.6)
    B.CREATIVE_ITEMS += [392, 393, *B.BARDINGS]
    B._SPRITES[B.GOLDEN_APPLE] = _shade(_art(
        ["......s.....", ".....sl.....", "..gggsggg...", ".ggyggggyg..", "gggyyggggggg", "ggyygggggggg",
         "gggggggggggg", "gggggggggggg", ".ggggggggggo", ".gggggggggo.", "..ggggggoo..", "...ggg.oo..."],
        {"g": "f4c838", "y": "fff0a0", "o": "c89418", "s": "6a4a2a", "l": "5ab040"}, 2, 2))
    B._SPRITES[B.NAME_TAG] = _shade(_art(
        ["ss..........", ".ss.........", "..sttttttt..", ".sttttttttt.", "sttht......t", "sttt.ttttt.t",
         ".ttt.......t", "..ttttttttt.", "...tttttttt."],
        {"s": "d8d0c0", "t": "c8a070", "h": "5a4a3a"}, 4, 2))
    for k, kind in enumerate(BARDING_KINDS):
        lt, dk = BARDING_COLOURS[kind]
        B._SPRITES[B.BARDING0 + k] = _shade(_art(
            ["..........mm..", ".........mmmm.", "........mmdmm.", "........mmmm..", ".......mmmm...",
             "..mmmmmmmmm...", ".mmmmmmmmmm...", "mmdmmmdmmmm...", "mmmmmmmmmm....", "m.d..d...m....",
             "m.........m...", ".........."],
            {"m": lt, "d": dk}, 2, 1))


# --- signs and item frames (stage 2 F) --------------------------------------------------------------------------------
DECOR = dict(SIGN=767, WALL_SIGN=771, ITEM_FRAME=775)  # four each: a standing sign by the way its words face; on a wall
SIGN_OUT = ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1))  # the way the words of sign k face (away from wall k)


def _decor_textures(B) -> dict:  # noqa: ANN001
    hx = _hexc
    T: dict[str, np.ndarray] = {}
    board = B._TEX["oak_planks"].copy()  # a board of light planks, a darker rim round the part that is the sign
    rng = np.random.default_rng(9141)
    for y in range(4, 12):
        board[y, 1:15, :3] = (board[y, 1:15, :3].astype(np.int16) + 10 + rng.integers(-6, 7, (14, 1))).clip(0, 255)
    board[4, 1:15, :3] = board[11, 1:15, :3] = hx("7a5a32")
    board[4:12, 1, :3] = board[4:12, 14, :3] = hx("7a5a32")
    T["sign_board"] = board
    fr = np.zeros((16, 16, 4), np.uint8)  # a frame of birch round a square of leather
    fr[2:14, 2:14, :3], fr[2:14, 2:14, 3] = hx("8a5a32"), 255
    leather = B._pick(np.random.default_rng(9142), ["8a5a32", "7e5230", "966236"], [4, 3, 2])
    fr[4:12, 4:12, :3] = leather[4:12, 4:12]
    wood = B._TEX["birch_planks"]
    for y in range(2, 14):
        for x in range(2, 14):
            if x < 4 or x > 11 or y < 4 or y > 11:
                fr[y, x, :3] = wood[y, x, :3]
    fr[2, 2:14, :3] = fr[13, 2:14, :3] = fr[2:14, 2, :3] = fr[2:14, 13, :3] = hx("9a8460")
    fr[4, 4:12, :3] = fr[4:12, 4, :3] = hx("5a3a20")  # (the shadow of the frame on the leather)
    T["item_frame"] = fr
    return T


def _decor_shapes() -> tuple[dict, dict, dict]:
    t = _T
    shapes, slots, boxes = {}, {}, {}
    wsign = _plate((0, 4.5 * t, t), (1.5 * t, 12.5 * t, 15 * t), (t, 4 * t))
    frame = _plate((0, 2 * t, 2 * t), (t, 14 * t, 14 * t), (2 * t, 2 * t))
    for name, faces, (lo, hi) in (("wsign", wsign, ((0, 4.5 * t, t), (1.5 * t, 12.5 * t, 15 * t))),
                                  ("wframe", frame, ((0, 2 * t, 2 * t), (t, 14 * t, 14 * t)))):
        for k in range(4):
            shapes[f"{name}{k}"] = [(_turn(k, o), _turn(k, u, True), _turn(k, v, True), uv, s) for o, u, v, uv, s in faces]
            a, b = _turn(k, lo), _turn(k, hi)
            boxes[f"{name}{k}"] = (tuple(min(p, q) for p, q in zip(a, b, strict=False)), tuple(max(p, q) for p, q in zip(a, b, strict=False)))
    board = _box6((7.25 * t, 7 * t, t), (8.75 * t, 15 * t, 15 * t), (t, 4 * t, 14 * t, 8 * t), (t, 4 * t, 1.5 * t, 14 * t),
                  (t, 4 * t, 1.5 * t, 8 * t))
    post = _box6((7 * t, 0, 7 * t), (9 * t, 7 * t, 9 * t), (7 * t, 0, 2 * t, 7 * t), (7 * t, 7 * t, 2 * t, 2 * t),
                 (7 * t, 0, 2 * t, 7 * t))
    for name, k in (("ssign_x", 0), ("ssign_z", 2)):  # the board across x (words to +-x), or turned across z
        shapes[name] = [(_turn(k, o), _turn(k, u, True), _turn(k, v, True), uv, s) for o, u, v, uv, s in board + post]
        slots[name] = [4] * 6 + [0] * 6  # (the post: the bark of a log)
        a, b = _turn(k, (7.25 * t, 0, t)), _turn(k, (8.75 * t, 15 * t, 15 * t))
        boxes[name] = (tuple(min(p, q) for p, q in zip(a, b, strict=False)), tuple(max(p, q) for p, q in zip(a, b, strict=False)))
    return shapes, slots, boxes


def _register_decor(B) -> None:  # noqa: ANN001
    from app.arcade.games.blockcraft.blocks2 import _art, _shade

    for name, n in DECOR.items():
        assert all(b not in B.NAMES for b in range(n, n + 4)), n
        setattr(B, name, n)
        setattr(B, name + "S", tuple(range(n, n + 4)))
    for name, img in _decor_textures(B).items():
        B._add(name, img)
    B.TEX_INDEX = {name: i for i, name in enumerate(B.TEXTURES)}
    B.ATLAS = np.stack([B._TEX[n] for n in B.TEXTURES])
    B.ATLAS_RGB = B.ATLAS[..., :3].astype(np.float32)
    B.ATLAS_ALPHA = B.ATLAS[..., 3] > 127
    shapes, slots, boxes = _decor_shapes()
    B.SHAPES2.update(shapes)
    B.SLOTS2.update(slots)
    K, H, TL, TR, M = B.KIND, B.HARDNESS, B.TOOL, B.TIER, B.MATERIAL
    for k in range(4):
        for b, name, shape, hard, pic in ((B.SIGN + k, "Sign", "ssign_x" if k < 2 else "ssign_z", 1.0, "sign_board"),
                                          (B.WALL_SIGN + k, "Sign", f"wsign{k}", 1.0, "sign_board"),
                                          (B.ITEM_FRAME + k, "Item Frame", f"wframe{k}", 0.3, "item_frame")):
            B.NAMES[b] = name
            K[b], H[b], TL[b], TR[b], M[b] = B.K_CROSS, hard, 1, 0, "wood"
            B._faces(b, pic)
            B.THIN2[b] = shape
            B.OUTLINE[b] = boxes[shape]
            B.ATTACH[b] = (0, -1, 0) if b in B.SIGNS else WALLS[k]
            B._BASE[b] = B.ITEM_FRAME if b in B.ITEM_FRAMES else B.SIGN
            t = B.FACE_TEX[b, 4]
            B.AVG_COLOUR[b] = B.ATLAS_RGB[t][B.ATLAS_ALPHA[t]].mean(0)
        B.FACE_TEX[B.SIGN + k, 0] = B.TEX_INDEX["oak_log"]
    every = (*B.SIGNS, *B.WALL_SIGNS, *B.ITEM_FRAMES)
    B.ALL_SIGNS = frozenset((*B.SIGNS, *B.WALL_SIGNS))
    B.STIFF = B.STIFF + every
    B.USE2 = frozenset({*B.USE2, *every})
    B.PLACEABLE |= {B.SIGN, B.ITEM_FRAME}
    B.CREATIVE_ITEMS += [B.SIGN, B.ITEM_FRAME]
    B._SPRITES[B.SIGN] = _shade(_art(
        ["bbbbbbbbbbbbbb", "bllllllllllllb", "blddlddddldllb", "bllllllllllllb", "bldddlldddlllb", "bllllllllllllb",
         "bbbbbbbbbbbbbb", "......pp......", "......pp......", "......pp......", "......pp......", "......pp......"],
        {"b": "7a5a32", "l": "c8a46a", "d": "8a6a3e", "p": "6a4a2a"}, 2, 1))
    B._SPRITES[B.ITEM_FRAME] = _shade(_art(
        ["wwwwwwwwwwww", "wwwwwwwwwwww", "wwkkkkkkkkww", "wwkllllllkww", "wwklllllllww", "wwklllllllww",
         "wwklllllllww", "wwklllllllww", "wwklllllllww", "wwwwwwwwwwww", "wwwwwwwwwwww"],
        {"w": "d8c898", "k": "5a3a20", "l": "8a5a32"}, 3, 2))


__all__ = ["BLOCKS", "BREW_BLOCKS", "BREW_ITEMS", "DECOR", "ITEMS3", "MACHINES", "SIGN_OUT", "TRADE_BLOCKS", "WALL", "WALLS",
           "register"]
