"""The places EUCHRE can be played in: the parlor (the game's own room, built from meshes in gfx.py) and the places
rendered in Blender (assets/src/places.py): a panorama of everything far away, the near things with their light baked
in, and here, how the game lights the table, the cards and the players in each so they belong there.

A room is chosen by a short id ("moon"); "random" picks a new one each game. Anything else, from a save or from the
network, is the parlor."""

from __future__ import annotations

import random
from pathlib import Path

ASSETS = Path(__file__).parent / "assets" / "rooms"
DEFAULT = "parlor"
RANDOM = "random"

# The light at the table (gfx.py):
#   key: "lamp" (the parlor's pendant: a point light let out downward by its shade), "lantern" (a point light shining
#        every way) or "sun" (a far light from ``dir``, toward it); its colour; how dark its shadows are (floor)
#   side: a second, nearer light (a fire, a torch) at ``pos``, flickering by ``flicker`` (0 steady)
#   rim: a far, soft light from ``dir`` (toward it) that also rims the players; dapple 0..1 breaks it up as leaves would
#   amb: the ambient light from the sky above and the ground below; env: how much of it comes from the panorama
#   bounce: the warm light the lit table throws up onto faces and hands
#   fog: (r, g, b, density per m); caustics: the dancing light under water (0..1)
#   pano: the panorama's brightness; glow: how much its brightest parts bloom; ground_key: how much of the ground's
#        light is the key light's (the table's and the players' shadows on it)
#   fx: the small moving touches (scene.py): "bubbles", "fish", "fireflies", "snow", "embers", "beacon", "flame"
ROOMS = {
    "parlor": {
        "title": "The Parlor", "blurb": "A lamp-lit card room on a winter night",
        "key": {"kind": "lamp", "pos": (0.0, 1.72, 0.0), "col": (1.5, 1.22, 0.9), "floor": 0.18},
        "side": {"pos": (3.15, 1.31, -0.65), "col": (0.85, 0.52, 0.24), "flicker": 0.0},
        "rim": {"dir": (-0.25, 0.35, -0.9), "col": (0.035, 0.05, 0.085), "dapple": 0.0},
        "amb_hi": (0.11, 0.09, 0.08), "amb_lo": (0.066, 0.048, 0.034), "env": 0.0, "bounce": (0.2, 0.11, 0.05),
        "fog": (0.0, 0.0, 0.0, 0.0), "caustics": 0.0, "fx": (),
    },
    "moon": {
        "title": "Moon Base", "blurb": "A domed deck on the lunar plain, the Earth hanging overhead",
        "key": {"kind": "sun", "dir": (-0.5196, 0.5878, 0.6193), "col": (2.05, 2.0, 1.92), "floor": 0.06},
        "side": {"pos": (2.3, 0.35, -1.0), "col": (0.25, 0.32, 0.4), "flicker": 0.0},
        "rim": {"dir": (0.45, 0.4, -0.8), "col": (0.05, 0.07, 0.1), "dapple": 0.0},
        "amb_hi": (0.05, 0.06, 0.08), "amb_lo": (0.09, 0.09, 0.09), "env": 0.6, "bounce": (0.22, 0.2, 0.18),
        "fog": (0.0, 0.0, 0.0, 0.0), "caustics": 0.0, "pano": 1.0, "glow": 1.5, "ground_key": 0.9,
        "fx": ("beacon",), "beacon": (-2.2, 2.63, 1.9),
    },
    "reef": {
        "title": "Reef Dome", "blurb": "A glass dome on the sea floor among the coral",
        "key": {"kind": "sun", "dir": (-0.117, 0.974, -0.195), "col": (1.25, 1.6, 1.65), "floor": 0.3},
        "side": {"pos": (2.4, 0.5, 1.4), "col": (0.12, 0.26, 0.3), "flicker": 0.0},
        "rim": {"dir": (0.6, 0.25, -0.75), "col": (0.05, 0.13, 0.15), "dapple": 0.0},
        "amb_hi": (0.08, 0.16, 0.18), "amb_lo": (0.06, 0.08, 0.07), "env": 0.7, "bounce": (0.14, 0.15, 0.12),
        "fog": (0.05, 0.25, 0.3, 0.03), "caustics": 0.7, "pano": 1.0, "glow": 0.4, "ground_key": 0.6,
        "fx": ("bubbles", "fish"), "sway": 1.0,
    },
    "jungle": {
        "title": "Jungle Clearing", "blurb": "A lantern in a rainforest clearing at the end of the day",
        "key": {"kind": "lantern", "pos": (0.0, 1.78, 0.0), "col": (1.6, 1.15, 0.6), "floor": 0.15},
        "side": {"pos": (2.5, 0.6, 2.0), "col": (0.05, 0.09, 0.03), "flicker": 0.0},
        "rim": {"dir": (-0.485, 0.242, 0.84), "col": (0.55, 0.42, 0.25), "dapple": 0.8},
        "amb_hi": (0.05, 0.07, 0.04), "amb_lo": (0.04, 0.035, 0.02), "env": 0.5, "bounce": (0.15, 0.1, 0.05),
        "fog": (0.3, 0.3, 0.22, 0.012), "caustics": 0.0, "pano": 1.0, "glow": 0.8, "ground_key": 0.8,
        "fx": ("fireflies",), "sway": 1.0,
    },
    "beach": {
        "title": "Sunset Beach", "blurb": "A deck on the sand under the palms, torches lit as the sun goes down",
        "key": {"kind": "sun", "dir": (-0.596, 0.375, -0.71), "col": (1.9, 1.2, 0.7), "floor": 0.3},
        "side": {"pos": (1.447, 1.8, -1.852), "col": (0.9, 0.45, 0.15), "flicker": 0.35},
        "rim": {"dir": (0.6, 0.3, 0.74), "col": (0.1, 0.1, 0.18), "dapple": 0.0},
        "amb_hi": (0.1, 0.09, 0.12), "amb_lo": (0.1, 0.07, 0.05), "env": 0.6, "bounce": (0.2, 0.12, 0.06),
        "fog": (0.6, 0.45, 0.42, 0.004), "caustics": 0.0, "pano": 1.0, "glow": 1.0, "ground_key": 0.8,
        "fx": ("torches",), "sway": 1.0,
        "torches": ((1.852, 1.78, 1.447), (1.447, 1.78, -1.852), (-1.447, 1.78, -1.852), (-1.852, 1.78, 1.447)),
    },
    "lodge": {
        "title": "Mountain Lodge", "blurb": "The lodge's porch at dusk, snow falling past the rail",
        "key": {"kind": "lamp", "pos": (0.0, 1.72, 0.0), "col": (1.5, 1.22, 0.9), "floor": 0.18},
        "side": {"pos": (0.0, 1.3, 3.2), "col": (0.5, 0.3, 0.12), "flicker": 0.08},
        "rim": {"dir": (0.0, 0.406, -0.914), "col": (0.1, 0.13, 0.22), "dapple": 0.0},
        "amb_hi": (0.07, 0.08, 0.12), "amb_lo": (0.06, 0.05, 0.045), "env": 0.45, "bounce": (0.2, 0.11, 0.05),
        "fog": (0.45, 0.5, 0.62, 0.006), "caustics": 0.0, "pano": 1.0, "glow": 0.8, "ground_key": 0.7,
        "fx": ("snow",), "snow_clear": 3.6, "lamp": True, "sway": 0.0,
    },
    "canyon": {
        "title": "Canyon Camp", "blurb": "A campfire between red rock walls under the moon and stars",
        "key": {"kind": "lantern", "pos": (0.0, 1.78, 0.0), "col": (1.5, 1.05, 0.55), "floor": 0.15},
        "side": {"pos": (-2.1, 0.45, -1.3), "col": (1.2, 0.55, 0.18), "flicker": 0.5},
        "rim": {"dir": (0.333, 0.616, -0.714), "col": (0.09, 0.12, 0.22), "dapple": 0.0},
        "amb_hi": (0.03, 0.04, 0.07), "amb_lo": (0.06, 0.035, 0.02), "env": 0.5, "bounce": (0.15, 0.08, 0.04),
        "fog": (0.0, 0.0, 0.0, 0.0), "caustics": 0.0, "pano": 1.0, "glow": 1.2, "ground_key": 0.85,
        "fx": ("flame", "embers"), "fire": (-2.1, 0.1, -1.3), "sway": 0.0,
    },
}
ORDER = ["parlor", "moon", "reef", "jungle", "beach", "lodge", "canyon"]  # (the picker's order)


def clean(rid) -> str:  # noqa: ANN001 - it may come from a save or the network
    """A room's id, or the parlor for anything that is not one."""
    return rid if isinstance(rid, str) and rid in ROOMS else DEFAULT


def clean_choice(v) -> str:  # noqa: ANN001
    """A choice in the settings: a room's id or "random" (anything else: the parlor)."""
    return v if v == RANDOM else clean(v)


def pick(choice, rng: random.Random | None = None, last: str | None = None) -> str:  # noqa: ANN001
    """The room for a new game: the one chosen, or (random) any but the last one."""
    choice = clean_choice(choice)
    if choice != RANDOM:
        return choice
    pool = [r for r in ORDER if r != last] or list(ORDER)
    return (rng or random).choice(pool)


def files(rid: str) -> dict:
    """The room's files: panorama, near meshes, their baked light, its picture for the picker."""
    return {"pano": ASSETS / f"{rid}.jpg", "mesh": ASSETS / f"{rid}.npz", "bake": ASSETS / f"{rid}_bake.jpg",
            "thumb": ASSETS / "thumbs" / f"{rid}.jpg"}


__all__ = ["DEFAULT", "ORDER", "RANDOM", "ROOMS", "clean", "clean_choice", "files", "pick"]
