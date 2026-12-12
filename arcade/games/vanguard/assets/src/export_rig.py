"""Writes rig.json beside this file: every hero's sixteen rest pivots, its build and how the joints bend, exactly as
the game's rig.py has them, so the Blender script builds each mesh round the same skeleton. Run from the program root
with the project's own Python:
    .venv/Scripts/python.exe app/arcade/games/vanguard/assets/src/export_rig.py"""
import json
import os
import sys

sys.path.insert(0, os.getcwd())
from app.arcade.games.vanguard import rig as R  # noqa: E402
from app.arcade.games.vanguard.data import HEROES  # noqa: E402

out = {"parent": list(R.PARENT), "reach": {str(k): v for k, v in R.REACH.items()},
       "y": {"sh": R.SH_Y, "waist": R.WAIST_Y, "hip": R.HIP_Y, "knee": R.KNEE_Y, "ankle": R.ANKLE_Y}, "heroes": {}}
for hid, hero in HEROES.items():
    out["heroes"][hid] = {"piv": [list(map(float, p)) for p in R.rest(hid)], "build": R.BUILD[hid],
                          "height": hero.height, "scale": hero.scale, "role": hero.role}
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "rig.json"), "w", newline="\n") as fh:
    json.dump(out, fh, indent=1)
print("rig.json:", ", ".join(out["heroes"]))
