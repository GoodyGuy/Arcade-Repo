"""BlockCraft's two guides (mixed into the game widget):

* the **recipe book** (R, or the game menu): everything that can be crafted or smelted, a page of results on the
  left and how the chosen one is made on the right; what the player can make right now is marked green;
* the **advancements** (L, or the game menu): a list of things to do, roughly in the order a new player meets them,
  ticked off as they happen. They are kept with the world."""

from __future__ import annotations

import math

from PySide6.QtCore import QRect, QRectF
from PySide6.QtGui import QColor, QPainter

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import gui as G
from app.arcade.games.blockcraft import items as I
from app.arcade.games.blockcraft.items2 import FOUND

COLS, ROWS = 6, 7  # results on a page of the recipe book
PANEL = (252, 170)
ADV_ROWS = 7
STATIONS = {"hand": "Made in the inventory (2 x 2)", "table": "Made at a Crafting Table", "furnace": "Smelted in a Furnace",
            "found": "Found, not made", "alembic": "Brewed at an Alembic"}


def _recipes() -> list[dict]:
    """Every recipe as {"result": (item, count), "cells": nine tuples of the items that fit a square, "station"}."""
    out = []
    for pattern, keys, result in I.SHAPED:
        cells: list[tuple] = [()] * 9
        for r, row in enumerate(pattern):
            for c, ch in enumerate(row):
                if ch != " ":
                    key = keys[ch]
                    cells[r * 3 + c] = tuple(sorted(key)) if isinstance(key, frozenset) else (key,)
        small = len(pattern) <= 2 and max(len(row) for row in pattern) <= 2
        out.append({"result": result, "cells": cells, "station": "hand" if small else "table"})
    for need, result in I.SHAPELESS:
        cells = [()] * 9
        for k, item in enumerate(need):
            cells[(k // 2) * 3 + k % 2 if len(need) <= 4 else k] = (item,)
        out.append({"result": result, "cells": cells, "station": "hand" if len(need) <= 4 else "table"})
    by_result: dict[int, list[int]] = {}
    for src, dst in I.SMELT.items():
        by_result.setdefault(dst, []).append(src)
    for dst, sources in by_result.items():
        cells = [()] * 9
        cells[4] = tuple(sorted(sources))
        out.append({"result": (dst, 1), "cells": cells, "station": "furnace"})
    for item, note in FOUND.items():  # the things of the second page that are found rather than made: where
        out.append({"result": (item, 1), "cells": [()] * 9, "station": "found", "note": note})
    order = {"table": 0, "hand": 0, "furnace": 1, "found": 2}
    out.sort(key=lambda e: (order[e["station"]], e["result"][0] >= 256, e["result"][0]))
    from app.arcade.games.blockcraft.brewing import recipes as brews  # (late: brewing needs the book's blocks first)
    for bottle, ing, result in brews():  # the brewing tree, in its order: water, the Plain Brew, potions, then changed
        cells = [()] * 9
        cells[1], cells[7] = (ing,), (bottle[0],)  # (laid out as on the alembic: the ingredient over the bottle)
        out.append({"result": (result[0], 1), "cells": cells, "station": "alembic", "dmg": result[2], "from": bottle[2]})
    return out


RECIPES = _recipes()

# key, title, what to do, icon, and (for the ones earned by owning something) the items that count
ADVANCEMENTS = [
    ("wood", "Timber", "Punch a tree until a log drops", B.OAK_LOG, tuple(I.LOGS)),
    ("table", "Workbench", "Craft a crafting table from planks", B.CRAFTING_TABLE, (B.CRAFTING_TABLE,)),
    ("pick", "First Tool", "Craft a wooden pickaxe", B.tool_id(0, 0), (B.tool_id(0, 0),)),
    ("stone", "Stone Tools", "Craft a stone pickaxe", B.tool_id(1, 0), (B.tool_id(1, 0),)),
    ("torch", "Light the Dark", "Craft torches from coal and a stick", B.TORCH, (B.TORCH,)),
    ("dawn", "Second Dawn", "Live through your first night", B.BED, ()),
    ("furnace", "Furnace Lit", "Craft a furnace from cobblestone", B.FURNACE, (B.FURNACE,)),
    ("iron", "Iron Worker", "Smelt iron ore into an ingot", B.IRON_INGOT, (B.IRON_INGOT,)),
    ("till", "Green Thumb", "Till the ground with a hoe", B.HOE0 + 1, ()),
    ("harvest", "Harvest Home", "Harvest ripe wheat", B.WHEAT_ITEM, ()),
    ("bread", "Fresh Bread", "Craft bread from three wheat", B.BREAD, (B.BREAD,)),
    ("sleep", "Good Night", "Sleep through a night in a bed", B.BED, ()),
    ("bucket", "Water Carrier", "Craft a bucket from iron", B.BUCKET, (B.BUCKET, B.WATER_BUCKET)),
    ("armor", "Well Armoured", "Wear a piece of armour", B.ARMOR0 + 1, ()),
    ("hunter", "Monster Hunter", "Defeat a monster", B.tool_id(2, 3), ()),
    ("trade", "Fair Trade", "Trade with a settler in a hamlet", B.GEM, ()),
    ("diamond", "Blue Treasure", "Find a diamond deep underground", B.DIAMOND, (B.DIAMOND,)),
    ("gate", "Gatewright", "Craft a Deep Gate: stone bricks round a diamond", B.DEEP_GATE, (B.DEEP_GATE,)),
    ("deep", "Into the Deep", "Step through a Deep Gate or a Deep Portal", B.DEEPSTONE, ()),
    ("star", "Star Finder", "Take starstone from a forge keep", B.STARSTONE, (B.STARSTONE,)),
    ("skygate", "Skywright", "Craft a Sky Gate from starstone", B.SKY_GATE, (B.SKY_GATE,)),
    ("isles", "Above the Clouds", "Step through a Sky Gate or a Sky Portal", B.MOONMOSS, ()),
    ("wyrm", "Wyrm Slayer", "Beat the Sky Wyrm; use its altar", B.WYRM_PLUME, ()),
    ("portal_deep", "Ring of Fire", "Gloomstone ring, flint and steel", B.GLOOMSTONE, ()),
    ("portal_isles", "Ring of Wind", "Windstone ring, lit with a feather", B.WINDSTONE, ()),
    ("piston", "Push Comes to Shove", "Power a piston: it pushes 12 blocks", B.PISTON + 2, (B.PISTON,)),
    ("clock", "Tick Tock", "Build a signal clock that keeps ticking", B.SIGNAL_TORCH, ()),
    ("slime_push", "Sticky Business", "Push a slime block with a piston", B.SLIME_BLOCK, ()),
    ("flyer", "It Flies!", "Build a machine that moves itself", B.OBSERVER + 2, ()),
    ("tame", "Best Friend", "Tame a hound with meat", B.BEEF, ()),
    ("king", "Kingslayer", "Deep Crystal on an Ember Altar", B.EMBER_HEART, ()),
    ("warden", "Deep Roots", "Plant a Heartseed; win the fight", B.WARDEN_BOUGH, ()),
    ("meadow", "Sunny Side", "Walk among the sunflowers of a meadow", B.SUNFLOWER_TOP, ()),
    ("savanna", "Dry Season", "Reach the savanna", B.ACACIA_LOG, ()),
    ("mesa", "Painted Land", "Stand on the painted mesa", B.ORANGE_TERRACOTTA, ()),
    ("marsh", "Wet Feet", "Wade into a marsh", B.LILY_PAD, ()),
    ("rainforest", "Under the Canopy", "Enter a rainforest", B.KAPOK_LOG, ()),
    ("oldgrowth", "Old Giants", "Enter an old-growth forest", B.BLACKWOOD_LOG, ()),
    ("spires", "Frozen Needles", "Find a field of ice spires", B.PACKED_ICE, ()),
    ("caver", "Colours Below", "Stand in a dripstone, moss or sulfur cave", B.STALAGMITE, ()),
    ("gloom", "Into the Gloom", "Reach a gloom cave, far below", B.WISP_BLOOM, ()),
    ("chest", "Put Away", "Craft a chest: a ring of planks", B.CHEST, (B.CHEST,)),
    ("loot", "Finders Keepers", "Open an old chest in a hut, a keep or a spire", B.OLD_CHEST, ()),
    ("breed", "Little Ones", "Feed two animals of a kind and see their young", B.WHEAT_ITEM, ()),
    ("rain", "Under the Weather", "Stand out in the rain or the snow", B.WATER_BUCKET, ()),
    ("rider", "In the Saddle", "Saddle a horse and ride it", B.SADDLE, ()),
    ("rune", "Rune Bearer", "Put a rune on something at a rune bench", B.RUNE_BENCH, ()),
    ("signal", "Bright Idea", "Light a signal lamp from a lever or a button", B.LAMP, ()),
    ("rime", "Cold Fire", "Find a rime hollow in the Deep", B.RIMESTONE, ()),
    ("tar", "Black Flats", "Cross the tar flats of the Deep", B.AMBER, ()),
    ("grove", "Dawn Light", "Walk a dawn grove of the Sky Isles", B.DAWN_LEAVES, ()),
    ("barrens", "Star Walker", "Cross a star barren of the Sky Isles", B.STARDUST, ()),
    # the second page
    ("bow", "Fletcher", "Loose an arrow from a bow", B.BOW, ()),
    ("bullseye", "Bullseye", "Hit a target block with an arrow", B.TARGET, ()),
    ("shield", "Hold the Line", "Craft a shield of planks and iron", B.SHIELD, (B.SHIELD,)),
    ("firestarter", "Kindling", "Set something alight with flint and steel", B.FLINT_STEEL, ()),
    ("campcook", "Camp Cook", "Cook food on a campfire", B.CAMPFIRE, ()),
    ("fish", "Gone Fishing", "Catch something with a fishing rod", B.FISHING_ROD, ()),
    ("sailor", "Set Sail", "Climb into a boat", B.BOAT0, ()),
    ("railrider", "All Aboard", "Ride a cart on the rails", B.CART, ()),
    ("hopper", "Sorting Office", "Craft a hopper to move things on", B.HOPPER, (B.HOPPER,)),
    ("chime", "Make Some Noise", "Craft a chime block", B.NOTE_BLOCK, (B.NOTE_BLOCK,)),
    ("compost", "Waste Not", "Fill a compost bin to the top", B.COMPOSTER, ()),
    ("shear", "Close Shave", "Shear a sheep for its wool", B.SHEARS, ()),
    ("milk", "Fresh Milk", "Milk a cow, a goat or a bison", B.MILK_BUCKET, ()),
    ("hatch", "Chick Chick", "Throw an egg and hatch a chick", B.EGG, ()),
    ("honey", "Sweet Tooth", "Take honey or comb from a full hive", B.HONEY_BOTTLE, ()),
    ("lead", "Walkies", "Put an animal on a lead", B.LEAD, ()),
    ("crystal", "Geode Hunter", "Find crystal shards in a geode", B.CRYSTAL_SHARD, (B.CRYSTAL_SHARD,)),
    ("seeker", "Seeker", "Craft a Verge Seeker", B.SEEKER, (B.SEEKER,)),
    # brewing, runes and the smith's work
    ("wart", "Deep Gardener", "Plant deepwart on cinder soil", B.DEEPWART, ()),
    ("brew", "Alembic Hand", "Brew something at an alembic", B.ALEMBIC, ()),
    ("drink", "Bottoms Up", "Drink a potion", B.POTION, ()),
    ("strong_brew", "Twice the Brew", "Brew a potion stronger with glow dust", B.GLOW_DUST, ()),
    ("splash", "Splash Down", "Throw a splash potion", B.SPLASH_POTION, ()),
    ("milk_drink", "Clean Slate", "Drink milk to wash an effect away", B.MILK_BUCKET, ()),
    ("smith", "Smith's Work", "Mend, join or name a thing at a Smith's Block", B.SMITH_BLOCK, ()),
    ("grind", "Clean Edge", "Grind the runes off at a whetwheel", B.WHETWHEEL, ()),
    ("book", "Lucky Catch", "Fish up a rune book", B.RUNE_BOOK, ()),
    ("dispense", "Fire at Will", "Watch a dispenser shoot or throw", B.DISPENSER + 2, (B.DISPENSER,)),
    ("compare", "Weigh It Up", "Set a comparator down", B.COMPARATOR, ()),
    ("trapdoor", "Down the Hatch", "Open a trapdoor", B.TRAPDOOR, ()),
    # water and lava
    ("stone_gen", "Endless Stone", "Let water meet running lava", B.COBBLE, ()),
    ("obsidian", "Cooled Fire", "Pour water over a pool of lava", B.OBSIDIAN, ()),
    # settlers and their trades
    ("emerald", "Green Vein", "Mine emerald ore in the mountains", B.EMERALD_ORE, ()),
    ("workshop", "Open for Business", "Set a work block down in a village", B.FLETCHING_BENCH, ()),
    ("master", "Master Trader", "Trade with a settler until they are a Master", B.GEM, ()),
    # horses, donkeys and mules
    ("tamer", "Broken In", "Stay on a wild horse, donkey or mule until it is yours", B.SADDLE, ()),
    ("barding", "Dressed for the Road", "Put barding on a horse", B.BARDING0 + 1, ()),
    ("packer", "Beast of Burden", "Give a donkey or a mule a chest", B.CHEST, ()),
    ("mule", "Half and Half", "Breed a horse with a donkey", B.GOLDEN_APPLE, ()),
    ("named", "Name Day", "Give a creature a name with a name tag", B.NAME_TAG, ()),
    # signs and item frames
    ("signpost", "Signpost", "Write on a sign", B.SIGN, ()),
    ("display", "On Display", "Put something in an item frame", B.ITEM_FRAME, ()),
]
# the advancement for setting foot in a biome
BIOME_ADV = {"sunflower_meadow": "meadow", "savanna": "savanna", "savanna_plateau": "savanna",
             "savanna_crags": "savanna", "painted_mesa": "mesa", "mesa_woodland": "mesa", "mesa_spires": "mesa",
             "marsh": "marsh", "rainforest": "rainforest", "old_growth_forest": "oldgrowth", "ice_spires": "spires"}
REALM_ADV = {"rime_hollows": "rime", "tar_flats": "tar", "dawn_groves": "grove", "star_barrens": "barrens"}
_ADV = {a[0]: a for a in ADVANCEMENTS}


class BookMixin:
    """See the module docstring."""

    book_page = 0
    book_pick = 0
    adv_scroll = 0

    def open_book(self, name: str) -> None:
        """Show the recipe book ("recipes") or the advancements ("advancements")."""
        self.overlay = name
        self.mouse_buttons = 0
        self.mining = None
        self.set_mouse_captured(False)
        self.sfx.play("click", 0.4)

    # --- advancements -------------------------------------------------------------------------------------------

    def advancements_done(self) -> set:
        return set(self.record.get("adv") or [])

    def award(self, key: str) -> None:
        """Tick an advancement off (once): a line on screen, a sound, a little experience."""
        if key not in _ADV:
            return
        done = self.record.setdefault("adv", [])
        if not isinstance(done, list) or key in done:
            return
        done.append(key)
        self.say(f"Advancement: {_ADV[key][1]}", 5.0)
        self.sfx.play("levelup", 0.6)
        if not self.creative:
            self.gain_xp(3)

    def check_advancements(self) -> None:
        """The advancements earned by what the player carries, wears or has lived through (once a second)."""
        done = self.advancements_done()
        if len(done) >= len(ADVANCEMENTS):
            return
        have = {s[0] for s in self.inv.slots if s is not None}
        for key, _title, _text, _icon, items in ADVANCEMENTS:
            if key not in done and items and not have.isdisjoint(items):
                self.award(key)
        if "armor" not in done and any(s is not None for s in self.inv.armor):
            self.award("armor")
        if "dawn" not in done and self.day_number >= 2 and not self.creative:
            self.award("dawn")
        w, p = self.world, self.player
        if self.dim != "over" and w is not None and p is not None:
            key = REALM_ADV.get(w.biome_name(p.x, p.z))
            if key and key not in done:
                self.award(key)
        if self.dim == "over" and w is not None and p is not None:
            key = BIOME_ADV.get(w.biome_name(p.x, p.z))
            if key and key not in done and p.y > w.sea - 4:
                self.award(key)
            if p.y < 56 and ("caver" not in done or "gloom" not in done) and w.light_at(
                    math.floor(p.x), math.floor(p.y + 1), math.floor(p.z))[0] < 8:
                cave = w.gen.cave_biome(p.x, p.y, p.z)  # the kind of the cave around the player
                if cave:
                    self.award("gloom" if cave == "gloom_cave" else "caver")

    # --- recipes ------------------------------------------------------------------------------------------------

    def can_make(self, entry: dict) -> bool:
        """Does the inventory hold everything a recipe needs?"""
        if entry["station"] == "found":
            return False
        need: dict[tuple, int] = {}
        for options in entry["cells"]:
            if options:
                need[options] = need.get(options, 0) + 1
        have = {}
        for s in self.inv.slots:
            if s is not None:
                have[s[0]] = have.get(s[0], 0) + s[1]
        return all(sum(have.get(i, 0) for i in options) >= n for options, n in need.items())

    def _book_origin(self) -> tuple[int, int]:
        gw, gh = self.gui_size()
        return (gw - PANEL[0]) // 2, (gh - PANEL[1]) // 2

    def book_click(self, bit: int, gx: float, gy: float) -> None:
        ox, oy = self._book_origin()
        if not (ox <= gx < ox + PANEL[0] and oy <= gy < oy + PANEL[1]):
            self.close_container()
            return
        if self.overlay != "recipes" or bit != 1:
            return
        c, r = int((gx - ox - 8) // 18), int((gy - oy - 20) // 18)
        if 0 <= c < COLS and 0 <= r < ROWS:
            k = self.book_page * COLS * ROWS + r * COLS + c
            if k < len(RECIPES):
                self.book_pick = k
                self.sfx.play("click", 0.4)

    def book_scroll(self, steps: int) -> None:
        if self.overlay == "recipes":
            pages = math.ceil(len(RECIPES) / (COLS * ROWS))
            self.book_page = min(max(self.book_page - steps, 0), pages - 1)
        else:
            self.adv_scroll = min(max(self.adv_scroll - steps, 0), max(len(ADVANCEMENTS) - ADV_ROWS, 0))

    # --- painting -----------------------------------------------------------------------------------------------

    def paint_book(self, p: QPainter, gw: int, gh: int) -> None:
        p.fillRect(QRect(0, 0, gw + 1, gh + 1), QColor(16, 16, 16, 176))
        ox, oy = self._book_origin()
        p.drawImage(QRectF(ox, oy, *PANEL), G.panel_image(*PANEL))
        if self.overlay == "recipes":
            self._paint_recipes(p, ox, oy, gw)
        else:
            self._paint_advancements(p, ox, oy)

    def _paint_recipes(self, p: QPainter, ox: int, oy: int, gw: int) -> None:
        dark, gs = (64, 64, 64), self.gs()
        per = COLS * ROWS
        pages = math.ceil(len(RECIPES) / per)
        self.book_page = min(self.book_page, pages - 1)
        G.draw_text(p, ox + 8, oy + 7, "Recipe Book", dark, False)
        G.draw_text(p, ox + 8 + COLS * 18, oy + 7, f"{self.book_page + 1}/{pages}", dark, False, align="right")
        mx, my = self.mouse_gui
        hover = None
        for k in range(per):
            i = self.book_page * per + k
            if i >= len(RECIPES):
                break
            entry = RECIPES[i]
            x, y = ox + 8 + (k % COLS) * 18, oy + 20 + (k // COLS) * 18
            G.draw_slot(p, x, y)
            if self.can_make(entry):
                p.fillRect(QRect(x + 1, y + 1, 16, 16), QColor(70, 190, 80, 110))
            if i == self.book_pick:
                p.fillRect(QRect(x + 1, y + 1, 16, 16), QColor(255, 255, 255, 110))
            item, count = entry["result"]
            G.draw_item(p, x + 1, y + 1, item, count, entry.get("dmg", 0), gs)
            if x <= mx < x + 18 and y <= my < y + 18:
                hover = B.item_name(item, entry.get("dmg", 0))
        entry = RECIPES[min(self.book_pick, len(RECIPES) - 1)]
        item, count = entry["result"]
        dmg = entry.get("dmg", 0)
        rx = ox + 124
        name = B.item_name(item, dmg)
        if len(name) > 22 and " of " in name:  # (a potion's long name on two lines)
            head, tail = name.split(" of ", 1)
            G.draw_text(p, rx + 60, oy + 11, head + " of", dark, False, align="center")
            G.draw_text(p, rx + 60, oy + 22, tail[:22], dark, False, align="center")
        else:
            G.draw_text(p, rx + 60, oy + 20, name[:22], dark, False, align="center")
        gx0, gy0 = rx + 4, oy + 38
        if entry["station"] == "found":  # no grid: the item, and where it is found
            G.draw_slot(p, rx + 47, gy0 + 14, 26)
            G.draw_item(p, rx + 52, gy0 + 19, item, 1, 0, gs)
            for k, line in enumerate(entry["note"]):
                G.draw_text(p, rx + 60, oy + 88 + k * 12, line, dark, False, align="center")
            G.draw_text(p, rx + 60, oy + 136, "Green: can be made now", dark, False, align="center")
            G.draw_text(p, rx + 60, oy + 148, "Wheel: turn the page", dark, False, align="center")
            if hover:
                self._paint_tooltip(p, mx + 12, my - 12, hover, gw)
            return
        turn = int(self.time * 0.8)
        for k, options in enumerate(entry["cells"]):
            x, y = gx0 + (k % 3) * 18, gy0 + (k // 3) * 18
            G.draw_slot(p, x, y)
            if options:
                shown = options[turn % len(options)]
                d = entry.get("from", 0) if k == 7 and entry["station"] == "alembic" else 0
                G.draw_item(p, x + 1, y + 1, shown, 1, d, gs)
                if x <= mx < x + 18 and y <= my < y + 18:
                    hover = B.item_name(shown, d) + (" (or alike)" if len(options) > 1 else "")
        self._paint_arrow(p, gx0 + 58, gy0 + 19, 1.0, faint=True)
        G.draw_slot(p, gx0 + 86, gy0 + 14, 26)
        G.draw_item(p, gx0 + 91, gy0 + 19, item, count, dmg, gs)
        if gx0 + 86 <= mx < gx0 + 112 and gy0 + 14 <= my < gy0 + 40:
            hover = name
        G.draw_text(p, rx + 60, oy + 100, STATIONS[entry["station"]], dark, False, align="center")
        if entry["station"] == "alembic":
            G.draw_text(p, rx + 60, oy + 124, "Fuel: ember dust", dark, False, align="center")
        ready = self.can_make(entry)
        G.draw_text(p, rx + 60, oy + 112, "You have what it takes" if ready else "You lack something",
                    (30, 120, 40) if ready else (150, 60, 50), False, align="center")
        G.draw_text(p, rx + 60, oy + 136, "Green: can be made now", dark, False, align="center")
        G.draw_text(p, rx + 60, oy + 148, "Wheel: turn the page", dark, False, align="center")
        if hover:
            self._paint_tooltip(p, mx + 12, my - 12, hover, gw)

    def _paint_advancements(self, p: QPainter, ox: int, oy: int) -> None:
        dark, gs = (64, 64, 64), self.gs()
        done = self.advancements_done()
        G.draw_text(p, ox + 8, oy + 7, "Advancements", dark, False)
        G.draw_text(p, ox + PANEL[0] - 8, oy + 7, f"{len(done)} of {len(ADVANCEMENTS)}", dark, False, align="right")
        self.adv_scroll = min(self.adv_scroll, max(len(ADVANCEMENTS) - ADV_ROWS, 0))
        for row in range(ADV_ROWS):
            i = self.adv_scroll + row
            if i >= len(ADVANCEMENTS):
                break
            key, title, text, icon, _items = ADVANCEMENTS[i]
            y = oy + 20 + row * 20
            got = key in done
            p.fillRect(QRect(ox + 7, y, PANEL[0] - 14, 19), QColor(70, 150, 80, 70) if got else QColor(0, 0, 0, 28))
            G.draw_slot(p, ox + 8, y)
            G.draw_item(p, ox + 9, y + 1, icon, 1, 0, gs)
            G.draw_text(p, ox + 30, y + 1, title, (20, 96, 30) if got else dark, False)
            G.draw_text(p, ox + 30, y + 10, text, (96, 96, 96), False)
            G.draw_text(p, ox + PANEL[0] - 10, y + 5, "done" if got else "", (20, 96, 30), False, align="right")
        top = oy + 20 + int((ADV_ROWS * 20 - 24) * self.adv_scroll / max(len(ADVANCEMENTS) - ADV_ROWS, 1))
        p.fillRect(QRect(ox + PANEL[0] - 6, top, 2, 24), QColor(90, 90, 90))
