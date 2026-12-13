"""The room picker's pictures: each room as the game draws it, from the player's chair, the table set for a new game.

Run from the program's folder after the rooms are rendered (places.py), with the program's own Python:

    .venv/Scripts/python.exe app/arcade/games/euchre/assets/src/room_thumbs.py

Writes assets/rooms/thumbs/<room>.jpg (480 x 270)."""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", "..", "..")))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

W, H = 960, 540


def main() -> None:
    app = QApplication.instance() or QApplication([])  # noqa: F841 - (Qt needs it)
    from app.arcade.games.euchre import gfx, rooms
    from app.arcade.games.euchre.game import EuchreGame

    g = EuchreGame()
    g.new_scene()
    out = rooms.ASSETS / "thumbs"
    out.mkdir(parents=True, exist_ok=True)
    for rid in rooms.ORDER:
        g.scene.room = rid
        g.scene.set_view(W, H)
        for _ in range(3):  # (the room loads on the first frame)
            fr = gfx.Frame()
            g.scene.frame(fr)
            img = g.renderer.render(fr, W, H, 1.0)
        small = img.scaled(480, 270, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        path = out / f"{rid}.jpg"
        if not small.save(str(path), "JPG", 85):
            raise SystemExit(f"could not write {path}")
        print(rid, path.stat().st_size)
    g.renderer.close()


if __name__ == "__main__":
    main()
