"""What the table looks like from one seat, moment by moment: no Qt and no graphics here, only numbers for gfx.py.

The 24 cards are physical objects that keep their identity: each has a place it belongs (a slot: a seat's hand, the
middle of the table, a won trick's stack, the kitty), and glides there on a short arc when the slot changes. A card
whose face this seat may not know is drawn with its back on both sides. The game's events (from table.py, the same
events a client receives online) move cards between slots; ``sync`` lays everything out at once from a view (a saved
game, a late join, or when the picture and the view disagree).

The players are rigid parts (put together by avatar.py from assets/src/parts.py's modules) posed every frame: they breathe, turn their heads to whoever is
playing, hold their cards fanned with the backs to you, reach out to play (their hand follows the card to the table),
knock to pass, gather the tricks they win and react to the end of a hand. Each is a character put together by
avatar.py (``set_look``). You are the camera, at the bottom; your own hands, in your sleeves, hold your cards in front of
you. Seats are drawn relative to yours: the one to your left plays after you. Between hands the camera rises to show
the whole table, you in your chair too; ``mode = "creator"`` shows one character alone in the North chair, the camera
turning round them (the character creator, and the portraits of the cards that pick characters)."""

from __future__ import annotations

import math
import random

import numpy as np

from . import rooms, rules
from .cardart import BACK, CHIP, TOKEN

F32 = np.float32
TABLE_Y = 0.76
CARD_W, CARD_H = 0.064, 0.09
CHAIR_R = 0.84
TABLE_SCALE = 1.3  # cards lying on the table are drawn this much larger than held ones (they read from across it)
EYE = (0.0, 1.3, 1.02)  # your eye, with you at +z
PITCH = math.radians(-24.0)
FOV = math.radians(56.0)
# where the seats are round the table, seen from yours: the two beside you sit a little toward the far side, so they
# are in view without turning (nobody notices twelve degrees at a round table)
ANGLE = (0.0, math.radians(-105.0), math.radians(-180.0), math.radians(-255.0))
HIP = (0.0, 0.54, -0.03)
WAIST = (0.0, 0.59, -0.05)
NECK = 0.47
UA, FA = 0.27, 0.25
TABLE_R = 0.62  # the table top's radius
REACH = 0.93 * (UA + FA)  # the farthest a wrist goes from its shoulder (the elbow never locks straight)
CLOTH = TABLE_Y + 0.009  # the table's top
HAND_UP = 0.058  # a wrist over the table stays this far above the cloth (the hand's own thickness, and a little air)
OV_EYE = (1.7, 1.62, -1.95)  # the camera over the table between hands (it looks at OV_AT), under the lamp's shade
OV_AT = (0.0, 0.74, 0.1)
OV_LIFT = 1.6  # the room's fill light at the overview (x the usual): faces turned away from the lamp still show
FP_PIV = (0.43, 0.36)  # my fan's pivot: ahead of my eyes, below them
FP_GRIP = (0.14, 0.065, -0.012)  # my hands on my fan: wrist along the outer card, out past its side, toward my eyes
# (behind the cards, so they hide none; they show round the fan's sides, the sleeves below it)
FP_ELBOW = (0.2, 0.25, 1.0)  # my elbows from my wrists while I hold the fan: back, down and out (the sleeves show)
FP_HAND = 0.85  # my own hands a little smaller (so near the eyes, the full size hides the cards)
OV_BODY = 0.35  # how far the camera has left your eyes before your whole body is drawn (before, it is inside your head)
# the view from straight above the table (V): your cards stay at the bottom of the picture, in front of the camera
TOP_EYE = (0.0, 2.37, 0.24)
TOP_F = (0.0, -1.0, -0.02)  # (a hair off straight down: "up" on the screen is the far side of the table)
TOP_FOV = math.radians(60.0)
TOP_GROW = 0.45  # cards on the table are drawn this much larger again, seen from up there
TOP_LIFT = 1.25  # the room's fill light from above (x the usual)
LAMP_UP = 1.25  # m the lamp is drawn raised from above, out of the way (its light stays where it is)
# the deal: the packets go round the table one after another, 3-2 then 2-3 (rules.py), as at a real table
DEAL_START, DEAL_CARD, DEAL_PACKET, DEAL_FLY = 0.6, 0.08, 0.42, 0.5
TRICK_HOLD = 1.6  # s a finished trick lies there, its last card down and the winner's marked, before it is gathered
CREATOR_AT = np.array([0.0, 1.02, -CHAIR_R])  # what the creator's camera turns round: the North chair's sitter


# --- small maths -------------------------------------------------------------------------------------------------------

def _n(v):  # noqa: ANN001, ANN202
    v = np.asarray(v, float)
    d = math.sqrt(float(v @ v))
    return v / d if d > 1e-9 else v


def ease(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def quat(r, u, n) -> np.ndarray:  # noqa: ANN001 - unit axes of a card: right, up, front
    m = np.column_stack([r, u, n])
    tr = m[0, 0] + m[1, 1] + m[2, 2]
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        q = [0.25 * s, (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s]
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        q = [(m[2, 1] - m[1, 2]) / s, 0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s]
    elif m[1, 1] > m[2, 2]:
        s = math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        q = [(m[0, 2] - m[2, 0]) / s, (m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s]
    else:
        s = math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        q = [(m[1, 0] - m[0, 1]) / s, (m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s]
    return _n(q)


def axes(q) -> tuple:  # noqa: ANN001
    w, x, y, z = q
    r = np.array([1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)])
    u = np.array([2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x)])
    n = np.array([2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)])
    return r, u, n


def slerp(a, b, t: float) -> np.ndarray:  # noqa: ANN001
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = float(a @ b)
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        return _n(a + (b - a) * t)
    th = math.acos(min(d, 1.0))
    s = math.sin(th)
    return (a * math.sin((1 - t) * th) + b * math.sin(t * th)) / s


def rot_y(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rot_x(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rot_z(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def mat4(R, t) -> np.ndarray:  # noqa: ANN001
    m = np.eye(4)
    m[:3, :3] = R
    m[:3, 3] = t
    return m


def look(eye, fwd, up, fov: float, aspect: float, near: float = 0.04, far: float = 12.0) -> np.ndarray:  # noqa: ANN001
    F = _n(fwd)
    R = _n(np.cross(F, up))
    U = np.cross(R, F)
    view = np.eye(4)
    view[0, :3], view[1, :3], view[2, :3] = R, U, -F
    view[:3, 3] = -(view[:3, :3] @ np.asarray(eye, float))
    ty = math.tan(fov / 2)
    proj = np.zeros((4, 4))
    proj[0, 0], proj[1, 1] = 1.0 / (ty * aspect), 1.0 / ty
    proj[2, 2], proj[2, 3], proj[3, 2] = (far + near) / (near - far), 2 * far * near / (near - far), -1.0
    return proj @ view


# --- where things are --------------------------------------------------------------------------------------------------

def sdir(d: int) -> np.ndarray:
    """From the middle of the table toward the seat seen at place ``d`` (0 you, 1 your left, 2 across, 3 right)."""
    a = ANGLE[d % 4]
    return np.array([math.sin(a), 0.0, math.cos(a)])


def sright(d: int) -> np.ndarray:
    """That seat's own right hand, as it faces the middle."""
    f = -sdir(d)
    return np.array([-f[2], 0.0, f[0]])


def chair_rot(d: int) -> np.ndarray:
    return rot_y(ANGLE[d % 4] + math.pi)


def chair_mat(d: int) -> np.ndarray:
    return mat4(chair_rot(d), sdir(d) * CHAIR_R)


def flat(p, up_dir, face_up: bool = True, jitter: float = 0.0) -> tuple:  # noqa: ANN001
    """A card lying on the table at p, its top toward ``up_dir`` (the reader looks from the other side)."""
    u = _n(np.array([up_dir[0], 0.0, up_dir[2]]))
    if jitter:
        u = rot_y(jitter) @ u
    n = np.array([0.0, 1.0, 0.0]) if face_up else np.array([0.0, -1.0, 0.0])
    r = np.cross(u, n)
    return np.asarray(p, float), quat(r, u, n)


class Card:
    __slots__ = ("arc", "dim", "dur", "face", "glow", "idx", "p", "p0", "p1", "q", "q0", "q1", "size", "slot", "t0",
                 "follow")

    def __init__(self, idx: int) -> None:
        self.idx = idx
        self.face = BACK  # the layer of its front: the card if this seat knows it, else the back
        self.slot: tuple = ("deck", idx)
        self.p = np.array([0.0, TABLE_Y + 0.001, 0.0])
        self.q = quat(np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, -1.0, 0]))
        self.p0, self.q0, self.p1, self.q1 = self.p, self.q, self.p, self.q
        self.t0, self.dur, self.arc = 0.0, 0.0, 0.0
        self.dim, self.glow = 1.0, 0.0
        self.follow = -1  # a seat whose hand carries the card while it flies
        self.size = TABLE_SCALE


class Body:
    """One player at the table: where its head looks and what its arms are doing."""

    def __init__(self, seat: int) -> None:
        self.seat = seat
        self.key = ""  # the character's mesh (gfx), and the part seen in first person
        self.fp = ""
        self.sh, self.sh_y, self.neck = 0.185, 0.405, NECK  # shoulders' half-width and height, the head's joint
        self.col2 = (0.5, 0.5, 0.5)  # the second colour of the top's pattern
        self.phase = random.Random(seat * 31).uniform(0, 6.28)
        self.yaw = 0.0
        self.pitch = -0.25
        self.look_at: np.ndarray | None = None
        self.reach: tuple | None = None  # (t0, duration, kind, card object or a point)
        self.react: tuple | None = None  # (t0, +1 won / -1 lost)
        self.nod: float = -9.0
        self.dim = 1.0
        self.out = False
        self.hands: tuple = (np.zeros(3), np.zeros(3))  # world wrists (left, right) last frame
        self.mats = np.zeros(9 * 16, F32)
        self.head = np.zeros(3)


def _rows(*cols) -> np.ndarray:
    """Particles as rows of eight (x, y, z, size, r, g, b, a) from columns, each an array or one value for all."""
    n = max(np.size(c) for c in cols)
    return np.column_stack([np.broadcast_to(np.asarray(c, F32), (n,)) for c in cols])


class Scene:
    def __init__(self, me: int = 0) -> None:
        self.me = me
        self.t = 0.0
        self.cards = [Card(i) for i in range(24)]
        self.bodies = [Body(s) for s in range(4)]
        self.dealer = 0
        self.trump = -1
        self.maker = -1
        self.out = -1
        self.hand: list = []  # my cards, left to right
        self.counts = [0, 0, 0, 0]
        self.hover = -1  # the index in my hand under the pointer
        self.legal: set = set()  # my cards that may be played now (empty: all look playable)
        self.hint = -1
        self.look = [0.0, 0.0]  # head turn (yaw, pitch) now
        self.look_goal = [0.0, 0.0]
        self.aspect = 16 / 9
        self.trick_jitter = [0.0, 0.0, 0.0, 0.0]
        self.rng = random.Random(5)
        self.won_n = [0, 0, 0, 0]
        self.chip_d = 0
        self.serial = 0
        self.alone = False
        self.cam_R = np.array([1.0, 0, 0])
        self.cam_U = np.array([0, 1.0, 0])
        self.cam_F = np.array([0, 0, -1.0])
        self.eye = np.array(EYE)
        self._vp = np.eye(4)
        self.vw, self.vh = 1280.0, 720.0
        self.turn = -1
        self.deal_until = 0.0
        self.mode = "play"  # or "creator": one character in the North chair, the camera turning round them
        self.room = rooms.DEFAULT  # where the table is (rooms.py)
        self._fx_room = ""
        self._fx_seed: dict = {}
        self.orbit = [0.35, 0.12, 1.35, 0.3, 0.0]  # creator: yaw, pitch, distance, how far right, how high
        self.ov = 0.0  # 0 your own eyes .. 1 the view over the table (between hands)
        self.ov_goal = 0.0
        self.top = 0.0  # 0 your own eyes .. 1 straight above the table (the player's choice)
        self.top_goal = 0.0
        self.fov = FOV
        self.pending: list = []  # (when, card, slot, duration, arc): moves that wait for the card to land first
        self.take: tuple | None = None  # the trick being shown: (winner, its card, when it lay still, when gathered)
        self.gather_end = 0.0
        self.sources: dict = {}  # mesh key -> rows (gfx uploads the ones it lacks)
        self.fp_R, self.fp_U, self.fp_F = self.cam_R, self.cam_U, self.cam_F
        self.fp_eye = np.array(EYE)
        self._camera()

    # --- seats seen from here ------------------------------------------------------------------------------------------

    def pos(self, seat: int) -> int:
        return (seat - self.me) % 4

    def set_look(self, seat: int, info: dict) -> None:
        """The character in ``seat`` (avatar.build's result)."""
        b = self.bodies[seat]
        b.key, b.fp = info["key"], info["key"] + ":fp"
        b.sh, b.sh_y, b.neck, b.col2 = info["sh"], info["sh_y"], info["neck"], tuple(info["col2"])
        self.sources = {k: v for k, v in self.sources.items() if any(k in (o.key, o.fp) for o in self.bodies)}
        self.sources[b.key], self.sources[b.fp] = info["rows"], info["fp"]

    # --- the slots ---------------------------------------------------------------------------------------------------------

    def _hand_pose(self, i: int, n: int, lift: float = 0.0) -> tuple:
        """Card i of my n, held in front of me (it moves with my head)."""
        R, U, F = self.fp_R, self.fp_U, self.fp_F
        t = math.radians(24)
        ut = U * math.cos(t) + F * math.sin(t)
        nrm = np.cross(R, ut)
        piv = self.fp_eye + F * FP_PIV[0] - U * FP_PIV[1]
        th = math.radians((i - (n - 1) / 2) * 7.5)
        ui = ut * math.cos(th) + R * math.sin(th)
        ri = R * math.cos(th) - ut * math.sin(th)
        p = piv + ui * (0.2 + lift) + nrm * (0.0016 * i + lift * 0.4)
        return p, quat(ri, ui, nrm)

    def _fan_pose(self, seat: int, i: int, n: int) -> tuple:
        """Card i of a player's n, fanned in their hands, the backs toward the table."""
        d = self.pos(seat)
        M = chair_rot(d)
        base = sdir(d) * CHAIR_R
        piv = base + M @ np.array([0.01, 0.83, 0.25])
        face = _n(M @ np.array([0.0, 0.62, -0.78]))  # toward the player's eyes
        side = M @ np.array([-1.0, 0.0, 0.0])  # their right, as they look at the cards
        up = _n(np.cross(face, side))
        r0 = np.cross(up, face)
        th = math.radians((i - (n - 1) / 2) * 11.0)
        ui = up * math.cos(th) + r0 * math.sin(th)
        ri = r0 * math.cos(th) - up * math.sin(th)
        p = piv + ui * 0.055 + face * (0.0012 * i)
        return p, quat(ri, ui, face)

    def _down_pose(self, seat: int, i: int) -> tuple:
        """Cards put face down in front of a player who sits this hand out."""
        d = self.pos(seat)
        p = sdir(d) * 0.44 + np.array([0.0, TABLE_Y + 0.0008 * (i + 1), 0.0]) + sright(d) * 0.004 * i
        return flat(p, -sdir(d), False, 0.03 * i)

    def _trick_pose(self, seat: int, order: int) -> tuple:
        d = self.pos(seat)
        p = sdir(d) * 0.19 + np.array([0.0, TABLE_Y + 0.0012 * (order + 1), 0.0])
        turn = self.trick_jitter[seat]
        if self.top > 0.0:  # from above, every card turns to read the right way up for you
            u = -sdir(d)
            a = (math.pi - math.atan2(u[0], u[2]) + math.pi) % (2 * math.pi) - math.pi
            turn += (a - turn) * ease(self.top)
        return flat(p, -sdir(d), True, turn)

    def _won_pose(self, seat: int, k: int, j: int) -> tuple:
        d = self.pos(seat)
        p = sdir(d) * 0.44 + sright(d) * 0.15 + np.array([0.0, TABLE_Y + 0.0009 + k * 0.0034 + j * 0.0007, 0.0])
        up = sdir(d) if k % 2 == 0 else sright(d)  # the tricks cross one another, so they can be counted
        return flat(p, up, False, 0.04 * ((k * 7 + j * 3) % 5 - 2) * 0.5)

    def _kitty_pose(self, i: int) -> tuple:
        d = self.pos(self.dealer)
        p = sdir(d) * 0.35 - sright(d) * 0.09 + np.array([0.0, TABLE_Y + 0.0009 * (i + 1), 0.0])
        return flat(p, -sdir(d), False, 0.02 * (i % 3 - 1))

    def _up_pose(self) -> tuple:
        d = self.pos(self.dealer)
        p = sdir(d) * 0.3 - sright(d) * 0.09 + np.array([0.0, TABLE_Y + 0.006, 0.0])
        return flat(p, np.array([0.0, 0.0, -1.0]), True, 0.06)  # turned so you can read it

    def _deck_pose(self, i: int) -> tuple:
        d = self.pos(self.dealer)
        p = sdir(d) * 0.4 + np.array([0.0, TABLE_Y + 0.0008 * (i + 1), 0.0])
        return flat(p, -sdir(d), False, 0.0)

    def pose_of(self, slot: tuple) -> tuple:
        k = slot[0]
        if k == "hand":
            seat, i, n = slot[1], slot[2], slot[3]
            if seat == self.me:
                return self._hand_pose(i, n, 0.022 if i == self.hover else 0.0)
            return self._fan_pose(seat, i, n)
        if k == "down":
            return self._down_pose(slot[1], slot[2])
        if k == "trick":
            return self._trick_pose(slot[1], slot[2])
        if k == "won":
            return self._won_pose(slot[1], slot[2], slot[3])
        if k == "kitty":
            return self._kitty_pose(slot[1])
        if k == "up":
            return self._up_pose()
        return self._deck_pose(slot[1] if len(slot) > 1 else 0)

    def order(self, cards: list) -> list:
        """My cards as I would hold them: suits in alternating colours, trump (with the left bower) at the right."""
        tr = self.trump if 0 <= self.trump < 4 else -1
        rank_of = {3: 0, 2: 1, 0: 2, 1: 3}  # spades, hearts, clubs, diamonds

        def key(c: int) -> tuple:
            s = rules.eff_suit(c, tr) if tr >= 0 else rules.suit(c)
            return (1 if s == tr else 0, rank_of[s], rules.power(c, tr, s) if tr >= 0 else rules.rank(c))

        return sorted((int(c) for c in cards), key=key)

    # --- moving cards ----------------------------------------------------------------------------------------------------

    def move(self, c: Card, slot: tuple, delay: float = 0.0, dur: float = 0.42, arc: float = 0.06,
             follow: int = -1) -> None:
        c.p0, c.q0 = c.p.copy(), c.q.copy()
        c.slot = slot
        c.t0, c.dur, c.arc = self.t + delay, dur, arc
        c.follow = follow

    def snap(self, c: Card, slot: tuple) -> None:
        c.slot = slot
        c.p, c.q = self.pose_of(slot)
        c.dur = 0.0
        c.t0 = self.t
        c.p0, c.q0 = c.p, c.q

    def _relayout_hand(self, seat: int, dur: float = 0.3) -> None:
        held = [c for c in self.cards if c.slot[0] == "hand" and c.slot[1] == seat]
        if seat == self.me:
            order = {f: i for i, f in enumerate(self.hand)}
            held.sort(key=lambda c: order.get(c.face, 99))
        else:
            held.sort(key=lambda c: c.slot[2])
        n = len(held)
        for i, c in enumerate(held):
            new = ("hand", seat, i, n)
            if c.slot != new:
                started = self.t >= c.t0 + c.dur
                c.slot = new
                if started:
                    self.move(c, new, dur=dur, arc=0.0)

    def held(self, seat: int) -> list:
        out = [c for c in self.cards if c.slot[0] == "hand" and c.slot[1] == seat]
        out.sort(key=lambda c: c.slot[2])
        return out

    # --- the game's events -------------------------------------------------------------------------------------------------

    def event(self, ev: dict, view: dict) -> None:
        """One event, as the table told it (``view``: this seat's view after it)."""
        k = ev.get("k")
        self.serial = max(self.serial, int(ev.get("i", 0) or 0))
        if k in ("turn_down", "pickup", "discard", "play_start"):
            self._flush(True)  # (a deal's flights still waiting start now, so this event's moves come after them)
        if k == "deal":
            self._deal(ev, view)
        elif k == "bid":
            seat = ev.get("seat", -1)
            if 0 <= seat < 4:
                b = self.bodies[seat]
                if ev.get("say") == "Pass":
                    if seat != self.me:
                        b.reach = (self.t, 0.5, "knock", None)
                else:
                    b.nod = self.t
        elif k == "turn_down":
            for c in self.cards:
                if c.slot[0] == "up":
                    self.move(c, ("kitty", 3), dur=0.5, arc=0.04)
            self._restack_kitty()
        elif k == "pickup":
            self._pickup(ev, view)
        elif k == "discard":
            self._discard(ev, view)
        elif k == "play_start":
            self.trump, self.maker, self.out, self.alone = ev.get("trump", -1), ev.get("maker", -1), ev.get("out", -1), \
                bool(ev.get("alone"))
            self.hand = self.order(self.hand)
            self._relayout_hand(self.me)
            if 0 <= self.out < 4:
                self.bodies[self.out].out = True
                for i, c in enumerate(self.held(self.out)):
                    if self.out != self.me:
                        c.face = BACK
                    self.move(c, ("down", self.out, i), delay=0.15 + i * 0.06, dur=0.45)
                if self.out == self.me:
                    self.hand = []
            for c in self.cards:  # the up-card left lying (its dealer sits out) goes face down
                if c.slot[0] == "up":
                    self.move(c, ("kitty", 3), dur=0.5, arc=0.04)
        elif k == "play":
            self._play(ev, view)
        elif k == "trick":
            self._gather(ev)
        elif k == "hand":
            team = ev.get("team", -1)
            for b in self.bodies:
                if b.seat != self.me and team in (0, 1):
                    b.react = (max(self.t + 0.6, self.gather_end), 1 if rules.team(b.seat) == team else -1)


    def _deal(self, ev: dict, view: dict) -> None:
        self.dealer = int(ev.get("dealer", 0)) % 4
        self.trump = self.maker = self.out = -1
        self.alone = False
        self.won_n = [0, 0, 0, 0]
        for b in self.bodies:
            b.out, b.dim, b.react = False, 1.0, None
        self.trick_jitter = [self.rng.uniform(-0.25, 0.25) for _ in range(4)]
        self.hand = self.order(view.get("hand", []))
        self._flush(True)
        self.take = None
        for i, c in enumerate(self.cards):
            c.face = BACK
            c.glow = 0.0
            c.dim = 1.0
            self.move(c, ("deck", i), dur=0.35, arc=0.03)
        # the packets, in the order they are dealt (a packet's cards close together, a pause between packets)
        at, t = 0, DEAL_START
        packets = []  # (when it leaves the deck, to whom, how many): the dealer's hands follow them
        held = {s: 0 for s in range(4)}
        mine = list(self.hand)
        for seat, n in ev.get("packets", []):
            if not (0 <= seat < 4) or not 0 < n <= 5:
                continue
            packets.append((self.t + t, seat, n))
            for _ in range(n):
                if at >= 20:
                    break
                c = self.cards[23 - at]
                if seat == self.me and mine:
                    c.face = mine.pop(0)
                # (queued, not delayed: a delayed move would leave from where the card lies now, not from the deck)
                self.pending.append((self.t + t, c, ("hand", seat, held[seat], 5), DEAL_FLY, 0.08))
                held[seat] += 1
                at += 1
                t += DEAL_CARD
            t += DEAL_PACKET
        for i in range(4):  # what is left of the deck is the kitty, its top card turned up
            self.pending.append((self.t + t - 0.2, self.cards[3 - i], ("kitty", i), 0.3, 0.0))
        up = self.cards[0]
        up.face = int(ev.get("up", 0)) % 24
        self.pending.append((self.t + t + 0.15, up, ("up",), 0.55, 0.05))
        self.deal_until = self.t + t + 0.75
        packets.append((self.t + t + 0.05, "up", 1))
        self.bodies[self.dealer].reach = (self.t + DEAL_START - 0.45, t + 0.95 - DEAL_START, "deal", packets)

    def skip_deal(self) -> bool:
        """The deal finished at once (a click or Space while it runs). False when no deal is running."""
        if self.t >= self.deal_until:
            return False
        self._flush(True)
        for c in self.cards:
            c.dur = 0.0  # (each card is put in its place on the next update)
        self.bodies[self.dealer].reach = None
        self.deal_until = self.t
        return True

    def _restack_kitty(self) -> None:
        ks = [c for c in self.cards if c.slot[0] == "kitty"]
        ks.sort(key=lambda c: c.slot[1])
        for i, c in enumerate(ks):
            if c.slot != ("kitty", i):
                c.slot = ("kitty", i)
                if self.t >= c.t0 + c.dur:
                    self.move(c, ("kitty", i), dur=0.2, arc=0.0)

    def _pickup(self, ev: dict, view: dict) -> None:
        seat = int(ev.get("seat", self.dealer))
        for c in self.cards:
            if c.slot[0] == "up":
                n = len(self.held(seat))
                if seat == self.me:
                    self.hand = self.order(view.get("hand", self.hand))
                self.move(c, ("hand", seat, n, n + 1), dur=0.55, arc=0.08)
                if seat != self.me:
                    c.face = BACK
                self._relayout_hand(seat)
                self.bodies[seat].reach = (self.t, 0.6, "take", None)
        self._restack_kitty()

    def _discard(self, ev: dict, view: dict) -> None:
        seat = int(ev.get("seat", self.dealer))
        held = self.held(seat)
        if not held:
            return
        if seat == self.me:
            gone = int(view.get("mine_discard", -1))
            pick = next((c for c in held if c.face == gone), held[-1])
            self.hand = self.order(view.get("hand", []))
        else:
            pick = held[self.rng.randrange(len(held))]
            pick.face = BACK  # which card went is the dealer's secret
        ks = [c for c in self.cards if c.slot[0] == "kitty"]
        self.move(pick, ("kitty", len(ks)), dur=0.5, arc=0.05)
        self._relayout_hand(seat)
        self.bodies[seat].reach = (self.t, 0.55, "lay", pick)

    def _play(self, ev: dict, view: dict) -> None:
        seat, card = int(ev.get("seat", -1)), int(ev.get("card", -1))
        if not (0 <= seat < 4 and 0 <= card < 24):
            return
        held = self.held(seat)
        if not held:
            return
        pick = next((c for c in held if c.face == card), None)
        if pick is None:
            pick = next((c for c in reversed(held) if c.face == BACK), held[-1])
        pick.face = card
        pick.glow = 0.0
        pick.dim = 1.0
        self._flush(True)  # (events came in a rush: the last trick goes to its winner first)
        order = sum(1 for c in self.cards if c.slot[0] == "trick")
        if seat == self.me:
            self.hand = self.order(view.get("hand", [f for f in self.hand if f != card]))
            self.move(pick, ("trick", seat, order), dur=0.36, arc=0.05)
        else:
            self.move(pick, ("trick", seat, order), dur=0.5, arc=0.07, follow=seat)
            self.bodies[seat].reach = (self.t, 0.85, "play", pick)
        self._relayout_hand(seat)
        self.turn = view.get("turn", -1)

    def _gather(self, ev: dict) -> None:
        win = int(ev.get("winner", -1))
        if not 0 <= win < 4:
            return
        self._flush(True)
        k = self.won_n[win]
        self.won_n[win] += 1
        trick = [c for c in self.cards if c.slot[0] == "trick"]
        trick.sort(key=lambda c: c.slot[2])
        # the last card lands first; the trick lies there a moment, the winner's card marked, then it is gathered
        land = max([c.t0 + c.dur for c in trick] + [self.t])
        start = land + TRICK_HOLD
        for j, c in enumerate(trick):
            self.pending.append((start + j * 0.03, c, ("won", win, k, j), 0.45, 0.03))
        self.gather_end = start + 0.45 + 0.03 * len(trick)
        self.take = (win, next((c for c in trick if c.slot[1] == win), None), land, start)
        if win != self.me:
            self.bodies[win].reach = (start - 0.1, 0.7, "gather", None)

    def _flush(self, everything: bool = False) -> None:
        """Start the waiting moves whose time has come (or all of them now)."""
        due = [m for m in self.pending if everything or m[0] <= self.t]
        if not due:
            return
        self.pending = [m for m in self.pending if m not in due]
        for _when, c, slot, dur, arc in due:
            self.move(c, slot, dur=dur, arc=arc)

    def trick_now(self) -> list:
        """The cards lying in the middle now: (seat, card) in the order played."""
        out = sorted((c for c in self.cards if c.slot[0] == "trick"), key=lambda c: c.slot[2])
        return [(c.slot[1], c) for c in out]

    def check(self, view: dict) -> None:
        """If what is drawn and the view disagree (a missed event), lay everything out again from the view."""
        if any(m[2][0] == "hand" for m in self.pending):
            return  # (the deal is still handing cards out: they are not in the hands yet)
        try:
            counts = list(view.get("counts", []))
            if len(counts) != 4:
                return
            if self.out >= 0:
                counts[self.out] = 0
            held = [len(self.held(s)) for s in range(4)]
            mine = sorted(c.face for c in self.held(self.me))
            want = sorted(view.get("hand", [])) if self.me != self.out else []
            if held != counts or (self.me != self.out and mine != want):
                self.sync(view)
        except (TypeError, ValueError):
            self.sync(view)

    # --- laying out from a view ------------------------------------------------------------------------------------------------

    def sync(self, view: dict) -> None:
        """Everything where the view says it is, at once."""
        self.dealer = int(view.get("dealer", 0)) % 4
        self.trump, self.maker, self.out = view.get("trump", -1), view.get("maker", -1), view.get("out", -1)
        self.alone = bool(view.get("alone"))
        self.turn = view.get("turn", -1)
        self.pending.clear()
        self.take = None
        self.hand = self.order(view.get("hand", [])) if self.me != self.out else []
        for b in self.bodies:
            b.out = b.seat == self.out
        free = list(self.cards)
        for c in free:
            c.face, c.glow, c.dim = BACK, 0.0, 1.0

        def take(face: int = BACK) -> Card:
            c = free.pop()
            c.face = face
            return c

        counts = view.get("counts", [0, 0, 0, 0])
        for seat in range(4):
            if seat == self.me and self.me != self.out:
                n = len(self.hand)
                for i, f in enumerate(self.hand):
                    self.snap(take(f), ("hand", seat, i, n))
            elif seat == self.out:
                for i in range(int(counts[seat])):
                    self.snap(take(view["hand"][i] if seat == self.me and i < len(view.get("hand", [])) else BACK),
                              ("down", seat, i))
            else:
                n = int(counts[seat])
                for i in range(n):
                    self.snap(take(), ("hand", seat, i, n))
        for order, (seat, card) in enumerate(view.get("trick", [])):
            self.snap(take(card), ("trick", seat, order))
        self.won_n = [0, 0, 0, 0]
        for p in view.get("played", []):
            win = p[2]
            k = self.won_n[win]
            self.won_n[win] += 1
            for j in range(len(p[1])):
                self.snap(take(), ("won", win, k, j))
        up_showing = view.get("phase") == "bid1" and not view.get("picked")
        rest = len(free)
        for i in range(rest):
            if up_showing and i == rest - 1:
                self.snap(take(view.get("up", 0)), ("up",))
            else:
                self.snap(take(), ("kitty", i))

    # --- the camera, the players, the frame ---------------------------------------------------------------------------------

    def _camera(self) -> None:
        yaw, pitch = self.look[0], PITCH + self.look[1]
        F = _n(np.array([-math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch)]))
        self.fp_F, self.fp_eye = F, np.array(EYE)
        self.fp_R = _n(np.cross(F, [0.0, 1.0, 0.0]))
        self.fp_U = np.cross(self.fp_R, F)
        eye = np.array(EYE)
        if self.mode == "creator":
            a, b, dist, shift, lift = self.orbit
            at = CREATOR_AT + np.array([0.0, lift, 0.0])
            eye = at + dist * np.array([math.sin(a) * math.cos(b), math.sin(b), math.cos(a) * math.cos(b)])
            F = _n(at - eye)
            F = _n(at - _n(np.cross(F, [0.0, 1.0, 0.0])) * shift * dist * 0.62 - eye)
            self.bodies[(self.me + 2) % 4].look_at = eye.copy()  # the sitter looks at you
        elif self.ov > 1e-3:
            e = ease(self.ov)
            eye = eye + (np.array(OV_EYE) - eye) * e
            F = _n(F + (_n(np.array(OV_AT) - np.array(OV_EYE)) - F) * e)
        self.fov = FOV
        if self.top > 1e-3 and self.mode != "creator":  # up over the table; my cards come along in front of me
            e = ease(self.top)
            eye = eye + (np.array(TOP_EYE) - eye) * e
            F = _n(F + (_n(np.array(TOP_F)) - F) * e)
            self.fov = FOV + (TOP_FOV - FOV) * e
            self.fp_eye = self.fp_eye + (eye - self.fp_eye) * e
            self.fp_F = _n(self.fp_F + (F - self.fp_F) * e)
            self.fp_R = _n(np.cross(self.fp_F, [0.0, 1.0, 0.0]))
            self.fp_U = np.cross(self.fp_R, self.fp_F)
        self.cam_F = F
        self.cam_R = _n(np.cross(F, [0.0, 1.0, 0.0]))
        self.cam_U = np.cross(self.cam_R, F)
        self.eye = eye

    def aim(self, fx: float, fy: float) -> None:
        """The pointer at (fx, fy) of the window (0..1): near the edges, the head turns a little toward it."""
        x, y = (fx - 0.5) * 2.0, (fy - 0.5) * 2.0
        sx = math.copysign(1.0, x)
        self.look_goal[0] = -sx * math.radians(30.0) * ease((abs(x) - 0.55) / 0.45) if abs(x) > 0.55 else 0.0
        self.look_goal[1] = math.radians(12.0) * ease((-y - 0.5) / 0.5) if y < -0.5 else 0.0

    def update(self, dt: float) -> None:
        self.t += dt
        k = 1.0 - math.exp(-dt * 4.0)
        for i in range(2):
            self.look[i] += (self.look_goal[i] - self.look[i]) * k
        step = dt / 1.3
        self.ov = min(self.ov + step, self.ov_goal) if self.ov < self.ov_goal else max(self.ov - step, self.ov_goal)
        step = dt / 0.9
        self.top = min(self.top + step, self.top_goal) if self.top < self.top_goal else max(self.top - step,
                                                                                               self.top_goal)
        self._camera()
        self._flush()
        grow = min(1.0, dt * 7.0)
        big = TABLE_SCALE + TOP_GROW * ease(self.top)
        for c in self.cards:
            c.size += ((1.0 if c.slot[0] == "hand" else big) - c.size) * grow
            target_p, target_q = self.pose_of(c.slot)
            if c.dur <= 0 or self.t >= c.t0 + c.dur:
                if c.slot[0] == "hand" and c.slot[1] == self.me:  # my own cards follow softly (the hover lift)
                    c.p = c.p + (target_p - c.p) * min(1.0, dt * 18.0)
                    c.q = slerp(c.q, target_q, min(1.0, dt * 18.0))
                else:
                    c.p, c.q = target_p, target_q
                c.dur = 0.0
                c.follow = -1
                continue
            if self.t < c.t0:
                continue
            u = ease((self.t - c.t0) / c.dur)
            c.p = c.p0 + (target_p - c.p0) * u + np.array([0.0, math.sin(u * math.pi) * c.arc, 0.0])
            c.q = slerp(c.q0, target_q, u)
        for b in self.bodies:
            if self.mode == "creator" and self.pos(b.seat) != 2:
                continue
            if b.seat != self.me or self.away() > OV_BODY:
                self._pose(b)
            else:
                self._pose_fp(b)

    def away(self) -> float:
        """How far the camera has left my eyes (the overview between hands, or the view from above)."""
        return max(self.ov, self.top)

    # --- a player's body ---------------------------------------------------------------------------------------------------

    def _pose(self, b: Body) -> None:
        d = self.pos(b.seat)
        C = chair_mat(d)
        CR = C[:3, :3]
        t = self.t
        breath = math.sin(t * 2 * math.pi / 4.4 + b.phase)
        lean, react_head, react_yaw = 0.0, 0.0, 0.0
        if b.out:
            lean = -0.1
        reach_t = None
        if b.reach is not None:
            t0, dur, kind, what = b.reach
            u = (t - t0) / dur
            if u >= 1.0:
                b.reach = None
            elif u >= 0.0:
                reach_t = (u, kind, what)
        if b.react is not None:
            t0, sign = b.react
            u = (t - t0) / 2.2
            if u >= 1.0:
                b.react = None
            elif u >= 0.0:
                w = math.sin(min(u * 1.6, 1.0) * math.pi) if u < 0.62 else 0.0
                w = math.sin(u * math.pi)
                if sign > 0:
                    lean -= 0.13 * w
                    react_head = 0.2 * w
                else:
                    lean += 0.1 * w
                    react_head = -0.3 * w
                    react_yaw = 0.25 * math.sin(u * 14.0) * w
        if reach_t is not None and reach_t[1] in ("play", "lay", "gather", "take"):
            lean += 0.3 * math.sin(min(reach_t[0], 1.0) * math.pi)
        squash = np.diag([1.0, 1.0 + 0.012 * breath, 1.0 + 0.008 * breath])
        # where the hands want to be (from the shoulders of the torso as it would sit)
        Mt = C @ mat4(rot_x(lean) @ squash, WAIST)
        sh = b.sh
        S_r = (Mt @ np.array([-sh, b.sh_y, -0.005, 1.0]))[:3]
        n_held = len(self.held(b.seat))
        if n_held and not b.out:
            rest_l = C @ np.array([0.03, 0.825, 0.235, 1.0])
            rest_r = C @ np.array([-0.06, 0.815, 0.23, 1.0])
        else:
            rest_l = C @ np.array([0.16, TABLE_Y + 0.05, 0.24, 1.0])
            rest_r = C @ np.array([-0.16, TABLE_Y + 0.05, 0.24, 1.0])
        wl, wr = rest_l[:3], rest_r[:3]
        wl = wl + CR @ np.array([0.0, 0.006 * breath, 0.0])
        busy = 0.0  # how much the right hand is reaching (the shoulders turn toward it)
        if reach_t is not None:
            u, kind, what = reach_t
            w = math.sin(min(u, 1.0) * math.pi)
            if kind == "play" and isinstance(what, Card):
                # the hand carries the card as far as it reaches, lets it go, and comes back
                tp = self._trick_pose(b.seat, 0)[0]
                if u < 0.6:
                    wr = what.p - _n(what.p - S_r) * 0.07 + np.array([0.0, 0.012, 0.0])
                else:
                    goal = tp - _n(tp - S_r) * 0.07
                    wr = goal + (wr - goal) * ease((u - 0.6) / 0.4)
                busy = w
            elif kind == "knock":
                tap = C @ np.array([-0.1, TABLE_Y + 0.05, 0.27, 1.0])
                wr = wr + (tap[:3] - wr) * min(w * 2.0, 1.0) + np.array([0.0, 0.04 * abs(math.sin(u * math.pi * 4)), 0.0])
            elif kind in ("lay", "take", "gather"):
                if kind == "gather":  # the near side of the trick, toward the winner
                    spot = sdir(self.pos(b.seat)) * 0.16
                else:
                    spot = sdir(self.pos(self.dealer)) * 0.35
                spot = spot + np.array([0.0, TABLE_Y + 0.05, 0.0])
                goal = spot - _n(spot - S_r) * 0.08
                wr = wr + (goal - wr) * w
                busy = w
            elif kind == "deal" and b.reach is not None:
                t0, dur = b.reach[0], b.reach[1]
                inn = min(ease((t - t0) / 0.45), ease((t0 + dur - t) / 0.45))
                gl, gr = self._deal_hands(b.seat, t, what)
                wl = wl + (gl - wl) * inn
                wr = wr + (gr - wr) * inn
                lean += 0.12 * inn
                busy = 0.6 * inn
        if b.react is not None and b.react[1] > 0 and not n_held:
            u = (t - b.react[0]) / 2.2
            if 0 <= u < 1:
                wr = wr + np.array([0.0, 0.18, 0.0]) * math.sin(u * math.pi) + CR @ np.array([0.0, 0.0, -0.05]) * math.sin(u * math.pi)
        # a far reach: the torso leans further and turns toward it, so the arm never goes past its length
        twist = 0.0
        if busy > 0.0:
            loc = CR.T @ (wr - (C[:3, 3] + CR @ np.array([-sh, 0.0, 0.0])))
            twist = max(-0.32, min(0.32, 0.4 * math.atan2(loc[0], max(loc[2], 0.05)))) * busy
            need = float(np.linalg.norm(wr - S_r)) - REACH
            if need > 0.0:
                lean += min(need / (b.sh_y * 0.9), 0.32)
        T = mat4(rot_y(twist) @ rot_x(lean) @ squash, WAIST)
        Mt = C @ T
        # where to look: whoever is playing (or the cards in their own hand)
        tgt = b.look_at
        if self.turn == b.seat and not b.out or b.seat == self.me and self.top > 0.0:  # (me, from above: at my hands)
            tgt = Mt[:3, :3] @ np.array([0.0, 0.32, 0.3]) + Mt[:3, 3]
        elif 0 <= self.turn < 4:
            tgt = sdir(self.pos(self.turn)) * 0.95 + np.array([0.0, 1.1, 0.0])
            if self.turn == self.me:
                tgt = np.array(EYE) - np.array([0.0, 0.05, 0.0])
        if tgt is None:
            tgt = np.array([0.0, TABLE_Y, 0.0])
        head_base = Mt @ np.array([0.0, b.neck + 0.12, 0.0, 1.0])
        loc = np.linalg.inv(Mt[:3, :3]) @ (tgt - head_base[:3])
        yaw_goal = max(-1.0, min(1.0, math.atan2(loc[0], max(loc[2], 0.05))))
        pitch_goal = max(-0.55, min(0.35, math.atan2(loc[1], math.hypot(loc[0], loc[2]))))
        if b.out:
            yaw_goal *= 0.5
        kk = 1.0 - math.exp(-1.0 / 60.0 * 5.0)
        b.yaw += (yaw_goal - b.yaw) * kk
        b.pitch += (pitch_goal - b.pitch) * kk
        nod = 0.0
        if 0.0 <= t - b.nod < 0.6:
            nod = 0.22 * math.sin((t - b.nod) / 0.6 * math.pi * 2)
        H = Mt @ mat4(rot_y(b.yaw + react_yaw + 0.03 * math.sin(t * 0.7 + b.phase))
                      @ rot_x(-(b.pitch + react_head) - nod + 0.02 * breath), (0.0, b.neck, 0.0))
        b.head = (H @ np.array([0.0, 0.13, 0.0, 1.0]))[:3]
        legs = C @ mat4(np.eye(3), HIP)
        # the arms: the left holds the cards, the right helps, reaches, knocks
        S_l = (Mt @ np.array([sh, b.sh_y, -0.005, 1.0]))[:3]
        S_r = (Mt @ np.array([-sh, b.sh_y, -0.005, 1.0]))[:3]
        lat = Mt[:3, :3] @ np.array([1.0, 0.0, 0.0])
        fwd = Mt[:3, :3] @ np.array([0.0, 0.0, 1.0])
        lat, fwd = _n(lat), _n(fwd)
        mats = [legs, Mt, H]
        hands = []
        for S, W, side in ((S_l, wl, 1.0), (S_r, wr, -1.0)):
            W, d = self._wrist(S, W)
            pole = lat * side * 0.6 - np.array([0.0, 1.0, 0.0]) * 0.7 - fwd * 0.2
            E = self._ik(S, W, pole)
            up = self._bone(S, E, lat, False)
            fore = self._follow(up, E, _n(E - W))
            hand = self._follow(fore, W, -d)
            if side > 0:
                hand[:3, 0] = -hand[:3, 0]
                hand[:3, 2] = np.cross(hand[:3, 0], hand[:3, 1])
            mats += [up, fore, hand]
            hands.append(W)
        b.hands = (hands[0], hands[1])
        b.mats = np.concatenate([m.astype(F32).reshape(-1) for m in mats])

    def _deal_hands(self, seat: int, t: float, packets) -> tuple:  # noqa: ANN001
        """The dealer's wrists at time t: the left holds the deck, the right takes each packet off it and sends it to
        its player (a short push toward them and back), then turns the up-card."""
        d = self.pos(seat)
        deck = sdir(d) * 0.4 + np.array([0.0, TABLE_Y + 0.05, 0.0])
        right = sright(d)
        home_r = deck + right * 0.05 + sdir(d) * 0.05
        home_l = deck - right * 0.07 + sdir(d) * 0.07
        gr = home_r
        for ts, who, n in packets or ():
            a = ts - 0.16
            z = ts + max(n - 1, 0) * DEAL_CARD + 0.26
            if not a <= t <= z:
                continue
            bump = 0.5 - 0.5 * math.cos(2.0 * math.pi * (t - a) / (z - a))
            if who == "up":
                tgt = self._up_pose()[0] + np.array([0.0, 0.05, 0.0])
                gr = home_r + (tgt - home_r) * bump
            else:
                to = sdir(self.pos(who)) * 0.55 + np.array([0.0, TABLE_Y + 0.05, 0.0]) - deck
                to[1] = 0.0
                far = 0.06 if who == seat else 0.17
                gr = home_r + _n(to) * far * bump + np.array([0.0, 0.03 * bump, 0.0])
            break
        return home_l, gr

    @staticmethod
    def _wrist(S, W) -> tuple:  # noqa: ANN001
        """A wrist goal made possible: within the arm's reach of its shoulder and, over the table, above the cloth.
        Also the hand's direction (along the forearm, a little down, never down into the cloth)."""
        W = np.asarray(W, float).copy()
        if math.hypot(W[0], W[2]) < TABLE_R + 0.08:
            W[1] = max(W[1], CLOTH + HAND_UP)
        v = W - S
        dist = float(np.linalg.norm(v))
        if dist > REACH:
            W = S + v * (REACH / dist)
        d = _n(np.array([v[0], 0.0, v[2]])) if abs(v[0]) + abs(v[2]) > 1e-6 else np.array([0.0, 0.0, 1.0])
        d = _n(d - np.array([0.0, 0.18, 0.0]))
        return W, d

    @staticmethod
    def _follow(parent, at, y) -> np.ndarray:  # noqa: ANN001
        """The next bone's frame: the parent's turned the least way that brings its axis onto ``y`` (so the forearm
        and the hand roll with the arm and never flip)."""
        y0 = parent[:3, 1]
        ax = np.cross(y0, y)
        sn = float(np.linalg.norm(ax))
        cs = float(y0 @ y)
        x0 = parent[:3, 0]
        if sn > 1e-9:
            k = ax / sn
            x = x0 * cs + np.cross(k, x0) * sn + k * float(k @ x0) * (1.0 - cs)
        else:
            x = x0
        x = _n(x - y * float(x @ y))
        m = np.eye(4)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, np.cross(x, y), at
        return m

    def _pose_fp(self, b: Body) -> None:
        """My own forearms and hands, seen from my eyes: holding my cards (else resting on the table's edge)."""
        C = chair_mat(0)
        R, U, F = self.fp_R, self.fp_U, self.fp_F
        t = math.radians(24)
        ut = U * math.cos(t) + F * math.sin(t)
        nrm = np.cross(R, ut)
        piv = self.fp_eye + F * FP_PIV[0] - U * FP_PIV[1]
        breath = 0.004 * math.sin(self.t * 2 * math.pi / 4.4 + b.phase)
        held = len(self.held(b.seat))
        if held:  # each hand behind the fan's outer card, round its side
            gu, gr, gn = FP_GRIP
            ends = []
            for side in (1.0, -1.0):
                th = -side * math.radians((held - 1) / 2 * 7.5)
                ui, ri = ut * math.cos(th) + R * math.sin(th), R * math.cos(th) - ut * math.sin(th)
                ends.append((piv + ui * gu - ri * side * gr + nrm * gn + U * breath, _n(ui + ri * side * 0.35)))
            (wl, dl), (wr, dr) = ends
            eb, ed, eo = FP_ELBOW
        else:
            wl = (C @ np.array([0.17, TABLE_Y + 0.035, 0.26, 1.0]))[:3]
            wr = (C @ np.array([-0.17, TABLE_Y + 0.035, 0.26, 1.0]))[:3]
            fwd = C[:3, :3] @ np.array([0.0, 0.0, 1.0])
            dl = dr = _n(fwd - np.array([0.0, 0.15, 0.0]))
            eb, ed, eo = 0.75, 0.5, 0.42
        flat_f = _n(np.array([F[0], 0.0, F[2]]))
        lat = -R
        mats = [C @ mat4(np.eye(3), HIP), np.eye(4), np.eye(4)]
        for W, d, side in ((wl, dl, 1.0), (wr, dr, -1.0)):
            E = W - _n(flat_f * eb + np.array([0.0, ed, 0.0]) + R * side * eo) * FA
            hand = self._bone(W, W + d * 0.1, lat, side > 0)
            hand[:3, :3] *= FP_HAND
            mats += [np.eye(4), self._bone(E, W, lat, False), hand]
        b.hands = (wl, wr)
        b.mats = np.concatenate([m.astype(F32).reshape(-1) for m in mats])

    @staticmethod
    def _ik(S, W, pole):  # noqa: ANN001, ANN205
        dv = W - S
        dist = float(np.linalg.norm(dv))
        a, b = UA, FA
        dist_c = min(max(dist, abs(a - b) + 1e-3), a + b - 1e-3)
        dn = dv / max(dist, 1e-6)
        x = (a * a - b * b + dist_c * dist_c) / (2 * dist_c)
        h = math.sqrt(max(a * a - x * x, 0.0))
        p = pole - dn * float(pole @ dn)
        p = _n(p) if np.linalg.norm(p) > 1e-6 else np.array([0.0, -1.0, 0.0])
        return S + dn * x + p * h

    @staticmethod
    def _bone(A, B, lat, mirror: bool) -> np.ndarray:  # noqa: ANN001
        """A part hanging from joint A toward B (its own -y)."""
        y = _n(A - B)
        x = _n(lat - y * float(lat @ y))
        if mirror:
            x = -x
        z = np.cross(x, y)
        m = np.eye(4)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, z, A
        return m

    # --- what gfx.py draws -------------------------------------------------------------------------------------------------

    def frame(self, fr) -> None:  # noqa: ANN001 - gfx.Frame
        ident = np.eye(4, dtype=F32).reshape(-1)
        lamp = np.eye(4, dtype=F32)
        lamp[1, 3] = LAMP_UP * ease(self.top)  # (raised out of the way of the view from above)
        fr.lift = float(lamp[1, 3])
        meshes = [("room", ident, (1.0, 1.0, 1.0), 1.0), ("table", ident, (1.0, 1.0, 1.0), 1.0),
                  ("lamp", lamp.reshape(-1), (1.0, 1.0, 1.0), 1.0)]
        for b in self.bodies:
            d = self.pos(b.seat)
            if self.mode == "creator" and d != 2 or not b.key:
                continue
            if b.seat == self.me and self.away() <= OV_BODY:
                meshes.append((b.fp, b.mats, (1.0, 1.0, 1.0), 1.0, b.col2))
                continue
            meshes.append(("chair", chair_mat(d).astype(F32).reshape(-1), (1.0, 1.0, 1.0), 1.0))
            b.dim += ((0.5 if b.out else 1.0) - b.dim) * 0.1
            meshes.append((b.key, b.mats, (1.0, 1.0, 1.0), b.dim, b.col2))
        fr.meshes = meshes
        fr.sources = self.sources
        rows = []
        legal_on = bool(self.legal)
        mine = [c for c in self.cards if c.slot[0] == "hand" and c.slot[1] == self.me]
        lit_flat = ease(self.top)  # my cards seen from above are over the lamp: lit evenly instead
        won = self.take_mark()
        for c in self.cards:
            r, u, n = axes(c.q)
            bright = c.dim
            glow = 0.0
            p = c.p
            flat_ = 0.0
            if c in mine:
                if legal_on and c.face not in self.legal:
                    bright = 0.45
                if c.face == self.hint:
                    glow = 1.0
                flat_ = lit_flat
            if c.slot[0] == "down" and c.slot[1] == self.out:
                bright = 0.75
            k = c.size
            if won > 0.0 and c is self.take[1]:  # the card that takes the trick: lifted, a little larger, glowing
                glow = won
                p = p + np.array([0.0, 0.014 * won, 0.0])
                k *= 1.0 + 0.12 * won
            elif won > 0.0 and c.slot[0] == "trick":  # (the others step back a little)
                bright *= 1.0 - 0.22 * won
            rows.append([*p, float(c.face), *(r * CARD_W / 2 * k), float(BACK), *(u * CARD_H / 2 * k), bright, glow,
                         flat_, 0, 0])
        # the dealer's chip, and the trump token in front of the maker
        d = self.pos(self.dealer)
        p, q = flat(sdir(d) * 0.5 - sright(d) * 0.3 + np.array([0.0, TABLE_Y + 0.004, 0.0]), -sdir(d))
        r, u, n = axes(q)
        size = 0.07
        rows.append([*p, float(CHIP), *(r * size / 2), float(CHIP), *(u * size / 2 * 720 / 512), 1.0, 0, 0, 0, 0])
        if 0 <= self.trump < 4 and 0 <= self.maker < 4:
            dm = self.pos(self.maker)
            p, q = flat(sdir(dm) * 0.42 - sright(dm) * 0.17 + np.array([0.0, TABLE_Y + 0.004, 0.0]), -sdir(dm))
            r, u, n = axes(q)
            size = 0.07
            rows.append([*p, float(TOKEN + self.trump), *(r * size / 2), float(TOKEN + self.trump),
                         *(u * size / 2 * 720 / 512), 1.0, 0, 0, 0, 0])
        fr.cards = np.asarray(rows, F32)
        fr.eye, fr.R, fr.U, fr.F, fr.fov = self.eye, self.cam_R, self.cam_U, self.cam_F, self.fov
        fr.fill = max(1.0 + (OV_LIFT - 1.0) * self.ov, 1.0 + (TOP_LIFT - 1.0) * ease(self.top))
        fr.time = self.t
        fr.room = self.room
        self._touches(fr)

    # --- the place's small moving touches ------------------------------------------------------------------------------

    def _touches(self, fr) -> None:  # noqa: ANN001
        """The room's light flickering (a fire, a torch) and its small moving things: bubbles, fish, fireflies, snow,
        sparks, flames, a beacon. All from the time alone (the same moment always looks the same)."""
        spec = rooms.ROOMS.get(self.room, rooms.ROOMS[rooms.DEFAULT])
        t = self.t
        fl = float(spec["side"].get("flicker", 0.0))
        fr.side_k = 1.0 + fl * (0.45 * math.sin(t * 7.3) + 0.3 * math.sin(t * 13.1 + 1.3) + 0.25 * math.sin(t * 23.7))
        fx = spec.get("fx", ())
        if not fx:
            fr.fx, fr.fx_glow = np.zeros((0, 8), F32), np.zeros((0, 8), F32)
            return
        if self._fx_room != self.room:
            self._fx_room = self.room
            r = np.random.default_rng(11)
            self._fx_seed = {k: r.random((800, 8)) for k in ("a", "b")}
        A, B = self._fx_seed["a"], self._fx_seed["b"]
        soft, glow = [], []
        if "beacon" in fx:  # a red light that blinks once every second and a half
            on = 1.0 if (t % 1.5) < 0.18 else 0.0
            x, y, z = spec["beacon"]
            glow.append([[x, y, z, 0.05, 1.0 * on, 0.15 * on, 0.1 * on, 1.0]])
            glow.append([[x, y, z, 0.32, 0.5 * on, 0.05 * on, 0.03 * on, 0.6]])
        if "bubbles" in fx:  # rising from the sea floor in thin columns
            n = 70
            col = A[:n]
            ang, rad = col[:, 0] * 2 * math.pi, 1.6 + col[:, 1] ** 0.7 * 5.0
            speed, size = 0.3 + col[:, 2] * 0.35, 0.006 + col[:, 3] ** 2 * 0.022
            h = (t * speed + col[:, 4] * 6.0) % 4.5
            x = np.cos(ang) * rad + np.sin(t * 2.0 + col[:, 5] * 9) * 0.03
            z = np.sin(ang) * rad + np.cos(t * 1.7 + col[:, 6] * 9) * 0.03
            fade = np.clip(h / 0.3, 0, 1) * np.clip((4.5 - h) / 0.8, 0, 1)
            soft.append(_rows(x, h, z, -size, 0.85, 0.95, 1.0, 0.75 * fade))
        if "fish" in fx:  # small shoals circling out past the dome
            for k in range(3):
                cx, cz, rr, hy, sp = ((4.5, -3.0, 2.2, 1.6, 0.25), (-5.0, -1.0, 1.8, 2.4, -0.2),
                                      (1.0, 6.0, 2.5, 1.2, 0.18))[k]
                for j in range(14):
                    b = B[k * 14 + j]
                    a = t * sp + b[0] * 0.9
                    x = cx + math.cos(a) * (rr + b[1] * 0.5)
                    z = cz + math.sin(a) * (rr + b[1] * 0.5)
                    y = hy + (b[2] - 0.5) * 0.5 + math.sin(t * 1.3 + b[3] * 6) * 0.05
                    soft.append([[x, y, z, 0.035 + b[4] * 0.02, 0.62, 0.7, 0.72, 0.85]])
        if "fireflies" in fx:  # wandering, glowing on and off
            n = 46
            c = A[100:100 + n]
            ang, rad = c[:, 0] * 2 * math.pi + np.sin(t * 0.1 + c[:, 1] * 6) * 0.3, 1.4 + c[:, 2] * 5.5
            x = np.cos(ang) * rad + np.sin(t * (0.3 + c[:, 3] * 0.4) + c[:, 4] * 9) * 0.5
            z = np.sin(ang) * rad + np.cos(t * (0.25 + c[:, 5] * 0.4) + c[:, 6] * 9) * 0.5
            y = 0.3 + c[:, 7] * 2.2 + np.sin(t * 0.7 + c[:, 0] * 20) * 0.25
            b = np.clip(np.sin(t * (0.8 + c[:, 1]) + c[:, 3] * 30) * 2.5 - 1.2, 0, 1)
            on = b > 0.01
            x, y, z, b = x[on], y[on], z[on], b[on]
            glow.append(_rows(x, y, z, 0.012, b, b, 0.4 * b, 1.0))
            glow.append(_rows(x, y, z, 0.07, 0.35 * b, 0.45 * b, 0.08 * b, 0.7))
        if "snow" in fx:  # falling all round, not under the roof
            n = 700
            c = np.concatenate([A, B])[:n]
            clear = float(spec.get("snow_clear", 0.0))
            ang, rad = c[:, 0] * 2 * math.pi, clear + 0.3 + c[:, 1] ** 0.8 * (9.0 - clear)
            sp = 0.45 + c[:, 2] * 0.5
            y = 5.0 - (t * sp + c[:, 3] * 5.0) % 5.0
            x = np.cos(ang) * rad + np.sin(t * 0.7 + c[:, 4] * 9) * 0.25
            z = np.sin(ang) * rad + np.cos(t * 0.6 + c[:, 5] * 9) * 0.25
            a = np.clip(y / 0.4, 0, 1) * np.clip((5.0 - y) / 0.6, 0, 1) * 0.9
            soft.append(_rows(x, y, z, 0.01 + c[:, 6] * 0.012, 0.95, 0.97, 1.0, a))
        fire = [spec["fire"]] if "flame" in fx and spec.get("fire") is not None else []
        torches = list(spec.get("torches", ())) if "torches" in fx else []
        for spots, k in ((fire, 1.0), (torches, 0.45)):
            for si, (x, y, z) in enumerate(spots):
                for j in range(7):  # tongues of flame, each rising and fading on its own beat
                    ph = (t * (1.6 + j * 0.23) + j * 0.37 + si * 0.5) % 1.0
                    yy = y + ph * 0.35 * k
                    w = (0.14 - ph * 0.1) * k
                    xx = x + math.sin(t * 5.0 + j * 2.1) * 0.03 * k
                    zz = z + math.cos(t * 4.3 + j * 1.7) * 0.03 * k
                    a = (1.0 - ph) * 0.55
                    glow.append([[xx, yy, zz, w, 1.0 * a, 0.42 * a, 0.1 * a, 1.0]])
                glow.append([[x, y + 0.08 * k, z, 0.55 * k, 0.35, 0.14, 0.04, 0.7]])
        if "embers" in fx and spec.get("fire") is not None:  # sparks rising off the fire
            x0, y0, z0 = spec["fire"]
            c = B[300:330]
            life = 1.6 + c[:, 0] * 1.6
            age = (t + c[:, 1] * 5.0) % life
            u = age / life
            x = x0 + (c[:, 2] - 0.5) * 0.3 + np.sin(t * 2 + c[:, 3] * 9) * 0.15 * u
            z = z0 + (c[:, 4] - 0.5) * 0.3 + np.cos(t * 2 + c[:, 5] * 9) * 0.15 * u
            y = y0 + 0.1 + age * (0.6 + c[:, 6] * 0.5)
            a = (1.0 - u) ** 1.5
            glow.append(_rows(x, y, z, 0.008 + c[:, 7] * 0.008, a, 0.5 * a, 0.12 * a, 1.0))
        fr.fx = np.concatenate([np.asarray(r, F32).reshape(-1, 8) for r in soft]) if soft else np.zeros((0, 8), F32)
        fr.fx_glow = np.concatenate([np.asarray(r, F32).reshape(-1, 8) for r in glow]) if glow else np.zeros((0, 8), F32)

    def take_mark(self) -> float:
        """How strongly the winning card of the trick on show is marked now (0..1): from when the last card lies
        still until the trick is gathered."""
        if self.take is None or self.take[1] is None:
            return 0.0
        _w, _c, land, start = self.take
        if self.t < land or self.t > start + 0.3:
            return 0.0
        return ease((self.t - land) / 0.25) * (1.0 - ease((self.t - start) / 0.3))

    # --- the screen --------------------------------------------------------------------------------------------------------

    def set_view(self, w: float, h: float) -> None:
        self.aspect = w / max(h, 1.0)
        self.vw, self.vh = w, h
        self._vp = look(self.eye, self.cam_F, self.cam_U, self.fov, self.aspect)

    def project(self, p) -> tuple | None:  # noqa: ANN001
        """Widget (x, y) of a point, or None behind the eye."""
        self._vp = look(self.eye, self.cam_F, self.cam_U, self.fov, self.aspect)
        q = self._vp @ np.array([p[0], p[1], p[2], 1.0])
        if q[3] <= 1e-4:
            return None
        return (q[0] / q[3] * 0.5 + 0.5) * self.vw, (0.5 - q[1] / q[3] * 0.5) * self.vh

    def head_at(self, seat: int) -> tuple | None:
        b = self.bodies[seat]
        if seat == self.me and self.away() <= OV_BODY:
            return None
        return self.project(b.head + np.array([0.0, 0.0, 0.0]))

    def seat_point(self, seat: int, radius: float, height: float) -> tuple | None:
        return self.project(sdir(self.pos(seat)) * radius + np.array([0.0, height, 0.0]))

    def pick(self, x: float, y: float) -> int:
        """The index in my hand of the card under the widget point (x, y), or -1."""
        mine = [c for c in self.cards if c.slot[0] == "hand" and c.slot[1] == self.me]
        mine.sort(key=lambda c: c.slot[2], reverse=True)
        for c in mine:
            r, u, n = axes(c.q)
            pts = []
            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                s = self.project(c.p + (r * CARD_W / 2 * sx + u * CARD_H / 2 * sy) * c.size)
                if s is None:
                    break
                pts.append(s)
            if len(pts) == 4 and _inside(pts, x, y):
                return c.slot[2]
        return -1

    def screen_box(self, cards: list) -> tuple | None:
        """(left, top, right, bottom) in the widget round these cards as drawn, or None."""
        xs, ys = [], []
        for c in cards:
            r, u, n = axes(c.q)
            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                pt = self.project(c.p + (r * CARD_W / 2 * sx + u * CARD_H / 2 * sy) * c.size)
                if pt is not None:
                    xs.append(pt[0])
                    ys.append(pt[1])
        return (min(xs), min(ys), max(xs), max(ys)) if xs else None

    def hand_cards(self) -> list:
        """My cards as drawn, left to right: (card, widget polygon)."""
        out = []
        mine = sorted((c for c in self.cards if c.slot[0] == "hand" and c.slot[1] == self.me), key=lambda c: c.slot[2])
        for c in mine:
            r, u, n = axes(c.q)
            pts = [self.project(c.p + (r * CARD_W / 2 * sx + u * CARD_H / 2 * sy) * c.size)
                   for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            out.append((c.face, pts))
        return out


def _inside(pts: list, x: float, y: float) -> bool:
    sign = 0
    for i in range(4):
        ax, ay = pts[i]
        bx, by = pts[(i + 1) % 4]
        cr = (bx - ax) * (y - ay) - (by - ay) * (x - ax)
        if abs(cr) < 1e-9:
            continue
        s = 1 if cr > 0 else -1
        if sign == 0:
            sign = s
        elif s != sign:
            return False
    return True


__all__ = ["CARD_H", "CARD_W", "TABLE_Y", "TRICK_HOLD", "Scene", "sdir", "sright"]
