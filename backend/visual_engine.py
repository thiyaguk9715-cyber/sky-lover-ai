"""AI Cinematic Visual Engine for Sky Lover AI.

Providers supported:
- comfyui (configurable remote ComfyUI server running SDXL / Flux / AnimateDiff)
- hf_inference (optional HuggingFace Inference API with HF_TOKEN)
- ai_horde (free anonymous open-source GPU cluster, watermark-free)
- pollinations (disabled by default unless POLLINATIONS_ALLOW_WATERMARK=1 because free tier stamps a watermark)
- procedural_cinema (100% offline, watermark-free, 1080x1920 atmospheric FBM night-sky & Tamil Nadu landscape renderer)
"""
from __future__ import annotations

import hashlib
import math
import time
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import config
from .schemas import VisualProvider, VisualTheme


def _fbm_noise(h: int, w: int, seed: int = 42, octaves: int = 5, scale_x: float = 4.0, scale_y: float = 4.0) -> np.ndarray:
    """Fast vectorized multi-octave value noise (smooth volumetric cloud/mist texture)."""
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 0.5
    total = 0.0
    for o in range(octaves):
        gh = max(2, int(scale_y * (2 ** o)))
        gw = max(2, int(scale_x * (2 ** o)))
        grid = rng.random((gh, gw), dtype=np.float32)
        im = Image.fromarray((grid * 255.0).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BICUBIC)
        acc += (np.asarray(im, dtype=np.float32) / 255.0) * amp
        total += amp
        amp *= 0.5
    return np.clip(acc / max(total, 1e-6), 0.0, 1.0)


def _draw_textured_moon(base: Image.Image, cx: int, cy: int, radius: int, seed: int = 11, tint: tuple[int, int, int] = (242, 246, 255)) -> Image.Image:
    """Render a realistic glowing full moon with soft Maria craters and layered corona bloom."""
    w, h = base.size
    out = base.convert("RGBA")

    # Wide atmospheric halo bloom (3 layered radial glows)
    yy, xx = np.ogrid[:h, :w]
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2).astype(np.float32)
    glow_inner = np.exp(-(dist / (radius * 2.4)) ** 1.45) * 0.68
    glow_mid = np.exp(-(dist / (radius * 4.8)) ** 1.2) * 0.36
    glow_outer = np.exp(-(dist / (radius * 8.6)) ** 1.02) * 0.18
    glow = np.clip(glow_inner + glow_mid + glow_outer, 0.0, 1.0)

    g_rgb = np.zeros((h, w, 4), dtype=np.uint8)
    g_rgb[..., 0] = np.clip(glow * (tint[0] * 0.80 + 48), 0, 255).astype(np.uint8)
    g_rgb[..., 1] = np.clip(glow * (tint[1] * 0.86 + 46), 0, 255).astype(np.uint8)
    g_rgb[..., 2] = np.clip(glow * 255.0, 0, 255).astype(np.uint8)
    g_rgb[..., 3] = np.clip(glow * 235.0, 0, 255).astype(np.uint8)
    out = Image.alpha_composite(out, Image.fromarray(g_rgb, "RGBA"))

    # Moon disc with soft lunar maria texture and bright silver glow
    disc_size = radius * 2 + 8
    d_img = Image.new("RGBA", (disc_size, disc_size), (0, 0, 0, 0))
    dy, dx = np.ogrid[:disc_size, :disc_size]
    dc = disc_size * 0.5
    r_norm = np.sqrt((dx - dc) ** 2 + (dy - dc) ** 2) / float(radius)
    mask = np.clip((1.0 - r_norm) * 18.0, 0.0, 1.0)
    limb = np.clip(1.0 - 0.16 * (np.clip(r_norm, 0.0, 1.0) ** 2.4), 0.78, 1.0)
    maria = _fbm_noise(disc_size, disc_size, seed=seed, octaves=5, scale_x=4.5, scale_y=4.5)
    maria_detail = _fbm_noise(disc_size, disc_size, seed=seed + 19, octaves=4, scale_x=9.0, scale_y=9.0)
    shade = np.clip(0.92 + (maria - 0.46) * 0.34 + (maria_detail - 0.5) * 0.12, 0.68, 1.08) * limb

    grad = np.clip(0.96 + ((dx - dc) / radius) * 0.06 - ((dy - dc) / radius) * 0.05, 0.88, 1.06)
    lum = np.clip(shade * grad, 0.0, 1.0)

    d_arr = np.zeros((disc_size, disc_size, 4), dtype=np.uint8)
    d_arr[..., 0] = np.clip(lum * tint[0], 0, 255).astype(np.uint8)
    d_arr[..., 1] = np.clip(lum * tint[1], 0, 255).astype(np.uint8)
    d_arr[..., 2] = np.clip(lum * tint[2], 0, 255).astype(np.uint8)
    d_arr[..., 3] = np.clip(mask * 255.0, 0, 255).astype(np.uint8)
    d_img = Image.fromarray(d_arr, "RGBA").filter(ImageFilter.GaussianBlur(0.6))
    out.alpha_composite(d_img, (cx - disc_size // 2, cy - disc_size // 2))
    return out


def _draw_stars(img: Image.Image, count: int, seed: int, max_y_frac: float = 0.72) -> Image.Image:
    rng = np.random.default_rng(seed)
    w, h = img.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    colors = [(255, 255, 255), (210, 232, 255), (255, 240, 214), (186, 218, 255)]
    for _ in range(count):
        x = int(rng.integers(0, w))
        # Slightly denser near the top/Milky Way band
        yf = float(rng.random() ** 1.35) * max_y_frac
        y = int(yf * h)
        r = float(rng.choice([0.9, 1.1, 1.3, 1.8, 2.4, 3.0], p=[0.42, 0.25, 0.16, 0.10, 0.05, 0.02]))
        alpha = int(rng.integers(95, 250))
        col = colors[int(rng.integers(0, len(colors)))]
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(*col, alpha))
        if r >= 2.2:
            # Tiny cinematic lens sparkle
            sp = r * 3.8
            draw.line([(x - sp, y), (x + sp, y)], fill=(*col, alpha // 2), width=1)
            draw.line([(x, y - sp), (x, y + sp)], fill=(*col, alpha // 2), width=1)
    return Image.alpha_composite(img.convert("RGBA"), layer)


def _draw_mountain_ridge(draw: ImageDraw.ImageDraw, w: int, h: int, base_y: int, amp: int, seed: int, color: tuple[int, int, int, int], smooth_steps: int = 2) -> None:
    rng = np.random.default_rng(seed)
    xs = np.linspace(0, w, 90)
    ys = np.zeros_like(xs)
    for k in range(1, 6):
        phase = float(rng.random() * 2 * math.pi)
        ys += (amp / (k ** 0.85)) * np.sin(xs / (w / (1.4 * k)) + phase)
    ys = base_y + ys
    pts = [(0, h)] + [(float(x), float(y)) for x, y in zip(xs, ys)] + [(w, h)]
    draw.polygon(pts, fill=color)


def _draw_silhouette_person(img: Image.Image, px: int, ground_y: int, scale: float = 1.0) -> Image.Image:
    """Soft poetic silhouette of a lone person gazing calmly at the moonlit horizon."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    c = (5, 8, 16, 248)
    rim = (202, 224, 255, 95)
    s = scale
    # Soft rounded shoulders tapering smoothly into coat
    d.ellipse([px - 42 * s, ground_y - 132 * s, px + 42 * s, ground_y - 78 * s], fill=c)
    d.polygon([
        (px - 38 * s, ground_y - 108 * s),
        (px + 38 * s, ground_y - 108 * s),
        (px + 54 * s, ground_y + 18 * s),
        (px - 50 * s, ground_y + 18 * s),
    ], fill=c)
    # Natural head & short neck silhouette
    d.ellipse([px - 10 * s, ground_y - 144 * s, px + 10 * s, ground_y - 122 * s], fill=c)
    d.ellipse([px - 19 * s, ground_y - 180 * s, px + 19 * s, ground_y - 138 * s], fill=c)
    # Delicate silver moonlight rim glow on upper hair/shoulder edge
    d.arc([px - 20 * s, ground_y - 181 * s, px + 20 * s, ground_y - 137 * s], 205, 345, fill=rim, width=2)
    d.arc([px - 43 * s, ground_y - 133 * s, px + 43 * s, ground_y - 78 * s], 200, 340, fill=(190, 214, 255, 65), width=2)
    layer = layer.filter(ImageFilter.GaussianBlur(0.8))
    return Image.alpha_composite(img.convert("RGBA"), layer)


def _draw_coconut_palm(draw: ImageDraw.ImageDraw, bx: int, by: int, height: int, bend: int, color: tuple[int, int, int, int]) -> None:
    pts = []
    steps = 16
    for i in range(steps + 1):
        t = i / steps
        x = bx + bend * (t ** 1.7)
        y = by - height * t
        pts.append((x, y))
    for i in range(steps):
        width = max(4, int(16 * (1.0 - i / steps * 0.72)))
        draw.line([pts[i], pts[i + 1]], fill=color, width=width)
    tx, ty = pts[-1]
    for angle_deg in (-165, -135, -100, -55, -25, 10, 40):
        ang = math.radians(angle_deg)
        length = height * 0.36
        mx = tx + math.cos(ang) * length * 0.55
        my = ty + math.sin(ang) * length * 0.55 - 12
        ex = tx + math.cos(ang) * length
        ey = ty + math.sin(ang) * length + length * 0.38
        draw.line([(tx, ty), (mx, my), (ex, ey)], fill=color, width=6)


def generate_cloud_layer_png(output_png: Path, width: int = 2160, height: int = 900, seed: int = 101) -> Path:
    """Create a seamless-looking wide transparent volumetric cloud strip for FFmpeg parallax scrolling."""
    noise = _fbm_noise(height, width, seed=seed, octaves=5, scale_x=5.0, scale_y=2.8)
    detail = _fbm_noise(height, width, seed=seed + 37, octaves=4, scale_x=10.0, scale_y=5.5)
    density = np.clip((noise * 0.72 + detail * 0.28 - 0.38) * 2.15, 0.0, 1.0)
    # Soft vertical envelope so cloud strip fades seamlessly top and bottom
    yy = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    env_v = np.clip(np.sin(np.pi * yy), 0.0, 1.0) ** 1.35
    # Horizontal taper to avoid seam jump on looping wrap
    xx = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
    env_h = np.clip(np.sin(np.pi * xx), 0.0, 1.0) ** 0.50
    alpha = np.clip(density * env_v * env_h * 205.0, 0.0, 210.0).astype(np.uint8)
    # Moonlit silver-blue rim coloring
    shade = np.clip(0.62 + (1.0 - yy) * 0.38 + detail * 0.16, 0.0, 1.0)
    arr = np.zeros((height, width, 4), dtype=np.uint8)
    arr[..., 0] = np.clip(shade * 185.0, 0, 255).astype(np.uint8)
    arr[..., 1] = np.clip(shade * 212.0, 0, 255).astype(np.uint8)
    arr[..., 2] = np.clip(shade * 248.0, 0, 255).astype(np.uint8)
    arr[..., 3] = alpha
    output_png.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr, "RGBA").save(str(output_png), "PNG")
    return output_png


def render_procedural_scene(
    theme: VisualTheme,
    output_path: Path,
    seed: int = 42,
    width: int = config.VIDEO_WIDTH,
    height: int = config.VIDEO_HEIGHT,
) -> Path:
    """Render a high-craft 1080x1920 watermark-free cinematic background matching the poetry theme."""
    yy = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]

    # Theme-specific atmospheric sky gradients
    if theme == "Emotional sunset":
        top = np.array([22, 24, 58], dtype=np.float32)
        mid = np.array([154, 72, 92], dtype=np.float32)
        bot = np.array([244, 162, 96], dtype=np.float32)
        t1 = np.clip(yy / 0.52, 0.0, 1.0)[..., None]
        t2 = np.clip((yy - 0.42) / 0.58, 0.0, 1.0)[..., None]
        sky = top * (1 - t1) + mid * t1
        sky = sky * (1 - t2) + bot * t2
        sky = np.clip(sky * (1.0 - 0.55 * np.clip((yy - 0.72) / 0.28, 0.0, 1.0))[..., None], 0, 255)
    elif theme == "Beautiful Tamil Nadu landscapes":
        top = np.array([10, 20, 48], dtype=np.float32)
        mid = np.array([58, 72, 114], dtype=np.float32)
        bot = np.array([196, 128, 92], dtype=np.float32)
        t1 = np.clip(yy / 0.55, 0.0, 1.0)[..., None]
        t2 = np.clip((yy - 0.48) / 0.52, 0.0, 1.0)[..., None]
        sky = top * (1 - t1) + mid * t1
        sky = sky * (1 - t2) + bot * t2
    else:
        # Deep indigo-midnight cinematic sky palette
        top = np.array([4, 8, 22], dtype=np.float32)
        mid = np.array([14, 30, 64], dtype=np.float32)
        bot = np.array([28, 52, 88], dtype=np.float32)
        t1 = np.clip(yy / 0.50, 0.0, 1.0)[..., None]
        t2 = np.clip((yy - 0.50) / 0.50, 0.0, 1.0)[..., None]
        sky = top * (1 - t1) + mid * t1
        sky = sky * (1 - t2) + bot * t2

    # Ensure sky is materialized as (height, width, 3) before in-place additions
    sky = np.broadcast_to(sky, (height, width, 3)).copy()

    # Soft Milky Way atmospheric nebula sweep for nocturnal skies
    if theme not in ("Emotional sunset", "Rain on windows"):
        band = np.exp(-(((xx - 0.52 + (yy - 0.35) * 0.42) / 0.22) ** 2))
        neb = _fbm_noise(height, width, seed=seed + 3, octaves=5, scale_x=4.0, scale_y=6.0)
        mw = band * np.clip((neb - 0.25) * 1.4, 0.0, 1.0) * np.clip(1.0 - yy * 1.1, 0.0, 1.0)
        sky[..., 0] += mw * 38.0
        sky[..., 1] += mw * 56.0
        sky[..., 2] += mw * 92.0

    # Bake soft stationary background cloud strata behind the moon
    cloud_n = _fbm_noise(height, width, seed=seed + 17, octaves=5, scale_x=3.8, scale_y=5.2)
    cloud_alpha = np.clip((cloud_n - 0.42) * 1.65, 0.0, 0.72) * np.clip(0.35 + yy * 0.75, 0.0, 1.0)
    if theme == "Emotional sunset":
        c_col = np.array([242, 168, 134], dtype=np.float32)
    else:
        c_col = np.array([105, 138, 186], dtype=np.float32)
    sky = sky * (1.0 - cloud_alpha[..., None] * 0.52) + c_col * (cloud_alpha[..., None] * 0.52)

    img = Image.fromarray(np.clip(sky, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    # Starfield on night themes
    if theme not in ("Emotional sunset", "Rain on windows"):
        img = _draw_stars(img, count=260 if theme == "Moonlight and stars" else 180, seed=seed + 5, max_y_frac=0.68)

    # Moon placement tailored per theme
    moon_x = int(width * (0.50 if theme == "Moonlight and stars" else 0.56))
    moon_y = int(height * (0.28 if theme in ("Moonlight and stars", "Silhouette of a lonely person") else 0.26))
    if theme in ("Moonlight and stars", "Beautiful moving clouds", "Lonely beach", "Misty mountains", "Ocean waves", "Silhouette of a lonely person", "Empty roads"):
        radius = 128 if theme == "Moonlight and stars" else 96
        img = _draw_textured_moon(img, moon_x, moon_y, radius, seed=seed + 9)
    elif theme == "Emotional sunset":
        img = _draw_textured_moon(img, int(width * 0.5), int(height * 0.56), 118, seed=seed + 9, tint=(255, 224, 168))
    elif theme == "Beautiful Tamil Nadu landscapes":
        img = _draw_textured_moon(img, int(width * 0.62), int(height * 0.29), 78, seed=seed + 9, tint=(250, 232, 198))

    # Forefront atmospheric clouds veiling edges of the moon gently
    veil = _fbm_noise(height, width, seed=seed + 41, octaves=5, scale_x=4.5, scale_y=4.0)
    dist_m = np.sqrt(((xx * width - moon_x) / 360.0) ** 2 + ((yy * height - moon_y) / 210.0) ** 2)
    veil_band = np.clip(1.0 - np.abs(yy - (moon_y / height + 0.08)) * 4.5, 0.0, 1.0)
    v_alpha = np.clip((veil - 0.48) * 2.1, 0.0, 0.85) * veil_band
    v_lit = np.exp(-dist_m * 0.9)
    v_arr = np.zeros((height, width, 4), dtype=np.uint8)
    v_arr[..., 0] = np.clip(62 + v_lit * 158, 0, 255).astype(np.uint8)
    v_arr[..., 1] = np.clip(84 + v_lit * 145, 0, 255).astype(np.uint8)
    v_arr[..., 2] = np.clip(122 + v_lit * 120, 0, 255).astype(np.uint8)
    v_arr[..., 3] = np.clip(v_alpha * 150.0, 0, 165).astype(np.uint8)
    img = Image.alpha_composite(img, Image.fromarray(v_arr, "RGBA"))

    # Theme-specific lower horizon geometry
    horiz_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    hd = ImageDraw.Draw(horiz_layer)

    if theme in ("Lonely beach", "Ocean waves", "Moonlight and stars"):
        sea_y = int(height * 0.69)
        # Shimmering moonlit ocean surface (drawn on top of distant horizon silhouette so glints shine cleanly)
        _draw_mountain_ridge(hd, width, height, sea_y - 26, 34, seed + 55, (10, 17, 36, 195))
        img = Image.alpha_composite(img, horiz_layer)
        horiz_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        hd = ImageDraw.Draw(horiz_layer)
        sea_arr = np.zeros((height, width, 4), dtype=np.float32)
        sea_mask = yy >= (sea_y / height)
        rel_y = np.clip((yy - sea_y / height) / (1.0 - sea_y / height), 0.0, 1.0)
        rip = _fbm_noise(height, width, seed=seed + 71, octaves=4, scale_x=18.0, scale_y=48.0)
        ref_w = 0.045 + rel_y * 0.16
        glint = np.exp(-(((xx - moon_x / width) / ref_w) ** 2)) * (0.52 + rip * 1.15) * (1.0 - rel_y * 0.25)
        sr = 8 + glint * 205 + (1 - rel_y) * 18
        sg = 19 + glint * 224 + (1 - rel_y) * 32
        sb = 42 + glint * 245 + (1 - rel_y) * 52
        sea_u8 = np.zeros((height, width, 4), dtype=np.uint8)
        sea_u8[..., 0] = np.clip(sr, 0, 255).astype(np.uint8)
        sea_u8[..., 1] = np.clip(sg, 0, 255).astype(np.uint8)
        sea_u8[..., 2] = np.clip(sb, 0, 255).astype(np.uint8)
        sea_u8[..., 3] = np.where(sea_mask, 248, 0).astype(np.uint8)
        img = Image.alpha_composite(img, Image.fromarray(sea_u8, "RGBA"))
        if theme == "Lonely beach":
            hd.polygon([(0, height), (0, int(height * 0.85)), (int(width * 0.65), int(height * 0.92)), (width, int(height * 0.96)), (width, height)], fill=(5, 8, 16, 255))
            img = _draw_silhouette_person(Image.alpha_composite(img, horiz_layer), int(width * 0.28), int(height * 0.89), scale=1.25)
            horiz_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    elif theme in ("Misty mountains", "Beautiful moving clouds", "Emotional sunset"):
        _draw_mountain_ridge(hd, width, height, int(height * 0.66), 120, seed + 12, (20, 32, 58, 195))
        _draw_mountain_ridge(hd, width, height, int(height * 0.75), 110, seed + 24, (12, 20, 38, 225))
        _draw_mountain_ridge(hd, width, height, int(height * 0.85), 85, seed + 36, (6, 10, 20, 252))
    elif theme == "Silhouette of a lonely person":
        _draw_mountain_ridge(hd, width, height, int(height * 0.74), 95, seed + 14, (14, 24, 48, 210))
        _draw_mountain_ridge(hd, width, height, int(height * 0.83), 55, seed + 28, (6, 9, 18, 255))
        img = _draw_silhouette_person(Image.alpha_composite(img, horiz_layer), int(width * 0.50), int(height * 0.83), scale=1.45)
        horiz_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    elif theme == "Empty roads":
        _draw_mountain_ridge(hd, width, height, int(height * 0.66), 80, seed + 18, (12, 20, 38, 225))
        hd.rectangle([0, int(height * 0.68), width, height], fill=(8, 11, 20, 255))
        # Perspective wet road vanishing to moonlit horizon
        vx, vy = width * 0.5, height * 0.68
        hd.polygon([(vx - 26, vy), (vx + 26, vy), (width + 120, height), (-120, height)], fill=(18, 22, 34, 255))
        for k in range(8):
            t0 = (k / 8.0) ** 1.7
            t1 = ((k + 0.5) / 8.0) ** 1.7
            y0 = vy + (height - vy) * t0
            y1 = vy + (height - vy) * t1
            hw = 2 + t0 * 9
            hd.polygon([(vx - hw, y0), (vx + hw, y0), (vx + hw * 1.4, y1), (vx - hw * 1.4, y1)], fill=(210, 216, 228, 145))
        # Soft warm distant streetlamp glow
        lamp = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        ld = ImageDraw.Draw(lamp)
        ld.ellipse([int(vx) + 46, int(vy) - 18, int(vx) + 92, int(vy) + 28], fill=(255, 200, 120, 190))
        lamp = lamp.filter(ImageFilter.GaussianBlur(14))
        img = Image.alpha_composite(img, lamp)
    elif theme == "Beautiful Tamil Nadu landscapes":
        _draw_mountain_ridge(hd, width, height, int(height * 0.64), 130, seed + 16, (28, 36, 62, 210))
        _draw_mountain_ridge(hd, width, height, int(height * 0.74), 95, seed + 29, (16, 22, 38, 235))
        _draw_mountain_ridge(hd, width, height, int(height * 0.84), 60, seed + 41, (7, 11, 20, 255))
        _draw_coconut_palm(hd, 155, int(height * 0.94), 460, 110, (5, 8, 15, 255))
        _draw_coconut_palm(hd, 955, int(height * 0.96), 410, -105, (5, 8, 15, 255))
    elif theme == "Rain on windows":
        # Dreamy dark blue-amber city bokeh behind rain-soaked window glass
        rng = np.random.default_rng(seed + 88)
        bokeh = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        bd = ImageDraw.Draw(bokeh)
        palette = [(255, 196, 118, 95), (120, 182, 255, 85), (255, 146, 112, 70), (210, 228, 255, 78)]
        for _ in range(36):
            bx = int(rng.integers(60, width - 60))
            by = int(rng.integers(int(height * 0.18), int(height * 0.88)))
            br = int(rng.integers(32, 115))
            col = palette[int(rng.integers(0, len(palette)))]
            bd.ellipse([bx - br, by - br, bx + br, by + br], fill=col)
        bokeh = bokeh.filter(ImageFilter.GaussianBlur(28))
        img = Image.alpha_composite(img, bokeh)
        # Subtle glass rain droplets
        drops = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        dd = ImageDraw.Draw(drops)
        for _ in range(180):
            rx = int(rng.integers(0, width))
            ry = int(rng.integers(0, height))
            rr = int(rng.integers(2, 7))
            dd.ellipse([rx - rr, ry - rr, rx + rr, ry + rr], fill=(225, 240, 255, int(rng.integers(55, 130))))
            if rng.random() > 0.7:
                dd.line([(rx, ry), (rx, ry + int(rng.integers(25, 120)))], fill=(210, 232, 255, 50), width=2)
        img = Image.alpha_composite(img, drops)

    img = Image.alpha_composite(img, horiz_layer)

    # Gentle bottom vignette for crisp Tamil subtitle contrast
    vig = np.zeros((height, width, 4), dtype=np.uint8)
    edge_x = np.abs(xx - 0.5) * 2.0
    v_strength = np.clip((yy - 0.54) / 0.46, 0.0, 1.0) * 0.56 + (edge_x ** 2.6) * 0.28 + np.clip((0.18 - yy) / 0.18, 0.0, 1.0) * 0.24
    vig[..., 0] = 3
    vig[..., 1] = 6
    vig[..., 2] = 14
    vig[..., 3] = np.clip(v_strength * 255.0, 0, 185).astype(np.uint8)
    img = Image.alpha_composite(img, Image.fromarray(vig, "RGBA"))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(str(output_path), "JPEG", quality=94)
    return output_path


def _generate_via_ai_horde(prompt: str, output_path: Path) -> dict[str, Any]:
    """Generate a watermark-free open-source SD image via AI Horde free community GPUs."""
    # Strong negative prompt prevents double moons, logos, and text artifacts
    neg = "two moons, double moon, multiple moons, watermark, text, logo, signature, blurry, deformed, cartoon"
    full_prompt = f"{prompt}, single luminous full moon only ### {neg}"
    resp = httpx.post(
        "https://aihorde.net/api/v2/generate/async",
        headers={
            "apikey": config.AI_HORDE_API_KEY,
            "Client-Agent": "SkyLoverAI:1.0:open-source-tamil-poetry",
        },
        json={
            "prompt": full_prompt,
            "params": {"width": 384, "height": 576, "steps": 20, "cfg_scale": 7.0, "sampler_name": "k_euler_a", "n": 1},
            "models": [config.AI_HORDE_MODEL],
            "r2": True,
            "nsfw": False,
            "censor_nsfw": True,
        },
        timeout=30,
    )
    resp.raise_for_status()
    job_id = resp.json()["id"]
    deadline = time.time() + 75.0
    while time.time() < deadline:
        time.sleep(3.5)
        chk = httpx.get(f"https://aihorde.net/api/v2/generate/check/{job_id}", timeout=15).json()
        if chk.get("done"):
            status = httpx.get(f"https://aihorde.net/api/v2/generate/status/{job_id}", timeout=20).json()
            gens = status.get("generations") or []
            if not gens:
                raise RuntimeError("AI Horde returned empty generations")
            g = gens[0]
            img_bytes = httpx.get(g["img"], timeout=30).content
            im = Image.open(BytesIO(img_bytes)).convert("RGB")
            im = im.resize((config.VIDEO_WIDTH, config.VIDEO_HEIGHT), Image.Resampling.LANCZOS)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            im.save(str(output_path), "JPEG", quality=94)
            return {
                "path": str(output_path),
                "provider_used": "ai_horde",
                "provenance": {
                    "provider": "AI Horde (open-source community GPU cluster)",
                    "model": g.get("model", config.AI_HORDE_MODEL),
                    "watermark_free": True,
                    "seed": g.get("seed"),
                    "prompt": prompt,
                },
            }
        if chk.get("faulted"):
            raise RuntimeError("AI Horde generation faulted")
    raise TimeoutError("AI Horde generation timed out (>75s)")


def _generate_via_hf(prompt: str, output_path: Path) -> dict[str, Any]:
    if not config.HF_TOKEN:
        raise RuntimeError("HF_TOKEN is not configured.")
    resp = httpx.post(
        f"https://router.huggingface.co/hf-inference/models/{config.HF_IMAGE_MODEL}",
        headers={"Authorization": f"Bearer {config.HF_TOKEN}"},
        json={"inputs": f"{prompt}, vertical 9:16 portrait, cinematic, single moon only, no text, no watermark"},
        timeout=90,
    )
    resp.raise_for_status()
    im = Image.open(BytesIO(resp.content)).convert("RGB")
    im = im.resize((config.VIDEO_WIDTH, config.VIDEO_HEIGHT), Image.Resampling.LANCZOS)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(str(output_path), "JPEG", quality=94)
    return {
        "path": str(output_path),
        "provider_used": "hf_inference",
        "provenance": {
            "provider": "HuggingFace Inference API",
            "model": config.HF_IMAGE_MODEL,
            "watermark_free": True,
            "prompt": prompt,
        },
    }


def _generate_via_comfyui(prompt: str, output_path: Path) -> dict[str, Any]:
    if not config.COMFYUI_URL:
        raise RuntimeError("COMFYUI_URL is not configured.")
    base = config.COMFYUI_URL.rstrip("/")
    # Standard minimal SDXL/SD1.5 text-to-image workflow JSON
    workflow = {
        "3": {"class_type": "KSampler", "inputs": {"seed": int(hashlib.sha1(prompt.encode()).hexdigest()[:8], 16), "steps": 20, "cfg": 7, "sampler_name": "euler", "scheduler": "normal", "denoise": 1, "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0]}},
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "sd_xl_base_1.0.safetensors"}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": 768, "height": 1344, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": "text, watermark, logo, two moons, blurry", "clip": ["4", 1]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "SkyLoverAI", "images": ["8", 0]}},
    }
    sub = httpx.post(f"{base}/prompt", json={"prompt": workflow}, timeout=30)
    sub.raise_for_status()
    pid = sub.json()["prompt_id"]
    deadline = time.time() + 120.0
    while time.time() < deadline:
        time.sleep(2.0)
        hist = httpx.get(f"{base}/history/{pid}", timeout=15).json()
        if pid in hist and hist[pid].get("outputs"):
            imgs = hist[pid]["outputs"]["9"]["images"]
            fn, sf, ft = imgs[0]["filename"], imgs[0].get("subfolder", ""), imgs[0].get("type", "output")
            raw = httpx.get(f"{base}/view", params={"filename": fn, "subfolder": sf, "type": ft}, timeout=30).content
            im = Image.open(BytesIO(raw)).convert("RGB").resize((config.VIDEO_WIDTH, config.VIDEO_HEIGHT), Image.Resampling.LANCZOS)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            im.save(str(output_path), "JPEG", quality=94)
            return {
                "path": str(output_path),
                "provider_used": "comfyui",
                "provenance": {"provider": "ComfyUI", "url": base, "watermark_free": True, "prompt": prompt},
            }
    raise TimeoutError("ComfyUI generation timed out")


def _generate_via_pollinations(prompt: str, output_path: Path) -> dict[str, Any]:
    if not config.POLLINATIONS_ALLOW_WATERMARK:
        raise RuntimeError(
            "Pollinations free anonymous tier stamps a corner watermark; disabled by default. "
            "Set POLLINATIONS_ALLOW_WATERMARK=1 to opt in."
        )
    import urllib.parse
    enc = urllib.parse.quote(prompt)
    url = f"https://image.pollinations.ai/prompt/{enc}?width=540&height=960&nologo=true"
    resp = httpx.get(url, timeout=45, follow_redirects=True)
    resp.raise_for_status()
    im = Image.open(BytesIO(resp.content)).convert("RGB").resize((config.VIDEO_WIDTH, config.VIDEO_HEIGHT), Image.Resampling.LANCZOS)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(str(output_path), "JPEG", quality=94)
    return {
        "path": str(output_path),
        "provider_used": "pollinations",
        "provenance": {
            "provider": "Pollinations.ai (free anonymous tier)",
            "watermark_free": False,
            "note": "Provider includes its own corner mark on anonymous tier; preserved unmodified.",
            "prompt": prompt,
        },
    }


def generate_scene_visual(
    theme: VisualTheme,
    prompt: str,
    output_path: Path,
    provider: VisualProvider = "auto",
    seed: int | None = None,
    lightweight_mode: bool = True,
) -> dict[str, Any]:
    """Generate a single 1080x1920 vertical scene visual with honest provenance."""
    if seed is None:
        seed = int(hashlib.sha1(f"{theme}:{prompt}".encode()).hexdigest()[:6], 16) % 100000

    if provider == "comfyui":
        return _generate_via_comfyui(prompt, output_path)
    if provider == "hf_inference":
        return _generate_via_hf(prompt, output_path)
    if provider == "ai_horde":
        return _generate_via_ai_horde(prompt, output_path)
    if provider == "pollinations":
        return _generate_via_pollinations(prompt, output_path)
    if provider == "procedural_cinema":
        render_procedural_scene(theme, output_path, seed=seed)
        return {
            "path": str(output_path),
            "provider_used": "procedural_cinema",
            "provenance": {
                "provider": "Sky Lover AI Procedural Cinema Renderer",
                "license": "100% original local synthesis",
                "watermark_free": True,
                "theme": theme,
                "seed": seed,
            },
        }

    # auto mode: prefer configured remote GPU (ComfyUI -> HF), else crisp procedural_cinema in lightweight mode
    if config.COMFYUI_URL:
        try:
            return _generate_via_comfyui(prompt, output_path)
        except Exception:
            pass
    if config.HF_TOKEN:
        try:
            return _generate_via_hf(prompt, output_path)
        except Exception:
            pass
    if not lightweight_mode:
        try:
            return _generate_via_ai_horde(prompt, output_path)
        except Exception:
            pass

    render_procedural_scene(theme, output_path, seed=seed)
    return {
        "path": str(output_path),
        "provider_used": "procedural_cinema",
        "provenance": {
            "provider": "Sky Lover AI Procedural Cinema Renderer",
            "license": "100% original local synthesis",
            "watermark_free": True,
            "theme": theme,
            "seed": seed,
            "prompt": prompt,
        },
    }
