"""The second page of BlockCraft's blocks (numbers 512..1023) and the items that came with them.

``register(B)`` is called once at the end of blocks.py, with that module: it adds the numbers as names of that
module (``B.BAMBOO``), their properties to its tables, their pictures to its atlas, and their recipes are in
items2.py. Every picture here is drawn by this file, 16 x 16 in the palette and manner of the rest (several are
made from a picture the game already has, so that they sit beside it whichever texture pack is in use).
assets_src/make_sheet.py draws them all on one sheet."""

from __future__ import annotations

import numpy as np

# --- numbers ---------------------------------------------------------------------------------------------------------
BLOCKS = dict(
    BAMBOO=512, ORCHID=513, EDELWEISS=514, LUPINE=515, HEATHER=516, PETALS=517, BLOSSOM_LEAVES=518, PALM_LOG=519,
    PALM_LEAVES=520, REDWOOD_LOG=521, REDWOOD_LEAVES=522, REDWOOD_PLANKS=523, MYCELIUM=524, MUSHROOM_STEM=525,
    RED_CAP=526, BROWN_CAP=527, MAGMA=528, SCORIA=529, SLATE=530, GRANITE=531, CORAL_PINK=532, CORAL_BLUE=533,
    CORAL_GOLD=534, FAN_PINK=535, FAN_BLUE=536, FAN_GOLD=537, GLOWBULB=538, VENT_STONE=539, CATTAIL=540, HIVE=541,
    HIVE_FULL=542, GEODE=543, CRYSTAL_SHARD=544, SUNMOSS=545, FROSTMOSS=546, VIOLETMOSS=547, BERRY_BUSH=548,
    BERRY_BUSH_RIPE=549, TUBE_WORM=550,
    VERGE_STONE=560, VERGE_MOSS=561, VERGE_BRICKS=562, VERGE_LAMP=563, VERGE_LOG=564, VERGE_LEAVES=565,
    GATE_FRAME=566, GATE_FRAME_LIT=567, VERGE_PORTAL=568, ANCHOR=570, ANCHOR_OUT=571, VERGE_GRASS=572, PRISM=573,
    FIRE=576, CAMPFIRE=577, CAMPFIRE_OUT=578, LADDER=579, RAIL=583, RAIL_CURVE=585, RAIL_SLOPE=589, POWER_RAIL=593,
    DETECTOR_RAIL=597, HOPPER=601, DROPPER=602, NOTE_BLOCK=608, DAY_SENSOR=609, TARGET=610, COMPOSTER=611,
    ALEMBIC=615, SMITH_BLOCK=616, WHETWHEEL=617, FENCE=618, LANTERN=634, BELL=635, BARREL=636, MASON_BENCH=637,
    READING_DESK=638, TROUGH=639, MAP_TABLE=640, BUFFER=641, TARGET_ON=642,
    DAY_SENSOR_ON=645, POWER_SLOPE=646,
)
ITEMS = dict(
    BOW=331, ARROW=332, SHIELD=333, FISHING_ROD=334, SHEARS=335, LEAD=336, MILK_BUCKET=337, EGG=338, HONEYCOMB=339,
    HONEY_BOTTLE=340, GLASS_BOTTLE=341, WATER_BOTTLE=342, BASE_BREW=343, POTION=344, SPLASH_POTION=345, INK=346,
    GLOW_INK=347, BONE=348, BLAST_POWDER=349, BOAT0=350, CHEST_BOAT=357, CART=358, CHEST_CART=359,
    FURNACE_CART=360, HOPPER_CART=361, COMPASS=362, MAP=363, COIN=364, MUTTON=365, COOKED_MUTTON=366, VENISON=367,
    COOKED_VENISON=368, BERRIES=369, SEEKER=370, DEEP_SHARD=371, SKY_SHARD=372, GLIDER=373, RUNE_BOOK=374,
    RUNE_DUST=375, SCUTE=376, HORN=377, PELT=378, ANTLER=379, PEARL=380, REEF_FISH=381, SPORE=382, EMBER_DUST=383,
    COCONUT=384, CROWN=385, COMPOST=386,
)
BOAT_WOODS = ("Oak", "Birch", "Spruce", "Acacia", "Kapok", "Blackwood", "Mangrove")
NAMES = {
    "BAMBOO": "Bamboo", "ORCHID": "Orchid", "EDELWEISS": "Edelweiss", "LUPINE": "Lupine", "HEATHER": "Heather",
    "PETALS": "Fallen Petals", "BLOSSOM_LEAVES": "Blossom Leaves", "PALM_LOG": "Palm Log",
    "PALM_LEAVES": "Palm Fronds", "REDWOOD_LOG": "Redwood Log", "REDWOOD_LEAVES": "Redwood Needles",
    "REDWOOD_PLANKS": "Redwood Planks", "MYCELIUM": "Sporeturf", "MUSHROOM_STEM": "Giant Mushroom Stem",
    "RED_CAP": "Red Mushroom Cap", "BROWN_CAP": "Brown Mushroom Cap", "MAGMA": "Magma Rock", "SCORIA": "Scoria",
    "SLATE": "Slate", "GRANITE": "Granite", "CORAL_PINK": "Rose Coral", "CORAL_BLUE": "Azure Coral",
    "CORAL_GOLD": "Sun Coral", "FAN_PINK": "Rose Sea Fan", "FAN_BLUE": "Azure Sea Fan", "FAN_GOLD": "Sun Sea Fan",
    "GLOWBULB": "Glowbulb", "VENT_STONE": "Vent Stone", "CATTAIL": "Cattail", "HIVE": "Bee Hive",
    "HIVE_FULL": "Bee Hive", "GEODE": "Geode Crystal", "CRYSTAL_SHARD": "Crystal Shard", "SUNMOSS": "Sunmoss",
    "FROSTMOSS": "Frostmoss", "VIOLETMOSS": "Violetmoss", "BERRY_BUSH": "Berry Bush",
    "BERRY_BUSH_RIPE": "Berry Bush", "TUBE_WORM": "Tube Worm",
    "VERGE_STONE": "Vergestone", "VERGE_MOSS": "Vergemoss", "VERGE_BRICKS": "Vergestone Bricks",
    "VERGE_LAMP": "Verge Lamp", "VERGE_LOG": "Hollowwood Log", "VERGE_LEAVES": "Hollowwood Leaves",
    "GATE_FRAME": "Verge Gate Frame", "GATE_FRAME_LIT": "Verge Gate Frame", "VERGE_PORTAL": "Verge Gate",
    "ANCHOR": "Anchor Stone", "ANCHOR_OUT": "Spent Anchor Stone", "VERGE_GRASS": "Wisp Grass", "PRISM": "Prism",
    "FIRE": "Fire", "CAMPFIRE": "Campfire", "CAMPFIRE_OUT": "Campfire", "LADDER": "Ladder", "RAIL": "Rail",
    "RAIL_CURVE": "Rail", "RAIL_SLOPE": "Rail", "POWER_RAIL": "Powered Rail", "DETECTOR_RAIL": "Detector Rail",
    "HOPPER": "Hopper", "DROPPER": "Dropper", "NOTE_BLOCK": "Chime Block", "DAY_SENSOR": "Daylight Sensor",
    "TARGET": "Target", "TARGET_ON": "Target",
    "DAY_SENSOR_ON": "Daylight Sensor", "POWER_SLOPE": "Powered Rail", "COMPOSTER": "Compost Bin", "ALEMBIC": "Alembic",
    "SMITH_BLOCK": "Smith's Block", "WHETWHEEL": "Whetwheel", "FENCE": "Fence", "LANTERN": "Lantern",
    "BELL": "Meeting Bell", "BARREL": "Barrel", "MASON_BENCH": "Mason's Bench", "READING_DESK": "Reading Desk",
    "TROUGH": "Trough", "MAP_TABLE": "Map Table", "BUFFER": "Rail Buffer",
    "BOW": "Bow", "ARROW": "Arrow", "SHIELD": "Shield", "FISHING_ROD": "Fishing Rod", "SHEARS": "Shears",
    "LEAD": "Lead", "MILK_BUCKET": "Bucket of Milk", "EGG": "Egg", "HONEYCOMB": "Honeycomb",
    "HONEY_BOTTLE": "Bottle of Honey", "GLASS_BOTTLE": "Glass Bottle", "WATER_BOTTLE": "Bottle of Water",
    "BASE_BREW": "Plain Brew", "POTION": "Potion", "SPLASH_POTION": "Splash Potion", "INK": "Ink",
    "GLOW_INK": "Glowing Ink", "BONE": "Bone", "BLAST_POWDER": "Blast Powder", "CHEST_BOAT": "Boat with Chest",
    "CART": "Rail Cart", "CHEST_CART": "Chest Cart", "FURNACE_CART": "Pusher Cart", "HOPPER_CART": "Hopper Cart",
    "COMPASS": "Compass", "MAP": "Map", "COIN": "Brass Mark", "MUTTON": "Raw Mutton",
    "COOKED_MUTTON": "Roast Mutton", "VENISON": "Raw Venison", "COOKED_VENISON": "Roast Venison",
    "BERRIES": "Berries", "SEEKER": "Verge Seeker", "DEEP_SHARD": "Deep Shard", "SKY_SHARD": "Sky Shard",
    "GLIDER": "Glider Wing", "RUNE_BOOK": "Rune Book", "RUNE_DUST": "Rune Dust", "SCUTE": "Turtle Scute",
    "HORN": "Goat Horn", "PELT": "Pelt", "ANTLER": "Antler", "PEARL": "Pearl", "REEF_FISH": "Reef Fish",
    "SPORE": "Glade Spore", "EMBER_DUST": "Ember Dust", "COCONUT": "Coconut", "CROWN": "Crown of the Verge", "COMPOST": "Compost",
}
# whole blocks: name -> (hardness, tool, tier, sound material)
_WHOLE = {
    "PALM_LOG": (2.0, 1, 0, "wood"), "REDWOOD_LOG": (2.0, 1, 0, "wood"), "REDWOOD_PLANKS": (2.0, 1, 0, "wood"),
    "MYCELIUM": (0.6, 2, 0, "grass"), "MUSHROOM_STEM": (0.4, 1, 0, "wood"), "RED_CAP": (0.3, 1, 0, "cloth"),
    "BROWN_CAP": (0.3, 1, 0, "cloth"), "MAGMA": (1.0, 0, 1, "stone"), "SCORIA": (1.2, 0, 1, "stone"),
    "SLATE": (1.8, 0, 1, "stone"), "GRANITE": (1.6, 0, 1, "stone"), "CORAL_PINK": (1.0, 0, 1, "stone"),
    "CORAL_BLUE": (1.0, 0, 1, "stone"), "CORAL_GOLD": (1.0, 0, 1, "stone"), "VENT_STONE": (2.0, 0, 1, "stone"),
    "HIVE": (0.6, 1, 0, "wood"), "HIVE_FULL": (0.6, 1, 0, "wood"), "GEODE": (1.5, 0, 1, "glass"),
    "SUNMOSS": (0.6, 2, 0, "grass"), "FROSTMOSS": (0.6, 2, 0, "grass"), "VIOLETMOSS": (0.6, 2, 0, "grass"),
    "VERGE_STONE": (2.5, 0, 1, "stone"), "VERGE_MOSS": (0.7, 2, 0, "grass"), "VERGE_BRICKS": (3.0, 0, 1, "stone"),
    "VERGE_LAMP": (0.5, -1, 0, "glass"), "VERGE_LOG": (2.0, 1, 0, "wood"), "GATE_FRAME": (-1, 0, 9, "stone"),
    "GATE_FRAME_LIT": (-1, 0, 9, "stone"), "ANCHOR": (-1, 0, 9, "glass"), "ANCHOR_OUT": (4.0, 0, 2, "stone"),
    "PRISM": (0.8, 0, 1, "glass"), "HOPPER": (3.0, 0, 1, "metal"), "NOTE_BLOCK": (0.8, 1, 0, "wood"),
    "DAY_SENSOR": (0.4, 1, 0, "wood"), "TARGET": (0.5, 1, 0, "cloth"), "TARGET_ON": (0.5, 1, 0, "cloth"),
    "ALEMBIC": (1.5, 0, 1, "metal"), "SMITH_BLOCK": (5.0, 0, 1, "metal"), "WHETWHEEL": (2.0, 0, 1, "stone"),
    "LANTERN": (0.5, -1, 0, "glass"), "BELL": (2.0, 0, 1, "metal"), "BARREL": (2.0, 1, 0, "wood"),
    "MASON_BENCH": (2.5, 0, 1, "stone"), "READING_DESK": (2.0, 1, 0, "wood"), "TROUGH": (2.0, 1, 0, "wood"),
    "MAP_TABLE": (2.0, 1, 0, "wood"), "BUFFER": (3.0, 0, 1, "metal"),
    "DAY_SENSOR_ON": (0.4, 1, 0, "wood"),
}
_LEAFY = ("BLOSSOM_LEAVES", "PALM_LEAVES", "REDWOOD_LEAVES", "VERGE_LEAVES")
# thin things: name -> (sound material, stiff, glows)
_THIN = {
    "BAMBOO": ("wood", True, False), "ORCHID": ("grass", False, False), "EDELWEISS": ("grass", False, False),
    "LUPINE": ("grass", False, False), "HEATHER": ("grass", False, False), "PETALS": ("grass", True, False),
    "FAN_PINK": ("grass", False, False), "FAN_BLUE": ("grass", False, False), "FAN_GOLD": ("grass", False, False),
    "GLOWBULB": ("grass", False, True), "CATTAIL": ("grass", False, False), "CRYSTAL_SHARD": ("glass", True, True),
    "BERRY_BUSH": ("grass", False, False), "BERRY_BUSH_RIPE": ("grass", False, False),
    "TUBE_WORM": ("grass", False, True), "VERGE_GRASS": ("grass", False, True), "FIRE": ("cloth", True, True),
    "CAMPFIRE": ("wood", True, True), "CAMPFIRE_OUT": ("wood", True, False),
}
WATER_PLANTS = ("FAN_PINK", "FAN_BLUE", "FAN_GOLD", "GLOWBULB", "TUBE_WORM")
EMIT = {"MAGMA": 6, "GLOWBULB": 9, "GEODE": 7, "CRYSTAL_SHARD": 8, "TUBE_WORM": 6, "VERGE_LAMP": 15,
        "GATE_FRAME_LIT": 9, "VERGE_PORTAL": 12, "ANCHOR": 13, "VERGE_GRASS": 4, "PRISM": 14, "FIRE": 15,
        "CAMPFIRE": 14, "LANTERN": 15, "SUNMOSS": 3}
FOOD = {"MUTTON": (2, 1.2), "COOKED_MUTTON": (6, 9.6), "VENISON": (3, 1.8), "COOKED_VENISON": (8, 12.8),
        "BERRIES": (2, 0.4), "HONEY_BOTTLE": (6, 1.2), "REEF_FISH": (1, 0.2), "COCONUT": (3, 2.4)}
UNSTACKED = ("BOW", "SHIELD", "FISHING_ROD", "SHEARS", "MILK_BUCKET", "POTION", "SPLASH_POTION", "CHEST_BOAT",
             "CART", "CHEST_CART", "FURNACE_CART", "HOPPER_CART", "MAP", "SEEKER", "GLIDER", "RUNE_BOOK", "CROWN",
             "WATER_BOTTLE", "BASE_BREW", "HONEY_BOTTLE")
WEAR = {"BOW": 384, "SHIELD": 336, "FISHING_ROD": 64, "SHEARS": 238, "GLIDER": 432}
# flat pictures on the ground, and against a wall: the face lists are made in ``register`` (mesher.py reads them)
RAIL_NAMES = ("RAIL", "RAIL_CURVE", "RAIL_SLOPE", "POWER_RAIL", "DETECTOR_RAIL", "POWER_SLOPE")


def _hexc(c: str) -> np.ndarray:
    return np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


def _blank() -> np.ndarray:
    return np.zeros((16, 16, 4), np.uint8)


def _dots(img: np.ndarray, pts, colour: str) -> None:  # noqa: ANN001
    c = _hexc(colour)
    for y, x in pts:
        if 0 <= y < 16 and 0 <= x < 16:
            img[y, x, :3], img[y, x, 3] = c, 255


def _recolour(img: np.ndarray, colour: str, keep: float = 0.0) -> np.ndarray:
    """A picture in another colour: its lights and darks kept, its hue replaced (``keep``: how much of the old stays)."""
    out = img.copy()
    rgb = img[..., :3].astype(np.float32)
    lum = rgb.mean(-1, keepdims=True)
    mean = max(float(lum[img[..., 3] > 0].mean()) if (img[..., 3] > 0).any() else 128.0, 1.0)
    new = _hexc(colour)[None, None, :] * (lum / mean)
    out[..., :3] = np.clip(new * (1 - keep) + rgb * keep, 0, 255)
    return out


def _art(rows: list[str], colours: dict[str, str], oy: int = 0, ox: int = 0) -> np.ndarray:
    """A picture from rows of letters (one colour each; '.' is nothing)."""
    img = _blank()
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch in colours and 0 <= y + oy < 16 and 0 <= x + ox < 16:
                img[y + oy, x + ox, :3], img[y + oy, x + ox, 3] = _hexc(colours[ch]), 255
    return img


def _shade(img: np.ndarray) -> np.ndarray:
    """The shadow side of a drawn thing a step darker (below and to the right, where it ends)."""
    solid = img[..., 3] > 0
    edge = solid & ~(np.roll(solid, -1, 0) & np.roll(solid, -1, 1))
    img[edge, :3] = (img[edge, :3].astype(np.float32) * 0.72).astype(np.uint8)
    return img


def _textures(B) -> dict:  # noqa: ANN001, C901, PLR0915 - one picture after the other
    T: dict[str, np.ndarray] = {}
    tex = B._TEX
    R = np.random.default_rng

    def pick(seed: int, cols: list, weights: list | None = None) -> np.ndarray:
        return B._rgba(B._pick(R(seed), cols, weights))

    def cross(seed: int, stems: list, n: int, lo: int, hi: int, heads: list | None = None, lean: bool = True) -> np.ndarray:
        """Blades or stalks standing up from the bottom edge, some with a head of another colour."""
        rng, img = R(seed), _blank()
        for _ in range(n):
            x, top = int(rng.integers(1, 15)), int(rng.integers(lo, hi))
            ln = int(rng.choice([-1, 0, 1])) if lean else 0
            for y in range(top, 16):
                xx = int(np.clip(x + ln * ((16 - y) // 6), 0, 15))
                _dots(img, [(y, xx)], stems[int(rng.integers(0, len(stems)))])
            if heads:
                c = heads[int(rng.integers(0, len(heads)))]
                _dots(img, [(top, x), (top - 1, x), (top, x - 1), (top, x + 1)], c)
        return img

    # --- plants -----------------------------------------------------------------------------------------------------
    img = _blank()
    for x, c0 in ((4, "6f9f2c"), (8, "86b53a"), (12, "5d8a25")):
        for y in range(16):
            _dots(img, [(y, x), (y, x + 1)], c0 if (y + x) % 5 else "3f6a1c")
            if (y + x) % 5 == 0:
                _dots(img, [(y, x - 1)], "8fc447")
    _dots(img, [(3, 2), (3, 3), (2, 3), (9, 10), (9, 11), (8, 11), (6, 14), (5, 14), (12, 6), (12, 7)], "8fc447")
    T["bamboo"] = img
    for name, head, mid in (("orchid", ["d86ad0", "f0a0e8", "b84ab0"], "ffe070"),
                            ("edelweiss", ["f4f4ea", "e0e0d0", "ffffff"], "e8d060"),
                            ("lupine", ["6a5ad8", "8a7af0", "4a3ab0"], None),
                            ("heather", ["c06aa0", "a04a88", "d88ab8"], None)):
        img = B._flower(head, mid, "poppy" if name in ("orchid", "edelweiss") else "dandelion")
        if name in ("lupine", "heather"):  # a spike of small bells
            img = _blank()
            for x0 in ((7,) if name == "lupine" else (4, 8, 11)):
                top = 2 if name == "lupine" else 6
                for y in range(top, 16):
                    _dots(img, [(y, x0)], "3f7a20")
                for y in range(top, top + 7):
                    _dots(img, [(y, x0 - 1 + (y % 2) * 2), (y, x0)], head[y % 3])
        T[name] = img
    rng, img = R(7103), _blank()
    for _ in range(26):
        y, x = rng.integers(0, 16, 2)
        _dots(img, [(y, x), (y, (x + 1) % 16)], ["f6b8d0", "f09ac0", "ffd8e8", "e884b0"][int(rng.integers(0, 4))])
    T["petals"] = img
    T["blossom_leaves"] = B._leaves(R(7104), ["f6b8d0", "f09ac0", "ffd0e4", "e080ac"])
    T["palm_leaves"] = B._leaves(R(7105), ["4f9a3a", "62b048", "3f8230", "7cc458"])
    T["redwood_leaves"] = B._leaves(R(7106), ["2f5f38", "3a7044", "27502f", "487f50"])
    T["verge_leaves"] = B._leaves(R(7107), ["8a6ad8", "a48af0", "6a4ab8", "c0a8ff"])
    T["palm_log"] = B._rgba(B._log_side(R(7108), False, ["9a8460", "8a7452", "a8926c", "7a6646"], "5a4a30"))
    T["palm_log_top"] = B._rgba(B._wood_top(R(7109), ["c8b488", "b8a478"], T["palm_log"][..., :3].astype(np.float32)))
    T["redwood_log"] = B._rgba(B._log_side(R(7110), False, ["7a3a28", "6a3020", "8a4630", "5a2818"], "3a180e"))
    T["redwood_log_top"] = B._rgba(B._wood_top(R(7111), ["b86a4a", "a85a3c"],
                                               T["redwood_log"][..., :3].astype(np.float32)))
    T["redwood_planks"] = B._rgba(B._planks(R(7112), "b06848", "a05a3c", "8a4a30", "6a3420"))
    T["verge_log"] = B._rgba(B._log_side(R(7113), False, ["4a4468", "3e3858", "565078", "322c48"], "221c34"))
    T["verge_log_top"] = B._rgba(B._wood_top(R(7114), ["8a84b0", "7a74a0"], T["verge_log"][..., :3].astype(np.float32)))
    # --- ground and rock --------------------------------------------------------------------------------------------
    T["mycelium_top"] = pick(7120, ["8a7a94", "9a8aa6", "7a6a84", "b0a0bc", "6a5a74"], [30, 26, 22, 12, 10])
    side = tex["dirt"].copy()
    side[:3] = T["mycelium_top"][:3]
    side[3, ::3] = T["mycelium_top"][3, ::3]
    T["mycelium_side"] = side
    T["mushroom_stem"] = pick(7121, ["e8e2d0", "dcd6c2", "f2ecdc", "cfc8b2"], [4, 4, 2, 2])
    cap = pick(7122, ["c83a2e", "d8483a", "b83026"], [4, 3, 3])
    _dots(cap, [(2, 3), (2, 4), (3, 3), (3, 4), (9, 10), (9, 11), (10, 10), (10, 11), (5, 12), (12, 4), (12, 5),
                (13, 13), (6, 7)], "f4ece0")
    T["red_cap"] = cap
    T["brown_cap"] = pick(7123, ["9a7450", "8a6644", "a8825c", "7a5a3a"], [4, 3, 2, 2])
    rng = R(7124)
    n = B._smooth_noise(rng, blur=2)
    rgb = np.where(n[..., None] > 0.62, _hexc("ffb030"), np.where(n[..., None] > 0.5, _hexc("e0601a"),
                   np.where(n[..., None] > 0.42, _hexc("7a2a14"), _hexc("3a2420") + rng.random((16, 16, 1)) * 14)))
    T["magma"] = B._rgba(rgb)
    T["scoria"] = pick(7125, ["4a3a3a", "5a4646", "3a2c2e", "6a5250", "2e2224"], [30, 24, 22, 12, 12])
    rng = R(7126)
    rgb = np.repeat((np.array([0x52, 0x5a, 0x62, 0x4a, 0x58], np.float32)[np.arange(16) % 5])[:, None, None], 16, 1)
    rgb = np.repeat(rgb, 3, 2) + rng.random((16, 16, 1)) * 10
    rgb[::4] -= 14
    rgb[..., 2] += 8
    T["slate"] = B._rgba(rgb)
    T["granite"] = pick(7127, ["b08a78", "a07a68", "c09a88", "8a6858", "d8c0b4", "5a4640"], [26, 24, 20, 14, 8, 8])
    for k, (name, cols) in enumerate((("coral_pink", ["e86a9a", "f088b0", "d05088", "ffb0cc"]),
                                      ("coral_blue", ["3a78e0", "5a94f0", "2a5cc0", "8ab8ff"]),
                                      ("coral_gold", ["e8b030", "f0c450", "c8901c", "ffe08a"]))):
        rng = R(7130 + k)
        img = B._rgba(B._pick(rng, cols, [4, 3, 3, 1]))
        for _ in range(9):  # the mouths of the polyps
            y, x = rng.integers(1, 15, 2)
            _dots(img, [(y, x)], "2a1a2a")
            _dots(img, [(y - 1, x), (y, x - 1)], cols[3])
        T[name] = img
        fan = _blank()
        for b in range(5):  # a fan of branches from one foot
            x = 7.5
            for y in range(15, 2 + abs(b - 2), -1):
                x += (b - 2) * 0.42
                _dots(fan, [(y, int(round(x)))], cols[(y + b) % 3])
                if y % 3 == 0:
                    _dots(fan, [(y, int(round(x)) + (1 if b >= 2 else -1))], cols[3])
        T[name.replace("coral", "fan")] = fan
    img = cross(7134, ["3a8a6a", "2a6a52"], 3, 8, 12, lean=False)
    _dots(img, [(6, 4), (6, 5), (7, 4), (7, 5), (5, 10), (5, 11), (6, 10), (6, 11), (9, 7), (9, 8), (10, 7), (10, 8)],
          "d8ff8a")
    _dots(img, [(6, 4), (5, 10), (9, 7)], "ffffff")
    T["glowbulb"] = img
    v = tex["basalt"].copy() if "basalt" in tex else pick(7135, ["3a3a40", "2a2a30"])
    v[..., :3] = (v[..., :3].astype(np.float32) * 0.7).astype(np.uint8)
    _dots(v, [(0, 6), (0, 7), (0, 8), (0, 9), (1, 7), (1, 8), (2, 7), (5, 3), (9, 12), (12, 5)], "ff8a3a")
    T["vent_stone"] = v
    img = cross(7136, ["5a8a3a", "4a7a2e", "6a9a44"], 6, 5, 10)
    for x in (4, 9, 12):
        _dots(img, [(y, x) for y in range(2, 7)], "6a4426")
        _dots(img, [(1, x), (7, x)], "c8b070")
        _dots(img, [(y, x) for y in range(7, 16)], "5a8a3a")
    T["cattail"] = img
    T["tube_worm"] = cross(7137, ["e8e0d8", "c8c0b8"], 4, 6, 11, ["ff4a3a", "ff7a5a"], lean=False)
    for k, (name, cols) in enumerate((("hive", ["c89a4a", "b88a3e", "d8aa58", "a87a32"]),
                                      ("hive_full", ["c89a4a", "b88a3e", "d8aa58", "a87a32"]))):
        img = B._rgba(B._pick(R(7140), cols, [4, 3, 2, 2]))
        img[3::4, :, :3] = _hexc("7a5a22")
        img[6:11, 5:11, :3] = _hexc("2a1c0c")
        if k:
            img[7:11, 6:10, :3] = _hexc("f0b020")
            _dots(img, [(11, 7), (12, 7), (11, 9)], "f0b020")
        T[name] = img
    T["hive_top"] = B._rgba(B._pick(R(7141), ["c89a4a", "b88a3e", "a87a32"], [4, 3, 2]))
    rng = R(7142)
    n = B._smooth_noise(rng, blur=1)
    rgb = np.where(n[..., None] > 0.6, _hexc("e0c0ff"), np.where(n[..., None] > 0.4, _hexc("a06ae0"), _hexc("6a3ab0")))
    T["geode"] = B._rgba(rgb + rng.random((16, 16, 1)) * 12)
    img = _blank()
    for x0, top, c in ((4, 6, "a06ae0"), (8, 2, "c8a0ff"), (11, 8, "8a50d0")):
        for y in range(top, 16):
            w = min(2, (y - top) // 3 + 1)
            _dots(img, [(y, x0 + d) for d in range(-w + 1, w)], c)
        _dots(img, [(top, x0), (top + 2, x0)], "f4e8ff")
    T["crystal_shard"] = img
    for name, cols in (("sunmoss", ["d8b83a", "e8c84a", "c0a02c", "f0d868"]),
                       ("frostmoss", ["a8d8e8", "c0e8f4", "8ac0d8", "e0f6ff"]),
                       ("violetmoss", ["9a6ad0", "b084e0", "8050b8", "c8a4f0"]),
                       ("verge_moss", ["5a8a8a", "6a9c9a", "487470", "8ab8b0"])):
        T[name + "_top"] = pick(7150 + len(name), cols, [4, 4, 3, 2])
        base = tex["voidstone"] if name != "verge_moss" and "voidstone" in tex else None
        side = (base.copy() if base is not None else pick(7160, ["8a80a8", "7a7098", "9a90b8", "6a6088"]))
        side[:3] = T[name + "_top"][:3]
        side[3, 1::3] = T[name + "_top"][3, 1::3]
        T[name + "_side"] = side
    for k, name in enumerate(("berry_bush", "berry_bush_ripe")):
        rng, img = R(7170), _blank()
        yy, xx = np.mgrid[0:16, 0:16]
        body = ((xx - 7.5) ** 2 / 46 + (yy - 9.5) ** 2 / 36) < 1
        cols = B._pick(rng, ["3f7a2a", "4f8c36", "356a22", "5f9c42"], [4, 3, 3, 2])
        img[body, :3], img[body, 3] = cols[body], 255
        img[rng.random((16, 16)) < 0.12, 3] = 0
        if k:
            _dots(img, [(6, 5), (8, 10), (10, 6), (11, 11), (5, 9), (12, 8), (8, 3)], "c8283a")
        T[name] = img
    # --- the Verge --------------------------------------------------------------------------------------------------
    T["verge_stone"] = pick(7180, ["8a80a8", "7a7098", "9a90b8", "6a6088", "a8a0c4"], [30, 26, 22, 12, 10])
    img = T["verge_stone"].copy()
    img[..., :3] = (img[..., :3].astype(np.float32) * 0.92).astype(np.uint8)
    for y in (0, 8):
        img[y, :, :3] = _hexc("4a4268")
    for y0, xs in ((1, (5, 13)), (9, (1, 9))):
        for x in xs:
            img[y0:y0 + 7, x, :3] = _hexc("4a4268")
    T["verge_bricks"] = img
    lamp = pick(7181, ["f4e8ff", "e0c8ff", "ffffff", "c8a8f0"], [4, 3, 2, 2])
    lamp[[0, 15], :, :3] = lamp[:, [0, 15], :3] = _hexc("5a4a80")
    T["verge_lamp"] = lamp
    frame = T["verge_bricks"].copy()
    frame[5:11, 5:11, :3] = _hexc("1a1428")
    T["gate_frame"] = frame
    lit = frame.copy()
    lit[6:10, 6:10, :3] = _hexc("c8a0ff")
    lit[7:9, 7:9, :3] = _hexc("ffffff")
    T["gate_frame_lit"] = lit
    anchor = pick(7182, ["2a2440", "342c50", "221c34"], [4, 3, 3])
    yy, xx = np.mgrid[0:16, 0:16]
    ring = np.abs(np.hypot(yy - 7.5, xx - 7.5) - 5) < 1.1
    anchor[ring, :3] = _hexc("80f0e0")
    anchor[6:10, 6:10, :3] = _hexc("e0fff8")
    T["anchor"] = anchor
    out = anchor.copy()
    out[ring, :3] = _hexc("4a4468")
    out[6:10, 6:10, :3] = _hexc("3a3458")
    T["anchor_out"] = out
    T["verge_grass"] = cross(7183, ["7ad8c8", "5ab8a8", "a0f0e0"], 8, 5, 11)
    pr = pick(7184, ["ff9ad0", "9ad0ff", "d0ff9a", "ffe89a", "ffffff"], [3, 3, 3, 3, 2])
    pr[[0, 15], :, :3] = pr[:, [0, 15], :3] = _hexc("f4f4ff")
    T["prism"] = pr
    # --- fire, and what is built ------------------------------------------------------------------------------------
    for f in range(8):  # (frame by frame, fire beside the gate of the Verge: the renderer steps two pictures a frame)
        rng, img = R(7190 + f), _blank()
        for x in range(16):
            top = int(5 + 4 * np.sin(x * 1.3 + f * 0.8) + 3 * np.sin(x * 0.6 - f * 1.6) + rng.integers(0, 3))
            for y in range(max(top, 0), 16):
                t = (y - top) / max(16 - top, 1)
                _dots(img, [(y, x)], "fff2a0" if t > 0.75 else "ffc030" if t > 0.45 else "f07818" if t > 0.15
                      else "c8401a")
        T[f"fire{f}"] = img
        T[f"verge_portal{f}"] = B._rgba(B._portal(f, "1a0a3a", "7a4ad8", "e8d8ff", 512))
    logs = _art(["................", "................", "................", "................", "................",
                 "................", "................", "................", "................", "................",
                 "..llllllllllll..", ".ldddddddddddrl.", ".lddddddddddddr.", "..rrrrrrrrrrrr..", "...ss......ss...",
                 "..ssss....ssss.."], {"l": "8a6a40", "d": "6b5030", "r": "4b3820", "s": "7a7a7a"})
    T["campfire_out"] = logs
    lit = logs.copy()
    fl = T["fire3"]
    lit[1:10, 3:13] = np.where(fl[6:15, 3:13, 3:4] > 0, fl[6:15, 3:13], lit[1:10, 3:13])
    T["campfire"] = lit
    T["campfire_top"] = _art(["................", "................", "..ll........ll..", "..lddd....dddl..", "...ddd....ddd...",
                              "....dddaadd.....", ".....daccad.....", ".....aceeca.....", ".....aceeca.....",
                              ".....daccad.....", "....dddaaddd....", "...ddd....ddd...", "..lddd....dddl..",
                              "..ll........ll..", "................", "................"],
                             {"l": "8a6a40", "d": "6b5030", "a": "3a3230", "c": "c8401a", "e": "ffc030"})
    T["ladder"] = _art(["..ll........ll.."] * 16, {"l": "8a6a40"})
    for y in (2, 6, 10, 14):
        T["ladder"][y, 2:14, :3], T["ladder"][y, 2:14, 3] = _hexc("a07c4c"), 255
        T["ladder"][y + 1, 2:14, :3], T["ladder"][y + 1, 2:14, 3] = _hexc("6b5030"), 255

    def rail(kind: str, on: bool = False) -> np.ndarray:
        img = _blank()
        tie, steel, dark = "6b5030", "b8b8c0", "7a7a84"
        if kind == "curve":  # from the bottom edge round to the right edge
            for a in np.linspace(0, np.pi / 2, 40):
                for r, c in ((3.5, steel), (4.5, dark), (11.5, steel), (12.5, dark)):
                    y, x = int(round(15.5 - r * np.sin(a) - 0.5)), int(round(15.5 - r * np.cos(a) - 0.5))
                    _dots(img, [(y, x)], c)
            for a in (0.2, 0.75, 1.3):
                for r in np.linspace(2.5, 13.5, 14):
                    y, x = int(round(15 - r * np.sin(a))), int(round(15 - r * np.cos(a)))
                    if img[y, x, 3] == 0:
                        _dots(img, [(y, x)], tie)
            return img
        for y in (1, 5, 9, 13):
            img[y:y + 2, 1:15, :3], img[y:y + 2, 1:15, 3] = _hexc(tie), 255
        for x in (3, 11):
            img[:, x, :3], img[:, x + 1, :3] = _hexc(steel), _hexc(dark)
            img[:, x:x + 2, 3] = 255
        if kind == "power":
            for x in (3, 11):
                img[:, x, :3], img[:, x + 1, :3] = _hexc("e8c040"), _hexc("a8801c")
            img[:, 7:9, :3], img[:, 7:9, 3] = _hexc("ff4a3a" if on else "6a1c18"), 255
        if kind == "detector":
            img[5:11, 5:11, :3], img[5:11, 5:11, 3] = _hexc("8a8a94"), 255
            img[6:10, 6:10, :3] = _hexc("ff4a3a" if on else "5a2a2a")
        return img

    T["rail"], T["rail_curve"] = rail("plain"), rail("curve")
    T["power_rail"], T["power_rail_on"] = rail("power"), rail("power", True)
    T["detector_rail"], T["detector_rail_on"] = rail("detector"), rail("detector", True)
    iron = tex.get("iron_block", pick(7200, ["d8d8d8", "c8c8c8"]))
    dark_iron = iron.copy()
    dark_iron[..., :3] = (iron[..., :3].astype(np.float32) * 0.5).astype(np.uint8)
    hop = dark_iron.copy()
    hop[3:13, 3:13, :3] = _hexc("1a1a1e")
    T["hopper_top"] = hop
    side = dark_iron.copy()
    side[10:, :3, 3], side[10:, 13:, 3] = 255, 255
    side[10:, :3, :3] = side[10:, 13:, :3] = _hexc("26262c")
    side[9, :, :3] = _hexc("16161a")
    T["hopper_side"] = side
    cob = tex.get("cobblestone", pick(7201, ["7f7f7f", "6c6c6c"]))
    front = cob.copy()
    front[5:11, 5:11, :3] = _hexc("1a1a1e")
    front[4, 4:12, :3] = front[11, 4:12, :3] = front[4:12, 4, :3] = front[4:12, 11, :3] = _hexc("4a4a4a")
    T["dropper_front"] = front
    planks = tex.get("oak_planks", pick(7202, ["b8945f", "a07c4c"]))
    note = _recolour(planks, "7a4a30")
    _dots(note, [(4, 9), (5, 9), (6, 9), (7, 9), (8, 9), (9, 9), (9, 8), (10, 8), (10, 7), (9, 7), (4, 10), (5, 11)],
          "f0d890")
    T["note_block"] = note
    sen = pick(7203, ["e8dcb0", "d8cc9c", "f4eac4"], [4, 3, 2])
    for y in range(0, 16, 4):
        sen[y, :, :3] = sen[:, y, :3] = _hexc("3a6a9a")
    T["day_sensor_top"] = sen
    yy, xx = np.mgrid[0:16, 0:16]
    rad = np.hypot(yy - 7.5, xx - 7.5)
    for name, mid in (("target", "c8283a"), ("target_on", "ffe060")):
        t = B._rgba(np.where((rad < 2)[..., None], _hexc(mid), np.where(((rad > 3.5) & (rad < 5.5))[..., None],
                    _hexc("c8283a"), _hexc("f0e8d8"))) + R(7204).random((16, 16, 1)) * 10 - 5)
        T[name] = t
    for lv in range(4):
        c = _recolour(planks, "8a6a40")
        c[:, ::5, :3] = _hexc("4b3820")
        c[[3, 12], :, :3] = _hexc("5a5a60")
        T[f"composter{lv}"] = c
        top = c.copy()
        top[2:14, 2:14, :3] = _hexc("1a140c") if lv == 0 else B._pick(R(7205 + lv), ["5a4a22", "6a7a2a", "4a3a1a",
                                                                                  "7a8a3a"])[2:14, 2:14]
        if lv == 3:
            _dots(top, [(5, 5), (9, 9), (6, 10), (10, 5)], "f4f4ea")
        T[f"composter_top{lv}"] = top
    al = dark_iron.copy()
    al[3:12, 4:12, :3] = _hexc("7ab8d8")
    al[4:11, 5:11, :3] = _hexc("a8dcf0")
    al[6:8, 6:8, :3] = _hexc("ffffff")
    al[12, 2:14, :3] = _hexc("c8901c")
    T["alembic"] = al
    top = dark_iron.copy()
    top[4:12, 4:12, :3] = _hexc("3a78a0")
    top[6:10, 6:10, :3] = _hexc("7ab8d8")
    T["alembic_top"] = top
    sm = dark_iron.copy()
    sm[:4, :, :3] = iron[:4, :, :3]
    sm[4, :, :3] = _hexc("16161a")
    sm[5:12, :4, 3] = sm[5:12, 12:, 3] = 255
    sm[5:12, :4, :3] = sm[5:12, 12:, :3] = _hexc("101014")
    T["smith_block"] = sm
    wh = _recolour(planks, "6b5030")
    ring = (rad < 6.5) & (rad > 1.5)
    wh[ring, :3] = B._pick(R(7206), ["9a9a9a", "8a8a8a", "a8a8a8"])[ring]
    wh[rad <= 1.5, :3] = _hexc("3a2c1a")
    T["whetwheel"] = wh
    fence = _recolour(planks, "8a6a40")
    T["fence"] = fence
    lan = _blank()
    lan[2:14, 4:12, :3], lan[2:14, 4:12, 3] = _hexc("3a3a40"), 255
    lan[4:12, 5:11, :3] = _hexc("ffd060")
    lan[6:10, 6:10, :3] = _hexc("fff4c0")
    lan[:, :, 3] = 255
    lan[..., :3] = np.where((lan[..., :3].sum(-1, keepdims=True) == 0), _hexc("2a2a30"), lan[..., :3])
    T["lantern"] = lan
    bell = pick(7207, ["d8a830", "c8981c", "e8bc48"], [4, 3, 2])
    bell[:3, :, :3] = _recolour(planks, "6b5030")[:3, :, :3]
    bell[12:14, :, :3] = _hexc("8a6410")
    bell[14:, 6:10, :3] = _hexc("3a3a40")
    T["bell"] = bell
    bar = _recolour(planks, "9a7448")
    bar[[2, 13], :, :3] = _hexc("5a5a60")
    bar[:, ::4, :3] = (bar[:, ::4, :3].astype(np.float32) * 0.8).astype(np.uint8)
    T["barrel"] = bar
    bt = _recolour(planks, "9a7448")
    bt[rad > 7, :3] = _hexc("5a5a60")
    bt[7:9, 7:9, :3] = _hexc("3a2c1a")
    T["barrel_top"] = bt
    stone = tex.get("stone_bricks", tex.get("stone"))
    mb = stone.copy()
    mb[:3, :, :3] = _hexc("b8b0a0")
    _dots(mb, [(1, 3), (1, 4), (1, 5), (1, 10), (1, 11), (6, 7), (7, 7), (8, 7), (8, 8), (8, 9)], "5a5a60")
    T["mason_bench"] = mb
    rd = _recolour(planks, "7a5030")
    rd[1:6, 3:13, :3] = _hexc("f0e8d0")
    rd[3, 4:12, :3] = _hexc("5a5048")
    rd[1:6, 8, :3] = _hexc("a89878")
    T["reading_desk"] = rd
    tr = _recolour(planks, "8a6a40")
    tr[:2, :, :3] = _hexc("5a4426")
    tr[2:5, 1:15, :3] = _hexc("d8c060")
    T["trough"] = tr
    mt = _recolour(planks, "8a6a40")
    mt[2:14, 2:14, :3] = _hexc("e8dcb0")
    _dots(mt, [(4, 4), (5, 5), (6, 6), (6, 7), (7, 8), (8, 9), (9, 9), (10, 10), (5, 10), (6, 11), (10, 4), (9, 5)],
          "5a8a3a")
    _dots(mt, [(11, 11), (11, 12), (12, 11), (12, 12)], "c8283a")
    T["map_table"] = mt
    buf = dark_iron.copy()
    buf[2:6, :, :3] = np.where((np.arange(16) // 2 % 2 == 0)[None, :, None], _hexc("e8c040"), _hexc("2a2a30"))
    T["buffer"] = buf
    return T


def _item_pictures(B) -> dict:  # noqa: ANN001
    """name -> a 16 x 16 picture for each new item."""
    A, S = _art, _shade
    wood, _dark, string, iron, grey = "8a6a40", "5a4426", "e8e8e8", "d8d8d8", "8a8a90"
    P: dict[str, np.ndarray] = {}
    P["BOW"] = S(A(["......www.......", "....ww..s.......", "...w....s.......", "..w.....s.......", "..w.....s.......",
                    ".w......s.......", ".w......s.......", ".w......s.......", ".w......s.......", "..w.....s.......",
                    "..w.....s.......", "...w....s.......", "....ww..s.......", "......www......."],
                   {"w": wood, "s": string}, 1, 3))
    P["ARROW"] = S(A(["...........hh...", "..........hhh...", ".........shh....", "........s.......", ".......s........",
                      "......s.........", ".....s..........", "..f.s...........", "..ffs...........", ".fff............",
                      "..f............."], {"h": iron, "s": wood, "f": "f0f0f0"}, 2, 1))
    P["SHIELD"] = S(A(["..wwwwwwwwww..", "..wbbbwwbbbw..", "..wbbbwwbbbw..", "..wbbbwwbbbw..", "..wwwwiiwwww..",
                       "..wwwwiiwwww..", "..wbbbwwbbbw..", "..wbbbwwbbbw..", "...wbbwwbbw...", "....wwwwww....",
                       ".....wwww....."], {"w": wood, "b": "3a6ab0", "i": iron}, 2, 1))
    P["FISHING_ROD"] = S(A([".............w..", "............w.s.", "...........w..s.", "..........w...s.", ".........w....s.",
                            "........w.....s.", ".......w......s.", "......w.......s.", ".....w........h.", "....w.........h.",
                            "...w............", "..w............."], {"w": wood, "s": string, "h": grey}, 2, 0))
    P["SHEARS"] = S(A(["..i.......i...", "..ii.....ii...", "...ii...ii....", "....ii.ii.....", ".....iii......",
                       ".....rir......", "....rr.rr.....", "...rr...rr....", "...r.....r....", "...rr...rr...."],
                      {"i": iron, "r": "c8283a"}, 3, 1))
    P["LEAD"] = S(A(["....ss......", "...s..s.....", "...s...s....", "....s..s....", ".....ss.....", "......s.....",
                     ".....s......", "....s.......", "...ss.......", "..ss........"], {"s": "c8a878"}, 3, 3))
    bucket = B.item_sprite(B.BUCKET).copy()
    milk = bucket.copy()
    body = milk[..., 3] > 0
    ys = np.nonzero(body.any(1))[0]
    milk[ys[0]:ys[0] + 3][body[ys[0]:ys[0] + 3]] = (244, 244, 240, 255)
    P["MILK_BUCKET"] = milk
    P["EGG"] = S(A(["...ee...", "..eeee..", ".eeeeee.", ".eeeeee.", ".eeeeee.", "..eeee..", "...ee..."], {"e": "f0e4d0"}, 4, 4))
    P["HONEYCOMB"] = S(A(["..hhhhhh..", ".hodhhodh.", ".hddhhddh.", ".hhhodhhh.", ".hhhddhhh.", ".hodhhodh.", "..hhhhhh.."],
                         {"h": "f0b020", "o": "ffd860", "d": "a86a10"}, 4, 3))

    def bottle(fill: str | None, cork: str = "a07c4c", round_: bool = False) -> np.ndarray:
        rows = ["....cc....", "....gg....", "....gg....", "...gffg...", "..gffffg..", "..gffffg..", "..gffffg..",
                "..gffffg..", "...gggg..."]
        if round_:
            rows = ["....cc....", "....gg....", "...gffg...", "..gffffg..", ".gffffffg.", ".gffffffg.", ".gffffffg.",
                    "..gffffg..", "...gggg..."]
        return A(rows, {"c": cork, "g": "c8e0f0", "f": fill or "e8f4fa"}, 3, 3)

    P["GLASS_BOTTLE"], P["WATER_BOTTLE"] = bottle(None), bottle("3a78e0")
    P["BASE_BREW"], P["HONEY_BOTTLE"] = bottle("8a7ab0"), bottle("f0b020")
    P["POTION"], P["SPLASH_POTION"] = bottle("ffffff"), bottle("ffffff", "5a5a60", True)  # (white: tinted by effect)
    for name, lt, dk in (("INK", "2a2a38", "101018"), ("GLOW_INK", "5af0d0", "1a8a7a"), ("BLAST_POWDER", "6a6a6a", "3a3a3a"),
                         ("RUNE_DUST", "5a8af0", "2a4ab0"), ("SPORE", "b0a0d0", "6a5a8a"), ("EMBER_DUST", "ff9a3a", "b8401a"),
                         ("COMPOST", "6a4a2a", "3a2a14"),
                         ("PELT", "a8845a", "6a4a2a"), ("SCUTE", "5aa86a", "2a6a3a"), ("COIN", "e8c040", "a8801c"),
                         ("PEARL", "f4f0ff", "b8b0d0"), ("COCONUT", "7a5a3a", "4a3420"), ("BERRIES", "c8283a", "7a1420"),
                         ("MUTTON", "e08a8a", "a85a5a"), ("COOKED_MUTTON", "b07a4a", "6a4424"),
                         ("VENISON", "c85a5a", "8a3030"), ("COOKED_VENISON", "9a5a34", "5a3018")):
        rows = ["...mmmm...", "..mmmmmm..", ".mmmmmmmm.", ".mmmmmmmm.", "..mmmmmm..", "...mmmm..."]
        if name == "COIN":
            rows = ["..mmmm..", ".mmddmm.", "mmdmmdmm", "mmdmmdmm", "mmdmmdmm", ".mmddmm.", "..mmmm.."]
        if name == "BERRIES":
            rows = ["...g......", "..mm..g...", ".mmmm.mm..", ".mmmmmmmm.", "..mm.mmmm.", "......mm.."]
        P[name] = S(A(rows, {"m": lt, "d": dk, "g": "3f7a2a"}, 5, 3))
    P["BONE"] = S(A(["..........bb", ".........bbb", "........bb..", ".......bb...", "......bb....", ".....bb.....",
                     "....bb......", "...bb.......", "bbbb........", "bb.........."], {"b": "f0ece0"}, 3, 2))
    P["HORN"] = S(A(["........hh", "......hhh.", "....hhhh..", "...hhhh...", "..hhhh....", ".hhhh.....", ".hhh......",
                     "hhh.......", "hh........"], {"h": "d8c8a8"}, 3, 3))
    P["ANTLER"] = S(A(["a...a....a", "a...a...a.", ".a..a..a..", ".a.aa.a...", "..aaaa....", "...aa.....", "...aa.....",
                       "...aa....."], {"a": "c8b088"}, 4, 3))
    P["REEF_FISH"] = S(A(["....ooo.....", "t..owowo....", "tt.ooowooe..", "tttowowoo...", "tt.oooooo...", "t...ooo....."],
                         {"o": "f08a28", "w": "f4f4f4", "t": "f0c040", "e": "101018"}, 5, 2))
    for k, wood_c in enumerate(("b8945f", "d8cc9c", "7a5a34", "c06a3a", "9a8a4a", "3a2c24", "8a3a34")):
        P[f"BOAT{k}"] = S(A(["w..........w", "ww........ww", "wwwwwwwwwwww", ".wwwwwwwwww.", "..wwwwwwww.."],
                            {"w": wood_c}, 6, 2))
    P["CHEST_BOAT"] = S(A(["....cccc....", "....cyyc....", "w...cccc...w", "ww........ww", "wwwwwwwwwwww", ".wwwwwwwwww.",
                           "..wwwwwwww.."], {"w": "b8945f", "c": "8a6a40", "y": "e8c040"}, 4, 2))
    for name, load in (("CART", None), ("CHEST_CART", "8a6a40"), ("FURNACE_CART", "5a5a5a"), ("HOPPER_CART", "2a2a30")):
        rows = ["...llllll...", "...llllll...", "i..........i", "iiiiiiiiiiii", "iiiiiiiiiiii", ".iiiiiiiiii.", "..o......o.."]
        P[name] = S(A(rows if load else rows[2:], {"i": grey, "l": load or grey, "o": "3a3a40"}, 4 if load else 6, 2))
    P["COMPASS"] = S(A(["...iiii...", "..iwwwwi..", ".iwwrwwwi.", ".iwwrrwwi.", ".iwwwkwwi.", ".iwwwwkwi.", "..iwwwwi..",
                        "...iiii..."], {"i": grey, "w": "f0f0f0", "r": "c8283a", "k": "3a3a40"}, 4, 3))
    P["MAP"] = S(A(["pppppppppp", "pgpppbbppp", "pggppbbbpp", "pgggpppbpp", "ppgppppppp", "ppppprpppp", "pbbpppppgp",
                    "pppppppppp"], {"p": "e8dcb0", "g": "5a8a3a", "b": "3a78e0", "r": "c8283a"}, 4, 3))
    P["SEEKER"] = S(A(["....vv....", "...vddv...", "..vdssdv..", ".vdswwsdv.", ".vdswwsdv.", "..vdssdv..", "...vddv...",
                      "....vv...."], {"v": "7a4ad8", "d": "c8321e", "s": "6ec8f0", "w": "ffffff"}, 4, 3))
    P["DEEP_SHARD"] = S(A(["....d.", "...dd.", "..ddo.", ".ddoo.", ".doo..", "doo...", "dd...."], {"d": "c8321e", "o": "ffc24a"}, 4, 5))
    P["SKY_SHARD"] = S(A(["....d.", "...dd.", "..ddo.", ".ddoo.", ".doo..", "doo...", "dd...."], {"d": "6ec8f0", "o": "f4fdff"}, 4, 5))
    P["GLIDER"] = S(A(["......ww......", "....wwvvww....", "..wwvvvvvvww..", ".wvvvvwwvvvvw.", "wvvvww..wwvvvw", "wvww......wwvw",
                      "ww..........ww"], {"w": "e8d8ff", "v": "8a6ad8"}, 4, 1))
    P["RUNE_BOOK"] = S(A(["bbbbbbbbb.", "bvvvvvvbp.", "bvvggvvbp.", "bvgvvgvbp.", "bvvggvvbp.", "bvvvvvvbp.", "bbbbbbbbp.",
                         ".ppppppppp"], {"b": "4a2a7a", "v": "6a3ab0", "g": "8af0e0", "p": "f0e8d0"}, 4, 3))
    P["CROWN"] = S(A(["g..g..g..g", "gg.gg.gg.g", "gggggggggg", "gvggsggvgg", "gggggggggg"],
                     {"g": "e8c040", "v": "7a4ad8", "s": "80f0e0"}, 5, 3))
    return P


def _boxes(lo: tuple, hi: tuple, skip: tuple = ()) -> list:
    """The faces of a box inside a block (mesher._box_faces: its order and its shades)."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    faces = [((x1, y0, z1), (0, 0, -dz), (0, dy, 0), (0, 0, dz, dy), 0.6),
             ((x0, y0, z0), (0, 0, dz), (0, dy, 0), (0, 0, dz, dy), 0.6),
             ((x0, y1, z1), (dx, 0, 0), (0, 0, -dz), (0, 0, dx, dz), 1.0),
             ((x0, y0, z0), (dx, 0, 0), (0, 0, dz), (0, 0, dx, dz), 0.5),
             ((x0, y0, z1), (dx, 0, 0), (0, dy, 0), (0, 0, dx, dy), 0.8),
             ((x1, y0, z0), (-dx, 0, 0), (0, dy, 0), (0, 0, dx, dy), 0.8)]
    return [f for k, f in enumerate(faces) if k not in skip]


def _thin_shapes() -> tuple[dict, dict]:
    """(named face lists, which of a block's six pictures each face takes) for the thin things of this page."""
    e = 1 / 32
    G: dict[str, list] = {}
    slots: dict[str, list] = {}
    # a picture flat on the ground, turned four ways (0: as drawn, its bottom edge to +z)
    for k, (o, u, v) in enumerate((((0, e, 1), (1, 0, 0), (0, 0, -1)), ((0, e, 0), (0, 0, 1), (1, 0, 0)),
                                   ((1, e, 0), (-1, 0, 0), (0, 0, 1)), ((1, e, 1), (0, 0, -1), (-1, 0, 0)))):
        G[f"flat{k}"] = [(o, u, v, (0, 0, 1, 1), 1.0)]
    # a picture on a slope, rising toward +x, -x, +z, -z (seen from above and from below)
    for k, (o, u, v) in enumerate((((0, e, 1), (0, 0, -1), (1, 1, 0)), ((1, e, 0), (0, 0, 1), (-1, 1, 0)),
                                   ((0, e, 0), (1, 0, 0), (0, 1, 1)), ((1, e, 1), (-1, 0, 0), (0, 1, -1)))):
        uu = tuple(-c for c in u)
        o2 = tuple(a + b for a, b in zip(o, u, strict=False))
        G[f"slope{k}"] = [(o, u, v, (0, 0, 1, 1), 0.9), (o2, uu, v, (1, 0, -1, 1), 0.6)]
    # a ladder on the wall behind it: the wall is at -x, +x, -z, +z
    t = 1 / 16
    for k, (o, u) in enumerate((((t, 0, 0), (0, 0, 1)), ((1 - t, 0, 1), (0, 0, -1)), ((1, 0, t), (-1, 0, 0)),
                                ((0, 0, 1 - t), (1, 0, 0)))):
        G[f"wall{k}"] = [(o, u, (0, 1, 0), (0, 0, 1, 1), 0.85)]
    # a campfire: logs (a low box: its sides and its top) and the crossed planes of the flames
    G["campfire"] = _boxes((1 / 16, 0, 1 / 16), (15 / 16, 5 / 16, 15 / 16), skip=(3,)) + [
        ((0.15, 0, 0.15), (0.7, 0, 0.7), (0, 1, 0), (0, 0, 1, 1), 1.0),
        ((0.85, 0, 0.85), (-0.7, 0, -0.7), (0, 1, 0), (1, 0, -1, 1), 1.0),
        ((0.15, 0, 0.85), (0.7, 0, -0.7), (0, 1, 0), (0, 0, 1, 1), 1.0),
        ((0.85, 0, 0.15), (-0.7, 0, 0.7), (0, 1, 0), (1, 0, -1, 1), 1.0)]
    slots["campfire"] = [3, 3, 2, 3, 3, 4, 4, 4, 4]  # (the bottom picture is the logs seen from the side)
    # a fence: the post, and an arm to each neighbour it joins (bit 0 +x, 1 -x, 2 +z, 3 -z)
    post = _boxes((6 / 16, 0, 6 / 16), (10 / 16, 1, 10 / 16), skip=(3,))
    arms = [_boxes((10 / 16, 6 / 16, 7 / 16), (1, 15 / 16, 9 / 16), skip=(0, 1)),
            _boxes((0, 6 / 16, 7 / 16), (6 / 16, 15 / 16, 9 / 16), skip=(0, 1)),
            _boxes((7 / 16, 6 / 16, 10 / 16), (9 / 16, 15 / 16, 1), skip=(4, 5)),
            _boxes((7 / 16, 6 / 16, 0), (9 / 16, 15 / 16, 6 / 16), skip=(4, 5))]
    for s in range(16):
        G[f"fence{s}"] = post + [f for b in range(4) if s >> b & 1 for f in arms[b]]
    return G, slots


def register(B) -> None:  # noqa: ANN001, C901, PLR0915
    """Add this page to blocks.py (called once, as that module finishes loading)."""
    ids = {**BLOCKS, **ITEMS}
    for name, n in ids.items():
        setattr(B, name, n)
    B.BLOCKS2, B.ITEMS2 = dict(BLOCKS), dict(ITEMS)
    for name, n in ids.items():
        B.NAMES[n] = NAMES.get(name, name.title())
    for k, wood in enumerate(BOAT_WOODS):
        B.NAMES[ITEMS["BOAT0"] + k] = f"{wood} Boat"
    # the blocks that are several numbers: a state in each
    multi = {"VERGE_PORTAL": 2, "LADDER": 4, "RAIL": 2, "RAIL_CURVE": 4, "RAIL_SLOPE": 4, "POWER_RAIL": 4,
             "DETECTOR_RAIL": 4, "DROPPER": 6, "COMPOSTER": 4, "FENCE": 16, "POWER_SLOPE": 8}
    for name, count in multi.items():
        setattr(B, name + "S", tuple(range(BLOCKS[name], BLOCKS[name] + count)))
        for k in range(1, count):
            B.NAMES[BLOCKS[name] + k] = B.NAMES[BLOCKS[name]]
    B.RAILS = B.RAILS + B.RAIL_CURVES + B.RAIL_SLOPES + B.POWER_RAILS + B.DETECTOR_RAILS + B.POWER_SLOPES
    B.CORALS = (B.CORAL_PINK, B.CORAL_BLUE, B.CORAL_GOLD)
    B.SEA_FANS = (B.FAN_PINK, B.FAN_BLUE, B.FAN_GOLD)
    K, H, TL, TR, M = B.KIND, B.HARDNESS, B.TOOL, B.TIER, B.MATERIAL
    for name, (hard, tool, tier, mat) in _WHOLE.items():
        b = BLOCKS[name]
        K[b], H[b], TL[b], TR[b], M[b] = B.K_OPAQUE, hard, tool, tier, mat
    for b in (*B.DROPPERS,):
        K[b], H[b], TL[b], TR[b], M[b] = B.K_OPAQUE, 3.5, 0, 1, "stone"
    for b in B.COMPOSTERS:
        K[b], H[b], TL[b], M[b] = B.K_OPAQUE, 0.6, 1, "wood"
    for name in _LEAFY:
        b = BLOCKS[name]
        K[b], H[b], M[b] = B.K_CUTOUT, 0.2, "grass"
    for name, (mat, _stiff, _glow) in _THIN.items():
        b = BLOCKS[name]
        K[b], H[b], M[b] = B.K_CROSS, 0.0, mat
    for b in (*B.LADDERS, *B.FENCES):
        K[b], H[b], TL[b], M[b] = B.K_CROSS, 0.6 if b in B.LADDERS else 2.0, 1, "wood"
    for b in B.RAILS:
        K[b], H[b], TL[b], M[b] = B.K_CROSS, 0.7, 0, "metal"
    for b in B.VERGE_PORTALS:
        K[b], H[b], M[b] = B.K_CROSS, -1.0, "glass"
    H[B.BAMBOO], TL[B.BAMBOO] = 0.3, 1
    H[B.CAMPFIRE] = H[B.CAMPFIRE_OUT] = 1.0
    TL[B.CAMPFIRE] = TL[B.CAMPFIRE_OUT] = 1
    for name, v in EMIT.items():
        B.EMIT[BLOCKS[name]] = v
    B.EMIT[B.VERGE_PORTAL + 1] = EMIT["VERGE_PORTAL"]
    B.EMIT[list(B.POWER_RAILS[2:] + B.POWER_SLOPES[4:])] = 3
    for name in WATER_PLANTS:
        B.WATERY[BLOCKS[name]] = True
    B.WATERY_SET = frozenset(int(v) for v in np.flatnonzero(B.WATERY))
    solid = (K == B.K_OPAQUE) | (K == B.K_CUTOUT)
    page = np.arange(B.NB) >= B.PAGE2
    B.OPAQUE[page] = (K == B.K_OPAQUE)[page]
    B.SOLID[page] = solid[page]
    B.SOLID[list(B.FENCES)] = True
    B.LIGHT_ATT[[BLOCKS[n] for n in _LEAFY]] = 1
    B.LIGHT_ATT[[BLOCKS[n] for n in WATER_PLANTS]] = 2
    B.LEAVES = B.LEAVES + tuple(BLOCKS[n] for n in ("BLOSSOM_LEAVES", "PALM_LEAVES", "REDWOOD_LEAVES"))
    B.FLOWERS2 = (B.ORCHID, B.EDELWEISS, B.LUPINE, B.HEATHER)
    B.SOILS = B.SOILS + (B.MYCELIUM, B.SUNMOSS, B.FROSTMOSS, B.VIOLETMOSS, B.VERGE_MOSS)
    stiff = [BLOCKS[n] for n, (_m, st, _g) in _THIN.items() if st]
    B.STIFF = B.STIFF + (*stiff, *B.LADDERS, *B.FENCES, *B.RAILS, *B.VERGE_PORTALS)
    B.GLOW_PLANTS = B.GLOW_PLANTS + tuple(BLOCKS[n] for n, (_m, _s, g) in _THIN.items() if g) + B.VERGE_PORTALS + \
        B.POWER_RAILS[2:] + B.DETECTOR_RAILS[2:] + B.POWER_SLOPES[4:]
    B.GLOWING = B.GLOWING + (B.VERGE_LAMP, B.PRISM, B.LANTERN, B.GATE_FRAME_LIT, B.ANCHOR, B.MAGMA)
    B.CLIMBABLE = frozenset({*B.LADDERS, B.VINE, B.LANTERN_VINE, B.BAMBOO})
    # blocks the use button does something with (a joined game shows no block placed against them before the host
    # has had its say), and items it uses with nothing in reach
    B.USE2 = frozenset({*B.FENCES, B.HIVE_FULL, B.BERRY_BUSH_RIPE, B.CAMPFIRE, B.CAMPFIRE + 1, B.HOPPER, *B.DROPPERS,
                        B.NOTE_BLOCK, B.DAY_SENSOR, *B.COMPOSTERS, B.ALEMBIC, B.SMITH_BLOCK, B.WHETWHEEL, B.BELL,
                        B.BARREL, B.MASON_BENCH, B.READING_DESK, B.TROUGH, B.MAP_TABLE, *B.RAILS})
    B.AIR_USE = frozenset({B.BOW, B.SHIELD, B.FISHING_ROD, B.MILK_BUCKET, B.HONEY_BOTTLE, B.GLASS_BOTTLE,
                           B.WATER_BOTTLE, B.BASE_BREW, B.POTION, B.SPLASH_POTION, B.SEEKER, B.MAP, B.COMPASS,
                           *range(B.BOAT0, B.BOAT0 + 7), B.CHEST_BOAT, B.EGG})
    for name, v in FOOD.items():
        B.FOOD[ITEMS[name]] = v
    B.UNSTACKED2 = frozenset(ITEMS[n] for n in UNSTACKED) | frozenset(range(B.BOAT0, B.BOAT0 + 7))
    B.WEAR2 = {ITEMS[n]: v for n, v in WEAR.items()}
    B.BOATS = tuple(range(B.BOAT0, B.BOAT0 + 7)) + (B.CHEST_BOAT,)
    B.CONTAINERS2 = frozenset({B.BARREL, B.HOPPER, *B.DROPPERS})  # hold things as a chest does (machines2.py)
    B.CARTS = (B.CART, B.CHEST_CART, B.FURNACE_CART, B.HOPPER_CART)
    # what a block is as an item (its first state), and what breaking it gives
    for name, count in multi.items():
        for k in range(1, count):
            B._BASE[BLOCKS[name] + k] = BLOCKS[name]
    B._BASE.update({b: B.RAIL for b in (*B.RAIL_CURVES, *B.RAIL_SLOPES)})
    B._BASE.update({b: B.POWER_RAIL for b in B.POWER_SLOPES})
    B._BASE[B.DAY_SENSOR_ON] = B.DAY_SENSOR
    B._BASE.update({B.HIVE_FULL: B.HIVE, B.BERRY_BUSH_RIPE: B.BERRY_BUSH, B.CAMPFIRE_OUT: B.CAMPFIRE,
                    B.TARGET_ON: B.TARGET, B.GATE_FRAME_LIT: B.GATE_FRAME})
    B.DROPS2 = {B.FIRE: [], B.PETALS: [], B.VERGE_GRASS: [], B.TUBE_WORM: [], B.MYCELIUM: [(B.DIRT, 1)],
                B.MAGMA: [(B.MAGMA, 1)], B.RED_CAP: [(B.RED_MUSHROOM, 1)], B.BROWN_CAP: [(B.BROWN_MUSHROOM, 1), (B.SPORE, 1)],
                B.BERRY_BUSH_RIPE: [(B.BERRY_BUSH, 1), (B.BERRIES, 2)], B.GEODE: [(B.CRYSTAL_SHARD, 2)],
                B.CAMPFIRE: [(B.COAL, 1)], B.CAMPFIRE_OUT: [(B.COAL, 1)], B.VERGE_LEAVES: [],
                B.ANCHOR_OUT: [(B.RUNE_DUST, 2)], B.HIVE_FULL: [(B.HIVE, 1), (B.HONEYCOMB, 2)]}
    not_placed = {B.HIVE_FULL, B.BERRY_BUSH_RIPE, B.CAMPFIRE_OUT, B.TARGET_ON, B.GATE_FRAME_LIT, B.ANCHOR_OUT,
                  B.FIRE, *B.VERGE_PORTALS, *B.RAIL_CURVES, *B.RAIL_SLOPES, *B.POWER_SLOPES, B.DAY_SENSOR_ON}
    for name, count in multi.items():
        not_placed |= set(range(BLOCKS[name] + 1, BLOCKS[name] + count))
    B.PLACEABLE |= {b for b in BLOCKS.values()} - not_placed
    B.CREATIVE_ITEMS += [b for b in BLOCKS.values() if b not in not_placed and b not in (B.ANCHOR,)] + \
        [n for name, n in ITEMS.items() if name not in ("BOAT0", "COIN")] + list(range(B.BOAT0, B.BOAT0 + 7))
    # --- pictures ----------------------------------------------------------------------------------------------------
    for name, img in _textures(B).items():
        B._add(name, img)
    B.TEX_INDEX = {name: i for i, name in enumerate(B.TEXTURES)}
    B.ATLAS = np.stack([B._TEX[n] for n in B.TEXTURES])
    B.ATLAS_RGB = B.ATLAS[..., :3].astype(np.float32)
    B.ATLAS_ALPHA = B.ATLAS[..., 3] > 127
    F = B._faces
    for name in BLOCKS:  # (a block whose picture has its own name)
        low = name.lower()
        if low in B.TEX_INDEX:
            F(BLOCKS[name], low)
    for name, side, top, bottom in (
            ("PALM_LOG", "palm_log", "palm_log_top", None), ("REDWOOD_LOG", "redwood_log", "redwood_log_top", None),
            ("VERGE_LOG", "verge_log", "verge_log_top", None), ("MYCELIUM", "mycelium_side", "mycelium_top", "dirt"),
            ("HIVE", "hive", "hive_top", None), ("HIVE_FULL", "hive_full", "hive_top", None),
            ("SUNMOSS", "sunmoss_side", "sunmoss_top", "voidstone"),
            ("FROSTMOSS", "frostmoss_side", "frostmoss_top", "voidstone"),
            ("VIOLETMOSS", "violetmoss_side", "violetmoss_top", "voidstone"),
            ("VERGE_MOSS", "verge_moss_side", "verge_moss_top", "verge_stone"), ("FIRE", "fire0", None, None),
            ("CAMPFIRE", "campfire", "campfire_top", "campfire_out"),
            ("CAMPFIRE_OUT", "campfire_out", "campfire_top", "campfire_out"),
            ("HOPPER", "hopper_side", "hopper_top", "hopper_side"), ("DAY_SENSOR", "oak_planks", "day_sensor_top", None),
            ("DAY_SENSOR_ON", "oak_planks", "day_sensor_top", None),
            ("ALEMBIC", "alembic", "alembic_top", None), ("WHETWHEEL", "whetwheel", "oak_planks", None),
            ("BARREL", "barrel", "barrel_top", None), ("MASON_BENCH", "stone_bricks", "mason_bench", "stone_bricks"),
            ("READING_DESK", "bookshelf", "reading_desk", "oak_planks"), ("TROUGH", "oak_planks", "trough", None),
            ("MAP_TABLE", "oak_planks", "map_table", None), ("SMITH_BLOCK", "smith_block", "iron_block", None),
            ("NOTE_BLOCK", "note_block", None, None), ("BELL", "bell", None, None)):
        F(BLOCKS[name], side, top, bottom)
    for b in B.VERGE_PORTALS:
        F(b, "verge_portal0")
    for b in B.LADDERS:
        F(b, "ladder")
    for b in (*B.RAILS[:2], *B.RAIL_SLOPES):
        F(b, "rail")
    for b in B.RAIL_CURVES:
        F(b, "rail_curve")
    for k, b in enumerate(B.POWER_RAILS):
        F(b, "power_rail_on" if k >= 2 else "power_rail")
    for k, b in enumerate(B.DETECTOR_RAILS):
        F(b, "detector_rail_on" if k >= 2 else "detector_rail")
    for k, b in enumerate(B.POWER_SLOPES):  # (rising toward +x, -x, +z, -z; the last four lit)
        F(b, "power_rail_on" if k >= 4 else "power_rail")
    for k, b in enumerate(B.DROPPERS):  # (its mouth is on the side it faces: blocks.FACING)
        F(b, "cobblestone")
        B.FACE_TEX[b, (0, 1, 2, 3, 4, 5)[k]] = B.TEX_INDEX["dropper_front"]
    for k, b in enumerate(B.COMPOSTERS):
        F(b, f"composter{k}", f"composter_top{k}", "oak_planks")
    for b in B.FENCES:
        F(b, "fence")
    for b in BLOCKS.values():
        for bb in range(b, b + multi.get(next(n for n, v in BLOCKS.items() if v == b), 1)):
            t = B.FACE_TEX[bb, 4]
            a = B.ATLAS_ALPHA[t]
            B.AVG_COLOUR[bb] = B.ATLAS_RGB[t][a].mean(0) if a.any() else (128, 128, 128)
    # thin shapes for mesher.py: block -> the name of its face list; flags come from STIFF / GLOW_PLANTS as ever
    shapes, slots = _thin_shapes()
    B.SHAPES2, B.SLOTS2 = shapes, slots
    thin = {B.PETALS: "flat0", B.RAIL: "flat0", B.RAIL + 1: "flat1", B.CAMPFIRE: "campfire", B.CAMPFIRE_OUT: "campfire"}
    thin.update({b: f"flat{k}" for k, b in enumerate(B.RAIL_CURVES)})
    thin.update({b: f"slope{k}" for k, b in enumerate(B.RAIL_SLOPES)})
    thin.update({b: f"flat{k & 1}" for k, b in enumerate(B.POWER_RAILS)})
    thin.update({b: f"flat{k & 1}" for k, b in enumerate(B.DETECTOR_RAILS)})
    thin.update({b: f"slope{k & 3}" for k, b in enumerate(B.POWER_SLOPES)})
    thin.update({b: f"wall{k}" for k, b in enumerate(B.LADDERS)})
    thin.update({b: f"fence{k}" for k, b in enumerate(B.FENCES)})
    B.THIN2 = thin
    B.ANIMATED2 = (B.FIRE, *B.VERGE_PORTALS)
    for name, img in _item_pictures(B).items():
        if name.startswith("BOAT"):
            B._SPRITES[B.BOAT0 + int(name[4:])] = img
        else:
            B._SPRITES[ITEMS[name]] = img


__all__ = ["BLOCKS", "ITEMS", "register"]
