"""Text chat for online games: what a line may hold, the list of lines each player keeps, the line being typed and
the host's limit on how fast one player may talk.

The host relays every line (online.py): a line to ALL goes to everybody, a TEAM line only to that team. Nothing a
peer sends is trusted: ``clean`` is run on the host when a line comes in and again on every machine that shows one.
"""
from __future__ import annotations

import time
import unicodedata

CHAT_MAX = 120  # characters in one line
KEEP = 40  # lines remembered
SHOW = 6  # lines drawn while nobody types
FADE = 9.0  # seconds a line stays up
SCOPES = ("all", "team", "sys")


def clean(v, limit: int = CHAT_MAX) -> str:  # noqa: ANN001 - anything a peer sent
    """A chat line out of whatever came: text only, no control or format characters, no line breaks, one space
    between words, at most ``limit`` characters. Not text: empty."""
    if not isinstance(v, str):
        return ""
    v = v[:limit * 8]  # never work through a megabyte somebody sent
    out = []
    for ch in v:
        cat = unicodedata.category(ch)
        if cat[0] == "C" or cat in ("Zl", "Zp"):  # control, format (direction overrides), surrogates, private use
            ch = " "
        out.append(ch)
    return " ".join("".join(out).split())[:limit].strip()


class Log:
    """The lines one player has: [name, team (-1: nobody's), text, scope, time it came]."""

    def __init__(self) -> None:
        self.lines: list = []

    def add(self, name: str, team: int, text: str, scope: str) -> None:
        self.lines.append([name, team, text, scope if scope in SCOPES else "all", time.monotonic()])
        del self.lines[:-KEEP]

    def recent(self, everything: bool = False) -> list:
        """The lines to draw, oldest first, each with how strongly (0-1)."""
        now = time.monotonic()
        out = []
        for ln in self.lines[-(10 if everything else SHOW):]:
            age = now - ln[4]
            k = 1.0 if everything else min(max((FADE - age) / 1.5, 0.0), 1.0)
            if k > 0.0:
                out.append((ln, k))
        return out


class Box:
    """The line being typed."""

    def __init__(self) -> None:
        self.open = False
        self.text = ""
        self.scope = "team"

    def start(self) -> None:
        self.open, self.text, self.scope = True, "", "team"  # a new line is for the team until Tab says otherwise

    def close(self) -> None:
        self.open, self.text = False, ""

    def toggle(self) -> None:
        self.scope = "all" if self.scope == "team" else "team"

    def type(self, s: str) -> None:
        """Add typed (or pasted) characters; what is not printable is dropped."""
        self.text = (self.text + "".join(ch for ch in s if unicodedata.category(ch)[0] != "C"))[:CHAT_MAX]

    def back(self) -> None:
        self.text = self.text[:-1]


class Limit:
    """The host's limit for one player: four lines at once, then one every 1.5 seconds."""
    BURST, EVERY = 4.0, 1.5

    def __init__(self) -> None:
        self.left = self.BURST
        self.at = time.monotonic()

    def take(self) -> bool:
        now = time.monotonic()
        self.left = min(self.left + (now - self.at) / self.EVERY, self.BURST)
        self.at = now
        if self.left < 1.0:
            return False
        self.left -= 1.0
        return True
