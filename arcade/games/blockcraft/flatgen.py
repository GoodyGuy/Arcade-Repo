"""World rules of BlockCraft (kept in a world's record under ``rules``) and the super flat world type.

``rules`` is a small dict: ``gen`` (the generator's version: worlds made before there were versions have none and
keep the first generator, so their unexplored land joins what is saved without a seam), ``type`` ("flat" for a
super flat world), and for a flat world its ``layers`` ([block, thickness] bottom up), ``biome`` (the sky and the
creatures), ``platform`` (a floor to start on where the layers give none), ``structures``; for any world ``mobs``
("all", "peaceful", "none"), ``weather`` and ``fire``. ``clean_rules`` makes whatever it is given safe: it is used
on a saved record and on what a host sends."""

from __future__ import annotations

import json

import numpy as np

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft.worldgen import BIOME_NAMES, HAMLET_REACH, HEIGHT, RSIZE, SEA, Generator

GEN_NOW = 6  # the generator new worlds get (3: villages; 4: every trade in them, emerald ore; 5: stage 3's lands;
# 6: stage 4, each biome reading as itself, the odd lands rare, soft borders)
MAX_LAYERS, MAX_THICK = 16, 100
# the blocks a layer may be made of (whole blocks that stay where they are put, and water)
LAYER_BLOCKS = (B.BEDROCK, B.STONE, B.DIRT, B.GRASS, B.SAND, B.SANDSTONE, B.GRAVEL, B.CLAY, B.COBBLE, B.STONE_BRICKS,
                B.BRICKS, B.OAK_PLANKS, B.SNOW, B.SNOWY_GRASS, B.ICE, B.PACKED_ICE, B.RED_SAND, B.TERRACOTTA, B.MUD,
                B.MOSS, B.OBSIDIAN, B.GLASS, B.WOOL, B.IRON_BLOCK, B.GLOWSTONE, B.DEEPSTONE, B.BASALT, B.VOIDSTONE,
                B.WATER, B.AIR)
FLAT_BIOMES = ("plains", "desert", "snowy_plains", "forest", "savanna", "marsh", "taiga", "sunflower_meadow")
# name -> the rules of a preset (the ground of the first three is one block over the height of the sea)
PRESETS = {
    "Classic grass": {"layers": [[B.BEDROCK, 1], [B.STONE, 59], [B.DIRT, 3], [B.GRASS, 1]], "biome": "plains"},
    "Sand": {"layers": [[B.BEDROCK, 1], [B.SANDSTONE, 57], [B.SAND, 6]], "biome": "desert"},
    "Stone workshop": {"layers": [[B.BEDROCK, 1], [B.STONE, 63]], "biome": "plains", "structures": False,
                       "mobs": "peaceful", "weather": False},
    "Water world": {"layers": [[B.BEDROCK, 1], [B.STONE, 30], [B.SAND, 3], [B.WATER, 29]], "biome": "plains",
                    "platform": True, "structures": False},
    "Void": {"layers": [], "biome": "plains", "platform": True, "structures": False, "mobs": "peaceful"},
}
PRESET_NAMES = tuple(PRESETS)
PLATFORM = 4  # the start floor reaches this far from the middle of the world


def clean_rules(obj) -> dict:  # noqa: ANN001 - whatever a save or a host holds
    """The rules in ``obj`` that mean something, every value checked (an empty dict: an old, normal world)."""
    out: dict = {}
    if not isinstance(obj, dict):
        return out
    gen = obj.get("gen")
    if type(gen) is int and 1 <= gen <= GEN_NOW:
        out["gen"] = gen
    if obj.get("mobs") in ("peaceful", "none"):
        out["mobs"] = obj["mobs"]
    for key in ("weather", "fire"):
        if obj.get(key) is False:
            out[key] = False
    if obj.get("type") == "flat":
        out["type"] = "flat"
        layers = []
        raw = obj.get("layers")
        for row in raw[:MAX_LAYERS] if isinstance(raw, list) else []:
            if isinstance(row, (list, tuple)) and len(row) == 2 and type(row[0]) is int and type(row[1]) is int \
                    and row[0] in LAYER_BLOCKS and 1 <= row[1] <= MAX_THICK:
                layers.append([row[0], row[1]])
        while sum(n for _b, n in layers) > HEIGHT - 16:  # (room over the ground to build in)
            layers.pop()
        out["layers"] = layers
        out["biome"] = obj["biome"] if obj.get("biome") in FLAT_BIOMES else "plains"
        out["platform"] = bool(obj.get("platform")) or not flat_ground(layers)[1]
        out["structures"] = obj.get("structures") is not False
    return out


def rules_text(rules) -> str:  # noqa: ANN001
    """The rules as the one text the helpers are given with every job ("" for an old, normal world)."""
    rules = clean_rules(rules)
    return json.dumps(rules, sort_keys=True, separators=(",", ":")) if rules else ""


def flat_ground(layers: list) -> tuple[int, bool]:
    """(the height of the highest layer's top block, whether something can stand there)."""
    top, block = -1, B.AIR
    for b, n in layers:
        top += n
        block = b
    return top, bool(layers) and bool(B.SOLID[block])


def preset(name: str) -> dict:
    """The rules of a preset, for a new world."""
    r = {"type": "flat", "gen": GEN_NOW, **{k: (list(map(list, v)) if k == "layers" else v)
                                           for k, v in PRESETS.get(name, PRESETS[PRESET_NAMES[0]]).items()}}
    return clean_rules(r)


class FlatGenerator(Generator):
    """A super flat overworld: the same layers everywhere, no caves, one biome. (The hamlets of the first
    generator stand on it where its rules say so; the other realms of a flat world are as they always are.)"""

    def __init__(self, seed: int, rules: dict) -> None:
        super().__init__(seed)
        rules = clean_rules({**rules, "type": "flat"})
        self.layers = [(int(b), int(n)) for b, n in rules["layers"]]
        self.top, self.firm = flat_ground(self.layers)
        self.biome = BIOME_NAMES.index(rules["biome"])
        self.platform = bool(rules["platform"])
        self.structures = bool(rules["structures"]) and self.firm and \
            self.layers[-1][0] in (B.GRASS, B.DRY_GRASS)  # (the huts are built on grass)
        self.floor = self.top if self.firm else max(self.top, SEA)  # where the start floor lies

    def columns(self, X: np.ndarray, Z: np.ndarray) -> dict:
        shape = np.broadcast(X, Z).shape
        zero = np.zeros(shape, np.int32)
        top = self.layers[-1][0] if self.layers else B.AIR
        return {"h": np.full(shape, max(self.top, 0), np.int32), "biome": np.full(shape, self.biome, np.uint8),
                "top": np.full(shape, top, np.uint16), "filler": np.full(shape, top, np.uint16),
                "depth": zero + 1, "sandy": zero.astype(bool), "frozen": zero.astype(bool),
                "band": zero.astype(bool), "bandoff": zero, "berg": zero.astype(np.int8)}

    def cave_biome(self, x: float, y: float, z: float) -> str:
        return ""

    def find_spawn(self) -> tuple[float, float, float]:
        return 0.5, float(self.floor + 1), 0.5

    def hamlets(self, x0: float, z0: float, x1: float, z1: float) -> list[dict]:
        return super().hamlets(x0, z0, x1, z1) if self.structures else []

    def region(self, rx: int, rz: int) -> tuple[np.ndarray, np.ndarray]:
        S = RSIZE
        x0, z0 = rx * S, rz * S
        blk = np.zeros((S, S, HEIGHT), np.uint16)
        y = 0
        for b, n in self.layers:
            blk[:, :, y:y + n] = b
            y += n
        if self.platform:  # a floor of stone to start on (its middle block cannot be dug away)
            ax, bx = max(-PLATFORM, x0), min(PLATFORM, x0 + S - 1)
            az, bz = max(-PLATFORM, z0), min(PLATFORM, z0 + S - 1)
            if ax <= bx and az <= bz:
                blk[ax - x0:bx - x0 + 1, az - z0:bz - z0 + 1, self.floor] = B.STONE_BRICKS
                if x0 <= 0 < x0 + S and z0 <= 0 < z0 + S:
                    blk[-x0, -z0, self.floor] = B.BEDROCK
        for site in self.hamlets(x0 - HAMLET_REACH, z0 - HAMLET_REACH, x0 + S + HAMLET_REACH, z0 + S + HAMLET_REACH):
            self._build_hamlet(blk, x0, z0, site)
        return blk, np.full((S, S), self.biome, np.uint8)


__all__ = ["FLAT_BIOMES", "GEN_NOW", "LAYER_BLOCKS", "PRESETS", "PRESET_NAMES", "FlatGenerator", "clean_rules",
           "flat_ground", "preset", "rules_text"]
