"""EUCHRE's sounds, all synthesised with the arcade's numpy helpers: the shuffle, the flick of a dealt card, a card
laid down, a trick swept up, a knock on the table (a pass), the dealer's chip, a soft chime for a hand won and a lower
one for a hand lost, a menu tick, and the quiet of the room (a low hum and the odd creak) looped underneath."""

from __future__ import annotations

import numpy as np

from app.arcade.audio import RATE, SoundBank, concat, mix, noise, silence, tone


def _f(note: int) -> float:
    return 440.0 * 2 ** ((note - 69) / 12)


def _lp(x: np.ndarray, k: int) -> np.ndarray:
    return x if k <= 1 else np.convolve(x, np.ones(k) / k, mode="same")


def _flick(vol: float, seed: int) -> np.ndarray:
    """A card leaving the deck: a short papery snap."""
    return mix(_lp(noise(0.05, vol, 55, 1, seed=seed), 2), noise(0.012, vol * 0.7, 160, 1, seed=seed + 1))


def _place(vol: float, seed: int) -> np.ndarray:
    """A card laid on baize: a soft pat with a little slide."""
    pat = _lp(noise(0.06, vol, 45, 3, seed=seed), 4)
    slide = _lp(noise(0.09, vol * 0.25, 18, 2, seed=seed + 1), 2)
    return mix(pat, tone(140, 0.05, "sine", vol * 0.35, slide_to=90, release=0.03), slide)


def _shuffle() -> np.ndarray:
    """A riffle: many quick flicks speeding up, then the deck squared."""
    out, t = [], 0.0
    rng = np.random.default_rng(4)
    total = 0.75
    clicks = np.zeros(int(RATE * (total + 0.2)))
    while t < total:
        k = int(t * RATE)
        c = _lp(noise(0.012, 0.32 + rng.random() * 0.2, 200, 1, seed=int(t * 1000)), 2)
        clicks[k:k + len(c)] += c[:len(clicks) - k]
        t += 0.012 + 0.016 * (1 - t / total) * rng.random()
    out.append(clicks)
    out.append(mix(_lp(noise(0.08, 0.6, 30, 3, seed=9), 4), tone(110, 0.06, "sine", 0.3, release=0.04)))
    return concat(*out)


def _gather() -> np.ndarray:
    """Four cards swept together across the cloth."""
    sweep = _lp(noise(0.28, 0.35, 0.0, 5, seed=21), 5)
    t = np.arange(len(sweep)) / RATE
    sweep = sweep * np.sin(np.pi * t / 0.28) ** 2
    return concat(sweep, _place(0.55, 23))


def _knock() -> np.ndarray:
    """Knuckles on a wooden table, twice (a pass)."""
    one = mix(tone(150, 0.08, "sine", 0.7, slide_to=95, release=0.05, decay=30),
              _lp(noise(0.03, 0.5, 90, 2, seed=31), 3), tone(420, 0.03, "triangle", 0.18, release=0.02, decay=60))
    return concat(one, silence(0.09), one * 0.8)


def _chip() -> np.ndarray:
    """A clay chip set down: a dull click with a little ring."""
    return mix(noise(0.02, 0.55, 120, 1, seed=41), tone(2300, 0.09, "sine", 0.12, release=0.06, decay=35),
               tone(3400, 0.05, "sine", 0.06, release=0.04, decay=50))


def _bell(notes: list, vol: float, beat: float) -> np.ndarray:
    parts = []
    for i, n in enumerate(notes):
        b = mix(tone(_f(n), 1.6, "sine", vol, release=0.6, decay=2.6), tone(_f(n + 12), 1.0, "sine", vol * 0.25,
                                                                           release=0.5, decay=4.0),
                tone(_f(n) * 2.76, 0.4, "sine", vol * 0.07, release=0.2, decay=8.0))
        parts.append(concat(silence(i * beat), b))
    return mix(*parts)


def _room(seconds: float = 12.0) -> np.ndarray:
    """The room: a very low warm hum, air, and now and then a creak of a chair or the house."""
    n = int(RATE * seconds)
    t = np.arange(n) / RATE
    hum = 0.03 * np.sin(2 * np.pi * 55 * t) + 0.015 * np.sin(2 * np.pi * 110 * t + 0.4)
    air = _lp(noise(seconds, 0.05, 0.0, 1, seed=51), 40)[:n]
    out = hum * (0.85 + 0.15 * np.sin(2 * np.pi * t / seconds)) + air
    for at, f, s in ((3.1, 420, 52), (8.4, 300, 53)):
        k = int(at * RATE)
        c = mix(tone(f, 0.35, "triangle", 0.05, slide_to=f * 0.8, release=0.2, decay=6),
                _lp(noise(0.3, 0.03, 8, 6, seed=s), 6))
        out[k:k + len(c)] += c[:n - k]
    # the loop's ends meet without a click
    fade = int(RATE * 0.25)
    out[:fade] *= np.linspace(0, 1, fade)
    out[-fade:] *= np.linspace(1, 0, fade)
    return out


def build(bank: SoundBank) -> None:
    add = bank.add
    add("shuffle", _shuffle(), 0.55)
    for i in range(3):
        add(f"flick{i}", _flick(0.5, 11 + i * 3), 0.45)
        add(f"place{i}", _place(0.75, 17 + i * 3), 0.6)
    add("gather", _gather(), 0.5)
    add("knock", _knock(), 0.6)
    add("chip", _chip(), 0.5)
    add("win", _bell([72, 76, 79, 84], 0.32, 0.11), 0.5)
    add("lose", _bell([67, 63, 60], 0.28, 0.16), 0.45)
    add("game_won", _bell([72, 76, 79, 84, 88, 91], 0.3, 0.1), 0.55)
    add("tick", mix(noise(0.02, 0.35, 120, 1, seed=61), tone(1800, 0.02, "square", 0.08, release=0.01)), 0.35)
    add("turn", _bell([79], 0.18, 0.1), 0.3)
    add("room", _room(), 0.35, loop=True)


__all__ = ["build"]
