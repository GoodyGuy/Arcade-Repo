"""Everything the second big round added to the game, as one mixin (each part is its own module).

The order matters: a part to the left takes a hook (``use_special``, ``_paint_hud``, ``game_tick`` ...) first and
hands on to the next with ``super()``."""

from __future__ import annotations

from app.arcade.games.blockcraft.effects import EffectsMixin
from app.arcade.games.blockcraft.faunamix import FaunaMixin
from app.arcade.games.blockcraft.fire import FireMixin
from app.arcade.games.blockcraft.gear import GearMixin
from app.arcade.games.blockcraft.machines2 import MachinesMixin
from app.arcade.games.blockcraft.vehicles import VehicleMixin
from app.arcade.games.blockcraft.water2 import WaterMixin


class _Last:
    """Where the hooks that only the second round has end."""

    def key2(self, key: int, event) -> bool:  # noqa: ANN001, ARG002 - a key in the game with no screen open
        return False


class Phase2Mixin(VehicleMixin, FireMixin, MachinesMixin, WaterMixin, FaunaMixin, EffectsMixin, GearMixin, _Last):
    """Mixed into the game between its screens and its older parts."""


__all__ = ["Phase2Mixin"]
