"""Settlers: the people of the villages (villages.py) and of the old hamlets, mixed into the game widget.

* **Who lives there.** Every workshop has its worker (the trade goes with the work block in it: the compost bin a
  farmer's, the barrel a fisher's, the smith's block a smith's ...) and a bed; every house has a family (an adult,
  now and then a child) and spare beds. Children grow up and take a workshop that has no worker. When there are
  spare beds and food in store (farmers bring it in, and so does food sold to the village), two settlers who meet
  at the bell may have a child. A village's people, their offers and how each player stands with it are kept with
  the world.
* **Their day.** By day each works at the station of their trade, now and then taking a break at the bell to talk;
  at night they go home and sleep in their bed; rain, a monster near or the bell rung sends them indoors. They walk
  the roads (in at the door, out to the road, by the square to another road), look at a player near, and murmur.
* **Trading.** The use button on a settler opens their offers: what they want for what they give, how many are left
  (stock runs out; they restock at their station), which offers a higher level opens (trades raise their level),
  and prices that move: up with each sale of the same thing, down again as they restock, and better the better a
  player stands with the village. The currency is the emerald (a Brass Mark of an older save is one); some trades
  are barter. Thirteen trades, each with its work block; a settler with none takes a free work block of the village
  (one a player sets down too), and one who loses theirs before ever trading loses the trade; a daydreamer never
  takes one.
* **Standing.** Trading and killing monsters in a village raise it; striking a settler or a guard lowers it a lot
  (and the guards turn on whoever did it); low enough, no one trades and the guards attack on sight.
* **A wandering trader** comes by now and then with a pack camel and things from far away, and leaves again.
* **Online** the host owns the settlers, their stock and prices: a joined player's trade is a message, done (or
  refused) whole on the host; two players can never both take the last one."""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPolygonF

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import entities as E
from app.arcade.games.blockcraft import gui as G
from app.arcade.games.blockcraft import items as I
from app.arcade.games.blockcraft.entities import Mob
from app.arcade.games.blockcraft.villages import JOB_OF_STATION, JOBS, REACH, STATION, STYLE_NAMES

DAY = 1200.0  # seconds of a whole day (play.DAY_SECONDS)
LEVEL_XP = (0, 10, 30, 70, 150)  # experience a settler needs for each level
LEVEL_NAMES = ("Novice", "Apprentice", "Journeyman", "Expert", "Master")
FOOD_FOR_CHILD = 12
NO_TRADE = -30  # standing at or under which no one in the village trades with a player
HATED = -50  # ... and the guards attack on sight
DMG_MAX = (1 << 62) - 1
_C = B.GEM  # (emeralds: items.RENAMED turns an older save's Brass Marks into them)
# a trade's offers: (level, wanted, how many, second wanted, how many, given, how many, what it is, stock, xp);
# "what it is": a damage number, or a word: "book" (a rune book), "map_v" / "map_r" (a map to a village / a ruin),
# an enchant ("keen2" ...) or a potion ("p:kind:level:longer")
TRADES = {
    "farmer": [(1, B.WHEAT_ITEM, 20, 0, 0, _C, 1, 0, 12, 2), (1, _C, 1, 0, 0, B.BREAD, 4, 0, 12, 1),
               (1, B.BERRIES, 16, 0, 0, _C, 1, 0, 12, 2), (2, B.PUMPKIN, 6, 0, 0, _C, 1, 0, 10, 5),
               (2, _C, 1, 0, 0, B.APPLE, 4, 0, 12, 5), (3, B.SUGAR_CANE, 12, 0, 0, _C, 1, 0, 10, 10),
               (3, _C, 3, 0, 0, B.HAY, 2, 0, 8, 10), (4, _C, 4, 0, 0, B.HONEY_BOTTLE, 2, 0, 6, 15),
               (5, _C, 6, B.IRON_INGOT, 1, B.HOE0 + 2, 1, "swift3", 3, 25)],
    "fisher": [(1, B.FISH, 8, 0, 0, _C, 1, 0, 12, 2), (1, _C, 1, 0, 0, B.COOKED_FISH, 5, 0, 12, 1),
               (1, B.STRING, 16, 0, 0, _C, 1, 0, 12, 2), (2, _C, 3, 0, 0, B.FISHING_ROD, 1, 0, 4, 5),
               (2, B.REEF_FISH, 4, 0, 0, _C, 1, 0, 10, 5), (3, _C, 2, B.OAK_PLANKS, 5, B.BOAT0, 1, 0, 4, 10),
               (4, _C, 9, 0, 0, B.FISHING_ROD, 1, "rod", 3, 15),
               (5, _C, 5, B.GLASS_BOTTLE, 1, B.POTION, 1, "p:water_breathing:1:1", 4, 25)],
    "smith": [(1, B.COAL, 15, 0, 0, _C, 1, 0, 12, 2), (1, B.IRON_INGOT, 4, 0, 0, _C, 1, 0, 12, 2),
              (2, _C, 5, 0, 0, B.tool_id(2, 0), 1, 0, 3, 5), (2, _C, 7, 0, 0, B.ARMOR0 + 1, 1, 0, 3, 5),
              (3, B.DIAMOND, 1, 0, 0, _C, 3, 0, 8, 10), (3, _C, 4, 0, 0, B.SHIELD, 1, 0, 3, 10),
              (4, _C, 12, 0, 0, B.tool_id(2, 3), 1, "keen2", 3, 15),
              (5, _C, 22, B.DIAMOND, 1, B.tool_id(4, 0), 1, "swift3", 2, 25)],
    "mason": [(1, B.STONE, 20, 0, 0, _C, 1, 0, 12, 2), (1, B.CLAY, 10, 0, 0, _C, 1, 0, 12, 2),
              (2, _C, 1, 0, 0, B.STONE_BRICKS, 8, 0, 12, 5), (2, _C, 1, 0, 0, B.BRICKS, 8, 0, 12, 5),
              (3, B.GRANITE, 12, 0, 0, _C, 1, 0, 10, 10), (3, _C, 1, 0, 0, B.SLATE, 6, 0, 12, 10),
              (4, _C, 2, 0, 0, B.TERRACOTTA, 8, 0, 12, 15), (5, _C, 4, 0, 0, B.GLOWSTONE, 4, 0, 6, 25)],
    "scholar": [(1, B.INK, 3, 0, 0, _C, 1, 0, 12, 2), (1, _C, 1, 0, 0, B.GLASS_BOTTLE, 3, 0, 12, 1),
                (2, _C, 6, B.RUNE_DUST, 1, B.RUNE_BOOK, 1, "book", 3, 5), (2, _C, 3, 0, 0, B.BOOKSHELF, 1, 0, 6, 5),
                (3, B.GLOW_INK, 2, 0, 0, _C, 1, 0, 10, 10),
                (3, _C, 9, B.RUNE_DUST, 1, B.RUNE_BOOK, 1, "book", 3, 10),
                (4, _C, 4, 0, 0, B.RUNE_DUST, 2, 0, 6, 15),
                (5, _C, 14, B.RUNE_DUST, 1, B.RUNE_BOOK, 1, "book", 2, 25)],
    "herder": [(1, B.WOOL, 12, 0, 0, _C, 1, 0, 12, 2), (1, B.LEATHER, 6, 0, 0, _C, 1, 0, 12, 2),
               (2, _C, 2, 0, 0, B.LEAD, 1, 0, 6, 5), (2, _C, 3, 0, 0, B.BED, 1, 0, 4, 5),
               (3, B.MUTTON, 10, 0, 0, _C, 1, 0, 10, 10), (3, _C, 5, 0, 0, B.SADDLE, 1, 0, 3, 10),
               (4, _C, 2, 0, 0, B.WOOL + 11, 8, 0, 8, 15),
               (5, _C, 8, B.LEATHER, 4, B.ARMOR0 + 2, 1, "ward2", 2, 25)],
    "brewer": [(1, B.BERRIES, 10, 0, 0, _C, 1, 0, 12, 2), (1, _C, 1, 0, 0, B.GLASS_BOTTLE, 3, 0, 12, 1),
               (2, B.SPORE, 6, 0, 0, _C, 1, 0, 10, 5), (2, _C, 2, 0, 0, B.POTION, 1, "p:healing:1:0", 6, 5),
               (2, _C, 2, 0, 0, B.DEEPWART, 4, 0, 8, 5), (2, B.SPIDER_EYE, 6, 0, 0, _C, 1, 0, 10, 5),
               (3, _C, 1, 0, 0, B.EMBER_DUST, 2, 0, 10, 10), (3, _C, 3, 0, 0, B.POTION, 1, "p:speed:1:1", 4, 10),
               (4, _C, 4, 0, 0, B.SPLASH_POTION, 1, "p:healing:2:0", 4, 15),
               (5, _C, 6, 0, 0, B.POTION, 1, "p:stoneskin:1:1", 3, 25),
               (5, _C, 6, 0, 0, B.POTION, 1, "p:lodestar:1:1", 3, 25)],
    "cartographer": [(1, B.SUGAR_CANE, 18, 0, 0, _C, 1, 0, 12, 2), (1, _C, 2, 0, 0, B.MAP, 1, 0, 6, 1),
                     (2, _C, 5, B.COMPASS, 1, B.MAP, 1, "map_v", 3, 5), (3, _C, 3, 0, 0, B.COMPASS, 1, 0, 6, 10),
                     (3, _C, 7, B.COMPASS, 1, B.MAP, 1, "map_r", 3, 10), (4, B.GLASS, 8, 0, 0, _C, 1, 0, 10, 15),
                     (5, _C, 10, 0, 0, B.SEEKER, 1, 0, 2, 25)],
    "fletcher": [(1, B.STICK, 32, 0, 0, _C, 1, 0, 12, 2), (1, _C, 1, 0, 0, B.ARROW, 16, 0, 12, 1),
                 (2, B.FLINT, 20, 0, 0, _C, 1, 0, 12, 5), (2, _C, 2, 0, 0, B.BOW, 1, 0, 4, 5),
                 (3, B.STRING, 14, 0, 0, _C, 1, 0, 10, 10), (3, _C, 1, B.GRAVEL, 10, B.FLINT, 10, 0, 8, 10),
                 (4, B.FEATHER, 24, 0, 0, _C, 1, 0, 10, 15), (4, _C, 7, 0, 0, B.BOW, 1, "draw2", 3, 15),
                 (5, _C, 12, 0, 0, B.BOW, 1, "draw3", 2, 25)],
    "butcher": [(1, B.CHICKEN, 14, 0, 0, _C, 1, 0, 12, 2), (1, B.PORK, 7, 0, 0, _C, 1, 0, 12, 2),
                (1, _C, 1, 0, 0, B.COOKED_PORK, 5, 0, 12, 1), (2, B.COAL, 15, 0, 0, _C, 1, 0, 12, 5),
                (2, _C, 1, 0, 0, B.COOKED_CHICKEN, 8, 0, 12, 5), (3, B.BEEF, 10, 0, 0, _C, 1, 0, 10, 10),
                (4, B.RAW_RABBIT, 6, 0, 0, _C, 1, 0, 10, 15), (4, _C, 1, 0, 0, B.STEAK, 5, 0, 12, 15),
                (5, _C, 2, 0, 0, B.COOKED_VENISON, 6, 0, 8, 25)],
    "tanner": [(1, B.LEATHER, 6, 0, 0, _C, 1, 0, 12, 2), (1, _C, 2, 0, 0, B.LEAD, 1, 0, 6, 1),
               (2, B.RABBIT_HIDE, 9, 0, 0, _C, 1, 0, 12, 5), (2, _C, 5, 0, 0, B.BARDING0, 1, 0, 3, 5),
               (3, B.PELT, 4, 0, 0, _C, 1, 0, 10, 10), (3, _C, 6, 0, 0, B.SADDLE, 1, 0, 3, 10),
               (4, B.SCUTE, 4, 0, 0, _C, 1, 0, 10, 15), (4, _C, 3, B.STRING, 4, B.LEAD, 3, 0, 6, 15),
               (5, _C, 12, 0, 0, B.NAME_TAG, 1, 0, 3, 25)],
    "toolwright": [(1, B.COAL, 15, 0, 0, _C, 1, 0, 12, 2), (1, _C, 1, 0, 0, B.tool_id(1, 1), 1, 0, 6, 1),
                   (2, B.IRON_INGOT, 4, 0, 0, _C, 1, 0, 12, 5), (2, _C, 3, 0, 0, B.SHEARS, 1, 0, 4, 5),
                   (3, B.FLINT, 30, 0, 0, _C, 1, 0, 10, 10), (3, _C, 4, 0, 0, B.tool_id(2, 0), 1, 0, 3, 10),
                   (4, B.DIAMOND, 1, 0, 0, _C, 2, 0, 8, 15), (4, _C, 6, 0, 0, B.tool_id(2, 1), 1, "swift3", 3, 15),
                   (5, _C, 18, B.DIAMOND, 1, B.tool_id(4, 2), 1, "lasting3", 2, 25)],
    "bladesmith": [(1, B.COAL, 15, 0, 0, _C, 1, 0, 12, 2), (1, _C, 3, 0, 0, B.tool_id(2, 1), 1, 0, 3, 1),
                   (2, B.IRON_INGOT, 4, 0, 0, _C, 1, 0, 12, 5), (2, _C, 2, 0, 0, B.tool_id(2, 3), 1, 0, 3, 5),
                   (3, B.FLINT, 24, 0, 0, _C, 1, 0, 10, 10), (3, _C, 8, 0, 0, B.tool_id(2, 3), 1, "keen2", 3, 10),
                   (4, B.DIAMOND, 1, 0, 0, _C, 2, 0, 8, 15), (4, _C, 10, 0, 0, B.tool_id(2, 1), 1, "keen2", 3, 15),
                   (5, _C, 20, B.DIAMOND, 1, B.tool_id(4, 3), 1, "keen3", 2, 25)],
}
WANDERER = [(_C, 2, B.COCONUT, 2), (_C, 3, B.PEARL, 1), (_C, 2, B.CRYSTAL_SHARD, 2), (_C, 1, B.ORCHID, 2),
            (_C, 1, B.EDELWEISS, 2), (_C, 1, B.LUPINE, 2), (_C, 2, B.BAMBOO, 4), (_C, 2, B.CACTUS, 2),
            (_C, 3, B.REEF_FISH, 2), (_C, 4, B.SCUTE, 1), (_C, 3, B.GLOW_INK, 2), (_C, 2, B.HONEYCOMB, 2),
            (_C, 5, B.SKY_SHARD, 1), (_C, 1, B.OAK_SAPLING, 2), (_C, 2, B.BERRY_BUSH, 2), (_C, 4, B.HORN, 1),
            (_C, 6, B.NAME_TAG, 1)]
WANDERER_BUYS = [(B.HAY, 1, _C, 1), (B.WATER_BOTTLE, 1, _C, 1), (B.PELT, 2, _C, 1), (B.BREAD, 6, _C, 1),
                 (B.SPIDER_EYE, 4, _C, 1), (B.FEATHER, 12, _C, 1)]  # (the wanderer buys too: two of these)
_IRON = B.TOOL0 + 8  # (the iron pick; then the axe, the spade, the sword)
CHEST_LOOT = {  # what each kind of village building keeps in its chest: (thing, least, most, chance, what it is)
    "house": [(B.BREAD, 1, 4, .7, 0), (B.APPLE, 1, 3, .5, 0), (B.WHEAT_ITEM, 2, 8, .35, 0), (B.COAL, 1, 4, .4, 0),
              (B.TORCH, 2, 6, .4, 0), (B.WOOL, 1, 3, .3, 0), (_C, 1, 3, .5, 0), (B.STRING, 1, 3, .2, 0)],
    "farmer": [(B.WHEAT_SEEDS, 3, 9, .8, 0), (B.WHEAT_ITEM, 3, 10, .7, 0), (B.PUMPKIN, 1, 2, .4, 0),
               (B.BREAD, 1, 3, .5, 0), (B.HOE0 + 2, 1, 1, .15, 0), (B.BONE, 1, 3, .3, 0), (_C, 1, 2, .3, 0)],
    "fisher": [(B.FISH, 2, 6, .8, 0), (B.COOKED_FISH, 1, 3, .4, 0), (B.STRING, 1, 4, .5, 0),
               (B.FISHING_ROD, 1, 1, .25, 0), (B.PEARL, 1, 1, .1, 0), (_C, 1, 2, .4, 0)],
    "smith": [(B.IRON_INGOT, 1, 5, .8, 0), (B.COAL, 2, 6, .7, 0), (B.GOLD_INGOT, 1, 2, .3, 0), (_IRON, 1, 1, .2, 0),
              (_IRON + 3, 1, 1, .15, "keen2"), (B.ARMOR0 + 1, 1, 1, .12, 0), (B.DIAMOND, 1, 1, .08, 0)],
    "mason": [(B.CLAY, 2, 6, .7, 0), (B.BRICKS, 2, 8, .5, 0), (B.STONE_BRICKS, 4, 12, .5, 0), (B.GRANITE, 2, 8, .3, 0),
              (B.TERRACOTTA, 2, 6, .3, 0), (B.SLATE, 2, 6, .3, 0), (_C, 1, 2, .3, 0)],
    "scholar": [(B.INK, 1, 4, .6, 0), (B.RUNE_BOOK, 1, 1, .45, "book"), (B.RUNE_DUST, 1, 4, .5, 0),
                (B.GLOW_INK, 1, 2, .3, 0), (B.BOOKSHELF, 1, 1, .2, 0), (_C, 1, 3, .4, 0)],
    "herder": [(B.WOOL, 2, 8, .8, 0), (B.SHEARS, 1, 1, .3, 0), (B.MUTTON, 1, 4, .5, 0), (B.LEATHER, 1, 3, .4, 0),
               (B.HAY, 1, 2, .3, 0), (B.SADDLE, 1, 1, .08, 0)],
    "brewer": [(B.GLASS_BOTTLE, 2, 6, .8, 0), (B.POTION, 1, 1, .5, "p:healing:1:0"), (B.SUGAR_CANE, 1, 4, .4, 0),
               (B.EMBER_DUST, 1, 3, .3, 0), (B.SPLASH_POTION, 1, 1, .2, "p:speed:1:0"), (B.GLOWSTONE, 1, 3, .3, 0),
               (B.DEEPWART, 1, 4, .4, 0)],
    "cartographer": [(B.MAP, 1, 1, .5, "map_v"), (B.COMPASS, 1, 1, .4, 0), (B.INK, 1, 3, .4, 0), (B.GLASS, 1, 3, .3, 0),
                     (_C, 1, 3, .4, 0)],
    "ruin": [(_C, 2, 8, .8, 0), (B.RUNE_BOOK, 1, 1, .5, "book"), (B.GOLD_INGOT, 1, 4, .5, 0), (B.IRON_INGOT, 1, 5, .5, 0),
             (B.BONE, 1, 4, .5, 0), (B.POTION, 1, 1, .3, "p:stoneskin:1:0"), (B.DIAMOND, 1, 2, .12, 0),
             (B.MAP, 1, 1, .3, "map_v"), (B.NAME_TAG, 1, 1, .3, 0), (B.GOLDEN_APPLE, 1, 1, .2, 0),
             (B.BARDING0 + 1, 1, 1, .15, 0)],
    "fletcher": [(B.ARROW, 4, 12, .8, 0), (B.FLINT, 2, 6, .6, 0), (B.FEATHER, 2, 6, .5, 0), (B.STICK, 3, 8, .5, 0),
                 (B.BOW, 1, 1, .2, 0), (_C, 1, 2, .3, 0)],
    "butcher": [(B.PORK, 1, 4, .6, 0), (B.BEEF, 1, 4, .5, 0), (B.CHICKEN, 1, 3, .5, 0), (B.COAL, 1, 4, .5, 0),
                (B.COOKED_PORK, 1, 3, .4, 0), (_C, 1, 2, .3, 0)],
    "tanner": [(B.LEATHER, 1, 5, .8, 0), (B.RABBIT_HIDE, 1, 4, .5, 0), (B.PELT, 1, 2, .4, 0), (B.STRING, 1, 4, .4, 0),
               (B.SADDLE, 1, 1, .1, 0), (B.NAME_TAG, 1, 1, .1, 0), (_C, 1, 2, .3, 0)],
    "toolwright": [(B.IRON_INGOT, 1, 4, .7, 0), (B.COAL, 2, 6, .6, 0), (_IRON, 1, 1, .2, 0), (_IRON + 2, 1, 1, .2, 0),
                   (B.SHEARS, 1, 1, .2, 0), (B.FLINT, 2, 5, .4, 0)],
    "bladesmith": [(B.IRON_INGOT, 1, 4, .7, 0), (B.COAL, 2, 6, .6, 0), (_IRON + 3, 1, 1, .25, 0), (_IRON + 1, 1, 1, .2, 0),
                   (B.DIAMOND, 1, 1, .06, 0), (B.GOLD_INGOT, 1, 2, .3, 0)],
}
OLD_JOBS = {"Farmer": "farmer", "Smith": "smith", "Fisher": "fisher", "Shepherd": "herder"}  # (the hamlets')
JOB_TITLE = {"farmer": "Farmer", "fisher": "Fisher", "smith": "Smith", "mason": "Mason", "scholar": "Scholar",
             "herder": "Herder", "brewer": "Brewer", "cartographer": "Cartographer", "": "Villager",
             "wanderer": "Wandering Trader", "fletcher": "Fletcher", "butcher": "Butcher", "tanner": "Tanner",
             "toolwright": "Toolwright", "bladesmith": "Bladesmith", "nitwit": "Daydreamer"}
_SYL1 = ("Bran", "El", "Tam", "Mor", "Ash", "Wil", "Cor", "Fen", "Hal", "Ry", "Os", "Lin", "Dar", "Ise", "Gwen", "Pell")
_SYL2 = ("ric", "wen", "a", "o", "den", "ley", "mar", "is", "ton", "wyn", "eth", "ow", "an", "ett", "ine", "ock")
_SIDES = ((1, 0), (0, 1), (-1, 0), (0, -1))  # (villages.py: the arms of the roads)
ROW_H = 18  # a row of the trade screen
ROWS = 9  # ... and how many show at once (the wheel scrolls through more)


def standing_word(s: int) -> str:
    return ("Hated" if s <= HATED else "Distrusted" if s <= -20 else "Stranger" if s < 10 else "Known" if s < 30 else
            "Friendly" if s < 60 else "Honoured")


def level_of(xp: int) -> int:
    return sum(1 for t in LEVEL_XP if xp >= t)


def skin_code(style: str, job: str, nitwit: bool = False) -> int:
    """The look of a settler (1..80: the first eight trades, the jobless and the wanderer; 81..128: the five later
    trades and the daydreamer)."""
    s = STYLE_NAMES.index(style) if style in STYLE_NAMES else 0
    if nitwit:
        return 81 + s * 6 + 5
    if job in JOBS:
        j = JOBS.index(job)
        return 1 + s * 10 + j if j < 8 else 81 + s * 6 + (j - 8)
    return 1 + s * 10 + (9 if job == "wanderer" else 8)


# --- the painted skins: a tunic for each trade, a hat and a face for each way of building ----------------------------

def _skins() -> None:
    T = E._box_tex
    tunics = {"farmer": ((150, 112, 60), (96, 70, 40)), "fisher": ((78, 104, 138), (226, 196, 90)),
              "smith": ((70, 64, 62), (120, 84, 50)), "mason": ((128, 126, 120), (82, 80, 78)),
              "scholar": ((96, 62, 140), (230, 210, 120)), "herder": ((84, 120, 60), (150, 120, 80)),
              "brewer": ((128, 44, 52), (210, 200, 180)), "cartographer": ((40, 116, 118), (224, 210, 170)),
              "": ((176, 150, 116), (140, 116, 88)), "wanderer": ((34, 52, 108), (200, 160, 60)),
              "fletcher": ((96, 124, 70), (232, 232, 222)), "butcher": ((206, 204, 198), (168, 44, 44)),
              "tanner": ((124, 84, 52), (72, 48, 30)), "toolwright": ((92, 92, 104), (206, 166, 64)),
              "bladesmith": ((52, 52, 58), (186, 44, 44)), "nitwit": ((62, 146, 62), (232, 204, 84))}
    faces = {"plains": (214, 170, 128), "desert": (172, 122, 84), "taiga": (222, 182, 150),
             "savanna": (150, 102, 70), "snow": (234, 200, 176), "jungle": (138, 94, 62),
             "mountain": (204, 156, 120), "coast": (196, 150, 110)}
    # each way of building's headwear: (size px, offset from the neck px, colour)
    hats = {"plains": [((12, 1, 12), (0, 8.5, 0), (222, 192, 96)), ((6, 3, 6), (0, 10.5, 0), (222, 192, 96))],
            "desert": [((9, 3, 9), (0, 7.5, 0), (236, 230, 214)), ((8, 5, 1), (0, 3.5, -4.5), (236, 230, 214))],
            "taiga": [((9, 4, 9), (0, 7.5, 0), (110, 78, 50)), ((10, 1, 10), (0, 5.5, 0), (90, 62, 40))],
            "savanna": [((13, 1, 13), (0, 8.5, 0), (206, 160, 80)), ((6, 2, 6), (0, 10.0, 0), (180, 70, 40))],
            "snow": [((9, 9, 9), (0, 4.5, -0.4), (238, 238, 232)), ((10, 1, 10), (0, 0.5, 0), (238, 238, 232))],
            "jungle": [((12, 1, 12), (0, 8.5, 0), (70, 140, 50)), ((4, 2, 4), (0, 10.0, 0), (60, 120, 44))],
            "mountain": [((9, 3, 9), (0, 7.5, 0), (176, 52, 44)), ((2, 2, 2), (0, 10.0, 0), (236, 236, 230))],
            "coast": [((9, 2, 9), (0, 8.0, 0), (36, 50, 96)), ((9, 1, 3), (0, 7.0, 5.0), (30, 30, 34))]}
    hair = {"plains": (92, 60, 32), "desert": (38, 30, 24), "taiga": (156, 104, 52), "savanna": (30, 24, 20),
            "snow": (214, 204, 182), "jungle": (26, 20, 16), "mountain": (112, 70, 40), "coast": (128, 84, 44)}
    pants = T((70, 72, 94), 76)
    heads = {}
    for k, (st, tone) in enumerate(faces.items()):
        head = T(tone, 72 + k * 7, E._head_front(tone, seed=71 + k, mouth=(140, 84, 66)))
        locks = E._face_tex(hair[st], 90 + k)
        head[2] = locks  # (the top, the back and the upper sides: hair)
        head[5] = locks
        head[0, :3] = head[1, :3] = locks[:3]
        head[4, 0] = locks[0]
        if st in ("taiga", "mountain", "snow"):  # a beard in the cold
            head[4, 5:8, 1:7] = (110, 80, 56) if st != "snow" else (220, 220, 214)
        heads[st] = (head, E._face_tex(tone, 77 + k))
    bodies = {}
    for k, (job, (main, trim)) in enumerate(tunics.items()):
        body = T(main, 120 + k * 5, patches=tuple(int(c * 0.86) for c in main))
        body[4, 3:8, 2:6] = trim  # an apron, a sash or a clasp in front
        body[:, 6:8, :] = np.asarray(trim, np.float32) * 0.8  # a belt
        bodies[job] = (body, T(main, 160 + k * 3))
    hat_tex = {st: [T(c, 200 + k * 3 + i) for i, (_s, _o, c) in enumerate(parts)]
               for k, (st, parts) in enumerate(hats.items())}
    pack = T((120, 86, 50), 230)
    for st in STYLE_NAMES:
        head, hand = heads[st]
        for job in (*JOBS, "", "wanderer", "nitwit"):
            body, sleeve = bodies[job]
            arm = sleeve.copy()
            arm[:, 6:8] = hand[6:8]
            model = [((8, 12, 4), (0, 12, 0), (0, 6, 0), None, body),
                     ((8, 8, 8), (0, 24, 0), (0, 4, 0), "head", head)]
            for (size, off, _c), tex in zip(hats[st], hat_tex[st], strict=True):
                model.append((size, (0, 24, 0), off, "head", tex))
            model += [((4, 12, 4), (-6, 22, 0), (0, -5, 0), "b", arm), ((4, 12, 4), (6, 22, 0), (0, -5, 0), "a", arm),
                      ((4, 12, 4), (-2, 12, 0), (0, -6, 0), "a", pants),
                      ((4, 12, 4), (2, 12, 0), (0, -6, 0), "b", pants)]
            if job == "wanderer":  # a pack on the back
                model.append(((7, 9, 4), (0, 12, 0), (0, 7, -4.0), None, pack))
            E.MODELS[f"settler~{skin_code(st, '' if job == 'nitwit' else job, job == 'nitwit')}"] = model


_skins()


# --- a settler's offers ------------------------------------------------------------------------------------------------

def _gift(word, rng: np.random.Generator, level: int) -> int:  # noqa: ANN001 - an int or a word
    """The damage number of what an offer gives (a word: made now, once, for this settler)."""
    from app.arcade.games.blockcraft.brewing import potion
    from app.arcade.games.blockcraft.enchants import E as EN
    from app.arcade.games.blockcraft.enchants import random_book

    if not isinstance(word, str):
        return int(word)
    if word == "book":
        return int(random_book(rng, 2 + level * 2)[2])
    if word.startswith("p:"):
        _p, kind, lv, long = word.split(":")
        return potion(kind, int(lv), bool(int(long)))
    named = {"rod": ("luckyline", 2), "keen2": ("keen", 2), "swift3": ("swift", 3), "ward2": ("ward", 2),
             "keen3": ("keen", 3), "draw2": ("draw", 2), "draw3": ("draw", 3), "lasting3": ("lasting", 3)}
    if word in named:
        e, lv = named[word]
        return B.with_enchants(0, [(EN[e], lv)])
    return -1 if word == "map_v" else -2 if word == "map_r" else 0


def make_offers(job: str, rng: np.random.Generator) -> list:
    """[wanted, n, wanted 2, n2, given, k, its damage, level, stock, left, demand, xp] for each offer of a trade."""
    return [[w1, n1, w2, n2, give, k, _gift(what, rng, lv), lv, stock, stock, 0, xp]
            for lv, w1, n1, w2, n2, give, k, what, stock, xp in TRADES.get(job, [])]


def wanderer_offers(rng: np.random.Generator) -> list:
    """Six things from far away to buy, and two things the wanderer buys."""
    picks = sorted(int(i) for i in rng.choice(len(WANDERER), 6, replace=False))
    buys = sorted(int(i) for i in rng.choice(len(WANDERER_BUYS), 2, replace=False))
    return [[w, n, 0, 0, g, k, 0, 1, 4, 4, 0, 0] for w, n, g, k in (WANDERER[i] for i in picks)] + \
        [[w, n, 0, 0, g, k, 0, 1, 6, 6, 0, 0] for w, n, g, k in (WANDERER_BUYS[i] for i in buys)]


def map_damage(kind: int, x: int, z: int) -> int:
    """A map that leads somewhere: kind 1 a village, 2 a ruin, at (x, z)."""
    return (kind & 3) | (((int(x) + (1 << 22)) & 0x7FFFFF) << 2) | (((int(z) + (1 << 22)) & 0x7FFFFF) << 25)


def map_target(damage: int) -> tuple[int, int, int] | None:
    """(kind, x, z) of a map that leads somewhere, else None."""
    d = int(damage) & ((1 << 48) - 1)
    if not d & 3:
        return None
    return d & 3, ((d >> 2) & 0x7FFFFF) - (1 << 22), ((d >> 25) & 0x7FFFFF) - (1 << 22)


def _map_name(item: int, damage: int) -> str | None:
    if item == B.MAP and damage:
        t = map_target(damage)
        if t is not None:
            return "Map to a Village" if t[0] == 1 else "Map to a Ruin"
    return None


B.NAME_HOOKS.append(_map_name)


def clean_person(p) -> dict | None:  # noqa: ANN001 - whatever a save holds
    """A settler as saved, every field checked (None: not one)."""
    try:
        if not isinstance(p, dict):
            return None
        job = p.get("job", "")
        if job not in JOBS and job != "":
            return None
        tr = []
        for o in list(p.get("tr", []))[:12]:
            o = [int(v) for v in list(o)[:12]]
            if len(o) != 12 or not all(v in B.NAMES or v == 0 for v in (o[0], o[2], o[4])) or not o[0] or not o[4]:
                return None
            o[0], o[2], o[4] = (I.RENAMED.get(v, v) for v in (o[0], o[2], o[4]))
            o[1], o[3], o[5] = max(1, min(o[1], 64)), max(0, min(o[3], 64)), max(1, min(o[5], 64))
            o[6] = max(-2, min(o[6], DMG_MAX))
            o[7], o[8] = max(1, min(o[7], 5)), max(1, min(o[8], 64))
            o[9], o[10], o[11] = max(0, min(o[9], o[8])), max(0, min(o[10], 20)), max(0, min(o[11], 100))
            tr.append(o)
        return {"id": int(p["id"]) & 0x7FFFFFFF, "n": str(p.get("n", "Settler"))[:16], "job": job,
                "xp": max(0, min(int(p.get("xp", 0)), 10 ** 6)), "bed": max(-1, min(int(p.get("bed", -1)), 999)),
                "sta": max(-1, min(int(p.get("sta", -1)), 999)), "kid": max(0.0, min(float(p.get("kid", 0)), 600.0)),
                "rs": max(-1e9, min(float(p.get("rs", 0.0)), 1e12)), "sk": max(0, min(int(p.get("sk", 0)), 255)),
                "tr": tr, "nw": 1 if p.get("nw") and job == "" else 0}
    except (TypeError, ValueError, KeyError, OverflowError):
        return None


def clean_wanderer(p) -> dict | None:  # noqa: ANN001 - whatever a save holds
    """The wandering trader as saved (None: not one)."""
    if not isinstance(p, dict) or p.get("job") != "wanderer":
        return None
    q = clean_person({**p, "job": ""})
    if q is None:
        return None
    q["job"], q["nw"], q["bed"], q["sta"], q["kid"] = "wanderer", 0, -1, -1, 0.0
    return q


def _clean_stations(xs) -> list:  # noqa: ANN001 - whatever a save holds
    """The work blocks players set down in a village: [x, y, z, trade, x and z to stand at]."""
    out = []
    for s in list(xs)[:64] if isinstance(xs, list) else ():
        if isinstance(s, list) and len(s) == 6 and s[3] in STATION and \
                all(type(v) is int and abs(v) < 1 << 26 for v in (*s[:3], *s[4:])):
            out.append([s[0], s[1], s[2], s[3], s[4], s[5]])
    return out


class SettlerMixin:
    """See the module docstring."""

    trade_with = None

    def _reset_settlers(self) -> None:
        self.trade_with = None  # the settler whose offers are open (the host, or a game alone)
        self.trade_view: dict | None = None  # (a joined player) what the host says the open offers are
        self.trade_note = ""  # why the last trade did not happen
        self.vstate: dict = {}  # village id (text) -> {"p": people, "st": standing by name, "food": n, ...}
        self.villages_alive: set = set()
        self.alarm_until = -1.0  # the bell was rung: everyone indoors until then (world time)
        self._vsites: dict = {}

    # --- keeping the villages ----------------------------------------------------------------------------------------

    def _store_more(self, r: dict) -> None:
        super()._store_more(r)
        if self.dim != "over":
            return
        for m in self.mobs:
            p = getattr(m, "person", None)
            if p is not None:
                p["kid"] = round(m.baby, 1) if m.baby > 0 else 0
        r["villages"] = {sid: {"p": [q for q in v["p"] if q["job"] != "wanderer"], "st": v["st"], "food": v["food"],
                               "made": 1, "pen": v.get("pen", 0), "xs": v.get("xs", [])}
                         for sid, v in self.vstate.items()}
        self._store_wanderer(r)

    def _load_more(self, r: dict) -> None:
        super()._load_more(r)
        data = r.get("villages")
        if not isinstance(data, dict) or self.dim != "over":
            return
        out = {}
        for sid, v in list(data.items())[:400]:
            if not isinstance(sid, str) or not isinstance(v, dict):
                continue
            people = [q for q in (clean_person(p) for p in list(v.get("p", []))[:64]) if q is not None]
            st = v.get("st")
            stand = {str(k)[:24]: max(-100, min(int(s), 100)) for k, s in list(st.items())[:32]
                     if isinstance(s, (int, float)) and math.isfinite(s)} if isinstance(st, dict) else {}
            food = v.get("food", 0)
            food = max(0, min(int(food), 999)) if isinstance(food, (int, float)) and math.isfinite(food) else 0
            out[sid] = {"p": people, "st": stand, "food": food, "made": 1, "pen": 1 if v.get("pen") else 0,
                        "xs": _clean_stations(v.get("xs"))}
        self.vstate = out
        self._load_wanderer(r)

    # --- who stands where ------------------------------------------------------------------------------------------

    def who(self) -> str:
        """The name of the player in hand (online: the one the host acts for)."""
        a = getattr(self, "_actor", None)
        if a is not None:
            return a.name
        return self.my_name() if hasattr(self, "my_name") else "Player"

    def standing(self, sid: int, name: str | None = None) -> int:
        v = self.vstate.get(str(sid))
        return int(v["st"].get(name or self.who(), 0)) if v else 0

    def stand_change(self, sid: int, by: int, name: str | None = None) -> None:
        v = self._village_state(sid)
        key = name or self.who()
        v["st"][key] = max(-100, min(100, int(v["st"].get(key, 0)) + by))

    def _village_state(self, sid: int) -> dict:
        return self.vstate.setdefault(str(sid), {"p": [], "st": {}, "food": 6, "made": 0, "pen": 0, "xs": []})

    # --- people come and go ----------------------------------------------------------------------------------------

    def _settle_hamlets(self) -> None:
        if getattr(self.world.gen, "version", 0) >= 3:
            if self.dim == "over":
                self._settle_villages()
            return
        super()._settle_hamlets()
        for m in self.mobs:  # (the old hamlets' people trade as the villages' do)
            if m.kind == "settler" and getattr(m, "person", None) is None and m.job in OLD_JOBS:
                self._adopt(m)

    def _adopt(self, m: Mob) -> None:
        sid = m.home[3] if m.home else 0
        v = self._village_state(sid)
        job = OLD_JOBS[m.job]
        p = next((q for q in v["p"] if q["job"] == job), None)
        if p is None:
            p = self._new_person(np.random.default_rng([sid & 0xFFFFFFFF, JOBS.index(job), 5]), job, -1, -1, 0.0)
            v["p"].append(p)
        m.person, m.village = p, sid
        m.skin = p["sk"] = skin_code("plains", job)

    def _players_at(self) -> list:
        """Where every player in this realm stands (online: the host's and the joined players')."""
        out = []
        for a in (self._cast() if hasattr(self, "_cast") else [None]):
            b = self._body(a) if hasattr(self, "_body") else self.player
            if b is not None:
                out.append((b.x, b.z))
        return out or [(self.player.x, self.player.z)]

    def _settle_villages(self) -> None:
        w = self.world
        here = self._players_at()
        for px, pz in here:
            for site in w.gen.hamlets_ready(px - 80, pz - 80, px + 80, pz + 80):  # (the rest are planned meanwhile)
                sid = site["id"]
                self._vsites[sid] = site
                if sid in self.villages_alive or (site["x"] >> 4, site["z"] >> 4) not in w.chunks:
                    continue
                self.villages_alive.add(sid)
                self._people_arrive(site)
        if self.tick_count % 400 == 17 and self.villages_alive:  # villages left far behind fill again on return
            homes = {getattr(m, "village", None) for m in self.mobs}
            near = set()
            for px, pz in here:
                near |= {s["id"] for s in w.gen.hamlets_ready(px - 110, pz - 110, px + 110, pz + 110)}
            self.villages_alive = {i for i in self.villages_alive if i in homes or i in near}

    def _new_person(self, rng: np.random.Generator, job: str, bed: int, sta: int, kid: float,
                    style: str = "plains") -> dict:
        pid = int(rng.integers(1, 1 << 30))
        name = _SYL1[int(rng.integers(0, len(_SYL1)))] + _SYL2[int(rng.integers(0, len(_SYL2)))]
        nw = 1 if job == "" and pid % 7 == 0 else 0  # (now and then one who never takes a trade: a daydreamer)
        return {"id": pid, "n": name, "job": job, "xp": 0, "bed": bed, "sta": sta, "kid": kid, "rs": 0.0,
                "sk": skin_code(style, job, bool(nw)), "tr": make_offers(job, np.random.default_rng(pid)), "nw": nw}

    def _people_arrive(self, site: dict) -> None:
        """Everyone of a village (the first time: who lives there at all), and its guards."""
        sid = site["id"]
        if site["ruined"]:
            return
        v = self._village_state(sid)
        rng = np.random.default_rng([site["seed"], 11])
        if not v.get("made"):
            v["made"] = 1
            for j, st in enumerate(site["stations"]):
                bed = next((i for i, b in enumerate(site["beds"]) if b[3] == st[4]), -1)
                v["p"].append(self._new_person(rng, st[3], bed, j, 0.0, site["style"]))
            for k, b in enumerate(site["buildings"]):
                if b["kind"] != "house":
                    continue
                beds = [i for i, q in enumerate(site["beds"]) if q[3] == k]
                if beds:
                    v["p"].append(self._new_person(rng, "", beds[0], -1, 0.0, site["style"]))
                if len(beds) > 1 and rng.random() < 0.5:
                    v["p"].append(self._new_person(rng, "", beds[1], -1, float(rng.uniform(60, 220)), site["style"]))
        for p in v["p"]:
            self._settler_mob(site, p)
        mx, my, mz = site["meet"]
        for k in range(min(3, 1 + len(site["beds"]) // 6)):  # (on the square, clear of the well and the lamps)
            gx, gz = site["x"] + (3.5, -2.5, 0.5)[k], site["z"] + (0.5, 0.5, -3.5)[k]
            g = Mob("guardian", gx, my, gz, self.rng)
            g.home, g.leash, g.village = (gx, my, gz, sid), 18.0, sid
            self._unbury(g)
            self.mobs.append(g)
        if not v.get("pen"):  # (the animals of the pens: once; then they are the world's)
            v["pen"] = 1
            for x, y, z, kind in site["pens"]:
                if kind in E.MODELS:
                    for _ in range(2):
                        self.mobs.append(Mob(kind, x + float(rng.uniform(-1.5, 1.5)), y,
                                             z + float(rng.uniform(-1, 1)), self.rng))

    def _settler_mob(self, site: dict, p: dict) -> Mob:
        b = self._home_b(site, p)
        pos = site["buildings"][b]["inside"] if b is not None else site["meet"]
        m = Mob("settler", pos[0], pos[1], pos[2], self.rng)
        m.person, m.village, m.job, m.skin = p, site["id"], p["job"], p["sk"]
        m.home, m.leash = (pos[0], pos[1], pos[2], site["id"]), 0.6
        if p["kid"] > 0:
            m.make_baby(p["kid"])
        self.mobs.append(m)
        return m

    @staticmethod
    def _home_b(site: dict, p: dict) -> int | None:
        return site["beds"][p["bed"]][3] if 0 <= p["bed"] < len(site["beds"]) else None

    # --- the day of a settler --------------------------------------------------------------------------------------

    def more_tick(self) -> None:
        super().more_tick()
        if self.dim == "over" and not getattr(self, "joined", False):
            self.settlers_tick()

    def settlers_tick(self) -> None:
        """Each settler thinks every half second (a tenth of them each tick)."""
        t = self.tick_count
        hostiles = None
        talkers: dict = {}
        for m in self.mobs:
            sid = getattr(m, "village", None)
            if sid is None:
                continue
            if m.kind == "guardian":
                if t % 10 == 5:
                    self._guard_watch(m, sid)
                continue
            p = m.person
            if m.dead:
                if not p.get("gone"):
                    p["gone"] = True
                    v = self.vstate.get(str(sid))
                    if v is not None and p in v["p"]:
                        v["p"].remove(p)
                continue
            if (id(m) // 16 + t) % 10:
                continue
            if p["job"] == "wanderer":
                self._wanderer_think(m)
                continue
            site = self._vsites.get(sid)
            if site is None:
                continue
            if hostiles is None:
                hostiles = [(o.x, o.z) for o in self.mobs if o.hostile and not o.dead]
            self._think(m, site, hostiles)
            if not m.asleep and m.baby <= 0 and (getattr(m, "goal", None) or ("",))[0] == "meet":
                talkers.setdefault(sid, []).append(m)
        for sid, ms in talkers.items():  # murmurs, and now and then a child
            for k, a in enumerate(ms):
                for b in ms[k + 1:]:
                    if (a.x - b.x) ** 2 + (a.z - b.z) ** 2 < 9.0:
                        a.target_yaw = math.degrees(math.atan2(-(b.x - a.x), b.z - a.z))
                        b.target_yaw = a.target_yaw + 180.0
                        if self.rng.random() < 0.1:
                            self.sfx.play(f"settler{int(self.rng.integers(0, 4))}", self._near((a.x, a.y, a.z), 16.0))
                        if self.rng.random() < 0.05:
                            self.try_birth(sid, a, b)
        if self.trade_with is not None and (self.trade_with.dead or self.trade_with.gone or
                                            math.dist((self.trade_with.x, self.trade_with.z),
                                                      (self.player.x, self.player.z)) > 8.0):
            if self.overlay == "trade":
                self.close_container()
        if t % 2400 == 1200:
            self._wanderer_maybe()

    def _goal(self, m: Mob, site: dict, hostiles: list) -> tuple:
        """(what, where (x, y, z), the building it is in or None)."""
        p = m.person
        b_home = self._home_b(site, p)
        day = self.awake_hours()
        wet = getattr(self, "weather", "clear") != "clear"
        afraid = self.world_time < self.alarm_until or any((x - m.x) ** 2 + (z - m.z) ** 2 < 144 for x, z in hostiles)
        sta = self._station(site, p) if m.baby <= 0 else None
        working = sta is not None
        if b_home is not None and (afraid or (wet and not working)):
            return ("shelter", site["buildings"][b_home]["inside"], b_home)
        if not day and b_home is not None:
            bx, by, bz, k, ax, az, _tx, _tz = site["beds"][p["bed"]]
            return ("sleep", (ax + 0.5, by, az + 0.5), k)
        old = getattr(m, "goal", None) or ("",)
        if working:
            if old[0] == "meet" and self.world_time < getattr(m, "break_end", 0.0):
                return old
            if old[0] == "work" and self.rng.random() < 0.001:  # a break, to talk at the bell
                m.break_end = self.world_time + 25.0
                return self._meet(site)
            sx, sy, sz, _job, k, fx, fz = sta
            return ("work", (fx + 0.5, sy, fz + 0.5), k)
        if old[0] == "meet" and self.rng.random() > 0.03:
            return old
        return self._meet(site)

    def awake_hours(self) -> bool:
        """From first light to the evening (then home to bed): ``tod`` 0 is sunrise, 0.5 sunset."""
        return self.tod < 0.47 or self.tod > 0.985

    def _meet(self, site: dict) -> tuple:
        mx, my, mz = site["meet"]
        a = float(self.rng.uniform(0, 2 * math.pi))
        r = float(self.rng.uniform(1.5, 3.2))
        return ("meet", (mx + r * math.cos(a), my, mz - 2.0 + r * math.sin(a)), None)

    def _inside_of(self, site: dict, m: Mob) -> int | None:
        for k, b in enumerate(site["buildings"]):
            if b["kind"] not in ("work", "house"):
                continue
            x0, z0, x1, z1 = b["rect"]
            if x0 + 1 <= m.x < x1 and z0 + 1 <= m.z < z1 and m.y >= b["fy"] + 0.5:
                return k
        return None

    def _arm_at(self, site: dict, x: float, z: float):  # noqa: ANN202 - an arm (0-3), "sq" or None
        dx, dz = x - site["x"] - 0.5, z - site["z"] - 0.5
        if dx * dx + dz * dz < 30.0:
            return "sq"
        for a in site["arms"]:
            ax, az = _SIDES[a]
            if dx * ax + dz * az > 3.0 and abs(dx * az - dz * ax) < 5.0:
                return a
        return None

    def _route(self, site: dict, m: Mob, goal: tuple) -> list:
        """The points to walk through to a goal: out of a house by its door to the road, by the square to the road
        of the other house, in at its door."""
        _what, pos, gk = goal
        here = self._inside_of(site, m)
        if here is not None and here == gk:
            return [pos]
        pts = []
        cx, cz, y = site["x"] + 0.5, site["z"] + 0.5, site["y"] + 1.0
        if here is not None:
            b = site["buildings"][here]
            pts += [b["inside"], b["door"], b["road"]]
            arm = b["arm"]
        else:
            arm = self._arm_at(site, m.x, m.z)
        to = site["buildings"][gk]["arm"] if gk is not None else "sq"

        def mouth(a: int) -> tuple:
            return cx + _SIDES[a][0] * 4.5, y, cz + _SIDES[a][1] * 4.5

        def corner(a: int, c: int) -> tuple:  # (round the well, between two roads)
            return cx + (_SIDES[a][0] + _SIDES[c][0]) * 3.0, y, cz + (_SIDES[a][1] + _SIDES[c][1]) * 3.0

        if arm != to or arm is None:
            if isinstance(arm, int):
                pts.append(mouth(arm))
            if isinstance(to, int):
                start = arm if isinstance(arm, int) else min(
                    site["arms"], key=lambda a: (cx + _SIDES[a][0] * 4 - m.x) ** 2 + (cz + _SIDES[a][1] * 4 - m.z) ** 2)
                if start != to:
                    if (start - to) % 4 == 2:
                        mid = (start + 1) % 4
                        pts += [corner(start, mid), corner(mid, to)]
                    else:
                        pts.append(corner(start, to))
                pts.append(mouth(to))
        if gk is not None:
            b = site["buildings"][gk]
            pts += [b["road"], b["door"], b["inside"]]
        pts.append(pos)
        return pts

    def _think(self, m: Mob, site: dict, hostiles: list) -> None:
        p = m.person
        if p["kid"] and m.baby <= 0:  # grown up
            p["kid"] = 0
            self.grown_up(m, site)
        m.claim_t = getattr(m, "claim_t", 0) + 1
        if m.claim_t % 10 == 1 and m.baby <= 0:  # (about every five seconds: is the work block still there?)
            self._keep_station(m, site)
        goal = self._goal(m, site, hostiles)
        old = getattr(m, "goal", None)
        if old is None or old[0] != goal[0] or old[1] != goal[1]:
            m.goal = goal
            m.route = self._route(site, m, goal)
            m.stuck, m.last = 0.0, (m.x, m.z)
            if m.asleep:  # up, and off the bed
                self.wake(m, site)
        if m.asleep:
            return
        route = m.route
        sid = site["id"]
        while route:
            tx, ty, tz = route[0]
            if (tx - m.x) ** 2 + (tz - m.z) ** 2 < (0.5 if len(route) > 1 else 0.3) and abs(ty - m.y) < 1.6:
                route.pop(0)
            else:
                break
        if route:
            tx, ty, tz = route[0]
            m.home, m.leash = (tx, ty, tz, sid), 0.2
            m.moving, m.wander = True, 3.0
            moved = math.hypot(m.x - m.last[0], m.z - m.last[1])
            m.last = (m.x, m.z)
            m.stuck = m.stuck + 0.5 if moved < 0.05 else 0.0
            if m.stuck >= 8.0:  # (held up for good, by a cow in the door or a block set down: on to the next)
                m.x, m.y, m.z = tx, ty, tz
                m.remember()
                route.pop(0)
                m.stuck = 0.0
            return
        what, (gx, gy, gz) = m.goal[0], m.goal[1]
        m.home, m.leash = (gx, gy, gz, sid), 0.6
        m.moving, m.wander = False, 3.0
        m.gaze = 1.8 if what == "work" else 6.0  # (at work: eyes on the work, unless one comes right up)
        if what == "sleep":
            self.lie_down(m, site)
        elif what == "work" and self._station(site, p) is not None:
            sx, _sy, sz = self._station(site, p)[:3]
            m.target_yaw = math.degrees(math.atan2(-(sx + 0.5 - m.x), sz + 0.5 - m.z))
            if self.rng.random() < 0.35:
                m.attack_anim = 1.0  # (a hand at work)
            self._restock(m, site)

    def lie_down(self, m: Mob, site: dict) -> None:
        """Into bed: on its back along the bed, the feet at its foot (render.py lays it down)."""
        bx, by, bz, _k, _ax, _az, tx, tz = site["beds"][m.person["bed"]]
        if self.world.get(bx, by, bz) != B.BED:
            return  # (the bed is gone)
        dx, dz = bx - tx, bz - tz
        m.asleep = True
        m.x, m.y, m.z = tx + 0.5 - dx * 0.5, by + 1.2, tz + 0.5 - dz * 0.5
        m.yaw = m.target_yaw = math.degrees(math.atan2(dx, -dz)) % 360.0
        m.vx = m.vy = m.vz = 0.0
        m.remember()

    def wake(self, m: Mob, site: dict | None = None) -> None:
        m.asleep = False
        site = site or self._vsites.get(getattr(m, "village", None))
        p = getattr(m, "person", None)
        if site is not None and p is not None and 0 <= p["bed"] < len(site["beds"]):
            _bx, by, _bz, _k, ax, az, _tx, _tz = site["beds"][p["bed"]]
            m.x, m.y, m.z = ax + 0.5, by, az + 0.5
        else:
            m.y += 0.8
        m.remember()

    def _restock(self, m: Mob, site: dict) -> None:
        p = m.person
        if self.world_time - p["rs"] < DAY * 0.4:
            return
        p["rs"] = self.world_time
        for o in p["tr"]:
            o[9] = o[8]
            o[10] = max(0, o[10] - 2)
        if p["job"] == "farmer":
            v = self._village_state(site["id"])
            v["food"] = min(999, v["food"] + 8)
        self.particles.puff(m.x, m.y + 1.9, m.z, (120, 220, 120), 5, 0.06)

    def try_birth(self, sid: int, a: Mob, b: Mob) -> bool:
        """Two settlers who met: a child, when the village has a spare bed and food for one."""
        site, v = self._vsites.get(sid), self.vstate.get(str(sid))
        if site is None or v is None or a.baby > 0 or b.baby > 0:
            return False
        used = {p["bed"] for p in v["p"]}
        free = [i for i in range(len(site["beds"])) if i not in used]
        if not free or v["food"] < FOOD_FOR_CHILD:
            return False
        v["food"] -= FOOD_FOR_CHILD
        rng = np.random.default_rng([int(self.rng.integers(0, 1 << 30)), sid & 0xFFFFFFFF])
        p = self._new_person(rng, "", free[0], -1, E.BABY_TIME, site["style"])
        v["p"].append(p)
        kid = self._settler_mob(site, p)
        kid.x, kid.y, kid.z = (a.x + b.x) / 2, a.y, (a.z + b.z) / 2
        kid.remember()
        self.particles.hearts(kid.x, kid.y + 1.0, kid.z, self.player.yaw, 4)
        return True

    def grown_up(self, m: Mob, site: dict) -> None:
        """A child grown up takes a free work block of the village (a daydreamer never does)."""
        if str(site["id"]) in self.vstate and m.person["sta"] < 0 and not m.person.get("nw"):
            self._claim(m, site)

    # --- work blocks: taken, lost, set down by a player ------------------------------------------------------------

    def _station(self, site: dict, p: dict) -> tuple | None:
        """(x, y, z, trade, building or None, x and z to stand at) of the work block a settler has, or None."""
        j, st = p["sta"], site["stations"]
        if 0 <= j < len(st):
            return st[j]
        xs = self.vstate.get(str(site["id"]), {}).get("xs", ())
        if 0 <= j - len(st) < len(xs):
            x, y, z, job, fx, fz = xs[j - len(st)]
            return (x, y, z, job, None, fx, fz)
        return None

    def _keep_station(self, m: Mob, site: dict) -> None:
        """A settler's work block broken: they lose it (and their trade, if they never traded); one with none takes
        a free one of the village (a daydreamer never does; the wanderer has none)."""
        p = m.person
        sta = self._station(site, p)
        if sta is not None:
            b = self.world.get(*sta[:3])
            if b == B.BORDER or b == STATION.get(sta[3]):
                return
            p["sta"] = -1
            m.goal = None
            if p["xp"] <= 0 and p["job"] in JOBS:
                p["job"], p["tr"], m.job = "", [], ""
                p["sk"] = m.skin = skin_code(site["style"], "")
                self.particles.puff(m.x, m.y + 1.9, m.z, (110, 110, 110), 8, 0.06)
        if not p.get("nw") and p["job"] != "wanderer":
            self._claim(m, site)

    def _claim(self, m: Mob, site: dict) -> bool:
        """The nearest free work block of the village (of the settler's own trade, if they have one) is theirs."""
        p = m.person
        v = self._village_state(site["id"])
        taken = {q["sta"] for q in v["p"] if q is not p}
        st = site["stations"]
        cands = list(enumerate(st)) + [(len(st) + k, (x, y, z, job, None, fx, fz))
                                       for k, (x, y, z, job, fx, fz) in enumerate(v.get("xs", []))]
        best = None
        for j, s in cands:
            if j in taken or (p["job"] and s[3] != p["job"]) or self.world.get(*s[:3]) != STATION.get(s[3]):
                continue
            d = (s[0] - m.x) ** 2 + (s[2] - m.z) ** 2
            if best is None or d < best[0]:
                best = (d, j, s)
        if best is None:
            return False
        _d, j, s = best
        p["sta"] = j
        if p["job"] != s[3]:
            p["job"] = m.job = s[3]
            p["xp"] = 0
            p["tr"] = make_offers(s[3], np.random.default_rng(p["id"]))
            p["sk"] = m.skin = skin_code(site["style"], s[3])
        self.particles.puff(m.x, m.y + 1.9, m.z, (120, 255, 140), 10, 0.08)
        m.goal = None
        return True

    def break_block(self, x: int, y: int, z: int) -> None:
        if self.world.get(x, y, z) == B.EMERALD_ORE:
            self.award("emerald")
        super().break_block(x, y, z)

    def place_block(self, pos: tuple, normal: tuple, item: int) -> bool:
        ok = super().place_block(pos, normal, item)
        if ok and item in JOB_OF_STATION and self.dim == "over":
            w = self.world
            at = tuple(int(a + b) for a, b in zip(pos, normal, strict=False))
            self.station_set_down(at if w.get(*at) == item else tuple(pos))
        return ok

    def station_set_down(self, pos: tuple) -> bool:
        """A work block set down in a village: one more a settler with no trade (or of its trade) may take."""
        x, y, z = pos
        job = JOB_OF_STATION.get(self.world.get(x, y, z))
        for sid, site in self._vsites.items():
            if job is None or site["ruined"] or abs(site["x"] - x) > REACH or abs(site["z"] - z) > REACH:
                continue
            if any(tuple(s[:3]) == (x, y, z) for s in site["stations"]):
                return False  # (a planned one, set down again)
            self.award("workshop")
            xs = self._village_state(sid).setdefault("xs", [])
            if any(tuple(s[:3]) == (x, y, z) for s in xs):
                return False
            w = self.world
            fx, fz = x + 1, z
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):  # (where its worker stands: a free floor beside it)
                if not B.SOLID[w.get(x + dx, y, z + dz)] and not B.SOLID[w.get(x + dx, y + 1, z + dz)] and \
                        B.SOLID[w.get(x + dx, y - 1, z + dz)]:
                    fx, fz = x + dx, z + dz
                    break
            new = [x, y, z, job, fx, fz]
            held = {q["sta"] for q in self._village_state(sid)["p"]}
            for k, s in enumerate(xs):  # (in the place of one broken that no one holds: the numbers others hold stay)
                if w.get(*s[:3]) not in (B.BORDER, STATION.get(s[3])) and len(site["stations"]) + k not in held:
                    xs[k] = new
                    return True
            if len(xs) < 64:
                xs.append(new)
                return True
        return False

    def _guard_watch(self, g: Mob, sid: int) -> None:
        """A guard turns on a player who stands too low with the village."""
        v = self.vstate.get(str(sid))
        if v is None or g.dead:
            return
        for name, s in v["st"].items():
            if s <= HATED:
                body = self._body_of(name)
                if body is not None and (body.x - g.x) ** 2 + (body.z - g.z) ** 2 < 144:
                    g.angry = max(g.angry, 6.0)

    def _body_of(self, name: str):  # noqa: ANN202 - the body of the player of that name here, or None
        if name == (self.my_name() if hasattr(self, "my_name") else "Player") and getattr(self, "_actor", None) is None:
            return self.player
        for o in getattr(self, "ghosts", {}).values():
            if o.name == name and o.dim == self.dim:
                return o.body
        return None

    # --- the wandering trader --------------------------------------------------------------------------------------

    def _store_wanderer(self, r: dict) -> None:
        """The wanderer here (and its pack camel: saved with the animals, found again by where it stands)."""
        for m in self.mobs:
            p = getattr(m, "person", None)
            if m.kind == "settler" and p is not None and p["job"] == "wanderer" and not m.dead and not m.gone:
                pack = getattr(m, "pack", None)
                cam = [round(pack.x, 2), round(pack.y, 2), round(pack.z, 2)] if pack is not None and not pack.dead \
                    else None
                r["wanderer"] = {"p": p, "at": [round(m.x, 2), round(m.y, 2), round(m.z, 2)],
                                 "left": round(max(0.0, getattr(m, "leave", 0.0) - self.world_time), 1), "camel": cam}
                return

    def _load_wanderer(self, r: dict) -> None:
        w = r.get("wanderer")
        if not isinstance(w, dict):
            return
        p = w.get("p")
        p = clean_wanderer(p)
        try:
            x, y, z = (float(v) for v in w.get("at", ())[:3])
            left = max(0.0, min(float(w.get("left", 0.0)), DAY))
        except (TypeError, ValueError):
            return
        if p is None or not all(math.isfinite(v) and abs(v) < 3e7 for v in (x, y, z)):
            return
        m = Mob("settler", x, y, z, self.rng)
        m.person, m.village, m.job, m.skin = p, -1, "wanderer", p["sk"]
        m.leave = self.world_time + left
        m.home, m.leash = (x, y, z, -1), 10.0
        cam = w.get("camel")
        pack = None
        if isinstance(cam, list) and len(cam) == 3 and all(isinstance(v, (int, float)) for v in cam):
            near = [o for o in self.mobs if o.kind == "camel" and not o.dead and
                    (o.x - cam[0]) ** 2 + (o.z - cam[2]) ** 2 < 4.0]
            pack = min(near, key=lambda o: (o.x - cam[0]) ** 2 + (o.z - cam[2]) ** 2) if near else None
        if pack is not None:
            pack.home, pack.leash, pack.pack_of = (x, y, z, -1), 2.5, m
        m.pack = pack
        self.mobs.append(m)

    def _wanderer_maybe(self) -> None:
        if not 0.02 < self.tod < 0.4 or self.rng.random() > 0.15 or \
                any(getattr(m, "person", {}).get("job") == "wanderer" for m in self.mobs if m.kind == "settler"):
            return
        self.wanderer_arrives()

    def wanderer_arrives(self, near: tuple | None = None) -> Mob | None:
        """A wandering trader and its pack camel, some way off the player (or next to ``near``)."""
        x0, z0 = (near[0], near[2]) if near else (self.player.x, self.player.z)
        for _ in range(12):
            a = float(self.rng.uniform(0, 2 * math.pi))
            r = float(self.rng.uniform(14, 26)) if near is None else 2.5
            x, z = math.floor(x0 + math.cos(a) * r), math.floor(z0 + math.sin(a) * r)
            if (x >> 4, z >> 4) not in self.world.chunks:
                continue
            y = self.world.top_y(x, z)
            if not B.SOLID[self.world.get(x, y, z)] or B.FLUID[self.world.get(x, y + 1, z)]:
                continue
            rng = np.random.default_rng(int(self.rng.integers(1, 1 << 30)))
            person = {"id": int(rng.integers(1, 1 << 30)), "n": _SYL1[int(rng.integers(0, 16))] + "o", "job": "wanderer",
                      "xp": 0, "bed": -1, "sta": -1, "kid": 0, "rs": 0.0, "sk": skin_code("plains", "wanderer"),
                      "tr": wanderer_offers(rng)}
            m = Mob("settler", x + 0.5, y + 1.0, z + 0.5, self.rng)
            m.person, m.village, m.job, m.skin = person, -1, "wanderer", person["sk"]
            m.leave = self.world_time + DAY * 0.75
            m.home, m.leash = (m.x, m.y, m.z, -1), 10.0
            pack = Mob("camel", x + 1.5, y + 1.0, z + 0.5, self.rng)
            pack.home, pack.leash, pack.pack_of = (m.x, m.y, m.z, -1), 2.5, m
            m.pack = pack
            self.mobs += [m, pack]
            self.say("A wandering trader has come by", 4.0)
            return m
        return None

    def _wanderer_think(self, m: Mob) -> None:
        pack = getattr(m, "pack", None)
        if pack is not None and not pack.dead:
            pack.home, pack.leash = (m.x, m.y, m.z, -1), 2.5
        if self.world_time > getattr(m, "leave", 0.0):
            for o in (m, pack):
                if o is not None and not o.dead:
                    o.gone = True
                    self.particles.puff(o.x, o.y + 0.8, o.z, (230, 230, 230), 10, 0.12)

    # --- striking, and the bell ------------------------------------------------------------------------------------

    def attack(self) -> None:
        m = self.target_mob
        before = m.health if m is not None else 0.0
        super().attack()
        if m is None or m.health >= before:
            return
        if m.asleep:
            self.wake(m)
        sid = getattr(m, "village", None)
        if m.kind in ("settler", "guardian") and sid is not None and sid >= 0:
            self.stand_change(sid, -40 if m.dead else -10)
            body = self.player
            for g in self.mobs:
                if g.kind == "guardian" and getattr(g, "village", None) == sid and \
                        (g.x - body.x) ** 2 + (g.z - body.z) ** 2 < 900:
                    g.angry = max(g.angry, 30.0)
        elif m.hostile and m.dead:
            for sid2, site in self._vsites.items():
                if abs(site["x"] - m.x) < site["L"] + 8 and abs(site["z"] - m.z) < site["L"] + 8:
                    self.stand_change(sid2, 3)

    # --- the chests of the buildings ------------------------------------------------------------------------------

    def _village_chest(self, pos: tuple) -> str | None:
        """The kind of village building whose chest this is ("house", a trade, "ruin"), None: not a village's."""
        gen = getattr(self.world, "gen", None)
        if self.dim != "over" or not hasattr(gen, "nearest_village"):
            return None
        from app.arcade.games.blockcraft.villages import REACH

        x, _y, z = pos
        for s in gen.hamlets(x - REACH, z - REACH, x + REACH, z + REACH):
            kind = s.get("chests", {}).get(tuple(pos))
            if kind is not None:
                return kind
        return None

    def village_loot(self, pos: tuple, kind: str) -> list:
        """The 27 slots of a village chest: what its building would keep, the same every time for one place."""
        from app.arcade.games.blockcraft.extras import CHEST_SLOTS

        x, y, z = pos
        rng = np.random.default_rng([self.world.seed & 0xFFFFFFFF, x & 0xFFFFFFFF, y & 0xFF, z & 0xFFFFFFFF, 91])
        slots: list = [None] * CHEST_SLOTS
        free = list(rng.permutation(CHEST_SLOTS))
        for item, lo, hi, chance, what in CHEST_LOOT.get(kind, CHEST_LOOT["house"]):
            if rng.random() >= chance or not free:
                continue
            dmg = _gift(what, rng, 2)
            if dmg < 0:  # a map: to the nearest other village from here
                spot = type("Spot", (), {"x": float(x), "z": float(z), "village": None})()
                dmg = self._map_for(1, spot)
                if dmg is None:
                    continue
            n = min(int(rng.integers(lo, hi + 1)), B.max_stack(item))
            slots[int(free.pop())] = I.stack(item, n, dmg)
        return slots

    def chest_slots(self, pos: tuple | None) -> list | None:
        if pos is not None and self.world is not None and pos not in self.chests and \
                self.world.get(*pos) == B.OLD_CHEST:
            kind = self._village_chest(pos)
            if kind is not None:
                self.chests[pos] = self.village_loot(pos, kind)
        return super().chest_slots(pos)

    def spill_chest(self, pos: tuple, block: int) -> None:
        if block == B.OLD_CHEST and pos not in self.chests:
            kind = self._village_chest(pos)
            if kind is not None:
                self.chests[pos] = self.village_loot(pos, kind)
        super().spill_chest(pos, block)

    def ring_bell(self, pos: tuple) -> None:
        super().ring_bell(pos)
        for site in self._vsites.values():
            if tuple(site["bell"]) == tuple(pos):
                self.alarm_until = self.world_time + 30.0
                self.say("The bell rings: everyone indoors!", 3.0)

    # --- trading -----------------------------------------------------------------------------------------------------

    def _trade(self, m: Mob) -> None:
        """The use button on a settler: their offers open (a joined player's: on their own screen)."""
        p = getattr(m, "person", None)
        if p is None and m.job in OLD_JOBS:
            self._adopt(m)
            p = m.person
        if p is None or m.baby > 0:
            self.say("A child has nothing to trade", 2.5)
            return
        if m.asleep:
            self.say(f"{p['n']} is asleep", 2.5)
            return
        sid = getattr(m, "village", -1)
        if not p["tr"]:
            self.say(f"{p['n']} would rather daydream" if p.get("nw") else f"{p['n']}: no work for me here yet", 3.0)
            self.sfx.play("trade_no", 0.6)
            return
        if sid >= 0 and self.standing(sid) <= NO_TRADE:
            self.say(f"{p['n']}: we do not trade with you", 3.0)
            self.sfx.play("trade_no", 0.6)
            return
        m.target_yaw = math.degrees(math.atan2(-(self.player.x - m.x), self.player.z - m.z))
        self.sfx.play(f"settler{int(self.rng.integers(0, 4))}", 0.6)
        g = getattr(self, "_actor", None)
        if g is not None:
            g.trade_nid = int(self._nid(m))
            self._to(g, self.trade_view_of(m, g.name))
            return
        self.trade_with = m
        self.trade_note = ""
        self.open_overlay("trade")

    def price(self, o: list, sid: int, name: str | None = None) -> tuple[int, int]:
        """What an offer costs this player now: (how many of the first thing, of the second)."""
        s = self.standing(sid, name) if sid >= 0 else 0
        k = (1.0 + 0.12 * o[10]) * max(0.6, min(1.5, 1.0 - s / 200.0))
        return max(1, min(64, round(o[1] * k))), o[3]

    def trade_view_of(self, m: Mob, name: str) -> dict:
        """The offers of a settler as one player sees them (the message a joined player is sent)."""
        p, sid = m.person, getattr(m, "village", -1)
        lv = level_of(p["xp"])
        rows = []
        for o in p["tr"]:
            n1, n2 = self.price(o, sid, name)
            rows.append([o[0], n1, o[2], n2, o[4], o[5], max(0, o[6]), o[7], int(o[7] > lv), o[9], o[8]])
        nid = int(self._nid(m)) if hasattr(self, "_nid") else 0
        return {"t": "trv", "m": nid, "o": rows, "nm": p["n"], "j": p["job"], "xp": p["xp"],
                "st": self.standing(sid, name) if sid >= 0 else 0}

    def do_trade(self, m: Mob, k: int, times: int = 1) -> int:
        """Trade offer ``k`` of a settler up to ``times`` times (as the player in hand): how many were done. Each
        one is whole: what is wanted is taken and what is given given, or nothing is."""
        p = getattr(m, "person", None)
        if p is None or not 0 <= k < len(p["tr"]) or m.dead:
            return 0
        sid = getattr(m, "village", -1)
        o = p["tr"][k]
        inv = self.inv
        done = 0
        why = ""
        for _ in range(max(1, min(times, 64))):
            if o[7] > level_of(p["xp"]):
                why = f"Opens at {LEVEL_NAMES[o[7] - 1]}"
                break
            if o[9] <= 0:
                why = "Sold out: back in stock after work"
                break
            n1, n2 = self.price(o, sid)
            if inv.count(o[0]) < n1 or (o[2] and inv.count(o[2]) < n2):
                why = f"Needs {n1} {B.NAMES[o[0]]}" + (f" and {n2} {B.NAMES[o[2]]}" if o[2] else "")
                break
            dmg = o[6]
            if dmg < 0:  # a map: drawn now, to the nearest of what it leads to
                dmg = self._map_for(-dmg, m)
                if dmg is None:
                    why = "I know of no such place near here"
                    break
            self._pay_in(o[0], n1)
            if o[2]:
                self._pay_in(o[2], n2)
            left = inv.add(o[4], o[5], dmg)
            if left:
                pl = self.player
                self._spawn_drop(pl.x, pl.y + 1.0, pl.z, I.stack(o[4], left, dmg))
            o[9] -= 1
            o[10] = min(20, o[10] + 1)
            was = level_of(p["xp"])
            p["xp"] += o[11]
            if sid >= 0:
                self.stand_change(sid, 1)
                if o[0] in (B.WHEAT_ITEM, B.BREAD, B.BERRIES, B.PUMPKIN, B.FISH, B.MUTTON, B.APPLE, B.PORK, B.BEEF,
                            B.CHICKEN, B.RAW_RABBIT):
                    v = self._village_state(sid)
                    v["food"] = min(999, v["food"] + 2)
            done += 1
            now = level_of(p["xp"])
            if now > was:
                word = LEVEL_NAMES[now - 1]
                if now >= len(LEVEL_NAMES):
                    self.award("master")
                self.say(f"{p['n']} is now {'an' if word[0] in 'AEIOU' else 'a'} {word}!", 3.0)
                self.particles.puff(m.x, m.y + 1.8, m.z, (120, 255, 140), 12, 0.1)
                for q in p["tr"]:
                    q[9] = q[8]
        if done:
            self.sfx.play("trade_yes", 0.7)
            self.award("trade")
            self.trade_note = ""
        else:
            self.sfx.play("trade_no", 0.6)
            self.trade_note = why
        return done

    def _pay_in(self, item: int, n: int) -> None:
        slots = self.inv.slots
        for i, s in enumerate(slots):
            if n <= 0:
                break
            if s is not None and s[0] == item:
                k = min(n, s[1])
                s[1] -= k
                n -= k
                if s[1] <= 0:
                    slots[i] = None

    def _map_for(self, kind: int, m: Mob) -> int | None:
        gen = self.world.gen
        if not hasattr(gen, "nearest_village"):
            return None
        best = None
        for s in gen.hamlets(m.x - 1500, m.z - 1500, m.x + 1500, m.z + 1500):
            if bool(s.get("ruined")) != (kind == 2) or s["id"] == getattr(m, "village", None):
                continue
            d = (s["x"] - m.x) ** 2 + (s["z"] - m.z) ** 2
            if best is None or d < best[0]:
                best = (d, s)
        return map_damage(kind, best[1]["x"], best[1]["z"]) if best else None

    def trade_msg(self, g, m: dict) -> None:  # noqa: ANN001 - a Ghost; anything in ``m`` may be wrong
        """A joined player's trade (the host, acting as that player): done whole, or not at all."""
        op = m.get("op")
        if op == "close":
            g.trade_nid = None
            return
        nid = m.get("m")
        if type(nid) is not int or op not in ("buy", "open"):
            raise ValueError
        mob = next((o for o in self.mobs if getattr(o, "nid", 0) == nid), None)
        if mob is None or mob.kind != "settler" or getattr(mob, "person", None) is None or mob.dead or mob.gone or \
                (mob.x - g.body.x) ** 2 + (mob.z - g.body.z) ** 2 > 100:
            g.trade_nid = None
            self._to(g, {"t": "trv", "m": 0})
            return
        if op == "buy":
            k, n = m.get("k"), m.get("n", 1)
            if type(k) is not int or type(n) is not int or not 0 <= k < len(mob.person["tr"]) or not 1 <= n <= 64:
                raise ValueError
            sid = getattr(mob, "village", -1)
            if sid >= 0 and self.standing(sid) <= NO_TRADE:
                return
            if not self.do_trade(mob, k, n) and self.trade_note:
                self.say(self.trade_note, 2.5)
        g.trade_nid = nid
        self._to(g, self.trade_view_of(mob, g.name))
        self._trade_push(mob, g)

    def _trade_push(self, mob: Mob, skip=None) -> None:  # noqa: ANN001 - a Ghost already told
        """What a settler offers now, to every joined player who has them open (the stock is the same for all)."""
        if not hasattr(self, "_nid") or not getattr(self, "ghosts", None):
            return
        nid = int(self._nid(mob))
        for o in self.ghosts.values():
            if o is not skip and getattr(o, "trade_nid", None) == nid:
                self._to(o, self.trade_view_of(mob, o.name))

    def trade_view_msg(self, m: dict) -> None:
        """(A joined player) the host's word on the open offers (``m`` 0: they are closed)."""
        nid = m.get("m")
        if type(nid) is not int or nid <= 0:
            self.trade_view = None
            if self.overlay == "trade":
                self.close_container()
            return
        rows = []
        for r in m.get("o", [])[:12]:
            if type(r) is not list or len(r) != 11 or not all(type(v) is int for v in r):
                raise ValueError
            if not all(v in B.NAMES or v == 0 for v in (r[0], r[2], r[4])) or not r[0] or not r[4]:
                raise ValueError
            rows.append([r[0], max(1, min(r[1], 64)), r[2], max(0, min(r[3], 64)), r[4], max(1, min(r[5], 64)),
                         max(0, min(r[6], DMG_MAX)), max(1, min(r[7], 5)), r[8] & 1, max(0, min(r[9], 64)),
                         max(1, min(r[10], 64))])
        job = m.get("j") if m.get("j") in (*JOBS, "", "wanderer") else ""
        xp, st, nm = m.get("xp", 0), m.get("st", 0), m.get("nm", "")
        self.trade_view = {"m": nid, "o": rows, "nm": nm[:16] if isinstance(nm, str) else "", "j": job,
                           "xp": max(0, min(xp, 10 ** 6)) if type(xp) is int else 0,
                           "st": max(-100, min(st, 100)) if type(st) is int else 0}
        if self.overlay is None:
            self.overlay = "trade"
            self.grid = [None] * 9
            self.cursor, self.mouse_buttons, self.mining = None, 0, None
            self.set_mouse_captured(False)
            self.sfx.play("door", 0.4)

    def trade_closed(self) -> None:
        """The trade screen shuts (game.py's close_container)."""
        if self.trade_view is not None and getattr(self, "joined", False):
            self._say_host({"t": "trade", "op": "close"})
        self.trade_with, self.trade_view, self.trade_note = None, None, ""
        self.trade_top = 0

    def trade_offers(self) -> dict | None:
        """The open offers, in the same shape for the host and a joined player."""
        if self.trade_view is not None:
            return self.trade_view
        m = self.trade_with
        if m is None or m.dead or getattr(m, "person", None) is None:
            return None
        v = self.trade_view_of(m, self.who())
        return v

    # --- the trade screen ------------------------------------------------------------------------------------------

    def _lay_trade(self, ox: int, oy: int) -> list:
        return []

    def trade_row_rect(self, k: int) -> QRect:
        """Where offer ``k`` is on the screen (an empty rect when it is scrolled out of sight)."""
        ox, oy = self.panel_origin()
        k -= getattr(self, "trade_top", 0)
        if not 0 <= k < ROWS:
            return QRect()
        return QRect(ox + 178, oy + 4 + k * ROW_H, 116, ROW_H - 1)

    def trade_wheel(self, steps: int) -> None:
        """The wheel over the trade screen: through the offers, when there are more than show at once."""
        v = self.trade_offers()
        more = max(0, len(v["o"]) - ROWS) if v else 0
        self.trade_top = min(max(getattr(self, "trade_top", 0) - steps, 0), more)

    def station_panel_click(self, gx: float, gy: float) -> bool:
        if self.overlay != "trade":
            return self.station_box_click(gx, gy)
        v = self.trade_offers()
        if v is None:
            return False
        for k in range(len(v["o"])):
            if self.trade_row_rect(k).contains(int(gx), int(gy)):
                self.trade_buy(k, 64 if Qt.Key.Key_Shift in self.keys else 1)
                return True
        return False

    def trade_buy(self, k: int, times: int = 1) -> None:
        if getattr(self, "joined", False):
            if self.trade_view is not None:
                self._say_host({"t": "trade", "op": "buy", "m": self.trade_view["m"], "k": int(k), "n": int(times)})
            return
        m = self.trade_with
        if m is not None:
            self.do_trade(m, k, times)
            self._trade_push(m)

    def paint_trade(self, p: QPainter, ox: int, oy: int) -> list | None:
        """The trade screen: who, their level and how they stand with you (top left), their offers (right). The hint
        for the row under the mouse."""
        v = self.trade_offers()
        dark = (64, 64, 64)
        if v is None:
            G.draw_text(p, ox + 8, oy + 6, "They have gone", dark, False)
            return None
        lv = level_of(v["xp"])
        G.draw_text(p, ox + 8, oy + 5, v["nm"], dark, False)
        G.draw_text(p, ox + 8, oy + 16, JOB_TITLE.get(v["j"], "Villager"), (90, 70, 40), False)
        if v["j"] != "wanderer":
            G.draw_text(p, ox + 168, oy + 16, LEVEL_NAMES[lv - 1], (40, 110, 40), False, align="right")
            lo = LEVEL_XP[lv - 1]
            hi = LEVEL_XP[lv] if lv < len(LEVEL_XP) else lo
            bar = QRect(ox + 8, oy + 28, 160, 3)
            p.fillRect(bar, QColor(70, 70, 70))
            frac = 1.0 if hi == lo else (v["xp"] - lo) / (hi - lo)
            p.fillRect(QRect(bar.x(), bar.y(), int(160 * max(0.0, min(frac, 1.0))), 3), QColor(110, 220, 90))
            s = v["st"]
            G.draw_text(p, ox + 8, oy + 36, f"Standing: {standing_word(s)} ({s:+d})", (70, 70, 120), False)
        if self.trade_note:
            G.draw_text(p, ox + 8, oy + 50, self.trade_note[:34], (170, 60, 50), False)
        else:
            G.draw_text(p, ox + 8, oy + 50, "Click an offer to trade", (110, 110, 110), False)
        p.fillRect(QRect(ox + 174, oy + 4, 1, 158), QColor(110, 110, 110))
        mx, my = self.mouse_gui
        hint = None
        count = self.inv.count
        top = self.trade_top = min(getattr(self, "trade_top", 0), max(0, len(v["o"]) - ROWS))
        if len(v["o"]) > ROWS:  # (a bar: where in the offers the rows shown are)
            bar = QRect(ox + 296, oy + 4, 3, ROWS * ROW_H - 1)
            p.fillRect(bar, QColor(150, 150, 150))
            h = bar.height() * ROWS // len(v["o"])
            p.fillRect(QRect(bar.x(), bar.y() + (bar.height() - h) * top // (len(v["o"]) - ROWS), 3, h),
                       QColor(60, 60, 60))
        for k, r in enumerate(v["o"]):
            want, n1, want2, n2, give, gk, gdmg, need, locked, left, stock = r
            rect = self.trade_row_rect(k)
            if rect.isEmpty():
                continue
            hover = rect.contains(int(mx), int(my))
            have = count(want) >= n1 and (not want2 or count(want2) >= n2)
            col = (QColor(118, 118, 118) if locked else QColor(160, 104, 96) if left <= 0 else
                   QColor(156, 196, 146) if have else QColor(190, 190, 190))
            if hover:
                col = col.lighter(115)
            p.fillRect(rect, QColor(70, 70, 70))
            p.fillRect(rect.adjusted(1, 1, -1, -1), col)
            x, y = rect.x() + 1, rect.y()
            gs = self.gs()
            p.save()
            if locked:
                p.setOpacity(0.45)
            G.draw_item(p, x, y, want, n1, 0, gs)
            if want2:
                G.draw_item(p, x + 19, y, want2, n2, 0, gs)
            self._trade_arrow(p, x + 40, y + 4, have and not locked and left > 0)
            G.draw_item(p, x + 58, y, give, gk, gdmg, gs)
            p.restore()
            if locked:  # (the level it opens at: one bar a level)
                for d in range(need):
                    p.fillRect(QRectF(rect.right() - 5 - d * 4, y + 5, 3, 7), QColor(70, 70, 70))
            else:
                for d in range(min(stock, 12)):
                    p.fillRect(QRectF(rect.right() - 6 - (d % 4) * 4, y + 3 + (d // 4) * 4, 3, 3),
                               QColor(50, 140, 50) if d < left else QColor(96, 96, 96))
            if hover:
                hint = [*self.tooltip_of([give, gk, gdmg]),
                        f"for {n1} {B.NAMES[want]}" + (f" and {n2} {B.NAMES[want2]}" if want2 else "")]
                if locked:
                    hint.append(f"opens when they are {LEVEL_NAMES[need - 1]}")
                elif left <= 0:
                    hint.append("sold out: back in stock after work")
                else:
                    hint.append(f"{left} of {stock} left; shift-click: as many as you can")
        return hint

    @staticmethod
    def _trade_arrow(p: QPainter, x: int, y: int, lit: bool) -> None:
        shape = [(0, 3), (8, 3), (8, 0), (14, 5), (8, 10), (8, 7), (0, 7)]
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255) if lit else QColor(120, 120, 120))
        p.drawPolygon(QPolygonF([QPointF(x + a, y + b) for a, b in shape]))
        p.restore()

    def panel_size(self) -> tuple[int, int]:
        if self.overlay == "trade":
            return 300, 166
        return super().panel_size()

    # --- maps and the lodestar ---------------------------------------------------------------------------------------

    def _paint_hud(self, p, gw: int, gh: int) -> None:  # noqa: ANN001
        super()._paint_hud(p, gw, gh)
        if self.overlay is not None or self.player is None or self.dim != "over":
            return
        marks = []
        t = self.held_map()
        if t is not None:
            marks.append(("Village" if t[0] == 1 else "Ruin", t[1] + 0.5, t[2] + 0.5, (240, 200, 120)))
        if self.has("lodestar"):
            spot = self.lodestar_target()
            if spot is not None:
                marks.append(("Lodestar", spot[0], spot[1], (200, 140, 255)))
        pl = self.player
        cx = gw // 2
        for k, (label, tx, tz, col) in enumerate(marks):
            a = math.degrees(math.atan2(-(tx - pl.x), tz - pl.z))
            da = max(-70.0, min(70.0, (a - pl.yaw + 180.0) % 360.0 - 180.0))
            y = 26 + k * 20
            G.draw_text(p, cx + int(da * 1.2), y, "v", col, align="center")
            G.draw_text(p, cx + int(da * 1.2), y + 9, f"{label} {math.hypot(tx - pl.x, tz - pl.z):.0f} m", col,
                        align="center")

    def held_map(self) -> tuple | None:
        inv = self.inv
        for s in (inv.held, inv.slots[36] if len(inv.slots) > 36 else None):
            if s is not None and s[0] == B.MAP and s[2]:
                t = map_target(s[2])
                if t is not None:
                    return t
        return None

    def lodestar_target(self) -> tuple[float, float] | None:
        """The nearest village (else the world's spawn): where the Lodestar's star points."""
        now = self.world_time
        pl = self.player
        cache = getattr(self, "_lode", None)
        if cache is None or abs(now - cache[0]) > 2.0 or math.dist(cache[2], (pl.x, pl.z)) > 16:
            gen = self.world.gen
            v = gen.nearest_village(pl.x, pl.z, 1500.0) if hasattr(gen, "nearest_village") else None
            spot = (v["x"] + 0.5, v["z"] + 0.5) if v else (self.spawn[0], self.spawn[2])
            self._lode = cache = (now, spot, (pl.x, pl.z))
        return cache[1]


__all__ = ["JOB_TITLE", "LEVEL_NAMES", "LEVEL_XP", "TRADES", "SettlerMixin", "level_of", "make_offers", "map_damage",
           "map_target", "skin_code", "standing_word"]
