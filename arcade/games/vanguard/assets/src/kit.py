"""A small modelling kit for Vanguard's meshes, for Blender's own Python (bpy, bmesh, numpy).

Everything is given in the GAME's model axes (right, up, forward) in metres; the kit turns that into Blender's
(x, z, y). A model is built from a few kinds of shape (tubes along a path, bevelled boxes, balls), each with a colour,
a gloss, a glow and the joint ("part") it moves with. ``save`` bakes ambient occlusion per vertex by casting rays at
the model itself and writes one .npz the game reads with numpy:

    v     float32 (n, 13)  position 3, normal 3, colour 3, occlusion 1, part 1, gloss 1, glow 1   (three per triangle)
    piv   float32 (parts, 3)  the joints' rest pivots
    team  the colour (r, g, b = -1) marks faces that take the viewer's ally / enemy colour; gloss is then 2 + gloss
"""
import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

TEAM = (-1, -1, -1)


def _v(p):
    return Vector((p[0], p[2], p[1]))  # game (right, up, forward) -> Blender (x, y, z)


def shade(c, k):
    return tuple(min(max(v * k, 0), 255) for v in c)


def mix(a, b, k):
    return tuple(a[i] + (b[i] - a[i]) * k for i in range(3))


class Kit:
    def __init__(self, fine=False):
        self.bm = bmesh.new()
        self.col = self.bm.loops.layers.float_color.new("col")
        self.fpart = self.bm.faces.layers.float.new("part")
        self.fgloss = self.bm.faces.layers.float.new("gloss")
        self.femis = self.bm.faces.layers.float.new("emis")
        self.fsoft = self.bm.faces.layers.float.new("soft")
        self.fmat = self.bm.faces.layers.float.new("mat")
        self.blend = False  # soft: these faces bend with the joint next to them
        self.mat = 0  # the surface kind (see MATS) of what is built next
        self.parents = None  # joint -> parent joint, for the faces that bend
        self.reach = {}  # joint -> how far its bend spreads
        self.joint = 0
        self.fine = fine
        self.fk = 1.5 if fine else 1.0  # how much finer a fine model's shapes are
        self.piv = [(0.0, 0.0, 0.0)]
        self.axis = {}  # joint -> its bone's direction, where the pivots do not say
        self.wide = {}  # joint -> only what lies this near its bone bends with it
        self.hi = False  # the near (high detail) model: hires.py's pieces, folds, a cavity bake
        self.balls = {}  # joint -> how much of the top of its limb follows the parent (shoulders, hips)

    def part(self, j, soft=False, mat=None):
        self.joint, self.blend = j, soft
        if mat is not None:
            self.mat = mat
        return self

    def m(self, mat):
        self.mat = mat
        return self

    # --- shapes -------------------------------------------------------------------------------------------------
    def _faces(self, faces, col, gloss, emis, cols=None):
        team = col == TEAM
        for f, vcols in faces:
            if f is None:
                continue
            f[self.fpart] = self.joint
            f[self.fgloss] = gloss + (2.0 if team else 0.0)
            f[self.femis] = emis if emis else (1.6 if team else 0.0)
            f[self.fsoft] = 1.0 if self.blend else 0.0
            f[self.fmat] = self.mat
            f.smooth = True
            for lp, c in zip(f.loops, vcols):
                c = (255, 255, 255) if team else c
                lp[self.col] = (c[0] / 255, c[1] / 255, c[2] / 255, 1.0)

    def tube(self, pts, radii, col, n=10, gloss=0.25, emis=0.0, side=(1, 0, 0), power=2.0, caps=(True, True),
             cols=None):
        """A skin over rings along the path ``pts``. A radius is r or (across, along-the-other-axis); ``side`` says
        which way 'across' is; ``power`` above 2 squares the section off. ``cols``: one colour per ring."""
        if self.fine:
            n = int(n * (self.fk + 0.1))
        P = [_v(p) for p in pts]
        s0 = _v(side).normalized()
        rings = []
        for i, p in enumerate(P):
            t = (P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]).normalized()
            s = s0 - t * s0.dot(t)
            if s.length < 1e-4:
                s = Vector((1, 0, 0)) if abs(t.x) < 0.9 else Vector((0, 1, 0))
                s = s - t * s.dot(t)
            s.normalize()
            b = t.cross(s)
            r = radii[i]
            a, c = (r, r) if isinstance(r, (int, float)) else r
            ring = []
            for k in range(n):
                q = 2 * math.pi * (k + 0.5) / n
                cx, sx = math.cos(q), math.sin(q)
                e = 2.0 / power
                ring.append(self.bm.verts.new(p + s * (a * math.copysign(abs(cx) ** e, cx))
                                              + b * (c * math.copysign(abs(sx) ** e, sx))))
            rings.append(ring)
        cc = cols or [col] * len(P)
        out = []
        for i in range(len(rings) - 1):
            for k in range(n):
                k2 = (k + 1) % n
                f = self.bm.faces.new((rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]))
                out.append((f, (cc[i], cc[i], cc[i + 1], cc[i + 1])))
        for end, on in ((0, caps[0]), (len(rings) - 1, caps[1])):
            if on:
                ring = rings[end] if end else rings[end][::-1]
                out.append((self.bm.faces.new(ring), [cc[end]] * n))
        self._faces(out, col, gloss, emis)
        return self

    def box(self, c, size, col, bevel=0.02, rot=(0.0, 0.0, 0.0), gloss=0.25, emis=0.0, taper=None):
        """A box (width, height, depth) at ``c`` turned (pitch, roll, yaw) about right / forward / up, its edges
        bevelled. ``taper``: (width, depth) scale of the top face."""
        r = bmesh.ops.create_cube(self.bm, size=1.0)
        vs = r["verts"]
        for v in vs:
            k = (taper if (taper and v.co.z > 0) else (1.0, 1.0))
            v.co = Vector((v.co.x * size[0] * k[0], v.co.y * size[2] * k[1], v.co.z * size[1]))
        faces = list({f for v in vs for f in v.link_faces})
        edges = list({e for v in vs for e in v.link_edges})
        if bevel > 0:
            r = bmesh.ops.bevel(self.bm, geom=edges, offset=min(bevel, min(size) * 0.45), segments=2 if self.fine else 1,
                                affect="EDGES", profile=0.6)
            vs = list({v for f in r["faces"] for v in f.verts} | {v for f in faces if f.is_valid for v in f.verts})
        m = (Matrix.Rotation(rot[2], 4, "Z") @ Matrix.Rotation(-rot[0], 4, "X") @ Matrix.Rotation(rot[1], 4, "Y"))
        o = _v(c)
        for v in vs:
            v.co = m @ v.co + o
        fs = list({f for v in vs for f in v.link_faces})
        self._faces([(f, [col] * len(f.loops)) for f in fs], col, gloss, emis)
        return self

    def ball(self, c, r, col, gloss=0.3, emis=0.0, seg=10, rings=7, cut=None):
        """A ball of radius r or (right, up, forward). ``cut``: keep only what is above this height (a dome)."""
        if self.fine:
            seg, rings = int(seg * self.fk), int(rings * self.fk)
        out = bmesh.ops.create_uvsphere(self.bm, u_segments=seg, v_segments=rings, radius=1.0)
        vs = out["verts"]
        r3 = (r, r, r) if isinstance(r, (int, float)) else r
        o = _v(c)
        for v in vs:
            if cut is not None and v.co.z < cut:  # a flat underside
                v.co.z = cut
            v.co = Vector((v.co.x * r3[0], v.co.y * r3[2], v.co.z * r3[1])) + o
        fs = list({f for v in vs for f in v.link_faces})
        self._faces([(f, [col] * len(f.loops)) for f in fs], col, gloss, emis)
        return self

    def rod(self, a, b, r, col, n=6, gloss=0.3, emis=0.0, r2=None):
        """A straight bar from a to b."""
        return self.tube([a, b], [r, r if r2 is None else r2], col, n=n, gloss=gloss, emis=emis)

    # --- smooth forms: skins, blobs and the plates that lie on them ------------------------------------------------
    def _quad(self, vs, out_dir, col, gloss, emis):
        """One face through ``vs`` (bmesh verts), turned to face ``out_dir``; None when it cannot be made."""
        try:
            f = self.bm.faces.new(vs)
        except ValueError:
            return None
        f.normal_update()
        if f.normal.dot(out_dir) < 0.0:
            f.normal_flip()
        return (f, [col] * len(vs))

    def skin(self, rings, col, n=16, sub=3, gloss=0.25, emis=0.0, colf=None, caps=(True, True), front=(0, 0, 1),
             right=(1, 0, 0), split=None, emit=True, bump=None):
        """A smooth skin through ``rings`` = (x, y, z, half width, front depth, back depth[, power]), each ring
        ``sub`` times resampled on a Catmull-Rom curve. ``colf(u, a)`` gives a face its colour (u 0-1 along, a the
        angle in degrees: 0 front, 90 the model's right); ``split`` = [(u, joint), ...] gives the faces below each u
        to that joint; ``bump(u, a)`` pushes the skin out along its normal (metres: folds, creases). Returns the Surf,
        which plates can be laid on (they follow the bumps)."""
        R = [tuple(r) + ((2.0,) if len(r) < 7 else ()) for r in rings]
        fine = []
        m = len(R)
        for i in range(m - 1):
            p0, p1, p2, p3 = R[max(i - 1, 0)], R[i], R[i + 1], R[min(i + 2, m - 1)]
            for q in range(sub):
                t = q / sub
                fine.append(tuple(0.5 * ((2 * p1[c]) + (-p0[c] + p2[c]) * t + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c])
                                         * t * t + (-p0[c] + 3 * p1[c] - 3 * p2[c] + p3[c]) * t ** 3)
                                  for c in range(7)))
        fine.append(R[-1])
        S = Surf(fine, front, right, bump)
        if not emit:
            return S
        nr = len(fine)
        grid = []
        for i in range(nr):
            u = i / (nr - 1)
            grid.append([self.bm.verts.new(_v(S.at(u, 360.0 * k / n))) for k in range(n)])
        out = []
        base = self.joint
        for i in range(nr - 1):
            u = (i + 0.5) / (nr - 1)
            j = base
            for lim, jj in (split or ()):
                if u < lim:
                    j = jj
                    break
            c0 = _v(S.centre(u))
            for k in range(n):
                k2 = (k + 1) % n
                a = 360.0 * (k + 0.5) / n
                vs = (grid[i][k], grid[i][k2], grid[i + 1][k2], grid[i + 1][k])
                mid = (vs[0].co + vs[1].co + vs[2].co + vs[3].co) / 4
                cc = colf(u, a) if colf else col
                g, e = gloss, emis
                if isinstance(cc, dict):  # a face with its own finish
                    g, e, cc = cc.get("gloss", gloss), cc.get("emis", emis), cc["col"]
                fc = self._quad(vs, mid - c0, cc, g, e)
                if fc:
                    self.joint = j
                    self._faces([fc], cc, g, e)
        self.joint = base
        for end, on in ((0, caps[0]), (nr - 1, caps[1])):
            if on:
                u = float(end > 0)
                d = _v(S.centre(u)) - _v(S.centre(abs(u - 0.05)))
                j = base
                for lim, jj in (split or ()):
                    if u < lim:
                        j = jj
                        break
                cc = colf(u, 0.0) if colf else col
                if isinstance(cc, dict):
                    cc = cc["col"]
                fc = self._quad(grid[end], d, cc, gloss, emis)
                if fc:
                    self.joint = j
                    self._faces([fc], cc, gloss, emis)
        self.joint = base
        return S

    def blob(self, c, size, col, p=2.0, k=6, rot=(0.0, 0.0, 0.0), deform=None, colf=None, gloss=0.3, emis=0.0,
             emit=True, frame=None):
        """A rounded form: an ellipsoid at p = 2, a soft-cornered box as p grows, its faces a tidy cube grid.
        ``size`` are the half sizes (right, up, forward); ``deform(x, y, z)`` reshapes the unit form (-1..1 each way)
        before it is sized; ``colf(x, y, z)`` colours a face by where it sits on the unit form; ``frame``: the form's own
        right, up and forward axes (game axes) instead of ``rot``."""
        B = Blob(c, size, p, rot, deform, frame)
        if not emit:
            return B
        if self.fine:
            k = int(k * self.fk)
        cache = {}

        def vert(key, d):
            v = cache.get(key)
            if v is None:
                v = cache[key] = self.bm.verts.new(_v(B.along(d)))
            return v

        o = _v(c)
        for axis in range(3):
            for sgn in (-1, 1):
                for i in range(k):
                    for j in range(k):
                        vs, mid = [], [0.0, 0.0, 0.0]
                        for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1)):
                            a, b = -1 + 2 * (i + di) / k, -1 + 2 * (j + dj) / k
                            d = [0.0, 0.0, 0.0]
                            d[axis], d[(axis + 1) % 3], d[(axis + 2) % 3] = sgn, a, b
                            key = tuple(round(x * k) for x in d)
                            vs.append(vert(key, d))
                            for q in range(3):
                                mid[q] += d[q] / 4
                        if len({id(v) for v in vs}) < 3:
                            continue
                        vs = list(dict.fromkeys(vs))
                        ctr = sum((v.co for v in vs), Vector()) / len(vs)
                        cc = colf(*mid) if colf else col
                        g, e = gloss, emis
                        if isinstance(cc, dict):
                            g, e, cc = cc.get("gloss", gloss), cc.get("emis", emis), cc["col"]
                        fc = self._quad(vs, ctr - o, cc, g, e)
                        if fc:
                            self._faces([fc], cc, g, e)
        return B

    def plate(self, S, u0, u1, a0, a1, col, lift=0.004, thick=0.014, res=(5, 7), corner=5.0, trim=None,
              trim_emis=0.0, shape=None, gloss=0.4, emis=0.0, edge=0.4, solid=False, trim_gloss=None):
        """A plate with thickness lying on the surface ``S`` (a skin's or a blob's) between u0-u1 and the angles
        a0-a1, its corners rounded and its rim chamfered. ``shape(s, t)`` (both -1..1) reshapes the outline;
        ``trim``: the rim's own colour; ``solid``: closed underneath as well (cloth that hangs free). On the near model
        a big painted or metal plate is laid as two halves with a seam between them (a panel line)."""
        if (self.hi and shape is None and not solid and self.mat in (0, 3) and 100.0 <= a1 - a0 <= 200.0
                and u1 - u0 > 0.05):
            m, g = (a0 + a1) / 2, 1.1
            kw = dict(lift=lift, thick=thick, res=(res[0], max(res[1] // 2 + 1, 3)), corner=corner, trim=trim,
                      trim_emis=trim_emis, gloss=gloss, emis=emis, edge=edge, trim_gloss=trim_gloss)
            self.plate(S, u0, u1, a0, m - g, col, **kw)
            return self.plate(S, u0, u1, m + g, a1, col, **kw)
        nu, na = res
        if self.fine:
            nu, na = nu + round((self.fk - 1.0) * 4), na + round((self.fk - 1.0) * 4)
        top, low = [], []
        for i in range(nu + 1):
            rt, rl = [], []
            for j in range(na + 1):
                s, t = -1 + 2 * i / nu, -1 + 2 * j / na
                mx = max(abs(s), abs(t))
                if mx > 1e-9 and corner:
                    q = (abs(s) ** corner + abs(t) ** corner) ** (1.0 / corner)
                    s, t = s * mx / q, t * mx / q
                if shape:
                    s, t = shape(s, t)
                u, a = u0 + (u1 - u0) * (s + 1) / 2, a0 + (a1 - a0) * (t + 1) / 2
                P, N = S.at(u, a), S.nrm(u, a)
                e = min(i, nu - i, j, na - j)
                rt.append(self.bm.verts.new(_v(P + N * (lift + thick * (edge if e == 0 else 1.0)))))
                if solid or e == 0:
                    rl.append(self.bm.verts.new(_v(P + N * (lift - (thick * 0.2 if solid else 0.008)))))
                else:
                    rl.append(None)
            top.append(rt)
            low.append(rl)
        mid_u, mid_a = (u0 + u1) / 2, (a0 + a1) / 2
        Nc = _v(S.nrm(mid_u, mid_a))
        tg = gloss if trim_gloss is None else trim_gloss
        for i in range(nu):
            for j in range(na):
                rim = trim is not None and min(i, nu - 1 - i, j, na - 1 - j) == 0
                cc, g, e = (trim, tg, trim_emis) if rim else (col, gloss, emis)
                u, a = u0 + (u1 - u0) * (i + 0.5) / nu, a0 + (a1 - a0) * (j + 0.5) / na
                fc = self._quad((top[i][j], top[i + 1][j], top[i + 1][j + 1], top[i][j + 1]), _v(S.nrm(u, a)), cc, g, e)
                if fc:
                    self._faces([fc], cc, g, e)
                if solid:
                    fc = self._quad((low[i][j], low[i + 1][j], low[i + 1][j + 1], low[i][j + 1]), -_v(S.nrm(u, a)),
                                    col, gloss, 0.0)
                    if fc:
                        self._faces([fc], col, gloss, 0.0)
        cc, g, e = (trim, tg, trim_emis) if trim is not None else (col, gloss, emis)
        edge_runs = [[(0, j) for j in range(na + 1)], [(nu, j) for j in range(na + 1)],
                     [(i, 0) for i in range(nu + 1)], [(i, na) for i in range(nu + 1)]]
        ctr = sum((v.co for r in top for v in r), Vector()) / ((nu + 1) * (na + 1))
        for run in edge_runs:
            for (i0, j0), (i1, j1) in zip(run, run[1:]):
                vs = (top[i0][j0], top[i1][j1], low[i1][j1], low[i0][j0])
                m = (vs[0].co + vs[1].co) / 2
                fc = self._quad(vs, m - ctr, cc, g, 0.0)
                if fc:
                    self._faces([fc], cc, g, 0.0)
        return self

    # --- out ----------------------------------------------------------------------------------------------------
    def mesh(self, name):
        bm = self.bm
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        bm.normal_update()
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        me.set_sharp_from_angle(angle=math.radians(50))
        me.update()
        return me

    def arrays(self, me, ao_reach=0.45, ao_strength=0.6, floor=None):
        nt = len(me.polygons)
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        li = np.empty(nt * 3, np.int32)
        me.polygons.foreach_get("vertices", li)
        cn = np.empty(nt * 9, np.float32)
        me.corner_normals.foreach_get("vector", cn)
        cn = cn.reshape(-1, 3)
        col = np.empty(nt * 12, np.float32)
        me.attributes["col"].data.foreach_get("color", col)
        col = col.reshape(-1, 4)[:, :3]
        per = {}
        for k in ("part", "gloss", "emis", "soft", "mat"):
            a = np.empty(nt, np.float32)
            me.attributes[k].data.foreach_get("value", a)
            per[k] = np.repeat(a, 3)
        # ambient occlusion: rays from every vertex at the model itself
        bm = bmesh.new()
        bm.from_mesh(me)
        tree = BVHTree.FromBMesh(bm)
        vn = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("normal", vn)
        vn = vn.reshape(-1, 3)
        rnd = random.Random(7)
        dirs = []
        while len(dirs) < 28:
            d = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1)))
            if 0.05 < d.length < 1.0:
                dirs.append(d.normalized())
        ao = np.ones(len(me.vertices), np.float32)
        for i in range(len(me.vertices)):
            n = Vector(vn[i])
            p = Vector(co[i]) + n * 0.012
            hit = tot = 0.0
            for d in dirs:
                w = d.dot(n)
                if w <= 0.05:
                    d, w = -d, -w
                    if w <= 0.05:
                        continue
                tot += w
                h = tree.ray_cast(p, d, ao_reach)
                if h[0] is not None:
                    hit += w * (1.0 - h[3] / ao_reach) ** 0.5
                elif floor is not None and d.z < -0.05 and (p.z - floor) / -d.z < ao_reach:
                    hit += w * 0.6
            ao[i] = 1.0 - ao_strength * hit / max(tot, 1e-6)
            if self.hi:  # the near model: a short reach as well, so creases, seams and the gaps between fingers darken
                hit = 0.0
                for d in dirs:
                    w = d.dot(n)
                    if w <= 0.05:
                        d, w = -d, -w
                        if w <= 0.05:
                            continue
                    h = tree.ray_cast(p, d, 0.05)
                    if h[0] is not None:
                        hit += w * (1.0 - h[3] / 0.05)
                ao[i] *= 1.0 - 0.5 * hit / max(tot, 1e-6)
        bm.free()
        pos = co[li]
        v = np.empty((nt * 3, 13), np.float32)
        v[:, 0], v[:, 1], v[:, 2] = pos[:, 0], pos[:, 2], pos[:, 1]  # back to (right, up, forward)
        v[:, 3], v[:, 4], v[:, 5] = cn[:, 0], cn[:, 2], cn[:, 1]
        v[:, 6:9] = col
        v[:, 9] = ao[li]
        v[:, 10], v[:, 11], v[:, 12] = self._bend(v[:, 0:3], per["part"], per["soft"]), per["gloss"], per["emis"]
        v[:, 12] += 16.0 * per["mat"]  # the surface kind rides on the glow (which stays below 16)
        return v

    def _bend(self, pos, part, soft):
        """The part number with the neighbour joint and its weight packed in: j0 + 32 * j1 + 1024 * (weight of j1,
        0-255). A soft vertex near its joint's pivot leans on the parent; near a child's pivot, on the child."""
        out = part.astype(np.float64).copy()
        if self.parents is None:
            return out.astype(np.float32)
        piv = np.array(self.piv, np.float64)
        par = self.parents
        kids = {}
        for j, p in enumerate(par):
            kids.setdefault(p, []).append(j)
        def axis(j):
            ks = [k for k in kids.get(j, []) if k in self.reach]
            a = piv[ks[0]] - piv[j] if len(ks) == 1 else (piv[j] - piv[par[j]] if par[j] >= 0 else np.array((0, 1.0, 0)))
            if j in self.axis:
                a = np.array(self.axis[j], np.float64)
            return a / max(np.linalg.norm(a), 1e-9)
        for i in range(len(out)):
            if soft[i] < 0.5:
                continue
            j = int(part[i])
            best = None
            if j in self.reach and par[j] >= 0:  # towards the parent
                r = self.reach[j]
                d = float(np.dot(pos[i] - piv[j], axis(j)))
                if d < r:
                    t = min(max((d + r) / (2 * r), 0.0), 1.0)
                    best = (par[j], 1.0 - t * t * (3 - 2 * t))
            for k in kids.get(j, []):  # towards a child
                if k not in self.reach:
                    continue
                r = self.reach[k]
                rel = pos[i] - piv[k]
                ax = axis(k)
                d = float(np.dot(rel, ax))
                side = float(np.linalg.norm(rel - ax * d))
                if d > -r and side < self.wide.get(k, 9.0):
                    t = min(max((d + r) / (2 * r), 0.0), 1.0)
                    w = t * t * (3 - 2 * t)
                    if best is None or w > best[1]:
                        best = (k, w)
            if best and best[1] > 0.002:
                out[i] = j + 32 * best[0] + 1024 * round(best[1] * 255)
            elif j in self.balls:  # a shoulder or a hip: the top of the limb leans on the body it hangs from
                up = float(pos[i][1] - piv[j][1])
                k = min(max((up + 0.03) / 0.1, 0.0), 1.0)
                if k > 0.01:
                    out[i] = j + 32 * par[j] + 1024 * round(k * k * (3 - 2 * k) * self.balls[j] * 255)
        return out.astype(np.float32)

    def save(self, path, name, piv=None, extra=None, floor=None, ao_reach=0.45):
        me = self.mesh(name)
        v = self.arrays(me, floor=floor, ao_reach=ao_reach)
        np.savez_compressed(path, v=v, piv=np.array(piv or self.piv, np.float32), **(extra or {}))
        # paint the occlusion into the colours so the turntable picture shows what the game will
        ca = me.attributes["col"]
        c = np.empty(len(ca.data) * 4, np.float32)
        ca.data.foreach_get("color", c)
        c = c.reshape(-1, 4)
        team = v[:, 11] >= 2.0
        c[team, :3] = (0.25, 0.7, 1.0)
        c[:, :3] *= v[:, 9:10]
        c[:, :3] += (v[:, 12:13] % 16.0) * c[:, :3] * 0.5
        ca.data.foreach_set("color", c.reshape(-1))
        me.attributes.active_color = ca
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        print(f"  {name}: {len(v) // 3} triangles")
        return ob


class Surf:
    """A skin as something to ask: where is the point at u (0-1 along) and angle a (degrees, 0 front, 90 right)."""

    def __init__(self, rings, front=(0, 0, 1), right=(1, 0, 0), bump=None):
        self.R = rings
        self.bump = bump
        self.fr = []
        fv, rv = Vector(front), Vector(right)
        n = len(rings)
        for i in range(n):
            a, b = Vector(rings[max(i - 1, 0)][:3]), Vector(rings[min(i + 1, n - 1)][:3])
            t = (b - a).normalized() if (b - a).length > 1e-9 else Vector((0, 1, 0))
            f = fv - t * fv.dot(t)
            f = f.normalized() if f.length > 1e-6 else rv.cross(t).normalized()
            s = rv - t * rv.dot(t) - f * rv.dot(f)
            s = s.normalized() if s.length > 1e-6 else f.cross(t).normalized()
            self.fr.append((f, s))

    def _mix(self, u):
        x = min(max(u, 0.0), 1.0) * (len(self.R) - 1)
        i = min(int(x), len(self.R) - 2)
        k = x - i
        r = [self.R[i][c] + (self.R[i + 1][c] - self.R[i][c]) * k for c in range(7)]
        f = (self.fr[i][0].lerp(self.fr[i + 1][0], k)).normalized()
        s = (self.fr[i][1].lerp(self.fr[i + 1][1], k)).normalized()
        return r, f, s

    def centre(self, u):
        return Vector(self._mix(u)[0][:3])

    def at0(self, u, a):
        r, f, s = self._mix(u)
        q = math.radians(a)
        ca, sa = math.cos(q), math.sin(q)
        e = 2.0 / r[6]
        d = r[4] if ca >= 0 else r[5]
        return Vector(r[:3]) + f * (d * math.copysign(abs(ca) ** e, ca)) + s * (r[3] * math.copysign(abs(sa) ** e, sa))

    def at(self, u, a):
        if self.bump is None:
            return self.at0(u, a)
        return self.at0(u, a) + self.nrm(u, a, self.at0) * self.bump(u, a)

    def nrm(self, u, a, at=None):
        at = at or self.at
        du = 0.5 / (len(self.R) - 1)
        p = at(u, a)
        tu = at(min(u + du, 1.0), a) - at(max(u - du, 0.0), a)
        ta = at(u, a + 4.0) - at(u, a - 4.0)
        n = tu.cross(ta)
        if n.length < 1e-12:
            n = p - self.centre(u)
        n.normalize()
        return n if n.dot(p - self.centre(u)) >= 0 else -n

    def uy(self, y):
        """The u at which the skin's middle line passes height y (for skins that run up or down)."""
        ys = [r[1] for r in self.R]
        for i in range(len(ys) - 1):
            lo, hi = ys[i], ys[i + 1]
            if (lo - y) * (hi - y) <= 0 and lo != hi:
                return (i + (y - lo) / (hi - lo)) / (len(ys) - 1)
        return 0.0 if abs(ys[0] - y) < abs(ys[-1] - y) else 1.0


class Blob:
    """A rounded form as something to ask: u 0-1 is bottom to top, a the angle round it (0 front, 90 right)."""

    def __init__(self, c, size, p, rot, deform, frame=None):
        self.c, self.size, self.p, self.deform = Vector(c), size, p, deform
        cp, sp, cq, sq, cy, sy = math.cos(rot[0]), math.sin(rot[0]), math.cos(rot[1]), math.sin(rot[1]), \
            math.cos(rot[2]), math.sin(rot[2])
        rx = Matrix(((1, 0, 0), (0, cp, -sp), (0, sp, cp)))
        rz = Matrix(((cq, -sq, 0), (sq, cq, 0), (0, 0, 1)))
        ry = Matrix(((cy, 0, sy), (0, 1, 0), (-sy, 0, cy)))
        self.m = ry @ rx @ rz
        if frame is not None:  # columns: the form's right, up and forward
            ax, ay, az = (Vector(v).normalized() for v in frame)
            self.m = Matrix(((ax.x, ay.x, az.x), (ax.y, ay.y, az.y), (ax.z, ay.z, az.z)))

    def along(self, d):
        p = self.p
        r = (abs(d[0]) ** p + abs(d[1]) ** p + abs(d[2]) ** p) ** (-1.0 / p)
        x, y, z = d[0] * r, d[1] * r, d[2] * r
        if self.deform:
            x, y, z = self.deform(x, y, z)
        return self.c + self.m @ Vector((x * self.size[0], y * self.size[1], z * self.size[2]))

    def _dir(self, u, a):
        e, q = math.radians(-90 + 180 * min(max(u, 0.0), 1.0)), math.radians(a)
        return (math.sin(q) * math.cos(e), math.sin(e), math.cos(q) * math.cos(e))

    def at(self, u, a):
        return self.along(self._dir(u, a))

    def centre(self, u):
        return self.c

    def nrm(self, u, a):
        p = self.at(u, a)
        tu = self.at(min(u + 0.02, 0.999), a) - self.at(max(u - 0.02, 0.001), a)
        ta = self.at(u, a + 4.0) - self.at(u, a - 4.0)
        n = tu.cross(ta)
        if n.length < 1e-12:
            n = p - self.c
        n.normalize()
        return n if n.dot(p - self.c) >= 0 else -n


def turntable(objs, path, height=2.2, per_row=4, res=440, aspect=1.0):
    """One picture of the models side by side, each seen from the front-left and from the back-right."""
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light = "STUDIO"
    sh.color_type = "VERTEX"
    sh.show_cavity = True
    sh.show_shadows = False
    sc.display.render_aa = "8"
    world = bpy.data.worlds.new("w")
    sc.world = world
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "Standard"
    all_obs = []
    cols = per_row * 2
    rows = (len(objs) * 2 + cols - 1) // cols
    step = height * aspect
    for i, ob in enumerate(objs):
        for k in (0, 1):
            o = ob if k == 0 else bpy.data.objects.new(ob.name + "_b", ob.data)
            if k:
                sc.collection.objects.link(o)
            slot = i * 2 + k
            o.location = ((slot % cols) * step, 0.0, -(slot // cols) * height * 1.12)
            o.rotation_euler = (0.0, 0.0, math.radians(215 if k == 0 else 35))
            all_obs.append(o)
    cam_d = bpy.data.cameras.new("cam")
    cam_d.type = "ORTHO"
    w, h = cols * step, rows * height * 1.12
    cam_d.ortho_scale = max(w, h)
    cam = bpy.data.objects.new("cam", cam_d)
    sc.collection.objects.link(cam)
    cam.location = (w / 2 - step / 2, -30.0, height * 0.5 - (rows - 1) * height * 1.12 / 2)
    cam.rotation_euler = (math.radians(90), 0.0, 0.0)
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = int(cols * res * aspect / 1.12), rows * res
    sc.render.filepath = path
    sc.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    for o in all_obs:
        bpy.data.objects.remove(o)
    bpy.data.objects.remove(cam)
