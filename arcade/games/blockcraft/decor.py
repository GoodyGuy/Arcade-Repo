"""Signs and item frames (stage 2 F; the blocks: blocks3.py).

* **Signs** stand on a floor (their words face the one who set them down) or hang on a wall. Setting one down opens
  its board: four lines of up to fifteen letters (Enter: the next line, Esc: done). Use a sign to write on it again.
  The words show on its face, near enough and in sight.
* **Item frames** hang on a wall. Use one with something in hand: one of it goes in, shown in the frame; use it
  again: it comes out (Shift and use with a block in hand sets the block down by it). Break the frame and both fall.
* What a realm's signs say and its frames hold is saved with the realm. Online the host keeps them: a joined
  player's words are sent to it (``"sgn"``), and every player is sent what is near them (``"deco"``), as it
  changes."""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPainter

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import gui as G
from app.arcade.games.blockcraft import items as I
from app.arcade.games.blockcraft.blocks3 import SIGN_OUT, WALLS
from app.arcade.games.blockcraft.render import BOX_FLOATS, F32, layers

LINES, LINE_MAX = 4, 15  # a sign's lines, and the letters on each
WORDS_RANGE = 14.0  # how near a sign's words show
DECO_RANGE = 64  # (online) how far round a player the host tells them of signs and frames
_FACE_WALL = {(1, 0, 0): 0, (-1, 0, 0): 1, (0, 0, 1): 2, (0, 0, -1): 3}  # the side clicked -> the wall it hangs on
_T = 1 / 16


def clean_line(s) -> str:  # noqa: ANN001 - anything at all (from a save, or from a peer)
    return "".join(ch for ch in str(s)[:LINE_MAX] if ch in B.NAME_CHARS)


def clean_lines(v) -> list | None:  # noqa: ANN001
    if not isinstance(v, list) or len(v) != LINES:
        return None
    return [clean_line(s) for s in v]


def _stack(v):  # noqa: ANN001, ANN202 - a framed thing from a save or a peer: [item, 1, wear] or None
    if not isinstance(v, list) or len(v) != 3 or not all(type(a) is int for a in v) or v[0] not in B.NAMES or \
            not 0 <= v[2] < 1 << 24:
        return None
    return [v[0], 1, v[2]]


def board_of(b: int, pos: tuple) -> tuple:
    """(the middle of a sign's board, the way its words face): world coordinates."""
    x, y, z = pos
    if b in B.WALL_SIGNS:
        k = b - B.WALL_SIGN
        w, out = WALLS[k], SIGN_OUT[k]
        return (x + 0.5 + w[0] * (0.5 - 1.5 * _T), y + 8.5 * _T, z + 0.5 + w[2] * (0.5 - 1.5 * _T)), out
    out = SIGN_OUT[b - B.SIGN]
    return (x + 0.5 + out[0] * 0.75 * _T, y + 11 * _T, z + 0.5 + out[2] * 0.75 * _T), out


class DecorMixin:
    """See the module docstring."""

    sign_pos: tuple | None = None  # the sign whose board is open here
    sign_line = 0

    def _reset_decor(self) -> None:
        self.signs: dict = {}  # (x, y, z) -> four lines: the realm in hand's
        self.frames: dict = {}  # (x, y, z) -> [item, 1, wear]
        self.sign_pos, self.sign_edit, self.sign_line = None, ["", "", "", ""], 0
        self.sign_spots: list = []
        self._sight_cache: dict = {}
        self._deco_dim = None

    # --- saved with the realm ----------------------------------------------------------------------------------------

    def _store_more(self, r: dict) -> None:
        super()._store_more(r)
        from app.arcade.games.blockcraft.life import realm_key

        w = self.world
        r[realm_key("signs", self.dim)] = [[*pos, list(t)] for pos, t in self.signs.items()
                                           if w.get(*pos) in B.ALL_SIGNS or w.get(*pos) == B.BORDER][:4096]
        r[realm_key("frames", self.dim)] = [[*pos, list(s)] for pos, s in self.frames.items()
                                            if w.get(*pos) in B.ITEM_FRAMES or w.get(*pos) == B.BORDER][:4096]

    def _load_more(self, r: dict) -> None:
        super()._load_more(r)
        from app.arcade.games.blockcraft.life import realm_key

        self.signs, self.frames = {}, {}
        for key, out, clean in (("signs", self.signs, clean_lines), ("frames", self.frames, _stack)):
            rows = r.get(realm_key(key, self.dim))
            for row in rows if isinstance(rows, list) else []:
                if not isinstance(row, list) or len(row) != 4 or not all(type(v) is int for v in row[:3]):
                    continue
                v = clean(row[3])
                if v is not None:
                    out[(row[0], row[1], row[2])] = v

    # --- setting them down ---------------------------------------------------------------------------------------------

    def place_block(self, pos: tuple, normal: tuple, item: int) -> bool:
        if item not in (B.SIGN, B.ITEM_FRAME):
            return super().place_block(pos, normal, item)
        from app.arcade.games.blockcraft.play import REPLACEABLE

        w, normal = self.world, tuple(normal)
        x, y, z = pos if w.get(*pos) in REPLACEABLE else (pos[0] + normal[0], pos[1] + normal[1], pos[2] + normal[2])
        if not w.inside(x, y, z) or w.get(x, y, z) not in REPLACEABLE or B.FLUID_OF[w.get(x, y, z)] >= 0:
            return False
        k = _FACE_WALL.get(normal)
        if k is not None and B.SOLID[w.get(x + WALLS[k][0], y, z + WALLS[k][2])]:
            b = (B.WALL_SIGN if item == B.SIGN else B.ITEM_FRAME) + k
        elif item == B.SIGN and B.SOLID[w.get(x, y - 1, z)]:
            d = self.look_dir()  # (its words face whoever set it down)
            b = B.SIGN + ((1 if d[0] > 0 else 0) if abs(d[0]) >= abs(d[2]) else (3 if d[2] > 0 else 2))
        else:
            return False
        self._set_blocks([(x, y, z, b)])
        self.sfx.play("place_wood")
        self.swing = 1.0
        if not self.creative:
            self.inv.take_held(1)
        if item == B.SIGN:
            self.signs[(x, y, z)] = ["", "", "", ""]
            if not getattr(self, "joined", False):  # (a joined player's board opens when the host says: "sgo")
                self.open_sign((x, y, z))
        return True

    def blocks_changed(self, changes: list, olds: list) -> None:
        super().blocks_changed(changes, olds)
        if not self.signs and not self.frames:
            return
        joined = getattr(self, "joined", False)
        for (x, y, z, b), old in zip(changes, olds, strict=True):
            if old in B.ALL_SIGNS and b not in B.ALL_SIGNS:
                self.signs.pop((x, y, z), None)
            if old in B.ITEM_FRAMES and b not in B.ITEM_FRAMES:
                s = self.frames.pop((x, y, z), None)
                if s is not None and not joined:  # (what was in it falls with the frame)
                    self._spawn_drop(x + 0.5, y + 0.5, z + 0.5, list(s))

    # --- the use button on one -----------------------------------------------------------------------------------------

    def use_special(self, fresh: bool) -> bool:
        t, held = self.target, self.inv.held
        if t is not None and self.target_mob is None and not (Qt.Key.Key_Shift in self.keys and held):
            pos = tuple(t[0])
            b = self.world.get(*pos)
            if b in B.ALL_SIGNS:
                if fresh:
                    self.signs.setdefault(pos, ["", "", "", ""])
                    self.open_sign(pos)
                return True
            if b in B.ITEM_FRAMES:
                if fresh:
                    self._use_frame(pos, held)
                return True
        return super().use_special(fresh)

    def _use_frame(self, pos: tuple, held: list | None) -> None:
        s = self.frames.get(pos)
        if s is not None:  # out it comes (into the pack, or onto the floor)
            del self.frames[pos]
            left = self.inv.add(*s)
            if left:
                self._spawn_drop(pos[0] + 0.5, pos[1] + 0.5, pos[2] + 0.5, [s[0], left, s[2]])
            self.sfx.play("frame_take", 0.8)
        elif held is not None:
            self.frames[pos] = [held[0], 1, held[2]]
            if not self.creative:
                self.inv.take_held(1)
            self.sfx.play("frame_put", 0.8)
            self.award("display")
        else:
            return
        self.swing = 1.0

    # --- writing on a sign ---------------------------------------------------------------------------------------------

    def open_sign(self, pos: tuple) -> None:
        g = getattr(self, "_actor", None)
        if g is not None:  # (the host, for a joined player: the board opens on their screen)
            self._to(g, {"t": "sgo", "p": list(pos)})
            return
        self.sign_pos = pos
        self.sign_edit = list(self.signs.get(pos) or ["", "", "", ""])
        self.sign_line = 0
        self.open_overlay("sign")

    def sign_done(self) -> None:
        """The board shut: the words go on the sign (online, a joined player's go to the host)."""
        pos, lines = self.sign_pos, [clean_line(s) for s in self.sign_edit]
        self.overlay, self.sign_pos = None, None
        self.capture_if_playing()
        if pos is None or self.world.get(*pos) not in B.ALL_SIGNS:
            return
        if getattr(self, "joined", False):
            self._say_host({"t": "sgn", "p": list(pos), "l": lines})
        self.write_sign(pos, lines)

    def write_sign(self, pos: tuple, lines: list) -> None:
        self.signs[pos] = lines
        if any(lines):
            self.award("signpost")

    def net_escape(self) -> bool:
        if self.screen == "game" and self.overlay == "sign":
            self.sign_done()
            return True
        return super().net_escape()

    def station_key(self, key: int, event) -> bool:  # noqa: ANN001
        if self.overlay != "sign":
            return super().station_key(key, event)
        lines, k = self.sign_edit, self.sign_line
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Down, Qt.Key.Key_Tab):
            if k == LINES - 1 and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.sign_done()
            else:
                self.sign_line = (k + 1) % LINES
        elif key == Qt.Key.Key_Up:
            self.sign_line = (k - 1) % LINES
        elif key == Qt.Key.Key_Backspace:
            if lines[k]:
                lines[k] = lines[k][:-1]
            elif k > 0:
                self.sign_line = k - 1
        else:
            text = event.text() if event is not None else ""
            if text and all(ch in B.NAME_CHARS for ch in text) and len(lines[k]) + len(text) <= LINE_MAX:
                lines[k] += text
        return True

    def paint_sign_board(self, p: QPainter, gw: int, gh: int) -> None:
        p.fillRect(QRect(0, 0, gw + 1, gh + 1), QColor(16, 16, 16, 150))
        bw, bh = 150, 82
        x0, y0 = (gw - bw) // 2, (gh - bh) // 2 - 24
        G.draw_text(p, gw / 2, y0 - 30, "Write on the sign", align="center")
        G.draw_text(p, gw / 2, y0 - 16, "Enter: next line     Esc: done", G.GREY, align="center")
        p.fillRect(QRect(x0 - 2, y0 - 2, bw + 4, bh + 4), QColor(90, 64, 34))
        p.fillRect(QRect(x0, y0, bw, bh), QColor(200, 164, 106))
        for k in range(0, bh - 8, 9):  # the grain of the board
            p.fillRect(QRect(x0, y0 + k + 6, bw, 1), QColor(186, 150, 94))
        p.fillRect(QRect(gw // 2 - 4, y0 + bh + 2, 8, 30), QColor(106, 74, 42))
        for k, line in enumerate(self.sign_edit):
            y = y0 + 10 + k * 17
            text = line + ("_" if k == self.sign_line and int(self.time * 2.5) % 2 == 0 else "")
            if k == self.sign_line:
                p.fillRect(QRect(x0 + 6, y - 3, bw - 12, 14), QColor(220, 190, 136))
            G.draw_text(p, gw / 2 - G.text_width(line) / 2, y, text, (40, 30, 20), False)

    # --- what shows: the words on signs, the things in frames --------------------------------------------------------

    def mob_labels(self, eye: tuple, M: np.ndarray, fov: float, w: int, h: int) -> None:
        super().mob_labels(eye, M, fov, w, h)
        self.sign_spots = []
        if not self.signs:
            return
        tan = math.tan(math.radians(fov) / 2)
        aspect = w / max(h, 1)
        s = self.gs()
        o = np.array(eye)
        get = self.world.get
        for pos, lines in self.signs.items():
            if not any(lines) or abs(pos[0] - eye[0]) > WORDS_RANGE or abs(pos[2] - eye[2]) > WORDS_RANGE or \
                    abs(pos[1] - eye[1]) > WORDS_RANGE:
                continue
            b = get(*pos)
            if b not in B.ALL_SIGNS:
                continue
            c, out = board_of(b, pos)
            if (eye[0] - c[0]) * out[0] + (eye[2] - c[2]) * out[2] <= 0.02:
                continue  # (its back is to us)
            # the middle of the board, the middle of its top edge, its left and right edges: on the screen
            side = (out[2] * 7 * _T, 0.0, -out[0] * 7 * _T)
            pts = [M @ (np.array(v) - o) for v in (c, (c[0], c[1] + 4 * _T, c[2]),
                                                    (c[0] + side[0], c[1], c[2] + side[2]),
                                                    (c[0] - side[0], c[1], c[2] - side[2]))]
            if min(q[2] for q in pts) < 0.15:
                continue
            q = pts[0]
            sx, sy = (q[0] / q[2] / (tan * aspect) + 1) / 2 * w / s, (1 - q[1] / q[2] / tan) / 2 * h / s
            ty = (1 - pts[1][1] / pts[1][2] / tan) / 2 * h / s
            lx, rx = ((q[0] / q[2] / (tan * aspect) + 1) / 2 * w / s for q in pts[2:])
            ky, kx = (sy - ty) * 2 / 50, abs(rx - lx) / 96  # (four lines of text and fifteen letters to the board)
            if ky < 0.2 or kx < 0.08 or not self._in_sight(eye, c, pos):
                continue
            self.sign_spots.append((sx, sy, min(kx, 4.0), min(ky, 4.0), lines, pts[0][2]))
        self.sign_spots.sort(key=lambda r: -r[5])

    def _in_sight(self, eye: tuple, c: tuple, pos: tuple) -> bool:
        """Nothing solid between the eye and the board (worked out again every few frames)."""
        key = (pos, round(eye[0] * 2), round(eye[1] * 2), round(eye[2] * 2))
        hit = self._sight_cache.get(key)
        if hit is not None and self.tick_count - hit[1] < 10:
            return hit[0]
        if len(self._sight_cache) > 512:
            self._sight_cache.clear()
        d = math.dist(eye, c)
        n = max(1, int(d / 0.25))
        get, op = self.world.get, B.OPAQUE
        seen = True
        for i in range(1, n):
            f = i / n
            x, y, z = (math.floor(eye[j] + (c[j] - eye[j]) * f) for j in range(3))
            if (x, y, z) != pos and op[get(x, y, z)]:
                seen = False
                break
        self._sight_cache[key] = (seen, self.tick_count)
        return seen

    def paint_mount_hud(self, p: QPainter, cx: int, gh: int) -> None:
        for x, y, kx, ky, lines, _d in self.sign_spots:
            p.save()
            p.translate(x, y)
            p.scale(kx, ky)
            for k, line in enumerate(lines):
                if line:
                    G.draw_text(p, -G.text_width(line) / 2, (k - 2) * 10.5 + 1, line, (30, 22, 14), False)
            p.restore()
        super().paint_mount_hud(p, cx, gh)

    def _entity_boxes(self, a: float, eye: tuple, dist: float):  # noqa: ANN201
        out = super()._entity_boxes(a, eye, dist)
        if not self.frames:
            return out
        rows = [self._frame_box(pos, s, eye) for pos, s in self.frames.items()
                if abs(pos[0] - eye[0]) < 48 and abs(pos[2] - eye[2]) < 48]
        rows = [r for r in rows if r is not None]
        if not rows:
            return out
        return np.concatenate(([out] if out is not None else []) + rows)

    def _frame_box(self, pos: tuple, s: list, eye: tuple) -> np.ndarray | None:
        from app.arcade.games.blockcraft.render import Renderer

        b = self.world.get(*pos)
        if b not in B.ITEM_FRAMES:
            return None
        k = b - B.ITEM_FRAME
        wx, _wy, wz = WALLS[k]
        item = s[0]
        flat = B.flat_item(item)
        L = layers()
        ox, _oy, oz = Renderer.origin(eye)
        inst = np.zeros((1, BOX_FLOATS), F32)
        half = 0.125
        back = 0.5 - (1.5 * _T if flat else _T + half)  # (from the middle of the cell: just off the frame's face)
        inst[0, 0] = pos[0] + 0.5 + wx * back - ox
        inst[0, 1] = pos[1] + 0.5
        inst[0, 2] = pos[2] + 0.5 + wz * back - oz
        inst[0, 3] = math.pi / 2 if wx else 0.0  # (flat to the wall)
        inst[0, 16:19] = self._light_rgb(pos[0] + 0.5, pos[1] + 0.5, pos[2] + 0.5)
        inst[0, 19] = 1.0
        if flat:
            inst[0, 12:15] = (0.2, 0.2, 0.008)
            inst[0, 20:24] = L.blank
            inst[0, 24:26] = L.sprite.get(item, L.blank)
        else:
            inst[0, 12:15] = half
            inst[0, 20:26] = B.FACE_TEX[item]
        return inst

    # --- online --------------------------------------------------------------------------------------------------------

    def deco_host_msg(self, g, m: dict) -> None:  # noqa: ANN001 - a Ghost; anything in ``m`` may be wrong
        """A joined player's words for a sign (it must be a sign, and near them)."""
        v = m["p"]
        if type(v) is not list or len(v) != 3 or not all(type(a) is int for a in v) or g.dim is None:
            raise ValueError
        lines = clean_lines(m["l"])
        if lines is None:
            raise ValueError
        pos = tuple(v)
        with self._realm_of(g):
            b = g.body
            if self.world.get(*pos) not in B.ALL_SIGNS or math.dist((b.x, b.y, b.z), (pos[0] + .5, pos[1] + .5,
                                                                                       pos[2] + .5)) > 9:
                return
            with self.acting(g):
                self.write_sign(pos, lines)

    def deco_sync(self) -> None:
        """(the host, now and then) What each joined player is told of the signs and frames near them, as it
        changes: words and things new or changed, and the places where there are none any more."""
        for g in list(self.ghosts.values()):
            if g.dim is None or g.away:
                continue
            sent = getattr(g, "deco_sent", None)
            if sent is None or getattr(g, "deco_dim", None) != g.dim or self.tick_count % 600 == 0:  # (all, now and then)
                sent = g.deco_sent = {}
                g.deco_dim = g.dim
            with self._realm_of(g):
                bx, bz = g.body.x, g.body.z
                now = {}
                for kind, table in (("s", self.signs), ("f", self.frames)):
                    for pos, v in table.items():
                        if abs(pos[0] - bx) < DECO_RANGE and abs(pos[2] - bz) < DECO_RANGE:
                            now[(kind, pos)] = list(v)
            new = [(key, v) for key, v in now.items() if sent.get(key) != v][:96]
            gone = [key for key in sent if key not in now][:96]
            if not new and not gone:
                continue
            for key, v in new:
                sent[key] = v
            for key in gone:
                del sent[key]
            self._to(g, {"t": "deco", "d": g.dim,
                         "s": [[*pos, v] for (kind, pos), v in new if kind == "s"],
                         "f": [[*pos, v] for (kind, pos), v in new if kind == "f"],
                         "rs": [list(pos) for kind, pos in gone if kind == "s"],
                         "rf": [list(pos) for kind, pos in gone if kind == "f"]})

    def deco_join_msg(self, t: str, m: dict) -> None:
        if t == "sgo":  # the host set a sign down for us (or we used one): its board opens here
            v = m["p"]
            if type(v) is not list or len(v) != 3 or not all(type(a) is int for a in v):
                raise ValueError
            self.signs.setdefault(tuple(v), ["", "", "", ""])
            self.open_sign(tuple(v))
            return
        if m.get("d") != self.dim:
            return
        if self._deco_dim != self.dim:  # (another realm: what we knew of the last one's signs is of no use)
            self._deco_dim = self.dim
            self.signs, self.frames = {}, {}
        for key, table, clean in (("s", self.signs, clean_lines), ("f", self.frames, _stack)):
            rows = m[key]
            if type(rows) is not list or len(rows) > 96:
                raise ValueError
            for row in rows:
                if type(row) is not list or len(row) != 4 or not all(type(a) is int for a in row[:3]):
                    raise ValueError
                v = clean(row[3])
                if v is not None:
                    table[(row[0], row[1], row[2])] = v
        for key, table in (("rs", self.signs), ("rf", self.frames)):
            rows = m[key]
            if type(rows) is not list or len(rows) > 96:
                raise ValueError
            for row in rows:
                if type(row) is list and len(row) == 3:
                    table.pop(tuple(row), None)

    def more_tick(self) -> None:
        super().more_tick()
        if getattr(self, "hosting", False) and self.ghosts and self.tick_count % 10 == 0 and \
                getattr(self, "_actor", None) is None and getattr(self, "_bg_now", None) is None:
            self.deco_sync()


__all__ = ["LINES", "LINE_MAX", "DecorMixin", "board_of", "clean_line", "clean_lines"]
