"""EUCHRE: the arcade widget. You sit at a round table in a warm room with three players (the computer's, or friends
online), your five cards fanned in front of you.

The game itself is ``table.Table`` (the judge): alone at the table it runs here; online it runs on the host
(``online.HostLink``) and a joined game (``online.ClientLink``) shows what the host sends. Either way this widget
follows the table's public events with ``scene.Scene`` (where every card and every arm is, and how they move), draws
that with ``gfx.Renderer`` (OpenGL, offscreen) and paints the menus, names, bubbles and buttons over it with
``hud.Hud`` in the widget's own pixels. Who sits at the table (the player's own character, the roster, the three chairs
and their levels and styles) is ``cast.Cast``; the creator and the other character screens are screens.py."""

from __future__ import annotations

import logging
import random
import time

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication

from app.arcade import audio, net
from app.arcade.base import ArcadeGame, font

from . import ai, avatar, cast, findmatch, gfx, hud, online, rooms, rules, screens, sounds
from .scene import Scene
from .table import PACES, TURN_TIMES, Seat, Table, pace_of

K = Qt.Key
log = logging.getLogger(__name__)
FIELD_MAX = {"name": online.NAME_MAX, "net_name": online.NAME_MAX, "net_pass": 24, "net_addr": 64,
             "cname": avatar.NAME_MAX}
CHAR_SCREENS = ("creator", "roster", "setup")
ACT_PHASES = ("bid1", "bid2", "discard", "play")


def default_settings() -> dict:
    # pace: how quickly the computer plays (table.PACES); top: the view from above the table (this computer only);
    # room: where the table is (rooms.py: a room's id, or "random" for a new one each game)
    return {"name": "You", "level": "normal", "target": 10, "stick": True, "pace": "normal", "hints": True, "quality": 1,
            "top": False, "room": rooms.DEFAULT}


class EuchreGame(ArcadeGame):
    game_id = "euchre"
    title = "EUCHRE"
    subtitle = "Cards at a round table"
    description = ("Sit down at a round table in a warm, lamp-lit room with Bill, Mabel and Rosa for a game of euchre: "
                   "you and Mabel, across from you, against the other two. Order up, pick it up, name trump, go alone, "
                   "and take three tricks of five. Make your own character and choose who you play against, how well "
                   "and how boldly. Play friends online too: the computer fills the empty chairs.")
    controls = (("Mouse", "Click a card to play it"), ("1-5", "Play a card (1-6 to discard)"), ("P", "Pass"),
                ("O", "Order up / pick it up"), ("C D H S", "Name trump"), ("A", "Go alone (on / off)"),
                ("V", "View from above (on / off)"), ("L", "Hold: the last trick"),
                ("Space", "Next hand / skip the deal"), ("T", "Chat (online)"), ("Esc", "Menu"))
    accent = "#2f8a5b"
    _thumb: dict = {}

    def __init__(self, parent=None) -> None:  # noqa: ANN001
        super().__init__(parent)
        self.settings = default_settings()
        self.stats = {"played": 0, "won": 0}
        self.cast = cast.Cast()
        self.edit: screens.Editor | None = None  # the creator's character being changed
        self.portraits = screens.Portraits()
        self.roster_sel = "bill"
        self.roster_page = 0
        self.roster_sure = False
        self.rng = random.Random()
        self.drag: str | None = None  # "orbit" (the creator's character), "ed_sv" / "ed_hue" (the colour picker)
        self._drag_at = (0.0, 0.0)
        self._react_until = 0.0
        self._react_n = 0
        self.saved_table: dict | None = None
        self.room = rooms.DEFAULT  # the room played in last (or now): the chosen one, or the one "random" picked
        self.screen = "title"
        self.table: Table | None = None  # the game alone at the table (online: link.table on the host)
        self.link = None  # online.HostLink / online.ClientLink
        self.mm = None  # FIND MATCH (findmatch.py): the matchmaker while it looks, hosts or is joined
        self.mm_note = ("", 0.0)  # (a line about the host, until when it shows)
        self.resit = False  # a new link took over the table: sit down afresh once its game is there
        self.me = 0
        self.view: dict | None = None
        self.scene = Scene(0)
        self.scene.sync({"counts": [0, 0, 0, 0], "hand": [], "phase": "title"})
        self.renderer = gfx.Renderer(self.settings["quality"])
        self.gl_error = ""
        self.hud = hud.Hud()
        self.seen = 0
        self.bubbles: dict = {}
        self.toasts: list = []
        self.alone = False
        self.focus: str | None = None
        self.net_name = "Player"
        self.net_addr = ""
        self.net_pass = ""
        self.net_internet = False
        self.net_error = ""
        self.net_port = online.PORT  # (tests use other ports)
        self.lan: list = []
        self.finder: net.Finder | None = None
        self.lobby_pick = -1
        self.chat_open = False
        self.chat_text = ""
        self.result_at: float | None = None
        self._sched: list = []
        self._room_on = False
        self._my_turn = False
        self._hint_key = None
        self._hint = None
        self._counted = -1
        self._asked = -1
        self._flick = 0
        self._hint_rng = random.Random(7)
        self.peek_key = False  # L held: the last trick is shown
        self.peek_click = False  # ... or its button clicked (until clicked again)
        sounds.build(self.sfx)
        self._bg_last = time.perf_counter()
        self._bg = QTimer(self)  # online, the game goes on for the others while the arcade has it paused
        self._bg.setInterval(16)
        self._bg.timeout.connect(self._bg_step)

    # --- saving ---------------------------------------------------------------------------------------------------------

    def save_state(self) -> dict:
        tbl = self.saved_table
        if self.link is None and self.table is not None:
            tbl = self.table.to_dict() if self.table.game.phase != "over" else None
        out = {"version": 1, "settings": dict(self.settings), "stats": dict(self.stats),
               "net": {"name": self.net_name, "address": self.net_addr}, "cast": self.cast.to_dict()}
        if tbl is not None:
            out["table"] = tbl
        return out

    def load_state(self, data: dict) -> None:
        data = data if isinstance(data, dict) else {}
        sett = data.get("settings") if isinstance(data.get("settings"), dict) else {}
        for k, v in default_settings().items():
            val = sett.get(k, v)
            if isinstance(v, bool):
                self.settings[k] = val if isinstance(val, bool) else v
            elif isinstance(v, int):
                self.settings[k] = val if isinstance(val, int) and not isinstance(val, bool) else v
            else:
                self.settings[k] = val if isinstance(val, str) else v
        st = self.settings
        st["name"] = online.clean_name(st["name"]) if st["name"] != "You" else "You"
        if st["level"] not in ai.LEVELS:
            st["level"] = "normal"
        if st["target"] not in rules.TARGETS:
            st["target"] = 10
        st["pace"] = pace_of(st["pace"] if "pace" in sett else sett.get("fast", False))  # (old saves: "fast")
        st["quality"] = min(max(st["quality"], 0), 2)
        self.renderer.quality = st["quality"]
        st["room"] = rooms.clean_choice(st["room"])  # (an old save has none: the parlor)
        self.room = st["room"] if st["room"] != rooms.RANDOM else rooms.DEFAULT
        stats = data.get("stats") if isinstance(data.get("stats"), dict) else {}
        for k in ("played", "won"):
            n = stats.get(k, 0)
            self.stats[k] = n if isinstance(n, int) and not isinstance(n, bool) and 0 <= n < 10 ** 7 else 0
        self.stats["won"] = min(self.stats["won"], self.stats["played"])
        try:
            self.cast.load(data.get("cast"), st["level"])  # (an old save: the usual three at its level)
        except Exception:  # noqa: BLE001 - characters are never worth losing the rest of a save
            log.warning("Euchre: the saved characters could not be read", exc_info=True)
            self.cast = cast.Cast()
        nt = data.get("net") if isinstance(data.get("net"), dict) else {}
        self.net_name = online.clean_name(nt.get("name", "Player"))
        self.net_addr = online.clean(nt.get("address", ""), FIELD_MAX["net_addr"])
        self.saved_table = None
        self.new_scene()
        tbl = data.get("table")
        if isinstance(tbl, dict):
            try:
                Table.from_dict(tbl)  # an old or damaged game is dropped here, not when Continue is clicked
                self.saved_table = tbl
            except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                log.info("Euchre: the saved game could not be read and was left out")

    @classmethod
    def summary(cls, data: dict) -> str:
        try:
            tbl = (data or {}).get("table")
            if isinstance(tbl, dict):
                sc = tbl["game"]["scores"]
                return f"Game in progress: {int(sc[0])} - {int(sc[1])}"
            st = (data or {}).get("stats") or {}
            if int(st.get("played", 0)):
                return f"Won {int(st.get('won', 0))} of {int(st.get('played', 0))} games"
        except (TypeError, ValueError, KeyError, IndexError, AttributeError):
            pass
        return "New game"

    @classmethod
    def paint_thumbnail(cls, p: QPainter, rect, t: float) -> None:  # noqa: ANN001
        hud.thumbnail(p, rect, t, cls._thumb)

    # --- starting and leaving ------------------------------------------------------------------------------------------

    def _seats(self) -> list:
        c = self.cast
        out = [Seat(self.settings["name"], True, look=self.my_look())]
        for ch in c.chairs:
            lk = c.look(ch["who"])
            out.append(Seat(lk["name"], False, ch["level"], style=ch["style"], look=lk))
        return out

    def my_look(self, name: str | None = None) -> dict:
        """The player's own character, under ``name`` (else the name in the settings)."""
        return dict(self.cast.me, name=name or self.settings["name"])

    def new_scene(self, seat: int = 0) -> None:
        """A new 3D scene for the screen as it is (the table seen from ``seat``, or the creator's character)."""
        self.scene = Scene(seat)
        if self.screen == "table" and self.settings["top"]:
            self.scene.top = self.scene.top_goal = 1.0  # (sitting down: already above the table)
        if self.screen == "creator":
            self.scene.mode = "creator"
            self.scene.sync({"counts": [0, 0, 5, 0], "hand": [], "phase": "title"})
        elif self.screen != "table":
            self.scene.sync({"counts": [0, 0, 0, 0], "hand": [], "phase": "title"})
        self._looks_now()

    def _seat_looks(self) -> list:
        """The character in each seat now (None: that chair's usual one)."""
        if self.screen == "creator" and self.edit is not None:
            return [None, None, self.edit.look, None]
        link = self.link
        if link is not None:
            looks = list(link.seat_looks())
            if link.is_host or self.screen == "table":
                mine = self.me if self.screen == "table" else link.my_seat
                if 0 <= mine < 4 and looks[mine] is None:
                    looks[mine] = self.my_look(link.name)
            return looks
        if self.table is not None:
            return [s.look for s in self.table.seats]
        return [self.my_look()] + [self.cast.look(ch["who"]) for ch in self.cast.chairs]

    def _looks_now(self) -> None:
        """Give the scene's bodies the characters they should be (only what changed is put together again)."""
        if self.link is None and self.mm is not None:
            return  # (FIND MATCH: the line is moving to another host; everybody stays as they were meanwhile)
        try:
            looks = self._seat_looks()
            for i, lk in enumerate(looks):
                if lk is None:
                    if self.screen == "creator":
                        continue
                    lk = self.my_look() if i == self.me and self.link is None else \
                        avatar.built_in(avatar.SEAT_DEFAULTS[i])
                if self.scene.bodies[i].key != avatar.key_of(lk):
                    self.scene.set_look(i, avatar.build(lk))
        except Exception:  # noqa: BLE001 - a character that cannot be put together is left as it was
            log.warning("Euchre: a character could not be shown", exc_info=True)

    def creator_react(self) -> None:
        """The creator's character puts the cards down and cheers (a sample of how they react to a won hand)."""
        sc = self.scene
        sc.sync({"counts": [0, 0, 0, 0], "hand": [], "phase": "title"})
        self._react_n += 1
        sc.bodies[2].react = (sc.t, 1 if self._react_n % 2 else -1)  # a won hand, then a lost one
        self._react_until = sc.t + 2.6

    def room_now(self) -> str:
        """Where the table is now: online, the host's room for everybody; else this computer's."""
        link = self.link
        if link is not None:
            return rooms.clean(link.opts.get("room") if link.is_host else link.room)
        if self.screen == "rooms":  # (the picker: the room under the pointer is shown behind it)
            hov = self.hud.hover.partition(":")[2] if self.hud.hover.startswith("room:") else ""
            if hov in rooms.ROOMS:
                return hov
        return self.room

    def _pick_room(self) -> str:
        """The room for a new game: the one chosen, or a new one (not the last) when the choice is "random"."""
        self.room = rooms.pick(self.settings["room"], self.rng, self.room)
        return self.room

    def new_game(self) -> None:
        st = self.settings
        self._pick_room()
        self._leave_link()
        self.table = Table(self._seats(), st["target"], st["stick"], st["pace"], hints=st["hints"])
        self.saved_table = None
        self._sit(0)
        self.progress_changed.emit()

    def continue_game(self) -> None:
        if self.saved_table is None:
            return
        try:
            self.table = Table.from_dict(self.saved_table)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError):
            self.saved_table = None
            self.toast("That saved game could not be read")
            return
        self.table.pace = self.settings["pace"]
        self.table.seats[0].name = self.settings["name"]
        self.table.seats[0].look = self.my_look()
        self.saved_table = None
        self._pick_room()
        self._leave_link()
        self._sit(0)

    def _sit(self, seat: int) -> None:
        """At the table, in ``seat``: a new scene seen from there."""
        self.me = seat
        self.screen = "table"
        self.edit = None
        self.new_scene(seat)
        self.view = None
        self.seen = 0
        self.bubbles.clear()
        self.result_at = None
        self.alone = False
        self._sched.clear()
        self._hint_key = None
        self._counted = -1
        self._asked = -1
        self.screen = "table"
        self.lobby_pick = -1
        self.resit = False
        self._close_finder()

    def to_title(self) -> None:
        if self.link is None and self.table is not None and self.table.game.phase != "over":
            self.saved_table = self.table.to_dict()
        self.table = None
        self._leave_link()
        self.screen = "title"
        self.view = None
        self.me = 0
        self.new_scene()
        self.progress_changed.emit()

    def stop(self) -> None:
        self._bg.stop()
        self._leave_link()
        self._close_finder()
        super().stop()
        self.renderer.close()

    # --- online ---------------------------------------------------------------------------------------------------------

    def open_online(self) -> None:
        self.screen = "online"
        self.net_error = ""
        if self.finder is None:
            self.finder = net.Finder(online.GAME_ID)

    def _close_finder(self) -> None:
        if self.finder is not None:
            self.finder.close()
            self.finder = None
        self.lan = []

    def host(self) -> None:
        self.net_name = online.clean_name(self.net_name)
        link = online.HostLink(self.net_name, port=self.net_port, internet=self.net_internet, password=self.net_pass,
                               look=self.my_look(self.net_name))
        link.set_opt("pace", self.settings["pace"])  # (the host's pace is everybody's)
        link.set_opt("room", self._pick_room())  # (and the host's room)
        if link.error:
            self.net_error = f"Could not host: {link.error}"
            link.close()
            return
        self._leave_link()
        self.link = link
        link.set_roster([(cid, self.cast.look(cid)) for cid in self.cast.ids()])
        self.table = None
        self.screen = "lobby"
        self.lobby_pick = -1
        self.progress_changed.emit()

    def join(self, address: str | None = None) -> None:
        addr = (address if address is not None else self.net_addr).strip()
        if not addr:
            self.net_error = "Type the host's address (or a join code), or pick a table from the list"
            return
        self.net_name = online.clean_name(self.net_name)
        self._leave_link()
        if address is not None:
            self.net_addr = addr
        self.link = online.ClientLink(addr, self.net_name, self.net_pass, look=self.my_look(self.net_name))
        if self.link.state == "closed":
            self.net_error = self.link.error
            self.link = None
            return
        self.net_error = ""
        self.screen = "lobby"
        self.progress_changed.emit()

    def _leave_link(self) -> None:
        if self.mm is not None:
            findmatch.stop(self)  # (its host or client closes with it: under FIND MATCH the others carry on)
        if self.link is not None:
            try:
                self.link.close()
            except Exception:  # noqa: BLE001 - leaving must never fail
                log.debug("Euchre: closing the link", exc_info=True)
            self.link = None
        self.chat_open = False
        self.chat_text = ""

    def leave_online(self, why: str = "") -> None:
        self._leave_link()
        self.table = None
        self.view = None
        self.me = 0
        self.open_online()
        self.new_scene()
        self.net_error = why

    def lobby_now(self) -> dict | None:
        link = self.link
        if link is None:
            return None
        if link.is_host:
            return link.lobby(link.my_seat)
        return link.lobby_view

    def people(self) -> list:
        link = self.link
        if link is None:
            return []
        if link.is_host:
            return link.players()
        return link.people or [(link.name, "")]

    def turn_time(self) -> int:
        lv = self.lobby_now()
        return lv["opts"]["turn"] if lv else 60

    def _tick_online(self, dt: float) -> None:
        link = self.link
        link.tick(dt)
        if link.is_host:
            for note in link.notes:
                self.toast(note)
            link.notes.clear()
            if link.table is not None and (self.screen != "table" or self.resit):
                self._sit(link.my_seat)
            elif link.table is None and self.screen == "table":
                self.screen = "lobby"
                self.view = None
                self.me = 0
                self.new_scene()
            return
        if link.state == "closed":
            if self.mm is not None:
                return  # (FIND MATCH: the matchmaker moves the line to the next host)
            why = link.error or "The connection to the host was lost"
            self.leave_online(why)
            self.toast(why)
            return
        if link.refusal:
            self.toast(link.refusal)
            link.refusal = ""
            self._asked = -1  # refused: the move may be made again
        tree = link.tree or {}
        if tree.get("mode") == "game" and link.game_view is not None:
            seat = link.my_seat
            if self.screen != "table" or seat != self.me or self.resit:
                self._sit(seat)
        elif tree.get("mode") == "lobby" and self.screen == "table":
            self.screen = "lobby"
            self.view = None
            self.me = 0
            self.new_scene()
            link.events.clear()

    # --- the frame -------------------------------------------------------------------------------------------------------

    def tick(self, dt: float) -> None:
        self._sound_upkeep()
        if self.mm is not None:
            findmatch.tick(self)
        if self.link is not None:
            self._tick_online(dt)
        elif self.table is not None and self.screen == "table":
            self.table.tick(dt)
        if self.finder is not None and self.screen == "online":
            self.lan = self.finder.poll()
        if self.screen == "table":
            self._feed()
            self._ui_state()
            self.scene.ov_goal = 1.0 if self.summary_shown() else 0.0  # the whole table, you too, between hands
            self.scene.top_goal = 1.0 if self.settings["top"] else 0.0
        self._looks_now()
        if self.screen == "creator" and self._react_until and self.scene.t > self._react_until:
            self._react_until = 0.0  # the cards back in hand
            self.scene.sync({"counts": [0, 0, 5, 0], "hand": [], "phase": "title"})
        self.scene.update(dt)
        now = self.scene.t
        due = [n for t, n in self._sched if t <= now]
        if due:
            self._sched = [(t, n) for t, n in self._sched if t > now]
            for n in due[:6]:
                self.sfx.play(n)
        self.toasts = [x for x in self.toasts if time.monotonic() - x[1] < 6.0]

    def _bg_step(self) -> None:
        now = time.perf_counter()
        dt, self._bg_last = min(now - self._bg_last, 0.1), now
        if (self.link is None and self.mm is None) or not self._paused or self._failed or dt <= 0.0:
            return
        self.time += dt
        self.tick(dt)
        self.update()

    def _sound_upkeep(self) -> None:
        want = not self._paused and not audio.is_muted()
        if want and not self._room_on:
            self.sfx.play("room")
            self._room_on = True
        elif not want and self._room_on:
            self.sfx.stop("room")
            self._room_on = False

    def on_pause(self) -> None:
        self._sound_upkeep()
        self.peek_key = False  # (L may be let go while the menu is up)
        if self.link is not None or self.mm is not None:
            self._bg_last = time.perf_counter()
            self._bg.start()

    def on_resume(self) -> None:
        self._bg.stop()

    def _current(self) -> tuple:
        """(this seat's view, the events not yet shown) from wherever the game runs."""
        link = self.link
        if link is None or link.is_host:
            t = self.table if link is None else link.table
            if t is None:
                return None, []
            v = link.view(self.me) if link is not None else t.view(self.me)
            return v, t.since(self.seen)
        v = link.game_view
        if v is None:
            return None, []
        ready = [e for e in link.events if e["i"] <= v["serial"]]
        link.events = [e for e in link.events if e["i"] > v["serial"]]  # (they wait for the view that follows them)
        return v, [e for e in ready if e["i"] > self.seen]

    def _feed(self) -> None:
        v, evs = self._current()
        if v is None:
            return
        for ev in evs:
            self._event(ev, v)
            self.seen = max(self.seen, ev["i"])
        self.scene.check(v)
        self.scene.turn = v["turn"]
        self.view = v

    def _later(self, delay: float, name: str) -> None:
        self._sched.append((self.scene.t + delay, name))

    def _event(self, ev: dict, v: dict) -> None:
        sc = self.scene
        sc.event(ev, v)
        k = ev["k"]
        names = v["names"]
        if k == "deal":
            self.sfx.play("shuffle")
            self._later(0.25, "chip")
            self.result_at = None
            self.alone = False
            self.bubbles.clear()
            for when, _c, slot, _d, _a in sc.pending:
                if slot[0] == "hand":
                    self._flick += 1
                    self._later(when - sc.t + 0.05, f"flick{self._flick % 3}")
        elif k == "bid":
            seat = ev.get("seat", 0)
            self.bubbles[seat] = (ev.get("say", "Pass"), sc.t)
            if ev.get("say") == "Pass":
                self._later(0.28 if seat != self.me else 0.0, "knock")
            else:
                self._later(0.1, "chip")
        elif k == "pickup":
            self._later(0.2, "flick0")
        elif k == "discard":
            self._later(0.3, "place1")
        elif k == "play":
            self._flick += 1
            self._later(0.34 if ev.get("seat") == self.me else 0.48, f"place{self._flick % 3}")
        elif k == "trick":
            take = sc.take
            self._later((take[3] - sc.t if take else 1.0) + 0.03, "gather")
        elif k == "hand":
            self.result_at = max(sc.t + 1.7, sc.gather_end + 0.35)  # (after the last trick is gathered)
            mine = ev.get("team") == rules.team(self.me)
            self._later(self.result_at - sc.t - 0.1, "win" if mine else "lose")
        elif k == "game":
            hand_no = v.get("hand_no", 0)
            if self._counted != hand_no:
                self._counted = hand_no
                self.stats["played"] += 1
                if ev.get("winner") == rules.team(self.me):
                    self.stats["won"] += 1
                    self._later(2.0, "game_won")
                self.progress_changed.emit()
        elif k == "misdeal":
            self.result_at = sc.t + 0.8
        elif k == "note":
            self.toast(ev.get("text", ""))
        elif k == "timeout":
            seat = ev.get("seat", -1)
            if seat == self.me:
                self.toast("Your time ran out: the computer moved for you")
            elif 0 <= seat < 4:
                self.toast(f"{names[seat]} ran out of time: the computer moved for them")
        elif k == "new_game":
            self.result_at = None
            self.bubbles.clear()

    def toast(self, text: str) -> None:
        if text:
            self.toasts.append((str(text)[:120], time.monotonic()))
            del self.toasts[:-5]

    # --- what the HUD asks -----------------------------------------------------------------------------------------------

    def ui_scale(self) -> float:
        w, h = max(self.width(), 320), max(self.height(), 240)
        return min(max(min(h / 1080.0, w / 1700.0), 0.5), 2.2)

    def my_turn(self) -> bool:
        v = self.view
        return v is not None and v["turn"] == self.me and v["phase"] in ACT_PHASES and not v.get("busy") \
            and not self.scene_busy() and self._asked != v["serial"] and (self.link or self.table) is not None

    def scene_busy(self) -> bool:
        return self.scene.t < self.scene.deal_until

    def peek(self) -> list | None:
        """The last trick, when it is asked for (L held, or its button): [(seat, card), ...] as played, and who took
        it. Only cards everybody saw (a finished trick is public)."""
        v = self.view
        if not (self.peek_key or self.peek_click) or not self.can_peek():
            return None
        last = v["played"][-1]
        return [[(int(sc), int(c)) for sc, c in last[1]], int(last[2])]

    def can_peek(self) -> bool:
        v = self.view
        return v is not None and v["phase"] == "play" and bool(v.get("played")) and not self.summary_shown()

    def toggle_top(self) -> None:
        self.settings["top"] = not self.settings["top"]  # (kept in the save; nothing is sent online)
        self.sfx.play("tick")
        self.progress_changed.emit()

    def skip_deal(self) -> bool:
        """The deal shown at once (alone at the table, play goes on at once; online only the picture skips)."""
        if not self.scene.skip_deal():
            return False
        self._sched = [(t, n) for t, n in self._sched if not n.startswith("flick")]
        if self.link is None and self.table is not None:
            self.table.skip_deal()
        return True

    def summary_shown(self) -> bool:
        v = self.view
        return v is not None and v["phase"] in ("done", "over") and (self.result_at is None or
                                                                     self.scene.t >= self.result_at)

    def hints_on(self) -> bool:
        v = self.view
        return bool(self.settings["hints"] and v is not None and v.get("hints", True))

    def hint_action(self) -> tuple | None:
        """What the Normal computer player would do in my place (None: hints off, or not my turn)."""
        v = self.view
        if not self.hints_on() or not self.my_turn():
            return None
        key = (v["hand_no"], v["phase"], v["turn"], len(v["trick"]), len(v["bids"]), tuple(v["hand"]), len(v["played"]))
        if key != self._hint_key:
            self._hint_key = key
            try:
                self._hint = ai.choose(v, self.me, "normal", self._hint_rng)
            except Exception:  # noqa: BLE001 - a hint is never worth a crash
                log.debug("Euchre hint", exc_info=True)
                self._hint = None
        return self._hint

    def status_line(self) -> str:
        v = self.view
        if v is None or self.summary_shown():
            return ""
        me, ph, names = self.me, v["phase"], v["names"]
        if v["out"] == me and ph == "play":
            return f"{names[rules.partner(me)]} is going alone: you sit this hand out"
        if self.scene_busy() and ph == "bid1":
            return "You deal" if v["dealer"] == me else f"{names[v['dealer']]} deals"
        if not self.my_turn():
            return ""
        if ph in ("bid1", "bid2"):
            if ph == "bid1":
                up = rules.long_name(v["up"])
                line = f"Pick up the {up}, or pass" if v["dealer"] == me else f"Order up the {up}, or pass"
            else:
                line = "Stick the dealer: you must name trump" if v["stick"] and v["dealer"] == me else \
                    "Name trump, or pass"
            hint = self.hint_action()
            if hint is not None:
                hw = "pass" if hint[0] == "pass" else ("pick it up" if v["dealer"] == me else "order it up") \
                    if hint[0] == "order" else rules.SUIT_NAMES[hint[1]].lower()
                line += f"   \u00b7   Hint: {hw}{', alone' if hint[0] != 'pass' and hint[-1] else ''}"
            return line
        if ph == "discard":
            return "You picked it up: click a card to discard"
        if ph == "play":
            if not v["trick"]:
                return "Your lead: play any card"
            led = rules.eff_suit(v["trick"][0][1], v["trump"])
            name = rules.SUIT_NAMES[led].lower()
            if any(rules.eff_suit(c, v["trump"]) == led for c in v["hand"]):
                return f"Your turn: follow {name}"
            return f"Your turn: no {name}, so play any card"
        return ""

    def hand_words(self, res: dict) -> tuple:
        v = self.view
        names = v["names"]
        me = self.me
        kind = res.get("kind", "made")
        if kind == "misdeal":
            return "Everybody passed", "A new deal: the deal moves to the left"
        team, pts = res.get("team", 0), res.get("points", 0)
        tn = rules.TEAM_NAMES[team if team in (0, 1) else 0]
        maker = res.get("maker", 0)
        who = "You" if maker == me else names[maker if 0 <= maker < 4 else 0]
        trump = res.get("trump", -1)
        called = f"{who} called {rules.SUIT_NAMES[trump].lower()}" if 0 <= trump < 4 else who
        if res.get("alone"):
            called += ", alone"
        tr = res.get("tricks", [0, 0])
        tricks = f"tricks {tr[rules.team(me)]} - {tr[1 - rules.team(me)]}"
        if kind == "euchre":
            return f"Euchred!  {tn} +{pts}", f"{called}  ·  {tricks}"
        if kind == "alone_march":
            return f"{tn} took all five alone!  +{pts}", f"{called}  ·  {tricks}"
        if kind == "march":
            return f"{tn} took all five!  +{pts}", f"{called}  ·  {tricks}"
        return f"{tn} made it, {pts} point{'s' if pts != 1 else ''}", f"{called}  ·  {tricks}"

    def _ui_state(self) -> None:
        sc, v = self.scene, self.view
        mine = self.my_turn()
        if mine and not self._my_turn:
            self.sfx.play("turn", 0.8)
        self._my_turn = mine
        if v is None:
            sc.legal, sc.hint = set(), -1
            return
        if mine and v["phase"] == "play":
            sc.legal = set(rules.legal_cards(v["hand"], v["trick"], v["trump"]))
        else:
            sc.legal = set()
        act = self.hint_action() if mine and v["phase"] in ("play", "discard") else None
        sc.hint = act[1] if act is not None and len(act) == 2 and isinstance(act[1], int) else -1
        if not mine:
            sc.hover = -1

    # --- moves ----------------------------------------------------------------------------------------------------------

    def act(self, a: tuple) -> None:
        if not self.my_turn():
            return
        if self.link is not None:
            self.link.request(a)
            self._asked = self.view["serial"]  # one request per state of the table: the host's answer comes next
            why = ""
        else:
            why = self.table.request(self.me, a)
        if why:
            self.toast(why)
        elif a[0] in ("order", "call", "pass"):
            self.alone = False

    def ready(self) -> None:
        if self.view is None or self.view["phase"] != "done" or (self.link or self.table) is None:
            return
        if self.link is not None:
            self.link.ready()
        else:
            self.table.set_ready(self.me)
        self.sfx.play("tick")

    def play_index(self, i: int) -> None:
        """The i-th card of my hand as shown (left to right)."""
        faces = [f for f, _ in self.scene.hand_cards()]
        v = self.view
        if v is None or not 0 <= i < len(faces) or not self.my_turn():
            return
        c = faces[i]
        if v["phase"] == "play":
            if c in rules.legal_cards(v["hand"], v["trick"], v["trump"]):
                self.act(("play", c))
            else:
                self.toast("You must follow suit")
        elif v["phase"] == "discard":
            self.act(("discard", c))

    def _bid(self, what: str) -> None:
        v = self.view
        if not self.my_turn() or v["phase"] not in ("bid1", "bid2"):
            return
        if what == "pass":
            if v["phase"] == "bid2" and v["stick"] and v["dealer"] == self.me:
                self.toast("Stick the dealer: you must name a suit")
                return
            self.act(("pass",))
        elif what == "order" and v["phase"] == "bid1":
            self.act(("order", self.alone))
        elif what == "alone":
            self.alone = not self.alone
            self.sfx.play("tick")

    def _call(self, s: int) -> None:
        v = self.view
        if self.my_turn() and v["phase"] == "bid2" and 0 <= s < 4:
            if s == rules.suit(v["turned_down"]):
                self.toast(f"{rules.SUIT_NAMES[s]} was turned down")
                return
            self.act(("call", s, self.alone))

    # --- buttons --------------------------------------------------------------------------------------------------------

    def button(self, bid: str) -> None:
        if not bid:
            return
        self.sfx.play("tick")
        kind, _, arg = bid.partition(":")
        st = self.settings
        if self.focus is not None and kind != "field":
            self._leave_field()
        if screens.click(self, kind, arg):
            if self.screen in ("title", "roster", "setup") and self.edit is None:
                self._looks_now()
            return
        if kind == "field":
            self.focus = arg
        elif kind == "lvl" and arg in ai.LEVELS:
            st["level"] = arg
        elif kind in ("target", "quality") and arg.isdigit():
            n = int(arg)
            if kind == "target" and n in rules.TARGETS:
                st["target"] = n
            elif kind == "quality" and 0 <= n <= 2:
                st["quality"] = n
                self.renderer.quality = n
        elif kind in ("stick", "hints"):
            st[kind] = arg == "1"
        elif kind == "pace" and arg in PACES:
            st["pace"] = arg
        elif kind == "top":
            self.toggle_top()
        elif kind == "rooms":
            self.screen = "rooms"
        elif kind == "room":
            st["room"] = rooms.clean_choice(arg)
            if st["room"] != rooms.RANDOM:
                self.room = st["room"]
            self.screen = "title"
        elif kind == "peek":
            self.peek_click = not self.peek_click
        elif kind == "deal":
            self.new_game()
        elif kind == "continue":
            self.continue_game()
        elif kind == "online":
            self.open_online()
        elif kind == "back":
            self._close_finder()
            self.screen = "title"
        elif kind == "internet":
            self.net_internet = arg == "1"
        elif kind == "host":
            self.host()
        elif kind == "join":
            self.join()
        elif kind == "find":
            findmatch.begin(self)
        elif kind == "lan" and arg.isdigit() and int(arg) < len(self.lan):
            self.join(str(self.lan[int(arg)].get("address", "")))
        elif kind == "leave":
            self.leave_online()
        elif kind in ("seat", "lvup", "lvdown", "start", "who", "sty") or kind.startswith("o_"):
            self._lobby_button(kind, arg)
        elif kind == "bid":
            self._bid(arg)
        elif kind == "call" and arg.isdigit():
            self._call(int(arg))
        elif kind == "next":
            self.ready()
        elif kind == "again":
            if self.link is None and self.table is not None:
                self.table.restart()
            elif self.link is not None and self.link.is_host and self.link.table is not None:
                self.link.table.restart()
        elif kind == "quit":
            if self.link is None:
                self.to_title()
            elif self.link.is_host:
                self.link.back_to_lobby()
                if self.mm is not None:
                    self.mm.ended()  # (the lobby takes new players again; its countdown starts over)
            else:
                self.leave_online()
        if kind in ("lvl", "target", "quality", "stick", "pace", "hints", "room"):
            self.progress_changed.emit()

    def _lobby_button(self, kind: str, arg: str) -> None:
        link = self.link
        if link is None or not link.is_host:
            return
        if kind == "start":
            if self.mm is not None:
                self.mm.start_now()  # (FIND MATCH: the countdown drops to three seconds; the best host deals)
            else:
                link.start()
            return
        if kind == "who":
            i_s, _, d = arg.partition(":")
            if i_s.isdigit() and d in ("-1", "1"):
                link.step_ai(int(i_s), int(d))
            return
        if kind == "sty" and arg.isdigit() and int(arg) < 4:
            styles = ai.STYLES
            link.set_style(int(arg), styles[(styles.index(link.ai[int(arg)]["style"]) + 1) % len(styles)])
            return
        if not arg.lstrip("-").isdigit() and kind in ("seat", "lvup", "lvdown"):
            return
        if kind == "seat":
            i = int(arg)
            if self.lobby_pick < 0:
                self.lobby_pick = i
            else:
                link.swap(self.lobby_pick, i)
                self.lobby_pick = -1
        elif kind in ("lvup", "lvdown"):
            i = int(arg)
            levels = ai.LEVELS
            k = levels.index(link.levels[i]) + (1 if kind == "lvup" else -1)
            link.set_level(i, levels[k % len(levels)])
        else:
            key = kind[2:]
            value = (arg == "1") if key in ("stick", "hints") else (int(arg) if arg.isdigit() else None)
            link.set_opt(key, value)

    # --- typing ---------------------------------------------------------------------------------------------------------

    def _field_text(self, f: str) -> str:
        if f == "cname":
            return self.edit.look["name"] if self.edit is not None else ""
        return self.settings["name"] if f == "name" else getattr(self, f)

    def _put(self, f: str, text: str) -> None:
        text = "".join(ch for ch in text if ch.isprintable())[:FIELD_MAX[f]]
        if f == "name":
            self.settings["name"] = text
        elif f == "cname":
            if self.edit is not None:
                self.edit.look["name"] = text
        else:
            setattr(self, f, text)

    def _leave_field(self) -> None:
        f = self.focus
        self.focus = None
        if f == "name":
            self.settings["name"] = online.clean_name(self.settings["name"])
        elif f == "cname" and self.edit is not None:
            self.edit.look["name"] = avatar.clean_text(self.edit.look["name"]) or "Player"
        elif f == "net_name":
            self.net_name = online.clean_name(self.net_name)
        self.progress_changed.emit()

    def _type(self, key: int, event, cur: str) -> str | None:  # noqa: ANN001
        """The text after a key; None when the key ends the typing."""
        if key in (K.Key_Return, K.Key_Enter, K.Key_Tab):
            return None
        if key == K.Key_Backspace:
            return cur[:-1]
        if event is not None and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if key == K.Key_V:
                clip = (QApplication.clipboard().text() or "").strip()
                return cur + (clip.splitlines()[0] if clip else "")
            return cur
        return cur + (event.text() if event is not None else "")

    # --- input ----------------------------------------------------------------------------------------------------------

    def handle_escape(self) -> bool:
        if self.focus is not None:
            self._leave_field()
            return True
        if self.chat_open:
            self.chat_open = False
            self.chat_text = ""
            return True
        if self.lobby_pick >= 0:
            self.lobby_pick = -1
            return True
        if self.peek_click and self.screen == "table":
            self.peek_click = False
            return True
        if self.screen == "creator" and self.edit is not None:
            if self.edit.pick:
                self.edit.pick = ""
            else:
                screens.finish(self)  # (what was changed is kept: Undo and Reset are in the creator)
            return True
        if self.screen in ("roster", "setup", "rooms"):
            self.screen = "title"
            return True
        if self.screen == "online":
            self._close_finder()
            self.screen = "title"
            return True
        if self.screen == "lobby":
            self.leave_online()
            return True
        return False

    def key_pressed(self, key: int, event) -> None:  # noqa: ANN001
        if self.focus is not None:
            got = self._type(key, event, self._field_text(self.focus))
            if got is None:
                f = self.focus
                self._leave_field()
                if f == "net_addr" and key in (K.Key_Return, K.Key_Enter):
                    self.join()
            else:
                self._put(self.focus, got)
            return
        if self.chat_open:
            got = self._type(key, event, self.chat_text)
            if got is None:
                if key in (K.Key_Return, K.Key_Enter) and self.link is not None and self.chat_text.strip():
                    self.link.say(self.chat_text)
                self.chat_open = False
                self.chat_text = ""
            else:
                self.chat_text = got[:online.CHAT_MAX]
            return
        if self.link is not None and key == K.Key_T and self.screen in ("table", "lobby"):
            self.chat_open = True
            self.chat_text = ""
            return
        if self.screen == "title":
            if key in (K.Key_Return, K.Key_Enter, K.Key_Space):
                self.new_game()
            return
        if self.screen == "table" and key == K.Key_V:
            self.toggle_top()
            return
        if self.screen != "table" or self.view is None:
            return
        v = self.view
        if key == K.Key_L:
            self.peek_key = True
            return
        if key in (K.Key_Space, K.Key_Return, K.Key_Enter) and self.skip_deal():
            return
        if self.summary_shown():
            if key in (K.Key_Space, K.Key_Return, K.Key_Enter, K.Key_N):
                if v["phase"] == "done":
                    self.ready()
                elif self.link is None or self.link.is_host:
                    self.button("again")
            return
        if K.Key_1 <= key <= K.Key_6:
            self.play_index(key - K.Key_1)
        elif key == K.Key_P:
            self._bid("pass")
        elif key == K.Key_O:
            self._bid("order")
        elif key == K.Key_A:
            self._bid("alone")
        elif key in (K.Key_C, K.Key_D, K.Key_H, K.Key_S):
            self._call((K.Key_C, K.Key_D, K.Key_H, K.Key_S).index(key))

    def key_released(self, key: int, event) -> None:  # noqa: ANN001
        if key == K.Key_L:
            self.peek_key = False

    def mouse_moved(self, pos: QPointF) -> None:
        x, y = pos.x(), pos.y()
        if self.drag in ("ed_sv", "ed_hue"):
            screens.pick_at(self, self.drag, x, y)
            return
        if self.drag == "orbit":
            o = self.scene.orbit
            o[0] -= (x - self._drag_at[0]) * 0.008
            o[1] = min(max(o[1] + (y - self._drag_at[1]) * 0.004, -0.25), 0.7)
            self._drag_at = (x, y)
            return
        self.hud.hover = self.hud.hit(x, y)
        over = bool(self.hud.hover)
        if self.screen == "table":
            if not self.summary_shown():
                self.scene.aim(x / max(self.width(), 1), y / max(self.height(), 1))
            i = self.scene.pick(x, y) if not self.hud.hover else -1
            self.scene.hover = i if self.my_turn() else -1
            over = over or (i >= 0 and self.my_turn())
        self.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)

    def mouse_pressed(self, button: Qt.MouseButton, pos: QPointF) -> None:
        if button != Qt.MouseButton.LeftButton:
            return
        x, y = pos.x(), pos.y()
        self.hud.layout(self, self.width(), self.height())
        bid = self.hud.hit(x, y)
        if bid in ("ed_sv", "ed_hue"):  # the colour picker: drag in it
            self.drag = bid
            screens.pick_at(self, bid, x, y)
            return
        if bid:
            self.button(bid)
            return
        if self.focus is not None:
            self._leave_field()
        if self.screen == "creator" and self.edit is not None:
            if self.edit.pick:
                self.edit.pick = ""
            elif x > screens.creator_panel(self.width(), self.height(), self.ui_scale()).right():
                self.drag = "orbit"  # turn the character round
                self._drag_at = (x, y)
            return
        if self.screen == "table" and self.skip_deal():
            return
        if self.screen == "table" and self.my_turn() and self.view["phase"] in ("play", "discard"):
            i = self.scene.pick(x, y)
            if i >= 0:
                self.play_index(i)

    def mouse_released(self, button: Qt.MouseButton, pos: QPointF) -> None:
        self.drag = None

    def wheel(self, steps: int) -> None:
        if self.screen == "creator":
            o = self.scene.orbit
            o[2] = min(max(o[2] * (0.9 ** steps), 0.75), 2.4)

    # --- painting -------------------------------------------------------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802, ANN001
        p = QPainter(self)
        w, h = self.width(), self.height()
        dpr = self.devicePixelRatioF() if self.isVisible() else 1.0
        self.scene.set_view(w, h)
        if not self.gl_error:
            try:
                fr = gfx.Frame()
                self.scene.room = self.room_now()
                self.scene.frame(fr)
                img = self.renderer.render(fr, w, h, dpr)
                p.drawImage(QPointF(0, 0), img)
                if self.screen in ("roster", "setup") and self.portraits.want:
                    self.portraits.pump(self.renderer)  # (the cards' pictures: a couple a frame)
            except Exception as exc:  # noqa: BLE001 - no 3D on this computer: say so instead of stopping
                log.warning("Euchre: the 3D view failed", exc_info=True)
                self.gl_error = str(exc) or "3D graphics are not available"
        if self.gl_error:
            p.fillRect(self.rect(), QColor(24, 40, 30))
            p.setPen(QColor(240, 230, 210))
            p.setFont(font(18))
            p.drawText(self.rect().adjusted(0, 0, 0, -int(h * 0.8)), int(Qt.AlignmentFlag.AlignCenter),
                       "The 3D table could not be drawn on this computer (OpenGL 3.3 is needed)")
        self.hud.paint(p, self, w, h)
        p.end()


__all__ = ["EuchreGame", "TURN_TIMES"]
