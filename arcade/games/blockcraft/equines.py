"""Horses, donkeys and mules as creatures (fauna.py loads this at its end; nothing here needs Qt): their models, the
coats, barding and chests they are drawn with, where they live and what they eat. What the game does with them (taming,
riding, breeding, the pack screen) is in horses.py.

Every one of the three has its own speed, jump and health, drawn at random when it appears and mixed from both parents
in a foal. A donkey is small and slow with long ears, a mule (a horse and a donkey's foal) between the two and has no
young of its own."""

from __future__ import annotations

import math

import numpy as np

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import entities as E
from app.arcade.games.blockcraft.blocks3 import BARDING_COLOURS, BARDING_KINDS, BARDING_WARD
from app.arcade.games.blockcraft.entities import _box_tex, _face_tex, _head_front

MOUNTS = E.MOUNTS  # horse, donkey, mule (entities.py)
PACKERS = frozenset({"donkey", "mule"})  # these carry a chest
CHEST_SLOTS = 15
# what each wears on its back for a seat: the saddle's offset up from the body's pivot (px), its size (px)
SEAT = {"horse": (10.6, -0.5, (10.8, 1.8, 8.4)), "donkey": (8.0, -0.4, (9.0, 1.6, 7.0)),
        "mule": (9.2, -0.5, (9.8, 1.7, 7.8))}
# a new one's speed (its ``pace``), jump (``leap``) and health, by kind: (lowest, highest)
PACE = {"horse": (0.85, 1.25), "donkey": (0.7, 0.82), "mule": (0.78, 0.95)}
LEAP = {"horse": (0.7, 1.2), "donkey": (0.62, 0.72), "mule": (0.62, 0.8)}
HEALTH = {"horse": (15, 30), "donkey": (15, 30), "mule": (15, 30)}
WALK = 8.8  # blocks a second at full gallop for a pace of 1 (extras.py's ride: 0.2 a tick, 0.546 slip)


def jump_height(leap: float) -> float:
    """How high (blocks) a full jump takes a mount of this ``leap`` (the ride's own sums, tick by tick)."""
    vy, y = 0.32 + 0.44 * leap, 0.0
    while vy > 0:
        y += vy
        vy = (vy - 0.08) * 0.98
    return y


def speed_of(pace: float) -> float:
    return WALK * pace


# --- models ------------------------------------------------------------------------------------------------------------

def _equine(coat: tuple, mane: tuple, sock: tuple, seed: int, s: float, ear: float, blaze: bool, muzzle=None) -> list:
    """A horse-shaped model (the horse of entities.py, scaled by ``s``, with ears ``ear`` px long)."""
    face = _head_front(coat, seed=seed, mouth=tuple(max(0, c - 36) for c in coat))
    if blaze:
        face[1:6, 3:5] = sock  # a blaze down the nose
    if muzzle is not None:
        face[4:8, 1:7] = muzzle  # a pale nose
    head = _box_tex(coat, seed + 1, face)
    body, neck, dark = _box_tex(coat, seed + 2), _box_tex(coat, seed + 3), _box_tex(mane, seed + 4)
    leg = _box_tex(coat, seed + 5)
    leg[:, 6:8] = _face_tex(sock, seed + 6)[:2]
    lh, bh, bl, bw = 12 * s, 10 * s, 22 * s, 10 * s
    hy, hz = lh + 7 * s, 9 * s  # where the neck turns
    parts = [((bw, bh, bl), (0, lh, 0), (0, bh / 2, 0), None, body),
             ((4 * s, 9 * s, 5 * s), (0, hy, hz), (0, 4.5 * s, 1.5 * s), "head", neck),
             ((5 * s, 5 * s, 9 * s), (0, hy, hz), (0, 10 * s, 5 * s), "head", head),
             ((1, ear, 1), (0, hy, hz), (-1.5 * s, 12.5 * s + ear / 2 - 1, 2 * s), "head", dark if ear < 3 else neck),
             ((1, ear, 1), (0, hy, hz), (1.5 * s, 12.5 * s + ear / 2 - 1, 2 * s), "head", dark if ear < 3 else neck),
             ((2, 9 * s, 2), (0, hy, hz), (0, 5.5 * s, -1.5 * s), "head", dark),
             ((2, 9 * s, 2), (0, lh + bh - 1, -bl / 2), (0, -4.5 * s, -1), None, dark)]
    for i, (x, z) in enumerate(((-3.5, 9), (3.5, 9), (-3.5, -9), (3.5, -9))):
        parts.append(((3 * s, lh, 3 * s), (x * s, lh, z * s), (0, -lh / 2, 0), "a" if i in (0, 3) else "b", leg))
    return parts


def _plates(light: tuple, dark: tuple, seed: int, kind: str) -> np.ndarray:
    """Barding's own texture: plates with rivets for the metals, stitched panels for leather."""
    t = _box_tex(light, seed)
    for k in range(6):
        f = t[k]
        if kind == "leather":
            f[::3, :] = dark  # seams
            f[1::3, ::2] = np.clip(np.asarray(light) + 18, 0, 255)  # stitches
        else:
            f[[0, 4], :] = dark  # the edges of two rows of plates
            f[2, 1::3] = np.clip(np.asarray(light) + 40, 0, 255)  # rivets
            f[6, 2::3] = np.clip(np.asarray(light) + 40, 0, 255)
            if kind == "diamond":
                f[1::4, ::4] = (220, 255, 250)  # a glint
    return t


def _barding(kind: str, seed: int) -> list:
    """Barding over the horse model: a cloth (leather) or plates (metal) over its back, neck and face."""
    lt, dk = (tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) for c in BARDING_COLOURS[kind])
    t = _plates(lt, dk, seed, kind)
    return [((11, 6, 20), (0, 12, 0), (0, 7.5, 0.5), None, t),
            ((5, 9.2, 5.8), (0, 19, 9), (0, 4.6, 1.6), "head", t),
            ((5.6, 4, 6.2), (0, 19, 9), (0, 11.2, 3.6), "head", t)]


def _chests(s: float, seed: int) -> list:
    """The chest a donkey or a mule carries: a box on each side of its back."""
    wood = _box_tex((150, 106, 58), seed)
    for k in range(6):
        wood[k, 2, :] = (82, 56, 30)  # the lid's edge
        wood[k, 3:5, 3:5] = (210, 196, 150)  # the latch
    lh, bh, bw = 12 * s, 10 * s, 10 * s
    return [((3, 6 * s, 8 * s), (0, lh, 0), (side * (bw / 2 + 1.5), bh * 0.55, -2 * s), None, wood) for side in (-1, 1)]


_SCALE = {"donkey": 0.82, "mule": 0.92}
E.MODELS["donkey"] = _equine((132, 118, 104), (70, 62, 56), (214, 208, 198), 760, _SCALE["donkey"], 4.5, False,
                             muzzle=(206, 200, 190))
E.MODELS["mule"] = _equine((98, 66, 42), (48, 34, 24), (156, 126, 98), 770, _SCALE["mule"], 3.5, False,
                           muzzle=(150, 120, 92))
for _kind in PACKERS:
    E.MODELS[f"{_kind}~c"] = E.MODELS[_kind] + _chests(_SCALE[_kind], 780 if _kind == "donkey" else 790)
for _k, _bk in enumerate(BARDING_KINDS, 1):
    _parts = _barding(_bk, 800 + 10 * _k)
    for _coat in ("horse", "horse~1", "horse~2", "horse~3"):
        E.MODELS[f"{_coat}~b{_k}"] = E.MODELS[_coat] + _parts
E.MOB_SIZE.update({"donkey": (0.9, 1.35), "mule": (1.0, 1.5)})
E.MOB_HEALTH.update({"donkey": 22, "mule": 22})
E.MOB_SPEED.update({"donkey": 0.17, "mule": 0.19})
E.MOB_DROPS.update({"donkey": [(B.LEATHER, 0, 2)], "mule": [(B.LEATHER, 0, 2)]})
E.ANIMALS = (*E.ANIMALS, "donkey", "mule")
E.RIDEABLE.update(MOUNTS)
E.GROUND["donkey"] = E.GROUND["horse"]
E.HERD["donkey"] = (1, 3)
for _k in MOUNTS:
    E.FOOD_OF[_k] = (B.WHEAT_ITEM, B.APPLE, B.HAY, B.SUGAR, B.GOLDEN_APPLE)
for _biome in ("plains", "savanna", "steppe", "sunflower_meadow", "savanna_plateau"):
    E.HABITAT[_biome] = (*E.HABITAT.get(_biome, ()), "donkey")
# food: (how much nearer to tame it brings a wild one, the health it gives back)
FEED = {B.WHEAT_ITEM: (3, 2), B.SUGAR: (3, 1), B.APPLE: (3, 3), B.HAY: (6, 10), B.GOLDEN_APPLE: (10, 4)}

_plain_look = E.look_of


def look_of(m) -> str:  # noqa: ANN001 - a Mob
    """The model a creature is drawn with: a horse in its barding, a donkey or a mule with its chest."""
    k = _plain_look(m)
    if m.kind == "horse" and m.barding:
        k2 = f"{k}~b{m.barding}"
    elif m.kind in PACKERS and m.packs is not None:
        k2 = f"{m.kind}~c"
    else:
        return k
    return k2 if k2 in E.MODELS else k


E.look_of = look_of


def _draw(kind: str, rng) -> tuple:  # noqa: ANN001 - numpy's Generator
    return (float(rng.uniform(*PACE[kind])), float(rng.uniform(*LEAP[kind])),
            float(int(rng.integers(HEALTH[kind][0], HEALTH[kind][1] + 1))))


def new_stats(m, rng) -> None:  # noqa: ANN001 - a Mob; numpy's Generator
    """A speed, a jump and a health of its own for a mount that has just appeared."""
    m.pace, m.leap, m.hp_max = _draw(m.kind, rng)
    m.health = m.hp_max


def mixed_stats(young, a, b, rng) -> None:  # noqa: ANN001 - Mobs
    """A foal's: the mean of each parent's and one drawn fresh for its own kind (so a line of fast ones stays fast,
    with a little luck either way)."""
    pace, leap, hp = _draw(young.kind, rng)
    young.pace = (a.pace + b.pace + pace) / 3
    young.leap = (a.leap + b.leap + leap) / 3
    young.hp_max = float(round((max_hp(a) + max_hp(b) + hp) / 3))
    young.health = young.hp_max


def max_hp(m) -> float:  # noqa: ANN001
    return m.hp_max if m.hp_max > 0 else float(E.MOB_HEALTH[m.kind])


def stats_line(m) -> str:  # noqa: ANN001
    """What the player is told about a mount looked at."""
    name = m.label or m.kind.capitalize()
    tame = "" if m.tame else " (wild)"
    return (f"{name}{tame}   speed {speed_of(m.pace):.1f} b/s   jump {jump_height(m.leap):.1f} b   "
            f"health {math.ceil(m.health)}/{round(max_hp(m))}")


__all__ = ["BARDING_COLOURS", "BARDING_KINDS", "BARDING_WARD", "CHEST_SLOTS", "FEED", "HEALTH", "LEAP", "MOUNTS",
           "PACE", "PACKERS", "SEAT", "jump_height", "look_of", "max_hp", "mixed_stats", "new_stats", "speed_of",
           "stats_line"]
