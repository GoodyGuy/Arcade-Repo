"""The blocks of stage 3 (blocks3.py calls ``register`` as it finishes): what the reworked lands are covered with, and
the Verge's own.

* **Podzol**: the floor of old needle woods: dark earth under a mat of brown needles.
* **Pebbles** and a **Moss Carpet**: loose stones and a thin mat of moss lying flat on the ground.
* **Hanging Roots**: pale roots hanging under a ledge or an isle (they fall when what holds them goes).
* **Embercap**: a small glowing fungus of the Deep's fungal forests.
* **Duskbloom**: the pale flower of the Verge (it glows a little), and **Gloam Sand**, the Verge's ashen ground.
* **Riftstone**: the dark, veined floor of the Sovereign's arena; nothing breaks it."""

from __future__ import annotations

import numpy as np

BLOCKS = dict(PODZOL=780, PEBBLES=781, MOSS_CARPET=782, HANGING_ROOTS=783, EMBERCAP=784, DUSKBLOOM=785,
              GLOAM_SAND=786, RIFTSTONE=787)
NAMES = {"PODZOL": "Podzol", "PEBBLES": "Pebbles", "MOSS_CARPET": "Moss Carpet", "HANGING_ROOTS": "Hanging Roots",
         "EMBERCAP": "Embercap", "DUSKBLOOM": "Duskbloom", "GLOAM_SAND": "Gloam Sand", "RIFTSTONE": "Riftstone"}
_WHOLE = {"PODZOL": (0.5, 2, 0, "grass"), "GLOAM_SAND": (0.6, 2, 0, "sand"), "RIFTSTONE": (-1.0, 0, 9, "stone")}
_PLANTS = {"HANGING_ROOTS": "grass", "EMBERCAP": "grass", "DUSKBLOOM": "grass"}
_FLAT = {"PEBBLES": "gravel", "MOSS_CARPET": "grass"}
EMIT = {"EMBERCAP": 7, "DUSKBLOOM": 6, "RIFTSTONE": 2}
# pebbles: small stones (x, z, width, depth, height in sixteenths), and the four heaps made of them (mesher.py picks
# one by where the pebbles lie, so a spot always shows the same heap); the stones are shared, so few faces are new
_STONES = ((3, 3, 3, 2, 2), (9, 2, 2, 2, 1), (6, 7, 3, 3, 2), (11, 9, 3, 2, 1), (3, 11, 2, 2, 1), (8, 12, 2, 3, 2))
_HEAPS = ((0, 2, 3, 4), (1, 2, 5), (0, 1, 3, 5), (1, 2, 4))


def _hexc(c: str) -> np.ndarray:
    return np.array([int(c[k:k + 2], 16) for k in (0, 2, 4)], np.uint8)


def _textures(B) -> dict:  # noqa: ANN001
    from app.arcade.games.blockcraft.blocks2 import _art

    T: dict[str, np.ndarray] = {}
    R = np.random.default_rng
    # podzol: brown needles over dark earth, a few twigs
    top = B._pick(R(9401), ["5a3e22", "6e4c2a", "4a321c", "7a5a34", "3e2a18"], [5, 4, 4, 2, 2])
    rng = R(9402)
    for _ in range(10):  # needles lying every way
        y, x = int(rng.integers(0, 16)), int(rng.integers(0, 14))
        top[y, x:x + 3] = _hexc("8a6a3a") if rng.random() < 0.5 else _hexc("4e3a20")
    T["podzol_top"] = B._rgba(top)
    side = B._TEX["dirt"][..., :3].astype(np.float32) * 0.86
    side[:3] = top[:3]
    side[3, ::2] = top[3, ::2]
    T["podzol_side"] = B._rgba(side)
    # pebbles: a few grey stones on nothing, with a dark lower edge
    peb = np.zeros((16, 16, 4), np.uint8)
    rng = R(9403)
    for _ in range(7):
        y, x = int(rng.integers(2, 14)), int(rng.integers(1, 14))
        w = int(rng.integers(1, 3))
        c = _hexc(["8c8a84", "a09c94", "6e6c66", "b4b0a6"][int(rng.integers(4))])
        peb[y:y + 1 + (w > 1), x:x + w + 1, :3] = c
        peb[y:y + 1 + (w > 1), x:x + w + 1, 3] = 255
        peb[min(y + 1 + (w > 1), 15), x:x + w + 1, :3] = _hexc("4a4844")
        peb[min(y + 1 + (w > 1), 15), x:x + w + 1, 3] = 255
    T["pebbles"] = peb
    # moss carpet: the moss block's face, with a ragged edge
    moss = B._TEX["moss"].copy() if "moss" in B._TEX else B._rgba(B._pick(R(9404), ["4a7a2a", "5a8a34", "3e6a22"]))
    edge = R(9405).random((16, 16)) < 0.35
    rim = np.zeros((16, 16), bool)
    rim[0], rim[15], rim[:, 0], rim[:, 15] = True, True, True, True
    moss[rim & edge, 3] = 0
    T["moss_carpet"] = moss
    # hanging roots: pale strands from the top, forking, thinning out
    T["hanging_roots"] = _art(["s.s..ss..s.s..s.", "s.s...s..s.s..s.", ".s.s..s.s..s.s..", ".s.s.s..s..s..s.",
                               ".s..s...s.s...s.", "..s.s..s..s..s..", "..s..s.s..s..s..", "..s..s.s...s.s..",
                               "...s.s..s..s.s..", "...s..s.s..s..s.", "...s..s..s.s..s.", "....s.s..s..s...",
                               "....s..s.s..s...", ".....s.s..s.....", ".....s..s.s.....", "......s..s......"],
                              {"s": "c8b48a"})
    T["hanging_roots"][::3, ::2, :3] = (T["hanging_roots"][::3, ::2, :3].astype(np.float32) * 0.78).astype(np.uint8)
    # embercap: a squat orange-red cap on a short pale stalk, bright specks
    T["embercap"] = _art(["....oooooo......", "...oohyhooo.....", "..ooyoooohoo....", "..oooooooooo....",
                          "...ssssssss.....", ".......ss.......", ".......ss.......", ".......ss......."],
                         {"o": "e05a1e", "h": "ffd080", "y": "ffb04a", "s": "f0d8b0"}, 8)
    # duskbloom: a pale violet bell on a thin dark stem
    T["duskbloom"] = _art(["......pp........", ".....pwwp.......", "....pwppwp......", "....ppvvpp......",
                           ".....p..p.......", "......gg........", ".......g........", "....gg.g........",
                           ".....ggg........", ".......g..gg....", ".......ggg......", ".......g........"],
                          {"p": "c8a0ff", "w": "f4ecff", "v": "8a5ad0", "g": "3a5a46"}, 4)
    # gloam sand: ashen lilac grains
    gs = B._pick(R(9406), ["8a8094", "9a90a4", "7a7084", "aaa0b4", "6a6074"], [5, 4, 4, 2, 1])
    T["gloam_sand"] = B._rgba(gs)
    # riftstone: near-black stone with violet veins that branch
    rs = B._pick(R(9407), ["1e1a26", "26202e", "181420", "2e2838"], [4, 4, 3, 1])
    rng = R(9408)
    for _ in range(3):
        y, x = int(rng.integers(0, 16)), 0
        while x < 16:
            rs[y % 16, x] = _hexc("9a6ae0")
            if rng.random() < 0.4:
                rs[(y + 1) % 16, x] = _hexc("5a3a90")
            y += int(rng.integers(-1, 2))
            x += 1
    T["riftstone"] = B._rgba(rs)
    return T


def register(B) -> None:  # noqa: ANN001
    """Add the blocks of stage 3 to blocks.py."""
    for name, n in BLOCKS.items():
        assert n not in B.NAMES, n
        setattr(B, name, n)
        B.NAMES[n] = NAMES[name]
    for name, img in _textures(B).items():
        B._add(name, img)
    B.TEX_INDEX = {name: i for i, name in enumerate(B.TEXTURES)}
    B.ATLAS = np.stack([B._TEX[n] for n in B.TEXTURES])
    B.ATLAS_RGB = B.ATLAS[..., :3].astype(np.float32)
    B.ATLAS_ALPHA = B.ATLAS[..., 3] > 127
    K, H, TL, TR, M = B.KIND, B.HARDNESS, B.TOOL, B.TIER, B.MATERIAL
    for name, (hard, tool, tier, mat) in _WHOLE.items():
        b = BLOCKS[name]
        K[b], H[b], TL[b], TR[b], M[b] = B.K_OPAQUE, hard, tool, tier, mat
        B.OPAQUE[b] = B.SOLID[b] = True
    B._faces(B.PODZOL, "podzol_side", "podzol_top", "dirt")
    B._faces(B.GLOAM_SAND, "gloam_sand")
    B._faces(B.RIFTSTONE, "riftstone")
    for name, mat in {**_PLANTS, **_FLAT}.items():
        b = BLOCKS[name]
        K[b], H[b], M[b] = B.K_CROSS, 0.0, mat
        B._faces(b, name.lower())
        B.ATTACH[b] = (0, 1, 0) if name == "HANGING_ROOTS" else (0, -1, 0)
    B.HANGING = (*B.HANGING, B.HANGING_ROOTS) if isinstance(B.HANGING, tuple) else B.HANGING | {B.HANGING_ROOTS}
    from app.arcade.games.blockcraft.blocks2 import _boxes

    t = 1 / 16
    stones = []
    for x, z, w, d, h in _STONES:  # (each with a patch of the stone picture of its own: not all the same corner)
        stones.append([(o, u, v, (r[0] + x * t, r[1] + z * t, r[2], r[3]), sh)
                       for o, u, v, r, sh in _boxes((x * t, 0, z * t), ((x + w) * t, h * t, (z + d) * t), skip=(3,))])
    for k, heap in enumerate(_HEAPS):
        B.SHAPES2[f"pebbles{k}"] = [f for i in heap for f in stones[i]]
        B.SLOTS2[f"pebbles{k}"] = [0] * len(B.SHAPES2[f"pebbles{k}"])
    B.THIN2 = {**B.THIN2, B.PEBBLES: "pebbles0", B.MOSS_CARPET: "flat0"}
    B.FACE_TEX[B.PEBBLES, [0, 1, 2, 3, 5]] = B.TEX_INDEX["stone"]  # (the stones; the picture of the item stays)
    lo = (min(s[0] for s in _STONES) * t, 0, min(s[1] for s in _STONES) * t)
    hi = (max(s[0] + s[2] for s in _STONES) * t, max(s[4] for s in _STONES) * t, max(s[1] + s[3] for s in _STONES) * t)
    B.OUTLINE = {**getattr(B, "OUTLINE", {}), B.PEBBLES: (lo, hi)}  # (the box round every heap)
    B.STIFF = B.STIFF + (B.PEBBLES, B.MOSS_CARPET)
    for name, v in EMIT.items():
        B.EMIT[BLOCKS[name]] = v
    B.GLOW_PLANTS = B.GLOW_PLANTS + (B.EMBERCAP, B.DUSKBLOOM)
    B.SOILS = B.SOILS + (B.PODZOL,)
    for b in BLOCKS.values():
        t = B.FACE_TEX[b, 2]
        a = B.ATLAS_ALPHA[t]
        B.AVG_COLOUR[b] = B.ATLAS_RGB[t][a].mean(0) if a.any() else (128, 128, 128)
    B.DROPS2.update({B.PODZOL: [(B.DIRT, 1)], B.HANGING_ROOTS: []})
    B.PLACEABLE |= {B.PODZOL, B.PEBBLES, B.MOSS_CARPET, B.EMBERCAP, B.DUSKBLOOM, B.GLOAM_SAND, B.HANGING_ROOTS,
                    B.RIFTSTONE}  # (riftstone in creative, as bedrock: nothing but creative breaks either)
    B.CREATIVE_ITEMS += [B.PODZOL, B.PEBBLES, B.MOSS_CARPET, B.HANGING_ROOTS, B.EMBERCAP, B.DUSKBLOOM, B.GLOAM_SAND,
                         B.RIFTSTONE]


__all__ = ["BLOCKS", "NAMES", "register"]
