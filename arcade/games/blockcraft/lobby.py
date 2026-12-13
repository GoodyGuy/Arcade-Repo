"""BlockCraft online, the screens: the Multiplayer page (games found on this network, an address or a join code,
a name, a password), "Open to Friends" for a world, what the pause menu shows of an online game (what friends type,
who is here, their ping, Kick), the text chat, and the other players' name tags. The game itself is in online.py.
"""

from __future__ import annotations

import math
import time

import numpy as np
from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication

from app.arcade import net
from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import findmatch
from app.arcade.games.blockcraft import gui as G
from app.arcade.games.blockcraft.life import REALM_NAMES
from app.arcade.games.blockcraft.render import Renderer, item_boxes, layers, mob_boxes
from app.arcade.games.blockcraft.screens import Widget

_FIELD_MAX = {"f_addr": 64, "f_name": 16, "f_pass": 32, "f_hpass": 32, "chat": 120}
_PAGE_FIELDS = {"multi": ("f_addr", "f_name", "f_pass"), "hostopts": ("f_name", "f_hpass"), "chat": ("chat",)}
_HINTS = {"f_addr": "address or join code", "f_name": "your name", "f_pass": "password, if the game has one",
          "f_hpass": "password (leave empty for none)", "chat": "say something"}
YELLOW, RED, DIM = (255, 255, 120), (255, 110, 110), (170, 170, 170)
CHAT_SHOWN, CHAT_KEPT, CHAT_SECONDS = 8, 60, 10.0


def wrap(text: str, width: int) -> list[str]:
    """A line of text broken into lines no wider than ``width`` GUI pixels (a word too long is cut)."""
    out, line = [], ""
    for word in str(text).split():
        while G.text_width(word) > width and len(word) > 1:
            k = len(word) - 1
            while k > 1 and G.text_width(word[:k]) > width:
                k -= 1
            if line:
                out.append(line)
                line = ""
            out.append(word[:k])
            word = word[k:]
        trial = f"{line} {word}" if line else word
        if G.text_width(trial) <= width:
            line = trial
        else:
            out.append(line)
            line = word
    if line:
        out.append(line)
    return out


class _Held:
    """What another player holds, as a thing the renderer can draw: a small item at their hand."""

    age = 0.0

    def __init__(self, x: float, y: float, z: float, item: int, spin: float) -> None:
        self.at, self.item, self.spin = (x, y, z), [item, 1, 0], spin

    def lerp(self, _a: float) -> tuple:
        return self.at


class LobbyMixin:
    """Mixed into the game widget before the screens it adds to."""

    def _init_lobby(self) -> None:
        self.net_fields = {"f_addr": "", "f_name": "Player", "f_pass": "", "f_hpass": "", "chat": ""}
        self.finder = None
        self.lan: list = []  # the games found on this network
        self.sel_lan = -1
        self.host_opts = {"internet": False, "max": 8}
        self.hostopts_back = "select"
        self._host_pending = False  # the world being loaded is to be opened to friends when it stands
        self.chat_lines: list = []  # (when, text, colour)
        self._t_find = 0.0
        self._lan_click = (0.0, -1)
        self.mm = None  # FIND MATCH (findmatch.py): the matchmaker while it looks
        self.mm_host = None  # ... the line it opened for this player's world, while the world loads

    # --- what is kept between runs ------------------------------------------------------------------------------

    def net_prefs(self) -> dict:
        return {"name": self.net_fields["f_name"], "address": self.net_fields["f_addr"]}

    def load_net_prefs(self, d) -> None:  # noqa: ANN001
        from app.arcade.games.blockcraft.online import clean_text

        d = d if isinstance(d, dict) else {}
        self.net_fields["f_name"] = clean_text(d.get("name"), _FIELD_MAX["f_name"]) or "Player"
        self.net_fields["f_addr"] = clean_text(d.get("address"), _FIELD_MAX["f_addr"])

    # --- chat ---------------------------------------------------------------------------------------------------

    def chat_add(self, text: str, colour: tuple = (255, 255, 255)) -> None:
        if text:
            self.chat_lines = self.chat_lines[-(CHAT_KEPT - 1):] + [(time.monotonic(), str(text)[:200], colour)]

    def net_chat(self, name: str, text: str) -> None:
        """The host: a line somebody said, to everybody."""
        self.chat_add(f"<{name}> {text}")
        if self.net_role == "host":
            self.net.broadcast({"t": "chat", "n": name, "s": text})

    def net_note(self, text: str, local: bool = True) -> None:
        """The host: a notice (somebody came, went, died, reached a goal), to everybody."""
        if local:
            self.chat_add(text, YELLOW)
        if self.net_role == "host":
            self.net.broadcast({"t": "note", "s": text})

    def chat_send(self) -> None:
        from app.arcade.games.blockcraft.online import clean_text

        text = clean_text(self.net_fields["chat"])
        self.net_fields["chat"] = ""
        self.chat_close()
        if not text:
            return
        if self.net_role == "host":
            self.net_chat(self.my_name(), text)
        elif self.net_role == "join":
            self._say_host({"t": "chat", "s": text})

    def chat_open(self) -> None:
        self.overlay = "chat"
        self.focus_field = "chat"
        self.mouse_buttons = 0
        self.mining = None
        self.set_mouse_captured(False)

    def chat_close(self) -> None:
        if self.overlay == "chat":
            self.overlay = None
            self.focus_field = None
            self.capture_if_playing()

    # --- every frame --------------------------------------------------------------------------------------------

    def lobby_tick(self, _dt: float) -> None:
        findmatch.tick(self)
        if self.screen == "multi":
            now = time.monotonic()
            if self.finder is None:
                from app.arcade.games.blockcraft.online import GAME_ID

                self.finder = net.Finder(GAME_ID)
            if now - self._t_find > 0.25:
                self._t_find = now
                found = [g for g in self.finder.poll() if isinstance(g, dict)]
                # (a game on this very computer answers twice: keep the address a friend could use too)
                same = {(g.get("name"), g.get("port")) for g in found if not str(g.get("address", "")).startswith("127.")}
                self.lan = [g for g in found if not (str(g.get("address", "")).startswith("127.")
                                                     and (g.get("name"), g.get("port")) in same)][:12]
                if self.sel_lan >= len(self.lan):
                    self.sel_lan = -1
        elif self.finder is not None:
            self.finder.close()
            self.finder, self.lan, self.sel_lan = None, [], -1
        if self._host_pending and self.screen == "game" and self.player is not None:
            self._host_pending = False
            if not self.host_open(self.host_opts["internet"], self.net_fields["f_hpass"], self.host_opts["max"]):
                self.say(self.net_error or "Could not open the game to friends", 8.0)
            else:
                self.open_menu()  # (what friends type is shown there)
        elif self._host_pending and self.screen not in ("game", "generating"):
            self._host_pending = False

    # --- the pages' widgets -------------------------------------------------------------------------------------

    def _page(self) -> str:
        return (self.overlay or "") if self.screen == "game" else self.screen

    def widgets(self) -> list:
        out = super().widgets()
        gw, gh = self.gui_size()
        cx = gw // 2
        page = self._page()

        def button(id_: str, x: int, y: int, w: int, label: str, enabled: bool = True) -> None:
            out.append(Widget("button", id_, QRect(x, y, w, 20), label, enabled))

        def field(id_: str, x: int, y: int, w: int) -> None:
            text = self.net_fields[id_]
            out.append(Widget("field", id_, QRect(x, y, w, 20), "*" * len(text) if "pass" in id_ else text))

        if page == "title":
            for w in out:
                if w.id == "multi":
                    w.enabled = True
        elif page == "select":
            sel = 0 <= self.sel_world < len(self.worlds)
            for w in out:
                if w.id == "delete":
                    w.rect = QRect(cx + 4, gh - 28, 73, 20)
                elif w.id == "cancel":
                    w.rect = QRect(cx + 81, gh - 28, 73, 20)
            button("open_world", cx - 154, gh - 28, 150, "Open to Friends", sel)
        elif page == "multi":
            top = 24
            for i in range(min(len(self.lan), max(1, (gh - 182) // 26))):
                out.append(Widget("entry", f"lan:{i}", QRect(cx - 150, top + 2 + i * 26, 300, 24)))
            field("f_addr", cx - 150, gh - 94, 300)
            field("f_name", cx - 150, gh - 60, 145)
            field("f_pass", cx + 5, gh - 60, 145)
            find = "Cancel Find Match" if findmatch.searching(self) else "Find Match"
            button("m_find", cx - 150, gh - 130, 300, find)
            button("m_join", cx - 150, gh - 24, 96, "Join")
            button("m_host", cx - 48, gh - 24, 96, "Host a World...")
            button("m_back", cx + 54, gh - 24, 96, "Back")
        elif page == "joining":
            button("j_cancel", cx - 100, gh // 2 + 24, 200, "Cancel")
        elif page == "hostopts":
            on = "ON" if self.host_opts["internet"] else "OFF"
            button("h_scope", cx - 150, 44, 300, f"Open to the internet: {on}")
            field("f_name", cx - 150, 110, 145)
            field("f_hpass", cx + 5, 110, 145)
            button("h_max", cx - 150, 138, 145, f"Players: up to {self.host_opts['max']}")
            button("h_start", cx - 155, gh - 28, 150, "Open to Friends", bool(self.net_fields["f_name"].strip()))
            button("h_cancel", cx + 5, gh - 28, 150, "Cancel")
        elif page == "menu":
            ex = next((w for w in out if w.id == "exit"), None)
            if self.net_role == "join":
                for w in out:
                    if w.id == "quit_title":
                        w.label = "Disconnect"
            elif ex is not None:  # beside "Back to Arcade": open the world to friends, or close it again
                y = ex.rect.y()
                ex.rect = QRect(cx + 2, y, 98, 20)
                if self.net_role == "host":
                    button("net_stop", cx - 100, y, 98, "Close to Friends")
                else:
                    button("open_here", cx - 100, y, 98, "Open to Friends")
            if self.net_role == "host":
                x0 = cx + 106
                for i, row in enumerate(self._roster_now()[1:8]):
                    out.append(Widget("button", f"kick:{row[0]}", QRect(gw - 34, 64 + (i + 1) * 22, 30, 20), "Kick"))
                del x0
        elif page == "chat":
            field("chat", 2, gh - 16, gw - 4)
            out[-1].rect = QRect(2, gh - 16, gw - 4, 14)
        return out

    def _roster_now(self) -> list:
        """[pid, name, ping in ms, realm] of everybody, the host first."""
        if self.net_role == "host":
            peers = self.net.peers
            return [[0, self.my_name(), 0, self.dim]] + [
                [g.pid, g.name, int(peers[g.pid].ping * 1000) if g.pid in peers else 0,
                 g.dim or (g.going or {}).get("dim", "over")] for g in self.ghosts.values()]
        return self.roster

    # --- clicks and keys ----------------------------------------------------------------------------------------

    def net_widget(self, wid: str) -> bool:
        self.net_notice = ""
        if wid == "multi":
            self.screen, self.focus_field, self.net_error = "multi", "f_addr", ""
        elif wid.startswith("lan:"):
            i = int(wid[4:])
            if 0 <= i < len(self.lan):
                now = time.monotonic()
                again = self._lan_click[1] == i and now - self._lan_click[0] < 0.4
                self._lan_click = (now, i)
                self.sel_lan = i
                self.net_fields["f_addr"] = str(self.lan[i].get("address", ""))[:_FIELD_MAX["f_addr"]]
                if again:
                    self._join()
        elif wid == "m_find":
            if findmatch.searching(self):
                findmatch.stop(self)
            else:
                findmatch.begin(self)
        elif wid == "m_join":
            self._join()
        elif wid == "m_host":
            findmatch.stop(self)
            self.screen = "select"
            self.sel_world = 0 if self.worlds else -1
        elif wid == "m_back":
            findmatch.stop(self)
            self.screen = "title"
        elif wid == "j_cancel":
            self.net_close()
            self.screen = "multi"
        elif wid in ("open_world", "open_here"):
            self.hostopts_back = "select" if wid == "open_world" else "menu"
            self.net_error = ""
            self.focus_field = None
            if self.screen == "game":
                self.overlay = "hostopts"
            else:
                self.screen = "hostopts"
        elif wid == "h_scope":
            self.host_opts["internet"] = not self.host_opts["internet"]
        elif wid == "h_max":
            from app.arcade.games.blockcraft.online import MAX_PLAYERS

            self.host_opts["max"] = 2 if self.host_opts["max"] >= MAX_PLAYERS else self.host_opts["max"] + 1
        elif wid == "h_start":
            self._host_start()
        elif wid == "h_cancel":
            self.net_escape()
        elif wid == "net_stop":
            self.host_close()
            self.chat_add("Closed to friends", YELLOW)
        elif wid.startswith("kick:"):
            self.host_kick(int(wid[5:]))
        else:
            return False
        return True

    def _join(self) -> None:
        findmatch.stop(self)  # (one way in at a time)
        addr = self.net_fields["f_addr"]
        if not addr.strip():
            self.net_error = "Type an address or a join code, or pick a game from the list"
            return
        self.progress_changed.emit()  # (the name and the address typed are kept)
        self.join_start(addr, self.net_fields["f_pass"])  # (what was typed goes on as it is)

    def _host_start(self) -> None:
        if not self.net_fields["f_name"].strip():
            return
        if self.screen == "game":
            if self.host_open(self.host_opts["internet"], self.net_fields["f_hpass"], self.host_opts["max"]):
                self.overlay = "menu"
                self.progress_changed.emit()
        elif 0 <= self.sel_world < len(self.worlds):
            self._host_pending = True
            self.play_world(self.sel_world)

    def net_escape(self) -> bool:
        page = self._page()
        if self.screen == "multi":
            findmatch.stop(self)
            self.screen = "title"
        elif self.screen == "joining":
            self.net_close()
            self.screen = "multi"
        elif page == "hostopts":
            if self.screen == "game":
                self.overlay = "menu"
            else:
                self.screen = self.hostopts_back if self.hostopts_back == "select" else "title"
        elif page == "chat":
            self.net_fields["chat"] = ""
            self.chat_close()
        else:
            return False
        return True

    def _typing(self) -> str | None:
        """The field the keyboard writes into right now (None: none)."""
        page = self._page()
        if page == "chat":
            return "chat"
        return self.focus_field if self.focus_field in _PAGE_FIELDS.get(page, ()) else None

    def net_typed(self, ch: str) -> bool:
        field = self._typing()
        if field is None or self.paused or not ch or not ch.isprintable():
            return False
        self._type_into(field, ch)
        return True

    def _type_into(self, field: str, text: str) -> None:
        old = self.net_fields[field]
        text = "".join(c for c in text if c in G.GLYPHS or c == " ")
        self.net_fields[field] = (old + text)[:_FIELD_MAX[field]]

    def net_key(self, key: int, event) -> bool:  # noqa: ANN001
        page = self._page()
        if page in _PAGE_FIELDS:
            field = self._typing()
            ctrl = event is not None and bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            if key == Qt.Key.Key_Backspace and field:
                self.net_fields[field] = self.net_fields[field][:-1]
            elif key == Qt.Key.Key_V and ctrl and field:
                self._type_into(field, QApplication.clipboard().text().replace("\n", " ").replace("\r", ""))
            elif key == Qt.Key.Key_Tab:
                fields = _PAGE_FIELDS[page]
                self.focus_field = fields[(fields.index(field) + 1) % len(fields)] if field in fields else fields[0]
            elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if page == "multi":
                    self._join()
                elif page == "hostopts":
                    self._host_start()
                else:
                    self.chat_send()
            return True
        if self.screen == "joining":
            return True
        if self.screen == "game" and self.overlay is None and self.net_role and self.player is not None and \
                key in (Qt.Key.Key_T, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.chat_open()
            return True
        return False

    # --- painting -----------------------------------------------------------------------------------------------

    def _paint_widgets(self, p: QPainter) -> None:
        gw, gh = self.gui_size()
        page = self._page()
        if page == "multi":
            self._paint_multi(p, gw, gh)
        elif page == "joining":
            G.draw_text(p, gw / 2, gh / 2 - 20, "Joining the game...", align="center")
            G.draw_text(p, gw / 2, gh / 2 - 6, self.net_fields["f_addr"][:40], DIM, align="center")
        elif page == "hostopts":
            self._paint_hostopts(p, gw, gh)
        elif page == "menu" and self.net_role:
            self._paint_friends(p, gw, gh)
        elif page == "chat":
            self._paint_chat(p, gw, gh, True)
        super()._paint_widgets(p)
        for w in self.widgets():  # what goes into an empty field
            if w.kind == "field" and w.id in _HINTS and not self.net_fields.get(w.id) and self.focus_field != w.id:
                G.draw_text(p, w.rect.x() + 4, w.rect.y() + (w.rect.height() - 8) / 2, _HINTS[w.id], (110, 110, 110),
                            False)
        if page == "title" and self.net_notice:
            lines = wrap(self.net_notice, gw - 40)
            y = gh // 4 + 26 - 10 * len(lines)
            for i, line in enumerate(lines):
                w = G.text_width(line)
                p.fillRect(QRectF(gw / 2 - w / 2 - 3, y + i * 10 - 1, w + 6, 10), QColor(0, 0, 0, 150))
                G.draw_text(p, gw / 2, y + i * 10, line, RED, align="center")

    def _paint_multi(self, p: QPainter, gw: int, gh: int) -> None:
        cx = gw // 2
        G.draw_text(p, cx, 8, "Multiplayer", align="center")
        top, bottom = 22, gh - 136
        p.fillRect(QRect(0, top, gw + 1, bottom - top), QColor(0, 0, 0, 140))
        mx, my = self.mouse_gui
        if not self.lan:
            dots = "." * (int(time.monotonic() * 2) % 4)
            G.draw_text(p, cx, top + 16, f"Looking for games on this network{dots}", DIM, align="center")
            G.draw_text(p, cx, top + 30, "A friend's game on the internet: type its address or join code below",
                        (120, 120, 120), align="center")
        for w in self.widgets():
            if w.kind != "entry" or not w.id.startswith("lan:"):
                continue
            i = int(w.id[4:])
            g, r = self.lan[i], w.rect
            if i == self.sel_lan:
                p.fillRect(r, QColor(128, 128, 128))
                p.fillRect(r.adjusted(1, 1, -1, -1), QColor(0, 0, 0))
            elif r.contains(int(mx), int(my)):
                p.fillRect(r, QColor(255, 255, 255, 30))
            info = g.get("info") if isinstance(g.get("info"), dict) else {}
            G.blit_scaled(p, G.item_icon(B.GRASS if info.get("mode") != "creative" else B.DIAMOND_BLOCK, 40),
                          QRectF(r.x() + 2, r.y() + 2, 20, 20))
            name = _shown(g.get("name"), 24) or "A game"
            world = _shown(info.get("world"), 28) or "World"
            G.draw_text(p, r.x() + 26, r.y() + 3, f"{name}'s game")
            lock = "  (password)" if g.get("locked") else ""
            G.draw_text(p, r.x() + 26, r.y() + 13, f"{world}{lock}", (150, 150, 150))
            try:
                count = f"{int(g.get('players', 1))}/{int(g.get('max', 8))}"
            except (TypeError, ValueError):
                count = "?"
            G.draw_text(p, r.right() - 3, r.y() + 3, count, align="right")
            G.draw_text(p, r.right() - 3, r.y() + 13, _shown(g.get("address"), 24), (120, 120, 120), align="right")
        text, colour = findmatch.status(self)
        lines = wrap(text, 300)[:2]
        for i, line in enumerate(lines):
            G.draw_text(p, cx, gh - 136 - 10 * (len(lines) - i), line, colour, align="center")
        G.draw_text(p, cx - 150, gh - 104, "A friend's game: address or join code", DIM)
        G.draw_text(p, cx - 150, gh - 70, "Your name", DIM)
        G.draw_text(p, cx + 5, gh - 70, "Password", DIM)
        for i, line in enumerate(wrap(self.net_error, 300)[:2]):
            G.draw_text(p, cx, gh - 37 + i * 9 - (5 if len(self.net_error) > 50 else 0), line, RED, align="center")

    def _paint_hostopts(self, p: QPainter, gw: int, gh: int) -> None:
        from app.arcade.games.blockcraft.online import GAME_ID

        cx = gw // 2
        if self.screen == "game":
            p.fillRect(QRect(0, 0, gw + 1, gh + 1), QColor(16, 16, 16, 200))
            name = self.record.get("name", "World")
        else:
            name = self.worlds[self.sel_world].get("name", "World") if 0 <= self.sel_world < len(self.worlds) else ""
        G.draw_text(p, cx, 14, "Open to Friends", align="center")
        G.draw_text(p, cx, 26, f"'{str(name)[:28]}': up to {self.host_opts['max']} players build, fight and travel "
                    "together", DIM, align="center")
        port = getattr(self, "net_port", net.default_port(GAME_ID))
        if self.host_opts["internet"]:
            text = f"Uses the arcade's relay when one is set up, otherwise asks your router to open port {port}"
        else:
            text = "OFF: friends on this network (the same Wi-Fi or cable) find the game by themselves"
        for i, line in enumerate(wrap(text, 300)[:3]):
            G.draw_text(p, cx - 150, 68 + i * 9, line, DIM)
        G.draw_text(p, cx - 150, 100, "Your name", DIM)
        G.draw_text(p, cx + 5, 100, "Password", DIM)
        G.draw_text(p, cx + 5, 144, "The world goes on while you", (120, 120, 120))
        G.draw_text(p, cx + 5, 153, "are in a menu", (120, 120, 120))
        for i, line in enumerate(wrap(self.net_error, 300)[:2]):
            G.draw_text(p, cx, 166 + i * 9, line, RED, align="center")

    def _paint_friends(self, p: QPainter, gw: int, gh: int) -> None:
        """On the pause menu of an online game: what friends type (left), who is here (right)."""
        cx = gw // 2
        lw = cx - 110  # the room beside the menu's buttons
        x, y = 4, 58
        if self.net_role == "host":
            h = self.net
            G.draw_text(p, x, y, "Open to friends", YELLOW)
            y += 12
            if h.public:
                for line in wrap("Friends on the internet type this to join", lw):
                    G.draw_text(p, x, y, line, DIM)
                    y += 9
                big = 2 if G.text_width(h.public) * 2 <= lw else 1
                G.draw_text(p, x, y + 2, str(h.public), scale=big)
                y += 8 * big + 8
            for line in wrap(h.upnp, lw)[:5]:
                G.draw_text(p, x, y, line, (140, 140, 140))
                y += 9
            y += 4
            for line in wrap("Friends on this network find the game by themselves, or type", lw):
                G.draw_text(p, x, y, line, DIM)
                y += 9
            G.draw_text(p, x, y + 1, f"{net.local_ip()}:{h.port}")
            y += 14
            G.draw_text(p, x, y, "Password: " + ("yes" if h.password else "none"), (140, 140, 140))
        else:
            c = self.net
            world = _shown(c.info.get("world") if isinstance(c.info, dict) else "", 28)
            for line in wrap(f"Playing in {c.host_name or 'a friend'}'s world" + (f" '{world}'" if world else ""), lw):
                G.draw_text(p, x, y, line, YELLOW)
                y += 9
            G.draw_text(p, x, y + 3, f"Ping {int(c.ping * 1000)} ms", DIM)
        rows = self._roster_now()
        x0 = cx + 106
        most = self.net.max_players if self.net_role == "host" else max(len(rows), 1)
        G.draw_text(p, x0, 58, f"Players ({len(rows)}" + (f"/{most})" if self.net_role == "host" else ")"), YELLOW)
        for i, row in enumerate(rows[:8]):
            yy = 64 + i * 22 + 6
            G.draw_text(p, x0, yy, str(row[1])[:14])
            where = "" if row[3] == self.dim else REALM_NAMES.get(row[3], "")
            ping = "host" if row[0] == 0 else f"{row[2]} ms"
            G.draw_text(p, x0, yy + 9, f"{ping}  {where}".strip(), (140, 140, 140))

    def _paint_chat(self, p: QPainter, gw: int, gh: int, typing: bool) -> None:
        now = time.monotonic()
        lines = self.chat_lines[-CHAT_SHOWN:] if typing else \
            [c for c in self.chat_lines[-CHAT_SHOWN:] if now - c[0] < CHAT_SECONDS]
        y = gh - 30 - (12 if self.creative else 34)
        shown = []
        for when, text, colour in reversed(lines):
            fade = 1.0 if typing else min(1.0, (CHAT_SECONDS - (now - when)) / 2.0)
            for part in reversed(wrap(text, min(gw - 8, 300))):
                shown.append((part, colour, fade))
        for part, colour, fade in shown[:CHAT_SHOWN + 4]:
            p.fillRect(QRectF(2, y - 1, min(gw - 4, 304), 10), QColor(0, 0, 0, int(110 * fade)))
            p.setOpacity(fade)
            G.draw_text(p, 4, y, part, colour)
            p.setOpacity(1.0)
            y -= 10

    def _paint_hud(self, p: QPainter, gw: int, gh: int) -> None:
        super()._paint_hud(p, gw, gh)
        if self.net_role and not self.overlay and self.chat_lines:  # (not behind a menu or a chest)
            self._paint_chat(p, gw, gh, False)

    # --- the other players in the world -------------------------------------------------------------------------

    def _entity_boxes(self, a: float, eye: tuple, dist: float):  # noqa: ANN201
        out = super()._entity_boxes(a, eye, dist)
        if not self.others:
            return out
        origin = Renderer.origin(eye)
        rows = [out] if out is not None else []
        for o in self.others:
            if abs(o.x - eye[0]) > dist or abs(o.z - eye[2]) > dist:
                continue
            rows += self.player_rows(o, a, eye, origin)  # the figure, its armour, what it holds (gear.py)
        return np.concatenate(rows) if rows else None

    def _paint_world(self, p: QPainter) -> None:
        super()._paint_world(p)
        if not self.others or self.hide_hud:
            return
        w, h = self.width(), self.height()
        eye, yaw, pitch, roll, fov = getattr(self, "shown_cam", None) or (*self.camera(), float(self.opts.get("fov", 70)) *
                                                                         self.renderer.fov_scale)  # (stage 4: the picture's)
        M = Renderer.basis(yaw, pitch, roll)
        tan, aspect = math.tan(math.radians(fov) / 2), w / h
        o3 = np.array(eye)
        s = self.gs()
        p.save()
        p.scale(s, s)
        for o in self.others:
            if not o.name:
                continue
            q = M @ (np.array([o.x, o.y + (2.08 if not o.sneak else 1.9), o.z]) - o3)
            if q[2] < 0.4 or q[2] > 48:
                continue
            sx = (q[0] / q[2] / (tan * aspect) + 1) / 2 * w / s
            sy = (1 - q[1] / q[2] / tan) / 2 * h / s
            tw = G.text_width(o.name)
            p.fillRect(QRectF(round(sx - tw / 2) - 2, round(sy) - 10, tw + 3, 10), QColor(0, 0, 0, 90))
            G.draw_text(p, sx, sy - 9, o.name, (255, 255, 255) if not o.sneak else (170, 170, 170), False,
                        align="center")
        p.restore()


def _shown(v, limit: int) -> str:  # noqa: ANN001 - text another computer sent, made safe to draw
    from app.arcade.games.blockcraft.online import clean_text

    return clean_text(v, limit)


__all__ = ["LobbyMixin", "wrap"]
