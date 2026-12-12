"""The sounds of BlockCraft's third stage, all synthesised (sounds.py calls ``stage3`` as it builds the bank): the Verge
(its hum, its chimes, its own slow tune), the Gloam Sovereign and its cue, the gloamlings and the drifters, the abyssal
squid, the seeker's ping, a relic's light going into a gate's frame, an anchor stone breaking, the Deep's lava."""

from __future__ import annotations

import numpy as np

from app.arcade.audio import RATE, concat, envelope, mix, noise, silence, tone
from app.arcade.games.blockcraft.sounds import _band, _hall, _soft, _sweep, _swell

_VERGE_SCALE = (220.0, 233.08, 277.18, 293.66, 329.63, 349.23, 415.30, 440.0, 466.16, 554.37)  # (a dusky mode on A)


def stage3(sfx) -> None:  # noqa: ANN001 - the game's sound bank
    t = lambda d: np.arange(int(d * RATE)) / RATE  # noqa: E731
    # the Sovereign: a low voice of many, wavering, with a hiss of wind through it
    voice = sum(_soft(_sweep(f, f * 0.7, 1.6, "saw", 0.03, 5.0 + k), 9) for k, f in enumerate((92.0, 138.0, 184.5)))
    voice = voice / 3 + _band(noise(1.6, 0.8, 1.2, seed=501), 2, 10) * 0.5
    sfx.add("sovereign", envelope(np.clip(voice * 0.6, -1, 1), 0.15, 0.7), 0.75)
    cue = concat(*[mix(tone(f, 0.7, "saw", 0.12, attack=0.05, release=0.3, decay=1.2),
                       tone(f * 1.5, 0.7, "sine", 0.12, attack=0.05, release=0.3, decay=1.2),
                       tone(f / 2, 0.7, "sine", 0.22, attack=0.01, release=0.3, decay=2.0),
                       _soft(noise(0.7, 0.5, 8, seed=502 + k), 60) * 2.0)
                   for k, f in enumerate((220.0, 207.65, 311.13, 293.66))])
    sfx.add("boss_sovereign", _soft(cue, 3), 0.6)
    # its creatures
    chit = concat(*[envelope(_soft(_sweep(900 + 140 * k, 600 + 90 * k, 0.06, "square"), 4) * 0.22, 0.003, 0.02)
                    for k in (0, 2, 1, 3)])
    sfx.add("gloamling", concat(chit, silence(0.05), chit[::-1] * 0.7), 0.45)
    bell = mix(tone(1046.5, 1.2, "sine", 0.2, decay=3.0), tone(1568.0, 1.2, "sine", 0.08, decay=4.5),
               tone(2637.0, 1.2, "sine", 0.03, decay=7.0))
    sfx.add("drifter", envelope(bell * (0.8 + 0.2 * np.sin(2 * np.pi * 5 * t(1.2))), 0.02, 0.5), 0.35)
    groan = _soft(_sweep(70, 48, 1.3, "saw", 0.05, 3), 25) * 0.7 + _band(noise(1.3, 0.6, 1.5, seed=503), 1, 5) * 0.6
    whoosh = _soft(_sweep(520, 180, 0.7, "sine"), 2) * 0.35 + _band(noise(0.7, 0.6, 4, seed=509), 2, 8) * 0.5
    sfx.add("dusk_orb", envelope(np.clip(whoosh, -1, 1), 0.02, 0.3), 0.5)
    sfx.add("giant_squid", envelope(np.clip(groan, -1, 1) * 0.6, 0.1, 0.5), 0.6)
    # the hand and the gate
    sfx.add("seeker", concat(tone(1318.5, 0.09, "sine", 0.3, decay=10), tone(1760.0, 0.25, "sine", 0.25, decay=8)), 0.45)
    shimmer = sum(tone(f, 1.6, "sine", 0.1, attack=0.2, decay=1.6) for f in (440.0, 554.37, 659.25, 880.0, 1108.7))
    sfx.add("gate_light", envelope(mix(shimmer, _sweep(110, 220, 1.6, "sine") * 0.2), 0.1, 0.6), 0.55)
    crack = _band(noise(0.5, 1.0, 9, seed=504), 1, 3) * 1.2
    ring = mix(tone(1760.0, 0.9, "sine", 0.18, decay=5), tone(2349.3, 0.9, "sine", 0.12, decay=6),
               _sweep(600, 120, 0.9, "sine") * 0.2)
    sfx.add("anchor_break", np.clip(mix(crack, ring), -1, 1), 0.7)
    # the places
    n = int(3.5 * RATE)
    hum = (np.sin(2 * np.pi * 55 * t(3.5)) * 0.5 + np.sin(2 * np.pi * 82.4 * t(3.5)) * 0.3 +
           np.sin(2 * np.pi * 110.6 * t(3.5)) * 0.15) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.4 * t(3.5)))
    hum += _soft(_soft(noise(3.5, 1.0, 0.0, seed=505), 120), 120) * 5.0
    sfx.add("verge_hum", envelope(np.clip(hum * _swell(n, 1.2, 1.4), -1, 1) * 0.35, 0.3, 0.6), 0.25)
    rng = np.random.default_rng(506)
    notes = [mix(tone(f, 1.8, "sine", 0.12, decay=2.2), tone(f * 2.76, 1.8, "sine", 0.03, decay=5.0))
             for f in rng.choice(_VERGE_SCALE[4:], 3) * 2]
    sfx.add("verge_chime", _hall(concat(notes[0][:int(0.5 * RATE)], notes[1][:int(0.7 * RATE)], notes[2]),
                                 1.6, 0.4, 507) * 0.8, 0.3)
    pops = concat(*[envelope(_sweep(f, f * 0.4, 0.07, "sine") * 0.4, 0.002, 0.04)
                    for f in (190.0, 240.0, 160.0)])
    sfx.add("lava_bubble", mix(pops, _band(noise(0.6, 0.4, 3, seed=508), 1, 4) * 0.4), 0.4)


def music(sfx) -> None:  # noqa: ANN001
    """The Verge's tune (sounds.py makes it in the background, with the calm music)."""
    sfx.add("verge_music", _verge_piece(), 0.4)


def _verge_piece() -> np.ndarray:
    """The Verge's tune: half a minute of low open drones that slide between two chords, and slow bell notes in a
    dusky mode over them, far off in a great hall."""
    rng = np.random.default_rng(510)
    dur = 30.0
    n = int(dur * RATE)
    tt = np.arange(n) / RATE
    out = np.zeros(n)
    for f0, f1 in ((55.0, 51.91), (82.41, 77.78), (110.0, 103.83)):  # the drone: A, then down a half step and back
        f = np.where(tt < dur / 2, f0 + (f1 - f0) * np.clip((tt - 10) / 4, 0, 1),
                     f1 + (f0 - f1) * np.clip((tt - 22) / 4, 0, 1))
        ph = 2 * np.pi * np.cumsum(f) / RATE
        out += (np.sin(ph) + 0.3 * np.sin(2 * ph + 0.5)) * 0.05 * (1 + 0.15 * np.sin(2 * np.pi * 0.07 * tt + f0))
    when = 1.5
    while when < dur - 4:
        f = float(rng.choice(_VERGE_SCALE))
        m = int(3.5 * RATE)
        tn = np.arange(m) / RATE
        note = (np.sin(2 * np.pi * f * tn) + 0.25 * np.sin(2 * np.pi * f * 2.76 * tn) * np.exp(-tn * 3)) * \
            np.exp(-tn * 1.2) * np.minimum(tn / 0.01, 1.0)
        a = int(when * RATE)
        part = note[:n - a] * float(rng.uniform(0.04, 0.07))
        out[a:a + len(part)] += part
        when += float(rng.choice((1.5, 2.25, 3.0)))
    out = _hall(out, 3.5, 0.5, 511)
    out *= _swell(n, 3.0, 5.0)
    out *= 0.07 / (float(np.sqrt(np.mean(out * out))) or 1.0)
    return out * min(1.0, 0.7 / (float(np.max(np.abs(out))) or 1.0))


__all__ = ["music", "stage3"]
