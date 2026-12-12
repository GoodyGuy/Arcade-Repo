"""BlockCraft world rules in the game: the world type on the create screen, the super flat editor (presets, the
layer list, the biome, structures, creatures, weather), and what the rules switch off while a world is played."""

from __future__ import annotations

from PySide6.QtCore import QRect
from PySide6.QtGui import QPainter

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import gui as G
from app.arcade.games.blockcraft.bestiary import BOSSES
from app.arcade.games.blockcraft.entities import THINGS
from app.arcade.games.blockcraft.flatgen import (FLAT_BIOMES, GEN_NOW, LAYER_BLOCKS, MAX_LAYERS, MAX_THICK,
                                                 PRESET_NAMES, clean_rules, flat_ground, preset)
from app.arcade.games.blockcraft.screens import Widget
from app.arcade.games.blockcraft.worldgen import HEIGHT

_MOBS = ("all", "peaceful", "none")
_MOB_WORDS = {"all": "All", "peaceful": "Peaceful only", "none": "None"}
ROW = 15  # GUI pixels between two layers in the editor


def block_name(b: int) -> str:
    return "Air" if b == B.AIR else "Water" if b == B.WATER else B.item_name(b)


class RulesMixin:
    """Mixed into the game widget before the lobby and the screens."""

    def _init_lobby(self) -> None:
        super()._init_lobby()
        self.new_rules: dict = {"gen": GEN_NOW}  # the rules of the world being made on the create screen
        self.flat_preset = PRESET_NAMES[0]  # ... the preset its layers came from ("Custom" once they were changed)
        self._rules_of: tuple = (None, {})

    @property
    def rules(self) -> dict:
        """The rules of the world being played (checked once for a record)."""
        rec = getattr(self, "record", None)
        if self._rules_of[0] is not rec:
            self._rules_of = (rec, clean_rules(rec.get("rules")) if isinstance(rec, dict) else {})
        return self._rules_of[1]

    def new_world_rules(self) -> dict:
        return clean_rules(self.new_rules) or {"gen": GEN_NOW}

    # --- what the rules switch off --------------------------------------------------------------------------------

    def _mob_tick(self) -> None:
        rule = self.rules.get("mobs")
        if rule and self.mobs:  # (a great foe that was called up stays: it is not a creature of the land)
            self.mobs = [m for m in self.mobs if m.kind in BOSSES or m.tame or m.kind in THINGS or
                         not (m.hostile or rule == "none")]
        super()._mob_tick()

    def _weather_tick(self) -> None:
        if self.rules.get("weather") is False and self.weather != "clear":
            self.set_weather("clear")
            self.weather_left = 1e9
        super()._weather_tick()

    # --- the create screen and the editor -------------------------------------------------------------------------

    def widgets(self) -> list:
        out = super().widgets()
        gw, gh = self.gui_size()
        cx = gw // 2
        r = self.new_rules
        flat = r.get("type") == "flat"

        def button(id_: str, x: int, y: int, w: int, label: str, enabled: bool = True, h: int = 20) -> None:
            out.append(Widget("button", id_, QRect(x, y, w, h), label, enabled))

        if self.screen == "create":
            button("wtype", cx + 5, 124, 150, f"World Type: {'Super flat' if flat else 'Normal'}")
            if flat:
                button("flat_edit", cx - 100, 186, 200, f"Customize: {self.flat_preset}...")
        elif self.screen == "flatedit":
            layers = r.get("layers", [])
            for i in range(len(layers)):  # the highest layer is the first row
                y = 30 + i * ROW
                k = len(layers) - 1 - i
                for id_, x, w, label in (("fl_b-", 112, 12, "<"), ("fl_b+", 125, 12, ">"), ("fl_n--", 164, 22, "-10"),
                                         ("fl_n-", 187, 12, "-"), ("fl_n+", 200, 12, "+"), ("fl_n++", 213, 22, "+10"),
                                         ("fl_x", 238, 12, "x")):
                    button(f"{id_}:{k}", cx - 213 + x, y, w, label, h=13)
            room = len(layers) < MAX_LAYERS and sum(n for _b, n in layers) < HEIGHT - 16
            button("fl_add", cx - 205, 32 + len(layers) * ROW, 110, "Add a layer on top", room, 16)
            x, w = cx + 50, 160
            button("fl_preset", x, 30, w, f"Preset: {self.flat_preset}")
            button("fl_biome", x, 54, w, f"Sky and creatures: {r.get('biome', 'plains').replace('_', ' ')}")
            ground = flat_ground(layers)[1]
            grassy = bool(layers) and layers[-1][0] == B.GRASS  # (the huts are built on grass)
            button("fl_struct", x, 78, w, f"Hamlets: {'ON' if r.get('structures', True) and grassy else 'OFF'}", grassy)
            button("fl_mobs", x, 102, w, f"Creatures: {_MOB_WORDS[r.get('mobs', 'all')]}")
            button("fl_weather", x, 126, w, f"Weather: {'ON' if r.get('weather', True) else 'OFF'}")
            button("fl_floor", x, 150, w, f"Start floor: {'ON' if r.get('platform') or not ground else 'OFF'}", ground)
            button("fl_done", cx - 75, gh - 26, 150, "Done")
        return out

    def net_widget(self, wid: str) -> bool:
        r = self.new_rules
        if wid == "create":  # (a new world is being described: the rules start over; the screen opens as ever)
            self.new_rules, self.flat_preset = {"gen": GEN_NOW}, PRESET_NAMES[0]
            return super().net_widget(wid)
        if wid == "wtype":
            if r.get("type") == "flat":
                self.new_rules = {"gen": GEN_NOW}
            else:
                self.flat_preset = PRESET_NAMES[0]
                self.new_rules = preset(self.flat_preset)
        elif wid == "flat_edit":
            self.screen, self.focus_field = "flatedit", None
        elif wid == "fl_done":
            self.new_rules = clean_rules(r)
            self.screen = "create"
        elif wid == "fl_preset":
            names = PRESET_NAMES
            self.flat_preset = names[(names.index(self.flat_preset) + 1) % len(names)] if self.flat_preset in names \
                else names[0]
            self.new_rules = preset(self.flat_preset)
        elif wid == "fl_biome":
            r["biome"] = FLAT_BIOMES[(FLAT_BIOMES.index(r.get("biome", "plains")) + 1) % len(FLAT_BIOMES)]
        elif wid == "fl_struct":
            r["structures"] = not r.get("structures", True)
        elif wid == "fl_mobs":
            nxt = _MOBS[(_MOBS.index(r.get("mobs", "all")) + 1) % 3]
            r.pop("mobs", None) if nxt == "all" else r.__setitem__("mobs", nxt)
        elif wid == "fl_weather":
            r.pop("weather", None) if r.get("weather") is False else r.__setitem__("weather", False)
        elif wid == "fl_floor":
            r["platform"] = not r.get("platform")
        elif wid == "fl_add":
            r.setdefault("layers", []).append([B.STONE, 1])
            self.flat_preset = "Custom"
        elif wid.startswith("fl_") and ":" in wid:
            what, _, k = wid.partition(":")
            layers = r.get("layers", [])
            k = int(k) if k.isdigit() else -1
            if not 0 <= k < len(layers):
                return True
            row = layers[k]
            if what in ("fl_b-", "fl_b+"):
                i = LAYER_BLOCKS.index(row[0]) if row[0] in LAYER_BLOCKS else 0
                row[0] = LAYER_BLOCKS[(i + (1 if what == "fl_b+" else -1)) % len(LAYER_BLOCKS)]
            elif what == "fl_x":
                del layers[k]
            else:
                step = {"fl_n--": -10, "fl_n-": -1, "fl_n+": 1, "fl_n++": 10}.get(what, 0)
                others = sum(n for j, (_b, n) in enumerate(layers) if j != k)
                row[1] = max(1, min(row[1] + step, MAX_THICK, HEIGHT - 16 - others))
            self.flat_preset = "Custom"
        else:
            return super().net_widget(wid)
        return True

    def net_escape(self) -> bool:
        if self.screen == "flatedit":
            self.new_rules = clean_rules(self.new_rules)
            self.screen = "create"
            return True
        return super().net_escape()

    def _paint_widgets(self, p: QPainter) -> None:
        if self.screen == "flatedit":
            gw, gh = self.gui_size()
            cx = gw // 2
            layers = self.new_rules.get("layers", [])
            G.draw_text(p, gw / 2, 8, "Super Flat World", align="center")
            G.draw_text(p, cx - 205, 19, "Layers, the highest first", G.GREY)
            y_top = sum(n for _b, n in layers)
            for i in range(len(layers)):
                b, n = layers[len(layers) - 1 - i]
                y = 30 + i * ROW
                if b not in (B.AIR, B.WATER):
                    G.draw_item(p, cx - 207, y, b, gs=self.gs(), size=12)
                G.draw_text(p, cx - 192, y + 3, block_name(b)[:15])
                G.draw_text(p, cx - 59, y + 3, str(n), align="right")
                y_top -= n
            top, ground = flat_ground(layers)
            note = f"The ground stands at height {top + 1}" if ground else "No ground: you start on a floor of stone"
            G.draw_text(p, cx - 205, gh - 40, note if layers else "No layers: a floor of stone in the void", G.GREY)
        super()._paint_widgets(p)


__all__ = ["RulesMixin", "block_name"]
