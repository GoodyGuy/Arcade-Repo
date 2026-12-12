"""Makes BREACH POINT's surface textures: python textures.py <out folder> [size [preview folder]]. Run with the program's own Python
(numpy and Qt only; no Blender needed, nothing downloaded). Every texture tiles, and comes as two PNG files:

``<name>_c.png``  red: how light the surface is there (0.5 = the colour the map gives it), green: how much of the map's
                  colour it takes (0 = mortar, grout, bare metal: stays grey), blue: roughness
``<name>_n.png``  red, green: the surface normal across and up the picture, blue: how open to the sky (occlusion)

They are made from a height picture in metres (so the normals are true to the size the game draws them at) built out
of filtered noise and exact joints. ``WORLD`` and ``THINGS`` list the names in the order the game's texture layers use."""

import json
import os
import sys

import numpy as np
from PySide6.QtGui import QImage

WORLD = ("brick", "plaster", "concrete", "setts", "tiles", "sheet", "ribbed", "planks", "crate", "asphalt", "snow",
         "sand", "rock", "hedge", "turf", "block", "ashlar", "slate")
THINGS = ("weave", "leather", "polymer", "metal", "paint", "rubber", "wood", "bark", "leaf", "stone")
SIZE = {"brick": 2.0, "plaster": 3.0, "concrete": 3.0, "setts": 2.0, "tiles": 2.0, "sheet": 2.0, "ribbed": 1.0,
        "planks": 2.0, "crate": 1.0, "asphalt": 2.0, "snow": 3.0, "sand": 3.0, "rock": 3.0, "hedge": 1.0, "turf": 2.0,
        "block": 2.0, "ashlar": 1.6, "weave": 0.05, "leather": 0.1, "polymer": 0.04, "metal": 0.25, "paint": 0.5,
        "rubber": 0.03, "wood": 0.6, "bark": 0.7, "leaf": 0.9, "stone": 1.6, "slate": 1.6}  # metres one picture covers


PREVIEW = sys.argv[3] if len(sys.argv) > 3 else ""
TINT = {"brick": (0.56, 0.24, 0.17), "plaster": (0.85, 0.62, 0.42), "concrete": (0.56, 0.54, 0.52),
        "setts": (0.5, 0.48, 0.46), "tiles": (0.7, 0.56, 0.44), "sheet": (0.42, 0.45, 0.5), "ribbed": (0.3, 0.45, 0.55),
        "planks": (0.5, 0.36, 0.24), "crate": (0.62, 0.46, 0.26), "asphalt": (0.3, 0.3, 0.32), "snow": (0.9, 0.93, 0.97),
        "sand": (0.82, 0.72, 0.52), "rock": (0.48, 0.45, 0.42), "hedge": (0.24, 0.42, 0.2), "turf": (0.3, 0.46, 0.22),
        "block": (0.6, 0.6, 0.6), "ashlar": (0.72, 0.66, 0.56), "slate": (0.74, 0.4, 0.26), "weave": (0.4, 0.38, 0.3), "leather": (0.2, 0.14, 0.1),
        "polymer": (0.2, 0.21, 0.24), "metal": (0.36, 0.38, 0.42), "paint": (0.6, 0.25, 0.2), "rubber": (0.1, 0.1, 0.11),
        "wood": (0.5, 0.33, 0.19), "bark": (0.3, 0.22, 0.16), "leaf": (0.22, 0.42, 0.2), "stone": (0.5, 0.48, 0.45)}


class Maker:
    def __init__(self, n: int) -> None:
        self.n = n
        ax = np.arange(n) / n
        self.u, self.v = np.meshgrid(ax, ax)  # across, up
        fx = np.fft.fftfreq(n) * n
        self.kx, self.ky = np.meshgrid(fx, fx)
        self.seed = 0

    def noise(self, beta: float, sx: float = 1.0, sy: float = 1.0, lo: float = 0.0) -> np.ndarray:
        """Tiling noise, 0..1 around 0.5 (one deviation is 0.2): the larger beta the smoother (2 is grainy, 4 is
        soft blobs); sx, sy over 1 stretch it that way; ``lo`` cuts out everything coarser than so many waves a
        picture."""
        self.seed += 1
        rng = np.random.default_rng(self.seed)
        k = np.hypot(self.kx * sx, self.ky * sy)
        k[0, 0] = 1.0
        amp = k ** (-beta / 2.0)
        amp[np.hypot(self.kx, self.ky) < lo] = 0.0
        amp[0, 0] = 0.0
        x = np.fft.ifft2(np.fft.fft2(rng.standard_normal((self.n, self.n))) * amp).real
        return np.clip(0.5 + x / (5.0 * x.std()), 0.0, 1.0)

    def rand(self, *shape: int) -> np.ndarray:
        self.seed += 1
        return np.random.default_rng(self.seed).random(shape)

    def courses(self, rows: int, per_row: int, shift: float = 0.5, jitter: float = 0.0):  # noqa: ANN201
        """Bricks, blocks, setts: (row, column, distance to the nearest joint as a share of the picture across,
        up), the odd rows shifted."""
        row = np.floor(self.v * rows).astype(int)
        off = (row % 2) * shift + (self.rand(rows)[row] * jitter if jitter else 0.0)
        fu = (self.u * per_row + off) % per_row
        col = np.floor(fu).astype(int)
        du = np.minimum(fu - col, 1.0 - (fu - col)) / per_row
        fv = self.v * rows - row
        dv = np.minimum(fv, 1.0 - fv) / rows
        return row, col, du, dv


def smooth(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    t = np.clip((x - lo) / (hi - lo), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def masonry(m: Maker, S: float, rows: int, per_row: int, joint: float, round_: float, vary: float, pits: float, bend: float = 1.5,
            jitter: float = 0.0, dome: float = 0.0, rough: float = 0.86) -> tuple:
    """Bricks and the like: joint and rounding in metres."""
    row, col, du, dv = m.courses(rows, per_row, jitter=jitter)
    d = np.minimum(du, dv) * S  # metres to the joint
    wobble = (m.noise(4.5, lo=2) - 0.5) * joint * bend  # no joint ruler-straight
    face = smooth(d + wobble, joint, joint + round_)
    each = m.rand(rows, per_row)[row, col]
    tilt = (m.rand(rows, per_row)[row, col] - 0.5) * 0.004
    grain = m.noise(2.7, lo=6)
    pit = smooth(m.noise(2.4, lo=24), 0.78 + 0.1 * (1 - pits), 0.84 + 0.1 * (1 - pits))
    chip = smooth(m.noise(4.5, lo=4), 0.6, 0.64) * (1.0 - smooth(d, joint + 0.004, joint + 0.03))  # worn arrises
    face = face * (1.0 - chip)
    h = face * (0.008 + tilt + dome * smooth(d, 0.0, 0.08)) + (grain - 0.5) * 0.0016 * face - pit * 0.0015 * face
    lum = 0.5 * (1.0 + (each - 0.5) * vary) * (0.93 + 0.14 * grain) * (1.0 - 0.22 * pit)
    lum = lum * face + (0.56 + 0.08 * (m.noise(2.7, lo=10) - 0.5)) * (1.0 - face)
    return lum, face * 0.92 + 0.0, np.where(face > 0.5, rough, 0.95) - 0.06 * each * face, h


def make(name: str, m: Maker) -> tuple:
    """(lightness, takes the map's colour, roughness, height in metres) of one texture."""
    S = SIZE[name]
    u, v = m.u, m.v
    one = np.ones_like(u)
    if name == "brick":
        return masonry(m, S, 8, 4, 0.006, 0.007, 0.42, 0.6)
    if name == "block":
        return masonry(m, S, 4, 2, 0.007, 0.006, 0.2, 1.0, rough=0.9)
    if name == "ashlar":
        return masonry(m, S, 4, 2, 0.006, 0.012, 0.36, 0.5, bend=3.0, jitter=0.6, dome=0.004, rough=0.8)
    if name == "setts":
        return masonry(m, S, 6, 4, 0.011, 0.02, 0.5, 0.4, bend=5.0, jitter=0.25, dome=0.006, rough=0.7)
    if name == "plaster":
        trowel = m.noise(3.6, sx=0.7, sy=1.4)
        fine = m.noise(2.7, lo=10)
        # where it has come away: a few small ragged patches, a shade off the wall (never a dark blot)
        gone = smooth(m.noise(4.4, lo=2) * 0.72 + m.noise(2.9, lo=7) * 0.28, 0.77, 0.78)
        crack = (1.0 - smooth(np.abs(m.noise(3.6) - 0.5), 0.0006, 0.002)) * smooth(m.noise(4.5), 0.6, 0.7)
        h = (trowel - 0.5) * 0.003 + (fine - 0.5) * 0.0008 - gone * 0.003 - crack * 0.0015
        lum = 0.5 * (0.95 + 0.1 * trowel) * (0.97 + 0.06 * fine) * (1.0 - 0.07 * gone) * (1.0 - 0.3 * crack)
        return lum, 1.0 - 0.12 * gone, 0.9 * one, h
    if name == "concrete":
        cloud = m.noise(3.3)
        fine = m.noise(2.7, lo=10)
        pore = smooth(m.noise(2.4, lo=40), 0.84, 0.88)
        crack = (1.0 - smooth(np.abs(m.noise(3.6) - 0.5), 0.0006, 0.002)) * smooth(m.noise(4.5), 0.6, 0.7)
        h = (cloud - 0.5) * 0.002 + (fine - 0.5) * 0.0008 - pore * 0.0015 - crack * 0.002
        lum = 0.5 * (0.92 + 0.16 * cloud) * (0.96 + 0.08 * fine) * (1.0 - 0.25 * pore) * (1.0 - 0.4 * crack)
        return lum, one, 0.82 - 0.1 * cloud, h
    if name == "slate":  # roof slates laid on the diagonal: the same from every side of a hipped roof
        n = 4
        fa, fb = (u + v) * n, (u - v) * n
        a, b = fa % 1.0, fb % 1.0
        each = m.rand(n, n)[np.floor(fa).astype(int) % n, np.floor(fb).astype(int) % n]
        d = np.minimum(np.minimum(a, 1 - a), np.minimum(b, 1 - b)) * S / (n * 1.414)
        face = smooth(d, 0.002, 0.006)
        h = face * (0.003 + 0.007 * (a + b) * 0.5 + (each - 0.5) * 0.002) + (m.noise(4.5) - 0.5) * 0.0008
        lum = np.where(face > 0.5, 0.5 * (0.88 + 0.24 * each) * (0.94 + 0.12 * m.noise(4.0)), 0.3)
        return lum, face, 0.5 + 0.25 * m.noise(4.0), h
    if name == "tiles":
        row, col, du, dv = m.courses(2, 2, shift=0.0)
        d = np.minimum(du, dv) * S
        face = smooth(d, 0.003, 0.006)
        each = m.rand(2, 2)[row, col]
        scuff = m.noise(2.7, sx=0.5, sy=2.0)
        h = face * (0.003 + (each - 0.5) * 0.0012) + (m.noise(3.0) - 0.5) * 0.0006
        lum = np.where(face > 0.5, 0.5 * (0.95 + 0.1 * each) * (0.95 + 0.1 * scuff), 0.36)
        return lum, face, np.where(face > 0.5, 0.3 + 0.25 * scuff, 0.9), h
    if name == "sheet":
        brushed = m.noise(2.4, sx=0.06, sy=3.0)
        scratch = smooth(m.noise(2.1, sx=0.03, sy=6.0, lo=3), 0.82, 0.85)
        rust = smooth(m.noise(4.5) * 0.85 + m.noise(3.3, lo=8) * 0.15, 0.8, 0.84)
        row, col, du, dv = m.courses(2, 2, shift=0.0)
        d = np.minimum(du, dv) * S
        seam = 1.0 - smooth(d, 0.002, 0.006)
        ru, rv = (u * 2) % 1.0, (v * 2) % 1.0  # a rivet in from each corner of each panel
        rivet = sum(smooth(0.014 - np.hypot((ru - a) * 1.0, (rv - b) * 1.0), 0.0, 0.004)
                    for a in (0.06, 0.94) for b in (0.06, 0.94))
        h = -seam * 0.003 + rivet * 0.004 + (brushed - 0.5) * 0.0005 - scratch * 0.0006 + rust * 0.0008
        lum = 0.5 * (0.92 + 0.16 * brushed) * (1.0 - 0.35 * seam) * (1.0 + 0.25 * scratch) * (1.0 - 0.3 * rust)
        return lum, 1.0 - 0.6 * scratch, np.clip(0.42 + 0.4 * rust - 0.15 * scratch + 0.1 * brushed, 0.1, 1.0), h
    if name == "ribbed":
        wave = 0.5 - 0.5 * np.cos(u * 4 * 2 * np.pi)
        rib = smooth(wave, 0.25, 0.75)
        streak = smooth(m.noise(2.4, sx=0.25, sy=4.0), 0.6, 0.8)
        chip = smooth(m.noise(4.5, lo=3), 0.88, 0.89)
        h = rib * 0.014 + (m.noise(2.7, lo=10) - 0.5) * 0.0005 - chip * 0.0008
        lum = 0.5 * (0.9 + 0.2 * rib) * (1.0 - 0.25 * streak) * (1.0 - 0.3 * chip)
        return lum, 1.0 - 0.7 * chip, 0.5 + 0.3 * streak + 0.3 * chip, h
    if name in ("planks", "crate"):
        n_pl = 8 if name == "planks" else 5
        pl = np.floor(u * n_pl).astype(int)
        fu = u * n_pl - pl
        gap = 1.0 - smooth(np.minimum(fu, 1.0 - fu) * S / n_pl, 0.002, 0.005)
        shift = m.rand(n_pl)[pl]
        grain = m.noise(2.5, sx=0.07, sy=9.0)  # long along the plank
        ring = 0.5 + 0.5 * np.sin((grain * 30.0 + shift * 9.0 + u * n_pl * 2.0) * 2 * np.pi)
        knot = smooth(m.noise(4.5, lo=4), 0.9, 0.92)
        h = -gap * 0.004 + (ring - 0.5) * 0.0012 + (grain - 0.5) * 0.002 - knot * 0.001
        lum = 0.5 * (0.84 + 0.3 * shift) * (0.84 + 0.28 * ring) * (0.9 + 0.2 * grain) * (1.0 - 0.6 * gap) * (
            1.0 - 0.35 * knot)
        if name == "crate":  # a frame round it and a brace across, proud of the boards
            e = np.minimum(np.minimum(u, 1 - u), np.minimum(v, 1 - v))
            frame = 1.0 - smooth(e, 0.072, 0.078)
            brace = (1.0 - smooth(np.abs(u - v), 0.05, 0.056)) * (1.0 - frame)
            up = np.maximum(frame, brace)
            cross = m.noise(2.0, sx=0.12, sy=5.0)
            h = np.where(up > 0.5, 0.012 + (cross - 0.5) * 0.001, h)
            lum = np.where(up > 0.5, 0.5 * 0.8 * (0.9 + 0.2 * cross), lum)
            nail = sum(smooth(0.012 - np.hypot(u - a, v - b), 0.0, 0.003) for a in (0.037, 0.963) for b in (0.037, 0.963))
            h += nail * 0.002
            lum = lum * (1.0 - 0.5 * nail)
        return lum, one, 0.74 - 0.1 * ring, h
    if name == "asphalt":
        stone = m.noise(1.8, lo=40)
        cloud = m.noise(3.6)
        h = (stone - 0.5) * 0.003 + (cloud - 0.5) * 0.002
        lum = 0.5 * (0.82 + 0.36 * smooth(stone, 0.35, 0.75)) * (0.92 + 0.16 * cloud)
        return lum, 0.75 + 0.25 * (1 - smooth(stone, 0.6, 0.8)), 0.9 - 0.25 * smooth(stone, 0.6, 0.8), h
    if name == "snow":
        drift = m.noise(4.8)
        crust = m.noise(2.7, lo=10)
        spark = smooth(m.noise(1.5, lo=60), 0.88, 0.92)
        h = (drift - 0.5) * 0.05 + (crust - 0.5) * 0.003
        return 0.5 * (0.9 + 0.2 * drift) * (0.97 + 0.06 * crust) + 0.2 * spark, one, 0.6 - 0.4 * spark, h
    if name == "sand":
        warp = m.noise(3.9)
        ripple = 0.5 + 0.5 * np.sin((v * 14.0 + warp * 3.0) * 2 * np.pi)
        grain = m.noise(2.1, lo=30)
        h = (ripple - 0.5) * 0.014 + (warp - 0.5) * 0.03 + (grain - 0.5) * 0.0006
        return 0.5 * (0.9 + 0.2 * ripple) * (0.97 + 0.06 * grain), one, 0.92 * one, h
    if name == "rock":
        beds = m.noise(3.9, sx=0.4, sy=2.2)
        ridge = 1.0 - np.minimum(np.abs(m.noise(3.9, lo=2) - 0.5) / 0.16, 1.0)  # sharp-backed facets
        ridge2 = 1.0 - np.minimum(np.abs(m.noise(3.6, lo=8) - 0.5) / 0.16, 1.0)
        crack = 1.0 - smooth(np.abs(m.noise(3.9, sx=0.5, sy=1.5) - 0.5), 0.002, 0.006)
        fine = m.noise(2.7, lo=10)
        h = (beds - 0.5) * 0.06 + ridge * 0.05 + ridge2 * 0.012 - crack * 0.012 + (fine - 0.5) * 0.002
        lum = 0.5 * (0.8 + 0.3 * beds) * (0.88 + 0.16 * ridge) * (0.92 + 0.12 * ridge2) * (1.0 - 0.45 * crack) * (
            0.96 + 0.08 * fine)
        return lum, one, 0.85 - 0.15 * ridge, h
    if name == "hedge":
        big = m.noise(2.4, lo=5)
        leaf = m.noise(3.3, lo=14)
        blob = smooth(leaf, 0.42, 0.56)
        h = (big - 0.5) * 0.03 + blob * 0.008
        lum = 0.5 * (0.5 + 0.7 * blob) * (0.8 + 0.4 * big)
        return lum, one, 0.75 * one, h
    if name == "turf":
        clump = m.noise(2.7)
        blade = m.noise(2.0, sx=2.5, sy=0.5, lo=24)
        bare = smooth(m.noise(4.8), 0.82, 0.86)
        h = (clump - 0.5) * 0.02 + (blade - 0.5) * 0.004 - bare * 0.006
        lum = 0.5 * (0.84 + 0.32 * clump) * (0.82 + 0.36 * blade) * (1.0 - 0.15 * bare)
        return lum, 1.0 - 0.6 * bare, 0.9 * one, h
    # --- what agents, hands, guns and scenery are made of ---
    if name == "weave":  # canvas: threads over and under, eight each way
        a, b = u * 16.0, v * 16.0
        over = (np.floor(a) + np.floor(b)) % 2
        ta, tb = 0.5 - 0.5 * np.cos(a * 2 * np.pi), 0.5 - 0.5 * np.cos(b * 2 * np.pi)
        thread = np.where(over > 0.5, tb * (0.6 + 0.4 * ta), ta * (0.6 + 0.4 * tb))
        fuzz = m.noise(2.1, lo=10)
        h = thread * 0.0001 + (fuzz - 0.5) * 0.00004  # (shallow and even: cloth, not mail, at arm's length)
        return 0.5 * (0.95 + 0.07 * thread) * (0.95 + 0.1 * fuzz), one, 0.92 * one, h
    if name == "leather":
        cell = m.noise(2.4, lo=8)
        pebble = smooth(cell, 0.3, 0.7)
        crease = 1.0 - smooth(np.abs(m.noise(2.7) - 0.5), 0.004, 0.02)
        h = pebble * 0.0007 - crease * 0.0008
        return 0.5 * (0.92 + 0.14 * pebble) * (1.0 - 0.25 * crease), one, 0.5 + 0.2 * (1 - pebble), h
    if name in ("polymer", "rubber"):  # moulded: a field of small bumps (polymer) or a diamond tread (rubber)
        if name == "polymer":
            a, b = u * 12.0 % 1.0 - 0.5, (v * 12.0 + np.floor(u * 12.0) % 2 * 0.5) % 1.0 - 0.5
            bump = smooth(0.34 - np.hypot(a, b), 0.0, 0.2)
        else:
            a, b = (u + v) * 6.0 % 1.0, (u - v) * 6.0 % 1.0
            bump = smooth(np.minimum(np.minimum(a, 1 - a), np.minimum(b, 1 - b)), 0.08, 0.2)
        fine = m.noise(2.4, lo=8)
        h = bump * 0.00012 + (fine - 0.5) * 0.00004
        return 0.5 * (0.96 + 0.06 * bump) * (0.97 + 0.06 * fine), one, 0.62 - 0.12 * bump, h
    if name == "metal":  # machined and carried: brushed one way, scratched every way, a little pitted
        brushed = m.noise(1.5, sx=0.03, sy=4.0)
        scratch = smooth(m.noise(1.8, sx=8.0, sy=0.02, lo=3), 0.9, 0.93) + smooth(m.noise(1.8, sx=0.02, sy=8.0, lo=3),
                                                                                0.92, 0.95) * 0.6
        wear = smooth(m.noise(4.2), 0.6, 0.85)
        h = (brushed - 0.5) * 0.00012 - scratch * 0.00015
        lum = 0.5 * (0.9 + 0.16 * brushed) * (1.0 + 0.45 * scratch + 0.14 * wear)
        return lum, 1.0 - 0.5 * np.clip(scratch, 0, 1) - 0.25 * wear, np.clip(0.34 + 0.2 * brushed - 0.15 * wear, 0.1, 1), h
    if name == "paint":  # painted steel or timber, chipped to what is under it
        chip = smooth(m.noise(3.6, lo=4), 0.9, 0.91)
        drip = m.noise(2.7, sx=3.0, sy=0.3)
        fine = m.noise(2.7, lo=8)
        h = -chip * 0.0012 + (fine - 0.5) * 0.0003
        lum = 0.5 * (0.92 + 0.16 * drip) * (0.97 + 0.06 * fine) * (1.0 - 0.3 * chip)
        return lum, 1.0 - 0.8 * chip, 0.55 + 0.35 * chip, h
    if name == "wood":  # one board's face: long grain, a knot or two
        grain = m.noise(2.5, sx=9.0, sy=0.07)
        ring = 0.5 + 0.5 * np.sin((grain * 30.0 + u * 5.0) * 2 * np.pi)
        knot = smooth(m.noise(4.5, lo=3), 0.9, 0.92)
        h = (ring - 0.5) * 0.0009 + (grain - 0.5) * 0.0008 - knot * 0.0008
        return 0.5 * (0.82 + 0.26 * ring) * (0.92 + 0.16 * grain) * (1.0 - 0.4 * knot), one, 0.72 - 0.12 * ring, h
    if name == "bark":
        ridge = 1.0 - np.minimum(np.abs(m.noise(3.6, sx=0.3, sy=3.0, lo=3) - 0.5) / 0.14, 1.0)
        deep = smooth(ridge, 0.1, 0.8)
        fine = m.noise(2.7, lo=10)
        h = deep * 0.012 + (fine - 0.5) * 0.002
        return 0.5 * (0.55 + 0.7 * deep) * (0.9 + 0.2 * fine), one, 0.95 * one, h
    if name == "leaf":
        big = m.noise(2.7, lo=3)
        leaf = m.noise(3.3, lo=10)
        blob = smooth(leaf, 0.4, 0.58)
        h = (big - 0.5) * 0.04 + blob * 0.01
        return 0.5 * (0.4 + 0.85 * blob) * (0.7 + 0.6 * big), one, 0.7 * one, h
    if name == "stone":
        cloud = m.noise(3.3)
        ridge = 1.0 - np.minimum(np.abs(m.noise(3.9, lo=2) - 0.5) / 0.16, 1.0)
        fine = m.noise(2.7, lo=10)
        pit = smooth(m.noise(2.2, lo=30), 0.8, 0.86)
        # dressed stone: tooled flat, a fine grain, a faint cloud, a pit here and there
        h = (cloud - 0.5) * 0.003 + ridge * 0.0008 + (fine - 0.5) * 0.0012 - pit * 0.0015
        return 0.5 * (0.95 + 0.1 * cloud) * (0.98 + 0.03 * ridge) * (0.96 + 0.08 * fine) * (1.0 - 0.18 * pit), one, \
            0.8 * one, h
    raise KeyError(name)


def save(name: str, out: str, n: int) -> None:
    m = Maker(n)
    m.seed = sum(ord(c) for c in name) * 31
    lum, mask, rough, h = make(name, m)
    one = np.ones((n, n))
    px = SIZE[name] / n  # metres a pixel
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2 * px)
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / (2 * px)
    ln = np.sqrt(gx * gx + gy * gy + 1.0)
    # occlusion: how far a point lies under its surroundings (two sizes of surroundings)
    f = np.fft.fft2(h)
    k2 = m.kx ** 2 + m.ky ** 2
    ao = one.copy()
    for waves, gain in ((n / 24.0, 90.0), (n / 96.0, 60.0)):
        blur = np.fft.ifft2(f * np.exp(-k2 / (2 * waves * waves))).real
        ao -= np.clip((blur - h) * gain / max(SIZE[name], 0.3), 0.0, 0.5)
    for tag, chans in (("c", (lum, mask * one, rough * one)), ("n", (0.5 - 0.5 * gx / ln, 0.5 - 0.5 * gy / ln, ao))):
        rgb = np.ascontiguousarray((np.clip(np.stack(chans, -1), 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8))
        img = QImage(rgb.data, n, n, n * 3, QImage.Format.Format_RGB888)
        assert img.save(os.path.join(out, f"{name}_{tag}.png")), name
    print(name, "lightness mean %.3f" % lum.mean(), "slope max %.2f" % np.hypot(gx, gy).max())
    if PREVIEW:  # as a lamp from the upper left would show it, in a colour of its kind
        base = np.array(TINT.get(name, (0.6, 0.58, 0.55)))
        grey = base.mean() * 0.75 + 0.2
        rgb = (grey + (base - grey) * (mask * one)[..., None]) * (lum * 2.0)[..., None]
        light = np.clip((-gx * -0.5 + -gy * -0.5 + 0.7) / ln / 0.7, 0.0, 2.0)
        rgb = np.ascontiguousarray((np.clip(rgb * (0.3 * ao + 0.7 * light)[..., None], 0, 1) * 255).astype(np.uint8))
        os.makedirs(PREVIEW, exist_ok=True)
        QImage(rgb.data, n, n, n * 3, QImage.Format.Format_RGB888).save(os.path.join(PREVIEW, name + ".png"))


if __name__ == "__main__":
    folder = sys.argv[1]
    os.makedirs(folder, exist_ok=True)
    for nm in WORLD:
        save(nm, folder, int(sys.argv[2]) if len(sys.argv) > 2 else 1024)
    for nm in THINGS:
        save(nm, folder, 512)
    with open(os.path.join(folder, "index.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"world": list(WORLD), "things": list(THINGS), "size": SIZE}, fh, indent=1)
