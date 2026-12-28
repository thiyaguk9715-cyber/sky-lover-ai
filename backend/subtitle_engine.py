"""Synchronized Tamil Subtitle Renderer using Pillow + HarfBuzz (raqm).

Renders crisp, properly shaped Noto Sans Tamil conjuncts word-by-word with soft
moonlit-gold active word highlights directly into transparent RGBA PNGs so
Tamil ligatures never break across FFmpeg builds or mobile platforms.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

from . import config


def load_tamil_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    font_path = config.NOTO_TAMIL_BOLD if bold and config.NOTO_TAMIL_BOLD.exists() else config.NOTO_TAMIL_REGULAR
    if not font_path.exists():
        # System fallback
        font_path = Path("/usr/share/fonts/truetype/noto/NotoSansTamil-Bold.ttf")
    layout_engine = ImageFont.Layout.RAQM if features.check("raqm") else ImageFont.Layout.BASIC
    return ImageFont.truetype(str(font_path), size=size, layout_engine=layout_engine)


def _wrap_words(words: list[str], font: ImageFont.FreeTypeFont, max_width: int, draw: ImageDraw.ImageDraw) -> list[list[tuple[int, str]]]:
    """Wrap words preserving original word indices for exact highlighting."""
    lines: list[list[tuple[int, str]]] = []
    cur: list[tuple[int, str]] = []
    for idx, word in enumerate(words):
        test_text = " ".join([w for _, w in cur] + [word])
        bbox = draw.textbbox((0, 0), test_text, font=font)
        w = bbox[2] - bbox[0]
        if cur and w > max_width:
            lines.append(cur)
            cur = [(idx, word)]
        else:
            cur.append((idx, word))
    if cur:
        lines.append(cur)
    return lines


def render_subtitle_frame(
    words: list[str],
    active_index: int,
    output_png: Path,
    canvas_w: int = config.VIDEO_WIDTH,
    canvas_h: int = config.VIDEO_HEIGHT,
    title_badge: str | None = None,
) -> Path:
    """Render a transparent subtitle overlay PNG positioned in the 9:16 Reels safe zone."""
    img = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    font_main = load_tamil_font(56, bold=True)
    font_badge = load_tamil_font(30, bold=False)

    max_text_w = canvas_w - 220  # Strict safe margin for Instagram Reels (110px each side)
    lines = _wrap_words(words, font_main, max_text_w, draw)
    line_height = 84
    total_h = len(lines) * line_height
    center_y = int(canvas_h * 0.67)
    start_y = center_y - total_h // 2

    # Compute tight rounded scrim box behind subtitle block for effortless legibility
    line_widths = []
    for ln in lines:
        txt = " ".join(w for _, w in ln)
        bb = draw.textbbox((0, 0), txt, font=font_main)
        line_widths.append(bb[2] - bb[0])
    box_w = min(canvas_w - 140, (max(line_widths) if line_widths else 400) + 76)
    box_h = total_h + 44
    box_x0 = (canvas_w - box_w) // 2
    box_y0 = start_y - 22

    # Soft dark ambient glow pill (no harsh rectangular subtitle bars)
    scrim = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    sd.rounded_rectangle(
        [box_x0, box_y0, box_x0 + box_w, box_y0 + box_h],
        radius=36,
        fill=(6, 10, 22, 102),
        outline=(214, 228, 255, 22),
        width=1,
    )
    scrim = scrim.filter(ImageFilter.GaussianBlur(3.5))
    img = Image.alpha_composite(img, scrim)
    draw = ImageDraw.Draw(img)

    # Subtle glowing shadow layer for crisp text over moonlit clouds
    glow_layer = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_layer)

    space_bb = draw.textbbox((0, 0), " ", font=font_main)
    space_w = max(16, space_bb[2] - space_bb[0] + 4)

    for li, ln in enumerate(lines):
        word_boxes = []
        row_w = 0
        for j, (idx, w) in enumerate(ln):
            bb = draw.textbbox((0, 0), w, font=font_main)
            ww = bb[2] - bb[0]
            word_boxes.append((idx, w, ww))
            row_w += ww + (space_w if j < len(ln) - 1 else 0)
        x = (canvas_w - row_w) // 2
        y = start_y + li * line_height

        for idx, w, ww in word_boxes:
            is_active = idx == active_index
            is_spoken = idx < active_index
            if is_active:
                # Warm moonlight gold halo on the active word
                gd.text((x, y), w, font=font_main, fill=(253, 211, 102, 165))
                draw.text((x + 2, y + 3), w, font=font_main, fill=(0, 0, 0, 190))
                draw.text((x, y), w, font=font_main, fill=(255, 220, 128, 255))
            elif is_spoken:
                draw.text((x + 2, y + 3), w, font=font_main, fill=(0, 0, 0, 175))
                draw.text((x, y), w, font=font_main, fill=(248, 250, 255, 250))
            else:
                draw.text((x + 2, y + 3), w, font=font_main, fill=(0, 0, 0, 150))
                draw.text((x, y), w, font=font_main, fill=(203, 213, 232, 190))
            x += ww + space_w

    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(7))
    img = Image.alpha_composite(glow_layer, img)

    # Optional subtle top poetic title tag (only rendered on scene 0 hook if provided)
    if title_badge:
        bd = ImageDraw.Draw(img)
        tbb = bd.textbbox((0, 0), title_badge, font=font_badge)
        tw = tbb[2] - tbb[0]
        tx = (canvas_w - tw) // 2
        ty = 210
        bd.rounded_rectangle(
            [tx - 28, ty - 12, tx + tw + 28, ty + 48],
            radius=28,
            fill=(10, 16, 34, 120),
            outline=(248, 226, 168, 70),
            width=2,
        )
        bd.text((tx, ty), title_badge, font=font_badge, fill=(241, 233, 212, 235))

    output_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(output_png), "PNG")
    return output_png


def build_scene_subtitle_events(
    text_ta: str,
    word_timings: list[dict[str, Any]],
    scene_start_sec: float,
    scene_dur_sec: float,
    work_dir: Path,
    scene_idx: int,
    title_badge: str | None = None,
) -> list[dict[str, Any]]:
    """Generate transparent word-highlighted PNG sequence and timestamps for a scene."""
    words = [t["word"] for t in word_timings] if word_timings else [w for w in text_ta.split() if w.strip()]
    if not words:
        return []
    # Match timings length cleanly
    events: list[dict[str, Any]] = []
    # Show full phrase softly right before first word if there's an intro gap
    first_start = float(word_timings[0]["start"]) if word_timings else 0.05
    if first_start > 0.12:
        png = work_dir / f"sub_s{scene_idx}_pre.png"
        render_subtitle_frame(words, -1, png, title_badge=title_badge)
        events.append({"png": str(png), "start": scene_start_sec, "end": scene_start_sec + first_start})

    for i, w in enumerate(words):
        if word_timings and i < len(word_timings):
            ws = float(word_timings[i]["start"])
            we = float(word_timings[i]["end"])
        else:
            step = max(0.15, (scene_dur_sec - 0.2) / len(words))
            ws = 0.08 + i * step
            we = ws + step
        # Bridge tiny gaps smoothly up to next word start (prevents flicker!)
        if word_timings and i + 1 < len(word_timings):
            next_s = float(word_timings[i + 1]["start"])
            if next_s > we and (next_s - we) < 0.35:
                we = next_s
        elif i == len(words) - 1:
            we = max(we, scene_dur_sec - 0.12)

        png = work_dir / f"sub_s{scene_idx}_w{i}.png"
        render_subtitle_frame(words, i, png, title_badge=title_badge)
        events.append({
            "png": str(png),
            "start": round(scene_start_sec + ws, 3),
            "end": round(scene_start_sec + min(scene_dur_sec, max(ws + 0.08, we)), 3),
        })
    return events


def render_clean_cinema_subtitle(
    text_ta: str,
    output_png: Path,
    canvas_w: int = config.VIDEO_WIDTH,
    canvas_h: int = config.VIDEO_HEIGHT,
    font_size: int = 50,
    y_ratio: float = 0.72,
) -> Path:
    """V2.0 elegant white Tamil typography: no box, no yellow highlight, max 2 lines, soft shadow."""
    img = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    font = load_tamil_font(font_size, bold=False)

    # Respect explicit poetic line break, cap strictly at 2 lines
    raw_lines = [ln.strip() for ln in text_ta.replace("\\n", "\n").splitlines() if ln.strip()]
    if len(raw_lines) > 2:
        raw_lines = [raw_lines[0], " ".join(raw_lines[1:])]
    elif len(raw_lines) == 1:
        tmp_draw = ImageDraw.Draw(img)
        bb = tmp_draw.textbbox((0, 0), raw_lines[0], font=font)
        if (bb[2] - bb[0]) > (canvas_w - 170):
            ws = raw_lines[0].split()
            mid = max(1, len(ws) // 2)
            raw_lines = [" ".join(ws[:mid]), " ".join(ws[mid:])]

    # Auto-shrink slightly only if a single line is wider than safe width
    tmp_draw = ImageDraw.Draw(img)
    max_w = canvas_w - 160
    while font_size > 38:
        too_wide = any((tmp_draw.textbbox((0, 0), ln, font=font)[2] - tmp_draw.textbbox((0, 0), ln, font=font)[0]) > max_w for ln in raw_lines)
        if not too_wide:
            break
        font_size -= 2
        font = load_tamil_font(font_size, bold=False)

    line_gap = int(font_size * 1.56)
    total_h = len(raw_lines) * line_gap
    start_y = int(canvas_h * y_ratio) - total_h // 2

    # Multi-pass feathered dark drop shadow (zero rectangle/box behind text!)
    shadow_wide = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    shadow_tight = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    sw = ImageDraw.Draw(shadow_wide)
    st = ImageDraw.Draw(shadow_tight)
    fg = ImageDraw.Draw(img)

    for i, ln in enumerate(raw_lines):
        bb = fg.textbbox((0, 0), ln, font=font)
        tw = bb[2] - bb[0]
        x = (canvas_w - tw) // 2
        y = start_y + i * line_gap
        sw.text((x, y + 4), ln, font=font, fill=(0, 0, 0, 175))
        st.text((x + 1, y + 2), ln, font=font, fill=(2, 6, 16, 225))
        fg.text((x, y), ln, font=font, fill=(246, 249, 255, 255))

    shadow_wide = shadow_wide.filter(ImageFilter.GaussianBlur(14))
    shadow_tight = shadow_tight.filter(ImageFilter.GaussianBlur(3.2))
    out = Image.alpha_composite(shadow_wide, shadow_tight)
    out = Image.alpha_composite(out, img)
    output_png.parent.mkdir(parents=True, exist_ok=True)
    out.save(str(output_png), "PNG")
    return output_png

