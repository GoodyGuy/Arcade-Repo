"""BlockCraft's second overworld generator: the land of worlds whose rules say ``gen`` 2.

It is the first generator's land (worldgen.py: continents, climate, rivers, caves, ores, hamlets) with more made of
it: twenty-two more biomes and sea kinds chosen by a second pair of slow noises inside the old climate bands, new
landforms (stepped high peaks, dunes, canyons with a river in them, volcano cones, forest hills, sea trenches, reef
flats), their own trees and plants, ponds and oases, geodes underground, and small buildings with an old chest.
A world made before generators had versions never gets this one, so nothing of an old world changes: what was saved
stays, and its unexplored land is made by the generator it was started with (no seam at the edge of what was seen).

The Sky Isles of such a world get three more kinds of isle (``IslesGenerator2``)."""

from __future__ import annotations

import threading

import numpy as np

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import realms as R
from app.arcade.games.blockcraft import worldgen as W
from app.arcade.games.blockcraft.worldgen import (BIOME_NAMES, HEIGHT, MARGIN, RSIZE, SEA, Generator, _disc,
                                                  _smoothstep, _template, _vines, hash01)

NEW_NAMES = ("jungle", "bamboo_jungle", "high_peaks", "alpine_meadow", "tundra", "snowy_taiga", "blossom_grove",
             "mangrove_swamp", "mushroom_glade", "volcanic_badlands", "canyon", "giant_forest", "steppe", "dunes",
             "flower_plains", "forest_hills", "rocky_coast", "warm_reef", "lagoon", "kelp_forest", "cold_ocean",
             "deep_trench")
NAMES2 = BIOME_NAMES + NEW_NAMES
(JUNGLE, BAMBOO_JUNGLE, HIGH_PEAKS, ALPINE, TUNDRA, SNOWY_TAIGA, BLOSSOM, MANGROVE, GLADE, VOLCANIC, CANYON, GIANTS,
 STEPPE, DUNES, FLOWER_PLAINS, FOREST_HILLS, ROCKY_COAST, WARM_REEF, LAGOON, KELP_FOREST, COLD_OCEAN,
 DEEP_TRENCH) = range(len(BIOME_NAMES), len(NAMES2))
OCEANS = (W.OCEAN, W.FROZEN_OCEAN, WARM_REEF, LAGOON, KELP_FOREST, COLD_OCEAN, DEEP_TRENCH)
POND_CELL, SITE_CELL = 40, 112
W._SOFT[[B.ORCHID, B.EDELWEISS, B.LUPINE, B.HEATHER, B.PETALS, B.BERRY_BUSH, B.BERRY_BUSH_RIPE, B.BAMBOO,
         B.CATTAIL]] = True
if len(R._ISLE_TOP) == 3:  # the three more kinds of isle (the first generator never asks for them)
    R._ISLE_TOP = np.array([*R._ISLE_TOP, B.SUNMOSS, B.FROSTMOSS, B.VIOLETMOSS], np.uint16)
SUN_MEADOWS, FROST_ISLES, VIOLET_GARDENS = 3, 4, 5


# --- trees ------------------------------------------------------------------------------------------------------------

def _giant_kapok(height: int, rng: np.random.Generator) -> tuple:
    """A jungle giant: a trunk of four logs with roots spread at its foot, a wide crown, vines hanging far down."""
    cells: dict = {}
    top = height - 1
    for ly, rad in ((top - 3, 2.8), (top - 2, 4.0), (top - 1, 4.4), (top, 3.8), (top + 1, 2.6), (top + 2, 1.4)):
        _disc(cells, 0.5, ly, 0.5, rad, B.KAPOK_LEAVES, rng, 0.3)
    for frac in (0.5, 0.72):
        y = int(height * frac)
        sx, sz = ((2, 0), (-1, 1), (1, 2), (0, -1))[int(rng.integers(0, 4))]
        _disc(cells, sx + 0.5 * np.sign(sx), y, sz + 0.5 * np.sign(sz), 2.2, B.KAPOK_LEAVES, rng, 0.2)
        cells[sx, y, sz] = B.KAPOK_LOG
    _vines(cells, rng, 0.5, 10)
    for y in range(height):
        for dx in (0, 1):
            for dz in (0, 1):
                cells[dx, y, dz] = B.KAPOK_LOG
    for dx, dz in ((-1, 0), (2, 1), (0, -1), (1, 2), (-1, 1), (2, 0)):
        for y in range(int(rng.integers(0, 4))):
            cells[dx, y, dz] = B.KAPOK_LOG
    for y in range(2, height - 5):  # vines up the trunk: a way to climb it
        if rng.random() < 0.8:
            cells[-1, y, 0] = B.VINE
    return _template(cells, B.KAPOK_LOG)


def _redwood(height: int, rng: np.random.Generator) -> tuple:
    cells: dict = {}
    base = int(height * 0.42)
    for y in range(base, height + 2):
        t = (y - base) / max(height + 1 - base, 1)
        rad = 1.6 + (1 - t) * 2.8 * (0.75 + 0.25 * ((y - base) % 3 == 0))
        _disc(cells, 0.5, y, 0.5, rad, B.REDWOOD_LEAVES, rng, 0.2 if t < 0.8 else 0.0)
    for y in range(height - 2):  # (the crown closes over the top of the trunk)
        for dx in (0, 1):
            for dz in (0, 1):
                cells[dx, y, dz] = B.REDWOOD_LOG
    return _template(cells, B.REDWOOD_LOG)


def _blossom_tree(height: int, rng: np.random.Generator, hive: bool) -> tuple:
    cells: dict = {}
    top = height - 1
    for ly, rad in ((top - 2, 2.4), (top - 1, 3.1), (top, 2.8), (top + 1, 1.7)):
        _disc(cells, 0, ly, 0, rad, B.BLOSSOM_LEAVES, rng, 0.3)
    for y in range(height):
        cells[0, y, 0] = B.BIRCH_LOG
    if hive:
        cells[1, top - 3, 0] = B.HIVE
    return _template(cells, B.BIRCH_LOG)


def _oak_hive(height: int, rng: np.random.Generator) -> tuple:
    offs, blocks, is_log = W._round_tree(height, B.OAK_LOG, B.OAK_LEAVES, rng)
    cells = {tuple(int(v) for v in o): int(b) for o, b in zip(offs, blocks, strict=False)}
    cells[1, height - 5 if height > 5 else 1, 0] = B.HIVE
    return _template(cells, B.OAK_LOG)


def _mushroom(height: int, red: bool, rng: np.random.Generator) -> tuple:
    cells: dict = {}
    top = height - 1
    cap = B.RED_CAP if red else B.BROWN_CAP
    if red:  # a dome
        _disc(cells, 0, top + 1, 0, 1.6, cap, rng)
        for ly in (top, top - 1):
            _disc(cells, 0, ly, 0, 2.6, cap, rng)
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    cells.pop((dx, ly, dz), None)
    else:  # a wide flat cap
        _disc(cells, 0, top + 1, 0, 3.4, cap, rng)
    for y in range(height + (0 if red else 1)):
        cells[0, y, 0] = B.MUSHROOM_STEM
    return _template(cells, B.MUSHROOM_STEM)


def _palm(height: int, rng: np.random.Generator) -> tuple:
    cells: dict = {}
    lx, lz = ((1, 0), (-1, 0), (0, 1), (0, -1))[int(rng.integers(0, 4))]
    bend = height // 2
    tx, tz = lx, lz
    for y in range(height):
        cells[(lx if y >= bend else 0), y, (lz if y >= bend else 0)] = B.PALM_LOG
    cells[0, bend, 0] = B.PALM_LOG
    top = height
    cells[tx, top, tz] = B.PALM_LEAVES
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        for k in (1, 2, 3):
            cells[tx + dx * k, top - (k == 3), tz + dz * k] = B.PALM_LEAVES
    for dx, dz in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        cells[tx + dx, top, tz + dz] = B.PALM_LEAVES
        cells[tx + 2 * dx, top - 1, tz + 2 * dz] = B.PALM_LEAVES
    return _template(cells, B.PALM_LOG)


def _charred(height: int, rng: np.random.Generator) -> tuple:
    cells = {(0, y, 0): B.CHARRED_LOG for y in range(height)}
    dx, dz = ((1, 0), (-1, 0), (0, 1), (0, -1))[int(rng.integers(0, 4))]
    cells[dx, height - 2, dz] = B.CHARRED_LOG
    return _template(cells, B.CHARRED_LOG)


def _templates() -> dict:
    rng = np.random.default_rng(5151)
    return {
        "giant_kapok": [_giant_kapok(h, rng) for h in (20, 22, 24, 26, 28, 31)],
        "redwood": [_redwood(h, rng) for h in (22, 25, 27, 29, 31, 34)],
        "blossom": [_blossom_tree(h, rng, k in (0, 3)) for k, h in enumerate((5, 5, 6, 6, 7, 7))],
        "oak_hive": [_oak_hive(h, rng) for h in (5, 6, 6, 7, 7, 7)],
        "mushroom_red": [_mushroom(h, True, rng) for h in (4, 5, 5, 6, 6, 7)],
        "mushroom_brown": [_mushroom(h, False, rng) for h in (4, 4, 5, 5, 6, 7)],
        "palm": [_palm(h, rng) for h in (5, 6, 6, 7, 7, 8)],
        "charred": [_charred(h, rng) for h in (3, 3, 4, 4, 5, 6)],
    }


TREES2 = _templates()
# biome -> (trees to a 4 x 4 cell, ((share, kind), ...)): kinds of TREES2 or of the first generator's trees
_WOODS = {
    JUNGLE: (0.6, ((0.3, "giant_kapok"), (0.75, "kapok"), (1.0, "oak"))),
    BAMBOO_JUNGLE: (0.12, ((0.2, "giant_kapok"), (1.0, "kapok"))),
    BLOSSOM: (0.3, ((1.0, "blossom"),)),
    GLADE: (0.16, ((0.5, "mushroom_red"), (0.9, "mushroom_brown"), (1.0, "blackwood"))),
    GIANTS: (0.42, ((0.55, "redwood"), (1.0, "spruce"))),
    SNOWY_TAIGA: (0.4, ((1.0, "spruce"),)),
    TUNDRA: (0.012, ((1.0, "spruce"),)),
    STEPPE: (0.012, ((1.0, "acacia"),)),
    ALPINE: (0.035, ((1.0, "spruce"),)),
    FOREST_HILLS: (0.5, ((0.6, "oak"), (0.9, "birch"), (1.0, "oak_hive"))),
    FLOWER_PLAINS: (0.025, ((0.5, "oak_hive"), (1.0, "oak"))),
    MANGROVE: (0.34, ((1.0, "mangrove"),)),
    VOLCANIC: (0.03, ((1.0, "charred"),)),
}
_TREE_SOIL = np.zeros(B.NB, bool)
_TREE_SOIL[[B.GRASS, B.SNOWY_GRASS, B.DRY_GRASS, B.MARSH_GRASS, B.MUD, B.MYCELIUM, B.ASH, B.SCORIA, B.DIRT]] = True
_PLANT_SOIL = np.zeros(B.NB, bool)
_PLANT_SOIL[[B.GRASS, B.SNOWY_GRASS, B.DRY_GRASS, B.MARSH_GRASS, B.MUD, B.MYCELIUM, B.MOSS, B.DIRT]] = True
_LOGS = np.zeros(B.NB, bool)
_LOGS[[B.OAK_LOG, B.BIRCH_LOG, B.SPRUCE_LOG, B.ACACIA_LOG, B.KAPOK_LOG, B.BLACKWOOD_LOG, B.MANGROVE_LOG, B.PALM_LOG,
       B.REDWOOD_LOG, B.CHARRED_LOG, B.MUSHROOM_STEM, *B.LEAVES, B.RED_CAP, B.BROWN_CAP, B.HIVE, B.VINE]] = True
_LOGS |= B.KIND == B.K_CROSS


def _stamp_trees(blk: np.ndarray, x0: int, z0: int, x: np.ndarray, h: np.ndarray, z: np.ndarray, tpl: tuple) -> None:
    """One tree on each (x, z) whose ground is at h (world coordinates): the first generator's way of placing."""
    S, H = RSIZE, HEIGHT
    offs, blocks, is_log = tpl
    px = (x - x0)[:, None] + offs[None, :, 0]
    py = (h + 1)[:, None] + offs[None, :, 1]
    pz = (z - z0)[:, None] + offs[None, :, 2]
    b = np.broadcast_to(blocks, px.shape)
    lg = np.broadcast_to(is_log, px.shape)
    inside = (px >= 0) & (px < S) & (pz >= 0) & (pz < S) & (py < H - 1) & (py > 0)
    px, py, pz, b, lg = px[inside], py[inside], pz[inside], b[inside], lg[inside]
    free = lg | W._SOFT[blk[px, pz, py]]
    blk[px[free], pz[free], py[free]] = b[free]


class Generator2(Generator):
    """The overworld of worlds with generator 2."""

    names = NAMES2
    version = 2

    def __init__(self, seed: int) -> None:
        super().__init__(seed)
        self._tl = threading.local()  # (helper threads share one generator: the last region's columns, each its own)
        self._spots: dict = {}

    # --- columns ---------------------------------------------------------------------------------------------------

    def _cones(self, X: np.ndarray, Z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Volcano cones, one at most to a square of 64 blocks: (how high a column stands in one, in its crater)."""
        cell = 64
        gx, gz = np.floor(X / cell).astype(np.int64), np.floor(Z / cell).astype(np.int64)
        best = np.zeros(X.shape, np.float32)
        crater = np.zeros(X.shape, bool)
        s = self.salt + 360
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                cx, cz = gx + di, gz + dj
                r = [hash01(cx, cz, s + k) for k in range(4)]
                px, pz = (cx + 0.25 + 0.5 * r[0]) * cell, (cz + 0.25 + 0.5 * r[1]) * cell
                rad, hh = 15 + 9 * r[2], 16 + 15 * r[3]
                d = np.hypot(X - px, Z - pz)
                on = hash01(cx, cz, s + 7) < 0.6
                rim = 0.2 * rad
                v = hh * np.clip(1 - d / rad, 0, 1)
                v = np.where(d < rim, hh * 0.8 - 5 + 2 * d / rim, v)  # the crater: a bowl in the top
                v = np.where(on, v, 0).astype(np.float32)
                crater |= on & (d < rim * 0.8)
                best = np.maximum(best, v)
        return best, crater

    def columns(self, X: np.ndarray, Z: np.ndarray) -> dict:
        col = super().columns(X, Z)
        n, S_ = self.noise, _smoothstep
        temp, humid, c, mnt, hills, cut = (col[k] for k in ("temp", "humid", "c", "mnt", "hills", "cut"))
        old = col["biome"]
        h0 = col["h"]
        h = h0.astype(np.float32)
        zero = np.zeros(h.shape, np.float32)
        w = n.fbm2(X / 170 + 4000, Z / 170 + 4000, 2)
        w2 = n.fbm2(X / 150 + 4100, Z / 150 + 4100, 2)
        fine = n.fbm2(X / 9 + 4150, Z / 9 + 4150, 2)
        inland, lowland, dry_bank = S_(0.03, 0.09, c), 1 - S_(0.12, 0.4, mnt), 1 - cut
        # high peaks: the tallest ranges stand higher still, in steps with cliffs between them
        peaks = S_(0.58, 0.82, mnt) * S_(SEA + 14, SEA + 30, h)
        if float(peaks.max()) > 0.01:
            r2 = np.clip(1 - np.abs(n.fbm2(X / 60 + 4200, Z / 60 + 4200, 3)) * 2.4, 0, 1)
            h = h + peaks * (r2 * r2 * 20 + 5)
            f = h / 6.0
            fl = np.floor(f)
            h = h + ((fl + S_(0.7, 1.0, f - fl)) * 6.0 - h) * peaks * 0.85
        # forest hills
        fh = S_(0.04, 0.13, -w2) * inland * lowland * dry_bank
        h = h + fh * np.maximum(hills, 0) * 26
        # dunes: long waves of sand across the desert
        dune = S_(0.15, 0.19, temp) * S_(0.05, 0.02, humid) * inland * lowland * dry_bank * S_(0.03, 0.12, w)
        if float(dune.max()) > 0.01:
            ph = (X * 0.8 + Z * 0.45) / 7.0 + n.fbm2(X / 40 + 4250, Z / 40 + 4250, 2) * 6
            h = h + dune * np.abs(np.sin(ph)) ** 1.5 * 5.5
        # canyon lands: a table of banded clay with a gorge cut through it down to a river
        canyon = S_(0.10, 0.14, temp) * S_(0.17, 0.11, humid) * inland * lowland * S_(-0.09, -0.18, w)
        if float(canyon.max()) > 0.01:
            k = np.abs(n.fbm2(X / 120 + 4300, Z / 120 + 4300, 3))
            table = h + canyon * (10 + 4 * S_(0.0, 0.04, n.fbm2(X / 50 + 4350, Z / 50 + 4350, 2)))
            h = table + (np.minimum(table, SEA - 2) - table) * canyon * S_(0.075, 0.03, k)
        # volcanic badlands: cones with a crater
        volc = S_(0.04, 0.1, temp) * S_(0.15, 0.24, w2) * inland * lowland * dry_bank * (1 - canyon)
        crater = np.zeros(h.shape, bool)
        if float(volc.max()) > 0.01:
            cone, crater = self._cones(X, Z)
            h = h + volc * (cone + fine * 3)
            crater &= volc > 0.85
        # the sea: trenches in the deep, reef flats in warm shallows
        trench = S_(-0.2, -0.32, c) * S_(0.10, 0.03, np.abs(n.fbm2(X / 160 + 4400, Z / 160 + 4400, 2)))
        h = h - trench * 20
        reef = S_(0.09, 0.14, temp) * S_(-0.30, -0.08, c) * S_(0.0, -0.03, c)
        if float(reef.max()) > 0.01:
            h = h + ((SEA - 6 + n.fbm2(X / 14 + 4500, Z / 14 + 4500, 2) * 7) - h) * reef * 0.8
        # rocky coasts: the shore broken into ledges and tide pools
        rocky = (old == W.BEACH) & (w2 < -0.07) & (c >= 0)
        h = np.where(rocky, h + np.clip(fine * 22, -2, 5), h)
        h = np.clip(np.round(h), 6, HEIGHT - 12).astype(np.int32)
        # --- the biomes ---
        biome = old.copy()
        isin = np.isin
        biome[(old == W.RAINFOREST) & (w > -0.1)] = JUNGLE
        biome[(old == W.RAINFOREST) & (w > 0.17)] = BAMBOO_JUNGLE
        biome[(old == W.SNOWY) & (w < -0.03)] = TUNDRA
        biome[(old == W.TAIGA) & (w > 0.07)] = GIANTS
        biome[(old == W.TAIGA) & (temp < -0.27)] = SNOWY_TAIGA
        biome[isin(old, (W.FOREST, W.BIRCH_FOREST)) & (fh > 0.5) & (hills > 0.04)] = FOREST_HILLS
        biome[isin(old, (W.FOREST, W.BIRCH_FOREST, W.MEADOW)) & (w > 0.12) & (temp > -0.1)] = BLOSSOM
        biome[isin(old, (W.FOREST, W.BIRCH_FOREST, W.OLD_GROWTH)) & (w < -0.14)] = GLADE
        biome[(old == W.PLAINS) & (w > 0.11)] = FLOWER_PLAINS
        biome[isin(old, (W.PLAINS, W.SAVANNA)) & (w < -0.09) & (humid < 0.03)] = STEPPE
        biome[(old == W.MARSH) & (temp > 0.02)] = MANGROVE
        biome[(old == W.DESERT) & (dune > 0.5)] = DUNES
        landish = ~isin(old, (W.OCEAN, W.FROZEN_OCEAN, W.BEACH, W.MARSH, W.MOUNTAINS))
        biome[(canyon > 0.5) & landish] = CANYON
        biome[(volc > 0.5) & landish] = VOLCANIC
        biome[(old == W.MOUNTAINS) & (peaks > 0.35)] = HIGH_PEAKS
        biome[(mnt > 0.2) & (mnt <= 0.45) & (h > SEA + 13) &
              isin(biome, (W.PLAINS, W.FOREST, W.MEADOW, W.BIRCH_FOREST, FLOWER_PLAINS, FOREST_HILLS))] = ALPINE
        biome[rocky] = ROCKY_COAST
        sea = old == W.OCEAN
        biome[sea & (temp > 0.09)] = WARM_REEF
        biome[sea & (temp > 0.0) & (temp <= 0.09)] = LAGOON
        biome[sea & (temp > -0.12) & (temp <= 0.0)] = KELP_FOREST
        biome[sea & (temp <= -0.12)] = COLD_OCEAN
        biome[sea & (trench > 0.5)] = DEEP_TRENCH
        # --- the soil ---
        top, filler, depth, band, sandy = col["top"], col["filler"], col["depth"], col["band"], col["sandy"]
        g = np.gradient(h.astype(np.float32)) if h.ndim == 2 and min(h.shape) > 1 else (zero, zero)
        steep = (np.abs(g[0]) + np.abs(g[1])) > 2.2
        cold = temp < -0.17
        m = biome == HIGH_PEAKS
        top[m] = np.where(steep[m], np.where(w2[m] > 0.06, B.GRANITE, B.SLATE), B.STONE)
        filler[m] = B.STONE
        top[m & ~steep & (h > SEA + 38 - cold * 12)] = B.SNOW
        m = biome == ALPINE
        top[m], filler[m] = np.where(steep[m], B.STONE, B.GRASS), B.DIRT
        m = biome == TUNDRA
        top[m] = np.where(fine[m] > 0.12, B.SNOW, B.SNOWY_GRASS)
        top[biome == GLADE] = B.MYCELIUM
        top[biome == STEPPE] = B.DRY_GRASS
        m = biome == VOLCANIC
        top[m] = np.where(np.abs(fine[m] - 0.1) < 0.018, B.MAGMA, np.where(fine[m] > 0.02, B.SCORIA, np.where(fine[m] > -0.14,
                                                                                               B.BASALT, B.ASH)))
        filler[m] = B.BASALT
        depth[m] = 7
        top[m & crater] = B.MAGMA
        m = biome == CANYON
        band[m], sandy[m] = True, False
        top[m] = np.where(steep[m], B.TERRACOTTA, B.RED_SAND)
        filler[m] = B.TERRACOTTA
        depth[m] = np.clip(h[m] - SEA + 5, 4, 70)
        m = biome == ROCKY_COAST
        top[m], filler[m], sandy[m] = np.where(fine[m] > 0.05, B.STONE, B.GRAVEL), B.STONE, False
        under = h < SEA
        m = (biome == WARM_REEF) & under
        top[m], filler[m] = B.SAND, B.SAND
        m = (biome == COLD_OCEAN) & under
        top[m] = np.where(fine[m] > 0.1, B.STONE, B.GRAVEL)
        m = (biome == DEEP_TRENCH) & under
        top[m] = np.where(fine[m] > 0.2, B.VENT_STONE, np.where(fine[m] > -0.05, B.BASALT, B.GRAVEL))
        filler[m] = B.BASALT
        m = (biome == CANYON) & under
        top[m], filler[m] = B.GRAVEL, B.TERRACOTTA
        col.update({"h": h, "biome": biome, "crater": crater, "fine": fine, "w": w, "old": old})
        if X.shape == (RSIZE + 2 * MARGIN, RSIZE + 2 * MARGIN):
            self._tl.col = col
        return col

    def find_spawn(self) -> tuple[float, float, float]:
        """Dry green land near the middle of the world, on level ground, not in a wood too thick to see out of."""
        xs = np.arange(-320, 321, 8, dtype=np.float32)
        X, Z = np.meshgrid(xs, xs, indexing="ij")
        col = self.columns(X, Z)
        ok = (col["h"] > SEA + 1) & (col["top"] == B.GRASS) & \
            np.isin(col["biome"], (W.PLAINS, W.FOREST, W.BIRCH_FOREST, W.MEADOW, FLOWER_PLAINS, BLOSSOM))
        if not ok.any():
            return super().find_spawn()
        d = X * X + Z * Z + np.where(ok, 0, 1e12)
        i = np.unravel_index(int(np.argmin(d)), d.shape)
        return float(X[i]) + 0.5, float(col["h"][i]) + 1.0, float(Z[i]) + 0.5

    # --- a region --------------------------------------------------------------------------------------------------

    def region(self, rx: int, rz: int) -> tuple[np.ndarray, np.ndarray]:
        blk, biome = super().region(rx, rz)
        col = self._tl.col
        S, M = RSIZE, MARGIN
        x0, z0 = rx * S, rz * S
        inner = (slice(M, M + S), slice(M, M + S))
        h = col["h"][inner]
        crater = col["crater"][inner]
        if crater.any():  # a lake of lava in the bowl of a volcano
            xs, zs = np.nonzero(crater)
            level = int(np.median(h[xs, zs])) + 1
            for y in range(max(level - 2, 1), min(level + 1, HEIGHT - 2)):
                sel = (h[xs, zs] < y)
                blk[xs[sel], zs[sel], y] = B.LAVA
        self._trees2(blk, x0, z0, col)
        xi = np.arange(x0, x0 + S, dtype=np.int64)[:, None]
        zi = np.arange(z0, z0 + S, dtype=np.int64)[None, :]
        self._plants2(blk, xi, zi, h, biome)
        self._geodes(blk, rx, rz)
        cells: dict = {}
        for i in range((x0 - 8) // POND_CELL, (x0 + S + 8) // POND_CELL + 1):
            for j in range((z0 - 8) // POND_CELL, (z0 + S + 8) // POND_CELL + 1):
                self._pond(cells, i, j)
        for i in range((x0 - 12) // SITE_CELL, (x0 + S + 12) // SITE_CELL + 1):
            for j in range((z0 - 12) // SITE_CELL, (z0 + S + 12) // SITE_CELL + 1):
                self._building(cells, i, j)
        R._cells(blk, x0, z0, cells)
        return blk, biome

    def _trees2(self, blk: np.ndarray, x0: int, z0: int, col: dict) -> None:
        S, M, H = RSIZE, MARGIN, HEIGHT
        cells = (S + 2 * M) // 4
        gx = (np.arange(cells, dtype=np.int64) + (x0 - M) // 4)[:, None] + np.zeros((1, cells), np.int64)
        gz = (np.arange(cells, dtype=np.int64) + (z0 - M) // 4)[None, :] + np.zeros((cells, 1), np.int64)
        s = self.salt
        x = gx * 4 + (hash01(gx, gz, s + 31) * 4).astype(np.int64)
        z = gz * 4 + (hash01(gx, gz, s + 32) * 4).astype(np.int64)
        roll, kind_roll = hash01(gx, gz, s + 33), hash01(gx, gz, s + 34)
        variant = (hash01(gx, gz, s + 35) * 6).astype(np.int64)
        ix, iz = x - (x0 - M), z - (z0 - M)
        bm, h, top = col["biome"][ix, iz], col["h"][ix, iz], col["top"][ix, iz]
        for b, (dens, shares) in _WOODS.items():
            here = (bm == b) & (roll < dens) & _TREE_SOIL[top] & (h >= SEA - (3 if b == MANGROVE else -1))
            if not here.any():
                continue
            lo = 0.0
            for share, name in shares:
                pick = here & (kind_roll >= lo) & (kind_roll < share)
                lo = share
                tpls = TREES2.get(name) or W.TREES[name]
                for v in range(6):
                    sel = pick & (variant == v)
                    tall = int(tpls[v][0][:, 1].max()) + 3
                    sel &= h < H - tall
                    if sel.any():
                        _stamp_trees(blk, x0, z0, x[sel], h[sel], z[sel], tpls[v])

    def _plants2(self, blk: np.ndarray, xi: np.ndarray, zi: np.ndarray, h: np.ndarray, biome: np.ndarray) -> None:
        S, H = RSIZE, HEIGHT
        ax, az = np.arange(S)[:, None], np.arange(S)[None, :]
        hh = np.minimum(h, H - 12)
        ground, above = blk[ax, az, hh], blk[ax, az, hh + 1]
        s = self.salt
        roll, kind = hash01(xi, zi, s + 41), hash01(xi, zi, s + 42)
        land = (above == B.AIR) & _PLANT_SOIL[ground]

        def put(where: np.ndarray, lo: float, hi: float, block: int, ok: np.ndarray = land) -> None:
            xs, zs = np.nonzero(where & ok & (roll >= lo) & (roll < hi))
            blk[xs, zs, hh[xs, zs] + 1] = block

        def stalks(where: np.ndarray, lo: float, hi: float, block: int, least: int, most: int, ok: np.ndarray,
                   into: int = B.AIR, cap: int = H - 2) -> None:
            xs, zs = np.nonzero(where & ok & (roll >= lo) & (roll < hi))
            tall = least + (kind[xs, zs] * (most - least + 1)).astype(np.int64)
            for k in range(most):
                m = (tall > k) & (hh[xs, zs] + 1 + k < cap)
                px, pz, py = xs[m], zs[m], hh[xs[m], zs[m]] + 1 + k
                free = blk[px, pz, py] == into
                blk[px[free], pz[free], py[free]] = block

        jungle = (biome == JUNGLE) | (biome == BAMBOO_JUNGLE)
        put(jungle, 0.0, 0.26, B.FERN)
        put(jungle, 0.26, 0.44, B.TALL_GRASS)
        put(jungle, 0.44, 0.47, B.ORCHID)
        put(biome == JUNGLE, 0.47, 0.56, B.KAPOK_LEAVES)
        stalks(biome == JUNGLE, 0.56, 0.59, B.BAMBOO, 3, 7, land)
        stalks(biome == BAMBOO_JUNGLE, 0.56, 0.84, B.BAMBOO, 4, 11, land)
        m = biome == ALPINE
        put(m, 0.0, 0.2, B.TALL_GRASS)
        put(m, 0.2, 0.24, B.EDELWEISS)
        put(m, 0.24, 0.3, B.LUPINE)
        put(m, 0.3, 0.32, B.DAISY)
        m = biome == TUNDRA
        put(m, 0.0, 0.08, B.HEATHER)
        put(m, 0.08, 0.1, B.BERRY_BUSH_RIPE)
        m = (biome == SNOWY_TAIGA) | (biome == GIANTS)
        put(m, 0.0, 0.22, B.FERN)
        put(m, 0.22, 0.25, B.BERRY_BUSH_RIPE)
        put(m, 0.25, 0.27, B.BROWN_MUSHROOM)
        m = biome == BLOSSOM
        put(m, 0.0, 0.13, B.PETALS)
        put(m, 0.13, 0.4, B.TALL_GRASS)
        put(m, 0.4, 0.43, B.ALLIUM)
        put(m, 0.43, 0.46, B.DAISY)
        put(m, 0.46, 0.475, B.ORCHID)
        m = biome == GLADE
        put(m, 0.0, 0.05, B.RED_MUSHROOM)
        put(m, 0.05, 0.11, B.BROWN_MUSHROOM)
        put(m, 0.11, 0.2, B.FERN)
        put(m, 0.2, 0.215, B.WISP_BLOOM)
        m = biome == STEPPE
        put(m, 0.0, 0.42, B.DRY_TUFT)
        put(m, 0.42, 0.45, B.HEATHER)
        m = biome == FLOWER_PLAINS
        put(m, 0.0, 0.2, B.TALL_GRASS)
        xs, zs = np.nonzero(m & land & (roll >= 0.2) & (roll < 0.44))
        kinds = np.array([*B.FLOWERS, B.LUPINE, B.ORCHID], np.uint16)
        blk[xs, zs, hh[xs, zs] + 1] = kinds[np.minimum((kind[xs, zs] * len(kinds)).astype(np.int64), len(kinds) - 1)]
        m = biome == FOREST_HILLS
        put(m, 0.0, 0.1, B.TALL_GRASS)
        put(m, 0.1, 0.16, B.FERN)
        put(m, 0.16, 0.17, B.BERRY_BUSH_RIPE)
        m = biome == MANGROVE
        put(m & (h >= SEA), 0.0, 0.16, B.CATTAIL)
        pads = m & (h < SEA) & (blk[:, :, SEA] == B.WATER) & (blk[:, :, SEA + 1] == B.AIR) & (roll > 0.9)
        blk[:, :, SEA + 1][pads] = B.LILY_PAD
        sand = (biome == DUNES) & (above == B.AIR) & (ground == B.SAND)
        put(sand, 0.0, 0.006, B.DEAD_BUSH, sand)
        stalks(sand, 0.006, 0.01, B.CACTUS, 1, 3, sand)
        # under the sea
        wet = (above == B.WATER) & (blk[ax, az, np.minimum(hh + 2, H - 1)] == B.WATER) & (h < SEA - 2)
        m = biome == WARM_REEF
        hue = (hash01(xi // 6, zi // 6, s + 43) * 3).astype(np.int64)  # (a patch of reef is of one colour)
        corals, fans = np.array(B.CORALS, np.uint16), np.array(B.SEA_FANS, np.uint16)
        for k in range(3):
            stalks(m & (hue == k), 0.0, 0.11, int(corals[k]), 1, 3, wet, B.WATER, SEA - 1)
            put(m & (hue == k), 0.11, 0.26, int(fans[k]), wet)
        put(m, 0.26, 0.3, B.GLOWBULB, wet)
        m = biome == LAGOON
        put(m, 0.0, 0.42, B.SEAGRASS, wet)
        for k in range(3):
            put(m & (hue == k), 0.42, 0.45, int(fans[k]), wet)
        m = biome == KELP_FOREST
        stalks(m, 0.0, 0.3, B.KELP, 3, 14, wet, B.WATER, SEA - 1)
        m = biome == DEEP_TRENCH
        put(m, 0.0, 0.07, B.GLOWBULB, wet)
        put(m & (ground == B.VENT_STONE), 0.07, 0.4, B.TUBE_WORM, wet)

    def _geodes(self, blk: np.ndarray, rx: int, rz: int) -> None:
        """A crystal geode in some regions: a shell of crystal round a hollow with shards on its floor."""
        rng = np.random.default_rng([self.seed & 0xFFFFFFFF, rx & 0xFFFFFFFF, rz & 0xFFFFFFFF, 6161])
        if rng.random() > 0.45:
            return
        cx, cz, cy = int(rng.integers(8, RSIZE - 8)), int(rng.integers(8, RSIZE - 8)), int(rng.integers(12, 40))
        rad = float(rng.uniform(3.2, 4.8))
        xs, zs, ys = np.mgrid[cx - 6:cx + 7, cz - 6:cz + 7, cy - 6:cy + 7]
        d = np.sqrt((xs - cx) ** 2 + (zs - cz) ** 2 + ((ys - cy) * 1.2) ** 2)
        part = blk[cx - 6:cx + 7, cz - 6:cz + 7, cy - 6:cy + 7]
        rock = part == B.STONE
        part[(d <= rad) & (d > rad - 1.3) & rock] = B.GEODE
        hollow = d <= rad - 1.3
        part[hollow] = B.AIR
        floor = hollow & (np.roll(part, 1, 2) == B.GEODE) & (rng.random(part.shape) < 0.5)
        part[floor] = B.CRYSTAL_SHARD

    def _patch(self, x: int, z: int, r: int) -> dict:
        xs = np.arange(x - r, x + r + 1, dtype=np.float32)
        zs = np.arange(z - r, z + r + 1, dtype=np.float32)
        X, Z = np.meshgrid(xs, zs, indexing="ij")
        return self.columns(X, Z)

    def _spot(self, kind: str, i: int, j: int, cell: int, chance: float, r: int) -> dict | None:
        """The place of a pond or a building in square (i, j) of its grid, with the land around it (kept)."""
        key = (kind, i, j)
        if key in self._spots:
            return self._spots[key]
        ci, cj = np.array([i], np.int64), np.array([j], np.int64)
        salt = self.salt + (500 if kind == "pond" else 600)
        spot = None
        if float(hash01(ci, cj, salt)[0]) < chance:
            x = i * cell + 10 + int(float(hash01(ci, cj, salt + 1)[0]) * (cell - 20))
            z = j * cell + 10 + int(float(hash01(ci, cj, salt + 2)[0]) * (cell - 20))
            col = self._patch(x, z, r)
            spot = {"x": x, "z": z, "h": col["h"], "biome": int(col["biome"][r, r]), "top": int(col["top"][r, r]),
                    "y": int(col["h"][r, r]), "roll": float(hash01(ci, cj, salt + 3)[0]),
                    "roll2": float(hash01(ci, cj, salt + 4)[0])}
        if len(self._spots) > 600:
            self._spots.clear()
        self._spots[key] = spot
        return spot

    def _pond(self, cells: dict, i: int, j: int) -> None:
        """A pond on level land: water two deep in the middle; an oasis with palms in the dunes; lava in the badlands."""
        s = self._spot("pond", i, j, POND_CELL, 0.5, 7)
        if s is None or s["y"] <= SEA + 1 or s["biome"] in OCEANS or \
                s["biome"] in (W.MOUNTAINS, HIGH_PEAKS, W.BEACH, ROCKY_COAST, W.MARSH, MANGROVE, CANYON, W.MESA_SPIRES,
                               W.ICE_SPIRES):
            return
        rad = 2.6 + s["roll"] * 2.2
        x, z, y, hh = s["x"], s["z"], s["y"], s["h"]
        dx, dz = np.mgrid[-7:8, -7:8]
        d = np.hypot(dx, dz)
        if int(hh[d <= rad + 1.6].min()) < y or int(hh[d <= rad].max()) > y + 2:
            return  # (it would run out, or it would be a hole in a hillside)
        desert = s["biome"] in (W.DESERT, DUNES)
        liquid = B.LAVA if s["biome"] == VOLCANIC else B.WATER
        bed = B.BASALT if liquid == B.LAVA else B.SAND if desert else B.CLAY if s["roll2"] < 0.4 else B.DIRT
        for ax in range(-7, 8):
            for az in range(-7, 8):
                dd = float(d[ax + 7, az + 7])
                if dd <= rad:
                    deep = dd < rad - 1.3
                    cells[x + ax, y, z + az] = liquid
                    cells[x + ax, y - 1, z + az] = liquid if deep else bed
                    cells[x + ax, y - 2, z + az] = bed
                    for up in range(1, 4):
                        cells[x + ax, y + up, z + az] = B.AIR
                elif dd <= rad + 1.6 and desert and int(hh[ax + 7, az + 7]) == y:
                    cells[x + ax, y, z + az] = B.GRASS
                    if (ax * 7 + az * 13) % 5 == 0:
                        cells[x + ax, y + 1, z + az] = B.TALL_GRASS
        if desert:  # palms about the water
            rng = np.random.default_rng([i & 0xFFFFFFFF, j & 0xFFFFFFFF, self.seed & 0xFFFFFFFF])
            for _k in range(3):
                a = rng.uniform(0, 6.283)
                px, pz = int(round(np.cos(a) * (rad + 1))), int(round(np.sin(a) * (rad + 1)))
                if abs(px) <= 7 and abs(pz) <= 7 and int(hh[px + 7, pz + 7]) == y:
                    offs, blocks, _ = TREES2["palm"][int(rng.integers(0, 6))]
                    for (ox, oy, oz), b in zip(offs, blocks, strict=False):
                        cells.setdefault((x + px + int(ox), y + 1 + int(oy), z + pz + int(oz)), int(b))
        elif liquid == B.WATER and s["roll2"] > 0.5:
            cells[x + int(rad), y + 1, z] = B.LILY_PAD if (x + int(rad), y, z) in cells else B.AIR

    def _building(self, cells: dict, i: int, j: int) -> None:  # noqa: C901, PLR0912, PLR0915 - one small plan each
        s = self._spot("site", i, j, SITE_CELL, 0.8, 5)
        if s is None:
            return
        x, z, y, bm, hh = s["x"], s["z"], s["y"], s["biome"], s["h"]
        flat = int(hh[1:10, 1:10].max()) - int(hh[1:10, 1:10].min()) <= 3
        box = R._box

        def put(dx: int, dy: int, dz: int, b: int) -> None:
            cells[x + dx, y + dy, z + dz] = b

        if bm in OCEANS:
            if y > SEA - 7:
                return
            if s["roll"] < 0.55:  # a wreck: the hull of a ship on the sea floor, its mast broken, a chest in the hold
                wood, dark = (B.SPRUCE_PLANKS, B.SPRUCE_LOG) if s["roll2"] < 0.5 else (B.OAK_PLANKS, B.OAK_LOG)
                for dx in range(-6, 7):
                    half = 2 if abs(dx) < 5 else 1 if abs(dx) < 6 else 0
                    for dz in range(-half, half + 1):
                        put(dx, 1, dz, wood)
                        if abs(dz) == half and half:
                            put(dx, 2, dz, wood)
                            if (dx + i) % 3:
                                put(dx, 3, dz, wood)
                        elif half:
                            put(dx, 2, dz, B.WATER)
                for dy in range(2, 7):
                    put(-1, dy, 0, dark)
                put(0, 6, 0, dark)
                put(3, 2, 0, B.OLD_CHEST)
                put(3, 1, 0, dark)
            else:  # drowned ruins: broken arches of stone brick about a chest
                for dx, dz in ((-3, -3), (3, -3), (-3, 3), (3, 3)):
                    tall = 2 + (dx * 3 + dz + i * 5 + j) % 4
                    box(cells, x + dx, y + 1, z + dz, x + dx, y + tall, z + dz,
                        B.MOSSY_COBBLE if (dx + dz + j) % 2 else B.STONE_BRICKS)
                box(cells, x - 3, y + 5, z - 3, x + 3, y + 5, z - 3, B.STONE_BRICKS)
                box(cells, x - 2, y, z - 2, x + 2, y, z + 2, B.STONE_BRICKS)
                put(0, 1, 0, B.OLD_CHEST)
                put(1, 1, 1, B.GLOWBULB)
                put(-1, 1, -1, B.GLOWBULB)
            return
        if y <= SEA + 1 or not flat or bm in (W.BEACH, ROCKY_COAST, W.MARSH, MANGROVE):
            return
        if bm in (JUNGLE, BAMBOO_JUNGLE, W.RAINFOREST):  # a shrine: three steps of mossy stone, a room inside
            for k, rr in enumerate((4, 3, 2)):
                box(cells, x - rr, y + 1 + k * 2, z - rr, x + rr, y + 2 + k * 2, z + rr,
                    B.MOSSY_COBBLE if k != 1 else B.COBBLE)
            box(cells, x - 2, y + 1, z - 2, x + 2, y + 3, z + 2, B.AIR)
            box(cells, x, y + 1, z + 3, x, y + 2, z + 4, B.AIR)
            put(0, 1, -2, B.OLD_CHEST)
            put(0, 0, -2, B.MOSSY_COBBLE)
            put(2, 3, 2, B.LANTERN_VINE)
            put(-2, 3, 2, B.LANTERN_VINE)
            put(0, 7, 0, B.GOLD_BLOCK)
            for dy in range(1, 6):
                put(-5, dy, 2 - dy % 2, B.VINE)
        elif bm in (HIGH_PEAKS, ALPINE, W.MOUNTAINS, SNOWY_TAIGA, TUNDRA):  # a hut of spruce with a slate roof
            box(cells, x - 2, y, z - 2, x + 2, y, z + 2, B.COBBLE)
            box(cells, x - 2, y + 1, z - 2, x + 2, y + 3, z + 2, B.SPRUCE_PLANKS)
            box(cells, x - 1, y + 1, z - 1, x + 1, y + 3, z + 1, B.AIR)
            box(cells, x - 3, y + 4, z - 3, x + 3, y + 4, z + 3, B.SLATE)
            box(cells, x - 1, y + 5, z - 1, x + 1, y + 5, z + 1, B.SLATE)
            for dx, dz in ((-2, -2), (2, -2), (-2, 2), (2, 2)):
                box(cells, x + dx, y + 1, z + dz, x + dx, y + 3, z + dz, B.SPRUCE_LOG)
            put(0, 1, 2, B.DOOR + 4)
            put(0, 2, 2, B.DOOR + 5)
            put(2, 2, 0, B.GLASS)
            put(-1, 1, -1, B.OLD_CHEST)
            put(-1, 0, -1, B.SPRUCE_PLANKS)
            put(1, 1, -1, B.FURNACE)
            put(0, 3, -1, B.LANTERN)
            put(1, 1, 1, B.HAY)
        elif bm in (W.DESERT, DUNES):  # a well of sandstone, something buried beside it
            box(cells, x - 2, y, z - 2, x + 2, y, z + 2, B.SANDSTONE)
            box(cells, x - 1, y + 1, z - 1, x + 1, y + 1, z + 1, B.SANDSTONE)
            box(cells, x, y - 3, z, x, y + 1, z, B.WATER)
            for dx, dz in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                box(cells, x + dx, y + 2, z + dz, x + dx, y + 3, z + dz, B.OAK_LOG if bm == DUNES else B.SANDSTONE)
            box(cells, x - 1, y + 4, z - 1, x + 1, y + 4, z + 1, B.SANDSTONE)
            put(3, -1, 0, B.OLD_CHEST)
            put(3, -2, 0, B.SANDSTONE)
        elif s["roll"] < 0.3:  # a ruined gate: a broken ring of old stone, the gate stone of one realm still in it
            deep = s["roll2"] < 0.5
            ring, gate = (B.OBSIDIAN, B.DEEP_GATE) if deep else (B.STONE_BRICKS, B.SKY_GATE)
            for dx in range(-2, 3):
                for dy in range(1, 6):
                    edge = abs(dx) == 2 or dy in (1, 5)
                    if edge and (dx * 5 + dy * 3 + i + j) % 4:
                        put(dx, dy, 0, ring)
            put(0, 1, 0, gate)
            box(cells, x - 3, y, z - 1, x + 3, y, z + 1, B.MOSSY_COBBLE if deep else B.STONE_BRICKS)
            put(2, 1, 1, B.OLD_CHEST)
            put(-3, 1, 1, B.MAGMA if deep else B.GLOWSTONE)
        elif bm in (W.PLAINS, STEPPE, W.SAVANNA, W.MEADOW, FLOWER_PLAINS, W.FOREST, BLOSSOM, W.TAIGA, GIANTS):
            # a camp someone left: a dead fire, a log to sit on, a pack under a lean-to
            put(0, 1, 0, B.CAMPFIRE_OUT)
            box(cells, x - 3, y + 1, z - 1, x - 3, y + 1, z + 1, B.OAK_LOG)
            box(cells, x + 2, y + 1, z - 2, x + 4, y + 1, z - 2, B.WOOL + 12)
            box(cells, x + 2, y + 2, z - 1, x + 4, y + 2, z - 1, B.WOOL + 12)
            put(3, 1, -1, B.OLD_CHEST)
            put(2, 1, 1, B.HAY)
        elif bm in (VOLCANIC, CANYON, W.MESA, W.MESA_WOODLAND, GLADE):  # a cairn with a hollow under it
            box(cells, x - 1, y + 1, z - 1, x + 1, y + 1, z + 1, B.COBBLE)
            box(cells, x, y + 2, z, x, y + 4, z, B.COBBLE)
            put(0, 5, 0, B.LANTERN)
            put(0, 0, 0, B.OLD_CHEST)
            put(0, -1, 0, B.COBBLE)


class IslesGenerator2(R.IslesGenerator):
    """The Sky Isles of a world with generator 2: three more kinds of isle beyond the middle one."""

    names = (*R.IslesGenerator.names, "sun_meadows", "frost_isles", "violet_gardens")

    def columns(self, X: np.ndarray, Z: np.ndarray) -> dict:
        col = super().columns(X, Z)
        b2 = np.sin(X / 97 + self.phase[1] + 1.7) * np.cos(Z / 63 + self.phase[0] + 0.6)
        b3 = np.sin(X / 53 - self.phase[0]) * np.cos(Z / 121 + self.phase[1] * 2)
        free = (col["biome"] == 0) & (col["r"] > 130)
        col["biome"][free & (b2 > 0.45)] = SUN_MEADOWS
        col["biome"][free & (b2 < -0.45)] = FROST_ISLES
        col["biome"][free & (np.abs(b2) <= 0.45) & (b3 > 0.5)] = VIOLET_GARDENS
        return col

    def region(self, rx: int, rz: int) -> tuple[np.ndarray, np.ndarray]:
        blk, biome = super().region(rx, rz)
        if not (biome >= SUN_MEADOWS).any() and abs(rx) + abs(rz) > 1:
            self._roots(blk, rx, rz)
            return blk, biome
        S, H = RSIZE, HEIGHT
        x0, z0 = rx * S, rz * S
        xi = np.arange(x0, x0 + S, dtype=np.int64)[:, None]
        zi = np.arange(z0, z0 + S, dtype=np.int64)[None, :]
        roll, kind = hash01(xi, zi, self.salt + 61), hash01(xi, zi, self.salt + 62)
        solid = blk != B.AIR
        top = (H - 1 - np.argmax(solid[:, :, ::-1], axis=2)).astype(np.int64)
        top[~solid.any(axis=2)] = 0
        ax, az = np.arange(S)[:, None], np.arange(S)[None, :]
        ground = blk[ax, az, top]
        tt = np.minimum(top, H - 14)

        def put(where: np.ndarray, lo: float, hi: float, block: int) -> None:
            xs, zs = np.nonzero(where & (roll >= lo) & (roll < hi) & (top < H - 14))
            blk[xs, zs, tt[xs, zs] + 1] = block

        m = (biome == SUN_MEADOWS) & (ground == B.SUNMOSS)
        put(m, 0.0, 0.3, B.TALL_GRASS)
        put(m, 0.3, 0.36, B.DANDELION)
        put(m, 0.36, 0.4, B.SUNFLOWER)
        xs, zs = np.nonzero((blk[ax, az, tt + 1] == B.SUNFLOWER))
        blk[xs, zs, tt[xs, zs] + 2] = B.SUNFLOWER_TOP
        m = (biome == FROST_ISLES) & (ground == B.FROSTMOSS)
        xs, zs = np.nonzero(m & (roll < 0.035) & (top < H - 14))
        tall = 2 + (kind[xs, zs] * 7).astype(np.int64)
        for k in range(9):  # spikes of ice, a frostlight on the tallest
            sel = tall > k
            blk[xs[sel], zs[sel], tt[xs[sel], zs[sel]] + 1 + k] = B.PACKED_ICE
        big = tall >= 7
        blk[xs[big], zs[big], tt[xs[big], zs[big]] + 1 + tall[big]] = B.FROSTLIGHT
        put(m, 0.5, 0.56, B.HEATHER)
        m = (biome == VIOLET_GARDENS) & (ground == B.VIOLETMOSS)
        put(m, 0.0, 0.1, B.LUPINE)
        put(m, 0.1, 0.14, B.CRYSTAL_SHARD)
        put(m, 0.14, 0.2, B.ORCHID)
        put(m, 0.2, 0.215, B.GEODE)
        self._roots(blk, rx, rz)
        return blk, biome

    def _roots(self, blk: np.ndarray, rx: int, rz: int) -> None:
        """Roots hanging under the isles: lantern vines from the underside, here and there."""
        S = RSIZE
        xi = np.arange(rx * S, rx * S + S, dtype=np.int64)[:, None]
        zi = np.arange(rz * S, rz * S + S, dtype=np.int64)[None, :]
        roll, kind = hash01(xi, zi, self.salt + 63), hash01(xi, zi, self.salt + 64)
        solid = blk == B.VOIDSTONE
        low = np.argmax(solid, axis=2)
        xs, zs = np.nonzero(solid.any(axis=2) & (roll < 0.05) & (low > 12))
        tall = 1 + (kind[xs, zs] * 6).astype(np.int64)
        for k in range(6):
            sel = tall > k
            px, pz, py = xs[sel], zs[sel], low[xs[sel], zs[sel]] - 1 - k
            free = blk[px, pz, py] == B.AIR
            blk[px[free], pz[free], py[free]] = B.LANTERN_VINE if k % 2 == 0 else B.VINE


__all__ = ["NAMES2", "NEW_NAMES", "Generator2", "IslesGenerator2"]
