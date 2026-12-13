"""The hero card (hold Hero info, F2 by default): what a hero does, every number read from the game's own data
(data.py), drawn over the match or the hero select like the rest of the HUD. Nothing in it is sent anywhere: it is one
player's overlay."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPen

from . import hud
from .data import (ARMOR_BLOCK, GOLD, MELEE_CD, MELEE_DMG, MELEE_RANGE, REGEN_DELAY, REGEN_RATE, ROLE_LABEL, ROLE_RGB,
                   SHIELD_DELAY, SHIELD_RATE, ULT_PASSIVE, Hero)

A = Qt.AlignmentFlag
WRAP = int(A.AlignLeft | A.AlignTop) | int(Qt.TextFlag.TextWordWrap)
KEYS = {"fire": "LMB", "alt": "RMB", "a1": "SHIFT", "a2": "E", "ult": "Q", "melee": "V", "info": "F2"}  # (defaults)


def n(v: float) -> str:
    """A number as the card shows it: 5, 2.2, 0.25 (never 5.0)."""
    return f"{v:.2f}".rstrip("0").rstrip(".")


def weapon_stats(w) -> list:  # noqa: ANN001 - data.Weapon
    if w.kind == "cone":
        out = [f"{n(w.dmg)} damage a second", f"reach {n(w.rng)} m"]
        if w.heal:
            out.append(f"heals allies {n(w.heal)} a second")
        out.append(f"{w.mag} fuel, {n(w.use)} used a second")
    else:
        out = [f"{n(w.dmg)} damage a round" + (f", {w.burst}-round bursts" if w.burst > 1 else ""),
               f"{n(w.rate)} {'bursts' if w.burst > 1 else 'shots'} a second"]
        if w.splash:
            out.append(f"{n(w.splash_dmg)} splash within {n(w.splash)} m")
        if w.heal:
            out.append(f"heals allies {n(w.heal)} a round")
        if w.far_mult < 1.0:
            out.append(f"falls to {n(w.far_mult * 100)}% from {n(w.near)} to {n(w.far)} m")
        if w.head != 1.0:
            out.append(f"head x{n(w.head)}")
        out.append(f"{w.mag} rounds")
    out.append(f"reload {n(w.reload)} s")
    return out


def ability_stats(ab, ult: bool = False) -> list:  # noqa: ANN001 - data.Ability
    out = [f"{ab.cost} points to charge"] if ult else [f"{n(ab.cd)} s cooldown"]
    if ab.charges > 1:
        out.append(f"{ab.charges} charges")
    if ab.dur:
        out.append(f"lasts {n(ab.dur)} s")
    return out


def rows(hero: Hero, keys: dict | None = None) -> list:
    """The card's rows, top to bottom: (heading, key, icon name or "", name, [numbers], what it does)."""
    k = {**KEYS, **(keys or {})}
    w = hero.weapon
    alt = ("Hold to steady the sight and zoom in for long shots." if hero.id == "flint"
           else "This hero's right button does nothing.")
    passive = [f"health comes back {n(REGEN_RATE)} a second after {n(REGEN_DELAY)} s unhurt"]
    if hero.shield:
        passive.append(f"shields refill {n(SHIELD_RATE)} a second after {n(SHIELD_DELAY)} s unhurt")
    if hero.armor:
        passive.append(f"armour: each hit loses {n(ARMOR_BLOCK)} (at most half)")
    passive.append(f"ultimate charges {n(ULT_PASSIVE)} points a second")
    return [
        ("PRIMARY FIRE", k["fire"], "", w.name, weapon_stats(w), w.desc),
        ("SECONDARY", k["alt"], "", "Steady sight" if hero.id == "flint" else "None", [], alt),
        ("ABILITY", k["a1"], hero.a1.id, hero.a1.name, ability_stats(hero.a1), hero.a1.desc),
        ("ABILITY", k["a2"], hero.a2.id, hero.a2.name, ability_stats(hero.a2), hero.a2.desc),
        ("MELEE", k["melee"], "melee", "Quick strike",
         [f"{n(MELEE_DMG)} damage", f"reach {n(MELEE_RANGE)} m", f"every {n(MELEE_CD)} s"],
         "A blow with whatever is in your hands, up close."),
        ("PASSIVE", "", hero.role, "Always on", passive,
         "Damage and healing charge the ultimate faster still."),
        ("ULTIMATE", k["ult"], hero.ult.id, hero.ult.name, ability_stats(hero.ult, True), hero.ult.desc),
    ]


def layout(hero: Hero, w: int, h: int, keys: dict | None = None) -> tuple:
    """(panel rect, scale, [(kind, rect, text, font size, flags)]): every text with the box it is drawn in, made to
    fit (the font steps down until the whole card fits the screen)."""
    rs = rows(hero, keys)
    k = 1.0
    while True:
        s = h / 780.0 * k
        pw, top = min(w * 0.9, 1100 * s), 66 * s
        px = (w - pw) / 2
        left = 250 * s
        cx = px + left + 24 * s  # the rows' column
        cw = px + pw - 22 * s - cx
        tw = cw - 74 * s  # beside the key chip and the icon
        items = []
        y = top + 22 * s
        for head, key, ic, name, nums, desc in rs:
            fm_h = QFontMetricsF(hud.fnt(12.5 * s))
            items.append(("head", QRectF(cx + 74 * s, y, tw, fm_h.height() + 2), f"{head}  ·  {name}".upper(),
                          12.5 * s,
                          int(A.AlignLeft | A.AlignTop)))
            items.append(("key", QRectF(cx, y + 2 * s, 54 * s, 26 * s), key, 13 * s, int(A.AlignCenter)))
            if ic:
                items.append(("icon", QRectF(cx + 58 * s, y + 4 * s, 12 * s, 12 * s), ic, 0, 0))
            y += fm_h.height() + 4 * s
            if nums:
                line = "   ·   ".join(nums)
                hn = QFontMetricsF(hud.fnt(14 * s)).boundingRect(QRectF(0, 0, tw, 1e5), WRAP, line).height()
                items.append(("nums", QRectF(cx + 74 * s, y, tw, hn + 2), line, 14 * s, WRAP))
                y += hn + 2 * s
            hd = QFontMetricsF(hud.fnt(13.5 * s, False)).boundingRect(QRectF(0, 0, tw, 1e5), WRAP, desc).height()
            items.append(("desc", QRectF(cx + 74 * s, y, tw, hd + 2), desc, 13.5 * s, WRAP))
            y += hd + 12 * s
        foot = 30 * s
        # the left column: portrait, name, stats, then the blurb
        stats = 2 + (hero.armor > 0) + (hero.shield > 0) + 1
        lw = left - 10 * s
        fb = QFontMetricsF(hud.fnt(12 * s, False))
        hb = fb.boundingRect(QRectF(0, 0, lw - 12 * s, 1e5), WRAP, hero.blurb).height()
        ph = max(y - top + foot, 266 * s + stats * 24 * s + 10 * s + hb + 24 * s)
        if top + ph <= h * 0.97 or k < 0.5:
            break
        k *= 0.94
    close = f"Release {({**KEYS, **(keys or {})})['info']} to close"
    items.append(("foot", QRectF(cx, top + ph - foot, cw, 22 * s), close, 11 * s,
                  int(A.AlignRight | A.AlignVCenter)))
    # who the hero is, down the left
    lx = px + 22 * s
    items += [("portrait", QRectF(lx + lw / 2 - 64 * s, top + 22 * s, 128 * s, 128 * s), hero.id, 0, 0),
              ("name", QRectF(lx, top + 158 * s, lw, 40 * s), hero.name, 34 * s, int(A.AlignHCenter | A.AlignVCenter)),
              ("title", QRectF(lx, top + 198 * s, lw, 20 * s), hero.title, 15 * s,
               int(A.AlignHCenter | A.AlignVCenter)),
              ("role", QRectF(lx, top + 226 * s, lw, 22 * s), ROLE_LABEL[hero.role], 14 * s,
               int(A.AlignHCenter | A.AlignVCenter))]
    y = top + 266 * s
    for label, v in (("HEALTH", hero.hp), ("ARMOUR", hero.armor), ("SHIELDS", hero.shield), ("TOTAL", hero.total)):
        if v or label in ("HEALTH", "TOTAL"):
            items.append(("stat", QRectF(lx + 14 * s, y, lw - 28 * s, 22 * s), f"{label}\t{v}", 14 * s, 0))
            y += 24 * s
    items.append(("stat", QRectF(lx + 14 * s, y, lw - 28 * s, 22 * s), f"SPEED\t{n(hero.speed)} m/s", 14 * s, 0))
    y += 34 * s
    items.append(("blurb", QRectF(lx + 6 * s, y, lw - 12 * s, top + ph - y - 12 * s), hero.blurb, 12 * s, WRAP))
    return QRectF(px, top, pw, ph), s, items


def fits(hero: Hero, w: int, h: int, keys: dict | None = None) -> list:
    """The texts of the card that do not fit their box at this size (empty: none cut off)."""
    panel, _s, items = layout(hero, w, h, keys)
    bad = []
    for kind, r, txt, size, flags in items:
        if kind in ("icon", "portrait"):
            continue
        if kind == "stat":
            label, val = txt.split("\t")
            fm = QFontMetricsF(hud.fnt(size))
            need = fm.horizontalAdvance(label) + fm.horizontalAdvance(val) + 12
            if need > r.width():
                bad.append((kind, txt))
            continue
        fm = QFontMetricsF(hud.fnt(size, kind not in ("desc", "blurb", "title")))
        need = fm.boundingRect(QRectF(0, 0, r.width(), 1e5), flags | int(Qt.TextFlag.TextWordWrap), txt)
        if need.width() > r.width() + 0.5 or need.height() > r.height() + 0.5 or not panel.contains(r):
            bad.append((kind, txt))
    return bad


_cache: dict = {}


def paint(p: QPainter, w: int, h: int, g, hero: Hero, keys: dict | None = None) -> None:  # noqa: ANN001
    """Dim the screen and draw the card (drawn once per hero, size and keys, then reused every frame)."""
    dpr = p.device().devicePixelRatioF() if p.device() is not None else 1.0
    key = (hero.id, w, h, round(dpr, 2), tuple(sorted((keys or {}).items())))
    img = _cache.get(key)
    if img is None:
        _cache.clear()
        img = QImage(max(int(w * dpr), 1), max(int(h * dpr), 1), QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(0)
        q = QPainter(img)
        _draw(q, w, h, g, hero, keys)
        q.end()
        _cache[key] = img
    p.fillRect(QRectF(0, 0, w, h), QColor(6, 9, 18, 120))
    p.drawImage(QRectF(0, 0, w, h), img)


def _draw(p: QPainter, w: int, h: int, g, hero: Hero, keys: dict | None) -> None:  # noqa: ANN001
    panel, s, items = layout(hero, w, h, keys)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    p.setPen(hud.NOPEN)
    p.setBrush(QColor(14, 18, 30, 252))
    p.drawPolygon(hud.slant(panel, 0.02))
    left = QRectF(panel.left(), panel.top(), 260 * s, panel.height())
    p.setBrush(hud.col(hero.color, 70))
    p.drawPolygon(hud.slant(left, 0.02))
    p.setBrush(hud.col(hero.glow))
    p.drawRect(QRectF(panel.left() + 4 * s, panel.top(), panel.width() - 8 * s, 3 * s))
    role = hud.col(ROLE_RGB[hero.role])
    for kind, r, txt, size, flags in items:
        if kind == "portrait":
            img = g.portrait(txt, True, False, 128) if g is not None else None
            if img is not None:
                p.drawImage(r, img)
        elif kind == "icon":
            hud.icon(p, txt, r, hud.col(hero.glow))
        elif kind == "key":
            if txt:
                p.setPen(hud.NOPEN)
                p.setBrush(QColor(240, 240, 246, 230))
                p.drawPolygon(hud.slant(r, 0.3))
                hud.text(p, r, txt, size, QColor(14, 18, 30), A.AlignCenter, shadow=False)
        elif kind == "head":
            hud.text(p, r, txt, size, hud.col(GOLD) if txt.startswith("ULTIMATE") else hud.col(hero.glow),
                     A(flags))
        elif kind == "nums":
            p.setFont(hud.fnt(size))
            p.setPen(QColor(255, 255, 255))
            p.drawText(r, flags, txt)
        elif kind in ("desc", "blurb"):
            p.setFont(hud.fnt(size, False))
            p.setPen(QColor(255, 255, 255, 200 if kind == "desc" else 170))
            p.drawText(r, flags, txt)
        elif kind == "name":
            hud.text(p, r, txt, size, QColor(255, 255, 255), A(flags), italic=True)
        elif kind == "title":
            hud.text(p, r, txt, size, QColor(255, 255, 255, 200), A(flags), bold=False)
        elif kind == "role":
            hud.text(p, r, txt, size, role, A(flags))
        elif kind == "stat":
            label, val = txt.split("\t")
            hud.text(p, r, label, size, QColor(255, 255, 255, 160), A.AlignLeft | A.AlignVCenter, bold=False)
            hud.text(p, r, val, size, QColor(255, 255, 255), A.AlignRight | A.AlignVCenter)
        elif kind == "foot":
            hud.text(p, r, txt, size, QColor(255, 255, 255, 140), A(flags), bold=False)
    p.setPen(QPen(QColor(255, 255, 255, 30), 1))
    p.drawLine(int(left.right()), int(panel.top() + 14 * s), int(left.right()), int(panel.bottom() - 14 * s))
