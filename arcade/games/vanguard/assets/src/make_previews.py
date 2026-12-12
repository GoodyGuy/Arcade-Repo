"""Renders the map pictures the match set-up screens show (assets/preview_<map>.png) with the game's own renderer.
Run from the program root with the project's Python, after the meshes are built:
    .venv/Scripts/python.exe app/arcade/games/vanguard/assets/src/make_previews.py"""
import math
import os
import sys

sys.path.insert(0, os.getcwd())
os.environ.setdefault("TDS_ARCADE_DIR", os.path.join(os.environ.get("TEMP", "."), "vanguard_previews"))
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from app.arcade import audio  # noqa: E402

audio.set_muted(True)
from app.arcade.games.vanguard import maps, scene  # noqa: E402
from app.arcade.games.vanguard.game import VanguardGame  # noqa: E402

CAMS = {"marigold": (24.5, 22, 3.4, 0.0, -0.1), "sundown": (47, 21, 4.6, -0.35, -0.12),
        "lantern": (38, 42.5, 3.4, -math.pi / 2, 0.06), "frostline": (20, 28, 3.0, 0.0, -0.03),
        "mossgate": (36, 45, 3.6, -math.pi / 2, 0.04),
        "sundown_h": (45.5, 19.5, 3.6, -0.37, -0.1), "frostline_h": (47, 39, 3.4, 0.1, -0.06),
        "amberfield": (33.5, 39.0, 5.2, -0.5, -0.08)}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
W, H = 640, 360
g = VanguardGame()
g.resize(W, H)
g.load_state({})
g.show()
app.processEvents()
for key, cam in CAMS.items():
    g.cfg["map"], g.cfg["mode"] = key, maps.MAP_INFO[key][1]
    g.start_match()
    for _ in range(40):
        g.step(1 / 60)
    m, r = g.match, g.renderer
    r.set_camera(*cam)
    fr = scene.build(m, m.player, 3.0, r, False)
    img = r.render(W, H, math.radians(78), 3.0, 1.0, fr.rows, fr.alpha[:0], fr.add[:0], fr.glows, fr.lights,
                   casters=fr.casters, meshes=fr.meshes, cast_meshes=fr.cast_meshes, vignette=0.35)
    img.save(os.path.join(OUT, f"preview_{key}.png"))
    print("preview", key)
g.stop()
