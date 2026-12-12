"""What lasts a while on a player: the effects of brews, stings and ink (speed, poison, night sight ...).

``game.effects`` is {name: [seconds left, level]} of the player this game shows. Alone, that is all. Online the host
keeps a copy for every joined player too (it decides blows and who the creatures see) and tells them by an "eff"
message; each game works its own player's effects out on its own body."""

from __future__ import annotations

from PySide6.QtCore import QRectF

from app.arcade.games.blockcraft import gui as G
from app.arcade.games.blockcraft import render as R
from app.arcade.games.blockcraft.entities import TICK

# name: (what the HUD calls it, colour, a 5x5 sign, is it a good one)
EFFECTS = {
    "healing": ("Healing", (236, 70, 90), ".#.#.#####.###...#.......", True),
    "regeneration": ("Regeneration", (240, 130, 180), ".#.#.#####.###...#...#.#.", True),
    "speed": ("Speed", (120, 200, 250), "#..#..#..#..#..#.#..#.#..", True),
    "slowness": ("Slowness", (110, 120, 150), ".###.#...##...#.###......", False),
    "strength": ("Strength", (200, 60, 50), "..#...###.#####.###..#.#.", True),
    "weakness": ("Weakness", (120, 110, 100), ".....#####.....#####.....", False),
    "leaping": ("Leaping", (110, 230, 110), "..#...###.#.#.#..#....#..", True),
    "water_breathing": ("Water Breathing", (70, 130, 230), ".##..#..#.#..#..##......#", True),
    "night_vision": ("Night Sight", (60, 80, 200), ".###.#.#.##.###.#.#.###..", True),
    "fire_resistance": ("Fire Ward", (250, 150, 50), "..#...##..####.####..##..", True),
    "invisibility": ("Unseen", (200, 200, 220), ".###.#...##...##...#.###.", True),
    "slow_falling": ("Featherfall", (240, 240, 210), "#.....#.....#.....#.....#", True),
    "haste": ("Haste", (250, 220, 70), "###....#...###...#.....#.", True),
    "poison": ("Poison", (110, 170, 50), ".###.#.#.######.#.#..#.#.", False),
    "stoneskin": ("Stoneskin", (150, 150, 160), "#####.#.######.#.######..", True),
    "lodestar": ("Lodestar", (190, 120, 240), "..#...#.#.#...#.#.#...#..", True),
    "blind": ("Inked", (30, 26, 40), "######.#.######.###.#.#.#", False),
}
MAX_SECONDS = 1800.0
_icons: dict = {}


def icon(name: str):  # noqa: ANN201 - a QImage
    """The 9x9 sign of an effect for the HUD (drawn once)."""
    img = _icons.get(name)
    if img is None:
        _label, colour, sign, _good = EFFECTS[name]
        dark = tuple(c // 3 for c in colour)
        rows = ["#" * 9, "#" + "o" * 7 + "#"] + ["#o" + "".join("x" if c == "#" else "o" for c in sign[k * 5:k * 5 + 5]) +
                                                 "o#" for k in range(5)] + ["#" + "o" * 7 + "#", "#" * 9]
        light = tuple(min(255, c + 110) for c in colour) if sum(colour) < 300 else (20, 16, 24)
        img = _icons[name] = G._sprite(rows, {"#": dark, "o": colour, "x": light})
    return img


def clean(data) -> dict:  # noqa: ANN001 - what a save (or the host) says of a player's effects
    out = {}
    if isinstance(data, list):
        for row in data[:24]:
            if isinstance(row, list) and len(row) == 3 and row[0] in EFFECTS and type(row[1]) in (int, float) and \
                    type(row[2]) is int and 0 < row[1] <= MAX_SECONDS and row[1] == row[1]:
                out[row[0]] = [float(row[1]), max(1, min(row[2], 5))]
    return out


class EffectsMixin:
    """Mixed into the game: the effects on the player, what they do, their signs on the HUD."""

    effects: dict = {}  # (the game's own dict is made in ``_reset_effects``)
    _night_sight = False

    def _reset_effects(self) -> None:
        self.effects = {}

    def has(self, name: str) -> int:
        """The level of an effect on the player (0: not on them)."""
        e = self.effects.get(name)
        return e[1] if e else 0

    def add_effect(self, name: str, seconds: float, level: int = 1) -> None:
        if name not in EFFECTS:
            return
        if name == "healing":  # at once, and no more
            if self.health > 0:
                self.health = min(20.0, self.health + 6.0 * level)
            return
        old = self.effects.get(name)
        if old is None or level > old[1] or (level == old[1] and seconds > old[0]):
            self.effects = {**self.effects, name: [min(float(seconds), MAX_SECONDS), max(1, min(int(level), 5))]}

    def clear_effects(self, bad_only: bool = False) -> None:
        self.effects = {n: e for n, e in self.effects.items() if bad_only and EFFECTS[n][3]}

    def fireproof(self) -> bool:
        return bool(self.has("fire_resistance")) or super().fireproof()

    def blow(self, dmg: float, m) -> float:  # noqa: ANN001 - a blow at a creature: how hard, with what is on the player
        dmg = super().blow(dmg, m)
        return max(0.5, dmg + 3.0 * self.has("strength") - 2.0 * self.has("weakness"))

    def dig_scale(self, t: float, b: int) -> float:
        t = super().dig_scale(t, b)
        k = self.has("haste")
        return t / (1.0 + 0.3 * k) if k else t

    def damage(self, amount: float, cause: str = "") -> None:
        k = self.has("stoneskin")
        if k and cause in ("mob", "explosion", "fall"):
            amount *= max(0.3, 1.0 - 0.25 * k)
        super().damage(amount, cause)

    def game_tick(self) -> None:
        p, fx = self.player, self.effects
        p.pace = (1.0 + 0.2 * self.has("speed")) * max(0.3, 1.0 - 0.15 * self.has("slowness"))
        p.leap = 0.1 * self.has("leaping")
        p.slowfall = bool(self.has("slow_falling"))
        p.seen = 3.0 if self.has("invisibility") else 18.0
        super().game_tick()
        if fx:
            t = self.tick_count
            if "poison" in fx and t % 25 == 0 and self.health > 1:
                self.hurt_cool = 0.0
                self.damage(1, "poison")
            if "regeneration" in fx and t % max(10, 50 // fx["regeneration"][1]) == 0 and 0 < self.health < 20:
                self.health = min(20.0, self.health + 1)
            if "water_breathing" in fx:
                self.air = 300
            if "slow_falling" in fx:
                p.fall = 0.0
            out = {}
            for name, (left, level) in fx.items():
                if left - TICK > 0:
                    out[name] = [left - TICK, level]
            self.effects = out
        for other in self._others() if hasattr(self, "_others") else ():  # the host's copies of the joined players'
            theirs = other.own.get("effects")
            if theirs:
                other.own["effects"] = {n: [s - TICK, lv] for n, (s, lv) in theirs.items() if s - TICK > 0}
                other.body.seen = 3.0 if "invisibility" in theirs else 18.0
        night = "night_vision" in self.effects
        if night != self._night_sight:
            self._night_sight = night
            R.set_gamma(1.0 if night else float(self.opts.get("gamma", 0.5)))

    def _store_extras(self, r: dict) -> None:
        super()._store_extras(r)
        r["effects"] = [[n, round(e[0], 1), e[1]] for n, e in self.effects.items()]

    def _load_extras(self, r: dict) -> None:
        super()._load_extras(r)
        self.effects = clean(r.get("effects"))

    def _paint_hud(self, p, gw: int, gh: int) -> None:  # noqa: ANN001
        super()._paint_hud(p, gw, gh)
        if "blind" in self.effects:  # ink in the eyes: a dark ring that closes in
            from PySide6.QtGui import QColor, QRadialGradient

            k = min(1.0, self.effects["blind"][0] / 1.0)
            grad = QRadialGradient(gw / 2, gh / 2, max(gw, gh) * 0.6)
            grad.setColorAt(0.0, QColor(8, 6, 14, int(150 * k)))
            grad.setColorAt(0.25, QColor(8, 6, 14, int(235 * k)))
            grad.setColorAt(1.0, QColor(8, 6, 14, int(255 * k)))
            p.fillRect(QRectF(0, 0, gw, gh), grad)
        y = 4
        for name, (left, level) in sorted(self.effects.items()):
            label = EFFECTS[name][0] + ("" if level < 2 else " " + ("", "I", "II", "III", "IV", "V")[level])
            p.drawImage(QRectF(gw - 13, y, 9, 9), icon(name))
            G.draw_text(p, gw - 16, y + 1, f"{label}  {int(left) // 60}:{int(left) % 60:02d}",
                        (255, 255, 255) if EFFECTS[name][3] else (255, 150, 140), align="right")
            y += 11


__all__ = ["EFFECTS", "EffectsMixin", "clean", "icon"]
