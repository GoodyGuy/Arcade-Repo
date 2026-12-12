"""The recipes of the second page (blocks2.py): what is crafted at the table or in the hand, what is smelted, and for
everything that is found rather than made, a line on where (the recipe book shows it). items.py imports this module
at its end, so every ``items.SHAPED`` / ``SHAPELESS`` / ``SMELT`` reader sees the whole list."""

from __future__ import annotations

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import items as I

_P = I.PLANKS
_BOATS = frozenset(range(B.BOAT0, B.BOAT0 + 7))
# the planks of each boat, in the order of its ids (vehicles.py)
_BOAT_WOOD = (B.OAK_PLANKS, B.BIRCH_PLANKS, B.SPRUCE_PLANKS, B.ACACIA_PLANKS, B.KAPOK_PLANKS, B.BLACKWOOD_PLANKS,
              B.MANGROVE_PLANKS)

I.SHAPED.extend([
    # bows, shields and the tools of the farm and the shore
    ((" TS", "T S", " TS"), {"T": B.STICK, "S": B.STRING}, (B.BOW, 1)),
    (("F", "S", "E"), {"F": B.FLINT, "S": B.STICK, "E": B.FEATHER}, (B.ARROW, 4)),
    (("PIP", "PPP", " P "), {"P": _P, "I": B.IRON_INGOT}, (B.SHIELD, 1)),
    (("  T", " TS", "T S"), {"T": B.STICK, "S": B.STRING}, (B.FISHING_ROD, 1)),
    ((" I", "I "), {"I": B.IRON_INGOT}, (B.SHEARS, 1)),
    (("SS ", "SL ", "  S"), {"S": B.STRING, "L": B.SLIME_BALL}, (B.LEAD, 2)),
    (("G G", " G "), {"G": B.GLASS}, (B.GLASS_BOTTLE, 3)),
    ((" I ", "IDI", " I "), {"I": B.IRON_INGOT, "D": B.REDSTONE}, (B.COMPASS, 1)),
    (("SSS", "SCS", "SSS"), {"S": B.SUGAR_CANE, "C": B.COMPASS}, (B.MAP, 1)),
    (("PPP", "PPP", " S "), {"P": _P, "S": B.STICK}, (B.SIGN, 3)),  # (stage 2 F: signs and item frames)
    (("SSS", "SLS", "SSS"), {"S": B.STICK, "L": B.LEATHER}, (B.ITEM_FRAME, 1)),
    # boats and carts, rails
    *((("P P", "PPP"), {"P": wood}, (B.BOAT0 + k, 1)) for k, wood in enumerate(_BOAT_WOOD)),
    (("C", "B"), {"C": B.CHEST, "B": _BOATS}, (B.CHEST_BOAT, 1)),
    (("I I", "III"), {"I": B.IRON_INGOT}, (B.CART, 1)),
    (("C", "M"), {"C": B.CHEST, "M": B.CART}, (B.CHEST_CART, 1)),
    (("F", "M"), {"F": B.FURNACE, "M": B.CART}, (B.FURNACE_CART, 1)),
    (("H", "M"), {"H": B.HOPPER, "M": B.CART}, (B.HOPPER_CART, 1)),
    (("I I", "ISI", "I I"), {"I": B.IRON_INGOT, "S": B.STICK}, (B.RAIL, 16)),
    (("G G", "GSG", "GDG"), {"G": B.GOLD_INGOT, "S": B.STICK, "D": B.REDSTONE}, (B.POWER_RAIL, 6)),
    (("I I", "IPI", "IDI"), {"I": B.IRON_INGOT, "P": B.PLATE, "D": B.REDSTONE}, (B.DETECTOR_RAIL, 6)),
    (("PPP", "IRI"), {"P": _P, "I": B.IRON_INGOT, "R": B.RAIL}, (B.BUFFER, 1)),
    # the machines and the blocks of the yard
    (("I I", "ICI", " I "), {"I": B.IRON_INGOT, "C": B.CHEST}, (B.HOPPER, 1)),
    (("CCC", "C C", "CDC"), {"C": B.COBBLE, "D": B.REDSTONE}, (B.DROPPER, 1)),
    (("PPP", "PDP", "PPP"), {"P": _P, "D": B.REDSTONE}, (B.NOTE_BLOCK, 1)),
    (("GGG", "DDD", "PPP"), {"G": B.GLASS, "D": B.REDSTONE, "P": _P}, (B.DAY_SENSOR, 1)),
    ((" D ", "DHD", " D "), {"D": B.REDSTONE, "H": B.HAY}, (B.TARGET, 1)),
    (("P P", "P P", "PPP"), {"P": _P}, (B.COMPOSTER, 1)),
    (("PTP", "P P", "PTP"), {"P": _P, "T": B.STICK}, (B.BARREL, 1)),
    (("PPP", "HHH", "PPP"), {"P": _P, "H": B.HONEYCOMB}, (B.HIVE, 1)),
    ((" T ", "TCT", "LLL"), {"T": B.STICK, "C": B.COAL, "L": I.LOGS}, (B.CAMPFIRE, 1)),
    (("T T", "TTT", "T T"), {"T": B.STICK}, (B.LADDER, 3)),
    (("PTP", "PTP"), {"P": _P, "T": B.STICK}, (B.FENCE, 3)),
    (("T T", "PPP"), {"T": B.STICK, "P": _P}, (B.TROUGH, 1)),
    ((" I ", "GTG", " I "), {"I": B.IRON_INGOT, "G": B.GLASS, "T": B.TORCH}, (B.LANTERN, 2)),
    (("TTT", "GGG", "G G"), {"T": B.STICK, "G": B.GOLD_INGOT}, (B.BELL, 1)),
    (("SS", "SS"), {"S": B.CRYSTAL_SHARD}, (B.PRISM, 1)),
    # the work blocks (what each does comes with brewing, runes and the settlers' trades)
    ((" E ", "CCC"), {"E": B.EMBER_DUST, "C": B.COBBLE}, (B.ALEMBIC, 1)),
    (("II", "PP", "PP"), {"I": B.IRON_INGOT, "P": _P}, (B.SMITH_BLOCK, 1)),
    (("TST", "P P"), {"T": B.STICK, "S": B.STONE, "P": _P}, (B.WHETWHEEL, 1)),
    ((" I ", "SSS"), {"I": B.IRON_INGOT, "S": B.STONE}, (B.MASON_BENCH, 1)),
    (("PPP", " B ", " P "), {"P": _P, "B": B.BOOKSHELF}, (B.READING_DESK, 1)),
    (("SS", "PP", "PP"), {"S": B.SUGAR_CANE, "P": _P}, (B.MAP_TABLE, 1)),
    (("FF", "PP", "PP"), {"F": B.FLINT, "P": _P}, (B.FLETCHING_BENCH, 1)),
    ((" L ", "LFL", " L "), {"L": I.LOGS, "F": B.FURNACE}, (B.SMOKEHOUSE, 1)),
    (("TLT", "TLT"), {"T": B.STICK, "L": B.LEATHER}, (B.TANNING_RACK, 1)),
    (("I", "C"), {"I": B.IRON_INGOT, "C": B.CRAFTING_TABLE}, (B.TOOL_BENCH, 1)),
    # golden food (horses breed on it) and barding (horse armour)
    (("GGG", "GAG", "GGG"), {"G": B.GOLD_INGOT, "A": B.APPLE}, (B.GOLDEN_APPLE, 1)),
    (("M M", "MMM", "M M"), {"M": B.LEATHER}, (B.BARDING0, 1)),
    (("M M", "MMM", "M M"), {"M": B.IRON_INGOT}, (B.BARDING0 + 1, 1)),
    (("M M", "MMM", "M M"), {"M": B.GOLD_INGOT}, (B.BARDING0 + 2, 1)),
    (("M M", "MMM", "M M"), {"M": B.DIAMOND}, (B.BARDING0 + 3, 1)),
    (("SS", "SS"), {"S": B.VERGE_STONE}, (B.VERGE_BRICKS, 4)),
    ((" B ", "BLB", " B "), {"B": B.VERGE_BRICKS, "L": B.GLOWBULB}, (B.VERGE_LAMP, 1)),
    (("GG", "GG"), {"G": B.GLOW_DUST}, (B.GLOWSTONE, 1)),
    # the village builders' blocks
    (("WW", "WW"), {"W": B.WHEAT_ITEM}, (B.THATCH, 2)),
    (("SC", "CS"), {"S": B.SAND, "C": B.CLAY}, (B.ADOBE, 4)),
    (("TD", "DT"), {"T": B.STICK, "D": B.DIRT}, (B.DAUB, 2)),
    # the machines of the second stage (machines3.py)
    (("CCC", "CBC", "CDC"), {"C": B.COBBLE, "B": B.BOW, "D": B.REDSTONE}, (B.DISPENSER, 1)),
    ((" T ", "TQT", "SSS"), {"T": B.SIGNAL_TORCH, "Q": B.CRYSTAL_SHARD, "S": B.STONE}, (B.COMPARATOR, 1)),
    (("II", "II", "II"), {"I": B.IRON_INGOT}, (B.IRON_DOOR, 3)),
    (("PPP", "PPP"), {"P": _P}, (B.TRAPDOOR, 2)),
    (("II", "II"), {"I": B.IRON_INGOT}, (B.IRON_TRAPDOOR, 1)),
])
I.SHAPELESS.extend([
    ([B.REDWOOD_LOG], (B.REDWOOD_PLANKS, 4)),
    ([B.PALM_LOG], (B.OAK_PLANKS, 4)),
    ([B.SULFUR, B.COAL], (B.BLAST_POWDER, 2)),
    ([B.PELT], (B.LEATHER, 1)),
    ([B.DEEP_SHARD, B.SKY_SHARD, B.EMBER_DUST, B.PEARL], (B.SEEKER, 1)),
    ([B.LEATHER, B.RUNE_DUST, B.SUGAR_CANE, B.SUGAR_CANE], (B.RUNE_BOOK, 1)),
    ([B.SPIDER_EYE, B.BROWN_MUSHROOM, B.SUGAR], (B.SPOILED_EYE, 1)),
])
I.SMELT.update({B.MUTTON: B.COOKED_MUTTON, B.VENISON: B.COOKED_VENISON, B.MAGMA: B.EMBER_DUST,
                B.REDWOOD_LOG: B.COAL, B.PALM_LOG: B.COAL})
I.SMELT_XP.update({B.COOKED_MUTTON: 0.35, B.COOKED_VENISON: 0.35, B.EMBER_DUST: 0.2})

_WILD = ("Grows in the wild", "pick it or dig it up")
_STONE = ("Found in the world", "dig it with a pickaxe")
_SEA = ("Grows on warm sea beds", "dig it up under water")
_VERGE = ("Found in the Verge", "(in creative for now)")
_BREW = ("Brewed at an Alembic", "(see its brews below)")
# where each thing that is not made comes from: two short lines for the recipe book
FOUND: dict[int, tuple[str, str]] = {
    **{b: _WILD for b in (B.BAMBOO, B.ORCHID, B.EDELWEISS, B.LUPINE, B.HEATHER, B.PETALS, B.BLOSSOM_LEAVES,
                          B.PALM_LOG, B.PALM_LEAVES, B.REDWOOD_LOG, B.REDWOOD_LEAVES, B.MYCELIUM, B.MUSHROOM_STEM,
                          B.RED_CAP, B.BROWN_CAP, B.CATTAIL, B.SUNMOSS, B.FROSTMOSS, B.VIOLETMOSS, B.BERRY_BUSH,
                          B.GLOWBULB)},
    **{b: _STONE for b in (B.MAGMA, B.SCORIA, B.SLATE, B.GRANITE, B.VENT_STONE)},
    **{b: _SEA for b in (B.CORAL_PINK, B.CORAL_BLUE, B.CORAL_GOLD, B.FAN_PINK, B.FAN_BLUE, B.FAN_GOLD, B.TUBE_WORM)},
    **{b: _VERGE for b in (B.VERGE_STONE, B.VERGE_MOSS, B.VERGE_LOG, B.VERGE_LEAVES, B.VERGE_GRASS, B.GATE_FRAME,
                           B.GLIDER, B.CROWN)},
    **{b: _BREW for b in (B.WATER_BOTTLE, B.BASE_BREW, B.POTION, B.SPLASH_POTION)},
    B.GEODE: ("Lines the geodes", "deep under the ground"),
    B.DEEPWART: ("Grows in the Deep, on cinder", "soil (and in its forge keeps)"),
    B.CINDER_SOIL: ("The ash wastes of the Deep", "dig it with a shovel"),
    B.GLOW_DUST: ("Break glowstone", "(four make it again)"),
    B.TRODDEN_PATH: ("The roads of villages;", "dig it with a shovel"),
    B.LAVA_BUCKET: ("A bucket dipped in lava", "(or a dispenser's)"),
    B.OBSIDIAN: ("Water poured over a pool", "of lava; mine it with diamond"),
    B.SPIDER_EYE: ("Dropped by spiders", ""),

    B.CRYSTAL_SHARD: ("Break geode crystal", "or pick it in a geode"),
    B.MILK_BUCKET: ("A bucket on a cow,", "a goat or a bison"),
    B.EGG: ("Laid by chickens", "throw one: a chick?"),
    B.HONEYCOMB: ("Shears on a full hive", ""),
    B.HONEY_BOTTLE: ("A bottle on a full hive", ""),
    B.INK: ("Dropped by squid", ""),
    B.GLOW_INK: ("Dropped by glow squid", ""),
    B.BONE: ("Dropped by archers,", "sharks and whales"),
    B.MUTTON: ("Dropped by goats", ""),
    B.VENISON: ("Dropped by deer", ""),
    B.BERRIES: ("Picked from a ripe", "berry bush"),
    B.SCUTE: ("Shed by young turtles", "as they grow up"),
    B.HORN: ("Dropped by goats", ""),
    B.PELT: ("Dropped by deer, bears,", "foxes and shadecats"),
    B.ANTLER: ("Dropped by deer", ""),
    B.PEARL: ("Dropped by crabs", "or fished up"),
    B.REEF_FISH: ("Caught on reefs", "or fished up"),
    B.SPORE: ("Shaken from brown", "mushroom caps"),
    B.COCONUT: ("Dropped by monkeys", ""),
    B.COMPOST: ("Fill a Compost Bin", "with plants and food"),
    B.RUNE_DUST: ("Break a spent", "anchor stone"),
    B.DEEP_SHARD: ("In old chests", "of the Deep"),
    B.SKY_SHARD: ("In old chests", "of the Sky Isles"),
    B.EMERALD_ORE: ("Deep in the mountains", "(new worlds); iron pick"),
    B.NAME_TAG: ("Sold by tanners and", "wanderers; in ruins"),
}
