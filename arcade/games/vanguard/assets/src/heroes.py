"""The seven heroes, their weapons and the first-person hands, for build_assets.py (Blender's own Python).

Every hero is one smooth undersuit (a skin that bends at the waist, neck, elbows, wrists, knees and ankles) with
armour, cloth and kit laid on it as plates with thickness, round the skeleton rig.json gives. All designs are the
game's own. Axes: right, up, forward, in metres; a hero stands 1.8 tall before the game scales it.
"""
import json
import math
import os

import hires as HR
from mathutils import Vector
from kit import TEAM, Kit, mix, shade

HERE = os.path.dirname(os.path.abspath(__file__))
RIGS = json.load(open(os.path.join(HERE, "rig.json")))
Y = RIGS["y"]
SH_Y, WAIST_Y, HIP_Y, KNEE_Y, ANKLE_Y = Y["sh"], Y["waist"], Y["hip"], Y["knee"], Y["ankle"]
(HIPS, CHEST, HEAD, UARM_L, LARM_L, HAND_L, UARM_R, LARM_R, HAND_R, ULEG_L, LLEG_L, FOOT_L, ULEG_R, LLEG_R, FOOT_R,
 GUN) = range(16)
# surface kinds: the game gives each its own weave, grain and shine
PAINT, CLOTH, LEATHER, METAL, RUBBER, GLASS, SKIN, HAIR = range(8)
DARK = (34, 36, 44)
SKINS = {"flint": (226, 178, 146), "nitra": (176, 124, 92), "tonic": (240, 202, 170), "beacon": (150, 104, 80)}
PROP = {
    "tank": {"hip_w": 0.235, "hip_d": 0.15, "waist_w": 0.2, "waist_d": 0.135, "chest_w": 0.285, "chest_f": 0.19,
             "chest_b": 0.17, "neck_r": 0.075, "arm_r": 0.09, "fore_r": 0.1, "thigh_r": 0.104, "shin_r": 0.1,
             "boot": (0.115, 0.085, 0.185), "head_r": 0.122},
    "damage": {"hip_w": 0.18, "hip_d": 0.115, "waist_w": 0.142, "waist_d": 0.1, "chest_w": 0.2, "chest_f": 0.13,
               "chest_b": 0.115, "neck_r": 0.054, "arm_r": 0.062, "fore_r": 0.06, "thigh_r": 0.088, "shin_r": 0.072,
               "boot": (0.082, 0.07, 0.152), "head_r": 0.126},
    "support": {"hip_w": 0.17, "hip_d": 0.105, "waist_w": 0.124, "waist_d": 0.09, "chest_w": 0.17, "chest_f": 0.118,
                "chest_b": 0.105, "neck_r": 0.05, "arm_r": 0.055, "fore_r": 0.054, "thigh_r": 0.082, "shin_r": 0.066,
                "boot": (0.078, 0.066, 0.142), "head_r": 0.126},
}


def new_kit(hid, fine=False, hi=False):
    K = Kit(fine or hi)
    K.piv = RIGS["heroes"][hid]["piv"]
    K.parents = RIGS["parent"]
    K.reach = {int(k): v for k, v in RIGS["reach"].items()}
    K.axis = {HEAD: (0, 1, 0), CHEST: (0, 1, 0)}
    K.hi = hi
    if hi:
        K.fk = 1.3
    if hi:  # the tops of the upper arms and thighs lean on the chest and hips, so a raised limb shows no crack
        K.balls = {UARM_L: 0.55, UARM_R: 0.55, ULEG_L: 0.5, ULEG_R: 0.5}
    return K


def PL(K, S, y0, y1, a0, a1, col, **kw):
    """A plate on an upright skin between two heights."""
    u0, u1 = S.uy(y0), S.uy(y1)
    return K.plate(S, min(u0, u1), max(u0, u1), a0, a1, col, **kw)


# --- the body every hero shares -------------------------------------------------------------------------------------
def body(K, hid, P, C):
    """The undersuit: torso, neck, arms, hands, legs and boots. ``C``: colours and colour functions by region.
    Returns the surfaces by name, for the plates."""
    b = RIGS["heroes"][hid]["build"]
    sh, hip = b["sh"], b["hip"]
    ua, la = b["arm"]
    ny = b["neck"]
    S = {}
    hw, hd, ww, wd = P["hip_w"], P["hip_d"], P["waist_w"], P["waist_d"]
    cw, cf, cb, nr = P["chest_w"], P["chest_f"], P["chest_b"], P["neck_r"]
    hi = K.hi
    tm = C.get("torso_mat", CLOTH)

    def creases(mat, joints, deep=1.0):  # the near model: the suit creases at the joints (a rubber suit is ribbed)
        if not hi:
            return None
        rubber = mat in (RUBBER, PAINT)
        return HR.folds(joints, depth=(0.005 if rubber else 0.007) * deep, ring=rubber, width=0.026 if rubber else 0.032)

    K.part(CHEST, soft=True, mat=tm)
    S["torso"] = K.skin(
        [(0, 0.82, 0, hw * 0.45, hd * 0.7, hd * 0.75, 2.2), (0, 0.89, 0, hw * 0.94, hd * 0.98, hd * 1.05, 2.4),
         (0, 0.97, 0, hw, hd, hd * 1.08, 2.4), (0, 1.05, 0, (hw + ww) / 2, (hd + wd) / 2, (hd + wd) / 2, 2.4),
         (0, WAIST_Y, 0, ww, wd, wd * 0.96, 2.3),
         (0, 1.22, 0.004, ww + (cw - ww) * 0.6, wd + (cf - wd) * 0.62, wd + (cb - wd) * 0.5, 2.5),
         (0, 1.33, 0.01, cw, cf, cb, 2.7), (0, 1.42, 0.006, cw * 0.98, cf * 0.9, cb * 0.98, 2.7),
         (0, ny - 0.045, 0, cw * 0.6, cf * 0.58, cb * 0.72, 2.3), (0, ny, 0, nr * 1.2, nr * 1.15, nr * 1.2, 2.0)],
        C["torso"], n=32 if hi else 20, sub=4 if hi else 3, colf=C.get("torso_f"),
        bump=creases(tm, [(0.44, 0.0)], 0.6))
    K.part(HEAD, soft=True, mat=C.get("neck_mat", SKIN))
    S["neck"] = K.skin([(0, ny - 0.03, 0, nr * 1.1, nr * 1.05, nr * 1.1), (0, ny + 0.02, 0.004, nr, nr, nr),
                        (0, ny + 0.1, 0.01, nr * 0.95, nr, nr * 0.95)], C["neck"], n=18 if hi else 12, sub=2)
    hs = b["hand"]
    ar, fr = P["arm_r"], P["fore_r"]
    for side, ju, jl, jh, nm in ((-1, UARM_L, LARM_L, HAND_L, "l"), (1, UARM_R, LARM_R, HAND_R, "r")):
        x = side * sh
        ey = SH_Y - ua
        wy = ey - la
        K.part(jl, soft=True, mat=C.get("arm_mat", CLOTH))
        rings = [(x, SH_Y + ar * 0.95, 0, ar * 0.5, ar * 0.55, ar * 0.55), (x, SH_Y + ar * 0.35, 0, ar * 1.1, ar * 1.14, ar * 1.14),
                 (x, SH_Y - 0.07, 0, ar * 1.1, ar * 1.12, ar * 1.12), (x, (SH_Y + ey) / 2 - 0.02, 0.004, ar * 0.98, ar * 1.06, ar * 0.98),
                 (x, ey + 0.035, 0, ar * 0.84, ar * 0.86, ar * 0.9), (x, ey - 0.035, 0.004, fr * 0.92, fr * 0.94, fr * 0.96),
                 (x, ey - la * 0.34, 0.008, fr * 1.04, fr * 1.06, fr * 1.02), (x, ey - la * 0.7, 0.008, fr * 0.86, fr * 0.84, fr * 0.84),
                 (x, wy + 0.012, 0.006, fr * 0.62, fr * 0.6, fr * 0.6)]
        am = C.get("arm_mat", CLOTH)
        S["arm_" + nm] = K.skin(rings, C["arm"], n=18 if hi else 12, sub=5 if hi else 3, split=[(4.5 / 8, ju)],
                                colf=C.get("arm_f"), bump=creases(am, [(0.5625, 0.0), (0.8, 0.0)]))
        g = C["glove"]
        K.part(jh, mat=C.get("glove_mat", LEATHER))
        if hi:  # a gloved hand with its fingers, closed as if on a grip
            armour = C.get("glove_mat", LEATHER) == METAL
            HR.hand(K, (x, wy, 0.0), (0, -1, 0), (side, 0, 0), side, hs, g, plate=shade(g, 1.12) if armour else None,
                    knuckles=shade(g, 0.8) if armour else None, cuff=fr * 0.64 + 0.004, n=10)
            continue
        # the hand: a palm, a block of four fingers curled a little, a thumb
        K.blob((x, wy - 0.05 * hs, 0.006), (0.024 * hs, 0.05 * hs, 0.043 * hs), g, p=3.0, k=4)
        K.blob((x, wy - 0.108 * hs, 0.016 * hs), (0.022 * hs, 0.036 * hs, 0.041 * hs), shade(g, 0.94), p=3.4, k=4,
               colf=lambda bx, by, bz, g=g: shade(g, 0.55) if (abs(abs(bz * 2.0) % 1.0 - 0.5) > 0.44 and by < 0.5)
               else shade(g, 0.94))
        K.blob((x - side * 0.012 * hs, wy - 0.065 * hs, 0.05 * hs), (0.016 * hs, 0.036 * hs, 0.018 * hs), g, p=2.6, k=3,
               rot=(0.5, 0, 0))
    for side, ju, jl, jh, nm in ((-1, UARM_L, LARM_L, HAND_L, "l"), (1, UARM_R, LARM_R, HAND_R, "r")):
        if C.get("cuff"):
            K.part(jl, mat=C.get("cuff_mat", LEATHER))
            K.plate(S["arm_" + nm], 0.86, 0.985, 0, 359.9, C["cuff"], lift=0.002, thick=0.008 * hs, res=(2, 14),
                    corner=0.0, gloss=0.4)
    tr, sr = P["thigh_r"], P["shin_r"]
    bw, bh, bl = P["boot"]
    for side, ju, jl, jf, nm in ((-1, ULEG_L, LLEG_L, FOOT_L, "l"), (1, ULEG_R, LLEG_R, FOOT_R, "r")):
        x = side * hip
        K.part(jl, soft=True, mat=C.get("leg_mat", CLOTH))
        rings = [(x * 0.9, 1.0, 0, tr * 0.9, tr, tr * 1.05), (x, 0.92, 0, tr * 1.1, tr * 1.16, tr * 1.24),
                 (x, 0.78, 0.008, tr * 1.04, tr * 1.1, tr * 1.08), (x, 0.63, 0.01, tr * 0.87, tr * 0.9, tr * 0.88),
                 (x, KNEE_Y + 0.035, 0.012, tr * 0.77, tr * 0.86, tr * 0.76), (x, KNEE_Y - 0.04, 0.008, sr * 0.98, sr * 1.02, sr * 1.02),
                 (x, 0.4, 0.0, sr * 1.02, sr * 0.9, sr * 1.2), (x, 0.26, 0, sr * 0.8, sr * 0.78, sr * 0.88),
                 (x, 0.11, 0, sr * 0.7, sr * 0.7, sr * 0.74)]
        lm = C.get("leg_mat", CLOTH)
        S["leg_" + nm] = K.skin(rings, C["leg"], n=18 if hi else 12, sub=5 if hi else 3, split=[(4.5 / 8, ju)],
                                colf=C.get("leg_f"), bump=creases(lm, [(0.5625, 180.0), (0.12, 0.0)]))
        bc = C["boot"]
        toe, sole = C.get("toe", bc), C.get("sole", DARK)
        K.part(jf, mat=C.get("boot_mat", LEATHER))

        def bshape(bx, by, bz):  # a boot: flat underneath, the toe lower than the ankle, the heel tucked
            if bz > 0.0 and by > -0.2:
                by = -0.2 + (by + 0.2) * (1.0 - 0.5 * min(bz * 1.2, 1.0) ** 1.5)
            if by < -0.82:
                by = -0.82
            return bx * (1.0 + 0.1 * max(bz, 0.0)), by, bz * (1.12 if bz > 0 else 0.86)

        K.blob((x, bh * 0.86, 0.05), (bw, bh, bl), bc, p=3.0, k=6, deform=bshape, gloss=0.4,
               colf=lambda ax, ay, az, bc=bc, toe=toe, sole=sole: sole if ay < -0.62 else (toe if az > 0.55 else bc))
        K.skin([(x, 0.25, 0.0, sr * 0.98, sr * 0.96, sr * 1.04), (x, 0.17, 0.004, sr * 1.04, sr * 1.06, sr * 1.08),
                (x, 0.1, 0.01, bw * 0.9, bw * 0.95, bw * 0.95)], bc, n=18 if hi else 12, sub=2, gloss=0.4, caps=(True, False))
        if hi:  # a strap over the instep with its buckle, and a welt where the upper meets the sole
            K.m(LEATHER).tube([(x - bw * 1.02, 0.115, 0.1), (x, 0.16, 0.12), (x + bw * 1.02, 0.115, 0.1)],
                              [(0.016, 0.005)] * 3, shade(bc, 0.7), n=6, power=4.0, side=(0, 0, 1))
            HR.buckle(K, (x + side * bw * 0.55, 0.145, 0.125), 0.026, 0.024, (200, 196, 186), face=(side * 0.5, 0.4, 0.8))
            K.part(jf, mat=RUBBER)
            K.tube([(x, 0.035, -bl * 0.62), (x, 0.035, bl * 1.05)], [(bw * 1.03, 0.012), (bw * 0.9, 0.012)], sole,
                   n=16, power=3.0, caps=(True, True))
    return S


def face(K, c, r, skin, brow=(60, 44, 36), eyes=True, mouth=True, iris=(70, 52, 40)):
    """A bare head: skull with a jaw and chin, nose, ears, and when ``eyes`` the eyes under their brows.
    Returns the head's surface (hair and visors are plates on it)."""
    if K.hi:
        return HR.face(K, c, r, skin, brow=brow, eyes=eyes, mouth=mouth, iris=iris)
    K.part(HEAD, mat=SKIN)

    def jaw(x, y, z):
        if y < 0.0:
            q = min(-y, 1.0)
            x *= 1.0 - 0.3 * q ** 1.5
            z = z * (1.0 - 0.3 * q) + (0.12 * q if z > 0 else 0.0)
        elif z < 0.0:
            z *= 1.07
        if z > 0.55 and y > -0.45:
            z = 0.55 + (z - 0.55) * 0.82  # the face is flatter than the back of the head
        return x, y, z

    H = K.blob(c, (r * 0.93, r * 1.12, r * 1.03), skin, p=2.35, k=8, deform=jaw, gloss=0.15)
    x, y, z = c
    K.blob((x, y - r * 0.12, z + r * 0.93), (r * 0.12, r * 0.2, r * 0.17), shade(skin, 0.95), p=2.4, k=3, gloss=0.15)
    for sx in (-1, 1):
        K.blob((x + sx * r * 0.9, y - r * 0.02, z - r * 0.06), (r * 0.1, r * 0.2, r * 0.14), shade(skin, 0.9), p=2.4, k=3)
        if eyes:
            K.m(GLASS).blob((x + sx * r * 0.37, y + r * 0.1, z + r * 0.83), (r * 0.15, r * 0.1, r * 0.06), (250, 250, 250),
                            p=2.6, k=3, gloss=0.8,
                            colf=lambda ax, ay, az: (36, 30, 34) if (az > 0.4 and abs(ax) < 0.55) else (250, 250, 250))
            K.m(HAIR).plate(H, 0.585, 0.615, sx * 9, sx * 36, brow, lift=0.0, thick=0.008, res=(2, 4), corner=3.0,
                            shape=lambda s, t, sx=sx: (s + 0.5 * t * (1 if sx > 0 else -1), t))
            K.m(SKIN)
    if mouth:
        K.plate(H, 0.318, 0.33, -13, 13, shade(skin, 0.6), lift=0.0, thick=0.0015, res=(1, 4), corner=3.0)
    return H


def hair_cap(K, c, r, col, front=0.42, back=-0.55, grow=1.08, fringe=0.0, lk=None, lk_size=1.0, lk_back=False):
    """Hair as one shape over the skull: it ends higher on the forehead than at the nape. ``lk``: on the near model,
    rows of locks over it for volume (see hires.locks)."""
    if K.hi:  # the near model: the hair as a thick shell with a clean hairline, locks over it for volume
        K.part(HEAD, mat=HAIR)
        Hc = K.blob((c[0], c[1] + r * 0.02, c[2] - r * 0.02), (r * 0.93 * grow, r * 1.12 * grow, r * 1.06 * grow), col,
                    p=2.3, emit=False)

        def edge(a):  # the u of the hairline at angle a
            y0 = back + (front - back) * (math.cos(math.radians(a)) * 0.5 + 0.5) ** 1.5
            return 0.5 + math.degrees(math.asin(max(min(y0, 1.0), -1.0))) / 180.0

        lo = min(edge(a) for a in range(0, 360, 5))

        def hairline(s_, t_):
            e = (edge(t_ * 180.0) - lo) / (0.995 - lo) * 2.0 - 1.0
            return e + (s_ + 1.0) / 2.0 * (1.0 - e), t_

        K.plate(Hc, lo, 0.995, -180.0, 180.0, col, lift=-0.004, thick=0.016 * grow, res=(10, 26), corner=0.0,
                shape=hairline, gloss=0.35, trim=shade(col, 0.82))
        if lk:
            HR.locks(K, Hc, col, rows=lk, size=lk_size * r / 0.125, back=lk_back, lift=0.012,
                     ok=lambda u, a: u > edge(a) + 0.07)
        return Hc
    K.part(HEAD, mat=HAIR)

    def cut(x, y, z):
        y0 = back + (front - back) * (z * 0.5 + 0.5) ** 1.5 - fringe * max(0.0, 1.0 - abs(x) * 2.2) * max(z, 0.0)
        if y < y0:
            return x * 0.85, y0 + (y - y0) * 0.1, z * 0.85
        return x, y, z

    return K.blob((c[0], c[1] + r * 0.02, c[2] - r * 0.02), (r * 0.93 * grow, r * 1.12 * grow, r * 1.06 * grow), col,
                  p=2.3, k=8, deform=cut, gloss=0.35, colf=(lambda bx, by, bz: shade(col, 0.86 + 0.14 * max(by, 0.0)))
                  if K.hi else None)


def strap(K, pts, w, col, t=0.008, n=4):
    """A flat strap along ``pts``."""
    K.tube(pts, [(w, t)] * len(pts), col, n=n, power=4.0)


# --- weapons: the trigger hand's grip at ``o``, pointing forward, the muzzle ``mz`` ahead ------------------------------
def gun(K, hid, o, joint=GUN):
    b = RIGS["heroes"][hid]["build"]
    mz = b["muzzle"]
    fx, fy, fz = b["fore"]
    x, y, z = o

    def P(r, u, f):
        return (x + r, y + u, z + f)

    def grip(col, at=(0, -0.055, -0.005), size=(0.021, 0.055, 0.03), lean=-0.22):
        K.m(RUBBER).blob(P(*at), size, col, p=3.6, k=3, rot=(lean, 0, 0))

    def stripes(a, c, n=3.0):
        return lambda bx, by, bz: c if int((bz * 0.5 + 0.5) * n * 2) % 2 else a

    K.part(joint, mat=PAINT)
    if hid == "dozer":  # rivet driver: a site tool turned into a gun, carried low by its top handle
        ye, st, dk, og = (244, 186, 44), (62, 64, 74), (38, 40, 48), (255, 150, 40)
        K.blob(P(0, 0.035, 0.2), (0.075, 0.1, 0.2), ye, p=5.0, k=6, gloss=0.45,
               colf=lambda bx, by, bz: dk if by < -0.55 else (dk if (0.2 < bz < 0.32 or -0.5 < bz < -0.38) else ye))
        K.m(METAL).tube([P(0, 0.03, 0.38), P(0, 0.03, mz - 0.12), P(0, 0.03, mz - 0.1), P(0, 0.03, mz)],
                        [0.05, 0.05, 0.068, 0.068], st, n=14, gloss=0.7)
        K.tube([P(0, 0.03, mz - 0.03), P(0, 0.03, mz + 0.004)], [0.045, 0.045], og, n=14, emis=1.8)
        K.tube([P(0, 0.03, 0.44), P(0, 0.03, 0.5)], [0.057, 0.057], ye, n=14, gloss=0.5)
        K.tube([P(0.095, 0.02, 0.06), P(0.095, 0.02, 0.26)], [0.062, 0.062], st, n=14, gloss=0.7)  # the rivet drum
        K.tube([P(0.095, 0.02, 0.11), P(0.095, 0.02, 0.21)], [0.066, 0.066], og, n=14, emis=1.0)
        K.m(RUBBER).tube([P(fx, fy + 0.035, 0.14), P(fx, fy + 0.035, fz + 0.12)], [0.017, 0.017], dk, n=8)  # top handle
        for f in (0.15, fz + 0.11):
            K.tube([P(fx, fy + 0.035, f), P(fx * 0.3, 0.1, f)], [0.014, 0.016], st, n=6)
        grip(dk, size=(0.024, 0.06, 0.034))
        K.m(PAINT).blob(P(0, 0.02, -0.03), (0.05, 0.075, 0.05), dk, p=4.0, k=3)
    elif hid == "caldera":  # slag thrower: twin tanks under a wide bell
        ir, cu, dk, gl = (72, 70, 82), (196, 112, 58), (40, 40, 48), (255, 120, 30)
        K.m(METAL).blob(P(0, 0.03, 0.14), (0.06, 0.07, 0.2), ir, p=4.5, k=5, gloss=0.6)
        for sx in (-1, 1):
            K.skin([P(sx * 0.045, -0.075, 0.03 + i * 0.07) + (0.04, r, r) for i, r in
                    enumerate((0.012, 0.04, 0.043, 0.043, 0.04, 0.012))], cu, n=10, sub=2, gloss=0.8, front=(0, 1, 0))
        K.tube([P(0, 0.03, 0.33), P(0, 0.03, 0.5), P(0, 0.03, mz - 0.05), P(0, 0.03, mz)], [0.042, 0.04, 0.08, 0.092], cu,
               n=14, gloss=0.8)
        K.tube([P(0, 0.03, mz - 0.03), P(0, 0.03, mz + 0.006)], [0.062, 0.072], gl, n=14, emis=2.2)
        for f in (0.36, 0.43):
            K.tube([P(0, 0.03, f), P(0, 0.03, f + 0.03)], [0.05, 0.05], gl, n=12, emis=1.3)
        K.m(RUBBER).tube([P(fx, fy + 0.04, 0.12), P(fx, fy + 0.04, fz + 0.1)], [0.016, 0.016], dk, n=8)
        for f in (0.13, fz + 0.09):
            K.tube([P(fx, fy + 0.04, f), P(fx * 0.3, 0.08, f)], [0.013, 0.015], ir, n=6)
        grip(dk, size=(0.024, 0.06, 0.034))
        K.tube([P(0.05, -0.06, 0.0), P(0.1, -0.08, -0.12), P(0.08, 0.0, -0.22)], [0.017] * 3, dk, n=6)
    elif hid == "flint":  # transit rifle: long, slim, a brass scope
        tl, tn, dk, gl, wd = (36, 150, 150), (214, 180, 120), (44, 60, 72), (140, 255, 220), (150, 104, 70)
        K.m(LEATHER).skin([P(0, -0.075, -0.33) + (0.018, 0.045, 0.045, 3.0), P(0, -0.07, -0.3) + (0.022, 0.052, 0.052, 3.0),
                           P(0, -0.04, -0.14) + (0.022, 0.04, 0.04, 3.0), P(0, -0.005, -0.03) + (0.024, 0.032, 0.036, 3.0)],
                          wd, n=10, sub=3, front=(0, 1, 0))
        K.m(PAINT).blob(P(0, 0.012, 0.12), (0.03, 0.045, 0.17), tl, p=5.0, k=5, gloss=0.5,
                        colf=lambda bx, by, bz: dk if by < -0.5 else tl)
        K.m(METAL).tube([P(0, 0.02, 0.28), P(0, 0.02, mz - 0.08), P(0, 0.02, mz - 0.07), P(0, 0.02, mz)],
                        [0.017, 0.015, 0.025, 0.023], dk, n=10, gloss=0.8)
        K.m(LEATHER).blob(P(0, -0.012, fz), (0.026, 0.028, 0.13), wd, p=4.0, k=4)
        K.m(METAL).tube([P(0, 0.085, 0.0), P(0, 0.085, 0.05), P(0, 0.085, 0.25), P(0, 0.085, 0.31)],
                        [0.03, 0.022, 0.022, 0.032], tn, n=12, gloss=0.85)
        K.m(GLASS).tube([P(0, 0.085, 0.308), P(0, 0.085, 0.314)], [0.027, 0.027], gl, n=12, emis=2.0)
        K.tube([P(0, 0.085, -0.004), P(0, 0.085, 0.002)], [0.025, 0.025], gl, n=12, emis=1.2)
        for f in (0.07, 0.23):
            K.m(METAL).box(P(0, 0.057, f), (0.022, 0.03, 0.026), dk, bevel=0.006)
        grip(dk)
        K.m(PAINT).box(P(0, -0.05, 0.11), (0.022, 0.07, 0.05), tn, bevel=0.01)
    elif hid == "wren":  # stitch gun: a courier's compact machine pistol
        mg, wh, dk, gl = (232, 72, 150), (244, 244, 250), (60, 50, 80), (90, 240, 255)
        K.blob(P(0, 0.02, 0.1), (0.03, 0.05, 0.15), wh, p=5.0, k=5, gloss=0.6,
               colf=lambda bx, by, bz: mg if by > 0.45 else ({"col": gl, "emis": 1.8} if (abs(by) < 0.12 and abs(bz) < 0.7
                                                                                      and abs(bx) > 0.5) else wh))
        K.m(METAL).tube([P(0, 0.025, 0.24), P(0, 0.025, mz)], [0.02, 0.022], dk, n=10, gloss=0.8)
        K.tube([P(0, 0.025, mz - 0.008), P(0, 0.025, mz + 0.004)], [0.013, 0.013], gl, n=10, emis=2.0)
        grip(dk)
        K.m(PAINT).blob(P(0, -0.07, 0.11), (0.017, 0.085, 0.026), mg, p=4.0, k=3, rot=(0.1, 0, 0))
        K.box(P(0, 0.085, 0.0), (0.018, 0.03, 0.05), dk, bevel=0.008)
    elif hid == "nitra":  # charge launcher: a drum and a fat barrel
        gr, og, dk, gl = (96, 172, 74), (240, 150, 50), (58, 66, 58), (255, 210, 60)
        K.tube([P(0, 0.03, 0.02), P(0, 0.03, 0.2)], [0.08, 0.08], gr, n=16, gloss=0.5)
        K.tube([P(0, 0.03, 0.0), P(0, 0.03, 0.02)], [0.07, 0.08], dk, n=16)
        for q in range(6):
            a = q * math.pi / 3
            K.tube([P(math.cos(a) * 0.05, 0.03 + math.sin(a) * 0.05, 0.19), P(math.cos(a) * 0.05, 0.03 + math.sin(a) * 0.05, 0.206)],
                   [0.019, 0.019], gl if q % 2 else dk, n=8, emis=1.3 if q % 2 else 0.0)
        K.m(METAL).tube([P(0, 0.03, 0.2), P(0, 0.03, mz - 0.06), P(0, 0.03, mz - 0.05), P(0, 0.03, mz)],
                        [0.048, 0.048, 0.062, 0.062], dk, n=14, gloss=0.7)
        K.m(PAINT).tube([P(0, 0.03, 0.3), P(0, 0.03, 0.37)], [0.054, 0.054], og, n=14)
        K.m(LEATHER).skin([P(0, -0.02, -0.3) + (0.02, 0.045, 0.045, 3.0), P(0, -0.012, -0.26) + (0.024, 0.05, 0.05, 3.0),
                           P(0, 0.01, -0.03) + (0.028, 0.035, 0.04, 3.0)], dk, n=10, sub=3, front=(0, 1, 0))
        grip(dk)
        grip(og, at=(fx, fy - 0.01, fz), size=(0.02, 0.05, 0.024), lean=0.0)
        K.m(PAINT).box(P(0, 0.115, 0.1), (0.02, 0.04, 0.1), og, bevel=0.008)
    elif hid == "tonic":  # mist sprayer: its flask on top glows
        mt, wh, pu, gl = (118, 222, 190), (250, 250, 244), (150, 104, 230), (150, 255, 210)
        K.blob(P(0, 0.015, 0.1), (0.03, 0.042, 0.16), wh, p=5.0, k=5, gloss=0.6,
               colf=lambda bx, by, bz: mt if by < -0.45 else wh)
        K.tube([P(0, 0.02, 0.24), P(0, 0.02, mz - 0.11), P(0, 0.02, mz - 0.02), P(0, 0.02, mz)], [0.021, 0.019, 0.045, 0.05],
               mt, n=12, gloss=0.7)
        K.tube([P(0, 0.02, mz - 0.012), P(0, 0.02, mz + 0.004)], [0.034, 0.038], gl, n=12, emis=1.8)
        K.m(GLASS).blob(P(0, 0.115, 0.07), (0.058, 0.066, 0.058), gl, p=2.2, k=5, emis=1.2, gloss=0.9)
        K.m(PAINT).tube([P(0, 0.05, 0.07), P(0, 0.075, 0.07)], [0.028, 0.03], pu, n=10)
        K.tube([P(0, 0.175, 0.07), P(0, 0.2, 0.07)], [0.024, 0.016], pu, n=10)
        grip(pu)
        K.m(PAINT).blob(P(fx, fy, fz), (0.022, 0.022, 0.07), pu, p=4.0, k=3)
        K.tube([P(0.03, 0.0, -0.05), P(0.08, -0.06, -0.16), P(0.05, -0.02, -0.26)], [0.013] * 3, mt, n=6)
    else:  # beacon: lumen carbine, a lamp for a muzzle
        nv, gd, wh, gl = (52, 76, 170), (242, 202, 92), (240, 240, 246), (255, 240, 170)
        K.skin([P(0, -0.065, -0.3) + (0.018, 0.045, 0.045, 3.0), P(0, -0.058, -0.27) + (0.022, 0.05, 0.05, 3.0),
                P(0, -0.03, -0.11) + (0.022, 0.038, 0.038, 3.0), P(0, 0.0, -0.02) + (0.024, 0.032, 0.034, 3.0)], nv, n=10,
               sub=3, front=(0, 1, 0))
        K.blob(P(0, 0.014, 0.12), (0.03, 0.045, 0.16), nv, p=5.0, k=5, gloss=0.5,
               colf=lambda bx, by, bz: {"col": gd, "gloss": 0.9} if by > 0.55 else nv)
        K.m(METAL).tube([P(0, 0.02, 0.26), P(0, 0.02, mz - 0.17), P(0, 0.02, mz - 0.04), P(0, 0.02, mz)],
                        [0.021, 0.021, 0.062, 0.07], wh, n=14, gloss=0.7)
        K.m(GLASS).tube([P(0, 0.02, mz - 0.02), P(0, 0.02, mz + 0.005)], [0.05, 0.056], gl, n=14, emis=2.2)
        for f in (0.3, 0.42):
            K.m(METAL).tube([P(0, 0.02, f), P(0, 0.02, f + 0.022)], [0.027, 0.027], gd, n=10, gloss=0.9)
        grip(wh)
        K.m(PAINT).blob(P(fx, fy, fz), (0.024, 0.024, 0.08), wh, p=4.0, k=3)
        K.box(P(0, 0.075, 0.02), (0.014, 0.03, 0.016), gd, bevel=0.004)
    if K.hi:
        HR.gun_detail(K, hid, P, (40, 42, 50))


# --- the seven heroes -----------------------------------------------------------------------------------------------
def hero(hid, fine=False, hi=False):
    """A hero; ``hi``: the near model (finer forms, hands with fingers, modelled faces, kit; hires.py)."""
    R = RIGS["heroes"][hid]
    b = R["build"]
    P = PROP[R["role"]]
    sh, hip, ny = b["sh"], b["hip"], b["neck"]
    ua, la = b["arm"]
    hr = P["head_r"]
    hc = (0.0, ny + 0.165, 0.012)  # the head's middle
    K = new_kit(hid, fine, hi)
    if hid == "dozer":  # the Foreman: a walking site machine in hi-vis yellow
        ye, st, dk, og, vs = (244, 186, 44), (66, 70, 82), (40, 42, 52), (255, 150, 40), (120, 220, 255)
        S = body(K, hid, P, {"torso": dk, "neck": dk, "neck_mat": RUBBER, "torso_mat": RUBBER, "arm": dk, "arm_mat": RUBBER,
                             "glove": st, "glove_mat": METAL, "leg": dk, "leg_mat": RUBBER, "boot": st, "boot_mat": METAL,
                             "toe": ye, "cuff": og, "cuff_mat": PAINT})
        T = S["torso"]
        K.part(CHEST, mat=PAINT)
        PL(K, T, 1.2, 1.49, -74, 74, ye, thick=0.032, res=(6, 10), trim=st, gloss=0.5)  # breastplate
        PL(K, T, 1.2, 1.5, 106, 254, st, thick=0.026, res=(6, 10), gloss=0.5)
        K.m(GLASS).blob((0, 1.37, 0.225), (0.05, 0.05, 0.02), og, p=2.4, k=4, emis=2.0)  # the chest lamp
        K.m(METAL).blob((0, 1.37, 0.218), (0.066, 0.066, 0.016), st, p=2.4, k=4, gloss=0.7)
        K.m(PAINT)
        for i in (-1, 0, 1):
            K.box((i * 0.085, 1.245, 0.2), (0.05, 0.03, 0.02), dk, bevel=0.005, rot=(0, 0.6, 0))
        K.skin([(0, 1.45, 0.0, 0.15, 0.13, 0.14, 2.6), (0, 1.52, 0.0, 0.14, 0.125, 0.13, 2.6),
                (0, 1.585, -0.005, 0.125, 0.105, 0.125, 2.6)], st, n=16, sub=2, gloss=0.6, caps=(False, False),
               colf=lambda u, a: ye if u > 0.72 else st)  # the gorget round the sunken head
        K.blob((0, 1.3, -0.24), (0.2, 0.2, 0.1), st, p=5.0, k=6, gloss=0.5,
               colf=lambda bx, by, bz: TEAM if (abs(bx) > 0.5 and abs(by) < 0.45 and bz < -0.3) else
               (dk if abs(by) < 0.08 else st))  # the engine pack
        for sx in (-1, 1):
            K.m(METAL).tube([(sx * 0.11, 1.44, -0.29), (sx * 0.11, 1.74, -0.31), (sx * 0.11, 1.79, -0.33)],
                            [0.04, 0.04, 0.05], dk, n=10, gloss=0.7)
            K.tube([(sx * 0.11, 1.785, -0.328), (sx * 0.11, 1.795, -0.332)], [0.032, 0.032], og, n=10, emis=1.5)
            K.m(PAINT).blob((sx * (sh + 0.035), 1.5, 0.0), (0.17, 0.115, 0.17), ye, p=3.0, k=6, gloss=0.5,
                            colf=lambda bx, by, bz: st if by < -0.35 else (dk if (abs(bz) < 0.1 and by > 0.2) else ye))
        K.part(HIPS, mat=METAL)
        PL(K, T, 0.99, 1.1, -52, 52, st, thick=0.02, res=(3, 8), gloss=0.6)
        PL(K, T, 0.99, 1.1, 128, 232, st, thick=0.02, res=(3, 8), gloss=0.6)
        K.m(PAINT)
        PL(K, T, 0.84, 0.99, -30, 30, ye, thick=0.024, res=(4, 5), trim=st)  # codpiece and tassets
        for sx in (-1, 1):
            PL(K, T, 0.82, 1.02, sx * 90 - 36, sx * 90 + 36, ye, lift=0.012, thick=0.026, res=(4, 6), trim=st)
        K.skin([(0, 1.085, 0, 0.215, 0.15, 0.145, 2.4), (0, 1.13, 0, 0.21, 0.146, 0.14, 2.4)], dk, n=20, sub=2,
               caps=(False, False))
        K.box((0, 1.108, 0.15), (0.075, 0.06, 0.03), og, bevel=0.012, gloss=0.7)
        for side, nm, ju, jl, jh in ((-1, "l", UARM_L, LARM_L, HAND_L), (1, "r", UARM_R, LARM_R, HAND_R)):
            A = S["arm_" + nm]
            K.part(ju, mat=METAL)
            K.plate(A, 0.2, 0.42, side * 90 - 80, side * 90 + 80, st, thick=0.016, res=(4, 8), gloss=0.6)
            K.part(jl, mat=PAINT)
            for a0 in (-95, 85):
                K.plate(A, 0.6, 0.9, a0, a0 + 190, ye, lift=0.004, thick=0.03, res=(5, 8), trim=st, corner=7.0)
            K.plate(A, 0.9, 0.96, 0, 359.9, og, lift=0.01, thick=0.014, res=(2, 14), corner=0.0, emis=1.2)
            K.part(jh, mat=METAL)
            wy = SH_Y - ua - la
            K.blob((side * sh + side * 0.02, wy - 0.085, 0.01), (0.026, 0.06, 0.07), ye, p=3.6, k=4, gloss=0.5)
        for side, nm, ju, jl in ((-1, "l", ULEG_L, LLEG_L), (1, "r", ULEG_R, LLEG_R)):
            L = S["leg_" + nm]
            K.part(ju, mat=PAINT)
            PL(K, L, 0.9, 0.62, -66, 66, ye, thick=0.022, res=(5, 7), trim=st)
            K.part(jl, mat=METAL)
            PL(K, L, 0.47, 0.2, -95, 95, st, thick=0.022, res=(5, 8), gloss=0.6)
            PL(K, L, 0.47, 0.22, 100, 260, dk, thick=0.012, res=(4, 6))
            K.m(PAINT).blob((side * hip, KNEE_Y - 0.005, 0.105), (0.075, 0.07, 0.04), ye, p=3.0, k=4, gloss=0.5,
                            colf=lambda bx, by, bz: st if abs(by) < 0.12 else ye)
        # the head: sunk in the gorget; a hard-hat helmet with a wide visor, a brim ridge and a jaw guard
        K.part(HEAD, mat=PAINT)
        Hd = K.blob((hc[0], hc[1] + 0.008, hc[2]), (hr * 1.08, hr * 1.16, hr * 1.14), ye, p=2.5, k=9, gloss=0.65,
                    colf=lambda bx, by, bz: shade(ye, 0.76) if (abs(bx) < 0.12 and by > 0.3) else (dk if by < -0.6 else ye))
        K.m(GLASS).plate(Hd, 0.4, 0.6, -64, 64, vs, lift=0.002, thick=0.014, res=(4, 10), trim=st, emis=1.0, gloss=0.95,
                         corner=4.0)
        K.m(PAINT).plate(Hd, 0.615, 0.67, -110, 110, ye, lift=0.004, thick=0.03, res=(2, 14), corner=3.0, trim=shade(ye, 0.8))
        K.m(METAL).blob((0, hc[1] - hr * 0.66, hc[2] + hr * 0.42), (hr * 0.7, hr * 0.42, hr * 0.74), st, p=3.6, k=6,
                        gloss=0.6, colf=lambda bx, by, bz: dk if (bz > 0.5 and abs(by * 3.0 % 1.0 - 0.5) < 0.2
                                                                  and abs(bx) < 0.6) else st)
        K.m(PAINT).box((0, hc[1] + hr * 0.86, hc[2] + hr * 0.92), (0.06, 0.05, 0.04), dk, bevel=0.014, rot=(-0.5, 0, 0))
        K.m(GLASS).blob((0, hc[1] + hr * 0.9, hc[2] + hr * 1.08), (0.022, 0.022, 0.01), (255, 250, 210), p=2.4, k=3,
                        emis=2.4, rot=(-0.5, 0, 0))
    elif hid == "caldera":  # the Smelter: furnace armour, a glowing grille, a welder's helm
        ir, cu, dk, gl = (76, 74, 88), (200, 116, 60), (40, 40, 48), (255, 120, 30)
        S = body(K, hid, P, {"torso": dk, "neck": dk, "neck_mat": RUBBER, "torso_mat": LEATHER, "arm": dk, "arm_mat": LEATHER,
                             "glove": cu, "glove_mat": METAL, "leg": dk, "leg_mat": LEATHER, "boot": ir, "boot_mat": METAL,
                             "toe": cu, "cuff": gl, "cuff_mat": PAINT})
        T = S["torso"]
        K.part(CHEST, mat=METAL)
        PL(K, T, 1.18, 1.49, -78, 78, ir, thick=0.034, res=(6, 10), trim=cu, gloss=0.6)
        PL(K, T, 1.2, 1.5, 104, 256, ir, thick=0.026, res=(6, 10), gloss=0.6)
        K.blob((0, 1.33, 0.2), (0.125, 0.105, 0.03), dk, p=5.0, k=4)  # the furnace door
        for i in range(4):
            K.m(GLASS).box((0, 1.265 + i * 0.045, 0.226), (0.19, 0.022, 0.02), gl, bevel=0.007, emis=2.1)
        K.m(METAL).skin([(0, 1.45, 0.0, 0.15, 0.13, 0.14, 2.6), (0, 1.53, 0.0, 0.135, 0.12, 0.13, 2.6),
                         (0, 1.585, -0.005, 0.12, 0.1, 0.122, 2.6)], ir, n=16, sub=2, gloss=0.6, caps=(False, False),
                        colf=lambda u, a: cu if u > 0.72 else ir)
        # the fuel tank on the back, banded, and its hose
        K.skin([(0, 1.0 + i * 0.1, -0.26, r, r, r) for i, r in enumerate((0.03, 0.115, 0.13, 0.13, 0.13, 0.115, 0.03))],
               cu, n=14, sub=3, gloss=0.85,
               colf=lambda u, a: ir if (0.3 < u < 0.36 or 0.64 < u < 0.7) else (TEAM if (0.42 < u < 0.58 and 150 < a < 210) else cu))
        K.m(RUBBER).tube([(0.09, 1.58, -0.25), (0.2, 1.6, -0.12), (0.3, 1.5, 0.02)], [0.026] * 3, dk, n=8)
        K.m(METAL)
        Pr = K.blob((sh + 0.04, 1.5, 0.0), (0.19, 0.12, 0.19), cu, p=3.0, k=6, gloss=0.8,
                    colf=lambda bx, by, bz: ir if by < -0.4 else cu)
        K.plate(Pr, 0.62, 0.95, 20, 160, cu, lift=0.004, thick=0.028, res=(4, 8), trim=ir, gloss=0.8)
        K.blob((-(sh + 0.03), 1.49, 0.0), (0.145, 0.1, 0.15), ir, p=3.0, k=6, gloss=0.6,
               colf=lambda bx, by, bz: cu if by < -0.4 else ir)
        K.part(HIPS, mat=METAL)
        PL(K, T, 0.99, 1.1, -54, 54, ir, thick=0.02, res=(3, 8), gloss=0.6)
        PL(K, T, 0.99, 1.1, 126, 234, ir, thick=0.02, res=(3, 8), gloss=0.6)
        K.skin([(0, 1.085, 0, 0.215, 0.15, 0.145, 2.4), (0, 1.13, 0, 0.21, 0.146, 0.14, 2.4)], cu, n=20, sub=2,
               caps=(False, False), gloss=0.8)
        K.m(GLASS).box((0, 1.108, 0.15), (0.07, 0.055, 0.03), gl, bevel=0.012, emis=1.2)
        Ap = K.m(LEATHER).skin([(0, 1.06, 0, 0.225, 0.16, 0.16, 2.6), (0, 0.9, 0, 0.26, 0.2, 0.2, 2.6), (0, 0.66, 0, 0.3, 0.25, 0.24, 2.6)],
                               dk, emit=False)
        K.plate(Ap, 0.05, 1.0, -34, 34, (120, 80, 56), thick=0.014, res=(6, 6), trim=cu, solid=True,
                shape=lambda s, t: (s, t * (1.0 - 0.12 * (s + 1))))  # the apron
        for a0 in (60, 190):
            K.plate(Ap, 0.05, 0.8, a0, a0 + 110, (120, 80, 56), thick=0.014, res=(5, 7), trim=cu, solid=True)
        for side, nm, ju, jl, jh in ((-1, "l", UARM_L, LARM_L, HAND_L), (1, "r", UARM_R, LARM_R, HAND_R)):
            A = S["arm_" + nm]
            K.part(ju, mat=METAL)
            K.plate(A, 0.2, 0.42, side * 90 - 80, side * 90 + 80, ir, thick=0.016, res=(4, 8), gloss=0.6)
            K.part(jl, mat=METAL)
            for a0 in (-95, 85):
                K.plate(A, 0.6, 0.9, a0, a0 + 190, cu, lift=0.004, thick=0.028, res=(5, 8), trim=ir, corner=7.0, gloss=0.8)
            K.m(GLASS).plate(A, 0.7, 0.75, 0, 359.9, gl, lift=0.03, thick=0.008, res=(2, 14), corner=0.0, emis=1.6)
        for side, nm, ju, jl in ((-1, "l", ULEG_L, LLEG_L), (1, "r", ULEG_R, LLEG_R)):
            L = S["leg_" + nm]
            K.part(jl, mat=METAL)
            PL(K, L, 0.47, 0.2, -95, 95, ir, thick=0.022, res=(5, 8), gloss=0.6, trim=cu)
            PL(K, L, 0.47, 0.22, 100, 260, dk, thick=0.012, res=(4, 6))
            K.blob((side * hip, KNEE_Y - 0.005, 0.105), (0.072, 0.075, 0.04), cu, p=2.8, k=4, gloss=0.8)
        K.part(HEAD, mat=METAL)
        Hd = K.blob((hc[0], hc[1] + 0.01, hc[2]), (hr * 1.02, hr * 1.2, hr * 1.1), ir, p=2.8, k=8, gloss=0.6)
        K.plate(Hd, 0.2, 0.74, -62, 62, cu, lift=0.004, thick=0.03, res=(7, 9), trim=ir, gloss=0.85,
                shape=lambda s, t: (s, t * (0.62 + 0.38 * (s + 1) / 2)))  # the mask, narrower at the chin
        K.m(GLASS).plate(Hd, 0.545, 0.6, -44, 44, gl, lift=0.034, thick=0.008, res=(2, 8), emis=2.6, corner=6.0)
        for sx in (-1, 1):
            K.m(METAL).tube([(sx * 0.062, hc[1] - hr * 0.72, hc[2] + hr * 0.8), (sx * 0.075, hc[1] - hr * 0.8, hc[2] + hr * 1.22)],
                            [0.032, 0.036], dk, n=10, gloss=0.5)
        K.blob((0, hc[1] + hr * 1.12, hc[2] - 0.01), (0.022, 0.07, hr * 1.0), cu, p=3.0, k=5, gloss=0.85)  # the crest
    elif hid == "flint":  # the Surveyor: long coat, wide hat, a scarf over the face, one bright lens
        tl, tn, dk, gl, lt = (36, 150, 150), (214, 180, 120), (44, 60, 72), (140, 255, 220), (150, 104, 70)
        sk = SKINS[hid]
        S = body(K, hid, P, {"torso": tl, "torso_f": lambda u, a: dk if u < 0.4 else (shade(tl, 0.82) if 55 < a % 180 < 125 else tl),
                             "neck": sk, "arm": tl, "glove": tn, "leg": dk, "boot": lt, "sole": DARK, "cuff": lt,
                             "arm_f": lambda u, a: tl})
        T = S["torso"]
        K.part(CHEST, mat=CLOTH)
        for sx in (-1, 1):  # the coat's lapels and collar
            PL(K, T, 1.16, 1.47, sx * 8, sx * 44, shade(tl, 1.12), thick=0.012, res=(6, 4), trim=tn,
               shape=lambda s, t, sx=sx: (s, t - 0.5 * (1 - s) * (1 if sx > 0 else -1) * 0.5))
        K.m(LEATHER)
        strap(K, [(-0.19, 1.47, 0.05), (-0.02, 1.3, 0.132), (0.16, 1.1, 0.07)], 0.026, lt)
        strap(K, [(-0.19, 1.47, -0.05), (0.0, 1.3, -0.118), (0.16, 1.1, -0.07)], 0.026, lt)
        K.tube([(-0.2, 1.56, -0.15), (0.17, 1.02, -0.18)], [0.042, 0.042], lt, n=10)  # the map tube
        K.m(GLASS).tube([(-0.2, 1.56, -0.15), (-0.216, 1.583, -0.149)], [0.046, 0.046], gl, n=10, emis=1.3)
        K.m(LEATHER).blob((-(sh + 0.02), 1.47, 0.0), (0.09, 0.07, 0.1), lt, p=3.0, k=5, gloss=0.4)  # one shoulder guard
        K.part(UARM_R, mat=PAINT)
        K.plate(S["arm_r"], 0.26, 0.34, 0, 359.9, TEAM, lift=0.003, thick=0.006, res=(2, 12), corner=0.0)
        K.part(HIPS, mat=LEATHER)
        K.skin([(0, 1.075, 0, 0.152, 0.108, 0.104, 2.4), (0, 1.125, 0, 0.15, 0.106, 0.102, 2.4)], lt, n=20, sub=2,
               caps=(False, False))
        K.m(METAL).box((0, 1.1, 0.108), (0.055, 0.05, 0.02), (230, 200, 120), bevel=0.01, gloss=0.9)
        K.m(LEATHER).blob((-0.18, 0.96, 0.02), (0.04, 0.085, 0.085), lt, p=4.0, k=4,
                          colf=lambda bx, by, bz: shade(lt, 0.75) if by > 0.35 else lt)  # satchel
        Ct = K.m(CLOTH).skin([(0, 1.1, 0, 0.158, 0.112, 0.11, 2.4), (0, 0.9, -0.01, 0.215, 0.14, 0.17, 2.4),
                              (0, 0.6, -0.03, 0.27, 0.15, 0.25, 2.4), (0, 0.46, -0.04, 0.29, 0.15, 0.28, 2.4)], tl, emit=False)
        for a0, a1 in ((28, 100), (104, 176), (184, 256), (260, 332)):  # the coat's skirts, open at the front
            K.plate(Ct, 0.02, 1.0, a0, a1, tl, thick=0.012, res=(8, 5), trim=shade(tl, 0.72), solid=True, corner=9.0)
        for side, nm, jl in ((-1, "l", LARM_L), (1, "r", LARM_R)):
            K.part(jl, mat=LEATHER)
            K.plate(S["arm_" + nm], 0.62, 0.86, side * 90 - 100, side * 90 + 100, lt, thick=0.01, res=(4, 8), trim=tn)
        for side, nm, jl in ((-1, "l", LLEG_L), (1, "r", LLEG_R)):
            K.part(jl, mat=LEATHER)
            PL(K, S["leg_" + nm], 0.5, 0.2, 0, 359.9, lt, thick=0.01, res=(5, 12), corner=0.0, trim=shade(lt, 0.75))
        H = face(K, hc, hr, sk, mouth=False, iris=(40, 120, 110))
        K.part(HEAD, mat=CLOTH)
        K.skin([(0, ny - 0.03, 0.0, 0.085, 0.085, 0.08, 2.2), (0, ny + 0.01, 0.008, 0.108, 0.112, 0.1, 2.2),
                (0, ny + 0.055, 0.012, 0.1, 0.108, 0.092, 2.2), (0, ny + 0.085, 0.012, 0.07, 0.08, 0.07, 2.2)],
               tn, n=16, sub=3, caps=(False, False))  # the scarf, rolled round the neck
        K.plate(H, 0.1, 0.44, -96, 96, tn, lift=0.002, thick=0.012, res=(5, 12), corner=4.0, trim=shade(tn, 0.85))  # and up over the nose
        K.plate(Ct, -0.38, 0.25, 196, 232, tn, lift=0.03, thick=0.01, res=(6, 3), solid=True, corner=6.0)
        hair_cap(K, hc, hr, (50, 40, 36), front=0.5, back=-0.3, lk=((0.36, 7, 75), (0.46, 6, 60)), lk_size=0.8, lk_back=True)
        K.m(LEATHER)

        def crown(bx, by, bz):
            if by < -0.3:
                return bx * 0.94, -0.3 + (by + 0.3) * 0.05, bz * 0.94
            return bx * (1.0 - 0.12 * max(by, 0)), by, bz * (1.0 - 0.12 * max(by, 0))

        K.blob((0, hc[1] + hr * 0.9, hc[2] - 0.005), (hr * 0.98, hr * 0.62, hr * 1.04), dk, p=3.0, k=7, deform=crown,
               colf=lambda bx, by, bz: tn if -0.22 < by < 0.06 else dk)
        K.blob((0, hc[1] + hr * 0.7, hc[2] + 0.004), (hr * 1.55, hr * 0.05, hr * 1.7), dk, p=2.3, k=8,
               deform=lambda bx, by, bz: (bx, by + 3.0 * bx * bx - 1.2 * max(bz, 0.0) ** 2, bz))  # the brim, rolled at the sides
        K.m(METAL).blob((hr * 0.37, hc[1] + hr * 0.1, hc[2] + hr * 0.9), (0.034, 0.03, 0.03), dk, p=3.4, k=3, gloss=0.6)
        K.m(GLASS).blob((hr * 0.37, hc[1] + hr * 0.1, hc[2] + hr * 1.1), (0.022, 0.022, 0.008), gl, p=2.4, k=3, emis=2.2)
    elif hid == "wren":  # the Courier: small and quick, a finned helmet, jet boots
        mg, wh, dk, gl = (232, 72, 150), (244, 244, 250), (62, 52, 86), (90, 240, 255)
        S = body(K, hid, P, {"torso": dk, "torso_mat": RUBBER, "neck": dk, "neck_mat": RUBBER,
                             "torso_f": lambda u, a: (mg if u > 0.5 else dk) if not (55 < a % 180 < 125 and u > 0.5) else shade(mg, 0.78),
                             "arm": mg, "arm_f": lambda u, a: mg if u < 0.5 else dk, "glove": wh, "glove_mat": RUBBER,
                             "leg": dk, "leg_mat": RUBBER, "boot": wh, "boot_mat": PAINT, "toe": mg, "sole": dk})
        T = S["torso"]
        K.part(CHEST, mat=PAINT)
        PL(K, T, 1.26, 1.45, -46, 46, wh, thick=0.014, res=(5, 8), trim=gl, trim_emis=1.4, gloss=0.6, corner=4.0,
           shape=lambda s, t: (s, t * (0.7 + 0.3 * (s + 1) / 2)))
        PL(K, T, 1.42, 1.5, 0, 359.9, wh, lift=0.004, thick=0.012, res=(2, 16), corner=0.0)  # collar
        K.blob((-0.01, 1.22, -0.155), (0.13, 0.13, 0.065), wh, p=4.0, k=6, gloss=0.5,
               colf=lambda bx, by, bz: mg if by > 0.35 else (TEAM if (bz < -0.4 and abs(bx) < 0.3 and abs(by + 0.2) < 0.25) else wh))
        K.m(CLOTH)
        strap(K, [(-0.16, 1.46, 0.04), (0.0, 1.27, 0.118), (0.14, 1.08, 0.06)], 0.02, dk)
        K.part(HIPS, mat=PAINT)
        for sx in (-1, 1):
            PL(K, T, 0.88, 1.02, sx * 90 - 34, sx * 90 + 34, wh, lift=0.008, thick=0.02, res=(4, 5), trim=mg)
        K.skin([(0, 1.08, 0, 0.134, 0.097, 0.094, 2.4), (0, 1.12, 0, 0.131, 0.095, 0.092, 2.4)], wh, n=20, sub=2,
               caps=(False, False))
        for side, nm, jl in ((-1, "l", LARM_L), (1, "r", LARM_R)):
            K.part(jl, mat=PAINT)
            K.plate(S["arm_" + nm], 0.6, 0.88, side * 90 - 105, side * 90 + 105, wh, thick=0.012, res=(4, 8), trim=gl,
                    trim_emis=1.2, gloss=0.6)
        for side, nm, ju, jl, jf in ((-1, "l", ULEG_L, LLEG_L, FOOT_L), (1, "r", ULEG_R, LLEG_R, FOOT_R)):
            L = S["leg_" + nm]
            K.part(ju, mat=PAINT)
            PL(K, L, 0.86, 0.66, side * 90 - 50, side * 90 + 50, mg, thick=0.008, res=(4, 5))
            K.part(jl, mat=PAINT)
            PL(K, L, 0.5, 0.2, -100, 100, wh, thick=0.016, res=(5, 8), trim=gl, trim_emis=1.2, gloss=0.6)
            K.blob((side * hip, KNEE_Y, 0.082), (0.05, 0.055, 0.03), wh, p=2.8, k=4, gloss=0.6)
            PL(K, L, 0.44, 0.16, 120, 240, mg, lift=0.004, thick=0.03, res=(4, 5), corner=4.0)  # the jets
            K.m(METAL).tube([(side * hip, 0.2, -0.105), (side * hip, 0.1, -0.115)], [0.034, 0.042], dk, n=10, gloss=0.6)
            K.m(GLASS).tube([(side * hip, 0.104, -0.115), (side * hip, 0.094, -0.115)], [0.034, 0.028], gl, n=10, emis=2.2)
        # the helmet: swept back, one big visor, two fins
        K.part(HEAD, mat=PAINT)

        def aero(bx, by, bz):
            if bz < 0.0:
                bz *= 1.22
                by += 0.12 * bz * bz
            return bx, by, bz

        Hd = K.blob(hc, (hr * 1.06, hr * 1.14, hr * 1.14), wh, p=2.4, k=9, deform=aero, gloss=0.75,
                    colf=lambda bx, by, bz: mg if (abs(bx) < 0.16 and by > 0.1) else (dk if by < -0.72 else wh))
        K.m(GLASS).plate(Hd, 0.4, 0.68, -78, 78, (30, 60, 90), lift=0.002, thick=0.012, res=(5, 11), trim=gl, trim_emis=1.5,
                         gloss=0.95, emis=0.25, corner=4.0)
        for sx in (-1, 1):
            K.m(PAINT).blob((sx * hr * 1.0, hc[1] + hr * 0.42, hc[2] - hr * 0.55), (0.012, hr * 0.5, hr * 0.85), mg, p=2.6, k=4,
                            rot=(-0.6, 0, sx * 0.22), gloss=0.7)
            K.blob((sx * hr * 1.05, hc[1] - hr * 0.1, hc[2] - hr * 0.05), (0.02, 0.045, 0.045), mg, p=2.6, k=3, gloss=0.7)
    elif hid == "nitra":  # the Blaster: padded blast vest, high collar, goggles, a rack of charges
        gr, og, dk, gl, hair = (96, 172, 74), (240, 150, 50), (58, 66, 58), (255, 210, 60), (58, 40, 34)
        sk = SKINS[hid]
        S = body(K, hid, P, {"torso": dk, "neck": sk, "arm": gr, "arm_f": lambda u, a: gr if u < 0.56 else dk,
                             "glove": dk, "leg": dk, "boot": (48, 52, 50), "toe": og, "cuff": og, "cuff_mat": PAINT})
        T = S["torso"]
        K.part(CHEST, mat=CLOTH)
        PL(K, T, 1.15, 1.48, -82, 82, gr, thick=0.03, res=(7, 10), trim=og, corner=6.0)  # the padded vest
        PL(K, T, 1.15, 1.49, 98, 262, gr, thick=0.028, res=(7, 10), trim=dk, corner=6.0)
        Cl = K.skin([(0, 1.45, 0, 0.14, 0.12, 0.125, 2.4), (0, 1.62, -0.01, 0.15, 0.125, 0.135, 2.4)], gr, emit=False)
        K.plate(Cl, 0.0, 1.0, 62, 298, gr, thick=0.022, res=(4, 14), trim=og, solid=True, corner=6.0)  # the blast collar
        K.m(LEATHER)
        strap(K, [(-0.19, 1.47, 0.07), (0.0, 1.3, 0.165), (0.18, 1.1, 0.09)], 0.034, (44, 48, 44))
        for i in range(4):
            k = i / 3.0
            px, py, pz = -0.14 + k * 0.26, 1.42 - k * 0.27, 0.165 + 0.02 * math.sin(k * 3.1)
            K.m(PAINT).tube([(px, py - 0.035, pz), (px, py + 0.035, pz + 0.008)], [0.026, 0.026], og, n=10, gloss=0.6)
            K.m(GLASS).blob((px, py + 0.04, pz + 0.009), (0.022, 0.014, 0.022), gl, p=2.2, k=3, emis=1.5)
        K.m(PAINT).blob((0, 1.3, -0.2), (0.15, 0.16, 0.06), dk, p=5.0, k=5,
                        colf=lambda bx, by, bz: TEAM if (bz < -0.3 and abs(bx) < 0.3 and by < -0.45) else dk)  # the rack
        for i in (-1, 0, 1):
            K.tube([(i * 0.09, 1.28, -0.26), (i * 0.09, 1.6, -0.26)], [0.038, 0.038], og, n=10, gloss=0.6)
            K.m(GLASS).blob((i * 0.09, 1.605, -0.26), (0.036, 0.03, 0.036), gl, p=2.2, k=4, emis=1.4)
            K.m(PAINT)
        for sx in (-1, 1):
            K.m(CLOTH).blob((sx * (sh + 0.012), 1.475, 0.0), (0.105, 0.085, 0.115), gr, p=2.8, k=5,
                            colf=lambda bx, by, bz: og if by < -0.5 else gr)
        K.part(HIPS, mat=LEATHER)
        K.skin([(0, 1.075, 0, 0.154, 0.11, 0.106, 2.4), (0, 1.13, 0, 0.152, 0.108, 0.104, 2.4)], (44, 48, 44), n=20, sub=2,
               caps=(False, False))
        K.m(METAL).box((0, 1.1, 0.11), (0.06, 0.05, 0.02), og, bevel=0.01, gloss=0.8)
        for sx in (-1, 1):
            K.m(LEATHER).blob((sx * 0.185, 0.93, 0.03), (0.035, 0.07, 0.06), (44, 48, 44), p=4.0, k=4,
                              colf=lambda bx, by, bz: og if by > 0.5 else (44, 48, 44))
        for side, nm, ju, jl in ((-1, "l", UARM_L, LARM_L), (1, "r", UARM_R, LARM_R)):
            A = S["arm_" + nm]
            K.part(jl, mat=PAINT)
            K.blob((side * sh, SH_Y - ua, -0.03), (0.05, 0.055, 0.035), og, p=2.8, k=4)
            K.m(LEATHER).plate(A, 0.64, 0.88, side * 90 - 110, side * 90 + 110, (44, 48, 44), thick=0.014, res=(4, 8), trim=og)
        for side, nm, ju, jl in ((-1, "l", ULEG_L, LLEG_L), (1, "r", ULEG_R, LLEG_R)):
            L = S["leg_" + nm]
            K.part(ju, mat=CLOTH)
            PL(K, L, 0.88, 0.64, -70, 70, gr, thick=0.014, res=(5, 6), trim=dk)
            K.part(jl, mat=PAINT)
            K.blob((side * hip, KNEE_Y, 0.088), (0.056, 0.062, 0.032), og, p=2.8, k=4, gloss=0.5)
            K.m(LEATHER)
            PL(K, L, 0.46, 0.2, -95, 95, (48, 52, 50), thick=0.014, res=(5, 8), trim=og)
        H = face(K, hc, hr, sk, brow=hair, iris=(110, 74, 40))
        hair_cap(K, hc, hr, hair, front=0.5, back=-0.2, grow=1.05, lk=((0.6, 8, 160), (0.72, 7, 140)), lk_size=0.7)
        K.blob((0, hc[1] + hr * 0.95, hc[2] + hr * 0.1), (hr * 0.3, hr * 0.42, hr * 0.95), og, p=2.6, k=5, rot=(-0.12, 0, 0),
               gloss=0.4)  # the bright crest of hair
        K.part(HEAD, mat=LEATHER)
        K.plate(H, 0.66, 0.74, 0, 359.9, (44, 48, 44), lift=0.012, thick=0.008, res=(2, 16), corner=0.0)  # goggle strap
        for sx in (-1, 1):
            K.m(METAL).blob((sx * hr * 0.4, hc[1] + hr * 0.52, hc[2] + hr * 0.82), (0.036, 0.032, 0.022), dk, p=3.0, k=3,
                            rot=(-0.3, 0, 0), gloss=0.6)
            K.m(GLASS).blob((sx * hr * 0.4, hc[1] + hr * 0.535, hc[2] + hr * 0.95), (0.027, 0.023, 0.01), gl, p=2.6, k=3,
                            rot=(-0.3, 0, 0), emis=0.9, gloss=0.95)
            K.m(RUBBER).blob((sx * hr * 0.96, hc[1] - hr * 0.02, hc[2] - hr * 0.06), (0.028, 0.045, 0.04), dk, p=3.0, k=3)
    elif hid == "tonic":  # the Chemist: a trim white jacket, glass tanks on the back, a visor
        mt, wh, pu, gl, hair = (118, 222, 190), (250, 250, 244), (150, 104, 230), (150, 255, 210), (104, 70, 160)
        sk = SKINS[hid]
        S = body(K, hid, P, {"torso": wh, "torso_f": lambda u, a: pu if u < 0.4 else (mt if 60 < a % 180 < 120 else wh),
                             "neck": sk, "arm": wh, "arm_f": lambda u, a: wh if u < 0.62 else pu, "glove": mt, "glove_mat": RUBBER,
                             "leg": pu, "boot": wh, "boot_mat": RUBBER, "toe": wh, "sole": mt, "cuff": mt, "cuff_mat": RUBBER})
        T = S["torso"]
        K.part(CHEST, mat=CLOTH)
        for sx in (-1, 1):
            PL(K, T, 1.14, 1.46, sx * 4, sx * 40, wh, thick=0.01, res=(6, 4), trim=mt,
               shape=lambda s, t, sx=sx: (s, t - 0.3 * (1 - s) * (1 if sx > 0 else -1)))
        PL(K, T, 1.43, 1.51, 40, 320, wh, lift=0.004, thick=0.014, res=(2, 14), corner=3.0, trim=mt)  # collar
        K.m(PAINT).blob((0.085, 1.36, 0.108), (0.03, 0.03, 0.008), TEAM, p=4.0, k=3)
        K.blob((0, 1.27, -0.125), (0.12, 0.15, 0.035), pu, p=5.0, k=5)  # the harness
        for sx in (-1, 1):
            K.m(GLASS).skin([(sx * 0.07, 1.08 + i * 0.075, -0.19, r, r, r) for i, r in enumerate((0.02, 0.052, 0.056, 0.056, 0.052, 0.02))],
                            gl, n=12, sub=3, emis=1.1, gloss=0.95)
            K.m(PAINT).tube([(sx * 0.07, 1.07, -0.19), (sx * 0.07, 1.11, -0.19)], [0.06, 0.06], pu, n=12)
            K.tube([(sx * 0.07, 1.42, -0.19), (sx * 0.07, 1.455, -0.19)], [0.058, 0.03], pu, n=12)
            K.m(RUBBER).tube([(sx * 0.07, 1.45, -0.19), (sx * 0.11, 1.53, -0.09), (sx * 0.1, 1.48, 0.03)], [0.013] * 3, mt, n=6)
        K.part(HIPS, mat=LEATHER)
        K.skin([(0, 1.075, 0, 0.134, 0.098, 0.095, 2.4), (0, 1.125, 0, 0.132, 0.096, 0.093, 2.4)], pu, n=20, sub=2,
               caps=(False, False))
        K.m(METAL).box((0, 1.1, 0.098), (0.05, 0.045, 0.018), mt, bevel=0.01, gloss=0.8)
        for i in range(3):
            K.m(GLASS).tube([(-0.11 - i * 0.03, 1.0, 0.085 - i * 0.03), (-0.11 - i * 0.03, 1.07, 0.085 - i * 0.03)], [0.015, 0.015],
                            gl, n=8, emis=1.2)
        Ct = K.m(CLOTH).skin([(0, 1.1, 0, 0.14, 0.1, 0.1, 2.4), (0, 0.92, -0.01, 0.2, 0.125, 0.16, 2.4),
                              (0, 0.72, -0.025, 0.235, 0.13, 0.21, 2.4)], wh, emit=False)
        for a0, a1 in ((50, 118), (122, 178), (182, 238), (242, 310)):
            K.plate(Ct, 0.02, 1.0, a0, a1, wh, thick=0.01, res=(6, 5), trim=mt, solid=True, corner=8.0)
        for side, nm, jl in ((-1, "l", LARM_L), (1, "r", LARM_R)):
            K.part(jl, mat=PAINT)
            K.plate(S["arm_" + nm], 0.66, 0.84, 0, 359.9, pu, lift=0.003, thick=0.01, res=(3, 12), corner=0.0)
            K.m(GLASS).plate(S["arm_" + nm], 0.73, 0.77, 0, 359.9, gl, lift=0.012, thick=0.004, res=(1, 12), corner=0.0, emis=1.4)
        for side, nm, jl in ((-1, "l", LLEG_L), (1, "r", LLEG_R)):
            K.part(jl, mat=RUBBER)
            PL(K, S["leg_" + nm], 0.5, 0.2, 0, 359.9, wh, thick=0.01, res=(5, 12), corner=0.0, trim=mt)
        H = face(K, hc, hr, sk, eyes=False)
        hair_cap(K, hc, hr, hair, front=0.46, back=-0.72, grow=1.1, fringe=0.25,
                 lk=((0.56, 9, 150), (0.7, 9, 150), (0.82, 7, 130), (0.93, 4, 100)))
        K.blob((0, hc[1] + hr * 0.95, hc[2] - hr * 0.72), (hr * 0.4, hr * 0.4, hr * 0.4), hair, p=2.2, k=4, gloss=0.35)  # a bun
        K.part(HEAD, mat=GLASS)
        K.plate(H, 0.49, 0.63, -76, 76, mt, lift=0.012, thick=0.01, res=(3, 10), trim=wh, emis=0.7, gloss=0.95, corner=5.0)
    else:  # beacon, the Signaller: a harbour officer with a signal lamp on a mast
        nv, gd, wh, gl, hair = (52, 76, 170), (242, 202, 92), (240, 240, 246), (255, 240, 170), (40, 34, 40)
        sk = SKINS[hid]
        S = body(K, hid, P, {"torso": nv, "torso_f": lambda u, a: wh if u < 0.4 else (wh if (a < 20 or a > 340) else nv),
                             "neck": sk, "arm": nv, "glove": wh, "glove_mat": CLOTH, "leg": wh, "boot": nv, "toe": nv,
                             "sole": DARK, "cuff": gd, "cuff_mat": METAL})
        T = S["torso"]
        K.part(CHEST, mat=METAL)
        for i in range(3):
            for sx in (-1, 1):
                K.blob((sx * 0.047, 1.2 + i * 0.09, T.at(T.uy(1.2 + i * 0.09), sx * 20).z + 0.004), (0.014, 0.014, 0.008), gd,
                       p=2.2, k=3, gloss=0.9)
        K.m(CLOTH)
        PL(K, T, 1.42, 1.53, 28, 332, nv, lift=0.004, thick=0.014, res=(3, 14), corner=3.0, trim=gd, trim_gloss=0.9)  # collar
        for sx in (-1, 1):
            K.m(METAL).blob((sx * (sh + 0.005), 1.475, 0.0), (0.085, 0.03, 0.065), gd, p=4.0, k=4, gloss=0.9,
                            colf=lambda bx, by, bz: nv if (abs(bx) < 0.55 and abs(bz) < 0.55 and by > 0) else gd)
        K.m(PAINT).blob((0, 1.3, -0.135), (0.085, 0.12, 0.04), nv, p=5.0, k=4,
                        colf=lambda bx, by, bz: TEAM if (bz < -0.3 and abs(bx) < 0.45 and abs(by) < 0.3) else nv)
        K.m(METAL).tube([(0, 1.3, -0.17), (0, 1.98, -0.2)], [0.014, 0.012], gd, n=8, gloss=0.9)  # the mast and its lamp
        K.m(GLASS).blob((0, 2.03, -0.2), (0.05, 0.06, 0.05), gl, p=2.6, k=5, emis=2.4)
        K.m(METAL).tube([(0, 1.965, -0.2), (0, 1.985, -0.2)], [0.045, 0.05], gd, n=10, gloss=0.9)
        K.blob((0, 2.1, -0.2), (0.04, 0.022, 0.04), gd, p=2.4, k=4, gloss=0.9)
        K.part(HIPS, mat=LEATHER)
        K.skin([(0, 1.075, 0, 0.134, 0.098, 0.095, 2.4), (0, 1.125, 0, 0.132, 0.096, 0.093, 2.4)], wh, n=20, sub=2,
               caps=(False, False))
        K.m(METAL).box((0, 1.1, 0.098), (0.055, 0.05, 0.018), gd, bevel=0.01, gloss=0.9)
        Ct = K.m(CLOTH).skin([(0, 1.1, 0, 0.14, 0.1, 0.1, 2.4), (0, 0.9, -0.01, 0.2, 0.125, 0.17, 2.4),
                              (0, 0.56, -0.035, 0.26, 0.13, 0.25, 2.4)], nv, emit=False)
        for a0, a1 in ((64, 176), (184, 296)):  # the coat's tails, gold at the hem
            K.plate(Ct, 0.02, 1.0, a0, a1, nv, thick=0.012, res=(8, 7), trim=gd, trim_gloss=0.9, solid=True, corner=9.0)
        for side, nm, jl in ((-1, "l", LLEG_L), (1, "r", LLEG_R)):
            K.part(jl, mat=LEATHER)
            PL(K, S["leg_" + nm], 0.5, 0.2, 0, 359.9, nv, thick=0.01, res=(5, 12), corner=0.0, trim=gd, trim_gloss=0.9)
        H = face(K, hc, hr, sk, eyes=False, brow=hair)
        hair_cap(K, hc, hr, hair, front=0.6, back=-0.25, grow=1.04, lk=((0.36, 7, 70), (0.46, 6, 60)), lk_size=0.8, lk_back=True)
        K.part(HEAD, mat=CLOTH)

        def cap(bx, by, bz):
            if by < -0.25:
                return bx * 0.92, -0.25 + (by + 0.25) * 0.05, bz * 0.92
            k = 1.0 + 0.16 * max(by, 0.0)
            return bx * k, by, bz * k + 0.06 * max(by, 0.0)

        K.blob((0, hc[1] + hr * 0.8, hc[2] - 0.004), (hr * 1.04, hr * 0.62, hr * 1.1), nv, p=3.6, k=7, deform=cap,
               colf=lambda bx, by, bz: {"col": gd, "gloss": 0.9} if -0.2 < by < 0.12 else (wh if by > 0.75 else nv))
        K.m(LEATHER).blob((0, hc[1] + hr * 0.6, hc[2] + hr * 1.05), (hr * 0.8, 0.012, hr * 0.42), DARK, p=3.0, k=4,
                          rot=(0.3, 0, 0), gloss=0.7)  # the cap's peak
        K.m(GLASS).plate(H, 0.5, 0.62, -72, 72, (255, 236, 190), lift=0.012, thick=0.01, res=(3, 10), trim=gd, emis=0.8,
                         gloss=0.95, corner=5.0)
    gun(K, hid, K.piv[GUN])
    if hi:
        kit_hi(K, hid, S, hc, hr)
    return K


def kit_hi(K, hid, S, hc, hr):
    """The near model's extra kit: rivets on the armour, buckles on the belts and straps, pouches."""
    T = S["torso"]

    def rivets(y0, y1, a0, a1, out, col=(150, 156, 168)):
        K.m(METAL)
        for y in (y0, y1):
            for a in (a0, a1):
                u = T.uy(y)
                p = T.at(u, a) + T.nrm(u, a) * out
                K.ball(tuple(p), 0.0075, col, seg=8, rings=5, gloss=0.85)

    if hid == "dozer":
        K.part(CHEST)
        rivets(1.235, 1.45, -62, 62, 0.034)
        K.part(HIPS)
        for sx in (-1, 1):
            HR.pouch(K, (sx * 0.15, 1.03, -0.16), math.pi - sx * 0.5, (0.05, 0.05, 0.03), (70, 62, 54))
    elif hid == "caldera":
        K.part(CHEST)
        rivets(1.215, 1.45, -66, 66, 0.036, (210, 140, 80))
    elif hid == "flint":
        K.part(CHEST)
        HR.buckle(K, (-0.035, 1.32, 0.137), 0.03, 0.03, (214, 180, 120), face=(0.1, 0.25, 1.0), up=(0.55, 0.8, 0))
        K.part(HIPS)
        HR.pouch(K, (0.14, 1.03, 0.075), 0.55, (0.038, 0.042, 0.022), (150, 104, 70))
        HR.pouch(K, (0.165, 1.03, -0.035), 1.9, (0.034, 0.04, 0.02), (150, 104, 70))
    elif hid == "wren":
        K.part(HIPS)
        HR.buckle(K, (0, 1.1, 0.098), 0.04, 0.032, (90, 240, 255))
        K.part(ULEG_R)
        HR.pouch(K, (0.15, 0.8, 0.0), math.pi / 2, (0.04, 0.05, 0.02), (62, 52, 86), snap=(232, 72, 150))
        HR.buckle(K, (0.16, 0.86, 0.0), 0.02, 0.016, (244, 244, 250), face=(1, 0, 0))
    elif hid == "nitra":
        K.part(CHEST)
        HR.buckle(K, (0.15, 1.14, 0.105), 0.034, 0.03, (240, 150, 50), face=(0.4, 0.2, 1.0), up=(0.6, 0.8, 0))
        K.part(HIPS)
        for sx in (-1, 1):
            HR.pouch(K, (sx * 0.11, 1.03, -0.13), math.pi - sx * 0.45, (0.04, 0.045, 0.024), (58, 66, 58),
                     flap=(96, 172, 74), snap=(240, 150, 50))
    elif hid == "tonic":
        K.part(HIPS)
        HR.pouch(K, (0.13, 1.03, 0.06), 1.15, (0.036, 0.04, 0.022), (250, 250, 244), flap=(118, 222, 190),
                 snap=(150, 104, 230))
    else:  # beacon
        K.part(HIPS)
        HR.pouch(K, (0.12, 1.03, -0.085), 2.25, (0.036, 0.042, 0.022), (52, 76, 170), flap=(40, 58, 140),
                 snap=(242, 202, 92))
        HR.pouch(K, (-0.12, 1.03, -0.085), -2.25, (0.036, 0.042, 0.022), (52, 76, 170), flap=(40, 58, 140),
                 snap=(242, 202, 92))


# --- first person: the weapon and both hands in the eye's axes, the trigger grip at the origin -------------------------
GLOVE = {"dozer": ((66, 70, 82), METAL), "caldera": ((200, 116, 60), METAL), "flint": ((214, 180, 120), LEATHER),
         "wren": ((244, 244, 250), RUBBER), "nitra": ((58, 66, 58), LEATHER), "tonic": ((118, 222, 190), RUBBER),
         "beacon": ((240, 240, 246), CLOTH)}
SLEEVE = {"dozer": ((244, 186, 44), PAINT, (255, 150, 40)), "caldera": ((200, 116, 60), METAL, (255, 120, 30)),
          "flint": ((36, 150, 150), CLOTH, (150, 104, 70)), "wren": ((244, 244, 250), PAINT, (90, 240, 255)),
          "nitra": ((96, 172, 74), CLOTH, (240, 150, 50)), "tonic": ((250, 250, 244), CLOTH, (150, 104, 230)),
          "beacon": ((52, 76, 170), CLOTH, (242, 202, 92))}


GRIP = {"dozer": "top", "caldera": "top", "flint": "under", "tonic": "under", "beacon": "under", "nitra": "vert",
        "wren": "vert"}  # how the other hand holds the weapon: over a carry handle, under the fore-end, round a grip
FORE_HALF = {"flint": (0.008, 0.028), "tonic": (0.0, 0.022), "beacon": (0.0, 0.024)}  # the fore-end: lift, half height


def view(hid):
    K = Kit(fine=True)
    K.hi = True  # the first-person weapon is always the near one
    b = RIGS["heroes"][hid]["build"]
    fx, fy, fz = b["fore"]
    hs = min(b["hand"], 1.3)
    gun(K, hid, (0.0, 0.0, 0.0), joint=0)  # one joint: the whole thing moves with the eye
    K.part(0)
    (g, gm), (s, sm, band) = GLOVE[hid], SLEEVE[hid]
    armour = gm == METAL

    def arm(kc, d, o, side, wrist_from, curl, thumb):
        """A hand with its knuckles at ``kc`` (see hires.hand for d and o), the sleeve running back out of the
        picture to ``wrist_from``."""
        d, o = Vector(d).normalized(), Vector(o).normalized()
        w = Vector(kc) - d * (0.093 * hs)
        r = 0.036 * hs
        K.m(gm)
        HR.hand(K, w, d, o, side, hs, g, curl=curl, thumb=thumb, plate=shade(g, 1.12) if armour else None,
                knuckles=shade(g, 0.8) if armour else None, cuff=r * 1.0, n=12)
        w0 = w - d * (0.02 * hs)
        far = Vector(wrist_from)
        mid = w0 + (far - w0) * 0.4
        K.m(sm)
        A = K.skin([tuple(w0) + (r * 0.95, r * 0.9, r * 0.9), tuple(mid) + (r * 1.35, r * 1.3, r * 1.3),
                    tuple(far) + (r * 1.7, r * 1.6, r * 1.6)], s, n=22, sub=6, front=(0, 1, 0), caps=(True, False),
                   bump=HR.folds([(0.42, 200.0), (0.62, 160.0)], depth=0.005, width=0.05) if sm == CLOTH else None)
        K.m(gm).plate(A, 0.0, 0.12, 0, 359.9, shade(g, 0.85), lift=0.002, thick=0.006, res=(2, 16), corner=0.0)
        K.m(PAINT).plate(A, 0.2, 0.27, 0, 359.9, band, lift=0.003, thick=0.006, res=(2, 16), corner=0.0,
                         emis=1.0 if hid in ("dozer", "caldera", "wren", "tonic") else 0.0)

    lean = -0.22  # the trigger grip's slant (gun(): grip)
    t = (0.0, math.cos(lean), math.sin(lean))
    arm((0.034, -0.05, 0.03), (0.0, -t[2], t[1]), (1, 0, 0), 1, (0.1, -0.3, -0.5), (1.75, 1.45, 0.6), 0.7)
    kind = GRIP[hid]
    if kind == "top":  # the palm over the carry handle, the fingers round it
        yh = fy + (0.04 if hid == "caldera" else 0.035)
        arm((fx + 0.014, yh + 0.012, fz + 0.02), (1, 0, 0), (0, 1, 0), -1, (-0.3, -0.36, -0.3), (1.6, 1.5, 0.6), 0.6)
    elif kind == "under":  # the fore-end lying in the palm
        lift, hh = FORE_HALF[hid]
        arm((fx + 0.016, fy + lift - hh * 0.6, fz), (1, 0, 0.3), (0, -1, 0), -1, (-0.3, -0.36, -0.3), (1.3, 1.2, 0.6), 0.35)
    else:  # round a fore grip (or, for the pistol, round the trigger hand)
        arm((fx - 0.034, fy - 0.006, fz + 0.03), (0, 0, 1), (-1, 0, 0), -1, (-0.3, -0.36, -0.3), (1.75, 1.45, 0.6), 0.7)
    return K
