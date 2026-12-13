"""BlockCraft online: a world opened to friends (the host's side), a friend's world joined (the joined side).

One writer per value. The host owns the world: its blocks, chests, furnaces, machines, water, crops, creatures, drops,
time and weather, the portal register and the save. Each player owns their own body (sent to the host about twenty
times a second), their health, hunger, experience, advancements and what they carry.

How the host runs it. For every joined player it keeps a ``Ghost``: a body at the place they report, a copy of what
they carry, and the things that are theirs alone. The world's tick is the single-player one. Where that tick deals
with "the player" (who a creature hunts, who picks a drop up, who a shot hits), the host runs it once for each player
in the realm, *acting as* that player: ``acting`` swaps the player's things into the game for the moment, and what
then happens to "the player" (a blow, a line of text, a sound, an item) is sent to them instead of done here.
What a joined player does to the world arrives as an intent (break this block, use this one, hit that creature) and
is carried out by the same single-player code, acting as them, after a check of reach and of the item in hand.

Realms. Players may be in different realms. A realm that holds joined players but not the host runs in the
background: its own ``World`` and its own creatures, machines and chests (``_realm`` swaps them into the game while
it is ticked; nothing of it is drawn). When the host walks into or out of a realm, that realm is saved into the
record and loaded again by whoever keeps it running (what lay on the ground or was in flight there is lost).

The joined side builds the same land from the seed, asks for the host's changes chunk by chunk as the player comes
near, shows its own changes at once and takes them back when the host says no. Nothing of the world is simulated
there. Only JSON goes over the wire (net.py), and every field of every message is checked before it is used.
"""

from __future__ import annotations

import logging
import math
import time
from contextlib import contextmanager

from PySide6.QtCore import Qt, QTimer

from app.arcade import net
from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import book
from app.arcade.games.blockcraft import entities as E
from app.arcade.games.blockcraft import items as I
from app.arcade.games.blockcraft.bestiary import BOSSES, Shot
from app.arcade.games.blockcraft.brewing import Alembic
from app.arcade.games.blockcraft.entities import ANIMALS, TICK, BlockEntity, ItemEntity, Mob, Player
from app.arcade.games.blockcraft.gear import OFF, armor_code
from app.arcade.games.blockcraft.extras import CHEST_SLOTS, is_chest
from app.arcade.games.blockcraft.flatgen import clean_rules, rules_text
from app.arcade.games.blockcraft.fluids import Water
from app.arcade.games.blockcraft.life import REALM_NAMES, realm_key
from app.arcade.games.blockcraft.render import Env
from app.arcade.games.blockcraft.signals import Signals
from app.arcade.games.blockcraft.stage2 import STAGE2_HOST, STAGE2_JOIN
from app.arcade.games.blockcraft.sounds import material_of
from app.arcade.games.blockcraft.world import World

log = logging.getLogger(__name__)

VERSION = 7  # of what is said over the wire: both sides must have the same (3: joined players ride; 4: stage 2;
# 5: a creature's coat and sleep; 6: running lava, its block ids 755-761; 7: a creature's gear, name and a mount's
# numbers in its row, the pack of a mount as a view "pak")
GAME_ID = "blockcraft"
MAX_PLAYERS = 8
GHOST_CHUNKS = 4  # the land the host keeps standing around a joined player
VIEW = 64.0  # a joined player is told of the creatures within this many blocks
CHAT_MAX = 120
REALMS = ("over", "deep", "isles", "verge")
_COORD = 3.0e7
_BAD = (TypeError, ValueError, KeyError, IndexError, AttributeError, OverflowError, AssertionError)
_AXES = frozenset({(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)})
DEATHS = {"mob": "was slain", "fall": "fell too far", "lava": "tried to swim in lava", "fire": "burned up",
          "drown": "drowned", "void": "fell out of the world", "explosion": "was blown up", "starve": "starved",
          "poison": "was poisoned", "cold": "froze", "arrow": "was shot"}
# what is one player's own (swapped into the game while the host acts as them)
_OWN = ("player", "health", "inv", "fire", "sleep", "riding", "spawn", "hurt_cool", "swing", "target", "target_mob",
        "keys", "sfx", "exhaustion", "food", "saturation", "xp_total", "boss", "overlay", "flash",
        "exposed", "portal_time", "portal_hold", "portal_goal", "chest_pos", "furnace_pos", "mining",
        "mouse_buttons", "use_click", "effects", "pack_mob", "pack_pos")
# what is one realm's own (swapped into the game while the host ticks a realm in the background)
_REALM = ("world", "dim", "mobs", "drops", "falling", "furnaces", "water", "signals", "chests", "shots", "waves",
          "hazards", "heartseeds", "altar_charge", "hamlets_alive", "gen_spawn", "env", "alembics", "signs", "frames")


def _player_model() -> list:
    skin, shirt, pants, hair = (226, 178, 146), (52, 118, 196), (66, 70, 98), (86, 60, 40)
    head = E._box_tex(skin, 412, E._head_front(skin, eye=(52, 70, 130), seed=411, mouth=(160, 96, 86)))
    head[2], head[5] = E._face_tex(hair, 417), E._face_tex(hair, 418)  # the top and the back of the head
    for k, rows in ((0, 3), (1, 3), (4, 2)):  # the hair down the sides and over the brow
        head[k, :rows] = E._face_tex(hair, 419 + k)[:rows]
    body, leg, arm = E._box_tex(shirt, 413), E._box_tex(pants, 414), E._box_tex(skin, 415)
    arm[:, 0:3] = E._face_tex(shirt, 416)[:3]
    arm[2] = E._face_tex(shirt, 416)  # the shoulder
    for k in (0, 1, 4, 5):
        leg[k, -2:] = E._face_tex((48, 40, 36), 421)[-2:]  # shoes
    leg[3] = E._face_tex((48, 40, 36), 421)
    return [((8, 12, 4), (0, 12, 0), (0, 6, 0), None, body), ((8, 8, 8), (0, 24, 0), (0, 4, 0), "head", head),
            ((4, 12, 4), (-6, 22, 0), (0, -5, 0), "b", arm), ((4, 12, 4), (6, 22, 0), (0, -5, 0), "a", arm),
            ((4, 12, 4), (-2, 12, 0), (0, -6, 0), "a", leg), ((4, 12, 4), (2, 12, 0), (0, -6, 0), "b", leg)]


E.MODELS["player"], E.MOB_SIZE["player"], E.MOB_HEALTH["player"], E.MOB_SPEED["player"] = \
    _player_model(), (0.6, 1.8), 20, 0.2


def _pose_bits(pose: int) -> int:
    """A joined player's pose (shield, swimming, bow, eating) as the bits of a figure's flags (64 is the seat)."""
    return ((pose & 7) << 3) | ((pose & 8) << 4)


# --- checking what came over the wire -----------------------------------------------------------------------------

def _f(v, lo: float = -_COORD, hi: float = _COORD) -> float:  # noqa: ANN001
    if type(v) not in (int, float) or v != v or not lo <= v <= hi:
        raise ValueError
    return float(v)


def _i(v, lo: int, hi: int) -> int:  # noqa: ANN001
    if type(v) is not int or not lo <= v <= hi:
        raise ValueError
    return v


def _cell(v) -> tuple:  # noqa: ANN001
    if type(v) is not list or len(v) != 3:
        raise ValueError
    return _i(v[0], -30000000, 30000000), _i(v[1], 0, 127), _i(v[2], -30000000, 30000000)


def _slot(v):  # noqa: ANN001, ANN201 - a stack [item, count, wear] or None
    if v is None:
        return None
    if type(v) is not list or len(v) != 3 or type(v[0]) is not int or v[0] not in B.NAMES:
        raise ValueError
    return [v[0], _i(v[1], 1, B.max_stack(v[0])), _i(v[2], 0, 1 << 160)]  # (wear, enchants and a name: blocks.py)


def clean_text(s, limit: int = CHAT_MAX) -> str:  # noqa: ANN001
    """A line somebody typed, made safe to show: printable characters only, and not too long."""
    if not isinstance(s, str):
        return ""
    return "".join(ch for ch in s[:limit * 4] if ch.isprintable()).strip()[:limit]


def _flat(changes) -> list:  # noqa: ANN001
    out: list = []
    for c in changes:
        out += (int(c[0]), int(c[1]), int(c[2]), int(c[3]))  # (numpy's numbers are not JSON)
    return out


def _dense(slots: list) -> list:
    """The slots of a chest or furnace, one entry each (None: empty), as they go over the wire."""
    return [[int(s[0]), int(s[1]), int(s[2])] if s else None for s in slots]


def _slots(v, size: int) -> list:  # noqa: ANN001 - ... and checked, as they come in
    if type(v) is not list or len(v) != size:
        raise ValueError
    return [_slot(s) for s in v]


def _ed(key: tuple, e: dict) -> dict:
    """The message with the saved changes of one chunk."""
    return {"t": "ed", "c": [int(key[0]), int(key[1])], "i": [int(k) for k in e], "v": [int(v) for v in e.values()]}


def put_blocks(world, flat: list) -> None:  # noqa: ANN001 - the joined side: blocks the host says are so
    """Set blocks from a checked flat list [x, y, z, block, ...] (kept for later where the land is not there yet)."""
    now = []
    for k in range(0, len(flat) - 3, 4):
        x, y, z, b = flat[k], flat[k + 1], flat[k + 2], flat[k + 3]
        if (x >> 4, z >> 4) in world.chunks:
            now.append((x, y, z, b))
        else:
            world.edits.setdefault((x >> 4, z >> 4), {})[((x & 15) << 11) | ((z & 15) << 7) | y] = b
    if now:
        world.set_many(now)


class _Quiet:
    """Sounds nobody hears."""

    def play(self, *_a, **_k) -> None:
        pass

    stop = stop_all = play


class _Ears:
    """The sounds of a joined player: what the host's code plays while acting as them is sent to them."""

    def __init__(self, ghost) -> None:  # noqa: ANN001
        self.ghost = ghost

    def play(self, name: str, volume: float = 1.0) -> None:
        out = self.ghost.sounds
        if len(out) < 12:
            out.append([name, round(float(volume), 2)])

    def stop(self, *_a) -> None:
        pass

    stop_all = stop


class _Dark(E.Particles):
    """The particles of a realm nobody on this computer looks at: none."""

    def burst(self, *_a, **_k) -> None:
        pass

    puff = hearts = burst


class _Sparks:
    """Particles as the host makes them: shown here, and told to the joined players near."""

    def __init__(self, game, real) -> None:  # noqa: ANN001
        self.game, self.real = game, real

    @property
    def items(self) -> list:
        return self.real.items

    def burst(self, x: int, y: int, z: int, block: int, n: int = 16) -> None:
        game = self.game
        self.real.burst(x, y, z, block, n)
        game._spark(["b", x, y, z, int(block)], x, z)
        g, me = game._actor, game._me
        if g is not None and game._bg_now is None and me is not None:  # a joined player dug here: the host hears it
            d = math.dist((x, y, z), (me.x, me.y, me.z))
            if d < 24:
                g.own["sfx"].play(f"dig_{material_of(block)}", max(0.1, 1 - d / 24))

    def puff(self, x: float, y: float, z: float, colour: tuple = (220, 220, 220), n: int = 10,
             speed: float = 0.1) -> None:
        self.real.puff(x, y, z, colour, n, speed)
        if n >= 6:  # (the dust of every tick is not worth a message)
            self.game._spark(["p", round(x, 1), round(y, 1), round(z, 1), [int(c) for c in colour[:3]], int(n),
                              round(speed, 2)], x, z)

    def hearts(self, x: float, y: float, z: float, yaw: float, n: int = 3) -> None:
        self.real.hearts(x, y, z, yaw, n)
        self.game._spark(["h", round(x, 1), round(y, 1), round(z, 1), int(n)], x, z)

    def tick(self, world, dt: float) -> None:  # noqa: ANN001
        self.real.tick(world, dt)

    def view(self) -> list:
        return self.real.view()


class Ghost:
    """A joined player as the host knows them."""

    def __init__(self, game, pid: int, name: str, data: dict) -> None:  # noqa: ANN001
        self.pid, self.name = pid, name
        self.body = Player(0.0, 80.0, 0.0)
        self.inv = I.Inventory()
        self.dim: str | None = None  # the realm they are in (None: on the way to one)
        self.away = True  # their own game is still loading the realm
        self.going: dict | None = None
        self.pos: dict = {}  # realm -> where they were last there
        self.adv: list = []
        self.subs: set = set()  # the chunks whose changes they are told
        self.queue: list = []  # chunks whose saved changes are still to be sent
        self.mirror = net.Mirror()
        self.sounds: list = []
        self.sparks: list = []
        self.view: tuple | None = None  # the chest, furnace or alembic they have open: (kind, place)
        self.view_sent: list = []
        self.view_fire: list = []
        self.ench_seed = 0  # what the rune bench rolls its offers from for them (enchants.py)
        self.inv_seq = 0
        self.inv_base: list = []
        self.spawn_sent: tuple | None = None
        self.swing_until = 0.0
        self.t_pos = time.monotonic()
        self.t_chat = 0.0
        self.t_fix = 0.0
        self.jump_ok = True  # the next reported place may be anywhere (they were just put somewhere)
        self.pose = 0  # bit 0 shield up, 1 swimming, 2 bow drawn, 3 eating (as they say; the others are shown it)
        self.ride_in = (0.0, 0.0, False, False)  # in a saddle or a seat: forward, strafe, jump, sneak (as they say)
        self.bad = 0
        self.remote = Remote(pid, name, game.rng)
        self.own = {"player": self.body, "health": 20.0, "inv": self.inv, "fire": 0.0, "sleep": None, "riding": None,
                    "spawn": tuple(game.spawn), "hurt_cool": 0.0, "swing": 0.0, "target": None, "target_mob": None,
                    "keys": set(), "sfx": _Ears(self), "exhaustion": 0.0, "food": 20,
                    "saturation": 5.0, "xp_total": 0, "boss": None, "overlay": None, "flash": 0.0, "exposed": False,
                    "portal_time": 0.0, "portal_hold": False, "portal_goal": None, "chest_pos": None,
                    "furnace_pos": None, "mining": None, "mouse_buttons": 0, "use_click": False, "effects": {},
                    "pack_mob": None, "pack_pos": None}
        self.load(data if isinstance(data, dict) else {}, game)

    def load(self, d: dict, game) -> None:  # noqa: ANN001 - what the host's save holds of them (anything may be wrong)
        own = self.own
        inv = d.get("inv")
        self.inv.load(inv if isinstance(inv, list) else [])
        self.inv.load_armor(d.get("armor"))
        sel = d.get("sel")
        self.inv.selected = sel if type(sel) is int and 0 <= sel < 9 else 0
        for key, lo, hi, kind in (("health", 0.0, 20.0, float), ("food", 0, 20, int), ("saturation", 0.0, 20.0, float),
                                  ("xp_total", 0, 10 ** 7, int)):
            v = d.get(key)
            if type(v) in (int, float) and v == v and lo <= v <= hi:
                own[key] = kind(v)
        if own["health"] <= 0:
            own["health"] = 20.0
        spawn = d.get("spawn")
        if _is_place(spawn):
            own["spawn"] = (float(spawn[0]), float(spawn[1]), float(spawn[2]))
        pos = d.get("pos")
        for dim in REALMS:
            if isinstance(pos, dict) and _is_place(pos.get(dim)):
                self.pos[dim] = [float(v) for v in pos[dim][:3]]
        adv = d.get("adv")
        self.adv = [a for a in adv if isinstance(a, str) and a in book._ADV][:400] if isinstance(adv, list) else []
        look = d.get("look")
        if isinstance(look, list) and len(look) == 2 and all(type(v) in (int, float) and abs(v) <= 360 for v in look):
            self.body.yaw, self.body.pitch = float(look[0]), max(-90.0, min(90.0, float(look[1])))
        self.home = d.get("dim") if d.get("dim") in REALMS else "over"
        self.inv_base = self.inv.to_json()
        es = d.get("ench_seed")
        self.ench_seed = es if type(es) is int and 0 < es < (1 << 31) else int(game.rng.integers(1, 1 << 30))

    def data(self) -> dict:
        own, b = self.own, self.body
        if self.dim is not None:
            self.pos[self.dim] = [round(b.x, 2), round(b.y, 2), round(b.z, 2)]
        return {"inv": self.inv.to_json(), "armor": self.inv.armor_json(), "sel": self.inv.selected,
                "health": round(float(own["health"]), 1), "food": int(own["food"]),
                "saturation": round(float(own["saturation"]), 1), "xp_total": int(own["xp_total"]),
                "spawn": [round(v, 2) for v in own["spawn"]], "pos": dict(self.pos),
                "dim": self.dim or (self.going or {}).get("dim") or self.home, "adv": list(self.adv),
                "look": [round(b.yaw % 360, 1), round(b.pitch, 1)], "last": int(time.time()),
                "ench_seed": int(self.ench_seed)}


class Remote(Mob):
    """Another player as this game draws them: a body that follows the places it is told."""

    def __init__(self, pid: int, name: str, rng) -> None:  # noqa: ANN001
        super().__init__("player", 0.0, 0.0, 0.0, rng)
        self.pid, self.name = pid, name
        self.to = (0.0, 0.0, 0.0, 0.0)
        self.held = self.off = self.armor = 0
        self.sneak = self.block = self.swim = self.drawing = self.seat = self.eating = False
        self.ping = 0
        self.dim = "over"
        self.fresh = True

    def put(self, x: float, y: float, z: float, yaw: float, pitch: float, held: int, flags: int) -> None:
        self.to = (x, y, z, yaw)
        self.head_pitch = math.radians(max(-60.0, min(60.0, pitch)))
        self.held, self.sneak = held, bool(flags & 1)
        self.block, self.swim, self.drawing = bool(flags & 8), bool(flags & 16), bool(flags & 32)
        self.seat = bool(flags & 64)  # (riding)
        self.eating = bool(flags & 128)  # (a bite or a drink at the mouth)
        self.height = 0.6 if self.swim else 1.8
        if flags & 2:
            self.attack_anim = 1.0
        self.health = 0.0 if flags & 4 else 20.0
        if self.fresh or math.dist((x, y, z), (self.x, self.y, self.z)) > 12:
            self.x, self.y, self.z, self.yaw = x, y, z, yaw
            self.remember()
            self.fresh = False


def _is_place(v) -> bool:  # noqa: ANN001
    return isinstance(v, list) and len(v) >= 3 and all(type(c) in (int, float) and c == c and abs(c) < _COORD
                                                       for c in v[:3])


def _glide(e, to: tuple, dt: float, gait: bool = True) -> None:  # noqa: ANN001 - a mirrored body, one frame nearer
    k = 1.0 - math.exp(-dt * 12.0)
    ox, oz = e.x, e.z
    e.x += (to[0] - e.x) * k
    e.y += (to[1] - e.y) * k
    e.z += (to[2] - e.z) * k
    e.px, e.py, e.pz = e.x, e.y, e.z
    if len(to) > 3:
        e.yaw += ((to[3] - e.yaw + 180.0) % 360.0 - 180.0) * k
    if gait:
        moved = math.hypot(e.x - ox, e.z - oz)
        e.swing += moved * 6
        e.swing_amount += (min(moved * 3 / max(dt * 20, 1e-3), 1.0) - e.swing_amount) * min(1.0, dt * 8)


def _also(name: str):  # noqa: ANN202
    """A part of the tick that deals with "the player": on the host, run once more for each other player there."""

    def run(self, *args):  # noqa: ANN001, ANN002, ANN202
        base = getattr(super(OnlineMixin, self), name)
        out = base(*args)
        for other in self._others():
            with self.acting(other):
                base(*args)
        return out

    run.__name__ = name
    return run


class OnlineMixin:
    """See the module docstring. Mixed into the game widget before everything it changes the behaviour of."""

    # --- the state ----------------------------------------------------------------------------------------------

    def _init_net(self) -> None:
        self._init_lobby()
        self.net = None  # a net.Host or a net.Client
        self.net_role = ""  # "host", "join", or "" for a game alone
        self.net_port = net.default_port(GAME_ID)
        self.ghosts: dict[int, Ghost] = {}
        self.bg: dict[str, dict] = {}  # the realms run in the background
        self.others: list[Remote] = []  # the other players in this realm, as drawn
        self.roster: list = []  # [pid, name, ping in ms, realm]
        self.net_error = ""  # why joining or opening did not work
        self.net_notice = ""  # shown on the title screen (the host closed the game ...)
        self.net_bad = 0  # messages thrown away
        self.net_log: list = []  # ... the last of them (for the tests)
        self._actor: Ghost | None = None
        self._bg_now: str | None = None
        self._me: Player | None = None
        self._cause = ""
        self._sparks: list = []
        self._t = {"view": 0.0, "time": 0.0, "roster": 0.0, "bg": 0.0, "pos": 0.0, "inv": 0.0, "sub": 0.0, "box": 0.0}
        self._bg_acc = 0.0
        # the joined side
        self._tree: dict = {}
        self._by_id: dict = {"m": {}, "d": {}, "f": {}, "s": {}, "p": {}}
        self._subs: set = set()
        self._pred: list | None = None
        self._pending: dict = {}
        self._seq = 0
        self._inv_seq = 0
        self._inv_sent = None
        self._me_sent = None
        self._view: tuple | None = None
        self._view_sent: list = []
        self._go: tuple | None = None
        self._hi: dict | None = None
        self._waiting = False
        self._ride_nid = 0  # joined: the mount the host has us on (0: none)
        self._ride_sent: list = []
        self._clock = QTimer(self)  # keeps an online game going while the arcade has this one paused
        self._clock.setInterval(16)
        self._clock.timeout.connect(self._clock_step)
        self._clock_last = time.perf_counter()

    @property
    def hosting(self) -> bool:
        return self.net_role == "host"

    @property
    def joined(self) -> bool:
        return self.net_role == "join"

    def my_name(self) -> str:
        return clean_text(self.net_fields.get("f_name", ""), 24) or "Player"

    def _clock_step(self) -> None:
        now = time.perf_counter()
        dt, self._clock_last = min(now - self._clock_last, 0.1), now
        if not self.net_role or not self._paused or self._failed or dt <= 0.0:
            return
        self.time += dt
        self.tick(dt)
        self.update()

    def net_close(self) -> None:
        """Stop hosting, or leave the game joined (the world, if one is open, goes on alone)."""
        from app.arcade.games.blockcraft import findmatch

        findmatch.stop(self)  # (a search under way, or the line for a world still loading)
        if self.hosting:
            self.host_close()
        elif self.net is not None:
            self.net.close()
        self.net, self.net_role = None, ""
        self.others, self.roster = [], []
        self._clock.stop()

    # --- hosting: opening and closing ---------------------------------------------------------------------------

    def host_open(self, internet: bool = False, password: str = "", max_players: int = MAX_PLAYERS,
                  net_host: net.Host | None = None) -> bool:
        """Open the world being played to friends. False (and ``net_error``) when the port could not be taken.
        ``net_host``: the line FIND MATCH opened for this world (findmatch.py), taken as it is."""
        if self.net_role or self.world is None or self.screen not in ("game", "generating"):
            return False
        self._bye_poll(True)  # (a game closed a moment ago still has the port)
        r = self.record
        info = {"world": str(r.get("name", "World"))[:32], "mode": self.mode}
        if net_host is not None:
            h, net_host.info = net_host, info
        else:
            h = net.Host(GAME_ID, self.my_name(), port=self.net_port, info=info,
                         max_players=max(2, min(MAX_PLAYERS, int(max_players))), password=password[:32],
                         version=VERSION, internet=bool(internet))
        if not h.open:
            self.net_error = h.error or "Could not open the game to friends"
            h.close()
            return False
        self.net, self.net_role, self.net_error = h, "host", ""
        self.ghosts, self.bg, self.others = {}, {}, []
        self._actor = self._bg_now = None
        self.particles = _Sparks(self, self.particles)
        self._clock_last = time.perf_counter()
        self._clock.start()
        r["opened"] = True
        self.chat_add("Open to friends", (255, 255, 120))
        return True

    def host_close(self) -> None:
        if not self.hosting:
            return
        self.store_world()
        for dim in list(self.bg):
            self._bg_close(dim)
        self._bye()  # (the line itself is closed a moment later: ``_bye_poll``)
        self.net, self.net_role = None, ""
        self.ghosts, self.others, self.roster = {}, [], []
        self._clock.stop()
        if isinstance(self.particles, _Sparks):
            self.particles = self.particles.real
        w = self.world
        if w is not None:
            w.more, w.changed, w.inbox = [], None, None

    _closing: tuple = ()  # hosts that said goodbye and wait for their players to go: (net.Host, until when)

    def _bye(self) -> None:
        """Tell the joined players that the game is closing; the lines are closed when they have gone (or after
        0.6 s). net.py closes a line with the other side's last words unread or on their way; the notice it sends
        first is then lost as often as not, and the joined player would read that the connection broke."""
        h = self.net
        try:
            for g in list(self.ghosts.values()):
                h.send(g.pid, {"t": "bye"})
            h.flush()
        except Exception:  # noqa: BLE001 - closing must not fail
            log.debug("blockcraft bye", exc_info=True)
        self._closing = (*self._closing, (h, 0.0))  # (the 0.6 s are counted from the next poll: see ``_bye_poll``)

    def _bye_poll(self, now: bool = False) -> None:
        """Close the hosts whose players have gone (``now``: all of them, after a last short wait)."""
        keep = []
        for h, end in self._closing:
            try:
                h.poll()
                if not end:  # (stage 4: going to the title builds its land first; a host busy that long must not
                    end = time.perf_counter() + 0.6  # close the lines before its players had a moment to read 'bye')
                last = time.perf_counter() + 0.3
                while now and h.peers and time.perf_counter() < last:
                    time.sleep(0.01)
                    h.poll()
                if h.peers and not now and time.perf_counter() < end:
                    keep.append((h, end))
                    continue
            except Exception:  # noqa: BLE001
                log.debug("blockcraft bye", exc_info=True)
            h.close()
        self._closing = tuple(keep)

    def leave_world(self) -> None:
        if self.hosting:
            self.host_close()
        elif self.joined:
            self.net_close()
            self._reset_session()
            self.set_mouse_captured(False)
            return
        super().leave_world()

    def store_world(self) -> None:
        if self._actor is not None or self._bg_now is not None:
            return  # (never from inside somebody else's turn)
        super().store_world()
        r = self.record
        if self.joined:  # (nothing of the host's world is kept here)
            for key in ("edits", "edits_deep", "edits_isles", "edits_verge"):
                r.pop(key, None)
            return
        if not self.hosting:
            return
        for dim in self.bg:
            with self._realm(dim):
                self._store_realm()
        if self.ghosts:
            players = r.get("players")
            if not isinstance(players, dict):
                players = r["players"] = {}
            for g in self.ghosts.values():
                players[g.name] = g.data()

    def _store_realm(self) -> None:
        """Write the realm in hand (one run in the background) into the record."""
        from app.arcade.games.blockcraft.play import MAX_MOBS

        r, dim = self.record, self.dim
        r[realm_key("edits", dim)] = self.world.encode_edits()
        r[realm_key("furn", dim)] = [[*pos, *f.to_json()] for pos, f in self.furnaces.items()]
        if dim == "over":
            r["mobs"] = [m.to_json() for m in sorted(self.mobs, key=lambda m: not (m.saddled or m.tame or m.label))
                         if m.kind in ANIMALS and not m.dead][:MAX_MOBS]
        self._store_extras(r)

    # --- hosting: who is who ------------------------------------------------------------------------------------

    def _cast(self) -> list:
        """The players in the realm in hand: the host (None) first when it is the one they are in."""
        if self.net_role != "host":
            return [None]
        dim = self.dim
        out = [] if self._bg_now is not None else [None]
        out += [g for g in self.ghosts.values() if g.dim == dim and not g.away]
        return out

    def _others(self) -> list:
        if self.net_role != "host" or not self.ghosts:
            return ()
        me = self._actor
        return [a for a in self._cast() if a is not me]

    def _body(self, a) -> Player:  # noqa: ANN001
        return self._me if a is None else a.body

    def _swap(self, g: Ghost) -> None:
        own, d = g.own, self.__dict__
        for name in _OWN:
            own[name], d[name] = d[name], own[name]

    @contextmanager
    def acting(self, who):  # noqa: ANN001, ANN201 - a Ghost, or None for the host
        """For the moment the game's "player" is ``who``."""
        prev = self._actor
        if prev is who:
            yield
            return
        if prev is not None:
            self._swap(prev)
        if who is not None:
            self._swap(who)
        self._actor = who
        try:
            yield
        finally:
            if who is not None:
                self._swap(who)
                self._settle_up(who)
            if prev is not None:
                self._swap(prev)
            self._actor = prev

    def _settle_up(self, g: Ghost) -> None:
        """After a turn acting as a joined player: tell them what it did to them."""
        own, b = g.own, g.body
        if b.vx or b.vy or b.vz:
            self._to(g, {"t": "push", "v": [round(b.vx, 3), round(b.vy, 3), round(b.vz, 3)]})
            b.vx = b.vy = b.vz = 0.0
        if own["fire"] > 0:
            self._to(g, {"t": "fire", "s": round(own["fire"], 1)})
            own["fire"] = 0.0
        if own["flash"] > 0:
            self._to(g, {"t": "flash"})
            own["flash"] = 0.0
        if own["sleep"] is not None:
            own["sleep"] = None
            self._to(g, {"t": "say", "s": "Respawn point set. Only the host can sleep the night away", "d": 4.0})
        if own["swing"] > 0:
            own["swing"] = 0.0
            g.swing_until = time.monotonic() + 0.25
        if own["spawn"] != g.spawn_sent:
            g.spawn_sent = own["spawn"]
            self._to(g, {"t": "spawn", "p": [round(v, 2) for v in own["spawn"]]})
        own["overlay"] = None
        now = g.inv.to_json()
        if now != g.inv_base:
            old = {e[0]: e[1:] for e in g.inv_base}
            new = {e[0]: e[1:] for e in now}
            g.inv_seq += 1
            self._to(g, {"t": "slots", "q": g.inv_seq,
                         "c": [[k, old.get(k), new.get(k)] for k in sorted(set(old) | set(new))
                               if old.get(k) != new.get(k)]})
            g.inv_base = now

    @contextmanager
    def _realm(self, dim: str):  # noqa: ANN201
        """For the moment the game's world is the realm ``dim`` that runs in the background."""
        if self._bg_now == dim or (self._bg_now is None and dim == self.dim and dim not in self.bg):
            yield
            return
        assert self._bg_now is None and self._actor is None, "a realm inside a realm"
        st, d = self.bg[dim]["st"], self.__dict__
        for name in _REALM:
            st[name], d[name] = d[name], st[name]
        real, self.particles = self.particles, _Sparks(self, _Dark())
        self._bg_now = dim
        try:
            yield
        finally:
            self.particles = real
            for name in _REALM:
                st[name], d[name] = d[name], st[name]
            self._bg_now = None

    def _bg_open(self, dim: str) -> None:
        r = self.record
        w = World(int(r.get("seed", 0)), self.pool, str(r.get(realm_key("edits", dim), "") or ""),
                  bool(self.opts.get("smooth", True)), dim, rules_text(r.get("rules")))
        w.changed, w.inbox = [], []
        sig = Signals()
        sig.full = self.container_full
        sig.fill = self.comparator_fill
        st = {"world": w, "dim": dim, "mobs": [], "drops": [], "falling": [], "furnaces": {}, "water": Water(),
              "signals": sig, "chests": {}, "shots": [], "waves": [], "hazards": [], "heartseeds": {},
              "altar_charge": 0.0, "hamlets_alive": set(), "gen_spawn": w.gen.find_spawn(),
              "env": Env(self.tod, self.time, dim), "alembics": {}, "signs": {}, "frames": {}}
        self.bg[dim] = {"st": st}
        with self._realm(dim):
            self._load_furnaces(r)
            self._load_chests(r)
            self._load_more(r)
            if dim == "over":
                self._load_animals(r)

    def _bg_close(self, dim: str) -> None:
        with self._realm(dim):
            self._store_realm()
        del self.bg[dim]

    def _realm_of(self, g: Ghost):  # noqa: ANN201
        return self._realm(g.dim)

    def travel(self, dim: str) -> None:
        if self._actor is not None:  # a joined player stepped through a gate: the host takes them there
            self._ghost_go(self._actor, dim)
            return
        if self.joined:
            if not self._waiting:
                self._waiting = True
                self._say_host({"t": "travel", "dim": dim})
                self.say(f"Travelling to {REALM_NAMES.get(dim, dim)}...", 6.0)
            return
        if not self.hosting:
            super().travel(dim)
            return
        old = self.dim
        if dim in self.bg:  # the realm the host walks into: saved, then loaded again as the host's own
            self._bg_close(dim)
        super().travel(dim)
        if any(g.dim == old or (g.going and g.going["dim"] == old) for g in self.ghosts.values()):
            self._bg_open(old)  # the realm left behind goes on for those in it

    # --- hosting: every frame -----------------------------------------------------------------------------------

    def net_tick(self, dt: float) -> None:
        if self._closing:
            self._bye_poll()
        self.lobby_tick(dt)
        if self.net_role == "host":
            self._host_poll()
        elif self.net_role == "join":
            self._join_poll()

    def net_after(self, dt: float) -> None:
        if self.net_role == "host":
            self._host_frame(dt)
        elif self.net_role == "join" and self.net is not None:
            self._join_frame(dt)

    def _host_poll(self) -> None:
        h = self.net
        if self._actor is None:
            self._me = self.player
        for kind, pid, obj in h.poll():
            if kind == "join":
                self._host_join(pid, obj)
            elif kind == "leave":
                self._host_leave(pid)
            else:
                g = self.ghosts.get(pid)
                if g is None:
                    continue
                try:
                    self._host_msg(g, obj)
                except _BAD as exc:
                    g.bad += 1
                    self.net_bad += 1
                    self.net_log = self.net_log[-19:] + [f"{type(exc).__name__}: {str(obj)[:80]}"]
                    if g.bad > 400:
                        h.kick(pid, "Too many bad messages")
        w = self.world
        if w is None or self.screen not in ("game", "generating"):
            return
        if w.changed is None:
            w.changed = []
        here = self.dim
        w.more = [(*c, GHOST_CHUNKS) for c in self._centres(here)]
        if self.bg:  # several worlds share the helpers: hand each its own results
            res = self.pool.poll()
            worlds = [w] + [b["st"]["world"] for b in self.bg.values()]
            for wd in worlds:
                if wd.inbox is None:
                    wd.inbox = []
                wd.inbox += [x for x in res if x[1] == wd.wid]
        elif w.inbox is not None:
            w.inbox = None if not w.inbox else w.inbox

    def _centres(self, dim: str) -> list:
        out = []
        for g in self.ghosts.values():
            if g.dim == dim:
                out.append((g.body.x, g.body.z))
            elif g.going and g.going["dim"] == dim and g.going.get("at"):
                out.append(tuple(g.going["at"]))
        return out

    def _host_frame(self, dt: float) -> None:
        h = self.net
        if h is None or self.world is None:
            return
        now = time.monotonic()
        t = self._t
        for g in self.ghosts.values():  # a player on the way to a realm nobody is in yet: it opens
            go = g.going
            if go is not None:
                dim = go["dim"]
                if dim != self.dim and dim not in self.bg:
                    self._bg_open(dim)
                if go["at"] is None:  # the realm's own way in
                    s = g.own["spawn"] if dim not in ("isles", "verge") else \
                        (self.gen_spawn if dim == self.dim else self.bg[dim]["st"]["gen_spawn"])
                    go["at"] = (s[0], s[2])
        # the realms without the host
        self._bg_acc = min(self._bg_acc + dt, 0.25)
        steps = int(self._bg_acc / TICK)
        self._bg_acc -= steps * TICK
        for dim in list(self.bg):
            cs = self._centres(dim)
            if not cs:
                self._bg_close(dim)
                continue
            with self._realm(dim):
                w = self.world
                w.more = [(*c, GHOST_CHUNKS) for c in cs[1:]]
                w.pump(cs[0][0], cs[0][1], GHOST_CHUNKS)
                w.meshes_out.clear()  # (nobody looks at this one)
                cast = self._cast()
                if cast:
                    self.env.time = self.time
                    self.env.set_time(self.tod)
                    for _ in range(steps):
                        with self.acting(cast[0]):
                            self.world_tick()
                        self._ghost_rides()
                self._arrivals()
                self._tell(now)
        if self.screen == "game":
            self._arrivals()
            self._tell(now)
        # the other players as the host sees them
        self.others = [g.remote for g in self.ghosts.values() if g.dim == self.dim and not g.away]
        for r in self.others:
            _glide(r, r.to, dt)
            r.attack_anim = max(0.0, r.attack_anim - dt * 4)
        if now - t["time"] >= 1.0:
            t["time"] = now
            h.broadcast({"t": "time", "tod": round(self.tod, 4), "wt": round(self.world_time, 1), "w": self.weather})
        if now - t["roster"] >= 2.0:
            t["roster"] = now
            self.roster = [[0, self.my_name(), 0, self.dim]] + [
                [g.pid, g.name, int(h.peers[g.pid].ping * 1000) if g.pid in h.peers else 0,
                 g.dim or (g.going or {}).get("dim", "over")] for g in self.ghosts.values()]
            h.broadcast({"t": "roster", "l": self.roster})
        for g in self.ghosts.values():
            if g.sounds:
                h.send(g.pid, {"t": "sfx", "l": g.sounds})
                g.sounds = []
            if g.sparks:
                h.send(g.pid, {"t": "fx", "l": g.sparks[:24]})
                g.sparks = []
            for key in g.queue[:6]:  # the saved changes of the chunks they asked for, a few each frame
                e = self._edits_of(g, key)
                if e:
                    h.send(g.pid, _ed(key, e))
            del g.queue[:6]
        h.flush()

    def _edits_of(self, g: Ghost, key: tuple) -> dict | None:
        if g.dim is None:
            return None
        w = self.world if g.dim == self.dim and g.dim not in self.bg else self.bg[g.dim]["st"]["world"] \
            if g.dim in self.bg else None
        return w.edits.get(key) if w is not None else None

    def _to(self, g: Ghost, obj: dict) -> None:
        if self.net is not None and g.pid in self.ghosts:
            self.net.send(g.pid, obj)

    def _spark(self, row: list, x: float, z: float) -> None:
        if self.net_role != "host":
            return
        me, dim = self._actor, self.dim
        for g in self.ghosts.values():
            if g.dim == dim and abs(g.body.x - x) < 40 and abs(g.body.z - z) < 40 and len(g.sparks) < 24:
                g.sparks.append(row + [1] if g is me else row)  # (1: it is their own doing, they heard it)

    def _tell(self, now: float) -> None:
        """For the realm in hand: the blocks that changed, and ten times a second what moves near each player."""
        w = self.world
        here = [g for g in self.ghosts.values() if g.dim == self.dim]
        cast = [g for g in here if not g.away]
        ch = w.changed
        if ch:
            w.changed = []
            for g in here:  # (one still loading too: what changes after their land was sent must reach them)
                subs = g.subs
                mine = [c for c in ch if (c[0] >> 4, c[2] >> 4) in subs]
                if mine:
                    self._to(g, {"t": "b", "c": _flat(mine)})
        if not cast:
            return
        key = "view" if self._bg_now is None else "bg"
        if now - self._t[key] >= 0.1:
            self._t[key] = now
            for g in cast:
                d = g.mirror.delta(self._sight(g, now))
                if d is not None:
                    self._to(g, {"t": "e", "d": d})
        if now - self._t["box"] >= 0.2 or self._bg_now is not None:
            if self._bg_now is None:
                self._t["box"] = now
            for g in cast:
                if g.view is not None:
                    self._view_sync(g)

    def _nid(self, e) -> str:  # noqa: ANN001 - the number a moving thing is known by on the wire
        n = getattr(e, "nid", 0)
        if not n:
            n = e.nid = self._next_id = getattr(self, "_next_id", 0) + 1
        return str(n)

    def _sight(self, g: Ghost, now: float) -> dict:
        bx, bz = g.body.x, g.body.z
        q, nid = net.q, self._nid
        mobs, drops, falls, shots, players = {}, {}, {}, {}, {}
        for m in self.mobs:
            if abs(m.x - bx) < VIEW and abs(m.z - bz) < VIEW and not m.gone:
                flags = (m.baby > 0) | (m.saddled << 1) | (m.tame << 2) | ((m.hurt > 0) << 3) | \
                    ((m.burning > 0) << 4) | ((m.attack_anim > 0) << 5) | (m.sitting << 6) | (m.asleep << 7)
                row = [m.kind, q(m.x), q(m.y), q(m.z), int(m.yaw) % 360, max(0, math.ceil(m.health)),
                       int(flags), int(m.flash * 5), int(m.swell * 10), int(m.phase), int(m.skin) & 0xFF,
                       int(m.barding) | ((m.packs is not None) << 3), m.label]
                if m.kind in E.MOUNTS:  # (its speed, jump and most health: the numbers shown for it)
                    row += [round(m.pace * 100), round(m.leap * 100), round(m.hp_max)]
                mobs[nid(m)] = row
        for d in self.drops:
            if abs(d.x - bx) < 40 and abs(d.z - bz) < 40:
                drops[nid(d)] = [q(d.x), q(d.y), q(d.z), d.item[0], d.item[1], d.item[2]]
        for f in self.falling:
            if abs(f.x - bx) < VIEW and abs(f.z - bz) < VIEW:
                falls[nid(f)] = [q(f.x), q(f.y), q(f.z), int(f.block), int(f.fuse * 5)]
        for s in self.shots:
            if abs(s.x - bx) < VIEW and abs(s.z - bz) < VIEW:
                shots[nid(s)] = [s.kind, q(s.x, 1), q(s.y, 1), q(s.z, 1), q(s.vx), q(s.vy), q(s.vz)]
        waves = [[q(w[0], 1), q(w[1], 1), q(w[2], 1), q(w[3], 1)] for w in self.waves]
        hazards = [[hz[0], q(hz[1], 1), q(hz[2], 1), q(hz[3], 1), int(hz[4] > 0), q(hz[7], 1), q(hz[8], 1)]
                   for hz in self.hazards]
        if self._bg_now is None and self._me is not None and self.screen == "game":
            p, inv = self._me, (self.inv if self._actor is None else self._actor.own["inv"])
            hp = self.health if self._actor is None else self._actor.own["health"]
            sw = self.swing if self._actor is None else self._actor.own["swing"]
            players["0"] = [q(p.x), q(p.y), q(p.z), int(p.yaw) % 360, int(p.pitch), inv.held[0] if inv.held else 0,
                            int(p.sneaking) | ((sw > 0.5) << 1) | ((hp <= 0) << 2) | (self.blocking << 3) |
                            (p.swimming << 4) | ((self.draw > 0) << 5) | ((self._actor is None and self.eat_time > 0) << 7) |
                            ((self.riding if self._actor is None else self._actor.own["riding"]) is not None) << 6,
                            armor_code(inv),
                            inv.slots[OFF][0] if inv.slots[OFF] else 0]
        for o in self.ghosts.values():
            if o is not g and o.dim == g.dim and not o.away:
                b = o.body
                players[str(o.pid)] = [q(b.x), q(b.y), q(b.z), int(b.yaw) % 360, int(b.pitch),
                                       o.inv.held[0] if o.inv.held else 0,
                                       int(b.sneaking) | ((now < o.swing_until) << 1) | ((o.own["health"] <= 0) << 2) |
                                       _pose_bits(o.pose) | ((o.own["riding"] is not None) << 6), armor_code(o.inv),
                                       o.inv.slots[OFF][0] if o.inv.slots[OFF] else 0]
        return {"m": mobs, "d": drops, "f": falls, "s": shots, "w": waves, "h": hazards, "p": players}

    # --- hosting: a player comes, a player goes -----------------------------------------------------------------

    def _host_join(self, pid: int, hello) -> None:  # noqa: ANN001
        h, r = self.net, self.record
        name = clean_text(hello.get("name") if isinstance(hello, dict) else "", 24) or f"Player {pid}"
        if name == self.my_name() or any(g.name == name for g in self.ghosts.values()):
            h.kick(pid, f"Somebody called {name} is already playing here: pick another name")
            return
        players = r.get("players")
        g = Ghost(self, pid, name, players.get(name) if isinstance(players, dict) else None)
        self.ghosts[pid] = g
        own = g.own
        self._to(g, {"t": "hi", "v": VERSION, "seed": int(r.get("seed", 0)), "mode": self.mode,
                     "grief": bool(r.get("grief")), "world": str(r.get("name", "World"))[:32],
                     "wyrm": bool(r.get("wyrm_dead")), "inv": g.inv.to_json(), "armor": g.inv.armor_json(),
                     "sel": g.inv.selected, "health": own["health"], "food": own["food"],
                     "saturation": own["saturation"], "xp": own["xp_total"], "adv": g.adv,
                     "spawn": [round(v, 2) for v in own["spawn"]], "look": [g.body.yaw, g.body.pitch],
                     "tod": round(self.tod, 4), "wt": round(self.world_time, 1), "w": self.weather,
                     "rules": clean_rules(r.get("rules"))})
        g.spawn_sent = own["spawn"]
        dim = g.home
        at = g.pos.get(dim)
        if at is None:
            dim, at = "over", list(own["spawn"])
            g.pos["over"] = at
        self._ghost_go(g, dim, first=True)
        self._t["roster"] = 0.0  # (everybody is told who is here now)
        self.net_note(f"{name} joined the game")

    def _host_leave(self, pid: int) -> None:
        g = self.ghosts.get(pid)
        if g is None:
            return
        if g.own["riding"] is not None and g.dim is not None and self._actor is None:
            with self._realm_of(g), self.acting(g):
                self.dismount()
        self.ghosts.pop(pid, None)
        players = self.record.get("players")
        if not isinstance(players, dict):
            players = self.record["players"] = {}
        players[g.name] = g.data()
        self._t["roster"] = 0.0
        self.net_note(f"{g.name} left the game")

    def host_kick(self, pid: int) -> None:
        if self.hosting and pid in self.ghosts:
            self.net.kick(pid, "Removed by the host")
            self._host_leave(pid)

    def _ghost_go(self, g: Ghost, dim: str, kind: str | None = None, respawn: bool = False,
                  first: bool = False) -> None:
        """Take a joined player to a realm (through a portal of ``kind``): they wait until its land stands."""
        b = g.body
        goal = None
        if g.dim is not None:
            g.pos[g.dim] = [round(b.x, 2), round(b.y, 2), round(b.z, 2)]
        if kind is not None:  # (in the turn of that player, in the realm they leave)
            dim, gx, gz, far = self.portal_route(kind)
            goal, at = (kind, gx, gz, far), (gx, gz)
        elif respawn:
            at = (g.own["spawn"][0], g.own["spawn"][2])
            g.pos.pop("over", None)
        elif g.pos.get(dim) is not None:
            at = (g.pos[dim][0], g.pos[dim][2])
        elif dim == "deep":
            at = (b.x, b.z)  # straight down
        else:
            at = None  # the realm's own way in (known once it is open)
        g.going = {"dim": dim, "goal": goal, "at": at, "respawn": respawn, "t": time.monotonic()}
        g.dim, g.away = None, True
        g.subs, g.queue, g.view, g.mirror = set(), [], None, net.Mirror()
        if not first:
            self._to(g, {"t": "wait", "dim": dim})

    def _arrivals(self) -> None:
        """In the realm in hand: the players on their way here whose land now stands are set down."""
        dim, w = self.dim, self.world
        for g in list(self.ghosts.values()):
            go = g.going
            if go is None or go["dim"] != dim:
                continue
            if go["at"] is None:
                continue
            x, z = go["at"]
            cx0, cz0 = math.floor(x) >> 4, math.floor(z) >> 4
            near = [(cx0 + dx, cz0 + dz) for dx in range(-2, 3) for dz in range(-2, 3)]
            if any(key not in w.chunks for key in near):
                continue
            b = g.body
            g.dim = dim
            with self.acting(g):
                b.x, b.z = x, z
                self.portal_goal = go["goal"]
                via = self.portal_landing()
                saved = g.pos.get(dim)
                if via is not None:
                    b.x, b.y, b.z = via
                elif go["respawn"]:
                    b.x, b.y, b.z = self.spawn
                elif saved is not None:
                    b.x, b.y, b.z = saved
                else:
                    lx, ly, lz = self._landing(math.floor(x), math.floor(z))
                    b.x, b.y, b.z = lx + 0.5, float(ly), lz + 0.5
                    gate = {"deep": B.DEEP_GATE, "isles": B.SKY_GATE}.get(dim)
                    if gate is not None:  # the way back, under their feet
                        self._set_blocks([(lx, ly - 1, lz, gate), (lx, ly, lz, B.AIR), (lx, ly + 1, lz, B.AIR)])
                b.vx = b.vy = b.vz = 0.0
                self._unbury(b)
                b.remember()
            g.going, g.jump_ok, g.t_pos = None, True, time.monotonic()
            g.remote.fresh = True
            self._to(g, {"t": "go", "dim": dim, "p": [round(b.x, 3), round(b.y, 3), round(b.z, 3)],
                         "via": via is not None})
            cx0, cz0 = math.floor(b.x) >> 4, math.floor(b.z) >> 4
            for dx in range(-2, 3):  # what was changed where they will stand goes along at once
                for dz in range(-2, 3):
                    key = (cx0 + dx, cz0 + dz)
                    g.subs.add(key)
                    e = w.edits.get(key)
                    if e:
                        self._to(g, _ed(key, e))

    # --- hosting: what a joined player says ---------------------------------------------------------------------

    def _host_msg(self, g: Ghost, m) -> None:  # noqa: ANN001
        if type(m) is not dict:
            raise ValueError
        t = m.get("t")
        if t == "p":
            self._msg_pos(g, m["v"])
        elif t in ("brk", "use", "hit"):
            self._msg_act(g, t, m)
        elif t == "inv":
            if _i(m["q"], 0, 1 << 30) == g.inv_seq:
                inv, armor = m["i"], m["a"]
                if type(inv) is not list or len(inv) > 37 or type(armor) is not list or len(armor) > 4:
                    raise ValueError
                g.inv.load(inv)
                g.inv.load_armor(armor)
                g.inv.selected = _i(m["s"], 0, 8)
                g.inv_base = g.inv.to_json()
        elif t == "me":
            own = g.own
            own["food"], own["saturation"] = _i(m["food"], 0, 20), _f(m["sat"], 0, 20)
            own["xp_total"] = _i(m["xp"], 0, 10 ** 7)
        elif t == "sub":
            self._msg_sub(g, m)
        elif t == "drop":
            self._msg_drop(g, m)
        elif t == "chat":
            text = clean_text(m.get("s"))
            now = time.monotonic()
            if text and now - g.t_chat > 0.3:
                g.t_chat = now
                self.net_chat(g.name, text)
        elif t == "here":
            if g.dim is not None:
                g.away = False
                g.jump_ok = True
        elif t == "travel":
            if m.get("dim") != "over" or g.dim in (None, "over"):
                raise ValueError  # (only the way home is asked for like this)
            with self._realm_of(g), self.acting(g):
                self._ghost_go(g, "over", respawn=bool(m.get("respawn")))
        elif t == "portal":
            kind = m.get("k")
            if kind not in ("deep", "isles", "verge") or g.dim is None or g.away:
                raise ValueError
            with self._realm_of(g), self.acting(g):
                from app.arcade.games.blockcraft.more import _PORTAL_OF

                b = g.body
                x, z = math.floor(b.x), math.floor(b.z)
                if kind in (_PORTAL_OF.get(self.world.get(x, math.floor(b.y + 0.2), z)),
                            _PORTAL_OF.get(self.world.get(x, math.floor(b.y + 1.2), z))):
                    self._ghost_go(g, "", kind=kind)
                else:
                    self._to(g, {"t": "stay"})
        elif t == "adv":
            key = m.get("k")
            if isinstance(key, str) and key in book._ADV and key not in g.adv:
                g.adv.append(key)
                self.net_note(f"{g.name} reached the goal: {book._ADV[key][1]}")
        elif t == "died":
            g.own["health"] = 0.0
            self.net_note(f"{g.name} {DEATHS.get(m.get('c'), 'died')}")
        elif t == "rin":  # in a saddle or a seat: the keys they hold
            v = m["i"]
            if type(v) is not list or len(v) != 4:
                raise ValueError
            g.ride_in = (_f(v[0], -1, 1), _f(v[1], -1, 1), bool(v[2]), bool(v[3]))
        elif t == "vset":
            self._msg_vset(g, m)
        elif t == "vend":
            g.view = None
        elif t in STAGE2_HOST:  # a drink, an enchant, a trade ... (stage2.py)
            self.stage2_host_msg(g, t, m)
        elif t == "sync":  # their picture of what moves was spoilt: a whole one again (not more than once a second)
            now = time.monotonic()
            if now - g.t_fix > 1.0:
                g.t_fix = now
                g.mirror = net.Mirror()
        else:
            raise ValueError

    def _msg_pos(self, g: Ghost, v) -> None:  # noqa: ANN001
        if type(v) is not list or len(v) != 8:
            raise ValueError
        x, y, z = _f(v[0]), _f(v[1], -64, 400), _f(v[2])
        yaw, pitch, flags = _f(v[3], -720, 720), _f(v[4], -90, 90), _i(v[5], 0, 255)
        sel, hp = _i(v[6], 0, 8), _f(v[7], 0, 20)
        if g.dim is None:
            return
        b, now = g.body, time.monotonic()
        if g.own["riding"] is not None:  # in a saddle or a seat: where they are is the host's to say
            b.yaw, b.pitch, g.t_pos = yaw % 360, pitch, now
            g.inv.selected, g.own["health"] = sel, hp
            return
        dt = max(now - g.t_pos, 0.02)
        step = math.dist((x, y, z), (b.x, b.y, b.z))
        sp = g.own["spawn"]
        if step > 14 + 90 * dt and not g.jump_ok and math.dist((x, y, z), sp) > 4:
            if now - g.t_fix > 0.5:  # too far in one step: they are put back
                g.t_fix = now
                self._to(g, {"t": "pos", "p": [round(b.x, 2), round(b.y, 2), round(b.z, 2)]})
            return
        g.jump_ok, g.t_pos = False, now
        b.remember()
        b.x, b.y, b.z, b.yaw, b.pitch = x, y, z, yaw % 360, pitch
        b.sneaking, b.on_ground, b.flying, b.in_water = bool(flags & 1), bool(flags & 2), bool(flags & 4), \
            bool(flags & 8)
        g.pose = (flags >> 4) & 15
        b.swimming = bool(g.pose & 2)
        b.eye_s = b.FLAT_EYE if b.swimming else b.EYE  # (lying flat: their box and eyes are low, as on their side)
        g.inv.selected = sel
        g.own["health"] = hp
        g.remote.put(x, y, z, yaw % 360, pitch, g.inv.held[0] if g.inv.held else 0,
                     (flags & 1) | ((now < g.swing_until) << 1) | ((hp <= 0) << 2) | _pose_bits(g.pose))
        g.remote.armor, g.remote.off = armor_code(g.inv), g.inv.slots[OFF][0] if g.inv.slots[OFF] else 0

    def _msg_sub(self, g: Ghost, m: dict) -> None:
        add, drop = m.get("a", []), m.get("d", [])
        if type(add) is not list or type(drop) is not list or len(add) > 128 or len(drop) > 256 or g.dim is None:
            raise ValueError
        cx0, cz0 = math.floor(g.body.x) >> 4, math.floor(g.body.z) >> 4
        for c in drop:
            if type(c) is list and len(c) == 2:
                g.subs.discard((c[0], c[1]) if type(c[0]) is int and type(c[1]) is int else None)
        for c in add:
            if type(c) is not list or len(c) != 2:
                raise ValueError
            key = (_i(c[0], -2000000, 2000000), _i(c[1], -2000000, 2000000))
            if abs(key[0] - cx0) > 20 or abs(key[1] - cz0) > 20 or len(g.subs) > 2500:
                continue
            if key not in g.subs:
                g.subs.add(key)
                g.queue.append(key)

    def _msg_drop(self, g: Ghost, m: dict) -> None:
        s, p, v = _slot(m["i"]), m["p"], m["v"]
        if s is None or type(p) is not list or len(p) != 3 or type(v) is not list or len(v) != 3 or g.dim is None:
            raise ValueError
        b = g.body
        x, y, z = _f(p[0]), _f(p[1], -64, 400), _f(p[2])
        if math.dist((x, y, z), (b.x, b.y + 1, b.z)) > 6:
            raise ValueError
        with self._realm_of(g):
            self._spawn_drop(x, y, z, s, v=(_f(v[0], -1, 1), _f(v[1], -1, 1), _f(v[2], -1, 1)),
                             delay=_f(m.get("d", 0.4), 0.0, 3.0))

    def _msg_act(self, g: Ghost, t: str, m: dict) -> None:
        """A joined player's hand on the world: checked, then done by the game's own code acting as them."""
        seq = _i(m["q"], 0, 1 << 30)
        held, at = _i(m["h"], 0, 1 << 20), m["at"]
        pred = m.get("c", [])
        if type(at) is not list or len(at) != 5 or type(pred) is not list or len(pred) > 64 or len(pred) % 4:
            raise ValueError
        x, y, z, yaw, pitch = _f(at[0]), _f(at[1], -64, 400), _f(at[2]), _f(at[3], -720, 720), _f(at[4], -90, 90)
        pos = _cell(m["p"]) if m.get("p") is not None else None
        for k in range(0, len(pred), 4):
            c = _cell(pred[k:k + 3])
            _i(pred[k + 3], 0, B.NB - 1)
            if pos is None or max(abs(c[0] - pos[0]), abs(c[1] - pos[1]), abs(c[2] - pos[2])) > 3:
                raise ValueError
        b = g.body
        ok = g.dim is not None and not g.away and math.dist((x, y, z), (b.x, b.y, b.z)) < 8 and g.own["health"] > 0
        if ok:
            with self._realm_of(g), self.acting(g):
                b.x, b.y, b.z, b.yaw, b.pitch = x, y, z, yaw % 360, pitch
                reach = (5.0 if self.creative else 4.5) + 1.5
                eye = (x, y + b.eye_height(), z)
                ok = (self.inv.held[0] if self.inv.held else 0) == held
                mob = None
                if m.get("m") is not None:
                    nid = _i(m["m"], 1, 1 << 40)
                    mob = next((o for o in self.mobs if getattr(o, "nid", 0) == nid and not o.dead), None)
                    ok = ok and mob is not None and math.dist(eye, (mob.x, mob.y + mob.height / 2, mob.z)) < \
                        reach + mob.width
                if pos is not None:
                    ok = ok and self.world.inside(*pos) and \
                        math.dist(eye, (pos[0] + 0.5, pos[1] + 0.5, pos[2] + 0.5)) < reach + 0.9
                if ok and t == "brk" and pos is not None:
                    self.break_block(*pos)
                elif ok and t == "hit" and mob is not None:
                    self.target_mob = mob
                    if m.get("f"):  # coming down on it: a harder blow
                        b.vy, b.on_ground = -0.2, False
                    self.attack()
                    b.vy = 0.0
                    mob.by = g
                elif ok and t == "use":
                    normal = tuple(m["n"]) if type(m.get("n")) is list else (0, 1, 0)
                    if normal not in _AXES:
                        raise ValueError
                    self.target = (pos, normal, 1.0) if pos is not None else None
                    self.target_mob = mob
                    self.keys = {Qt.Key.Key_Shift} if m.get("k") else set()
                    self.use_charge = _f(m["w"], 0, 1) if "w" in m else 0.0  # (a bow: how far it was drawn)
                    self.use_item(bool(m.get("f", True)))
                    self.use_charge = 0.0
                    self.target = self.target_mob = None
                else:
                    ok = False
                if ok and pred:  # what they showed themselves and the world does not agree with: the truth
                    get = self.world.get
                    fix = [(pred[k], pred[k + 1], pred[k + 2], get(pred[k], pred[k + 1], pred[k + 2]))
                           for k in range(0, len(pred), 4)]
                    fix = [c for k, c in enumerate(fix) if c[3] not in (B.BORDER, pred[k * 4 + 3])]
                    if fix:
                        self._to(g, {"t": "b", "c": _flat(fix)})
        if not ok:
            self._to(g, {"t": "no", "q": seq})

    def _msg_vset(self, g: Ghost, m: dict) -> None:
        rows = m["c"]
        if g.view is None or type(rows) is not list or len(rows) > 27 or g.dim is None:
            raise ValueError
        kind, pos = g.view
        with self._realm_of(g):
            slots = self._box_of(kind, pos)
            if slots is None:
                return
            for row in rows:
                if type(row) is not list or len(row) != 2:
                    raise ValueError
                k = _i(row[0], 0, len(slots) - 1)
                slots[k] = _slot(row[1])
                if k < len(g.view_sent):
                    g.view_sent[k] = row[1]
            if kind == "pak":
                self.pack_apply_at(pos, slots)

    def _box_of(self, kind: str, pos: tuple) -> list | None:
        """The slots of the chest, furnace or alembic at ``pos`` (None: none there); a mount's pack (horses.py)."""
        if kind == "che":
            return self.chests.get(pos)
        if kind == "pak":
            return self.pack_slots_at(pos)
        return getattr((self.furnaces if kind == "fur" else self.alembics).get(pos), "slots", None)

    def _view_open(self, g: Ghost, kind: str, pos: tuple) -> None:
        if kind == "che":
            slots = self.chest_slots(pos)
        elif kind == "pak":
            slots = self.pack_slots_at(pos)
        elif kind == "alc":
            slots = self.alembics.setdefault(pos, Alembic()).slots
        else:
            slots = self.furnaces.setdefault(pos, I.Furnace()).slots
        if slots is None:
            return
        g.view, g.view_sent = (kind, pos), _dense(slots)
        self._to(g, {"t": "view", "k": kind, "p": list(pos), "s": g.view_sent, "f": self._fire_of(kind, pos)})

    def _fire_of(self, kind: str, pos: tuple) -> list:
        if kind == "alc":  # (the alembic: how far the brew is, the brews its fuel has left)
            a = self.alembics.get(pos)
            return [round(a.time, 1), a.fuel, 0] if a is not None else []
        f = self.furnaces.get(pos) if kind == "fur" else None
        return [round(f.burn, 1), round(f.burn_total, 1), round(f.progress, 1)] if f is not None else []

    def _view_sync(self, g: Ghost) -> None:
        """Last write wins, slot by slot: what changed in the chest or furnace a joined player has open."""
        kind, pos = g.view
        b = self.world.get(*pos)
        slots = self._box_of(kind, pos)
        if slots is None or kind != "pak" and not (is_chest(b) if kind == "che" else b == B.ALEMBIC if kind == "alc" else
                                                   B.FURNACE <= b < B.FURNACE + 8):
            g.view = None
            self._to(g, {"t": "vend"})
            return
        now = _dense(slots)
        rows = [[k, now[k]] for k in range(len(now)) if k >= len(g.view_sent) or now[k] != g.view_sent[k]]
        fire = self._fire_of(kind, pos)
        if rows or (fire and (fire[0] > 0 or fire[2] > 0 or kind == "alc" and fire != g.view_fire)):
            g.view_fire = fire
            g.view_sent = now
            self._to(g, {"t": "vupd", "c": rows, "f": fire})

    # --- hosting: the tick, once for each player where it deals with "the player" -------------------------------

    def _split(self, things: list, cast: list) -> dict:
        """Each thing to the player nearest to it."""
        bodies = [self._body(a) for a in cast]
        out: dict = {id(a): [] for a in cast}
        for e in things:
            best, bd = cast[0], 1e18
            for a, b in zip(cast, bodies, strict=True):
                d = (e.x - b.x) ** 2 + (e.z - b.z) ** 2
                if d < bd:
                    best, bd = a, d
            out[id(best)].append(e)
        return out

    def _shared(self, name: str, attr: str) -> None:
        base = getattr(super(OnlineMixin, self), name)
        cast = self._cast() if self.net_role == "host" and self.ghosts else ()
        if len(cast) < 2:
            base()
            return
        parts = self._split(getattr(self, attr), cast)
        out: list = []
        for a in cast:
            with self.acting(a):
                setattr(self, attr, parts[id(a)])
                base()
                out += getattr(self, attr)
        setattr(self, attr, out)

    def _mob_tick(self) -> None:
        self._shared("_mob_tick", "mobs")

    def _drops_tick(self) -> None:
        self._shared("_drops_tick", "drops")

    def _shots_tick(self) -> None:
        self._shared("_shots_tick", "shots")

    def _hazards_tick(self) -> None:
        for other in self._others():  # the rings and the roots hurt the others too (they move only once)
            waves, hazards = [list(w) for w in self.waves], [list(h) for h in self.hazards]
            with self.acting(other):
                super()._hazards_tick()
            self.waves, self.hazards = waves, hazards
        super()._hazards_tick()

    def _boss_watch(self) -> None:
        charge = self.altar_charge
        for other in self._others():
            with self.acting(other):
                super()._boss_watch()
            self.altar_charge = charge
        super()._boss_watch()

    _random_ticks = _also("_random_ticks")
    _spawn_fish = _also("_spawn_fish")
    _wake_wyrm = _also("_wake_wyrm")
    _spawn_more = _also("_spawn_more")

    def plates_tick(self) -> None:
        super().plates_tick()
        for other in self._others():
            b = other.body
            c = (math.floor(b.x), math.floor(b.y + 0.01), math.floor(b.z))
            if other.own["health"] > 0 and self.world.get(*c) in B.PLATES:
                with self.acting(other):
                    self._press_plate(c, self.world.get(*c))

    def explode(self, x: float, y: float, z: float, power: float, blocks: bool = True) -> None:
        super().explode(x, y, z, power, blocks)
        for other in self._others():
            with self.acting(other):
                p = self.player
                dist = math.dist((p.x, p.y + 0.9, p.z), (x, y, z))
                if dist < power * 2:
                    f = 1 - dist / (power * 2)
                    self.damage(int((f * f + f) / 2 * 7 * power * 2 + 1) * 0.5, "explosion")
                    p.vx += (p.x - x) / max(dist, 0.5) * f
                    p.vy += 0.5 * f
                    p.vz += (p.z - z) / max(dist, 0.5) * f

    def mob_died(self, m: Mob) -> None:
        super().mob_died(m)
        if m.kind in BOSSES and m.kind != "sovereign":  # everybody who stood in the fight has beaten it
            # (the Sovereign's end is for everyone in the Verge: stage3.py)
            for other in self._others():
                b = self._body(other)
                if math.hypot(b.x - m.x, b.z - m.z) < 64:
                    with self.acting(other):
                        self.gain_xp(150)
                        self.say(f"The {BOSSES[m.kind]} is beaten!", 8.0)
                        self.award({"cinder_king": "king", "thornwarden": "warden", "wyrm": "wyrm"}[m.kind])

    def _mob_drops(self, m: Mob) -> None:
        by = getattr(m, "by", self._actor)
        if self.net_role == "host" and by is not self._actor and (by is None or by.pid in self.ghosts) and \
                any(a is by for a in self._cast()):
            with self.acting(by):  # (the one who struck it last has the fame of it)
                super()._mob_drops(m)
            return
        super()._mob_drops(m)

    def _weather_tick(self) -> None:
        if self._bg_now is None:
            super()._weather_tick()

    def _portal_tick(self) -> None:
        if self._actor is None:
            super()._portal_tick()

    def check_advancements(self) -> None:
        if self._actor is None:
            super().check_advancements()

    # --- what happens to "the player": to the host here, to a joined player over the wire -----------------------

    def damage(self, amount: float, cause: str = "") -> None:
        g = self._actor
        if g is not None:
            if g.own is not None and self.health > 0 and (not self.creative or cause == "void"):
                self._to(g, {"t": "hurt", "a": round(float(amount), 2), "c": cause})
            return
        self._cause = cause
        super().damage(amount, cause)

    def add_effect(self, name: str, seconds: float, level: int = 1) -> None:
        g = self._actor
        if g is not None:  # their own game works it on them; the copy here is for what the host decides
            self._to(g, {"t": "eff", "n": name, "s": round(float(seconds), 1), "l": int(level)})
            if name == "healing":
                return
        super().add_effect(name, seconds, level)

    def clear_effects(self, bad_only: bool = False) -> None:
        if self._actor is not None:
            self._to(self._actor, {"t": "eff", "n": "", "s": 0, "l": int(bad_only)})
        super().clear_effects(bad_only)

    def say(self, text: str, seconds: float = 3.5) -> None:
        if self._actor is not None:
            self._to(self._actor, {"t": "say", "s": text, "d": round(seconds, 1)})
        else:
            super().say(text, seconds)

    def gain_xp(self, points: int) -> None:
        if self._actor is not None:
            if points > 0:
                self._to(self._actor, {"t": "xp", "n": int(points)})
        else:
            super().gain_xp(points)

    def award(self, key: str) -> None:
        g = self._actor
        if g is not None:
            if key in book._ADV and key not in g.adv:
                self._to(g, {"t": "award", "k": key})
            return
        done = self.record.get("adv")
        had = isinstance(done, list) and key in done
        super().award(key)
        done = self.record.get("adv")
        if not had and isinstance(done, list) and key in done and self.net_role:
            if self.hosting:
                self.net_note(f"{self.my_name()} reached the goal: {book._ADV[key][1]}", local=False)
            else:
                self._say_host({"t": "adv", "k": key})

    def net_overlay(self, name: str) -> bool:
        """The game is about to open a container's screen: True when that is a joined player's to see, not ours."""
        g = self._actor
        if g is None:
            return False
        if name == "chest" and self.chest_pos is not None:
            self._view_open(g, "che", self.chest_pos)
        elif name == "furnace" and self.furnace_pos is not None:
            self._view_open(g, "fur", self.furnace_pos)
        elif name == "brew" and self.alembic_pos is not None:
            self._view_open(g, "alc", self.alembic_pos)
        elif name == "pack" and self.pack_pos is not None:
            self._view_open(g, "pak", self.pack_pos)
        return True

    def mount(self, horse: Mob, quiet: bool = False) -> None:
        if self.joined:
            return  # (the host seats a joined player and says so: "ride")
        g = self._actor
        if any(o.own["riding"] is horse for o in self.ghosts.values()):
            return  # (somebody else's seat; while we act as one of them, their slot holds the host's)
        super().mount(horse, quiet)
        if g is not None and self.riding is horse:
            g.ride_in = (0.0, 0.0, False, False)
            self._to(g, {"t": "ride", "m": int(self._nid(horse))})

    def dismount(self) -> None:
        g, m = self._actor, self.riding
        if self.joined and m is not None:  # ask to get down; until the host says so, down here already
            self._say_host({"t": "rin", "i": [0, 0, 0, 1]})
            self._ride_nid = 0
        super().dismount()
        if g is not None and m is not None and self.riding is None:
            b = g.body
            g.jump_ok = True
            self._to(g, {"t": "ride", "m": 0, "p": [round(b.x, 2), round(b.y, 2), round(b.z, 2)]})

    def ride_tick(self, forward: float, strafe: float, jump: bool, sneak: bool) -> None:
        if not self.joined:
            super().ride_tick(forward, strafe, jump, sneak)
            return
        m, p = self.riding, self.player  # joined: the host moves the mount; here the view sits on it and steers
        p.remember()
        p.prev_walked, p.prev_bob = p.walked, p.bob
        p.sprinting = p.sneaking = p.jumped = p.on_ground = False
        last = getattr(self, "_ride_yaw", None)
        if last is not None and last[0] is m and m.kind not in E.MOUNTS:
            p.yaw += (m.yaw - last[1] + 180) % 360 - 180  # the view goes round with the boat or the cart
        self._ride_yaw = (m, m.yaw)
        if m.kind in E.MOUNTS:
            self.charge_seen(m, jump)  # (the bar here; the host gathers the leap itself from the key held)
        self._seat()
        p.in_water = False
        now = [round(float(forward), 2), round(float(strafe), 2), int(bool(jump)), int(bool(sneak))]
        if now != self._ride_sent or self.tick_count % 10 == 0:
            self._ride_sent = now
            self._say_host({"t": "rin", "i": now})

    def _ghost_rides(self) -> None:
        """The joined players in a saddle or a seat, in the realm in hand: their mount goes as they steer it."""
        if self._actor is not None:
            return
        for g in list(self.ghosts.values()):
            if g.own["riding"] is None or g.dim != self.dim or g.away:
                continue
            lean, zoom = self._lean, self.ride_zoom  # (the host's own view is not theirs)
            with self.acting(g):
                self.ride_tick(*g.ride_in)
            self._lean, self.ride_zoom = lean, zoom
            b = g.body
            g.remote.put(b.x, b.y, b.z, b.yaw % 360, b.pitch, g.inv.held[0] if g.inv.held else 0,
                         ((time.monotonic() < g.swing_until) << 1) | _pose_bits(g.pose) | 64)

    def _die(self) -> None:
        super()._die()
        if self.hosting:
            self.net_note(f"{self.my_name()} {DEATHS.get(self._cause, 'died')}")
        elif self.joined:
            self._say_host({"t": "died", "c": self._cause})

    def attack(self) -> None:
        m = self.target_mob
        if self.joined:
            if m is not None and getattr(m, "nid", 0):
                p = self.player
                self._act("hit", None, mob=m.nid, extra={"f": bool(p.vy < -0.1 and not p.on_ground)})
                self.exhaustion += 0.1
                self.swing = 1.0
            return
        if m is not None and self._actor is None:
            m.by = None
        super().attack()

    # === the joined side ==========================================================================================

    def join_start(self, address: str, password: str = "", net_client: net.Client | None = None) -> None:
        """Ask to join the game at an address or with a join code (what was typed goes to net.py as it is);
        ``net_client``: a world FIND MATCH has joined already (findmatch.py)."""
        if self.net_role:
            if net_client is not None:
                net_client.close()
            return
        if self.screen in ("game", "generating"):
            self.leave_world()
        self.net = net_client or net.Client(address, GAME_ID, self.my_name(), password=password, version=VERSION)
        self.net_role, self.net_error = "join", ""
        self._hi = self._go = None
        self._waiting = False
        self.screen = "joining"
        self._clock_last = time.perf_counter()
        self._clock.start()

    def _join_drop(self, why: str) -> None:
        """The joined game is over (the host closed it, the line broke, it never opened)."""
        in_world = self.screen in ("game", "generating")
        if self.net is not None:
            self.net.close()
        self.net, self.net_role = None, ""
        self._clock.stop()
        self.others, self.roster = [], []
        self.net_error = why
        if in_world:
            self._reset_session()
            self.net_notice = why
            self.go_title()
        else:
            self.screen = "multi"
        self.set_mouse_captured(False)

    def _say_host(self, obj: dict) -> None:
        if self.net_role == "join" and self.net is not None:
            self.net.send(obj)

    def _join_poll(self) -> None:
        c = self.net
        msgs = c.poll()
        if c.state == "closed":
            self._join_drop(c.error or "The connection was lost")
            return
        for m in msgs:
            try:
                self._join_msg(m)
            except _BAD as exc:
                self.net_bad += 1
                self.net_log = self.net_log[-19:] + [f"{type(exc).__name__}: {str(m)[:80]}"]
            if self.net is not c:
                return

    def _join_msg(self, m) -> None:  # noqa: ANN001
        if type(m) is not dict:
            raise ValueError
        t = m.get("t")
        if t == "hi":
            self._hi = self._check_hi(m)
            return
        if t == "bye":  # the host is closing the game (said before the line goes: see ``_bye``)
            self._join_drop("The host closed the world")
            return
        if t == "go":
            dim = m["dim"]
            p = m["p"]
            if dim not in REALMS or not _is_place(p):
                raise ValueError
            self._join_go(dim, (float(p[0]), _f(p[1], -64, 400), float(p[2])))
            return
        if t in ("chat", "note"):
            text = clean_text(m.get("s"), 160 if t == "note" else CHAT_MAX)
            if not text:
                raise ValueError
            if t == "chat":
                self.chat_add(f"<{clean_text(m.get('n'), 24) or '?'}> {text}")
            else:
                self.chat_add(text, (255, 255, 120))
            return
        if t == "roster":
            rows = m["l"]
            if type(rows) is not list or len(rows) > 16:
                raise ValueError
            self.roster = [[_i(r[0], 0, 1 << 30), clean_text(r[1], 24), _i(r[2], 0, 100000),
                            r[3] if r[3] in REALMS else "over"] for r in rows]
            names = {r[0]: r[1] for r in self.roster}
            for o in self.others:
                o.name = names.get(o.pid, o.name)
            return
        w, p = self.world, self.player
        if w is None:
            return  # (what follows is of a world that is not open here yet)
        if t == "b":
            flat = m["c"]
            if type(flat) is not list or len(flat) > 40000 or len(flat) % 4:
                raise ValueError
            for k in range(0, len(flat), 4):
                _cell(flat[k:k + 3])
                _i(flat[k + 3], 0, B.NB - 1)
            put_blocks(w, flat)
        elif t == "ed":
            cx, cz = _i(m["c"][0], -2000000, 2000000), _i(m["c"][1], -2000000, 2000000)
            idx, val = m["i"], m["v"]
            if type(idx) is not list or type(val) is not list or len(idx) != len(val) or len(idx) > 32768:
                raise ValueError
            flat = []
            for i, b in zip(idx, val, strict=True):
                _i(i, 0, 32767)
                flat += ((cx << 4) | (i >> 11), i & 127, (cz << 4) | ((i >> 7) & 15), _i(b, 0, B.NB - 1))
            put_blocks(w, flat)
        elif self.screen != "game" or p is None:
            return
        elif t == "e":
            try:
                if type(m["d"]) is not dict:
                    raise ValueError
                self._tree = net.patch(self._tree, m["d"])
                if type(self._tree) is not dict:
                    raise ValueError
            except _BAD:  # the picture is spoilt: start again from a whole one
                self._tree = {}
                self._say_host({"t": "sync"})
                raise
            self._mirror()
        elif t == "no":
            olds = self._pending.pop(_i(m["q"], 0, 1 << 30), None)
            if olds:
                w.set_many(olds[1])  # the host said no: as it was
        elif t == "hurt":
            if self.health > 0:
                self.damage(_f(m["a"], 0, 1000), m.get("c") if m.get("c") in DEATHS else "mob")
        elif t == "push":
            v = m["v"]
            p.vx += _f(v[0], -3, 3)
            p.vy = max(p.vy, _f(v[1], -3, 3)) if v[1] > 0 else p.vy + _f(v[1], -3, 3)
            p.vz += _f(v[2], -3, 3)
        elif t == "fire":
            if not self.fireproof():
                self.fire = max(self.fire, _f(m["s"], 0, 30))
        elif t == "eff":
            if m.get("n") == "":
                self.clear_effects(bool(m.get("l")))
            elif isinstance(m.get("n"), str):
                self.add_effect(m["n"], _f(m["s"], 0, 1800), _i(m["l"], 1, 5))
        elif t == "flash":
            self.flash = 1.0
        elif t == "say":
            LifeSay(self, clean_text(m.get("s"), 160), _f(m.get("d", 3.5), 0.5, 20))
        elif t == "xp":
            super().gain_xp(_i(m["n"], 1, 5000))
        elif t == "award":
            if isinstance(m.get("k"), str):
                self.award(m["k"])
        elif t == "sfx":
            for row in m["l"][:12]:
                if not isinstance(row[0], str) or len(row[0]) > 40:
                    raise ValueError
                self.sfx.play(row[0], _f(row[1], 0, 1.5))
        elif t == "fx":
            self._join_fx(m["l"])
        elif t == "slots":
            self._join_slots(m)
        elif t == "time":
            self.tod = _f(m["tod"], 0, 1) % 1.0
            self.world_time = _f(m["wt"], 0, 1e12)
            if m.get("w") in ("clear", "rain", "storm"):
                self.weather = m["w"]
        elif t in ("pos", "spawn"):
            if not _is_place(m["p"]):
                raise ValueError
            at = (float(m["p"][0]), _f(m["p"][1], -64, 400), float(m["p"][2]))
            if t == "spawn":
                self.spawn = at
            else:
                p.x, p.y, p.z = at
                p.vx = p.vy = p.vz = 0.0
                p.remember()
        elif t == "wait":
            self._waiting = True
            self.say(f"Travelling to {REALM_NAMES.get(m.get('dim'), 'another realm')}...", 8.0)
        elif t == "stay":
            self._waiting = False
        elif t == "ride":
            nid = _i(m["m"], 0, 1 << 40)
            self._ride_nid = nid
            if nid == 0:
                if self.riding is not None:  # (the copy here is free again: it can be aimed at, got into again)
                    self.riding.ridden = False
                self.riding, self._ride_sent = None, []
                self.ride_zoom, self._lean = 1.0, 0.0
                if _is_place(m.get("p")):
                    p.x, p.y, p.z = float(m["p"][0]), _f(m["p"][1], -64, 400), float(m["p"][2])
                    p.vx = p.vy = p.vz = 0.0
                    p.fall = 0.0
                    p.remember()
            else:
                self._ride_find()
        elif t == "view":
            self._join_view(m)
        elif t == "vupd":
            self._join_vupd(m)
        elif t == "vend":
            if self._view is not None and self.overlay in ("chest", "furnace", "brew", "pack"):
                self._view = None
                self.close_container()
            self._view = None
        elif t in STAGE2_JOIN or t == "s3":  # (s3: the end of the Verge and its words: stage3.py)
            self.stage2_join_msg(t, m)
        else:
            raise ValueError

    def _check_hi(self, m: dict) -> dict:
        if m.get("v") != VERSION:
            raise ValueError
        return {"seed": _i(m["seed"], -(1 << 62), 1 << 62), "mode": "creative" if m.get("mode") == "creative" else
                "survival", "grief": bool(m.get("grief")), "name": clean_text(m.get("world"), 32) or "World",
                "wyrm_dead": bool(m.get("wyrm")), "inv": m["inv"] if type(m["inv"]) is list else [],
                "armor": m.get("armor") if type(m.get("armor")) is list else [], "sel": _i(m["sel"], 0, 8),
                "health": _f(m["health"], 0, 20), "food": _i(m["food"], 0, 20), "sat": _f(m["saturation"], 0, 20),
                "xp": _i(m["xp"], 0, 10 ** 7),
                "adv": [a for a in m["adv"] if isinstance(a, str) and a in book._ADV][:400],
                "spawn": [_f(v) for v in m["spawn"][:3]], "look": [_f(m["look"][0], -720, 720),
                                                                    _f(m["look"][1], -90, 90)],
                "tod": _f(m["tod"], 0, 1), "wt": _f(m["wt"], 0, 1e12),
                "w": m["w"] if m.get("w") in ("clear", "rain", "storm") else "clear",
                "rules": clean_rules(m.get("rules"))}

    def _join_go(self, dim: str, pos: tuple) -> None:
        """The host has set this player down in a realm: build its land around them here."""
        self._waiting = False
        self._go = pos
        self._tree = {}
        self._by_id = {"m": {}, "d": {}, "f": {}, "s": {}, "p": {}}
        cx0, cz0 = math.floor(pos[0]) >> 4, math.floor(pos[2]) >> 4
        self._subs = {(cx0 + dx, cz0 + dz) for dx in range(-2, 3) for dz in range(-2, 3)}  # (sent with this)
        self._pending = {}
        self._view = None
        self.others = []
        if self.world is None or self.player is None:  # the first time: the world opens
            hi = self._hi
            if hi is None:
                raise ValueError
            rec = {"name": hi["name"], "seed": hi["seed"], "mode": hi["mode"], "fmt": 2, "grief": hi["grief"],
                   "wyrm_dead": hi["wyrm_dead"], "dim": dim, "visited": True, "mobs": [], "online": True,
                   "player": [pos[0], pos[1], pos[2], hi["look"][0], hi["look"][1], hi["health"] or 20.0, hi["food"],
                              hi["sat"], hi["xp"], 300, False],
                   "spawn": hi["spawn"], "inv": hi["inv"], "armor": hi["armor"], "sel": hi["sel"], "tod": hi["tod"],
                   "time": hi["wt"], "adv": hi["adv"], "weather": [hi["w"], 600], "rules": hi["rules"]}
            self.start_world(rec)
            self.worlds[:] = [r for r in self.worlds if r is not rec]  # (never one of this computer's own worlds)
            self.gen_label = "Joining the world"
            return
        if self.screen == "generating":
            raise ValueError
        super().travel(dim)
        self.player.x, self.player.z = pos[0], pos[2]
        self.gen_at = (pos[0], pos[2])

    def _enter_world(self) -> None:
        super()._enter_world()
        if self.joined:
            p = self.player
            if self._go is not None:
                p.x, p.y, p.z = self._go
                p.remember()
            self.portal_hold = True
            self._say_host({"t": "here"})

    def _arrive(self) -> None:
        if not self.joined:
            super()._arrive()
            return
        p = self.player
        p.x, p.y, p.z = self._go or (p.x, p.y, p.z)
        p.vx = p.vy = p.vz = 0.0
        p.fall = 0.0
        p.flying = p.flying and self.creative
        p.remember()
        self.env.realm = self.dim
        self.env.set_time(self.tod)
        self.travelling = False
        self.portal_hold = True
        self.screen, self.overlay, self.acc = "game", None, 0.0
        self.capture_if_playing()
        super().say(f"You enter {REALM_NAMES[self.dim]}", 4.5)
        if self.dim == "verge":  # (no gate home until the Sovereign falls: stage3.py)
            super().say("Way home: beat the Sovereign, or Esc > Return to the Overworld", 9.0)
        elif self.dim != "over":
            super().say("Way home: back the way you came, or Esc > Return to the Overworld", 9.0)
        self.award(self.dim if self.dim in ("deep", "isles", "verge") else "")
        self._say_host({"t": "here"})

    def portal_travel(self, kind: str) -> None:
        if self._actor is not None:
            return
        if not self.joined:
            super().portal_travel(kind)
            return
        if not self._waiting:
            self._waiting = True
            self.portal_time = 0.0
            self.portal_hold = True
            self.sfx.play("portal_travel")
            self._say_host({"t": "portal", "k": kind})

    def respawn(self) -> None:
        if self.joined and self.dim != "over":  # home is in the overworld: the host takes them there
            self.health, self.food, self.saturation, self.air, self.fire, self.exhaustion = 20.0, 20, 5.0, 300, 0.0, 0.0
            self.overlay = None
            self._waiting = True
            self._say_host({"t": "travel", "dim": "over", "respawn": True})
            return
        super().respawn()

    # --- the joined side: every frame ---------------------------------------------------------------------------

    def _join_frame(self, dt: float) -> None:
        c = self.net
        if self.screen == "game" and self.player is not None and c.state == "joined":
            now = time.monotonic()
            t, p = self._t, self.player
            if now - t["pos"] >= 0.055:
                t["pos"] = now
                flags = int(p.sneaking) | (p.on_ground << 1) | (p.flying << 2) | (p.in_water << 3) | \
                    (self.blocking << 4) | (p.swimming << 5) | ((self.draw > 0) << 6) | ((self.eat_time > 0) << 7)
                c.send({"t": "p", "v": [round(p.x, 2), round(p.y, 2), round(p.z, 2), round(p.yaw % 360, 1),
                                        round(p.pitch, 1), flags, self.inv.selected, round(max(self.health, 0.0), 1)]})
            if now - t["inv"] >= 0.1:
                t["inv"] = now
                self._join_inv()
                me = [int(self.food), round(self.saturation, 1), int(self.xp_total)]
                if me != self._me_sent:
                    self._me_sent = me
                    c.send({"t": "me", "food": me[0], "sat": me[1], "xp": me[2]})
                self._join_box()
            if self._ride_nid and self.riding is None:
                self._ride_find()
            if now - t["sub"] >= 0.25:
                t["sub"] = now
                self._join_subs()
                for q in [q for q, v in self._pending.items() if now - v[0] > 4.0]:
                    del self._pending[q]
            for kind in ("m", "p"):
                for e in self._by_id[kind].values():
                    _glide(e, e.to, dt)
                    if kind == "m":
                        if e.dead:
                            e.death += dt
                        e.hurt = max(0.0, e.hurt - dt)
                    e.attack_anim = max(0.0, e.attack_anim - dt * 4)
            if self.riding is not None:  # the seat goes with the mount as it glides, frame by frame, not a tick behind
                self._seat()
                p.remember()
            self._trail_acc = getattr(self, "_trail_acc", 0.0) + dt
            if self._trail_acc >= TICK:  # a wyrm's body follows where its head has been
                self._trail_acc = 0.0
                for e in self.mobs:
                    if e.kind == "wyrm":
                        e.trail.insert(0, (e.x, e.y, e.z))
                        del e.trail[30:]
            for kind in ("d", "f"):
                for e in self._by_id[kind].values():
                    _glide(e, e.to, dt, False)
                    e.age += dt
            for s in self._by_id["s"].values():
                s.px, s.py, s.pz = s.x, s.y, s.z
                s.x += s.vx * dt * 20
                s.y += s.vy * dt * 20
                s.z += s.vz * dt * 20
        c.flush()

    def _ride_find(self) -> None:
        """The mount the host has us on, as mirrored here (it may come a moment after the word)."""
        e = self._by_id["m"].get(str(self._ride_nid)) if self._ride_nid else None
        if e is not None and self.riding is not e:
            self.riding, self._ride_yaw = e, None
            e.ridden = True
            self.player.flying = False

    def _join_inv(self) -> None:
        now = [self.inv.to_json(), self.inv.armor_json(), self.inv.selected, self._inv_seq]
        if now != self._inv_sent:
            self._inv_sent = now
            self._say_host({"t": "inv", "i": now[0], "a": now[1], "s": now[2], "q": now[3]})

    def _join_subs(self) -> None:
        """Ask the host for the changes of the chunks around (and say which are behind us now)."""
        p = self.player
        cx0, cz0 = math.floor(p.x) >> 4, math.floor(p.z) >> 4
        r = min(int(self.opts.get("chunks", 10)) + 1, 14)
        add = []
        for dx, dz in self.world._order or ():
            if abs(dx) <= r and abs(dz) <= r and (cx0 + dx, cz0 + dz) not in self._subs:
                add.append([cx0 + dx, cz0 + dz])
                if len(add) >= 96:
                    break
        drop = [k for k in self._subs if abs(k[0] - cx0) > r + 4 or abs(k[1] - cz0) > r + 4][:200]
        if add or drop:
            self._subs.update((a[0], a[1]) for a in add)
            self._subs.difference_update(drop)
            self._say_host({"t": "sub", "a": add, "d": [list(k) for k in drop]})

    def _mirror(self) -> None:
        """Make the things that move here what the host's picture of them says."""
        tree, by = self._tree, self._by_id
        if type(tree) is not dict:
            self._tree = {}
            return
        rng = self.rng

        def sync(kind: str, make, update) -> list:  # noqa: ANN001
            rows = tree.get(kind)
            have = by[kind]
            if type(rows) is not dict:
                rows = {}
            for key in [k for k in have if k not in rows]:
                del have[key]
            for key, row in list(rows.items())[:300]:
                try:
                    e = have.get(key)
                    if e is None:
                        e = have[key] = make(row)
                        e.nid = int(key)
                    update(e, row)
                except _BAD:
                    have.pop(key, None)
                    self.net_bad += 1
            return list(have.values())

        def mob_new(row: list) -> Mob:
            if row[0] not in E.MODELS or row[0] == "player":
                raise ValueError
            m = Mob(row[0], _f(row[1]), _f(row[2], -64, 400), _f(row[3]), rng)
            m.yaw = _f(row[4], 0, 360)
            m.to = (m.x, m.y, m.z, m.yaw)
            return m

        def mob_set(m: Mob, row: list) -> None:
            m.to = (_f(row[1]), _f(row[2], -64, 400), _f(row[3]), _f(row[4], 0, 360))
            hp, flags = _f(row[5], 0, 100000), _i(row[6], 0, 255)
            if hp < m.health and hp > 0:
                m.hurt = 0.4
            m.health = hp
            if bool(flags & 1) != (m.baby > 0):
                m.make_baby(60.0 if flags & 1 else 0.0)
            m.saddled, m.tame, m.sitting = bool(flags & 2), bool(flags & 4), bool(flags & 64)
            if flags & 8:
                m.hurt = max(m.hurt, 0.2)
            m.burning = 1.0 if flags & 16 else 0.0
            if flags & 32:
                m.attack_anim = 1.0
            m.flash, m.swell, m.phase = _i(row[7], 0, 50) / 5, _i(row[8], 1, 100) / 10, _i(row[9], 0, 9)
            m.asleep = bool(flags & 128)
            m.skin = _i(row[10], 0, 255) if len(row) > 10 else 0
            if len(row) > 12:
                gear = _i(row[11], 0, 15)
                m.barding = min(gear & 7, 4) if m.kind == "horse" else 0
                if not gear & 8:
                    m.packs = None
                elif m.packs is None:
                    m.packs = [None] * 15  # (drawn with its chest; what is in it the host shows when opened)
                m.label = clean_text(row[12], 16)
            if len(row) > 15 and m.kind in E.MOUNTS:
                m.pace, m.leap = _f(row[13], 50, 140) / 100, _f(row[14], 50, 140) / 100
                m.hp_max = _f(row[15], 0, 40)

        def drop_new(row: list) -> ItemEntity:
            d = ItemEntity(_f(row[0]), _f(row[1], -64, 400), _f(row[2]), [0, 1, 0], 0.0, 0.0, 0.0, 0.0)
            d.to = (d.x, d.y, d.z)
            return d

        def drop_set(d: ItemEntity, row: list) -> None:
            d.to = (_f(row[0]), _f(row[1], -64, 400), _f(row[2]))
            d.item = _slot(row[3:6])

        def fall_new(row: list) -> BlockEntity:
            f = BlockEntity(_f(row[0]), _f(row[1], -64, 400), _f(row[2]), _i(row[3], 1, B.NB - 1))
            f.to = (f.x, f.y, f.z)
            return f

        def fall_set(f: BlockEntity, row: list) -> None:
            f.to = (_f(row[0]), _f(row[1], -64, 400), _f(row[2]))
            f.fuse = _i(row[4], 0, 1000) / 5

        def shot_new(row: list) -> Shot:
            if row[0] not in Shot.KINDS:
                raise ValueError
            return Shot(row[0], _f(row[1]), _f(row[2], -64, 400), _f(row[3]), (row[1], row[2], row[3] + 1.0))

        def shot_set(s: Shot, row: list) -> None:
            s.x, s.y, s.z = _f(row[1]), _f(row[2], -64, 400), _f(row[3])
            s.vx, s.vy, s.vz = _f(row[4], -5, 5), _f(row[5], -5, 5), _f(row[6], -5, 5)

        def player_new(_row: list) -> Remote:
            return Remote(0, "", rng)

        def player_set(r: Remote, row: list) -> None:
            r.pid = r.nid
            r.put(_f(row[0]), _f(row[1], -64, 400), _f(row[2]), _f(row[3], 0, 360), _f(row[4], -90, 90),
                  _i(row[5], 0, 1 << 20), _i(row[6], 0, 255))
            r.armor, r.off = _i(row[7], 0, 1023), _i(row[8], 0, 1 << 20)

        self.mobs = sync("m", mob_new, mob_set)
        self.drops = sync("d", drop_new, drop_set)
        self.falling = sync("f", fall_new, fall_set)
        self.shots = sync("s", shot_new, shot_set)
        self.others = sync("p", player_new, player_set)
        names = {r[0]: r[1] for r in self.roster}
        for o in self.others:
            o.name = names.get(o.pid, o.name)
        waves, hazards = tree.get("w"), tree.get("h")
        try:
            self.waves = [[_f(w[0]), _f(w[1]), _f(w[2]), _f(w[3], 0, 200), 99.0, 0.0] for w in (waves or [])[:32]]
            self.hazards = [[h[0], _f(h[1]), _f(h[2]), _f(h[3]), 1.0 if h[4] else 0.0, 0.3, 0.0, _f(h[5]), _f(h[6])]
                            for h in (hazards or [])[:64] if h[0] in ("roots", "vent", "bolt", "cloud", "rift")]
        except _BAD:
            self.waves, self.hazards = [], []
        if self.target_mob is not None and self.target_mob not in self.mobs:
            self.target_mob = None

    def _join_fx(self, rows) -> None:  # noqa: ANN001
        p, pt = self.player, self.particles
        for row in rows[:24]:
            kind, x, y, z = row[0], _f(row[1]), _f(row[2], -64, 400), _f(row[3])
            mine = len(row) > (5 if kind in ("b", "h") else 7)
            if kind == "b":
                b = _i(row[4], 1, B.NB - 1)
                pt.burst(int(x), int(y), int(z), b)
                if not mine:  # somebody else broke it: the sound of that, fainter with the distance
                    d = math.dist((x, y, z), (p.x, p.y, p.z))
                    if d < 24:
                        self.sfx.play(f"dig_{material_of(b)}", max(0.1, 1 - d / 24))
            elif kind == "p":
                pt.puff(x, y, z, tuple(_i(c, 0, 255) for c in row[4][:3]), _i(row[5], 1, 40), _f(row[6], 0, 2))
            elif kind == "h":
                pt.hearts(x, y, z, p.yaw, _i(row[4], 1, 8))

    def _join_slots(self, m: dict) -> None:
        """What the host's code did to what this player carries (a block placed, a tool worn, a thing picked up)."""
        inv = self.inv
        for row in m["c"][:40]:
            k, old, new = _i(row[0], 0, 35), _slot(row[1]), _slot(row[2])
            if inv.slots[k] == old:
                inv.slots[k] = new
                continue
            if old is not None:  # (it was moved since: take as many from wherever they are now)
                n = old[1]
                for j, s in enumerate(inv.slots):
                    if n > 0 and s is not None and s[0] == old[0]:
                        take = min(n, s[1])
                        s[1] -= take
                        n -= take
                        if s[1] <= 0:
                            inv.slots[j] = None
            if new is not None:
                left = inv.add(*new)
                if left:
                    self._spawn_drop(self.player.x, self.player.y + 1.0, self.player.z, [new[0], left, new[2]])
        self._inv_seq = _i(m["q"], 0, 1 << 30)
        self._join_inv()

    def _join_view(self, m: dict) -> None:
        kind, pos = m.get("k"), _cell(m["p"])
        if kind == "che":
            self.chests[pos] = _slots(m["s"], CHEST_SLOTS)
            self.chest_pos = pos
            self._view_sent = _dense(self.chests[pos])
        elif kind == "fur":
            f = self.furnaces[pos] = I.Furnace()
            f.slots = _slots(m["s"], 3)
            self._fire(f, m.get("f"))
            self.furnace_pos = pos
            self._view_sent = _dense(f.slots)
        elif kind == "alc":
            a = self.alembics[pos] = Alembic()
            a.slots = _slots(m["s"], 5)
            self._brew_state(a, m.get("f"))
            self.alembic_pos = pos
            self._view_sent = _dense(a.slots)
        elif kind == "pak":  # a mount's pack: the saddle, the barding, its chest (horses.py)
            if type(m["s"]) is not list or len(m["s"]) not in (2, 17):
                raise ValueError
            self._pack_views[pos] = _slots(m["s"], len(m["s"]))
            self.pack_pos = pos
            self._view_sent = _dense(self._pack_views[pos])
        else:
            raise ValueError
        self._view = (kind, pos)
        self.open_overlay({"che": "chest", "fur": "furnace", "alc": "brew", "pak": "pack"}[kind])

    @staticmethod
    def _brew_state(a, row) -> None:  # noqa: ANN001
        if type(row) is list and len(row) == 3:
            a.time, a.fuel = _f(row[0], 0, 100), _i(row[1], 0, 100)

    @staticmethod
    def _fire(f, row) -> None:  # noqa: ANN001
        if type(row) is list and len(row) == 3:
            f.burn, f.burn_total, f.progress = _f(row[0], 0, 1e5), _f(row[1], 0, 1e5), _f(row[2], 0, 1e5)

    def _box_slots(self) -> list | None:
        if self._view is None:
            return None
        kind, pos = self._view
        return self._box_of(kind, pos)

    def _join_vupd(self, m: dict) -> None:
        slots = self._box_slots()
        if slots is None:
            return
        for row in m["c"][:27]:
            k = _i(row[0], 0, len(slots) - 1)
            slots[k] = _slot(row[1])
            self._view_sent[k] = row[1]
        if self._view[0] == "fur":
            self._fire(self.furnaces[self._view[1]], m.get("f"))
        elif self._view[0] == "alc":
            self._brew_state(self.alembics[self._view[1]], m.get("f"))

    def _join_box(self) -> None:
        """The chest or furnace open here: tell the host the slots this player changed; say when it is shut."""
        slots = self._box_slots()
        if slots is None:
            return
        now = _dense(slots)
        rows = [[k, now[k]] for k in range(len(now)) if now[k] != self._view_sent[k]]
        if rows:  # (before the word that it is shut: a slot changed just before it was closed is not lost)
            self._view_sent = now
            self._say_host({"t": "vset", "c": rows})
        if self.overlay not in ("chest", "furnace", "brew", "pack"):
            kind, pos = self._view
            self._view = None
            {"che": self.chests, "fur": self.furnaces, "alc": self.alembics, "pak": self._pack_views}[kind].pop(pos, None)
            self._say_host({"t": "vend"})

    # --- the joined side: the world is the host's ---------------------------------------------------------------

    def world_tick(self) -> None:
        if not self.joined:
            super().world_tick()
            if self.ghosts:
                self._ghost_rides()
            return
        if self.world.wake:  # (the host runs the water and the lava: what they change comes over the wire)
            self.world.wake.clear()
        p, t = self.player, self.tick_count
        self._portal_tick()
        held = self.inv.held
        if held is not None and held[0] == B.WYRM_PLUME and p.vy < -0.12 and not (p.on_ground or p.flying or
                                                                                 p.in_water):
            p.vy = -0.12  # the Wyrm's Plume: down like a feather
            p.fall = 0.0
        if t % 20 == 13:
            self.check_advancements()
        if t % 10 == 4:
            self.exposed = self.dim == "over" and self.rain > 0.3 and \
                self.raining_at(math.floor(p.x), math.floor(p.y + 1.7), math.floor(p.z))
            if self.exposed and self.fire > 0:
                self.fire = 0.0
            near = [m for m in self.mobs if m.kind in BOSSES and not m.dead and math.dist((m.x, m.z), (p.x, p.z)) < 64]
            self.boss = min(near, key=lambda m: math.dist((m.x, m.z), (p.x, p.z)), default=None)
        for wv in self.waves:
            wv[3] += 0.45

    def _set_blocks(self, changes: list) -> None:
        if not self.joined:
            super()._set_blocks(changes)
            return
        get = self.world.get  # shown here at once; the host is asked (and may say no)
        if self._pred is not None:
            self._pred += [(c[0], c[1], c[2], c[3], get(c[0], c[1], c[2])) for c in changes]
            self.world.set_many(changes)

    def _spawn_drop(self, x: float, y: float, z: float, s: list, scatter: float = 0.1, delay: float = 0.4,
                    v: tuple | None = None) -> None:
        if not self.joined:
            super()._spawn_drop(x, y, z, s, scatter, delay, v)
            return
        if v is None:
            v = (self.rng.uniform(-scatter, scatter), 0.2, self.rng.uniform(-scatter, scatter))
        self._join_inv()
        self._say_host({"t": "drop", "i": [int(s[0]), int(s[1]), int(s[2])], "p": [round(x, 2), round(y, 2),
                                                                                   round(z, 2)],
                        "v": [round(float(c), 3) for c in v], "d": round(delay, 1)})

    def _start_fall(self, x: int, y: int, z: int) -> None:
        if not self.joined:
            super()._start_fall(x, y, z)

    def spill_chest(self, pos: tuple, block: int) -> None:
        if not self.joined:
            super().spill_chest(pos, block)

    def _act(self, kind: str, pos: tuple | None, pred: list | None = None, mob: int | None = None,
             extra: dict | None = None) -> None:
        """Send an intent to the host (with what was already shown here, to be taken back on a no)."""
        p = self.player
        self._join_inv()
        self._seq += 1
        msg = {"t": kind, "q": self._seq, "h": self.inv.held[0] if self.inv.held else 0,
               "at": [round(p.x, 3), round(p.y, 3), round(p.z, 3), round(p.yaw % 360, 1), round(p.pitch, 1)]}
        if pos is not None:
            msg["p"] = [int(pos[0]), int(pos[1]), int(pos[2])]
        if mob is not None:
            msg["m"] = int(mob)
        if pred:
            msg["c"] = _flat(pred)
            self._pending[self._seq] = (time.monotonic(), [(c[0], c[1], c[2], c[4]) for c in pred])
        if extra:
            msg.update(extra)
        self._say_host(msg)

    def break_block(self, x: int, y: int, z: int) -> None:
        if not self.joined:
            super().break_block(x, y, z)
            return
        b = self.world.get(x, y, z)
        if b == B.ANCHOR and self.dim == "verge" and not self.creative:  # (an anchor stone is struck: the host says)
            self._act("use", (x, y, z), [], extra={"n": [0, 1, 0], "f": True, "k": False})
            return
        if b in (B.AIR, B.BORDER) or ((B.HARDNESS[b] < 0 or b == B.BEDROCK) and not self.creative):
            return
        new = B.WATER if B.WATER_PLANTS[b] else B.AIR
        self.world.set_many([(x, y, z, new)])
        self._act("brk", (x, y, z), [(x, y, z, new, b)])
        self.exhaustion += 0.005

    def use_item(self, fresh: bool = True) -> None:
        if not self.joined:
            super().use_item(fresh)
            return
        t, m, held = self.target, self.target_mob, self.inv.held
        sneak = Qt.Key.Key_Shift in self.keys and (held is not None or m is not None)  # (a mount's pack: horses.py)
        pos = normal = None
        pred: list = []
        if m is None and t is not None:
            pos, normal, _ = t
            b = self.world.get(*pos)
            if not sneak and b == B.CRAFTING_TABLE:  # (what needs no world is done here)
                self.open_overlay("crafting")
                return
            if not sneak and b in (B.RUNE_BENCH, B.SMITH_BLOCK, B.WHETWHEEL):  # (worked here, on what they carry)
                if fresh:
                    self.bench_pos = pos
                    self.open_overlay({B.RUNE_BENCH: "runes", B.SMITH_BLOCK: "smith", B.WHETWHEEL: "whet"}[b])
                    if b == B.RUNE_BENCH and not self._ench_seed:
                        self._say_host({"t": "ench", "n": 0})  # (what does the bench offer me?)
                return
            plain = sneak or not (b in B.SIGNAL_BLOCKS or b in B.MACHINE_BLOCKS or b in B.USE2 or is_chest(b) or
                                  B.FURNACE <= b < B.FURNACE + 8 or b in (B.BED, B.TNT, B.HEARTSEED, B.EMBER_ALTAR,
                                                                         B.STORM_ALTAR, B.DEEP_GATE, B.SKY_GATE))
            if plain and held is not None and B.is_block(held[0]) and held[0] in B.PLACEABLE and \
                    held[0] not in (B.REDSTONE, B.DOOR, B.IRON_DOOR, B.COMPARATOR) and B.hoe_material(held[0]) is None:
                pred = self._foresee(pos, normal, held[0])
        if m is None and pos is None and (held is None or held[0] not in (B.BUCKET, B.WATER_BUCKET, *B.AIR_USE)):
            return
        self._act("use", pos, pred, mob=getattr(m, "nid", None) if m is not None else None,
                  extra={"n": list(normal) if normal else [0, 1, 0], "f": bool(fresh), "k": bool(sneak)})
        if pred or m is not None:
            self.swing = 1.0

    def _foresee(self, pos: tuple, normal: tuple, item: int) -> list:
        """Place the block here as the host is about to (nothing is taken from the hand: the host says when)."""
        inv, sfx = self.inv, self.sfx
        copy = I.Inventory()
        copy.slots = [list(s) if s else None for s in inv.slots]
        copy.selected = inv.selected
        self.inv, self.sfx, self._pred = copy, _Quiet(), []
        try:
            super().place_block(pos, normal, item)
            return self._pred
        finally:
            self.inv, self.sfx, self._pred = inv, sfx, None


def LifeSay(game, text: str, seconds: float) -> None:  # noqa: ANN001, N802
    """A line over the hotbar, said by the host's code to this player."""
    from app.arcade.games.blockcraft.life import LifeMixin

    LifeMixin.say(game, text, seconds)


__all__ = ["GAME_ID", "MAX_PLAYERS", "VERSION", "Ghost", "OnlineMixin", "Remote", "clean_text", "put_blocks"]
