"""The second stage of BlockCraft mixed into the game: enchanting (enchants.py), brewing (brewing.py), villages and
their people (villages.py, settlers.py). This holds what ties them to the game's screens: the slots of the new
stations, where they lie, what a click or a shift-click does with them, and the tooltips."""

from __future__ import annotations

from PySide6.QtCore import Qt

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import items as I
from app.arcade.games.blockcraft.brewing import DRINKS, BrewMixin, colour_of
from app.arcade.games.blockcraft.decor import DecorMixin
from app.arcade.games.blockcraft.enchants import EnchantMixin, tooltip_lines
from app.arcade.games.blockcraft.horses import HorseMixin
from app.arcade.games.blockcraft.machines3 import Machines3Mixin
from app.arcade.games.blockcraft.settlers import SettlerMixin, map_target

STATIONS = ("brew", "smith", "whet", "trade", "pack")  # the new screens with slots (and the rune bench, "runes")
STAGE2_HOST = frozenset({"drink", "ench", "trade", "sgn"})  # what a joined player may say to the host about them
STAGE2_JOIN = frozenset({"es", "trv", "deco", "sgo"})  # what the host says back


class Stage2Mixin(DecorMixin, HorseMixin, SettlerMixin, EnchantMixin, BrewMixin, Machines3Mixin):
    """See the module docstring."""

    def _reset_extras(self) -> None:
        super()._reset_extras()
        self._reset_enchants()
        self._reset_brewing()
        self._reset_settlers()
        self._reset_machines3()
        self._reset_horses()
        self._reset_decor()

    # --- opening the stations --------------------------------------------------------------------------------------

    def use_special(self, fresh: bool) -> bool:
        t, held = self.target, self.inv.held
        if t is not None and self.target_mob is None and not (Qt.Key.Key_Shift in self.keys and held):
            b = self.world.get(*t[0])
            if b in (B.SMITH_BLOCK, B.WHETWHEEL):
                if fresh:
                    self.open_overlay("smith" if b == B.SMITH_BLOCK else "whet")
                return True
            if b == B.RUNE_BENCH:
                if fresh:
                    self.bench_pos = t[0]
                    self.open_overlay("runes")
                return True
        return super().use_special(fresh)

    # --- the slots ---------------------------------------------------------------------------------------------------

    def station_layout(self, ox: int, oy: int) -> list:
        o = self.overlay
        if o == "brew":
            return self._lay_brew(ox, oy)
        if o == "smith":
            return self._lay_smith(ox, oy)
        if o == "whet":
            return self._lay_whet(ox, oy)
        if o == "trade":
            return self._lay_trade(ox, oy)
        if o == "pack":
            return self._lay_pack(ox, oy)
        return []

    def station_get(self, ref: tuple) -> list | None:
        kind = ref[0]
        if kind == "sta":
            return self.sta_slots[ref[1]]
        if kind == "sto":
            return self.station_result()[0]
        if kind == "alc":
            slots = self.alembic_slots()
            return slots[ref[1]] if slots is not None else None
        if kind == "pak":
            return self.pack_get(ref[1])
        return None

    def station_set(self, ref: tuple, s: list | None) -> None:
        kind = ref[0]
        if kind == "sta":
            self.sta_slots[ref[1]] = s
        elif kind == "alc":
            slots = self.alembic_slots()
            if slots is not None:
                slots[ref[1]] = s
        elif kind == "pak":
            self.pack_set(ref[1], s)

    def station_click(self, ref: tuple, bit: int, shift: bool) -> bool:
        """A click on a new station's slot that is not plain moving of stacks: True when dealt with."""
        kind, cur = ref[0], self.cursor
        if kind == "sto":
            self.station_take(shift)
            return True
        if kind == "alc" and cur is not None and not self.alembic_takes(ref[1], cur[0]):
            return True
        if kind == "pak" and cur is not None and not self.pack_takes(ref[1], cur[0]):
            return True
        if kind == "alc" and ref[1] < 3 and cur is not None and self.get_slot(ref) is None and cur[1] > 1:
            self.set_slot(ref, [cur[0], 1, cur[2]])  # (a bottle at a time)
            cur[1] -= 1
            return True
        return False

    def station_shift(self, ref: tuple, s: list) -> bool:
        """Shift-click on a slot with a new station open: True when dealt with."""
        kind = ref[0]
        if kind in ("sta", "alc", "pak"):
            left = self.inv.add(*s)
            self.set_slot(ref, None if left <= 0 else [s[0], left, s[2]])
            return True
        if kind != "inv" or self.overlay not in STATIONS or self.overlay == "trade":
            return False  # (a trade: offers are clicked; a stack shifted only moves in the pack)
        i = ref[1]
        if self.overlay == "pack":  # into the slot it fits: the saddle, the barding, else the chest
            slots = self.pack_slots() or []
            for k in range(len(slots)):
                if (k < 2 and slots[k] is None and self.pack_takes(k, s[0]) and s[1] == 1 and
                        any(r == ("pak", k) for r, _x, _y in self._lay_pack(0, 0))) or \
                        (k >= 2 and s[0] not in (B.SADDLE, *B.BARDINGS) and slots[k] is None):
                    self.pack_set(k, s)
                    self.inv.slots[i] = None
                    break
            return True
        if self.overlay == "brew":
            slots = self.alembic_slots()
            if slots is None:
                return True
            for k in range(5):
                if not self.alembic_takes(k, s[0]):
                    continue
                d = slots[k]
                if d is None:
                    if k < 3:
                        slots[k] = [s[0], 1, s[2]]
                        s[1] -= 1
                    else:
                        slots[k], s = s, [s[0], 0, s[2]]
                elif k >= 3 and I.same_kind(d, s):
                    n = min(B.max_stack(s[0]) - d[1], s[1])
                    d[1] += n
                    s[1] -= n
                if s[1] <= 0:
                    break
            self.inv.slots[i] = s if s[1] > 0 else None
            return True
        for k in range(2):
            if self.sta_slots[k] is None:
                self.sta_slots[k] = s
                self.inv.slots[i] = None
                break
        return True

    # --- online -------------------------------------------------------------------------------------------------------

    def stage2_host_msg(self, g, t: str, m: dict) -> None:  # noqa: ANN001 - a Ghost; anything in ``m`` may be wrong
        if t == "drink":  # the host gives the effect of what they drank
            item, dmg = m["i"], m["d"]
            if type(item) is not int or item not in DRINKS or type(dmg) is not int or not 0 <= dmg < 1 << 16 or \
                    g.dim is None:
                raise ValueError
            with self._realm_of(g), self.acting(g):
                self.drink_effect(item, dmg)
        elif t == "ench":  # n 1: they enchanted (the seed rolls on); 0: they only ask what it is
            if m.get("n") == 1:
                g.ench_seed = int(self.rng.integers(1, 1 << 30))
            self._to(g, {"t": "es", "s": int(g.ench_seed)})
        elif t == "trade":
            if g.dim is None:
                raise ValueError
            with self._realm_of(g), self.acting(g):
                self.trade_msg(g, m)
        elif t == "sgn":  # words for a sign (decor.py)
            self.deco_host_msg(g, m)

    def stage2_join_msg(self, t: str, m: dict) -> None:
        if t == "es":
            s = m["s"]
            if type(s) is not int or not 0 < s < (1 << 31):
                raise ValueError
            self._ench_seed = s
        elif t == "trv":
            self.trade_view_msg(m)
        elif t in ("deco", "sgo"):
            self.deco_join_msg(t, m)

    # --- painting ----------------------------------------------------------------------------------------------------

    def paint_station_panel(self, p, ox: int, oy: int):  # noqa: ANN001, ANN201 - the hint for the mouse, or None
        o = self.overlay
        if o == "runes":
            return self.paint_bench(p, ox, oy)
        if o == "brew":
            self.paint_brew(p, ox, oy)
        elif o in ("smith", "whet"):
            return self.paint_station(p, ox, oy)
        elif o == "trade":
            return self.paint_trade(p, ox, oy)
        elif o == "pack":
            self.paint_pack(p, ox, oy)
        return None

    def tooltip_of(self, s: list) -> list:
        lines = tooltip_lines(s[0], s[2])
        if s[0] == B.MAP and s[2]:
            t = map_target(s[2])
            if t is not None:
                lines.append(f"at X {t[1]}, Z {t[2]}: held, it points the way")
        if s[0] in (B.POTION, B.SPLASH_POTION) and s[2]:
            from app.arcade.games.blockcraft.brewing import potion_of, seconds_of

            kind, _lv, _long, linger = potion_of(s[2])
            secs = int(seconds_of(s[2], s[0] == B.SPLASH_POTION))
            if kind and secs:
                lines.append(f"{secs // 60}:{secs % 60:02d}" + (" in a cloud" if linger else ""))
        return lines

    def item_tint(self, s: list) -> tuple | None:
        return colour_of(s[2]) if s[0] in (B.POTION, B.SPLASH_POTION) and s[2] else None


__all__ = ["STATIONS", "Stage2Mixin"]
