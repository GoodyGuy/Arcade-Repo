"""Villages: the land of worlds whose rules say ``gen`` 3 (stage 2).

It is the second generator's land (worldgen2.py) with villages in place of the first generator's hamlets: at most one
in every square of ``CELL`` blocks, on level ground, built in the way of the land it stands in (eight ways: plains,
desert, taiga, savanna, snow, jungle, mountain, coast). Each is planned first (``plan``: where its square, its roads
and its buildings are, the floor of each, its beds, work stations and chests: what the settlers need, settlers.py),
and its blocks are made from the plan only when a region that it reaches into is made, and kept for its neighbours.

A village is a meeting square with a well and a bell, roads out of it that follow the ground (bridges over water),
lamps along them, workshops (one a trade, a bed in each), houses with beds and furniture, fields and pens; a town also
has a wall with gates. Now and then a village is a ruin: the people gone, walls and roofs fallen in, the chests left.
Worlds of generator 1 and 2 never get this, so nothing of an old world changes."""

from __future__ import annotations

import sys
import threading

import numpy as np

from app.arcade.games.blockcraft import blocks as B
from app.arcade.games.blockcraft.worldgen import HEIGHT, MARGIN, RSIZE, SEA, hash01
from app.arcade.games.blockcraft.worldgen2 import POND_CELL, SITE_CELL, Generator2

CELL = 320  # one village at most in every square of this many blocks
_SWITCH = sys.getswitchinterval()  # (the interpreter's own: see Generator3._planner)
EDGE = 78  # ... its centre at least this far inside the square (two villages never touch)
REACH = 72  # the farthest block of a village from its centre
JOBS = ("farmer", "fisher", "smith", "mason", "scholar", "herder", "brewer", "cartographer",  # (generator 3's eight)
        "fletcher", "butcher", "tanner", "toolwright", "bladesmith")  # (stage 2 E: generator 4's villages too)
STATION = {"farmer": B.COMPOSTER, "fisher": B.BARREL, "smith": B.SMITH_BLOCK, "mason": B.MASON_BENCH,
           "scholar": B.READING_DESK, "herder": B.TROUGH, "brewer": B.ALEMBIC, "cartographer": B.MAP_TABLE,
           "fletcher": B.FLETCHING_BENCH, "butcher": B.SMOKEHOUSE, "tanner": B.TANNING_RACK,
           "toolwright": B.TOOL_BENCH, "bladesmith": B.WHETWHEEL}
JOB_OF_STATION = {b: j for j, b in STATION.items()}  # (a work block: the trade it gives a settler who takes it)
JOB_STUFF = {"farmer": (B.HAY, B.PUMPKIN), "fisher": (B.BARREL, B.WOOL), "smith": (B.FURNACE, B.CRAFTING_TABLE),
             "mason": (B.STONE_BRICKS, B.CLAY), "scholar": (B.BOOKSHELF, B.BOOKSHELF), "herder": (B.HAY, B.WOOL + 12),
             "brewer": (B.BOOKSHELF, B.BARREL), "cartographer": (B.BOOKSHELF, B.CRAFTING_TABLE),
             "fletcher": (B.BARREL, B.HAY), "butcher": (B.BARREL, B.FURNACE), "tanner": (B.WOOL + 12, B.BARREL),
             "toolwright": (B.FURNACE, B.CRAFTING_TABLE), "bladesmith": (B.FURNACE, B.STONE_BRICKS)}
MOUNTAIN_BIOMES = ("mountains", "high_peaks", "alpine_meadow", "savanna_crags", "ice_spires")
HOUSE_STUFF = (B.CRAFTING_TABLE, B.FURNACE, B.BOOKSHELF, B.BARREL, B.HAY)
OCEAN_NAMES = frozenset({"ocean", "frozen_ocean", "warm_reef", "lagoon", "kelp_forest", "cold_ocean", "deep_trench"})
STYLE_OF = {"plains": "plains", "sunflower_meadow": "plains", "flower_plains": "plains", "forest": "plains",
            "birch_forest": "plains", "blossom_grove": "plains", "desert": "desert", "dunes": "desert",
            "painted_mesa": "desert", "mesa_woodland": "desert", "taiga": "taiga", "old_growth_forest": "taiga",
            "giant_forest": "taiga", "forest_hills": "taiga", "savanna": "savanna", "savanna_plateau": "savanna",
            "steppe": "savanna", "snowy_plains": "snow", "tundra": "snow", "snowy_taiga": "snow",
            "rainforest": "jungle", "jungle": "jungle", "bamboo_jungle": "jungle", "marsh": "jungle",
            "mangrove_swamp": "jungle", "mountains": "mountain", "alpine_meadow": "mountain",
            "savanna_crags": "mountain", "beach": "coast", "rocky_coast": "coast"}
STYLE_NAMES = ("plains", "desert", "taiga", "savanna", "snow", "jungle", "mountain", "coast")
STYLES = {  # what each way of building is made of
    "plains": dict(wall=B.DAUB, frame=B.OAK_LOG, base=B.COBBLE, floor=B.OAK_PLANKS, roof=B.THATCH, ends=B.DAUB,
                   roof_kind="gable", window=B.GLASS, path=B.TRODDEN_PATH, ring=B.OAK_LOG, crop="wheat",
                   animals=("sheep", "cow"), rug=B.WOOL + 14),
    "desert": dict(wall=B.ADOBE, frame=B.SANDSTONE, base=B.SANDSTONE, floor=B.SANDSTONE, roof=B.ADOBE,
                   ends=B.ADOBE, roof_kind="flat", trim=B.ORANGE_TERRACOTTA, window=B.AIR, path=B.SANDSTONE,
                   ring=B.ADOBE, crop="cane", animals=("camel",), rug=B.WOOL + 1),
    "taiga": dict(wall=B.SPRUCE_PLANKS, frame=B.SPRUCE_LOG, base=B.MOSSY_COBBLE, floor=B.SPRUCE_PLANKS,
                  roof=B.SLATE, ends=B.SPRUCE_PLANKS, roof_kind="gable", window=B.GLASS, path=B.TRODDEN_PATH,
                  ring=B.SPRUCE_LOG, crop="berries", animals=("sheep", "pig"), rug=B.WOOL + 12),
    "savanna": dict(wall=B.ACACIA_PLANKS, frame=B.ACACIA_LOG, base=B.ORANGE_TERRACOTTA, floor=B.ACACIA_PLANKS,
                    roof=B.THATCH, ends=B.ACACIA_PLANKS, roof_kind="hip", window=B.AIR, path=B.TRODDEN_PATH,
                    ring=B.ACACIA_LOG, crop="wheat", animals=("horse", "cow"), rug=B.WOOL + 4),
    "snow": dict(wall=B.SPRUCE_LOG, frame=B.COBBLE, base=B.COBBLE, floor=B.SPRUCE_PLANKS, roof=B.SPRUCE_PLANKS,
                 ends=B.SPRUCE_PLANKS, roof_kind="gable", cap=B.SNOW, window=B.GLASS, path=B.TRODDEN_PATH,
                 ring=B.SPRUCE_LOG, crop="berries", animals=("sheep", "goat"), rug=B.WOOL + 11),
    "jungle": dict(wall=B.KAPOK_PLANKS, frame=B.KAPOK_LOG, base=B.MOSSY_COBBLE, floor=B.KAPOK_PLANKS,
                   roof=B.THATCH, ends=B.KAPOK_PLANKS, roof_kind="hip", window=B.AIR, path=B.TRODDEN_PATH,
                   ring=None, crop="pumpkin", animals=("pig", "chicken"), rug=B.WOOL + 5, stilts=2),
    "mountain": dict(wall=B.COBBLE, frame=B.STONE_BRICKS, base=B.STONE_BRICKS, floor=B.SPRUCE_PLANKS,
                     roof=B.SLATE, ends=B.COBBLE, roof_kind="hip", window=B.GLASS, path=B.GRAVEL,
                     ring=B.STONE_BRICKS, crop="wheat", animals=("goat", "sheep"), rug=B.WOOL + 14),
    "coast": dict(wall=B.BIRCH_PLANKS, frame=B.SPRUCE_LOG, base=B.STONE_BRICKS, floor=B.SPRUCE_PLANKS,
                  roof=B.BRICKS, ends=B.BIRCH_PLANKS, roof_kind="gable", window=B.GLASS, path=B.TRODDEN_PATH,
                  ring=B.STONE_BRICKS, crop="wheat", animals=("chicken", "sheep"), rug=B.WOOL + 3),
}
SIZES = {"hamlet": (18, 2, 2), "village": (28, 4, 4), "town": (40, 7, 6)}  # arm length, workshops, houses
PLANS = {  # what stands inside each kind of building, in its own (u across, v from the door back) places
    # beds: (its head, its foot, the floor beside it where one gets in)
    "small": {"w": 5, "d": 5, "beds": (((-1, 3), (-1, 2), (0, 3)), ((1, 3), (1, 2), (0, 2))), "chest": (1, 1),
              "stuff": ((-1, 1),), "station": None},
    "big": {"w": 7, "d": 6, "beds": (((-2, 4), (-1, 4), (-1, 3)), ((2, 4), (1, 4), (1, 3)), ((-2, 3), (-2, 2), (-1, 2))),
            "chest": (2, 1), "stuff": ((-2, 1), (0, 4), (2, 3)),
            "rug": ((-1, 2), (0, 2), (1, 2), (-1, 3), (0, 3), (1, 3)), "station": None},
    "work": {"w": 7, "d": 5, "beds": (((2, 3), (2, 2), (1, 2)),), "chest": (-2, 3), "stuff": ((-2, 1), (2, 1)),
             "station": (0, 3)},
    "farm": {"w": 9, "d": 7}, "pen": {"w": 9, "d": 7},
}
NORMALS = ((0, -1), (1, 0), (0, 1), (-1, 0))  # the way a building's front faces (to its road)
FENCE_SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))  # the bits of a fence's arms (machines2.py)
_M32 = 0xFFFFFFFF


def style_of(name: str) -> str | None:
    return STYLE_OF.get(name)


def frame_of(b: dict) -> tuple:
    """(ox, oz, rx, rz, bx, bz): the front middle of a building, its right and its back."""
    nx, nz = NORMALS[b["f"]]
    bx, bz = -nx, -nz
    return b["ox"], b["oz"], bz, -bx, bx, bz


def at(b: dict, u: int, v: int) -> tuple[int, int]:
    ox, oz, rx, rz, bx, bz = frame_of(b)
    return ox + u * rx + v * bx, oz + u * rz + v * bz


def _door_axis(b: dict) -> int:
    return 0 if NORMALS[b["f"]][0] == 0 else 1  # (a front facing along z: the leaf lies along x)


class Generator3(Generator2):
    """The overworld of worlds with generator 3: generator 2's, with villages."""

    version = 3
    reach = REACH
    jobs = JOBS[:8]

    def __init__(self, seed: int) -> None:
        super().__init__(seed)
        self._plans: dict = {}
        self._made: dict = {}
        self._lock = threading.Lock()

    # --- where the villages are ------------------------------------------------------------------------------------

    def hamlets(self, x0: float, z0: float, x1: float, z1: float) -> list[dict]:
        """The villages whose centres stand inside a rectangle of the world (ruins too: see ``ruined``)."""
        out = []
        for i in range(int(x0 // CELL), int(x1 // CELL) + 1):
            for j in range(int(z0 // CELL), int(z1 // CELL) + 1):
                site = self.plan(i, j)
                if site is not None and x0 <= site["x"] <= x1 and z0 <= site["z"] <= z1:
                    out.append(site)
        return out

    villages = hamlets

    def hamlets_ready(self, x0: float, z0: float, x1: float, z1: float) -> list[dict]:
        """``hamlets``, but only the villages already planned: the rest of the rectangle, and a cell round it, are
        planned on a helper thread meanwhile (a plan is tens of milliseconds: the game's frame never waits on one)."""
        out, want = [], []
        for i in range(int(x0 // CELL) - 1, int(x1 // CELL) + 2):
            for j in range(int(z0 // CELL) - 1, int(z1 // CELL) + 2):
                site = self._plans.get((i, j), 0)
                if site == 0:
                    want.append((i, j))
                elif site is not None and x0 <= site["x"] <= x1 and z0 <= site["z"] <= z1:
                    out.append(site)
        if want:
            with self._lock:
                wanted = self.__dict__.setdefault("_wanted", set())
                wanted.update(want)
                start = not self.__dict__.get("_planning")
                self._planning = True
            if start:
                threading.Thread(target=self._planner, daemon=True).start()
        return out

    def _planner(self) -> None:
        # while it plans, the game's thread gets the interpreter back within half a millisecond, not five (shortcut:
        # the switch interval is the whole program's; a helper process would be the full answer if this is not enough)
        was = _SWITCH
        sys.setswitchinterval(min(was, 0.0005))
        try:
            while True:
                with self._lock:
                    if not self._wanted:
                        self._planning = False
                        return
                    i, j = self._wanted.pop()
                self.plan(i, j)
        finally:
            sys.setswitchinterval(was)

    def nearest_village(self, x: float, z: float, within: float = 1200.0) -> dict | None:
        best = None
        for s in self.hamlets(x - within, z - within, x + within, z + within):
            d = (s["x"] - x) ** 2 + (s["z"] - z) ** 2
            if d <= within * within and (best is None or d < best[0]):
                best = (d, s)
        return best[1] if best else None

    def plan(self, i: int, j: int) -> dict | None:
        key = (i, j)
        site = self._plans.get(key, 0)
        if site == 0:
            site = self._plan(i, j)
            with self._lock:
                if len(self._plans) > 300:
                    self._plans.clear()
                self._plans[key] = site
        return site

    def _plan(self, i: int, j: int) -> dict | None:  # noqa: C901, PLR0912, PLR0915 - one plan, step by step
        ci, cj = np.array([i], np.int64), np.array([j], np.int64)
        if float(hash01(ci, cj, self.salt + 901)[0]) >= 0.92:
            return None
        rng = np.random.default_rng([i & _M32, j & _M32, self.seed & _M32, 9031])
        g = np.arange(-32, 33, 8, dtype=np.float32)
        GX, GZ = np.meshgrid(g, g, indexing="ij")
        core = (np.abs(GX) <= 16) & (np.abs(GZ) <= 16)
        cands = []
        for _ in range(8):
            cx = i * CELL + EDGE + int(rng.integers(0, CELL - 2 * EDGE))
            cz = j * CELL + EDGE + int(rng.integers(0, CELL - 2 * EDGE))
            col = self.columns(cx + GX, cz + GZ)
            h = col["h"].astype(np.int64)
            names = [self.names[int(b)] for b in col["biome"].ravel()]
            style = style_of(names[40])
            land = h > SEA
            if style is None or not land[core].all():
                continue
            if int(h[core].max() - h[core].min()) > (22 if style == "mountain" else 8 if style == "desert" else 7):
                continue
            water = float((~land).mean())
            if water > 0.35 or int(h[4, 4]) > HEIGHT - 30:
                continue
            if style in ("plains", "taiga", "savanna") and water > 0.06 and OCEAN_NAMES & set(names):
                style = "coast"
            cands.append((cx, cz, int(h[4, 4]), style, h, water))
            if len(cands) >= 3:
                break
        for found in cands:  # (the first centre round which enough buildings find room)
            site = self._lay_out(i, j, rng, found)
            if site is not None:
                return site
        return None

    def _lay_out(self, i: int, j: int, rng: np.random.Generator, found: tuple) -> dict | None:  # noqa: C901, PLR0915
        """The roads, plots and buildings of a village round a centre found by ``_plan`` (None: too few fit)."""
        cx, cz, y0, style, hgrid, water = found
        st = STYLES[style]
        r = float(rng.random())
        size = "hamlet" if r < 0.3 else "village" if r < 0.8 else "town"
        ruined = size != "town" and float(rng.random()) < 0.12
        L, n_work, n_house = SIZES[size]
        sid = (1 << 30) | ((i & 0x3FFF) << 16) | (j & 0xFFFF)  # (one to a cell: a mixed hash let two share one)
        arms = [0, 1, 2, 3]
        if size == "hamlet":
            rng.shuffle(arms)
            arms = sorted(arms[:2 + int(rng.random() < 0.5)])
        dirs = ((1, 0), (0, 1), (-1, 0), (0, -1))
        stilts = int(st.get("stilts", 0))
        # the plots: both sides of every road, the nearest first
        spots = []
        for a in arms:
            ax, az = dirs[a]
            for s in range(11, L - 1, 10):  # (from 11: the widest plot stays clear of the square's 5)
                for side in (1, -1):
                    spots.append((s, a, side))
        spots.sort(key=lambda t: (t[0], t[1], -t[2]))
        jobs = ["farmer"] + [j_ for j_ in self.jobs[1:] if j_ != "fisher" or water > 0.02 or style == "coast"]
        rest = jobs[1:]
        rng.shuffle(rest)
        jobs = (["farmer"] + rest)[:n_work]
        want = []  # (a workshop, a house, a workshop ...: homes and work both get the near plots)
        for k in range(max(len(jobs), n_house)):
            want += [("work", jobs[k])] if k < len(jobs) else []
            want += [("house", None)] if k < n_house else []
        extra = {"hamlet": [("farm", None)], "village": [("farm", None), ("pen", None), ("farm", None)],
                 "town": [("farm", None), ("pen", None), ("farm", None), ("pen", None), ("farm", None)]}[size]
        for k, e in enumerate(extra):  # fields and pens among the rest
            want.insert(min(len(want), 2 + k * 3), e)
        # the ground under each candidate plot: its corners, its middle and the road before it
        cand = []
        for s, a, side in spots:
            ax, az = dirs[a]
            px, pz = -az * side, ax * side  # from the road to the plot
            cand.append((s, a, side, ax, az, px, pz))
        pts = []
        for s, _a, _side, ax, az, px, pz in cand:
            front = 3 + stilts
            for du, dv in ((-4, 0), (4, 0), (-4, 6), (4, 6), (0, 3)):
                pts.append((cx + ax * (s + du) + px * (front + dv), cz + az * (s + du) + pz * (front + dv)))
            pts.append((cx + ax * s, cz + az * s))
        if pts:
            P = np.array(pts, np.float32)
            hp = self.columns(P[:, :1], P[:, 1:])["h"][:, 0].astype(np.int64).reshape(-1, 6)
        else:
            hp = np.zeros((0, 6), np.int64)
        rects = [(cx - 5, cz - 5, cx + 5, cz + 5)]
        buildings = []
        steep = 7 if style == "mountain" else 4
        for (s, a, _side, ax, az, px, pz), hs in zip(cand, hp, strict=False):
            if not want:
                break
            kind, job = want[0]
            plan = "work" if kind == "work" else kind if kind in ("farm", "pen") else \
                ("big" if size != "hamlet" and float(rng.random()) < 0.55 else "small")
            w, d = PLANS[plan]["w"], PLANS[plan]["d"]
            corners, road_h = hs[:5], int(hs[5])
            if int(corners.min()) <= SEA or int(corners.max() - corners.min()) > steep:
                continue
            y = int(np.median(corners))
            if abs(y - road_h) > 1:
                continue
            stl = stilts if kind in ("work", "house") else 0
            front = 3 + stl
            ox, oz = cx + ax * s + px * front, cz + az * s + pz * front
            xs = [ox + ax * u + px * v for u in (-(w // 2) - 1, w // 2 + 1) for v in (-1, d)]
            zs = [oz + az * u + pz * v for u in (-(w // 2) - 1, w // 2 + 1) for v in (-1, d)]
            rect = (min(xs), min(zs), max(xs), max(zs))
            if any(rect[0] <= q[2] and q[0] <= rect[2] and rect[1] <= q[3] and q[1] <= rect[3] for q in rects):
                continue
            rects.append(rect)
            want.pop(0)
            f = NORMALS.index((-px, -pz))
            b = {"kind": kind, "plan": plan, "job": job, "ox": ox, "oz": oz, "f": f, "y": y, "fy": y + stl,
                 "w": w, "d": d, "arm": a, "s": s, "rect": rect, "road_y": road_h}
            buildings.append(b)
        if sum(b["kind"] in ("house", "work") for b in buildings) < (2 if size == "hamlet" else 3) or \
                not any(b["kind"] == "house" for b in buildings):
            return None
        site = {"id": sid, "x": cx, "y": y0, "z": cz, "style": style, "size": size, "ruined": ruined,
                "arms": arms, "L": L, "R": L + 5 if size == "town" and st["ring"] else 0, "buildings": buildings,
                "beds": [], "stations": [], "chests": {}, "pens": [], "farms": [], "village": True}
        site["bell"] = (cx, y0 + 3, cz + 3)
        site["meet"] = (cx + 0.5, y0 + 1.0, cz + 2.5)
        for k, b in enumerate(buildings):
            fy = b["fy"]
            dx, dz = at(b, 0, -1)
            b["door"] = (dx + 0.5, fy + 1.0, dz + 0.5)
            ix, iz = at(b, 0, 1)
            b["inside"] = (ix + 0.5, fy + 1.0, iz + 0.5)
            rx, rz = at(b, 0, -(3 + fy - b["y"]))
            b["road"] = (rx + 0.5, b["road_y"] + 1.0, rz + 0.5)
            p = PLANS[b["plan"]]
            if b["kind"] in ("work", "house"):
                for head, foot, side in p["beds"]:  # (its head x, y, z, the building, the floor beside it, its foot)
                    bx, bz = at(b, *head)
                    ax, az = at(b, *side)
                    tx, tz = at(b, *foot)
                    site["beds"].append((bx, fy + 1, bz, k, ax, az, tx, tz))
                if p["station"] is not None:  # (x, y, z, trade, building, and where its worker stands)
                    sx, sz = at(b, *p["station"])
                    fx, fz = at(b, p["station"][0], p["station"][1] - 1)
                    site["stations"].append((sx, fy + 1, sz, b["job"], k, fx, fz))
                if b["kind"] == "work" or float(rng.random()) < 0.6:
                    qx, qz = at(b, *p["chest"])
                    site["chests"][(qx, fy + 1, qz)] = "ruin" if ruined else (b["job"] or "house")
                    b["chest"] = True
            elif b["kind"] == "pen":
                ex, ez = at(b, 0, 3)
                kind_ = st["animals"][k % len(st["animals"])]
                site["pens"].append((ex + 0.5, b["y"] + 1.0, ez + 0.5, kind_))
            else:
                ex, ez = at(b, 0, 3)
                site["farms"].append((ex, b["y"], ez))
        if ruined:
            site["beds"], site["stations"] = [], []
        site["seed"] = int(rng.integers(0, 1 << 30))
        return site

    # --- the blocks of a village -----------------------------------------------------------------------------------

    def _blocks_of(self, site: dict) -> tuple[np.ndarray, np.ndarray]:
        """Every block a village sets, as (positions (n, 3), blocks (n,)), made once and kept for a while."""
        key = site["id"]
        got = self._made.get(key)
        if got is not None:
            return got
        cells: dict = {}
        build_village(self, site, cells)
        pos = np.array(list(cells), np.int64).reshape(-1, 3)
        val = np.array(list(cells.values()), np.uint16)
        with self._lock:
            if len(self._made) > 24:
                self._made.clear()
            self._made[key] = (pos, val)
        return pos, val

    def region(self, rx: int, rz: int) -> tuple[np.ndarray, np.ndarray]:
        blk, biome = super().region(rx, rz)
        S = RSIZE
        x0, z0 = rx * S, rz * S
        for site in self.hamlets(x0 - REACH, z0 - REACH, x0 + S + REACH, z0 + S + REACH):
            pos, val = self._blocks_of(site)
            px, py, pz = pos[:, 0] - x0, pos[:, 1], pos[:, 2] - z0
            ok = (px >= 0) & (px < S) & (pz >= 0) & (pz < S) & (py >= 1) & (py < HEIGHT - 1)
            blk[px[ok], pz[ok], py[ok]] = val[ok]
        return blk, biome

    def _build_hamlet(self, blk: np.ndarray, x0: int, z0: int, site: dict) -> None:
        pass  # (a village is made last, over the trees and ponds: see region)

    def _clear_zone(self, col: dict, x0: int, z0: int) -> dict:
        """The columns of a region with no tree rooted on a village's roads, square or plots."""
        S, M = RSIZE, MARGIN
        sites = self.hamlets(x0 - REACH, z0 - REACH, x0 + S + REACH, z0 + S + REACH)
        if not sites:
            return col
        top = col["top"].copy()
        n = S + 2 * M
        for s in sites:
            zones = [(s["x"] - 8, s["z"] - 8, s["x"] + 8, s["z"] + 8)]
            for a in s["arms"]:
                ax, az = ((1, 0), (0, 1), (-1, 0), (0, -1))[a]
                far = s["L"] + (6 if s["R"] else 0)
                xa, za = s["x"] + ax * far, s["z"] + az * far
                zones.append((min(s["x"], xa) - 4, min(s["z"], za) - 4, max(s["x"], xa) + 4, max(s["z"], za) + 4))
            zones += [(r[0] - 3, r[1] - 3, r[2] + 3, r[3] + 3) for r in (b["rect"] for b in s["buildings"])]
            for ax0, az0, ax1, az1 in zones:
                i0, i1 = max(0, ax0 - (x0 - M)), min(n, ax1 - (x0 - M) + 1)
                j0, j1 = max(0, az0 - (z0 - M)), min(n, az1 - (z0 - M) + 1)
                if i0 < i1 and j0 < j1:
                    top[i0:i1, j0:j1] = B.AIR
        return {**col, "top": top}

    def _trees(self, blk: np.ndarray, x0: int, z0: int, col: dict) -> None:
        super()._trees(blk, x0, z0, self._clear_zone(col, x0, z0))

    def _trees2(self, blk: np.ndarray, x0: int, z0: int, col: dict) -> None:
        super()._trees2(blk, x0, z0, self._clear_zone(col, x0, z0))

    def _near_village(self, x: int, z: int, pad: int) -> bool:
        return any(abs(s["x"] - x) < s["L"] + pad and abs(s["z"] - z) < s["L"] + pad
                   for s in self.hamlets(x - REACH - pad, z - REACH - pad, x + REACH + pad, z + REACH + pad))

    def _pond(self, cells: dict, i: int, j: int) -> None:
        s = self._spot("pond", i, j, POND_CELL, 0.5, 7)
        if s is not None and not self._near_village(s["x"], s["z"], 16):
            super()._pond(cells, i, j)

    def _building(self, cells: dict, i: int, j: int) -> None:
        s = self._spot("site", i, j, SITE_CELL, 0.8, 5)
        if s is not None and not self._near_village(s["x"], s["z"], 16):
            super()._building(cells, i, j)

    def find_spawn(self) -> tuple[float, float, float]:
        """Generator 2's place, or (when no village is within a fair walk of it) a place just outside the nearest."""
        x, y, z = super().find_spawn()
        if self.nearest_village(x, z, 420.0) is not None:
            return x, y, z
        v = self.nearest_village(x, z, 1400.0)
        if v is None:
            return x, y, z
        for k in range(16):
            a = k * 0.3927
            px, pz = v["x"] + np.cos(a) * (v["L"] + 14), v["z"] + np.sin(a) * (v["L"] + 14)
            col = self.columns(np.array([[px]], np.float32), np.array([[pz]], np.float32))
            if int(col["h"][0, 0]) > SEA:
                return float(int(px)) + 0.5, float(col["h"][0, 0]) + 1.0, float(int(pz)) + 0.5
        return x, y, z


class Generator4(Generator3):
    """The overworld of worlds with generator 4 (stage 2 E): generator 3's, with the five more trades in its villages'
    workshops and emerald ore in the mountains (single crystals in the stone, like diamonds but only there)."""

    version = 4
    jobs = JOBS

    def region(self, rx: int, rz: int) -> tuple[np.ndarray, np.ndarray]:
        blk, biome = super().region(rx, rz)
        names = self.names
        hills = np.isin(biome, [names.index(n) for n in MOUNTAIN_BIOMES if n in names])
        if hills.any():
            S = blk.shape[0]
            rng = np.random.default_rng([self.seed & _M32, rx & _M32, rz & _M32, 44])
            n = 7 * (S // 16) ** 2  # (seven tries to a chunk; a try lands only in a mountain's stone)
            x, z = rng.integers(0, S, n), rng.integers(0, S, n)
            y = rng.integers(6, HEIGHT - 8, n)
            ok = hills[x, z] & (blk[x, z, y] == B.STONE)
            blk[x[ok], z[ok], y[ok]] = B.EMERALD_ORE
        return blk, biome


# --- building a village from its plan ---------------------------------------------------------------------------------

def build_village(gen: Generator3, site: dict, cells: dict) -> None:  # noqa: C901, PLR0912, PLR0915
    st = STYLES[site["style"]]
    rng = np.random.default_rng([site["seed"], 77])
    cx, cz, y0, L = site["x"], site["z"], site["y"], site["L"]
    dirs = ((1, 0), (0, 1), (-1, 0), (0, -1))
    # every column the village needs to know the ground of, asked in one go
    need: set = set()
    for dx in range(-5, 6):
        for dz in range(-5, 6):
            need.add((cx + dx, cz + dz))
    far = {a: L for a in site["arms"]}
    for a in site["arms"]:
        ax, az = dirs[a]
        reach = L + (8 if site["R"] else 0) + (20 if site["style"] == "coast" else 0)
        for s in range(0, reach + 1):
            for o in (-1, 0, 1):
                need.add((cx + ax * s - az * o, cz + az * s + ax * o))
    for b in site["buildings"]:
        x0_, z0_, x1_, z1_ = b["rect"]
        for x in range(x0_, x1_ + 1):
            for z in range(z0_, z1_ + 1):
                need.add((x, z))
    R = site["R"]
    if R:
        for k in range(-R, R + 1):
            need.update({(cx + k, cz - R), (cx + k, cz + R), (cx - R, cz + k), (cx + R, cz + k)})
    keys = sorted(need)
    P = np.array(keys, np.float32).reshape(-1, 2)
    col = gen.columns(P[:, :1], P[:, 1:])
    ground = {k: (int(col["h"][n, 0]), int(col["top"][n, 0]), int(col["filler"][n, 0])) for n, k in enumerate(keys)}

    def h_at(x: int, z: int) -> int:
        return ground.get((x, z), (y0, 0, 0))[0]

    soils = (B.GRASS, B.SNOWY_GRASS, B.DRY_GRASS, B.SAND, B.RED_SAND, B.MARSH_GRASS, B.DIRT, B.MUD)
    plain = B.SAND if site["style"] == "desert" else B.SNOWY_GRASS if site["style"] == "snow" else B.GRASS

    def level(x: int, z: int, y: int, fill: int | None = None, clear: int = 14) -> None:
        """The ground of one column brought to height ``y`` (built up with ``fill``, or with its own soil)."""
        h, top, filler = ground.get((x, z), (y, plain, B.DIRT))
        if top not in soils:
            top = plain
        under = fill if fill is not None else (filler if filler in soils or filler == B.SANDSTONE else B.DIRT)
        for k in range(min(h, y) - 3, y):  # (from a little under the ground: the mouth of a cave is plugged)
            cells[x, k, z] = under
        cells[x, y, z] = top if fill is None else fill
        for k in range(y + 1, y + clear + 1):
            cells[x, k, z] = B.AIR

    # the square: level ground, paved, a well in the middle and the bell on a frame beside it
    for dx in range(-5, 6):
        for dz in range(-5, 6):
            level(cx + dx, cz + dz, y0)
            if max(abs(dx), abs(dz)) <= 4:
                cells[cx + dx, y0, cz + dz] = st["path"]
    for dx in range(-1, 2):
        for dz in range(-1, 2):
            cells[cx + dx, y0 + 1, cz + dz] = st["base"]
            for k in range(y0 - 3, y0 + 1):
                cells[cx + dx, k, cz + dz] = st["base"]
    for k in range(y0 - 2, y0 + 2):
        cells[cx, k, cz] = B.WATER
    for dx, dz in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        cells[cx + dx, y0 + 2, cz + dz] = st["frame"]
        cells[cx + dx, y0 + 3, cz + dz] = st["frame"]
    for dx in range(-1, 2):
        for dz in range(-1, 2):
            cells[cx + dx, y0 + 4, cz + dz] = st["roof"]
    bx_, by_, bz_ = site["bell"]
    for dx in (-1, 1):
        for k in range(y0 + 1, y0 + 4):
            cells[bx_ + dx, k, bz_] = st["frame"]
    for dx in (-1, 0, 1):
        cells[bx_ + dx, y0 + 4, bz_] = st["frame"]
    cells[bx_, y0 + 3, bz_] = B.BELL
    for dx, dz in ((-4, -4), (4, -4), (-4, 4), (4, 4)):
        _lamp(cells, cx + dx, y0, cz + dz)
    # the roads: out from the square, on the ground (over water a bridge), lamps between the plots
    for a in site["arms"]:
        ax, az = dirs[a]
        end = far[a] + (8 if R else 0)
        s, last = 5, y0
        while s <= end or (site["style"] == "coast" and s <= end + 20 and h_at(cx + ax * s, cz + az * s) <= SEA):
            pier = s > end
            mid = h_at(cx + ax * s, cz + az * s)
            if mid > SEA:  # (a step of one at most from the last: cut into the slope, or built up)
                last = max(last - 1, min(last + 1, mid))
            for o in (-1, 0, 1):
                x, z = cx + ax * s - az * o, cz + az * s + ax * o
                h = h_at(x, z)
                if h > SEA:
                    level(x, z, last, None, 4)
                    h = last
                if h <= SEA:
                    cells[x, SEA + 1, z] = st["floor"]
                    for k in range(SEA + 2, SEA + 5):
                        cells[x, k, z] = B.AIR
                    if pier and o != 0 and s % 3 == 0:
                        cells[x, SEA + 2, z] = B.FENCE
                        for k in range(SEA - 6, SEA + 1):
                            if h_at(x, z) < k:
                                cells[x, k, z] = st["frame"]
                else:
                    cells[x, h, z] = st["path"]
                    for k in range(h + 1, h + 5):
                        cells[x, k, z] = B.AIR
            if pier and h_at(cx + ax * (s + 1), cz + az * (s + 1)) > SEA - 1:
                break
            s += 1
        if site["style"] == "coast" and s > end + 1:
            x, z = cx + ax * (s - 1), cz + az * (s - 1)
            _lamp(cells, x - az * 1, SEA + 1, z + ax * 1)
    # the buildings
    for b in site["buildings"]:
        _plot(cells, b, st, level, h_at)
        if b["kind"] in ("work", "house"):
            _house(cells, b, st, rng, site)
        elif b["kind"] == "farm":
            _farm(cells, b, st, rng)
        else:
            _pen(cells, b, st)
    for a in site["arms"]:  # lamps along the roads, between the plots
        ax, az = dirs[a]
        for s in range(14, far[a] + (8 if R else 0) + 1, 10):
            side = 1 if (s // 10) % 2 else -1
            x, z = cx + ax * s - az * 2 * side, cz + az * s + ax * 2 * side
            h = h_at(x, z)
            if h > SEA and cells.get((x, h + 1, z), B.AIR) == B.AIR:
                _lamp(cells, x, h, z)
    # a town's wall, with a gate (and a lamp each side of it) where each road goes through
    if R:
        ring = st["ring"]
        logs = ring in (B.OAK_LOG, B.SPRUCE_LOG, B.ACACIA_LOG, B.KAPOK_LOG)
        gates = set()
        for a in site["arms"]:
            ax, az = dirs[a]
            for o in (-1, 0, 1):
                gates.add((cx + ax * R - az * o, cz + az * R + ax * o))
        for k in range(-R, R + 1):
            for x, z in ((cx + k, cz - R), (cx + k, cz + R), (cx - R, cz + k), (cx + R, cz + k)):
                h = h_at(x, z)
                if h <= SEA or (x, z) in gates:
                    continue
                top = 3 if logs else 2
                for y in range(h + 1, h + top + 1):
                    cells[x, y, z] = ring
                if logs and (x + z) % 2 == 0:
                    cells[x, h + 4, z] = ring
                if not logs and (x + z) % 2 == 0:
                    cells[x, h + 3, z] = ring
        for a in site["arms"]:
            ax, az = dirs[a]
            for o in (-2, 2):
                x, z = cx + ax * R - az * o, cz + az * R + ax * o
                h = h_at(x, z)
                if h > SEA:
                    cells[x, h + 4 + int(logs), z] = B.LANTERN
    if site["ruined"]:
        _ruin(cells, rng, st)


def _lamp(cells: dict, x: int, y: int, z: int) -> None:
    """A post (a fence, two high) with a lantern on it, standing on the ground at height ``y``."""
    cells[x, y + 1, z] = B.FENCE
    cells[x, y + 2, z] = B.FENCE
    cells[x, y + 3, z] = B.LANTERN


def _plot(cells: dict, b: dict, st: dict, level, h_at) -> None:  # noqa: ANN001
    """Level the ground of a plot (and a ring round it) to its floor; a building's own footprint on stone."""
    x0, z0, x1, z1 = b["rect"]
    y = b["y"]
    w, d = b["w"], b["d"]
    foot = set()
    for u in range(-(w // 2), w // 2 + 1):
        for v in range(0, d):
            foot.add(at(b, u, v))
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            inside = (x, z) in foot and b["kind"] in ("work", "house") and b["fy"] == y
            level(x, z, y, st["base"] if inside else None)
    sx, sz = at(b, 0, -1)
    if b["fy"] == y:
        cells[sx, y, sz] = st["path"]  # the doorstep, to the road
    stl = b["fy"] - y
    for v in range(-(stl + 1) if stl else -2, -(3 + stl), -1):  # the way on between the road and the door (or its steps)
        level(*at(b, 0, v), y, st["path"], 4)


def _house(cells: dict, b: dict, st: dict, rng: np.random.Generator, site: dict) -> None:  # noqa: C901, PLR0912
    p = PLANS[b["plan"]]
    w, d, hw = p["w"], p["d"], p["w"] // 2
    fy, y = b["fy"], b["y"]
    own: dict = {}

    def put(u: int, v: int, yy: int, blk: int) -> None:
        own[u, v, yy] = blk

    if fy > y:  # on stilts: posts at the corners, steps up to the door
        for u in (-hw, hw):
            for v in (0, d - 1):
                for yy in range(y + 1, fy):
                    put(u, v, yy, st["frame"])
        for k in range(1, fy - y + 1):
            put(0, -k, fy - k + 1, st["floor"])
            for yy in range(fy - k + 2, fy + 3):
                put(0, -k, yy, B.AIR)
    for u in range(-hw, hw + 1):
        for v in range(0, d):
            edge = abs(u) == hw or v in (0, d - 1)
            put(u, v, fy, st["base"] if edge and fy == y else st["floor"])
            for yy in range(fy + 1, fy + 4):
                if not edge:
                    put(u, v, yy, B.AIR)
                elif abs(u) == hw and v in (0, d - 1):
                    put(u, v, yy, st["frame"])
                else:
                    put(u, v, yy, st["wall"])
    trim = st.get("trim")
    if trim is not None:
        for u in range(-hw, hw + 1):
            for v in range(0, d):
                if abs(u) == hw or v in (0, d - 1):
                    put(u, v, fy + 3, trim)
    win = st["window"]
    for u, v in ((-hw, d // 2), (hw, d // 2), (0, d - 1)) + (((-2, 0), (2, 0)) if w >= 7 else ()):
        put(u, v, fy + 2, win)
    axis = _door_axis(b)
    if site["ruined"]:
        put(0, 0, fy + 1, B.AIR)
        put(0, 0, fy + 2, B.AIR)
    else:
        put(0, 0, fy + 1, B.DOOR + axis * 4 + 2)  # (open: the settlers come and go)
        put(0, 0, fy + 2, B.DOOR + axis * 4 + 3)
    _roof(put, hw, d, fy, st)
    # inside: the beds, the chest, the station, furniture, a rug, a lamp
    for head, foot, _side in p["beds"]:
        put(*head, fy + 1, B.BED)
        put(*foot, fy + 1, B.BED)
    if b.get("chest"):
        put(*p["chest"], fy + 1, B.OLD_CHEST)
    stuff = JOB_STUFF.get(b["job"]) if b["job"] else None
    for k, (u, v) in enumerate(p["stuff"]):
        if stuff is not None:
            put(u, v, fy + 1, stuff[k % len(stuff)])
        else:
            put(u, v, fy + 1, HOUSE_STUFF[int(rng.integers(0, len(HOUSE_STUFF)))])
    if p["station"] is not None:
        put(*p["station"], fy + 1, STATION[b["job"]])
    for u, v in p.get("rug", ()):
        put(u, v, fy, st["rug"])
    put(0, d // 2, fy + 3, B.LANTERN)
    for (u, v, yy), blk in own.items():
        x, z = at(b, u, v)
        cells[x, yy, z] = blk


def _roof(put, hw: int, d: int, fy: int, st: dict) -> None:  # noqa: ANN001
    kind, mat, ends, cap = st["roof_kind"], st["roof"], st["ends"], st.get("cap")
    layer: dict = {}
    if kind == "flat":
        for u in range(-hw, hw + 1):
            for v in range(0, d):
                layer[u, v, fy + 4] = mat
                if (abs(u) == hw or v in (0, d - 1)) and (u + v) % 2 == 0:
                    layer[u, v, fy + 5] = mat
    else:
        k = 0
        while True:
            ulo, uhi = (-hw - 1 + k, hw + 1 - k) if kind == "hip" else (-hw - 1, hw + 1)
            vlo, vhi = -1 + k, d - k
            if ulo > uhi or vlo > vhi:
                break
            yy = fy + 4 + k
            for u in range(ulo, uhi + 1):
                for v in range(vlo, vhi + 1):
                    rim = v in (vlo, vhi) or (kind == "hip" and u in (ulo, uhi))
                    if k == 0 or rim:
                        layer[u, v, yy] = mat
                    elif abs(u) == hw and kind != "hip":
                        layer[u, v, yy] = ends
                    elif abs(u) < hw:
                        layer[u, v, yy] = B.AIR
            k += 1
    if cap is not None:
        tops: dict = {}
        for (u, v, yy), blk in layer.items():
            if blk == mat and yy > tops.get((u, v), -1):
                tops[u, v] = yy
        for (u, v), yy in tops.items():
            layer[u, v, yy] = cap
    for (u, v, yy), blk in layer.items():
        put(u, v, yy, blk)


def _farm(cells: dict, b: dict, st: dict, rng: np.random.Generator) -> None:
    y, crop = b["y"], st["crop"]
    own: dict = {}
    for u in range(-4, 5):
        for v in range(0, 7):
            edge = abs(u) == 4 or v in (0, 6)
            if edge:
                own[u, v, y] = st["frame"]
                continue
            water = v == 3
            if crop == "berries":
                own[u, v, y] = B.SNOWY_GRASS if st is STYLES["snow"] else B.GRASS
                if v in (2, 4) and u % 2 == 0:
                    own[u, v, y + 1] = B.BERRY_BUSH_RIPE if rng.random() < 0.5 else B.BERRY_BUSH
                elif water:
                    own[u, v, y] = B.WATER
                continue
            if crop == "cane":
                own[u, v, y] = B.WATER if water else B.SAND
                if v in (2, 4):
                    tall = 1 + int(rng.random() < 0.6)
                    for k in range(1, tall + 1):
                        own[u, v, y + k] = B.SUGAR_CANE
                continue
            own[u, v, y] = B.WATER if water else B.FARMLAND
            if not water:
                if crop == "pumpkin" and rng.random() < 0.25:
                    own[u, v, y] = B.GRASS
                    own[u, v, y + 1] = B.PUMPKIN
                else:
                    own[u, v, y + 1] = B.WHEAT + int(rng.integers(1, 4))
    for (u, v, yy), blk in own.items():
        x, z = at(b, u, v)
        cells[x, yy, z] = blk
        if yy == y:
            cells[x, y - 1, z] = B.DIRT if blk != B.SAND else B.SANDSTONE


def _pen(cells: dict, b: dict, st: dict) -> None:
    y = b["y"]
    ring = {(u, v) for u in range(-4, 5) for v in range(0, 7) if abs(u) == 4 or v in (0, 6)}
    spots = {at(b, u, v) for u, v in ring}
    for x, z in spots:
        mask = 0
        for bit, (dx, dz) in enumerate(FENCE_SIDES):
            if (x + dx, z + dz) in spots:
                mask |= 1 << bit
        cells[x, y + 1, z] = B.FENCE + mask
    tx, tz = at(b, -2, 5)
    cells[tx, y + 1, tz] = B.TROUGH
    hx, hz = at(b, 2, 5)
    cells[hx, y + 1, hz] = B.HAY
    lx, lz = at(b, 0, -1)
    _lamp(cells, lx, y, lz)


def _ruin(cells: dict, rng: np.random.Generator, st: dict) -> None:
    """Fallen in: a third of the walls and roofs gone, stone gone to moss, the lanterns out, the crops wild."""
    fall = {st["wall"], st["roof"], st["frame"], st["ends"], st["window"], st.get("cap", -1), B.GLASS}
    for key, blk in list(cells.items()):
        r = float(rng.random())
        if blk in fall and blk != B.AIR and r < 0.33:
            cells[key] = B.AIR
        elif blk in (B.COBBLE, B.STONE_BRICKS, st["base"]) and r < 0.35:
            cells[key] = B.MOSSY_COBBLE
        elif blk == B.LANTERN or blk in B.DOORS or blk == B.BED or blk in (*range(B.WHEAT, B.WHEAT + 4),):
            cells[key] = B.TALL_GRASS if blk in range(B.WHEAT, B.WHEAT + 4) else B.AIR
        elif blk == B.FARMLAND:
            cells[key] = B.DIRT


__all__ = ["CELL", "JOBS", "JOB_OF_STATION", "PLANS", "REACH", "STATION", "STYLES", "STYLE_NAMES", "Generator3",
           "Generator4", "at", "build_village",
           "style_of"]
