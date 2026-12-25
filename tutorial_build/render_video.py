"""Render the narrated PyMorph Studio tutorial video.

Usage:
  .venv/bin/python tutorial_build/render_video.py --stills 1.5,8,14
  .venv/bin/python tutorial_build/render_video.py --out tutorial/PyMorph-Studio-Tutorial.mp4
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from functools import lru_cache
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from tutorial_content import APP_HEIGHT, FPS, HEIGHT as H, SCENES, WIDTH as W  # noqa: E402

ROOT = HERE.parent
SHOTS_DIR = HERE / "shots"
FONT_DIR = HERE / "fonts"
AUDIO_DIR = HERE / "audio"
TIMELINE = json.loads((HERE / "timeline.json").read_text())
TL_SCENES = TIMELINE["scenes"]
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
FADE = 0.28
DOCK_H = H - APP_HEIGHT

COLORS = {
    "indigo": (99, 102, 241),
    "cyan": (6, 182, 212),
    "amber": (245, 158, 11),
    "green": (16, 185, 129),
}

WEIGHTS = {
    "Regular": 400, "Medium": 500, "SemiBold": 600, "Bold": 700, "ExtraBold": 800,
}


# --------------------------------------------------------------------------- helpers

def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def smooth(value: float) -> float:
    value = clamp(value)
    return value * value * (3.0 - 2.0 * value)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


@lru_cache(maxsize=None)
def font(size: int, weight: str = "Regular", family: str = "Inter") -> ImageFont.FreeTypeFont:
    file_name = "Inter.ttf" if family == "Inter" else "JetBrainsMono.ttf"
    face = ImageFont.truetype(str(FONT_DIR / file_name), size)
    try:
        face.set_variation_by_name(weight)
    except Exception:
        try:
            if family == "Inter":
                face.set_variation_by_axes([min(32, max(14, round(size * 0.45))), WEIGHTS.get(weight, 400)])
            else:
                face.set_variation_by_axes([WEIGHTS.get(weight, 400)])
        except Exception:
            pass
    return face


def linear_gradient(width: int, height: int, start: tuple[int, int, int], end: tuple[int, int, int]) -> Image.Image:
    image = Image.new("RGB", (width, height))
    pixels = image.load()
    for x in range(width):
        f = x / max(1, width - 1)
        color = tuple(round(lerp(start[i], end[i], f)) for i in range(3))
        for y in range(height):
            pixels[x, y] = color
    return image


def tracked_width(draw: ImageDraw.ImageDraw, text: str, face: ImageFont.FreeTypeFont, spacing: float) -> float:
    return sum(draw.textlength(char, font=face) for char in text) + spacing * max(0, len(text) - 1)


def draw_tracked(target: Image.Image, xy: tuple[float, float], text: str, face: ImageFont.FreeTypeFont,
                 fill: tuple[int, ...], spacing: float = 0.0, anchor: str = "lm") -> float:
    draw = ImageDraw.Draw(target)
    widths = [draw.textlength(char, font=face) for char in text]
    total = sum(widths) + spacing * max(0, len(text) - 1)
    x, y = xy
    if anchor[0] == "m":
        x -= total / 2
    elif anchor[0] == "r":
        x -= total
    baseline = y + face.size * 0.36 if anchor[1] == "m" else y + face.size * 0.80
    for char, width in zip(text, widths):
        draw.text((x, baseline), char, font=face, fill=fill, anchor="ls")
        x += width + spacing
    return total


# --------------------------------------------------------------------------- timeline

BOUNDARY_FRAMES: list[int] = []
_cursor = 0.0
for _scene in TL_SCENES:
    _cursor += _scene["duration"]
    BOUNDARY_FRAMES.append(int(round(_cursor * FPS)))
TOTAL_FRAMES = BOUNDARY_FRAMES[-1]
TOTAL_DURATION = TOTAL_FRAMES / FPS
SCENE_START_FRAMES = [0] + BOUNDARY_FRAMES[:-1]
SCENE_DURATIONS = [(BOUNDARY_FRAMES[i] - SCENE_START_FRAMES[i]) / FPS for i in range(len(TL_SCENES))]


def scene_for_frame(frame: int) -> tuple[int, int]:
    for index, end in enumerate(BOUNDARY_FRAMES):
        if frame < end:
            return index, SCENE_START_FRAMES[index]
    return len(TL_SCENES) - 1, SCENE_START_FRAMES[-1]


# --------------------------------------------------------------------------- camera + highlights

CAMERA = {
    "intro": [(0, 1.0, 960, 480), (1.0, 1.0, 960, 480)],
    "source": [(0, 1.06, 1040, 420), (0.35, 1.06, 1040, 420), (0.58, 1.30, 1480, 478), (1.0, 1.30, 1490, 480)],
    "files": [(0, 1.08, 960, 470), (0.25, 1.08, 960, 470), (0.55, 1.18, 980, 490), (1.0, 1.24, 1000, 500)],
    "join": [(0, 1.06, 1040, 420), (0.30, 1.06, 1040, 420), (0.55, 1.18, 1200, 519), (1.0, 1.18, 1210, 520)],
    "filter": [(0, 1.05, 1040, 430), (0.26, 1.05, 1040, 430), (0.48, 1.16, 1120, 414), (1.0, 1.16, 1140, 414)],
    "derive": [(0, 1.06, 1040, 430), (0.30, 1.06, 1040, 430), (0.50, 1.28, 1480, 487), (1.0, 1.28, 1490, 487)],
    "aggregate": [(0, 1.06, 1040, 430), (0.30, 1.06, 1040, 430), (0.55, 1.18, 1180, 519), (1.0, 1.18, 1190, 520)],
    "sort": [(0, 1.06, 1020, 430), (0.22, 1.06, 1020, 430), (0.34, 1.18, 1200, 519), (0.56, 1.18, 1200, 520),
             (0.76, 1.0, 960, 480), (1.0, 1.0, 960, 480)],
    "run": [(0, 1.0, 960, 480), (1.0, 1.0, 960, 480)],
    "more": [(0, 1.06, 960, 470), (0.30, 1.06, 960, 470), (0.60, 1.12, 960, 480), (1.0, 1.16, 960, 480)],
    "save": [(0, 1.06, 960, 470), (0.30, 1.06, 960, 470), (0.60, 1.16, 960, 490), (1.0, 1.20, 960, 500)],
    "outro": [(0, 1.0, 960, 480), (1.0, 1.0, 960, 480)],
}

# (x, y, width, height, color, (first_cue, last_cue)) in screenshot coordinates (1920 x 960).
HIGHLIGHTS = {
    "intro": [
        (10, 96, 216, 420, "cyan", (1, 2)),
        (246, 100, 1326, 154, "indigo", (3, 3)),
        (268, 334, 1270, 250, "cyan", (4, 4)),
    ],
    "source": [
        (12, 147, 212, 40, "cyan", (1, 1)),
        (1586, 216, 322, 46, "indigo", (2, 2)),
        (1586, 327, 326, 46, "indigo", (3, 3)),
        (448, 320, 590, 250, "cyan", (3, 3)),
    ],
    "files": [
        (610, 175, 700, 610, "indigo", (0, 1)),
        (628, 338, 662, 100, "cyan", (2, 2)),
        (628, 726, 194, 50, "amber", (3, 3)),
        (628, 338, 662, 100, "cyan", (4, 4)),
    ],
    "join": [
        (741, 114, 228, 138, "indigo", (0, 0)),
        (1592, 384, 318, 108, "amber", (1, 1)),
        (1274, 320, 280, 250, "cyan", (2, 2)),
        (296, 268, 760, 205, "cyan", (3, 3)),
    ],
    "filter": [
        (296, 268, 760, 205, "cyan", (0, 0)),
        (1592, 327, 318, 111, "amber", (1, 1)),
        (296, 268, 760, 205, "cyan", (2, 2)),
    ],
    "derive": [
        (1226, 114, 228, 138, "indigo", (0, 0)),
        (1586, 216, 330, 46, "indigo", (1, 1)),
        (1586, 401, 330, 103, "amber", (1, 1)),
        (1432, 320, 122, 256, "cyan", (2, 2)),
    ],
    "aggregate": [
        (296, 268, 760, 205, "cyan", (0, 0)),
        (1594, 276, 303, 36, "amber", (1, 1)),
        (1594, 421, 303, 36, "amber", (1, 1)),
        (1593, 567, 305, 312, "amber", (2, 3)),
        (296, 320, 1260, 186, "cyan", (4, 4)),
        (296, 461, 1258, 45, "green", (5, 5)),
    ],
    "sort": [
        (1592, 217, 318, 112, "amber", (0, 0)),
        (296, 320, 1260, 186, "cyan", (1, 2)),
        (296, 356, 1260, 45, "green", (1, 2)),
        (246, 104, 1322, 152, "indigo", (3, 3)),
    ],
    "run": [
        (1316, 114, 230, 138, "indigo", (0, 0)),
        (1586, 216, 322, 46, "cyan", (1, 1)),
        (1586, 327, 326, 46, "cyan", (1, 1)),
        (1460, 6, 108, 56, "amber", (2, 2)),
        (254, 321, 1308, 43, "green", (3, 3)),
        (1476, 887, 434, 62, "green", (4, 4)),
    ],
    "more": [
        (605, 365, 710, 342, "indigo", (0, 0)),
        (958, 372, 352, 64, "amber", (1, 1)),
        (608, 437, 352, 64, "amber", (1, 1)),
        (958, 567, 352, 64, "amber", (2, 2)),
        (608, 632, 352, 64, "amber", (2, 2)),
        (588, 135, 744, 692, "cyan", (3, 3)),
    ],
    "save": [
        (622, 672, 684, 110, "amber", (0, 0)),
        (626, 428, 668, 52, "cyan", (1, 2)),
        (620, 288, 680, 194, "cyan", (3, 4)),
    ],
}


def camera_at(scene_id: str, progress: float) -> tuple[float, float, float]:
    keys = CAMERA[scene_id]
    progress = clamp(progress)
    if progress <= keys[0][0]:
        return keys[0][1], keys[0][2], keys[0][3]
    for previous, current in zip(keys, keys[1:]):
        if previous[0] <= progress <= current[0]:
            span = current[0] - previous[0]
            factor = smooth((progress - previous[0]) / span) if span > 1e-9 else 1.0
            return (lerp(previous[1], current[1], factor), lerp(previous[2], current[2], factor),
                    lerp(previous[3], current[3], factor))
    return keys[-1][1], keys[-1][2], keys[-1][3]


def highlight_windows(scene: dict) -> list[tuple[int, int, int, int, str, float, float]]:
    windows = []
    duration = scene["duration"]
    for x, y, width, height, color, (first_cue, last_cue) in HIGHLIGHTS.get(scene["id"], []):
        start = max(0.0, scene["cues"][first_cue]["start"] - 0.10)
        end = min(duration - 0.05, scene["cues"][last_cue]["end"] + 0.10)
        windows.append((x, y, width, height, color, start, end))
    return windows


HL_WINDOWS = [highlight_windows(scene) for scene in TL_SCENES]


# --------------------------------------------------------------------------- dock

DOCK_BACKPLATE = Image.new("RGBA", (W, DOCK_H), (11, 18, 34, 255))
_back = ImageDraw.Draw(DOCK_BACKPLATE)
for _y in range(DOCK_H):
    _f = _y / (DOCK_H - 1)
    _c = tuple(round(lerp(a, b, _f)) for a, b in zip((14, 22, 41), (8, 13, 25)))
    _back.line((0, _y, W, _y), fill=_c + (255,))
DOCK_BACKPLATE.paste(linear_gradient(W, 3, (99, 102, 241), (34, 211, 238)), (0, 0))
_back.rectangle((0, DOCK_H - 4, W, DOCK_H), fill=(25, 35, 58, 255))
PROGRESS_GRADIENT = linear_gradient(W, 4, (99, 102, 241), (34, 211, 238))


@lru_cache(maxsize=None)
def dock_base(scene_index: int) -> Image.Image:
    scene = TL_SCENES[scene_index]
    dock = DOCK_BACKPLATE.copy()
    draw = ImageDraw.Draw(dock)
    draw.rounded_rectangle((46, 17, 90, 45), radius=9, fill=(99, 102, 241, 50), outline=(129, 140, 248, 95), width=1)
    draw.text((68, 30), f"{scene_index + 1:02d}", font=font(19, "Bold"), fill=(199, 210, 254, 255), anchor="mm")
    draw.text((104, 31), scene["title"], font=font(25, "SemiBold"), fill=(248, 250, 252, 255), anchor="lm")
    draw_tracked(dock, (W - 46, 31), "PYMORPH STUDIO  ·  TUTORIAL", font(15, "SemiBold"), (124, 138, 165, 255),
                 spacing=1.8, anchor="rm")
    return dock


def caption_at(scene_index: int, local_t: float) -> tuple[str, float] | None:
    scene = TL_SCENES[scene_index]
    cues = scene["cues"]
    active = None
    for index, cue in enumerate(cues):
        if local_t >= cue["start"]:
            active = index
        else:
            break
    if active is None:
        return None
    cue = cues[active]
    alpha = smooth((local_t - cue["start"]) / 0.16)
    if active == len(cues) - 1:
        alpha *= 1.0 - smooth((local_t - (SCENE_DURATIONS[scene_index] - 0.36)) / 0.34)
    return cue["text"], alpha


def compose_dock(scene_index: int, local_t: float, progress: float) -> Image.Image:
    dock = dock_base(scene_index).copy()
    overlay = Image.new("RGBA", (W, DOCK_H), (0, 0, 0, 0))
    result = caption_at(scene_index, local_t)
    if result is not None:
        text, alpha = result
        if alpha > 0.004:
            draw = ImageDraw.Draw(overlay)
            draw.text((46, 84), text, font=font(31, "Medium"), fill=(241, 245, 249, int(255 * alpha)), anchor="lm")
    dock = Image.alpha_composite(dock, overlay)
    bar_width = max(2, min(W, int(round(W * clamp(progress)))))
    dock.paste(PROGRESS_GRADIENT.crop((0, 0, bar_width, 4)), (0, DOCK_H - 4))
    return dock


# --------------------------------------------------------------------------- shots + overlays

SHOTS: list[Image.Image] = []
_shot_cache: dict[str, Image.Image] = {}
for _scene in SCENES:
    if _scene["shot"] not in _shot_cache:
        _shot_cache[_scene["shot"]] = Image.open(SHOTS_DIR / _scene["shot"]).convert("RGBA")
    SHOTS.append(_shot_cache[_scene["shot"]])


def render_intro_overlay(app: Image.Image, local_t: float) -> Image.Image:
    if local_t > 2.95:
        return app
    alpha = smooth(local_t / 0.25) * (1.0 - smooth((local_t - 1.85) / 1.0))
    if alpha <= 0.004:
        return app
    overlay = Image.new("RGBA", (W, APP_HEIGHT), (7, 12, 26, int(216 * alpha)))
    pill = Image.new("RGBA", (W, APP_HEIGHT), (0, 0, 0, 0))
    ImageDraw.Draw(pill).rounded_rectangle((800, 548, 1120, 598), radius=25, fill=(99, 102, 241, int(96 * alpha)),
                                           outline=(165, 180, 252, int(150 * alpha)), width=1)
    overlay = Image.alpha_composite(overlay, pill)
    draw = ImageDraw.Draw(overlay)
    draw_tracked(overlay, (960, 290), "PYMORPH STUDIO", font(26, "Bold"), (165, 180, 252, int(255 * alpha)),
                 spacing=6.0, anchor="mm")
    draw.text((960, 388), "Connect and prepare data", font=font(86, "Bold"), fill=(248, 250, 252, int(255 * alpha)), anchor="mm")
    draw.text((960, 492), "A guided tour of files, joins, filters, columns, and summaries", font=font(33, "Medium"),
              fill=(203, 213, 225, int(255 * alpha)), anchor="mm")
    draw_tracked(overlay, (960, 573), "TUTORIAL  ·  2 MINUTES", font(19, "SemiBold"), (224, 231, 255, int(255 * alpha)),
                 spacing=2.2, anchor="mm")
    return Image.alpha_composite(app, overlay)


def draw_highlight(draw: ImageDraw.ImageDraw, x: float, y: float, width: float, height: float, color_name: str,
                   alpha: float, zoom: float, local_t: float) -> None:
    if alpha <= 0.004:
        return
    r, g, b = COLORS[color_name]
    radius = max(6, min(18.0 * zoom, min(width, height) * 0.42))
    pulse = 0.82 + 0.18 * math.sin(local_t * 2.0 * math.pi * 0.85)
    draw.rounded_rectangle((x, y, x + width, y + height), radius=radius, fill=(r, g, b, int(20 * alpha)))
    draw.rounded_rectangle((x, y, x + width, y + height), radius=radius, outline=(r, g, b, int(52 * alpha * pulse)),
                           width=max(8, round(10 * zoom)))
    draw.rounded_rectangle((x, y, x + width, y + height), radius=radius, outline=(r, g, b, int(120 * alpha)),
                           width=max(4, round(5.5 * zoom)))
    draw.rounded_rectangle((x, y, x + width, y + height), radius=radius, outline=(r, g, b, int(245 * alpha)),
                           width=max(2, round(2.6 * zoom)))


# --------------------------------------------------------------------------- outro end card

OUTRO_BG = None
OUTRO_CHIPS: list[dict] = []
OUTRO_CHIP_FONT = font(28, "SemiBold")


def build_outro() -> None:
    global OUTRO_BG, OUTRO_CHIPS
    shot = SHOTS[-1].convert("RGB")
    blurred = shot.filter(ImageFilter.GaussianBlur(radius=15))
    blurred = ImageEnhance.Brightness(blurred).enhance(0.40)
    dimmed = Image.alpha_composite(blurred.convert("RGBA"), Image.new("RGBA", (W, APP_HEIGHT), (8, 13, 26, 192)))

    card = Image.new("RGBA", (W, APP_HEIGHT), (0, 0, 0, 0))
    ImageDraw.Draw(card).rounded_rectangle((228, 100, 1692, 860), radius=44, fill=(12, 20, 38, 242),
                                           outline=(148, 163, 184, 64), width=2)
    base = Image.alpha_composite(dimmed, card)

    boxes = [
        (494, 574, 350, 86, "RUN THE APP", "python app.py", 28),
        (866, 574, 560, 86, "OPEN THE EXAMPLE", "examples/regional_sales.pymorph", 25),
    ]
    boxes_layer = Image.new("RGBA", (W, APP_HEIGHT), (0, 0, 0, 0))
    box_draw = ImageDraw.Draw(boxes_layer)
    for bx, by, bw, bh, label, value, size in boxes:
        box_draw.rounded_rectangle((bx, by, bx + bw, by + bh), radius=16, fill=(255, 255, 255, 20),
                                   outline=(255, 255, 255, 40), width=1)
    base = Image.alpha_composite(base, boxes_layer)

    text_layer = Image.new("RGBA", (W, APP_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(text_layer)
    draw_tracked(text_layer, (960, 168), "TUTORIAL RECAP", font(21, "Bold"), (165, 180, 252, 255), spacing=4.0, anchor="mm")
    draw.text((960, 240), "From raw files to a clean summary.", font=font(64, "Bold"), fill=(248, 250, 252, 255), anchor="mm")
    draw.text((960, 310), "Seven moves. One repeatable workflow.", font=font(29, "Regular"), fill=(148, 163, 184, 255), anchor="mm")
    draw.text((960, 506), "Open the Regional Sales Report example and try each step yourself.",
              font=font(32, "Medium"), fill=(226, 232, 240, 255), anchor="mm")
    for bx, by, bw, bh, label, value, size in boxes:
        draw_tracked(text_layer, (bx + 26, by + 25), label, font(16, "SemiBold"), (148, 163, 184, 255), spacing=1.8, anchor="lm")
        draw.text((bx + 26, by + 59), value, font=font(size, "Medium", "JetBrainsMono"), fill=(226, 232, 240, 255), anchor="lm")
    draw.text((960, 716), "Data connection and preparation  ·  PyMorph Studio", font=font(22, "Medium"),
              fill=(100, 116, 139, 255), anchor="mm")
    OUTRO_BG = Image.alpha_composite(base, text_layer)

    labels = [("Connect", "connect"), ("Join", "join"), ("Filter", "filter"), ("Add a column", "add"),
              ("Summarize", "summarize"), ("Sort", "sort"), ("Export", "export")]
    measure = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    widths = [int(math.ceil(measure.textlength(label, font=OUTRO_CHIP_FONT))) + 54 for label, _ in labels]
    total = sum(widths) + 14 * (len(labels) - 1)
    x = (W - total) / 2
    scene = TL_SCENES[-1]
    word_times = {str(word["token"]).lower().strip(".,:;!?"): word["t"] for word in scene["words"]}
    fallback = scene["cues"][0]["start"]
    for (label, key), width in zip(labels, widths):
        activation = word_times.get(key, None)
        if activation is None:
            activation = scene["cues"][min(2, len(scene["cues"]) - 1)]["start"] + 0.3
        OUTRO_CHIPS.append({"label": label, "x": x, "w": width, "active_at": activation, "fallback": fallback})
        x += width + 14


def render_outro_chips(t: float) -> Image.Image:
    assert OUTRO_BG is not None
    overlay = Image.new("RGBA", (W, APP_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    fade = smooth((t - 0.08) / 0.35)
    if fade <= 0.004:
        return OUTRO_BG
    cy = 406
    h = 56
    for chip in OUTRO_CHIPS:
        x, w, label = chip["x"], chip["w"], chip["label"]
        active = t >= chip["active_at"]
        if active:
            age = t - chip["active_at"]
            grow = 4.0 * (1.0 - smooth(age / 0.28))
            left, top, right, bottom = x - grow, cy - h / 2 - grow, x + w + grow, cy + h / 2 + grow
            radius = (h / 2) + grow
            draw.rounded_rectangle((left, top, right, bottom), radius=radius, outline=(99, 102, 241, int(70 * fade)),
                                   width=9)
            draw.rounded_rectangle((left, top, right, bottom), radius=radius, fill=(99, 102, 241, int(255 * fade)),
                                   outline=(165, 180, 252, int(255 * fade)), width=2)
            draw.text((x + w / 2, cy - 1), label, font=OUTRO_CHIP_FONT, fill=(255, 255, 255, int(255 * fade)), anchor="mm")
        else:
            draw.rounded_rectangle((x, cy - h / 2, x + w, cy + h / 2), radius=h / 2, fill=(255, 255, 255, int(12 * fade)),
                                   outline=(255, 255, 255, int(26 * fade)), width=1)
            draw.text((x + w / 2, cy - 1), label, font=OUTRO_CHIP_FONT, fill=(148, 163, 184, int(255 * fade)), anchor="mm")
    return Image.alpha_composite(OUTRO_BG, overlay)


# --------------------------------------------------------------------------- scene rendering

def render_scene_app(scene_index: int, local_t: float | None = None) -> Image.Image:
    scene = TL_SCENES[scene_index]
    scene_id = scene["id"]
    duration = SCENE_DURATIONS[scene_index]
    if local_t is None:
        local_t = duration
    local_t = clamp(local_t, 0.0, duration)
    if scene_id == "outro":
        return render_outro_chips(local_t)

    progress = local_t / duration if duration > 0 else 0.0
    zoom, fx, fy = camera_at(scene_id, progress)
    crop_w = W / zoom
    crop_h = APP_HEIGHT / zoom
    x0 = clamp(fx - crop_w / 2, 0.0, W - crop_w)
    y0 = clamp(fy - crop_h / 2, 0.0, APP_HEIGHT - crop_h)
    shot = SHOTS[scene_index]
    if abs(zoom - 1.0) < 1e-4 and x0 < 0.01 and y0 < 0.01:
        app = shot.copy()
    else:
        app = shot.resize((W, APP_HEIGHT), Image.Resampling.BICUBIC, box=(x0, y0, x0 + crop_w, y0 + crop_h))

    active = []
    for hx, hy, hw, hh, color_name, start, end in HL_WINDOWS[scene_index]:
        if start <= local_t <= end:
            alpha = min(smooth((local_t - start) / 0.20), smooth((end - local_t) / 0.20)) if (end - local_t) < 0.20 else smooth((local_t - start) / 0.20)
            alpha = clamp(alpha)
            if alpha > 0.004:
                active.append((hx, hy, hw, hh, color_name, alpha))
    if active:
        overlay = Image.new("RGBA", (W, APP_HEIGHT), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        for hx, hy, hw, hh, color_name, alpha in active:
            draw_highlight(draw, (hx - x0) * zoom, (hy - y0) * zoom, hw * zoom, hh * zoom, color_name, alpha, zoom, local_t)
        app = Image.alpha_composite(app, overlay)

    if scene_id == "intro":
        app = render_intro_overlay(app, local_t)
    return app


@lru_cache(maxsize=1)
def _black() -> Image.Image:
    return Image.new("RGB", (W, H), (4, 8, 18))


def compose_frame(frame: int) -> Image.Image:
    scene_index, start_frame = scene_for_frame(frame)
    local_t = (frame - start_frame) / FPS
    duration = SCENE_DURATIONS[scene_index]
    app = render_scene_app(scene_index, local_t)

    if local_t < FADE and scene_index > 0:
        previous_app = render_scene_app(scene_index - 1, SCENE_DURATIONS[scene_index - 1])
        app = Image.blend(previous_app, app, smooth(local_t / FADE))

    canvas = Image.new("RGB", (W, H), (8, 13, 25))
    canvas.paste(app.convert("RGB"), (0, 0))
    dock = compose_dock(scene_index, local_t, (frame + 1) / TOTAL_FRAMES)
    canvas.paste(dock.convert("RGB"), (0, APP_HEIGHT))

    # Gentle fade from black at the start and to black at the end.
    tail = TOTAL_FRAMES - 1 - frame
    if frame < 12:
        canvas = Image.blend(_black(), canvas, smooth((frame + 0.5) / 12.0))
    elif tail < 18:
        canvas = Image.blend(_black(), canvas, smooth((tail + 0.5) / 18.0))
    return canvas


# --------------------------------------------------------------------------- main

def write_stills(times: list[float], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for value in times:
        frame = min(TOTAL_FRAMES - 1, max(0, int(round(value * FPS))))
        image = compose_frame(frame)
        path = out_dir / f"still_{value:06.2f}.png"
        image.save(path)
        scene_index, _ = scene_for_frame(frame)
        print(f"still {value:6.2f}s frame {frame:4d} scene {TL_SCENES[scene_index]['id']:9s} -> {path}")


def render_video(output: Path, limit_frames: int | None = None) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    total = TOTAL_FRAMES if limit_frames is None else min(TOTAL_FRAMES, limit_frames)
    command = [
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(AUDIO_DIR / "narration.wav"),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart", "-shortest", str(output),
    ]
    started = time.time()
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert process.stdin is not None
    last_report = 0.0
    for frame in range(total):
        image = compose_frame(frame)
        process.stdin.write(image.tobytes())
        now = time.time()
        if now - last_report >= 10.0 or frame == total - 1:
            elapsed = now - started
            fps = (frame + 1) / max(0.01, elapsed)
            print(f"frame {frame + 1}/{total}  elapsed {elapsed:5.1f}s  speed {fps:4.1f} fps", flush=True)
            last_report = now
    process.stdin.close()
    stderr = process.stderr.read().decode("utf-8", "replace") if process.stderr else ""
    code = process.wait()
    if code != 0:
        raise SystemExit(f"ffmpeg failed ({code}):\n{stderr}")
    if stderr.strip():
        print(stderr.strip())
    print(f"Wrote {output} in {time.time() - started:.1f}s", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stills", help="Comma-separated times in seconds to render as PNG stills.")
    parser.add_argument("--stills-dir", default=str(HERE / "preview"))
    parser.add_argument("--out", default=str(ROOT / "tutorial" / "PyMorph-Studio-Tutorial.mp4"))
    parser.add_argument("--limit", type=int, default=None, help="Render only this many frames (for a quick test).")
    args = parser.parse_args()
    build_outro()
    if args.stills:
        write_stills([float(part) for part in args.stills.split(",") if part.strip()], Path(args.stills_dir))
        return
    print(f"Rendering {TOTAL_FRAMES if args.limit is None else min(TOTAL_FRAMES, args.limit)} frames at {FPS} fps "
          f"({TOTAL_DURATION:.2f}s) with {TL_SCENES.__len__()} scenes.", flush=True)
    render_video(Path(args.out), args.limit)


if __name__ == "__main__":
    main()
