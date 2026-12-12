"""The meshes of BREACH POINT: agents, guns, the charge and scenery, made in Blender by the scripts in assets/src and
kept as one .npz each in assets/. Loaded with numpy alone, once.

A mesh is rows of ``STRIDE`` floats, three rows a triangle: position 3, normal 3, smoothed normal 3 (the outline's
shell), colour 3, then baked occlusion, the surface kind (0 matte, 1 metal, 2 glowing, 3 the side's colour, 4 glass,
5 the agent's or the gun's colour; plus 8 times one more than the texture layer it is made of, 0 for none) and the
rigid part the corner belongs to."""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)
ASSETS = Path(__file__).parent / "assets"
STRIDE = 15
VARIANTS = {"neon": ("neon", "neon_b", "neon_c"), "awning": ("awning", "awning_b"), "sign": ("sign", "sign_b")}


class Mesh:
    __slots__ = ("meta", "name", "parts", "verts")

    def __init__(self, name: str, verts: np.ndarray, parts: list, meta: dict) -> None:
        self.name, self.verts, self.parts, self.meta = name, verts, parts, meta


_cache: dict[str, Mesh | None] = {}


def load(name: str) -> Mesh | None:
    """The mesh ``name``, or None when its file is missing or broken (the caller then draws boxes or nothing)."""
    if name in _cache:
        return _cache[name]
    mesh = None
    try:
        with np.load(ASSETS / f"{name}.npz", allow_pickle=False) as z:
            pos = z["pos"].astype(np.float32)
            n = len(pos)
            v = np.empty((n, STRIDE), np.float32)
            v[:, 0:3] = pos
            v[:, 3:6] = z["nrm"].astype(np.float32) / 127.0
            v[:, 6:9] = z["snrm"].astype(np.float32) / 127.0
            v[:, 9:12] = z["col"].astype(np.float32) / 255.0
            v[:, 12] = z["ao"].astype(np.float32) / 255.0
            v[:, 13] = z["kind"]
            v[:, 14] = z["part"]
            mesh = Mesh(name, v, [str(p) for p in z["parts"]], json.loads(str(z["meta"])) if "meta" in z else {})
    except (OSError, KeyError, ValueError):
        log.warning("Breach Point: the mesh %s could not be read", name, exc_info=True)
    _cache[name] = mesh
    return mesh


def placed(mesh: Mesh, x: float, y: float, z: float, yaw: float, scale: float, tint: tuple | None = None) -> np.ndarray:
    """The mesh's rows standing at the map point (x, y), height z, its front toward ``yaw``: all one part. ``tint``
    colours what the mesh has in plain light grey (the building kit's stone takes its wall's colour)."""
    v = mesh.verts.copy()
    if tint is not None:
        c = v[:, 9:12]
        grey = (np.abs(c[:, 0] - c[:, 1]) < 0.02) & (np.abs(c[:, 1] - c[:, 2]) < 0.02) & (c[:, 0] > 0.6) & (
            v[:, 13] % 8 == 0)
        c[grey] = c[grey] * np.asarray(tint, np.float32)
    ca, sa = math.cos(yaw), math.sin(yaw)
    # the model's x goes to the map's right of the front, y up, z to the front (the renderer's axes are x, up, y)
    rot = np.array([[-sa, 0.0, ca], [0.0, 1.0, 0.0], [ca, 0.0, sa]], np.float32)
    v[:, 0:3] = (v[:, 0:3] * scale) @ rot + np.array([x, z, y], np.float32)
    v[:, 3:6] = v[:, 3:6] @ rot
    v[:, 6:9] = v[:, 6:9] @ rot
    v[:, 14] = 0.0
    return v


def scenery(gmap) -> np.ndarray:  # noqa: ANN001 - maps.GameMap
    """Every prop of the map as one block of rows in the world's own space."""
    from . import dressing  # (it needs the map's own tables, not this module)

    out = []
    levels = dressing.roof_heights(gmap)
    for i, (name, x, y, z, yaw, scale) in enumerate(getattr(gmap, "props", ())):
        names = VARIANTS.get(name, (name,))
        mesh = load(names[(i * 7 + int(x) + int(y)) % len(names)]) or load(name)
        if mesh is not None:
            out.append(placed(mesh, x, y, dressing.on_roof(gmap, levels, x, y, z), yaw, scale))
    for name, x, y, z, yaw, scale, tint in dressing.kit(gmap):
        mesh = load(name)
        if mesh is not None:
            out.append(placed(mesh, x, y, z, yaw, scale, tint))
    return np.concatenate(out) if out else np.zeros((0, STRIDE), np.float32)


__all__ = ["STRIDE", "Mesh", "load", "placed", "scenery"]
