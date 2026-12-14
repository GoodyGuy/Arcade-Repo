"""Who plays: the player's own character, the roster (the built-in characters and the player's own presets), the three
chairs of a game alone at the table (a character, a level and a style each) and the tables the player saved. No Qt
here. ``load`` checks everything field by field: a damaged or old save gives the defaults, never an error."""

from __future__ import annotations

import random
import re

from . import ai, avatar

ROSTER_MAX = 60  # presets of the player's own
TABLES_MAX = 12
CHAIR_SEATS = (1, 2, 3)  # the seats the chairs are: to your left, across (your partner), to your right
CHAIR_NAMES = ("Left", "Partner", "Right")
DEFAULT_CHAIRS = ("bill", "mabel", "rosa")
_ID = re.compile(r"u:\d{1,6}")


def _chair(raw, default: str, level: str = "normal") -> dict:  # noqa: ANN001
    raw = raw if isinstance(raw, dict) else {}
    who = raw.get("who") if isinstance(raw.get("who"), str) else default
    return {"who": who, "level": raw.get("level") if raw.get("level") in ai.LEVELS else level,
            "style": raw.get("style") if raw.get("style") in ai.STYLES else "balanced"}


class Cast:
    def __init__(self) -> None:
        self.me = avatar.clean_look(avatar.DEFAULT)  # the player's own character (its name is the player's)
        self.presets: list = []  # [{"id": "u:<n>", "look": look}], the player's own characters
        self.chairs = [_chair(None, c) for c in DEFAULT_CHAIRS]
        self.tables: list = []  # [{"name": str, "chairs": [chair, chair, chair]}]

    # --- the roster -------------------------------------------------------------------------------------------------

    def ids(self) -> list:
        return list(avatar.ROSTER_ORDER) + [p["id"] for p in self.presets]

    @staticmethod
    def built_in(cid: str) -> bool:
        return cid in avatar.BUILT_IN

    def _preset(self, cid: str) -> dict | None:
        return next((p for p in self.presets if p["id"] == cid), None)

    def look(self, cid: str) -> dict:
        """The look of character ``cid`` (Bill when there is no such character any more)."""
        if cid in avatar.BUILT_IN:
            return avatar.built_in(cid)
        p = self._preset(cid)
        return p["look"] if p is not None else avatar.built_in("bill")

    def name(self, cid: str) -> str:
        return self.look(cid)["name"]

    def unique_name(self, name: str, skip: str = "") -> str:
        """``name``, or with a number added when another character has it."""
        name = avatar.clean_text(name) or "Player"
        taken = {self.name(c) for c in self.ids() if c != skip}
        base, k = name, 2
        while name in taken:
            name = f"{base[:avatar.NAME_MAX - 3].rstrip()} {k}"
            k += 1
        return name

    def add(self, look: dict) -> str:
        """A new preset of the player's (its name made unique); its id ("" when the roster is full)."""
        if len(self.presets) >= ROSTER_MAX:
            return ""
        n = 1 + max((int(p["id"][2:]) for p in self.presets), default=0)
        look = avatar.clean_look(look)
        look["name"] = self.unique_name(look["name"])
        cid = f"u:{n}"
        self.presets.append({"id": cid, "look": look})
        return cid

    def duplicate(self, cid: str) -> str:
        return self.add(dict(self.look(cid)))

    def put(self, cid: str, look: dict) -> bool:
        """Change a preset of the player's (never a built-in one)."""
        p = self._preset(cid)
        if p is None:
            return False
        look = avatar.clean_look(look)
        look["name"] = self.unique_name(look["name"], skip=cid)
        p["look"] = look
        return True

    def delete(self, cid: str) -> bool:
        """Remove a preset of the player's; built-in characters stay. Chairs that had it get their usual one."""
        p = self._preset(cid)
        if p is None:
            return False
        self.presets.remove(p)
        for i, ch in enumerate(self.chairs):
            if ch["who"] == cid:
                ch["who"] = DEFAULT_CHAIRS[i]
        for t in self.tables:
            for i, ch in enumerate(t["chairs"]):
                if ch["who"] == cid:
                    ch["who"] = DEFAULT_CHAIRS[i]
        return True

    # --- the chairs -------------------------------------------------------------------------------------------------

    def chair_text(self, i: int) -> str:
        ch = self.chairs[i]
        return f"{self.name(ch['who'])}, {ai.LEVEL_NAMES[ch['level']]}, {ai.STYLE_NAMES[ch['style']]}"

    def step_chair(self, i: int, d: int) -> None:
        """The next (or last) character in the roster for chair ``i``."""
        ids = self.ids()
        cur = self.chairs[i]["who"]
        k = ids.index(cur) if cur in ids else 0
        self.chairs[i]["who"] = ids[(k + d) % len(ids)]

    def randomise(self, rng: random.Random) -> None:
        """Three different characters from the roster, each with a style of its own (the levels stay)."""
        for ch, who in zip(self.chairs, rng.sample(self.ids(), 3), strict=False):
            ch["who"] = who
            ch["style"] = rng.choice(ai.STYLES)

    def save_table(self) -> str:
        name = ", ".join(self.name(ch["who"]) for ch in self.chairs)[:40]
        self.tables = [t for t in self.tables if t["name"] != name]
        self.tables.insert(0, {"name": name, "chairs": [dict(ch) for ch in self.chairs]})
        del self.tables[TABLES_MAX:]
        return name

    def load_table(self, i: int) -> bool:
        if not 0 <= i < len(self.tables):
            return False
        ids = self.ids()
        self.chairs = [_chair(ch, DEFAULT_CHAIRS[k]) for k, ch in enumerate(self.tables[i]["chairs"])]
        for k, ch in enumerate(self.chairs):
            if ch["who"] not in ids:
                ch["who"] = DEFAULT_CHAIRS[k]
        return True

    def delete_table(self, i: int) -> None:
        if 0 <= i < len(self.tables):
            del self.tables[i]

    # --- saving ------------------------------------------------------------------------------------------------------

    def to_dict(self) -> dict:
        return {"me": self.me, "presets": self.presets, "chairs": self.chairs, "tables": self.tables}

    def load(self, d, level: str = "normal") -> None:  # noqa: ANN001 - anything (an old or damaged save)
        """From ``to_dict``'s; an old save (no characters yet) gets the usual three at ``level``."""
        self.__init__()
        level = level if level in ai.LEVELS else "normal"
        d = d if isinstance(d, dict) else {}
        self.me = avatar.clean_look(d.get("me"))
        raw = d.get("presets")
        seen: set = set()
        for p in raw[:ROSTER_MAX] if isinstance(raw, list) else []:
            if isinstance(p, dict) and isinstance(p.get("id"), str) and _ID.fullmatch(p["id"]) \
                    and p["id"] not in seen and isinstance(p.get("look"), dict):
                seen.add(p["id"])
                look = avatar.clean_look(p["look"])
                self.presets.append({"id": p["id"], "look": look})
        ids = set(self.ids())
        raw = d.get("chairs")
        raw = raw if isinstance(raw, list) and len(raw) == 3 else [None] * 3
        self.chairs = [_chair(c, DEFAULT_CHAIRS[i], level) for i, c in enumerate(raw)]
        for i, ch in enumerate(self.chairs):
            if ch["who"] not in ids:
                ch["who"] = DEFAULT_CHAIRS[i]
        raw = d.get("tables")
        for t in raw[:TABLES_MAX] if isinstance(raw, list) else []:
            if isinstance(t, dict) and isinstance(t.get("chairs"), list) and len(t["chairs"]) == 3:
                chairs = [_chair(c, DEFAULT_CHAIRS[i]) for i, c in enumerate(t["chairs"])]
                for i, ch in enumerate(chairs):
                    if ch["who"] not in ids:
                        ch["who"] = DEFAULT_CHAIRS[i]
                self.tables.append({"name": avatar.clean_text(t.get("name"), 40) or "A table", "chairs": chairs})


__all__ = ["CHAIR_NAMES", "CHAIR_SEATS", "Cast", "DEFAULT_CHAIRS", "ROSTER_MAX", "TABLES_MAX"]
