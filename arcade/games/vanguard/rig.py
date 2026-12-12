"""The heroes' skeleton and how it moves.

Sixteen joints: hips, chest, head, two arms of three (upper, lower, hand), two legs of three (upper, lower, foot) and
the weapon. A pose is worked out from what every machine already knows about an actor (how fast it moves and which
way, where it looks, whether it is in the air, hit, casting, stunned or down), so nothing more has to cross the
network. The weapon is placed first, along the aim; both arms then reach for it and both legs reach for their
footfalls (two-bone reach), so elbows and knees bend by themselves. Every input is eased by ``Anim``, which is what
blends one motion into the next.

Model axes: right, up, forward, in metres, a hero 1.8 tall before the game scales it. Plain floats and tuples all
the way: ten heroes are posed every frame.
"""
from __future__ import annotations

import math

import numpy as np

(HIPS, CHEST, HEAD, UARM_L, LARM_L, HAND_L, UARM_R, LARM_R, HAND_R, ULEG_L, LLEG_L, FOOT_L, ULEG_R, LLEG_R, FOOT_R,
 GUN) = range(16)
N = 16
PARENT = (-1, HIPS, CHEST, CHEST, UARM_L, LARM_L, CHEST, UARM_R, LARM_R, HIPS, ULEG_L, LLEG_L, HIPS, ULEG_R, LLEG_R,
          CHEST)
# how far (metres) a joint's bend spreads into the skin either side of it; a joint not here turns stiffly
REACH = {CHEST: 0.085, HEAD: 0.035, LARM_L: 0.07, LARM_R: 0.07, HAND_L: 0.03, HAND_R: 0.03, LLEG_L: 0.085,
         LLEG_R: 0.085, FOOT_L: 0.04, FOOT_R: 0.04}

# build: shoulder half width, hip half width, arm lengths (upper, lower), how the weapon is held:
# grip = where the trigger hand's grip sits when aiming level, fore = the other hand's hold from the grip (in the
# weapon's own axes), twist = how far the chest turns the off shoulder forward
BUILD = {
    "dozer":   {"sh": 0.335, "hip": 0.135, "arm": (0.32, 0.30), "neck": 1.50, "grip": (0.25, 1.13, 0.16),
                "fore": (-0.06, 0.10, 0.30), "twist": 0.42, "stance": 0.07, "hand": 1.5, "muzzle": 0.74},
    "caldera": {"sh": 0.32, "hip": 0.13, "arm": (0.31, 0.29), "neck": 1.50, "grip": (0.24, 1.12, 0.16),
                "fore": (-0.04, 0.085, 0.27), "twist": 0.42, "stance": 0.065, "hand": 1.45, "muzzle": 0.72},
    "flint":   {"sh": 0.235, "hip": 0.10, "arm": (0.30, 0.28), "neck": 1.53, "grip": (0.11, 1.31, 0.19),
                "fore": (0.0, -0.02, 0.36), "twist": 0.4, "stance": 0.03, "hand": 1.2, "muzzle": 0.86},
    "wren":    {"sh": 0.205, "hip": 0.095, "arm": (0.29, 0.27), "neck": 1.53, "grip": (0.09, 1.33, 0.30),
                "fore": (-0.035, -0.075, 0.015), "twist": 0.25, "stance": 0.03, "hand": 1.15, "muzzle": 0.36},
    "nitra":   {"sh": 0.235, "hip": 0.105, "arm": (0.30, 0.28), "neck": 1.53, "grip": (0.13, 1.27, 0.17),
                "fore": (0.0, -0.045, 0.31), "twist": 0.4, "stance": 0.04, "hand": 1.25, "muzzle": 0.62},
    "tonic":   {"sh": 0.20, "hip": 0.095, "arm": (0.29, 0.27), "neck": 1.53, "grip": (0.11, 1.29, 0.2),
                "fore": (0.0, -0.035, 0.27), "twist": 0.36, "stance": 0.025, "hand": 1.15, "muzzle": 0.58},
    "beacon":  {"sh": 0.21, "hip": 0.10, "arm": (0.30, 0.28), "neck": 1.54, "grip": (0.11, 1.31, 0.19),
                "fore": (0.0, -0.02, 0.33), "twist": 0.38, "stance": 0.03, "hand": 1.15, "muzzle": 0.74},
}
SH_Y, WAIST_Y, HIP_Y, KNEE_Y, ANKLE_Y = 1.43, 1.12, 0.95, 0.525, 0.10
_rigs: dict = {}


def rest(hid: str) -> list:
    """The sixteen rest pivots of hero ``hid`` (standing, arms hanging, the weapon at its aiming place)."""
    b = BUILD[hid]
    sh, hip = b["sh"], b["hip"]
    ua, la = b["arm"]
    p = [(0.0, HIP_Y, 0.0), (0.0, WAIST_Y, 0.0), (0.0, b["neck"], 0.0)]
    for s in (-1.0, 1.0):
        p += [(s * sh, SH_Y, 0.0), (s * sh, SH_Y - ua, 0.0), (s * sh, SH_Y - ua - la, 0.0)]
    for s in (-1.0, 1.0):
        p += [(s * hip, HIP_Y, 0.0), (s * hip, KNEE_Y, 0.0), (s * hip, ANKLE_Y, 0.0)]
    p.append(tuple(b["grip"]))
    return p


class Rig:
    __slots__ = ("hid", "piv", "b", "ua", "la", "ul", "ll")

    def __init__(self, hid: str) -> None:
        self.hid = hid
        self.piv = rest(hid)
        self.b = BUILD[hid]
        self.ua, self.la = self.b["arm"]
        self.ul, self.ll = HIP_Y - KNEE_Y, KNEE_Y - ANKLE_Y


def rig(hid: str) -> Rig:
    r = _rigs.get(hid)
    if r is None:
        r = _rigs[hid] = Rig(hid)
    return r


# --- small vector helpers (tuples of three; a turn is three columns) ---------------------------------------------------
def _sub(a, b):  # noqa: ANN001, ANN202
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):  # noqa: ANN001, ANN202
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a, k):  # noqa: ANN001, ANN202
    return (a[0] * k, a[1] * k, a[2] * k)


def _dot(a, b):  # noqa: ANN001, ANN202
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):  # noqa: ANN001, ANN202
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a, fb=(0.0, 0.0, 1.0)):  # noqa: ANN001, ANN202
    n = math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-9 else fb


def _mv(m, v):  # noqa: ANN001, ANN202 - columns m[0], m[1], m[2]
    c0, c1, c2 = m
    return (c0[0] * v[0] + c1[0] * v[1] + c2[0] * v[2], c0[1] * v[0] + c1[1] * v[1] + c2[1] * v[2],
            c0[2] * v[0] + c1[2] * v[1] + c2[2] * v[2])


def _mm(a, b):  # noqa: ANN001, ANN202
    return (_mv(a, b[0]), _mv(a, b[1]), _mv(a, b[2]))


def _rx(a):  # noqa: ANN001, ANN202 - a > 0 tips the top forward
    c, s = math.cos(a), math.sin(a)
    return ((1.0, 0.0, 0.0), (0.0, c, s), (0.0, -s, c))


def _ry(a):  # noqa: ANN001, ANN202 - a > 0 turns the front to the right
    c, s = math.cos(a), math.sin(a)
    return ((c, 0.0, -s), (0.0, 1.0, 0.0), (s, 0.0, c))


def _rz(a):  # noqa: ANN001, ANN202 - a > 0 tips the top to the left
    c, s = math.cos(a), math.sin(a)
    return ((c, s, 0.0), (-s, c, 0.0), (0.0, 0.0, 1.0))


_I = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def _reach(a, t, l1, l2, pole):  # noqa: ANN001, ANN202
    """The middle joint and the end of a two-bone limb from ``a`` reaching for ``t``, bending towards ``pole``."""
    d = _sub(t, a)
    dist = math.sqrt(_dot(d, d))
    lo, hi = abs(l1 - l2) + 0.02, (l1 + l2) * 0.995
    dist2 = min(max(dist, lo), hi)
    n = _norm(d, (0.0, -1.0, 0.0))
    x = (l1 * l1 - l2 * l2 + dist2 * dist2) / (2.0 * dist2)
    h = math.sqrt(max(l1 * l1 - x * x, 0.0))
    pp = _norm(_sub(pole, _mul(n, _dot(pole, n))), (1.0, 0.0, 0.0))
    mid = (a[0] + n[0] * x + pp[0] * h, a[1] + n[1] * x + pp[1] * h, a[2] + n[2] * x + pp[2] * h)
    return mid, (a[0] + n[0] * dist2, a[1] + n[1] * dist2, a[2] + n[2] * dist2)


def _limb(a, mid, end, fold, hint):  # noqa: ANN001, ANN202
    """The turns of the two bones of a limb that hangs down at rest. ``fold`` +1: the lower bone folds towards the
    limb's front (an arm), -1: towards its back (a leg); ``hint``: the front when the limb is straight."""
    du = _norm(_sub(mid, a), (0.0, -1.0, 0.0))
    dl = _norm(_sub(end, mid), du)
    dev = _sub(dl, _mul(du, _dot(dl, du)))
    if _dot(dev, dev) < 1e-4:
        dev = _sub(hint, _mul(du, _dot(hint, du)))
        z = _norm(dev)
    else:
        z = _norm(_mul(dev, fold))
    yu = (-du[0], -du[1], -du[2])
    x = _norm(_cross(yu, z), (1.0, 0.0, 0.0))
    zu = _cross(x, yu)
    yl = (-dl[0], -dl[1], -dl[2])
    zl = _norm(_cross(x, yl), zu)
    return (x, yu, zu), (x, yl, zl)


class Pose:
    """What a pose is worked out from; all of it eased already (see Anim)."""
    __slots__ = ("walk", "move", "fwd", "side", "pitch", "kick", "air", "vz", "land", "stun", "t", "cast", "ult",
                 "flinch", "dead", "melee")

    def __init__(self) -> None:
        self.walk = self.move = self.side = self.pitch = self.kick = self.air = self.vz = self.land = 0.0
        self.stun = self.t = self.cast = self.ult = self.flinch = self.dead = self.melee = 0.0
        self.fwd = 1.0


def solve(r: Rig, s: Pose) -> list:
    """The sixteen joints as (turn, where the pivot is) in the model's axes, unscaled."""
    piv, b = r.piv, r.b
    mv, dead = s.move, s.dead
    limp = dead * dead * (3.0 - 2.0 * dead)
    live = 1.0 - limp
    ph = s.walk
    sn, cs = math.sin(ph), math.cos(ph)
    breath = math.sin(s.t * 1.9)
    run_f, run_s = s.fwd * mv, s.side * mv
    air = s.air
    gnd = 1.0 - air
    # hips: bob twice a stride, sink on landing, sway with the weight
    crouch = 0.022 + 0.04 * mv + 0.13 * s.land + 0.05 * air + 0.05 * s.stun + 0.2 * math.sin(min(dead * 1.4, 1.0) * math.pi)
    bob = (abs(sn) * 0.05 - 0.025) * mv * gnd + 0.004 * breath
    hx = 0.012 * math.sin(s.t * 0.9) * (1.0 - mv) + cs * 0.016 * mv * gnd
    hp = (hx, piv[HIPS][1] - crouch + bob, -0.02 * s.flinch + 0.02 * run_f)
    twist = sn * 0.14 * mv * gnd
    Rh = _mm(_ry(twist * 0.6), _mm(_rx(0.1 * run_f + 0.06 * air - 0.1 * s.flinch), _rz(-0.07 * run_s + cs * 0.03 * mv)))
    # chest: leans into the run, follows the aim a little, turns the off shoulder forward to hold the weapon
    aim = -s.pitch
    hold = live * (1.0 - 0.6 * s.stun)
    ct = b["twist"] * hold - twist * 1.5
    lean = (0.07 * run_f + 0.012 * breath + 0.42 * s.stun - 0.2 * s.flinch + aim * 0.3 - 0.22 * s.ult
            - 0.28 * limp + 0.1 * s.land)
    Rc = _mm(Rh, _mm(_ry(ct), _mm(_rx(lean), _rz(-0.05 * run_s))))
    cp = _add(hp, _mv(Rh, _sub(piv[CHEST], piv[HIPS])))
    out = [None] * N
    out[HIPS] = (Rh, hp)
    out[CHEST] = (Rc, cp)
    # head: looks where the aim goes, stays level over the turning chest
    Rhd = _mm(Rc, _mm(_ry(-ct * 0.85), _rx(aim * 0.45 - lean * 0.5 + 0.3 * s.stun - 0.3 * s.ult - 0.4 * limp
                                           + 0.02 * breath)))
    out[HEAD] = (Rhd, _add(cp, _mv(Rc, _sub(piv[HEAD], piv[CHEST]))))
    # the weapon: on the aim line, pulled back by its kick, lowered while casting, stunned or down
    low = 0.35 * s.cast + 0.8 * s.stun + 0.9 * limp + 0.5 * s.ult
    Ra = _rx(aim + low + 0.03 * math.sin(ph * 2.0) * mv)
    g = piv[GUN]
    ms = math.sin(min(s.melee / 0.3, 1.0) * math.pi) if s.melee > 0.0 else 0.0
    off = (g[0] + 0.05 * s.cast + 0.1 * limp + cs * 0.012 * mv, g[1] - SH_Y + 0.006 * breath - 0.1 * limp,
           g[2] - 0.05 * s.kick + 0.22 * ms - 0.04 * s.stun)
    shc = (hp[0], hp[1] + (SH_Y - HIP_Y), hp[2] + 0.02 * lean)
    gp = _add(shc, _mv(Ra, off))
    Rg = _mm(Ra, _mm(_rx(-0.1 * s.kick), _rz(0.5 * limp - 0.25 * s.ult)))
    out[GUN] = (Rg, gp)
    # arms reach for the weapon; the off hand leaves it to cast, to call an ultimate, or when the hero is down
    hs = b["hand"] * 0.06
    for side, ju, jl, jh in ((1.0, UARM_R, LARM_R, HAND_R), (-1.0, UARM_L, LARM_L, HAND_L)):
        sp = _add(cp, _mv(Rc, _sub(piv[ju], piv[CHEST])))
        if side > 0:
            tgt = _add(gp, _mv(Rg, (0.0, -0.05, -0.01)))
            free = limp
        else:
            tgt = _add(gp, _mv(Rg, b["fore"]))
            free = max(s.cast, s.ult, limp, s.stun * 0.8)
        back = _norm(_sub(tgt, sp))
        tgt = _sub(tgt, _mul(back, hs))  # the wrist stops short: the hand closes round the grip
        if free > 0.0:
            if limp > 0.0:
                alt = _add(sp, (side * 0.3, -0.2, -0.25))
            elif side < 0 and s.ult >= s.cast and s.ult > 0.0:
                alt = _add(shc, _mv(Ra, (-0.24, 0.5, 0.12)))  # a fist in the air
            elif side < 0 and s.cast > 0.0:
                alt = _add(shc, _mv(Ra, (-0.16, 0.02, 0.5)))  # an open hand thrust at the target
            else:
                alt = _add(sp, (side * 0.06, -0.5, 0.1))
            k = free * free * (3.0 - 2.0 * free)
            tgt = (tgt[0] + (alt[0] - tgt[0]) * k, tgt[1] + (alt[1] - tgt[1]) * k, tgt[2] + (alt[2] - tgt[2]) * k)
        pole = _mv(Rc, (side * 0.75, -1.0, -0.45))
        mid, end = _reach(sp, tgt, r.ua, r.la, pole)
        Ru, Rl = _limb(sp, mid, end, 1.0, _mv(Rc, (0.0, 0.0, 1.0)))
        out[ju] = (Ru, sp)
        out[jl] = (Rl, mid)
        out[jh] = (_mm(Rl, _rx(-0.35 * s.cast if side < 0 else 0.0)), end)
    # legs reach for their footfalls: a stride along the way the hero runs, the swinging foot lifted and its knee up
    stance = b["stance"]
    for side, ju, jl, jf, phase in ((-1.0, ULEG_L, LLEG_L, FOOT_L, ph), (1.0, ULEG_R, LLEG_R, FOOT_R, ph + math.pi)):
        hipp = _add(hp, _mv(Rh, _sub(piv[ju], piv[HIPS])))
        a0 = piv[jf]
        c, sx = math.cos(phase), math.sin(phase)
        swing = max(-sx, 0.0)
        stride = 0.34 * mv * gnd
        fx = a0[0] + side * stance + c * stride * s.side * 1.0 + side * 0.07 * limp
        fz = -side * 0.06 * (1.0 - mv) * live + c * stride * s.fwd + 0.05 * swing * run_f + side * 0.1 * limp
        fy = a0[1] + (0.2 * swing * swing + 0.05 * swing) * mv * gnd
        if air > 0.0:  # tucked, one foot ahead
            fy += air * (0.2 + 0.05 * side - min(max(s.vz * 0.012, -0.08), 0.1))
            fz += air * (-side * 0.14)
        foot = (fx, fy, fz)
        pole = _mv(Rh, (side * 0.22, 0.0, 1.0))
        mid, end = _reach(hipp, foot, r.ul, r.ll, pole)
        Ru, Rl = _limb(hipp, mid, end, -1.0, _mv(Rh, (0.0, 0.0, 1.0)))
        out[ju] = (Ru, hipp)
        out[jl] = (Rl, mid)
        toe = (0.75 * swing * max(-c, 0.0) - 0.3 * swing * max(c, 0.0)) * mv * gnd * (1.0 if s.fwd >= 0 else -0.4)
        out[jf] = (_mm(_ry(side * 0.12 * (1.0 - mv)), _rx(toe + 0.45 * air + 0.5 * limp)), end)
    return out


def mats(r: Rig, s: Pose, origin: tuple, basis: np.ndarray, scale: float) -> np.ndarray:
    """The sixteen joints' model-to-world matrices (row-major 4x4) for the mesh shader."""
    js = solve(r, s)
    piv = r.piv
    flat = []
    for j in range(N):
        R, p = js[j]
        q = piv[j]
        c0, c1, c2 = R
        # the pivot goes where the pose puts it: x' = R (x - q) + p
        tx = p[0] - (c0[0] * q[0] + c1[0] * q[1] + c2[0] * q[2])
        ty = p[1] - (c0[1] * q[0] + c1[1] * q[1] + c2[1] * q[2])
        tz = p[2] - (c0[2] * q[0] + c1[2] * q[1] + c2[2] * q[2])
        flat += (c0[0], c1[0], c2[0], tx, c0[1], c1[1], c2[1], ty, c0[2], c1[2], c2[2], tz, 0.0, 0.0, 0.0, 1.0)
    m = np.array(flat, np.float64).reshape(N, 4, 4)
    w = np.eye(4)
    w[:3, :3] = basis * scale
    w[:3, 3] = origin
    return (w @ m).astype(np.float32)


def muzzle(r: Rig, s: Pose) -> tuple:
    """Where the weapon's muzzle is in the model's axes for this pose."""
    R, p = solve(r, s)[GUN]
    return _add(p, _mv(R, (0.0, 0.0, r.b["muzzle"])))


class Anim:
    """One actor's eased motion: turns what the match says about it into a Pose that never jumps."""
    __slots__ = ("pose", "t", "x", "y", "ground", "ult0", "ult_t", "seen")

    def __init__(self) -> None:
        self.pose = Pose()
        self.t = -1.0
        self.x = self.y = 0.0
        self.ground = True
        self.ult0 = 0.0
        self.ult_t = 0.0
        self.seen = False

    def step(self, a, t: float) -> Pose:  # noqa: ANN001 - an Actor
        p = self.pose
        dt = t - self.t
        if not self.seen or dt < 0.0 or dt > 0.5:
            dt = 0.0
            self.x, self.y, self.ground, self.ult0 = a.x, a.y, a.on_ground, a.ult
            p.move, p.air = a.move_amt, 0.0 if a.on_ground else 1.0
            self.seen = True
        self.t = t

        def ease(cur: float, to: float, rate: float) -> float:
            return cur + (to - cur) * min(dt * rate, 1.0)

        if dt > 0.0:  # which way it runs, seen from itself
            vx, vy = (a.x - self.x) / dt, (a.y - self.y) / dt
            sp = math.hypot(vx, vy)
            if sp > 0.4:
                ca, sa = math.cos(a.yaw), math.sin(a.yaw)
                p.fwd = ease(p.fwd, (vx * ca + vy * sa) / sp, 10.0)
                p.side = ease(p.side, (-vx * sa + vy * ca) / sp, 10.0)
            else:
                p.fwd, p.side = ease(p.fwd, 1.0, 4.0), ease(p.side, 0.0, 4.0)
            if a.on_ground and not self.ground:
                p.land = min(0.35 + abs(p.vz) * 0.06, 1.0)
        self.x, self.y, self.ground = a.x, a.y, a.on_ground
        p.walk = a.walk
        p.move = ease(p.move, a.move_amt if a.on_ground else a.move_amt * 0.4, 12.0)
        p.pitch = ease(p.pitch, a.pitch, 22.0) if dt else a.pitch
        p.kick = a.kick
        p.air = ease(p.air, 0.0 if a.on_ground else 1.0, 11.0)
        p.vz = ease(p.vz, a.vz, 12.0)
        p.land = max(p.land - dt * 3.2, 0.0)
        p.stun = ease(p.stun, 1.0 if "stun" in a.fx else 0.0, 9.0)
        p.t = t + a.idx * 1.3
        if a.cast_anim > 0.9 and self.ult0 > a.ult + 0.5 * a.hero.ult.cost:
            self.ult_t = 0.9  # the charge has just been spent: this cast was the ultimate
        self.ult0 = a.ult
        self.ult_t = max(self.ult_t - dt, 0.0)
        p.ult = ease(p.ult, 1.0 if self.ult_t > 0.25 else 0.0, 9.0)
        p.cast = ease(p.cast, 0.0 if self.ult_t > 0.0 else min(a.cast_anim * 1.6, 1.0), 16.0)
        p.flinch = ease(p.flinch, min(a.flash / 0.14, 1.0), 30.0)
        p.melee = a.melee_anim
        p.dead = 0.0 if a.alive else min(a.death_t / 0.55, 1.0)
        return p
