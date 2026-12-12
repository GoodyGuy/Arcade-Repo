"""Vanguard's real meshes: the heroes, their weapons, the cart and the landmarks, made in Blender by the scripts in
``assets/src`` and kept as .npz files in ``assets``. Loaded once with numpy; a model whose file is missing simply
falls back to the old boxes."""
from __future__ import annotations

import logging
import os

import numpy as np

log = logging.getLogger(__name__)
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
STRIDE = 13  # floats per vertex: position 3, normal 3, colour 3, occlusion 1, part 1, gloss 1, glow 1
MAX_JOINTS = 16  # the part number carries a second joint and its weight: j0 + 32 * j1 + 1024 * weight (0-255)
_cache: dict = {}


def load(name: str) -> dict | None:
    """{"v": float32 (n, 13), "piv": float32 (parts, 3)} of ``assets/<name>.npz``; None when there is no such file
    or it is not a mesh of ours."""
    if name in _cache:
        return _cache[name]
    out = None
    path = os.path.join(ASSETS, name + ".npz")
    try:
        if os.path.isfile(path):
            with np.load(path, allow_pickle=False) as z:
                v = np.ascontiguousarray(z["v"], np.float32)
                piv = np.asarray(z["piv"], np.float32).reshape(-1, 3)
            if v.ndim == 2 and v.shape[1] == STRIDE and len(v) % 3 == 0 and len(v) and np.isfinite(v).all() \
                    and 0 <= v[:, 10].min() and v[:, 10].max() < 262144.0 \
                    and (v[:, 10] % 32).max() < MAX_JOINTS and (v[:, 10] // 32 % 32).max() < MAX_JOINTS:
                out = {"v": v, "piv": piv, "name": name}
            else:
                log.warning("Vanguard mesh %s is not in the expected form", name)
    except Exception:  # noqa: BLE001 - a broken file must only cost its model
        log.warning("Vanguard mesh %s could not be read", name, exc_info=True)
    _cache[name] = out
    return out


class MeshDraw:
    """One mesh to draw this frame: its joints' matrices (model to world, row-major 4x4), the team colour for the
    faces marked for it, the outline flag (0 none, 1 ally, 2 enemy, 3 revealed), a hit flash and extra glow."""
    __slots__ = ("name", "mats", "team", "flag", "flash", "glow")

    def __init__(self, name: str, mats: np.ndarray, team: tuple = (1.0, 1.0, 1.0), flag: float = 0.0,
                 flash: float = 0.0, glow: float = 0.0) -> None:
        self.name, self.mats, self.team, self.flag, self.flash, self.glow = name, mats, team, flag, flash, glow


def placed(name: str, x: float, y: float, z: float, yaw: float = 0.0, scale: float = 1.0) -> MeshDraw | None:
    """A one-part mesh standing on the map at (x, y), height z, its forward along ``yaw``."""
    import math
    if load(name) is None:
        return None
    ca, sa = math.cos(yaw), math.sin(yaw)
    m = np.eye(4, dtype=np.float32)
    m[:3, 0] = (-sa * scale, 0.0, ca * scale)
    m[:3, 1] = (0.0, scale, 0.0)
    m[:3, 2] = (ca * scale, 0.0, sa * scale)
    m[:3, 3] = (x, z, y)
    return MeshDraw(name, m[None])


def split(items: list) -> tuple[list, list]:
    """A mixed list of instance rows and MeshDraws as (rows, meshes)."""
    return [r for r in items if not isinstance(r, MeshDraw)], [r for r in items if isinstance(r, MeshDraw)]
