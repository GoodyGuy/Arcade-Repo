"""Generator 6 (stage 4): generator 5's lands, each biome reading as itself. A world keeps the generator it was made
with for good (flatgen.GEN_NOW, worldgen.make_generator), so worlds of generator 5 and older stay block for block.

* **the odd lands are rare**: a mushroom glade, a blossom grove or a field of flowers stands only where one wide,
  slow field of chance says so (a glade at one end of it, a grove at the other), so most woods are plain woods;
  elsewhere the land is the wood or meadow it would have been;
* **soft borders**: where two biomes meet, each column near the line takes its biome, its ground block and its face
  from a neighbour up to two blocks off, picked at random: the border is a few blocks of mixed ground, plants and
  trees, not a ruled line (the grass colour of each biome blends the same way in render.py);
* **ground cover by biome** (worldgen5.Generator5._ground, when the version is 6): flower patches only on mild green
  land, mushrooms on the ground mostly brown and mostly in the dark needle woods."""

from __future__ import annotations

import numpy as np

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import worldgen as W
from app.arcade.games.blockcraft import worldgen2 as W2
from app.arcade.games.blockcraft.worldgen import MARGIN, RSIZE, SEA, hash01
from app.arcade.games.blockcraft.worldgen5 import NAMES5, Generator5

GLADE_ODD, GROVE_ODD, FLOWERS_ODD = 0.3, -0.3, 0.12  # where the field of chance lets each of them be (0.3: a
# glade or a grove in sight from about one place in six; at 0.17 it was nearly one in two)
BLEND = 2  # how far (blocks) a column may take its biome from, at a border
_SOFT_TOP = np.zeros(B.NB, bool)  # ground blocks a border may mix
_SOFT_TOP[[B.GRASS, B.SNOWY_GRASS, B.DRY_GRASS, B.MARSH_GRASS, B.PODZOL, B.MYCELIUM, B.MOSS, B.SAND, B.RED_SAND,
           B.GRAVEL, B.SNOW, B.MUD, B.DIRT]] = True


class Generator6(Generator5):
    """See the module docstring."""

    version = 6
    names = NAMES5

    def columns(self, X: np.ndarray, Z: np.ndarray) -> dict:
        col = super().columns(X, Z)
        b, old, top, face = col["biome"], col["old"], col["top"], col["face"]
        odd = self.noise.fbm2(X / 900 + 6100, Z / 900 + 6100, 2)
        m = (b == W2.GLADE) & (odd < GLADE_ODD)
        b[m] = old[m]
        top[m & (top == B.MYCELIUM)] = B.GRASS
        m = (b == W2.BLOSSOM) & (odd > GROVE_ODD)
        b[m] = old[m]
        m = (b == W2.FLOWER_PLAINS) & (np.abs(odd) > FLOWERS_ODD)
        b[m] = old[m]
        if X.shape == (RSIZE + 2 * MARGIN, RSIZE + 2 * MARGIN):  # a region's columns: mix the borders
            n = X.shape[0]
            xi, zi = X.astype(np.int64), Z.astype(np.int64)
            span = 2 * BLEND + 1
            di = (hash01(xi, zi, self.salt + 611) * span).astype(np.int64) - BLEND
            dj = (hash01(xi, zi, self.salt + 612) * span).astype(np.int64) - BLEND
            ii = np.clip(np.arange(n)[:, None] + di, 0, n - 1)
            jj = np.clip(np.arange(n)[None, :] + dj, 0, n - 1)
            h = col["h"]
            nb, ntop, nface = b[ii, jj], top[ii, jj], face[ii, jj]
            take = ((nb != b) | (nface != face)) & _SOFT_TOP[top] & _SOFT_TOP[ntop] & (h > SEA) & (h[ii, jj] > SEA)
            take &= ~np.isin(b, (W2.CANYON, W2.VOLCANIC, W2.HIGH_PEAKS)) & ~np.isin(nb, (W2.CANYON, W2.VOLCANIC))
            b[take], top[take], face[take] = nb[take], ntop[take], nface[take]
        return col


def _check() -> None:
    """A small self-check: generator 6 keeps the odd lands rare (run this file)."""
    xs = np.arange(-2400, 2401, 16, dtype=np.float32)
    X, Z = np.meshgrid(xs, xs, indexing="ij")
    for seed in (42, 7):
        col = Generator6(seed).columns(X, Z)
        land = col["h"] > SEA
        share = {k: float(((col["biome"] == v) & land).sum() / land.sum()) for k, v in
                 (("glade", W2.GLADE), ("grove", W2.BLOSSOM), ("forest", W.FOREST))}
        assert share["glade"] < 0.012 and share["grove"] < 0.015 and share["forest"] > 0.02, (seed, share)


if __name__ == "__main__":
    _check()
    print("generator 6 ok")

__all__ = ["Generator6"]
