"""The 3D view of BREACH POINT, drawn by the graphics card (OpenGL 3.3 through Qt's own classes) at the window's own
resolution into an image the widget paints.

The map is one buffer of flat-coloured triangles whose brick courses, boards, tiles, crate frames and painted
stripes are drawn by the fragment shader from where the pixel is in the world, so every line stays sharp at any size.
Agents, guns, the charge and scenery are meshes (see meshes.py): rigid parts, each posed by one matrix, with baked
occlusion, an outline shell for enemies and a rim of sky light. The sun casts soft shadows (a depth picture of the map
and its scenery from the sun, made once per map); roofed rooms are lit by their lamps, the nearest twelve at a time.
Small things are instanced boxes; smoke is instanced spheres; ground effects are instanced discs; bullet holes are
instanced marks; tracers and glows are additive. The scene is drawn in high range and then finished in one pass:
bloom, a filmic shoulder, the map's colour grade and darker corners. ``quality`` (0 low, 1 medium, 2 high) picks the
shadow's size and softness, the anti-aliasing and whether there is bloom. The picture is drawn upside down on
purpose so it can be read back without a flip."""

from __future__ import annotations

import json
import logging
import math
import time

import numpy as np
from PySide6.QtGui import QImage, QMatrix4x4, QOffscreenSurface, QOpenGLContext, QOpenGLExtraFunctions, QSurfaceFormat
from PySide6.QtCore import Qt
from PySide6.QtOpenGL import (QOpenGLBuffer, QOpenGLFramebufferObject, QOpenGLFramebufferObjectFormat, QOpenGLShader,
                              QOpenGLShaderProgram, QOpenGLTexture, QOpenGLVertexArrayObject)

from . import dressing, meshes
from .config import AGENT_ORDER, ROOF, WEAPONS
from .maps import F_SOFT, M_HEDGE, M_ROOF, N_MATS, GameMap

log = logging.getLogger(__name__)
F32 = np.float32
GL_TRIANGLES, GL_TRIANGLE_STRIP, GL_FLOAT = 0x0004, 0x0005, 0x1406
GL_DEPTH_TEST, GL_CULL_FACE, GL_BLEND, GL_SAMPLE_ALPHA_TO_COVERAGE = 0x0B71, 0x0B44, 0x0BE2, 0x809E
GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT, GL_LEQUAL, GL_LESS, GL_GREATER = 0x4000, 0x0100, 0x0203, 0x0201, 0x0204
GL_ZERO, GL_ONE, GL_DST_COLOR, GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA = 0, 1, 0x0306, 0x0302, 0x0303
GL_RGB8, GL_R32F, GL_RGBA32F, GL_FRONT, GL_BACK = 0x8051, 0x822E, 0x8814, 0x0404, 0x0405
GL_TEXTURE_2D, GL_TEXTURE0, GL_RGBA16F, GL_LINEAR, GL_CLAMP_TO_EDGE = 0x0DE1, 0x84C0, 0x881A, 0x2601, 0x812F
GL_TEXTURE_MAG_FILTER, GL_TEXTURE_MIN_FILTER, GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T = 0x2800, 0x2801, 0x2802, 0x2803
MAX_LAMPS = 12
MAX_PARTS = 16
QUALITY = ({"shadow": 1024, "samples": 0, "bloom": False, "tex": 512, "relief": False, "aniso": 1.0},
           {"shadow": 2048, "samples": 4, "bloom": True, "tex": 1024, "relief": True, "aniso": 4.0},
           {"shadow": 4096, "samples": 4, "bloom": True, "tex": 1024, "relief": True, "aniso": 8.0})
TEX_DIR = meshes.ASSETS / "tex"
# what each of the map's materials is made of: texture, metres one picture covers (0: its own size), turned a quarter,
# how strong its relief is
SURFACE = {0: ("concrete", 0, 0, 1.0), 1: ("tiles", 0, 0, 1.0), 2: ("planks", 0, 0, 1.0), 3: ("sheet", 0, 0, 1.0),
           4: ("asphalt", 0, 0, 1.0), 5: ("concrete", 2.6, 0, 1.0), 6: ("sand", 0, 0, 1.0), 7: ("setts", 0, 0, 1.0),
           8: ("brick", 0, 0, 1.0), 9: ("plaster", 0, 0, 1.0), 10: ("planks", 2.64, 0, 1.0), 11: ("crate", 0, 0, 1.0),
           12: ("ribbed", 0, 0, 1.0), 13: ("block", 0, 0, 1.0), 14: ("planks", 1.6, 1, 1.0), 15: ("sheet", 0, 0, 0.6),
           16: ("concrete", 0, 0, 1.0), 17: ("sheet", 0, 0, 1.0), 18: ("plaster", 0, 0, 1.0), 19: ("ashlar", 0, 0, 1.0),
           20: ("ribbed", 0, 0, 1.0), 21: ("hedge", 0, 0, 1.0), 22: ("rock", 0, 0, 1.0)}
_tex_index: dict = {}


def tex_index() -> dict:
    """The textures' own list (written by assets/src/textures.py): names in layer order, metres each covers."""
    if not _tex_index:
        try:
            with open(TEX_DIR / "index.json", encoding="utf-8") as fh:
                got = json.load(fh)
            _tex_index.update(world=[str(n) for n in got["world"]], things=[str(n) for n in got["things"]],
                              size={str(k): float(v) for k, v in got["size"].items()})
        except (OSError, ValueError, KeyError, TypeError):
            log.warning("Breach Point: no textures (assets/tex/index.json could not be read)", exc_info=True)
            _tex_index.update(world=[], things=[], size={})
    return _tex_index


def tex_pixels(name: str, tag: str, size: int):  # noqa: ANN201
    """One texture picture as ``size`` x ``size`` rows of blue, green, red, alpha bytes (a missing one: plain)."""
    img = QImage(str(TEX_DIR / f"{name}_{tag}.png"))
    if img.isNull():
        log.warning("Breach Point: the texture %s_%s could not be read", name, tag)
        return bytes((215, 255, 128, 255) if tag == "c" else (255, 128, 128, 255)) * (size * size)
    if img.width() != size or img.height() != size:
        img = img.scaled(size, size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    if img.format() != QImage.Format.Format_RGB32:
        img = img.convertToFormat(QImage.Format.Format_RGB32)
    return bytes(img.constBits())
IDENT = np.eye(4, dtype=np.float32).reshape(-1)
VERT = 12  # position 3, normal 3, uv 2, material / occlusion / indoors / base height 4

_LIGHT = """
uniform vec3 u_cam; uniform vec3 u_sun; uniform vec3 u_sun_col; uniform vec3 u_amb_sky; uniform vec3 u_amb_gnd;
uniform vec3 u_amb_in; uniform vec3 u_fog; uniform float u_fogd; uniform float u_q; uniform float u_stx;
uniform sampler2D u_shadow; uniform mat4 u_light; uniform float u_shadow_on;
uniform vec4 u_lpos[12]; uniform vec3 u_lcol[12]; uniform int u_nl;
float g_sh = 1.0;
const vec2 POI[12] = vec2[12](vec2(-0.326, -0.406), vec2(-0.840, -0.074), vec2(-0.696, 0.457), vec2(-0.203, 0.621),
    vec2(0.962, -0.195), vec2(0.473, -0.480), vec2(0.519, 0.767), vec2(0.185, -0.893), vec2(0.507, 0.064),
    vec2(0.896, 0.412), vec2(-0.322, -0.933), vec2(-0.792, -0.598));
float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float vnoise(vec2 p) {
    vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float fbm(vec2 p) { return vnoise(p) * 0.6 + vnoise(p * 2.7 + 3.1) * 0.3 + vnoise(p * 6.1 + 7.7) * 0.1; }
float shadow(vec3 p, vec3 n) {
    if (u_shadow_on < 0.5) return 1.0;
    vec4 q = u_light * vec4(p + n * 0.07, 1.0);
    vec3 s = q.xyz * 0.5 + 0.5;
    if (s.x < 0.0 || s.x > 1.0 || s.y < 0.0 || s.y > 1.0) return 1.0;
    float lit = 0.0;
    float z = s.z - 0.0016;
    if (u_q > 1.5) {  // a soft edge: twelve taps on a disc turned differently at every pixel
        float a = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) * 6.2832;
        mat2 r = mat2(cos(a), -sin(a), sin(a), cos(a));
        for (int i = 0; i < 12; i++) lit += (z > texture(u_shadow, s.xy + r * POI[i] * u_stx * 3.2).r) ? 0.0 : 1.0;
        return lit / 12.0;
    }
    if (u_q > 0.5) {
        for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++)
            lit += (z > texture(u_shadow, s.xy + vec2(i, j) * u_stx * 1.25).r) ? 0.0 : 1.0;
        return lit / 9.0;
    }
    for (int i = 0; i <= 1; i++) for (int j = 0; j <= 1; j++)
        lit += (z > texture(u_shadow, s.xy + (vec2(i, j) - 0.5) * u_stx * 1.4).r) ? 0.0 : 1.0;
    return lit / 4.0;
}
vec3 lighting(vec3 p, vec3 n, float ao, float indoor) {
    float sh = shadow(p, n);
    g_sh = sh;
    float nl = max(dot(n, -u_sun), 0.0);
    vec3 amb = mix(mix(u_amb_gnd, u_amb_sky, n.y * 0.5 + 0.5), u_amb_in, indoor);
    vec3 c = amb * ao + u_sun_col * nl * sh;
    c += u_sun_col * 0.1 * (1.0 - indoor) * max(-n.y * 0.5 + 0.5, 0.0) * ao;  // light off the ground
    for (int i = 0; i < 12; i++) {
        if (i >= u_nl) break;
        vec3 d = u_lpos[i].xyz - p; float dist = length(d);
        float a = clamp(1.0 - dist / u_lpos[i].w, 0.0, 1.0);
        c += u_lcol[i] * a * a * (max(dot(n, d / max(dist, 1e-4)), 0.0) * 0.75 + 0.25);
    }
    return c;
}
vec3 gloss(vec3 p, vec3 n, float shine) {
    // what a smooth surface throws back at the eye: the sun (where it reaches) and the lamps
    vec3 r = reflect(normalize(p - u_cam), n);
    vec3 c = u_sun_col * pow(max(dot(r, -u_sun), 0.0), shine) * g_sh;
    for (int i = 0; i < 12; i++) {
        if (i >= u_nl) break;
        vec3 d = u_lpos[i].xyz - p; float dist = length(d);
        float a = clamp(1.0 - dist / (u_lpos[i].w * 1.6), 0.0, 1.0);
        c += u_lcol[i] * a * pow(max(dot(r, d / max(dist, 1e-4)), 0.0), shine) * 1.6;
    }
    return c;
}
vec3 fogged(vec3 rgb, vec3 p) {
    float f = 1.0 - exp(-pow(length(p - u_cam) / u_fogd, 1.3));
    return mix(rgb, u_fog, min(f, 0.9));
}
"""

_WORLD_VS = """#version 330 core
layout(location = 0) in vec3 a_pos; layout(location = 1) in vec3 a_nrm; layout(location = 2) in vec2 a_uv;
layout(location = 3) in vec4 a_info;
uniform mat4 u_vp;
out vec3 v_pos; out vec3 v_nrm; out vec2 v_uv; flat out float v_mat; out float v_ao; flat out float v_in;
flat out float v_base;
void main() {
    v_pos = a_pos; v_nrm = a_nrm; v_uv = a_uv; v_mat = a_info.x; v_ao = a_info.y; v_in = a_info.z; v_base = a_info.w;
    gl_Position = u_vp * vec4(a_pos, 1.0);
}
"""

_WORLD_FS = "#version 330 core\n" + _LIGHT + """
in vec3 v_pos; in vec3 v_nrm; in vec2 v_uv; flat in float v_mat; in float v_ao; flat in float v_in; flat in float v_base;
uniform vec3 u_pal[24]; uniform vec3 u_accent; uniform vec4 u_site[2]; uniform vec4 u_mark[2]; uniform float u_wet;
uniform sampler2DArray u_tc; uniform sampler2DArray u_tn; uniform float u_nm; uniform vec4 u_lay[24];
out vec4 o;
float seg(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a, ba = b - a;
    return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0));
}
float letter(vec2 q, float which) {  // how far q is from the strokes of a painted A or B, two units tall
    if (which < 0.5)
        return min(min(seg(q, vec2(-0.5, -0.7), vec2(0.0, 0.7)), seg(q, vec2(0.5, -0.7), vec2(0.0, 0.7))),
                   seg(q, vec2(-0.3, -0.2), vec2(0.3, -0.2)));
    float d = min(seg(q, vec2(-0.4, -0.7), vec2(-0.4, 0.7)), seg(q, vec2(-0.4, 0.7), vec2(0.12, 0.7)));
    d = min(d, min(seg(q, vec2(0.12, 0.7), vec2(0.36, 0.5)), seg(q, vec2(0.36, 0.5), vec2(0.36, 0.2))));
    d = min(d, min(seg(q, vec2(0.36, 0.2), vec2(0.12, 0.02)), seg(q, vec2(0.12, 0.02), vec2(-0.4, 0.02))));
    d = min(d, min(seg(q, vec2(0.12, 0.02), vec2(0.44, -0.18)), seg(q, vec2(0.44, -0.18), vec2(0.44, -0.5))));
    return min(d, min(seg(q, vec2(0.44, -0.5), vec2(0.18, -0.7)), seg(q, vec2(0.18, -0.7), vec2(-0.4, -0.7))));
}
float seam(float c, float period, float w) {
    float d = abs(fract(c / period - 0.5) - 0.5) * period;
    float aa = fwidth(c) * 1.2;
    return (1.0 - smoothstep(w, w + aa, d)) * clamp(1.0 - aa / (period * 0.3), 0.0, 1.0);
}
float band(float c, float lo, float hi) {
    float aa = fwidth(c);
    return smoothstep(lo - aa, lo + aa, c) * (1.0 - smoothstep(hi - aa, hi + aa, c));
}
void main() {
    int m = int(v_mat + 0.5);
    vec2 uv = v_uv;
    vec3 base = u_pal[m];
    vec3 N = normalize(v_nrm);
    vec3 n = N;
    vec4 L = u_lay[m];
    vec3 tc = vec3(0.5, 1.0, 0.85);  // how light, how much of the map's colour, how rough
    float tao = 1.0;
    if (L.y > 0.0) {  // the surface's own texture, laid flat on the face at its true size
        vec2 tuv = (L.z > 0.5 ? uv.yx : uv) * L.y;
        tc = texture(u_tc, vec3(tuv, L.x)).rgb;
        if (u_nm > 0.5) {  // its relief turns the light: joints sink, faces catch the sun
            vec3 tn = texture(u_tn, vec3(tuv, L.x)).rgb;
            vec2 d = (tn.rg * 2.0 - 1.0) * L.w;
            if (L.z > 0.5) d = d.yx;
            vec3 T = abs(N.x) > 0.5 ? vec3(0.0, 0.0, 1.0) : vec3(1.0, 0.0, 0.0);
            vec3 B = abs(N.y) > 0.5 ? vec3(0.0, 0.0, 1.0) : vec3(0.0, 1.0, 0.0);
            n = normalize(T * d.x + B * d.y + N * sqrt(max(1.0 - dot(d, d), 0.06)));
            tao = tn.b;
        }
    }
    float rough = tc.b;
    float wall = step(N.y, 0.5);
    vec3 c = mix(vec3(dot(base, vec3(0.3333)) * 0.75 + 0.2), base, tc.g) * tc.r * 2.0;
    if (m == 1) {  // paint over the texture: every other tile a shade darker
        vec2 t = floor(uv);
        c *= mod(t.x + t.y, 2.0) < 0.5 ? 1.0 : 0.88;
    } else if (m == 5) {
        c *= 1.0 - 0.13 * max(seam(uv.x, 1.5, 0.018), seam(uv.y, 1.5, 0.018));
    } else if (m == 9) {  // a painted dado and its line
        float dado = (1.0 - smoothstep(1.0, 1.0 + fwidth(uv.y) * 1.5, uv.y)) * wall;
        c = mix(c, mix(c, u_accent, 0.42) * 0.82, dado);
        c = mix(c, u_accent * 0.9, band(uv.y, 1.0, 1.07) * wall);
        rough = mix(rough, 0.6, dado);
    } else if (m == 10) {
        c *= 1.0 - 0.25 * (band(uv.y, 0.42, 0.52) + band(uv.y, 1.9, 2.0)) * wall;
    } else if (m == 12) {
        c *= 1.0 - 0.3 * (1.0 - band(uv.y, 0.12, 100.0)) * wall;
        c = mix(c, u_accent, band(uv.y, 1.2, 1.32) * 0.85 * wall * step(1.5, v_base + 99.0));
    } else if (m == 15) {
        c *= 1.0 - 0.34 * seam(uv.x, 2.0, 0.09);
    } else if (m == 16) {
        if (N.y < 0.5) {
            float top = smoothstep(0.8, 0.8 + fwidth(uv.y), uv.y);
            float st = step(0.5, fract((uv.x + uv.y) * 2.0));
            c = mix(c, mix(u_accent, vec3(0.12), st), top);
        }
    } else if (m == 20) {
        c *= 1.0 - 0.3 * (1.0 - band(uv.y, 0.1, 100.0)) * wall;
    }
    float ao = v_ao;
    float hgt = v_pos.y - v_base;
    float pud = 0.0;
    if (u_q > 0.5) c *= 0.93 + 0.14 * fbm(v_pos.xz * 0.31 + v_pos.y * 0.2);  // no two metres quite alike
    if (N.y < 0.5) {
        ao *= mix(0.66, 1.0, smoothstep(0.0, 0.9, hgt));
        c *= mix(0.86, 1.0, smoothstep(0.0, 0.16, hgt));
        if (m == 8 || m == 9 || m == 13 || m == 18 || m == 19) {  // a skirting course along the foot of a wall
            float sk = 1.0 - smoothstep(0.15, 0.15 + fwidth(hgt) * 1.5, hgt);
            c = mix(c, base * 0.52 + 0.04, sk * 0.85);
            c *= 1.0 - 0.3 * band(hgt, 0.15, 0.18);
        }
        if (u_q > 0.5 && m != 21) {  // rain streaks and splash-back
            float g = fbm(vec2(uv.x * 0.9, v_pos.y * 0.22));
            c *= 1.0 - 0.16 * smoothstep(0.5, 0.85, g);
            c *= 1.0 - 0.1 * (1.0 - smoothstep(0.0, 0.5, hgt)) * vnoise(vec2(uv.x * 2.3, 1.0));
        }
    } else if (N.y > 0.5) {
        for (int i = 0; i < 2; i++) {  // the site's letter, stencilled on the floor in a ring
            vec4 mk = u_mark[i];
            vec2 q = (v_pos.xz - mk.xy) / max(mk.z, 0.01);
            if (mk.z > 0.0 && abs(q.x) < 1.5 && abs(q.y) < 1.5 && v_pos.y < 1.6) {
                float aa = fwidth(q.x) * 1.5;
                float d = min(letter(vec2(q.x, -q.y), mk.w) - 0.1, abs(length(q) - 1.25) - 0.06);
                float worn = 0.6 + 0.4 * smoothstep(0.3, 0.5, vnoise(v_pos.xz * 7.0));
                c = mix(c, u_accent, (1.0 - smoothstep(0.0, aa, d)) * 0.8 * worn);
            }
        }
        if (u_wet > 0.0 && v_in < 0.5 && m < 8)
            pud = smoothstep(0.42, 0.62, fbm(v_pos.xz * 0.45 + 3.0)) * u_wet;
        c *= 1.0 - 0.3 * pud;
        for (int i = 0; i < 2; i++) {  // the painted edge of a site
            vec4 r = u_site[i];
            vec2 q = v_pos.xz;
            if (q.x > r.x - 0.2 && q.x < r.z + 0.2 && q.y > r.y - 0.2 && q.y < r.w + 0.2) {
                float e = min(min(abs(q.x - r.x), abs(q.x - r.z)), min(abs(q.y - r.y), abs(q.y - r.w)));
                float ln = 1.0 - smoothstep(0.07, 0.07 + fwidth(q.x) * 1.5, e);
                float dash = step(0.35, fract((q.x + q.y) * 0.5));
                c = mix(c, u_accent, ln * dash * 0.85 * step(v_pos.y, 1.6));
            }
        }
    }
    if (u_wet > 0.0 && v_in < 0.5 && N.y > 0.5) {  // rain on the ground: darker, and it shines
        rough = mix(rough, 0.26, 0.65 * u_wet);
        c *= 1.0 - 0.16 * u_wet;
    }
    n = normalize(mix(n, N, pud));
    vec3 lit = c * lighting(v_pos, n, ao * tao, v_in);
    float sm = 1.0 - rough;
    if (sm > 0.18 && u_q > 0.5) lit += gloss(v_pos, n, 6.0 + sm * sm * 150.0) * sm * sm * 1.2 * tao;
    if (pud > 0.0) {  // standing water: the sky and the lamps in it
        float fres = pow(1.0 - max(normalize(u_cam - v_pos).y, 0.0), 4.0);
        lit += pud * (u_amb_sky * fres * 0.9 + gloss(v_pos, n, 50.0) * 0.8);
    }
    o = vec4(fogged(lit, v_pos), 1.0);
}
"""

_DEPTH_VS = """#version 330 core
layout(location = 0) in vec3 a_pos;
uniform mat4 u_vp;
void main() { gl_Position = u_vp * vec4(a_pos, 1.0); }
"""
_DEPTH_FS = """#version 330 core
out vec4 o;
void main() { o = vec4(gl_FragCoord.z, 0.0, 0.0, 1.0); }
"""

_BOX_VS = """#version 330 core
layout(location = 0) in vec3 a_p; layout(location = 1) in vec3 a_n;
layout(location = 2) in vec3 i_c; layout(location = 3) in vec3 i_x; layout(location = 4) in vec3 i_y;
layout(location = 5) in vec3 i_z; layout(location = 6) in vec4 i_col;
uniform mat4 u_vp; uniform float u_grow;
out vec3 v_pos; out vec3 v_nrm; out vec4 v_col;
void main() {
    vec3 ax = i_x, ay = i_y, az = i_z;
    if (u_grow > 0.0) {
        ax += normalize(ax) * u_grow; ay += normalize(ay) * u_grow; az += normalize(az) * u_grow;
    }
    vec3 p = i_c + ax * a_p.x + ay * a_p.y + az * a_p.z;
    v_pos = p;
    v_nrm = normalize(i_x * a_n.x + i_y * a_n.y + i_z * a_n.z);
    v_col = i_col;
    gl_Position = u_vp * vec4(p, 1.0);
}
"""

_BOX_FS = "#version 330 core\n" + _LIGHT + """
in vec3 v_pos; in vec3 v_nrm; in vec4 v_col;
uniform float u_mode; uniform vec4 u_flat; uniform float u_indoor;
out vec4 o;
void main() {
    if (u_mode > 0.5) { o = u_flat; return; }
    vec3 n = normalize(v_nrm);
    if (v_col.a > 0.5) { o = vec4(v_col.rgb * 1.9, 1.0); return; }
    vec3 lit = v_col.rgb * lighting(v_pos, n, 0.92, u_indoor);
    lit += v_col.rgb * 0.06 * pow(1.0 - max(dot(n, normalize(u_cam - v_pos)), 0.0), 2.0);
    o = vec4(fogged(lit, v_pos), 1.0);
}
"""

_DECAL_VS = """#version 330 core
layout(location = 0) in vec4 i_p; layout(location = 1) in vec4 i_col; layout(location = 2) in vec4 i_k;
uniform mat4 u_vp;
out vec2 v_q; out vec4 v_col; flat out vec4 v_k; out vec3 v_pos;
void main() {
    float u = float(gl_VertexID & 1) * 2.0 - 1.0, v = float(gl_VertexID >> 1) * 2.0 - 1.0;
    vec3 p = i_p.xyz + vec3(u, 0.0, v) * i_p.w;
    v_q = vec2(u, v); v_col = i_col; v_k = i_k; v_pos = p;
    gl_Position = u_vp * vec4(p, 1.0);
}
"""

_DECAL_FS = """#version 330 core
in vec2 v_q; in vec4 v_col; flat in vec4 v_k; in vec3 v_pos;
uniform float u_time;
out vec4 o;
float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float vnoise(vec2 p) {
    vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
void main() {
    float r = length(v_q);
    if (r > 1.0) discard;
    int kind = int(v_k.x + 0.5);
    float a = 0.0;
    vec3 c = v_col.rgb;
    if (kind == 0) {  // a soft shadow under a walker
        a = (1.0 - smoothstep(0.2, 1.0, r)) * v_col.a;
    } else if (kind == 1) {  // a ring going outwards
        float w = v_k.y;
        a = (1.0 - smoothstep(0.0, 0.06, abs(r - w))) * v_col.a * (1.0 - w * 0.6);
        a += (1.0 - smoothstep(0.0, w, r)) * 0.06 * v_col.a;
    } else if (kind == 2) {  // a field on the ground
        float edge = smoothstep(0.9, 0.97, r) * (1.0 - smoothstep(0.985, 1.0, r));
        float flow = vnoise(v_pos.xz * 1.3 + vec2(u_time * 0.5, -u_time * 0.3));
        float rings = 0.5 + 0.5 * sin(r * 16.0 - u_time * 2.5);
        a = (0.18 + 0.2 * flow + 0.1 * rings) * (1.0 - smoothstep(0.92, 1.0, r)) + edge * 0.8;
        a *= v_col.a;
    } else if (kind == 3) {  // fire
        float n1 = vnoise(v_pos.xz * 2.4 + vec2(0.0, u_time * 2.2));
        float n2 = vnoise(v_pos.xz * 5.0 - vec2(u_time * 1.6, 0.0));
        float f = n1 * 0.65 + n2 * 0.35;
        c = mix(vec3(1.0, 0.32, 0.05), vec3(1.0, 0.86, 0.3), smoothstep(0.35, 0.75, f));
        a = smoothstep(0.22, 0.5, f + (1.0 - r) * 0.35) * (1.0 - smoothstep(0.85, 1.0, r)) * v_col.a;
    } else {  // static: flickering cells
        vec2 g = floor(v_pos.xz * 3.0);
        float fl = step(0.55, hash(g + floor(u_time * 12.0)));
        a = (0.12 + 0.35 * fl) * (1.0 - smoothstep(0.9, 1.0, r)) * v_col.a;
        a += smoothstep(0.93, 0.97, r) * (1.0 - smoothstep(0.985, 1.0, r)) * 0.7 * v_col.a;
    }
    o = vec4(c, clamp(a, 0.0, 1.0));
}
"""

_SPHERE_VS = """#version 330 core
layout(location = 0) in vec3 a_p;
layout(location = 1) in vec4 i_p; layout(location = 2) in vec4 i_col;
uniform mat4 u_vp; uniform float u_time;
out vec3 v_pos; out vec3 v_nrm; out vec4 v_col; out vec3 v_loc;
void main() {
    float wob = 1.0 + 0.05 * sin(a_p.x * 5.0 + u_time * 0.9 + i_col.a) * sin(a_p.y * 4.0 - u_time * 0.7)
        + 0.04 * sin(a_p.z * 6.0 + u_time * 1.1);
    if (i_col.a < 0.0) wob = 1.0;
    vec3 p = i_p.xyz + a_p * i_p.w * wob;
    v_pos = p; v_nrm = a_p; v_col = i_col; v_loc = a_p;
    gl_Position = u_vp * vec4(p, 1.0);
}
"""

_SPHERE_FS = "#version 330 core\n" + _LIGHT + """
in vec3 v_pos; in vec3 v_nrm; in vec4 v_col; in vec3 v_loc;
uniform float u_time;
out vec4 o;
void main() {
    vec3 n = normalize(v_nrm);
    vec3 v = normalize(u_cam - v_pos);
    float facing = abs(dot(n, v));
    if (v_col.a < 0.0) {  // a shell of light: brightest at its rim
        float rim = pow(1.0 - facing, 2.2);
        float bandy = 0.5 + 0.5 * sin(v_loc.y * 22.0 - u_time * 3.0);
        o = vec4(v_col.rgb * 1.5, clamp(rim * 0.85 + 0.05 + bandy * 0.05, 0.0, 1.0) * -v_col.a);
        return;
    }
    // smoke: billows drawn from where the pixel is in the world, so neighbouring balls read as one cloud
    vec2 w = v_pos.xz * 0.9 + v_pos.y * vec2(0.7, -0.5);
    float puff = vnoise(w + u_time * 0.08) * 0.6 + vnoise(w * 2.6 - u_time * 0.11) * 0.4;
    float a = smoothstep(0.0, 0.34, facing + (puff - 0.5) * 0.4);
    if (a < 0.03) discard;
    if (!gl_FrontFacing) n = -n;
    vec3 soft = normalize(n + vec3(0.0, 0.5, 0.0));  // a cloud is lit from all over its top, not from one side
    vec3 base = v_col.rgb * (0.7 + 0.42 * puff) * mix(0.72, 1.0, soft.y * 0.5 + 0.5);
    vec3 lit = base * (lighting(v_pos, soft, 1.0, 0.0) * 0.62 + 0.3);
    o = vec4(fogged(lit, v_pos), a);
}
"""

_BEAM_VS = """#version 330 core
layout(location = 0) in vec3 i_a; layout(location = 1) in vec3 i_b; layout(location = 2) in vec4 i_col;
uniform mat4 u_vp; uniform vec3 u_cam;
out vec2 v_q; out vec4 v_col;
void main() {
    float u = float(gl_VertexID & 1), v = float(gl_VertexID >> 1) * 2.0 - 1.0;
    vec3 p = mix(i_a, i_b, u);
    vec3 side = normalize(cross(i_b - i_a, u_cam - p) + vec3(1e-5));
    float dist = length(u_cam - p);
    p += side * v * i_col.a * (0.6 + dist * 0.03);
    v_q = vec2(u, v); v_col = i_col;
    gl_Position = u_vp * vec4(p, 1.0);
}
"""
_BEAM_FS = """#version 330 core
in vec2 v_q; in vec4 v_col; out vec4 o;
void main() {
    float k = (1.0 - v_q.y * v_q.y) * smoothstep(0.0, 0.25, v_q.x);
    o = vec4(v_col.rgb * k, 1.0);
}
"""

_GLOW_VS = """#version 330 core
layout(location = 0) in vec4 a_p; layout(location = 1) in vec4 a_c;
uniform mat4 u_vp; uniform vec3 u_right; uniform vec3 u_up; uniform vec3 u_cam;
out vec2 v_q; out vec4 v_c;
void main() {
    float u = float(gl_VertexID & 1) * 2.0 - 1.0, v = float(gl_VertexID >> 1) * 2.0 - 1.0;
    vec3 p = a_p.xyz + (u_right * u + u_up * v) * a_p.w;
    v_q = vec2(u, v); v_c = a_c;
    gl_Position = u_vp * vec4(p, 1.0);
}
"""
_GLOW_FS = """#version 330 core
in vec2 v_q; in vec4 v_c; out vec4 o;
void main() {
    float k = exp(-dot(v_q, v_q) * 4.5) - exp(-4.5);
    if (k <= 0.0) discard;
    o = vec4(v_c.rgb * v_c.a * k, 1.0);
}
"""

_BARRIER_VS = """#version 330 core
layout(location = 0) in vec3 a_pos; layout(location = 1) in vec2 a_uv;
uniform mat4 u_vp;
out vec2 v_uv;
void main() { v_uv = a_uv; gl_Position = u_vp * vec4(a_pos, 1.0); }
"""
_BARRIER_FS = """#version 330 core
in vec2 v_uv; out vec4 o;
uniform vec3 u_col; uniform float u_time;
void main() {
    float st = step(0.5, fract((v_uv.x + v_uv.y) * 1.2 - u_time * 0.25));
    float top = 1.0 - smoothstep(2.2, 3.0, v_uv.y);
    float foot = 1.0 - smoothstep(0.0, 0.5, v_uv.y);
    o = vec4(u_col, (0.1 + 0.16 * st + 0.3 * foot) * top);
}
"""

_FULL_VS = """#version 330 core
out vec2 v_ndc;
void main() {
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2)) * 2.0 - 1.0;
    v_ndc = p; gl_Position = vec4(p, 1.0, 1.0);
}
"""
_SKY_FS = """#version 330 core
in vec2 v_ndc; out vec4 o;
uniform vec3 u_r; uniform vec3 u_u; uniform vec3 u_f; uniform float u_time; uniform vec3 u_top; uniform vec3 u_low;
uniform vec3 u_fog; uniform vec3 u_sundir; uniform vec3 u_disc; uniform vec3 u_sky;  // clouds, stars, night
float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float vnoise(vec2 p) {
    vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
void main() {
    vec3 d = normalize(u_f + u_r * v_ndc.x - u_u * v_ndc.y);
    float el = d.y;
    vec3 c = mix(u_low, u_top, pow(clamp(el, 0.0, 1.0), 0.5));
    float sd = max(dot(d, u_sundir), 0.0);
    float k = 0.0;
    if (el > 0.01) {
        vec2 cp = d.xz / (el + 0.06) * 0.75 + vec2(u_time * 0.011, u_time * 0.004);
        float n = vnoise(cp) * 0.5 + vnoise(cp * 2.1 + 5.0) * 0.27 + vnoise(cp * 4.7 + 9.0) * 0.15
            + vnoise(cp * 9.8 + 2.0) * 0.08;
        float cov = mix(0.8, 0.4, u_sky.x);
        k = smoothstep(cov, cov + 0.2, n) * smoothstep(0.01, 0.2, el);
        float thick = smoothstep(cov, cov + 0.5, n);  // the middle of a cloud is in its own shade
        vec3 bright = mix(u_low, vec3(1.0), 0.6 * (1.0 - u_sky.z)) + u_disc * 0.3 * pow(sd, 3.0);
        vec3 shade = mix(u_top, u_low, 0.5) * mix(0.8, 0.5, u_sky.z);
        c = mix(c, mix(bright, shade, thick * 0.7), k * 0.85);
    }
    if (u_sky.y > 0.0 && el > 0.0) {
        vec2 sp = d.xz / (el + 0.35) * 70.0;
        vec2 g = fract(sp) - 0.5;
        float tw = 0.7 + 0.3 * sin(u_time * 2.0 + hash(floor(sp)) * 40.0);
        c += step(0.985, hash(floor(sp))) * smoothstep(0.22, 0.0, length(g)) * u_sky.y * (1.0 - k) * tw
            * smoothstep(0.02, 0.25, el);
    }
    c += u_disc * (smoothstep(0.9993, 0.9996, sd) * 2.4 + pow(sd, 300.0) * 0.9 + pow(sd, 10.0) * 0.2) * (1.0 - k * 0.8);
    float az = atan(d.z, d.x) * 9.5;
    float cell = floor(az);
    float h = 0.012 + hash(vec2(cell, 3.0)) * 0.045 + step(0.82, hash(vec2(cell, 9.0))) * 0.05;
    if (el < h) {
        c = mix(u_fog * 0.62, u_fog, clamp(el / 0.12, 0.0, 1.0) * 0.5 + 0.2);
        vec2 win = vec2(fract(az * 6.0), el * 220.0);  // lit windows in the far town, at night
        c += vec3(1.0, 0.8, 0.5) * u_sky.z * step(0.93, hash(floor(vec2(az * 6.0, win.y)))) * step(0.004, el) * 0.7;
    }
    if (el < 0.0) c = u_fog * 0.8;
    c = mix(c, u_fog, exp(-abs(el) * 26.0) * 0.5);
    o = vec4(c, 1.0);
}
"""

_BRIGHT_FS = """#version 330 core
in vec2 v_ndc; out vec4 o;
uniform sampler2D u_tex; uniform vec2 u_px; uniform float u_cut;
void main() {  // a quarter-size copy of what is brighter than paper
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
uniform vec3 u_grade; uniform vec2 u_edge;
vec3 knee(vec3 c) { vec3 e = max(c - 0.8, 0.0); return min(c, 0.8) + e / (1.0 + e * 3.5); }
float luma(vec3 c) { return dot(min(c, 2.0), vec3(0.299, 0.587, 0.114)); }
vec3 edged(vec2 uv) {
    // the low setting has one sample a pixel: where neighbours differ, mix along the edge (after Lottes' FXAA)
    vec3 m = texture(u_tex, uv).rgb;
    float nw = luma(texture(u_tex, uv + vec2(-0.5, -0.5) * u_edge).rgb), ne = luma(texture(u_tex, uv + vec2(0.5, -0.5) * u_edge).rgb);
    float sw = luma(texture(u_tex, uv + vec2(-0.5, 0.5) * u_edge).rgb), se = luma(texture(u_tex, uv + vec2(0.5, 0.5) * u_edge).rgb);
    float lm = luma(m);
    float lo = min(lm, min(min(nw, ne), min(sw, se))), hi = max(lm, max(max(nw, ne), max(sw, se)));
    if (hi - lo < max(0.04, hi * 0.12)) return m;  // flat: leave the texture's own detail alone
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
    c = knee(c) * u_grade;
    float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
    c = mix(vec3(l), c, 1.08);  // a little more colour, a little more bite
    c = mix(c, c * c * (3.0 - 2.0 * c), 0.22);
    vec2 v = v_ndc * 0.5;
    c *= clamp(1.0 - dot(v, v) * u_amount, 0.0, 1.0);
    c += (fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) - 0.5) / 255.0;
    o = vec4(c, 1.0);
}
"""

_MESH_VS = """#version 330 core
layout(location = 0) in vec3 a_pos; layout(location = 1) in vec3 a_nrm; layout(location = 2) in vec3 a_snrm;
layout(location = 3) in vec3 a_col; layout(location = 4) in vec3 a_k;
uniform mat4 u_vp; uniform mat4 u_b[16]; uniform float u_grow; uniform vec3 u_eye;
out vec3 v_pos; out vec3 v_nrm; out vec3 v_col; out float v_ao; flat out float v_kind; out vec3 v_lp; out vec3 v_ln;
flat out vec3 v_m0; flat out vec3 v_m1; flat out vec3 v_m2;
void main() {
    mat4 M = u_b[int(a_k.z + 0.5)];
    vec3 p = (M * vec4(a_pos, 1.0)).xyz;
    if (u_grow > 0.0)  // the outline's shell: out along the smoothed normal, a little more with distance
        // ...and a hand's breadth away from the eye, so one limb's shell does not draw lines across the next
        p += normalize(mat3(M) * a_snrm) * u_grow * (0.7 + length(p - u_eye) * 0.05) + normalize(p - u_eye) * 0.14;
    mat3 M3 = mat3(M);
    v_pos = p; v_nrm = M3 * a_nrm; v_col = a_col; v_ao = a_k.x; v_kind = a_k.y;
    v_lp = a_pos; v_ln = a_nrm; v_m0 = M3[0]; v_m1 = M3[1]; v_m2 = M3[2];  // the texture is laid on the part at rest
    gl_Position = u_vp * vec4(p, 1.0);
}
"""
_MESH_FS = "#version 330 core\n" + _LIGHT + """
in vec3 v_pos; in vec3 v_nrm; in vec3 v_col; in float v_ao; flat in float v_kind; in vec3 v_lp; in vec3 v_ln;
flat in vec3 v_m0; flat in vec3 v_m1; flat in vec3 v_m2;
uniform float u_mode; uniform vec4 u_flat; uniform float u_indoor; uniform vec3 u_team; uniform vec3 u_tint;
uniform float u_gt; uniform float u_rimk;
uniform sampler2DArray u_tc; uniform sampler2DArray u_tn; uniform float u_nm; uniform float u_tsz[12];
out vec4 o;
void main() {
    if (u_mode > 0.5) { o = u_flat; return; }
    int kk = int(v_kind + 0.5);
    int k = kk & 7;        // what kind of surface
    int tex = kk >> 3;     // what it is made of: 0 nothing, else a texture layer + 1
    vec3 c = v_col;
    if (k == 3) c *= u_team; else if (k == 5) c *= u_tint;
    if (k == 2) {  // a light: a strong colour burns (and blooms), a pale pane only shines
        c *= mix(vec3(1.0), u_tint, u_gt);
        o = vec4(c * (1.05 + 1.3 * (1.0 - min(c.r, min(c.g, c.b)))), 1.0);
        return;
    }
    vec3 n = normalize(v_nrm);
    float rough = k == 1 ? 0.5 : 0.85;
    float tao = 1.0;
    float sz = tex > 0 ? u_tsz[tex - 1] : 0.0;
    if (sz > 0.0) {  // laid on from the three sides and mixed by which way the surface faces
        float lay = float(tex - 1);
        vec3 w = abs(normalize(v_ln));
        w = w * w; w = w * w; w /= w.x + w.y + w.z;
        vec3 q = v_lp * sz;
        vec3 tcm = texture(u_tc, vec3(q.zy, lay)).rgb * w.x + texture(u_tc, vec3(q.xz, lay)).rgb * w.y
                 + texture(u_tc, vec3(q.xy, lay)).rgb * w.z;
        c = mix(vec3(dot(c, vec3(0.3333)) * 1.25 + 0.12), c, tcm.g) * tcm.r * 2.0;
        rough = tcm.b;
        if (u_nm > 0.5) {
            vec3 nx = texture(u_tn, vec3(q.zy, lay)).rgb, ny = texture(u_tn, vec3(q.xz, lay)).rgb,
                 nz = texture(u_tn, vec3(q.xy, lay)).rgb;
            vec2 dx = nx.rg * 2.0 - 1.0, dy = ny.rg * 2.0 - 1.0, dz = nz.rg * 2.0 - 1.0;
            vec3 dl = w.x * vec3(0.0, dx.y, dx.x) + w.y * vec3(dy.x, 0.0, dy.y) + w.z * vec3(dz.x, dz.y, 0.0);
            n = normalize(n + mat3(v_m0, v_m1, v_m2) * dl);
            tao = nx.b * w.x + ny.b * w.y + nz.b * w.z;
        }
    }
    vec3 v = normalize(u_cam - v_pos);
    if (dot(n, v) < -0.2) n = -n;
    float ao = v_ao * tao;
    vec3 lit = c * mix(1.0, ao, 0.3) * lighting(v_pos, n, ao, u_indoor);
    float fres = pow(1.0 - max(dot(n, v), 0.0), 3.0);
    vec3 sky = mix(u_amb_sky, u_amb_in, u_indoor);
    float sm = 1.0 - rough;
    if (k == 1) lit += (gloss(v_pos, n, 6.0 + sm * sm * 90.0) * (0.25 + sm * 0.6) + sky * fres * 0.35) * (0.4 + c) * ao;
    else if (k == 4) lit = c * 0.35 * lighting(v_pos, n, 1.0, u_indoor) + gloss(v_pos, n, 90.0) + sky * (0.08 + fres * 0.8);
    else if (sm > 0.2) lit += gloss(v_pos, n, 6.0 + sm * sm * 120.0) * sm * 0.3 * ao;
    lit += sky * fres * u_rimk * (0.35 + 0.65 * v_ao);  // a rim of sky light lifts the shape off what is behind it
    o = vec4(fogged(lit, v_pos), 1.0);
}
"""

_MARK_VS = """#version 330 core
layout(location = 0) in vec4 i_p; layout(location = 1) in vec4 i_n;
uniform mat4 u_vp;
out vec2 v_q; out float v_a; out vec3 v_pos;
void main() {
    float u = float(gl_VertexID & 1) * 2.0 - 1.0, v = float(gl_VertexID >> 1) * 2.0 - 1.0;
    vec3 n = i_n.xyz;
    vec3 t = normalize(cross(n, abs(n.y) < 0.9 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0)));
    vec3 b = cross(n, t);
    vec3 p = i_p.xyz + n * 0.012 + (t * u + b * v) * i_p.w;
    v_q = vec2(u, v); v_a = i_n.w; v_pos = p;
    gl_Position = u_vp * vec4(p, 1.0);
}
"""
_MARK_FS = """#version 330 core
in vec2 v_q; in float v_a; in vec3 v_pos; out vec4 o;
float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
void main() {  // a bullet hole: a dark pit, a pale chipped ring, cracks
    float ang = atan(v_q.y, v_q.x);
    float seed = hash(floor(v_pos.xz * 40.0) + floor(v_pos.y * 40.0));
    float r = length(v_q) * (1.0 + 0.22 * sin(ang * 5.0 + seed * 20.0) + 0.1 * sin(ang * 11.0 + seed * 7.0));
    float pit = 1.0 - smoothstep(0.26, 0.36, r);
    float chip = (1.0 - smoothstep(0.5, 0.85, r)) * (1.0 - pit);
    float crack = (1.0 - smoothstep(0.0, 0.07, abs(fract(ang * 0.8 + seed) - 0.5))) * (1.0 - smoothstep(0.4, 1.0, r));
    vec3 c = mix(vec3(0.62, 0.6, 0.57), vec3(0.03), max(pit, crack * 0.8));
    o = vec4(c, clamp(pit + chip * 0.55 + crack * 0.5, 0.0, 1.0) * v_a);
}
"""


# --- geometry --------------------------------------------------------------------------------------------------------

def build_world(m: GameMap) -> np.ndarray:
    """The map's floors, walls, cover, decks and roofs as rows of VERT floats."""
    rows: list = []
    W, H = m.W, m.H
    hl = [[float(v) for v in row] for row in m.hgt.tolist()]
    mat = m.mat.tolist()
    floor = m.floor.tolist()
    roof = m.roof.tolist()

    def quad(p: list, n: tuple, uv: list, info: tuple, ao: tuple = (1.0, 1.0, 1.0, 1.0)) -> None:
        for i in (0, 1, 2, 0, 2, 3):
            rows.append((*p[i], *n, *uv[i], info[0], ao[i], info[1], info[2]))

    def hh(x: int, y: int) -> float:
        return hl[y][x] if 0 <= x < W and 0 <= y < H else 99.0

    for y in range(H):
        for x in range(W):
            h = hl[y][x]
            indoor = 1.0 if roof[y][x] else 0.0
            if h < 4.9:  # a top you can see: the floor, a crate, a deck
                mt = floor[y][x] if h == 0.0 else mat[y][x]
                ao = []
                for cx, cy in ((x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1)):
                    n = 0
                    for ox, oy in ((-1, -1), (0, -1), (-1, 0), (0, 0)):
                        if hh(cx + ox, cy + oy) > h + 0.5:
                            n += 1
                    ao.append(1.0 - 0.15 * n)
                quad([(x, h, y), (x + 1, h, y), (x + 1, h, y + 1), (x, h, y + 1)], (0.0, 1.0, 0.0),
                     [(x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1)], (mt, indoor, h), tuple(ao))
                if roof[y][x]:
                    quad([(x, ROOF, y), (x + 1, ROOF, y), (x + 1, ROOF, y + 1), (x, ROOF, y + 1)], (0.0, -1.0, 0.0),
                         [(x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1)], (M_ROOF, 1.0, ROOF))
            if h <= 0.0:
                continue
            mt = mat[y][x]
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if not (0 <= nx < W and 0 <= ny < H):
                    continue
                nh = hl[ny][nx]
                if nh >= h:
                    continue
                nin = 1.0 if roof[ny][nx] else 0.0
                top = min(h, ROOF) if roof[ny][nx] else h
                if top <= nh:
                    continue
                if dx:
                    X = x + (1 if dx > 0 else 0)
                    a, b = ((X, y + 1), (X, y)) if dx > 0 else ((X, y), (X, y + 1))
                    ua, ub = a[1], b[1]
                else:
                    Y = y + (1 if dy > 0 else 0)
                    a, b = ((x, Y), (x + 1, Y)) if dy > 0 else ((x + 1, Y), (x, Y))
                    ua, ub = a[0], b[0]
                # an inside corner (something tall beside the foot of this face) holds less light
                if dx:
                    ka = 0.72 if hh(nx, a[1] if a[1] > y else y - 1) > nh + 0.5 else 1.0
                    kb = 0.72 if hh(nx, b[1] if b[1] > y else y - 1) > nh + 0.5 else 1.0
                else:
                    ka = 0.72 if hh(a[0] if a[0] > x else x - 1, ny) > nh + 0.5 else 1.0
                    kb = 0.72 if hh(b[0] if b[0] > x else x - 1, ny) > nh + 0.5 else 1.0
                quad([(a[0], nh, a[1]), (b[0], nh, b[1]), (b[0], top, b[1]), (a[0], top, a[1])], (dx, 0.0, dy),
                     [(ua, nh), (ub, nh), (ub, top), (ua, top)], (mt, nin, nh), (ka, kb, kb, ka))
    dressing.roofs(m, quad)  # every block of wall ends in a pitched roof, not a flat edge against the sky
    return np.asarray(rows, F32) if rows else np.zeros((0, VERT), F32)


def build_barriers(m: GameMap) -> dict:
    """The buy-phase fences: for each side, the edges between where it may stand and where it may not."""
    out = {}
    hl = m.hl
    for side, mask in m.zones.items():
        rows: list = []
        for y in range(1, m.H - 1):
            for x in range(1, m.W - 1):
                if not mask[y, x] or hl[y][x] >= 2.0:
                    continue
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if mask[ny, nx] or hl[ny][nx] >= 2.0:
                        continue
                    if dx:
                        X = x + (1 if dx > 0 else 0)
                        a, b = (X, y), (X, y + 1)
                    else:
                        Y = y + (1 if dy > 0 else 0)
                        a, b = (x, Y), (x + 1, Y)
                    quad = [(a[0], 0.0, a[1], 0.0, 0.0), (b[0], 0.0, b[1], 1.0, 0.0), (b[0], 3.0, b[1], 1.0, 3.0),
                            (a[0], 3.0, a[1], 0.0, 3.0)]
                    for i in (0, 1, 2, 0, 2, 3):
                        rows.append(quad[i])
        out[side] = np.asarray(rows, F32) if rows else np.zeros((0, 5), F32)
    return out


def _cube() -> np.ndarray:
    faces = (((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, 1), (0, 1, 0)), ((0, 1, 0), (0, 0, 1), (1, 0, 0)),
             ((0, -1, 0), (1, 0, 0), (0, 0, 1)), ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (0, 1, 0), (1, 0, 0)))
    rows = []
    for n, u, v in faces:
        n, u, v = np.array(n, float), np.array(u, float), np.array(v, float)
        c = [n - u - v, n + u - v, n + u + v, n - u + v]
        for i in (0, 1, 2, 0, 2, 3):
            rows.append((*c[i], *n))
    return np.asarray(rows, F32)


def _sphere(seg: int = 22, rings: int = 14) -> np.ndarray:
    pts = []
    for j in range(rings + 1):
        th = math.pi * j / rings
        row = []
        for i in range(seg + 1):
            ph = 2 * math.pi * i / seg
            row.append((math.sin(th) * math.cos(ph), math.cos(th), math.sin(th) * math.sin(ph)))
        pts.append(row)
    rows = []
    for j in range(rings):
        for i in range(seg):
            a, b, c, d = pts[j][i], pts[j][i + 1], pts[j + 1][i + 1], pts[j + 1][i]
            rows += [a, b, c, a, c, d]
    return np.asarray(rows, F32)


class _Buf:
    __slots__ = ("count", "vao", "vbo")

    def __init__(self) -> None:
        self.vao = QOpenGLVertexArrayObject()
        self.vbo = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        self.count = 0


class Frame:
    """What to draw this frame besides the map (lists of rows; see the shaders' instance layouts)."""

    def __init__(self) -> None:
        self.boxes: list = []  # 16: centre, half-axes x y z, colour, flag
        self.outline: list = []  # the enemies' boxes again
        self.xray: list = []  # marked enemies, seen through walls
        self.view: list = []  # the player's own hands and gun
        self.decals: list = []  # 12: x up y radius, r g b a, kind k 0 0
        self.smokes: list = []  # 8: x up y radius, r g b seed
        self.shells: list = []  # 8: x up y radius, r g b -alpha
        self.beams: list = []  # 10: a, b, r g b width
        self.glows: list = []  # 8: x up y radius, r g b strength
        self.marks: list = []  # 8: x up y radius, normal, alpha: bullet holes
        # meshes: (name, matrices (16 floats a part, row by row, as one float32 array), the side's colour, the
        # agent's or gun's colour, indoors 0..1, flags: 1 outlined, 2 seen through walls, 4 its lights take the colour)
        self.meshes: list = []
        self.view_meshes: list = []  # the same, for the player's own hands and gun
        self.barriers = False
        self.vignette = 0.75


class Renderer:
    def __init__(self, m: GameMap, quality: int = 2) -> None:
        self.m = m
        self.scene = m.scene
        self.quality = min(max(int(quality), 0), 2)  # may be changed between frames
        self._q = -1  # the quality the buffers were made for
        self.hdr = True
        self.bloom: list = []
        self.out = None
        self.holes: list = []  # bullet holes, the newest last (scene.py keeps it)
        self.tex: list = [None, None, None, None]  # the map's colour and relief pictures, then those of things
        self.tex_bytes = 0  # what they take on the graphics card
        self.layers = self._layers()
        self.mesh_at: dict = {}
        self.ctx: QOpenGLContext | None = None
        self.surface: QOffscreenSurface | None = None
        self.f: QOpenGLExtraFunctions | None = None
        self.fbo = self.resolve = None
        self.shadow_fbo = None
        self.shadow_ok = False
        self.samples = 4
        self.fov = math.radians(90)
        self.vm_fov = math.radians(62)  # the player's own gun is drawn with a narrower lens
        self.view_w, self.view_h = 1280, 780
        self.cam = np.array([0.0, 1.6, 0.0])
        self.R = np.array([0.0, 0.0, 1.0])
        self.U = np.array([0.0, 1.0, 0.0])
        self.F = np.array([1.0, 0.0, 0.0])
        self.gpu = ""
        self.ms = 0.0
        self.flip_cull = False
        self.lamps = [(x, z, y, col, rad) for x, y, z, col, rad in m.lamps]
        self.near_lamps = self.lamps[:MAX_LAMPS]
        # where each site's letter is painted: the open floor nearest the middle of the site
        self.site_marks = []
        for i, st in enumerate(list(m.sites.values())[:2]):
            x0, y0, x1, y1 = st.rect
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            spots = [(abs(x + 0.5 - cx) + abs(y + 0.5 - cy), x, y) for y in range(int(y0) + 1, int(y1) - 1)
                     for x in range(int(x0) + 1, int(x1) - 1)
                     if all(m.hl[y + j][x + k] == m.hl[y][x] and m.hl[y][x] < 0.5 for j in (-1, 0, 1) for k in (-1, 0, 1))]
            if spots:
                _d, x, y = min(spots)
                self.site_marks.append((x + 0.5, y + 0.5, 1.0, float(i)))

    # --- set-up -------------------------------------------------------------------------------------------------

    def _layers(self) -> list:
        """For each of the map's materials: its texture layer, pictures a metre, turned, relief (all 0: none)."""
        idx = tex_index()
        pal = self.scene.get("pal", {})
        out = []
        for i in range(N_MATS):
            name, metres, turned, relief = SURFACE.get(i, ("concrete", 0, 0, 1.0))
            r, g, b = pal.get(i, (0.5, 0.5, 0.5))
            if i == dressing.M_PITCH:
                name = self.scene.get("roof", ("slate",))[0]
            if i in (F_SOFT, M_HEDGE):  # the palette says what the soft ground and the banks are here
                if min(r, g, b) > 0.6 and max(r, g, b) - min(r, g, b) < 0.2:
                    name = "snow"
                elif i == F_SOFT:
                    name = "turf" if g > r * 1.06 and g > b else "sand"
            if name in idx["world"]:
                out.append((float(idx["world"].index(name)), 1.0 / (metres or idx["size"].get(name, 2.0)),
                            float(turned), float(relief)))
            else:
                out.append((0.0, 0.0, 0.0, 0.0))
        return out

    def _make_textures(self) -> None:
        """The surface textures as layered pictures with their smaller copies: the map's (colour, relief), then
        those of agents, guns and scenery at half the size. The low setting takes half sizes and no relief."""
        T = QOpenGLTexture
        for t in self.tex:
            if t is not None:
                t.destroy()
        q = QUALITY[self.quality]
        idx = tex_index()
        self.tex, self.tex_bytes = [], 0
        for names, size in ((idx["world"], q["tex"]), (idx["things"], q["tex"] // 2)):
            for tag in ("c", "n"):
                if not names or (tag == "n" and not q["relief"]):
                    self.tex.append(None)
                    continue
                t = T(T.Target.Target2DArray)
                t.setFormat(T.TextureFormat.RGBA8_UNorm)
                t.setSize(size, size)
                t.setLayers(len(names))
                t.setMipLevels(int(math.log2(size)) + 1)
                t.allocateStorage(T.PixelFormat.BGRA, T.PixelType.UInt8)
                for i, name in enumerate(names):
                    t.setData(0, i, T.PixelFormat.BGRA, T.PixelType.UInt8, tex_pixels(name, tag, size))
                t.generateMipMaps()
                t.setMinMagFilters(T.Filter.LinearMipMapLinear, T.Filter.Linear)
                t.setWrapMode(T.WrapMode.Repeat)
                if q["aniso"] > 1.0 and T.hasFeature(T.Feature.AnisotropicFiltering):
                    t.setMaximumAnisotropy(q["aniso"])
                self.tex.append(t)
                self.tex_bytes += size * size * 4 * len(names) * 4 // 3
        self.f.glActiveTexture(GL_TEXTURE0)

    def _init(self) -> None:
        fmt = QSurfaceFormat()
        fmt.setVersion(3, 3)
        fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
        ctx = QOpenGLContext()
        ctx.setFormat(fmt)
        if not ctx.create():
            raise RuntimeError("Breach Point needs OpenGL 3.3 (no graphics context could be made)")
        surface = QOffscreenSurface()
        surface.setFormat(ctx.format())
        surface.create()
        if not ctx.makeCurrent(surface):
            raise RuntimeError("Breach Point could not use its graphics context")
        self.ctx, self.surface = ctx, surface
        f = self.f = QOpenGLExtraFunctions(ctx)
        f.initializeOpenGLFunctions()
        self.gpu = str(f.glGetString(0x1F01) or "")
        P = self._program
        self.p_world = P(_WORLD_VS, _WORLD_FS)
        self.p_depth = P(_DEPTH_VS, _DEPTH_FS)
        self.p_box = P(_BOX_VS, _BOX_FS)
        self.p_decal = P(_DECAL_VS, _DECAL_FS)
        self.p_sphere = P(_SPHERE_VS, _SPHERE_FS)
        self.p_beam = P(_BEAM_VS, _BEAM_FS)
        self.p_glow = P(_GLOW_VS, _GLOW_FS)
        self.p_barrier = P(_BARRIER_VS, _BARRIER_FS)
        self.p_sky = P(_FULL_VS, _SKY_FS)
        self.p_bright = P(_FULL_VS, _BRIGHT_FS)
        self.p_blur = P(_FULL_VS, _BLUR_FS)
        self.p_final = P(_FULL_VS, _FINAL_FS)
        self.p_mesh = P(_MESH_VS, _MESH_FS)
        self.p_mark = P(_MARK_VS, _MARK_FS)
        self.loc: dict = {}
        self.empty = QOpenGLVertexArrayObject()
        self.empty.create()
        # the map
        data = build_world(self.m)
        self.world = _Buf()
        self._layout(self.world, self.p_world, ((0, 0, 3), (1, 12, 3), (2, 24, 2), (3, 32, 4)), VERT * 4)
        self._fill(self.world, data, len(data))
        self.tris = len(data) // 3
        self.barrier = {}
        for side, rows in build_barriers(self.m).items():
            b = _Buf()
            self._layout(b, self.p_barrier, ((0, 0, 3), (1, 12, 2)), 20)
            self._fill(b, rows, len(rows))
            self.barrier[side] = b
        # instanced things
        self.cube = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        self.cube.create()
        self.cube.bind()
        raw = _cube().tobytes()
        self.cube.allocate(raw, len(raw))
        self.cube.release()
        self.ball = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
        self.ball.create()
        self.ball.bind()
        sph = _sphere()
        raw = sph.tobytes()
        self.ball.allocate(raw, len(raw))
        self.ball.release()
        self.ball_n = len(sph)
        self.boxes = self._instanced(self.p_box, self.cube, ((0, 0, 3), (1, 12, 3)), 24,
                                     ((2, 0, 3), (3, 12, 3), (4, 24, 3), (5, 36, 3), (6, 48, 4)), 64)
        self.spheres = self._instanced(self.p_sphere, self.ball, ((0, 0, 3),), 12, ((1, 0, 4), (2, 16, 4)), 32)
        self.decals = self._instanced(self.p_decal, None, (), 0, ((0, 0, 4), (1, 16, 4), (2, 32, 4)), 48)
        self.beams = self._instanced(self.p_beam, None, (), 0, ((0, 0, 3), (1, 12, 3), (2, 24, 4)), 40)
        self.glows = self._instanced(self.p_glow, None, (), 0, ((0, 0, 4), (1, 16, 4)), 32)
        self.marks = self._instanced(self.p_mark, None, (), 0, ((0, 0, 4), (1, 16, 4)), 32)
        # every mesh in one buffer: the agents, the guns, the hands, the charge, then this map's scenery in place
        blocks, first = [], 0
        for name in (*AGENT_ORDER, *WEAPONS, "hands", "charge"):
            ms = meshes.load(name)
            if ms is not None and len(ms.parts) <= MAX_PARTS:
                self.mesh_at[name] = (first, len(ms.verts))
                blocks.append(ms.verts)
                first += len(ms.verts)
        props = meshes.scenery(self.m)
        self.mesh_at["props"] = (first, len(props))
        blocks.append(props)
        data = np.concatenate(blocks)
        self.mesh_tris = len(data) // 3
        st = meshes.STRIDE * 4
        self.mesh = _Buf()
        self._layout(self.mesh, self.p_mesh, ((0, 0, 3), (1, 12, 3), (2, 24, 3), (3, 36, 3), (4, 48, 3)), st)
        self._fill(self.mesh, data, len(data))
        self.mesh_depth = QOpenGLVertexArrayObject()  # the same rows for the sun's depth picture: places only
        self.mesh_depth.create()
        self.mesh_depth.bind()
        self.mesh.vbo.bind()
        f.glEnableVertexAttribArray(0)
        self.p_depth.setAttributeBuffer(0, GL_FLOAT, 0, 3, st)
        self.mesh_depth.release()
        self.mesh.vbo.release()

    def _layout(self, b: _Buf, prog: QOpenGLShaderProgram, attrs: tuple, stride: int) -> None:
        f = self.f
        b.vao.create()
        b.vao.bind()
        b.vbo.create()
        b.vbo.bind()
        for loc, off, size in attrs:
            f.glEnableVertexAttribArray(loc)
            prog.setAttributeBuffer(loc, GL_FLOAT, off, size, stride)
        b.vao.release()
        b.vbo.release()

    def _instanced(self, prog: QOpenGLShaderProgram, mesh: QOpenGLBuffer | None, mesh_attrs: tuple, mesh_stride: int,
                   inst_attrs: tuple, inst_stride: int) -> _Buf:
        f = self.f
        b = _Buf()
        b.vao.create()
        b.vao.bind()
        if mesh is not None:
            mesh.bind()
            for loc, off, size in mesh_attrs:
                f.glEnableVertexAttribArray(loc)
                prog.setAttributeBuffer(loc, GL_FLOAT, off, size, mesh_stride)
        b.vbo.create()
        b.vbo.bind()
        for loc, off, size in inst_attrs:
            f.glEnableVertexAttribArray(loc)
            prog.setAttributeBuffer(loc, GL_FLOAT, off, size, inst_stride)
            f.glVertexAttribDivisor(loc, 1)
        b.vao.release()
        b.vbo.release()
        return b

    def _program(self, vs: str, fs: str) -> QOpenGLShaderProgram:
        prog = QOpenGLShaderProgram()
        ok = prog.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, vs)
        ok = prog.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, fs) and ok
        if not (ok and prog.link()):
            raise RuntimeError(f"Breach Point shader did not compile: {prog.log()}")
        return prog

    def _u(self, prog: QOpenGLShaderProgram, name: str) -> int:
        key = (id(prog), name)
        loc = self.loc.get(key)
        if loc is None:
            loc = self.loc[key] = prog.uniformLocation(name)
        return loc

    def _fill(self, b: _Buf, data, rows: int) -> None:  # noqa: ANN001
        raw = np.ascontiguousarray(data, F32).tobytes()
        b.vbo.bind()
        b.vbo.allocate(raw, len(raw))
        b.vbo.release()
        b.count = rows

    def _mat(self, prog: QOpenGLShaderProgram, name: str, m: np.ndarray) -> None:
        prog.setUniformValue(self._u(prog, name), QMatrix4x4(*[float(v) for v in m.reshape(-1)]))

    def _make_shadow(self) -> None:
        """A depth picture of the map and its scenery from the sun, once: the shader compares against it."""
        f = self.f
        sc = self.scene
        size = self.shadow_size = QUALITY[self.quality]["shadow"]
        d = np.array([sc["sun"][0], sc["sun"][1], sc["sun"][2]], float)
        d /= np.linalg.norm(d)
        r = np.cross(d, [0.0, 1.0, 0.0])
        r /= np.linalg.norm(r)
        u = np.cross(r, d)
        W, H = self.m.W, self.m.H
        corners = np.array([[x, y, z] for x in (0, W) for y in (0, 14.0) for z in (0, H)], float)
        px, py, pz = corners @ r, corners @ u, corners @ d
        mat = np.eye(4)
        for i, (axis, vals) in enumerate(((r, px), (u, py), (d, pz))):
            lo, hi = vals.min() - 0.5, vals.max() + 0.5
            mat[i, :3] = axis * 2.0 / (hi - lo)
            mat[i, 3] = -(hi + lo) / (hi - lo)
        self.light = mat.astype(F32)
        self.shadow_ok = False
        self.shadow_fbo = None
        for internal in (GL_R32F, GL_RGBA32F):
            fmt = QOpenGLFramebufferObjectFormat()
            fmt.setAttachment(QOpenGLFramebufferObject.Attachment.Depth)
            fmt.setInternalTextureFormat(internal)
            fbo = QOpenGLFramebufferObject(size, size, fmt)
            if fbo.isValid():
                self.shadow_fbo = fbo
                self.shadow_ok = True
                break
        if not self.shadow_ok:
            log.warning("Breach Point: no float framebuffer, sun shadows are off")
            return
        self.shadow_fbo.bind()
        f.glViewport(0, 0, size, size)
        f.glDisable(GL_BLEND)
        f.glDisable(GL_CULL_FACE)
        f.glEnable(GL_DEPTH_TEST)
        f.glDepthFunc(GL_LESS)
        f.glDepthMask(True)
        f.glClearColor(1.0, 1.0, 1.0, 1.0)
        f.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        prog = self.p_depth
        prog.bind()
        self._mat(prog, "u_vp", self.light)
        self.world.vao.bind()
        f.glDrawArrays(GL_TRIANGLES, 0, self.world.count)
        self.world.vao.release()
        first, count = self.mesh_at["props"]
        if count:
            self.mesh_depth.bind()
            f.glDrawArrays(GL_TRIANGLES, first, count)
            self.mesh_depth.release()
        self.shadow_fbo.release()
        self.shadow_tex = self.shadow_fbo.texture()

    def _setup(self) -> None:
        """Buffers that depend on the quality setting."""
        if self._q == self.quality:
            return
        self._q = self.quality
        self.samples = QUALITY[self.quality]["samples"]
        self.fbo = None
        self._make_shadow()
        self._make_textures()

    def warm_up(self, w: int = 0, h: int = 0) -> None:
        """Make everything now (behind the loading screen). With a size, also draw one frame holding one of each
        kind of thing, so the first smoke or tracer of the match does not cost a hitch."""
        if self.ctx is None:
            self._init()
            self.ctx.doneCurrent()
        if w > 16 and h > 16:
            cx, cy = self.m.W / 2, self.m.H / 2
            self.set_camera(cx, cy, 1.6, 0.3, -0.1, self.fov, w, h)
            fr = Frame()
            box = (cx + 2, 1.0, cy, 0.3, 0, 0, 0, 0.3, 0, 0, 0, 0.3, 0.5, 0.5, 0.5, 0.0)
            fr.boxes, fr.outline, fr.xray, fr.view = [box], [box], [box], [box]
            fr.decals = [(cx, 0.05, cy, 1.0, 1.0, 1.0, 1.0, 0.5, float(k), 0.5, 0.0, 0.0) for k in range(5)]
            fr.smokes = [(cx, 1.5, cy + 3, 1.0, 0.8, 0.8, 0.8, 1.0)]
            fr.shells = [(cx, 1.5, cy - 3, 1.0, 0.8, 0.8, 0.8, -0.5)]
            fr.beams = [(cx, 1.0, cy, cx + 3, 1.0, cy, 1.0, 1.0, 1.0, 0.01)]
            fr.glows = [(cx, 1.0, cy, 0.5, 1.0, 1.0, 1.0, 1.0)]
            fr.marks = [(cx, 1.0, cy, 0.05, 0.0, 1.0, 0.0, 1.0)]
            item = [("props", IDENT, (1.0, 1.0, 1.0), (1.0, 1.0, 1.0), 0.0, 3)]
            fr.meshes, fr.view_meshes = item, item
            fr.barriers = True
            self.render(fr, 0.0)

    def close(self) -> None:
        if self.ctx is None:
            return
        try:
            if self.ctx.makeCurrent(self.surface):
                bufs = [self.world, self.boxes, self.spheres, self.decals, self.beams, self.glows, self.marks,
                        self.mesh]
                self.mesh_depth.destroy()
                for t in self.tex:
                    if t is not None:
                        t.destroy()
                self.tex = [None, None, None, None]
                self.bloom, self.out = [], None
                for b in bufs + list(self.barrier.values()):
                    b.vao.destroy()
                    b.vbo.destroy()
                self.cube.destroy()
                self.ball.destroy()
                self.empty.destroy()
                self.fbo = self.resolve = self.shadow_fbo = None
                self.ctx.doneCurrent()
        except Exception:  # noqa: BLE001 - closing must never fail
            log.debug("Breach Point renderer close", exc_info=True)
        self.ctx = None
        self.surface = None

    def _target(self, w: int, h: int, internal: int, samples: int = 0, depth: bool = False):  # noqa: ANN202
        fmt = QOpenGLFramebufferObjectFormat()
        if depth:
            fmt.setAttachment(QOpenGLFramebufferObject.Attachment.Depth)
        fmt.setInternalTextureFormat(internal)
        if samples:
            fmt.setSamples(samples)
        fbo = QOpenGLFramebufferObject(max(w, 2), max(h, 2), fmt)
        if not samples and fbo.isValid():  # read smoothly, and never from beyond the edge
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
        self.hdr = True
        self.fbo = self._target(w, h, GL_RGBA16F, self.samples, True)
        self.resolve = self._target(w, h, GL_RGBA16F)
        if not (self.fbo.isValid() and self.resolve.isValid()):  # an old driver: plain colour, no bloom
            log.warning("Breach Point: no half-float framebuffer, bloom is off")
            self.hdr = False
            self.fbo = self._target(w, h, GL_RGB8, self.samples, True)
            self.resolve = self._target(w, h, GL_RGB8)
        self.out = self._target(w, h, GL_RGB8)
        self.bloom = []
        if self.hdr and QUALITY[self.quality]["bloom"]:
            self.bloom = [self._target(w // 4, h // 4, GL_RGBA16F), self._target(w // 4, h // 4, GL_RGBA16F),
                          self._target(w // 8, h // 8, GL_RGBA16F), self._target(w // 8, h // 8, GL_RGBA16F)]

    # --- the camera ---------------------------------------------------------------------------------------------

    def set_camera(self, x: float, y: float, eye: float, yaw: float, pitch: float, fov: float, w: int,
                   h: int) -> None:
        ca, sa, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
        self.cam = np.array([x, eye, y])
        self.F = np.array([cp * ca, sp, cp * sa])
        self.R = np.array([-sa, 0.0, ca])
        self.U = np.cross(self.R, self.F)
        self.fov, self.view_w, self.view_h = fov, w, h

    def _tans(self, fov: float | None = None) -> tuple[float, float]:
        tx = math.tan((fov or self.fov) / 2)
        return tx, tx * self.view_h / max(self.view_w, 1)

    def _vp(self, fov: float | None = None) -> np.ndarray:
        view = np.eye(4)
        view[0, :3], view[1, :3], view[2, :3] = self.R, self.U, -self.F
        view[:3, 3] = -(view[:3, :3] @ self.cam)
        tx, ty = self._tans(fov)
        near, far = 0.05, 220.0
        proj = np.zeros((4, 4))
        proj[0, 0] = 1.0 / tx
        proj[1, 1] = -1.0 / ty  # upside down (see the module docstring)
        proj[2, 2] = (far + near) / (near - far)
        proj[2, 3] = 2 * far * near / (near - far)
        proj[3, 2] = -1.0
        return (proj @ view).astype(F32)

    @property
    def proj(self) -> float:
        """Pixels (of the widget) per unit of the view plane at distance 1."""
        return (self.view_w / 2) / math.tan(self.fov / 2)

    def project(self, x: float, y: float, z: float) -> tuple[float, float, float] | None:
        """Widget (sx, sy) and depth of the map point (x, y) at height z; None behind the eye."""
        d = np.array([x, z, y]) - self.cam
        zc = float(d @ self.F)
        if zc < 0.05:
            return None
        k = self.proj / zc
        return self.view_w / 2 + float(d @ self.R) * k, self.view_h / 2 - float(d @ self.U) * k, zc

    # --- the frame ----------------------------------------------------------------------------------------------

    def _common(self, prog: QOpenGLShaderProgram, vp: np.ndarray) -> None:
        f, sc = self.f, self.scene
        prog.bind()
        self._mat(prog, "u_vp", vp)
        u = self._u
        f.glUniform3f(u(prog, "u_cam"), *[float(v) for v in self.cam])
        sun = np.array(sc["sun"], float)
        sun /= np.linalg.norm(sun)
        f.glUniform3f(u(prog, "u_sun"), float(sun[0]), float(sun[1]), float(sun[2]))
        k = sc["sun_k"]
        f.glUniform3f(u(prog, "u_sun_col"), *[c * k for c in sc["sun_col"]])
        f.glUniform3f(u(prog, "u_amb_sky"), *sc["amb_sky"])
        f.glUniform3f(u(prog, "u_amb_gnd"), *sc["amb_gnd"])
        f.glUniform3f(u(prog, "u_amb_in"), *sc["amb_in"])
        f.glUniform3f(u(prog, "u_fog"), *sc["fog"])
        f.glUniform1f(u(prog, "u_fogd"), float(sc["fog_d"]))
        f.glUniform1f(u(prog, "u_shadow_on"), 1.0 if self.shadow_ok else 0.0)
        f.glUniform1f(u(prog, "u_q"), float(self.quality))
        if self.shadow_ok:
            self._mat(prog, "u_light", self.light)
            prog.setUniformValue1i(u(prog, "u_shadow"), 1)
            f.glUniform1f(u(prog, "u_stx"), 1.0 / self.shadow_size)
        f.glUniform1i(u(prog, "u_nl"), len(self.near_lamps))
        k = 0.55 * float(sc.get("lamp_k", 1.0))
        for i, (X, Y, Z, col, rad) in enumerate(self.near_lamps):
            f.glUniform4f(u(prog, f"u_lpos[{i}]"), float(X), float(Y), float(Z), float(rad))
            f.glUniform3f(u(prog, f"u_lcol[{i}]"), float(col[0]) * k, float(col[1]) * k, float(col[2]) * k)

    def _draw_meshes(self, items: list, vp: np.ndarray, mode: float = 0.0, flat: tuple = (0, 0, 0, 1),
                     grow: float = 0.0, only: int = 0, rim: float = 0.5) -> None:
        """Meshes, one draw each; ``only``: just those with that flag (the outline and see-through passes)."""
        if not items:
            return
        f, u = self.f, self._u
        prog = self.p_mesh
        self._common(prog, vp)
        f.glUniform1f(u(prog, "u_mode"), mode)
        f.glUniform4f(u(prog, "u_flat"), *[float(v) for v in flat])
        f.glUniform1f(u(prog, "u_grow"), grow)
        f.glUniform1f(u(prog, "u_rimk"), rim)
        f.glUniform3f(u(prog, "u_eye"), *[float(v) for v in self.cam])
        prog.setUniformValue1i(u(prog, "u_tc"), 5)
        prog.setUniformValue1i(u(prog, "u_tn"), 6)
        f.glUniform1f(u(prog, "u_nm"), 1.0 if self.tex[3] is not None else 0.0)
        idx = tex_index()
        for i, name in enumerate(idx["things"][:12]):
            f.glUniform1f(u(prog, f"u_tsz[{i}]"), 1.0 / idx["size"].get(name, 0.5) if self.tex[2] is not None else 0.0)
        lb, lt, lc, li, lg = (u(prog, n) for n in ("u_b", "u_team", "u_tint", "u_indoor", "u_gt"))
        self.mesh.vao.bind()
        for name, mats, team, tint, indoor, flags in items:
            at = self.mesh_at.get(name)
            if at is None or not at[1] or (only and not flags & only):
                continue
            f.glUniformMatrix4fv(lb, len(mats) // 16, True, mats)
            if mode < 0.5:
                f.glUniform3f(lt, *team)
                f.glUniform3f(lc, *tint)
                f.glUniform1f(li, indoor)
                f.glUniform1f(lg, 1.0 if flags & 4 else 0.0)
            f.glDrawArrays(GL_TRIANGLES, at[0], at[1])
        self.mesh.vao.release()

    def _pass(self, prog: QOpenGLShaderProgram, target, tex: int, px: tuple, draw: bool = True) -> None:  # noqa: ANN001
        """One full-picture pass of ``prog`` reading ``tex`` into ``target`` (``draw`` False: set up only)."""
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

    def _draw_boxes(self, rows: list, vp: np.ndarray, mode: float = 0.0, flat: tuple = (0, 0, 0, 1),
                    grow: float = 0.0, indoor: float = 0.0, common: bool = True) -> None:
        if not rows:
            return
        f = self.f
        prog = self.p_box
        if common:
            self._common(prog, vp)
        else:
            prog.bind()
        f.glUniform1f(self._u(prog, "u_mode"), mode)
        f.glUniform4f(self._u(prog, "u_flat"), *[float(v) for v in flat])
        f.glUniform1f(self._u(prog, "u_grow"), grow)
        f.glUniform1f(self._u(prog, "u_indoor"), indoor)
        self._fill(self.boxes, np.asarray(rows, F32), len(rows))
        self.boxes.vao.bind()
        f.glDrawArraysInstanced(GL_TRIANGLES, 0, 36, len(rows))
        self.boxes.vao.release()

    def render(self, fr: Frame, t: float = 0.0, dpr: float = 1.0) -> QImage:
        """One frame from the camera last given to ``set_camera``."""
        t0 = time.perf_counter()
        if self.ctx is None:
            self._init()
        elif not self.ctx.makeCurrent(self.surface):
            raise RuntimeError("Breach Point lost its graphics context")
        f = self.f
        self._setup()
        w, h = self.view_w, self.view_h
        pw, ph = max(math.ceil(w * dpr - 1e-6), 16), max(math.ceil(h * dpr - 1e-6), 16)  # the screen's own pixels
        self._size(pw, ph)
        if len(self.lamps) > MAX_LAMPS:  # the lamps that matter here: the nearest, the big ones a little favoured
            cx, cy, cz = (float(v) for v in self.cam)
            self.near_lamps = sorted(self.lamps, key=lambda L: (L[0] - cx) ** 2 + (L[1] - cy) ** 2 + (L[2] - cz) ** 2
                                     - L[4] * L[4])[:MAX_LAMPS]
        vp = self._vp()
        sc = self.scene
        self.fbo.bind()
        f.glViewport(0, 0, pw, ph)
        f.glDisable(GL_BLEND)
        f.glDisable(GL_CULL_FACE)
        f.glEnable(GL_DEPTH_TEST)
        f.glDepthFunc(GL_LESS)
        f.glDepthMask(True)
        fog = sc["fog"]
        f.glClearColor(fog[0], fog[1], fog[2], 1.0)
        f.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        if self.shadow_ok:
            f.glActiveTexture(GL_TEXTURE0 + 1)
            f.glBindTexture(GL_TEXTURE_2D, self.shadow_tex)
            f.glActiveTexture(GL_TEXTURE0)
        for unit, tex in enumerate(self.tex):
            if tex is not None:
                tex.bind(3 + unit)
        f.glActiveTexture(GL_TEXTURE0)
        # the map
        prog = self.p_world
        self._common(prog, vp)
        prog.setUniformValue1i(self._u(prog, "u_tc"), 3)
        prog.setUniformValue1i(self._u(prog, "u_tn"), 4)
        f.glUniform1f(self._u(prog, "u_nm"), 1.0 if self.tex[1] is not None else 0.0)
        for i, lay in enumerate(self.layers):
            f.glUniform4f(self._u(prog, f"u_lay[{i}]"), *(lay if self.tex[0] is not None else (0.0, 0.0, 0.0, 0.0)))
        for i in range(N_MATS):
            col = sc["pal"].get(i, (0.5, 0.5, 0.5))
            if i == dressing.M_PITCH:
                col = sc.get("roof", ("slate", sc["pal"].get(M_ROOF, (0.3, 0.3, 0.32))))[1]
            f.glUniform3f(self._u(prog, f"u_pal[{i}]"), *col)
        f.glUniform3f(self._u(prog, "u_accent"), *sc["accent"])
        f.glUniform1f(self._u(prog, "u_wet"), float(sc.get("wet", 0.0)) if self.quality else 0.0)
        for i in range(2):
            mk = self.site_marks[i] if i < len(self.site_marks) else (0.0, 0.0, 0.0, 0.0)
            f.glUniform4f(self._u(prog, f"u_mark[{i}]"), *mk)
        for i, s in enumerate(list(self.m.sites.values())[:2]):
            f.glUniform4f(self._u(prog, f"u_site[{i}]"), *[float(v) for v in s.rect])
        self.world.vao.bind()
        f.glDrawArrays(GL_TRIANGLES, 0, self.world.count)
        self.world.vao.release()
        # scenery, agents, guns, small things
        scenery = [("props", IDENT, (1.0, 1.0, 1.0), (1.0, 1.0, 1.0), 0.0, 0)]
        self._draw_meshes(scenery, vp, rim=0.15)
        self._draw_meshes(fr.meshes, vp)
        self._draw_boxes(fr.boxes, vp)
        if fr.outline or any(it[5] & 1 for it in fr.meshes):
            f.glEnable(GL_CULL_FACE)
            f.glCullFace(GL_BACK if self.flip_cull else GL_FRONT)
            self._draw_boxes(fr.outline, vp, 1.0, (1.0, 0.24, 0.55, 1.0), 0.022)
            self._draw_meshes(fr.meshes, vp, 1.0, (1.0, 0.24, 0.55, 1.0), 0.016, only=1)
            f.glDisable(GL_CULL_FACE)
        # smoke
        if fr.smokes:
            prog = self.p_sphere
            self._common(prog, vp)
            f.glUniform1f(self._u(prog, "u_time"), float(t))
            f.glEnable(GL_SAMPLE_ALPHA_TO_COVERAGE)
            self._fill(self.spheres, np.asarray(fr.smokes, F32), len(fr.smokes))
            self.spheres.vao.bind()
            f.glDrawArraysInstanced(GL_TRIANGLES, 0, self.ball_n, len(fr.smokes))
            self.spheres.vao.release()
            f.glDisable(GL_SAMPLE_ALPHA_TO_COVERAGE)
        # the sky where nothing was drawn
        f.glDepthFunc(GL_LEQUAL)
        f.glDepthMask(False)
        prog = self.p_sky
        prog.bind()
        tx, ty = self._tans()
        f.glUniform3f(self._u(prog, "u_r"), *[float(v) * tx for v in self.R])
        f.glUniform3f(self._u(prog, "u_u"), *[float(v) * ty for v in self.U])
        f.glUniform3f(self._u(prog, "u_f"), *[float(v) for v in self.F])
        f.glUniform1f(self._u(prog, "u_time"), float(t))
        f.glUniform3f(self._u(prog, "u_top"), *sc["sky_top"])
        f.glUniform3f(self._u(prog, "u_low"), *sc["sky_low"])
        f.glUniform3f(self._u(prog, "u_fog"), *fog)
        f.glUniform3f(self._u(prog, "u_disc"), *sc["sun_disc"])
        sun = np.array(sc["sun"], float)
        sun /= np.linalg.norm(sun)
        f.glUniform3f(self._u(prog, "u_sundir"), float(-sun[0]), float(-sun[1]), float(-sun[2]))
        f.glUniform3f(self._u(prog, "u_sky"), float(sc.get("clouds", 0.4)), float(sc.get("stars", 0.0)),
                      float(sc.get("night", 0.0)))
        self.empty.bind()
        f.glDrawArrays(GL_TRIANGLES, 0, 3)
        self.empty.release()
        # see-through things
        f.glEnable(GL_BLEND)
        f.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        if fr.marks:
            prog = self.p_mark
            prog.bind()
            self._mat(prog, "u_vp", vp)
            self._fill(self.marks, np.asarray(fr.marks, F32), len(fr.marks))
            self.marks.vao.bind()
            f.glDrawArraysInstanced(GL_TRIANGLE_STRIP, 0, 4, len(fr.marks))
            self.marks.vao.release()
        if fr.decals:
            prog = self.p_decal
            prog.bind()
            self._mat(prog, "u_vp", vp)
            f.glUniform1f(self._u(prog, "u_time"), float(t))
            self._fill(self.decals, np.asarray(fr.decals, F32), len(fr.decals))
            self.decals.vao.bind()
            f.glDrawArraysInstanced(GL_TRIANGLE_STRIP, 0, 4, len(fr.decals))
            self.decals.vao.release()
        if fr.barriers:
            prog = self.p_barrier
            prog.bind()
            self._mat(prog, "u_vp", vp)
            f.glUniform1f(self._u(prog, "u_time"), float(t))
            f.glUniform3f(self._u(prog, "u_col"), *sc["accent"])
            for b in self.barrier.values():
                if b.count:
                    b.vao.bind()
                    f.glDrawArrays(GL_TRIANGLES, 0, b.count)
                    b.vao.release()
        if fr.shells:
            prog = self.p_sphere
            self._common(prog, vp)
            f.glUniform1f(self._u(prog, "u_time"), float(t))
            self._fill(self.spheres, np.asarray(fr.shells, F32), len(fr.shells))
            self.spheres.vao.bind()
            f.glDrawArraysInstanced(GL_TRIANGLES, 0, self.ball_n, len(fr.shells))
            self.spheres.vao.release()
        if fr.xray:
            f.glDepthFunc(GL_GREATER)
            self._draw_boxes(fr.xray, vp, 1.0, (1.0, 0.24, 0.55, 0.5))
            f.glDepthFunc(GL_LEQUAL)
        if any(it[5] & 2 for it in fr.meshes):
            f.glDepthFunc(GL_GREATER)
            self._draw_meshes(fr.meshes, vp, 1.0, (1.0, 0.24, 0.55, 0.5), only=2)
            f.glDepthFunc(GL_LEQUAL)
        f.glBlendFunc(GL_ONE, GL_ONE)
        if fr.beams:
            prog = self.p_beam
            prog.bind()
            self._mat(prog, "u_vp", vp)
            f.glUniform3f(self._u(prog, "u_cam"), *[float(v) for v in self.cam])
            self._fill(self.beams, np.asarray(fr.beams, F32), len(fr.beams))
            self.beams.vao.bind()
            f.glDrawArraysInstanced(GL_TRIANGLE_STRIP, 0, 4, len(fr.beams))
            self.beams.vao.release()
        if fr.glows:
            prog = self.p_glow
            prog.bind()
            self._mat(prog, "u_vp", vp)
            f.glUniform3f(self._u(prog, "u_right"), *[float(v) for v in self.R])
            f.glUniform3f(self._u(prog, "u_up"), *[float(v) for v in self.U])
            f.glUniform3f(self._u(prog, "u_cam"), *[float(v) for v in self.cam])
            self._fill(self.glows, np.asarray(fr.glows, F32), len(fr.glows))
            self.glows.vao.bind()
            f.glDrawArraysInstanced(GL_TRIANGLE_STRIP, 0, 4, len(fr.glows))
            self.glows.vao.release()
        f.glDisable(GL_BLEND)
        # the player's own hands and gun, over everything
        if fr.view or fr.view_meshes:
            f.glDepthMask(True)
            f.glDepthFunc(GL_LESS)
            f.glClear(GL_DEPTH_BUFFER_BIT)
            self._draw_boxes(fr.view, self._vp(self.vm_fov), indoor=self.indoor(self.cam[0], self.cam[2]))
            self._draw_meshes(fr.view_meshes, self._vp(self.vm_fov), rim=0.35)
            f.glDepthMask(False)
        f.glDisable(GL_DEPTH_TEST)
        f.glDepthMask(True)
        self.fbo.release()
        QOpenGLFramebufferObject.blitFramebuffer(self.resolve, self.fbo)
        # the finish: bloom from what is brighter than paper, the shoulder, the grade, darker corners
        self.empty.bind()
        src = self.resolve.texture()
        if self.bloom:
            q1, q2, e1, e2 = self.bloom
            self._pass(self.p_bright, q1, src, (1.0 / pw, 1.0 / ph), False)
            f.glUniform1f(self._u(self.p_bright, "u_cut"), 1.0)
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
        f.glUniform1f(self._u(prog, "u_bloom"), 0.55 if self.bloom else 0.0)
        edge = (1.0 / pw, 1.0 / ph) if not self.samples else (0.0, 0.0)
        f.glUniform2f(self._u(prog, "u_edge"), *edge)
        f.glUniform1f(self._u(prog, "u_amount"), float(fr.vignette))
        f.glUniform3f(self._u(prog, "u_grade"), *[float(v) for v in sc.get("grade", (1.0, 1.0, 1.0))])
        f.glDrawArrays(GL_TRIANGLES, 0, 3)
        self.empty.release()
        self.out.release()
        img = self.out.toImage(False)
        self.ctx.doneCurrent()
        if dpr != 1.0:
            img.setDevicePixelRatio(dpr)
        self.ms = (time.perf_counter() - t0) * 1000
        return img

    def indoor(self, x: float, y: float) -> float:
        """1 under a roof (lit by the room, not the sky), else 0."""
        cx, cy = int(x), int(y)
        return 1.0 if self.m.inside(cx, cy) and self.m.roofl[cy][cx] else 0.0


__all__ = ["Frame", "Renderer"]
