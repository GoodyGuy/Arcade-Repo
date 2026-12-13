"""EUCHRE's places to play (original designs): each is rendered by Cycles in Blender 5.3 without its window into

* a panorama of everything far away (rooms/<id>.jpg, equirectangular, seen from above the table's centre at 1.2 m;
  the game lays its lower half on the ground, so the ground near the table stays where it is as you look round),
* the near things (rooms/<id>.npz: low-to-mid poly meshes) with all their light baked into one texture
  (rooms/<id>_bake.jpg): the game draws them without lighting them again, only the table's and the players' shadows,
* the light the game gives the table, the cards and the players there is not made here: it is written by hand in
  rooms.py.

Nothing is downloaded: every shape and surface is made here from Blender's own procedural textures and numbers.

    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup --python places.py -- <assets>
        [ids...] [--quick]

The game's axes: x right, y up, z toward the first seat; Blender's: x right, y forward, z up (``G`` converts)."""

import json
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
QUICK = "--quick" in ARGV
ARGV = [a for a in ARGV if not a.startswith("--")]
ASSETS = os.path.abspath(ARGV[0]) if ARGV else os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ASSETS, "rooms")
EYE = 1.2  # the panorama's eye: above the table's centre
PANO = (1024, 512) if QUICK else (4096, 2048)
BAKE = 1024 if QUICK else 2048

# kinds in the mesh files (gfx.py's place shader)
SOLID, SWAY = 0, 1


def G(x: float, y: float, z: float) -> tuple:
    """A point in the game's axes, in Blender's."""
    return (x, -z, y)


# --- noise ----------------------------------------------------------------------------------------------------------------

_P = np.random.default_rng(7).permutation(256)
_PP = np.concatenate([_P, _P])


def _fade(t):  # noqa: ANN001, ANN202
    return t * t * t * (t * (t * 6 - 15) + 10)


def vnoise2(x, y):  # noqa: ANN001, ANN201
    """Value noise in -1..1 (numpy arrays)."""
    xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
    xf, yf = x - xi, y - yi
    xi &= 255
    yi &= 255
    h = lambda a, b: _PP[_PP[a] + b] / 127.5 - 1.0  # noqa: E731
    u, v = _fade(xf), _fade(yf)
    a = h(xi, yi) * (1 - u) + h(xi + 1, yi) * u
    b = h(xi, yi + 1) * (1 - u) + h(xi + 1, yi + 1) * u
    return a * (1 - v) + b * v


def fbm2(x, y, octaves: int = 5, lac: float = 2.03, gain: float = 0.5):  # noqa: ANN001, ANN201
    s, a, f = 0.0, 1.0, 1.0
    for i in range(octaves):
        s = s + vnoise2(x * f + i * 17.3, y * f - i * 9.1) * a
        a *= gain
        f *= lac
    return s


def vnoise3(p):  # noqa: ANN001, ANN201
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    xi, yi, zi = (np.floor(c).astype(int) for c in (x, y, z))
    xf, yf, zf = x - xi, y - yi, z - zi
    xi, yi, zi = xi & 255, yi & 255, zi & 255
    h = lambda a, b, c: _PP[_PP[_PP[a] + b] + c] / 127.5 - 1.0  # noqa: E731
    u, v, w = _fade(xf), _fade(yf), _fade(zf)
    out = 0.0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                wt = (u if dx else 1 - u) * (v if dy else 1 - v) * (w if dz else 1 - w)
                out = out + h(xi + dx, yi + dy, zi + dz) * wt
    return out


def fbm3(p, octaves: int = 4):  # noqa: ANN001, ANN201
    s, a, f = 0.0, 1.0, 1.0
    for i in range(octaves):
        s = s + vnoise3(p * f + i * 7.7) * a
        a *= 0.5
        f *= 2.0
    return s


# --- the scene ------------------------------------------------------------------------------------------------------------

def reset(exposure: float = 0.0, look: str = "None") -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            for d in prefs.devices:
                d.use = d.type == kind
            sc.cycles.device = "GPU"
            break
        except Exception:  # noqa: BLE001 - no such device here: the next, else the processor
            continue
    sc.cycles.use_denoising = True
    try:
        sc.cycles.denoiser = "OPTIX"
    except TypeError:
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.max_bounces = 6
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = look if look == "None" else "AgX - " + look
    except TypeError:
        pass
    sc.view_settings.exposure = exposure
    sc.render.image_settings.color_management = "FOLLOW_SCENE"
    world = bpy.data.worlds.new("world")
    sc.world = world
    return sc


def node_mat(name: str):  # noqa: ANN201
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    return m, nt, out


def principled(nt, out, base=(0.5, 0.5, 0.5), rough: float = 0.8, metal: float = 0.0):  # noqa: ANN001, ANN201
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (*base, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    nt.links.new(b.outputs[0], out.inputs["Surface"])
    return b


def tex_noise(nt, scale: float, detail: float = 6.0, rough: float = 0.55, coord=None):  # noqa: ANN001, ANN201
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    if coord is not None:
        nt.links.new(coord, n.inputs["Vector"])
    return n


def ramp(nt, src, stops: list):  # noqa: ANN001, ANN201
    """A colour ramp: stops are (position, (r, g, b))."""
    r = nt.nodes.new("ShaderNodeValToRGB")
    el = r.color_ramp.elements
    while len(el) > len(stops):
        el.remove(el[-1])
    while len(el) < len(stops):
        el.new(0.5)
    for e, (pos, col) in zip(el, stops):
        e.position = pos
        e.color = (*col, 1.0)
    nt.links.new(src, r.inputs[0])
    return r


def bump(nt, src, bsdf, strength: float, distance: float = 0.1):  # noqa: ANN001, ANN201
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = distance
    nt.links.new(src, b.inputs["Height"])
    nt.links.new(b.outputs[0], bsdf.inputs["Normal"])
    return b


def coord(nt, kind: str = "Object"):  # noqa: ANN001, ANN201
    return nt.nodes.new("ShaderNodeTexCoord").outputs[kind]


def mat_simple(name: str, base, rough: float = 0.7, metal: float = 0.0, noise: float = 0.0,
               nscale: float = 8.0, bumpk: float = 0.0, emit=None, emit_k: float = 0.0):  # noqa: ANN001
    """A plain surface: its colour varied a little by noise, a little bump, maybe a glow."""
    m, nt, out = node_mat(name)
    b = principled(nt, out, base, rough, metal)
    if noise > 0.0 or bumpk > 0.0:
        n = tex_noise(nt, nscale, coord=coord(nt))
        if noise > 0.0:
            lo = tuple(max(c * (1 - noise), 0.0) for c in base)
            hi = tuple(min(c * (1 + noise), 1.0) for c in base)
            r = ramp(nt, n.outputs["Fac"], [(0.3, lo), (0.7, hi)])
            nt.links.new(r.outputs[0], b.inputs["Base Color"])
        if bumpk > 0.0:
            bump(nt, n.outputs["Fac"], b, bumpk, 0.02)
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1.0)
        b.inputs["Emission Strength"].default_value = emit_k
    return m


def mesh_obj(name: str, bm, mat=None, smooth: bool = False, coll=None):  # noqa: ANN001, ANN201
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    o = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(o)
    if mat is not None:
        me.materials.append(mat)
    return o


def from_arrays(name: str, verts, faces, mat=None, smooth: bool = True, coll=None):  # noqa: ANN001, ANN201
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.update()
    if smooth:
        me.shade_smooth()
    o = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(o)
    if mat is not None:
        me.materials.append(mat)
    return o


def disc_terrain(name: str, r_max: float, height, mat, rings: int = 160, seg: int = 256, r0: float = 0.0,
                 coll=None):  # noqa: ANN001, ANN201
    """Ground round the table: rings from r0 out to r_max, closer together near the middle; height(x, y) in metres
    (Blender's axes; numpy arrays)."""
    t = np.linspace(0.0, 1.0, rings + 1)
    rs = r0 + (r_max - r0) * (np.expm1(t * 4.0) / np.expm1(4.0))
    if r0 == 0.0:
        rs[0] = 0.0
    a = np.linspace(0.0, 2 * math.pi, seg, endpoint=False)
    R, A = np.meshgrid(rs, a, indexing="ij")
    X, Y = R * np.cos(A), R * np.sin(A)
    Z = height(X, Y)
    verts = np.stack([X, Y, Z], -1).reshape(-1, 3)
    faces = []
    for i in range(rings):
        for j in range(seg):
            j2 = (j + 1) % seg
            faces.append((i * seg + j, (i + 1) * seg + j, (i + 1) * seg + j2, i * seg + j2))
    return from_arrays(name, verts, faces, mat, True, coll)


def rock_mesh(name: str, seed: int, size: float = 1.0, squash: float = 0.6, rough: float = 0.35, sub: int = 3,
              mat=None, coll=None):  # noqa: ANN001, ANN201
    """A rock: an icosphere pushed about by noise, flattened a little, its bottom cut flat."""
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1.0)
    rng = np.random.default_rng(seed)
    off = rng.uniform(-50, 50, 3)
    P = np.array([v.co[:] for v in bm.verts])
    d = 1.0 + fbm3(P * 1.3 + off, 4) * rough + np.abs(fbm3(P * 3.1 - off, 3)) * rough * 0.4
    P = P * d[:, None]
    P[:, 2] *= squash
    P[:, 2] = np.maximum(P[:, 2], -0.25)
    for v, p in zip(bm.verts, P):
        v.co = Vector(p * size)
    return mesh_obj(name, bm, mat, smooth=True, coll=coll)


def instance(src, at, rot=(0.0, 0.0, 0.0), scale=1.0, coll=None):  # noqa: ANN001, ANN201
    o = bpy.data.objects.new(src.name + "_i", src.data)
    o.location = at
    o.rotation_euler = rot
    o.scale = (scale, scale, scale) if isinstance(scale, (int, float)) else scale
    (coll or bpy.context.scene.collection).objects.link(o)
    return o


def collection(name: str):  # noqa: ANN201
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def sun(direction_game, strength: float, colour=(1.0, 1.0, 1.0), angle_deg: float = 0.53):  # noqa: ANN001, ANN201
    """A sun shining along ``direction_game`` (toward the ground, game axes)."""
    d = Vector(G(*direction_game)).normalized()
    ld = bpy.data.lights.new("sun", "SUN")
    ld.energy = strength
    ld.color = colour
    ld.angle = math.radians(angle_deg)
    o = bpy.data.objects.new("sun", ld)
    bpy.context.scene.collection.objects.link(o)
    o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return o


def point(at_game, watts: float, colour=(1.0, 0.8, 0.6), radius: float = 0.05):  # noqa: ANN001, ANN201
    ld = bpy.data.lights.new("pt", "POINT")
    ld.energy = watts
    ld.color = colour
    ld.shadow_soft_size = radius
    o = bpy.data.objects.new("pt", ld)
    o.location = G(*at_game)
    bpy.context.scene.collection.objects.link(o)
    return o


def fog_box(R: float, H: float, density: float, colour, absorb=None, aniso: float = 0.3, depth: float = 8.0):  # noqa: ANN001, ANN201
    """Water or haze in a cylinder round the table (a world volume would swallow the sky and the sun whole)."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=R, radius2=R, depth=H + depth)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0.0, 0.0, (H - depth) / 2))
    m, nt, out = node_mat("fog")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (*colour, 1.0)
    vol.inputs["Density"].default_value = density
    vol.inputs["Anisotropy"].default_value = aniso
    if absorb is not None:
        vol.inputs["Absorption Color"].default_value = (*absorb, 1.0)
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    for k in [n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"]:
        nt.nodes.remove(k)
    o = mesh_obj("fog", bm, m)
    bpy.context.scene.cycles.volume_step_rate = 4.0
    bpy.context.scene.cycles.volume_max_steps = 256
    return o


def world_nodes(sc):  # noqa: ANN001, ANN201
    w = sc.world
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    return nt, out


def stars(nt, density: float = 0.035, scale: float = 220.0, k: float = 6.0):  # noqa: ANN001, ANN201
    """A star field (an emission strength) from the direction one looks in."""
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = scale
    nt.links.new(tc.outputs["Generated"], vor.inputs["Vector"])
    # small dots where the cell's point is near, of random brightness
    lt = nt.nodes.new("ShaderNodeMath")
    lt.operation = "LESS_THAN"
    lt.inputs[1].default_value = density
    nt.links.new(vor.outputs["Distance"], lt.inputs[0])
    keep = nt.nodes.new("ShaderNodeMath")
    keep.operation = "GREATER_THAN"
    keep.inputs[1].default_value = 0.55
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(vor.outputs["Color"], sep.inputs[0])
    nt.links.new(sep.outputs[0], keep.inputs[0])
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = 6.0
    nt.links.new(sep.outputs[1], pw.inputs[0])
    m1 = nt.nodes.new("ShaderNodeMath")
    m1.operation = "MULTIPLY"
    nt.links.new(lt.outputs[0], m1.inputs[0])
    nt.links.new(keep.outputs[0], m1.inputs[1])
    m2 = nt.nodes.new("ShaderNodeMath")
    m2.operation = "MULTIPLY"
    nt.links.new(m1.outputs[0], m2.inputs[0])
    nt.links.new(pw.outputs[0], m2.inputs[1])
    m3 = nt.nodes.new("ShaderNodeMath")
    m3.operation = "MULTIPLY_ADD"
    m3.inputs[1].default_value = k
    m3.inputs[2].default_value = 0.0
    nt.links.new(m2.outputs[0], m3.inputs[0])
    return m3.outputs[0]


# --- the outputs ----------------------------------------------------------------------------------------------------------

def render_pano(sc, rid: str, samples: int, hide: list) -> None:  # noqa: ANN001
    cam = bpy.data.cameras.new("pano")
    cam.type = "PANO"
    cam.panorama_type = "EQUIRECTANGULAR"
    cam.clip_start = 0.05
    cam.clip_end = 20000.0
    co = bpy.data.objects.new("pano", cam)
    sc.collection.objects.link(co)
    co.location = (0.0, 0.0, EYE)
    co.rotation_euler = (math.pi / 2, 0.0, 0.0)  # u 0.5: Blender's +y (the game's -z); u 0.75: +x
    sc.camera = co
    for o in hide:
        o.visible_camera = False
    sc.render.resolution_x, sc.render.resolution_y = PANO
    sc.render.resolution_percentage = 100
    sc.cycles.samples = 24 if QUICK else samples
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 88
    sc.render.filepath = os.path.join(OUT, rid + ".jpg")
    bpy.ops.render.render(write_still=True)
    for o in hide:
        o.visible_camera = True
    print("PANO", sc.render.filepath, os.path.getsize(sc.render.filepath))


def bake_props(sc, rid: str, props: list, samples: int) -> None:  # noqa: ANN001
    """The near things: one mesh, one texture of their light (as the camera would show it), one file each."""
    if not props:
        return
    bpy.ops.object.select_all(action="DESELECT")
    # each its own copy (an instance's mesh is shared), its transform applied, its sway (0..1) kept as an attribute
    work = []
    dg = bpy.context.evaluated_depsgraph_get()
    for o in props:
        if o.type == "MESH" and not o.modifiers:
            c = o.copy()
            c.data = o.data.copy()
        else:  # curves and modified meshes: their shape as drawn
            c = bpy.data.objects.new(o.name + "_m", bpy.data.meshes.new_from_object(o.evaluated_get(dg)))
            c.matrix_world = o.matrix_world
        sc.collection.objects.link(c)
        sw = float(o.get("sway", 0.0))
        me = c.data
        if "sway" in me.attributes:  # (made with it: a Geo's own)
            work.append(c)
            o.hide_render = True
            continue
        att = me.attributes.new("sway", "FLOAT", "POINT")
        if sw > 0.0:
            # the sway grows from the fixed end (lowest z of the original's local shape, i.e. its root) outward
            zs = np.array([v.co.z for v in me.vertices])
            lo, hi = zs.min(), zs.max()
            vals = np.clip((zs - lo) / max(hi - lo, 1e-6), 0, 1) ** 1.5 * sw
        else:
            vals = np.zeros(len(me.vertices))
        att.data.foreach_set("value", vals.astype(np.float32))
        work.append(c)
        o.hide_render = True
    for c in work:
        c.select_set(True)
    bpy.context.view_layer.objects.active = work[0]
    bpy.ops.object.make_single_user(object=True, obdata=True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = "near"
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.quads_convert_to_tris()
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.003, area_weight=0.0, scale_to_bounds=False)
    bpy.ops.uv.pack_islands(margin=0.002, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    img = bpy.data.images.new("bake", BAKE, BAKE, float_buffer=True)
    for slot in obj.material_slots:
        nt = slot.material.node_tree
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = img
        nt.nodes.active = tn
    sc.cycles.samples = 16 if QUICK else samples
    sc.render.bake.margin = 6
    sc.render.bake.use_pass_direct = True
    sc.render.bake.use_pass_indirect = True
    sc.render.bake.use_pass_color = True
    sc.render.bake.use_pass_diffuse = True
    sc.render.bake.use_pass_glossy = True
    sc.render.bake.use_pass_transmission = True
    sc.render.bake.use_pass_emit = True
    sc.render.bake.target = "IMAGE_TEXTURES"
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.bake(type="COMBINED")
    # as the camera would show it (AgX and the room's exposure, like the panorama)
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 90
    path = os.path.join(OUT, rid + "_bake.jpg")
    img.save_render(path, scene=sc)
    print("BAKE", path, os.path.getsize(path))
    # the mesh: per corner position, normal, uv, sway
    me = obj.data
    me.calc_loop_triangles()
    n = len(me.loop_triangles) * 3
    loops = np.zeros(n, np.int32)
    me.loop_triangles.foreach_get("loops", loops)
    lv = np.zeros(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", lv)
    co = np.zeros(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    nrm = np.zeros(len(me.loops) * 3, np.float32)
    me.corner_normals.foreach_get("vector", nrm) if hasattr(me, "corner_normals") else \
        me.loops.foreach_get("normal", nrm)
    nrm = nrm.reshape(-1, 3)
    uv = np.zeros(len(me.loops) * 2, np.float32)
    me.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    sway = np.zeros(len(me.vertices), np.float32)
    me.attributes["sway"].data.foreach_get("value", sway)
    vi = lv[loops]
    p = co[vi]
    nn = nrm[loops]
    pos = np.stack([p[:, 0], p[:, 2], -p[:, 1]], 1).astype(np.float32)  # Blender's axes to the game's
    nor = np.stack([nn[:, 0], nn[:, 2], -nn[:, 1]], 1)
    np.savez_compressed(os.path.join(OUT, rid + ".npz"), pos=pos,
                        nrm=np.round(np.clip(nor, -1, 1) * 127).astype(np.int8),
                        uv=np.round(np.clip(uv[loops], 0, 1) * 65535).astype(np.uint16),
                        sway=np.round(np.clip(sway[vi], 0, 1) * 255).astype(np.uint8))
    print("MESH", rid, n // 3, "triangles")


# --- the places -----------------------------------------------------------------------------------------------------------

def _deck(coll, radius: float, mat_top, mat_edge, plates: int = 12):  # noqa: ANN001
    """A round deck the table stands on (its top at the ground's height)."""
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=96, radius=radius)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    top = mesh_obj("deck_top", bm, mat_top, coll=coll)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=96, radius1=radius + 0.02, radius2=radius, depth=0.22)
    for v in bm.verts:
        v.co.z -= 0.11
    edge = mesh_obj("deck_edge", bm, mat_edge, coll=coll)
    for o in (top, edge):
        o.location.z = 0.0
    top.location.z = 0.0005
    # subdivide the top so the bake has the room it needs (its texture carries the detail; this is for the uv layout)
    return [top, edge]


def moon(rid: str = "moon") -> None:
    sc = reset(exposure=0.0, look="Medium High Contrast")
    near = collection("near")
    rng = random.Random(4)
    # the sun low over the plain, the Earth high on the other side
    sun_dir = (math.cos(math.radians(36)) * math.sin(math.radians(140)), -math.sin(math.radians(36)),
               math.cos(math.radians(36)) * math.cos(math.radians(140)))
    sun((sun_dir[0], sun_dir[1], sun_dir[2]), 5.0, (1.0, 0.98, 0.95), 0.53)
    nt, out = world_nodes(sc)
    bg = nt.nodes.new("ShaderNodeBackground")
    nt.links.new(stars(nt, 0.03, 260.0, 3.0), bg.inputs["Strength"])
    bg.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    # a little light from the Earth (bluish) so the shadows are not quite black
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    amb = nt.nodes.new("ShaderNodeBackground")
    amb.inputs["Color"].default_value = (0.35, 0.45, 0.6, 1.0)
    amb.inputs["Strength"].default_value = 0.035
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(amb.outputs[0], mix.inputs[1])
    nt.links.new(bg.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    # the regolith: grey dust, craters great and small, a few far hills
    craters = [(rng.uniform(-900, 900), rng.uniform(-900, 900), rng.uniform(4, 90)) for _ in range(160)]
    craters += [(rng.uniform(-60, 60), rng.uniform(-60, 60), rng.uniform(0.6, 5)) for _ in range(90)]
    craters = [c for c in craters if math.hypot(c[0], c[1]) > c[2] + 4.5]

    def height(X, Y):  # noqa: ANN001, ANN202
        r = np.hypot(X, Y)
        h = fbm2(X / 40.0, Y / 40.0, 5) * 0.9 + fbm2(X / 6.0, Y / 6.0, 3) * 0.12
        for cx, cy, cr in craters:
            d = np.hypot(X - cx, Y - cy) / cr
            bowl = -(1.0 - d * d) * cr * 0.18
            rim = np.exp(-((d - 1.0) / 0.22) ** 2) * cr * 0.06
            h = h + np.where(d < 1.0, bowl, 0.0) + rim
        hills = np.clip((r - 700.0) / 900.0, 0, 1) ** 1.5 * (60 + fbm2(X / 300, Y / 300, 4) * 70)
        flat = np.clip((r - 3.5) / 6.0, 0, 1)
        return h * flat + hills
    m, nt2, out2 = node_mat("regolith")
    b = principled(nt2, out2, (0.16, 0.16, 0.155), 1.0)
    n1 = tex_noise(nt2, 0.6, 8, 0.6, coord(nt2))
    r1 = ramp(nt2, n1.outputs["Fac"], [(0.35, (0.10, 0.10, 0.098)), (0.65, (0.22, 0.215, 0.205))])
    nt2.links.new(r1.outputs[0], b.inputs["Base Color"])
    n2 = tex_noise(nt2, 40.0, 10, 0.7, coord(nt2))
    bump(nt2, n2.outputs["Fac"], b, 0.35, 0.05)
    b.inputs["Specular IOR Level"].default_value = 0.2
    ground = disc_terrain("ground", 2400.0, height, m, rings=220, seg=360)
    # rocks: a few big boulders, many small stones
    rmat = mat_simple("rock", (0.2, 0.2, 0.195), 0.95, noise=0.4, nscale=3.0, bumpk=0.4)
    kinds = [rock_mesh(f"rock{i}", i, 1.0, rng.uniform(0.45, 0.8), 0.45, 3, rmat) for i in range(6)]
    for k in kinds:
        k.location.z = -100.0  # (the originals out of sight)
    for i in range(700):
        a = rng.uniform(0, 2 * math.pi)
        r = 4.5 + (rng.random() ** 2) * 160.0
        x, y = r * math.cos(a), r * math.sin(a)
        s = rng.uniform(0.05, 0.25) * (1.0 + (r / 40.0)) if rng.random() > 0.04 else rng.uniform(0.6, 2.2)
        z = float(height(np.array([x]), np.array([y]))[0])
        instance(rng.choice(kinds), (x, y, z - s * 0.2), (0, 0, rng.uniform(0, 6.3)), s)
    # the Earth, far and high
    _t, e_to = sun_from(17.0, 40.0)  # (ahead and to the right, opposite the sun: its face lit)
    e_dir = Vector(G(*e_to)).normalized()
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=48, radius=1.0)
    em, ent, eout = node_mat("earth")
    eb = principled(ent, eout, (0.1, 0.2, 0.5), 0.6)
    cn = tex_noise(ent, 2.2, 10, 0.62, coord(ent))
    land = ramp(ent, cn.outputs["Fac"], [(0.5, (0.02, 0.06, 0.2)), (0.53, (0.18, 0.2, 0.1)), (0.7, (0.35, 0.3, 0.2))])
    cl = tex_noise(ent, 5.0, 12, 0.7, coord(ent))
    clr = ramp(ent, cl.outputs["Fac"], [(0.52, (0.0, 0.0, 0.0)), (0.68, (1.0, 1.0, 1.0))])
    mixc = ent.nodes.new("ShaderNodeMix")
    mixc.data_type = "RGBA"
    ent.links.new(clr.outputs[0], mixc.inputs["Factor"])
    ent.links.new(land.outputs[0], mixc.inputs["A"])
    mixc.inputs["B"].default_value = (0.9, 0.92, 0.95, 1.0)
    ent.links.new(mixc.outputs["Result"], eb.inputs["Base Color"])
    earth = mesh_obj("earth", bm, em, smooth=True)
    dist = 1800.0
    earth.location = e_dir * dist + Vector((0, 0, EYE))
    earth.scale = (dist * 0.045,) * 3
    earth.rotation_euler = (0.4, 0.2, 1.3)
    # --- the near things (the game's meshes) ---
    steel = mat_simple("steel", (0.55, 0.56, 0.58), 0.35, 1.0, noise=0.08, nscale=20.0, bumpk=0.05)
    plate, pnt, pout = node_mat("deck")
    pb = principled(pnt, pout, (0.42, 0.43, 0.45), 0.45, 0.85)
    br = pnt.nodes.new("ShaderNodeTexBrick")
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.006
    br.inputs["Brick Width"].default_value = 0.6
    br.inputs["Row Height"].default_value = 0.6
    br.offset = 0.0
    br.inputs["Color1"].default_value = (0.4, 0.41, 0.43, 1)
    br.inputs["Color2"].default_value = (0.33, 0.34, 0.36, 1)
    br.inputs["Mortar"].default_value = (0.06, 0.06, 0.065, 1)
    pnt.links.new(coord(pnt), br.inputs["Vector"])
    dn = tex_noise(pnt, 30.0, 8, 0.6, coord(pnt))
    mul = pnt.nodes.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs["Factor"].default_value = 0.35
    pnt.links.new(br.outputs["Color"], mul.inputs["A"])
    pnt.links.new(dn.outputs["Color"], mul.inputs["B"])
    pnt.links.new(mul.outputs["Result"], pb.inputs["Base Color"])
    bump(pnt, br.outputs["Fac"], pb, 0.5, 0.01)
    dark = mat_simple("dark", (0.07, 0.075, 0.08), 0.5, 0.6, noise=0.1, nscale=10.0)
    glow = mat_simple("glow", (0.9, 0.95, 1.0), 0.3, emit=(0.6, 0.85, 1.0), emit_k=6.0)
    props = _deck(near, 3.1, plate, dark)
    # a ring of light round the deck's edge
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=96, radius1=3.085, radius2=3.085, depth=0.02)
    o = mesh_obj("edge_light", bm, glow, coll=near)
    o.location.z = 0.012
    props.append(o)
    # the dome's ribs: eight arches over the deck and a ring where they meet
    R, H = 3.0, 3.4
    for i in range(8):
        a = i * math.pi / 4 + math.pi / 8
        pts = []
        for k in range(25):
            t = k / 24 * math.pi / 2
            pts.append((R * math.cos(t) * math.cos(a), R * math.cos(t) * math.sin(a), H * math.sin(t)))
        cu = bpy.data.curves.new(f"rib{i}", "CURVE")
        cu.dimensions = "3D"
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for p_, q in zip(sp.points, pts):
            p_.co = (*q, 1.0)
        cu.bevel_depth = 0.035
        cu.bevel_resolution = 2
        ob = bpy.data.objects.new(f"rib{i}", cu)
        near.objects.link(ob)
        ob.data.materials.append(steel)
        props.append(ob)
    for z, rr in ((H * 0.55, R * math.cos(math.asin(0.55))), (H * 0.92, R * math.cos(math.asin(0.92)))):
        cu = bpy.data.curves.new("ringc", "CURVE")
        cu.dimensions = "3D"
        sp = cu.splines.new("POLY")
        sp.points.add(63)
        for k, p_ in enumerate(sp.points):
            t = k / 64 * 2 * math.pi
            p_.co = (rr * math.cos(t), rr * math.sin(t), z, 1.0)
        sp.use_cyclic_u = True
        cu.bevel_depth = 0.03
        ob = bpy.data.objects.new("ringc", cu)
        near.objects.link(ob)
        ob.data.materials.append(steel)
        props.append(ob)
    # crates and a gas bottle rack by the deck's edge
    crate = mat_simple("crate", (0.75, 0.72, 0.66), 0.55, 0.0, noise=0.12, nscale=6.0, bumpk=0.1)
    band = mat_simple("band", (0.8, 0.45, 0.08), 0.5)
    for i, (x, y, rz, s) in enumerate(((2.25, 1.3, 0.3, 0.5), (2.45, 0.7, -0.1, 0.42), (2.3, 1.05, 0.2, 0.36))):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.03, segments=2, affect="EDGES")
        o = mesh_obj(f"crate{i}", bm, crate, coll=near)
        o.data.materials.append(band)
        for f in o.data.polygons:
            if abs(f.center.z) < 0.12:
                f.material_index = 1
        o.location = (x, y, s / 2 + (0.5 if i == 2 else 0.0))
        o.rotation_euler = (0, 0, rz)
        o.scale = (s * 1.2, s, s)
        props.append(o)
    # a mast with a beacon (the game blinks its light)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.035, radius2=0.025, depth=2.6)
    o = mesh_obj("mast", bm, steel, coll=near)
    o.location = (-2.2, -1.9, 1.3)
    props.append(o)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.05)
    o = mesh_obj("beacon", bm, mat_simple("lens", (0.5, 0.05, 0.04), 0.2), coll=near)
    o.location = (-2.2, -1.9, 2.63)
    props.append(o)
    render_pano(sc, rid, 256, props)
    bake_props(sc, rid, props, 256)


# --- shapes as arrays (many of them made into one mesh at once) --------------------------------------------------------

class Geo:
    """Triangles gathered as numpy arrays and made into one mesh: (n, 3) points, (m, 3) corners, a sway per point."""

    def __init__(self) -> None:
        self.V, self.F, self.S = [], [], []
        self.n = 0

    def add(self, V, F, M=None, sway=None):  # noqa: ANN001, ANN201
        V = np.asarray(V, float)
        if M is not None:
            M = np.asarray(M, float)
            V = V @ M[:3, :3].T + M[:3, 3]
        self.V.append(V)
        self.F.append(np.asarray(F, np.int64) + self.n)
        self.S.append(np.zeros(len(V)) if sway is None else np.broadcast_to(np.asarray(sway, float), (len(V),)))
        self.n += len(V)
        return self

    def obj(self, name: str, mat, coll=None, smooth: bool = True, sway: bool = False):  # noqa: ANN001, ANN201
        V = np.concatenate(self.V) if self.V else np.zeros((0, 3))
        F = np.concatenate(self.F) if self.F else np.zeros((0, 3), np.int64)
        me = bpy.data.meshes.new(name)
        me.vertices.add(len(V))
        me.vertices.foreach_set("co", V.astype(np.float32).ravel())
        me.loops.add(len(F) * 3)
        me.loops.foreach_set("vertex_index", F.astype(np.int32).ravel())
        me.polygons.add(len(F))
        me.polygons.foreach_set("loop_start", np.arange(0, len(F) * 3, 3, dtype=np.int32))
        me.update(calc_edges=True)
        me.validate()
        if smooth:
            me.shade_smooth()
        if sway:
            att = me.attributes.new("sway", "FLOAT", "POINT")
            att.data.foreach_set("value", np.concatenate(self.S).astype(np.float32))
        o = bpy.data.objects.new(name, me)
        (coll or bpy.context.scene.collection).objects.link(o)
        if mat is not None:
            me.materials.append(mat)
        return o


def rot_mat(rx: float = 0.0, ry: float = 0.0, rz: float = 0.0, at=(0.0, 0.0, 0.0), s=1.0) -> np.ndarray:  # noqa: ANN001
    M = np.array(Euler((rx, ry, rz), "XYZ").to_matrix().to_4x4())
    S = np.diag([*(s if isinstance(s, (tuple, list)) else (s, s, s)), 1.0])
    M = M @ S
    M[:3, 3] = at
    return M


def tube(path, radii, sides: int = 8, cap: bool = True) -> tuple:  # noqa: ANN001
    """A tube along points (k, 3) with a radius at each (a trunk, a branch, a stem, a rib)."""
    P = np.asarray(path, float)
    R = np.broadcast_to(np.asarray(radii, float), (len(P),))
    k = len(P)
    T = np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-9
    ref = np.array([0.0, 0.0, 1.0]) if abs(T[0][2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    N = np.cross(T[0], ref)
    N /= np.linalg.norm(N)
    Ns, Bs = [], []
    for i in range(k):  # frames carried along the path (no twisting)
        N = N - T[i] * (N @ T[i])
        N /= np.linalg.norm(N) + 1e-9
        Ns.append(N)
        Bs.append(np.cross(T[i], N))
    a = np.linspace(0, 2 * math.pi, sides, endpoint=False)
    V = np.concatenate([P[i] + (np.outer(np.cos(a), Ns[i]) + np.outer(np.sin(a), Bs[i])) * R[i] for i in range(k)])
    F = []
    for i in range(k - 1):
        for j in range(sides):
            j2 = (j + 1) % sides
            a0, a1, b0, b1 = i * sides + j, i * sides + j2, (i + 1) * sides + j, (i + 1) * sides + j2
            F += [(a0, b1, b0), (a0, a1, b1)]  # (facing out)
    if cap:
        c = len(V)
        V = np.vstack([V, P[-1]])
        F += [((k - 1) * sides + j, (k - 1) * sides + (j + 1) % sides, c) for j in range(sides)]
    return V, np.array(F)


def leaf(L: float, W: float, n: int = 6, fold: float = 0.25, droop: float = 0.3) -> tuple:
    """A leaf along +x: a strip folded a little along its middle, curving down toward its tip."""
    t = np.linspace(0, 1, n + 1)
    w = np.sin(np.pi * np.clip(t, 0, 1) ** 0.8) * W * 0.5 * np.where(t > 0.98, 0.15, 1.0)
    x = t * L
    z = -droop * L * t ** 2
    V = []
    for i in range(n + 1):
        V += [(x[i], -w[i], z[i] + fold * w[i]), (x[i], 0.0, z[i]), (x[i], w[i], z[i] + fold * w[i])]
    F = []
    for i in range(n):
        a, b = i * 3, (i + 1) * 3
        F += [(a, b, b + 1), (a, b + 1, a + 1), (a + 1, b + 1, b + 2), (a + 1, b + 2, a + 2)]
    return np.array(V), np.array(F)


def sphere_arr(r: float = 1.0, nu: int = 12, nv: int = 8) -> tuple:
    V = [(0, 0, r)]
    for i in range(1, nv):
        th = math.pi * i / nv
        for j in range(nu):
            ph = 2 * math.pi * j / nu
            V.append((r * math.sin(th) * math.cos(ph), r * math.sin(th) * math.sin(ph), r * math.cos(th)))
    V.append((0, 0, -r))
    F = [(0, 1 + j, 1 + (j + 1) % nu) for j in range(nu)]
    for i in range(nv - 2):
        for j in range(nu):
            a, b = 1 + i * nu + j, 1 + i * nu + (j + 1) % nu
            F += [(a, a + nu, b + nu), (a, b + nu, b)]
    last = len(V) - 1
    base = 1 + (nv - 2) * nu
    F += [(base + j, last, base + (j + 1) % nu) for j in range(nu)]
    return np.array(V, float), np.array(F)


def bezier(p0, p1, p2, n: int = 10) -> np.ndarray:  # noqa: ANN001
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2 = (np.asarray(p, float) for p in (p0, p1, p2))
    return (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t * t * p2


def frond(L: float, leaflets: int = 18, lw: float = 0.05, ll: float = 0.25, arch: float = 0.5, droop: float = 0.4,
          rng=None) -> tuple:  # noqa: ANN001
    """A frond (a fern's, a palm's): an arching stem along +x with leaflets both sides; its sway grows outward."""
    rng = rng or np.random.default_rng(0)
    path = bezier((0, 0, 0), (L * 0.5, 0, L * arch), (L, 0, L * (arch - droop)), 12)
    g = Geo()
    V, F = tube(path, np.linspace(L * 0.012, L * 0.003, 12), 4, False)
    g.add(V, F, sway=np.repeat(np.linspace(0.0, 1.0, 12) ** 1.2, 4))
    for i in range(leaflets):
        t = (i + 1) / (leaflets + 1)
        idx = t * (len(path) - 1)
        i0 = int(idx)
        i1 = min(i0 + 1, len(path) - 1)
        p = path[i0] + (path[i1] - path[i0]) * (idx - i0)
        d = path[i1] - path[max(i0 - 1, 0)]
        yaw = math.atan2(d[1], d[0])
        pitch = -math.atan2(d[2], math.hypot(d[0], d[1]))
        size = math.sin(math.pi * (0.15 + 0.85 * t)) ** 0.6
        for side in (-1, 1):
            Vl, Fl = leaf(ll * size, lw * size, 4, 0.2, 0.35)
            M = rot_mat(0, pitch, yaw) @ rot_mat(0.15 * side, 0.2, side * (1.1 + rng.uniform(-0.1, 0.1)))
            M[:3, 3] = p
            g.add(Vl, Fl, M, sway=t ** 1.2)
    return np.concatenate(g.V), np.concatenate(g.F), np.concatenate(g.S)


def ribs(coll, R: float, H: float, mat, n: int = 8, thick: float = 0.035) -> list:  # noqa: ANN001
    """A dome's ribs: n arches from the deck's edge to the top, and two rings."""
    g = Geo()
    for i in range(n):
        a = i * 2 * math.pi / n + math.pi / n
        t = np.linspace(0, math.pi / 2, 26)
        pts = np.stack([R * np.cos(t) * math.cos(a), R * np.cos(t) * math.sin(a), H * np.sin(t)], 1)
        g.add(*tube(pts, thick, 8, False))
    for f in (0.55, 0.92):
        rr = R * math.cos(math.asin(f))
        t = np.linspace(0, 2 * math.pi, 97)
        pts = np.stack([rr * np.cos(t), rr * np.sin(t), np.full_like(t, H * f)], 1)
        g.add(*tube(pts, thick * 0.85, 8, False))
    return [g.obj("ribs", mat, coll)]


def deck_disc(coll, R: float, mat_top, mat_edge, z: float = 0.0, skirt: float = 0.2) -> list:  # noqa: ANN001
    """A round floor the table stands on, its top at z, with a skirt down to the ground."""
    rings, seg = 24, 96
    rs = np.linspace(0, R, rings + 1)
    a = np.linspace(0, 2 * math.pi, seg, endpoint=False)
    V = [(0.0, 0.0, z)]
    for r in rs[1:]:
        V += [(r * math.cos(x), r * math.sin(x), z) for x in a]
    F = [(0, 1 + j, 1 + (j + 1) % seg) for j in range(seg)]
    for i in range(rings - 1):
        for j in range(seg):
            p, q = 1 + i * seg + j, 1 + i * seg + (j + 1) % seg
            F += [(p, p + seg, q + seg), (p, q + seg, q)]
    out = [Geo().add(np.array(V), np.array(F)).obj("deck_top", mat_top, coll, smooth=False)]
    if skirt > 0:
        V = [(R * math.cos(x), R * math.sin(x), zz) for zz in (z, z - skirt) for x in a]
        F = []
        for j in range(seg):
            j2 = (j + 1) % seg
            F += [(j, seg + j2, j2), (j, seg + j, seg + j2)]  # (facing out)
        out.append(Geo().add(np.array(V), np.array(F)).obj("deck_edge", mat_edge, coll))
    return out


def scatter(rng, n: int, rmin: float, rmax: float, height=None, power: float = 1.0) -> list:  # noqa: ANN001
    """n spots round the table between two radii (denser near when power > 1): (x, y, z, angle)."""
    out = []
    for _ in range(n):
        a = rng.uniform(0, 2 * math.pi)
        r = rmin + (rng.random() ** power) * (rmax - rmin)
        x, y = r * math.cos(a), r * math.sin(a)
        z = float(height(np.array([x]), np.array([y]))[0]) if height is not None else 0.0
        out.append((x, y, z, rng.uniform(0, 2 * math.pi)))
    return out


def h_at(height, x: float, y: float) -> float:  # noqa: ANN001
    return float(height(np.array([x]), np.array([y]))[0])


def mat_leaf(name: str, col, col2=None, trans: float = 0.35, rough: float = 0.5):  # noqa: ANN001, ANN201
    """Leaves: green with some light coming through, their colour wandering a little."""
    m, nt, out = node_mat(name)
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Roughness"].default_value = rough
    n = tex_noise(nt, 3.0, 4, 0.5, coord(nt, "Object"))
    r = ramp(nt, n.outputs["Fac"], [(0.3, col), (0.75, col2 or tuple(c * 1.25 for c in col))])
    nt.links.new(r.outputs[0], b.inputs["Base Color"])
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    nt.links.new(r.outputs[0], tr.inputs["Color"])
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = trans
    nt.links.new(b.outputs[0], mix.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return m


def mat_bark(name: str, col, scale: float = 6.0):  # noqa: ANN001, ANN201
    m, nt, out = node_mat(name)
    b = principled(nt, out, col, 0.9)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, 0.15)
    nt.links.new(coord(nt, "Object"), mp.inputs["Vector"])
    n = tex_noise(nt, scale, 8, 0.65, mp.outputs[0])
    r = ramp(nt, n.outputs["Fac"], [(0.3, tuple(c * 0.55 for c in col)), (0.7, tuple(min(c * 1.3, 1) for c in col))])
    nt.links.new(r.outputs[0], b.inputs["Base Color"])
    bump(nt, n.outputs["Fac"], b, 0.8, 0.03)
    return m


def mat_ground(name: str, c1, c2, c3=None, scale: float = 1.5, fine: float = 30.0, bumpk: float = 0.4,
               rough: float = 0.95):  # noqa: ANN001, ANN201
    """Ground: two (or three) colours mixed by large and small noise, a fine bump."""
    m, nt, out = node_mat(name)
    b = principled(nt, out, c1, rough)
    n1 = tex_noise(nt, scale, 8, 0.6, coord(nt, "Object"))
    stops = [(0.35, c1), (0.6, c2)] + ([(0.8, c3)] if c3 else [])
    r = ramp(nt, n1.outputs["Fac"], stops)
    nt.links.new(r.outputs[0], b.inputs["Base Color"])
    n2 = tex_noise(nt, fine, 10, 0.7, coord(nt, "Object"))
    bump(nt, n2.outputs["Fac"], b, bumpk, 0.03)
    return m


def sky_texture(nt, travel_game, strength: float = 1.0, air: float = 1.0, dust: float = 1.0):  # noqa: ANN001, ANN201
    """Blender's physical sky with its sun where the sun lamp shines from."""
    sk = nt.nodes.new("ShaderNodeTexSky")
    for t in ("MULTIPLE_SCATTERING", "SINGLE_SCATTERING", "NISHITA"):
        try:
            sk.sky_type = t
            break
        except TypeError:
            continue
    to = -Vector(G(*travel_game)).normalized()
    sk.sun_elevation = math.asin(max(min(to.z, 1.0), -1.0))
    sk.sun_rotation = math.atan2(to.x, to.y)  # (measured from +y toward +x, as Blender's sky does)
    for k, v in (("air_density", air), ("dust_density", dust)):
        if hasattr(sk, k):
            setattr(sk, k, v)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = strength
    nt.links.new(sk.outputs[0], bg.inputs["Color"])
    return bg, sk


def sun_from(elev_deg: float, bearing_deg: float) -> tuple:
    """(the direction sunlight travels, toward the sun), game axes, for a sun at an elevation and a bearing (0: over
    the far side of the table from the first seat, -z; 90: over +x)."""
    e, a = math.radians(elev_deg), math.radians(bearing_deg)
    to_sun = (math.cos(e) * math.sin(a), math.sin(e), -math.cos(e) * math.cos(a))
    return (-to_sun[0], -to_sun[1], -to_sun[2]), to_sun


# --- under the sea ------------------------------------------------------------------------------------------------------

def coral_branch(rng, size: float = 0.5) -> tuple:  # noqa: ANN001
    """A branching coral: stems that fork as they rise."""
    g = Geo()

    def grow(p, d, r, depth):  # noqa: ANN001, ANN202
        L = size * (0.35 + rng.uniform(0, 0.2)) * (0.8 ** (3 - depth))
        q = p + d * L
        mid = (p + q) / 2 + rng.normal(0, 0.03, 3) * size
        g.add(*tube(bezier(p, mid, q, 5), np.linspace(r, r * 0.75, 5), 6, depth == 0))
        if depth > 0:
            for _ in range(2 if rng.random() < 0.7 else 3):
                nd = d + rng.normal(0, 0.45, 3)
                nd[2] = abs(nd[2]) + 0.4
                grow(q, nd / np.linalg.norm(nd), r * 0.75, depth - 1)
        else:
            g.add(*sphere_arr(r * 1.1, 6, 4), rot_mat(at=q))
    grow(np.zeros(3), np.array([0, 0, 1.0]), size * 0.05, 3)
    return np.concatenate(g.V), np.concatenate(g.F)


def kelp(rng, height: float) -> tuple:  # noqa: ANN001
    """A strand of weed: a wavy stem with ribbon blades; its sway grows toward the top."""
    g = Geo()
    n = 14
    t = np.linspace(0, 1, n)
    path = np.stack([np.sin(t * 5 + rng.uniform(0, 6)) * 0.06, np.cos(t * 4 + rng.uniform(0, 6)) * 0.06, t * height], 1)
    g.add(*tube(path, 0.008, 4, False), sway=np.repeat(t, 4))
    for i in range(2, n - 1):
        for side in (-1, 1):
            if rng.random() < 0.6:
                Vl, Fl = leaf(height * 0.12, 0.05, 5, 0.05, -0.15)
                M = rot_mat(rng.uniform(-0.4, 0.4), -1.0 + rng.uniform(-0.3, 0.3), side * 1.3 + rng.uniform(-0.6, 0.6),
                            at=path[i])
                g.add(Vl, Fl, M, sway=t[i])
    return np.concatenate(g.V), np.concatenate(g.F), np.concatenate(g.S)


def reef(rid: str = "reef") -> None:
    sc = reset(exposure=-0.4, look="Medium Contrast")
    near = collection("near")
    rng = random.Random(9)
    nrng = np.random.default_rng(9)
    # the water: blue-green, thick with light, the bright surface far above
    nt, out = world_nodes(sc)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    grad = ramp(nt, sep.outputs["Z"], [(0.45, (0.0, 0.03, 0.05)), (0.6, (0.02, 0.2, 0.28)), (0.95, (0.35, 0.75, 0.8))])
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(grad.outputs[0], bg.inputs["Color"])
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    fog_box(90.0, 14.0, 0.055, (0.1, 0.48, 0.58), (0.3, 0.68, 0.78), 0.6)
    sun((0.12, -1.0, 0.2), 4.5, (0.6, 0.88, 0.95), 6.0)

    def height(X, Y):  # noqa: ANN001, ANN202
        r = np.hypot(X, Y)
        h = fbm2(X / 18, Y / 18, 4) * 1.2 + fbm2(X / 4, Y / 4, 3) * 0.15
        return h * np.clip((r - 3.6) / 5.0, 0, 1) - np.clip((r - 30) / 60, 0, 1) * 6
    # the sea floor: rippled sand, darker patches
    m, nt2, out2 = node_mat("sand")
    b = principled(nt2, out2, (0.62, 0.56, 0.42), 0.9)
    tc2 = coord(nt2, "Object")
    n1 = tex_noise(nt2, 0.25, 6, 0.55, tc2)
    r1 = ramp(nt2, n1.outputs["Fac"], [(0.35, (0.3, 0.29, 0.23)), (0.65, (0.48, 0.44, 0.34))])
    wav = nt2.nodes.new("ShaderNodeTexWave")
    wav.inputs["Scale"].default_value = 1.6
    wav.inputs["Distortion"].default_value = 6.0
    wav.inputs["Detail"].default_value = 3.0
    nt2.links.new(tc2, wav.inputs["Vector"])
    nt2.links.new(r1.outputs[0], b.inputs["Base Color"])  # (the game lays moving caustics over it)
    bump(nt2, wav.outputs["Fac"], b, 0.35, 0.03)
    disc_terrain("floor", 600.0, height, m, rings=180, seg=300)
    # rocks with coral on them, weed, all round and far off
    rock_m = mat_ground("reefrock", (0.17, 0.17, 0.13), (0.3, 0.27, 0.2), (0.14, 0.22, 0.12), 2.5, 25.0, 0.8)
    rocks = [rock_mesh(f"rock{i}", 30 + i, 1.0, rng.uniform(0.5, 0.9), 0.45, 3, rock_m) for i in range(6)]
    for k in rocks:
        k.location.z = -200.0
    coral_cols = [(0.85, 0.35, 0.3), (0.95, 0.6, 0.25), (0.7, 0.3, 0.6), (0.9, 0.8, 0.45), (0.35, 0.6, 0.65)]
    corals = []
    for i, col in enumerate(coral_cols):
        V, F = coral_branch(nrng, 0.9)
        o = Geo().add(V, F).obj(f"coral{i}", mat_simple(f"coral{i}", col, 0.7, noise=0.25, nscale=12.0, bumpk=0.3))
        o.location.z = -200.0
        corals.append(o)
    brain_m = mat_ground("brain", (0.75, 0.65, 0.45), (0.6, 0.5, 0.35), None, 6.0, 60.0, 0.9, 0.8)
    brains = [rock_mesh(f"brain{i}", 50 + i, 1.0, 0.55, 0.12, 3, brain_m) for i in range(3)]
    for k in brains:
        k.location.z = -200.0
    weed_m = mat_leaf("weed", (0.18, 0.35, 0.08), (0.35, 0.45, 0.1), 0.45)
    for (x, y, z, a) in scatter(rng, 230, 6.5, 70.0, height, 1.6):
        s = rng.uniform(0.4, 1.4) * (1 + math.hypot(x, y) / 20)
        instance(rng.choice(rocks), (x, y, z - 0.2 * s), (0, 0, a), (s, s * rng.uniform(0.8, 1.3), s * 0.8))
        for _ in range(rng.randint(3, 7)):
            c = rng.choice(corals + brains)
            ox, oy = rng.uniform(-0.6, 0.6) * s, rng.uniform(-0.6, 0.6) * s
            instance(c, (x + ox, y + oy, z + 0.35 * s), (0, 0, rng.uniform(0, 6.3)), rng.uniform(0.5, 1.3))
    for (x, y, z, a) in scatter(rng, 160, 4.0, 40.0, height, 1.5):
        V, F, S = kelp(nrng, rng.uniform(1.5, 4.5))
        Geo().add(V, F, rot_mat(rz=a, at=(x, y, z))).obj("kelp", weed_m)
    # --- the near things: the deck, the dome's ribs, weed and coral close by ---
    steel = mat_simple("steel", (0.5, 0.55, 0.55), 0.35, 1.0, noise=0.15, nscale=12.0, bumpk=0.05)
    m_deck, dnt, dout = node_mat("deck")
    db = principled(dnt, dout, (0.55, 0.55, 0.5), 0.5, 0.0)
    br = dnt.nodes.new("ShaderNodeTexBrick")
    br.inputs["Scale"].default_value = 1.3
    br.inputs["Mortar Size"].default_value = 0.008
    br.inputs["Color1"].default_value = (0.62, 0.6, 0.52, 1)
    br.inputs["Color2"].default_value = (0.5, 0.5, 0.45, 1)
    br.inputs["Mortar"].default_value = (0.15, 0.2, 0.18, 1)
    dnt.links.new(coord(dnt), br.inputs["Vector"])
    dnt.links.new(br.outputs["Color"], db.inputs["Base Color"])
    bump(dnt, br.outputs["Fac"], db, 0.4, 0.01)
    dark = mat_simple("dark", (0.12, 0.16, 0.16), 0.5, 0.5, noise=0.2, nscale=8.0)
    props = deck_disc(near, 3.2, m_deck, dark, 0.0, 0.25)
    props += ribs(near, 3.15, 3.5, steel)
    for i, (x, y) in enumerate(((2.6, -2.6), (-3.0, -2.4), (-2.6, 2.8), (3.3, 2.2), (0.6, 4.0), (-4.0, 0.4))):
        z = h_at(height, x, y)
        g = Geo()
        for k in range(5 + i % 3):
            V, F, S = kelp(nrng, rng.uniform(1.6, 3.6))
            g.add(V, F, rot_mat(rz=rng.uniform(0, 6.3), at=(x + rng.uniform(-0.4, 0.4), y + rng.uniform(-0.4, 0.4), z)),
                  sway=S)
        props.append(g.obj(f"weed{i}", weed_m, near, sway=True))
    for i, (x, y, s) in enumerate(((3.6, -0.8, 0.9), (-3.5, 1.9, 0.8), (1.8, 3.6, 1.0), (-1.4, -3.8, 0.9))):
        z = h_at(height, x, y)
        props.append(instance(rocks[i % len(rocks)], (x, y, z - 0.15), (0, 0, rng.uniform(0, 6)), (s, s, s * 0.7),
                              near))
        for k in range(3):
            props.append(instance(corals[(i + k) % len(corals)],
                                  (x + rng.uniform(-0.3, 0.3) * s, y + rng.uniform(-0.3, 0.3) * s, z + 0.3 * s),
                                  (0, 0, rng.uniform(0, 6)), rng.uniform(0.6, 1.0), near))
    render_pano(sc, rid, 384, props)
    bake_props(sc, rid, props, 256)


# --- the jungle ---------------------------------------------------------------------------------------------------------

def jungle_tree(rng, nrng, height: float):  # noqa: ANN001, ANN201
    """A tall rainforest tree: a trunk with buttress roots and a few great limbs; where its leaves go."""
    g = Geo()
    lean = nrng.normal(0, 0.04, 2)
    t = np.linspace(0, 1, 16)
    path = np.stack([lean[0] * t * height + np.sin(t * 3) * 0.1, lean[1] * t * height, t * height], 1)
    r = 0.25 + height * 0.012
    g.add(*tube(path, r * (1.0 - 0.55 * t) + r * 0.9 * np.exp(-t * 18), 14))
    for k in range(rng.randint(4, 6)):  # buttress fins
        a = k * 2 * math.pi / 5 + rng.uniform(-0.3, 0.3)
        d = np.array([math.cos(a), math.sin(a), 0])
        h = r * rng.uniform(3, 6)
        p0, p1, p2 = d * r * 0.6 + [0, 0, h], d * (r + h * 0.35) + [0, 0, h * 0.25], d * (r + h * 0.6) + [0, 0, -0.1]
        V = np.array([p0, p1, p2, p0 * [0.4, 0.4, 0.2], p1 * [0.4, 0.4, 0.2]])
        side = np.cross(d, [0, 0, 1]) * r * 0.18
        F = [(0, 1, 3), (1, 4, 3), (1, 2, 4), (5, 8, 6), (6, 8, 9), (6, 9, 7), (0, 5, 1), (5, 6, 1), (1, 6, 2), (6, 7, 2)]
        g.add(np.vstack([V + side, V - side]), F)
    tops = [path[-1]]
    for k in range(rng.randint(3, 5)):  # great limbs
        p0 = path[int(rng.uniform(0.65, 0.92) * 15)]
        a = rng.uniform(0, 2 * math.pi)
        L = height * rng.uniform(0.18, 0.3)
        p2 = p0 + np.array([math.cos(a) * L, math.sin(a) * L, L * 0.6])
        g.add(*tube(bezier(p0, (p0 + p2) / 2 + [0, 0, L * 0.25], p2, 8), np.linspace(r * 0.45, r * 0.15, 8), 8))
        tops.append(p2)
    return g.obj("trunk", None), tops


def jungle(rid: str = "jungle") -> None:
    sc = reset(exposure=-0.2, look="Medium High Contrast")
    near = collection("near")
    rng = random.Random(21)
    nrng = np.random.default_rng(21)
    travel, _to = sun_from(14.0, 210.0)
    nt, out = world_nodes(sc)
    bg, _sk = sky_texture(nt, travel, 0.8, 1.0, 2.0)
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    fog_box(110.0, 40.0, 0.014, (0.9, 0.85, 0.7), None, 0.55)
    sun(travel, 4.0, (1.0, 0.78, 0.5), 1.5)
    point((0.0, 1.78, 0.0), 60.0, (1.0, 0.72, 0.4), 0.06)  # the lantern over the table

    def height(X, Y):  # noqa: ANN001, ANN202
        r = np.hypot(X, Y)
        return (fbm2(X / 15, Y / 15, 4) * 1.5 + fbm2(X / 3, Y / 3, 3) * 0.12) * np.clip((r - 3.0) / 8.0, 0, 1)
    floor_m = mat_ground("litter", (0.16, 0.1, 0.05), (0.3, 0.2, 0.08), (0.2, 0.25, 0.08), 3.0, 40.0, 0.6)
    disc_terrain("floor", 400.0, height, floor_m, rings=160, seg=300)
    # leaves for the crowns: a cluster made once, placed many times
    leaf_m = mat_leaf("canopy", (0.08, 0.2, 0.04), (0.2, 0.32, 0.06), 0.4)
    cl = Geo()
    for k in range(40):
        V, F = leaf(rng.uniform(0.25, 0.45), rng.uniform(0.1, 0.18), 5, 0.3, 0.4)
        d = nrng.normal(0, 1, 3)
        d /= np.linalg.norm(d)
        cl.add(V, F, rot_mat(rng.uniform(-0.5, 0.5), rng.uniform(-0.6, 0.3), rng.uniform(0, 6.3), at=d * 0.5))
    cluster = cl.obj("cluster", leaf_m)
    cluster.location.z = -300.0
    bark_m = mat_bark("bark", (0.32, 0.27, 0.2))
    moss_bark = mat_bark("mossbark", (0.22, 0.26, 0.12), 9.0)
    trees = []
    for i in range(5):
        tr, tops = jungle_tree(rng, nrng, rng.uniform(18, 30))
        tr.data.materials.append(bark_m if i % 2 else moss_bark)
        tr.location.z = -300.0
        crown = []
        for p in tops:
            for _ in range(rng.randint(14, 24)):
                crown.append((p + nrng.normal(0, 1, 3) * [2.2, 2.2, 1.0], rng.uniform(1.2, 2.2)))
        trees.append((tr, crown))
    for (x, y, z, a) in scatter(rng, 140, 6.0, 90.0, height, 1.4):
        tr, crown = rng.choice(trees)
        k = rng.uniform(0.7, 1.2)
        instance(tr, (x, y, z - 0.2), (0, 0, a), k)
        R = np.array(Euler((0, 0, a)).to_matrix())
        for q, cs in crown:
            instance(cluster, tuple(R @ (q * k) + [x, y, z]), (rng.uniform(0, 6), rng.uniform(0, 6), rng.uniform(0, 6)),
                     cs * k)
    # the understory: ferns and broad leaves everywhere
    fern_m = mat_leaf("fern", (0.1, 0.25, 0.05), (0.2, 0.38, 0.08), 0.45)
    ferns = []
    for i in range(4):
        g = Geo()
        nf = rng.randint(9, 14)
        for k in range(nf):
            V, F, S = frond(rng.uniform(0.7, 1.2), 16, 0.06, 0.2, 0.55, 0.5, nrng)
            g.add(V, F, rot_mat(0, -rng.uniform(0.2, 0.6), k * 2 * math.pi / nf + rng.uniform(-0.2, 0.2)), sway=S)
        o = g.obj(f"fern{i}", fern_m, sway=True)
        o.location.z = -300.0
        ferns.append(o)
    big_m = mat_leaf("bigleaf", (0.07, 0.22, 0.05), (0.15, 0.3, 0.07), 0.4, 0.35)
    bigs = []
    for i in range(3):
        g = Geo()
        for k in range(rng.randint(4, 7)):
            a = rng.uniform(0, 6.3)
            hgt = rng.uniform(0.5, 1.2)
            stem = bezier((0, 0, 0), (math.cos(a) * 0.1, math.sin(a) * 0.1, hgt * 0.7),
                          (math.cos(a) * 0.3, math.sin(a) * 0.3, hgt), 6)
            g.add(*tube(stem, 0.012, 5, False), sway=np.repeat(np.linspace(0, 0.6, 6), 5))
            V, F = leaf(rng.uniform(0.5, 0.8), rng.uniform(0.35, 0.5), 7, 0.25, 0.5)
            g.add(V, F, rot_mat(0, 0.3, a, at=stem[-1]), sway=0.8)
        o = g.obj(f"big{i}", big_m, sway=True)
        o.location.z = -300.0
        bigs.append(o)
    for (x, y, z, a) in scatter(rng, 900, 3.4, 45.0, height, 1.6):
        instance(rng.choice(ferns + bigs), (x, y, z), (0, 0, a), rng.uniform(0.8, 1.6))
    vine_m = mat_bark("vine", (0.2, 0.22, 0.1), 20.0)
    for (x, y, z, a) in scatter(rng, 80, 5.0, 25.0, None, 1.2):
        h = rng.uniform(8, 16)
        t = np.linspace(0, 1, 12)
        path = np.stack([x + np.sin(t * 4 + a) * 0.3, y + np.cos(t * 3 + a) * 0.3, h - t * (h - rng.uniform(1.5, 5))], 1)
        Geo().add(*tube(path, 0.02, 5)).obj("vine", vine_m)
    # --- near: ferns and big leaves round the clearing, two trunks, hanging vines, the lantern on its pole ---
    props = []
    for i, (x, y) in enumerate(((3.1, -1.2), (-3.2, 0.8), (2.2, 2.9), (-2.0, -3.0), (0.4, -3.6), (-3.4, -1.9),
                                (3.6, 1.4), (-1.0, 3.5))):
        props.append(instance((ferns + bigs)[i % 7], (x, y, h_at(height, x, y)), (0, 0, rng.uniform(0, 6.3)),
                              rng.uniform(1.1, 1.6), near))
    for i, (x, y, k) in enumerate(((5.0, -3.5, 0.9), (-5.5, 2.5, 1.0))):
        props.append(instance(trees[i][0], (x, y, h_at(height, x, y) - 0.2), (0, 0, rng.uniform(0, 6)), k, near))
    props += hanging_lantern(near, mat_bark("pole", (0.35, 0.28, 0.18), 12.0))  # (from behind the North chair)
    for (x, y) in ((1.8, -2.2), (-2.4, -1.4), (2.6, 1.0), (-1.5, 2.4), (0.2, 3.0)):
        h = rng.uniform(4.5, 6.0)
        t = np.linspace(0, 1, 14)
        bottom = rng.uniform(1.9, 2.6)
        path = np.stack([x + np.sin(t * 4) * 0.15, y + np.cos(t * 3) * 0.15, h - t * (h - bottom)], 1)
        g = Geo()
        g.add(*tube(path, 0.018, 5), sway=np.append(np.repeat(t * 0.6, 5), 0.6))
        for k in range(1, 13, 2):
            V, F = leaf(0.12, 0.07, 3, 0.2, 0.3)
            g.add(V, F, rot_mat(0, 0.5, rng.uniform(0, 6.3), at=path[k]), sway=t[k] * 0.6)
        props.append(g.obj("vine", vine_m, near, sway=True))
    render_pano(sc, rid, 384, props)
    bake_props(sc, rid, props, 256)


# --- shared near things ---------------------------------------------------------------------------------------------------

def box_arr(sx: float, sy: float, sz: float) -> tuple:
    """A box of sx by sy by sz centred on the origin, faces out."""
    V = np.array([(x, y, z) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)]) * (sx, sy, sz)
    quads = [(4, 6, 7, 5), (0, 1, 3, 2), (2, 3, 7, 6), (0, 4, 5, 1), (1, 5, 7, 3), (0, 2, 6, 4)]
    F = [t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))]
    return V, np.array(F)


def cone_arr(r: float, h: float, n: int = 12, rng=None, jag: float = 0.0, droop: float = 0.0) -> tuple:  # noqa: ANN001
    """A cone (its point up) with a ragged rim drooping a little: a tier of a fir."""
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    rr = r * (1.0 + (rng.uniform(-jag, jag, n) if rng is not None else np.zeros(n)))
    V = [(0.0, 0.0, h)] + [(rr[j] * math.cos(a[j]), rr[j] * math.sin(a[j]), -droop * rr[j]) for j in range(n)]
    F = [(0, 1 + j, 1 + (j + 1) % n) for j in range(n)]
    return np.array(V), np.array(F)


def mat_planks(name: str, c1, c2, width: float = 2.0, row: float = 0.14, scale: float = 1.0):  # noqa: ANN001, ANN201
    """Boards: long bricks of two wood colours with dark gaps, grain from noise."""
    m, nt, out = node_mat(name)
    b = principled(nt, out, c1, 0.65)
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.inputs["Scale"].default_value = scale
    br.inputs["Mortar Size"].default_value = 0.004
    br.inputs["Brick Width"].default_value = width
    br.inputs["Row Height"].default_value = row
    br.inputs["Color1"].default_value = (*c1, 1)
    br.inputs["Color2"].default_value = (*c2, 1)
    br.inputs["Mortar"].default_value = (0.04, 0.03, 0.02, 1)
    nt.links.new(coord(nt), br.inputs["Vector"])
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.08, 3.0, 1.0)
    nt.links.new(coord(nt), mp.inputs["Vector"])
    grain = tex_noise(nt, 30.0, 6, 0.6, mp.outputs[0])
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs["Factor"].default_value = 0.3
    nt.links.new(br.outputs["Color"], mul.inputs["A"])
    nt.links.new(grain.outputs["Color"], mul.inputs["B"])
    nt.links.new(mul.outputs["Result"], b.inputs["Base Color"])
    bump(nt, br.outputs["Fac"], b, 0.4, 0.01)
    return m


def hanging_lantern(near, pole_m, base=(0.0, 1.55, -0.3), bend=(0.0, 1.2, 2.6)) -> list:  # noqa: ANN001
    """A bent pole from beside the table with a lantern hung from its end over the middle (the game's key light)."""
    brass = mat_simple("brass", (0.75, 0.55, 0.25), 0.35, 1.0, noise=0.2, nscale=20.0)
    glass = mat_simple("lanternglass", (1.0, 0.8, 0.5), 0.2, emit=(1.0, 0.7, 0.35), emit_k=12.0)
    out = []
    g = Geo()
    g.add(*tube(bezier(base, bend, (0.0, 0.0, 2.25), 14), np.linspace(0.05, 0.035, 14), 8))
    out.append(g.obj("pole", pole_m, near))
    g = Geo()
    g.add(*tube([(0, 0, 2.25), (0, 0, 1.92)], 0.004, 4, False))
    g.add(*tube([(0, 0, 1.92), (0, 0, 1.9)], 0.06, 10))
    g.add(*tube([(0, 0, 1.68), (0, 0, 1.66)], 0.07, 10))
    for k in range(4):
        a = k * math.pi / 2 + math.pi / 4
        g.add(*tube([(math.cos(a) * 0.055, math.sin(a) * 0.055, 1.67), (math.cos(a) * 0.05, math.sin(a) * 0.05, 1.9)],
                    0.005, 4, False))
    out.append(g.obj("lantern", brass, near))
    out.append(Geo().add(*tube([(0, 0, 1.69), (0, 0, 1.89)], 0.045, 12)).obj("lglass", glass, near))
    return out


def palm(rng, nrng, height: float, trunk_m, leaf_m, coll=None, sway: bool = False):  # noqa: ANN001, ANN201
    """A coconut palm: a leaning, curving ringed trunk and a crown of long drooping fronds."""
    lean = rng.uniform(0.08, 0.3) * height
    a = rng.uniform(0, 2 * math.pi)
    d = np.array([math.cos(a), math.sin(a), 0.0])
    path = bezier((0, 0, 0), d * lean * 0.2 + [0, 0, height * 0.55], d * lean + [0, 0, height], 16)
    t = np.linspace(0, 1, 16)
    trunk = Geo().add(*tube(path, 0.17 - 0.06 * t + 0.08 * np.exp(-t * 20), 10)).obj("palmtrunk", trunk_m, coll)
    g = Geo()
    top = path[-1]
    n = rng.randint(10, 14)
    for k in range(n):
        L = rng.uniform(2.2, 3.4) * height / 9.0
        V, F, S = frond(L, 28, 0.07 * L, 0.32 * L, 0.18, 0.75, nrng)
        g.add(V, F, rot_mat(0, -rng.uniform(-0.25, 0.35), k * 2 * math.pi / n + rng.uniform(-0.2, 0.2), at=top), sway=S)
    g.add(*sphere_arr(0.22, 8, 6), rot_mat(at=top - [0, 0, 0.2]))  # (the nuts under the crown)
    crown = g.obj("palmcrown", leaf_m, coll, sway=sway)
    return trunk, crown


# --- the beach at sunset ------------------------------------------------------------------------------------------------

def beach(rid: str = "beach") -> None:
    sc = reset(exposure=-0.6, look="Medium High Contrast")
    near = collection("near")
    rng = random.Random(33)
    nrng = np.random.default_rng(33)
    travel, _to = sun_from(2.5, -40.0)  # just above the sea, ahead and to the left
    nt, out = world_nodes(sc)
    bg, _sk = sky_texture(nt, travel, 0.55, 2.0, 6.0)
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    sun(travel, 3.5, (1.0, 0.6, 0.32), 1.2)

    def height(X, Y):  # noqa: ANN001, ANN202
        r = np.hypot(X, Y)
        h = -0.035 * np.maximum(Y - 4.0, 0.0) + fbm2(X / 9, Y / 9, 3) * 0.12 * np.clip((r - 3.2) / 3.0, 0, 1)
        dunes = np.clip((-Y - 12.0) / 40.0, 0, 1) * (2.5 + fbm2(X / 30, Y / 30, 4) * 3.0)
        heads = np.clip((np.abs(X) - 120.0) / 260.0, 0, 1) ** 1.3 * (70 + fbm2(X / 90, Y / 90, 4) * 50) * \
            np.clip((300.0 - Y) / 250.0, 0, 1)
        return h + dunes + heads
    sand = mat_ground("sand", (0.42, 0.34, 0.25), (0.5, 0.41, 0.3), (0.37, 0.3, 0.22), 2.0, 45.0, 0.3, 0.9)
    disc_terrain("ground", 3000.0, height, sand, rings=200, seg=320)
    # the sea: dark, glossy, rippled, out to the horizon
    wm, wnt, wout = node_mat("sea")
    wb = principled(wnt, wout, (0.02, 0.07, 0.1), 0.06)
    wb.inputs["IOR"].default_value = 1.33
    mp = wnt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.4, 1.6, 1.0)
    wnt.links.new(coord(wnt), mp.inputs["Vector"])
    wn = tex_noise(wnt, 0.9, 10, 0.62, mp.outputs[0])
    bump(wnt, wn.outputs["Fac"], wb, 0.25, 0.1)
    sea = Geo().add(*box_arr(12000.0, 6000.0, 0.01), rot_mat(at=(0.0, 3000.0 + 14.0, -0.42))).obj("sea", wm, smooth=False)
    sea.visible_shadow = False
    # foam where it meets the sand
    fm = mat_simple("foam", (0.85, 0.85, 0.82), 0.6)
    g = Geo()
    for i in range(3):
        y = 16.0 + i * 1.4
        xs = np.linspace(-300, 300, 241)
        pts = np.stack([xs, y + np.sin(xs / 7 + i) * 0.6 + fbm2(xs / 15, np.full_like(xs, i), 2) * 1.5,
                        np.full_like(xs, -0.405)], 1)
        g.add(*tube(pts, 0.07 - i * 0.02, 4, False))
    g.obj("foam", fm)
    # palms along the beach and on the dunes behind
    trunk_m = mat_bark("palmbark", (0.3, 0.24, 0.18), 3.0)
    leaf_m = mat_leaf("palmleaf", (0.12, 0.22, 0.05), (0.25, 0.32, 0.08), 0.4)
    kinds = []
    for i in range(5):
        tr, cr = palm(rng, nrng, rng.uniform(7, 11), trunk_m, leaf_m)
        for o in (tr, cr):
            o.location.z = -300.0
        kinds.append((tr, cr))
    for (x, y, z, a) in scatter(rng, 260, 7.0, 260.0, height, 1.5):
        if y > 10.0 or (y > 3.0 and abs(x) < 10.0):  # (not on the wet sand, nor straight ahead)
            continue
        tr, cr = rng.choice(kinds)
        k = rng.uniform(0.8, 1.2)
        for o in (tr, cr):
            instance(o, (x, y, z - 0.1), (0, 0, a), k)
    grass_m = mat_leaf("dunegrass", (0.35, 0.33, 0.14), (0.5, 0.45, 0.2), 0.3, 0.7)
    gk = []
    for i in range(3):
        g = Geo()
        for _ in range(40):
            b = rng.uniform(0, 6.3)
            L = rng.uniform(0.25, 0.6)
            V, F = leaf(L, 0.012, 3, 0.0, 0.5)
            g.add(V, F, rot_mat(0, -rng.uniform(0.7, 1.4), b), sway=0.8)
        o = g.obj(f"grass{i}", grass_m, sway=True)
        o.location.z = -300.0
        gk.append(o)
    for (x, y, z, a) in scatter(rng, 700, 4.0, 60.0, height, 1.3):
        if y < 8.0:
            instance(rng.choice(gk), (x, y, z), (0, 0, a), rng.uniform(0.8, 1.6))
    # --- near: a round deck of boards, four torches, two palms, grass, a surfboard, driftwood ---
    deck_m = mat_planks("deck", (0.45, 0.32, 0.2), (0.38, 0.26, 0.16))
    edge_m = mat_simple("deckedge", (0.3, 0.21, 0.13), 0.7, noise=0.2, nscale=10.0)
    props = deck_disc(near, 2.7, deck_m, edge_m, 0.005, 0.12)
    pole_m = mat_bark("bamboo", (0.55, 0.45, 0.26), 4.0)
    bowl_m = mat_simple("torchbowl", (0.12, 0.09, 0.07), 0.6, noise=0.3, nscale=12.0)
    g, gb = Geo(), Geo()
    for ang in (52.0, 142.0, 218.0, 308.0):
        gx, gz = 2.35 * math.sin(math.radians(ang)), 2.35 * math.cos(math.radians(ang))
        x, y = gx, -gz
        g.add(*tube([(x, y, -0.2), (x, y, 1.6)], 0.028, 8, False))
        gb.add(*cone_arr(0.075, -0.16, 10), rot_mat(at=(x, y, 1.76)))
        gb.add(*tube([(x, y, 1.6), (x, y, 1.76)], 0.07, 10))
        point((gx, 1.85, gz), 30.0, (1.0, 0.55, 0.2), 0.08)
    props.append(g.obj("torchpoles", pole_m, near))
    props.append(gb.obj("torchbowls", bowl_m, near))
    for i, (x, y, k) in enumerate(((-3.6, 1.8, 0.95), (3.9, -1.2, 1.05))):
        tr, cr = palm(rng, nrng, 8.5 * k, trunk_m, leaf_m, near, sway=True)
        for o in (tr, cr):
            o.location = (x, y, h_at(height, x, y) - 0.1)
        props += [tr, cr]
    for i, (x, y) in enumerate(((2.9, 1.9), (-3.1, -1.6), (-1.2, 3.2), (1.6, -3.0), (3.3, -0.1))):
        props.append(instance(gk[i % 3], (x, y, h_at(height, x, y)), (0, 0, rng.uniform(0, 6.3)), 1.4, near))
    board_m = mat_simple("board", (0.88, 0.5, 0.22), 0.3)
    V, F = sphere_arr(1.0, 16, 10)
    props.append(Geo().add(V, F, rot_mat(0.1, 0.25, 0.4, at=(-2.95, 2.3, 0.85), s=(0.27, 0.05, 1.0)))
                 .obj("board", board_m, near))
    drift = mat_bark("drift", (0.55, 0.5, 0.44), 8.0)
    props.append(Geo().add(*tube(bezier((2.6, 2.4, 0.08), (3.3, 2.9, 0.2), (4.1, 3.0, 0.1), 8),
                                 np.linspace(0.11, 0.06, 8), 9)).obj("drift", drift, near))
    render_pano(sc, rid, 256, props)
    bake_props(sc, rid, props, 256)


# --- a mountain lodge's porch in the snow, at dusk -----------------------------------------------------------------------

def lodge(rid: str = "lodge") -> None:
    sc = reset(exposure=0.4, look="Medium High Contrast")
    near = collection("near")
    rng = random.Random(51)
    nrng = np.random.default_rng(51)
    travel, _to = sun_from(1.5, 150.0)  # just setting behind the lodge: the peaks ahead catch the last of it
    nt, out = world_nodes(sc)
    bg, _sk = sky_texture(nt, travel, 0.35, 1.0, 1.0)
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    sun(travel, 2.0, (1.0, 0.55, 0.45), 0.8)

    def height(X, Y):  # noqa: ANN001, ANN202
        r = np.hypot(X, Y)
        h = fbm2(X / 12, Y / 12, 3) * 0.25 * np.clip((r - 4.0) / 4.0, 0, 1)
        valley = -np.clip((Y - 9.0) / 80.0, 0, 1) ** 1.2 * 60.0
        behind = np.clip((-Y - 6.0) / 60.0, 0, 1) * 25.0
        ridge = 1.0 - np.abs(fbm2(X / 700, Y / 700, 5))
        peaks = np.clip((r - 1400.0) / 1600.0, 0, 1) ** 1.1 * (500 + ridge ** 2 * 1400)
        return h + valley + behind + peaks
    m, nt2, out2 = node_mat("snow")
    b = principled(nt2, out2, (0.82, 0.86, 0.93), 0.45)
    n1 = tex_noise(nt2, 0.05, 6, 0.6, coord(nt2))
    r1 = ramp(nt2, n1.outputs["Fac"], [(0.3, (0.75, 0.8, 0.9)), (0.7, (0.9, 0.92, 0.96))])
    nt2.links.new(r1.outputs[0], b.inputs["Base Color"])
    n2 = tex_noise(nt2, 8.0, 8, 0.6, coord(nt2))
    bump(nt2, n2.outputs["Fac"], b, 0.25, 0.05)
    # bare rock where the mountains are steep (from far off the normal is enough: rock on the faces, snow on the tops)
    geo = nt2.nodes.new("ShaderNodeNewGeometry")
    sepn = nt2.nodes.new("ShaderNodeSeparateXYZ")
    nt2.links.new(geo.outputs["Normal"], sepn.inputs[0])
    steep = ramp(nt2, sepn.outputs["Z"], [(0.55, (1.0, 1.0, 1.0)), (0.7, (0.0, 0.0, 0.0))])
    mix = nt2.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt2.links.new(steep.outputs[0], mix.inputs["Factor"])
    nt2.links.new(r1.outputs[0], mix.inputs["A"])
    mix.inputs["B"].default_value = (0.12, 0.11, 0.11, 1.0)
    nt2.links.new(mix.outputs["Result"], b.inputs["Base Color"])
    disc_terrain("ground", 6000.0, height, m, rings=240, seg=400)
    # firs: dark tiers with snow on them
    fir_m = mat_simple("fir", (0.03, 0.07, 0.04), 0.8, noise=0.3, nscale=6.0)
    snowcap = mat_simple("firsnow", (0.85, 0.88, 0.95), 0.5)
    kinds = []
    for i in range(4):
        h = rng.uniform(7, 13)
        g, s = Geo(), Geo()
        g.add(*tube([(0, 0, 0), (0, 0, h * 0.3)], h * 0.025, 6))
        for k in range(11):
            z0 = h * (0.1 + 0.8 * k / 11)
            rr = h * 0.28 * (1 - k / 11.5) + 0.15
            hh = h * 0.2
            g.add(*cone_arr(rr, hh, 16, nrng, 0.3, 0.4), rot_mat(rz=rng.uniform(0, 6), at=(0, 0, z0)))
            s.add(*cone_arr(rr * 0.8, hh * 0.72, 14, nrng, 0.1, 0.1), rot_mat(rz=rng.uniform(0, 6), at=(0, 0, z0 + hh * 0.3)))
        a_, b_ = g.obj(f"fir{i}", fir_m, smooth=False), s.obj(f"firsnow{i}", snowcap, smooth=False)
        a_.location.z = b_.location.z = -400.0
        kinds.append((a_, b_))
    for (x, y, z, a) in scatter(rng, 1100, 15.0, 1800.0, height, 1.6):
        if z > 700.0 or (y > 0 and abs(x) < 0.7 * y + 10.0 and y < 300.0):  # (below the tree line; the valley clear)
            continue
        k = rng.uniform(0.7, 1.3) * (1 + math.hypot(x, y) / 600)
        for o in rng.choice(kinds):
            instance(o, (x, y, z - 0.2), (0, 0, a), k)
    # --- near: the porch (boards, posts, rail, ceiling, the lodge's log wall with lit windows), firewood, snow drifts
    deck_m = mat_planks("porch", (0.36, 0.25, 0.16), (0.3, 0.2, 0.12), 2.4, 0.16)
    wood = mat_simple("timber", (0.33, 0.22, 0.13), 0.7, noise=0.25, nscale=9.0, bumpk=0.2)
    logs, lnt, lout = node_mat("logs")
    lb = principled(lnt, lout, (0.35, 0.22, 0.12), 0.75)
    wav = lnt.nodes.new("ShaderNodeTexWave")
    wav.bands_direction = "Z"
    wav.inputs["Scale"].default_value = 1.6
    wav.inputs["Distortion"].default_value = 0.6
    lnt.links.new(coord(lnt), wav.inputs["Vector"])
    lr = ramp(lnt, wav.outputs["Fac"], [(0.05, (0.06, 0.04, 0.02)), (0.25, (0.3, 0.19, 0.1)), (0.8, (0.42, 0.28, 0.15))])
    lnt.links.new(lr.outputs[0], lb.inputs["Base Color"])
    bump(lnt, wav.outputs["Fac"], lb, 0.8, 0.05)
    snow_m = mat_simple("drift", (0.85, 0.88, 0.95), 0.45, noise=0.05, nscale=4.0, bumpk=0.1)
    window = mat_simple("window", (1.0, 0.75, 0.4), 0.2, emit=(1.0, 0.62, 0.3), emit_k=6.0)
    props = []
    props.append(Geo().add(*box_arr(6.6, 6.8, 0.12), rot_mat(at=(0, 0.1, -0.06))).obj("porch", deck_m, near, False))
    g = Geo()
    for (x, y) in ((-3.15, 3.35), (3.15, 3.35), (-3.15, 0.0), (3.15, 0.0)):
        g.add(*box_arr(0.16, 0.16, 2.8), rot_mat(at=(x, y, 1.4)))
    for y in (3.35,):  # rails: across the front and down both sides
        for z in (0.42, 0.95):
            g.add(*box_arr(6.3, 0.07, 0.08), rot_mat(at=(0, y, z)))
    for x in (-3.15, 3.15):
        for z in (0.42, 0.95):
            g.add(*box_arr(0.07, 6.5, 0.08), rot_mat(at=(x, 0.1, z)))
    for i in range(25):
        x = -3.0 + i * 0.25
        g.add(*box_arr(0.04, 0.04, 0.55), rot_mat(at=(x, 3.35, 0.68)))
    for x in (-3.15, 3.15):
        for i in range(26):
            g.add(*box_arr(0.04, 0.04, 0.55), rot_mat(at=(x, -3.0 + i * 0.25, 0.68)))
    g.add(*box_arr(7.0, 7.2, 0.1), rot_mat(at=(0, 0.1, 2.85)))  # the ceiling
    g.add(*box_arr(0.2, 7.2, 0.22), rot_mat(at=(0, 0.1, 2.69)))  # its beam (the lamp hangs from it)
    props.append(g.obj("porchframe", wood, near, False))
    s = Geo()
    s.add(*box_arr(6.3, 0.14, 0.07), rot_mat(at=(0, 3.35, 1.02)))
    for x in (-3.15, 3.15):
        s.add(*box_arr(0.14, 6.5, 0.07), rot_mat(at=(x, 0.1, 1.02)))
    s.add(*box_arr(7.4, 7.6, 0.25), rot_mat(0.0, 0.0, 0.0, at=(0, 0.1, 3.03)))  # snow on the roof
    for (x, y, r_) in ((-3.9, 2.2, 0.9), (3.8, 1.4, 1.1), (0.5, 4.3, 1.2), (-2.0, 4.1, 0.8), (4.1, -2.2, 1.0)):
        V, F = sphere_arr(1.0, 14, 8)
        s.add(V, F, rot_mat(at=(x, y, h_at(height, x, y) - 0.15), s=(r_, r_ * 1.3, 0.35)))
    props.append(s.obj("snowdrifts", snow_m, near))
    props.append(Geo().add(*box_arr(7.0, 0.35, 3.0), rot_mat(at=(0, -3.45, 1.5))).obj("wall", logs, near, False))
    w = Geo()
    for x in (-1.6, 1.6):
        w.add(*box_arr(0.9, 0.05, 1.0), rot_mat(at=(x, -3.26, 1.45)))
    props.append(w.obj("windows", window, near, False))
    f = Geo()
    for row in range(5):
        for k in range(9):
            x = -3.0 + 0.11 + k * 0.17 + (row % 2) * 0.08
            z = 0.08 + row * 0.15
            f.add(*tube([(x, -3.15, z), (x, -2.6, z)], 0.07, 7))
    props.append(f.obj("firewood", wood, near))
    point((0.0, 1.2, 3.2), 60.0, (1.0, 0.6, 0.3), 0.4)  # light from the windows behind
    lamp = bpy.data.lights.new("lamp", "SPOT")
    lamp.energy = 120.0
    lamp.color = (1.0, 0.78, 0.55)
    lamp.spot_size = math.radians(150)
    lamp.shadow_soft_size = 0.12
    lo = bpy.data.objects.new("lamp", lamp)
    lo.location = G(0.0, 1.72, 0.0)
    sc.collection.objects.link(lo)
    render_pano(sc, rid, 256, props)
    bake_props(sc, rid, props, 256)


# --- a desert canyon at night ---------------------------------------------------------------------------------------------

def canyon(rid: str = "canyon") -> None:
    sc = reset(exposure=0.6, look="Medium High Contrast")
    near = collection("near")
    rng = random.Random(77)
    nrng = np.random.default_rng(77)
    travel, to_moon = sun_from(38.0, 25.0)  # the moon ahead and to the right, over the canyon wall
    nt, out = world_nodes(sc)
    bg = nt.nodes.new("ShaderNodeBackground")
    st = stars(nt, 0.04, 300.0, 4.0)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    sky = ramp(nt, sep.outputs["Z"], [(0.5, (0.035, 0.045, 0.09)), (0.75, (0.008, 0.012, 0.035))])
    add = nt.nodes.new("ShaderNodeMix")
    add.data_type = "RGBA"
    add.blend_type = "ADD"
    add.inputs["Factor"].default_value = 1.0
    nt.links.new(sky.outputs[0], add.inputs["A"])
    nt.links.new(st, add.inputs["B"])
    nt.links.new(add.outputs["Result"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    sun(travel, 0.6, (0.62, 0.72, 1.0), 0.6)
    mm = mat_simple("moonface", (0.8, 0.8, 0.78), 0.9, emit=(0.85, 0.88, 0.95), emit_k=3.0)
    md = Vector(G(*to_moon)).normalized()
    V, F = sphere_arr(1.0, 24, 12)
    moon_o = Geo().add(V, F).obj("moonball", mm)
    moon_o.location = md * 3000.0 + Vector((0, 0, EYE))
    moon_o.scale = (3000.0 * 0.012,) * 3
    moon_o.visible_shadow = False

    def terrace(h, step):  # noqa: ANN001, ANN202
        t = h / step
        return (np.floor(t) + np.clip((t - np.floor(t) - 0.75) / 0.25, 0, 1) ** 2) * step

    def height(X, Y):  # noqa: ANN001, ANN202
        r = np.hypot(X, Y)
        yc = 22.0 * np.sin(X / 70.0)
        d = np.abs(Y - yc)
        walls = np.clip((d - 28.0) / 10.0, 0, 1) * (24.0 + fbm2(X / 40, Y / 40, 4) * 14.0)
        mesas = np.clip((r - 350.0) / 150.0, 0, 1) * np.clip(fbm2(X / 260, Y / 260, 3) * 3.0 + 0.6, 0, 1) * 110.0
        floor = fbm2(X / 10, Y / 10, 3) * 0.3 * np.clip((r - 3.5) / 4.0, 0, 1)
        raw = np.maximum(walls, mesas)
        return 0.5 * raw + 0.5 * terrace(raw, 5.0) + floor
    m, nt2, out2 = node_mat("redrock")
    b = principled(nt2, out2, (0.5, 0.25, 0.14), 0.9)
    oc = coord(nt2, "Object")
    wv = nt2.nodes.new("ShaderNodeTexWave")
    wv.bands_direction = "Z"
    wv.inputs["Scale"].default_value = 0.08
    wv.inputs["Distortion"].default_value = 2.5
    wv.inputs["Detail"].default_value = 4.0
    nt2.links.new(oc, wv.inputs["Vector"])
    strata = ramp(nt2, wv.outputs["Fac"], [(0.2, (0.42, 0.18, 0.09)), (0.45, (0.62, 0.33, 0.18)),
                                          (0.7, (0.5, 0.24, 0.12)), (0.9, (0.7, 0.45, 0.28))])
    sepz = nt2.nodes.new("ShaderNodeSeparateXYZ")
    mp = nt2.nodes.new("ShaderNodeMapping")  # (the ramp takes 0..1: z over 50 m)
    mp.inputs["Scale"].default_value = (1.0, 1.0, 0.02)
    nt2.links.new(oc, mp.inputs["Vector"])
    nt2.links.new(mp.outputs[0], sepz.inputs[0])
    low = ramp(nt2, sepz.outputs["Z"], [(0.0, (1.0, 1.0, 1.0)), (0.02, (0.0, 0.0, 0.0))])  # (sand below a metre or so)
    mx = nt2.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    nt2.links.new(low.outputs[0], mx.inputs["Factor"])
    nt2.links.new(strata.outputs[0], mx.inputs["A"])
    mx.inputs["B"].default_value = (0.55, 0.36, 0.24, 1.0)
    nt2.links.new(mx.outputs["Result"], b.inputs["Base Color"])
    n2 = tex_noise(nt2, 2.0, 8, 0.65, oc)
    bump(nt2, n2.outputs["Fac"], b, 0.6, 0.3)
    disc_terrain("ground", 3000.0, height, m, rings=260, seg=420)
    rock_m = mat_simple("boulder", (0.45, 0.22, 0.12), 0.9, noise=0.35, nscale=3.0, bumpk=0.4)
    kinds = [rock_mesh(f"rock{i}", 70 + i, 1.0, rng.uniform(0.5, 0.85), 0.4, 3, rock_m) for i in range(6)]
    for k in kinds:
        k.location.z = -300.0
    for (x, y, z, a) in scatter(rng, 500, 4.5, 140.0, height, 1.8):
        big = rng.random() < 0.08 and math.hypot(x, y) > 15.0
        s = rng.uniform(0.8, 3.0) if big else rng.uniform(0.1, 0.4) * (1 + math.hypot(x, y) / 25)
        instance(rng.choice(kinds), (x, y, z - 0.2 * s), (0, 0, a), s)
    cact_m = mat_simple("cactus", (0.13, 0.22, 0.1), 0.6, noise=0.2, nscale=30.0, bumpk=0.3)
    cacti = []
    for i in range(3):
        g = Geo()
        h = rng.uniform(2.5, 4.5)
        g.add(*tube([(0, 0, 0), (0, 0, h)], 0.16, 12))
        for k in range(rng.randint(1, 3)):
            a = rng.uniform(0, 6.3)
            z0 = rng.uniform(0.9, h * 0.6)
            d = np.array([math.cos(a), math.sin(a), 0.0])
            g.add(*tube(bezier(d * 0.05 + [0, 0, z0], d * 0.55 + [0, 0, z0 - 0.05], d * 0.55 + [0, 0, z0 + 1.0], 9),
                        0.1, 10))
        o = g.obj(f"cactus{i}", cact_m)
        o.location.z = -300.0
        cacti.append(o)
    bush_m = mat_simple("scrub", (0.22, 0.24, 0.16), 0.9, noise=0.3, nscale=8.0, bumpk=0.3)
    bush = rock_mesh("bush", 99, 1.0, 0.6, 0.6, 2, bush_m)
    bush.location.z = -300.0
    for (x, y, z, a) in scatter(rng, 360, 5.0, 120.0, height, 1.5):
        if h_at(height, x, y) > 1.0:
            continue
        if rng.random() < 0.25:
            instance(rng.choice(cacti), (x, y, z - 0.05), (0, 0, a), rng.uniform(0.8, 1.3))
        else:
            instance(bush, (x, y, z), (0, 0, a), rng.uniform(0.25, 0.6))
    # --- near: the campfire in its ring of stones, logs to sit on, the lantern on its pole, two cacti, boulders ---
    props = []
    fx_, fz_ = -2.1, -1.3  # (game axes: ahead and to the left)
    fx, fy = fx_, -fz_
    for k in range(11):
        a = k * 2 * math.pi / 11
        props.append(instance(kinds[k % 6], (fx + math.cos(a) * 0.42, fy + math.sin(a) * 0.42, 0.02),
                              (0, 0, rng.uniform(0, 6)), (0.13, 0.11, 0.1), near))
    char = mat_simple("charred", (0.05, 0.04, 0.035), 0.9, emit=(1.0, 0.3, 0.05), emit_k=0.6)
    g = Geo()
    for k in range(4):
        a = k * math.pi / 2 + 0.4
        d = np.array([math.cos(a), math.sin(a), 0.0])
        g.add(*tube([(fx, fy, 0.25) + d * 0.02, (fx, fy, 0.03) + d * 0.32], 0.045, 7))
    V, F = sphere_arr(0.22, 12, 6)
    g.add(V, F, rot_mat(at=(fx, fy, 0.0), s=(1.0, 1.0, 0.25)))
    props.append(g.obj("embers", char, near))
    seat_m = mat_bark("seatlog", (0.38, 0.28, 0.18), 5.0)
    props.append(Geo().add(*tube([(fx - 0.9, fy + 1.3, 0.18), (fx + 0.6, fy + 1.6, 0.18)], 0.18, 12))
                 .obj("seatlog", seat_m, near))
    pole_m = mat_bark("polewood", (0.4, 0.3, 0.2), 10.0)
    props += hanging_lantern(near, pole_m, base=(1.15, 1.15, -0.3), bend=(0.85, 0.85, 2.6))
    for i, (x, y, k) in enumerate(((3.4, 2.2, 1.0), (-3.6, -2.4, 0.85))):
        props.append(instance(cacti[i], (x, y, 0.0), (0, 0, rng.uniform(0, 6.3)), k, near))
    for i, (x, y, s) in enumerate(((3.6, -1.2, 0.7), (-3.4, 1.0, 0.55), (1.2, 3.8, 0.9))):
        props.append(instance(kinds[i], (x, y, -0.1), (0, 0, rng.uniform(0, 6)), s, near))
    point((fx_, 0.45, fz_), 90.0, (1.0, 0.5, 0.18), 0.25)  # the fire
    point((0.0, 1.78, 0.0), 45.0, (1.0, 0.72, 0.4), 0.06)  # the lantern
    render_pano(sc, rid, 256, props)
    bake_props(sc, rid, props, 256)


BUILD = {"moon": moon, "reef": reef, "jungle": jungle, "beach": beach, "lodge": lodge, "canyon": canyon}


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    ids = [a for a in ARGV[1:] if a in BUILD] or list(BUILD)
    for rid in ids:
        BUILD[rid](rid)
