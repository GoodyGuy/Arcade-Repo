"""The characters of EUCHRE: what a look is (ids and colours only), the built-in characters, checking a look that came
from a save or the network, and putting a look's mesh together from the modules in assets/parts.npz (made in Blender
by assets/src/parts.py). No Qt and no graphics here: ``build`` returns rows for gfx.py.

A look is a small dict: a name, one id for each choice in ``CHOICES``, a colour ("#rrggbb") for each of ``COLOURS``
and a list of ``EXTRAS``. ``clean_look`` turns anything at all into a valid look (an unknown or bad value takes the
default's), so a damaged save or a hostile peer can never break a character or the game."""

from __future__ import annotations

import hashlib
import json
import logging
import random
import re
from collections import OrderedDict
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)
F32 = np.float32
ASSETS = Path(__file__).parent / "assets"
NAME_MAX = 14

CHOICES = {
    "build": ("slim", "average", "broad"),
    "height": ("xs", "s", "m", "l", "xl"),
    "face": ("oval", "round", "square", "long", "heart"),
    "eyes": ("round", "almond", "narrow", "wide", "sleepy"),
    "brows": ("straight", "arched", "thick", "thin", "bushy"),
    "nose": ("button", "long", "broad", "pointed", "round"),
    "mouth": ("neutral", "smile", "grin", "small", "full"),
    "ears": ("small", "normal", "large"),
    "cheeks": ("none", "blush", "freckles", "both"),
    "age": ("none", "some", "lots"),
    "hair": ("bald", "receding", "short", "combed", "messy", "curly", "mohawk", "bob", "long", "ponytail", "bun",
             "braids"),
    "beard": ("none", "stubble", "moustache", "handlebar", "goatee", "short", "full", "chops"),
    "hat": ("none", "flatcap", "beanie", "cowboy", "baseball", "sunhat", "crown", "headband"),
    "glasses": ("none", "round", "square", "sun", "halfmoon"),
    "top": ("sweater", "turtleneck", "plaid", "cardigan", "hoodie", "suit", "tshirt", "vest"),
    "pattern": ("plain", "plaid", "stripes", "knit", "dots"),
}
LABELS = {  # what the creator calls each id (when not just the id with a capital)
    "xs": "Very short", "s": "Short", "m": "Medium", "l": "Tall", "xl": "Very tall", "flatcap": "Flat cap",
    "cowboy": "Cowboy hat", "baseball": "Ball cap", "sunhat": "Sun hat", "sun": "Sunglasses", "halfmoon": "Half-moon",
    "plaid": "Plaid", "tshirt": "T-shirt", "suit": "Suit jacket", "vest": "Sweater vest", "short": "Short beard",
    "full": "Full beard", "chops": "Mutton chops", "both": "Both", "lots": "Lots", "some": "Some",
    "bowtie": "Bow tie", "watch": "Wristwatch", "bracelet": "Bracelet", "mug": "Mug on the table", "braces": "Braces",
}
COLOURS = ("skin", "hair_c", "eye_c", "top_c", "top2_c", "low_c", "acc_c", "hat_c")
EXTRAS = ("earrings", "necklace", "scarf", "bowtie", "watch", "bracelet", "mug", "braces")
STYLES = ("cautious", "balanced", "bold")

# colour channels of the parts (assets/src/parts.py)
FIXED, SKINC, HAIRC, EYEC, TOP, TOP2, LOW, ACC, HAT, LIPS, CHEEK, FRECKLE, LINE, BROW, STUBBLE = range(15)
PATTERN = 31
PATTERN_KIND = {"plain": 3, "plaid": 5, "stripes": 14, "knit": 4, "dots": 15}  # gfx.py's surface kinds
PARTS = ("legs", "torso", "head", "uarm_l", "farm_l", "hand_l", "uarm_r", "farm_r", "hand_r")
WIDE = {"slim": 0.92, "average": 1.0, "broad": 1.12}
BELLY = {"slim": 0.0, "average": 0.01, "broad": 0.035}
TALL = {"xs": 0.92, "s": 0.96, "m": 1.0, "l": 1.04, "xl": 1.08}
HAT_CUT = {"flatcap": 0.06, "beanie": 0.045, "cowboy": 0.055, "baseball": 0.05, "sunhat": 0.05}  # above the head's middle
HY = 0.13

# swatches the creator offers (any colour can be picked too)
SKIN_TONES = ("#f6dccb", "#eecab0", "#e3b796", "#d9a27e", "#c98d66", "#b97a52", "#a1653f", "#8a5434", "#74442a",
              "#5e3522", "#4a291b", "#3a1f15")
HAIR_COLOURS = ("#161210", "#2f1d14", "#5a3b25", "#8a6440", "#7a3018", "#b8562a", "#c98e5a", "#d8b46a", "#e8dcbc",
                "#9a9894", "#e6e4de", "#3058a8")
EYE_COLOURS = ("#4a2c18", "#21140c", "#7a5a2a", "#a8741e", "#3f7a3a", "#6c7880", "#3a6ea8", "#7fb0d8")
CLOTH_COLOURS = ("#9a2a22", "#b4532a", "#d19a2b", "#efe6d0", "#f2f2ee", "#8a8a88", "#3a3a3e", "#1c1b1e", "#25304f",
                 "#3460a0", "#2a6b70", "#3a6040", "#6b6a32", "#6a4a30", "#6a2f5a", "#d07a8a")


def _hex(rgb: tuple) -> str:
    return "#" + "".join(f"{min(max(int(round(c * 255)), 0), 255):02x}" for c in rgb)


def rgb(h: str) -> tuple:
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5))


def _look(name: str, colours: dict, extras: tuple = (), **choice) -> dict:
    out = {"name": name}
    for k, opts in CHOICES.items():
        out[k] = choice.get(k, opts[0] if k not in ("build", "height", "ears", "top") else
                            {"build": "average", "height": "m", "ears": "normal", "top": "sweater"}[k])
    for k in COLOURS:
        v = colours.get(k, (0.5, 0.5, 0.5))
        out[k] = v if isinstance(v, str) else _hex(v)
    out["extras"] = [x for x in EXTRAS if x in extras]
    return out


# the built-in characters (original)
BUILT_IN = {
    "bill": _look("Bill", {"skin": (0.86, 0.6, 0.47), "hair_c": (0.42, 0.34, 0.27), "eye_c": (0.16, 0.11, 0.08),
                           "top_c": (0.6, 0.13, 0.1), "top2_c": (0.09, 0.07, 0.07), "low_c": (0.2, 0.26, 0.38),
                           "acc_c": (0.56, 0.1, 0.09), "hat_c": (0.3, 0.27, 0.22)},
                  ("scarf", "braces", "mug"), build="broad", face="round", brows="thick", nose="broad", cheeks="blush",
                  age="some", hair="combed", beard="full", hat="flatcap", top="plaid", pattern="plaid"),
    "mabel": _look("Mabel", {"skin": (0.93, 0.76, 0.66), "hair_c": (0.8, 0.79, 0.77), "eye_c": (0.25, 0.32, 0.4),
                             "top_c": (0.16, 0.42, 0.44), "top2_c": (0.94, 0.9, 0.82), "low_c": (0.3, 0.28, 0.32),
                             "acc_c": (0.62, 0.3, 0.36), "hat_c": (0.5, 0.4, 0.5)},
                   ("earrings", "necklace", "watch"), build="slim", height="s", eyes="almond", brows="thin",
                   mouth="smile", cheeks="blush", age="lots", hair="bun", glasses="round", top="cardigan",
                   pattern="knit"),
    "rosa": _look("Rosa", {"skin": (0.72, 0.5, 0.36), "hair_c": (0.13, 0.08, 0.06), "eye_c": (0.12, 0.07, 0.04),
                           "top_c": (0.82, 0.6, 0.17), "top2_c": (0.3, 0.2, 0.1), "low_c": (0.16, 0.15, 0.18),
                           "acc_c": (0.7, 0.2, 0.2), "hat_c": (0.3, 0.2, 0.2)},
                  ("earrings", "mug"), face="heart", eyes="almond", brows="arched", nose="pointed", mouth="full",
                  hair="ponytail", top="turtleneck", pattern="knit"),
    "theo": _look("Theo", {"skin": (0.95, 0.8, 0.68), "hair_c": (0.1, 0.07, 0.05), "eye_c": (0.3, 0.22, 0.14),
                           "top_c": (0.22, 0.38, 0.26), "top2_c": (0.93, 0.93, 0.9), "low_c": (0.5, 0.42, 0.3),
                           "acc_c": (0.55, 0.16, 0.14), "hat_c": (0.3, 0.3, 0.3)},
                  ("watch",), height="l", face="long", nose="long", hair="curly", top="vest", pattern="knit"),
    "walt": _look("Walt", {"skin": (0.96, 0.84, 0.76), "hair_c": (0.9, 0.89, 0.86), "eye_c": (0.4, 0.5, 0.6),
                           "top_c": (0.15, 0.18, 0.3), "top2_c": (0.95, 0.95, 0.93), "low_c": (0.16, 0.18, 0.28),
                           "acc_c": (0.48, 0.08, 0.16), "hat_c": (0.2, 0.2, 0.2)},
                  ("bowtie", "watch"), build="slim", height="xl", face="long", eyes="narrow", brows="bushy",
                  nose="long", mouth="small", age="lots", hair="receding", beard="handlebar", glasses="halfmoon",
                  top="suit", pattern="plain"),
    "june": _look("June", {"skin": (0.45, 0.29, 0.2), "hair_c": (0.07, 0.05, 0.05), "eye_c": (0.18, 0.1, 0.06),
                           "top_c": (0.92, 0.45, 0.38), "top2_c": (0.95, 0.9, 0.82), "low_c": (0.22, 0.3, 0.45),
                           "acc_c": (0.95, 0.8, 0.3), "hat_c": (0.1, 0.55, 0.55)},
                  ("earrings", "mug"), build="slim", height="s", eyes="wide", brows="arched", mouth="smile",
                  cheeks="freckles", hair="braids", hat="headband", top="hoodie", pattern="plain"),
    "hank": _look("Hank", {"skin": (0.78, 0.55, 0.4), "hair_c": (0.55, 0.52, 0.48), "eye_c": (0.35, 0.45, 0.5),
                           "top_c": (0.25, 0.38, 0.62), "top2_c": (0.86, 0.87, 0.9), "low_c": (0.3, 0.25, 0.2),
                           "acc_c": (0.9, 0.9, 0.88), "hat_c": (0.62, 0.46, 0.28)},
                  ("watch", "mug"), build="broad", height="l", face="square", eyes="sleepy", brows="thick",
                  nose="broad", age="some", hair="short", beard="chops", hat="cowboy", top="plaid", pattern="plaid"),
    "ivy": _look("Ivy", {"skin": (0.98, 0.86, 0.77), "hair_c": (0.72, 0.33, 0.14), "eye_c": (0.25, 0.45, 0.25),
                         "top_c": (0.15, 0.2, 0.38), "top2_c": (0.95, 0.95, 0.93), "low_c": (0.35, 0.35, 0.38),
                         "acc_c": (0.2, 0.55, 0.6), "hat_c": (0.3, 0.3, 0.3)},
                 ("mug",), height="xs", face="round", brows="thin", nose="round", mouth="grin", cheeks="both",
                 hair="bob", glasses="square", top="tshirt", pattern="stripes"),
}
ROSTER_ORDER = ("bill", "mabel", "rosa", "theo", "walt", "june", "hank", "ivy")
DEFAULT = _look("You", {"skin": SKIN_TONES[3], "hair_c": HAIR_COLOURS[2], "eye_c": EYE_COLOURS[0],
                        "top_c": CLOTH_COLOURS[9], "top2_c": CLOTH_COLOURS[3], "low_c": CLOTH_COLOURS[6],
                        "acc_c": CLOTH_COLOURS[0], "hat_c": CLOTH_COLOURS[6]}, (), hair="short", pattern="knit")
SEAT_DEFAULTS = ("theo", "bill", "mabel", "rosa")  # who sits in each chair when nobody chose (seat 0: you, alone)
_HEX = re.compile(r"#[0-9a-fA-F]{6}")


def clean_text(v, limit: int = NAME_MAX) -> str:  # noqa: ANN001
    if not isinstance(v, str):
        return ""
    return " ".join("".join(ch for ch in v if ch.isprintable()).split())[:limit].strip()


def clean_look(raw, base: dict | None = None) -> dict:  # noqa: ANN001 - anything (a save, a peer)
    """A valid look from anything: every field checked; an unknown or bad one takes ``base``'s (the default's)."""
    base = base if isinstance(base, dict) and base.get("_ok") else _ok(base if isinstance(base, dict) else DEFAULT)
    out = {k: (list(v) if isinstance(v, list) else v) for k, v in base.items() if k != "_ok"}
    if not isinstance(raw, dict):
        return out
    try:
        name = clean_text(raw.get("name"))
        if name:
            out["name"] = name
        for k, opts in CHOICES.items():
            v = raw.get(k)
            if isinstance(v, str) and v in opts:
                out[k] = v
        for k in COLOURS:
            v = raw.get(k)
            if isinstance(v, str) and _HEX.fullmatch(v):
                out[k] = v.lower()
        ex = raw.get("extras")
        if isinstance(ex, list):
            got = {x for x in ex[:16] if isinstance(x, str)}
            out["extras"] = [x for x in EXTRAS if x in got]
    except Exception:  # noqa: BLE001 - a look is never worth a crash: what was checked so far stands
        log.debug("Euchre: a look could not be read", exc_info=True)
    return out


def _ok(d: dict) -> dict:
    """``d`` checked against the default itself (the base for clean_look)."""
    out = {"name": clean_text(d.get("name")) or "Player"}
    for k, opts in CHOICES.items():
        out[k] = d.get(k) if d.get(k) in opts else DEFAULT[k]
    for k in COLOURS:
        v = d.get(k)
        out[k] = v.lower() if isinstance(v, str) and _HEX.fullmatch(v) else DEFAULT[k]
    ex = d.get("extras") if isinstance(d.get("extras"), list) else []
    out["extras"] = [x for x in EXTRAS if x in ex]
    out["_ok"] = True
    return out


def built_in(cid: str) -> dict:
    return clean_look(BUILT_IN.get(cid, BUILT_IN["bill"]))


def random_look(rng: random.Random, name: str = "") -> dict:
    lk = {k: rng.choice(opts) for k, opts in CHOICES.items()}
    if rng.random() < 0.45:
        lk["beard"] = "none"
    if rng.random() < 0.5:
        lk["hat"] = "none"
    if rng.random() < 0.55:
        lk["glasses"] = "none"
    lk["skin"] = rng.choice(SKIN_TONES)
    lk["hair_c"] = rng.choice(HAIR_COLOURS[:11] if rng.random() < 0.9 else HAIR_COLOURS)
    lk["eye_c"] = rng.choice(EYE_COLOURS)
    for k in ("top_c", "top2_c", "low_c", "acc_c", "hat_c"):
        lk[k] = rng.choice(CLOTH_COLOURS)
    lk["extras"] = [x for x in EXTRAS if rng.random() < (0.12 if x == "braces" else 0.28)]
    lk["name"] = name or "Player"
    return clean_look(lk)


def label(v: str) -> str:
    return LABELS.get(v, v[:1].upper() + v[1:])


def key_of(look: dict) -> str:
    """The same for two looks that make the same mesh (the name does not count)."""
    body = json.dumps({k: v for k, v in look.items() if k != "name"}, sort_keys=True)
    return "av:" + hashlib.sha1(body.encode()).hexdigest()[:16]


# --- the mesh ------------------------------------------------------------------------------------------------------------

_PARTS = None
_BUILT: OrderedDict = OrderedDict()


def _parts():  # noqa: ANN202
    global _PARTS
    if _PARTS is None:
        try:
            with np.load(ASSETS / "parts.npz", allow_pickle=False) as z:
                d = {k: z[k] for k in ("pos", "nrm", "col", "ao", "kind", "part", "chan", "names", "first", "count")}
                meta = json.loads(str(z["meta"]))
            index = {str(n): (int(f), int(c)) for n, f, c in zip(d["names"], d["first"], d["count"], strict=False)}
            _PARTS = {"pos": d["pos"].astype(F32), "nrm": d["nrm"].astype(F32) / 127.0,
                      "col": d["col"].astype(F32) / 255.0, "ao": d["ao"].astype(F32) / 255.0,
                      "kind": d["kind"].astype(F32), "part": d["part"].astype(F32), "chan": d["chan"],
                      "index": index, "meta": meta}
        except (OSError, KeyError, ValueError):
            log.warning("Euchre: the character parts could not be read", exc_info=True)
            _PARTS = {}
    return _PARTS


def ok() -> bool:
    return bool(_parts())


def modules(look: dict) -> list:
    f = look["face"]
    out = ["face." + f, "eyes." + look["eyes"], "brows." + look["brows"], "nose." + look["nose"],
           "mouth." + look["mouth"], "ears." + look["ears"], "legs", "neck", "hands", "top." + look["top"]]
    if look["cheeks"] in ("blush", "both"):
        out.append("blush." + f)
    if look["cheeks"] in ("freckles", "both"):
        out.append("freckles." + f)
    if look["age"] != "none":
        out.append(("age1." if look["age"] == "some" else "age2.") + f)
    if look["hair"] != "bald":
        out.append("hair." + look["hair"])
    b = look["beard"]
    if b == "stubble":
        out.append("stubble." + f)
    elif b == "short":
        out += ["shortbeard." + f, "beard.moustache"]
    elif b != "none":
        out.append("beard." + b)
    if look["hat"] != "none":
        out.append("hat." + look["hat"])
    if look["glasses"] != "none":
        out.append("glasses." + look["glasses"])
    out += ["x." + x for x in look["extras"]]
    return out


def palette(look: dict) -> np.ndarray:
    P = np.ones((32, 3), F32)
    skin, hair = np.array(rgb(look["skin"]), F32), np.array(rgb(look["hair_c"]), F32)
    for ch, k in ((SKINC, "skin"), (HAIRC, "hair_c"), (EYEC, "eye_c"), (TOP, "top_c"), (TOP2, "top2_c"),
                  (LOW, "low_c"), (ACC, "acc_c"), (HAT, "hat_c")):
        P[ch] = rgb(look[k])
    P[LIPS] = skin * (0.74, 0.5, 0.53)
    P[CHEEK] = np.minimum(skin * (1.03, 0.8, 0.8), 1.0)
    P[FRECKLE] = skin * (0.8, 0.63, 0.53)
    P[LINE] = skin * (0.88, 0.8, 0.77)
    P[BROW] = hair * 0.82
    P[STUBBLE] = skin * 0.55 + hair * 0.6 * 0.45
    return P


def build(look: dict) -> dict:
    """The look's mesh: ``rows`` (n x 12 float32: position, normal, colour, occlusion, kind, part), ``fp`` (the part
    seen in first person: forearms, hands and the mug), the pose's measures (``sh`` the shoulders' half-width, ``sh_y``
    their height and ``neck`` the head's joint above the waist), ``col2`` (the pattern's second colour) and ``key``."""
    key = key_of(look)
    got = _BUILT.get(key)
    if got is not None:
        _BUILT.move_to_end(key)
        return got
    wide, tall = WIDE[look["build"]], TALL[look["height"]]
    info = {"key": key, "sh": 0.185 * wide, "sh_y": 0.405 * tall, "neck": 0.47 * tall,
            "col2": rgb(look["top2_c"]), "rows": np.zeros((0, 12), F32), "fp": np.zeros((0, 12), F32)}
    g = _geom(look)
    if g is not None:  # the shape is kept: a change of colour only paints it again
        pal = palette(look)
        chan = g["chan"]
        rows = g["rows"].copy()
        rows[:, 6:9] = np.clip(np.where((chan == FIXED)[:, None], g["base"], g["base"] * pal[chan]), 0.0, 1.0)
        info["rows"], info["fp"] = rows, np.ascontiguousarray(rows[g["fp"]])
    _BUILT[key] = info
    while len(_BUILT) > 48:
        _BUILT.popitem(last=False)
    return info


_GEOM: OrderedDict = OrderedDict()


def _geom(look: dict) -> dict | None:
    """The shape of a look (everything but its colours): rows without colours, each row's own colour and channel."""
    gkey = json.dumps([look[k] for k in CHOICES] + [look["extras"]])
    got = _GEOM.get(gkey)
    if got is not None:
        _GEOM.move_to_end(gkey)
        return got
    P = _parts()
    if not P:
        return None
    wide, belly, tall = WIDE[look["build"]], BELLY[look["build"]], TALL[look["height"]]
    names = [n for n in modules(look) if n in P["index"]]
    spans = [P["index"][n] for n in names]
    idx = np.concatenate([np.arange(f, f + c) for f, c in spans]) if spans else np.zeros(0, int)
    mod_of = np.repeat(np.arange(len(names)), [c for _f, c in spans])
    pos, part, chan = P["pos"][idx].copy(), P["part"][idx], P["chan"][idx]
    kind = P["kind"][idx].copy()
    kind[kind == PATTERN] = PATTERN_KIND[look["pattern"]]
    # fit the features to the face: forward or back with its front, the ears out to its sides
    fm, oval = P["meta"]["faces"][look["face"]], P["meta"]["faces"]["oval"]
    for i, n in enumerate(names):
        sel = mod_of == i
        if n.startswith(("eyes.", "brows.", "nose.", "glasses.")):
            pos[sel, 2] += fm["front"] - oval["front"]
        elif n.startswith(("mouth.", "beard.")):
            pos[sel, 2] += fm["mouth"] - oval["mouth"]
        elif n.startswith("ears.") or n == "x.earrings":
            pos[sel, 0] += np.sign(pos[sel, 0]) * (fm["side"] - oval["side"])
    # under a hat, the hair above its band is not there
    cut = HAT_CUT.get(look["hat"])
    keep = np.ones(len(pos), bool)
    if cut is not None:
        hair_mods = [i for i, n in enumerate(names) if n.startswith("hair.")]
        if hair_mods:
            hm = np.isin(mod_of, hair_mods)
            mid_y = pos[:, 1].reshape(-1, 3).mean(1).repeat(3)
            keep &= ~(hm & (mid_y > HY + cut))
    # the build and the height
    mug = np.isin(mod_of, [i for i, n in enumerate(names) if n == "x.mug"])
    y = pos[:, 1]
    t = part == 1
    neck_keep = np.clip((y - 0.40) / 0.06, 0.0, 1.0)
    pos[t, 0] *= (wide + (1.0 - wide) * neck_keep[t])
    front = t & (pos[:, 2] > 0)
    bump = np.clip((0.36 - y) / 0.24, 0.0, 1.0)
    pos[front, 2] += belly * bump[front] * np.clip(pos[front, 2] / 0.12, 0.0, 1.3)
    pos[t, 1] *= tall
    arms = np.isin(part, (3, 4, 6, 7))
    k = 1.0 + (wide - 1.0) * 0.8
    pos[arms, 0] *= k
    pos[arms, 2] *= k
    hands = np.isin(part, (5, 8))
    pos[hands, 0] *= 1.0 + (wide - 1.0) * 0.4
    legs = (part == 0) & ~mug
    pos[legs, 0] *= wide
    rows = np.zeros((int(keep.sum()), 12), F32)
    rows[:, 0:3] = pos[keep]
    rows[:, 3:6] = P["nrm"][idx][keep]
    rows[:, 9] = P["ao"][idx][keep]
    rows[:, 10] = kind[keep]
    rows[:, 11] = part[keep]
    got = {"rows": rows, "base": P["col"][idx][keep], "chan": chan[keep],
           "fp": np.isin(part[keep], (4, 5, 7, 8)) | mug[keep]}  # (first person: forearms, hands and the mug)
    _GEOM[gkey] = got
    while len(_GEOM) > 24:
        _GEOM.popitem(last=False)
    return got


__all__ = ["BUILT_IN", "CHOICES", "CLOTH_COLOURS", "COLOURS", "DEFAULT", "EXTRAS", "EYE_COLOURS", "HAIR_COLOURS",
           "ROSTER_ORDER", "SEAT_DEFAULTS", "SKIN_TONES", "STYLES", "build", "built_in", "clean_look", "clean_text",
           "key_of", "label", "random_look", "rgb"]
