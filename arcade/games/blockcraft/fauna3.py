"""Stage 3 creatures of BlockCraft (fauna.py loads this at its end; nothing here needs Qt).

* the **charged blastcap**: a blastcap struck near by a bolt of the storm (``skin`` 1: a storm-blue cap that crackles
  with its own light); its burst is far bigger (stage3.py and foes.py);
* the **abyssal squid**: a rare giant of the deep trench that hunts whoever swims there;
* the Verge's own: the **gloamling** (small, quick, in packs; the Sovereign calls them), the **drifter** (a slow
  floating bell of light that minds its own business) and the **Gloam Sovereign**, the last of the great ones (its
  brain is here; its arena, pylons, floor and end are in stage3.py)."""

from __future__ import annotations

import math

from app.arcade.games.blockcraft import bestiary as BE
from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft import entities as E
from app.arcade.games.blockcraft import fauna as F
from app.arcade.games.blockcraft.entities import TICK, _box_tex, _face_tex


def _scaled(parts: list, k: float) -> list:
    """A model ``k`` times as big (sizes, pivots and offsets are all in sixteenths of a block)."""
    return [((s[0] * k, s[1] * k, s[2] * k), tuple(v * k for v in pivot), tuple(v * k for v in off), part, tex)
            for s, pivot, off, part, tex in parts]


# --- the charged blastcap and the abyssal squid ------------------------------------------------------------------------
E.MODELS["blastcap~1"] = F._recolour("blastcap", F._tone((92, 150, 240), 50.0), 740)
E.MODELS["giant_squid"] = _scaled(F._squid((150, 36, 44), (214, 120, 90), 745), 2.8)
E.MOB_SIZE["giant_squid"], E.MOB_HEALTH["giant_squid"], E.MOB_SPEED["giant_squid"] = (2.0, 1.9), 60, 0.16
E.MOB_DAMAGE["giant_squid"] = 6
E.MOB_DROPS["giant_squid"] = [(B.INK, 6, 12), (B.GLOW_INK, 0, 3), (B.PEARL, 0, 1)]
E.HOSTILE = E.HOSTILE | {"giant_squid"}
E.SWIMMERS |= {"giant_squid"}
E.SWIM_SPEED["giant_squid"] = 0.012
E.BRAINS["giant_squid"] = BE._snapjaw_brain  # (after whoever swims in its water, like the snapjaw and the angler)
F.SEA_LIFE["deep_trench"] = (*F.SEA_LIFE["deep_trench"], ("giant_squid", 1, 1))
BLASTCAP_POWER, CHARGED_POWER = 3.0, 5.0  # the burst of a blastcap, and of a charged one
E.MOB_DROPS["blastcap"] = [(B.BLAST_POWDER, 1, 2), (B.SULFUR, 0, 1), (B.RED_MUSHROOM, 0, 1)]  # (its powder)


def _helmeted(kind: str) -> list:
    """A night walker in an old iron helmet (``skin`` 1): the sun does not burn what the helmet shades."""
    parts = list(E.MODELS[kind])
    s, pivot, off, _part, _tex = next(e for e in parts if e[3] == "head")
    metal = _box_tex((140, 146, 154), 791, patches=(190, 196, 204))
    parts.append(((s[0] + 1.2, s[1] * 0.5 + 0.6, s[2] + 1.2), pivot, (off[0], off[1] + s[1] * 0.3 + 0.2, off[2]), "head",
                  metal))
    return parts


for _k in ("zombie", "archer", "frost_archer", "wight"):
    E.MODELS[f"{_k}~1"] = _helmeted(_k)
HELMET_CHANCE = 0.15  # of the sun-burners that come out at night, this many wear a helmet (stage3.py)
BE.Shot.KINDS["orb"] = (B.PRISM, (0.22, 0.22, 0.22), 0.46, 0.0, 6, False)  # the Sovereign's dusk orb


# --- the Verge's own -----------------------------------------------------------------------------------------------------

def _gloamling() -> list:
    """Small and quick, a dark hooded thing with two pale eyes and long arms."""
    hide, rim, eye = (46, 34, 66), (120, 90, 170), (230, 220, 255)
    face = _face_tex(hide, 761, noise=6)
    face[2:4, 1:3] = face[2:4, 5:7] = eye
    body = _box_tex(hide, 762, patches=rim)
    limb = _box_tex((36, 26, 52), 763, patches=rim)
    return [((6, 8, 4), (0, 8, 0), (0, 4, 0), None, body),
            ((6, 6, 6), (0, 16, 0), (0, 3, 0), "head", _box_tex(hide, 764, face, patches=rim)),
            ((2, 9, 2), (-4, 15, 0), (0, -4, 0), "a", limb), ((2, 9, 2), (4, 15, 0), (0, -4, 0), "b", limb),
            ((2, 8, 2), (-1.5, 8, 0), (0, -4, 0), "b", limb), ((2, 8, 2), (1.5, 8, 0), (0, -4, 0), "a", limb)]


def _drifter() -> list:
    """A bell of pale light with trailing threads."""
    bell, glow = (170, 150, 230), (240, 230, 255)
    top = _box_tex(bell, 771, patches=glow)
    thread = _box_tex((140, 120, 210), 772, patches=glow)
    parts = [((10, 6, 10), (0, 12, 0), (0, 3, 0), None, top), ((8, 2, 8), (0, 12, 0), (0, -1, 0), None, top)]
    for k, (x, z) in enumerate(((-3, -3), (3, -3), (-3, 3), (3, 3), (0, 0))):
        parts.append(((1, 9, 1), (x, 10, z), (0, -4.5, 0), "a" if k % 2 else "b", thread))
    return parts


def _sovereign() -> list:
    """The Gloam Sovereign: a tall robed figure of dusk with a crown of light and great ragged wings."""
    robe, rim, crown, eye = (40, 28, 62), (150, 110, 220), (250, 230, 150), (255, 250, 220)
    face = _face_tex((30, 22, 48), 781, noise=4)
    face[2:4, 1:3] = face[2:4, 5:7] = eye
    face[5, 2:6] = rim
    gown = _box_tex(robe, 782, patches=rim)
    wing = _box_tex((60, 44, 96), 783, patches=(110, 80, 170))
    gold = _box_tex(crown, 784, patches=(255, 248, 210))
    return [((14, 26, 9), (0, 18, 0), (0, 13, 0), None, gown),
            ((10, 10, 10), (0, 44, 0), (0, 5, 0), "head", _box_tex((30, 22, 48), 785, face, patches=rim)),
            ((12, 2, 12), (0, 44, 0), (0, 11, 0), "head", gold),
            ((2, 4, 2), (0, 44, 0), (-5, 14, 0), "head", gold), ((2, 5, 2), (0, 44, 0), (0, 14.5, -5), "head", gold),
            ((2, 4, 2), (0, 44, 0), (5, 14, 0), "head", gold),
            ((5, 22, 5), (-10, 42, 0), (0, -10, 0), "fist", gown), ((5, 22, 5), (10, 42, 0), (0, -10, 0), "fist", gown),
            ((26, 22, 1), (-8, 40, 5), (-13, -6, 0), "a", wing), ((26, 22, 1), (8, 40, 5), (13, -6, 0), "b", wing),
            ((8, 18, 8), (-4, 18, 0), (0, -9, 0), "a", gown), ((8, 18, 8), (4, 18, 0), (0, -9, 0), "b", gown)]


SOVEREIGN = "sovereign"
SOVEREIGN_HP = 600
PHASE_MARKS = (0.75, 0.5, 0.25)  # phase 2 (flight) below the first, 3 (the floor breaks) below the second, 4 (enraged)
E.MODELS["gloamling"], E.MOB_SIZE["gloamling"] = _gloamling(), (0.55, 1.15)
E.MOB_HEALTH["gloamling"], E.MOB_SPEED["gloamling"], E.MOB_DAMAGE["gloamling"] = 10, 0.34, 3
E.MOB_DROPS["gloamling"] = [(B.RUNE_DUST, 0, 1)]
E.MODELS["drifter"], E.MOB_SIZE["drifter"] = _drifter(), (0.7, 0.9)
E.MOB_HEALTH["drifter"], E.MOB_SPEED["drifter"], E.MOB_DAMAGE["drifter"] = 8, 0.08, 0
E.MOB_DROPS["drifter"] = [(B.GLOW_DUST, 0, 2)]
E.MODELS[SOVEREIGN], E.MOB_SIZE[SOVEREIGN] = _sovereign(), (1.6, 3.6)
E.MOB_HEALTH[SOVEREIGN], E.MOB_SPEED[SOVEREIGN], E.MOB_DAMAGE[SOVEREIGN] = SOVEREIGN_HP, 0.16, 8
E.MOB_DROPS[SOVEREIGN] = [(B.CROWN, 1, 1), (B.DIAMOND, 6, 10), (B.VERGE_LAMP, 4, 8)]
E.HOSTILE = E.HOSTILE | {"gloamling", SOVEREIGN}
E.GLOWERS |= {"drifter"}
E.LIGHT_FOOTED = E.LIGHT_FOOTED | {"gloamling", "drifter", SOVEREIGN}
E.HEAVY |= {SOVEREIGN}
E.JUMP["gloamling"] = 0.5
E.LEAPERS |= {"gloamling"}
BE.BOSSES[SOVEREIGN] = "Gloam Sovereign"
BE.BOSS_COLOUR[SOVEREIGN] = (176, 130, 255)
F.NAMES.update({"giant_squid": "Abyssal Squid", "gloamling": "Gloamling", "drifter": "Drifter",
                SOVEREIGN: "Gloam Sovereign"})


def _drifter_brain(m, world, player, day, events: list) -> None:  # noqa: ANN001, ARG001
    """Drifts slowly about where it was born, bobbing, never far from the ground."""
    BE._common(m, events)
    if m.home is None:
        m.home = (m.x, m.y, m.z, 0)
    m.angle += 0.01
    hx, hy, hz = m.home[:3]
    BE._steer(m, world, hx + math.cos(m.angle) * 5, hy + 1.5 + math.sin(m.age * 0.8) * 0.8, hz + math.sin(m.angle) * 5,
              0.05, 0.05)


def sovereign_phase(m) -> int:  # noqa: ANN001 - a Mob
    """The phase of the Sovereign from the strength it has left (1 .. 4)."""
    frac = m.health / max(getattr(m, "hp_full", SOVEREIGN_HP), 1.0)
    return 1 + sum(frac <= k for k in PHASE_MARKS)


def _sovereign_brain(m, world, player, day, events: list) -> None:  # noqa: ANN001, ARG001, C901, PLR0912, PLR0915
    """The Gloam Sovereign. Phase 1: it walks the arena behind the shield of its anchor stones (stage3.py: while one
    burns it takes little harm and mends), strikes close and sends a ring over the floor. Phase 2: it takes wing,
    circles high, throws volleys of dusk orbs and dives at the player (glowing first), resting a while where it
    lands. Phase 3: on the ground again; the floor breaks into rifts under the player and gloamlings come. Phase 4:
    enraged: everything faster, the dives and the rifts together. Every great blow is shown first: it stands still
    and glows, or the place glows where the blow will land."""
    BE._common(m, events)
    m.check_liquids(world)
    hx, hy, hz = m.home[:3] if m.home else (m.x, m.y, m.z)
    phase = sovereign_phase(m)
    if phase != m.phase:
        m.phase = phase
        events.append("phase")
        m.mode, m.phase_t, m.flash = ("rise" if phase == 2 else "walk"), 1.5, 0.0
    for k in m.cools:
        m.cools[k] -= TICK
    quick = 1.0 + 0.35 * (phase == 4)
    m.phase_t -= TICK * quick
    dx, dz = player.x - m.x, player.z - m.z
    dist = math.hypot(dx, dz)
    yaw_to = math.degrees(math.atan2(-dx, dz))
    mode = m.mode
    if phase == 2 or mode in ("rise", "circle", "aim", "dive", "rest", "volley"):  # --- on the wing
        if mode == "rise" or mode not in ("circle", "aim", "dive", "rest", "volley"):
            m.mode, mode = "circle", "circle"
        if mode == "aim":
            m.flash = min(1.0, m.flash + TICK / 1.0)
            tx, ty, tz, speed = m.x, m.y, m.z, 0.05
            if m.phase_t <= 0:
                m.mode, m.phase_t, m.flash = "dive", 4.0, 0.0
                m.aim = (player.x, player.y + 1.0, player.z)
                events.append("dive")
        elif mode == "dive":
            (tx, ty, tz), speed = m.aim, 1.0
            if math.dist((m.x, m.y, m.z), m.aim) < 2.5 or m.phase_t <= 0:
                m.mode, m.phase_t = "rest", 3.5
                events.append("land")
            if BE._dist(m, player) < 3.6 and m.attack_cool <= 0:
                events.append("attack")
                m.attack_cool = 1.2
        elif mode == "rest":  # down where it dived: open to blows
            tx, ty, tz, speed = m.aim[0], m.aim[1] + 0.2, m.aim[2], 0.1
            if m.phase_t <= 0:  # (up again in phase 2; else it stays down and fights on foot)
                m.mode, m.phase_t = ("circle", 4.0) if phase == 2 else ("walk", 1.0)
                if phase != 2:
                    return
        elif mode == "volley":
            m.shot_cool -= TICK
            m.flash = 0.7 if m.shot_cool <= 0.4 else 0.0
            a = math.atan2(m.z - player.z, m.x - player.x)
            tx, ty, tz, speed = player.x + math.cos(a) * 14, hy + 14, player.z + math.sin(a) * 14, 0.3
            if m.shot_cool <= 0:
                m.shot_cool = 0.6
                m.aim = (player.x, player.y + 0.9, player.z)
                events.append("orb")
            if m.phase_t <= 0:
                m.mode, m.phase_t, m.flash = "circle", 3.0, 0.0
        else:
            m.angle += 0.02
            tx, tz = hx + math.cos(m.angle) * 18, hz + math.sin(m.angle) * 18
            ty, speed = hy + 16 + math.sin(m.angle * 2) * 3, 0.45
            if m.phase_t <= 0:
                if m.rng.random() < 0.5:
                    m.mode, m.phase_t, m.shot_cool = "volley", 3.5, 1.0
                else:
                    m.mode, m.phase_t = "aim", 1.0
                    events.append("roar")
        BE._steer(m, world, tx, ty, tz, speed, 0.12, solid=False)
        if m.mode in ("aim", "volley"):
            BE._face(m, player)
        if phase != 2 and m.mode in ("circle", "volley"):  # (struck below the mark while aloft: down it comes)
            m.mode, m.phase_t, m.aim = "dive", 3.0, (hx, hy + 1.0, hz)
        return
    # --- on the ground (phases 1, 3, 4)
    forward = 0.0
    if mode == "swing":
        m.flash = min(1.0, m.flash + TICK / 0.6)
        m.attack_anim = 1.0
        if m.phase_t <= 0:
            if dist < 3.6 and abs(player.y - m.y) < 3.5:
                events.append("attack")
            m.mode, m.phase_t, m.flash = "walk", 0.8, 0.0
    elif mode == "slam":
        m.flash = min(1.0, m.flash + TICK / 0.9)
        if m.phase_t <= 0:
            m.flash = 0.0
            events.append("slam")
            m.mode, m.phase_t = "walk", 1.0
    elif mode == "rift":
        m.flash = min(1.0, m.flash + TICK / 0.6)
        if m.phase_t <= 0:
            m.flash = 0.0
            events.append("rift")
            m.mode, m.phase_t = "walk", 0.8
    else:
        m.mode = "walk"
        forward = 1.0 if dist > 2.5 else 0.0
        if m.phase_t <= 0 and dist < 48:
            if phase >= 3 and m.cools.get("summon", 0) <= 0:
                m.cools["summon"] = 14.0 if phase == 3 else 10.0
                m.phase_t = 1.0
                events.append("summon")
            elif phase >= 3 and m.cools.get("rift", 0) <= 0:
                m.mode, m.phase_t, m.cools["rift"] = "rift", 0.6, 6.0 if phase == 3 else 4.0
                m.aim = (player.x, player.y, player.z)
                events.append("rift_warn")
            elif phase == 4 and m.cools.get("dive", 0) <= 0 and m.on_ground:
                m.cools["dive"] = 9.0  # (one dive from a leap, then it fights on foot again)
                m.vy, m.vx, m.vz = 0.9, 0.0, 0.0
                m.mode, m.phase_t = "aim", 0.8
                events.append("roar")
            elif dist < 10 and m.cools.get("slam", 0) <= 0:
                m.mode, m.phase_t, m.cools["slam"] = "slam", 1.0, 7.0 / quick
                events.append("slam_warn")
            elif dist > 8 and m.cools.get("orb", 0) <= 0:
                m.cools["orb"] = 3.0 / quick
                m.aim = (player.x, player.y + 0.9, player.z)
                m.flash = 0.6
                events.append("orb")
            elif dist < 3.3 and abs(player.y - m.y) < 3.5:
                m.mode, m.phase_t = "swing", 0.6 / quick
    BE._walk(m, world, yaw_to, forward, E.MOB_SPEED[m.kind] * quick * (1.0 if phase == 1 else 1.25))


E.BRAINS.update({"drifter": _drifter_brain, SOVEREIGN: _sovereign_brain})

__all__ = ["BLASTCAP_POWER", "CHARGED_POWER", "HELMET_CHANCE", "PHASE_MARKS", "SOVEREIGN", "SOVEREIGN_HP",
           "sovereign_phase"]
