#!/usr/bin/env python3
"""Astral Age Sprint — make the pilot video, end to end, from code.

Generates a 60-second vertical (1080x1920) MP4, H.264 + AAC:
an 80s New Age space-magic fantasy pilot in 8 scenes of 7.5 s each,
with one original character — a hooded traveller — met in the first
shot and back in the last, and an original synth-pad score.

Everything is drawn and synthesised by this program: numpy/PIL
nebulae, starfields, chrome geometry, the traveller silhouette and
glowing sigils; the score is sine-pad chords plus a pentatonic
arpeggio rendered from numpy. No borrowed footage, art, music, logos
or characters; no real people.

Usage:
    python3 make_video.py [output-dir]

Writes video.mp4 (1080x1920, H.264 + AAC, 60 s) and audio.wav
(the score, kept for inspection) into the output directory
(default: this script's directory). Frames are piped to ffmpeg as
raw video, never written to disk. Deterministic: fixed seeds, so a
re-run reproduces the same frames.

Requires: python3 with numpy + Pillow, ffmpeg with libx264/aac.
"""

import math
import os
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 720, 1280          # render resolution; ffmpeg upscales to 1080x1920
FPS = 24
DUR = 60.0
N_SCENES = 8
SCENE_LEN = DUR / N_SCENES
OUT_W, OUT_H = 1080, 1920
SEED = 7

INDIGO = (11, 6, 32)
VIOLET = (123, 47, 255)
MAGENTA = (255, 46, 136)
CYAN = (41, 230, 255)
TEAL = (25, 240, 200)
GOLD = (255, 209, 102)
PALE = (235, 225, 255)


# ---------------------------------------------------------------- helpers

def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def vgrad(top, bottom):
    """Vertical gradient, HxWx3 uint8."""
    t = np.linspace(0, 1, H)[:, None, None]
    top = np.array(top, dtype=np.float32)
    bottom = np.array(bottom, dtype=np.float32)
    arr = top + (bottom - top) * t
    return np.repeat(np.repeat(arr, W, axis=1), 1, axis=2).astype(np.uint8)


def cloud_layer(rng, scale_w, scale_h, blur, tint_a, tint_b):
    """Soft coloured cloud layer: low-res noise, upscaled, blurred."""
    small = rng.random((scale_h, scale_w)).astype(np.float32)
    img = Image.fromarray((small * 255).astype(np.uint8)).resize(
        (W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(blur))
    n = np.asarray(img, dtype=np.float32) / 255.0
    n = n ** 1.6
    a = np.array(tint_a, dtype=np.float32)
    b = np.array(tint_b, dtype=np.float32)
    col = a + (b - a) * n[..., None]
    return n[..., None], col


def screen(base, layer, strength=1.0):
    """Screen-blend layer (0..1 float, HxWx3) over base uint8."""
    b = base.astype(np.float32) / 255.0
    out = 1.0 - (1.0 - b) * (1.0 - layer * strength)
    return (np.clip(out, 0, 1) * 255).astype(np.uint8)


def starfield(rng, n, bright=255):
    """PIL RGBA image of stars; some with a 4-point flare."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for _ in range(n):
        x = rng.uniform(0, W)
        y = rng.uniform(0, H)
        r = rng.choice([1, 1, 1, 2, 2, 3])
        v = int(rng.uniform(120, bright))
        tints = [(255, 255, 255), (200, 220, 255),
                 (255, 230, 200), (190, 255, 240)]
        tint = tints[int(rng.randint(0, len(tints)))]
        col = tint + (v,)
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
        if r >= 3 and rng.random() < 0.6:
            L = r * 4
            d.line([x - L, y, x + L, y], fill=tint + (v // 3,), width=1)
            d.line([x, y - L, x, y + L], fill=tint + (v // 3,), width=1)
    return img


def glow_spot(arr, cx, cy, radius, color, peak=1.0):
    """Additive radial glow into a float HxWx3 array (0..1)."""
    yy, xx = np.mgrid[0:H, 0:W]
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / radius
    fall = np.clip(1.0 - dist, 0, 1) ** 2 * peak
    col = np.array(color, dtype=np.float32) / 255.0
    arr += fall[..., None] * col[None, None, :]
    return arr


def add_glow(base, glow_arr):
    b = base.astype(np.float32) / 255.0
    out = np.clip(b + glow_arr, 0, 1)
    return (out * 255).astype(np.uint8)


def chrome_poly(img, points, top_col, bot_col, edge_col):
    """Polygon with a vertical metallic gradient and a bright top edge."""
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(points, fill=255)
    grad = np.zeros((H, W, 3), dtype=np.uint8)
    t = np.linspace(0, 1, H)[:, None]
    for c in range(3):
        grad[..., c] = (top_col[c] + (bot_col[c] - top_col[c]) * t).astype(np.uint8)
    poly = Image.composite(Image.fromarray(grad), Image.new("RGB", (W, H), (0, 0, 0)),
                           mask)
    img.paste(poly, (0, 0), mask)
    d = ImageDraw.Draw(img)
    d.line(points[:2] if len(points) > 1 else points, fill=edge_col, width=3)
    d.line([points[-1], points[0]], fill=edge_col, width=2)
    return img


def sigil(d, cx, cy, r, color, width=3):
    """Glowing rune-sigil: rings, radial ticks, inner five-point star."""
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=width)
    d.ellipse([cx - r * 0.62, cy - r * 0.62, cx + r * 0.62, cy + r * 0.62],
              outline=color, width=2)
    for k in range(8):
        a = math.pi * k / 4
        x1, y1 = cx + r * 0.72 * math.cos(a), cy + r * 0.72 * math.sin(a)
        x2, y2 = cx + r * 0.95 * math.cos(a), cy + r * 0.95 * math.sin(a)
        d.line([x1, y1, x2, y2], fill=color, width=width)
    pts = []
    for k in range(5):
        a = -math.pi / 2 + k * 2 * math.pi / 5
        pts.append((cx + r * 0.55 * math.cos(a), cy + r * 0.55 * math.sin(a)))
    order = [0, 2, 4, 1, 3, 0]
    d.line([pts[i] for i in order], fill=color, width=2)
    d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=color)


def traveller(d, x, y, s, rim, staff=False):
    """Hooded traveller silhouette, back view, feet at (x, y).

    s: height in px. rim: rim-light colour. Returns nothing; draws on d.
    The figure is drawn twice by the caller: once in `rim` blurred
    behind (halo), once in near-black in front.
    """
    w = s * 0.30
    # cloak: one flowing bell, shoulders to a flat hem (v3: the v2 hem
    # had a centre notch that read as two legs / the letter A at still
    # size; a single bell reads as a hooded cloak)
    d.polygon([(x - w * 0.55, y - s * 0.62), (x + w * 0.55, y - s * 0.62),
               (x + w * 0.95, y - s * 0.04), (x + w * 0.88, y),
               (x - w * 0.88, y), (x - w * 0.95, y - s * 0.04)],
              fill=None)
    # hood: circle + pointed peak
    hr = s * 0.16
    hy = y - s * 0.78
    d.ellipse([x - hr, hy - hr, x + hr, hy + hr], fill=None)
    d.polygon([(x - hr * 0.9, hy - hr * 0.2), (x + hr * 0.9, hy - hr * 0.2),
               (x, hy - hr * 1.7)], fill=None)
    if staff:
        d.line([x + w * 1.15, y - s * 1.05, x + w * 1.15, y - s * 0.05],
               fill=None, width=max(3, int(s * 0.012)))


def _traveller_outline(d, x, y, s, color, width=3):
    """Neon rim-light outline of the traveller (80s airbrush look):
    cloak edge, hood circle and hood peak, in the rim colour."""
    w = s * 0.30
    d.line([(x - w * 0.55, y - s * 0.62), (x + w * 0.55, y - s * 0.62),
            (x + w * 0.95, y - s * 0.04), (x + w * 0.88, y),
            (x - w * 0.88, y), (x - w * 0.95, y - s * 0.04),
            (x - w * 0.55, y - s * 0.62)],
           fill=color, width=width, joint="curve")
    hr = s * 0.16
    hy = y - s * 0.78
    d.ellipse([x - hr, hy - hr, x + hr, hy + hr], outline=color,
              width=width)
    d.line([(x - hr * 0.9, hy - hr * 0.2), (x, hy - hr * 1.7),
            (x + hr * 0.9, hy - hr * 0.2)], fill=color, width=width,
           joint="curve")


def draw_traveller(img, x, y, s, rim):
    """Traveller with rim-light halo and two glowing eyes."""
    halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dh = ImageDraw.Draw(halo)
    # halo pass: draw the figure in rim colour on the halo layer
    _traveller_shapes(dh, x, y, s, fill=rim + (255,))
    halo = halo.filter(ImageFilter.GaussianBlur(6))
    img.paste(Image.alpha_composite(img.convert("RGBA"), halo).convert("RGB"),
              (0, 0))
    d = ImageDraw.Draw(img)
    _traveller_shapes(d, x, y, s, fill=(8, 6, 18))
    # rim-light outline so the silhouette reads at still size
    _traveller_outline(d, x, y, s, rim, width=max(2, int(s * 0.006)))
    # glowing eyes inside the hood
    hr = s * 0.16
    hy = y - s * 0.78
    for dx in (-hr * 0.32, hr * 0.32):
        d.ellipse([x + dx - 3, hy - 3, x + dx + 3, hy + 3],
                  fill=(190, 250, 255))
    return img


def _traveller_shapes(d, x, y, s, fill):
    w = s * 0.30
    d.polygon([(x - w * 0.55, y - s * 0.62), (x + w * 0.55, y - s * 0.62),
               (x + w * 0.95, y - s * 0.04), (x + w * 0.88, y),
               (x - w * 0.88, y), (x - w * 0.95, y - s * 0.04)], fill=fill)
    hr = s * 0.16
    hy = y - s * 0.78
    d.ellipse([x - hr, hy - hr, x + hr, hy + hr], fill=fill)
    d.polygon([(x - hr * 0.9, hy - hr * 0.2), (x + hr * 0.9, hy - hr * 0.2),
               (x, hy - hr * 1.7)], fill=fill)


def horizon_ground(img, y0, glow_color):
    """Dark reflective floor below y0 with a horizon glow band."""
    arr = np.asarray(img).astype(np.float32)
    band = np.zeros((H, W), dtype=np.float32)
    yy = np.arange(H)[:, None]
    band = np.exp(-((yy - y0) ** 2) / (2 * 26.0 ** 2))
    col = np.array(glow_color, dtype=np.float32)
    arr += band[..., None] * col[None, None, :] * 0.55
    # darken + reflect: floor fades to near-black at the bottom
    dark = np.clip((yy - y0) / (H - y0), 0, 1)[..., None]
    arr = arr * (1.0 - dark * 0.55)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


# ---------------------------------------------------------------- scenes
# Each returns (base_lo, base_hi): two RGB uint8 arrays of the scene,
# identical except the glow/star layer is dimmer in _lo and brighter in
# _hi. Per-frame blending between them gives glow pulse + star twinkle.

def make_sky(rng, top, bottom, clouds):
    base = vgrad(top, bottom)
    for (sw, sh, blur, ca, cb, strength) in clouds:
        n, col = cloud_layer(rng, sw, sh, blur, ca, cb)
        base = screen(base, col / 255.0 * n, strength)
    return base


def add_stars(base, rng, n, bright=255):
    img = Image.fromarray(base)
    img.paste(Image.alpha_composite(img.convert("RGBA"),
                                    starfield(rng, n, bright)).convert("RGB"),
              (0, 0))
    return np.asarray(img)


def scene_open(rng):
    base = make_sky(rng, (8, 4, 26), (52, 10, 74),
                    [(12, 20, 42, MAGENTA, VIOLET, 0.85),
                     (8, 14, 60, CYAN, (20, 40, 120), 0.5)])
    base = add_stars(base, rng, 260)
    img = Image.fromarray(base)
    # twin moons
    d = ImageDraw.Draw(img)
    d.ellipse([520, 130, 640, 250], fill=(240, 235, 255))
    d.ellipse([90, 210, 150, 270], fill=(200, 220, 255))
    # great sigil ring in the sky
    glow = np.zeros((H, W, 3), dtype=np.float32)
    glow_spot(glow, 360, 470, 300, GOLD, 0.55)
    glow_spot(glow, 360, 470, 130, CYAN, 0.4)
    img = Image.fromarray(add_glow(np.asarray(img), glow))
    d = ImageDraw.Draw(img)
    sigil(d, 360, 470, 120, (255, 225, 150), width=4)
    img = horizon_ground(img, 980, MAGENTA)
    # traveller, large, back view, centre-bottom
    img = draw_traveller(img, 360, 1150, 520, CYAN)
    # staff with glowing orb
    d = ImageDraw.Draw(img)
    d.line([468, 640, 468, 1140], fill=(10, 8, 22), width=7)
    glow2 = np.zeros((H, W, 3), dtype=np.float32)
    glow_spot(glow2, 468, 625, 60, CYAN, 0.9)
    img = Image.fromarray(add_glow(np.asarray(img), glow2))
    d = ImageDraw.Draw(img)
    d.ellipse([452, 609, 484, 641], fill=(210, 250, 255))
    lo = np.asarray(img)
    hi = add_glow(lo.copy(), glow * 0.5)
    return lo, hi


def scene_ridge(rng):
    base = make_sky(rng, (10, 5, 30), (70, 14, 66),
                    [(12, 20, 42, MAGENTA, (90, 20, 90), 0.9),
                     (9, 15, 55, VIOLET, (30, 20, 110), 0.55)])
    base = add_stars(base, rng, 300)
    img = Image.fromarray(base)
    # crystal spires left and right
    chrome_poly(img, [(60, 980), (120, 560), (190, 980)],
                (200, 220, 255), (40, 50, 90), (160, 240, 255))
    chrome_poly(img, [(560, 980), (640, 640), (700, 980)],
                (200, 220, 255), (40, 50, 90), (160, 240, 255))
    chrome_poly(img, [(300, 980), (345, 760), (395, 980)],
                (190, 210, 255), (35, 45, 85), (150, 230, 255))
    # chrome ridge the traveller walks
    chrome_poly(img, [(0, 1280), (0, 1080), (720, 980), (720, 1280)],
                (120, 140, 190), (16, 18, 40), (140, 220, 255))
    img = horizon_ground(img, 980, CYAN)
    glow = np.zeros((H, W, 3), dtype=np.float32)
    glow_spot(glow, 360, 950, 260, CYAN, 0.35)
    img = Image.fromarray(add_glow(np.asarray(img), glow))
    img = draw_traveller(img, 400, 1010, 360, MAGENTA)
    lo = np.asarray(img)
    hi = add_glow(lo.copy(), glow * 0.6)
    return lo, hi


def scene_crystal(rng):
    base = make_sky(rng, (6, 4, 28), (46, 12, 70),
                    [(10, 16, 48, VIOLET, MAGENTA, 0.8),
                     (7, 12, 60, TEAL, (20, 50, 110), 0.45)])
    base = add_stars(base, rng, 200)
    img = Image.fromarray(base)
    # giant crystal, centre
    chrome_poly(img, [(360, 300), (520, 700), (430, 1000), (290, 1000),
                      (200, 700)], (220, 240, 255), (60, 40, 120),
                (180, 250, 255))
    # glow capped so the crystal keeps its facets instead of
    # blowing out to white (v1: 1.8% of the still was near-white)
    glow = np.zeros((H, W, 3), dtype=np.float32)
    glow_spot(glow, 360, 640, 420, CYAN, 0.45)
    glow_spot(glow, 360, 640, 180, (255, 255, 255), 0.25)
    img = Image.fromarray(add_glow(np.asarray(img), glow))
    # facet lines AFTER the glow so they stay visible at still size
    d = ImageDraw.Draw(img)
    d.line([360, 300, 360, 1000], fill=(220, 250, 255), width=5)
    d.line([360, 300, 520, 700], fill=(255, 180, 220), width=4)
    d.line([360, 300, 200, 700], fill=(180, 230, 255), width=4)
    d.line([200, 700, 520, 700], fill=(200, 240, 255), width=3)
    d.line([290, 1000, 360, 700], fill=(160, 220, 255), width=3)
    d.line([430, 1000, 360, 700], fill=(255, 200, 230), width=3)
    # traveller holding the crystal from below (v3: v2 drew the figure
    # at s=420, feet at 1240, so only the hood showed under the crystal
    # base; at s=560 the whole cloak stands in front of the crystal and
    # the shot reads as a character holding it up)
    img = draw_traveller(img, 360, 1270, 560, CYAN)
    lo = np.asarray(img)
    hi = add_glow(lo.copy(), glow * 0.5)
    return lo, hi


def scene_spell(rng):
    base = make_sky(rng, (8, 4, 26), (58, 12, 72),
                    [(12, 20, 42, MAGENTA, VIOLET, 0.9),
                     (8, 14, 55, CYAN, (25, 35, 115), 0.5)])
    base = add_stars(base, rng, 320)
    img = Image.fromarray(base)
    # glow first, then the spiral and sigil on top so they stay crisp
    cx, cy = 360, 560
    glow = np.zeros((H, W, 3), dtype=np.float32)
    glow_spot(glow, cx, cy, 380, GOLD, 0.65)
    glow_spot(glow, cx, cy, 160, (255, 255, 255), 0.35)
    img = Image.fromarray(add_glow(np.asarray(img), glow))
    # spiral of stars around the casting point: large bright dots so
    # the spiral still reads at the 248x441 still size
    d = ImageDraw.Draw(img)
    for k in range(90):
        t = k / 90.0
        a = t * math.pi * 5
        r = 40 + t * 300
        x = cx + r * math.cos(a)
        y = cy + r * math.sin(a) * 0.8
        rr = max(2, int(7 * (1 - t) + 2))
        col = (255, 220, 150) if k % 3 else (150, 240, 255)
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=col)
    # sigil ring outside the bright core so it stays visible
    sigil(d, cx, cy, 150, (255, 210, 90), width=5)
    img = horizon_ground(img, 1000, GOLD)
    img = draw_traveller(img, 360, 1160, 460, GOLD)
    # raised staff toward the sigil
    d = ImageDraw.Draw(img)
    d.line([470, 700, 500, 1010], fill=(10, 8, 22), width=7)
    lo = np.asarray(img)
    hi = add_glow(lo.copy(), glow * 0.55)
    return lo, hi


def scene_geometry(rng):
    base = make_sky(rng, (7, 5, 30), (48, 14, 78),
                    [(11, 18, 46, VIOLET, MAGENTA, 0.85),
                     (8, 13, 58, TEAL, (25, 45, 115), 0.5)])
    base = add_stars(base, rng, 280)
    img = Image.fromarray(base)
    # portal ring high in the sky
    glow = np.zeros((H, W, 3), dtype=np.float32)
    glow_spot(glow, 360, 380, 320, CYAN, 0.6)
    img = Image.fromarray(add_glow(np.asarray(img), glow))
    d = ImageDraw.Draw(img)
    d.ellipse([210, 230, 510, 530], outline=(190, 245, 255), width=10)
    d.ellipse([250, 270, 470, 490], outline=(120, 220, 255), width=5)
    # star cluster inside the portal ring
    for (sx, sy, sr) in [(330, 350, 5), (390, 400, 7), (350, 450, 4),
                         (420, 330, 4), (300, 410, 5)]:
        d.ellipse([sx - sr, sy - sr, sx + sr, sy + sr],
                  fill=(220, 250, 255))
    # floating chrome octahedrons — ~1.4x bigger than v1 (the weakest
    # still: fewest hue bins, small flat diamonds) with facet lines
    chrome_poly(img, [(150, 660), (250, 540), (350, 660), (250, 780)],
                (210, 230, 255), (50, 60, 100), (170, 240, 255))
    chrome_poly(img, [(450, 720), (530, 610), (610, 720), (530, 830)],
                (210, 230, 255), (50, 60, 100), (170, 240, 255))
    chrome_poly(img, [(300, 860), (360, 790), (420, 860), (360, 930)],
                (200, 220, 255), (45, 55, 95), (160, 235, 255))
    d.line([150, 660, 350, 660], fill=(220, 250, 255), width=3)
    d.line([250, 540, 250, 780], fill=(180, 240, 255), width=3)
    d.line([450, 720, 610, 720], fill=(220, 250, 255), width=3)
    d.line([530, 610, 530, 830], fill=(180, 240, 255), width=3)
    d.line([300, 860, 420, 860], fill=(220, 250, 255), width=2)
    img = horizon_ground(img, 1020, CYAN)
    img = draw_traveller(img, 360, 1180, 380, CYAN)
    lo = np.asarray(img)
    hi = add_glow(lo.copy(), glow * 0.5)
    return lo, hi


def scene_meeting(rng):
    base = make_sky(rng, (6, 6, 30), (20, 60, 70),
                    [(11, 18, 46, TEAL, (20, 80, 120), 0.85),
                     (9, 14, 55, CYAN, (30, 30, 110), 0.5)])
    base = add_stars(base, rng, 340)
    img = Image.fromarray(base)
    # constellation being: a symmetric humanoid drawn from stars +
    # lines (v3: the v2 zigzag read as a random squiggle at still size;
    # head, shoulders, arms, torso, legs are now an explicit standing
    # figure, scaled 1.3x around its centre so it reads at still size)
    d = ImageDraw.Draw(img)
    _cx, _cy, _k = 490, 700, 1.3
    _raw = [(490, 470), (440, 520), (540, 520), (400, 600), (580, 600),
            (490, 700), (450, 800), (530, 800), (420, 960), (560, 960)]
    pts = [(int(_cx + (_x - _cx) * _k), int(_cy + (_y - _cy) * _k))
           for (_x, _y) in _raw]
    (neck, lsho, rsho, lhand, rhand, waist, lhip, rhip, lfoot, rfoot) = pts
    for a, b in [(neck, lsho), (neck, rsho), (lsho, rsho),
                 (lsho, lhand), (rsho, rhand), (neck, waist),
                 (waist, lhip), (waist, rhip), (lhip, rhip),
                 (lhip, lfoot), (rhip, rfoot)]:
        d.line([a, b], fill=(170, 240, 255), width=4)
    for (x, y) in pts:
        d.ellipse([x - 8, y - 8, x + 8, y + 8], fill=(220, 250, 255))
    hx, hy = int(_cx + (500 - _cx) * _k), int(_cy + (414 - _cy) * _k)
    d.ellipse([hx - 26, hy - 26, hx + 26, hy + 26],
              outline=(200, 245, 255), width=4)
    glow = np.zeros((H, W, 3), dtype=np.float32)
    glow_spot(glow, 490, 700, 380, TEAL, 0.55)
    glow_spot(glow, 360, 1000, 300, MAGENTA, 0.35)
    img = Image.fromarray(add_glow(np.asarray(img), glow))
    img = horizon_ground(img, 1020, TEAL)
    img = draw_traveller(img, 240, 1150, 420, TEAL)
    lo = np.asarray(img)
    hi = add_glow(lo.copy(), glow * 0.5)
    return lo, hi


def scene_gate(rng):
    base = make_sky(rng, (10, 5, 28), (64, 16, 60),
                    [(12, 20, 42, GOLD, MAGENTA, 0.8),
                     (9, 15, 55, VIOLET, (30, 25, 110), 0.55)])
    base = add_stars(base, rng, 240)
    img = Image.fromarray(base)
    # the gate: a tall bright arch, light flooding out — glow capped
    # so the arch keeps its shape instead of blowing out to a white
    # oval (v1: 6.9% of the still was near-white, lowest saturation)
    glow = np.zeros((H, W, 3), dtype=np.float32)
    glow_spot(glow, 360, 620, 520, GOLD, 0.55)
    glow_spot(glow, 360, 620, 240, (255, 255, 255), 0.35)
    img = Image.fromarray(add_glow(np.asarray(img), glow))
    d = ImageDraw.Draw(img)
    d.ellipse([190, 280, 530, 960], outline=(255, 235, 170), width=9)
    d.ellipse([230, 330, 490, 910], outline=(255, 250, 210), width=5)
    # gate bars + crossbar, drawn after the glow so the gate reads
    # as a gate and not a white oval
    for bx in (280, 360, 440):
        d.line([bx, 340, bx, 910], fill=(255, 240, 190), width=5)
    d.line([230, 560, 490, 560], fill=(255, 240, 190), width=5)
    # light path from the gate to the traveller
    d.polygon([(310, 960), (410, 960), (520, 1280), (200, 1280)],
              fill=(255, 230, 160))
    d.line([310, 960, 200, 1280], fill=(255, 250, 210), width=3)
    d.line([410, 960, 520, 1280], fill=(255, 250, 210), width=3)
    img = Image.fromarray(add_glow(np.asarray(img), glow * 0.3))
    img = draw_traveller(img, 360, 1230, 430, GOLD)
    lo = np.asarray(img)
    hi = add_glow(lo.copy(), glow * 0.45)
    return lo, hi


def scene_finale(rng):
    base = make_sky(rng, (8, 4, 26), (52, 10, 74),
                    [(12, 20, 42, MAGENTA, VIOLET, 0.85),
                     (8, 14, 60, CYAN, (20, 40, 120), 0.5)])
    base = add_stars(base, rng, 300)
    img = Image.fromarray(base)
    # the sigil blazes overhead, as in the first shot
    glow = np.zeros((H, W, 3), dtype=np.float32)
    glow_spot(glow, 360, 420, 380, GOLD, 0.9)
    glow_spot(glow, 360, 420, 160, (255, 255, 255), 0.6)
    glow_spot(glow, 360, 900, 420, CYAN, 0.4)
    img = Image.fromarray(add_glow(np.asarray(img), glow))
    d = ImageDraw.Draw(img)
    sigil(d, 360, 420, 130, (255, 230, 160), width=4)
    d.ellipse([520, 130, 640, 250], fill=(240, 235, 255))
    img = horizon_ground(img, 980, MAGENTA)
    # the traveller, back in the frame, stepping into the light
    img = draw_traveller(img, 360, 1150, 520, GOLD)
    d = ImageDraw.Draw(img)
    d.line([468, 640, 468, 1140], fill=(10, 8, 22), width=7)
    glow2 = np.zeros((H, W, 3), dtype=np.float32)
    glow_spot(glow2, 468, 625, 70, GOLD, 0.95)
    img = Image.fromarray(add_glow(np.asarray(img), glow2))
    d = ImageDraw.Draw(img)
    d.ellipse([452, 609, 484, 641], fill=(255, 245, 200))
    # title, small and readable, bottom third
    try:
        f_big = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 64)
        f_small = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 30)
    except Exception:
        f_big = ImageFont.load_default()
        f_small = ImageFont.load_default()
    d = ImageDraw.Draw(img)
    title = "A S T R A L   A G E"
    tw = d.textlength(title, font=f_big)
    d.text(((W - tw) / 2, 1060), title, font=f_big,
           fill=(245, 240, 255))
    sub = "EPISODE ONE · THE FIRST GATE"
    sw = d.textlength(sub, font=f_small)
    d.text(((W - sw) / 2, 1140), sub, font=f_small,
           fill=(200, 220, 255))
    lo = np.asarray(img)
    hi = add_glow(lo.copy(), glow * 0.5)
    return lo, hi


from PIL import ImageFont  # noqa: E402  (used by scene_finale)

SCENES = [scene_open, scene_ridge, scene_crystal, scene_spell,
          scene_geometry, scene_meeting, scene_gate, scene_finale]


# ---------------------------------------------------------------- audio

def synth_audio(path, seconds=60.0, sr=44100):
    """Original score: slow pad chords + pentatonic arpeggio + shimmer."""
    rng = np.random.RandomState(11)
    t = np.arange(int(seconds * sr)) / sr
    audio = np.zeros_like(t)
    # chord progression, one chord per 15 s: Am9, Fmaj7, Cmaj7, Gadd9
    chords = [
        [110.00, 164.81, 246.94, 329.63, 493.88],   # A2 E3 B3 E4 B4
        [87.31, 174.61, 220.00, 261.63, 329.63],    # F2 F3 A3 C4 E4
        [130.81, 196.00, 246.94, 329.63, 392.00],   # C3 G3 B3 E4 G4
        [98.00, 196.00, 246.94, 293.66, 392.00],    # G2 G3 B3 D4 G4
    ]
    for ci, freqs in enumerate(chords):
        start, end = ci * 15.0, (ci + 1) * 15.0
        seg = (t >= start) & (t < end)
        tt = t - start
        env = np.minimum(1.0, tt / 3.0) * np.minimum(
            1.0, (end - t) / 3.0 + 0.15)
        env = np.clip(env, 0, 1)
        for fi, f in enumerate(freqs):
            det = 1.0 + (0.0015 if fi % 2 else -0.0015)
            audio[seg] += (0.16 / len(freqs)) * np.sin(
                2 * np.pi * f * det * t[seg]) * env[seg]
            audio[seg] += (0.05 / len(freqs)) * np.sin(
                2 * np.pi * f * 2 * t[seg]) * env[seg]
    # pentatonic arpeggio plucks, one every 0.5 s
    penta = [440.00, 523.25, 587.33, 659.25, 783.99, 880.00]
    for i, note_t in enumerate(np.arange(0.5, seconds, 0.5)):
        f = penta[(i * 2 + (i // 6)) % len(penta)]
        idx = (t >= note_t) & (t < note_t + 1.8)
        dt = t[idx] - note_t
        audio[idx] += 0.10 * np.sin(2 * np.pi * f * t[idx]) * np.exp(-dt * 2.2)
    # shimmer: high cluster with slow vibrato, very quiet
    vib = 1.0 + 0.004 * np.sin(2 * np.pi * 0.11 * t)
    audio += 0.02 * np.sin(2 * np.pi * 1567.98 * vib * t)
    audio += 0.012 * np.sin(2 * np.pi * 2093.00 * vib * t)
    # soft wind: filtered noise
    noise = rng.normal(0, 1, len(t))
    k = np.ones(64) / 64
    noise = np.convolve(noise, k, mode="same")
    audio += 0.015 * noise
    # gentle master swell + normalise
    swell = 0.85 + 0.15 * np.sin(2 * np.pi * t / seconds)
    audio *= swell
    audio /= np.max(np.abs(audio)) * 1.15
    stereo = np.stack([audio, audio * 0.97], axis=1)
    pcm = (np.clip(stereo, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


# ---------------------------------------------------------------- frames

def render_frames(out_dir):
    """Render all scenes and pipe raw frames to ffmpeg.

    Returns the ffmpeg process exit code.
    """
    rng = np.random.RandomState(SEED)
    scenes = [fn(rng) for fn in SCENES]
    # moving light streak (screen space, rolled per frame)
    streak = np.zeros((H, W, 3), dtype=np.float32)
    xs = np.arange(W)[None, :]
    band = np.exp(-((xs - W * 0.5) ** 2) / (2 * 90.0 ** 2))
    streak = np.tile(band, (H, 1))[..., None] * np.array(
        [0.10, 0.16, 0.20], dtype=np.float32)[None, None, :]

    audio_path = out_dir / "audio.wav"
    synth_audio(audio_path)
    # vignette (v3): darken the frame edges ~12% for a cinematic,
    # postable still; grain (v3): faint deterministic per-frame noise
    # so flat colour fields stop reading as vector clip-art
    _yy, _xx = np.mgrid[0:H, 0:W].astype(np.float32)
    _dx = (_xx / W - 0.5) * 2.0
    _dy = (_yy / H - 0.5) * 2.0
    vignette = (1.0 - 0.12 * np.clip(_dx ** 2 + _dy ** 2, 0, 1)
                [..., None]).astype(np.float32)

    cmd = ["ffmpeg", "-v", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-",
           "-i", str(audio_path),
           "-vf", f"scale={OUT_W}:{OUT_H}:flags=lanczos",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23",
           "-preset", "medium",
           "-c:a", "aac", "-b:a", "160k",
           "-shortest", str(out_dir / "video.mp4")]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total = int(DUR * FPS)
    prev_frame = None
    for fi in range(total):
        gt = fi / FPS
        si = min(int(gt // SCENE_LEN), N_SCENES - 1)
        lt = gt - si * SCENE_LEN
        # glow pulse: 3 s cycle
        w = 0.5 + 0.5 * math.sin(2 * math.pi * lt / 3.0)
        lo, hi = scenes[si]
        frame = lo.astype(np.float32) * (1 - w) + hi.astype(np.float32) * w
        # slow zoom 1.00 -> 1.05 across the scene
        z = 1.0 + 0.05 * (lt / SCENE_LEN)
        cw, ch = int(W / z), int(H / z)
        x0, y0 = (W - cw) // 2, (H - ch) // 2
        img = Image.fromarray(np.clip(frame, 0, 255).astype(np.uint8))
        img = img.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.BICUBIC)
        arr = np.asarray(img).astype(np.float32)
        # moving light streak
        shift = int((fi * 1.5) % W)
        arr += np.roll(streak, shift, axis=1) * 255.0 * 0.35
        arr = np.clip(arr, 0, 255).astype(np.uint8)
        # 0.6 s crossfade into the next scene
        fade = 0.6
        if si < N_SCENES - 1 and lt > SCENE_LEN - fade:
            a = (lt - (SCENE_LEN - fade)) / fade
            nlo, nhi = scenes[si + 1]
            nxt = nlo.astype(np.float32) * (1 - w) + nhi.astype(np.float32) * w
            nimg = Image.fromarray(np.clip(nxt, 0, 255).astype(np.uint8))
            nimg = nimg.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.BICUBIC)
            narr = np.asarray(nimg).astype(np.float32)
            arr = (arr.astype(np.float32) * (1 - a) + narr * a)
            arr = np.clip(arr, 0, 255).astype(np.uint8)
        arr = np.clip(arr.astype(np.float32) * vignette
                      + np.random.RandomState(SEED * 7919 + fi).normal(
                          0, 1.5, (H, W, 1)).astype(np.float32),
                      0, 255).astype(np.uint8)
        prev_frame = arr
        proc.stdin.write(arr.tobytes())
        if fi % 240 == 0:
            print(f"frame {fi}/{total}", flush=True)
    proc.stdin.close()
    return proc.wait()


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
    out_dir.mkdir(parents=True, exist_ok=True)
    rc = render_frames(out_dir)
    if rc != 0:
        print("error: ffmpeg failed", file=sys.stderr)
        return 1
    print(f"wrote {out_dir / 'video.mp4'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
