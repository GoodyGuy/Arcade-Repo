"""More creatures for BlockCraft (entities.py loads this at its end; nothing here needs Qt).

Slimes of three sizes, nine more creatures and the three great ones:

* **slimes** (``slime_big``, ``slime``, ``slime_small``): hop after the player; a big one killed leaves middle ones,
  a middle one small ones, and the small ones the slime balls;
* **quillback**: keeps its distance and throws quills (slow enough to step out of, and any block stops them);
* **blastcap**: walks up, swells and bursts (it breaks blocks only where the world allows creatures to);
* **prowler**: fast, leaps, and comes in packs at night;
* **gloomwing**: flutters about in caves and nips;
* **hound**: tamed with meat: follows, sits when told, fights what threatens its owner, is healed with meat;
* **bison**: big and peaceful, in herds: follows wheat, breeds, and carries a saddle;
* **snapjaw**: hunts whoever swims in its water;
* **emberwisp** (the Deep): hangs in the air and spits fire;
* **stormling** (the Sky Isles): circles, glows, then darts through where the player stands;
* the **Sky Wyrm**, the **Cinder King** and the **Thornwarden**: see foes.py for what the game does around them.

Each has a model of boxes (as in entities.py), a size, health, drops, a voice (sounds.py) and a way of acting: a
``BRAINS`` entry for the ones that do not simply walk the ground, a ``HUNTS`` entry for the walking ones that do not
simply bite. A creature tells the game what it does with words in its tick's events ("attack", "shoot", "burst",
"slam" ...); the game (foes.py) turns those into shots, blasts and blows."""

from __future__ import annotations

import math

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import entities as E
from app.arcade.games.blockcraft.entities import TICK, Body, _box_tex, _face_tex, _head_front

BOSSES = {"wyrm": "Sky Wyrm", "cinder_king": "Cinder King", "thornwarden": "Thornwarden"}
BOSS_COLOUR = {"wyrm": (110, 214, 240), "cinder_king": (255, 128, 40), "thornwarden": (120, 210, 90)}
LEASH = 36.0  # a called boss does not follow the player farther than this from where it rose
MEAT = (B.PORK, B.COOKED_PORK, B.BEEF, B.STEAK, B.CHICKEN, B.RAW_RABBIT, B.ROTTEN_FLESH)


# --- models: (size px, pivot px, offset px, swing, textures) ---------------------------------------------------------

def _slime(px: int, seed: int) -> list:
    green = (112, 200, 92)
    face = _head_front(green, eye=(24, 70, 24), white=False, seed=seed, mouth=(44, 120, 44))
    return [((px, px, px), (0, 0, 0), (0, px / 2, 0), None, _box_tex(green, seed + 1, face, patches=(140, 220, 120)))]


def _quillback() -> list:
    hide, quill, belly = (104, 78, 56), (226, 214, 186), (150, 122, 92)
    face = _head_front(hide, eye=(20, 16, 12), white=False, seed=201)
    face[5:7, 3:5] = (60, 40, 30)
    body = _box_tex(hide, 202, patches=belly)
    spine = _box_tex(quill, 203, patches=(120, 96, 70))
    leg = _box_tex((70, 52, 38), 204)
    parts = [((10, 8, 14), (0, 5, 0), (0, 4, 0), None, body),
             ((7, 7, 6), (0, 8, 7), (0, 0, 3), "head", _box_tex(hide, 205, face))]
    for i, (x, z) in enumerate(((-3, -4), (3, -4), (0, -1), (-3, 2), (3, 2), (0, 5), (-2, -6), (2, -6))):
        parts.append(((1, 6 + i % 3, 1), (x, 13, z), (0, 3, -1), None, spine))
    for x, z, sw in ((-3, 5, "a"), (3, 5, "b"), (-3, -5, "b"), (3, -5, "a")):
        parts.append(((3, 5, 3), (x, 5, z), (0, -2.5, 0), sw, leg))
    return parts


def _blastcap() -> list:
    stem, cap, spot = (226, 214, 190), (196, 62, 40), (250, 236, 200)
    face = _face_tex(stem, 211)
    face[3, 2] = face[3, 5] = (30, 20, 20)
    face[5, 2:6] = (90, 40, 36)
    foot = _box_tex((170, 150, 120), 214)
    return [((6, 9, 6), (0, 4, 0), (0, 4.5, 0), None, _box_tex(stem, 212, face)),
            ((14, 6, 14), (0, 13, 0), (0, 3, 0), "head", _box_tex(cap, 213, patches=spot)),
            ((8, 3, 8), (0, 19, 0), (0, 1.5, 0), "head", _box_tex(cap, 215, patches=spot)),
            ((2, 4, 3), (-2, 4, 0), (0, -2, 0), "a", foot), ((2, 4, 3), (2, 4, 0), (0, -2, 0), "b", foot)]


def _prowler() -> list:
    fur, dark = (52, 48, 66), (30, 28, 40)
    face = _face_tex(fur, 221)
    face[3, 1:3] = face[3, 5:7] = (250, 214, 60)
    face[6, 2:6] = (16, 14, 20)
    leg = _box_tex(dark, 224)
    parts = [((6, 6, 16), (0, 9, 0), (0, 3, 0), None, _box_tex(fur, 222, patches=dark)),
             ((6, 6, 6), (0, 12, 8), (0, 0, 3), "head", _box_tex(fur, 223, face)),
             ((2, 3, 1), (-2, 15, 9), (0, 1.5, 0), "head", leg), ((2, 3, 1), (2, 15, 9), (0, 1.5, 0), "head", leg),
             ((2, 2, 8), (0, 13, -8), (0, 0, -4), "a", leg)]
    for x, z, sw in ((-2, 6, "a"), (2, 6, "b"), (-2, -6, "b"), (2, -6, "a")):
        parts.append(((2, 9, 2), (x, 9, z), (0, -4.5, 0), sw, leg))
    return parts


def _gloomwing() -> list:
    fur, skin = (58, 50, 64), (104, 72, 92)
    face = _face_tex(fur, 231)
    face[3, 2] = face[3, 5] = (240, 80, 60)
    wing = _box_tex(skin, 233, patches=(70, 50, 66))
    return [((4, 4, 6), (0, 2, 0), (0, 2, 0), None, _box_tex(fur, 232, face)),
            ((2, 2, 1), (-1.5, 6, 2), (0, 1, 0), None, _box_tex(fur, 234)),
            ((2, 2, 1), (1.5, 6, 2), (0, 1, 0), None, _box_tex(fur, 234)),
            ((8, 1, 5), (-2, 4, 0), (-4, 0, 0), "a", wing), ((8, 1, 5), (2, 4, 0), (4, 0, 0), "b", wing)]


def _hound() -> list:
    fur, pale = (168, 142, 104), (226, 212, 186)
    face = _head_front(fur, eye=(30, 22, 16), white=False, seed=241)
    leg = _box_tex(fur, 244)
    snout = _box_tex(pale, 245)
    snout[4, 0:3, 2:6] = (40, 30, 26)
    parts = [((6, 6, 14), (0, 8, 0), (0, 3, 0), None, _box_tex(fur, 242, patches=pale)),
             ((6, 6, 5), (0, 11, 7), (0, 1, 2.5), "head", _box_tex(fur, 243, face)),
             ((3, 3, 3), (0, 11, 7), (0, -0.5, 6.5), "head", snout),
             ((2, 3, 1), (-2, 11, 7), (0, 5.5, 1), "head", leg), ((2, 3, 1), (2, 11, 7), (0, 5.5, 1), "head", leg),
             ((2, 2, 7), (0, 12, -7), (0, 1, -3.5), "a", _box_tex(fur, 246, patches=pale))]
    for x, z, sw in ((-2, 5, "a"), (2, 5, "b"), (-2, -5, "b"), (2, -5, "a")):
        parts.append(((2, 8, 2), (x, 8, z), (0, -4, 0), sw, leg))
    return parts


def _bison() -> list:
    coat, mane, horn = (92, 62, 40), (56, 38, 26), (226, 214, 190)
    face = _head_front(mane, eye=(16, 12, 10), white=False, seed=251)
    face[5:7, 2:6] = (36, 26, 20)
    leg = _box_tex(mane, 254)
    parts = [((14, 13, 22), (0, 10, 0), (0, 6.5, 0), None, _box_tex(coat, 252, patches=(110, 78, 52))),
             ((13, 8, 11), (0, 22, 5), (0, 3, 0), None, _box_tex(mane, 253, patches=(72, 50, 34))),
             ((9, 10, 8), (0, 17, 11), (0, -1, 4), "head", _box_tex(mane, 255, face)),
             ((2, 2, 2), (-5.5, 17, 11), (0, 4, 4), "head", _box_tex(horn, 256)),
             ((2, 2, 2), (5.5, 17, 11), (0, 4, 4), "head", _box_tex(horn, 256)),
             ((2, 8, 2), (0, 20, -11), (0, -4, -1), "a", leg)]
    for x, z, sw in ((-4.5, 8, "a"), (4.5, 8, "b"), (-4.5, -8, "b"), (4.5, -8, "a")):
        parts.append(((4, 10, 4), (x, 10, z), (0, -5, 0), sw, leg))
    return parts


def _snapjaw() -> list:
    back, belly = (38, 84, 86), (196, 210, 180)
    body = _box_tex(back, 261, patches=(30, 62, 70))
    body[3] = _face_tex(belly, 262)
    face = _face_tex(back, 263)
    face[2, 1] = face[2, 6] = (230, 60, 40)
    face[5:7, :] = (20, 28, 30)
    face[5, ::2] = (240, 240, 230)
    fin = _box_tex((28, 60, 66), 264)
    return [((6, 5, 16), (0, 3, -2), (0, 0, 0), None, body),
            ((6, 4, 8), (0, 3, 6), (0, 0, 4), "head", _box_tex(back, 265, face)),
            ((1, 5, 6), (0, 3, -10), (0, 0, -3), "a", fin), ((1, 3, 5), (0, 6, -2), (0, 1, 0), None, fin),
            ((4, 1, 3), (-3, 2, 2), (-2, 0, 0), "b", fin), ((4, 1, 3), (3, 2, 2), (2, 0, 0), "a", fin)]


def _emberwisp() -> list:
    hot, core, husk = (250, 150, 40), (255, 236, 150), (70, 30, 20)
    face = _face_tex(hot, 271, noise=16)
    face[3, 2] = face[3, 5] = (255, 255, 230)
    shard = _box_tex(husk, 273, patches=hot)
    parts = [((6, 6, 6), (0, 5, 0), (0, 0, 0), None, _box_tex(hot, 272, face, patches=core))]
    for x, z, sw in ((-5, 0, "a"), (5, 0, "b"), (0, -5, "b"), (0, 5, "a")):
        parts.append(((2, 6, 2), (x, 5, z), (0, 0, 0), sw, shard))
    return parts


def _stormling() -> list:
    cloud, bolt = (210, 226, 244), (250, 240, 120)
    face = _face_tex(cloud, 281)
    face[3, 2] = face[3, 5] = (40, 60, 120)
    ring = _box_tex(bolt, 283)
    return [((6, 6, 6), (0, 5, 0), (0, 0, 0), None, _box_tex(cloud, 282, face, patches=(160, 190, 230))),
            ((12, 1, 2), (0, 5, 0), (0, 0, 0), "a", ring), ((2, 1, 12), (0, 5, 0), (0, 0, 0), "b", ring),
            ((2, 3, 2), (0, 9, 0), (0, 1.5, 0), None, ring)]


def _cinder_king() -> list:
    """A giant of slag and fire in a crown of gold."""
    slag, hot, gold = (62, 44, 40), (240, 120, 30), (240, 200, 70)
    face = _face_tex(slag, 291, noise=8)
    face[2:4, 1:3] = face[2:4, 5:7] = (255, 220, 110)
    face[5:7, 1:7] = hot
    plate = _box_tex(slag, 292, patches=hot)
    limb = _box_tex((48, 34, 32), 293, patches=hot)
    crown = _box_tex(gold, 294, patches=(255, 236, 150))
    return [((16, 20, 9), (0, 18, 0), (0, 10, 0), None, plate),
            ((10, 10, 10), (0, 38, 0), (0, 5, 0), "head", _box_tex(slag, 295, face, patches=hot)),
            ((12, 3, 12), (0, 38, 0), (0, 11.5, 0), "head", crown),
            ((2, 3, 2), (0, 38, 0), (-5, 14.5, -5), "head", crown), ((2, 3, 2), (0, 38, 0), (5, 14.5, -5), "head", crown),
            ((2, 3, 2), (0, 38, 0), (-5, 14.5, 5), "head", crown), ((2, 3, 2), (0, 38, 0), (5, 14.5, 5), "head", crown),
            ((6, 20, 6), (-11, 36, 0), (0, -9, 0), "fist", limb), ((6, 20, 6), (11, 36, 0), (0, -9, 0), "fist", limb),
            ((7, 18, 7), (-4, 18, 0), (0, -9, 0), "a", limb), ((7, 18, 7), (4, 18, 0), (0, -9, 0), "b", limb)]


def _thornwarden() -> list:
    """A walking tree: a trunk with eyes of sap, a crown of leaves, arms of thorny boughs."""
    bark, leaf, sap = (86, 62, 40), (58, 128, 50), (190, 240, 90)
    face = _face_tex(bark, 301, noise=8)
    face[1:3, 1:3] = face[1:3, 5:7] = sap
    face[5, 2:6] = (36, 24, 16)
    trunk = _box_tex(bark, 302, face, patches=(60, 42, 28))
    crown = _box_tex(leaf, 303, patches=(90, 170, 70))
    bough = _box_tex(bark, 304, patches=leaf)
    return [((13, 24, 11), (0, 16, 0), (0, 12, 0), None, trunk),
            ((20, 10, 20), (0, 40, 0), (0, 5, 0), "head", crown),
            ((12, 6, 12), (0, 40, 0), (0, 13, 0), "head", crown),
            ((5, 22, 5), (-9.5, 36, 0), (0, -10, 0), "fist", bough), ((5, 22, 5), (9.5, 36, 0), (0, -10, 0), "fist", bough),
            ((6, 16, 6), (-3.5, 16, 0), (0, -8, 0), "a", bough), ((6, 16, 6), (3.5, 16, 0), (0, -8, 0), "b", bough)]


# kind: (model, (width, height), health, speed, damage, drops)
_NEW = {
    "slime_big": (_slime(24, 310), (1.5, 1.5), 16, 0.2, 4, []),
    "slime_small": (_slime(6, 320), (0.38, 0.38), 2, 0.2, 1, [(B.SLIME_BALL, 0, 2)]),
    "quillback": (_quillback(), (0.9, 0.9), 14, 0.22, 3, [(B.FLINT, 0, 2), (B.FEATHER, 0, 1)]),
    "blastcap": (_blastcap(), (0.7, 1.3), 12, 0.24, 0, [(B.SULFUR, 0, 2), (B.RED_MUSHROOM, 0, 1)]),
    "prowler": (_prowler(), (0.7, 0.95), 12, 0.38, 3, [(B.LEATHER, 0, 1)]),
    "gloomwing": (_gloomwing(), (0.5, 0.45), 4, 0.2, 1, [(B.LEATHER, 0, 1)]),
    "hound": (_hound(), (0.6, 0.85), 16, 0.3, 4, [(B.LEATHER, 0, 1)]),
    "bison": (_bison(), (1.4, 1.7), 30, 0.14, 0, [(B.BEEF, 2, 4), (B.LEATHER, 1, 2)]),
    "snapjaw": (_snapjaw(), (0.7, 0.5), 14, 0.2, 4, [(B.FISH, 1, 2)]),
    "emberwisp": (_emberwisp(), (0.6, 0.6), 10, 0.12, 4, [(B.COAL, 0, 2), (B.GLOWSTONE, 0, 1)]),
    "stormling": (_stormling(), (0.6, 0.6), 10, 0.2, 3, [(B.FEATHER, 0, 2), (B.GLOWSTONE, 0, 1)]),
    "cinder_king": (_cinder_king(), (1.4, 3.2), 420, 0.16, 7,
                    [(B.GOLD_INGOT, 8, 14), (B.DIAMOND, 3, 6), (B.STARSTONE, 4, 8), (B.EMBER_HEART, 1, 1)]),
    "thornwarden": (_thornwarden(), (1.5, 3.4), 380, 0.15, 6,
                    [(B.GEM, 8, 14), (B.OAK_SAPLING, 4, 8), (B.APPLE, 4, 8), (B.WARDEN_BOUGH, 1, 1)]),
}
for _kind, (_model, _size, _hp, _speed, _dmg, _drops) in _NEW.items():
    E.MODELS[_kind], E.MOB_SIZE[_kind], E.MOB_HEALTH[_kind], E.MOB_SPEED[_kind] = _model, _size, _hp, _speed
    E.MOB_DAMAGE[_kind], E.MOB_DROPS[_kind] = _dmg, _drops
E.MOB_HEALTH["wyrm"] = 280
E.MOB_DROPS["wyrm"] = [*E.MOB_DROPS["wyrm"], (B.WYRM_PLUME, 1, 1)]
E.MOB_DROPS["slime"] = []  # (the small ones it leaves behind have the slime balls)
E.HOSTILE = E.HOSTILE | {"slime_big", "slime_small", "quillback", "blastcap", "prowler", "gloomwing", "snapjaw",
                         "emberwisp", "stormling"}
E.ANIMALS = (*E.ANIMALS, "hound", "bison")
E.SLIMES |= {"slime_big", "slime_small"}
E.LEAPERS |= {"prowler"}
E.HEAVY |= {"cinder_king", "thornwarden"}
E.LIGHT_FOOTED = E.LIGHT_FOOTED | E.SLIMES | {"cinder_king", "thornwarden", "hound"}
E.FOOD_OF.update({"hound": MEAT, "bison": (B.WHEAT_ITEM, B.HAY)})
E.HERD.update({"hound": (1, 2), "bison": (2, 4)})
E.GROUND.update({"bison": (B.GRASS, B.DRY_GRASS, B.SNOWY_GRASS, B.SNOW)})
for _biome, _who in (("plains", ("bison",)), ("forest", ("hound",)), ("taiga", ("hound",)), ("savanna", ("bison",)),
                     ("old_growth_forest", ("hound",))):
    E.HABITAT[_biome] = (*E.HABITAT.get(_biome, ()), *_who)
SPLITS = {"slime_big": "slime", "slime": "slime_small"}  # what a killed slime leaves (two to four of them)


# --- what flies through the air ------------------------------------------------------------------------------------

class Shot(Body):
    """A quill, a ball of fire, a shard, a boulder: flies straight (or in an arc), stopped by any block."""

    # kind: (block whose picture it wears, half extents, speed in blocks a tick, gravity, damage, lights a fire)
    KINDS = {"quill": (B.BIRCH_PLANKS, (0.04, 0.04, 0.28), 0.62, 0.004, 3, False),
             "fire": (B.GLOWSTONE, (0.16, 0.16, 0.16), 0.42, 0.0, 4, True),
             "shard": (B.PACKED_ICE, (0.1, 0.1, 0.34), 0.6, 0.0, 5, False),
             "boulder": (B.MOSSY_COBBLE, (0.36, 0.36, 0.36), 0.5, 0.02, 6, False)}

    STICKS = ("arrow", "frost_arrow")  # these stay in the block they strike, to be picked up
    stuck = False
    owner: int | None = None  # None: a creature's; else the player (0 the host) who sent it

    def __init__(self, kind: str, x: float, y: float, z: float, aim: tuple, spread: float = 0.0) -> None:
        super().__init__(x, y, z)
        self.kind = kind
        self.block, self.half, speed, self.gravity, self.damage, self.fire = self.KINDS[kind]
        dx, dy, dz = aim[0] - x, aim[1] - y, aim[2] - z
        flat = math.hypot(dx, dz) or 1e-6
        if self.gravity:  # thrown in an arc that comes down on the mark
            dy += 0.5 * self.gravity * (flat / speed) ** 2
        if spread:
            a = math.atan2(dz, dx) + spread
            dx, dz = math.cos(a) * flat, math.sin(a) * flat
        d = math.sqrt(dx * dx + dy * dy + dz * dz) or 1e-6
        self.vx, self.vy, self.vz = dx / d * speed, dy / d * speed, dz / d * speed
        self.life = 5.0
        self.dead = False
        self.glow = kind in ("fire", "shard", "orb")

    def tick(self, world) -> None:  # noqa: ANN001 - a World
        self.remember()
        self.life -= TICK
        if self.stuck:
            self.dead = self.life <= 0 or not B.SOLID[world.get(math.floor(self.x + self.vx * 30),
                                                                math.floor(self.y + self.vy * 30),
                                                                math.floor(self.z + self.vz * 30))]
            return
        self.vy -= self.gravity
        get, solid = world.get, B.SOLID
        for _ in range(2):  # two half steps: it does not skip through a wall
            self.x += self.vx * 0.5
            self.y += self.vy * 0.5
            self.z += self.vz * 0.5
            if solid[get(math.floor(self.x), math.floor(self.y), math.floor(self.z))]:
                if self.kind in self.STICKS:  # it stays, its point in the block (a last trace of speed says which way)
                    k = 0.02 / (math.sqrt(self.vx ** 2 + self.vy ** 2 + self.vz ** 2) or 1.0)
                    self.x -= self.vx * 0.3
                    self.y -= self.vy * 0.3
                    self.z -= self.vz * 0.3
                    self.vx, self.vy, self.vz = self.vx * k, self.vy * k, self.vz * k
                    self.stuck, self.life = True, 60.0
                    self.remember()
                else:
                    self.dead = True
                return
        if self.life <= 0:
            self.dead = True

    def angles(self) -> tuple[float, float]:
        """(yaw, pitch) of its flight, in radians."""
        return math.atan2(-self.vx, self.vz), math.atan2(self.vy, math.hypot(self.vx, self.vz))


# --- brains ---------------------------------------------------------------------------------------------------------

def _common(m, events: list) -> None:  # noqa: ANN001 - a Mob
    if m.attack_cool > 0:
        m.attack_cool -= TICK
    m.attack_anim = max(0.0, m.attack_anim - TICK * 3)
    m.sound_cool -= TICK
    if m.sound_cool <= 0:
        m.sound_cool = float(m.rng.uniform(6, 16))
        events.append("say")
    if m.y < -20:
        m.health = 0


def _steer(m, world, tx: float, ty: float, tz: float, speed: float, turn: float = 0.15,  # noqa: ANN001, PLR0913
           solid: bool = True) -> None:
    """Fly towards a place."""
    dx, dy, dz = tx - m.x, ty - m.y, tz - m.z
    d = max(math.sqrt(dx * dx + dy * dy + dz * dz), 1e-6)
    k = min(speed, d) / d
    m.vx += (dx * k - m.vx) * turn
    m.vy += (dy * k - m.vy) * turn
    m.vz += (dz * k - m.vz) * turn
    if solid:
        m.move(world, m.vx, m.vy, m.vz)
    else:
        m.x, m.y, m.z = m.x + m.vx, m.y + m.vy, m.z + m.vz
    m.fall = 0.0
    if abs(m.vx) + abs(m.vz) > 0.02:
        m.yaw = math.degrees(math.atan2(-m.vx, m.vz))
    m.swing += 0.9
    m.swing_amount = 0.6


def _face(m, player) -> None:  # noqa: ANN001
    m.yaw = math.degrees(math.atan2(-(player.x - m.x), player.z - m.z))


def _dist(m, player) -> float:  # noqa: ANN001
    return math.dist((m.x, m.y, m.z), (player.x, player.y + 0.9, player.z))


def _gloomwing_brain(m, world, player, day, events: list) -> None:  # noqa: ANN001, ARG001
    _common(m, events)
    dist = _dist(m, player)
    m.wander -= TICK
    if m.mode == "flee" and m.wander > 0:
        target = m.aim
    elif dist < 12:
        t = m.age * 7 + m.angle  # never a straight line
        target = (player.x + math.sin(t) * 1.2, player.y + 1.4 + math.sin(t * 1.7) * 0.7,
                  player.z + math.cos(t * 1.3) * 1.2)
        m.mode = "hunt"
        if dist < 1.2 and m.attack_cool <= 0:
            events.append("attack")
            m.attack_cool = 1.5
            m.mode, m.wander = "flee", 1.6
            u = m.rng.uniform
            m.aim = target = (m.x + (m.x - player.x) / dist * 5 + u(-2, 2), m.y + u(1, 3),
                              m.z + (m.z - player.z) / dist * 5 + u(-2, 2))
    else:
        if m.wander <= 0 or m.hit_wall or m.mode != "roam":
            u = m.rng.uniform
            m.mode, m.wander = "roam", float(u(1, 3))
            m.aim = (m.x + u(-6, 6), m.y + u(-2, 2), m.z + u(-6, 6))
        target = m.aim
    _steer(m, world, *target, 0.22, 0.25)


def _stormling_brain(m, world, player, day, events: list) -> None:  # noqa: ANN001, ARG001
    _common(m, events)
    dist = _dist(m, player)
    m.phase_t -= TICK
    speed = 0.2
    if m.mode == "dash":
        target, speed = m.aim, 0.6
        if dist < 1.3 and m.attack_cool <= 0:
            events.append("attack")
            m.attack_cool = 1.0
        if math.dist((m.x, m.y, m.z), m.aim) < 1.0 or m.phase_t <= 0:
            m.mode, m.phase_t = "circle", float(m.rng.uniform(2.5, 4.5))
    elif m.mode == "aim":  # it hangs still and glows: the dart comes where the player stands when the glow is full
        m.flash = min(1.0, m.flash + TICK / 0.7)
        target, speed = (m.x, m.y, m.z), 0.02
        if m.phase_t <= 0:
            k = 3.0 / max(dist, 0.5)
            m.aim = (player.x + (player.x - m.x) * k, player.y + 0.9 + (player.y + 0.9 - m.y) * k,
                     player.z + (player.z - m.z) * k)
            m.mode, m.phase_t, m.flash = "dash", 1.4, 0.0
            events.append("zap")
    else:
        m.mode = "circle"
        m.angle += 0.05
        target = (player.x + math.cos(m.angle) * 5, player.y + 3.2 + math.sin(m.age * 2) * 0.5,
                  player.z + math.sin(m.angle) * 5) if dist < 30 else (m.x, m.y, m.z)
        if m.phase_t <= 0 and dist < 12:
            m.mode, m.phase_t = "aim", 0.7
    _steer(m, world, *target, speed, 0.2)
    if m.mode == "aim":
        _face(m, player)


def _emberwisp_brain(m, world, player, day, events: list) -> None:  # noqa: ANN001, ARG001
    _common(m, events)
    dist = math.hypot(player.x - m.x, player.z - m.z)
    m.angle += 0.015
    if dist < 22:
        target = (player.x + math.cos(m.angle) * 9, player.y + 3.5 + math.sin(m.age * 1.5) * 0.6,
                  player.z + math.sin(m.angle) * 9)
        m.shot_cool -= TICK
        if m.shot_cool <= 0.8:  # it brightens before it spits
            m.flash = min(1.0, m.flash + TICK / 0.8)
        if m.shot_cool <= 0:
            m.shot_cool, m.flash = float(m.rng.uniform(3.0, 4.5)), 0.0
            m.aim = (player.x, player.y + 0.9, player.z)
            events.append("shoot")
    else:
        target, m.flash = (m.x + math.cos(m.angle) * 2, m.y, m.z + math.sin(m.angle) * 2), 0.0
    _steer(m, world, *target, 0.12, 0.1)
    if dist < 22:
        _face(m, player)


def _snapjaw_brain(m, world, player, day, events: list) -> None:  # noqa: ANN001, ARG001
    _common(m, events)
    m.check_liquids(world)
    m.swing += 0.5
    m.swing_amount = 0.35
    if not m.in_water:  # stranded: it flops about, and does not last
        if m.on_ground and m.rng.random() < 0.2:
            m.vy = 0.25
            m.vx, m.vz = float(m.rng.uniform(-0.1, 0.1)), float(m.rng.uniform(-0.1, 0.1))
        m.move(world, m.vx, m.vy, m.vz)
        m.vy = (m.vy - 0.08) * 0.98
        m.vx *= 0.7
        m.vz *= 0.7
        m.health -= 0.03
        return
    dx, dy, dz = player.x - m.x, player.y + 0.6 - m.y, player.z - m.z
    dist = math.sqrt(dx * dx + dy * dy + dz * dz)
    if player.in_water and dist < 14:
        m.target_yaw = math.degrees(math.atan2(-dx, dz))
        m.dive = max(-0.14, min(0.14, dy * 0.12))
        accel = 0.034
        if dist < 1.3 and m.attack_cool <= 0:
            events.append("attack")
            m.attack_cool, m.attack_anim = 1.2, 1.0
    else:
        m.wander -= TICK
        if m.wander <= 0 or m.hit_wall:
            m.wander = float(m.rng.uniform(1, 4))
            m.target_yaw = m.yaw + float(m.rng.uniform(-120, 120)) + (180 if m.hit_wall else 0)
            m.dive = float(m.rng.uniform(-0.04, 0.04))
        accel = 0.014
    diff = (m.target_yaw - m.yaw + 180) % 360 - 180
    m.yaw += max(-14.0, min(14.0, diff))
    m.move_relative(0, 1.0, accel)
    m.vy += (m.dive - m.vy) * 0.2
    if not B.WATERY[world.get(math.floor(m.x), math.floor(m.y + 0.9), math.floor(m.z))]:
        m.vy = min(m.vy, -0.03)  # it stays under the surface
    m.move(world, m.vx, m.vy, m.vz)
    m.vx *= 0.86
    m.vz *= 0.86


def _phase(m, events: list, *marks: float) -> int:  # noqa: ANN001
    """A boss's phase from the health it has left (1, then one more below each mark); tells the game of a change."""
    frac = m.health / E.MOB_HEALTH[m.kind]
    phase = 1 + sum(frac <= k for k in marks)
    if phase != m.phase:
        m.phase = phase
        events.append("phase")
    for k in m.cools:
        m.cools[k] -= TICK
    return phase


def _wyrm_brain(m, world, player, day, events: list) -> None:  # noqa: ANN001, ARG001
    """The Sky Wyrm circles high over its altar. It hangs still and glows, then dives at where the player stands
    and lies there a while, open to blows; or it keeps off and spits shards, one after another; later in the fight
    it calls stormlings, and all of it comes faster."""
    m.trail.insert(0, (m.x, m.y, m.z))
    del m.trail[30:]
    _common(m, events)
    hx, hy, hz = m.home[:3] if m.home else (m.x, m.y - 20, m.z)
    phase = _phase(m, events, 0.66, 0.33)
    m.phase_t -= TICK
    reach = _dist(m, player)
    mode = m.mode
    if mode == "aim":
        m.flash = min(1.0, m.flash + TICK / 1.2)
        (tx, ty, tz), speed = (m.x, m.y, m.z), 0.05
        if m.phase_t <= 0:
            m.mode, m.phase_t, m.flash = "dive", 5.0, 0.0
            m.aim = (player.x, player.y + 1.0, player.z)
    elif mode == "dive":
        (tx, ty, tz), speed = m.aim, 0.9 + 0.1 * phase
        if math.dist((m.x, m.y, m.z), m.aim) < 2.5 or m.phase_t <= 0:
            m.mode, m.phase_t = "rest", 4.0 - 0.5 * phase
        if reach < 3.4 and m.attack_cool <= 0:
            events.append("attack")
            m.attack_cool = 1.5
    elif mode == "volley":
        a = math.atan2(m.z - player.z, m.x - player.x)
        tx, ty, tz, speed = player.x + math.cos(a) * 18, player.y + 9, player.z + math.sin(a) * 18, 0.3
        m.shot_cool -= TICK
        m.flash = 0.7 if m.shot_cool <= 0.4 else 0.0
        if m.shot_cool <= 0:
            m.shot_cool = 0.7
            m.aim = (player.x, player.y + 0.9, player.z)
            events.append("shard")
        if m.phase_t <= 0:
            m.mode, m.phase_t, m.flash = "circle", 5.0, 0.0
    elif mode == "down":  # the altar's bolt struck it: it lies by the altar
        tx, ty, tz, speed = hx + 3.0, hy + 0.6, hz, 0.4
        if m.phase_t <= 0:
            m.mode, m.phase_t = "circle", 5.0
    elif mode == "rest":
        tx, ty, tz = m.aim[0], m.aim[1] + 1.2 + math.sin(m.age * 3) * 0.3, m.aim[2]
        speed = 0.12
        if m.phase_t <= 0:
            m.mode, m.phase_t = "circle", 7.0 + float(m.rng.uniform(0, 3)) - 1.5 * phase
    else:
        m.mode = "circle"
        m.angle += 0.018 + 0.004 * phase
        tx, tz = hx + math.cos(m.angle) * 30, hz + math.sin(m.angle) * 30
        ty, speed = hy + 20 + math.sin(m.angle * 2) * 4, 0.5
        if m.phase_t <= 0 and math.hypot(player.x - hx, player.z - hz) < 70:
            if phase >= 2 and m.cools.get("summon", 0) <= 0:
                m.cools["summon"] = 28.0
                m.phase_t = 2.0
                events.append("summon")
            elif m.rng.random() < 0.45:
                m.mode, m.phase_t, m.shot_cool = "volley", 1.2 + 0.7 * (2 + phase), 1.2
            else:
                m.mode, m.phase_t = "aim", 1.2
                events.append("roar")
    _steer(m, world, tx, ty, tz, speed, 0.12, solid=False)
    if m.mode in ("aim", "volley"):
        _face(m, player)


def _walk(m, world, yaw_to: float, forward: float, speed: float) -> None:  # noqa: ANN001
    """A giant's step on the ground."""
    diff = (yaw_to - m.yaw + 180) % 360 - 180
    m.yaw += max(-12.0, min(12.0, diff))
    if m.on_ground and forward and m.hit_wall:
        m.vy = 0.5
    if m.in_water or m.in_lava:
        m.vy += 0.05 if m.vy < 0.12 else 0.0
    m.move_relative(0, forward, speed * 0.3 if m.on_ground else 0.03)
    m.move(world, m.vx, m.vy, m.vz)
    if m.on_ground:
        m.fall = 0.0
    m.vy = (m.vy - 0.08) * 0.98
    slip = 0.546 if m.on_ground else 0.91
    m.vx *= slip
    m.vz *= slip
    moved = math.hypot(m.x - m.px, m.z - m.pz)
    m.swing_amount += (min(moved * 5, 1.0) - m.swing_amount) * 0.4
    m.swing += moved * 6


# a giant's two great attacks: (its word, nearer or farther than this, seconds between, seconds of warning)
_GIANTS = {"cinder_king": (("slam", 11.0, 9.0, 1.0), ("fire", 4.0, 6.0, 0.8)),
           "thornwarden": (("roots", 13.0, 7.0, 1.0), ("boulder", 6.0, 5.0, 0.8))}


def _giant_brain(m, world, player, day, events: list) -> None:  # noqa: ANN001, ARG001
    """The Cinder King and the Thornwarden walk at the player and strike when close. Each has an attack for near
    (the King leaps and the ground shakes in a ring; the Warden sends roots along a line) and one for far (fire
    balls; a boulder). Before every one of them it stands still and glows. Half beaten, it calls helpers, moves
    faster and strikes more often (and the King's hall opens its fire vents)."""
    _common(m, events)
    m.check_liquids(world)
    near, far = _GIANTS[m.kind]
    m.cools.setdefault(near[0], 3.0)
    m.cools.setdefault(far[0], 5.0)
    phase = _phase(m, events, 0.5)
    dx, dz = player.x - m.x, player.z - m.z
    dist = math.hypot(dx, dz)
    yaw_to = math.degrees(math.atan2(-dx, dz))
    if m.home is not None and math.hypot(player.x - m.home[0], player.z - m.home[2]) > LEASH:
        hx, hz = m.home[0] - m.x, m.home[2] - m.z  # whoever called it is gone: back to where it rose, and it mends
        m.mode, m.flash = "walk", 0.0
        m.health = min(float(E.MOB_HEALTH[m.kind]), m.health + 0.05)
        _walk(m, world, math.degrees(math.atan2(-hx, hz)), 1.0 if math.hypot(hx, hz) > 3 else 0.0, E.MOB_SPEED[m.kind])
        return
    m.phase_t -= TICK
    forward = 0.0
    mode = m.mode
    if mode == "swing":
        m.flash = min(1.0, m.flash + TICK / 0.6)
        m.attack_anim = 1.0
        if m.phase_t <= 0:
            if dist < 3.4 and abs(player.y - m.y) < 3.5:
                events.append("attack")
            m.mode, m.phase_t, m.flash = "walk", 0.9, 0.0
    elif mode in (near[0], far[0]):
        m.flash = min(1.0, m.flash + TICK / 0.9)
        if m.phase_t <= 0:
            m.flash = 0.0
            if mode == "slam":  # up it goes; the ring runs out from where it comes down
                if m.on_ground:
                    m.vy, m.mode = 0.66, "air"
            else:
                if mode != "roots":  # (the roots run where they were shown)
                    m.aim = (player.x, player.y + 0.9, player.z)
                events.append(mode)
                m.mode, m.phase_t = "walk", 1.0
    elif mode != "air":
        m.mode = "walk"
        forward = 1.0 if dist > 2.3 else 0.0
        if m.phase_t <= 0 and dist < 40:
            quick = 2.0 * (phase - 1)
            if dist < near[1] and m.cools.get(near[0], 0) <= 0:
                m.mode, m.phase_t, m.cools[near[0]] = near[0], near[3], near[2] - quick
                m.aim = (player.x, player.y, player.z)
                events.append(near[0] + "_warn")
            elif dist > far[1] and m.cools.get(far[0], 0) <= 0:
                m.mode, m.phase_t, m.cools[far[0]] = far[0], far[3], far[2] - quick / 2
                events.append(far[0] + "_warn")
            elif m.cools.get(far[0], 0) < -3.0 and m.on_ground:  # too long at arm's length: it springs away
                k = 0.9 / max(dist, 0.5)  # ... and throws from where it lands
                m.vx, m.vy, m.vz = -dx * k, 0.46, -dz * k
                m.mode, m.phase_t, m.cools[far[0]] = far[0], far[3] + 0.5, far[2] - quick / 2
                events.append("spring")
            elif dist < 3.1 and abs(player.y - m.y) < 3.5:
                m.mode, m.phase_t = "swing", 0.6
    _walk(m, world, yaw_to, forward, E.MOB_SPEED[m.kind] * (1.0 if phase == 1 else 1.3))
    if m.mode == "air" and m.on_ground:
        events.append("slam")
        m.mode, m.phase_t = "walk", 1.2
    if phase >= 2:
        if not m.cools.get("called"):
            m.cools["called"] = 1e9
            events.append("summon")
        if m.kind == "cinder_king" and m.cools.get("vents", 0) <= 0:
            m.cools["vents"] = 8.0
            events.append("vents")


def _quill_hunt(m, player, dist: float, events: list) -> float:  # noqa: ANN001
    """A quillback keeps its distance, bristles, and lets fly."""
    m.shot_cool -= TICK
    if m.shot_cool <= 0.5:
        m.flash = min(0.7, m.flash + TICK * 1.4)
    if m.shot_cool <= 0 and dist < 15:
        m.shot_cool, m.flash = float(m.rng.uniform(2.2, 3.4)), 0.0
        m.aim = (player.x, player.y + 1.0, player.z)
        m.attack_anim = 1.0
        events.append("shoot")
    return 1.0 if dist > 10 else (-0.7 if dist < 5 else 0.0)


def _blast_hunt(m, player, dist: float, events: list) -> float:  # noqa: ANN001
    """A blastcap walks up, stands, swells for a second and a half, and bursts (walk away and it calms down)."""
    close = dist < 2.8 and abs(player.y - m.y) < 2.5
    if close:
        if m.fuse <= 0:
            events.append("hiss")
        m.fuse += TICK
        if m.fuse >= 1.5:
            events.append("burst")
    elif m.fuse > 0:
        m.fuse = max(0.0, m.fuse - TICK * (2.0 if dist > 5 else 0.6))
    m.flash = (0.75 if int(m.fuse * 8) % 2 else 0.25) if m.fuse > 0 else 0.0
    m.swell = 1.0 + m.fuse * 0.2
    return 0.0 if close else 1.0


E.BRAINS.update({"wyrm": _wyrm_brain, "gloomwing": _gloomwing_brain, "stormling": _stormling_brain,
                 "emberwisp": _emberwisp_brain, "snapjaw": _snapjaw_brain, "cinder_king": _giant_brain,
                 "thornwarden": _giant_brain})
E.HUNTS.update({"quillback": _quill_hunt, "blastcap": _blast_hunt})

__all__ = ["BOSSES", "BOSS_COLOUR", "MEAT", "SPLITS", "Shot"]

from app.arcade.games.blockcraft import fauna as _fauna  # noqa: E402, F401 - the newer animals add themselves
