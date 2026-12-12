"""BlockCraft's newer animals and night creatures: their models (boxes with skins painted by code, like the first
ones), what they are (the tables of entities.py), how they think, and the coats the older animals may wear.

Land: goat, deer, bear, snow fox, monkey, turtle, crab, shadecat (stalks), scorpion, bone archers (three kinds).
Air: bee, firefly, eagle.  Water: reef fish, dolphin, whale, shark, angler, squid, glow squid.
The game's side of it (who appears where, shearing, milk, eggs, honey, leads, taming) is faunamix.py."""

from __future__ import annotations

import math

import numpy as np

from app.arcade.games.blockcraft import bestiary as BE
from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import entities as E
from app.arcade.games.blockcraft.entities import TICK, _box_tex, _face_tex, _head_front

_EYE = (22, 18, 14)


def _dark(c: tuple, k: float = 0.78) -> tuple:
    return tuple(int(v * k) for v in c)


def _quad(coat: tuple, seed: int, body: tuple, head: tuple, leg: tuple, face: np.ndarray | None = None,
          patches: tuple | None = None, belly: tuple | None = None, legs: tuple | None = None) -> tuple:
    """A four-legged animal: (parts, the head's pivot). ``body``/``head``: (w, h, d) px, ``leg``: (w, length)."""
    bw, bh, bd = body
    hw, hh, hd = head
    lw, ll = leg
    f = face if face is not None else _head_front(coat, eye=_EYE, white=False, seed=seed)
    trunk = _box_tex(coat, seed + 1, patches=patches)
    if belly:
        trunk[3] = _face_tex(belly, seed + 4)
    limb = _box_tex(legs or _dark(coat), seed + 3)
    pivot = (0, ll + bh - 1, bd / 2)
    parts = [((bw, bh, bd), (0, ll, 0), (0, bh / 2, 0), None, trunk),
             ((hw, hh, hd), pivot, (0, hh / 2 - 1, hd / 2 - 1), "head", _box_tex(coat, seed + 2, f))]
    x, z = (bw - lw) / 2, bd / 2 - lw / 2
    for sx, sz, sw in ((-x, z, "a"), (x, z, "b"), (-x, -z, "b"), (x, -z, "a")):
        parts.append(((lw, ll, lw), (sx, ll, sz), (0, -ll / 2, 0), sw, limb))
    return parts, pivot


def _goat(coat: tuple, seed: int) -> list:
    face = _head_front(coat, eye=(30, 24, 12), white=False, seed=seed)
    face[5:7, 3:5] = (60, 50, 46)
    parts, hp = _quad(coat, seed, (7, 7, 12), (5, 6, 5), (2, 7), face, patches=_dark(coat, 0.9))
    horn = _box_tex((120, 104, 84), seed + 5)
    beard = _box_tex(_dark(coat, 0.7), seed + 6)
    parts += [((1, 4, 1), hp, (-1.5, 6, 0), "head", horn), ((1, 4, 1), hp, (1.5, 6, 0), "head", horn),
              ((1, 1, 2), hp, (-1.5, 8, -1), "head", horn), ((1, 1, 2), hp, (1.5, 8, -1), "head", horn),
              ((1, 3, 1), hp, (0, -2.5, 3), "head", beard),
              ((2, 2, 2), (0, 13, -6), (0, 0, -1), "a", _box_tex(coat, seed + 7))]
    return parts


def _deer(antlers: bool) -> list:
    coat, pale = (156, 108, 66), (232, 220, 196)
    face = _head_front(coat, eye=_EYE, white=False, seed=411)
    face[5:7, 3:5] = (40, 30, 26)
    face[6:8, 1:7] = pale
    parts, hp = _quad(coat, 410, (6, 7, 13), (4, 5, 6), (2, 10), face, patches=pale, belly=pale)
    ear = _box_tex(coat, 416)
    parts += [((1, 2, 1), hp, (-2.5, 4.5, 0), "head", ear), ((1, 2, 1), hp, (2.5, 4.5, 0), "head", ear),
              ((2, 3, 2), (0, 16, -6.5), (0, 0, -1), "a", _box_tex(pale, 417))]
    if antlers:
        bone = _box_tex((222, 208, 176), 418)
        for s in (-1, 1):
            parts += [((1, 5, 1), hp, (s * 1.5, 6.5, 0), "head", bone), ((3, 1, 1), hp, (s * 3, 7, 0), "head", bone),
                      ((1, 3, 1), hp, (s * 4, 8.5, 0), "head", bone), ((1, 1, 3), hp, (s * 1.5, 8.5, 1.5), "head", bone)]
    return parts


def _bear() -> list:
    coat, muzzle = (102, 70, 44), (176, 140, 100)
    face = _head_front(coat, eye=(16, 12, 10), white=False, seed=421)
    parts, hp = _quad(coat, 420, (12, 11, 18), (8, 7, 7), (4, 7), face, patches=(84, 56, 34))
    snout = _box_tex(muzzle, 425)
    snout[4, 0:3, 2:6] = (30, 24, 22)
    ear = _box_tex(_dark(coat), 426)
    parts += [((4, 3, 3), hp, (0, 0.5, 6.5), "head", snout),
              ((2, 2, 1), hp, (-3, 6.5, 1), "head", ear), ((2, 2, 1), hp, (3, 6.5, 1), "head", ear)]
    return parts


def _snow_fox() -> list:
    coat, tip = (238, 240, 246), (196, 206, 222)
    face = _head_front(coat, eye=(30, 40, 70), white=False, seed=431)
    parts, hp = _quad(coat, 430, (5, 5, 10), (5, 5, 4), (2, 4), face, patches=tip, legs=tip)
    snout = _box_tex(coat, 435)
    snout[4, 0:3, 2:6] = (36, 30, 30)
    ear = _box_tex(tip, 436)
    parts += [((2, 2, 3), hp, (0, 0, 4), "head", snout),
              ((1, 3, 1), hp, (-1.5, 5, 0), "head", ear), ((1, 3, 1), hp, (1.5, 5, 0), "head", ear),
              ((3, 3, 7), (0, 7, -5), (0, 0, -3.5), "a", _box_tex(coat, 437, patches=tip))]
    return parts


def _monkey() -> list:
    fur, skin = (116, 80, 50), (214, 176, 136)
    face = _face_tex(skin, 441)
    face[0:2, :] = face[:, 0] = face[:, 7] = fur
    face[3, 2] = face[3, 5] = (30, 20, 14)
    face[5, 3:5] = (120, 80, 60)
    arm = _box_tex(fur, 444)
    body = _box_tex(fur, 442)
    body[4, 2:7, 2:6] = skin
    return [((5, 7, 4), (0, 6, 0), (0, 3.5, 0), None, body),
            ((5, 5, 5), (0, 13, 0), (0, 2.5, 0.5), "head", _box_tex(fur, 443, face)),
            ((1, 2, 1), (0, 13, 0), (-3, 2.5, 0), "head", _box_tex(skin, 445)),
            ((1, 2, 1), (0, 13, 0), (3, 2.5, 0), "head", _box_tex(skin, 445)),
            ((2, 7, 2), (-3.5, 12, 0), (0, -3.5, 0), "a", arm), ((2, 7, 2), (3.5, 12, 0), (0, -3.5, 0), "b", arm),
            ((2, 6, 2), (-1.5, 6, 0), (0, -3, 0), "b", arm), ((2, 6, 2), (1.5, 6, 0), (0, -3, 0), "a", arm),
            ((1, 1, 8), (0, 7, -2), (0, 1, -4), "a", arm)]


def _turtle() -> list:
    shell, skin, belly = (84, 112, 60), (120, 150, 84), (212, 196, 128)
    top = _box_tex(shell, 451, patches=(58, 84, 44))
    top[2, ::3, :] = top[2, :, ::3] = (52, 72, 40)  # the plates
    top[3] = _face_tex(belly, 452)
    flip = _box_tex(skin, 454)
    face = _head_front(skin, eye=(20, 20, 16), white=False, seed=453)
    return [((10, 5, 12), (0, 1, 0), (0, 2.5, 0), None, top),
            ((3, 3, 4), (0, 3, 6), (0, 0, 2), "head", _box_tex(skin, 455, face)),
            ((4, 1, 3), (-5, 2, 4), (-2, -0.5, 0), "a", flip), ((4, 1, 3), (5, 2, 4), (2, -0.5, 0), "b", flip),
            ((3, 1, 3), (-5, 2, -4), (-1.5, -0.5, 0), "b", flip), ((3, 1, 3), (5, 2, -4), (1.5, -0.5, 0), "a", flip),
            ((1, 1, 2), (0, 2, -6), (0, 0, -1), None, flip)]


def _crab() -> list:
    red, pale = (206, 84, 54), (238, 190, 150)
    body = _box_tex(red, 461, patches=(170, 60, 40))
    body[3] = _face_tex(pale, 462)
    leg = _box_tex(_dark(red), 463)
    claw = _box_tex(red, 464, patches=pale)
    eye = _box_tex((20, 20, 20), 465)
    parts = [((8, 3, 6), (0, 2, 0), (0, 1.5, 0), None, body),
             ((1, 2, 1), (-2, 5, 2.5), (0, 1, 0), None, eye), ((1, 2, 1), (2, 5, 2.5), (0, 1, 0), None, eye),
             ((3, 3, 3), (-5, 3, 3), (0, 0, 1.5), "a", claw), ((3, 3, 3), (5, 3, 3), (0, 0, 1.5), "b", claw)]
    for k, z in enumerate((-2, 0, 2)):
        parts += [((2, 2, 1), (-5, 2, z), (0, -1, 0), "a" if k % 2 else "b", leg),
                  ((2, 2, 1), (5, 2, z), (0, -1, 0), "b" if k % 2 else "a", leg)]
    return parts


def _bee() -> list:
    body = _box_tex((240, 196, 52), 471)
    body[:, :, 2:4] = body[:, :, 6:8] = (34, 28, 24)  # the stripes (along its length on every side)
    body[4] = _face_tex((240, 196, 52), 472)
    body[4, 3, 2] = body[4, 3, 5] = (20, 20, 20)
    body[5] = _face_tex((34, 28, 24), 473)
    wing = _box_tex((226, 236, 244), 474)
    return [((4, 4, 6), (0, 1, 0), (0, 2, 0), None, body),
            ((4, 1, 3), (-1, 5, 0), (-1.5, 0.5, 0), "a", wing), ((4, 1, 3), (1, 5, 0), (1.5, 0.5, 0), "b", wing),
            ((1, 1, 1), (0, 2, -3), (0, 0, -0.5), None, _box_tex((34, 28, 24), 475))]


def _firefly() -> list:
    return [((1, 1, 2), (0, 1, 0), (0, 0.5, 0.5), None, _box_tex((50, 44, 36), 481)),
            ((2, 2, 2), (0, 1, -1), (0, 0.5, -1), None, _box_tex((226, 255, 120), 482, patches=(255, 255, 200)))]


def _eagle() -> list:
    brown, white, beak = (92, 62, 40), (240, 238, 230), (240, 190, 50)
    face = _face_tex(white, 491)
    face[3, 1] = face[3, 6] = (30, 24, 16)
    wing = _box_tex(brown, 493, patches=(66, 44, 30))
    return [((4, 5, 8), (0, 2, 0), (0, 2.5, 0), None, _box_tex(brown, 492, patches=(120, 86, 56))),
            ((3, 3, 3), (0, 6, 4), (0, 1.5, 1), "head", _box_tex(white, 494, face)),
            ((1, 1, 2), (0, 6, 4), (0, 1, 3.5), "head", _box_tex(beak, 495)),
            ((8, 1, 5), (-2, 6, 0), (-4, 0, 0), "a", wing), ((8, 1, 5), (2, 6, 0), (4, 0, 0), "b", wing),
            ((4, 1, 4), (0, 3, -4), (0, 0, -2), None, _box_tex(white, 496)),
            ((1, 2, 1), (-1, 2, 0), (0, -1, 0), None, _box_tex(beak, 497)),
            ((1, 2, 1), (1, 2, 0), (0, -1, 0), None, _box_tex(beak, 497))]


def _swimmer(coat: tuple, belly: tuple, seed: int, body: tuple, fin: int, tail: tuple, flat_tail: bool,
             patches: tuple | None = None, mouth: bool = False) -> list:
    """A long body with a back fin, side fins and a tail that beats (up and down when it lies flat)."""
    w, h, d = body
    t = _box_tex(coat, seed, patches=patches)
    t[3] = _face_tex(belly, seed + 1)
    t[0, 5:, :] = t[1, 5:, :] = belly
    t[4] = _face_tex(coat, seed + 2)
    t[4, 5:, :] = belly
    t[4, 2, 1] = t[4, 2, 6] = (16, 16, 20)
    if mouth:  # a row of teeth
        t[4, 5, 1:7] = (30, 16, 16)
        t[4, 6, 1:7:2] = (244, 244, 236)
    f = _box_tex(_dark(coat), seed + 3)
    tw, th, td = tail
    parts = [((w, h, d), (0, 1, 0), (0, h / 2, 0), None, t),
             ((1, fin, max(3, d // 5)), (0, h + 1, -1), (0, fin / 2, 0), None, f),
             ((max(2, w // 2), 1, max(2, d // 6)), (-w / 2, 2, d / 6), (-max(2, w // 2) / 2, 0, 0), None, f),
             ((max(2, w // 2), 1, max(2, d // 6)), (w / 2, 2, d / 6), (max(2, w // 2) / 2, 0, 0), None, f),
             ((tw, th, td), (0, h / 2 + 1, -d / 2), (0, 0, -td / 2), "a", f)]
    if not flat_tail:
        parts.append(((max(1, w // 3), max(2, h - 2), max(2, d // 5)), (0, h / 2 + 1, -d / 2), (0, 0, -1), "a", t))
    return parts


def _reef_fish(a: tuple, b: tuple, seed: int) -> list:
    body = _box_tex(a, seed)
    body[:, :, 2:4] = body[:, :, 6:8] = b  # stripes
    body[4] = _face_tex(a, seed + 1)
    body[4, 2, 1] = body[4, 2, 6] = (20, 20, 20)
    fin = _box_tex(b, seed + 2)
    return [((2, 5, 7), (0, 1, 0), (0, 2.5, 0), None, body),
            ((1, 5, 3), (0, 3.5, -3.5), (0, 0, -1.5), "a", fin),
            ((1, 2, 4), (0, 6, 0), (0, 1, 0), None, fin), ((1, 2, 3), (0, 1, 0), (0, -1, 0), None, fin)]


def _squid(skin: tuple, spot: tuple, seed: int) -> list:
    mantle = _box_tex(skin, seed, patches=spot)
    mantle[4] = _face_tex(skin, seed + 1)
    mantle[0, 3:5, 5:7] = mantle[1, 3:5, 1:3] = (236, 236, 230)
    mantle[0, 4, 6] = mantle[1, 4, 1] = (16, 16, 20)
    arm = _box_tex(_dark(skin, 0.85), seed + 2, patches=spot)
    parts = [((6, 6, 9), (0, 1, 0), (0, 3, 0), None, mantle),
             ((8, 1, 3), (0, 4, 4), (0, 0, 0), None, _box_tex(_dark(skin), seed + 3))]
    for k, (x, y) in enumerate(((-2, 2), (0, 2), (2, 2), (-2, 5), (0, 5), (2, 5))):
        parts.append(((1, 1, 7), (x, y, -4.5), (0, 0, -3.5), "a" if k % 2 else "b", arm))
    return parts


def _angler() -> list:
    hide, lamp = (70, 52, 44), (214, 255, 130)
    body = _box_tex(hide, 541, patches=(48, 36, 32))
    body[4] = _face_tex(hide, 542)
    body[4, 2, 1] = body[4, 2, 6] = (236, 236, 200)
    body[4, 4:6, 1:7] = (20, 10, 10)
    body[4, 4, 1:7:2] = body[4, 5, 2:7:2] = (240, 240, 226)  # teeth
    fin = _box_tex(_dark(hide), 543)
    return [((6, 6, 7), (0, 1, 0), (0, 3, 0), None, body),
            ((1, 4, 3), (0, 4, -3.5), (0, 0, -1.5), "a", fin),
            ((1, 3, 1), (0, 7, 2), (0, 1.5, 0), None, fin), ((1, 1, 3), (0, 10, 2), (0, 0, 1.5), None, fin),
            ((2, 2, 2), (0, 9, 5), (0, 0, 0), None, _box_tex(lamp, 544, patches=(255, 255, 220)))]


def _shadecat() -> list:
    coat = (40, 38, 48)
    face = _head_front(coat, eye=(244, 186, 40), white=False, seed=551)
    face[5, 3:5] = (120, 80, 84)
    parts, hp = _quad(coat, 550, (6, 6, 14), (6, 5, 5), (2, 7), face, patches=(26, 24, 32))
    ear = _box_tex(coat, 556)
    parts += [((1, 2, 1), hp, (-2, 4.5, 1), "head", ear), ((1, 2, 1), hp, (2, 4.5, 1), "head", ear),
              ((2, 2, 9), (0, 12, -7), (0, -1, -4.5), "a", _box_tex(coat, 557))]
    return parts


def _scorpion() -> list:
    shell, dark = (176, 134, 70), (96, 68, 36)
    body = _box_tex(shell, 561, patches=dark)
    body[4, 3, 2] = body[4, 3, 5] = (20, 20, 20)
    leg = _box_tex(dark, 562)
    claw = _box_tex(shell, 563)
    parts = [((6, 3, 9), (0, 2, 0), (0, 1.5, 0), None, body),
             ((2, 2, 4), (-3.5, 3, 4), (-1, 0, 3), "a", claw), ((2, 2, 4), (3.5, 3, 4), (1, 0, 3), "b", claw),
             ((2, 2, 2), (0, 5, -5), (0, 0, 0), None, body), ((2, 2, 2), (0, 7, -6), (0, 0, 0), None, body),
             ((2, 2, 2), (0, 9, -5), (0, 0, 0), None, body),
             ((1, 2, 1), (0, 10, -3.5), (0, 0, 0), "fist", _box_tex((60, 30, 20), 564))]
    for k, z in enumerate((-3, -1, 1, 3)):
        parts += [((2, 2, 1), (-4, 2, z), (0, -1, 0), "a" if k % 2 else "b", leg),
                  ((2, 2, 1), (4, 2, z), (0, -1, 0), "b" if k % 2 else "a", leg)]
    return parts


def _archer(bone: tuple, shade: tuple, seed: int, cloth: tuple | None = None) -> list:
    """A thing of bones with a bow: thin limbs, ribs, dark sockets (``cloth``: wound in rags, as the dry lands' is)."""
    face = _face_tex(bone, seed)
    face[2:4, 1:3] = face[2:4, 5:7] = (18, 16, 16)
    face[5, 3:5] = (30, 26, 24)
    face[6, 1:7] = shade
    face[6, 1:7:2] = bone
    ribs = _box_tex(shade if cloth is None else cloth, seed + 1)
    if cloth is None:
        ribs[:, 1::2, 1:7] = bone
        ribs[:, :, 3:5] = bone
    else:
        ribs[:, 1::3] = _dark(cloth)
    limb = _box_tex(bone, seed + 2, patches=shade)
    wood = _box_tex((120, 84, 48), seed + 3)
    string = _box_tex((226, 226, 216), seed + 4)
    return [((8, 12, 3), (0, 12, 0), (0, 6, 0), None, ribs),
            ((8, 8, 8), (0, 24, 0), (0, 4, 0), "head", _box_tex(bone, seed + 5, face)),
            ((2, 12, 2), (-5, 22, 0), (0, -5, 0), "arm", limb), ((2, 12, 2), (5, 22, 0), (0, -5, 0), "arm", limb),
            ((1, 12, 1), (-5, 22, 0), (0, -11, 0), "arm", wood), ((1, 1, 12), (-5, 22, 0), (0, -11, -0.5), "arm", string),
            ((2, 12, 2), (-2, 12, 0), (0, -6, 0), "a", limb), ((2, 12, 2), (2, 12, 0), (0, -6, 0), "b", limb)]


def _recolour(kind: str, mapping, seed: int) -> list:  # noqa: ANN001 - colour -> colour
    """An old animal's model in another coat: every texture mapped pixel by pixel."""
    out, done = [], {}
    for size, pivot, offset, part, tex in E.MODELS[kind]:
        t = done.get(id(tex))
        if t is None:
            t = done[id(tex)] = mapping(np.asarray(tex, np.float32), seed + len(done))
        out.append((size, pivot, offset, part, t))
    return out


def _tone(target: tuple, keep_dark: float = 60.0):  # noqa: ANN202
    """Keep the shading and the dark marks (eyes, hooves), turn the rest to ``target``."""
    def mapping(t: np.ndarray, seed: int) -> np.ndarray:  # noqa: ARG001
        lum = t.mean(axis=-1, keepdims=True)
        tinted = np.array(target, np.float32) * (lum / max(float(np.median(lum)), 1.0))
        return np.where(lum < keep_dark, t, np.clip(tinted, 0, 255)).astype(np.float32)
    return mapping


def _spotted(spot: tuple):  # noqa: ANN202
    def mapping(t: np.ndarray, seed: int) -> np.ndarray:
        rng = np.random.default_rng(seed)
        out = t.copy()
        for k in range(out.shape[0]):
            if k == 4:
                continue  # (the face stays)
            for _ in range(3):
                y, x = rng.integers(0, 6, 2)
                out[k, y:y + 2, x:x + 3] = spot
        return out
    return mapping


# kind: (model, (width, height), health, speed, damage, drops)
_NEW = {
    "goat": (_goat((222, 214, 198), 400), (0.8, 1.2), 12, 0.2, 3, [(B.MUTTON, 1, 2), (B.HORN, 0, 1)]),
    "deer": (_deer(True), (0.8, 1.5), 10, 0.26, 0, [(B.VENISON, 1, 2), (B.PELT, 0, 1), (B.ANTLER, 0, 1)]),
    "bear": (_bear(), (1.2, 1.4), 30, 0.17, 5, [(B.PELT, 1, 2), (B.FISH, 0, 1)]),
    "snow_fox": (_snow_fox(), (0.55, 0.65), 10, 0.3, 2, [(B.PELT, 0, 1)]),
    "monkey": (_monkey(), (0.5, 1.0), 8, 0.24, 0, [(B.COCONUT, 0, 1)]),
    "turtle": (_turtle(), (0.9, 0.45), 16, 0.07, 0, [(B.SEAGRASS, 0, 2)]),
    "crab": (_crab(), (0.6, 0.35), 5, 0.16, 1, [(B.PEARL, 0, 1)]),
    "bee": (_bee(), (0.4, 0.4), 4, 0.12, 1, []),
    "firefly": (_firefly(), (0.15, 0.15), 1, 0.05, 0, []),
    "eagle": (_eagle(), (0.6, 0.6), 8, 0.25, 0, [(B.FEATHER, 1, 3)]),
    "reef_fish": (_reef_fish((244, 132, 40), (246, 246, 240), 500), (0.35, 0.35), 3, 0.2, 0, [(B.REEF_FISH, 1, 1)]),
    "dolphin": (_swimmer((112, 136, 160), (226, 232, 236), 510, (6, 6, 16), 3, (8, 1, 4), True), (0.8, 0.6), 16,
                0.3, 0, [(B.FISH, 0, 1)]),
    "whale": (_swimmer((56, 74, 100), (206, 214, 222), 520, (20, 16, 44), 4, (24, 3, 9), True,
                       patches=(120, 134, 150)), (2.8, 2.2), 120, 0.1, 0, [(B.FISH, 2, 5), (B.BONE, 2, 4)]),
    "shark": (_swimmer((96, 110, 124), (232, 234, 236), 530, (7, 6, 20), 5, (1, 8, 5), False, mouth=True),
              (0.9, 0.7), 26, 0.2, 6, [(B.FISH, 1, 3), (B.BONE, 0, 2)]),
    "angler": (_angler(), (0.6, 0.6), 12, 0.2, 4, [(B.FISH, 0, 1), (B.GLOWBULB, 0, 1)]),
    "squid": (_squid((120, 50, 70), (160, 80, 96), 535), (0.7, 0.7), 10, 0.2, 0, [(B.INK, 1, 3)]),
    "glow_squid": (_squid((40, 150, 150), (170, 255, 230), 538), (0.7, 0.7), 10, 0.2, 0, [(B.GLOW_INK, 1, 3)]),
    "shadecat": (_shadecat(), (0.7, 0.95), 20, 0.36, 5, [(B.PELT, 0, 1)]),
    "scorpion": (_scorpion(), (0.8, 0.5), 12, 0.26, 3, [(B.STRING, 0, 1)]),
    "archer": (_archer((224, 218, 200), (90, 86, 80), 570), (0.6, 1.95), 18, 0.22, 3, [(B.BONE, 0, 2), (B.ARROW, 0, 2)]),
    "frost_archer": (_archer((186, 214, 232), (90, 120, 150), 580), (0.6, 1.95), 18, 0.22, 3,
                     [(B.BONE, 0, 2), (B.ARROW, 0, 2), (B.PACKED_ICE, 0, 1)]),
    "dust_archer": (_archer((206, 186, 140), (110, 92, 60), 590, cloth=(176, 150, 104)), (0.6, 1.95), 20, 0.22, 3,
                    [(B.BONE, 0, 2), (B.ARROW, 0, 2), (B.STRING, 0, 1)]),
}
for _kind, (_model, _size, _hp, _speed, _dmg, _drops) in _NEW.items():
    E.MODELS[_kind], E.MOB_SIZE[_kind], E.MOB_HEALTH[_kind], E.MOB_SPEED[_kind] = _model, _size, _hp, _speed
    E.MOB_DAMAGE[_kind], E.MOB_DROPS[_kind] = _dmg, _drops

# --- coats: a model "kind~n" for skin n of a kind (skin 0 is the model of the kind itself) ---------------------------
SKINS = {"goat": 2, "deer": 2, "reef_fish": 3, "cow": 3, "sheep": 4, "horse": 4, "pig": 2, "chicken": 2, "rabbit": 3,
         "camel": 2}
E.MODELS["goat~1"] = _goat((110, 84, 62), 405)
E.MODELS["deer~1"] = _deer(False)
E.MODELS["reef_fish~1"] = _reef_fish((50, 110, 226), (250, 214, 60), 503)
E.MODELS["reef_fish~2"] = _reef_fish((236, 96, 170), (60, 200, 196), 506)
E.MODELS["cow~1"] = _recolour("cow", _tone((120, 78, 48)), 600)
E.MODELS["cow~2"] = _recolour("cow", _spotted((40, 36, 34)), 610)
E.MODELS["sheep~1"] = _recolour("sheep", _tone((92, 84, 80)), 620)
E.MODELS["sheep~2"] = _recolour("sheep", _tone((150, 112, 78)), 630)
E.MODELS["sheep~3"] = _recolour("sheep", _tone((60, 56, 60)), 640)
E.MODELS["horse~1"] = _recolour("horse", _tone((70, 58, 52)), 650)
E.MODELS["horse~2"] = _recolour("horse", _tone((222, 214, 200)), 660)
E.MODELS["horse~3"] = _recolour("horse", _spotted((236, 230, 220)), 670)
E.MODELS["pig~1"] = _recolour("pig", _spotted((70, 56, 54)), 680)
E.MODELS["chicken~1"] = _recolour("chicken", _tone((150, 100, 60), 40.0), 690)
E.MODELS["rabbit~1"] = _recolour("rabbit", _tone((236, 234, 230), 40.0), 700)
E.MODELS["rabbit~2"] = _recolour("rabbit", _tone((60, 56, 56), 30.0), 710)
E.MODELS["camel~1"] = _recolour("camel", _tone((236, 226, 204)), 720)
E.MODELS["sheep~shorn"] = [((p[0][0] - 2, p[0][1] - 2, p[0][2] - 2) if k == 0 else p[0], *p[1:])
                           for k, p in enumerate(_recolour("sheep", _tone((226, 196, 180)), 730))]


def look_of(m) -> str:  # noqa: ANN001 - a Mob
    """The model a creature is drawn with: its kind, or the coat it wears."""
    if m.kind == "sheep" and m.shorn > 0:
        return "sheep~shorn"
    return f"{m.kind}~{m.skin}" if m.skin and f"{m.kind}~{m.skin}" in E.MODELS else m.kind


E.look_of = look_of
E.HOSTILE = E.HOSTILE | {"shark", "angler", "shadecat", "scorpion", "archer", "frost_archer", "dust_archer"}
E.ANIMALS = (*E.ANIMALS, "goat", "deer", "bear", "snow_fox", "monkey", "turtle", "crab", "bee", "eagle")
ARCHERS = frozenset({"archer", "frost_archer", "dust_archer"})
E.SUN_BURNS |= {"archer", "frost_archer", "wight"}  # (the dry lands' dead are wound against the sun)
E.SWIMMERS |= {"reef_fish", "dolphin", "whale", "squid", "glow_squid"}
E.SWIM_SPEED.update({"dolphin": 0.03, "whale": 0.008, "squid": 0.012, "glow_squid": 0.012})
E.GRUDGE |= {"bear", "goat", "bee"}
E.GLOWERS |= {"firefly", "angler", "glow_squid"}
E.JUMP.update({"goat": 0.62, "shadecat": 0.5, "deer": 0.5, "monkey": 0.55})
E.LEAPERS |= {"shadecat"}
E.LIGHT_FOOTED = E.LIGHT_FOOTED | {"goat", "monkey", "snow_fox", "shadecat", "crab", "bee", "eagle", "firefly"}
E.RIDEABLE |= {"camel"}
E.FOOD_OF.update({"goat": (B.WHEAT_ITEM, B.HAY), "deer": (B.APPLE, B.BERRIES), "bear": (B.FISH, B.BERRIES, B.HONEYCOMB),
                  "snow_fox": (B.BERRIES, B.RAW_RABBIT), "monkey": (B.COCONUT, B.APPLE), "turtle": (B.SEAGRASS,),
                  "bee": (*B.FLOWERS, *B.FLOWERS2), "parrot": (B.WHEAT_SEEDS, B.BERRIES)})
E.HERD.update({"goat": (2, 4), "deer": (3, 5), "bear": (1, 2), "snow_fox": (1, 2), "monkey": (2, 4), "turtle": (1, 3),
               "crab": (2, 4), "bee": (2, 4), "eagle": (1, 1)})
_STONY = (B.STONE, B.SNOW, B.GRASS, B.GRANITE, B.SLATE, B.GRAVEL, B.SNOWY_GRASS)
E.GROUND.update({"goat": _STONY, "eagle": _STONY, "bear": (B.GRASS, B.SNOWY_GRASS, B.MYCELIUM),
                 "deer": (B.GRASS, B.SNOWY_GRASS), "snow_fox": (B.SNOW, B.SNOWY_GRASS),
                 "monkey": (B.GRASS, B.KAPOK_LEAVES, B.KAPOK_LOG), "turtle": (B.SAND,), "crab": (B.SAND, B.GRAVEL, B.STONE),
                 "bee": (B.GRASS,), "camel": (*E.GROUND["camel"], B.GRASS),
                 "frog": (*E.GROUND["frog"], B.MYCELIUM), "bison": (*E.GROUND["bison"],)})
for _biome, _who in (
        ("jungle", ("monkey", "monkey", "parrot", "parrot", "pig")), ("bamboo_jungle", ("monkey", "parrot", "chicken")),
        ("high_peaks", ("goat", "goat", "eagle")), ("alpine_meadow", ("goat", "sheep", "deer", "bee", "rabbit")),
        ("mountains", ("goat", "eagle")), ("tundra", ("snow_fox", "snow_fox", "polar_bear", "rabbit")),
        ("snowy_taiga", ("snow_fox", "deer", "bear", "rabbit")), ("blossom_grove", ("bee", "bee", "deer", "rabbit", "sheep")),
        ("mangrove_swamp", ("frog", "frog", "turtle", "crab")), ("mushroom_glade", ("pig", "frog", "cow")),
        ("volcanic_badlands", ()), ("canyon", ("camel", "goat")), ("giant_forest", ("bear", "deer", "deer", "hound")),
        ("steppe", ("horse", "horse", "bison", "sheep", "rabbit")), ("dunes", ("camel", "camel")),
        ("flower_plains", ("bee", "bee", "horse", "cow", "sheep", "rabbit")),
        ("forest_hills", ("deer", "bear", "pig", "chicken", "hound")), ("rocky_coast", ("crab", "crab", "goat")),
        ("beach", ("turtle", "crab", "crab")), ("forest", ("deer",)), ("taiga", ("deer", "bear")),
        ("old_growth_forest", ("deer", "bear")), ("sunflower_meadow", ("bee",)), ("rainforest", ("monkey",))):
    E.HABITAT[_biome] = (*E.HABITAT.get(_biome, ()), *_who)
# what swims in each sea: (kind, how many at once near the player, how many in a school)
SEA_LIFE = {
    "warm_reef": (("reef_fish", 14, 6), ("turtle", 2, 1), ("dolphin", 2, 2), ("squid", 2, 1)),
    "lagoon": (("reef_fish", 8, 4), ("turtle", 3, 2), ("dolphin", 3, 3), ("fish", 6, 3)),
    "kelp_forest": (("fish", 10, 5), ("squid", 3, 2), ("shark", 1, 1), ("dolphin", 1, 2)),
    "cold_ocean": (("fish", 8, 5), ("whale", 1, 1), ("shark", 1, 1), ("squid", 2, 1)),
    "frozen_ocean": (("fish", 6, 3), ("whale", 1, 1)),
    "deep_trench": (("glow_squid", 4, 2), ("angler", 3, 1), ("shark", 2, 1), ("fish", 4, 3)),
    "ocean": (("fish", 8, 4), ("squid", 2, 1), ("dolphin", 1, 2)),
    "mangrove_swamp": (("fish", 5, 3),),
}
TAME_FOOD = {"parrot": (B.WHEAT_SEEDS, B.BERRIES), "snow_fox": (B.BERRIES, B.RAW_RABBIT), "monkey": (B.COCONUT, B.APPLE)}
PACED = frozenset({"horse", "camel", "bison"})  # a mount's own speed (0.8 .. 1.3 of its kind's) passes to its young


# --- how they think ---------------------------------------------------------------------------------------------------

def _stalk_hunt(m, player, dist: float, events: list) -> float:  # noqa: ANN001
    """A shadecat comes on only while its prey looks away; watched, it crouches and waits. Close, it springs."""
    a = math.radians(getattr(player, "yaw", 0.0))
    lx, lz = -math.sin(a), math.cos(a)
    watched = ((m.x - player.x) * lx + (m.z - player.z) * lz) / max(dist, 0.01) > 0.6
    if dist < 0.9 + m.width / 2 and abs(player.y - m.y) < 1.5:
        if m.attack_cool <= 0:
            events.append("attack")
            m.attack_cool = m.attack_anim = 1.0
        return 0.0
    if dist < 5.5:
        return 1.0  # too near to hide: it comes
    m.head_pitch = 0.3 if watched else 0.0
    return 0.0 if watched else 1.0


def _sting_hunt(m, player, dist: float, events: list) -> float:  # noqa: ANN001
    if dist < 0.9 + m.width / 2 and abs(player.y - m.y) < 1.5 and m.attack_cool <= 0:
        events.append("sting")
        m.attack_cool = 1.6
        m.attack_anim = 1.0
    return 1.0 if dist > 0.8 else 0.0


def _bow_hunt(m, player, dist: float, events: list) -> float:  # noqa: ANN001
    """An archer keeps its range, steps aside as it goes, and looses where its mark will be."""
    m.shot_cool -= TICK
    if m.shot_cool <= 0.6:
        m.attack_anim = 1.0  # the bow comes up
    if m.shot_cool <= 0 and dist < 17:
        m.shot_cool = float(m.rng.uniform(1.8, 2.8))
        lead = dist / 1.1  # ticks the arrow is under way
        m.aim = (player.x + getattr(player, "vx", 0.0) * lead, player.y + 1.2,
                 player.z + getattr(player, "vz", 0.0) * lead)
        events.append("arrow")
    if int(m.age * 0.5) % 2:  # a step to the side now and then
        m.target_yaw += 55 if int(m.age * 0.25) % 2 else -55
        return 0.6 if 6 < dist < 13 else (1.0 if dist >= 13 else -0.8)
    return 1.0 if dist > 12 else (-0.8 if dist < 6 else 0.0)


def _ram_hunt(m, player, dist: float, events: list) -> float:  # noqa: ANN001
    """A goat that has taken against someone lowers its head and runs them down, once."""
    if dist < 1.0 + m.width / 2 and abs(player.y - m.y) < 1.5:
        events.append("ram")
        m.angry = 0.0
        m.attack_anim = 1.0
        return 0.0
    m.head_pitch = 0.5
    return 1.0


def _bee_brain(m, world, player, day, events: list) -> None:  # noqa: ANN001, ARG001
    """About its hive and the flowers; stung into anger, at whoever did it (it stings once)."""
    BE._common(m, events)
    if m.home is None:
        m.home = (m.x, m.y, m.z, -1)
    if m.angry > 0:
        m.angry -= TICK
        dist = BE._dist(m, player)
        target = (player.x, player.y + 1.2, player.z)
        if dist < 1.0 and m.attack_cool <= 0:
            events.append("sting")
            m.attack_cool, m.angry = 2.0, 0.0
    else:
        m.wander -= TICK
        if m.wander <= 0 or m.hit_wall:
            u = m.rng.uniform
            m.wander = float(u(1, 3))
            hx, hy, hz = m.home[:3]
            m.aim = (hx + u(-6, 6), hy + u(0.3, 2.5), hz + u(-6, 6))
        target = m.aim
    BE._steer(m, world, *target, 0.2 if m.angry > 0 else 0.09, 0.2)


def _firefly_brain(m, world, player, day, events: list) -> None:  # noqa: ANN001, ARG001
    if m.home is None:
        m.home = (m.x, m.y, m.z, -1)
    m.wander -= TICK
    if m.wander <= 0 or m.hit_wall:
        u = m.rng.uniform
        m.wander = float(u(1.5, 4))
        hx, hy, hz = m.home[:3]
        m.aim = (hx + u(-5, 5), hy + u(-0.3, 2.0), hz + u(-5, 5))
    BE._steer(m, world, *m.aim, 0.035, 0.1)
    m.flash = 0.5 + 0.5 * math.sin(m.age * 2.2 + m.angle)  # it blinks
    if day > 0.6:
        m.gone = True  # the morning puts them out


def _eagle_brain(m, world, player, day, events: list) -> None:  # noqa: ANN001, ARG001
    """Wide circles high over where it rose; down to the ground now and then."""
    BE._common(m, events)
    if m.home is None:
        m.home = (m.x, m.y + 14.0, m.z, -1)
    m.phase_t -= TICK
    if m.phase_t <= 0:
        m.mode = "land" if m.mode == "circle" and m.rng.random() < 0.3 else "circle"
        m.phase_t = float(m.rng.uniform(8, 20)) if m.mode == "circle" else float(m.rng.uniform(4, 9))
    hx, hy, hz = m.home[:3]
    if m.mode == "circle" or m.panic > 0:
        m.panic = max(0.0, m.panic - TICK)
        m.angle += 0.02
        BE._steer(m, world, hx + math.cos(m.angle) * 12, hy + math.sin(m.angle * 0.7) * 2, hz + math.sin(m.angle) * 12,
                  0.26, 0.08)
    else:
        if m.on_ground:
            m.swing_amount = 0.0
            m.vx = m.vz = 0.0
            m.move(world, 0, -0.1, 0)
            return
        BE._steer(m, world, hx, hy - 30, hz, 0.2, 0.1)


def _squid_brain(m, world, player, day, events: list) -> None:  # noqa: ANN001, ARG001
    """Goes by pulses: a push, a glide. Struck, it leaves a cloud of ink and darts away."""
    BE._common(m, events)
    m.check_liquids(world)
    if not m.in_water:
        m.move(world, m.vx, m.vy, m.vz)
        m.vy = (m.vy - 0.08) * 0.98
        m.vx *= 0.7
        m.vz *= 0.7
        m.health -= 0.03
        return
    if m.hurt > 0.4 and m.shot_cool <= 0:
        events.append("ink")
        m.shot_cool, m.wander = 6.0, 0.0
        m.target_yaw = math.degrees(math.atan2(-(m.x - player.x), m.z - player.z))
        m.yaw = m.target_yaw
        m.dive = float(m.rng.uniform(-0.1, 0.02))
        m.vx, m.vz = -math.sin(math.radians(m.yaw)) * 0.45, math.cos(math.radians(m.yaw)) * 0.45
    m.shot_cool = max(0.0, m.shot_cool - TICK)
    m.wander -= TICK
    if m.wander <= 0 or m.hit_wall:  # the next pulse
        m.wander = float(m.rng.uniform(1.2, 2.4))
        m.target_yaw = m.yaw + float(m.rng.uniform(-70, 70)) + (180 if m.hit_wall else 0)
        m.dive = float(m.rng.uniform(-0.05, 0.05))
        a = math.radians(m.target_yaw)
        m.vx += -math.sin(a) * 0.22
        m.vz += math.cos(a) * 0.22
        m.swing_amount = 0.9
    diff = (m.target_yaw - m.yaw + 180) % 360 - 180
    m.yaw += max(-10.0, min(10.0, diff))
    m.swing += 0.3 + m.swing_amount
    m.swing_amount = max(0.15, m.swing_amount * 0.94)
    m.vy += (m.dive - m.vy) * 0.15
    if not B.WATERY[world.get(math.floor(m.x), math.floor(m.y + 1.0), math.floor(m.z))]:
        m.vy = min(m.vy, -0.03)
    m.move(world, m.vx, m.vy, m.vz)
    m.vx *= 0.93
    m.vz *= 0.93


def _dolphin_brain(m, world, player, day, events: list) -> None:  # noqa: ANN001, ARG001
    """Keeps a swimmer (or a boat) company, leaps clear of the water for the joy of it."""
    BE._common(m, events)
    m.check_liquids(world)
    m.swing += 0.5
    m.swing_amount = 0.4
    if not m.in_water:
        m.move(world, m.vx, m.vy, m.vz)  # a leap comes down again (and a stranded one has a while to get back)
        m.vy = (m.vy - 0.05) * 0.98
        if m.on_ground:
            m.vx *= 0.6
            m.vz *= 0.6
            m.health -= 0.01
            if m.rng.random() < 0.1:
                m.vy, m.vx, m.vz = 0.3, float(m.rng.uniform(-0.1, 0.1)), float(m.rng.uniform(-0.1, 0.1))
        return
    dx, dz = player.x - m.x, player.z - m.z
    dist = math.hypot(dx, dz)
    wet = getattr(player, "in_water", False) or getattr(player, "afloat", False)
    if wet and 3.5 < dist < 26:
        m.target_yaw = math.degrees(math.atan2(-dx, dz)) + 35 * math.sin(m.age * 0.7 + m.angle)
        m.dive = max(-0.1, min(0.1, (player.y - 0.5 - m.y) * 0.1))
        accel = 0.03
    else:
        m.wander -= TICK
        if m.wander <= 0 or m.hit_wall:
            m.wander = float(m.rng.uniform(1.5, 4))
            m.target_yaw = m.yaw + float(m.rng.uniform(-100, 100)) + (180 if m.hit_wall else 0)
            m.dive = float(m.rng.uniform(-0.05, 0.06))
        accel = 0.02
    diff = (m.target_yaw - m.yaw + 180) % 360 - 180
    m.yaw += max(-12.0, min(12.0, diff))
    m.move_relative(0, 1.0, accel)
    m.vy += (m.dive - m.vy) * 0.2
    top = not B.WATERY[world.get(math.floor(m.x), math.floor(m.y + 1.0), math.floor(m.z))]
    if top and m.rng.random() < 0.02 and world.get(math.floor(m.x), math.floor(m.y + 2.0), math.floor(m.z)) == B.AIR:
        m.vy = 0.48  # out it goes
        events.append("leap")
    elif top:
        m.vy = min(m.vy, -0.02)
    m.move(world, m.vx, m.vy, m.vz)
    m.vx *= 0.88
    m.vz *= 0.88


def _hunter_brain(m, world, player, day, events: list) -> None:  # noqa: ANN001
    """A shark: after a swimmer like a snapjaw, and after the fish when there is none (its prey is ``m.foe``)."""
    prey = m.foe
    wet = getattr(player, "in_water", False)
    if prey is not None and not prey.dead and m.in_water and not (wet and BE._dist(m, player) < 12):
        BE._common(m, events)
        m.check_liquids(world)
        m.swing += 0.6
        m.swing_amount = 0.4
        dx, dy, dz = prey.x - m.x, prey.y - m.y, prey.z - m.z
        d = math.sqrt(dx * dx + dy * dy + dz * dz)
        if d < 1.1:
            prey.health = 0
            m.foe = None
            m.attack_anim = 1.0
            events.append("chomp")
        m.target_yaw = math.degrees(math.atan2(-dx, dz))
        diff = (m.target_yaw - m.yaw + 180) % 360 - 180
        m.yaw += max(-14.0, min(14.0, diff))
        m.move_relative(0, 1.0, 0.03)
        m.vy += (max(-0.12, min(0.12, dy * 0.12)) - m.vy) * 0.2
        m.move(world, m.vx, m.vy, m.vz)
        m.vx *= 0.86
        m.vz *= 0.86
        return
    BE._snapjaw_brain(m, world, player, day, events)


E.BRAINS.update({"bee": _bee_brain, "firefly": _firefly_brain, "eagle": _eagle_brain, "squid": _squid_brain,
                 "glow_squid": _squid_brain, "dolphin": _dolphin_brain, "shark": _hunter_brain,
                 "angler": BE._snapjaw_brain})
E.HUNTS.update({"shadecat": _stalk_hunt, "scorpion": _sting_hunt, "archer": _bow_hunt, "frost_archer": _bow_hunt,
                "dust_archer": _bow_hunt, "goat": _ram_hunt})
# an arrow: flies in an arc, sticks where it lands (and may be picked up there)
BE.Shot.KINDS["arrow"] = (B.BIRCH_PLANKS, (0.03, 0.03, 0.3), 1.1, 0.012, 4, False)
BE.Shot.KINDS["frost_arrow"] = (B.PACKED_ICE, (0.03, 0.03, 0.3), 1.1, 0.012, 3, False)
NAMES = {"snow_fox": "Snow Fox", "reef_fish": "Reef Fish", "glow_squid": "Glow Squid", "shadecat": "Shadecat",
         "archer": "Bone Archer", "frost_archer": "Frost Archer", "dust_archer": "Dust Archer"}
NEW_KINDS = tuple(_NEW)

PACED = PACED | {"donkey", "mule"}

from app.arcade.games.blockcraft import equines as _equines  # noqa: E402, F401 - horses, donkeys and mules
from app.arcade.games.blockcraft import fauna3 as _fauna3  # noqa: E402, F401 - stage 3: the charged blastcap, the Verge's own

__all__ = ["ARCHERS", "NAMES", "NEW_KINDS", "PACED", "SEA_LIFE", "SKINS", "TAME_FOOD", "look_of"]
