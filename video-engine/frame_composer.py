#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║  PER-FRAME COMPOSER — stateless, worker-safe                        ║
║  Draws: dark gradient bg + character sprite + big keyword text      ║
║  Called once per frame by render.py (multiprocessing-safe)          ║
╚══════════════════════════════════════════════════════════════════════╝
"""
from __future__ import annotations
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np

# import character sprites
import character as CH

DESIGN_W, DESIGN_H = 1080.0, 1920.0
W = H = 0
SS = 1
DW = DH = 0
SC = 1.0
OX = OY = 0.0

_char_cache: dict = {}

def set_size(w: int, h: int, ss: int = 1):
    global W, H, SS, DW, DH, SC, OX, OY
    W, H, SS = int(w), int(h), max(1, int(ss))
    DW, DH = W * SS, H * SS
    SC = min(DW / DESIGN_W, DH / DESIGN_H)
    OX = (DW - DESIGN_W * SC) / 2.0
    OY = (DH - DESIGN_H * SC) / 2.0
    _char_cache.clear()

def S(v):  return v * SC
def X(x):  return OX + x * SC
def Y(y):  return OY + y * SC
def LW(v): return max(1, int(round(v * SC)))

def clamp(v, lo, hi): return lo if v < lo else hi if v > hi else v
def ease_out_cubic(t):  t = clamp(t, 0, 1); return 1 - (1 - t) ** 3

THEMES = {
    "box-world":   {"bg_top": (10, 12, 24), "bg_bot": (6, 7, 16), "grid": (66, 90, 160),
                    "accent": (70, 205, 255), "text": (242, 246, 255)},
    "box-world neon": {"bg_top": (18, 7, 30), "bg_bot": (8, 3, 15), "grid": (140, 70, 220),
                       "accent": (255, 75, 210), "text": (255, 250, 255)},
    "sunset pop":  {"bg_top": (32, 13, 9), "bg_bot": (13, 6, 11), "grid": (190, 90, 60),
                    "accent": (255, 145, 75), "text": (255, 245, 237)},
    "midnight ink": {"bg_top": (7, 9, 15), "bg_bot": (3, 4, 10), "grid": (80, 100, 150),
                     "accent": (165, 185, 255), "text": (240, 244, 252)},
}

def _get_theme(name):
    return THEMES.get(name, THEMES["box-world"])

def _get_char(pose, look, step, size):
    key = (pose, look, round(step, 2), size)
    if key in _char_cache:
        return _char_cache[key]
    from character import poses, character as CH_char
    all_p = poses(size)
    if pose == "walk" and isinstance(all_p.get("walk"), list):
        spr = all_p["walk"][int(abs(step * 10)) % 4]
    else:
        spr = all_p.get(pose, all_p["stand"])
    if len(_char_cache) > 16:
        _char_cache.clear()
    _char_cache[key] = spr
    return spr

def _draw_bg(img, theme, t, energy=0.5):
    d = ImageDraw.Draw(img, "RGBA")
    # vertical gradient
    arr = np.zeros((DH, DW, 3), np.float32)
    top = np.array(theme["bg_top"], np.float32)[None, None, :]
    bot = np.array(theme["bg_bot"], np.float32)[None, None, :]
    tt = np.linspace(0, 1, DH, dtype=np.float32)[:, None, None]
    arr[:] = top * (1 - tt) + bot * tt
    # glow blob
    yy, xx = np.mgrid[0:DH, 0:DW].astype(np.float32)
    gx, gy = xx / DW, yy / DH
    d2 = ((gx - 0.5) / 0.42) ** 2 + ((gy - 0.32) / 0.34) ** 2
    arr += np.exp(-d2 * 2.6)[:, :, None] * np.array(theme["accent"], np.float32)[None, None, :] * 0.14
    base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    img.paste(base, (0, 0))
    # grid
    spacing = max(2, int(S(120)))
    off_y = int((t * S(30)) % spacing)
    gc = (*theme["grid"], 40)
    for x in range(0, DW + spacing, spacing):
        d.line((x, 0, x, DH), fill=gc, width=LW(1))
    for y in range(-spacing + off_y, DH + spacing, spacing):
        d.line((0, y, DW, y), fill=gc, width=LW(1))
    return img

def compose_frame(scene, theme_name, t_global, total_frames, words=None, word_idx=None):
    """
    Single frame composition.
    scene: Scene dataclass from scenes.py
    Returns RGB image of size (DW, DH).
    """
    theme = _get_theme(theme_name)
    img = Image.new("RGB", (DW, DH), (0, 0, 0))
    _draw_bg(img, theme, t_global, energy=0.5)
    d = ImageDraw.Draw(img, "RGBA")

    # character sprite
    spr = _get_char(scene.pose, scene.look, scene.step, int(420 * SC))
    # scale sprite to fit height ~45% of screen
    scale = (H * 0.42) / max(1, spr.height)
    tw_, th_ = max(1, int(spr.width * scale)), max(1, int(spr.height * scale))
    spr2 = spr.resize((tw_, th_), Image.LANCZOS) if scale != 1.0 else spr
    # walk bobbing
    bob = math.sin(t_global * 6.0) * S(6) if scene.pose == "walk" else 0.0
    cx = DW / 2
    cy = DH * 0.62 + bob
    # shadow
    sh = Image.new("RGBA", spr2.size, (0, 0, 0, 0))
    sh.paste(Image.new("RGBA", spr2.size, (5, 8, 16, 140)), (0, 0), spr2.getchannel("A"))
    sh = sh.filter(__import__("PIL.ImageFilter", fromlist=["GaussianBlur"]).GaussianBlur(radius=max(2, spr2.width // 30)))
    img.paste(sh, (int(cx - tw_ / 2) + LW(6), int(cy - th_ / 2) + LW(12)), sh)
    img.paste(spr2, (int(cx - tw_ / 2), int(cy - th_ / 2)), spr2)

    # big keyword text
    big = scene.big_text
    if big:
        # fit size
        fsize = 120
        f = ImageFont.truetype(str(Path(__file__).resolve().parent / "assets" / "fonts" / "Inter_24pt-Black.ttf"), max(20, int(fsize * SC)))
        # simple shrink to fit
        from PIL import ImageFont as IFont
        for sz in range(140, 30, -6):
            f = IFont.truetype(str(Path(__file__).resolve().parent / "assets" / "fonts" / "Inter_24pt-Black.ttf"), max(20, int(sz * SC)))
            try:
                w = f.getlength(big)
            except Exception:
                w = len(big) * sz * SC * 0.6
            if w <= DW * 0.88:
                break
        accent = theme["accent"]
        x = DW / 2
        y = Y(1180)
        # stroke shadow
        d.text((x + LW(4), y + LW(5)), big, font=f, fill=(0, 0, 0, 180), anchor="mm", stroke_width=LW(10), stroke_fill=(0, 0, 0, 0))
        d.text((x, y), big, font=f, fill=(*accent, 255), anchor="mm", stroke_width=LW(6), stroke_fill=(12, 16, 34, 255))

    # small caption at bottom (current word)
    if words and word_idx is not None and 0 <= word_idx < len(words):
        w = words[word_idx]
        f = IFont.truetype(str(Path(__file__).resolve().parent / "assets" / "fonts" / "Inter_24pt-Bold.ttf"), max(24, int(34 * SC)))
        d.text((DW / 2, Y(1700)), w["word"], font=f, fill=(*theme["text"], 255), anchor="mm", stroke_width=LW(2), stroke_fill=(0, 0, 0, 200))

    return img

if __name__ == "__main__":
    from scenes import Scene
    set_size(540, 960, ss=1)
    s = Scene(0, "You are walking on the road", 0.0, 3.0, "walk", "center", 0.0, "ROAD")
    img = compose_frame(s, "box-world", 0.5, 100)
    print("Frame:", img.size)
    img.save("/tmp/test_frame.png")
    print("Saved /tmp/test_frame.png")