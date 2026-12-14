"""The Verge (stage 3): the last realm, and the way there.

* **The Verge** is reached only through the Verge Gate of an old stronghold, lit with the three keys of the great foes
  (the Wyrm Plume, the Ember Heart and the Warden's Bough; stage3.py). It is a realm of isles in a violet gloaming:
  in the middle, the **Sovereign's Isle**, a level disc of riftstone with four anchor stones on pillars round it
  (the Gloam Sovereign rises there); a causeway (broken here and there) runs to it from the landing isle in the
  south. Further out, the outer lands: the **gloam wastes** (ashen sand, spikes of vergestone), the **hollowwood**
  (hollowwood trees on vergemoss), the **dusk meadows** (wisp grass and duskblooms), the **prism fields** (clusters
  of prism) and the **riftlands** (bare cracked stone, broken walls); and the spire cities of those who lived here,
  on the isles or out on plazas of their own, whose top rooms keep the best of what they left (glider wings among it).
* **Strongholds** lie deep under the overworld, one in some squares of ``STRONGHOLD_CELL`` blocks: a vaulted hall
  with the Verge Gate on a dais, side rooms with old chests. A world made with generator 5 has them in its land; an
  older world has them built when a player first comes near one (stage3.py), so that its land is never changed
  where anyone has been. The Verge Seeker points to the nearest.

Every block here is a pure function of the seed, as in the other realms."""

from __future__ import annotations

import math

import numpy as np

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft.realms import _Realm, _box, _cells, _stamp
from app.arcade.games.blockcraft.worldgen import HEIGHT, RSIZE, _round_tree, _template, hash01

VERGE_TOP = 64  # the floor of the Sovereign's arena
ARENA_R = 30  # its radius
PYLONS = tuple((round(20 * math.cos(a)), round(20 * math.sin(a))) for a in (0.785, 2.356, 3.927, 5.498))
PYLON_TOP = VERGE_TOP + 5  # the anchor stones stand here (in reach from the step at the pillar's foot)
LANDING = (0.5, -128.5)  # where a traveller comes out (the gate home is built there)
CITY_CELL = 176
GATE_HOME = (0, VERGE_TOP + 1, 9)  # the gate home that opens when the Sovereign falls (its opening's lowest corner)
(HEART, GLOAM_WASTES, HOLLOWWOOD, DUSK_MEADOWS, PRISM_FIELDS, RIFTLANDS) = range(6)
NAMES = ("verge_heart", "gloam_wastes", "hollowwood", "dusk_meadows", "prism_fields", "riftlands")
_TOP = np.array([B.RIFTSTONE, B.GLOAM_SAND, B.VERGE_MOSS, B.VERGE_MOSS, B.VERGE_STONE, B.VERGE_STONE], np.uint16)
STRONGHOLD_CELL = 640
STRONGHOLD_FLOOR = 20  # the hall's floor
_HOLLOW_TREES = None


def _hollow_trees() -> list:
    global _HOLLOW_TREES  # noqa: PLW0603 - made once
    if _HOLLOW_TREES is None:
        rng = np.random.default_rng(1771)
        _HOLLOW_TREES = [_round_tree(h, B.VERGE_LOG, B.VERGE_LEAVES, rng) for h in (5, 6, 7, 8, 9, 11)]
    return _HOLLOW_TREES


def _spike(h: int, block: int, tip: int) -> tuple:
    cells = {(0, y, 0): block for y in range(h)}
    cells[0, h, 0] = tip
    for dx, dz in ((1, 0), (0, 1), (-1, 0), (0, -1)):
        for y in range(max(1, h // 3)):
            cells[dx, y, dz] = block
    return _template(cells, block)


_SPIKES = [_spike(h, B.VERGE_STONE, B.VERGE_STONE) for h in (3, 5, 6, 8, 10, 13)]
_PRISMS = [_spike(h, B.PRISM, B.PRISM) for h in (1, 2, 2, 3, 4, 5)]


class VergeGenerator(_Realm):
    dim = "verge"
    names = NAMES

    def __init__(self, seed: int) -> None:
        super().__init__(seed, 0x7F4A7C15)

    def columns(self, X: np.ndarray, Z: np.ndarray) -> dict:
        n = self.noise
        r = np.sqrt(X * X + Z * Z)
        outer = n.fbm2(X / 140 + 17, Z / 140 + 17, 4) * 1.2 + n.fbm2(X / 30 + 70, Z / 30 + 70, 2) * 0.25 - 0.1
        m = np.where(r > 104, outer * np.clip((r - 104) / 30, 0, 1), -1.0)
        heart = np.clip(1.0 - r / (ARENA_R + 4), 0, 1)
        m = np.maximum(m, heart * 2.0 - 0.05)
        lx, lz = X - LANDING[0], Z - LANDING[1]  # the landing isle
        m = np.maximum(m, np.clip(1.0 - np.sqrt(lx * lx + lz * lz) / 16, 0, 1) * 1.5 - 0.05)
        hills = n.fbm2(X / 48 + 300, Z / 48 + 300, 3)
        top = VERGE_TOP + hills * 10 + np.clip(m, 0, 1) * 4 + n.fbm2(X / 400 + 9, Z / 400 + 9, 2) * 14
        top = np.where(r <= ARENA_R + 2, VERGE_TOP, top)
        top = np.where(np.sqrt(lx * lx + lz * lz) < 14, VERGE_TOP, top)
        thick = 3 + np.sqrt(np.clip(m, 0, 1.5)) * 26 + n.fbm2(X / 11 + 400, Z / 11 + 400, 2) * 4
        b1 = n.fbm2(X / 210 + 510, Z / 210 + 510, 3)
        b2 = n.fbm2(X / 170 + 610, Z / 170 + 610, 3)
        biome = np.full(X.shape, GLOAM_WASTES, np.uint8)
        biome[b1 > 0.12] = HOLLOWWOOD
        biome[(b1 <= 0.12) & (b2 > 0.15)] = DUSK_MEADOWS
        biome[(b1 < -0.15) & (b2 < 0.0)] = PRISM_FIELDS
        biome[(b2 < -0.2) & (b1 > -0.05) & (b1 <= 0.12)] = RIFTLANDS
        biome[r <= ARENA_R + 4] = HEART
        return {"m": m, "top": np.round(top).astype(np.int32), "thick": np.maximum(np.round(thick), 1).astype(np.int32),
                "r": r, "biome": biome}

    def find_spawn(self) -> tuple[float, float, float]:
        return LANDING[0], float(VERGE_TOP + 1), LANDING[1]

    def region(self, rx: int, rz: int) -> tuple[np.ndarray, np.ndarray]:
        S, H = RSIZE, HEIGHT
        x0, z0, X, Z, inner = self._grid(rx, rz)
        col = self.columns(X, Z)
        m, top, thick, r = (col[k][inner] for k in ("m", "top", "thick", "r"))
        biome = col["biome"][inner]
        Y = np.arange(H, dtype=np.int32)[None, None, :]
        land = (m > 0)[:, :, None]
        t3 = top[:, :, None]
        blk = np.where(land & (Y <= t3) & (Y >= t3 - thick[:, :, None]), B.VERGE_STONE, B.AIR).astype(np.uint16)
        li, lj = np.nonzero((m > 0) & (top > 0) & (top < H - 20))
        lt, lb = top[li, lj], biome[li, lj]
        blk[li, lj, lt] = _TOP[lb]
        under = (lb == GLOAM_WASTES) & (lt > 2)
        blk[li[under], lj[under], lt[under] - 1] = B.GLOAM_SAND
        xi = np.arange(x0, x0 + S, dtype=np.int64)[:, None]
        zi = np.arange(z0, z0 + S, dtype=np.int64)[None, :]
        roll = hash01(xi, zi, self.salt + 31)
        ok = (m > 0.05) & (top < H - 20) & (r > ARENA_R + 4)
        ax, az = np.nonzero(ok)
        tt = top[ax, az]
        rr, bb = roll[ax, az], biome[ax, az]
        for sel, block in (((bb == DUSK_MEADOWS) & (rr < 0.22), B.VERGE_GRASS), ((bb == DUSK_MEADOWS) & (rr > 0.94), B.DUSKBLOOM),
                           ((bb == HOLLOWWOOD) & (rr < 0.08), B.VERGE_GRASS), ((bb == HOLLOWWOOD) & (rr > 0.975), B.DUSKBLOOM),
                           ((bb == GLOAM_WASTES) & (rr < 0.012), B.DUSKBLOOM), ((bb == RIFTLANDS) & (rr < 0.02), B.PEBBLES)):
            blk[ax[sel], az[sel], tt[sel] + 1] = block
        x, z, ix, iz, roll4, variant = self._candidates(x0, z0)
        cm, ct, cb, cr = col["m"][ix, iz], col["top"][ix, iz], col["biome"][ix, iz], col["r"][ix, iz]
        trees = _hollow_trees()
        for v in range(6):
            base = (variant == v) & (cm > 0.1) & (cr > ARENA_R + 8) & (ct < H - 30)
            for sel, tpl in ((base & (cb == HOLLOWWOOD) & (roll4 < 0.2), trees[v]),
                             (base & (cb == GLOAM_WASTES) & (roll4 < 0.05), _SPIKES[v]),
                             (base & (cb == PRISM_FIELDS) & (roll4 < 0.18), _PRISMS[v]),
                             (base & (cb == RIFTLANDS) & (roll4 < 0.03), _SPIKES[v // 2])):
                if sel.any():
                    _stamp(blk, x0, z0, x[sel], ct[sel] + 1, z[sel], tpl)
        cells: dict = {}
        reach = ARENA_R + 2
        if x0 <= reach and x0 + S > -reach and z0 <= reach and z0 + S > -reach:
            arena_cells(cells)
        if x0 <= 3 and x0 + S > -3 and z0 <= -ARENA_R and z0 + S > round(LANDING[1]) + 12:
            self._causeway(cells)
        for i, j in self._site_cells(x0, z0, CITY_CELL, 24):
            self._city(cells, i, j)
        _cells(blk, x0, z0, cells)
        self._roots(blk, x0, z0)
        return blk, biome.copy()

    def _causeway(self, cells: dict) -> None:
        """A causeway of vergestone bricks from the landing isle to the arena, three wide, broken in a few places."""
        z1 = round(LANDING[1]) + 12
        for z in range(z1, -ARENA_R + 1):
            gap = float(hash01(np.array([0]), np.array([z]), self.salt + 51)[0]) < 0.05 and -100 < z < -40
            for x in (-1, 0, 1):
                if gap and x != 1:
                    continue  # (a stone or two have fallen: one side still holds)
                cells[x, VERGE_TOP, z] = B.VERGE_BRICKS
                cells[x, VERGE_TOP - 1, z] = B.VERGE_STONE
            if z % 8 == 0:
                for x in (-2, 2):
                    cells[x, VERGE_TOP, z] = B.VERGE_BRICKS
                    cells[x, VERGE_TOP + 1, z] = B.VERGE_BRICKS
                    cells[x, VERGE_TOP + 2, z] = B.VERGE_LAMP

    def _city(self, cells: dict, i: int, j: int) -> None:
        """A spire city: three to five towers about a plaza, joined by bridges; the top room of the tallest holds an
        old chest (the best loot of the realm)."""
        key = (i, j)
        if key not in self._sites:
            spot = self._site_spot(i, j, CITY_CELL, 0.4)
            site = None
            if spot is not None and math.hypot(*spot) > 220:
                c = self.columns(np.array([[spot[0]]], np.float32), np.array([[spot[1]]], np.float32))
                if int(c["top"][0, 0]) < HEIGHT - 50:  # (on an isle, or out on its own plaza over the void)
                    site = (spot[0], int(c["top"][0, 0]), spot[1])
            if len(self._sites) > 300:
                self._sites.clear()
            self._sites[key] = site
        site = self._sites[key]
        if site is None:
            return
        x, y, z = site
        rng = np.random.default_rng([self.seed & 0xFFFFFFFF, i & 0xFFFF, j & 0xFFFF, 5])
        _box(cells, x - 9, y - 2, z - 9, x + 9, y, z + 9, B.VERGE_STONE)
        _box(cells, x - 9, y, z - 9, x + 9, y, z + 9, B.VERGE_BRICKS)
        _box(cells, x - 9, y + 1, z - 9, x + 9, y + 3, z + 9, B.AIR)
        n = int(rng.integers(3, 6))
        towers = []
        for k in range(n):
            a = k * 2 * math.pi / n + float(rng.uniform(-0.3, 0.3))
            tx, tz = x + round(math.cos(a) * 6), z + round(math.sin(a) * 6)
            th = int(rng.integers(12, 22)) + (10 if k == 0 else 0)
            towers.append((tx, tz, th))
            _box(cells, tx - 2, y + 1, tz - 2, tx + 2, y + th, tz + 2, B.VERGE_BRICKS)
            _box(cells, tx - 1, y + 1, tz - 1, tx + 1, y + th - 1, tz + 1, B.AIR)
            for h in range(y + 1, y + th - 1):  # a ladder of lamps and steps up the inside
                cells[tx - 1 + (h % 3), h, tz - 1 + ((h // 3) % 2) * 2] = B.VERGE_STONE
            cells[tx, y + th, tz] = B.VERGE_LAMP
            for dx, dz in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                cells[tx + dx, y + th + 1, tz + dz] = B.VERGE_BRICKS
            for h in (y + 5, y + 10, y + 15):
                if h < y + th - 1:
                    cells[tx + 2, h, tz] = cells[tx - 2, h, tz] = B.PRISM  # windows of light
            cells[tx, y + 1, tz + 2] = cells[tx, y + 2, tz + 2] = B.AIR  # the door
            if k == 0:
                cells[tx, y + th - 1, tz] = B.OLD_CHEST
        for (ax, az, ah), (bx, bz, bh) in zip(towers, towers[1:], strict=False):  # bridges from tower to tower, a third of the way up
            hy = y + min(ah, bh) // 2
            steps = max(abs(bx - ax), abs(bz - az))
            for s in range(steps + 1):
                px, pz = round(ax + (bx - ax) * s / max(steps, 1)), round(az + (bz - az) * s / max(steps, 1))
                if cells.get((px, hy, pz)) != B.AIR:
                    cells.setdefault((px, hy, pz), B.VERGE_BRICKS)
        cells[x, y + 1, z] = B.VERGE_LAMP

    def _roots(self, blk: np.ndarray, x0: int, z0: int) -> None:
        S = RSIZE
        xi = np.arange(x0, x0 + S, dtype=np.int64)[:, None]
        zi = np.arange(z0, z0 + S, dtype=np.int64)[None, :]
        roll, kind = hash01(xi, zi, self.salt + 63), hash01(xi, zi, self.salt + 64)
        solid = blk == B.VERGE_STONE
        low = np.argmax(solid, axis=2)
        xs, zs = np.nonzero(solid.any(axis=2) & (roll < 0.04) & (low > 12))
        tall = 1 + (kind[xs, zs] * 5).astype(np.int64)
        for k in range(5):
            sel = tall > k
            px, pz, py = xs[sel], zs[sel], low[xs[sel], zs[sel]] - 1 - k
            free = blk[px, pz, py] == B.AIR
            blk[px[free], pz[free], py[free]] = B.HANGING_ROOTS


def arena_cells(cells: dict) -> None:
    """The Sovereign's arena: a disc of riftstone with a low rim of bricks and lamps, a dais in the middle, four
    pillars with an anchor stone on each."""
    y = VERGE_TOP
    for x in range(-ARENA_R - 1, ARENA_R + 2):
        for z in range(-ARENA_R - 1, ARENA_R + 2):
            d = math.hypot(x, z)
            if d <= ARENA_R - 0.5:
                cells[x, y, z] = B.RIFTSTONE
                cells[x, y - 1, z] = B.VERGE_STONE
            elif d <= ARENA_R + 0.7:
                cells[x, y, z] = B.VERGE_BRICKS
                if (x * 7 + z * 3) % 9 == 0:
                    cells[x, y + 1, z] = B.VERGE_LAMP
    _box(cells, -2, y + 1, -2, 2, y + 1, 2, B.VERGE_BRICKS)
    cells[0, y + 2, 0] = B.PRISM
    for px, pz in PYLONS:
        _box(cells, px - 1, y + 1, pz - 1, px + 1, y + 1, pz + 1, B.VERGE_BRICKS)
        for k in range(1, PYLON_TOP - y):
            cells[px, y + k, pz] = B.RIFTSTONE
        cells[px, PYLON_TOP, pz] = B.ANCHOR


# --- strongholds ---------------------------------------------------------------------------------------------------------

def stronghold_spot(seed: int, i: int, j: int) -> tuple | None:
    """Where the stronghold of square (i, j) stands (x, z of its gate), or None: there is none there."""
    ci, cj = np.array([i], np.int64), np.array([j], np.int64)
    salt = (int(seed) * 0x2545F491 + 0x6A09E667) & 0xFFFFFFFFFFFF
    if float(hash01(ci, cj, salt + 1)[0]) >= 0.6:
        return None
    x = i * STRONGHOLD_CELL + 48 + int(float(hash01(ci, cj, salt + 2)[0]) * (STRONGHOLD_CELL - 96))
    z = j * STRONGHOLD_CELL + 48 + int(float(hash01(ci, cj, salt + 3)[0]) * (STRONGHOLD_CELL - 96))
    if math.hypot(x, z) < 360:
        return None  # (never right by the start)
    return x, z


def strongholds_near(gen, x: float, z: float, reach: int = 3) -> list:  # noqa: ANN001 - an overworld generator
    """The strongholds in the squares round (x, z): [(x, y of the floor, z)], nearest first. ``gen`` says where land
    is (none under deep water)."""
    ci, cj = math.floor(x / STRONGHOLD_CELL), math.floor(z / STRONGHOLD_CELL)
    out = []
    for i in range(ci - reach, ci + reach + 1):
        for j in range(cj - reach, cj + reach + 1):
            spot = stronghold_spot(gen.seed, i, j)
            if spot is not None and stronghold_ok(gen, *spot):
                out.append((spot[0], STRONGHOLD_FLOOR, spot[1]))
    out.sort(key=lambda s: math.hypot(s[0] - x, s[2] - z))
    return out


def stronghold_ok(gen, x: int, z: int) -> bool:  # noqa: ANN001
    cache = getattr(gen, "_hold_ok", None)
    if cache is None:
        cache = gen._hold_ok = {}
    if (x, z) not in cache:
        c = gen.columns(np.array([[float(x)]], np.float32), np.array([[float(z)]], np.float32))
        cache[x, z] = int(c["h"][0, 0]) > STRONGHOLD_FLOOR + 16
    return cache[x, z]


def stronghold_cells(x: int, z: int, salt: int = 0) -> dict:
    """The blocks of a stronghold whose gate stands at (x, z): a vaulted hall 21 x 21 with the gate (along x) on a
    dais in the middle, a side room with old chests either side, and short passages that end in the rock."""
    y = STRONGHOLD_FLOOR
    cells: dict = {}

    def stone(px: int, py: int, pz: int) -> int:
        h = (px * 73856093 ^ py * 19349663 ^ pz * 83492791 ^ salt) & 0xFF
        return B.MOSSY_COBBLE if h < 40 else (B.COBBLE if h < 64 else B.STONE_BRICKS)

    for px in range(x - 11, x + 12):
        for pz in range(z - 11, z + 12):
            for py in range(y - 1, y + 12):
                edge = abs(px - x) == 11 or abs(pz - z) == 11 or py in (y - 1, y + 11)
                cells[px, py, pz] = stone(px, py, pz) if edge else B.AIR
    _box(cells, x - 10, y, z - 10, x + 10, y, z + 10, B.STONE_BRICKS)
    for dx, dz in ((-7, -7), (7, -7), (-7, 7), (7, 7)):  # pillars with lamps
        _box(cells, x + dx, y + 1, z + dz, x + dx, y + 10, z + dz, B.STONE_BRICKS)
        cells[x + dx, y + 10, z + dz] = B.VERGE_LAMP
        cells[x + dx, y + 4, z + dz] = B.VERGE_BRICKS
    _box(cells, x - 4, y + 1, z - 2, x + 3, y + 1, z + 2, B.VERGE_BRICKS)  # the dais
    for px in range(x - 3, x + 3):  # the gate: a ring of frame (6 x 7) standing along x, its opening 4 x 5
        for k in range(7):
            ring = px in (x - 3, x + 2) or k in (0, 6)
            cells[px, y + 2 + k, z] = B.GATE_FRAME if ring else B.AIR
    for side in (-1, 1):  # the side rooms
        rx = x + side * 15
        for px in range(rx - 3, rx + 4):
            for pz in range(z - 4, z + 5):
                for py in range(y - 1, y + 6):
                    edge = abs(px - rx) == 3 or abs(pz - z) == 4 or py in (y - 1, y + 5)
                    cells[px, py, pz] = stone(px, py, pz) if edge else B.AIR
        for px in range(min(x + side * 11, rx - side * 3), max(x + side * 11, rx - side * 3) + 1):
            cells[px, y + 1, z] = cells[px, y + 2, z] = B.AIR  # the doorway between
        cells[rx + side * 2, y, z - 3] = B.STONE_BRICKS
        cells[rx + side * 2, y + 1, z - 3] = B.OLD_CHEST
        cells[rx + side * 2, y + 1, z + 3] = B.OLD_CHEST
        cells[rx, y + 4, z] = B.VERGE_LAMP
        for pz in range(z - 3, z + 4):
            cells[rx - side * 2, y + 1, pz] = B.BOOKSHELF
    for side in (-1, 1):  # passages north and south, ending in the rock
        for pz in range(z + side * 11, z + side * 22, side):
            for k in (1, 2, 3):
                cells[x, y + k, pz] = B.AIR
                cells[x - 1, y + k, pz] = B.AIR
            cells[x, y, pz] = cells[x - 1, y, pz] = B.STONE_BRICKS
    return cells


__all__ = ["ARENA_R", "GATE_HOME", "LANDING", "NAMES", "PYLONS", "PYLON_TOP", "STRONGHOLD_CELL", "STRONGHOLD_FLOOR",
           "VERGE_TOP", "VergeGenerator", "arena_cells", "stronghold_cells", "stronghold_spot", "strongholds_near"]
