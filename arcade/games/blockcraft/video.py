"""Two Video options for slower computers: Shaders On / Off and Max Frame Rate. Both are local: they live in the
game's own settings (opts) and are never sent online.

Shaders Off: OpenGL 3.3 core draws nothing without a shader program, so Off is the smallest one (render.py's
_LITE_VS / _LITE_FS): each block's picture times its block light and sky light, with plain distance fog. At every
Graphics level it turns off every costly effect: the sun's light and the shadow map, water waves, reflections and
glints, clouds, glow, the colour grade and sun rays (the last pass), and the sway of leaves and grass. How the two
options combine: Off overrides the effects only. The Graphics level still decides smooth edges (Fast none, Fancy
and Fabulous 4x when Smooth Edges is ON). Render Distance, Smooth Lighting, Particles and the rest work as before.
On is the game exactly as it was.

Max Frame Rate: Default leaves the arcade's own frame timer alone (base.py FRAME_MS = 16 ms, about 62 frames a
second), so nothing changes until a cap is picked. A cap paces frames to a deadline that moves on by 1 / cap each
frame: the timer wakes a little early and a short sleep makes up the rest, so frames come evenly, not in bursts.
Unlimited runs the timer as fast as Qt allows. The game's speed does not change: base.py hands tick the real time
passed, and play.py runs the world in fixed 0.05 s steps from it. Days, mobs, water, physics and online sync go at
the same speed at any frame rate from 20 frames a second up.

VSync is not offered. The world is drawn into an offscreen OpenGL surface (render.py: QOffscreenSurface and a frame
buffer) and painted onto a plain widget with QPainter. OpenGL never swaps a picture to the screen, so there is no
swap interval to set.
"""
from __future__ import annotations

import time

from app.arcade.base import FRAME_MS

FPS_CHOICES = (0, 30, 60, 75, 90, 120, 144, 165, 240, -1)  # 0: Default (the arcade's timer); -1: Unlimited
HINTS = {  # (a line or two under the pointer, over the Options button)
    "shaders_on": ("Off: the simplest shader (OpenGL always needs one)",
                   "No shadows, waves, clouds, glow or sway: more FPS"),
    "max_fps": ("Default: as before (about 62 FPS)", "Frames are paced evenly; the game's speed stays the same"),
}


def fps_name(cap: int) -> str:
    return "Default" if cap == 0 else ("Unlimited" if cap < 0 else str(cap))


def clean_video(opts: dict) -> None:
    """A missing key or junk in saved settings: the default."""
    if not isinstance(opts.get("shaders_on"), bool):
        opts["shaders_on"] = True
    cap = opts.get("max_fps")
    if type(cap) is not int or cap not in FPS_CHOICES:
        opts["max_fps"] = 0


class VideoMixin:
    """The frame limiter (it takes over the arcade loop's _step; the step itself is the arcade's)."""

    def next_fps(self) -> None:
        cap = self.opts.get("max_fps", 0)
        i = FPS_CHOICES.index(cap) if type(cap) is int and cap in FPS_CHOICES else 0
        self.opts["max_fps"] = FPS_CHOICES[(i + 1) % len(FPS_CHOICES)]

    def _step(self) -> None:
        cap = self.opts.get("max_fps", 0)
        timer = self._timer
        if type(cap) is not int or cap == 0:
            if timer.interval() != FRAME_MS:
                timer.setInterval(FRAME_MS)
            super()._step()
            return
        if cap < 0:
            if timer.interval() != 0:
                timer.setInterval(0)
            super()._step()
            return
        period = 1.0 / cap
        due = getattr(self, "_due", 0.0)
        now = time.perf_counter()
        if 0.0 < due - now < period:
            time.sleep(due - now)  # (the timer woke a little early: Python's sleep is fine-grained on Windows)
            now = time.perf_counter()
        self._due = due + period if 0.0 <= now - due < period else now + period  # (a whole frame late: start again)
        super()._step()
        if timer.isActive():
            timer.start(max(0, int((self._due - time.perf_counter()) * 1000) - 2))
