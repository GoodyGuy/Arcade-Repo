"""The modelling kit of EUCHRE's meshes, for Blender's own Python (run headless):

    blender -b --factory-startup --python models.py -- <out folder> [<preview folder>]

A model is put together from chamfered boxes, cylinders, lathes, lofts and spheres, each with a flat colour, a
surface kind (the game's shader draws wood grain, knit, plaid, wallpaper and so on from it) and the rigid part it
belongs to. Coordinates are the game's: x across, y up, z forward (a character faces +z), metres. ``Model.save``
bakes ambient occlusion per corner (rays against the model's own triangles, per part when asked) and writes one
.npz: pos (float32), nrm (int8), col, ao, kind, part (uint8), the part names and a JSON ``meta``. With a preview
folder it also renders two views of the model to look at."""

from __future__ import annotations

import json
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

# surface kinds (the game's shader knows them)
MATTE, WOOD, SKIN, CLOTH, KNIT, PLAID, METAL, GLOW, PAPER, FLOOR, GLOSS, HAIR, SHADE, DARKWOOD = range(14)


def args() -> tuple:
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = a[0] if a else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    return out, (a[1] if len(a) > 1 else "")


def _rot(rot) -> Matrix:  # noqa: ANN001
    if rot is None:
        return Matrix.Identity(3)
    return Euler([math.radians(v) for v in rot], "XYZ").to_matrix()


class Model:
    def __init__(self, name: str, parts: tuple = ("body",)) -> None:
        self.name = name
        self.parts = list(parts)
        self.part = 0
        self.kind = MATTE
        self.tris: list = []  # (p0, p1, p2, n0, n1, n2, colour, kind, part, channel)
        self.chan = 0  # the colour channel of what is made next (0: the colour as given; see parts.py)
        self.rest: dict = {}  # part -> (x, y, z) where it sits in the preview picture
        self.meta: dict = {}

    def on(self, part: str, kind: int = MATTE) -> "Model":
        self.part, self.kind = self.parts.index(part), kind
        return self

    # --- taking a bmesh in ----------------------------------------------------------------------------------------

    def _take(self, bm, col: tuple, at: tuple, rot, kind, smooth_angle: float = -1.0) -> None:  # noqa: ANN001
        bmesh.ops.triangulate(bm, faces=bm.faces[:], ngon_method="EAR_CLIP")
        bm.normal_update()
        R = _rot(rot)
        T = Vector(at)
        k = self.kind if kind is None else kind
        for f in bm.faces:
            if f.calc_area() < 1e-10:
                continue
            ps, ns = [], []
            for v in f.verts:
                ps.append(tuple(R @ v.co + T))
                n = v.normal if (f.smooth or (smooth_angle >= 0 and v.normal.angle(f.normal, 9.0) < smooth_angle)) \
                    else f.normal
                ns.append(tuple(R @ n))
            self.tris.append((*ps, *ns, tuple(col), k, self.part, self.chan))
        bm.free()

    @staticmethod
    def _bevel(bm, bev: float, segments: int = 1) -> None:  # noqa: ANN001
        if bev > 0:
            bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bev, segments=segments, affect="EDGES", profile=0.5)

    # --- the shapes -----------------------------------------------------------------------------------------------

    def box(self, sx: float, sy: float, sz: float, at: tuple = (0, 0, 0), col: tuple = (0.5, 0.5, 0.5),
            bev: float = 0.004, rot=None, kind=None, top: tuple | None = None, seg: int = 1,  # noqa: ANN001
            cuts: int = 0) -> "Model":
        """A chamfered box of full sizes (sx, sy, sz) centred on ``at``; ``top``: (kx, kz) scales its upper face;
        ``cuts`` subdivides it first (more corners for the baked shade)."""
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        if cuts:
            bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)
        for v in bm.verts:
            v.co.x *= sx
            v.co.y *= sy
            v.co.z *= sz
            if top is not None and v.co.y > 0:
                v.co.x *= top[0]
                v.co.z *= top[1]
        self._bevel(bm, min(bev, sx * 0.45, sy * 0.45, sz * 0.45), seg)
        self._take(bm, col, at, rot, kind, smooth_angle=0.6 if seg > 1 else -1.0)
        return self

    def grid(self, sx: float, sz: float, nx: int, nz: int, at: tuple = (0, 0, 0), col: tuple = (0.5, 0.5, 0.5),
             rot=None, kind=None) -> "Model":  # noqa: ANN001
        """A flat panel facing +y, sx by sz, cut into nx by nz squares."""
        bm = bmesh.new()
        vs = [[bm.verts.new((-sx / 2 + sx * i / nx, 0.0, -sz / 2 + sz * j / nz)) for i in range(nx + 1)]
              for j in range(nz + 1)]
        for j in range(nz):
            for i in range(nx):
                bm.faces.new((vs[j][i], vs[j + 1][i], vs[j + 1][i + 1], vs[j][i + 1]))
        bm.normal_update()
        for f in bm.faces:
            if f.normal.y < 0:
                f.normal_flip()
        self._take(bm, col, at, rot, kind)
        return self

    def cyl(self, r: float, length: float, at: tuple = (0, 0, 0), axis: str = "y", col: tuple = (0.5, 0.5, 0.5),
            seg: int = 12, r2: float | None = None, rot=None, kind=None, bev: float = 0.0) -> "Model":  # noqa: ANN001
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r,
                              radius2=r if r2 is None else r2, depth=length)
        if bev > 0:
            caps = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-6]
            bmesh.ops.bevel(bm, geom=caps, offset=bev, segments=1, affect="EDGES", profile=0.5)
        for f in bm.faces:
            f.smooth = abs(f.normal.z) < 0.5
        turn = {"z": None, "y": (-90, 0, 0), "x": (0, 90, 0)}[axis]
        if turn:
            bmesh.ops.rotate(bm, verts=bm.verts[:], cent=(0, 0, 0), matrix=_rot(turn).to_4x4())
        self._take(bm, col, at, rot, kind, smooth_angle=0.9 if bev > 0 else -1.0)
        return self

    def lathe(self, pts: list, at: tuple = (0, 0, 0), col: tuple = (0.5, 0.5, 0.5), seg: int = 24, rot=None,
              kind=None, smooth: bool = True) -> "Model":  # noqa: ANN001
        """Points (radius, y) from the bottom up, turned round the y axis."""
        bm = bmesh.new()
        rings = []
        for r, y in pts:
            if r < 1e-6:
                rings.append([bm.verts.new((0.0, y, 0.0))])
            else:
                rings.append([bm.verts.new((r * math.cos(math.tau * i / seg), y, r * math.sin(math.tau * i / seg)))
                              for i in range(seg)])
        for a, b in zip(rings, rings[1:]):
            for i in range(seg):
                j = (i + 1) % seg
                if len(a) == 1 and len(b) == 1:
                    continue
                if len(a) == 1:
                    f = bm.faces.new((a[0], b[j], b[i]))
                elif len(b) == 1:
                    f = bm.faces.new((a[i], a[j], b[0]))
                else:
                    f = bm.faces.new((a[i], a[j], b[j], b[i]))
                f.smooth = smooth
        bm.normal_update()
        f = next((f for f in bm.faces if abs(f.normal.y) < 0.9), None)
        if f is not None:
            c = f.calc_center_median()
            if f.normal.x * c.x + f.normal.z * c.z < 0:
                bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        self._take(bm, col, at, rot, kind, smooth_angle=1.0 if smooth else -1.0)
        return self

    def ring(self, r: float, thick: float, at: tuple = (0, 0, 0), col: tuple = (0.5, 0.5, 0.5), rot=None,
             kind=None, seg: int = 20) -> "Model":  # noqa: ANN001
        """A torus round the y axis (radius r, tube radius thick)."""
        pts = [(r + thick * math.cos(a), thick * math.sin(a)) for a in
               (math.tau * k / 8 - math.pi / 2 for k in range(9))]
        bm = bmesh.new()
        rings = [[bm.verts.new((rr * math.cos(math.tau * i / seg), y, rr * math.sin(math.tau * i / seg)))
                  for i in range(seg)] for rr, y in pts[:-1]]
        n = len(rings)
        for k in range(n):
            a, b = rings[k], rings[(k + 1) % n]
            for i in range(seg):
                j = (i + 1) % seg
                bm.faces.new((a[i], a[j], b[j], b[i])).smooth = True
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        self._take(bm, col, at, rot, kind)
        return self

    def loft(self, rings: list, at: tuple = (0, 0, 0), col: tuple = (0.5, 0.5, 0.5), seg: int = 14, rot=None,
             kind=None) -> "Model":  # noqa: ANN001
        """Oval rings (y, rx, rz[, cx, cz]) from one end to the other, skinned smooth and rounded shut at both ends."""
        bm = bmesh.new()
        rows = []
        for r in rings:
            y, rx, rz = r[:3]
            cx, cz = (r[3], r[4]) if len(r) > 3 else (0.0, 0.0)
            rows.append([bm.verts.new((cx + rx * math.cos(math.tau * i / seg), y,
                                       cz + rz * math.sin(math.tau * i / seg))) for i in range(seg)])
        for a, b in zip(rows, rows[1:]):
            for i in range(seg):
                j = (i + 1) % seg
                bm.faces.new((a[i], a[j], b[j], b[i])).smooth = True
        for row, r, away in ((rows[0], rings[0], rings[0][0] - rings[1][0]),
                             (rows[-1], rings[-1], rings[-1][0] - rings[-2][0])):
            cx, cz = (r[3], r[4]) if len(r) > 3 else (0.0, 0.0)
            tip = bm.verts.new((cx, r[0] + math.copysign(min(r[1], r[2]) * 0.35, away), cz))
            for i in range(seg):
                bm.faces.new((tip, row[i], row[(i + 1) % seg])).smooth = True
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        self._take(bm, col, at, rot, kind, smooth_angle=3.2)
        return self

    def sph(self, r: float, at: tuple = (0, 0, 0), col: tuple = (0.5, 0.5, 0.5), scale: tuple = (1, 1, 1),
            seg: int = 16, rings: int = 10, rot=None, kind=None) -> "Model":  # noqa: ANN001
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=r)
        bmesh.ops.rotate(bm, verts=bm.verts[:], cent=(0, 0, 0), matrix=_rot((-90, 0, 0)).to_4x4())
        for v in bm.verts:
            v.co.x *= scale[0]
            v.co.y *= scale[1]
            v.co.z *= scale[2]
        for f in bm.faces:
            f.smooth = True
        self._take(bm, col, at, rot, kind)
        return self

    def bar(self, p0: tuple, p1: tuple, r: float, col: tuple = (0.5, 0.5, 0.5), seg: int = 8, kind=None,
            r2: float | None = None) -> "Model":  # noqa: ANN001
        a, b = Vector(p0), Vector(p1)
        d = b - a
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r,
                              radius2=r if r2 is None else r2, depth=d.length)
        for f in bm.faces:
            f.smooth = abs(f.normal.z) < 0.5
        q = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix()
        bmesh.ops.rotate(bm, verts=bm.verts[:], cent=(0, 0, 0), matrix=q.to_4x4())
        self._take(bm, col, tuple((a + b) / 2), None, kind)
        return self

    def mirror_x(self, start: int, part: str | None = None) -> "Model":
        pi = None if part is None else self.parts.index(part)
        for t in self.tris[start:]:
            p = [(-q[0], q[1], q[2]) for q in t[:3]]
            n = [(-q[0], q[1], q[2]) for q in t[3:6]]
            self.tris.append((p[0], p[2], p[1], n[0], n[2], n[1], t[6], t[7], t[8] if pi is None else pi, *t[9:]))
        return self

    # --- out ------------------------------------------------------------------------------------------------------

    def arrays(self, ao_reach: float = 0.0, ao_each_part: bool = False, ao_strength: float = 0.8,
               extra: list | None = None) -> dict:
        """``extra``: triangles that shade this model's corners (a body under its clothes) without being part of it."""
        T = self.tris
        n = len(T)
        pos = np.array([t[i] for t in T for i in range(3)], np.float64).reshape(n * 3, 3)
        nrm = np.array([t[i] for t in T for i in range(3, 6)], np.float64).reshape(n * 3, 3)
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
        col = np.repeat(np.array([t[6] for t in T], np.float64), 3, axis=0)
        kind = np.repeat(np.array([t[7] for t in T], np.uint8), 3)
        part = np.repeat(np.array([t[8] for t in T], np.uint8), 3)
        chan = np.repeat(np.array([t[9] if len(t) > 9 else 0 for t in T], np.uint8), 3)
        size = float(np.linalg.norm(pos.max(0) - pos.min(0)))
        reach = ao_reach or size * 0.22
        ao = np.ones(n * 3)
        K = 28
        fan = []
        for i in range(K):
            z = 1.0 - (i + 0.5) / K
            r = math.sqrt(1 - z * z)
            a = i * 2.399963
            fan.append(Vector((r * math.cos(a), r * math.sin(a), z)))
        groups = [np.arange(n * 3)] if not ao_each_part else [np.nonzero(part == p)[0] for p in range(len(self.parts))]
        for idx in groups:
            if len(idx) == 0:
                continue
            verts = [Vector(pos[i]) for i in idx]
            more = [Vector(q) for t in (extra or ()) if not ao_each_part or t[8] == part[idx[0]] for q in t[:3]]
            tree = BVHTree.FromPolygons(verts + more, [(k, k + 1, k + 2) for k in range(0, len(idx) + len(more), 3)])
            for k, i in enumerate(idx):
                if kind[i] == GLOW:
                    continue
                nv = Vector(nrm[i])
                q = Vector((0, 0, 1)).rotation_difference(nv)
                o = verts[k] + nv * (reach * 0.02 + 0.0015)
                c = (verts[k - k % 3] + verts[k - k % 3 + 1] + verts[k - k % 3 + 2]) / 3
                o += (c - verts[k]) * 0.08
                hit = 0.0
                for d in fan:
                    w = q @ d
                    got = tree.ray_cast(o, w, reach)
                    if got[0] is not None:
                        hit += (1.0 - got[3] / reach) * d.z
                ao[i] = 1.0 - min(hit / (K * 0.5), 1.0) * ao_strength
        return dict(pos=pos.astype(np.float32), nrm=np.round(nrm * 127).astype(np.int8),
                    col=np.round(np.clip(col, 0, 1) * 255).astype(np.uint8),
                    ao=np.round(np.clip(ao, 0, 1) * 255).astype(np.uint8), kind=kind, part=part, chan=chan,
                    parts=np.array(self.parts), meta=np.array(json.dumps(self.meta)))

    def save(self, out: str, preview: str = "", ao_reach: float = 0.0, ao_each_part: bool = False,
             ao_strength: float = 0.8) -> None:
        A = self.arrays(ao_reach, ao_each_part, ao_strength)
        os.makedirs(out, exist_ok=True)
        np.savez_compressed(os.path.join(out, self.name + ".npz"), **A)
        print(f"MODEL {self.name}: {len(A['pos']) // 3} triangles, parts {self.parts}, "
              f"box {A['pos'].min(0).round(2).tolist()} .. {A['pos'].max(0).round(2).tolist()}", flush=True)
        if preview:
            self._render(A, preview)
            if "head" in self.parts:  # a close look at the face
                h = self.parts.index("head")
                keep = A["part"] == h
                B = {k: (v[keep] if isinstance(v, np.ndarray) and v.shape[:1] == keep.shape else v) for k, v in A.items()}
                self._render(B, preview, views=(("face", 0.0), ("face3", 40.0)))

    def _render(self, A: dict, folder: str, views=((("a", 30.0), ("b", 160.0)))) -> None:  # noqa: ANN001
        os.makedirs(folder, exist_ok=True)
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        pos = A["pos"].astype(np.float64).copy()
        for name, off in self.rest.items():
            pos[A["part"] == self.parts.index(name)] += np.array(off)
        n = len(pos)
        me = bpy.data.meshes.new(self.name)
        bl = np.stack([-pos[:, 0], -pos[:, 2], pos[:, 1]], axis=1)  # Blender: z up; the model's front toward -y
        me.from_pydata(bl.tolist(), [], [(i, i + 1, i + 2) for i in range(0, n, 3)])
        shade = (A["col"].astype(np.float64) / 255) * (A["ao"].astype(np.float64) / 255)[:, None]
        nr = A["nrm"].astype(np.float64) / 127
        light = np.array([0.4, 0.75, 0.55])
        light /= np.linalg.norm(light)
        lam = 0.45 + 0.55 * np.clip(nr @ light, 0, 1) + 0.1 * np.clip(nr[:, 1], -1, 1)
        shade = np.clip(shade * lam[:, None], 0, 1)
        glow = A["kind"] == GLOW
        shade[glow] = np.clip(A["col"][glow] / 255 * 1.2, 0, 1)
        attr = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
        attr.data.foreach_set("color", np.c_[shade, np.ones(n)].reshape(-1))
        mat = bpy.data.materials.new("m")
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        outn = nt.nodes.new("ShaderNodeOutputMaterial")
        em = nt.nodes.new("ShaderNodeEmission")
        at = nt.nodes.new("ShaderNodeAttribute")
        at.attribute_name = "Col"
        nt.links.new(at.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], outn.inputs["Surface"])
        me.materials.append(mat)
        ob = bpy.data.objects.new(self.name, me)
        sc = bpy.context.scene
        sc.collection.objects.link(ob)
        lo, hi = bl.min(0), bl.max(0)
        mid, span = (lo + hi) / 2, float(np.linalg.norm(hi - lo))
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = span * 1.05
        cam.data.clip_end = span * 20 + 10
        sc.collection.objects.link(cam)
        sc.camera = cam
        sc.render.resolution_x, sc.render.resolution_y = 600, 600
        try:
            sc.view_settings.view_transform = "Standard"
        except TypeError:
            pass
        if sc.world is None:
            sc.world = bpy.data.worlds.new("w")
        sc.world.use_nodes = True
        bg = next((nd for nd in sc.world.node_tree.nodes if nd.type == "BACKGROUND"), None)
        if bg is not None:
            bg.inputs[0].default_value = (0.2, 0.22, 0.27, 1.0)
        for tag, ang in views:
            d = Vector((math.sin(math.radians(ang)), -math.cos(math.radians(ang)), 0.35)).normalized()
            cam.location = Vector(mid) + d * (span * 3 + 2)
            cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
            sc.render.filepath = os.path.join(folder, f"{self.name}_{tag}.png")
            bpy.ops.render.render(write_still=True)
