"""Makes every surface texture of Vanguard with numpy: no photographs, no downloads, everything tiles.

Run from the program root with the project's own Python:
    .venv/Scripts/python.exe app/arcade/games/vanguard/assets/src/make_textures.py [out folder] [sheet.png]

For each surface it writes two PNGs into assets/tex (512 x 512, seamless):
    <name>_a.png  detail to multiply the surface's own colour with (128 grey leaves it unchanged), so every map
                  keeps its palette and one texture serves many tints
    <name>_n.png  red, green: the normal's sideways lean (128 = flat); blue: roughness; alpha: cavity shade
The patterned ones (brick, cobble, slab, tile, plank) hold ONE unit with its joint at the edge: the shader lays the
units out, staggers the rows and tints each one, so a wall never shows a repeat. ``sheet`` is a contact sheet to look
at. The style is clean and painterly on purpose: broad soft forms, little grit.
"""
import os
import sys

import numpy as np
from PySide6.QtGui import QImage

N = 512
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "tex")
SHEET = sys.argv[2] if len(sys.argv) > 2 else None
Y, X = np.mgrid[0:N, 0:N] / N  # 0-1 across the tile
_F = np.fft.fftfreq(N) * N
FX, FY = np.meshgrid(_F, _F)
NAMES = ["plaster", "slab", "cobble", "wood", "grass", "sand", "metal", "rooftile", "rock", "concrete", "brick",
         "snow", "cloth", "leather", "paint", "skin", "moss", "water"]


def noise(seed, beta=2.0, lo=1.0, hi=N, sx=1.0, sy=1.0):
    """Seamless noise, 0-1: random phases under a 1/f^beta spectrum between the wave numbers lo and hi; sx, sy
    stretch it (sx = 8 gives streaks that run along x)."""
    rng = np.random.default_rng(seed)
    r = np.hypot(FX * sx, FY * sy)
    r[0, 0] = 1.0
    amp = r ** -(beta + 1.0) * np.exp(-(r / min(hi, 110.0)) ** 2)  # a soft top end: painted, not gritty
    amp[r < lo] = 0.0
    amp[0, 0] = 0.0
    img = np.real(np.fft.ifft2(amp * np.exp(2j * np.pi * rng.random((N, N)))))
    a, b = np.percentile(img, (1, 99))
    return np.clip((img - a) / max(b - a, 1e-9), 0.0, 1.0)


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def unit(joint_x, joint_y, soft=0.5, corner=0.0):
    """One brick / slab / cobble filling the tile: 1 on its face, falling to 0 in the joint at the tile's edge.
    joint_*: the joint's half width as a share of the tile; corner: how round the unit's corners are."""
    dx, dy = np.minimum(X, 1.0 - X), np.minimum(Y, 1.0 - Y)
    ex, ey = smooth(joint_x, joint_x * (1.0 + 2.5 * soft) + 1e-4, dx), smooth(joint_y, joint_y * (1.0 + 2.5 * soft) + 1e-4, dy)
    if corner > 0.0:  # round the corners: the distance into a rounded box
        qx = np.maximum(corner - dx, 0.0) / corner
        qy = np.maximum(corner - dy, 0.0) / corner
        r = np.hypot(qx, qy)
        return np.minimum(ex * ey, smooth(1.0, 1.0 - 0.3 * (0.4 + soft), r))
    return ex * ey


def normal_of(h, strength):
    """(nx, ny) of the height field h, x to the right, y up the picture."""
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5 * N / 40.0 * strength
    dy = (np.roll(h, 1, 0) - np.roll(h, -1, 0)) * 0.5 * N / 40.0 * strength
    ln = np.sqrt(dx * dx + dy * dy + 1.0)
    return -dx / ln, -dy / ln


def cavity(h, r=6):
    """Shade for the hollows: how far a point lies under its neighbourhood's mean."""
    blur = np.real(np.fft.ifft2(np.fft.fft2(h) * np.exp(-(FX ** 2 + FY ** 2) * (r / N * np.pi) ** 2 * 2.0)))
    return np.clip(1.0 - np.maximum(blur - h, 0.0) * 1.8, 0.0, 1.0)


def make(name):
    """(detail 0-1 around 0.5 as (N, N, 3), height 0-1, roughness 0-1, normal strength)."""
    tint = np.ones(3)
    if name == "plaster":  # trowelled lime: broad soft swells, faint strokes
        swell, stroke, grain = noise(1, 2.6, hi=24), noise(2, 1.8, lo=6, hi=90, sx=0.35, sy=1.6), noise(3, 0.6, lo=40, hi=200)
        h = 0.55 * swell + 0.3 * stroke + 0.15 * grain
        d = 0.5 + 0.16 * (swell - 0.5) + 0.07 * (stroke - 0.5) + 0.03 * (grain - 0.5)
        rough, k = 0.82 + 0.1 * (grain - 0.5), 1.1
    elif name == "slab":  # a dressed stone: flat face, chipped edge, a few veins
        face = unit(0.018, 0.018, soft=0.9, corner=0.08)
        swell, pit, vein = noise(4, 2.2, hi=30), noise(5, 0.9, lo=20, hi=140), noise(6, 2.0, lo=2, hi=40)
        v = 1.0 - smooth(0.0, 0.035, np.abs(vein - 0.5))
        h = face * (0.78 + 0.16 * swell - 0.1 * smooth(0.72, 0.9, pit)) - 0.05 * v * face
        d = 0.5 + 0.13 * (swell - 0.5) - 0.07 * smooth(0.7, 0.9, pit) - 0.06 * v - 0.2 * (1.0 - face)
        rough, k = 0.72 + 0.2 * (1.0 - face) - 0.1 * (swell - 0.5), 2.4
    elif name == "cobble":  # one river cobble: a low dome in its bed of grit
        face = smooth(1.0, 0.66, (np.abs(2.0 * X - 1.0) ** 3.2 + np.abs(2.0 * Y - 1.0) ** 3.2) ** (1.0 / 3.2))
        swell, grit = noise(7, 2.4, hi=20), noise(8, 0.7, lo=30, hi=200)
        h = face ** 0.7 * (0.75 + 0.2 * swell) + (1.0 - face) * 0.1 * grit
        d = 0.5 + 0.12 * (swell - 0.5) + 0.05 * (face - 0.5) - 0.16 * (1.0 - face) + 0.05 * (grit - 0.5) * (1.0 - face)
        rough, k = 0.5 + 0.4 * (1.0 - face), 3.2
    elif name == "wood":  # one plank, the grain along x, a joint above and below
        ring = noise(9, 2.2, lo=1, hi=30, sx=0.12, sy=1.0)
        fine = noise(10, 1.0, lo=10, hi=200, sx=0.06, sy=1.0)
        lines = 0.5 + 0.5 * np.sin((Y * 5.0 + ring * 2.2) * 2.0 * np.pi)
        edge = smooth(0.0, 0.07, np.minimum(Y, 1.0 - Y))
        h = edge * (0.7 + 0.14 * lines + 0.05 * fine)
        d = 0.5 + 0.11 * (lines - 0.5) + 0.08 * (fine - 0.5) + 0.05 * (ring - 0.5) - 0.22 * (1.0 - edge)
        rough, k = 0.62 + 0.12 * (lines - 0.5), 1.0
        tint = np.array((1.03, 1.0, 0.96))
    elif name == "grass":  # mown turf seen from above: clumps and short blades
        clump, blade, blade2 = noise(11, 2.0, lo=2, hi=40), noise(12, 0.9, lo=30, hi=220, sx=0.4, sy=1.5), \
            noise(13, 0.9, lo=30, hi=220, sx=1.5, sy=0.4)
        b = np.maximum(blade, blade2)
        h = 0.5 * clump + 0.5 * b
        d = 0.5 + 0.2 * (clump - 0.5) + 0.1 * (b - 0.6)
        rough, k = np.full((N, N), 0.9), 0.7
        tint = np.array((0.97, 1.03, 0.95))
    elif name == "sand":  # wind ripples and fine grain
        warp, grain = noise(14, 2.2, hi=10), noise(15, 0.5, lo=50, hi=240)
        rip = 0.5 + 0.5 * np.sin((Y * 7.0 + X * 1.0 + warp * 1.6) * 2.0 * np.pi)
        h = 0.6 * rip + 0.4 * grain
        d = 0.5 + 0.09 * (rip - 0.5) + 0.07 * (grain - 0.5)
        rough, k = 0.88 + 0.08 * (grain - 0.5), 1.0
    elif name == "metal":  # sheet metal: brushed along x, painted smooth
        brush, wave = noise(16, 1.2, lo=4, hi=240, sx=0.03, sy=1.0), noise(17, 2.4, hi=12)
        h = 0.7 * wave + 0.3 * brush
        d = 0.5 + 0.07 * (brush - 0.5) + 0.06 * (wave - 0.5)
        rough, k = 0.38 + 0.25 * (brush - 0.5), 0.3
    elif name == "rooftile":  # one clay pantile: a barrel across x, the next row lapping over its top
        barrel = np.sin(np.clip(X, 0.0, 1.0) * np.pi) ** 0.8
        lap = smooth(0.0, 0.12, Y) * (1.0 - 0.35 * smooth(0.75, 1.0, Y))
        wear = noise(18, 2.0, hi=40)
        h = barrel * (0.55 + 0.45 * (1.0 - Y)) * lap + 0.06 * wear
        d = 0.5 + 0.12 * (wear - 0.5) + 0.1 * (barrel - 0.6) - 0.2 * (1.0 - smooth(0.0, 0.1, Y)) - 0.1 * (1.0 - barrel) ** 3
        rough, k = 0.66 + 0.12 * (wear - 0.5), 2.6
    elif name == "rock":  # a cliff face: broad planes, cracks along the beds
        ridge = noise(19, 2.0, hi=40)
        bed = noise(20, 1.8, lo=2, hi=60, sx=0.3, sy=1.4)
        fine = noise(21, 1.0, lo=30, hi=200)
        crack = 1.0 - smooth(0.0, 0.05, np.abs(noise(22, 2.2, lo=2, hi=30, sx=0.4, sy=1.0) - 0.5))
        h = 0.5 * ridge + 0.3 * bed + 0.1 * fine - 0.08 * crack
        d = 0.5 + 0.12 * (ridge - 0.5) + 0.1 * (bed - 0.5) + 0.04 * (fine - 0.5) - 0.04 * crack
        rough, k = 0.85 - 0.1 * (ridge - 0.5), 1.5
    elif name == "concrete":  # cast concrete: one bay, pores, a faint board mark
        face = unit(0.006, 0.006, soft=1.0)
        cloud, pore = noise(23, 2.4, hi=20), noise(24, 0.6, lo=40, hi=220)
        p = smooth(0.8, 0.92, pore)
        h = face * (0.8 + 0.1 * cloud - 0.25 * p)
        d = 0.5 + 0.12 * (cloud - 0.5) - 0.12 * p - 0.14 * (1.0 - face)
        rough, k = 0.8 + 0.1 * p, 1.6
    elif name == "brick":  # one brick: a soft-edged block in its mortar bed
        face = unit(0.03, 0.065, soft=0.9, corner=0.07)
        swell, pit, sandy = noise(25, 2.2, hi=24), noise(26, 0.8, lo=24, hi=160), noise(27, 0.5, lo=60, hi=240)
        h = face * (0.8 + 0.14 * swell - 0.14 * smooth(0.75, 0.92, pit)) + (1.0 - face) * (0.12 + 0.1 * sandy)
        d = 0.5 + 0.12 * (swell - 0.5) - 0.08 * smooth(0.75, 0.92, pit) + 0.05 * (sandy - 0.5)
        rough, k = 0.78 + 0.14 * (1.0 - face), 3.0
    elif name == "snow":  # wind-packed snow: soft dunes, a sparkle of crystals (low roughness specks)
        dune, crust, spark = noise(28, 3.0, hi=12), noise(29, 1.4, lo=8, hi=80), noise(30, 0.2, lo=80, hi=250)
        h = 0.75 * dune + 0.25 * crust
        d = 0.5 + 0.06 * (dune - 0.5) + 0.04 * (crust - 0.5)
        rough, k = 0.75 - 0.55 * smooth(0.9, 0.97, spark), 0.9
        tint = np.array((0.98, 1.0, 1.03))
    elif name == "cloth":  # a plain weave: threads over and under
        f = 40.0
        wx, wy = np.sin(X * f * np.pi) ** 2, np.sin(Y * f * np.pi) ** 2
        over = ((np.floor(X * f) + np.floor(Y * f)) % 2.0)
        h = np.where(over > 0.5, wx * (0.55 + 0.45 * wy), wy * (0.55 + 0.45 * wx))
        slub = noise(31, 1.6, lo=2, hi=40, sx=0.2, sy=1.0)
        h = h * (0.85 + 0.15 * slub)
        d = 0.5 + 0.16 * (h - 0.55) + 0.06 * (slub - 0.5)
        rough, k = np.full((N, N), 0.92), 1.5
    elif name == "leather":  # a pebbled hide
        cells = noise(32, 0.9, lo=8, hi=36)
        peb = smooth(0.25, 0.75, 1.0 - np.abs(2.0 * cells - 1.0))
        crease, wear = noise(33, 2.0, lo=2, hi=20), noise(34, 2.4, hi=10)
        h = 0.7 * peb + 0.3 * crease
        d = 0.5 + 0.13 * (peb - 0.6) + 0.08 * (wear - 0.5)
        rough, k = 0.55 - 0.15 * (peb - 0.5) + 0.1 * (wear - 0.5), 0.8
    elif name == "moss":  # cushions of moss: soft round clumps, a fine pile, dark where two clumps meet
        cells, big, pile = noise(39, 1.0, lo=5, hi=22), noise(40, 2.4, hi=8), noise(41, 0.4, lo=50, hi=230)
        clump = smooth(0.0, 0.4, np.abs(2.0 * cells - 1.0))  # (a crease where the noise crosses its middle)
        h = 0.62 * clump + 0.2 * big + 0.18 * pile
        d = 0.5 + 0.12 * (clump - 0.8) + 0.1 * (big - 0.5) + 0.08 * (pile - 0.5)
        rough, k = np.full((N, N), 0.96), 1.7
        tint = np.array((0.97, 1.02, 0.94))
    elif name == "water":  # still water in a light wind: crossing swells, and the bright net the sun draws
        a, b, c2 = noise(42, 2.2, lo=2, hi=14, sx=0.6, sy=1.5), noise(43, 1.8, lo=4, hi=30, sx=1.4, sy=0.7), noise(44, 1.2, lo=10, hi=70)
        h = 0.5 * a + 0.32 * b + 0.18 * c2
        net = (1.0 - np.abs(2.0 * noise(45, 1.3, lo=3, hi=16) - 1.0)) * (1.0 - np.abs(2.0 * noise(46, 1.3, lo=3, hi=16) - 1.0))
        net = smooth(0.55, 0.95, net)
        d = 0.47 + 0.1 * (h - 0.5) + 0.3 * net
        rough, k = np.full((N, N), 0.08), 1.3
    elif name == "paint":  # sprayed armour paint: the faintest orange peel, a soft mottle
        peel, mottle = noise(35, 0.9, lo=24, hi=110), noise(36, 2.4, hi=10)
        h = 0.5 * peel + 0.5 * mottle
        d = 0.5 + 0.035 * (peel - 0.5) + 0.06 * (mottle - 0.5)
        rough, k = 0.42 + 0.12 * (mottle - 0.5), 0.45
    else:  # skin and hair: fine and soft
        pore, strand = noise(37, 0.8, lo=40, hi=200), noise(38, 1.4, lo=6, hi=200, sx=1.0, sy=0.08)
        h = 0.5 * pore + 0.5 * strand
        d = 0.5 + 0.04 * (pore - 0.5) + 0.07 * (strand - 0.5)
        rough, k = 0.6 + 0.1 * (strand - 0.5), 0.6
    det = np.clip(d, 0.0, 1.0)[:, :, None] * tint[None, None, :]
    return np.clip(det, 0.0, 1.0), np.clip(h, 0.0, 1.0), np.clip(rough, 0.0, 1.0), k


def to_png(arr, path):
    a = np.ascontiguousarray((np.clip(arr, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8))
    h, w, c = a.shape
    fmt = QImage.Format.Format_RGBA8888 if c == 4 else QImage.Format.Format_RGB888
    QImage(a.tobytes(), w, h, w * c, fmt).copy().save(path)


def main():
    os.makedirs(OUT, exist_ok=True)
    thumbs = []
    for name in NAMES:
        det, h, rough, k = make(name)
        nx, ny = normal_of(h, k)
        cav = cavity(h)
        nrm = np.dstack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, rough, cav])
        to_png(det, os.path.join(OUT, name + "_a.png"))
        to_png(nrm, os.path.join(OUT, name + "_n.png"))
        # for the contact sheet: the surface lit from the upper left, two tiles each way
        lit = np.clip(0.6 + 0.9 * (nx * -0.6 + ny * 0.6), 0.0, 1.5)[:, :, None] * det * 2.0 * cav[:, :, None]
        thumbs.append(np.tile(lit[::4, ::4], (2, 2, 1)))
        print(" ", name)
    if SHEET:
        thumbs += [np.zeros_like(thumbs[0])] * (-len(thumbs) % 4)
        rows = [np.hstack(thumbs[i:i + 4]) for i in range(0, len(thumbs), 4)]
        to_png(np.vstack(rows) * 0.62, SHEET)
    print("textures:", len(NAMES))


if __name__ == "__main__":
    main()
