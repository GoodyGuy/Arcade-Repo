"""Draw every picture of BlockCraft's second page (blocks2.py) on one sheet, six times their size.

The pictures themselves are made by code in blocks2.py (``_textures``, ``_item_pictures``) each time the game loads:
there are no picture files to rebuild. Run from the program folder:

    .venv/Scripts/python.exe app/arcade/games/blockcraft/assets_src/make_sheet.py OUT.png [--plain]

``--plain`` draws them without the optional texture pack (set before the game's modules load)."""
import os
import sys

sys.path.insert(0, os.getcwd())
if "--plain" in sys.argv:
    os.environ["TDS_BLOCKCRAFT_PACK"] = "0"
import numpy as np  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter  # noqa: E402

app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
from app.arcade.games.blockcraft import blocks as B  # noqa: E402
from app.arcade.games.blockcraft import blocks2  # noqa: E402

K, COLS, CELL = 6, 12, 16 * 6 + 8


def qimage(rgba: np.ndarray) -> QImage:
    big = np.ascontiguousarray(np.repeat(np.repeat(rgba, K, 0), K, 1))
    return QImage(big.data, big.shape[1], big.shape[0], big.shape[1] * 4, QImage.Format.Format_RGBA8888).copy()


def main(out: str) -> None:
    first = B.TEXTURES.index("bamboo")
    tiles = [(n, B.ATLAS[i]) for i, n in enumerate(B.TEXTURES) if i >= first]
    tiles += [(B.item_name(n), B.item_sprite(n)) for n in sorted(blocks2.ITEMS.values())]
    tiles += [(B.item_name(n), B.item_sprite(n)) for n in range(B.BOAT0 + 1, B.BOAT0 + 7)]
    extra = getattr(B, "SHEET_EXTRA", [])  # (creature skins and the like, added by the modules that draw them)
    tiles += list(extra)
    rows = (len(tiles) + COLS - 1) // COLS
    img = QImage(COLS * CELL + 8, rows * (CELL + 14) + 8, QImage.Format.Format_RGB32)
    img.fill(QColor(58, 62, 74))
    p = QPainter(img)
    p.setFont(QFont("Consolas", 6))
    for i, (name, rgba) in enumerate(tiles):
        x, y = 8 + (i % COLS) * CELL, 8 + (i // COLS) * (CELL + 14)
        for cy in range(0, 16 * K, 8):  # a chequered ground shows what is see-through
            for cx in range(0, 16 * K, 8):
                p.fillRect(x + cx, y + cy, 8, 8, QColor(86, 90, 102) if (cx + cy) // 8 % 2 else QColor(70, 74, 86))
        p.drawImage(x, y, qimage(rgba))
        p.setPen(QColor(230, 230, 230))
        p.drawText(x, y + 16 * K + 10, str(name)[:19])
    p.end()
    img.save(out)
    print("saved", out, len(tiles), "pictures")


if __name__ == "__main__":
    main(next((a for a in sys.argv[1:] if not a.startswith("--")), "blockcraft_page2_sheet.png"))
