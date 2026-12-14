"""Generator 5 (stage 3): the lands of worlds made from now on. A world keeps the generator it was made with for good
(flatgen.GEN_NOW, worldgen.make_generator), so nothing here changes a world that already exists.

The overworld is generator 4's, every village, trade and vein of emerald where it was, and then:

* **faces**: most biomes have two or three: a sparse wood or a wood of flowers, snowy woods, windswept hills, a
  wooded plateau standing on cliffs, mossy hills with boulders, a peat bog of mud and pools, an eroded mesa of
  hoodoos;
* **the ground**: old paths of trodden earth across the open land, podzol under the needle woods, gravel bars by
  the rivers, mud in the wetlands, patches of flowers, ferns, pebbles, moss and mushrooms; fallen logs, stumps,
  bushes and young trees between the old trees; a spring here and there on a hillside;
* **the shape of it**: ravines cut deep into the land, cliffs undercut into overhangs;
* **under it**: lakes in the caverns, underground rivers, long veins of iron in granite and of signal ore in slate
  to follow, and the abandoned workings of old miners (timbered passages, rails, a chest or two);
* **on it**: small ruins and the camps of travellers; and deep down, the strongholds with the Verge Gate (verge.py).

The Deep gets a lava sea with islands of basalt, fungal forests of giant caps and embercaps, the ember plains (a
floor of scoria and magma under a far higher roof), shelves round the basalt pillars, and bastions on the lava
sea's islands, whose chests the bastion's guardians keep (stage3.py). The cinder soil and its wart stay as they were.

The Sky Isles get isles at many heights and of many sizes (islets, shattered reaches), cloud forests, crystal spires,
waterfalls off the edges into nothing, broken bridges between isles, and a ring of arches round the Wyrm's isle."""

from __future__ import annotations

import math

import numpy as np

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import items as I
from app.arcade.games.blockcraft import realms as R
from app.arcade.games.blockcraft import verge as V
from app.arcade.games.blockcraft import worldgen as W
from app.arcade.games.blockcraft import worldgen2 as W2
from app.arcade.games.blockcraft.realms import _box, _cells, _stamp
from app.arcade.games.blockcraft.villages import REACH, Generator4
from app.arcade.games.blockcraft.worldgen import HEIGHT, MARGIN, RSIZE, SEA, _smoothstep, _template, hash01

FACES = ("sparse_forest", "flower_forest", "snowy_forest", "windswept_hills", "wooded_plateau", "mossy_hills",
         "peat_bog", "eroded_mesa")
NAMES5 = W2.NAMES2 + FACES
(SPARSE_FOREST, FLOWER_FOREST, SNOWY_FOREST, WINDSWEPT, WOODED_PLATEAU, MOSSY_HILLS, PEAT_BOG,
 ERODED_MESA) = range(len(W2.NAMES2), len(NAMES5))
FACE_OF = {"sparse_forest": "forest", "flower_forest": "forest", "snowy_forest": "taiga", "windswept_hills": "mountains",
           "wooded_plateau": "forest", "mossy_hills": "forest_hills", "peat_bog": "marsh", "eroded_mesa": "painted_mesa"}
_LOGLEAF = np.zeros(B.NB, bool)
_LOGLEAF[list(I.LOGS)] = True
_LOGLEAF[list(B.LEAVES)] = True
_CARVE = np.ones(B.NB, bool)  # what a ravine, an overhang or a mine may cut through
_CARVE[[B.AIR, B.WATER, B.LAVA, B.BEDROCK, B.ICE, B.PACKED_ICE, *range(B.FLOW, B.FLOW + 8)]] = False
_CARVE[B.KIND == B.K_CROSS] = False
_PLANT = (B.KIND == B.K_CROSS)
_GROUND = np.zeros(B.NB, bool)
_GROUND[[B.GRASS, B.DIRT, B.SNOWY_GRASS, B.DRY_GRASS, B.MARSH_GRASS, B.PODZOL, B.MOSS, B.MYCELIUM, B.SAND,
         B.GRAVEL, B.STONE, B.MUD, B.RED_SAND, B.TERRACOTTA, B.COARSE if hasattr(B, "COARSE") else B.DIRT]] = True
MINE_CELL, CAMP_CELL, LAKE_CELL = 224, 128, 96
# the wood of each biome for its fallen logs, stumps, bushes and young trees (None: none of them)
_WOOD = {W.FOREST: (B.OAK_LOG, B.OAK_LEAVES), W.BIRCH_FOREST: (B.BIRCH_LOG, B.BIRCH_LEAVES),
         W.TAIGA: (B.SPRUCE_LOG, B.SPRUCE_LEAVES), W.OLD_GROWTH: (B.SPRUCE_LOG, B.SPRUCE_LEAVES),
         W2.GIANTS: (B.SPRUCE_LOG, B.SPRUCE_LEAVES), W2.SNOWY_TAIGA: (B.SPRUCE_LOG, B.SPRUCE_LEAVES),
         W2.FOREST_HILLS: (B.OAK_LOG, B.OAK_LEAVES), W.RAINFOREST: (B.KAPOK_LOG, B.KAPOK_LEAVES),
         W2.JUNGLE: (B.KAPOK_LOG, B.KAPOK_LEAVES), W.SAVANNA: (B.ACACIA_LOG, B.ACACIA_LEAVES),
         W.PLAINS: (B.OAK_LOG, B.OAK_LEAVES), W2.BLOSSOM: (B.OAK_LOG, W2.B.BLOSSOM_LEAVES),
         W.MEADOW: (B.OAK_LOG, B.OAK_LEAVES), W.MARSH: (B.OAK_LOG, B.OAK_LEAVES)}
_MILD = (W.PLAINS, W.FOREST, W.BIRCH_FOREST, W.MEADOW, W2.FLOWER_PLAINS, W2.FOREST_HILLS, W2.ALPINE)
_DARK_WOODS = (W.TAIGA, W.OLD_GROWTH, W2.GIANTS, W2.SNOWY_TAIGA, W2.FOREST_HILLS, W.FOREST)
_FLOWERS = np.array([B.DANDELION, B.POPPY, B.ORCHID, B.LUPINE, B.HEATHER, B.EDELWEISS, B.DANDELION, B.POPPY], np.uint16)


def _filt(a: np.ndarray, r: int, op) -> np.ndarray:  # noqa: ANN001 - np.minimum or np.maximum
    out = a.copy()
    for dx in range(-r, r + 1):
        for dz in range(-r, r + 1):
            if dx or dz:
                out = op(out, np.roll(np.roll(a, dx, 0), dz, 1))
    return out


class Generator5(Generator4):
    """See the module docstring."""

    version = 5
    names = NAMES5

    def __init__(self, seed: int) -> None:
        super().__init__(seed)
        self._holds: dict = {}  # camps, ruins and strongholds by their square (None: none there)

    def columns(self, X: np.ndarray, Z: np.ndarray) -> dict:  # noqa: PLR0915
        col = super().columns(X, Z)
        n, S_ = self.noise, _smoothstep
        b, h, top, fine = col["biome"], col["h"].copy(), col["top"], col["fine"]
        isin = np.isin
        v5 = n.fbm2(X / 130 + 5100, Z / 130 + 5100, 2)
        v6 = n.fbm2(X / 110 + 5200, Z / 110 + 5200, 2)
        face = np.zeros(b.shape, np.uint8)
        m = isin(b, (W.FOREST, W.BIRCH_FOREST, W2.FOREST_HILLS)) & (v6 < -0.26) & (h > SEA + 3)
        if m.any():  # a wooded plateau: the land stands up on cliffs, level on top
            level = SEA + 20 + v5 * 8
            ramp = S_(-0.26, -0.31, v6) * m
            h = np.where(m, np.round(h + (np.maximum(h, level) - h) * ramp), h).astype(np.int32)
            face[m & (ramp > 0.5)] = WOODED_PLATEAU
        m = isin(b, (W.FOREST, W.BIRCH_FOREST)) & (v5 > 0.22) & (face == 0)
        face[m] = SPARSE_FOREST
        b[m] = W.PLAINS  # (the old passes see open land: few trees; stage 3's own add bushes and young ones)
        face[(b == W.FOREST) & (v6 > 0.25) & (face == 0)] = FLOWER_FOREST
        m = (b == W.TAIGA) & (v6 < -0.18)
        face[m] = SNOWY_FOREST
        top[m & (top == B.GRASS)] = B.SNOWY_GRASS
        m = (b == W.MOUNTAINS) & (v5 < -0.15) & (h < SEA + 40)
        face[m] = WINDSWEPT
        top[m & (fine > 0.08) & (top == B.GRASS)] = B.GRAVEL
        top[m & (fine < -0.16) & (top == B.GRASS)] = B.STONE
        m = (b == W2.FOREST_HILLS) & (v5 > 0.18)
        face[m] = MOSSY_HILLS
        top[m & (fine > 0.1) & (top == B.GRASS)] = B.MOSS
        m = (b == W.MARSH) & (v6 > 0.2)
        face[m] = PEAT_BOG
        top[m & (fine > 0.0)] = B.MUD
        face[(b == W.MESA) & (v6 > 0.15)] = ERODED_MESA
        col.update({"h": h, "face": face, "v5": v5, "v6": v6})
        if X.shape == (RSIZE + 2 * MARGIN, RSIZE + 2 * MARGIN):  # (each helper thread its own: see Generator2)
            self._tl.col5 = (float(X[0, 0]), float(Z[0, 0]), col)
        return col

    def _region_col(self, x0: int, z0: int) -> dict:
        got = getattr(self._tl, "col5", None)
        if got is not None and got[0] == x0 - MARGIN and got[1] == z0 - MARGIN:
            return got[2]
        xs = np.arange(x0 - MARGIN, x0 + RSIZE + MARGIN, dtype=np.float32)
        zs = np.arange(z0 - MARGIN, z0 + RSIZE + MARGIN, dtype=np.float32)
        X, Z = np.meshgrid(xs, zs, indexing="ij")
        return self.columns(X, Z)

    def region(self, rx: int, rz: int) -> tuple[np.ndarray, np.ndarray]:
        blk, biome = super().region(rx, rz)  # (generator 4's: its villages and emerald included)
        S, M = RSIZE, MARGIN
        x0, z0 = rx * S, rz * S
        col = self._region_col(x0, z0)
        inner = (slice(M, M + S), slice(M, M + S))
        hf = col["h"].astype(np.int64)
        h = hf[inner]
        xs = np.arange(x0 - M, x0 + S + M, dtype=np.float32)
        zs = np.arange(z0 - M, z0 + S + M, dtype=np.float32)
        XF, ZF = np.meshgrid(xs, zs, indexing="ij")
        X, Z = XF[inner], ZF[inner]
        vm = self._village_mask(x0, z0)
        hmin = _filt(hf, 2, np.minimum)[inner]
        base = col["biome"][inner]
        face = col["face"][inner]
        rv, thr = self._ravine_lines(XF, ZF)  # (a pure function of x, z: the same in every region it is asked)
        line = rv < thr
        self._ravines(blk, X, Z, h, hmin, vm, rv[inner], thr[inner])
        self._overhangs(blk, x0, z0, h, hmin, vm)
        self._waters_below(blk, X, Z, h)
        self._veins(blk, X, Z, h)
        self._mines(blk, x0, z0, h)
        self._ground(blk, X, Z, h, hf, base, face, vm | line[inner], col["cut"][inner])
        self._small_trees(blk, x0, z0, col, line)
        self._features(blk, x0, z0, col, line)
        cells: dict = {}
        for i in range((x0 - 16) // CAMP_CELL, (x0 + S + 16) // CAMP_CELL + 1):
            for j in range((z0 - 16) // CAMP_CELL, (z0 + S + 16) // CAMP_CELL + 1):
                self._camp(cells, i, j)
        for i in range((x0 - 40) // V.STRONGHOLD_CELL, (x0 + S + 40) // V.STRONGHOLD_CELL + 1):
            for j in range((z0 - 40) // V.STRONGHOLD_CELL, (z0 + S + 40) // V.STRONGHOLD_CELL + 1):
                self._stronghold(cells, i, j)
        _cells(blk, x0, z0, cells)
        out = np.where(face > 0, face, biome).astype(np.uint8)
        return blk, out

    def _village_boxes(self, x0: int, z0: int) -> list:
        """The villages near the region, each as (x, z, half the side of a square round it that stage 3 keeps out of)."""
        S = RSIZE
        return [(s["x"], s["z"], s["L"] + 12) for s in
                self.hamlets(x0 - REACH - 16, z0 - REACH - 16, x0 + S + REACH + 16, z0 + S + REACH + 16)]

    def _village_mask(self, x0: int, z0: int) -> np.ndarray:
        S = RSIZE
        vm = np.zeros((S, S), bool)
        xi, zi = np.arange(x0, x0 + S)[:, None], np.arange(z0, z0 + S)[None, :]
        for bx, bz, pad in self._village_boxes(x0, z0):
            vm |= (np.abs(xi - bx) < pad) & (np.abs(zi - bz) < pad)
        return vm

    # --- the shape of the land ----------------------------------------------------------------------------------

    def _ravine_lines(self, X: np.ndarray, Z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Where the ravines run: (how far from a ravine's middle line, how wide it is there; 0 where there is none)."""
        n = self.noise
        gate = _smoothstep(0.1, 0.28, n.fbm2(X / 420 + 6200, Z / 420 + 6200, 2))
        if float(gate.max()) <= 0.0:
            return np.ones(X.shape, np.float32), np.zeros(X.shape, np.float32)
        return np.abs(n.fbm2(X / 190 + 6100, Z / 190 + 6100, 3)), 0.024 * gate

    def _ravines(self, blk: np.ndarray, X: np.ndarray, Z: np.ndarray, h: np.ndarray, hmin: np.ndarray,  # noqa: PLR0913
                 vm: np.ndarray, rv: np.ndarray, thr: np.ndarray) -> None:
        n = self.noise
        inside = (rv < thr) & (hmin > SEA + 2) & ~vm & (h < HEIGHT - 14)
        if not inside.any():
            return
        xs, zs = np.nonzero(inside)
        k = np.clip(1 - rv[xs, zs] / np.maximum(thr[xs, zs], 1e-6), 0, 1)
        depth = 6 + 36 * np.sqrt(k) + n.fbm2(X[xs, zs] / 23 + 6150, Z[xs, zs] / 23 + 6150, 2) * 6
        hc = h[xs, zs]
        fy = np.maximum(hc - depth.astype(np.int64), 5)
        cols = blk[xs, zs]  # (the ravine's columns only: a copy, written back below)
        Y = np.arange(HEIGHT)[None, :]
        cols[(Y >= fy[:, None]) & (Y <= hc[:, None]) & _CARVE[cols]] = B.AIR
        cols[(Y > hc[:, None]) & (Y <= hc[:, None] + 16) & (_LOGLEAF[cols] | _PLANT[cols])] = B.AIR  # (no tree hangs)
        low = fy < 11  # a floor of lava down deep, else of gravel
        cols[low[:, None] & (Y >= 5) & (Y <= 10) & (Y >= fy[:, None]) & (cols == B.AIR)] = B.LAVA
        hi = np.flatnonzero(~low)
        cols[hi, fy[hi] - 1] = B.GRAVEL
        blk[xs, zs] = cols

    def _overhangs(self, blk: np.ndarray, x0: int, z0: int, h: np.ndarray, hmin: np.ndarray, vm: np.ndarray) -> None:
        """Where the land drops six blocks or more within two, the cliff is undercut: hollows in its face."""
        steep = (h - hmin >= 6) & ~vm & (h < HEIGHT - 12)
        xs, zs = np.nonzero(steep)
        if not len(xs):
            return
        lo, hi = hmin[xs, zs] + 1, h[xs, zs] - 3
        span = np.maximum(hi - lo + 1, 0)
        if not span.sum():
            return
        rep = np.repeat(np.arange(len(xs)), span)
        ys = lo[rep] + (np.arange(len(rep)) - np.repeat(np.cumsum(span) - span, span))
        px, pz = xs[rep], zs[rep]
        v = self.noise.n3((px + x0).astype(np.float32) / 7.0 + 61.3, ys.astype(np.float32) / 5.0 + 7.7,
                          (pz + z0).astype(np.float32) / 7.0 + 12.9)
        ok = (v > 0.28) & _CARVE[blk[px, pz, ys]]
        blk[px[ok], pz[ok], ys[ok]] = B.AIR

    def _waters_below(self, blk: np.ndarray, X: np.ndarray, Z: np.ndarray, h: np.ndarray) -> None:
        """Lake caverns (a dome of air over a still lake, gravel round it, dripstone and lantern vines from its roof)
        in some squares of ``LAKE_CELL``, and rivers that run under the land."""
        S = RSIZE
        x0, z0 = int(X[0, 0]), int(Z[0, 0])
        for i in range((x0 - 16) // LAKE_CELL, (x0 + S + 16) // LAKE_CELL + 1):
            for j in range((z0 - 16) // LAKE_CELL, (z0 + S + 16) // LAKE_CELL + 1):
                site = self._lake(i, j)
                if site is not None:
                    self._carve_lake(blk, x0, z0, *site)
        n = self.noise
        rr = np.abs(n.fbm2(X / 150 + 6300, Z / 150 + 6300, 2))
        yr = (30 + 8 * n.fbm2(X / 260 + 6350, Z / 260 + 6350, 2)).astype(np.int64)
        riv = (rr < 0.013) & (yr + 4 < h - 7)
        xs, zs = np.nonzero(riv)
        y0 = yr[xs, zs]
        for k in range(-1, 4):
            ys = y0 + k
            ok = _CARVE[blk[xs, zs, ys]] | (blk[xs, zs, ys] == B.AIR)
            blk[xs[ok], zs[ok], ys[ok]] = B.WATER if k <= 0 else B.AIR

    def _lake(self, i: int, j: int) -> tuple | None:
        key = ("lake", i, j)
        site = self._holds.get(key, 0)
        if site == 0:
            ci, cj = np.array([i], np.int64), np.array([j], np.int64)
            r = [float(hash01(ci, cj, self.salt + 74 + k)[0]) for k in range(6)]
            site = None
            if r[0] < 0.45:
                x = i * LAKE_CELL + 16 + int(r[1] * (LAKE_CELL - 32))
                z = j * LAKE_CELL + 16 + int(r[2] * (LAKE_CELL - 32))
                y, a, b = 14 + int(r[3] * 16), 7 + int(r[4] * 7), 4 + int(r[5] * 3)
                hc = int(self.columns(np.array([[float(x)]], np.float32), np.array([[float(z)]], np.float32))["h"][0, 0])
                if hc > y + b + 10:
                    site = (x, y, z, a, b)
            self._keep_site(key, site)
        return site

    def _keep_site(self, key: tuple, site) -> None:  # noqa: ANN001
        if len(self._holds) > 600:
            self._holds.clear()
        self._holds[key] = site

    def _carve_lake(self, blk: np.ndarray, x0: int, z0: int, x: int, y: int, z: int, a: int, b: int) -> None:  # noqa: PLR0913
        S = RSIZE
        lx0, lx1 = max(x - a - 1, x0), min(x + a + 1, x0 + S - 1)
        lz0, lz1 = max(z - a - 1, z0), min(z + a + 1, z0 + S - 1)
        if lx0 > lx1 or lz0 > lz1:
            return
        low = max(b // 2, 2)
        y0, y1 = y - low - 1, y + b + 1
        sub = blk[lx0 - x0:lx1 - x0 + 1, lz0 - z0:lz1 - z0 + 1, y0:y1 + 1]  # (a view: written in place)
        px = np.arange(lx0, lx1 + 1, dtype=np.int64)[:, None, None]
        pz = np.arange(lz0, lz1 + 1, dtype=np.int64)[None, :, None]
        py = np.arange(y0, y1 + 1, dtype=np.int64)[None, None, :]
        dy = py - y
        wob = 1 + 0.3 * (hash01(px[:, :, 0], pz[:, :, 0], self.salt + 79) - 0.5)[:, :, None]
        d = ((px - x) ** 2 + (pz - z) ** 2) / (a * a) * wob + (dy / np.where(dy < 0, low, b)) ** 2
        inside = (d <= 1.0) & _CARVE[sub]
        rim = (d > 1.0) & (d <= 1.5) & (dy < 0) & (sub != B.AIR) & _CARVE[sub]
        sub[rim] = B.GRAVEL
        sub[inside & (dy < 0)] = B.WATER
        sub[inside & (dy >= 0)] = B.AIR
        roof = np.zeros(sub.shape, bool)
        roof[:, :, :-1] = (sub[:, :, :-1] == B.AIR) & (sub[:, :, 1:] != B.AIR) & (sub[:, :, 1:] != B.WATER)
        roof &= dy >= 1
        roll = hash01(px[:, :, 0] * 31 + 7, pz[:, :, 0], self.salt + 80)[:, :, None]
        sub[roof & (roll < 0.07)] = B.STALACTITE
        sub[roof & (roll > 0.965)] = B.LANTERN_VINE

    def _veins(self, blk: np.ndarray, X: np.ndarray, Z: np.ndarray, h: np.ndarray) -> None:
        """Long ribbons of ore in their own rock, to follow through the stone."""
        n = self.noise
        for salt, ore, rock, y0, chance in ((6400, B.IRON_ORE, B.GRANITE, 24, 0.33),
                                            (6460, B.REDSTONE_ORE, B.SLATE, 12, 0.28)):
            band = (np.abs(n.fbm2(X / 70 + salt, Z / 70 + salt, 2)) < 0.03) & \
                (n.fbm2(X / 300 + salt + 20, Z / 300 + salt + 20, 2) > 0.08)
            if not band.any():
                continue
            yc = (y0 + 9 * n.fbm2(X / 90 + salt + 40, Z / 90 + salt + 40, 2)).astype(np.int64)
            xs, zs = np.nonzero(band & (yc + 2 < h - 4))
            roll = hash01((X[xs, zs]).astype(np.int64), (Z[xs, zs]).astype(np.int64), self.salt + salt)
            for k in (-1, 0, 1):
                ys = np.clip(yc[xs, zs] + k, 2, HEIGHT - 2)
                ok = blk[xs, zs, ys] == B.STONE
                pick = np.where(hash01(xs + k * 7, zs + ys, self.salt + salt + 1) < chance, ore, rock) if k else \
                    np.where(roll < chance * 1.4, ore, rock)
                blk[xs[ok], zs[ok], ys[ok]] = pick[ok]

    def _mines(self, blk: np.ndarray, x0: int, z0: int, h: np.ndarray) -> None:
        """The old workings: passages three wide along a grid, timbered every four blocks, rails along them."""
        S = RSIZE
        for i in range((x0 - 50) // MINE_CELL, (x0 + S + 50) // MINE_CELL + 1):
            for j in range((z0 - 50) // MINE_CELL, (z0 + S + 50) // MINE_CELL + 1):
                ci, cj = np.array([i], np.int64), np.array([j], np.int64)
                if float(hash01(ci, cj, self.salt + 81)[0]) >= 0.5:
                    continue
                cx = i * MINE_CELL + 60 + int(float(hash01(ci, cj, self.salt + 82)[0]) * (MINE_CELL - 120))
                cz = j * MINE_CELL + 60 + int(float(hash01(ci, cj, self.salt + 83)[0]) * (MINE_CELL - 120))
                ym = 16 + int(float(hash01(ci, cj, self.salt + 84)[0]) * 20)
                for k in range(-2, 3):
                    for seg in range(-4, 4):
                        for axis in (0, 1):
                            sid = np.array([k * 31 + seg * 7 + axis * 101], np.int64)
                            if float(hash01(ci + sid, cj, self.salt + 85)[0]) > 0.72:
                                continue
                            if axis:  # along x, at a row of z
                                self._passage(blk, x0, z0, h, cx + seg * 11, cz + k * 12, 11, 1, ym, int(sid[0]))
                            else:
                                self._passage(blk, x0, z0, h, cx + k * 14, cz + seg * 11, 11, 0, ym, int(sid[0]))

    def _passage(self, blk: np.ndarray, x0: int, z0: int, h: np.ndarray, ax: int, az: int, length: int, along_x: int,
                 ym: int, sid: int) -> None:
        S = RSIZE
        bx0, bx1, bz0, bz1 = (ax, ax + length, az - 1, az + 1) if along_x else (ax - 1, ax + 1, az, az + length)
        if bx1 < x0 or bx0 >= x0 + S or bz1 < z0 or bz0 >= z0 + S:
            return
        for s in range(length):
            px, pz = (ax + s, az) if along_x else (ax, az + s)
            for w in (-1, 0, 1):
                qx, qz = (px - x0, pz + w - z0) if along_x else (px + w - x0, pz - z0)
                if not (0 <= qx < S and 0 <= qz < S) or ym + 4 >= h[qx, qz] - 4:
                    continue
                col = blk[qx, qz]
                if (col[ym - 1:ym + 4] == B.WATER).any() or (col[ym - 1:ym + 4] == B.LAVA).any():
                    continue
                post = (px if along_x else pz) % 4 == 0
                for y in range(ym, ym + 3):
                    col[y] = B.AIR
                if post:
                    col[ym + 2] = B.OAK_PLANKS
                    if w:
                        col[ym] = col[ym + 1] = B.FENCE
                if col[ym - 1] == B.AIR:
                    col[ym - 1] = B.OAK_PLANKS
                if w == 0 and not post and (s * 7 + sid) % 5:
                    col[ym] = B.RAIL + (1 if along_x else 0)
                if w and s == length // 2 and (sid + w) % 6 == 0:
                    col[ym] = B.OLD_CHEST

    # --- the ground ---------------------------------------------------------------------------------------------

    def _ground(self, blk: np.ndarray, X: np.ndarray, Z: np.ndarray, h: np.ndarray, hf: np.ndarray,  # noqa: PLR0913, PLR0915
                base: np.ndarray, face: np.ndarray, vm: np.ndarray, cut: np.ndarray) -> None:
        S = RSIZE
        n = self.noise
        ax, az = np.arange(S)[:, None], np.arange(S)[None, :]
        hh = np.clip(h, 1, HEIGHT - 3)
        ground = blk[ax, az, hh]
        above = blk[ax, az, hh + 1]
        free = (above == B.AIR) | _PLANT[above]
        open_ = ~vm & (h > SEA) & (h < HEIGHT - 4)
        xi, zi = X.astype(np.int64), Z.astype(np.int64)
        roll, roll2 = hash01(xi, zi, self.salt + 91), hash01(xi, zi, self.salt + 92)

        def lay(where: np.ndarray, block: int) -> None:  # the ground block itself
            qx, qz = np.nonzero(where)
            blk[qx, qz, hh[qx, qz]] = block

        # old paths across the open land
        hm = np.abs(hf - _filt(hf, 1, np.maximum)).astype(np.int64)[MARGIN:MARGIN + S, MARGIN:MARGIN + S]
        path = (np.abs(n.fbm2(X / 230 + 6600, Z / 230 + 6600, 2)) < 0.008) & open_ & (hm <= 1) & \
            np.isin(ground, (B.GRASS, B.DRY_GRASS, B.SNOWY_GRASS, B.PODZOL)) & free
        lay(path, B.TRODDEN_PATH)
        px, pz = np.nonzero(path & _PLANT[above])
        blk[px, pz, hh[px, pz] + 1] = B.AIR
        ground = blk[ax, az, hh]
        patch = n.fbm2(X / 16 + 6700, Z / 16 + 6700, 2)
        # podzol under the needle woods, mud in the wet lands, gravel where the rivers run
        lay(np.isin(base, (W.TAIGA, W.OLD_GROWTH, W2.GIANTS, W2.SNOWY_TAIGA)) & (ground == B.GRASS) & (patch > -0.05),
            B.PODZOL)
        lay(np.isin(base, (W.MARSH, W2.MANGROVE)) & np.isin(ground, (B.GRASS, B.MARSH_GRASS)) & (patch > 0.18), B.MUD)
        lay((cut > 0.3) & (np.abs(h - SEA) <= 2) & np.isin(ground, (B.SAND, B.DIRT, B.GRASS)) & (patch > 0.05) & ~vm,
            B.GRAVEL)
        bog = (face == PEAT_BOG) & (patch > 0.32) & (h > SEA) & ~vm  # pools in the bog
        px, pz = np.nonzero(bog & free)
        blk[px, pz, hh[px, pz]] = B.WATER
        blk[px, pz, hh[px, pz] - 1] = B.MUD
        blk[px, pz, hh[px, pz] + 1] = B.AIR
        ground = blk[ax, az, hh]
        above = blk[ax, az, hh + 1]
        empty = (above == B.AIR) & open_
        grassy = np.isin(ground, (B.GRASS, B.PODZOL, B.MOSS, B.SNOWY_GRASS))

        def put(where: np.ndarray, block) -> None:  # noqa: ANN001 - a block or a column of blocks
            qx, qz = np.nonzero(where)
            blk[qx, qz, hh[qx, qz] + 1] = block if np.isscalar(block) else block[qx, qz]
            empty[qx, qz] = False

        woods = np.isin(base, (W.FOREST, W.BIRCH_FOREST, W.TAIGA, W.OLD_GROWTH, W2.GIANTS, W2.FOREST_HILLS,
                               W2.SNOWY_TAIGA, W.RAINFOREST, W2.JUNGLE, W2.BLOSSOM)) | (face == SPARSE_FOREST)
        flower_kind = _FLOWERS[(np.abs(n.fbm2(X / 40 + 6800, Z / 40 + 6800, 1)) * 16).astype(np.int64) % 8]
        flowery = (face == FLOWER_FOREST) | np.isin(base, (W.MEADOW, W2.FLOWER_PLAINS))
        put(empty & grassy & flowery & (roll < 0.30), flower_kind)
        g6 = self.version >= 6  # (generator 6: flower patches only on mild green land, fewer; the mushrooms below)
        mild = np.isin(base, _MILD) | (face == SPARSE_FOREST) if g6 else ~np.isin(base, (W.DESERT, W2.DUNES))
        put(empty & grassy & (patch > 0.42) & (roll < (0.2 if g6 else 0.35)) & mild, flower_kind)
        put(empty & grassy & woods & (roll2 < 0.10), B.FERN)
        put(empty & grassy & np.isin(base, (W.TAIGA, W.OLD_GROWTH, W2.GIANTS, W2.SNOWY_TAIGA)) & (roll2 > 0.92), B.FERN)
        mush = (roll > 0.994) & np.isin(base, _DARK_WOODS) if g6 else roll > 0.988
        put(empty & grassy & woods & mush, np.where(roll2 > (0.85 if g6 else 0.5), B.RED_MUSHROOM, B.BROWN_MUSHROOM))
        mossy = np.isin(base, (W.OLD_GROWTH, W.RAINFOREST, W2.JUNGLE)) | (face == MOSSY_HILLS)
        put(empty & grassy & mossy & (patch > 0.0) & (roll2 > 0.82), B.MOSS_CARPET)
        stony = np.isin(ground, (B.STONE, B.GRAVEL, B.DIRT, B.SAND, B.RED_SAND, B.SLATE, B.GRANITE))
        put(empty & stony & (roll < 0.035), B.PEBBLES)
        put(empty & grassy & (roll > 0.996), B.PEBBLES)
        steep = (hm >= 3) & open_ & (h > SEA + 8) & (roll2 < 0.0025) & np.isin(ground, (B.GRASS, B.STONE, B.DIRT))
        qx, qz = np.nonzero(steep)  # a spring on a hillside
        blk[qx, qz, hh[qx, qz]] = B.WATER

    def _small_trees(self, blk: np.ndarray, x0: int, z0: int, col: dict, line: np.ndarray) -> None:  # noqa: C901, PLR0912
        """Between the old trees: logs that fell, stumps, bushes and young trees, one try in every 5 x 5 cell."""
        S, M = RSIZE, MARGIN
        n = (S + 2 * M) // 5 + 1
        gx = (np.arange(n, dtype=np.int64) + (x0 - M) // 5)[:, None] + np.zeros((1, n), np.int64)
        gz = (np.arange(n, dtype=np.int64) + (z0 - M) // 5)[None, :] + np.zeros((n, 1), np.int64)
        s = self.salt
        x = gx * 5 + (hash01(gx, gz, s + 101) * 5).astype(np.int64)
        z = gz * 5 + (hash01(gx, gz, s + 102) * 5).astype(np.int64)
        roll, kind, turn = hash01(gx, gz, s + 103), hash01(gx, gz, s + 104), hash01(gx, gz, s + 105)
        ix, iz = x - (x0 - M), z - (z0 - M)
        ok = (ix >= 0) & (ix < S + 2 * M) & (iz >= 0) & (iz < S + 2 * M)
        x, z, roll, kind, turn, ix, iz = (a[ok] for a in (x, z, roll, kind, turn, ix, iz))
        bm, h, face, top = col["biome"][ix, iz], col["h"][ix, iz], col["face"][ix, iz], col["top"][ix, iz]
        dens = np.zeros(len(x))
        for b, d in ((W.FOREST, 0.35), (W.BIRCH_FOREST, 0.35), (W.TAIGA, 0.3), (W.OLD_GROWTH, 0.45), (W2.GIANTS, 0.4),
                     (W2.SNOWY_TAIGA, 0.2), (W2.FOREST_HILLS, 0.3), (W.RAINFOREST, 0.3), (W2.JUNGLE, 0.35),
                     (W.SAVANNA, 0.08), (W.PLAINS, 0.04), (W.MEADOW, 0.05), (W2.BLOSSOM, 0.2), (W.MARSH, 0.1)):
            dens[bm == b] = d
        dens[face == SPARSE_FOREST] = 0.5
        sel = (roll < dens) & np.isin(top, (B.GRASS, B.PODZOL, B.MOSS, B.SNOWY_GRASS, B.MUD)) & (h > SEA) & \
            (h < HEIGHT - 14) & ~line[ix, iz]
        hs = col["h"]
        boxes = self._village_boxes(x0, z0)
        cells: dict = {}
        for k in np.flatnonzero(sel):
            wood = _WOOD.get(int(bm[k]))
            if wood is None:
                continue
            log, leaves = wood
            cx, cz, cy = int(x[k]), int(z[k]), int(h[k]) + 1
            if any(abs(cx - bx) < pad and abs(cz - bz) < pad for bx, bz, pad in boxes):
                continue
            what = float(kind[k])
            dx, dz = (1, 0) if turn[k] < 0.5 else (0, 1)
            length = 3 + int(turn[k] * 7) % 3
            ex, ez = int(ix[k]) + dx * (length - 1), int(iz[k]) + dz * (length - 1)
            if what < 0.3 and ex < hs.shape[0] and ez < hs.shape[1] and hs[ex, ez] == h[k] and not line[ex, ez]:
                for t in range(length):  # a fallen log on level ground, moss or a mushroom on it now and then
                    cells[cx + dx * t, cy, cz + dz * t] = log
                if what < 0.1:
                    cells[cx + dx, cy + 1, cz + dz] = B.MOSS_CARPET if what < 0.05 else B.BROWN_MUSHROOM
            elif what < 0.45:  # a stump (or where a log would not lie level)
                cells[cx, cy, cz] = log
                if what < 0.38:
                    cells[cx, cy + 1, cz] = log
                elif what < 0.41:
                    cells[cx, cy + 1, cz] = B.BROWN_MUSHROOM
            elif what < 0.75:  # a bush
                cells[cx, cy, cz] = log
                for dx in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        if abs(dx) + abs(dz) < 2 or turn[k] > 0.5:
                            cells.setdefault((cx + dx, cy, cz + dz), leaves)
                        if abs(dx) + abs(dz) < 2:
                            cells.setdefault((cx + dx, cy + 1, cz + dz), leaves)
            else:  # a young tree
                tall = 2 + int(turn[k] * 3)
                for t in range(tall):
                    cells[cx, cy + t, cz] = log
                for dx in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        if abs(dx) + abs(dz) < 2:
                            cells.setdefault((cx + dx, cy + tall, cz + dz), leaves)
                        if dx or dz:
                            cells.setdefault((cx + dx, cy + tall - 1, cz + dz), leaves)
                cells[cx, cy + tall + 1, cz] = leaves
        self._into_air(blk, x0, z0, cells)

    @staticmethod
    def _into_air(blk: np.ndarray, x0: int, z0: int, cells: dict) -> None:
        """Write cells (world coordinates) where there is air or a plant, cut to the region."""
        if not cells:
            return
        S = blk.shape[0]
        pos = np.array(list(cells), np.int64)
        val = np.array(list(cells.values()), np.uint16)
        px, py, pz = pos[:, 0] - x0, pos[:, 1], pos[:, 2] - z0
        ok = (px >= 0) & (px < S) & (pz >= 0) & (pz < S) & (py >= 1) & (py < HEIGHT - 1)
        px, py, pz, val = px[ok], py[ok], pz[ok], val[ok]
        here = blk[px, pz, py]
        free = (here == B.AIR) | _PLANT[here]
        blk[px[free], pz[free], py[free]] = val[free]

    def _features(self, blk: np.ndarray, x0: int, z0: int, col: dict, line: np.ndarray) -> None:
        """Hoodoos in the eroded mesa, boulders on the mossy hills and the windswept hills."""
        S, M = RSIZE, MARGIN
        face = col["face"]
        if not np.isin(face, (ERODED_MESA, MOSSY_HILLS, WINDSWEPT)).any():
            return
        n = (S + 2 * M) // 6 + 1
        gx = (np.arange(n, dtype=np.int64) + (x0 - M) // 6)[:, None] + np.zeros((1, n), np.int64)
        gz = (np.arange(n, dtype=np.int64) + (z0 - M) // 6)[None, :] + np.zeros((n, 1), np.int64)
        s = self.salt
        x = gx * 6 + (hash01(gx, gz, s + 111) * 6).astype(np.int64)
        z = gz * 6 + (hash01(gx, gz, s + 112) * 6).astype(np.int64)
        roll, size = hash01(gx, gz, s + 113), hash01(gx, gz, s + 114)
        ix, iz = x - (x0 - M), z - (z0 - M)
        ok = (ix >= 0) & (ix < S + 2 * M) & (iz >= 0) & (iz < S + 2 * M)
        x, z, roll, size, ix, iz = (a[ok] for a in (x, z, roll, size, ix, iz))
        f, h = face[ix, iz], col["h"][ix, iz]
        cells: dict = {}
        boxes = self._village_boxes(x0, z0)
        for k in np.flatnonzero((((f == ERODED_MESA) & (roll < 0.3)) | ((f == MOSSY_HILLS) & (roll < 0.12)) |
                                 ((f == WINDSWEPT) & (roll < 0.06))) & ~line[ix, iz]):
            cx, cz, cy = int(x[k]), int(z[k]), int(h[k]) + 1
            if any(abs(cx - bx) < pad and abs(cz - bz) < pad for bx, bz, pad in boxes):
                continue
            if f[k] == ERODED_MESA:  # a hoodoo: a thin tower of banded clay, a wider cap
                tall = 4 + int(size[k] * 9)
                wide = 1 if size[k] < 0.6 else 2
                for t in range(tall):
                    for dx in range(wide):
                        for dz in range(wide):
                            cells[cx + dx, cy + t, cz + dz] = W._BANDS[(cy + t) % len(W._BANDS)]
                for dx in range(-1, wide + 1):
                    for dz in range(-1, wide + 1):
                        cells[cx + dx, cy + tall, cz + dz] = B.TERRACOTTA
            else:  # a boulder
                r = 1.2 + size[k] * 1.3
                stone = B.MOSSY_COBBLE if f[k] == MOSSY_HILLS else B.COBBLE
                for dx in range(-2, 3):
                    for dz in range(-2, 3):
                        for dy in range(-1, 3):
                            if dx * dx + dz * dz + (dy * 1.3) ** 2 <= r * r:
                                cells[cx + dx, cy + dy, cz + dz] = stone
        self._into_air(blk, x0, z0, cells)

    # --- camps, ruins and strongholds -------------------------------------------------------------------------

    def _camp(self, cells: dict, i: int, j: int) -> None:
        key = ("camp", i, j)
        site = self._holds.get(key, 0)
        if site == 0:
            ci, cj = np.array([i], np.int64), np.array([j], np.int64)
            site = None
            if float(hash01(ci, cj, self.salt + 121)[0]) < 0.3:
                x = i * CAMP_CELL + 16 + int(float(hash01(ci, cj, self.salt + 122)[0]) * (CAMP_CELL - 32))
                z = j * CAMP_CELL + 16 + int(float(hash01(ci, cj, self.salt + 123)[0]) * (CAMP_CELL - 32))
                X3, Z3 = np.meshgrid(np.array([x - 4, x, x + 4], np.float32), np.array([z - 4, z, z + 4], np.float32),
                                     indexing="ij")
                c = self.columns(X3, Z3)
                hs, bm = c["h"], int(c["biome"][1, 1])
                if int(hs.min()) > SEA + 1 and int(hs.max()) - int(hs.min()) <= 1 and bm in _OPEN and \
                        not self._near_village(x, z, 24):
                    ruin = float(hash01(ci, cj, self.salt + 124)[0]) < 0.5
                    site = (x, int(hs[1, 1]), z, ruin, bm in (W.DESERT, W2.DUNES, W.MESA))
            self._keep_site(key, site)
        if site is None:
            return
        x, y, z, ruin, dry = site
        if ruin:  # a small ruin: broken walls round a floor, a chest in a corner
            wall = B.SANDSTONE if dry else B.COBBLE
            _box(cells, x - 3, y, z - 3, x + 3, y, z + 3, wall)
            _box(cells, x - 3, y + 1, z - 3, x + 3, y + 4, z + 3, B.AIR)
            for d in range(-3, 4):
                for wx, wz in ((x + d, z - 3), (x + d, z + 3), (x - 3, z + d), (x + 3, z + d)):
                    tall = int(float(hash01(np.array([wx]), np.array([wz]), self.salt + 125)[0]) * 4)
                    for k in range(tall):
                        cells[wx, y + 1 + k, wz] = (B.MOSSY_COBBLE if not dry and (wx + wz + k) % 3 == 0 else wall)
            cells[x + 2, y + 1, z + 2] = B.OLD_CHEST
        else:  # a camp: a fire gone out, logs to sit on, a tent of wool behind it with a chest inside
            _box(cells, x - 4, y + 1, z - 4, x + 4, y + 4, z + 7, B.AIR)
            for dx in range(-4, 5):
                for dz in range(-4, 5):
                    if 2.5 < math.hypot(dx, dz) < 3.6:
                        cells[x + dx, y, z + dz] = B.TRODDEN_PATH
            cells[x, y + 1, z] = B.CAMPFIRE_OUT
            cells[x - 2, y + 1, z] = cells[x + 2, y + 1, z] = B.OAK_LOG
            wool = B.WOOL + (0 if dry else 14)
            for tz in range(z + 3, z + 7):
                for dx, dy in ((-2, 0), (-1, 1), (0, 2), (1, 1), (2, 0)):
                    cells[x + dx, y + 1 + dy, tz] = wool
            for dx, dy in ((-1, 0), (0, 0), (1, 0), (0, 1)):  # its back wall
                cells[x + dx, y + 1 + dy, z + 6] = wool
            cells[x, y + 1, z + 5] = B.OLD_CHEST

    def _stronghold(self, cells: dict, i: int, j: int) -> None:
        """A stronghold (verge.py) and, in a world made with this generator, a stair winding down to it from the land
        north of it."""
        spot = V.stronghold_spot(self.seed, i, j)
        if spot is None or not V.stronghold_ok(self, *spot):
            return
        key = ("hold", i, j)
        got = self._holds.get(key)
        if got is None:
            x, z = spot
            got = V.stronghold_cells(x, z, self.salt & 0xFFFF)
            cx, cz, y = x, z - 24, V.STRONGHOLD_FLOOR
            top = int(self.columns(np.array([[float(cx)]], np.float32), np.array([[float(cz)]], np.float32))["h"][0, 0])
            ring = ((-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1))
            for py in range(y, top + 2):
                for dx in range(-2, 3):
                    for dz in range(-2, 3):
                        wall = abs(dx) == 2 or abs(dz) == 2
                        if py == y or (wall and py <= top) or (dx, dz) == (0, 0):
                            got[cx + dx, py, cz + dz] = B.MOSSY_COBBLE if (dx * 3 + dz + py) % 4 == 0 else B.STONE_BRICKS
                        elif not wall:
                            got[cx + dx, py, cz + dz] = B.AIR
            for k in range(top - y):  # the stair: one step up for every step round the pillar
                dx, dz = ring[k % 8]
                got[cx + dx, y + 1 + k, cz + dz] = B.STONE_BRICKS
            for k in (1, 2, 3):  # the way in from the hall's north passage
                got[x - 1, y + k, cz + 2] = got[x, y + k, cz + 2] = B.AIR
            for d in range(-2, 3):  # a collar of cobble round the top
                for e in (-3, 3):
                    got[cx + d, top, cz + e] = got[cx + e, top, cz + d] = B.COBBLE
            self._keep_site(key, got)
        cells.update(got)


_OPEN = (W.PLAINS, W.MEADOW, W.SAVANNA, W.SAVANNA_PLATEAU, W.DESERT, W.SNOWY, W.MESA, W2.FLOWER_PLAINS, W2.DUNES)


# --- the Deep ------------------------------------------------------------------------------------------------------------
LAVA_SEA, FUNGAL_FOREST, EMBER_PLAINS = 6, 7, 8
DEEP_NAMES = (*R.DeepGenerator.names, "lava_sea", "fungal_forest", "ember_plains")
BASTION_CELL = 208
if len(R._DEEP_TOP) == 6:  # (the older generators never ask for these: what they give is unchanged)
    R._DEEP_TOP = np.array([*R._DEEP_TOP.tolist(), B.BASALT, B.MYCELIUM, B.SCORIA], np.uint16)
    R._DEEP_UNDER = np.array([*R._DEEP_UNDER.tolist(), B.BASALT, B.ASH, B.SCORIA], np.uint16)


def _deep_features() -> None:
    rng = np.random.default_rng(1505)
    R._FEATURES[FUNGAL_FOREST] = [W2._mushroom(h, red, rng) for h, red in ((5, True), (7, False), (9, True),
                                                                          (6, False), (11, True), (13, False))]
    R._FEATURES[EMBER_PLAINS] = [R._trunk(h, B.MAGMA, ()) for h in (1, 1, 2, 2, 3, 1)]
    R._FEATURES[LAVA_SEA] = R._FEATURES[R.BASALT_SPIRES]
    R._DENSITY.update({FUNGAL_FOREST: 0.26, EMBER_PLAINS: 0.03, LAVA_SEA: 0.08})


_deep_features()


class DeepGenerator5(R.DeepGenerator):
    names = DEEP_NAMES

    def __init__(self, seed: int) -> None:
        super().__init__(seed, True)

    def columns(self, X: np.ndarray, Z: np.ndarray) -> dict:
        col = super().columns(X, Z)
        n = self.noise
        floor, roof, biome = col["floor"].astype(np.float32), col["roof"].astype(np.float32), col["biome"]
        b4 = n.fbm2(X / 200 + 800, Z / 200 + 800, 3)
        b5 = n.fbm2(X / 160 + 1000, Z / 160 + 1000, 3)
        sea = (b4 > 0.2) & ~np.isin(biome, (R.CRYSTAL_HOLLOWS, R.RIME_HOLLOWS))
        if sea.any():  # a sea of lava, islands of basalt in it, the roof far above
            isl = n.fbm2(X / 26 + 900, Z / 26 + 900, 2)
            k = _smoothstep(0.2, 0.28, b4)
            sea_floor = np.where(isl > 0.18, R.DEEP_SEA + 2 + (isl - 0.18) * 30, R.DEEP_SEA - 9 + isl * 4)
            floor = np.where(sea, floor + (sea_floor - floor) * k, floor)
            roof = np.where(sea, roof + 14 * k, roof)
            biome[sea & (k > 0.5)] = LAVA_SEA
        fungal = (b5 > 0.2) & np.isin(biome, (R.ASH_WASTES, R.EMBER_FOREST))
        biome[fungal] = FUNGAL_FOREST
        plains = (b5 < -0.24) & (biome == R.ASH_WASTES)
        if plains.any():  # the ember plains: level, the roof high over them
            k = _smoothstep(-0.24, -0.32, b5)
            floor = np.where(plains, floor + (40 + n.fbm2(X / 40 + 950, Z / 40 + 950, 2) * 2 - floor) * k, floor)
            roof = np.where(plains, roof + 16 * k, roof)
            biome[plains & (k > 0.4)] = EMBER_PLAINS
        shelf = biome == R.BASALT_SPIRES  # the basalt spires stand on shelves
        floor = np.where(shelf, np.floor(floor / 4) * 4 + 1, floor)
        col["floor"] = np.clip(np.round(floor), 8, 62).astype(np.int32)
        col["roof"] = np.clip(np.round(roof), 78, 124).astype(np.int32)
        return col

    def region(self, rx: int, rz: int) -> tuple[np.ndarray, np.ndarray]:
        blk, biome = super().region(rx, rz)
        S = RSIZE
        x0, z0 = rx * S, rz * S
        xi = np.arange(x0, x0 + S, dtype=np.int64)[:, None]
        zi = np.arange(z0, z0 + S, dtype=np.int64)[None, :]
        roll = hash01(xi, zi, self.salt + 131)
        _, _, X, Z, inner = self._grid(rx, rz)
        floor = self.columns(X, Z)["floor"][inner]
        f = np.clip(floor, 1, HEIGHT - 3)
        ax, az = np.arange(S)[:, None], np.arange(S)[None, :]
        free = blk[ax, az, f + 1] == B.AIR
        dry = floor > R.DEEP_SEA
        for where, block in (((biome == FUNGAL_FOREST) & (roll < 0.12), B.EMBERCAP),
                             ((biome == EMBER_PLAINS) & (roll < 0.02), B.FIRE),
                             ((biome == R.ASH_WASTES) & (roll > 0.995), B.EMBERCAP)):
            qx, qz = np.nonzero(where & free & dry)
            blk[qx, qz, f[qx, qz] + 1] = block
        m = (biome == EMBER_PLAINS) & dry & (roll > 0.9)
        qx, qz = np.nonzero(m)
        blk[qx, qz, f[qx, qz]] = B.MAGMA
        if (biome == R.BASALT_SPIRES).any():
            self._shelves(blk, x0, z0, biome)
        cells: dict = {}
        for i, j in self._site_cells(x0, z0, BASTION_CELL, 12):
            self._bastion(cells, i, j)
        _cells(blk, x0, z0, cells)
        return blk, biome

    def _shelves(self, blk: np.ndarray, x0: int, z0: int, biome: np.ndarray) -> None:
        """Rings of basalt round the pillars of the spires, every nine blocks up."""
        S = RSIZE
        n = self.noise
        cx = np.arange(x0, x0 + S + 4, 4, dtype=np.float32)
        cz = np.arange(z0, z0 + S + 4, 4, dtype=np.float32)
        cy = np.arange(0, HEIGHT + 4, 4, dtype=np.float32)
        CX, CZ, CY = np.meshgrid(cx, cz, cy, indexing="ij")
        dens = W._upsample(n.n3(CX / 46 + 7.1, CY / 40 + 2.3, CZ / 46 + 9.7), (4, 4, 4), (S, S, HEIGHT))
        for y in range(45, 110, 9):
            m = (biome == R.BASALT_SPIRES) & (dens[:, :, y] > 0.3) & (dens[:, :, y] <= 0.37) & (blk[:, :, y] == B.AIR)
            blk[:, :, y][m] = B.BASALT

    def _bastion(self, cells: dict, i: int, j: int) -> None:
        """A bastion on an isle of the lava sea: a squat tower of blackened brick, a stair, a top with a chest."""
        key = ("bastion", i, j)
        site = self._sites.get(key, 0)
        if site == 0:
            spot = self._site_spot(i, j, BASTION_CELL, 0.7)
            site = None
            if spot is not None:
                c = self.columns(np.array([[spot[0]]], np.float32), np.array([[spot[1]]], np.float32))
                if int(c["biome"][0, 0]) == LAVA_SEA:
                    site = (spot[0], max(int(c["floor"][0, 0]), R.DEEP_SEA + 1), spot[1])
            if len(self._sites) > 300:
                self._sites.clear()
            self._sites[key] = site
        if site is None:
            return
        x, y, z = site
        _box(cells, x - 6, R.DEEP_SEA - 4, z - 6, x + 6, y, z + 6, B.BASALT)  # its own isle
        _box(cells, x - 4, y + 1, z - 4, x + 4, y + 10, z + 4, B.STONE_BRICKS)
        _box(cells, x - 3, y + 1, z - 3, x + 3, y + 9, z + 3, B.AIR)
        for dx, dz in ((-4, -4), (4, -4), (-4, 4), (4, 4)):
            _box(cells, x + dx, y + 1, z + dz, x + dx, y + 13, z + dz, B.OBSIDIAN)
            cells[x + dx, y + 14, z + dz] = B.MAGMA
        for k in range(8):  # a stair round the inside
            dx, dz = ((-3, -3), (-1, -3), (1, -3), (3, -3), (3, -1), (3, 1), (3, 3), (1, 3))[k]
            cells[x + dx, y + 1 + k, z + dz] = B.STONE_BRICKS
        _box(cells, x - 3, y + 10, z - 3, x + 3, y + 10, z + 3, B.STONE_BRICKS)
        cells[x + 1, y + 10, z + 3] = cells[x + 3, y + 10, z + 3] = B.AIR  # (where the stair comes up)
        cells[x, y + 11, z] = B.OLD_CHEST
        cells[x - 2, y + 11, z - 2] = B.GOLD_BLOCK
        cells[x, y + 1, z] = B.OLD_CHEST
        cells[x + 4, y + 1, z] = cells[x + 4, y + 2, z] = B.AIR  # the door
        _box(cells, x + 5, y, z - 1, x + 9, y, z + 1, B.BASALT)  # a jetty


# --- the Sky Isles -----------------------------------------------------------------------------------------------------
CLOUD_FOREST, CRYSTAL_SPIRES, SHATTERED = 6, 7, 8
ISLE_NAMES = (*W2.IslesGenerator2.names, "cloud_forest", "crystal_spires", "shattered_reaches")
BRIDGE_CELL = 96
ARCH_R = 78
if len(R._ISLE_TOP) == 6:
    R._ISLE_TOP = np.array([*R._ISLE_TOP.tolist(), B.MOONMOSS, B.STARDUST, B.MOONMOSS], np.uint16)
_CLOUD_TREES = None


def _cloud_trees() -> list:
    global _CLOUD_TREES  # noqa: PLW0603 - made once
    if _CLOUD_TREES is None:
        rng = np.random.default_rng(1606)
        _CLOUD_TREES = [W._tall_tree(h, B.PALE_LOG, B.PALE_LEAVES, rng) for h in (9, 10, 11, 12, 13, 15)]
    return _CLOUD_TREES


def _crystal(h: int) -> tuple:
    cells = {(0, y, 0): B.DEEP_CRYSTAL for y in range(h)}
    for y in range(h // 2):
        for dx, dz in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            cells[dx, y, dz] = B.DEEP_CRYSTAL
    cells[0, h, 0] = B.PRISM
    return _template(cells, B.DEEP_CRYSTAL)


_CRYSTALS = [_crystal(h) for h in (5, 7, 9, 12, 15, 19)]


class IslesGenerator5(W2.IslesGenerator2):
    names = ISLE_NAMES

    def columns(self, X: np.ndarray, Z: np.ndarray) -> dict:
        col = super().columns(X, Z)
        n = self.noise
        r, m, top, thick, biome = col["r"], col["m"], col["top"], col["thick"], col["biome"]
        far = np.clip((r - 130) / 30, 0, 1)
        alt = n.fbm2(X / 240 + 1300, Z / 240 + 1300, 2) * 26 * far  # isles at many heights
        b6 = n.fbm2(X / 200 + 1500, Z / 200 + 1500, 2)
        shattered = (b6 > 0.22) & (r > 160)
        m = np.where(shattered, m - 0.35, m)
        islet = n.fbm2(X / 13 + 1400, Z / 13 + 1400, 2) - np.where(shattered, 0.22, 0.4)
        small = (m <= 0) & (islet > 0) & (r > 140)
        m = np.where(small, islet * 3, m)
        top = np.round(top + alt + np.where(small, n.fbm2(X / 60 + 1450, Z / 60 + 1450, 2) * 10, 0)).astype(np.int32)
        thick = np.where(small, 1 + np.sqrt(np.clip(islet * 3, 0, 1)) * 9, thick).astype(np.int32)
        b5 = n.fbm2(X / 180 + 1600, Z / 180 + 1600, 2)
        free = (biome == R.SKY_ISLES) & (r > 140)
        biome[free & (b5 > 0.2)] = CLOUD_FOREST
        biome[free & (b5 < -0.25)] = CRYSTAL_SPIRES
        biome[(shattered | small) & (r > 140) & (biome == R.SKY_ISLES)] = SHATTERED
        col.update({"m": m, "top": np.clip(top, 8, HEIGHT - 24).astype(np.int32), "thick": thick, "biome": biome})
        return col

    def region(self, rx: int, rz: int) -> tuple[np.ndarray, np.ndarray]:
        blk, biome = super().region(rx, rz)
        S = RSIZE
        x0, z0, XF, ZF, inner = self._grid(rx, rz)
        col = self.columns(XF, ZF)
        x, z, ix, iz, roll, variant = self._candidates(x0, z0)
        cm, ct, cb = col["m"][ix, iz], col["top"][ix, iz], col["biome"][ix, iz]
        trees = _cloud_trees()
        for v in range(6):
            for sel, tpl in (((variant == v) & (cm > 0.08) & (roll < 0.3) & (cb == CLOUD_FOREST), trees[v]),
                             ((variant == v) & (cm > 0.06) & (roll < 0.12) & (cb == CRYSTAL_SPIRES), _CRYSTALS[v]),
                             ((variant == v) & (cm > 0.2) & (roll > 0.97) & (cb == SHATTERED), R._PILLARS[v])):
                if sel.any():
                    _stamp(blk, x0, z0, x[sel], ct[sel] + 1, z[sel], tpl)
        xi = np.arange(x0, x0 + S, dtype=np.int64)[:, None]
        zi = np.arange(z0, z0 + S, dtype=np.int64)[None, :]
        rr = hash01(xi, zi, self.salt + 141)
        b, top, m = col["biome"][inner], col["top"][inner], col["m"][inner]
        cloud = (b == CLOUD_FOREST) & (m > 0) & (rr < 0.05)  # cloud puffs among the trees
        qx, qz = np.nonzero(cloud)
        for dy in (8, 9):
            ys = np.clip(top[qx, qz] + dy, 1, HEIGHT - 2)
            ok = blk[qx, qz, ys] == B.AIR
            blk[qx[ok], qz[ok], ys[ok]] = B.CLOUD
        self._waterfalls(blk, x0, z0, col)
        cells: dict = {}
        for i in range((x0 - 40) // BRIDGE_CELL, (x0 + S + 40) // BRIDGE_CELL + 1):
            for j in range((z0 - 40) // BRIDGE_CELL, (z0 + S + 40) // BRIDGE_CELL + 1):
                self._bridge(cells, i, j)
        if abs(x0 + S / 2) < ARCH_R + S and abs(z0 + S / 2) < ARCH_R + S:
            self._arches(cells, x0, z0)
        _cells(blk, x0, z0, cells)
        self._hanging(blk, x0, z0, b)
        return blk, biome

    def _waterfalls(self, blk: np.ndarray, x0: int, z0: int, col: dict) -> None:
        """Off the edge of an isle, a spring pours into nothing: a source in a notch of the edge, a falling column
        beside it (the running water's own falling state, so it is what the water would do of itself)."""
        S, M = RSIZE, MARGIN
        m, top, b = col["m"], col["top"], col["biome"]
        land = m > 0.05
        n = S + 2 * M
        gx = np.arange(x0 - M, x0 + S + M, dtype=np.int64)[:, None] + np.zeros((1, n), np.int64)
        gz = np.arange(z0 - M, z0 + S + M, dtype=np.int64)[None, :] + np.zeros((n, 1), np.int64)
        roll = hash01(gx, gz, self.salt + 151)
        ok = land & (roll < 0.01) & np.isin(b, (R.SKY_ISLES, CLOUD_FOREST, W2.SUN_MEADOWS, W2.VIOLET_GARDENS)) & \
            (col["r"] > 60)
        for i, j in zip(*np.nonzero(ok), strict=False):
            if not (1 <= i < n - 1 and 1 <= j < n - 1):
                continue
            t = int(top[i, j])
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if m[i + di, j + dj] > 0:
                    continue
                sx, sz = i - M, j - M
                if 0 <= sx < S and 0 <= sz < S:
                    blk[sx, sz, t] = B.WATER
                    blk[sx, sz, t - 1] = B.VOIDSTONE
                fx, fz = i + di - M, j + dj - M
                if 0 <= fx < S and 0 <= fz < S:
                    length = 18 + int(roll[i, j] * 2400) % 22
                    for y in range(max(t - length, 2), t + 1):
                        if blk[fx, fz, y] == B.AIR:
                            blk[fx, fz, y] = B.FLOW + 7
                break

    def _bridge(self, cells: dict, i: int, j: int) -> None:
        """A broken bridge of stone bricks across a gap between two isles (only where both ends meet land)."""
        key = ("bridge", i, j)
        site = self._sites.get(key, 0)
        if site == 0:
            ci, cj = np.array([i], np.int64), np.array([j], np.int64)
            site = None
            if float(hash01(ci, cj, self.salt + 161)[0]) < 0.45:
                x = i * BRIDGE_CELL + 30 + int(float(hash01(ci, cj, self.salt + 162)[0]) * (BRIDGE_CELL - 60))
                z = j * BRIDGE_CELL + 30 + int(float(hash01(ci, cj, self.salt + 163)[0]) * (BRIDGE_CELL - 60))
                along_x = float(hash01(ci, cj, self.salt + 164)[0]) < 0.5
                span = np.arange(-26, 27, dtype=np.float32)
                xs = (x + span) if along_x else np.full(span.shape, x, np.float32)
                zs = np.full(span.shape, z, np.float32) if along_x else (z + span)
                c = self.columns(xs[None, :], zs[None, :])
                land = c["m"][0] > 0.05
                tops = c["top"][0]
                if land.any() and not land.all() and math.hypot(x, z) > 100:
                    a, bb = int(np.argmax(land)), len(land) - 1 - int(np.argmax(land[::-1]))
                    lo = [k for k in range(len(land)) if land[k]]
                    # the gap: from the last land of the first isle to the first land of the next
                    runs = [(k, k2) for k, k2 in zip(lo, lo[1:], strict=False) if k2 - k > 4]
                    if runs and a < bb:
                        k, k2 = runs[0]
                        y = int(max(tops[k], tops[k2]))
                        if abs(int(tops[k]) - int(tops[k2])) <= 5:
                            site = (x, z, along_x, k - 26, k2 - 26, y)
            if len(self._sites) > 300:
                self._sites.clear()
            self._sites[key] = site
        if site is None:
            return
        x, z, along_x, a, bb, y = site
        for s in range(a, bb + 1):
            broken = float(hash01(np.array([x + s]), np.array([z]), self.salt + 165)[0]) < 0.12
            for w in (-1, 0, 1):
                bx, bz = (x + s, z + w) if along_x else (x + w, z + s)
                if broken and w != 0:
                    continue
                if not broken:
                    cells[bx, y, bz] = B.STONE_BRICKS
                if w and s % 5 == 0:
                    cells[bx, y + 1, bz] = B.STONE_BRICKS

    def _arches(self, cells: dict, x0: int, z0: int) -> None:
        """Eight arches of windstone round the Wyrm's isle, a light under each."""
        for k in range(8):
            a = k * math.pi / 4 + 0.39
            cx, cz = ARCH_R * math.cos(a), ARCH_R * math.sin(a)
            tx, tz = -math.sin(a), math.cos(a)
            c = self.columns(np.array([[cx]], np.float32), np.array([[cz]], np.float32))
            base = int(c["top"][0, 0]) if float(c["m"][0, 0]) > 0 else R.ISLE_TOP
            for side in (-4, 4):
                px, pz = round(cx + tx * side), round(cz + tz * side)
                if not (x0 - 8 <= px < x0 + RSIZE + 8 and z0 - 8 <= pz < z0 + RSIZE + 8):
                    continue
                _box(cells, px, base - 6, pz, px, base + 22, pz, B.WINDSTONE)
            for t in range(-4, 5):
                px, pz = round(cx + tx * t), round(cz + tz * t)
                cells[px, base + 23, pz] = B.VOIDSTONE
                cells[px, base + 24, pz] = B.VOIDSTONE if abs(t) < 4 else B.AIR
            cells[round(cx), base + 22, round(cz)] = B.GLOWSTONE

    def _hanging(self, blk: np.ndarray, x0: int, z0: int, b: np.ndarray) -> None:
        """Pale roots hanging under the cloud forests and the crystal spires."""
        if not np.isin(b, (CLOUD_FOREST, CRYSTAL_SPIRES)).any():
            return
        S = RSIZE
        xi = np.arange(x0, x0 + S, dtype=np.int64)[:, None]
        zi = np.arange(z0, z0 + S, dtype=np.int64)[None, :]
        roll, kind = hash01(xi, zi, self.salt + 171), hash01(xi, zi, self.salt + 172)
        solid = blk == B.VOIDSTONE
        low = np.argmax(solid, axis=2)
        xs, zs = np.nonzero(solid.any(axis=2) & (roll < 0.12) & (low > 14) & np.isin(b, (CLOUD_FOREST, CRYSTAL_SPIRES)))
        tall = 1 + (kind[xs, zs] * 7).astype(np.int64)
        for k in range(7):
            sel = tall > k
            px, pz, py = xs[sel], zs[sel], low[xs[sel], zs[sel]] - 1 - k
            free = blk[px, pz, py] == B.AIR
            blk[px[free], pz[free], py[free]] = B.HANGING_ROOTS


__all__ = ["DEEP_NAMES", "FACES", "FACE_OF", "ISLE_NAMES", "NAMES5", "DeepGenerator5", "Generator5", "IslesGenerator5"]
