"""The modelling kit of BREACH POINT's meshes, for Blender's own Python (run headless):

    blender -b --factory-startup --python guns.py -- <out folder> [<preview folder>]

A model is put together from chamfered boxes, extruded side profiles, cylinders, lathes and spheres, each with a flat
colour, a surface kind and the rigid part it belongs to. Coordinates are the game's: x right, y up, z forward, metres.
``Model.save`` bakes ambient occlusion per corner (rays against the model's own triangles), works out the smoothed
normals the game's outline needs, and writes one .npz: pos, nrm, snrm (float16 / int8), col, ao, kind, part (uint8) and
the part names. With a preview folder it also renders two views of the model to look at."""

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

MATTE, METAL, GLOW, TEAM, GLASS, ACCENT = 0, 1, 2, 3, 4, 5  # TEAM / ACCENT: tinted by the game (side, agent or gun)
# what a surface is made of: the game lays that texture on it (the order of ``THINGS`` in textures.py). A script says
# which by colour or by kind in ``Model.skin``; the number is kept in the kind's upper bits (kind + 8 * (index + 1)).
TEX = ("weave", "leather", "polymer", "metal", "paint", "rubber", "wood", "bark", "leaf", "stone")


def args() -> tuple:
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = a[0] if a else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    return out, (a[1] if len(a) > 1 else "")


def _rot(rot) -> Matrix:  # noqa: ANN001
    if rot is None:
        return Matrix.Identity(3)
    return Euler([math.radians(v) for v in rot], "XYZ").to_matrix()


class Model:
    skin: dict = {}  # colour (or kind) -> texture name, "" for none; the colour is looked up first

    def __init__(self, name: str, parts: tuple = ("body",)) -> None:
        self.name = name
        self.parts = list(parts)
        self.part = 0
        self.kind = MATTE
        self.tris: list = []  # (p0, p1, p2, n0, n1, n2, colour, kind, part)
        self.rest: dict = {}  # part -> (x, y, z) where it sits in the preview picture
        self.meta: dict = {}  # small facts for the game (a gun's muzzle, a limb's length), saved as JSON
        self.origin = Vector((0.0, 0.0, 0.0))  # added to everything made (a group's place)
        self.turn = Matrix.Identity(3)

    def on(self, part: str, kind: int = MATTE) -> "Model":
        self.part, self.kind = self.parts.index(part), kind
        return self

    def at(self, x: float = 0.0, y: float = 0.0, z: float = 0.0, rot=None) -> "Model":  # noqa: ANN001
        self.origin, self.turn = Vector((x, y, z)), _rot(rot)
        return self

    # --- taking a bmesh in ----------------------------------------------------------------------------------------

    def _take(self, bm, col: tuple, at: tuple, rot, kind, smooth_angle: float = -1.0) -> None:  # noqa: ANN001
        bmesh.ops.triangulate(bm, faces=bm.faces[:], ngon_method="EAR_CLIP")
        bm.normal_update()
        R = self.turn @ _rot(rot)
        T = self.turn @ Vector(at) + self.origin
        k = self.kind if kind is None else kind
        made_of = self.skin.get(tuple(col), self.skin.get(k, ""))
        if made_of and k not in (GLOW, GLASS):
            k += 8 * (TEX.index(made_of) + 1)
        for f in bm.faces:
            if f.calc_area() < 1e-10:
                continue
            ps, ns = [], []
            for v in f.verts:
                ps.append(tuple(R @ v.co + T))
                n = v.normal if (f.smooth or (smooth_angle >= 0 and v.normal.angle(f.normal, 9.0) < smooth_angle)) \
                    else f.normal
                ns.append(tuple(R @ n))
            self.tris.append((*ps, *ns, tuple(col), k, self.part))
        bm.free()

    @staticmethod
    def _bevel(bm, bev: float) -> None:  # noqa: ANN001
        if bev > 0:
            bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bev, segments=1, affect="EDGES", profile=0.5)

    # --- the shapes -----------------------------------------------------------------------------------------------

    def box(self, sx: float, sy: float, sz: float, at: tuple = (0, 0, 0), col: tuple = (0.5, 0.5, 0.5),
            bev: float = 0.004, rot=None, kind=None, top: tuple | None = None) -> "Model":  # noqa: ANN001
        """A chamfered box of full sizes (sx, sy, sz) centred on ``at``; ``top``: (kx, kz) scales its upper face."""
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co.x *= sx
            v.co.y *= sy
            v.co.z *= sz
            if top is not None and v.co.y > 0:
                v.co.x *= top[0]
                v.co.z *= top[1]
        self._bevel(bm, min(bev, sx * 0.45, sy * 0.45, sz * 0.45))
        self._take(bm, col, at, rot, kind)
        return self

    def prof(self, pts: list, width: float, at: tuple = (0, 0, 0), col: tuple = (0.5, 0.5, 0.5), bev: float = 0.004,
             rot=None, kind=None) -> "Model":  # noqa: ANN001
        """A side profile, points (z, y) going round once, made ``width`` thick across x."""
        bm = bmesh.new()
        a = [bm.verts.new((width / 2, y, z)) for z, y in pts]
        b = [bm.verts.new((-width / 2, y, z)) for z, y in pts]
        n = len(pts)
        f0 = bm.faces.new(a)
        bm.faces.new(b[::-1])
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[j], a[i], b[i], b[j]))
        bm.normal_update()
        if f0.normal.x < 0:  # the points went round the other way
            bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        self._bevel(bm, min(bev, width * 0.45))
        self._take(bm, col, at, rot, kind)
        return self

    def cyl(self, r: float, length: float, at: tuple = (0, 0, 0), axis: str = "z", col: tuple = (0.5, 0.5, 0.5),
            seg: int = 10, r2: float | None = None, rot=None, kind=None, bev: float = 0.0) -> "Model":  # noqa: ANN001
        """A cylinder (or a cone to radius r2 at the far end) centred on ``at`` along x, y or z; its side is smooth."""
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

    def lathe(self, pts: list, at: tuple = (0, 0, 0), col: tuple = (0.5, 0.5, 0.5), seg: int = 16, rot=None,
              kind=None, smooth: bool = True, arc: float = 360.0) -> "Model":  # noqa: ANN001
        """Points (radius, y) from the bottom up, turned round the y axis."""
        bm = bmesh.new()
        full = arc >= 359.9
        cols = seg if full else seg + 1
        rings = []
        for r, y in pts:
            if r < 1e-6:
                rings.append([bm.verts.new((0.0, y, 0.0))])
            else:
                rings.append([bm.verts.new((r * math.cos(math.radians(arc) * i / seg), y,
                                            r * math.sin(math.radians(arc) * i / seg)))
                              for i in range(cols)])
        for a, b in zip(rings, rings[1:]):
            for i in range(seg):
                j = (i + 1) % cols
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
        # outwards: the first side face must point away from the axis
        f = next((f for f in bm.faces if abs(f.normal.y) < 0.9), None)
        if f is not None:
            c = f.calc_center_median()
            if f.normal.x * c.x + f.normal.z * c.z < 0:
                bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        self._take(bm, col, at, rot, kind, smooth_angle=1.0 if smooth else -1.0)
        return self

    def loft(self, rings: list, at: tuple = (0, 0, 0), col: tuple = (0.5, 0.5, 0.5), seg: int = 12, rot=None,
             kind=None) -> "Model":  # noqa: ANN001
        """Oval rings (y, rx, rz[, cx, cz]) from one end to the other, skinned smooth and rounded shut at both ends:
        a limb with its muscle, a torso, a helmet."""
        bm = bmesh.new()
        rows = []
        for r in rings:
            y, rx, rz = r[:3]
            cx, cz = (r[3], r[4]) if len(r) > 3 else (0.0, 0.0)
            rows.append([bm.verts.new((cx + rx * math.cos(math.tau * i / seg), y, cz + rz * math.sin(math.tau * i / seg)))
                         for i in range(seg)])
        for a, b in zip(rows, rows[1:]):
            for i in range(seg):
                j = (i + 1) % seg
                bm.faces.new((a[i], a[j], b[j], b[i])).smooth = True
        for row, r, away in ((rows[0], rings[0], rings[0][0] - rings[1][0]),
                             (rows[-1], rings[-1], rings[-1][0] - rings[-2][0])):
            cx, cz = (r[3], r[4]) if len(r) > 3 else (0.0, 0.0)
            tip = bm.verts.new((cx, r[0] + math.copysign(min(r[1], r[2]) * 0.35, away), cz))  # a shallow dome
            for i in range(seg):
                bm.faces.new((tip, row[i], row[(i + 1) % seg])).smooth = True
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        self._take(bm, col, at, rot, kind, smooth_angle=3.2)
        return self

    def sph(self, r: float, at: tuple = (0, 0, 0), col: tuple = (0.5, 0.5, 0.5), scale: tuple = (1, 1, 1),
            seg: int = 12, rings: int = 8, rot=None, kind=None) -> "Model":  # noqa: ANN001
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

    def bar(self, p0: tuple, p1: tuple, r: float, col: tuple = (0.5, 0.5, 0.5), seg: int = 6, kind=None) -> "Model":  # noqa: ANN001
        """A round bar from p0 to p1 (struts, cables, rails)."""
        a, b = Vector(p0), Vector(p1)
        d = b - a
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r, radius2=r, depth=d.length)
        for f in bm.faces:
            f.smooth = abs(f.normal.z) < 0.5
        q = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix()
        bmesh.ops.rotate(bm, verts=bm.verts[:], cent=(0, 0, 0), matrix=q.to_4x4())
        self._take(bm, col, tuple((a + b) / 2), None, kind)
        return self

    def mirror_x(self, start: int, part: str | None = None) -> "Model":
        """Everything made since ``start`` (a len(self.tris) taken earlier) again on the other side of x."""
        pi = None if part is None else self.parts.index(part)
        for t in self.tris[start:]:
            p = [(-q[0], q[1], q[2]) for q in t[:3]]
            n = [(-q[0], q[1], q[2]) for q in t[3:6]]
            self.tris.append((p[0], p[2], p[1], n[0], n[2], n[1], t[6], t[7], t[8] if pi is None else pi))
        return self

    # --- out ------------------------------------------------------------------------------------------------------

    def arrays(self, ao_reach: float = 0.0, ao_each_part: bool = False) -> dict:
        T = self.tris
        n = len(T)
        pos = np.array([t[i] for t in T for i in range(3)], np.float64).reshape(n * 3, 3)
        nrm = np.array([t[i] for t in T for i in range(3, 6)], np.float64).reshape(n * 3, 3)
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
        col = np.repeat(np.array([t[6] for t in T], np.float64), 3, axis=0)
        kind = np.repeat(np.array([t[7] for t in T], np.uint8), 3)
        part = np.repeat(np.array([t[8] for t in T], np.uint8), 3)
        size = float(np.linalg.norm(pos.max(0) - pos.min(0)))
        reach = ao_reach or size * 0.22
        ao = np.ones(n * 3)
        # rays over the half-space of each corner's normal: a fixed, even fan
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
            tree = BVHTree.FromPolygons(verts, [(k, k + 1, k + 2) for k in range(0, len(idx), 3)])
            for k, i in enumerate(idx):
                nv = Vector(nrm[i])
                q = Vector((0, 0, 1)).rotation_difference(nv)
                o = verts[k] + nv * (reach * 0.02 + 0.0015)
                # a little toward the middle of its own triangle, off the shared edge
                c = (verts[k - k % 3] + verts[k - k % 3 + 1] + verts[k - k % 3 + 2]) / 3
                o += (c - verts[k]) * 0.08
                hit = 0.0
                for d in fan:
                    w = q @ d
                    got = tree.ray_cast(o, w, reach)
                    if got[0] is not None:
                        hit += (1.0 - got[3] / reach) * d.z
                ao[i] = 1.0 - min(hit / (K * 0.5), 1.0) * 0.8
        # smoothed normals: the mean of the corners that share a place (per part), for the outline's shell
        key = np.round(pos / max(size, 1e-6) * 4000).astype(np.int64)
        key = key[:, 0] * 73856093 ^ key[:, 1] * 19349663 ^ key[:, 2] * 83492791 ^ part.astype(np.int64) * 7919
        order = np.argsort(key, kind="stable")
        ks = key[order]
        start = np.r_[0, np.nonzero(np.diff(ks))[0] + 1]
        sums = np.add.reduceat(nrm[order], start, axis=0)
        counts = np.diff(np.r_[start, len(ks)])
        sn = np.empty_like(nrm)
        sn[order] = np.repeat(sums, counts, axis=0)
        sn /= np.maximum(np.linalg.norm(sn, axis=1, keepdims=True), 1e-9)
        return dict(pos=pos.astype(np.float32), nrm=np.round(nrm * 127).astype(np.int8),
                    snrm=np.round(sn * 127).astype(np.int8), col=np.round(np.clip(col, 0, 1) * 255).astype(np.uint8),
                    ao=np.round(np.clip(ao, 0, 1) * 255).astype(np.uint8), kind=kind, part=part,
                    parts=np.array(self.parts), meta=np.array(json.dumps(self.meta)))

    def save(self, out: str, preview: str = "", ao_reach: float = 0.0, ao_each_part: bool = False) -> None:
        A = self.arrays(ao_reach, ao_each_part)
        os.makedirs(out, exist_ok=True)
        np.savez_compressed(os.path.join(out, self.name + ".npz"), **A)
        print(f"MODEL {self.name}: {len(A['pos']) // 3} triangles, parts {self.parts}, "
              f"box {A['pos'].min(0).round(2).tolist()} .. {A['pos'].max(0).round(2).tolist()}")
        if preview:
            self._render(A, preview)

    def _render(self, A: dict, folder: str) -> None:
        os.makedirs(folder, exist_ok=True)
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        pos = A["pos"].astype(np.float64).copy()
        for name, off in self.rest.items():  # parts are made each round its own joint: stood where they belong
            pos[A["part"] == self.parts.index(name)] += np.array(off)
        n = len(pos)
        me = bpy.data.meshes.new(self.name)
        bl = np.stack([-pos[:, 0], pos[:, 2], pos[:, 1]], axis=1)  # a turn, not a mirror: x left, y forward, z up
        me.from_pydata(bl.tolist(), [], [(i, i + 1, i + 2) for i in range(0, n, 3)])
        shade = (A["col"].astype(np.float64) / 255) * (A["ao"].astype(np.float64) / 255)[:, None]
        nr = A["nrm"].astype(np.float64) / 127
        light = np.array([0.45, 0.75, -0.5])
        light /= np.linalg.norm(light)
        lam = 0.5 + 0.5 * np.clip(nr @ light, 0, 1) + 0.12 * np.clip(nr[:, 1], -1, 1)
        shade = np.clip(shade * lam[:, None], 0, 1)
        glow = A["kind"] % 8 == GLOW
        shade[glow] = np.clip(A["col"][glow] / 255 * 1.3, 0, 1)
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
        sc.render.resolution_x, sc.render.resolution_y = 520, 400
        sc.render.film_transparent = False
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
        for tag, ang in (("a", 35.0), ("b", 215.0)):
            d = Vector((math.sin(math.radians(ang)), -math.cos(math.radians(ang)), 0.45)).normalized()
            cam.location = Vector(mid) + d * (span * 3 + 2)
            cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
            sc.render.filepath = os.path.join(folder, f"{self.name}_{tag}.png")
            bpy.ops.render.render(write_still=True)
