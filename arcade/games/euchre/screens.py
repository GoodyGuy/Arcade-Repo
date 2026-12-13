"""The character screens of EUCHRE, painted over the 3D view like the rest of hud.py: the creator (one character's
look, with the character itself sitting at the table beside the panel, turning as you drag it), the roster of
characters (portrait cards drawn from the 3D model) and the choice of opponents (a character, a level and a style
for each of the three chairs). ``Editor`` is the creator's working state; ``Portraits`` draws and keeps the cards'
pictures, a couple a frame."""

from __future__ import annotations

import colorsys
import logging
import random
from collections import OrderedDict

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen

from app.arcade.base import font

from . import ai, avatar, cast, gfx
from .hud import CREAM, DIM, GOLD, PANEL, RED, Button, rounded, serif, text

log = logging.getLogger(__name__)
TABS = (("body", "Body"), ("face", "Face"), ("hair", "Hair"), ("hat", "Headwear"), ("clothes", "Clothes"),
        ("extras", "Extras"))
CLOTH = avatar.CLOTH_COLOURS
ROWS = {  # each tab's rows: ("choice", key, label), ("colour", key, label, swatches), ("extras", label)
    "body": [("choice", "build", "Build"), ("choice", "height", "Height"),
             ("colour", "skin", "Skin tone", avatar.SKIN_TONES)],
    "face": [("choice", "face", "Face shape"), ("choice", "eyes", "Eyes"),
             ("colour", "eye_c", "Eye colour", avatar.EYE_COLOURS), ("choice", "brows", "Brows"),
             ("choice", "nose", "Nose"), ("choice", "mouth", "Mouth"), ("choice", "ears", "Ears"),
             ("choice", "cheeks", "Freckles, blush"), ("choice", "age", "Age lines")],
    "hair": [("choice", "hair", "Hair style"), ("colour", "hair_c", "Hair colour", avatar.HAIR_COLOURS),
             ("choice", "beard", "Facial hair")],
    "hat": [("choice", "hat", "Headwear"), ("colour", "hat_c", "Hat colour", CLOTH), ("choice", "glasses", "Glasses")],
    "clothes": [("choice", "top", "Top"), ("choice", "pattern", "Pattern"), ("colour", "top_c", "Main colour", CLOTH),
                ("colour", "top2_c", "Second colour", CLOTH), ("colour", "low_c", "Trousers", CLOTH)],
    "extras": [("extras", "Wearing"), ("colour", "acc_c", "Scarf, tie, mug", CLOTH)],
}
COLOUR_NAMES = {"skin": "skin", "hair_c": "hair", "eye_c": "eyes", "top_c": "top", "top2_c": "second colour",
                "low_c": "trousers", "acc_c": "accessories", "hat_c": "hat"}
CHAIR_HEAD = ("To your left", "Your partner", "To your right")
PORTRAIT_ORBIT = [0.25, 0.04, 0.62, 0.0, 0.15]


def _clamp(v: float) -> float:
    return min(max(v, 0.0), 1.0)


# --- the creator's working state ----------------------------------------------------------------------------------------

class Editor:
    def __init__(self, target: str, look: dict, back: str, title: str) -> None:
        self.target = target  # "me", a preset's id, or "new"
        self.look = avatar.clean_look(look)
        self.orig = avatar.clean_look(look)
        self.undo: list = []
        self.tab = "body"
        self.pick = ""  # the colour being picked by hand ("": none)
        self.hsv = (0.0, 0.0, 0.0)
        self.sure = False  # Delete was clicked once
        self.back = back
        self.title = title

    def keep(self) -> None:
        self.undo.append(avatar.clean_look(self.look))
        del self.undo[:-60]

    def set(self, key: str, value: str) -> None:
        if self.look.get(key) != value:
            self.keep()
            self.look[key] = value

    def toggle(self, extra: str) -> None:
        if extra in avatar.EXTRAS:
            self.keep()
            got = set(self.look["extras"]) ^ {extra}
            self.look["extras"] = [x for x in avatar.EXTRAS if x in got]

    def step_back(self) -> None:
        if self.undo:
            name = self.look["name"]
            self.look = self.undo.pop()
            self.look["name"] = name

    def reset(self) -> None:
        self.keep()
        self.look = avatar.clean_look(self.orig)

    def randomise(self, rng: random.Random) -> None:
        self.keep()
        self.look = avatar.random_look(rng, self.look["name"])

    def start_pick(self, key: str) -> None:
        self.keep()
        self.pick = key
        r, g, b = avatar.rgb(self.look[key])
        self.hsv = colorsys.rgb_to_hsv(r, g, b)


def open_creator(g, target: str, back: str) -> None:  # noqa: ANN001 - the game
    """The creator on ``target``: "me", "new", or a character of the roster (a built-in one is copied first)."""
    c = g.cast
    if target == "me":
        look, title = dict(c.me, name=g.settings["name"]), "Your own character"
    elif target == "new":
        look, title = avatar.random_look(random.Random(), c.unique_name("New friend")), "A new character"
    elif c.built_in(target):
        look = dict(c.look(target))
        title = f"A copy of {look['name']} (the built-in one stays as it is)"
        look["name"] = c.unique_name(look["name"])
        target = "new"
    else:
        look, title = c.look(target), "One of your characters"
    g.edit = Editor(target, look, back, title)
    g.screen = "creator"
    g.focus = None
    g.new_scene()


def finish(g, leave: bool = True) -> None:  # noqa: ANN001
    """Keep the creator's character where it belongs; back to where the creator was opened from."""
    ed = g.edit
    if ed is None:
        return
    lk = avatar.clean_look(ed.look)
    if ed.target == "me":
        g.settings["name"] = lk["name"]
        c_me = dict(lk)
        g.cast.me = c_me
    elif ed.target == "new":
        cid = g.cast.add(lk)
        if not cid:
            g.toast(f"There is room for {cast.ROSTER_MAX} characters of your own: delete one first")
        else:
            ed.target = cid
            g.roster_sel = cid
    else:
        g.cast.put(ed.target, lk)
        g.roster_sel = ed.target
    g.progress_changed.emit()
    if leave:
        g.edit = None
        g.focus = None
        g.screen = ed.back
        g.new_scene()


def click(g, kind: str, arg: str) -> bool:  # noqa: ANN001, C901 - one place for every button of these screens
    """A button of the creator, the roster, the opponents or the title's character buttons; False: not one."""
    c = g.cast
    if kind == "t_do":
        if arg == "me":
            open_creator(g, "me", "title")
        elif arg in ("roster", "setup"):
            g.screen = arg
            g.roster_page = 0
        return True
    ed = g.edit
    if kind.startswith("ed_") and ed is not None:
        if kind not in ("ed_sv", "ed_hue") and not (kind == "ed_do" and arg == "pickdone"):
            ed.pick = ""
        if kind != "ed_do" or arg != "delete":
            ed.sure = False
        if kind == "ed_tab":
            ed.tab = arg if arg in ROWS else ed.tab
        elif kind == "ed_set":
            key, _, v = arg.partition("=")
            if v in avatar.CHOICES.get(key, ()):
                ed.set(key, v)
        elif kind == "ed_col":
            key, _, v = arg.partition("=")
            if key in avatar.COLOURS:
                ed.set(key, v)
        elif kind == "ed_custom" and arg in avatar.COLOURS:
            ed.start_pick(arg)
        elif kind == "ed_extra":
            ed.toggle(arg)
        elif kind == "ed_do":
            _editor_do(g, ed, arg)
        return True
    if kind == "ro_pick":
        g.roster_sel = arg
        g.roster_sure = False
        return True
    if kind == "ro_page":
        g.roster_page = max(g.roster_page + (1 if arg == "1" else -1), 0)
        return True
    if kind == "ro_do":
        sel = g.roster_sel if g.roster_sel in c.ids() else "bill"
        if arg != "delete":
            g.roster_sure = False
        if arg == "edit":
            open_creator(g, sel, "roster")
        elif arg == "new":
            open_creator(g, "new", "roster")
        elif arg == "dup":
            cid = c.duplicate(sel)
            if cid:
                g.roster_sel = cid
                g.toast(f"Made {c.name(cid)}")
                g.progress_changed.emit()
            else:
                g.toast(f"There is room for {cast.ROSTER_MAX} characters of your own: delete one first")
        elif arg == "delete" and not c.built_in(sel):
            if not g.roster_sure:
                g.roster_sure = True
            else:
                name = c.name(sel)
                c.delete(sel)
                g.roster_sel = "bill"
                g.roster_sure = False
                g.toast(f"{name} was deleted")
                g.progress_changed.emit()
        elif arg == "back":
            g.screen = "title"
        return True
    if kind in ("su_who", "su_lvl", "su_sty"):
        i_s, _, v = arg.partition(":")
        if not i_s.isdigit() or not 0 <= int(i_s) < 3:
            return True
        i = int(i_s)
        if kind == "su_who" and v in ("-1", "1"):
            c.step_chair(i, int(v))
        elif kind == "su_lvl" and v in ai.LEVELS:
            c.chairs[i]["level"] = v
        elif kind == "su_sty" and v in ai.STYLES:
            c.chairs[i]["style"] = v
        g.progress_changed.emit()
        return True
    if kind == "su_load" and arg.isdigit():
        if c.load_table(int(arg)):
            g.toast(f"Sat down {c.tables[int(arg)]['name']}")
            g.progress_changed.emit()
        return True
    if kind == "su_del" and arg.isdigit():
        c.delete_table(int(arg))
        g.progress_changed.emit()
        return True
    if kind == "su_do":
        if arg == "random":
            c.randomise(g.rng)
        elif arg == "save":
            g.toast(f"Saved the table: {c.save_table()}")
        elif arg == "deal":
            g.new_game()
        elif arg == "back":
            g.screen = "title"
        g.progress_changed.emit()
        return True
    return False


def _editor_do(g, ed: Editor, arg: str) -> None:  # noqa: ANN001
    c = g.cast
    if arg == "randomise":
        ed.randomise(g.rng)
    elif arg == "undo":
        ed.step_back()
    elif arg == "reset":
        ed.reset()
    elif arg == "react":
        g.creator_react()
    elif arg == "pickdone":
        ed.pick = ""
    elif arg == "rename":
        g.focus = "cname"
    elif arg == "save":
        lk = avatar.clean_look(ed.look)
        if ed.target == "new":
            finish(g, leave=False)  # the new one is kept now (Done then changes it, not a second copy)
            if ed.target != "new":
                g.toast(f"Saved {c.name(ed.target)} with your characters")
            return
        cid = c.add(lk)
        g.toast(f"Saved {c.name(cid)} with your characters" if cid else
                f"There is room for {cast.ROSTER_MAX} characters of your own: delete one first")
        g.progress_changed.emit()
    elif arg == "dup":
        finish(g, leave=False)
        lk = avatar.clean_look(ed.look)
        cid = c.add(lk)
        if not cid:
            g.toast(f"There is room for {cast.ROSTER_MAX} characters of your own: delete one first")
            return
        g.edit = Editor(cid, c.look(cid), ed.back, "A copy: change it as you like")
        g.toast(f"Now changing the copy, {c.name(cid)}")
        g.progress_changed.emit()
    elif arg == "delete" and ed.target.startswith("u:"):
        if not ed.sure:
            ed.sure = True
            return
        name = c.name(ed.target)
        c.delete(ed.target)
        g.toast(f"{name} was deleted")
        g.roster_sel = "bill"
        g.edit = None
        g.screen = ed.back
        g.new_scene()
        g.progress_changed.emit()
    elif arg == "done":
        finish(g)


def pick_at(g, which: str, x: float, y: float) -> None:  # noqa: ANN001
    """A drag in the colour picker's square (saturation, brightness) or strip (hue)."""
    ed = g.edit
    if ed is None or not ed.pick:
        return
    s = g.ui_scale()
    R = picker_rect(g.width(), g.height(), s)
    hh, ss, vv = ed.hsv
    if which == "ed_sv":
        sq = _sv_rect(R, s)
        ss, vv = _clamp((x - sq.left()) / sq.width()), 1.0 - _clamp((y - sq.top()) / sq.height())
    else:
        hr = _hue_rect(R, s)
        hh = _clamp((x - hr.left()) / hr.width())
    ed.hsv = (hh, ss, vv)
    ed.look[ed.pick] = avatar._hex(colorsys.hsv_to_rgb(hh, ss, vv))  # noqa: SLF001


# --- the layouts --------------------------------------------------------------------------------------------------------

def creator_panel(w: float, h: float, s: float) -> QRectF:
    return QRectF(24 * s, 20 * s, 800 * s, h - 40 * s)


def picker_rect(w: float, h: float, s: float) -> QRectF:
    P = creator_panel(w, h, s)
    return QRectF(P.right() + 24 * s, P.top() + 210 * s, 300 * s, 410 * s)


def _sv_rect(R: QRectF, s: float) -> QRectF:
    return QRectF(R.left() + 30 * s, R.top() + 56 * s, 240 * s, 240 * s)


def _hue_rect(R: QRectF, s: float) -> QRectF:
    return QRectF(R.left() + 30 * s, R.top() + 310 * s, 240 * s, 26 * s)


def _wrap(out: list, x0: float, y: float, s: float, label: str, items: list, bw: float, right: float,
          kind: str = "opt", lw: float = 150) -> float:
    """A label, then its buttons left to right, onto more lines as needed; the y below them."""
    out.append(Button(QRectF(x0, y, lw * s, 40 * s), "", label, "label"))
    x = x0 + lw * s
    for bid, t, on in items:
        wd = (96 if t == "Custom" else bw) * s
        if x + wd > right + 0.5:
            x = x0 + lw * s
            y += 42 * s
        out.append(Button(QRectF(x, y + 2 * s, wd, 36 * s), bid, t, kind if t != "Custom" else "opt", on))
        x += wd + 6 * s
    return y + 46 * s


def layout(g, w: float, h: float, s: float) -> list:  # noqa: ANN001
    scr = g.screen
    if scr == "creator" and g.edit is not None:
        return _creator_buttons(g, w, h, s)
    if scr == "roster":
        return _roster_buttons(g, w, h, s)
    if scr == "setup":
        return _setup_buttons(g, w, h, s)
    return []


def _creator_buttons(g, w, h, s) -> list:  # noqa: ANN001
    ed = g.edit
    lk = ed.look
    P = creator_panel(w, h, s)
    out: list = []
    x0, right = P.left() + 24 * s, P.right() - 24 * s
    y = P.top() + 84 * s
    out.append(Button(QRectF(x0, y, 150 * s, 42 * s), "", "Name", "label"))
    out.append(Button(QRectF(x0 + 150 * s, y, 330 * s, 42 * s), "field:cname", lk["name"], "field",
                      g.focus == "cname"))
    y += 58 * s
    tw = (right - x0 - 5 * 6 * s) / 6
    for i, (tid, tl) in enumerate(TABS):
        out.append(Button(QRectF(x0 + i * (tw + 6 * s), y, tw, 40 * s), f"ed_tab:{tid}", tl, "seg", ed.tab == tid))
    y += 58 * s
    for row in ROWS[ed.tab]:
        if row[0] == "choice":
            _k, key, label = row
            items = [(f"ed_set:{key}={v}", avatar.label(v), lk[key] == v) for v in avatar.CHOICES[key]]
            y = _wrap(out, x0, y, s, label, items, 108, right)
        elif row[0] == "colour":
            _k, key, label, sw = row
            items = [(f"ed_col:{key}={col}", col, lk[key] == col) for col in sw]
            items.append((f"ed_custom:{key}", "Custom", lk[key] not in sw))
            y = _wrap(out, x0, y, s, label, items, 34, right, "swatch")
        else:
            items = [(f"ed_extra:{x}", avatar.label(x), x in lk["extras"]) for x in avatar.EXTRAS]
            y = _wrap(out, x0, y, s, row[1], items, 186, right)
    by = P.bottom() - 120 * s
    first = (("randomise", "Randomise"), ("undo", "Undo"), ("reset", "Reset"), ("react", "React"))
    bw = (right - x0 - 3 * 10 * s) / 4
    for i, (a, lab) in enumerate(first):
        kind = "disabled" if a == "undo" and not ed.undo else "plain"
        out.append(Button(QRectF(x0 + i * (bw + 10 * s), by, bw, 46 * s), f"ed_do:{a}", lab, kind))
    by += 58 * s
    second = (("save", "Save as preset"), ("dup", "Duplicate"), ("rename", "Rename"),
              ("delete", "Sure? Delete" if ed.sure else "Delete"), ("done", "Done"))
    bw = (right - x0 - 4 * 10 * s) / 5
    for i, (a, lab) in enumerate(second):
        kind = "primary" if a == "done" else ("disabled" if a == "delete" and not ed.target.startswith("u:") else
                                              ("toggle" if a == "delete" and ed.sure else "plain"))
        out.append(Button(QRectF(x0 + i * (bw + 10 * s), by, bw, 46 * s), f"ed_do:{a}", lab, kind, a == "delete"
                          and ed.sure))
    if ed.pick:
        R = picker_rect(w, h, s)
        out.append(Button(_sv_rect(R, s), "ed_sv", "", "area"))
        out.append(Button(_hue_rect(R, s), "ed_hue", "", "area"))
        out.append(Button(QRectF(R.left() + 30 * s, R.bottom() - 58 * s, 240 * s, 42 * s), "ed_do:pickdone", "OK",
                          "primary"))
    return out


def _roster_grid(g, w: float, h: float, s: float) -> tuple:  # noqa: ANN001
    cw, ch, gap = 200 * s, 290 * s, 18 * s
    cols = max(1, int((w - 120 * s + gap) // (cw + gap)))
    rows = max(1, int((h - 130 * s - 150 * s + gap) // (ch + gap)))
    x0 = (w - (cols * cw + (cols - 1) * gap)) / 2
    return cols, rows, x0, 128 * s, cw, ch, gap


def _roster_buttons(g, w, h, s) -> list:  # noqa: ANN001
    c = g.cast
    out: list = []
    ids = c.ids() + ["new"]
    cols, rows, x0, y0, cw, ch, gap = _roster_grid(g, w, h, s)
    per = cols * rows
    pages = max(1, (len(ids) + per - 1) // per)
    g.roster_page = min(g.roster_page, pages - 1)
    for k, cid in enumerate(ids[g.roster_page * per:(g.roster_page + 1) * per]):
        r = QRectF(x0 + (k % cols) * (cw + gap), y0 + (k // cols) * (ch + gap), cw, ch)
        if cid == "new":
            out.append(Button(r, "ro_do:new", "New character", "card"))
        else:
            out.append(Button(r, f"ro_pick:{cid}", c.name(cid), "card", cid == g.roster_sel))
    if pages > 1:
        out.append(Button(QRectF(14 * s, y0 + ch - 30 * s, 34 * s, 60 * s), "ro_page:-1", "◀",
                          "plain" if g.roster_page > 0 else "disabled"))
        out.append(Button(QRectF(w - 48 * s, y0 + ch - 30 * s, 34 * s, 60 * s), "ro_page:1", "▶",
                          "plain" if g.roster_page < pages - 1 else "disabled"))
    sel = g.roster_sel if g.roster_sel in c.ids() else "bill"
    built = c.built_in(sel)
    acts = (("edit", "Edit a copy" if built else "Edit"), ("dup", "Duplicate"),
            ("delete", "Sure? Delete" if g.roster_sure else "Delete"), ("new", "New character"), ("back", "Back"))
    bw, gapb = 210 * s, 12 * s
    bx = (w - (len(acts) * bw + (len(acts) - 1) * gapb)) / 2
    by = h - 96 * s
    for i, (a, lab) in enumerate(acts):
        kind = "primary" if a == "edit" else ("disabled" if a == "delete" and built else
                                              ("toggle" if a == "delete" and g.roster_sure else "plain"))
        out.append(Button(QRectF(bx + i * (bw + gapb), by, bw, 52 * s), f"ro_do:{a}", lab, kind,
                          a == "delete" and g.roster_sure))
    return out


def _setup_rects(w: float, h: float, s: float) -> tuple:
    pw, ph, gap, side = 400 * s, 600 * s, 26 * s, 330 * s
    total = 3 * pw + 3 * gap + side
    x, y = (w - total) / 2, 104 * s
    return [QRectF(x + i * (pw + gap), y, pw, ph) for i in range(3)], QRectF(x + 3 * (pw + gap), y, side, ph)


def _setup_buttons(g, w, h, s) -> list:  # noqa: ANN001
    c = g.cast
    out: list = []
    rects, side = _setup_rects(w, h, s)
    for i, C in enumerate(rects):
        ch = c.chairs[i]
        y = C.top() + 410 * s
        out.append(Button(QRectF(C.left() + 16 * s, y, 44 * s, 44 * s), f"su_who:{i}:-1", "◀"))
        out.append(Button(QRectF(C.right() - 60 * s, y, 44 * s, 44 * s), f"su_who:{i}:1", "▶"))
        y += 56 * s
        sw = (C.width() - 32 * s - 12 * s) / 3
        for k, lv in enumerate(ai.LEVELS):
            out.append(Button(QRectF(C.left() + 16 * s + k * (sw + 6 * s), y, sw, 38 * s), f"su_lvl:{i}:{lv}",
                              ai.LEVEL_NAMES[lv], "seg", ch["level"] == lv))
        y += 46 * s
        for k, st in enumerate(ai.STYLES):
            out.append(Button(QRectF(C.left() + 16 * s + k * (sw + 6 * s), y, sw, 38 * s), f"su_sty:{i}:{st}",
                              ai.STYLE_NAMES[st], "seg", ch["style"] == st))
    y = side.top() + 48 * s
    for k, t in enumerate(c.tables[:9]):
        out.append(Button(QRectF(side.left() + 14 * s, y, side.width() - 66 * s, 40 * s), f"su_load:{k}", t["name"],
                          "row"))
        out.append(Button(QRectF(side.right() - 48 * s, y, 34 * s, 40 * s), f"su_del:{k}", "×"))
        y += 46 * s
    acts = (("random", "Random opponents", "plain"), ("save", "Save this table", "plain"),
            ("deal", "Deal me in", "primary"), ("back", "Back", "plain"))
    bw, gapb = 250 * s, 14 * s
    bx = (w - (len(acts) * bw + (len(acts) - 1) * gapb)) / 2
    by = rects[0].bottom() + 26 * s
    for i, (a, lab, kind) in enumerate(acts):
        out.append(Button(QRectF(bx + i * (bw + gapb), by, bw, 54 * s), f"su_do:{a}", lab, kind))
    return out


# --- painting -----------------------------------------------------------------------------------------------------------

def paint(p: QPainter, g, w: float, h: float, s: float) -> None:  # noqa: ANN001 - under the buttons
    scr = g.screen
    if scr == "creator" and g.edit is not None:
        ed = g.edit
        P = creator_panel(w, h, s)
        rounded(p, P, 14 * s, PANEL, QPen(QColor(150, 118, 64, 200), 1.5 * s))
        text(p, QRectF(P.left() + 24 * s, P.top() + 14 * s, P.width() - 48 * s, 44 * s), "CHARACTER", serif(32 * s),
             GOLD, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, shadow=True)
        text(p, QRectF(P.left() + 24 * s, P.top() + 52 * s, P.width() - 48 * s, 26 * s), ed.title, font(16 * s),
             DIM, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        tip = "Drag the character to turn them  ·  wheel: nearer or further"
        text(p, QRectF(P.right(), h - 54 * s, w - P.right(), 30 * s), tip, font(16 * s), CREAM, shadow=True)
        if ed.pick:
            _picker(p, g, w, h, s)  # (under its OK button)
    elif scr == "roster":
        text(p, QRectF(0, 22 * s, w, 56 * s), "CHARACTERS", serif(42 * s), GOLD, shadow=True)
        text(p, QRectF(0, 78 * s, w, 28 * s), "The built-in characters can be copied and changed; your own ones can "
             "be changed and deleted", font(17 * s), DIM, shadow=True)
    elif scr == "setup":
        c = g.cast
        text(p, QRectF(0, 22 * s, w, 56 * s), "CHOOSE YOUR OPPONENTS", serif(42 * s), GOLD, shadow=True)
        text(p, QRectF(0, 72 * s, w, 26 * s), "Pick who sits in each chair, how well they play and how they like to "
             "play", font(17 * s), DIM, shadow=True)
        rects, side = _setup_rects(w, h, s)
        for i, C in enumerate(rects):
            rounded(p, C, 14 * s, PANEL, QPen(QColor(150, 118, 64, 200), 1.5 * s))
            text(p, QRectF(C.left(), C.top() + 10 * s, C.width(), 30 * s), CHAIR_HEAD[i], font(19 * s, True), DIM)
            ch = c.chairs[i]
            text(p, QRectF(C.left() + 60 * s, C.top() + 410 * s, C.width() - 120 * s, 44 * s), c.name(ch["who"]),
                 serif(26 * s), CREAM)
            text(p, QRectF(C.left(), C.bottom() - 52 * s, C.width(), 36 * s), c.chair_text(i), font(20 * s, True), GOLD)
        rounded(p, side, 14 * s, PANEL, QPen(QColor(150, 118, 64, 200), 1.5 * s))
        text(p, QRectF(side.left(), side.top() + 10 * s, side.width(), 30 * s), "Saved tables", font(19 * s, True), DIM)
        if not c.tables:
            text(p, QRectF(side.left() + 20 * s, side.top() + 60 * s, side.width() - 40 * s, 120 * s),
                 "Save a table to sit down with the same three again", font(16 * s), DIM,
                 Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap)


def paint_over(p: QPainter, hud, g, w: float, h: float, s: float) -> None:  # noqa: ANN001 - over the buttons
    scr = g.screen
    if scr == "roster":
        c = g.cast
        for b in hud.buttons:
            if b.kind != "card":
                continue
            r = b.rect
            hov = hud.hover == b.id
            rounded(p, r, 12 * s, QColor(28, 22, 17, 240), QPen(GOLD if (b.on or hov) else QColor(150, 118, 64),
                                                                    (3.0 if b.on else 1.4) * s))
            pr = QRectF(r.left() + 6 * s, r.top() + 6 * s, r.width() - 12 * s, r.height() - 52 * s)
            if b.id == "ro_do:new":
                text(p, pr, "+", serif(90 * s), GOLD if hov else DIM)
            else:
                _portrait(p, g, c.look(b.id.split(":", 1)[1]), pr, s)
                if c.built_in(b.id.split(":", 1)[1]):
                    text(p, QRectF(pr.left() + 8 * s, pr.top() + 6 * s, pr.width(), 20 * s), "built in", font(13 * s),
                         DIM, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, shadow=True)
            text(p, QRectF(r.left(), r.bottom() - 44 * s, r.width(), 38 * s), b.label, font(19 * s, True), CREAM)
    elif scr == "setup":
        rects, _side = _setup_rects(w, h, s)
        for i, C in enumerate(rects):
            pr = QRectF(C.center().x() - 140 * s, C.top() + 46 * s, 280 * s, 350 * s)
            _portrait(p, g, g.cast.look(g.cast.chairs[i]["who"]), pr, s)


def _portrait(p: QPainter, g, look: dict, r: QRectF, s: float) -> None:  # noqa: ANN001
    img = g.portraits.get(look)
    if img is None or img.isNull():
        rounded(p, r, 10 * s, QColor(18, 14, 11, 255))
        text(p, r, "...", serif(30 * s), DIM)
        return
    p.save()
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawImage(r, img)
    p.restore()
    p.setPen(QPen(QColor(0, 0, 0, 120), 1.0 * s))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(r, 6 * s, 6 * s)


def _picker(p: QPainter, g, w: float, h: float, s: float) -> None:  # noqa: ANN001
    ed = g.edit
    R = picker_rect(w, h, s)
    rounded(p, R, 14 * s, QColor(24, 19, 15, 248), QPen(GOLD, 1.6 * s))
    text(p, QRectF(R.left(), R.top() + 12 * s, R.width(), 30 * s), f"Any colour: {COLOUR_NAMES.get(ed.pick, '')}",
         font(18 * s, True), CREAM)
    hh, ss, vv = ed.hsv
    sq = _sv_rect(R, s)
    pure = QColor.fromHsvF(hh, 1.0, 1.0)
    gx = QLinearGradient(sq.topLeft(), sq.topRight())
    gx.setColorAt(0, QColor(255, 255, 255))
    gx.setColorAt(1, pure)
    p.fillRect(sq, gx)
    gy = QLinearGradient(sq.topLeft(), sq.bottomLeft())
    gy.setColorAt(0, QColor(0, 0, 0, 0))
    gy.setColorAt(1, QColor(0, 0, 0, 255))
    p.fillRect(sq, gy)
    hr = _hue_rect(R, s)
    gh = QLinearGradient(hr.topLeft(), hr.topRight())
    for k in range(7):
        gh.setColorAt(k / 6, QColor.fromHsvF(min(k / 6, 0.999), 1.0, 1.0))
    p.fillRect(hr, gh)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255), 2.0 * s))
    p.drawEllipse(QPointF(sq.left() + ss * sq.width(), sq.top() + (1 - vv) * sq.height()), 7 * s, 7 * s)
    p.drawRect(QRectF(hr.left() + hh * hr.width() - 3 * s, hr.top() - 3 * s, 6 * s, hr.height() + 6 * s))
    rounded(p, QRectF(R.right() - 70 * s, R.top() + 14 * s, 40 * s, 28 * s), 6 * s, QColor(ed.look[ed.pick]),
            QPen(CREAM, 1.2 * s))


# --- the portraits ------------------------------------------------------------------------------------------------------

class Portraits:
    """Pictures of characters from the 3D model, drawn a couple a frame and kept (by look, not by name)."""

    W, H = 240, 300
    KEEP = 90

    def __init__(self) -> None:
        self.images: OrderedDict = OrderedDict()
        self.want: list = []
        self.scene = None

    def get(self, look: dict) -> QImage | None:
        key = avatar.key_of(look)
        img = self.images.get(key)
        if img is not None:
            self.images.move_to_end(key)
            return img
        if all(k != key for k, _lk in self.want):
            self.want.append((key, look))
        return None

    def pump(self, renderer, n: int = 2) -> None:  # noqa: ANN001 - gfx.Renderer
        from .scene import Scene
        while self.want and n > 0:
            key, look = self.want.pop(0)
            n -= 1
            try:
                if self.scene is None:
                    sc = Scene(0)
                    sc.mode = "creator"
                    sc.orbit = list(PORTRAIT_ORBIT)
                    sc.sync({"counts": [0, 0, 0, 0], "hand": [], "phase": "title"})
                    self.scene = sc
                sc = self.scene
                sc.set_look(2, avatar.build(look))
                for _ in range(24):
                    sc.update(1 / 60)
                sc.set_view(self.W, self.H)
                fr = gfx.Frame()
                sc.frame(fr)
                self.images[key] = renderer.render(fr, self.W, self.H, 1.0)
            except Exception:  # noqa: BLE001 - a missing picture is never worth a crash
                log.warning("Euchre: a portrait could not be drawn", exc_info=True)
                self.images[key] = QImage()
            while len(self.images) > self.KEEP:
                self.images.popitem(last=False)


__all__ = ["Editor", "Portraits", "click", "finish", "layout", "open_creator", "paint", "paint_over", "pick_at"]
