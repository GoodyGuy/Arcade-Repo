"""The 3D view of EUCHRE, drawn by the graphics card (OpenGL 3.3 through Qt's own classes) at the window's own
resolution into an image the widget paints (the HUD is painted over it by QPainter).

The room, the table, the chairs and the lamp are meshes made in Blender (assets/src): flat-coloured triangles with
baked occlusion and a surface kind, from which the fragment shader draws wood grain, floor boards, wallpaper, knit
ribs, plaid, stripes, dots and so on, so every line stays sharp at any size. The players are put together from
Blender-made modules while the game runs (avatar.py) and handed over as rows (``Frame.sources``; uploaded once each,
the last few dozen kept); each is rigid parts posed by one matrix a frame. The cards are instanced quads reading one layered texture of every face, the back, the trump
tokens and the dealer's chip (cardart.py), with their smaller copies and anisotropic filtering so the indices stay crisp
when a card lies flat across the table.

The light is the pendant lamp over the table: a point light whose shade lets it out downward, with soft shadows (a
picture of distances from the lamp, made each frame since the players move), the warm bounce off the lit table onto
faces and hands, the small lamp on the sideboard and a little moonlight from the window. The scene is drawn in high
range and finished in one pass: bloom, a soft shoulder, darker corners. ``quality`` (0 low, 1 medium, 2 high) picks
the shadow's size and softness, the anti-aliasing and the bloom. The picture is drawn upside down on purpose so it can
be read back without a flip."""

from __future__ import annotations

import json
import logging
import math
import time
from pathlib import Path

import numpy as np
from PySide6.QtGui import QImage, QOffscreenSurface, QOpenGLContext, QOpenGLExtraFunctions, QSurfaceFormat
from PySide6.QtOpenGL import (QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat, QOpenGLShader,
                              QOpenGLShaderProgram, QOpenGLTexture, QOpenGLVertexArrayObject)

from . import cardart, rooms

log = logging.getLogger(__name__)
F32 = np.float32
ASSETS = Path(__file__).parent / "assets"

GL_TRIANGLES, GL_TRIANGLE_STRIP, GL_FLOAT = 0x0004, 0x0005, 0x1406
GL_DEPTH_TEST, GL_CULL_FACE, GL_BLEND, GL_SAMPLE_ALPHA_TO_COVERAGE = 0x0B71, 0x0B44, 0x0BE2, 0x809E
GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT, GL_LESS, GL_LEQUAL = 0x4000, 0x0100, 0x0201, 0x0203
GL_RGB8, GL_R32F, GL_RGBA32F, GL_RGBA16F = 0x8051, 0x822E, 0x8814, 0x881A
GL_TEXTURE_2D, GL_TEXTURE0, GL_LINEAR, GL_CLAMP_TO_EDGE = 0x0DE1, 0x84C0, 0x2601, 0x812F
GL_TEXTURE_MAG_FILTER, GL_TEXTURE_MIN_FILTER, GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T = 0x2800, 0x2801, 0x2802, 0x2803
GL_MAX_SAMPLES = 0x8D57
GL_ALWAYS, GL_ONE, GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA = 0x0207, 1, 0x0302, 0x0303
PANO_EYE = 1.2  # m: where the places' panoramas were seen from (above the table's centre)
DOME = 14.0  # m: what stands up out of a panorama's ground is laid on a dome this far out

QUALITY = (
    {"name": "Low", "shadow": 1024, "samples": 0, "bloom": False, "aniso": 4.0, "taps": 4},
    {"name": "Medium", "shadow": 2048, "samples": 4, "bloom": True, "aniso": 8.0, "taps": 8},
    {"name": "High", "shadow": 2048, "samples": 8, "bloom": True, "aniso": 16.0, "taps": 12},
)
MESHES = ("room", "table", "chair", "lamp")  # the players are made from avatar.py's parts (``set_mesh``)
DYN_KEEP = 40  # players' meshes kept on the graphics card (the least used go first)
STRIDE = 12  # floats a corner: position 3, normal 3, colour 3, occlusion, kind, part
LAMP = (0.0, 1.72, 0.0)  # the bulb (the lamp's mesh is raised to put it there)
LAMP_RAISE = LAMP[1] - 1.645
SIDE_LAMP = (3.15, 1.31, -0.65)
FAR = 4.0  # m: the lamp's distance picture reaches this far
IDENT = np.eye(4, dtype=F32).reshape(-1)


def load_mesh(name: str) -> tuple:
    """(rows, part names, meta) of a mesh, or None when its file is missing or broken."""
    try:
        with np.load(ASSETS / f"{name}.npz", allow_pickle=False) as z:
            pos = z["pos"].astype(F32)
            v = np.empty((len(pos), STRIDE), F32)
            v[:, 0:3] = pos
            v[:, 3:6] = z["nrm"].astype(F32) / 127.0
            v[:, 6:9] = z["col"].astype(F32) / 255.0
            v[:, 9] = z["ao"].astype(F32) / 255.0
            v[:, 10] = z["kind"]
            v[:, 11] = z["part"]
            return v, [str(p) for p in z["parts"]], json.loads(str(z["meta"])) if "meta" in z else {}
    except (OSError, KeyError, ValueError):
        log.warning("Euchre: the mesh %s could not be read", name, exc_info=True)
        return None


class Frame:
    """What to draw: meshes as (name, part matrices (16 floats a part, row by row, one float32 array), tint (r, g, b),
    shade 0..1), cards as rows of 16 floats (centre 3, front layer, half-width vector 3, back layer, half-height
    vector 3, brightness, highlight, lift, 0, 0), the camera (eye, right, up, forward unit vectors, vertical field of
    view in radians)."""

    def __init__(self) -> None:
        self.meshes: list = []
        self.cards = np.zeros((0, 16), F32)
        self.eye = np.array([0.0, 1.2, 0.98])
        self.R = np.array([1.0, 0.0, 0.0])
        self.U = np.array([0.0, 1.0, 0.0])
        self.F = np.array([0.0, 0.0, -1.0])
        self.fov = math.radians(60)
        self.vignette = 0.9
        self.fill = 1.0  # the room's fill light (ambient and bounce), x
        self.time = 0.0
        self.sources: dict = {}  # mesh key -> rows, for the players' meshes the renderer may not have yet
        self.room = rooms.DEFAULT  # where the table is (rooms.py)
        self.side_k = 1.0  # the side light now (a fire flickers)
        self.fx = np.zeros((0, 8), F32)  # small moving touches: centre 3, size (<0: a bubble's ring), r, g, b, a
        self.fx_glow = np.zeros((0, 8), F32)  # ... the same, added as light (fireflies, sparks, a beacon)
        self.lift = 0.0  # m what hangs over the table is drawn raised (the view from above)


# --- shaders ------------------------------------------------------------------------------------------------------------

_LIGHT = """
uniform vec3 u_eye; uniform vec3 u_lamp; uniform vec3 u_lamp_col; uniform vec3 u_side; uniform vec3 u_side_col;
uniform vec3 u_moon_dir; uniform vec3 u_moon_col; uniform vec3 u_amb_hi; uniform vec3 u_amb_lo; uniform vec3 u_bounce;
uniform mat4 u_light; uniform sampler2D u_shadow; uniform float u_shadow_on; uniform float u_stx; uniform int u_taps;
uniform float u_far; uniform float u_point; uniform float u_spot; uniform float u_sh_floor; uniform float u_time;
uniform sampler2D u_env; uniform float u_env_k; uniform float u_caustic; uniform float u_dapple; uniform vec4 u_fog;
const vec2 POIS[12] = vec2[](vec2(-0.326, -0.406), vec2(-0.840, -0.074), vec2(-0.696, 0.457), vec2(-0.203, 0.621),
    vec2(0.962, -0.195), vec2(0.473, -0.480), vec2(0.519, 0.767), vec2(0.185, -0.893), vec2(0.507, 0.064),
    vec2(0.896, 0.412), vec2(-0.322, -0.933), vec2(-0.792, -0.598));
float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float vnoise(vec2 p) {
    vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float shadow(vec3 p, vec3 n) {
    if (u_shadow_on < 0.5) return 1.0;
    vec3 L = u_lamp - p;
    float d = length(L);
    vec4 q = u_light * vec4(p + n * 0.003, 1.0);
    if (q.w <= 0.0) return 1.0;
    vec2 uv = q.xy / q.w * 0.5 + 0.5;
    if (any(lessThan(uv, vec2(0.002))) || any(greaterThan(uv, vec2(0.998)))) return 1.0;
    float ref = (d - 0.006 - 0.012 * (1.0 - abs(dot(n, L / d)))) / u_far;
    float rot = hash(gl_FragCoord.xy) * 6.2832;
    mat2 R = mat2(cos(rot), sin(rot), -sin(rot), cos(rot));
    float lit = 0.0;
    for (int i = 0; i < u_taps; i++) lit += step(ref, texture(u_shadow, uv + R * POIS[i] * u_stx * 2.6).r);
    return lit / float(u_taps);
}
vec2 equi(vec3 d) {  // a direction's place in a panorama (Blender's equirectangular, its top row first)
    return vec2(0.5 + atan(d.x, -d.z) * 0.15915494, acos(clamp(d.y, -1.0, 1.0)) * 0.31830989);
}
float caustic(vec3 p) {  // the light under water, gathered into moving lines by the waves above
    vec2 q = p.xz * 2.2 + p.y * 0.6;
    float t = u_time * 0.5;
    vec2 w = q + vec2(sin(q.y * 1.7 + t), sin(q.x * 1.3 - t * 1.2)) * 0.6;
    w += vec2(sin(w.y * 2.3 - t * 0.7), sin(w.x * 2.1 + t * 0.9)) * 0.35;
    float c = abs(sin(w.x * 2.4) + sin(w.y * 2.4)) * 0.5;
    return 0.55 + 1.6 * pow(1.0 - min(c, 1.0), 5.0);
}
float dapple(vec3 p) {  // light through leaves
    vec2 q = p.xz * 2.5 + vec2(u_time * 0.03, 0.0);
    float v = vnoise(q) * 0.65 + vnoise(q * 2.3 + 5.0) * 0.35;
    return smoothstep(0.42, 0.62, v) * 1.6;
}
vec3 fogged(vec3 c, vec3 p) {
    return u_fog.w > 0.0 ? mix(c, u_fog.rgb, 1.0 - exp(-length(u_eye - p) * u_fog.w)) : c;
}
float spot(vec3 Ld) { return mix(0.05, 1.0, smoothstep(0.12, 0.56, Ld.y)); }  // the shade lets the light out below
vec3 key_dir(vec3 p, out float att) {  // toward the key light, and how much of it arrives
    if (u_point < 0.5) {  // the sun (or the moon): far away, the same everywhere
        att = 1.0;
        return normalize(u_lamp - vec3(0.0, 0.75, 0.0));
    }
    vec3 L = u_lamp - p;
    float d2 = dot(L, L);
    vec3 Ld = L * inversesqrt(d2);
    att = (u_spot > 0.5 ? spot(Ld) : 1.0) / (0.35 + d2 * 0.9);
    return Ld;
}
vec3 lighting(vec3 p, vec3 n, float ao, float wrap, float sh) {
    float att;
    vec3 Ld = key_dir(p, att);
    float ndl = dot(n, Ld);
    float diff = max((ndl + wrap) / (1.0 + wrap), 0.0);
    vec3 c = u_lamp_col * diff * att * mix(u_sh_floor, 1.0, sh);
    if (u_caustic > 0.0) c *= mix(1.0, caustic(p), u_caustic);
    vec3 S = u_side - p;
    float s2 = dot(S, S);
    c += u_side_col * max((dot(n, S * inversesqrt(s2)) + wrap) / (1.0 + wrap), 0.0) / (0.4 + s2 * 1.1);
    c += u_moon_col * max(dot(n, -u_moon_dir), 0.0) * (u_dapple > 0.0 ? mix(1.0, dapple(p), u_dapple) : 1.0);
    vec3 amb = mix(u_amb_lo, u_amb_hi, n.y * 0.5 + 0.5);
    if (u_env_k > 0.0) amb += textureLod(u_env, equi(n), 8.5).rgb * u_env_k;  // the place's own light all round
    float near = smoothstep(1.3, 0.45, length(p.xz)) * smoothstep(1.7, 0.95, p.y) * smoothstep(0.7, 0.82, p.y);
    amb += u_bounce * max(-n.y * 0.8 + 0.2, 0.0) * near;  // the lit table throws warm light up onto faces and hands
    return c + amb * ao;
}
vec3 gloss(vec3 p, vec3 n, float pw, float sh) {
    float att;
    vec3 Ld = key_dir(p, att);
    vec3 H = normalize(Ld + normalize(u_eye - p));
    return u_lamp_col * pow(max(dot(n, H), 0.0), pw) * att * sh * max(dot(n, Ld), 0.0) * (pw + 8.0) / 60.0;
}
"""

_MESH_VS = """#version 330 core
layout(location = 0) in vec3 a_pos; layout(location = 1) in vec3 a_nrm; layout(location = 2) in vec3 a_col;
layout(location = 3) in vec3 a_k;
uniform mat4 u_vp; uniform mat4 u_b[9];
out vec3 v_pos; out vec3 v_nrm; out vec3 v_col; out vec3 v_lp; out float v_ao; flat out int v_kind;
void main() {
    mat4 M = u_b[int(a_k.z + 0.5)];
    vec3 p = (M * vec4(a_pos, 1.0)).xyz;
    v_pos = p; v_nrm = mat3(M) * a_nrm; v_col = a_col; v_lp = a_pos; v_ao = a_k.x; v_kind = int(a_k.y + 0.5);
    gl_Position = u_vp * vec4(p, 1.0);
}
"""
_MESH_FS = "#version 330 core\n" + _LIGHT + """
in vec3 v_pos; in vec3 v_nrm; in vec3 v_col; in vec3 v_lp; in float v_ao; flat in int v_kind;
uniform vec3 u_tint; uniform float u_dim; uniform vec3 u_col2;
out vec4 o;
// surface kinds (assets/src/kit.py; the two patterns of tops last)
const int MATTE = 0, WOOD = 1, SKIN = 2, CLOTH = 3, KNIT = 4, PLAID = 5, METAL = 6, GLOW = 7, PAPER = 8, FLOOR = 9,
          GLOSS = 10, HAIR = 11, SHADE = 12, DARKWOOD = 13, STRIPES = 14, DOTS = 15;
vec3 night(vec3 q) {  // the window: a deep blue sky, a few stars, the moon low on the right
    vec2 s = vec2(q.x, q.y);
    vec3 c = mix(vec3(0.05, 0.08, 0.16), vec3(0.015, 0.025, 0.07), smoothstep(1.0, 2.5, s.y));
    vec2 g = floor(s * 60.0);
    c += vec3(0.9, 0.9, 1.0) * step(0.985, hash(g)) * smoothstep(0.35, 0.0, length(fract(s * 60.0) - 0.5))
        * (0.6 + 0.4 * sin(u_time * 1.7 + hash(g + 3.0) * 30.0));
    float m = length(s - vec2(0.38, 2.22));
    c += vec3(0.95, 0.93, 0.8) * (smoothstep(0.062, 0.056, m) * 1.6 + exp(-m * 9.0) * 0.25);
    c += vec3(0.1, 0.09, 0.08) * (1.0 - smoothstep(0.95, 1.25, s.y));  // the town's glow low down
    return c;
}
void main() {
    vec3 c = v_col * u_tint;
    vec3 n = normalize(v_nrm);
    vec3 V = normalize(u_eye - v_pos);
    if (dot(n, V) < -0.25) n = -n;
    int k = v_kind;
    vec3 q = v_lp;
    if (k == GLOW) {
        o = vec4(c.b > c.r * 1.8 ? night(q) : c * 2.6, 1.0);
        return;
    }
    float wrap = 0.0, sp = 0.0, pw = 24.0, ao = v_ao;
    if (k == WOOD || k == DARKWOOD || k == FLOOR) {
        vec2 g = abs(n.y) > 0.7 ? q.xz : vec2(q.y, q.x + q.z);
        if (k == FLOOR) {  // boards along x, 14 cm wide, their ends staggered
            float row = floor(g.y / 0.14);
            float len = g.x + hash(vec2(row, 1.0)) * 3.0;
            float seg = floor(len / 1.3);
            c *= 0.84 + 0.3 * hash(vec2(row, seg));
            float e = min(fract(g.y / 0.14), 1.0 - fract(g.y / 0.14)) * 0.14;
            float e2 = min(fract(len / 1.3), 1.0 - fract(len / 1.3)) * 1.3;
            c *= mix(0.45, 1.0, smoothstep(0.0, 0.004, min(e, e2)));
            g += vec2(seg * 7.0, row * 3.0);
        }
        float w = g.y * 90.0 + vnoise(vec2(g.x * 1.5, g.y * 4.0)) * 6.0;
        float grain = smoothstep(0.2, 0.8, vnoise(vec2(g.x * 1.2, w)));
        float fine = vnoise(vec2(g.x * 40.0, g.y * 600.0));
        c *= 0.88 + 0.16 * grain + 0.07 * fine;
        sp = k == DARKWOOD ? 0.35 : 0.5; pw = 40.0;
    } else if (k == PAPER) {  // wallpaper: soft stripes and a small sprig between them
        float s = abs(n.x) > 0.5 ? q.z : q.x;
        float st = smoothstep(0.02, 0.025, abs(fract(s / 0.16) - 0.5) * 0.16);
        c *= mix(1.08, 1.0, st);
        vec2 cell = vec2(fract(s / 0.16 + 0.5), fract(q.y / 0.2 + hash(vec2(floor(s / 0.16), 2.0)) * 0.0)) - 0.5;
        float dot_ = smoothstep(0.12, 0.08, length(cell * vec2(1.0, 0.75)));
        c = mix(c, vec3(0.62, 0.5, 0.3), dot_ * 0.35);
        c *= 0.95 + 0.05 * vnoise(q.xy * 40.0 + q.z * 40.0);
    } else if (k == KNIT) {  // ribs down the body, rows of stitches
        float a = atan(q.x, q.z);
        float rib = abs(sin(a * 38.0 + q.y * 3.0));
        float row = abs(sin(q.y * 420.0 + rib * 1.4));
        c *= 0.8 + 0.16 * rib + 0.08 * row;
        wrap = 0.25;
    } else if (k == PLAID) {  // a check of the top's two colours with thin light lines
        float a = step(0.5, fract(q.x * 13.0 + 0.25)), b = step(0.5, fract(q.y * 13.0));
        c = a * b > 0.5 ? mix(c, u_col2, 0.8) : (a + b > 0.5 ? mix(c, u_col2, 0.42) : c);
        float line = max(smoothstep(0.03, 0.0, abs(fract(q.x * 26.0) - 0.5)), smoothstep(0.03, 0.0, abs(fract(q.y * 26.0) - 0.5)));
        c = mix(c, vec3(0.75, 0.62, 0.42), line * 0.25);
        c *= 0.93 + 0.07 * vnoise(q.xy * 500.0);
        wrap = 0.2;
    } else if (k == STRIPES) {  // bands of the second colour round the body and the sleeves
        float f = abs(fract(q.y * 15.0) - 0.5);
        c = mix(c, u_col2, smoothstep(0.2, 0.17, f));
        c *= 0.93 + 0.07 * vnoise(q.xy * 600.0 + q.z * 300.0);
        wrap = 0.2;
    } else if (k == DOTS) {  // dots of the second colour
        vec3 g = q * 24.0;
        g.x += floor(g.y) * 0.5;
        c = mix(c, u_col2, smoothstep(0.3, 0.25, length(fract(g) - 0.5)));
        c *= 0.93 + 0.07 * vnoise(q.xy * 600.0 + q.z * 300.0);
        wrap = 0.2;
    } else if (k == CLOTH) {
        c *= 0.93 + 0.07 * vnoise(q.xy * 600.0 + q.z * 300.0);
        if (abs(n.y) > 0.9) c *= 0.94 + 0.06 * vnoise(q.xz * 900.0);  // the baize's nap
        wrap = 0.2;
    } else if (k == SKIN) {
        wrap = 0.45; sp = 0.08; pw = 18.0;
    } else if (k == HAIR) {
        c *= 0.82 + 0.3 * vnoise(vec2(atan(q.x, q.z) * 14.0, q.y * 6.0));
        sp = 0.25; pw = 30.0; wrap = 0.2;
    } else if (k == GLOSS) {
        sp = 0.9; pw = 90.0;
    } else if (k == METAL) {
        sp = 1.6; pw = 55.0;
        c *= 0.75;
    } else if (k == SHADE) {  // the inside of a lit shade
        o = vec4(c * 1.9, 1.0);
        return;
    }
    float sh = shadow(v_pos, n);
    vec3 lit = c * lighting(v_pos, n, ao, wrap, sh);
    if (k == SKIN) lit += c * vec3(0.18, 0.04, 0.02) * (1.0 - sh) * 0.5;  // light through the skin's edge
    if (sp > 0.0) lit += gloss(v_pos, n, pw, sh) * sp * (k == METAL ? c * 1.5 : vec3(1.0)) * ao;
    float fres = pow(1.0 - max(dot(n, V), 0.0), 3.0);
    lit += u_moon_col * 2.0 * fres * ao * (0.4 + 0.6 * max(-n.z, 0.0));  // a rim of cool light lifts shapes off the dark
    o = vec4(fogged(lit * u_dim, v_pos), 1.0);
}
"""

_CARD_VS = """#version 330 core
layout(location = 0) in vec4 i0; layout(location = 1) in vec4 i1; layout(location = 2) in vec4 i2;
layout(location = 3) in vec4 i3;
uniform mat4 u_vp;
out vec2 v_uv; out vec3 v_pos; flat out vec3 v_n; flat out vec4 v_info; flat out float v_even;
void main() {
    float sx = float(gl_VertexID & 1) * 2.0 - 1.0, sy = float(gl_VertexID >> 1) * 2.0 - 1.0;
    vec3 p = i0.xyz + i1.xyz * sx + i2.xyz * sy;
    v_uv = vec2(sx * 0.5 + 0.5, 0.5 - sy * 0.5);
    v_pos = p; v_n = normalize(cross(i1.xyz, i2.xyz));
    v_info = vec4(i0.w, i1.w, i2.w, i3.x);
    v_even = i3.y;
    gl_Position = u_vp * vec4(p, 1.0);
}
"""
_CARD_FS = "#version 330 core\n" + _LIGHT + """
in vec2 v_uv; in vec3 v_pos; flat in vec3 v_n; flat in vec4 v_info; flat in float v_even;
uniform sampler2DArray u_cards; uniform float u_a2c;
out vec4 o;
void main() {
    vec3 V = normalize(u_eye - v_pos);
    bool front = dot(v_n, V) > 0.0;
    vec2 uv = front ? v_uv : vec2(1.0 - v_uv.x, v_uv.y);
    vec4 t = texture(u_cards, vec3(uv, front ? v_info.x : v_info.y));
    if (t.a < (u_a2c > 0.5 ? 0.02 : 0.5)) discard;
    vec3 n = front ? v_n : -v_n;
    vec3 c = t.rgb;
    float glow = v_info.w;
    if (glow > 0.0) {  // the hint: a warm band round the edge, breathing
        vec2 e = min(uv, 1.0 - uv) * vec2(1.0, 1.406);
        float band = smoothstep(0.06, 0.0, min(e.x, e.y));
        c = mix(c, vec3(1.0, 0.78, 0.25), band * glow * (0.65 + 0.35 * sin(u_time * 5.0)));
    }
    float sh = shadow(v_pos, n);
    vec3 lit = c * lighting(v_pos, n, 1.0, 0.0, sh) + gloss(v_pos, n, 60.0, sh) * 0.12;
    lit = mix(lit, c * 1.05, v_even);  // my cards held up over the lamp (the view from above): lit evenly
    lit *= v_info.z;
    if (glow > 0.0) lit += vec3(0.5, 0.32, 0.08) * glow * smoothstep(0.06, 0.0, min(min(uv.x, 1.0 - uv.x), min(uv.y, 1.0 - uv.y) * 1.406)) * 0.5;
    o = vec4(fogged(lit, v_pos), u_a2c > 0.5 ? t.a : 1.0);
}
"""

_DEPTH_MESH_VS = """#version 330 core
layout(location = 0) in vec3 a_pos; layout(location = 3) in vec3 a_k;
uniform mat4 u_vp; uniform mat4 u_b[9];
out vec3 v_pos;
void main() {
    vec3 p = (u_b[int(a_k.z + 0.5)] * vec4(a_pos, 1.0)).xyz;
    v_pos = p;
    gl_Position = u_vp * vec4(p, 1.0);
}
"""
_DEPTH_CARD_VS = """#version 330 core
layout(location = 0) in vec4 i0; layout(location = 1) in vec4 i1; layout(location = 2) in vec4 i2;
uniform mat4 u_vp;
out vec3 v_pos; out vec2 v_uv; flat out float v_layer;
void main() {
    float sx = float(gl_VertexID & 1) * 2.0 - 1.0, sy = float(gl_VertexID >> 1) * 2.0 - 1.0;
    vec3 p = i0.xyz + i1.xyz * sx + i2.xyz * sy;
    v_pos = p; v_uv = vec2(sx * 0.5 + 0.5, 0.5 - sy * 0.5); v_layer = i1.w;
    gl_Position = u_vp * vec4(p, 1.0);
}
"""
_DEPTH_FS = """#version 330 core
in vec3 v_pos; uniform vec3 u_lamp; uniform float u_far; out vec4 o;
void main() { o = vec4(length(v_pos - u_lamp) / u_far, 0.0, 0.0, 1.0); }
"""
_DEPTH_CARD_FS = """#version 330 core
in vec3 v_pos; in vec2 v_uv; flat in float v_layer; uniform vec3 u_lamp; uniform float u_far;
uniform sampler2DArray u_cards; out vec4 o;
void main() {
    if (texture(u_cards, vec3(v_uv, v_layer)).a < 0.5) discard;
    o = vec4(length(v_pos - u_lamp) / u_far, 0.0, 0.0, 1.0);
}
"""

_SKY_FS = "#version 330 core\n" + _LIGHT + """
in vec2 v_ndc; out vec4 o;
uniform mat4 u_ivp; uniform mat4 u_vp; uniform sampler2D u_pano; uniform float u_pano_k; uniform float u_glow;
uniform float u_gkey; uniform float u_dome; uniform float u_cap;
void main() {
    // the panorama: its lower half laid on the ground, its upper on a dome, both seen from where it was made
    vec4 a = u_ivp * vec4(v_ndc, -1.0, 1.0), b = u_ivp * vec4(v_ndc, 1.0, 1.0);
    vec3 p0 = a.xyz / a.w, d = normalize(b.xyz / b.w - p0);
    vec3 c0 = vec3(0.0, u_cap, 0.0);
    vec3 oc = u_eye - c0;
    float B = dot(oc, d), C = dot(oc, oc) - u_dome * u_dome;
    float t = -B + sqrt(max(B * B - C, 0.0));
    bool ground = false;
    if (d.y < -1e-4) {
        float tg = -u_eye.y / d.y;
        if (tg < t) { t = tg; ground = true; }
    }
    vec3 hit = u_eye + d * t;
    vec2 uv = equi(normalize(hit - c0));
    vec2 dx = dFdx(uv), dy = dFdy(uv);
    dx.x -= floor(dx.x + 0.5);  // (no seam where the picture's two ends meet)
    dy.x -= floor(dy.x + 0.5);
    vec3 col = textureGrad(u_pano, uv, dx, dy).rgb * u_pano_k;
    col *= 1.0 + u_glow * smoothstep(0.82, 1.0, max(col.r, max(col.g, col.b)));
    float depth = 0.99995;
    if (ground) {  // the table's and the players' shadows, and the dark under the table
        float sh = shadow(hit, vec3(0.0, 1.0, 0.0));
        col *= mix(1.0 - u_gkey * (1.0 - u_sh_floor), 1.0, sh);
        col *= mix(0.55, 1.0, smoothstep(0.25, 0.95, length(hit.xz)));
        vec4 q = u_vp * vec4(hit, 1.0);
        depth = clamp(q.z / q.w * 0.5 + 0.5, 0.0, 0.99995);
    }
    gl_FragDepth = depth;
    o = vec4(col, 1.0);
}
"""
_PLACE_VS = """#version 330 core
layout(location = 0) in vec3 a_pos; layout(location = 1) in vec3 a_nrm; layout(location = 2) in vec3 a_uvs;
uniform mat4 u_vp; uniform float u_time; uniform float u_sway; uniform float u_lift;
out vec3 v_pos; out vec3 v_nrm; out vec2 v_uv;
void main() {
    vec3 p = a_pos;
    float s = a_uvs.z * u_sway;
    if (s > 0.0) {  // leaves, fronds and weed move a little, each its own way
        float ph = dot(a_pos, vec3(1.3, 0.7, 1.9));
        p += vec3(sin(u_time * 1.1 + ph), 0.0, cos(u_time * 0.9 + ph * 1.3)) * s * 0.06
            + vec3(sin(u_time * 2.7 + ph * 2.0), sin(u_time * 2.1 + ph), 0.0) * s * 0.012;
    }
    // what hangs over the table (a lantern) is raised out of the way of the view from above, as the parlor's lamp is
    p.y += u_lift * smoothstep(1.35, 1.6, a_pos.y) * (1.0 - smoothstep(1.0, 1.4, length(a_pos.xz)));
    v_pos = p; v_nrm = a_nrm; v_uv = vec2(a_uvs.x, 1.0 - a_uvs.y);
    gl_Position = u_vp * vec4(p, 1.0);
}
"""
_PLACE_FS = "#version 330 core\n" + _LIGHT + """
in vec3 v_pos; in vec3 v_nrm; in vec2 v_uv; out vec4 o;
uniform sampler2D u_bake; uniform float u_pano_k; uniform float u_glow; uniform float u_gkey;
void main() {
    vec3 c = texture(u_bake, v_uv).rgb * u_pano_k;  // its light, baked in Blender
    c *= 1.0 + u_glow * smoothstep(0.82, 1.0, max(c.r, max(c.g, c.b)));
    vec3 n = normalize(v_nrm);
    c *= mix(1.0 - u_gkey * (1.0 - u_sh_floor), 1.0, shadow(v_pos, n));  // the table's and the players' shadows
    float floor_ = smoothstep(0.5, 0.9, n.y) * step(v_pos.y, 0.05);
    c *= mix(1.0, mix(0.55, 1.0, smoothstep(0.25, 0.95, length(v_pos.xz))), floor_);
    o = vec4(fogged(c, v_pos), 1.0);
}
"""
_FX_VS = """#version 330 core
layout(location = 0) in vec4 i0; layout(location = 1) in vec4 i1;
uniform mat4 u_vp; uniform vec3 u_R; uniform vec3 u_U;
out vec2 v_q; out vec4 v_col; out vec3 v_pos; flat out float v_ring;
void main() {
    float sx = float(gl_VertexID & 1) * 2.0 - 1.0, sy = float(gl_VertexID >> 1) * 2.0 - 1.0;
    vec3 p = i0.xyz + (u_R * sx + u_U * sy) * abs(i0.w);
    v_q = vec2(sx, sy); v_col = i1; v_pos = p; v_ring = i0.w < 0.0 ? 1.0 : 0.0;
    gl_Position = u_vp * vec4(p, 1.0);
}
"""
_FX_FS = """#version 330 core
in vec2 v_q; in vec4 v_col; in vec3 v_pos; flat in float v_ring; out vec4 o;
uniform float u_add; uniform vec4 u_fog; uniform vec3 u_eye;
void main() {
    float d = dot(v_q, v_q);
    if (d > 1.0) discard;
    float a;
    if (v_ring > 0.5)  // a bubble: a bright rim and a spark of light at its top
        a = smoothstep(0.55, 0.95, d) * (1.0 - smoothstep(0.95, 1.0, d)) * 0.8
            + smoothstep(0.12, 0.0, length(v_q - vec2(-0.35, 0.4))) * 0.9 + 0.06;
    else
        a = u_add > 0.5 ? exp(-d * 4.0) : smoothstep(1.0, 0.5, d);
    a *= v_col.a;
    float f = u_fog.w > 0.0 ? exp(-length(u_eye - v_pos) * u_fog.w) : 1.0;
    o = u_add > 0.5 ? vec4(v_col.rgb * a * f, 0.0) : vec4(mix(u_fog.rgb, v_col.rgb, f), a);
}
"""

_FULL_VS = """#version 330 core
out vec2 v_ndc;
void main() {
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2)) * 2.0 - 1.0;
    v_ndc = p; gl_Position = vec4(p, 1.0, 1.0);
}
"""
_BRIGHT_FS = """#version 330 core
in vec2 v_ndc; out vec4 o;
uniform sampler2D u_tex; uniform vec2 u_px; uniform float u_cut;
void main() {
    vec2 uv = v_ndc * 0.5 + 0.5;
    vec3 c = texture(u_tex, uv + u_px * vec2(-1.0, -1.0)).rgb + texture(u_tex, uv + u_px * vec2(1.0, -1.0)).rgb
        + texture(u_tex, uv + u_px * vec2(-1.0, 1.0)).rgb + texture(u_tex, uv + u_px * vec2(1.0, 1.0)).rgb;
    c *= 0.25;
    float l = max(c.r, max(c.g, c.b));
    o = vec4(min(c * max(l - u_cut, 0.0) / max(l, 1e-4), vec3(6.0)), 1.0);
}
"""
_BLUR_FS = """#version 330 core
in vec2 v_ndc; out vec4 o;
uniform sampler2D u_tex; uniform vec2 u_px;
void main() {
    vec2 uv = v_ndc * 0.5 + 0.5;
    vec3 c = texture(u_tex, uv).rgb * 0.227;
    c += (texture(u_tex, uv + u_px * 1.385).rgb + texture(u_tex, uv - u_px * 1.385).rgb) * 0.316;
    c += (texture(u_tex, uv + u_px * 3.231).rgb + texture(u_tex, uv - u_px * 3.231).rgb) * 0.0703;
    o = vec4(c, 1.0);
}
"""
_FINAL_FS = """#version 330 core
in vec2 v_ndc; out vec4 o;
uniform sampler2D u_tex; uniform sampler2D u_b1; uniform sampler2D u_b2; uniform float u_bloom; uniform float u_amount;
uniform vec2 u_edge;
vec3 knee(vec3 c) { vec3 e = max(c - 0.78, 0.0); return min(c, 0.78) + e / (1.0 + e * 3.2); }
float luma(vec3 c) { return dot(min(c, 2.0), vec3(0.299, 0.587, 0.114)); }
vec3 edged(vec2 uv) {
    // one sample a pixel (the low setting): where neighbours differ, mix along the edge (after Lottes' FXAA)
    vec3 m = texture(u_tex, uv).rgb;
    float nw = luma(texture(u_tex, uv + vec2(-0.5, -0.5) * u_edge).rgb), ne = luma(texture(u_tex, uv + vec2(0.5, -0.5) * u_edge).rgb);
    float sw = luma(texture(u_tex, uv + vec2(-0.5, 0.5) * u_edge).rgb), se = luma(texture(u_tex, uv + vec2(0.5, 0.5) * u_edge).rgb);
    float lm = luma(m);
    float lo = min(lm, min(min(nw, ne), min(sw, se))), hi = max(lm, max(max(nw, ne), max(sw, se)));
    if (hi - lo < max(0.04, hi * 0.12)) return m;
    vec2 dir = vec2(-((nw + ne) - (sw + se)), (nw + sw) - (ne + se));
    float k = 1.0 / (min(abs(dir.x), abs(dir.y)) + max((nw + ne + sw + se) * 0.03, 0.008));
    dir = clamp(dir * k, -6.0, 6.0) * u_edge;
    vec3 a = 0.5 * (texture(u_tex, uv - dir / 6.0).rgb + texture(u_tex, uv + dir / 6.0).rgb);
    vec3 b = a * 0.5 + 0.25 * (texture(u_tex, uv - dir * 0.5).rgb + texture(u_tex, uv + dir * 0.5).rgb);
    float lb = luma(b);
    return (lb < lo || lb > hi) ? a : b;
}
void main() {
    vec2 uv = v_ndc * 0.5 + 0.5;
    vec3 c = u_edge.x > 0.0 ? edged(uv) : texture(u_tex, uv).rgb;
    if (u_bloom > 0.0) c += (texture(u_b1, uv).rgb * 0.6 + texture(u_b2, uv).rgb * 0.4) * u_bloom;
    c = knee(c);
    c = mix(c, c * c * (3.0 - 2.0 * c), 0.15);
    vec2 v = v_ndc * 0.5;
    c *= clamp(1.0 - dot(v, v) * u_amount, 0.0, 1.0);
    c += (fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) - 0.5) / 255.0;
    o = vec4(c, 1.0);
}
"""


class _Buf:
    __slots__ = ("count", "vao", "vbo")

    def __init__(self) -> None:
        self.vao = QOpenGLVertexArrayObject()
        self.vbo = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        self.count = 0


def _look(eye, fwd, up, fov: float, aspect: float, near: float, far: float, flip: bool) -> np.ndarray:  # noqa: ANN001
    F = np.asarray(fwd, float)
    F = F / np.linalg.norm(F)
    R = np.cross(F, up)
    R /= np.linalg.norm(R)
    U = np.cross(R, F)
    view = np.eye(4)
    view[0, :3], view[1, :3], view[2, :3] = R, U, -F
    view[:3, 3] = -(view[:3, :3] @ np.asarray(eye, float))
    ty = math.tan(fov / 2)
    proj = np.zeros((4, 4))
    proj[0, 0] = 1.0 / (ty * aspect)
    proj[1, 1] = (-1.0 if flip else 1.0) / ty
    proj[2, 2] = (far + near) / (near - far)
    proj[2, 3] = 2 * far * near / (near - far)
    proj[3, 2] = -1.0
    return proj @ view


class Renderer:
    def __init__(self, quality: int = 1) -> None:
        self.quality = min(max(int(quality), 0), 2)  # may be changed between frames
        self._q = -1
        self.ctx: QOpenGLContext | None = None
        self.surface: QOffscreenSurface | None = None
        self.f: QOpenGLExtraFunctions | None = None
        self.fbo = self.resolve = self.out = self.shadow_fbo = None
        self.bloom: list = []
        self.hdr = True
        self.samples = 0
        self.max_samples = 4
        self.cards_tex = None
        self.mesh_at: dict = {}
        self.parts: dict = {}
        self.meta: dict = {}
        self.gpu = ""
        self.ms = 0.0
        self.tris = 0
        self.vp = np.eye(4, dtype=F32)
        self.size = (16, 16)
        # the lamp looks straight down; its distance picture covers the table and the people round it
        self.light = _look(LAMP, (0.0, -1.0, 0.0), (0.0, 0.0, -1.0), math.radians(140), 1.0, 0.05, FAR, False).astype(F32)
        self.light_at, self.far = LAMP, FAR
        self.room_id = ""  # the place the graphics card has (rooms.py); "" before the first frame
        self.spec = rooms.ROOMS[rooms.DEFAULT]
        self.place = None  # a place's things on the graphics card: (pano, bake, mesh buffer) or None (the parlor)
        self.room_ms = 0.0  # how long the last place took to load (tests)
        self.meshes_ok = True
        self.dyn: dict = {}  # players' meshes: key -> _Buf
        self._pending: dict = {}  # key -> rows waiting for the graphics context
        self._used: dict = {}  # key -> the frame it was last drawn in
        self._frame_no = 0
        self._targets: dict = {}  # (w, h) -> the frame's targets at that size (a portrait is a second size)
        for name in MESHES:  # the files are read now (no graphics needed), so a missing one is known at once
            got = load_mesh(name)
            if got is None:
                self.meshes_ok = False
                continue
            self.parts[name], self.meta[name] = got[1], got[2]
        self._rows: list = []

    # --- set-up ---------------------------------------------------------------------------------------------------------

    def _program(self, vs: str, fs: str) -> QOpenGLShaderProgram:
        prog = QOpenGLShaderProgram()
        ok = prog.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, vs)
        ok = prog.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, fs) and ok
        if not (ok and prog.link()):
            raise RuntimeError(f"Euchre shader did not compile: {prog.log()}")
        return prog

    def _u(self, prog: QOpenGLShaderProgram, name: str) -> int:
        key = (id(prog), name)
        loc = self.loc.get(key)
        if loc is None:
            loc = self.loc[key] = prog.uniformLocation(name)
        return loc

    def _init(self) -> None:
        fmt = QSurfaceFormat()
        fmt.setVersion(3, 3)
        fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
        ctx = QOpenGLContext()
        ctx.setFormat(fmt)
        if not ctx.create():
            raise RuntimeError("Euchre needs OpenGL 3.3 (no graphics context could be made)")
        surface = QOffscreenSurface()
        surface.setFormat(ctx.format())
        surface.create()
        if not ctx.makeCurrent(surface):
            raise RuntimeError("Euchre could not use its graphics context")
        self.ctx, self.surface = ctx, surface
        f = self.f = QOpenGLExtraFunctions(ctx)
        f.initializeOpenGLFunctions()
        self.gpu = str(f.glGetString(0x1F01) or "")
        try:
            self.max_samples = max(int(f.glGetIntegerv(GL_MAX_SAMPLES)), 0)
        except Exception:  # noqa: BLE001 - not every binding returns it: four is safe everywhere 3.3 runs
            self.max_samples = 4
        self.loc: dict = {}
        P = self._program
        self.p_mesh = P(_MESH_VS, _MESH_FS)
        self.p_card = P(_CARD_VS, _CARD_FS)
        self.p_dmesh = P(_DEPTH_MESH_VS, _DEPTH_FS)
        self.p_dcard = P(_DEPTH_CARD_VS, _DEPTH_CARD_FS)
        self.p_bright = P(_FULL_VS, _BRIGHT_FS)
        self.p_blur = P(_FULL_VS, _BLUR_FS)
        self.p_final = P(_FULL_VS, _FINAL_FS)
        self.p_sky = P(_FULL_VS, _SKY_FS)
        self.p_place = P(_PLACE_VS, _PLACE_FS)
        self.p_fx = P(_FX_VS, _FX_FS)
        self.fxbuf = _Buf()
        self.fxbuf.vao.create()
        self.fxbuf.vao.bind()
        self.fxbuf.vbo.create()
        self.fxbuf.vbo.bind()
        for loc in range(2):
            f.glEnableVertexAttribArray(loc)
            self.p_fx.setAttributeBuffer(loc, GL_FLOAT, loc * 16, 4, 32)
            f.glVertexAttribDivisor(loc, 1)
        self.fxbuf.vao.release()
        self.fxbuf.vbo.release()
        self.empty = QOpenGLVertexArrayObject()
        self.empty.create()
        blocks, first = [], 0
        for name in MESHES:
            got = load_mesh(name)
            if got is None:
                continue
            rows = got[0]
            if name == "lamp":
                rows = rows.copy()
                rows[:, 1] += LAMP_RAISE
            self.mesh_at[name] = (first, len(rows))
            blocks.append(rows)
            first += len(rows)
        data = np.concatenate(blocks) if blocks else np.zeros((3, STRIDE), F32)
        self.tris = len(data) // 3
        st = STRIDE * 4
        self.mesh = _Buf()
        self.mesh.vao.create()
        self.mesh.vao.bind()
        self.mesh.vbo.create()
        self.mesh.vbo.bind()
        raw = np.ascontiguousarray(data, F32).tobytes()
        self.mesh.vbo.allocate(raw, len(raw))
        for loc, off, size in ((0, 0, 3), (1, 12, 3), (2, 24, 3), (3, 36, 3)):
            f.glEnableVertexAttribArray(loc)
            self.p_mesh.setAttributeBuffer(loc, GL_FLOAT, off, size, st)
        self.mesh.vao.release()
        self.mesh.vbo.release()
        self.cards = _Buf()
        self.cards.vao.create()
        self.cards.vao.bind()
        self.cards.vbo.create()
        self.cards.vbo.bind()
        for loc in range(4):
            f.glEnableVertexAttribArray(loc)
            self.p_card.setAttributeBuffer(loc, GL_FLOAT, loc * 16, 4, 64)
            f.glVertexAttribDivisor(loc, 1)
        self.cards.vao.release()
        self.cards.vbo.release()
        self._make_cards()

    def _make_cards(self) -> None:
        T = QOpenGLTexture
        pics = cardart.pictures()
        t = T(T.Target.Target2DArray)
        t.setFormat(T.TextureFormat.RGBA8_UNorm)
        t.setSize(cardart.W, cardart.H)
        t.setLayers(len(pics))
        t.setMipLevels(int(math.log2(max(cardart.W, cardart.H))) + 1)
        t.allocateStorage(T.PixelFormat.RGBA, T.PixelType.UInt8)
        for i, img in enumerate(pics):
            t.setData(0, i, T.PixelFormat.RGBA, T.PixelType.UInt8, bytes(img.constBits()))
        t.generateMipMaps()
        t.setMinMagFilters(T.Filter.LinearMipMapLinear, T.Filter.Linear)
        t.setWrapMode(T.WrapMode.ClampToEdge)
        self.cards_tex = t
        self._aniso = -1.0

    def _make_shadow(self) -> None:
        size = self.shadow_size = QUALITY[self.quality]["shadow"]
        self.shadow_fbo = None
        for internal in (GL_R32F, GL_RGBA32F):
            fmt = QOpenGLFramebufferObjectFormat()
            fmt.setAttachment(QOpenGLFramebufferObject.Attachment.Depth)
            fmt.setInternalTextureFormat(internal)
            fbo = QOpenGLFramebufferObject(size, size, fmt)
            if fbo.isValid():
                self.shadow_fbo = fbo
                f = self.f
                f.glBindTexture(GL_TEXTURE_2D, fbo.texture())
                for key, val in ((GL_TEXTURE_MIN_FILTER, 0x2600), (GL_TEXTURE_MAG_FILTER, 0x2600),
                                 (GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE), (GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)):
                    f.glTexParameteri(GL_TEXTURE_2D, key, val)
                f.glBindTexture(GL_TEXTURE_2D, 0)
                return
        log.warning("Euchre: no float framebuffer, the lamp's shadows are off")

    def _setup(self) -> None:
        if self._q == self.quality:
            return
        self._q = self.quality
        q = QUALITY[self.quality]
        self.samples = min(q["samples"], self.max_samples)
        self.fbo = None
        self._targets.clear()
        self._make_shadow()
        T = QOpenGLTexture
        if T.hasFeature(T.Feature.AnisotropicFiltering):
            self.cards_tex.setMaximumAnisotropy(q["aniso"])

    def _target(self, w: int, h: int, internal: int, samples: int = 0, depth: bool = False):  # noqa: ANN202
        fmt = QOpenGLFramebufferObjectFormat()
        if depth:
            fmt.setAttachment(QOpenGLFramebufferObject.Attachment.Depth)
        fmt.setInternalTextureFormat(internal)
        if samples:
            fmt.setSamples(samples)
        fbo = QOpenGLFramebufferObject(max(w, 2), max(h, 2), fmt)
        if not samples and fbo.isValid():
            f = self.f
            f.glBindTexture(GL_TEXTURE_2D, fbo.texture())
            for key, val in ((GL_TEXTURE_MIN_FILTER, GL_LINEAR), (GL_TEXTURE_MAG_FILTER, GL_LINEAR),
                             (GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE), (GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)):
                f.glTexParameteri(GL_TEXTURE_2D, key, val)
            f.glBindTexture(GL_TEXTURE_2D, 0)
        return fbo

    def _size(self, w: int, h: int) -> None:
        if self.fbo is not None and self.fbo.width() == w and self.fbo.height() == h:
            return
        got = self._targets.get((w, h))
        if got is not None:
            self.fbo, self.resolve, self.out, self.bloom, self.hdr = got
            return
        self.hdr = True
        self.fbo = self._target(w, h, GL_RGBA16F, self.samples, True)
        self.resolve = self._target(w, h, GL_RGBA16F)
        if not (self.fbo.isValid() and self.resolve.isValid()):
            log.warning("Euchre: no half-float framebuffer, bloom is off")
            self.hdr = False
            self.fbo = self._target(w, h, GL_RGB8, self.samples, True)
            self.resolve = self._target(w, h, GL_RGB8)
        self.out = self._target(w, h, GL_RGB8)
        self.bloom = []
        if self.hdr and QUALITY[self.quality]["bloom"]:
            self.bloom = [self._target(w // 4, h // 4, GL_RGBA16F), self._target(w // 4, h // 4, GL_RGBA16F),
                          self._target(w // 8, h // 8, GL_RGBA16F), self._target(w // 8, h // 8, GL_RGBA16F)]
        while len(self._targets) >= 3:
            self._targets.pop(next(iter(self._targets)))
        self._targets[(w, h)] = (self.fbo, self.resolve, self.out, self.bloom, self.hdr)

    # --- the players' meshes ------------------------------------------------------------------------------------------

    def set_mesh(self, key: str, rows: np.ndarray) -> None:
        """A mesh drawn by ``key`` (rows as load_mesh's), sent to the graphics card at the next frame."""
        if key not in self.dyn:
            self._pending[key] = np.ascontiguousarray(rows, F32)

    def has_mesh(self, key: str) -> bool:
        return key in self.dyn or key in self._pending

    def _upload(self) -> None:
        f = self.f
        for key, rows in self._pending.items():
            buf = _Buf()
            buf.vao.create()
            buf.vao.bind()
            buf.vbo.create()
            buf.vbo.bind()
            raw = rows.tobytes() if len(rows) else np.zeros((3, STRIDE), F32).tobytes()
            buf.vbo.allocate(raw, len(raw))
            for loc, off, size in ((0, 0, 3), (1, 12, 3), (2, 24, 3), (3, 36, 3)):
                f.glEnableVertexAttribArray(loc)
                self.p_mesh.setAttributeBuffer(loc, GL_FLOAT, off, size, STRIDE * 4)
            buf.vao.release()
            buf.vbo.release()
            buf.count = len(rows)
            self.dyn[key] = buf
            self._used[key] = self._frame_no
        self._pending.clear()
        if len(self.dyn) > DYN_KEEP:
            for key in sorted(self.dyn, key=lambda k: self._used.get(k, -1))[:len(self.dyn) - DYN_KEEP]:
                if self._used.get(key, -1) >= self._frame_no - 1:
                    break
                buf = self.dyn.pop(key)
                self._used.pop(key, None)
                buf.vao.destroy()
                buf.vbo.destroy()

    # --- the place --------------------------------------------------------------------------------------------------------

    def _room(self, rid: str) -> None:
        """Have the place ``rid`` on the graphics card (the context is current): its panorama, its near things and
        their light. A place whose files are missing or broken is drawn as the parlor."""
        rid = rooms.clean(rid)
        if rid == self.room_id:
            return
        t0 = time.perf_counter()
        self._free_room()
        self.room_id = rid
        spec = self.spec = rooms.ROOMS[rid]
        key = spec["key"]
        if key["kind"] == "sun":
            to = np.asarray(key["dir"], float)
            to = to / np.linalg.norm(to)
            at = np.array([0.0, 0.75, 0.0]) + to * 8.0
            up = (0.0, 0.0, -1.0) if abs(to[1]) < 0.95 else (1.0, 0.0, 0.0)
            self.light = _look(at, -to, up, math.radians(26), 1.0, 3.0, 13.0, False).astype(F32)
            self.light_at, self.far = tuple(at), 13.0
        else:
            at = tuple(key["pos"])
            self.light = _look(at, (0.0, -1.0, 0.0), (0.0, 0.0, -1.0), math.radians(140), 1.0, 0.05, FAR,
                               False).astype(F32)
            self.light_at, self.far = at, FAR
        if rid == rooms.DEFAULT:
            return
        try:
            self.place = self._load_place(rid)
        except Exception:  # noqa: BLE001 - a place that cannot be shown: the parlor instead, with its own light
            log.warning("Euchre: the room %s could not be loaded", rid, exc_info=True)
            self._free_room()
            self.room_id = rid
            self.spec = rooms.ROOMS[rooms.DEFAULT]
            self.light = _look(LAMP, (0.0, -1.0, 0.0), (0.0, 0.0, -1.0), math.radians(140), 1.0, 0.05, FAR,
                               False).astype(F32)
            self.light_at, self.far = LAMP, FAR
        self.room_ms = (time.perf_counter() - t0) * 1000

    def _load_place(self, rid: str) -> tuple:
        T = QOpenGLTexture
        fs = rooms.files(rid)

        def tex(path, wrap_s):  # noqa: ANN001, ANN202
            img = QImage(str(path))
            if img.isNull():
                raise OSError(f"{path.name} could not be read")
            t = T(img.convertToFormat(QImage.Format.Format_RGBA8888), T.MipMapGeneration.GenerateMipMaps)
            t.setMinMagFilters(T.Filter.LinearMipMapLinear, T.Filter.Linear)
            t.setWrapMode(T.CoordinateDirection.DirectionS, wrap_s)
            t.setWrapMode(T.CoordinateDirection.DirectionT, T.WrapMode.ClampToEdge)
            if T.hasFeature(T.Feature.AnisotropicFiltering):
                t.setMaximumAnisotropy(8.0)
            return t
        pano = tex(fs["pano"], T.WrapMode.Repeat)
        bake = tex(fs["bake"], T.WrapMode.ClampToEdge)
        with np.load(fs["mesh"], allow_pickle=False) as z:
            pos = z["pos"].astype(F32)
            v = np.empty((len(pos), 9), F32)
            v[:, 0:3] = pos
            v[:, 3:6] = z["nrm"].astype(F32) / 127.0
            v[:, 6:8] = z["uv"].astype(F32) / 65535.0
            v[:, 8] = z["sway"].astype(F32) / 255.0
        f = self.f
        buf = _Buf()
        buf.vao.create()
        buf.vao.bind()
        buf.vbo.create()
        buf.vbo.bind()
        raw = np.ascontiguousarray(v).tobytes()
        buf.vbo.allocate(raw, len(raw))
        for loc, off, size in ((0, 0, 3), (1, 12, 3), (2, 24, 3)):
            f.glEnableVertexAttribArray(loc)
            self.p_place.setAttributeBuffer(loc, GL_FLOAT, off, size, 36)
        buf.vao.release()
        buf.vbo.release()
        buf.count = len(v)
        return pano, bake, buf

    def _free_room(self) -> None:
        if self.place is not None:
            pano, bake, buf = self.place
            pano.destroy()
            bake.destroy()
            buf.vao.destroy()
            buf.vbo.destroy()
        self.place = None

    def close(self) -> None:
        if self.ctx is None:
            return
        try:
            if self.ctx.makeCurrent(self.surface):
                self._free_room()
                self.room_id = ""
                for b in (self.mesh, self.cards, self.fxbuf, *self.dyn.values()):
                    b.vao.destroy()
                    b.vbo.destroy()
                if self.cards_tex is not None:
                    self.cards_tex.destroy()
                self.empty.destroy()
                self.fbo = self.resolve = self.out = self.shadow_fbo = None
                self.bloom = []
                self._targets.clear()
                self.dyn.clear()
                self.ctx.doneCurrent()
        except Exception:  # noqa: BLE001 - closing must never fail
            log.debug("Euchre renderer close", exc_info=True)
        self.ctx = None
        self.surface = None

    # --- the frame ------------------------------------------------------------------------------------------------------

    def _lights(self, prog: QOpenGLShaderProgram, fr: Frame) -> None:
        f, u = self.f, self._u
        prog.setUniformValue1i(u(prog, "u_shadow"), 1)
        f.glUniformMatrix4fv(u(prog, "u_vp"), 1, True, self.vp.reshape(-1))
        f.glUniformMatrix4fv(u(prog, "u_light"), 1, True, self.light.reshape(-1))
        f.glUniform3f(u(prog, "u_eye"), *[float(v) for v in fr.eye])
        sp = self.spec
        key, side, rim = sp["key"], sp["side"], sp["rim"]
        f.glUniform3f(u(prog, "u_lamp"), *[float(v) for v in self.light_at])
        f.glUniform3f(u(prog, "u_lamp_col"), *key["col"])
        f.glUniform1f(u(prog, "u_point"), 0.0 if key["kind"] == "sun" else 1.0)
        f.glUniform1f(u(prog, "u_spot"), 1.0 if key["kind"] == "lamp" else 0.0)
        f.glUniform1f(u(prog, "u_sh_floor"), float(key["floor"]))
        f.glUniform1f(u(prog, "u_far"), float(self.far))
        f.glUniform3f(u(prog, "u_side"), *side["pos"])
        sk = float(fr.side_k)
        f.glUniform3f(u(prog, "u_side_col"), *[c * sk for c in side["col"]])
        f.glUniform3f(u(prog, "u_moon_dir"), *[-float(v) for v in rim["dir"]])
        f.glUniform3f(u(prog, "u_moon_col"), *rim["col"])
        f.glUniform1f(u(prog, "u_dapple"), float(rim["dapple"]))
        k = float(fr.fill)
        f.glUniform3f(u(prog, "u_amb_hi"), *[c * k for c in sp["amb_hi"]])
        f.glUniform3f(u(prog, "u_amb_lo"), *[c * k for c in sp["amb_lo"]])
        f.glUniform3f(u(prog, "u_bounce"), *[c * k for c in sp["bounce"]])
        on = self.place is not None
        f.glUniform1f(u(prog, "u_env_k"), float(sp["env"]) * k if on else 0.0)
        prog.setUniformValue1i(u(prog, "u_env"), 3)
        f.glUniform1f(u(prog, "u_caustic"), float(sp["caustics"]))
        f.glUniform4f(u(prog, "u_fog"), *[float(v) for v in sp["fog"]])
        f.glUniform1f(u(prog, "u_shadow_on"), 1.0 if self.shadow_fbo is not None else 0.0)
        f.glUniform1f(u(prog, "u_stx"), 1.0 / self.shadow_size)
        f.glUniform1i(u(prog, "u_taps"), QUALITY[self.quality]["taps"])
        f.glUniform1f(u(prog, "u_time"), float(fr.time))

    def _place_uniforms(self, prog: QOpenGLShaderProgram) -> None:
        f, u, sp = self.f, self._u, self.spec
        f.glUniform1f(u(prog, "u_pano_k"), float(sp.get("pano", 1.0)))
        f.glUniform1f(u(prog, "u_glow"), float(sp.get("glow", 0.0)))
        f.glUniform1f(u(prog, "u_gkey"), float(sp.get("ground_key", 0.7)))

    def _fx(self, rows: np.ndarray, add: bool, fr: Frame) -> None:
        if not len(rows):
            return
        f, u, prog = self.f, self._u, self.p_fx
        raw = np.ascontiguousarray(rows, F32).tobytes()
        self.fxbuf.vbo.bind()
        self.fxbuf.vbo.allocate(raw, len(raw))
        self.fxbuf.vbo.release()
        prog.bind()
        f.glUniformMatrix4fv(u(prog, "u_vp"), 1, True, self.vp.reshape(-1))
        f.glUniform3f(u(prog, "u_R"), *[float(v) for v in fr.R])
        f.glUniform3f(u(prog, "u_U"), *[float(v) for v in fr.U])
        f.glUniform3f(u(prog, "u_eye"), *[float(v) for v in fr.eye])
        f.glUniform4f(u(prog, "u_fog"), *[float(v) for v in self.spec["fog"]])
        f.glUniform1f(u(prog, "u_add"), 1.0 if add else 0.0)
        f.glEnable(GL_BLEND)
        f.glBlendFunc(GL_ONE, GL_ONE) if add else f.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        f.glDepthMask(False)
        self.fxbuf.vao.bind()
        f.glDrawArraysInstanced(GL_TRIANGLE_STRIP, 0, 4, len(rows))
        self.fxbuf.vao.release()
        f.glDepthMask(True)
        f.glDisable(GL_BLEND)

    def _meshes(self, prog: QOpenGLShaderProgram, items: list, depth: bool) -> None:
        """Items (name or key, part matrices, tint, shade[, the pattern's second colour])."""
        f, u = self.f, self._u
        lb, lt, ld, l2 = u(prog, "u_b"), u(prog, "u_tint"), u(prog, "u_dim"), u(prog, "u_col2")
        bound = None
        for item in items:
            name, mats, tint, dim = item[:4]
            at = self.mesh_at.get(name)
            if at is not None:
                vao, first, count = self.mesh.vao, at[0], at[1]
            else:
                buf = self.dyn.get(name)
                if buf is None:
                    continue
                vao, first, count = buf.vao, 0, buf.count
                self._used[name] = self._frame_no
            if not count:
                continue
            if vao is not bound:
                vao.bind()
                bound = vao
            f.glUniformMatrix4fv(lb, len(mats) // 16, True, mats)
            if not depth:
                f.glUniform3f(lt, *tint)
                f.glUniform1f(ld, dim)
                f.glUniform3f(l2, *(item[4] if len(item) > 4 else (0.5, 0.5, 0.5)))
            f.glDrawArrays(GL_TRIANGLES, first, count)
        if bound is not None:
            bound.release()

    def _pass(self, prog: QOpenGLShaderProgram, target, tex: int, px: tuple, draw: bool = True) -> None:  # noqa: ANN001
        f = self.f
        target.bind()
        f.glViewport(0, 0, target.width(), target.height())
        prog.bind()
        f.glActiveTexture(GL_TEXTURE0)
        f.glBindTexture(GL_TEXTURE_2D, tex)
        prog.setUniformValue1i(self._u(prog, "u_tex"), 0)
        f.glUniform2f(self._u(prog, "u_px"), float(px[0]), float(px[1]))
        if draw:
            f.glDrawArrays(GL_TRIANGLES, 0, 3)

    def view_proj(self, fr: Frame, w: int, h: int) -> np.ndarray:
        return _look(fr.eye, fr.F, fr.U, fr.fov, w / max(h, 1), 0.04, 12.0, True)

    def render(self, fr: Frame, w: int, h: int, dpr: float = 1.0) -> QImage:
        """One frame of ``w`` x ``h`` widget pixels at ``dpr`` screen pixels each."""
        t0 = time.perf_counter()
        if self.ctx is None:
            self._init()
        elif not self.ctx.makeCurrent(self.surface):
            raise RuntimeError("Euchre lost its graphics context")
        f = self.f
        self._setup()
        self._room(fr.room)
        self._frame_no += 1
        for key, rows in fr.sources.items():
            if key not in self.dyn and key not in self._pending:
                self.set_mesh(key, rows)
        if self._pending:
            self._upload()
        pw, ph = max(math.ceil(w * dpr - 1e-6), 16), max(math.ceil(h * dpr - 1e-6), 16)
        self.size = (pw, ph)
        self._size(pw, ph)
        self.vp = self.view_proj(fr, pw, ph).astype(F32)
        cards = np.ascontiguousarray(fr.cards, F32)
        if len(cards):
            raw = cards.tobytes()
            self.cards.vbo.bind()
            self.cards.vbo.allocate(raw, len(raw))
            self.cards.vbo.release()
        self.cards_tex.bind(2)
        f.glDisable(GL_BLEND)
        f.glDisable(GL_CULL_FACE)
        f.glEnable(GL_DEPTH_TEST)
        f.glDepthFunc(GL_LESS)
        f.glDepthMask(True)
        # the lamp's distance picture: everything but the room and the lamp itself
        if self.shadow_fbo is not None:
            s = self.shadow_size
            self.shadow_fbo.bind()
            f.glViewport(0, 0, s, s)
            f.glClearColor(1.0, 1.0, 1.0, 1.0)
            f.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
            prog = self.p_dmesh
            prog.bind()
            f.glUniformMatrix4fv(self._u(prog, "u_vp"), 1, True, self.light.reshape(-1))
            f.glUniform3f(self._u(prog, "u_lamp"), *[float(v) for v in self.light_at])
            f.glUniform1f(self._u(prog, "u_far"), float(self.far))
            self._meshes(prog, [m for m in fr.meshes if m[0] not in ("room", "lamp")], True)
            if len(cards):
                prog = self.p_dcard
                prog.bind()
                f.glUniformMatrix4fv(self._u(prog, "u_vp"), 1, True, self.light.reshape(-1))
                f.glUniform3f(self._u(prog, "u_lamp"), *[float(v) for v in self.light_at])
                f.glUniform1f(self._u(prog, "u_far"), float(self.far))
                prog.setUniformValue1i(self._u(prog, "u_cards"), 2)
                self.cards.vao.bind()
                f.glDrawArraysInstanced(GL_TRIANGLE_STRIP, 0, 4, len(cards))
                self.cards.vao.release()
            self.shadow_fbo.release()
            f.glActiveTexture(GL_TEXTURE0 + 1)
            f.glBindTexture(GL_TEXTURE_2D, self.shadow_fbo.texture())
            f.glActiveTexture(GL_TEXTURE0)
        # the room and the people
        self.fbo.bind()
        f.glViewport(0, 0, pw, ph)
        f.glClearColor(0.02, 0.018, 0.016, 1.0)
        f.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        place = self.place
        meshes = fr.meshes
        if place is not None:  # a place: its panorama behind everything, its near things, no parlor round the table
            pano, bake, buf = place
            pano.bind(3)
            bake.bind(4)
            prog = self.p_sky
            prog.bind()
            self._lights(prog, fr)
            self._place_uniforms(prog)
            prog.setUniformValue1i(self._u(prog, "u_pano"), 3)
            f.glUniformMatrix4fv(self._u(prog, "u_ivp"), 1, True, np.linalg.inv(self.vp).astype(F32).reshape(-1))
            f.glUniform1f(self._u(prog, "u_dome"), DOME)
            f.glUniform1f(self._u(prog, "u_cap"), PANO_EYE)
            f.glDepthFunc(GL_ALWAYS)
            self.empty.bind()
            f.glDrawArrays(GL_TRIANGLES, 0, 3)
            self.empty.release()
            f.glDepthFunc(GL_LESS)
            prog = self.p_place
            prog.bind()
            self._lights(prog, fr)
            self._place_uniforms(prog)
            prog.setUniformValue1i(self._u(prog, "u_bake"), 4)
            f.glUniform1f(self._u(prog, "u_sway"), float(self.spec.get("sway", 1.0)))
            f.glUniform1f(self._u(prog, "u_lift"), float(fr.lift))
            buf.vao.bind()
            f.glDrawArrays(GL_TRIANGLES, 0, buf.count)
            buf.vao.release()
            skip = ("room",) if self.spec.get("lamp") else ("room", "lamp")
            meshes = [m for m in meshes if m[0] not in skip]
        prog = self.p_mesh
        prog.bind()
        self._lights(prog, fr)
        self._meshes(prog, meshes, False)
        if len(cards):
            prog = self.p_card
            prog.bind()
            self._lights(prog, fr)
            prog.setUniformValue1i(self._u(prog, "u_cards"), 2)
            f.glUniform1f(self._u(prog, "u_a2c"), 1.0 if self.samples else 0.0)
            if self.samples:
                f.glEnable(GL_SAMPLE_ALPHA_TO_COVERAGE)
            f.glDepthFunc(GL_LEQUAL)
            self.cards.vao.bind()
            f.glDrawArraysInstanced(GL_TRIANGLE_STRIP, 0, 4, len(cards))
            self.cards.vao.release()
            f.glDisable(GL_SAMPLE_ALPHA_TO_COVERAGE)
            f.glDepthFunc(GL_LESS)
        self._fx(fr.fx, False, fr)
        self._fx(fr.fx_glow, True, fr)
        f.glDisable(GL_DEPTH_TEST)
        self.fbo.release()
        QOpenGLFramebufferObject.blitFramebuffer(self.resolve, self.fbo)
        # the finish
        self.empty.bind()
        src = self.resolve.texture()
        if self.bloom:
            q1, q2, e1, e2 = self.bloom
            self._pass(self.p_bright, q1, src, (1.0 / pw, 1.0 / ph), False)
            f.glUniform1f(self._u(self.p_bright, "u_cut"), 1.1)
            f.glDrawArrays(GL_TRIANGLES, 0, 3)
            self._pass(self.p_blur, q2, q1.texture(), (1.0 / q1.width(), 0.0))
            self._pass(self.p_blur, q1, q2.texture(), (0.0, 1.0 / q1.height()))
            self._pass(self.p_blur, e2, q1.texture(), (1.0 / e1.width(), 0.0))
            self._pass(self.p_blur, e1, e2.texture(), (0.0, 1.0 / e1.height()))
            self._pass(self.p_blur, e2, e1.texture(), (1.0 / e1.width(), 0.0))
            self._pass(self.p_blur, e1, e2.texture(), (0.0, 1.0 / e1.height()))
        prog = self.p_final
        self._pass(prog, self.out, src, (0.0, 0.0), False)
        if self.bloom:
            for unit, fb, name in ((1, self.bloom[0], "u_b1"), (2, self.bloom[2], "u_b2")):
                f.glActiveTexture(GL_TEXTURE0 + unit)
                f.glBindTexture(GL_TEXTURE_2D, fb.texture())
                prog.setUniformValue1i(self._u(prog, name), unit)
            f.glActiveTexture(GL_TEXTURE0)
        f.glUniform1f(self._u(prog, "u_bloom"), 0.5 if self.bloom else 0.0)
        f.glUniform2f(self._u(prog, "u_edge"), *((1.0 / pw, 1.0 / ph) if not self.samples else (0.0, 0.0)))
        f.glUniform1f(self._u(prog, "u_amount"), float(fr.vignette))
        f.glDrawArrays(GL_TRIANGLES, 0, 3)
        self.empty.release()
        self.out.release()
        img = self.out.toImage(False)
        self.ctx.doneCurrent()
        if dpr != 1.0:
            img.setDevicePixelRatio(dpr)
        self.ms = (time.perf_counter() - t0) * 1000
        return img


__all__ = ["DOME", "FAR", "Frame", "IDENT", "LAMP", "MESHES", "PANO_EYE", "QUALITY", "Renderer", "load_mesh"]
