#!/usr/bin/env python3
"""Astral Age Sprint — procedural 80s New Age space-magic fantasy pilot.

Renders a 48s vertical video (1080x1920, 24fps) as 8 six-second shots,
plus a synthesized synth-pad soundtrack (numpy -> WAV).
Everything is drawn procedurally with PIL/numpy: no borrowed footage,
art, music or characters. Run: python3 make_video.py
Outputs video.mp4 (H.264 + AAC) in this directory.
"""
import math
import os
import random
import subprocess
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops

W, H = 1080, 1920
FPS = 24
DUR = 48
NFRAMES = FPS * DUR
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "video.mp4")
WAV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "soundtrack.wav")

# ---------------------------------------------------------------- helpers
def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vgrad(w, h, stops):
    """Vertical gradient image. stops: list of (pos0..1, rgb)."""
    ys = np.linspace(0, 1, h)
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    cols = np.zeros((h, 3))
    for i in range(len(stops) - 1):
        p0, c0 = stops[i]
        p1, c1 = stops[i + 1]
        m = (ys >= p0) & (ys <= p1)
        t = np.clip((ys[m] - p0) / max(p1 - p0, 1e-6), 0, 1)[:, None]
        c0a = np.array(c0, dtype=float)
        c1a = np.array(c1, dtype=float)
        cols[m] = c0a + (c1a - c0a) * t
    cols[ys < stops[0][0]] = stops[0][1]
    cols[ys > stops[-1][0]] = stops[-1][1]
    arr[:, :, :] = cols[:, None, :]
    return Image.fromarray(arr, "RGB")


def noise_layer(seed, w, h, gw, gh, blur):
    rng = np.random.default_rng(seed)
    small = rng.random((gh, gw))
    img = Image.fromarray((small * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
    return img.filter(ImageFilter.GaussianBlur(blur))


def colorize(gray, palette):
    """Map grayscale image through a 256-entry palette."""
    lut = []
    n = len(palette)
    for ch in range(3):
        chan = []
        for v in range(256):
            t = v / 255.0 * (n - 1)
            i = int(t)
            f = t - i
            c0 = palette[min(i, n - 1)][ch]
            c1 = palette[min(i + 1, n - 1)][ch]
            chan.append(int(c0 + (c1 - c0) * f))
        lut.extend(chan)
    return gray.convert("L").point(lut * 1) if False else Image.merge(
        "RGB", [gray.convert("L").point(lut[i * 256:(i + 1) * 256]) for i in range(3)])


def nebula(seed, palette, w=W, h=H):
    n1 = noise_layer(seed, w, h, 34, 60, 42)
    n2 = noise_layer(seed + 7, w, h, 90, 160, 14)
    n3 = noise_layer(seed + 13, w, h, 200, 360, 5)
    a1 = np.asarray(n1, dtype=float) / 255.0
    a2 = np.asarray(n2, dtype=float) / 255.0
    a3 = np.asarray(n3, dtype=float) / 255.0
    mix = np.clip(0.55 * a1 + 0.35 * a2 + 0.25 * a3, 0, 1)
    gray = Image.fromarray((mix * 255).astype(np.uint8))
    return colorize(gray, palette)


def add_stars(img, seed, count, ymax=1.0, bright=1.0):
    rng = random.Random(seed)
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(count):
        x = rng.uniform(0, W)
        y = rng.uniform(0, H * ymax)
        r = rng.choice([1, 1, 1, 2, 2, 3])
        b = rng.uniform(0.35, 1.0) * bright
        col = rng.choice([(255, 255, 255), (200, 225, 255), (255, 230, 200), (220, 180, 255)])
        c = tuple(int(v * b) for v in col)
        d.ellipse([x - r, y - r, x + r, y + r], fill=c + (255,))
        if r >= 3 and rng.random() < 0.5:
            d.line([x - r * 3, y, x + r * 3, y], fill=c + (160,), width=1)
            d.line([x, y - r * 3, x, y + r * 3], fill=c + (160,), width=1)
    return img


def glow_layer(size):
    return Image.new("RGBA", size, (0, 0, 0, 0))


def apply_glow(base, glow, blur=18, strength=1.0):
    g = glow.filter(ImageFilter.GaussianBlur(blur))
    if strength != 1.0:
        g = Image.blend(Image.new("RGBA", g.size, (0, 0, 0, 0)), g, strength)
    return Image.alpha_composite(base.convert("RGBA"), g).convert("RGB")


def vignette(img, strength=0.45):
    y, x = np.mgrid[0:H, 0:W]
    cx, cy = W / 2, H / 2
    dist = np.sqrt(((x - cx) / (W * 0.62)) ** 2 + ((y - cy) / (H * 0.62)) ** 2)
    mask = np.clip(1 - strength * np.clip(dist - 0.55, 0, 1) ** 1.5, 0, 1)
    arr = np.asarray(img, dtype=float) * mask[:, :, None]
    return Image.fromarray(arr.astype(np.uint8))


def draw_traveller(img, cx, ground_y, s, rim=(110, 225, 255), staff=True, phase=0.0):
    """Hooded traveller silhouette. s = figure height in px."""
    d = ImageDraw.Draw(img, "RGBA")
    glow = glow_layer(img.size)
    gd = ImageDraw.Draw(glow)
    top = ground_y - s
    # cloak: flowing robe, wider at the hem
    pts = [
        (cx - 0.10 * s, top + 0.10 * s),
        (cx - 0.13 * s, top + 0.30 * s),
        (cx - 0.17 * s, top + 0.62 * s),
        (cx - 0.24 * s, ground_y - 0.02 * s),
        (cx - 0.20 * s, ground_y),
        (cx + 0.20 * s, ground_y),
        (cx + 0.24 * s, ground_y - 0.02 * s),
        (cx + 0.17 * s, top + 0.62 * s),
        (cx + 0.13 * s, top + 0.30 * s),
        (cx + 0.10 * s, top + 0.10 * s),
    ]
    body = (14, 11, 30)
    d.polygon(pts, fill=body + (255,))
    # hood: rounded peak
    hx, hy, hr = cx, top + 0.10 * s, 0.115 * s
    d.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=body + (255,))
    d.polygon([(hx - hr * 0.9, hy - hr * 0.2), (hx + hr * 0.9, hy - hr * 0.2),
               (hx + hr * 0.25, hy - hr * 1.35), (hx - hr * 0.15, hy - hr * 1.15)],
              fill=body + (255,))
    # face shadow with two glowing eyes
    fx, fy = hx, hy + hr * 0.10
    d.ellipse([fx - hr * 0.62, fy - hr * 0.45, fx + hr * 0.62, fy + hr * 0.55],
              fill=(4, 3, 10, 255))
    er = max(2, int(hr * 0.09))
    for ex in (-hr * 0.28, hr * 0.28):
        gd.ellipse([fx + ex - er * 2, fy - er * 2, fx + ex + er * 2, fy + er * 2],
                   fill=(140, 240, 255, 200))
        d.ellipse([fx + ex - er, fy - er, fx + ex + er, fy + er],
                  fill=(190, 245, 255, 255))
    # rim light along the left edge of the robe
    d.line([(cx - 0.10 * s, top + 0.10 * s), (cx - 0.13 * s, top + 0.30 * s),
            (cx - 0.17 * s, top + 0.62 * s), (cx - 0.235 * s, ground_y - 0.02 * s)],
           fill=rim + (235,), width=max(3, int(s * 0.008)))
    d.arc([hx - hr, hy - hr, hx + hr, hy + hr], start=140, end=250,
          fill=rim + (235,), width=max(3, int(s * 0.008)))
    if staff:
        sx = cx + 0.30 * s
        sway = math.sin(phase) * s * 0.01
        sx += sway
        d.line([(sx, ground_y), (sx + s * 0.02, top - 0.06 * s)],
               fill=(30, 22, 48, 255), width=max(4, int(s * 0.012)))
        ox, oy = sx + s * 0.02, top - 0.08 * s
        orad = s * 0.045
        gd.ellipse([ox - orad * 3, oy - orad * 3, ox + orad * 3, oy + orad * 3],
                   fill=(120, 220, 255, 170))
        d.ellipse([ox - orad, oy - orad, ox + orad, oy + orad],
                  fill=(215, 245, 255, 255))
        d.ellipse([ox - orad * 0.45, oy - orad * 0.45, ox + orad * 0.45, oy + orad * 0.45],
                  fill=(255, 255, 255, 255))
    # ground shadow
    d.ellipse([cx - 0.26 * s, ground_y - 4, cx + 0.26 * s, ground_y + 14],
              fill=(0, 0, 0, 140))
    return apply_glow(img, glow, blur=14)


def draw_sigil(img, cx, cy, r, rot, col=(150, 235, 255), lw=5, glow_col=(90, 200, 255)):
    glow = glow_layer(img.size)
    gd = ImageDraw.Draw(glow)
    d = ImageDraw.Draw(img, "RGBA")
    for layer, alpha in ((gd, 200), (d, 255)):
        c = glow_col + (alpha,) if layer is gd else col + (alpha,)
        wdt = lw * 2 if layer is gd else lw
        layer.ellipse([cx - r, cy - r, cx + r, cy + r], outline=c, width=wdt)
        layer.ellipse([cx - r * 0.78, cy - r * 0.78, cx + r * 0.78, cy + r * 0.78],
                      outline=c, width=wdt)
        # spokes + rune ticks
        for k in range(12):
            a = rot + k * math.pi / 6
            x1, y1 = cx + math.cos(a) * r * 0.78, cy + math.sin(a) * r * 0.78
            x2, y2 = cx + math.cos(a) * r * 0.94, cy + math.sin(a) * r * 0.94
            layer.line([x1, y1, x2, y2], fill=c, width=wdt)
        # five-point star
        pts = []
        for k in range(5):
            a = rot - math.pi / 2 + k * 2 * math.pi / 5
            pts.append((cx + math.cos(a) * r * 0.78, cy + math.sin(a) * r * 0.78))
        order = [0, 2, 4, 1, 3, 0]
        for a, b in zip(order, order[1:]):
            layer.line([pts[a], pts[b]], fill=c, width=wdt)
        layer.ellipse([cx - r * 0.16, cy - r * 0.16, cx + r * 0.16, cy + r * 0.16],
                      outline=c, width=wdt)
    return apply_glow(img, glow, blur=16)


def synthwave_sun(img, cx, cy, r):
    """Gradient sun disc with 80s horizontal slits."""
    grad = vgrad(int(r * 2), int(r * 2),
                 [(0.0, (255, 240, 140)), (0.45, (255, 170, 80)),
                  (0.75, (255, 90, 140)), (1.0, (200, 60, 220))])
    mask = Image.new("L", (int(r * 2), int(r * 2)), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([0, 0, int(r * 2), int(r * 2)], fill=255)
    sun = Image.new("RGBA", (int(r * 2), int(r * 2)), (0, 0, 0, 0))
    sun.paste(grad.convert("RGBA"), (0, 0), mask)
    sd = ImageDraw.Draw(sun)
    y = int(r * 2 * 0.55)
    gap = 4
    while y < int(r * 2):
        sd.rectangle([0, y, int(r * 2), y + gap], fill=(0, 0, 0, 255))
        y += gap + 16
        gap += 5
    glow = glow_layer(img.size)
    gd = ImageDraw.Draw(glow)
    gd.ellipse([cx - r * 1.25, cy - r * 1.25, cx + r * 1.25, cy + r * 1.25],
               fill=(255, 120, 160, 90))
    base = apply_glow(img, glow, blur=30)
    base.paste(sun, (int(cx - r), int(cy - r)), sun)
    return base


def draw_pyramid(img, cx, base_y, w, hgt, hue="teal"):
    d = ImageDraw.Draw(img, "RGBA")
    apex = (cx, base_y - hgt)
    left = (cx - w / 2, base_y)
    right = (cx + w / 2, base_y)
    if hue == "teal":
        lc, rc = (16, 90, 110), (120, 235, 245)
    elif hue == "magenta":
        lc, rc = (110, 30, 110), (255, 120, 220)
    else:
        lc, rc = (90, 60, 140), (200, 160, 255)
    d.polygon([apex, left, (cx, base_y)], fill=lc + (255,))
    d.polygon([apex, (cx, base_y), right], fill=rc + (255,))
    d.line([apex, left], fill=(220, 250, 255, 255), width=3)
    d.line([apex, right], fill=(220, 250, 255, 255), width=3)
    d.line([left, right], fill=(200, 240, 255, 220), width=2)
    # reflection
    d.polygon([(cx - w / 2, base_y), (cx + w / 2, base_y),
               (cx + w * 0.32, base_y + hgt * 0.35), (cx - w * 0.32, base_y + hgt * 0.35)],
              fill=(rc[0] // 3, rc[1] // 3, rc[2] // 3, 90))
    return img


def draw_crystal(img, cx, base_y, w, hgt, col=(120, 240, 255), tilt=0.0):
    d = ImageDraw.Draw(img, "RGBA")
    top = (cx + tilt * hgt, base_y - hgt)
    pts = [(cx - w / 2, base_y), (cx - w * 0.28, base_y - hgt * 0.55),
           top, (cx + w * 0.28, base_y - hgt * 0.55), (cx + w / 2, base_y)]
    d.polygon(pts, fill=(col[0] // 4, col[1] // 4, col[2] // 3, 255))
    d.polygon([(cx - w * 0.28, base_y - hgt * 0.55), top, (cx, base_y)],
              fill=(col[0] // 2, col[1] // 2, col[2] // 2, 255))
    d.polygon([top, (cx + w * 0.28, base_y - hgt * 0.55), (cx, base_y)],
              fill=col + (255,))
    for a, b in zip(pts, pts[1:] + pts[:1]):
        d.line([a, b], fill=(230, 250, 255, 255), width=3)
    d.line([top, (cx, base_y)], fill=(255, 255, 255, 255), width=3)
    return img


# ---------------------------------------------------------------- shots
# Each shot renders one frame given local time t (0..6) and returns an RGB image.
# Bases are precomputed once per shot.

def zoom_crop(base, t, z0=1.0, z1=1.08, cx=0.5, cy=0.5):
    z = z0 + (z1 - z0) * (t / 6.0)
    w2, h2 = int(W / z), int(H / z)
    x0 = int((W - w2) * cx)
    y0 = int((H - h2) * cy)
    return base.crop((x0, y0, x0 + w2, y0 + h2)).resize((W, H), Image.BICUBIC)


def shot0_base():
    sky = vgrad(W, H, [(0.0, (8, 4, 32)), (0.45, (48, 16, 90)),
                        (0.75, (120, 40, 110)), (1.0, (30, 10, 50))])
    neb = nebula(11, [(10, 6, 40), (70, 25, 120), (170, 60, 150),
                      (255, 120, 140), (255, 200, 160)])
    img = ImageChops.screen(sky, neb)
    img = add_stars(img, 101, 420)
    # ringed planet, upper right
    d = ImageDraw.Draw(img, "RGBA")
    px, py, pr = 800, 420, 150
    grad = vgrad(pr * 2, pr * 2, [(0.0, (255, 210, 170)), (0.5, (220, 120, 160)),
                                  (1.0, (90, 50, 130))])
    mask = Image.new("L", (pr * 2, pr * 2), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, pr * 2, pr * 2], fill=255)
    img.paste(grad.convert("RGBA"), (px - pr, py - pr), mask)
    d.ellipse([px - pr - 70, py - 18, px + pr + 70, py + 18],
              outline=(255, 220, 200, 220), width=6)
    d.ellipse([px - pr - 95, py - 26, px + pr + 95, py + 26],
              outline=(255, 200, 180, 130), width=3)
    # chrome ridge at the bottom
    ridge = vgrad(W, 420, [(0.0, (90, 60, 110)), (0.5, (40, 30, 70)), (1.0, (12, 8, 26))])
    img.paste(ridge, (0, H - 420))
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(0, H - 420), (300, H - 560), (620, H - 470), (900, H - 580),
               (W, H - 500), (W, H), (0, H)], fill=(26, 18, 48, 255))
    d.line([(0, H - 420), (300, H - 560), (620, H - 470), (900, H - 580), (W, H - 500)],
           fill=(150, 220, 255, 200), width=3)
    return vignette(img)


def shot0(t, base):
    img = zoom_crop(base, t, 1.0, 1.07, cy=0.55)
    img = draw_traveller(img, W // 2, H - 330, 980, phase=t * 0.8)
    return img


def shot1_base():
    neb = nebula(23, [(6, 4, 30), (50, 20, 100), (150, 50, 170),
                      (255, 110, 170), (255, 190, 150)])
    img = add_stars(neb, 202, 520)
    # crescent moon
    d = ImageDraw.Draw(img, "RGBA")
    mx, my, mr = 830, 330, 95
    d.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=(255, 244, 214, 255))
    d.ellipse([mx - mr + 42, my - mr - 14, mx + mr + 42, my + mr - 14],
              fill=(24, 12, 52, 255))
    return vignette(img, 0.35)


def shot1(t, base):
    img = zoom_crop(base, t, 1.06, 1.0, cx=0.42, cy=0.4)
    d = ImageDraw.Draw(img, "RGBA")
    # shooting stars
    for k, (sx, sy, ln, sp) in enumerate([(200, 500, 260, 1.0), (700, 900, 200, 0.7),
                                          (450, 300, 300, 1.3)]):
        p = (t / 6.0 * sp + k * 0.33) % 1.0
        x = sx + p * 500
        y = sy + p * 300
        a = max(0, int(255 * (1 - p)))
        d.line([x, y, x - ln * 0.5, y - ln * 0.28], fill=(255, 255, 255, a), width=3)
        d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(255, 255, 255, a))
    return img


def shot2_base():
    sky = vgrad(W, H, [(0.0, (5, 3, 26)), (0.6, (30, 12, 70)), (1.0, (70, 20, 80))])
    neb = nebula(37, [(8, 5, 34), (60, 22, 110), (150, 55, 150), (255, 130, 150)])
    img = ImageChops.screen(sky, neb)
    img = add_stars(img, 303, 380)
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(0, H), (0, H - 260), (W, H - 200), (W, H)], fill=(16, 10, 34, 255))
    return vignette(img)


def shot2(t, base):
    img = zoom_crop(base, t, 1.0, 1.05, cy=0.45)
    img = draw_sigil(img, W // 2, 760, 330, rot=t * 0.35)
    img = draw_sigil(img, W // 2, 760, 210, rot=-t * 0.55, col=(255, 180, 220),
                     glow_col=(255, 110, 190))
    # rising particles
    rng = random.Random(55)
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(60):
        x = rng.uniform(200, 880)
        y0 = rng.uniform(900, 1500)
        y = y0 - (t * 60 + rng.uniform(0, 300)) % 700
        a = int(200 * (1 - abs(y - 1150) / 700))
        d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(170, 230, 255, max(0, a)))
    img = draw_traveller(img, W // 2, H - 240, 520, phase=t, rim=(255, 180, 230))
    return img


def shot3_base():
    sky = vgrad(W, H, [(0.0, (10, 6, 44)), (0.5, (80, 30, 110)),
                        (0.8, (190, 70, 130)), (1.0, (20, 8, 40))])
    img = add_stars(sky, 404, 260, ymax=0.5)
    img = synthwave_sun(img, W // 2, 700, 300)
    # grid horizon
    d = ImageDraw.Draw(img, "RGBA")
    hy = 1180
    for i in range(13):
        x = int(W * i / 12)
        d.line([(x, hy), (W // 2 + (x - W // 2) * 0.12, H)], fill=(255, 90, 180, 160), width=2)
    for k in range(9):
        y = hy + int((H - hy) * (k / 9) ** 2)
        d.line([(0, y), (W, y)], fill=(120, 230, 255, 150), width=2)
    return vignette(img, 0.35)


def shot3(t, base):
    img = zoom_crop(base, t, 1.0, 1.06, cy=0.5)
    bob = math.sin(t * 1.2) * 14
    img = draw_pyramid(img, 300, 1250 + bob, 420, 560, "teal")
    img = draw_pyramid(img, 780, 1330 - bob, 340, 420, "magenta")
    img = draw_pyramid(img, 560, 1420, 260, 300, "violet")
    # floating chrome sphere
    d = ImageDraw.Draw(img, "RGBA")
    sx, sy, sr = 540, 560 + math.sin(t * 0.9) * 24, 110
    grad = vgrad(sr * 2, sr * 2, [(0.0, (240, 250, 255)), (0.5, (140, 200, 235)),
                                  (1.0, (40, 60, 110))])
    mask = Image.new("L", (sr * 2, sr * 2), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, sr * 2, sr * 2], fill=255)
    img.paste(grad.convert("RGBA"), (sx - sr, int(sy - sr)), mask)
    d.ellipse([sx - sr, int(sy - sr), sx + sr, int(sy + sr)],
              outline=(255, 255, 255, 220), width=3)
    return img


def shot4_base():
    sky = vgrad(W, H, [(0.0, (6, 20, 40)), (0.5, (20, 60, 110)),
                        (0.85, (120, 40, 130)), (1.0, (16, 8, 30))])
    neb = nebula(51, [(8, 14, 40), (40, 90, 130), (120, 80, 190), (255, 150, 220)])
    img = ImageChops.screen(sky, neb)
    img = add_stars(img, 505, 340)
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(0, H), (0, H - 300), (W, H - 240), (W, H)], fill=(12, 14, 34, 255))
    return vignette(img)


def shot4(t, base):
    img = zoom_crop(base, t, 1.0, 1.07, cy=0.6)
    glow = glow_layer(img.size)
    gd = ImageDraw.Draw(glow)
    gd.polygon([(300, 1500), (420, 1500), (380, 1150), (340, 1150)], fill=(120, 240, 255, 90))
    img = apply_glow(img, glow, blur=22)
    img = draw_crystal(img, 380, H - 260, 260, 620, col=(120, 240, 255), tilt=0.06)
    img = draw_crystal(img, 700, H - 260, 200, 430, col=(255, 130, 220), tilt=-0.08)
    img = draw_crystal(img, 880, H - 260, 150, 300, col=(150, 200, 255), tilt=0.12)
    img = draw_crystal(img, 170, H - 260, 140, 260, col=(170, 255, 220), tilt=-0.1)
    # small traveller walking among the crystals
    img = draw_traveller(img, 540, H - 250, 300, phase=t * 1.4, rim=(150, 240, 255))
    return img


def shot5_base():
    sky = vgrad(W, H, [(0.0, (4, 4, 28)), (0.55, (40, 16, 90)), (1.0, (90, 30, 90))])
    neb = nebula(67, [(8, 6, 36), (70, 28, 120), (170, 70, 170), (255, 140, 160)])
    img = ImageChops.screen(sky, neb)
    img = add_stars(img, 606, 420)
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(0, H), (0, H - 220), (W, H - 180), (W, H)], fill=(14, 10, 32, 255))
    return vignette(img)


def shot5(t, base):
    img = zoom_crop(base, t, 1.0, 1.05, cy=0.5)
    cx, cy, r = W // 2, 820, 380
    # swirling portal interior
    glow = glow_layer(img.size)
    gd = ImageDraw.Draw(glow)
    for k in range(5):
        rr = r * (0.55 + 0.09 * k)
        gd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                   fill=(120 + k * 20, 90 + k * 15, 255, 60))
    img = apply_glow(img, glow, blur=26)
    d = ImageDraw.Draw(img, "RGBA")
    for k in range(24):
        a = t * 0.9 + k * math.pi / 12
        x1 = cx + math.cos(a) * r * 0.55
        y1 = cy + math.sin(a) * r * 0.55
        x2 = cx + math.cos(a + 0.5) * r * 0.92
        y2 = cy + math.sin(a + 0.5) * r * 0.92
        d.line([x1, y1, x2, y2], fill=(200, 230, 255, 150), width=3)
    img = draw_sigil(img, cx, cy, r, rot=t * 0.25, col=(190, 230, 255), lw=6)
    img = draw_traveller(img, cx, 1560, 560, phase=t, rim=(190, 230, 255))
    return img


def shot6_base():
    neb = nebula(83, [(6, 8, 34), (30, 40, 110), (60, 60, 160),
                      (150, 90, 180), (255, 170, 200)])
    img = add_stars(neb, 707, 480)
    d = ImageDraw.Draw(img, "RGBA")
    # constellation lines
    rng = random.Random(99)
    pts = [(rng.uniform(80, 1000), rng.uniform(150, 1100)) for _ in range(14)]
    for a, b in zip(pts, pts[1:]):
        d.line([a, b], fill=(190, 225, 255, 210), width=3)
    for p in pts:
        d.ellipse([p[0] - 5, p[1] - 5, p[0] + 5, p[1] + 5],
                  fill=(230, 242, 255, 255))
    return vignette(img, 0.3)


def shot6(t, base):
    img = zoom_crop(base, t, 1.05, 1.0, cx=0.5, cy=0.45)
    # aurora ribbons: bright, narrow, saturated
    glow = glow_layer(img.size)
    gd = ImageDraw.Draw(glow)
    for band, col, amp, ph in [(0, (60, 255, 180), 90, 0.0),
                               (1, (110, 130, 255), 120, 1.4),
                               (2, (255, 110, 220), 70, 2.8)]:
        y0 = 620 + band * 260
        pts = []
        for x in range(0, W + 40, 40):
            y = y0 + math.sin(x / 260.0 + ph + t * 0.7) * amp + math.sin(x / 90.0 + t) * 22
            pts.append((x, y))
        for a, b in zip(pts, pts[1:]):
            gd.line([a, b], fill=col + (200,), width=34)
    img = apply_glow(img, glow, blur=16)
    # shooting star
    p = (t / 6.0) % 1.0
    x, y = 150 + p * 700, 350 + p * 420
    d = ImageDraw.Draw(img, "RGBA")
    d.line([x, y, x - 180, y - 110], fill=(255, 255, 255, 200), width=3)
    # ridge with the traveller watching the sky
    d.polygon([(0, H), (0, H - 180), (W, H - 140), (W, H)], fill=(10, 12, 28, 255))
    img = draw_traveller(img, W // 2, H - 140, 280, phase=t, rim=(120, 255, 200))
    return img


def shot7_base():
    sky = vgrad(W, H, [(0.0, (10, 6, 40)), (0.45, (90, 30, 110)),
                        (0.75, (230, 110, 120)), (1.0, (40, 16, 54))])
    neb = nebula(97, [(10, 6, 40), (80, 30, 130), (190, 70, 160),
                      (255, 150, 130), (255, 220, 170)])
    img = ImageChops.screen(sky, neb)
    img = add_stars(img, 808, 420)
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(0, H), (0, H - 380), (W, H - 320), (W, H)], fill=(22, 14, 40, 255))
    d.line([(0, H - 380), (W, H - 320)], fill=(255, 190, 150, 180), width=3)
    return vignette(img)


def shot7(t, base):
    img = zoom_crop(base, t, 1.08, 1.0, cy=0.55)
    img = draw_sigil(img, W // 2, 700, 420, rot=t * 0.2, col=(255, 220, 170),
                     glow_col=(255, 170, 90))
    # light rays from the sigil
    d = ImageDraw.Draw(img, "RGBA")
    for k in range(9):
        a = -math.pi / 2 + (k - 4) * 0.16 + math.sin(t * 0.5) * 0.02
        x2 = W // 2 + math.cos(a) * 1500
        y2 = 700 + math.sin(a) * 1500
        d.line([(W // 2, 700), (x2, y2)], fill=(255, 220, 160, 60), width=10)
    img = draw_traveller(img, W // 2, H - 300, 900, phase=t * 0.8)
    return img


SHOTS = [shot0, shot1, shot2, shot3, shot4, shot5, shot6, shot7]
BASES = [shot0_base, shot1_base, shot2_base, shot3_base,
         shot4_base, shot5_base, shot6_base, shot7_base]


# ---------------------------------------------------------------- audio
def midi_freq(m):
    return 440.0 * 2 ** ((m - 69) / 12.0)


def make_soundtrack():
    sr = 44100
    n = sr * DUR
    t = np.arange(n) / sr
    out = np.zeros(n)
    # chord pads, one per 8s: Am9, Fmaj7, Cmaj7, Gadd9 (midi notes)
    chords = [[57, 60, 64, 71], [53, 57, 60, 65], [48, 55, 59, 62], [55, 59, 62, 69]]
    for ci, chord in enumerate(chords):
        seg = (t >= ci * 8) & (t < (ci + 1) * 8)
        lt = t - ci * 8
        env = np.clip(np.minimum(lt / 2.0, (8 - lt) / 2.5), 0, 1) ** 1.5
        for m in chord:
            f = midi_freq(m)
            for det in (-0.997, 1.003):
                out[seg] += 0.055 * env[seg] * np.sin(2 * np.pi * f * det * t[seg])
                out[seg] += 0.02 * env[seg] * np.sin(2 * np.pi * f * 2 * det * t[seg])
        f0 = midi_freq(chord[0] - 12)
        out[seg] += 0.09 * env[seg] * np.sin(2 * np.pi * f0 * t[seg])
    # slow arpeggio, 8th notes at 100bpm (0.6s per note... use 0.5s)
    arp_notes = [69, 72, 76, 79, 81, 79, 76, 72, 67, 71, 74, 77, 79, 77, 74, 71]
    step = 0.5
    for i in range(int(DUR / step)):
        f = midi_freq(arp_notes[i % len(arp_notes)])
        s0 = int(i * step * sr)
        s1 = min(n, int((i + 1) * step * sr))
        lt = np.arange(s1 - s0) / sr
        env = np.exp(-lt * 4.5)
        out[s0:s1] += 0.10 * env * np.sin(2 * np.pi * f * lt)
        out[s0:s1] += 0.03 * env * np.sin(2 * np.pi * f * 3 * lt)
    # gentle one-pole lowpass for warmth
    y = np.zeros(n)
    a = 0.12
    prev = 0.0
    for i in range(n):
        prev = prev + a * (out[i] - prev)
        y[i] = prev
    out = 0.55 * out + 0.45 * y
    # fades + normalize
    out *= np.clip(np.minimum(t / 1.0, (DUR - t) / 3.0), 0, 1)
    peak = np.max(np.abs(out))
    out = (out / peak * 0.55) if peak > 0 else out
    stereo = np.stack([out, out], axis=1)
    pcm = (np.clip(stereo, -1, 1) * 32767).astype(np.int16)
    with wave.open(WAV, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    print("wrote", WAV)


# ---------------------------------------------------------------- main
def main():
    make_soundtrack()
    bases = [fn() for fn in BASES]
    print("bases ready")
    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-i", WAV,
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-shortest",
        "-movflags", "+faststart",
        OUT,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fi in range(NFRAMES):
        tt = fi / FPS
        shot = int(tt // 6)
        lt = tt - shot * 6
        frame = SHOTS[shot](lt, bases[shot])
        proc.stdin.write(frame.tobytes())
        if fi % 120 == 0:
            print(f"frame {fi}/{NFRAMES} shot {shot}")
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise SystemExit(f"ffmpeg failed rc={proc.returncode}")
    print("wrote", OUT, os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main()
