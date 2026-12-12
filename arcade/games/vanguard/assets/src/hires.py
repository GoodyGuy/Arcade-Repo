"""High-detail pieces for the near models (hero_<id>_hi.npz) and the first-person hands, for heroes.py (Blender's
own Python): hands with real fingers, modelled faces, hair with volume, buckles, pouches, cloth folds and the small
hardware on the weapons. All shapes are the game's own. Axes: right, up, forward, in metres."""
import math

from mathutils import Vector

from kit import mix, shade

PAINT, CLOTH, LEATHER, METAL, RUBBER, GLASS, SKIN, HAIR = range(8)
HEAD = 2  # rig.py's head joint
DARK = (34, 36, 44)


def _n(v):
    return Vector(v).normalized()


def _turn(d, o, ang):
    """The frame (d, o) bent by ``ang`` (radians) so that d swings toward -o (a finger curling into the palm)."""
    c, s = math.cos(ang), math.sin(ang)
    return d * c - o * s, o * c + d * s


def _digit(K, pts, radii, col, n=10):
    """One finger or thumb: a smooth skin through the joint points, its tip rounded."""
    rings = [tuple(p) + (r, r * 0.92, r * 0.98) for p, r in zip(pts, radii)]
    K.skin(rings, col, n=n, sub=3, gloss=0.3)


# --- hands ----------------------------------------------------------------------------------------------------------
def hand(K, w, d, o, side, hs, col, curl=(0.5, 0.7, 0.4), thumb=0.45, spread=1.0, plate=None, knuckles=None,
         cuff=None, cuff_col=None, n=10):
    """A gloved hand from the wrist ``w``: ``d`` runs from the wrist to the knuckles, ``o`` out of the back of the
    hand, ``side`` +1 right hand, -1 left. ``curl``: the bend at each finger joint (radians, into the palm); ``thumb``
    how far the thumb closes. ``plate``: a guard on the back of the hand (colour); ``knuckles``: a ridge over them;
    ``cuff``: the glove's cuff radius at the wrist."""
    d, o = _n(d), _n(o)
    o = _n(o - d * o.dot(d))
    t = d.cross(o) * side  # toward the thumb
    w = Vector(w)
    g2 = shade(col, 0.9)

    def palm_shape(x, y, z):
        k = 0.82 + 0.18 * min(max(y + 0.2, 0.0), 1.0)  # narrower at the wrist
        return x * k, y, z * (0.85 if z < 0 else 1.0)

    K.blob(w + d * (0.05 * hs) + t * (0.004 * hs), (0.04 * hs, 0.05 * hs, 0.02 * hs), col, p=2.7, k=5,
           deform=palm_shape, frame=(t, d, o), gloss=0.3)
    K.blob(w + d * (0.035 * hs) + t * (0.03 * hs) - o * (0.008 * hs), (0.018 * hs, 0.03 * hs, 0.016 * hs), g2, p=2.4,
           k=4, frame=(t, d, o))  # the ball of the thumb
    # the four fingers, index to little finger
    for i, (s, ln, rk, sp) in enumerate(((0.95, 1.0, 1.0, 0.07), (0.32, 1.08, 1.04, 0.02), (-0.32, 1.0, 0.98, -0.03),
                                         (-0.92, 0.8, 0.86, -0.08))):
        base = w + d * ((0.093 - (0.008 if i == 3 else 0.0)) * hs) + t * (s * 0.03 * hs) + o * (0.002 * hs)
        dd = _n(d + t * (sp * spread))
        oo = _n(o - dd * o.dot(dd))
        r = 0.0118 * hs * rk
        pts, rad = [base - dd * (0.014 * hs)], [r * 1.02]
        p = base
        for j, (L, a) in enumerate(zip((0.035, 0.024, 0.019), curl)):
            dd, oo = _turn(dd, oo, a * (1.0 if j else 0.85))
            L *= hs * ln
            rj = r * (1.0, 0.93, 0.85)[j]
            pts += [p, p + dd * (L * 0.5)]
            rad += [rj * 1.06, rj * 0.94]
            p = p + dd * L
        pts += [p - dd * (r * 0.1), p + dd * (r * 0.45)]
        rad += [r * 0.8, r * 0.32]
        _digit(K, pts, rad, col, n=n)
        if knuckles is not None:  # a hard cap on each knuckle
            K.blob(base + o * (0.009 * hs) + d * (0.002 * hs), (0.0095 * hs * rk, 0.008 * hs, 0.005 * hs), knuckles,
                   p=3.0, k=3, frame=(t, d, o), gloss=0.6)
    # the thumb: its root under the palm's edge, then two bones closing over toward the fingers
    tb = w + d * (0.03 * hs) + t * (0.036 * hs) - o * (0.006 * hs)
    dt = _n(t * 0.72 + d * 0.62 - o * 0.3)
    bt = _n(-o * 0.6 + d * 0.25 - t * 0.5)
    bt = _n(bt - dt * bt.dot(dt))
    r = 0.0145 * hs
    pts, rad, p = [tb - dt * (0.01 * hs)], [r * 1.1], tb
    for j, L in enumerate((0.026, 0.026, 0.022)):
        if j:
            dt, bt = _turn(dt, -bt, thumb * (0.8 if j == 1 else 0.6))
            bt = -bt
        L *= hs
        pts += [p, p + dt * (L * 0.5)]
        rad += [r * (1.08, 0.98, 0.9)[j], r * (1.0, 0.92, 0.85)[j]]
        p = p + dt * L
    pts += [p - dt * (r * 0.1), p + dt * (r * 0.42)]
    rad += [r * 0.78, r * 0.3]
    _digit(K, pts, rad, col, n=n)
    if plate is not None:  # a guard over the back of the hand
        K.blob(w + d * (0.052 * hs) + o * (0.019 * hs) + t * (0.004 * hs), (0.036 * hs, 0.04 * hs, 0.007 * hs), plate,
               p=3.2, k=4, frame=(t, d, o), gloss=0.6)
    if cuff:
        K.tube([w - d * (0.03 * hs), w + d * (0.012 * hs)], [(cuff, cuff * 0.92), (cuff * 1.04, cuff * 0.94)],
               cuff_col or g2, n=16, side=tuple(t), gloss=0.3)
        K.tube([w + d * (0.006 * hs), w + d * (0.016 * hs)], [(cuff * 1.06, cuff * 0.96), (cuff * 0.96, cuff * 0.88)],
               shade(cuff_col or g2, 0.8), n=16, side=tuple(t), gloss=0.3)


# --- faces and hair -------------------------------------------------------------------------------------------------
def on(H, u, a, out=0.0):
    """The point ``out`` metres off the surface H at (u, a), and the surface's normal there."""
    p, nn = H.at(u, a), H.nrm(u, a)
    return p + nn * out, nn


def face(K, c, r, skin, brow=(60, 44, 36), eyes=True, mouth=True, iris=(70, 52, 40), lip=None):
    """A head with modelled features: a skull with cheekbones, brow ridge, jaw and chin; a nose with its bridge and
    wings; lips; ears with their inner fold; eyes in their sockets under lids and brows. Returns the head surface."""
    K.part(HEAD, mat=SKIN)
    lip = lip or mix(shade(skin, 0.82), (170, 80, 80), 0.25)

    def skull(x, y, z):
        if y < 0.0:  # the jaw narrows to the chin, which comes forward
            q = min(-y, 1.0)
            x *= 1.0 - 0.32 * q ** 1.6
            z = z * (1.0 - 0.3 * q) + (0.13 * q if z > 0 else 0.0)
        elif z < 0.0:
            z *= 1.08
        if z > 0.5 and y > -0.5:  # the face is flatter than the back of the head
            z = 0.5 + (z - 0.5) * 0.8
        if z > 0.2 and -0.3 < y < 0.15:  # cheekbones
            x *= 1.0 + 0.05 * math.exp(-((y + 0.08) / 0.12) ** 2) * min(abs(x) * 2.0, 1.0)
        if z > 0.6 and 0.12 < y < 0.42:  # the brow ridge
            z += 0.045 * math.exp(-((y - 0.27) / 0.07) ** 2) * (1.0 - min(abs(x) * 1.3, 1.0) ** 2)
        if z > 0.3 and abs(x) > 0.55 and 0.0 < y < 0.5:  # the temples
            x *= 0.97
        return x, y, z

    H = K.blob(c, (r * 0.92, r * 1.12, r * 1.03), skin, p=2.3, k=8, deform=skull, gloss=0.15)
    x, y, z = c
    sk2 = shade(skin, 0.93)
    # the nose: a bridge down from between the eyes, a rounded tip, two wings
    top, n0 = on(H, 0.58, 0.0, -0.004 * r)
    tip, n1 = on(H, 0.43, 0.0, 0.0)
    K.skin([(top.x, top.y, top.z, r * 0.085, r * 0.03, r * 0.03),
            (top.x, (top.y * 2 + tip.y) / 3, (top.z * 2 + tip.z) / 3 + r * 0.05, r * 0.085, r * 0.06, r * 0.05),
            (tip.x, tip.y + r * 0.06, tip.z + r * 0.115, r * 0.11, r * 0.09, r * 0.08),
            (tip.x, tip.y - r * 0.02, tip.z + r * 0.11, r * 0.12, r * 0.075, r * 0.08),
            (tip.x, tip.y - r * 0.07, tip.z + r * 0.045, r * 0.06, r * 0.03, r * 0.04)], skin, n=12, sub=3, gloss=0.2,
           front=(0, 0, 1))
    for sx in (-1, 1):
        K.blob((tip.x + sx * r * 0.105, tip.y - r * 0.04, tip.z + r * 0.05), (r * 0.06, r * 0.05, r * 0.06), sk2, p=2.3,
               k=3)
    if mouth:  # the lips, the line between them a shade darker
        m0, _ = on(H, 0.335, 0.0)
        K.blob((m0.x, m0.y + r * 0.035, m0.z + r * 0.015), (r * 0.2, r * 0.04, r * 0.05), lip, p=2.4, k=4,
               deform=lambda bx, by, bz: (bx, by + 0.35 * (1 - bx * bx) * max(by, 0) - 0.2 * bx * bx, bz * (1 - 0.3 * bx * bx)))
        K.blob((m0.x, m0.y - r * 0.045, m0.z + r * 0.008), (r * 0.17, r * 0.045, r * 0.05), shade(lip, 1.06), p=2.4,
               k=4, deform=lambda bx, by, bz: (bx, by - 0.2 * (1 - bx * bx), bz * (1 - 0.35 * bx * bx)))
        K.blob((m0.x, m0.y - r * 0.005, m0.z + r * 0.004), (r * 0.18, r * 0.008, r * 0.03), shade(lip, 0.45), p=2.4, k=3)
    for sx in (-1, 1):  # the ears: the rim, the bowl inside, the lobe
        ea = (x + sx * r * 0.9, y - r * 0.03, z - r * 0.08)
        K.blob(ea, (r * 0.07, r * 0.21, r * 0.14), sk2, p=2.4, k=4, rot=(0.1, 0, sx * 0.25),
               deform=lambda bx, by, bz: (bx, by, bz * (1.0 - 0.25 * max(-by, 0))))
        K.blob((ea[0] + sx * r * 0.04, ea[1] + r * 0.01, ea[2] + r * 0.015), (r * 0.035, r * 0.12, r * 0.075),
               shade(skin, 0.7), p=2.2, k=3, rot=(0.1, 0, sx * 0.25))
        if eyes:  # the eye: white, iris and pupil, set under a lid with a dark lash line, the brow above
            e0 = Vector((x + sx * r * 0.36, y + r * 0.1, z + r * 0.8))
            K.m(GLASS).blob(e0, (r * 0.15, r * 0.1, r * 0.08), (246, 242, 236), p=2.2, k=4, gloss=0.85)
            K.blob(e0 + Vector((sx * -r * 0.01, -r * 0.005, r * 0.065)), (r * 0.07, r * 0.07, r * 0.025), iris, p=2.2,
                   k=3, gloss=0.9, colf=lambda bx, by, bz: (16, 14, 16) if (bx * bx + by * by < 0.25 and bz > 0) else iris)
            K.m(SKIN).blob(e0 + Vector((0, r * 0.07, r * 0.035)), (r * 0.17, r * 0.05, r * 0.075), sk2, p=2.4, k=4,
                           rot=(-0.25, 0, -sx * 0.12))  # the upper lid
            K.blob(e0 + Vector((0, r * 0.04, r * 0.075)), (r * 0.15, r * 0.012, r * 0.02), (40, 30, 30), p=2.4, k=3,
                   rot=(-0.1, 0, -sx * 0.12))
            K.blob(e0 + Vector((0, -r * 0.085, r * 0.03)), (r * 0.15, r * 0.03, r * 0.06), shade(skin, 0.96), p=2.4, k=3)
            K.m(HAIR).plate(H, 0.585, 0.625, sx * 8, sx * 38, brow, lift=0.002, thick=0.01, res=(2, 6), corner=3.0,
                            shape=lambda s, t, sx=sx: (s + 0.45 * t * (1 if sx > 0 else -1) - 0.25 * t * t, t))
            K.m(SKIN)
    return H


def locks(K, H, col, rows=((0.66, 9, 150), (0.8, 7, 130), (0.92, 4, 100)), size=1.0, lift=0.004, back=False, ok=None):
    """Hair with volume: rows of locks laid over the cap ``H``, each swept from the crown toward its edge."""
    K.part(HEAD, mat=HAIR)
    i = 0
    for u, cnt, span in rows:
        for k in range(cnt):
            a = -span + 2 * span * (k + 0.5) / cnt
            if back:
                a = 180.0 + a * 0.8
            if ok is not None and not ok(u, ((a + 180.0) % 360.0) - 180.0):
                continue
            p, nn = on(H, u, a, lift)
            q, _ = on(H, u - 0.08, a, lift)
            flow = _n(q - p)
            side = _n(nn.cross(flow))
            sz = (0.03 * size, 0.01 * size, 0.07 * size)
            K.blob(p + flow * (sz[2] * 0.5), sz, shade(col, (1.08, 0.92, 1.0)[i % 3]), p=2.3, k=3, frame=(side, nn, flow),
                   gloss=0.35, deform=lambda bx, by, bz: (bx * (1.0 - 0.45 * max(bz, 0.0)), by * (1.0 - 0.5 * max(bz, 0.0)), bz))
            i += 1


# --- belts, buckles, pouches, folds ---------------------------------------------------------------------------------
def buckle(K, at, w, h, col, face=(0, 0, 1), up=(0, 1, 0), strap=None):
    """A belt buckle: an open frame with its bar, the strap's end showing through. ``face``: out of the buckle."""
    f, u = _n(face), _n(up)
    s = u.cross(f)
    c = Vector(at)
    K.m(METAL)
    t = min(w, h) * 0.2
    for p, size in (((0, h / 2 - t / 2), (w, t)), ((0, -h / 2 + t / 2), (w, t)), ((w / 2 - t / 2, 0), (t, h)),
                    ((-w / 2 + t / 2, 0), (t, h)), ((-w * 0.12, 0), (t * 0.7, h))):
        K.blob(c + s * p[0] + u * p[1], (size[0] / 2, size[1] / 2, t * 0.5), col, p=3.2, k=3, frame=(s, u, f), gloss=0.85)
    if strap is not None:
        K.m(LEATHER).blob(c + s * (w * 0.2) - f * (t * 0.2), (w * 0.3, h * 0.32, t * 0.35), strap, p=4.0, k=3,
                          frame=(s, u, f))


def pouch(K, at, yaw, size, col, flap=None, snap=(210, 190, 140)):
    """A pouch on a belt: a soft box, its flap over the top, a snap on the flap. ``yaw``: which way it faces (radians
    from forward toward the right)."""
    f = Vector((math.sin(yaw), 0.0, math.cos(yaw)))
    u = Vector((0.0, 1.0, 0.0))
    s = u.cross(f)
    c = Vector(at)
    wx, hy, dz = size
    K.m(LEATHER).blob(c, (wx, hy, dz), col, p=3.6, k=4, frame=(s, u, f),
                      deform=lambda bx, by, bz: (bx, by, bz * (1.0 + 0.08 * (1 - by * by))))
    fl = flap or shade(col, 0.86)
    K.blob(c + u * (hy * 0.55) + f * (dz * 0.15), (wx * 1.04, hy * 0.5, dz * 0.95), fl, p=4.0, k=4, frame=(s, u, f),
           deform=lambda bx, by, bz: (bx, by, bz + 0.12 * max(-by, 0) * max(bz, 0)))
    K.m(METAL).blob(c + u * (hy * 0.25) + f * (dz * 1.12), (wx * 0.14, wx * 0.14, dz * 0.1), snap, p=2.2, k=3,
                    frame=(s, u, f), gloss=0.9)


def folds(joints, depth=0.004, ring=False, width=0.03):
    """A bump(u, a) for a skin: soft creases round the joints at ``joints`` [(u, the angle the bend's inside faces),
    ...]. ``ring``: ribs all the way round (a rubber suit's bellows) rather than only on the inside of the bend."""
    def bump(u, a):
        out = 0.0
        for u0, inside in joints:
            g = math.exp(-((u - u0) / (width * 2.2)) ** 2)
            if g < 0.01:
                continue
            k = 1.0 if ring else max(math.cos(math.radians(a - inside)), 0.0) ** 1.5
            out += depth * g * k * math.cos((u - u0) / width * math.pi)
        return out
    return bump


# --- the small hardware on the weapons --------------------------------------------------------------------------------
GUN_BODY = {"dozer": (0.075, 0.035, 0.2, 0.1), "caldera": (0.06, 0.03, 0.14, 0.07), "flint": (0.03, 0.012, 0.12, 0.045),
            "wren": (0.03, 0.02, 0.1, 0.05), "nitra": (0.08, 0.03, 0.11, 0.08), "tonic": (0.03, 0.015, 0.1, 0.042),
            "beacon": (0.03, 0.014, 0.12, 0.045)}  # receiver half width, middle height, middle depth, half height


def gun_detail(K, hid, P, dark, metal=(150, 156, 168)):
    """What makes a weapon read close up: a trigger and its guard, screws along the receiver, and a sight."""
    hw, yc, zc, hh = GUN_BODY[hid]
    K.m(METAL)
    # the trigger guard: a loop under the receiver in front of the grip
    K.tube([P(0, -0.012, -0.004), P(0, -0.05, 0.004), P(0, -0.058, 0.03), P(0, -0.052, 0.062), P(0, yc - hh + 0.004, 0.07)],
           [0.0045] * 5, dark, n=8, gloss=0.6)
    K.blob(P(0, -0.034, 0.032), (0.004, 0.015, 0.006), metal, p=2.4, k=3, rot=(0.35, 0, 0), gloss=0.8)  # the trigger
    for sx in (-1, 1):  # screws, two on each side of the receiver
        for dz in (-0.55, 0.55):
            K.blob(P(sx * (hw + 0.002), yc, zc + dz * zc * 0.8), (0.003, 0.0065, 0.0065), metal, p=2.2, k=3, gloss=0.9)
    if hid in ("wren", "tonic", "beacon", "nitra"):  # a notch sight at the back of the top
        K.blob(P(0, yc + hh + 0.008, zc - zc * 0.85), (0.012, 0.007, 0.006), dark, p=4.0, k=3,
               deform=lambda bx, by, bz: (bx, by - 0.9 * max(0.0, 0.35 - abs(bx)) * max(by, 0), bz))
