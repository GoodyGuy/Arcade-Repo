"""The creative inventory's search: a box at the top of the panel (and a tab with a magnifying glass above it) that
keeps only the items whose names hold what was typed, any case, any part of a word ("glass" finds every glass block
and pane). The box has the keys while it is focused (letters and numbers are typed, not taken as E or a hotbar slot);
opening the inventory focuses it; a click anywhere else lets go; Esc clears what was typed, then closes."""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import gui as G

QUERY_MAX = 32
_BOX = (110, 4, 134, 12)  # the search box (x, y, width, height) from the panel's corner
_TAB = (222, -19, 26, 22)  # the search tab, standing on the panel's top edge
_SHOWN = 45  # palette slots on screen (five rows of nine)


def matching(query: str) -> list[int]:
    """The creative items whose names hold ``query`` (any case; all of them for an empty query)."""
    q = query.strip().lower()
    if not q:
        return list(B.CREATIVE_ITEMS)
    return [item for item in B.CREATIVE_ITEMS if q in B.item_name(item).lower()]


class CreativeMixin:
    creative_query = ""
    creative_focus = False
    _creative_found: tuple = ("", None)

    def _creative_open(self) -> bool:
        return self.screen == "game" and self.overlay == "inventory" and self.creative

    def creative_items(self) -> list[int]:
        """What the palette shows: every creative item, or those the search finds."""
        q, found = self._creative_found
        if found is None or q != self.creative_query or len(B.CREATIVE_ITEMS) != self.__dict__.get("_creative_n"):
            found = matching(self.creative_query)
            self._creative_found = (self.creative_query, found)
            self._creative_n = len(B.CREATIVE_ITEMS)
        return found

    def creative_rows(self) -> int:
        """How far the palette scrolls (rows past the first five)."""
        return max(0, math.ceil(len(self.creative_items()) / 9) - _SHOWN // 9)

    def _creative_set(self, text: str) -> None:
        self.creative_query = text[:QUERY_MAX]
        self.creative_scroll = 0.0

    # --- hooks the game calls ----------------------------------------------------------------------------------

    def net_overlay(self, name: str) -> bool:
        if name == "inventory" and self.creative:
            self.creative_focus = True  # (the box has the keys as the inventory opens)
        return super().net_overlay(name)

    def net_escape(self) -> bool:
        if self._creative_open() and self.creative_query:  # Esc clears what was typed first, then closes
            self._creative_set("")
            self.creative_focus = True
            return True
        return super().net_escape()

    def station_key(self, key: int, event) -> bool:  # noqa: ANN001
        if not (self._creative_open() and self.creative_focus):
            return super().station_key(key, event)
        if key == Qt.Key.Key_Backspace:
            self._creative_set(self.creative_query[:-1])
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Tab):
            self.creative_focus = False
        else:
            text = event.text() if event is not None else ""
            text = "".join(c for c in text if c.isprintable() and (c in G.GLYPHS or c == " "))
            if text:
                self._creative_set(self.creative_query + text)
        return True  # (while it is focused every key is the box's: no E, no hotbar keys)

    def creative_click(self, gx: float, gy: float) -> bool:
        """A click in the creative inventory: in the box or on the tab it focuses the box (True: nothing more to
        do); anywhere else the box lets go of the keys and the click goes on as usual."""
        if not self._creative_open():
            return False
        ox, oy = self.panel_origin()
        hit = any(QRect(ox + x, oy + y, w, h).contains(int(gx), int(gy)) for x, y, w, h in (_BOX, _TAB))
        self.creative_focus = hit
        return hit

    def paint_creative_search(self, p: QPainter, ox: int, oy: int) -> None:
        """The tab, the box (what was typed, a blinking caret while focused) and, when nothing matches, a word."""
        tx, ty, tw, th = _TAB
        p.drawImage(QRectF(ox + tx, oy + ty, tw, th), G.panel_image(tw, th))
        p.fillRect(QRect(ox + tx + 3, oy - 3, tw - 6, 6), QColor(198, 198, 198))  # (one with the panel)
        cx, cy = ox + tx + tw / 2 - 1.5, oy + ty + 9.5
        pen = QPen(QColor(64, 64, 64))
        pen.setWidthF(1.6)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), 4.0, 4.0)
        p.drawLine(QPointF(cx + 3.0, cy + 3.0), QPointF(cx + 6.5, cy + 6.5))
        p.setPen(Qt.PenStyle.NoPen)
        bx, by, bw, bh = _BOX
        box = QRect(ox + bx, oy + by, bw, bh)
        p.fillRect(box, QColor(255, 255, 255) if self.creative_focus else QColor(160, 160, 160))
        p.fillRect(box.adjusted(1, 1, -1, -1), QColor(0, 0, 0))
        text = self.creative_query
        while text and G.text_width(text) > bw - 10:  # (a long search shows its end)
            text = text[1:]
        if text:
            G.draw_text(p, ox + bx + 3, oy + by + 2, text, (255, 255, 255), False)
        elif not self.creative_focus:
            G.draw_text(p, ox + bx + 3, oy + by + 2, "Search...", (128, 128, 128), False)
        if self.creative_focus and int(time.monotonic() * 2.5) % 2 == 0:
            x = ox + bx + 3 + (G.text_width(text) + 1 if text else 0)
            p.fillRect(QRect(int(x), oy + by + 2, 1, 8), QColor(224, 224, 224))
        if not self.creative_items():
            G.draw_text(p, ox + 90, oy + 58, "No items match", (64, 64, 64), False, align="center")


__all__ = ["QUERY_MAX", "CreativeMixin", "matching"]
