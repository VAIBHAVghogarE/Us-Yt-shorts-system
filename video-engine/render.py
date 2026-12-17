#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║  THE MAYBE LOOP — 2D FLAT VECTOR MOTION GRAPHICS ENGINE v4.0        ║
║  1080x1920 vertical Shorts • ~55s • CPU-only • Zero external deps   ║
╚══════════════════════════════════════════════════════════════════════╝
"""
from __future__ import annotations
import argparse, asyncio, hashlib, json, math, os, random, re, shutil, subprocess, sys, tempfile, time, wave
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from typing import Any
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops, ImageEnhance
try:
    import edge_tts
except Exception:
    edge_tts = None

# ─────────────────────────── PATHS / CONFIG ───────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent
ASSETS       = PROJECT_ROOT / "assets"
LOCAL_FONTS  = ASSETS / "fonts"
MUSIC_DIR    = ASSETS / "music"
CACHE_DIR    = PROJECT_ROOT / ".cache"
ICON_CACHE   = CACHE_DIR / "icons"
ICON_CACHE.mkdir(parents=True, exist_ok=True)

# Target: 1080x1920 vertical Shorts @ 30fps
W   = int(os.getenv("VIDEO_WIDTH",  "1080"))
H   = int(os.getenv("VIDEO_HEIGHT", "1920"))
FPS = int(os.getenv("VIDEO_FPS",    "30"))
SS  = int(os.getenv("SUPERSAMPLE",  "2"))
PRESET   = os.getenv("VIDEO_PRESET", "veryfast")
CRF      = os.getenv("VIDEO_CRF",    "20")
GRAIN_ON = os.getenv("VIDEO_GRAIN", "1") == "1"

DW, DH = W * SS, H * SS
SC, OX, OY = float(SS), 0.0, 0.0

def _set_geom(w, h, ss):
    global W, H, SS, DW, DH, SC, OX, OY
    W, H, SS = int(w), int(h), max(1, int(ss))
    DW, DH = W * SS, H * SS
    SC = min(DW / 1080.0, DH / 1920.0)
    OX = (DW - 1080.0 * SC) / 2.0
    OY = (DH - 1920.0 * SC) / 2.0

_set_geom(W, H, SS)

def S(v):  return v * SC
def X(x):  return OX + x * SC
def Y(y):  return OY + y * SC
def LW(v): return max(1, int(round(v * SC)))
def clamp(v, lo, hi): return lo if v < lo else hi if v > hi else v
def mix(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
def shade(c, f): return tuple(int(clamp(v * f, 0, 255)) for v in c)

def ease_out_cubic(t):  t = clamp(t, 0, 1); return 1 - (1 - t) ** 3
def ease_out_back(t):   t = clamp(t, 0, 1); c = 1.70158; return 1 + c * (t - 1) ** 3 + (c - 1) * (t - 1) ** 2
def ease_out_elastic(t): t = clamp(t, 0, 1); return 1 if t == 1 else 2 ** (-10 * t) * math.sin((t * 10 - 0.75) * 2 * math.pi / 0.75) + 1
def ease_in_out_cubic(t): t = clamp(t, 0, 1); return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2

# ─────────────────────────────── FONTS ────────────────────────────────
_FB = ["Inter-Bold.ttf", "Poppins-Bold.ttf", "Montserrat-Bold.ttf", "Roboto-Bold.ttf", "DejaVuSans-Bold.ttf"]
_FR = ["Inter-Regular.ttf", "Poppins-Regular.ttf", "Montserrat-Regular.ttf", "Roboto-Regular.ttf", "DejaVuSans.ttf"]
_SB = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]
_SR = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"]

_FCACHE, _FPATH = {}, {}

def _font_path(bold):
    if bold in _FPATH: return _FPATH[bold]
    found = None
    for n in (_FB if bold else _FR):
        p = LOCAL_FONTS / n
        if p.exists(): found = str(p); break
    if not found:
        for p in (_SB if bold else _SR):
            if os.path.exists(p): found = p; break
    _FPATH[bold] = found
    return found

def font(size_design, bold=True):
    px = max(8, int(round(size_design * SC)))
    key = (px, bold)
    if key in _FCACHE: return _FCACHE[key]
    f, p = None, _font_path(bold)
    if p:
        try: f = ImageFont.truetype(p, px)
        except Exception: f = None
    if f is None:
        try: f = ImageFont.load_default(size=px)
        except TypeError: f = ImageFont.load_default()
    _FCACHE[key] = f
    return f

def tw(d, s, f):
    try: return float(d.textlength(s, font=f))
    except Exception: return float(len(s) * 8 * SC)

def text_at(d, x, y, s, f, fill, align="mm", stroke=0, stroke_fill=(0, 0, 0)):
    if isinstance(f, ImageFont.FreeTypeFont):
        d.text((x, y), s, font=f, fill=fill, anchor=align, stroke_width=int(stroke), stroke_fill=stroke_fill)
        return
    bb = d.textbbox((0, 0), s, font=f)
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    dx = {"l": 0, "m": -w / 2, "r": -w}[align[0]]
    dy = {"a": 0, "m": -h / 2, "d": -h, "s": -h / 2}[align[1]]
    d.text((x + dx - bb[0], y + dy - bb[1]), s, font=f, fill=fill)

# ─────────────────────────────── THEMES ───────────────────────────────
# Three visual styles: box-world, box-world neon, box-world chapters
THEMES = {
    "box-world": {
        "name": "box-world",
        "bg": (8, 10, 18),
        "grid": (30, 35, 55),
        "accent": (80, 200, 255),
        "accent2": (150, 90, 255),
        "text": (240, 244, 252),
        "text_dim": (152, 158, 180),
        "card": (16, 20, 34),
        "card_border": (40, 50, 80),
        "hero_glow": (80, 200, 255, 60),
        "stat_bg": (10, 13, 24, 235),
        "stat_border": (80, 200, 255, 255),
    },
    "box-world neon": {
        "name": "box-world neon",
        "bg": (4, 4, 12),
        "grid": (60, 30, 100),
        "accent": (255, 60, 200),
        "accent2": (0, 255, 200),
        "text": (255, 255, 255),
        "text_dim": (200, 180, 255),
        "card": (20, 10, 40),
        "card_border": (120, 50, 180),
        "hero_glow": (255, 60, 200, 80),
        "stat_bg": (15, 5, 30, 240),
        "stat_border": (255, 60, 200, 255),
    },
    "box-world chapters": {
        "name": "box-world chapters",
        "bg": (10, 12, 22),
        "grid": (35, 40, 65),
        "accent": (100, 220, 150),
        "accent2": (255, 180, 60),
        "text": (245, 250, 255),
        "text_dim": (160, 170, 190),
        "card": (18, 22, 38),
        "card_border": (50, 70, 100),
        "hero_glow": (100, 220, 150, 60),
        "stat_bg": (12, 16, 28, 235),
        "stat_border": (100, 220, 150, 255),
    },
}

STYLE_MAP = {
    "neon": "box-world neon", "dark": "box-world", "clean": "box-world",
    "minimal": "box-world", "purple": "box-world", "bold": "box-world neon",
    "warm": "box-world", "green": "box-world chapters", "tech": "box-world neon",
    "chapters": "box-world chapters", "progress": "box-world chapters",
}

def pick_theme(job, rng):
    name = str(job.get("theme") or "").strip().lower()
    if not name:
        name = STYLE_MAP.get(str(job.get("style") or "").strip().lower(), "")
    for key in THEMES:
        if key == name: return THEMES[key]
    if not name:
        st = str(job.get("style") or "").strip().lower()
        if st: return THEMES[list(THEMES.keys())[sum(ord(c) for c in st) % len(THEMES)]]
    return rng.choice(list(THEMES.values()))

# ─────────────────────── ICONIFY / GEOMETRIC ICONS ────────────────────
# Core icon set with programmatic drawing functions (100x100 design space)
# These work offline — no network required

ICON_DRAWERS = {}

def icon_drawer(name):
    def deco(fn):
        ICON_DRAWERS[name] = fn
        return fn
    return deco

class IconCanvas:
    def __init__(self, size, theme):
        self.im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)
        self.s = size / 100.0
        self.accent = theme["accent"]
        self.accent2 = theme["accent2"]
        self.text = theme["text"]
        self.text_dim = theme.get("text_dim", (152, 158, 180))
        self.card = theme["card"]
        self.card_border = theme["card_border"]

    def _q(self, b):
        return tuple(v * self.s for v in b)

    def rr(self, b, r=6, fill=None, outline=None, w=3):
        self.d.rounded_rectangle(self._q(b), radius=r * self.s, fill=fill, outline=outline, width=max(1, round(w * self.s)) if outline else 0)

    def el(self, b, fill=None, outline=None, w=3):
        self.d.ellipse(self._q(b), fill=fill, outline=outline, width=max(1, round(w * self.s)) if outline else 0)

    def poly(self, pts, fill=None, outline=None, w=3):
        p = [(x * self.s, y * self.s) for x, y in pts]
        self.d.polygon(p, fill=fill)
        if outline: self.d.line(p + [p[0]], fill=outline, width=max(1, round(w * self.s)), joint="curve")

    def ln(self, pts, fill=None, w=3):
        self.d.line([(x * self.s, y * self.s) for x, y in pts], fill=fill, width=max(1, round(w * self.s)), joint="curve")

    def arc(self, b, a0, a1, fill=None, w=4):
        self.d.arc(self._q(b), a0, a1, fill=fill, width=max(1, round(w * self.s)))

# ── Geometric icon library (flat vector style) ──

@icon_drawer("brain")
def ic_brain(g):
    g.el((16, 20, 54, 72), g.accent, g.card_border, 3)
    g.el((46, 20, 84, 72), g.accent2, g.card_border, 3)
    g.rr((44, 64, 56, 84), 4, g.accent)
    g.arc((24, 28, 48, 52), 40, 260, g.accent2, 3)
    g.arc((52, 30, 76, 54), 120, 340, g.accent, 3)
    g.ln([(50, 24), (50, 70)], g.accent, 3)

@icon_drawer("bulb")
def ic_bulb(g):
    g.el((26, 8, 74, 56), g.accent, g.card_border, 3)
    g.rr((40, 52, 60, 68), 3, g.card_border)
    g.rr((42, 68, 58, 78), 2, g.accent2)
    g.ln([(44, 30), (50, 42), (56, 30)], g.accent2, 3)
    for a in (-40, 0, 40):
        r = math.radians(a - 90)
        g.ln([(50 + 34 * math.cos(r), 32 + 34 * math.sin(r)), (50 + 44 * math.cos(r), 32 + 44 * math.sin(r))], g.accent, 4)

@icon_drawer("phone")
def ic_phone(g):
    g.rr((30, 4, 70, 96), 11, g.card)
    g.rr((34, 12, 66, 84), 5, g.accent)
    g.rr((44, 7, 56, 10), 2, g.accent2)
    g.rr((44, 88, 56, 91), 2, g.accent2)
    for i in range(3):
        g.rr((38 + i * 10, 20, 44 + i * 10, 26), 2, g.accent)
    g.rr((38, 34, 62, 52), 3, g.text)

@icon_drawer("laptop")
def ic_laptop(g):
    g.rr((18, 18, 82, 62), 4, g.card)
    g.rr((22, 22, 78, 58), 2, g.accent)
    g.poly([(10, 64), (90, 64), (96, 76), (4, 76)], g.card_border)
    g.rr((42, 66, 58, 70), 2, g.accent2)

@icon_drawer("cloud")
def ic_cloud(g):
    g.el((18, 42, 56, 78), g.card, g.card_border, 3)
    g.el((42, 26, 84, 70), g.card, g.card_border, 3)
    g.rr((20, 56, 82, 78), 12, g.card)
    g.ln([(22, 78), (80, 78)], g.card_border, 3)

@icon_drawer("wifi")
def ic_wifi(g):
    for i, r in enumerate((46, 32, 18)):
        g.arc((50 - r, 74 - r, 50 + r, 74 + r), 205, 335, g.accent if i < 2 else g.accent2, 7)
    g.el((44, 68, 56, 80), g.card_border)

@icon_drawer("chip")
def ic_chip(g):
    for i in range(4):
        y = 32 + i * 11
        g.ln([(14, y), (28, y)], g.card_border, 4)
        g.ln([(72, y), (86, y)], g.card_border, 4)
        x = 32 + i * 11
        g.ln([(x, 14), (x, 28)], g.card_border, 4)
        g.ln([(x, 72), (x, 86)], g.card_border, 4)
    g.rr((26, 26, 74, 74), 6, g.card)
    g.rr((36, 36, 64, 64), 3, g.accent)
    g.ln([(42, 44), (58, 44)], g.text, 2)
    g.ln([(42, 52), (52, 52)], g.text, 2)

@icon_drawer("gear")
def ic_gear(g):
    for a in range(0, 360, 45):
        r = math.radians(a)
        g.el((50 + 34 * math.cos(r) - 8, 50 + 34 * math.sin(r) - 8, 50 + 34 * math.cos(r) + 8, 50 + 34 * math.sin(r) + 8), g.card_border, g.accent, 2)
    g.el((20, 20, 80, 80), g.card_border, g.accent, 3)
    g.el((38, 38, 62, 62), g.card, g.accent, 3)

@icon_drawer("heart")
def ic_heart(g):
    g.el((16, 22, 52, 58), g.accent)
    g.el((48, 22, 84, 58), g.accent)
    g.poly([(18, 44), (82, 44), (50, 88)], g.accent)
    g.el((26, 30, 38, 42), g.accent2)

@icon_drawer("clock")
def ic_clock(g):
    g.el((12, 12, 88, 88), g.card, g.card_border, 5)
    g.el((46, 46, 54, 54), g.accent)
    g.ln([(50, 50), (50, 26)], g.text, 4)
    g.ln([(50, 50), (68, 58)], g.text, 4)
    for a in range(0, 360, 90):
        r = math.radians(a)
        g.ln([(50 + 32 * math.cos(r), 50 + 32 * math.sin(r)), (50 + 38 * math.cos(r), 50 + 38 * math.sin(r))], g.text_dim, 3)

@icon_drawer("money")
def ic_money(g):
    g.rr((8, 28, 92, 72), 6, g.accent)
    g.el((36, 38, 64, 62), (150, 235, 190), g.card_border, 2)
    g.ln([(50, 40), (50, 60)], (20, 90, 60), 4)
    g.arc((40, 42, 60, 52), 150, 360, (20, 90, 60), 3)

@icon_drawer("rocket")
def ic_rocket(g):
    g.poly([(50, 4), (66, 36), (66, 70), (34, 70), (34, 36)], g.card)
    g.poly([(34, 52), (18, 78), (34, 70)], g.accent)
    g.poly([(66, 52), (82, 78), (66, 70)], g.accent2)
    g.el((42, 32, 58, 48), g.accent, g.card_border, 3)
    g.poly([(42, 70), (50, 94), (58, 70)], g.accent2, g.accent, 2)

@icon_drawer("eye")
def ic_eye(g):
    g.el((8, 30, 92, 70), g.card, g.card_border, 4)
    g.el((36, 34, 64, 66), g.accent, g.card_border, 2)
    g.el((44, 42, 56, 58), g.text)
    g.el((46, 44, 52, 50), g.text_dim)
    g.arc((8, 20, 92, 62), 200, 340, g.card_border, 4)

@icon_drawer("key")
def ic_key(g):
    g.el((18, 26, 54, 62), g.accent2, g.card_border, 4)
    g.el((30, 38, 42, 50), None, g.card_border, 4)
    g.rr((50, 38, 88, 50), 2, g.accent2)
    g.rr((74, 50, 80, 62), 1, g.accent2)
    g.rr((62, 50, 68, 58), 1, g.accent2)

@icon_drawer("lock")
def ic_lock(g):
    g.arc((28, 12, 72, 60), 180, 360, g.card_border, 9)
    g.rr((22, 44, 78, 88), 8, g.accent2)
    g.el((44, 56, 56, 68), g.text)
    g.rr((47, 64, 53, 78), 1, g.text)

@icon_drawer("book")
def ic_book(g):
    g.rr((14, 18, 86, 84), 4, g.accent)
    g.rr((22, 24, 80, 78), 2, g.card)
    g.ln([(22, 24), (22, 78)], g.card_border, 3)
    for y in (36, 46, 56, 66):
        g.ln([(30, y), (72, y)], g.text_dim, 3)

@icon_drawer("magnet")
def ic_magnet(g):
    g.arc((20, 16, 80, 76), 180, 360, g.accent, 16)
    g.rr((20, 46, 36, 80), 2, g.accent)
    g.rr((64, 46, 80, 80), 2, g.accent2)
    g.rr((20, 72, 36, 84), 2, g.card_border)
    g.rr((64, 72, 80, 84), 2, g.card_border)

@icon_drawer("battery")
def ic_battery(g):
    g.rr((10, 32, 80, 68), 6, g.card, g.card_border, 3)
    g.rr((80, 42, 90, 58), 2, g.card_border)
    g.rr((15, 37, 58, 63), 3, g.accent)
    g.ln([(64, 44), (70, 50), (64, 56)], g.text, 3)

@icon_drawer("camera")
def ic_camera(g):
    g.rr((52, 20, 74, 32), 3, g.card_border)
    g.rr((12, 30, 88, 80), 8, g.card)
    g.el((32, 40, 68, 76), g.accent, g.card_border, 4)
    g.el((42, 50, 58, 66), g.card)
    g.el((46, 54, 52, 60), g.text_dim)
    g.el((18, 36, 26, 44), g.accent2)

@icon_drawer("headphones")
def ic_headphones(g):
    g.arc((16, 14, 84, 80), 180, 360, g.card_border, 9)
    g.rr((10, 46, 30, 80), 8, g.accent)
    g.rr((70, 46, 90, 80), 8, g.accent)
    g.rr((15, 52, 25, 74), 4, g.text)

@icon_drawer("robot")
def ic_robot(g):
    g.ln([(50, 8), (50, 20)], g.card_border, 4)
    g.el((44, 4, 56, 16), g.accent, g.card_border, 2)
    g.rr((22, 20, 78, 64), 10, g.card_border)
    g.el((32, 32, 46, 46), g.accent, g.card_border, 2)
    g.el((54, 32, 68, 46), g.accent2, g.card_border, 2)
    g.rr((36, 52, 64, 58), 2, g.card)
    g.rr((30, 68, 70, 90), 6, g.card_border)
    g.ln([(22, 74), (12, 84)], g.card_border, 5)
    g.ln([(78, 74), (88, 84)], g.card_border, 5)

@icon_drawer("car")
def ic_car(g):
    g.rr((24, 26, 76, 52), 9, g.accent)
    g.rr((8, 44, 92, 70), 11, g.accent)
    g.rr((30, 32, 48, 46), 3, g.accent)
    g.rr((52, 32, 70, 46), 3, g.accent)
    g.el((18, 60, 38, 80), g.text)
    g.el((62, 60, 82, 80), g.text)
    g.el((24, 66, 32, 74), g.card_border)
    g.el((68, 66, 76, 74), g.card_border)
    g.el((84, 50, 92, 58), g.accent2)

@icon_drawer("plane")
def ic_plane(g):
    g.poly([(50, 4), (57, 28), (92, 58), (92, 68), (57, 56), (57, 78), (68, 90), (50, 85), (32, 90), (43, 78), (43, 56), (8, 68), (8, 58), (43, 28)], g.card)
    g.ln([(50, 16), (50, 78)], g.text_dim, 2)
    g.el((46, 20, 54, 28), g.accent)

@icon_drawer("mouse")
def ic_mouse(g):
    g.rr((30, 16, 70, 88), 19, g.card)
    g.ln([(50, 18), (50, 44)], g.text_dim, 3)
    g.rr((46, 26, 54, 40), 3, g.accent)
    g.arc((30, 16, 70, 60), 180, 360, g.text_dim, 2)

@icon_drawer("microwave")
def ic_microwave(g):
    g.rr((8, 28, 92, 74), 6, g.card_border)
    g.rr((14, 34, 64, 68), 3, g.card, g.text_dim, 2)
    g.rr((18, 38, 60, 64), 2, (60, 80, 100))
    g.rr((68, 34, 86, 68), 3, g.card_border)
    g.el((72, 38, 80, 46), g.accent)
    g.ln([(70, 54), (84, 54)], g.text, 2)
    g.ln([(70, 60), (84, 60)], g.text, 2)

@icon_drawer("fridge")
def ic_fridge(g):
    g.rr((28, 6, 72, 94), 8, g.card)
    g.ln([(28, 38), (72, 38)], g.card_border, 3)
    g.rr((61, 15, 66, 31), 2, g.accent)
    g.rr((61, 44, 66, 62), 2, g.accent)
    g.rr((33, 12, 41, 32), 3, g.text)
    g.ln([(32, 88), (68, 88)], g.text_dim, 2)

@icon_drawer("washer")
def ic_washer(g):
    g.rr((18, 10, 82, 92), 8, g.card)
    g.el((28, 34, 72, 78), g.accent, g.card_border, 5)
    g.el((36, 42, 64, 70), (190, 225, 245))
    g.ln([(22, 22), (78, 22)], g.text_dim, 3)
    g.el((66, 14, 74, 22), g.accent2)

@icon_drawer("fan")
def ic_fan(g):
    g.el((16, 12, 84, 80), None, g.text_dim, 3)
    g.el((26, 22, 74, 70), None, g.text_dim, 2)
    for a in (0, 120, 240):
        r = math.radians(a)
        cx, cy = 50, 46
        pts = [(cx, cy), (cx + 26 * math.cos(r) - 8 * math.sin(r), cy + 26 * math.sin(r) + 8 * math.cos(r)), (cx + 22 * math.cos(r) + 10 * math.sin(r), cy + 22 * math.sin(r) - 10 * math.cos(r))]
        g.poly(pts, g.accent, g.card_border, 2)
    g.el((44, 40, 56, 52), g.card_border, g.card_border, 2)
    g.rr((46, 78, 54, 90), 2, g.card_border)
    g.rr((32, 88, 68, 94), 3, g.card_border)

@icon_drawer("barcode")
def ic_barcode(g):
    g.rr((10, 22, 90, 78), 4, g.card)
    x = 16
    for i, w in enumerate([3, 1, 2, 4, 1, 3, 2, 1, 4, 2, 1, 3, 2, 2, 1, 4]):
        if i % 2 == 0: g.d.rectangle(g._q((x, 28, x + w, 66)), fill=g.text)
        x += w + 1.4
    g.ln([(16, 72), (84, 72)], g.text_dim, 2)

@icon_drawer("usb")
def ic_usb(g):
    g.rr((40, 8, 60, 26), 2, g.card_border)
    g.rr((44, 12, 56, 20), 2, (40, 44, 60))
    g.rr((36, 26, 64, 62), 4, g.card)
    g.ln([(50, 62), (50, 88)], g.text, 5)
    g.el((44, 84, 56, 96), g.accent, g.card_border, 2)

@icon_drawer("plug")
def ic_plug(g):
    g.ln([(38, 8), (38, 30)], g.card_border, 6)
    g.ln([(62, 8), (62, 30)], g.card_border, 6)
    g.rr((28, 28, 72, 58), 8, g.card)
    g.rr((36, 58, 64, 70), 3, g.text)
    g.ln([(50, 70), (50, 84), (66, 92)], g.text, 5)

@icon_drawer("tooth")
def ic_tooth(g):
    g.rr((24, 14, 76, 58), 18, g.card)
    g.poly([(28, 50), (38, 90), (48, 56)], g.card)
    g.poly([(52, 56), (62, 90), (72, 50)], g.card)
    g.el((32, 22, 44, 36), g.text_dim)

@icon_drawer("pill")
def ic_pill(g):
    g.rr((16, 38, 84, 64), 13, g.card)
    g.rr((16, 38, 50, 64), 13, g.accent)
    g.ln([(50, 38), (50, 64)], g.text, 3)
    g.el((24, 44, 34, 52), g.accent2)

@icon_drawer("bottle")
def ic_bottle(g):
    g.rr((40, 6, 60, 20), 3, g.accent)
    g.rr((30, 20, 70, 92), 12, g.accent)
    g.rr((32, 44, 68, 66), 3, g.text)
    g.rr((35, 26, 42, 42), 3, g.accent2)

@icon_drawer("mug")
def ic_mug(g):
    g.rr((24, 32, 68, 84), 6, g.card)
    g.arc((68, 42, 92, 72), -90, 90, g.text, 4)
    g.ln([(32, 48), (62, 48)], g.text, 2)

@icon_drawer("hand")
def ic_hand(g):
    g.el((50 - 16, 78 - 16, 50 + 16, 78 + 16), g.card)
    for dx in (-18, -6, 6, 18):
        g.rr((50 + dx - 4, 22, 50 + dx + 4, 68), 3, g.card)
    g.rr((24, 60, 36, 82), 4, g.card)
    g.el((50 - 8, 78 - 8, 50 + 8, 78 + 8), g.accent)

@icon_drawer("milk")
def ic_milk(g):
    g.rr((30, 18, 70, 88), 6, g.card)
    g.rr((36, 8, 64, 20), 3, g.card)
    g.ln([(30, 38), (70, 38)], g.text, 3)
    g.rr((40, 48, 60, 78), 3, g.accent)
    g.ln([(36, 88), (64, 88)], g.text_dim, 2)
    g.rr((34, 22, 44, 32), 2, g.text_dim)

# ── Icon fetching via Iconify API (with local fallback) ──

ICONIFY_SETS = ["mdi", "lucide", "tabler", "ph", "heroicons", "material-symbols", "carbon", "fluent", "ic", "bx"]

async def fetch_iconify_svg(icon_name: str, theme: dict) -> Image.Image | None:
    """Fetch SVG from Iconify API and render to PNG. Returns None on failure."""
    import urllib.request, urllib.error
    try:
        # Iconify API format: https://api.iconify.design/{icon}.svg
        # We search across popular sets
        for icon_set in ICONIFY_SETS:
            test_name = f"{icon_set}:{icon_name}"
            url = f"https://api.iconify.design/{test_name}.svg"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "MaybeLoop/1.0"})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    svg_data = resp.read().decode("utf-8")
                    # Render SVG via our existing svg2png or direct PIL if simple
                    # For now, skip and use local drawer
                    break
            except Exception:
                continue
    except Exception:
        pass
    return None

def get_icon_image(key: str, px: int, theme: dict) -> Image.Image | None:
    """Get icon image: try local drawer first, return None if not found."""
    fn = ICON_DRAWERS.get(key)
    if fn:
        g = IconCanvas(px, theme)
        fn(g)
        return g.im
    return None

# ─────────────────────────── SCENE / MICRO-SCENE LOGIC ───────────────────────────

def split_into_micro_scenes(full_text: str, target_count: int = 17) -> list[str]:
    """Split narration into 15-20 micro-scenes using sentence boundaries."""
    # Clean and split by sentences
    sentences = re.split(r'(?<=[.!?])\s+', full_text.strip())
    sentences = [s.strip() for s in sentences if s.strip()]
    
    if len(sentences) <= target_count:
        return sentences
    
    # Merge short sentences to hit target count
    merged = []
    buf = ""
    for s in sentences:
        buf += (" " if buf else "") + s
        if len(buf.split()) >= 8 or s.endswith((".", "!", "?")):
            merged.append(buf)
            buf = ""
    if buf:
        merged.append(buf)
    
    # If still too many, merge adjacent
    while len(merged) > target_count + 2:
        # Find shortest adjacent pair
        best_i, best_len = 0, float('inf')
        for i in range(len(merged) - 1):
            l = len(merged[i]) + len(merged[i + 1])
            if l < best_len:
                best_len, best_i = l, i
        merged[best_i] += " " + merged.pop(best_i + 1)
    
    return merged[:target_count]

# Map micro-scene keywords to icon keys
ICON_KEYWORDS = {
    "brain": ["brain", "mind", "think", "thought", "memory", "psychology", "neuron", "mental", "cognitive", "decision"],
    "bulb": ["idea", "light", "bulb", "insight", "realize", "discover", "invent", "bright", "eureka", "spark"],
    "phone": ["phone", "smartphone", "mobile", "screen", "app", "notification", "call", "text", "scroll"],
    "laptop": ["computer", "laptop", "code", "program", "software", "digital", "online", "internet", "tech", "ai"],
    "cloud": ["cloud", "server", "data", "storage", "upload", "download", "sync", "backup", "stream"],
    "wifi": ["wifi", "wireless", "signal", "connection", "network", "bluetooth", "5g", "internet"],
    "chip": ["chip", "processor", "cpu", "gpu", "silicon", "transistor", "microchip", "hardware", "compute"],
    "gear": ["gear", "mechanism", "machine", "engine", "mechanical", "system", "process", "automation"],
    "heart": ["heart", "love", "feeling", "emotion", "passion", "care", "pulse", "beat", "romantic"],
    "clock": ["time", "clock", "hour", "minute", "second", "timer", "schedule", "deadline", "wait", "delay"],
    "money": ["money", "dollar", "cost", "price", "pay", "buy", "sell", "profit", "income", "salary", "expensive", "cheap", "worth", "value", "cash", "rich", "poor"],
    "rocket": ["rocket", "launch", "space", "rocket", "fast", "speed", "accelerate", "takeoff", "mission", "mars"],
    "eye": ["eye", "see", "look", "watch", "view", "vision", "sight", "glance", "stare", "observe", "notice"],
    "key": ["key", "unlock", "secret", "password", "access", "open", "solution", "answer", "unlock"],
    "lock": ["lock", "secure", "security", "protect", "private", "safe", "encrypt", "blocked", "closed"],
    "book": ["book", "read", "learn", "study", "knowledge", "education", "lesson", "chapter", "page", "library"],
    "magnet": ["magnet", "magnetic", "attract", "pull", "force", "polarity", "stick", "draw"],
    "battery": ["battery", "energy", "power", "charge", "recharge", "drain", "dead", "full", "capacity"],
    "camera": ["camera", "photo", "picture", "image", "video", "record", "capture", "lens", "shot", "film"],
    "headphones": ["headphones", "music", "audio", "sound", "listen", "podcast", "song", "beat", "earbuds"],
    "robot": ["robot", "ai", "artificial", "intelligence", "automation", "bot", "android", "machine learning", "algorithm"],
    "car": ["car", "drive", "vehicle", "traffic", "road", "highway", "commute", "parking", "engine"],
    "plane": ["plane", "fly", "flight", "airport", "travel", "airline", "pilot", "turbulence", "altitude"],
    "microwave": ["microwave", "heat", "warm", "cook", "kitchen", "food", "meal", "reheat", "ding"],
    "fridge": ["fridge", "refrigerator", "cold", "freezer", "ice", "frozen", "cool", "food", "snack"],
    "washer": ["wash", "laundry", "clean", "detergent", "spin", "cycle", "dirty", "clothes", "fabric"],
    "fan": ["fan", "cool", "air", "wind", "breeze", "hot", "summer", "circulate", "blade"],
    "tooth": ["tooth", "teeth", "dental", "brush", "cavity", "dentist", "floss", "smile", "oral"],
    "pill": ["pill", "medicine", "drug", "tablet", "dose", "prescription", "pharmacy", "swallow", "treatment"],
    "bottle": ["bottle", "water", "drink", "hydrate", "plastic", "glass", "liquid", "sip", "thirsty"],
    "mug": ["coffee", "tea", "mug", "caffeine", "morning", "brew", "cup", "hot", "espresso", "latte"],
    "hand": ["hand", "touch", "finger", "grip", "hold", "wave", "point", "palm", "gesture"],
    "milk": ["milk", "dairy", "calcium", "cereal", "glass", "pour", "drink", "white"],
    "plug": ["plug", "outlet", "socket", "charge", "power", "electric", "cord", "cable", "wire"],
    "usb": ["usb", "drive", "flash", "port", "transfer", "file", "data", "stick", "memory"],
    "barcode": ["barcode", "scan", "qr", "code", "product", "price", "checkout", "inventory", "tag"],
}

def pick_icon_for_scene(scene_text: str, used_icons: list[str], cooldown: int = 7) -> str:
    """Pick best icon for scene based on keywords, respecting cooldown."""
    text_lower = scene_text.lower()
    scores = {}
    for icon, keywords in ICON_KEYWORDS.items():
        if icon in used_icons[-cooldown:]:
            continue
        score = sum(text_lower.count(kw) for kw in keywords)
        if score > 0:
            scores[icon] = score
    if scores:
        return max(scores, key=scores.get)
    # Fallback: cycle through core icons
    core = ["brain", "bulb", "phone", "laptop", "cloud", "gear", "rocket", "heart", "clock", "money", "eye", "key", "lock", "book", "magnet", "battery", "camera", "headphones", "robot", "car", "plane"]
    for ic in core:
        if ic not in used_icons[-cooldown:]:
            return ic
    return core[len(used_icons) % len(core)]

# ─────────────────────────── LAYOUT ENGINE ───────────────────────────

LAYOUT_TYPES = ["hero", "split", "stat"]

def pick_layout(scene_text: str, scene_idx: int, total: int) -> str:
    """Auto-pick layout: stat if numbers %, split for comparisons, else hero."""
    text_lower = scene_text.lower()
    # Stat layout for numbers/percentages
    if re.search(r'\d+(?:\.\d+)?%|\$\d+|\d+[km]?\b', text_lower) and ("percent" in text_lower or "%" in scene_text or "$" in scene_text or "million" in text_lower or "billion" in text_lower or "thousand" in text_lower):
        return "stat"
    # Split layout for comparisons
    if any(w in text_lower for w in ["vs", "versus", "compare", "difference", "left", "right", "myth", "fact", "before", "after", "then", "now", "old", "new", "wrong", "right", "truth", "lie"]):
        return "split"
    return "hero"

# ─────────────────────────── MOTION / ANIMATION ───────────────────────────

def slide_in_ease(progress: float, direction: str = "up", overshoot: float = 0.15) -> float:
    """Ease-out with slight overshoot for pop feel."""
    if progress <= 0: return 0
    if progress >= 1: return 1
    p = ease_out_back(progress)
    if direction == "up": return -30 * (1 - p) * (1 + overshoot * math.sin(p * math.pi))
    if direction == "down": return 30 * (1 - p) * (1 + overshoot * math.sin(p * math.pi))
    if direction == "left": return -40 * (1 - p) * (1 + overshoot * math.sin(p * math.pi))
    if direction == "right": return 40 * (1 - p) * (1 + overshoot * math.sin(p * math.pi))
    return 0

def pop_scale(progress: float, max_scale: float = 1.15) -> float:
    """Pop-in scale animation."""
    if progress <= 0: return 0.5
    if progress >= 1: return 1.0
    return 0.5 + 0.5 * ease_out_elastic(progress) * (max_scale - 1) / 0.15

def grid_parallax(t: float, speed: float = 0.02, amplitude: float = 15) -> tuple[float, float]:
    """Subtle background grid zoom/parallax."""
    return (math.sin(t * speed) * amplitude, math.cos(t * speed * 0.7) * amplitude * 0.6)

def camera_shake(t: float, intensity: float, frequency: float = 15) -> tuple[float, float]:
    """Camera shake on impact/surprising lines."""
    if intensity <= 0: return (0, 0)
    return (math.sin(t * frequency) * intensity * 2, math.cos(t * frequency * 1.3) * intensity * 1.5)

# ─────────────────────────── CAPTIONS ───────────────────────────

def build_word_chunks(words: list[dict], max_chars: int = 28, max_words: int = 4, max_gap: float = 0.45) -> list[dict]:
    """Build caption chunks for word-by-word highlighting."""
    groups, cur = [], []
    NO_BREAK_AFTER = {"at", "the", "a", "an", "to", "of", "in", "on", "for", "with", "your", "you", "is", "and", "or", "but"}
    for w in words:
        if cur:
            gap = w["start"] - cur[-1]["end"]
            joined = " ".join([c["word"] for c in cur] + [w["word"]])
            last = cur[-1]["word"].strip(".,!?").lower()
            if last in NO_BREAK_AFTER and len(cur) < max_words + 1:
                pass
            elif gap > max_gap or len(cur) >= max_words or len(joined) > max_chars:
                groups.append(cur); cur = []
        cur.append(w)
        if re.search(r"[.!?]$", w["word"]) and len(cur) >= 2:
            groups.append(cur); cur = []
    if cur: groups.append(cur)
    out = []
    for k, g in enumerate(groups):
        st, en = g[0]["start"], g[-1]["end"]
        nxt = groups[k + 1][0]["start"] if k + 1 < len(groups) else en + 0.8
        out.append({"words": g, "start": st, "end": en, "show_end": min(nxt, en + 0.9)})
    return out

# ─────────────────────────── SFX GENERATION ───────────────────────────

def generate_sfx_wav(events: list[dict], duration: float, path: Path, sr: int = 44100):
    """Generate whoosh/pop/thud SFX for scene transitions."""
    n = int(duration * sr) + sr // 2
    buf = np.zeros(n, np.float32)
    rng = np.random.default_rng(42)
    
    for e in events:
        st = int(max(0, e["start"] - 0.05) * sr)
        L = int(0.3 * sr)
        if st + L > n: L = n - st
        if L <= 0: continue
        tt = np.arange(L) / sr
        
        # Whoosh (filtered noise sweep)
        env = np.exp(-((tt - 0.08) / 0.07) ** 2)
        noise = rng.normal(0, 1, L).astype(np.float32)
        # Low-pass sweep
        sweep = np.zeros(L, np.float32)
        acc = 0.0
        for k in range(L):
            a = 0.03 + 0.4 * (k / L)
            acc = acc * (1 - a) + noise[k] * a
            sweep[k] = acc
        
        # Pop
        pop = np.sin(2 * np.pi * (600 - 350 * tt / 0.3) * tt) * np.exp(-tt * 18)
        
        # Thud (low freq)
        thud = np.sin(2 * np.pi * 80 * tt) * np.exp(-tt * 25)
        
        # Mix based on event type
        if e.get("layout") == "stat":
            wave = sweep * env * 1.8 + pop * 0.25 + thud * 0.4
        elif e.get("layout") == "split":
            wave = sweep * env * 1.5 + pop * 0.35
        else:
            wave = sweep * env * 1.2 + pop * 0.3
        
        buf[st:st+L] += wave.astype(np.float32)
    
    buf = np.clip(buf, -1, 1) * 0.4
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes((buf * 32767).astype(np.int16).tobytes())

def generate_music_wav(duration: float, path: Path, seed: int, sr: int = 44100):
    """Generate simple procedural background music loop."""
    n = int(duration * sr)
    buf = np.zeros(n, np.float32)
    rng = np.random.default_rng(seed)
    
    # Simple chord progression: Am - F - C - G (relative to A=440)
    chords = [
        [220.0, 329.63, 440.0],      # Am
        [174.61, 261.63, 349.23],    # F
        [130.81, 261.63, 329.63],    # C
        [196.00, 293.66, 392.00],    # G
    ]
    chord_dur = duration / len(chords)
    
    for ci, chord in enumerate(chords):
        start = int(ci * chord_dur * sr)
        end = min(n, int((ci + 1) * chord_dur * sr))
        L = end - start
        if L <= 0: continue
        tt = np.arange(L) / sr
        env = np.exp(-tt * 0.8) * (1 - tt / (L/sr)) ** 0.5
        wave = np.zeros(L, np.float32)
        for freq in chord:
            wave += np.sin(2 * np.pi * freq * tt) * 0.3
            wave += np.sin(2 * np.pi * freq * 2 * tt) * 0.1
        # Add subtle pad
        pad_freq = chord[0] / 2
        wave += np.sin(2 * np.pi * pad_freq * tt) * 0.15
        buf[start:end] += wave * env
    
    # Add subtle percussion
    kick_times = np.arange(0, duration, 0.5)  # 120 BPM
    for kt in kick_times:
        idx = int(kt * sr)
        if idx + int(0.15 * sr) < n:
            ktt = np.arange(int(0.15 * sr)) / sr
            kick = np.sin(2 * np.pi * (120 - 80 * ktt / 0.15) * ktt) * np.exp(-ktt * 30)
            buf[idx:idx+len(kick)] += kick * 0.3
    
    buf = np.clip(buf, -1, 1) * 0.12  # Low volume for ducking
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes((buf * 32767).astype(np.int16).tobytes())

# ─────────────────────────── BACKGROUNDS ───────────────────────────

def make_background(theme: dict, seed: str | int, frame_idx: int, total_frames: int) -> Image.Image:
    """Render animated background: grid + vignette + subtle color shift."""
    # Cache key
    seed_int = hash(str(seed)) & 0x7fffffff
    cache_key = f"bg_{theme['name']}_{seed_int}_{DW}x{DH}_{frame_idx}.png"
    cache_path = CACHE_DIR / cache_key
    if cache_path.exists():
        try: return Image.open(cache_path).convert("RGBA")
        except Exception: pass
    
    # Base gradient - full 2D
    gy_1d = np.linspace(0, 1, DH, dtype=np.float32)[:, None]  # (DH, 1)
    gx_1d = np.linspace(0, 1, DW, dtype=np.float32)[None, :]  # (1, DW)
    yy = gy_1d * 0.7 + gx_1d * 0.3  # (DH, DW) - slight horizontal variation
    yy = yy[:, :, None]  # (DH, DW, 1)
    
    top = np.array(theme["bg"], np.float32)[None, None, :]  # (1, 1, 3)
    # Subtle color shift over time
    shift = 0.02 * math.sin(frame_idx / total_frames * math.pi * 2)
    bot = np.array(tuple(int(c * (1 + shift)) for c in theme["bg"]), np.float32)[None, None, :]
    arr = top * (1 - yy * 0.4) + bot * (yy * 0.4)  # (DH, DW, 3)
    
    # Grid lines - use meshgrid for proper broadcasting
    gx, gy = np.meshgrid(gx_1d[0], gy_1d[:, 0], indexing='xy')  # Both (DH, DW)
    grid_x = (np.abs(np.sin(gx * 40 + frame_idx * 0.01)) < 0.003).astype(np.float32)
    grid_y = (np.abs(np.sin(gy * 30 + frame_idx * 0.007)) < 0.003).astype(np.float32)
    grid = ((grid_x + grid_y) > 0).astype(np.float32)[:, :, None]  # (DH, DW, 1)
    grid_color = np.array(theme["grid"], np.float32)[None, None, :] * 0.15
    arr += grid * grid_color
    
    # Vignette
    cx, cy = DW / 2, DH * 0.35
    dx = (gx * DW - cx) / (DW * 0.6)
    dy = (gy * DH - cy) / (DH * 0.5)
    vignette = 1 - np.clip(dx * dx + dy * dy, 0, 1) * 0.5
    arr *= vignette[:, :, None]
    
    # Accent glow at center
    d2 = ((gx - 0.5) / 0.4) ** 2 + ((gy - 0.35) / 0.35) ** 2
    glow = np.exp(-d2 * 2.5)[:, :, None] * np.array(theme["accent"], np.float32)[None, None, :] * 0.08
    arr += glow
    
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    
    # Add floating particles
    pimg = Image.new("RGBA", (DW, DH), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pimg)
    rng = random.Random(seed_int + frame_idx)
    for _ in range(24):
        x = rng.randint(0, DW)
        y = rng.randint(0, DH)
        r = rng.randint(max(1, int(S(1))), max(2, int(S(3))))
        a = rng.randint(10, 40)
        c = rng.choice([theme["accent"], theme["accent2"], theme["text"]])
        pd.ellipse((x - r, y - r, x + r, y + r), fill=(*c, a))
    pimg = pimg.filter(ImageFilter.GaussianBlur(S(2)))
    img = Image.alpha_composite(img, pimg)
    
    try: img.convert("RGB").save(cache_path, "PNG")
    except Exception: pass
    return img

def make_grain() -> Image.Image:
    """Static film grain overlay."""
    n = np.random.default_rng(7).integers(0, 255, (max(2, DH // 2), max(2, DW // 2)), dtype=np.uint8)
    a = Image.fromarray(n, "L").resize((DW, DH), Image.Resampling.NEAREST).point(lambda v: 8 if v > 180 else 0)
    g = Image.new("RGBA", (DW, DH), (255, 255, 255, 0))
    g.putalpha(a)
    return g

# ─────────────────────────── FRAME RENDERING ───────────────────────────

# Worker globals
CTX = None
BG_CACHE = {}
GRAIN_IMG = None
MEASURE_DRAW = None
THEME = MOOD = TITLE = HANDLE = TTXT = None
BURN = CTA = TOTAL = 0
FPS_GLOBAL = 30
SCENES = []
CAPTION_CHUNKS = []
LAYOUTS = []
SCENE_ICONS = []
SCENE_ICON_IMGS = {}
CAPTION_LAYOUTS = []
WORDS = []
ENV = ENVV = FW = SPEAK = BLINK = PUNCH = CUME = None
FCHUNK = None
FRAME_SCENE_IDX = []

def _init_worker(ctx):
    global CTX, BG_CACHE, GRAIN_IMG, MEASURE_DRAW
    global THEME, MOOD, TITLE, HANDLE, TTXT, BURN, CTA, TOTAL, FPS_GLOBAL
    global SCENES, CAPTION_CHUNKS, LAYOUTS, SCENE_ICONS, SCENE_ICON_IMGS
    global CAPTION_LAYOUTS, WORDS, ENV, ENVV, FW, SPEAK, BLINK, PUNCH, CUME
    global FCHUNK, FRAME_SCENE_IDX
    
    CTX = ctx
    _set_geom(ctx["w"], ctx["h"], ctx["ss"])
    _FCACHE.clear(); _FPATH.clear()
    
    THEME, MOOD = ctx["theme"], ctx["mood"]
    TITLE, HANDLE = ctx["title"], ctx["handle"]
    BURN, CTA, TOTAL = ctx["burn"], ctx["cta"], ctx["total"]
    FPS_GLOBAL = ctx["fps"]
    ENV, ENVV = ctx["env"], ctx["envv"]
    FW, SPEAK, BLINK, PUNCH, CUME = ctx["fw"], ctx["speak"], ctx["blink"], ctx["punch"], ctx["cume"]
    WORDS = ctx["words"]
    SCENES = ctx["scenes"]
    CAPTION_CHUNKS = ctx["caption_chunks"]
    LAYOUTS = ctx["layouts"]
    SCENE_ICONS = ctx["scene_icons"]
    
    MEASURE_DRAW = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    
    # Pre-render all icons
    SCENE_ICON_IMGS = {}
    icon_px = int(round(380 * SC))
    for icon_key in set(SCENE_ICONS):
        im = get_icon_image(icon_key, icon_px, THEME)
        if im:
            SCENE_ICON_IMGS[icon_key] = im
    
    # Pre-compute caption layouts
    CAPTION_LAYOUTS = []
    for c in CAPTION_CHUNKS:
        CAPTION_LAYOUTS.append(layout_caption_chunk(c))
    
    # Map frame -> scene index
    FRAME_SCENE_IDX = []
    for i in range(TOTAL):
        t = i / FPS_GLOBAL
        si = 0
        for j, sc in enumerate(SCENES):
            if sc["start"] <= t < sc["end"]:
                si = j
                break
        FRAME_SCENE_IDX.append(si)
    
    # Title text for HUD
    f = font(36, True)
    s = TITLE.upper().strip()
    while tw(MEASURE_DRAW, s, f) > 1000 * SC and len(s) > 8:
        s = s[:-2]
    TTXT = s if s == TITLE.upper().strip() else s.rstrip() + "…"

def layout_caption_chunk(c):
    maxw = 960 * SC
    for size in (42, 40, 38, 36, 34, 32, 30, 28):
        fb = font(size, True)
        sp = tw(MEASURE_DRAW, " ", fb)
        widths = [tw(MEASURE_DRAW, w["word"], fb) for w in c["words"]]
        if not widths or max(widths) > maxw: continue
        lines, cur, cw = [], [], 0.0
        for i, w in enumerate(c["words"]):
            add = widths[i] + (sp if cur else 0)
            if cur and cw + add > maxw:
                lines.append(cur); cur, cw = [], 0.0
                add = widths[i]
            cur.append({"i": i, "text": w["word"], "x": cw, "w": widths[i]})
            cw += add
        if cur: lines.append(cur)
        if len(lines) > 2: continue
        lines = [{"words": ln, "width": ln[-1]["x"] + ln[-1]["w"]} for ln in lines if ln]
        if not lines: continue
        return {"size": size, "lines": lines, "lh": size * 1.35 * SC, "h": len(lines) * size * 1.35 * SC}
    return {"size": 28, "lines": [], "lh": 36 * SC, "h": 72 * SC}

def render_frame(i):
    t = i / FPS_GLOBAL
    e = ENVV[i]
    scene_idx = FRAME_SCENE_IDX[i]
    scene = SCENES[scene_idx]
    layout_type = LAYOUTS[scene_idx]
    icon_key = SCENE_ICONS[scene_idx]
    
    # Scene progress (0-1)
    scene_prog = clamp((t - scene["start"]) / max(0.001, scene["end"] - scene["start"]), 0, 1)
    # In/out transitions
    trans_in = clamp(scene_prog / 0.15, 0, 1) if scene_prog < 0.15 else 1
    trans_out = clamp((1 - scene_prog) / 0.12, 0, 1) if scene_prog > 0.88 else 1
    visible = trans_in * trans_out
    
    # Camera shake on scene boundaries
    shake_intensity = 0
    if scene_prog < 0.1 or (scene_prog > 0.9 and scene_idx < len(SCENES) - 1):
        shake_intensity = (1 - scene_prog * 10) * 3 if scene_prog < 0.1 else (scene_prog - 0.9) * 30
    
    # Background
    bg = make_background(THEME, scene["bg_seed"], i, TOTAL)
    img = bg.copy()
    d = ImageDraw.Draw(img, "RGBA")
    
    # Grid parallax
    gx, gy = grid_parallax(t, 0.015, S(12))
    shake_x, shake_y = camera_shake(t, shake_intensity)
    
    # ── Layout rendering ──
    cx, cy = X(540) + gx + shake_x, Y(960) + gy + shake_y
    
    if layout_type == "hero":
        render_hero_layout(img, d, scene, icon_key, cx, cy, scene_prog, visible, e)
    elif layout_type == "split":
        render_split_layout(img, d, scene, icon_key, cx, cy, scene_prog, visible, e)
    elif layout_type == "stat":
        render_stat_layout(img, d, scene, icon_key, cx, cy, scene_prog, visible, e)
    
    # ── Captions (lower-center safe zone) ──
    if BURN:
        render_captions(img, d, i, t, visible)
    
    # ── HUD: Title + Progress Bar ──
    render_hud(img, d, i, t, e)
    
    # Grain
    if GRAIN_ON:
        grain = make_grain()
        img.alpha_composite(ImageChops.offset(grain, (i * 37) % DW, (i * 53) % DH))
    
    # Camera zoom/subtle ken burns
    z = 1.0 + 0.008 * (math.sin(t * 0.4) + 1) * e + max(0, PUNCH[i]) * 0.015
    z = min(z, 1.08)
    cw, ch = DW / z, DH / z
    mx, my = (DW - cw) / 2, (DH - ch) / 2
    cx_cam = DW / 2 + clamp(math.sin(t * 1.8) * S(2) * e, -mx, mx)
    cy_cam = DH / 2 + clamp(math.sin(t * 0.35) * S(5), -my, my)
    x0, y0 = cx_cam - cw / 2, cy_cam - ch / 2
    x0 = clamp(x0, 0, DW - cw); y0 = clamp(y0, 0, DH - ch)
    
    out = img.resize((W, H), Image.Resampling.BOX, box=(x0, y0, x0 + cw, y0 + ch))
    return out.convert("RGB").tobytes()

def render_hero_layout(img, d, scene, icon_key, cx, cy, prog, visible, energy):
    """Single hero icon with pop-in, slide, subtle float."""
    icon_img = SCENE_ICON_IMGS.get(icon_key)
    if not icon_img: return
    
    # Animation
    pop = pop_scale(prog * visible, 1.2)
    slide_y = slide_in_ease(prog * visible, "up", 0.2) * visible
    float_y = math.sin(prog * 6.28 + scene["phase"]) * S(8) * energy * visible
    
    px = int(round(380 * SC * pop))
    im = icon_img.resize((px, px), Image.Resampling.LANCZOS)
    
    # Glow behind
    glow_r = px * 0.7
    glow_alpha = int(60 * visible * (0.5 + 0.5 * math.sin(prog * 4)))
    d.ellipse((cx - glow_r, cy + slide_y + float_y - glow_r, cx + glow_r, cy + slide_y + float_y + glow_r),
              fill=(*THEME["accent"], glow_alpha))
    
    # Ring animation
    for k in range(3):
        r_ring = px * 0.55 + k * S(8) + math.sin(prog * 10 + k * 2) * S(3)
        a_ring = int(120 * visible * (1 - k * 0.25))
        d.arc((cx - r_ring, cy + slide_y + float_y - r_ring, cx + r_ring, cy + slide_y + float_y + r_ring),
              prog * 360 + k * 120, prog * 360 + k * 120 + 90,
              fill=(*THEME["accent"], a_ring), width=LW(3))
    
    # Icon shadow
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sh.putalpha(im.getchannel("A").filter(ImageFilter.GaussianBlur(max(2, int(S(4))))).point(lambda v: int(v * 0.4 * visible)))
    img.alpha_composite(sh, (int(cx - px/2 + S(6)), int(cy + slide_y + float_y - px/2 + S(10))))
    img.alpha_composite(im, (int(cx - px/2), int(cy + slide_y + float_y - px/2)))
    
    # Label
    if visible > 0.5:
        label = scene.get("label", "").upper()
        if label:
            f = font(22, True)
            wpx = tw(d, label, f) + S(24)
            ly = cy + slide_y + float_y + px * 0.6
            d.rounded_rectangle((cx - wpx/2, ly - S(14), cx + wpx/2, ly + S(14)), radius=S(12),
                                fill=(8, 11, 22, int(220 * visible)),
                                outline=(*THEME["accent"], int(200 * visible)), width=LW(2))
            text_at(d, cx, ly, label, f, (*THEME["text"], int(255 * visible)), "mm")

def render_split_layout(img, d, scene, icon_key, cx, cy, prog, visible, energy):
    """Left vs Right comparison layout."""
    icon_img = SCENE_ICON_IMGS.get(icon_key)
    if not icon_img: return
    
    # Two panels
    panel_w = int(420 * SC)
    panel_h = int(480 * SC)
    gap = S(30)
    left_x = cx - panel_w - gap // 2
    right_x = cx + gap // 2
    panel_y = cy - panel_h // 2 + slide_in_ease(prog * visible, "up") * visible
    
    # Labels for split
    left_label = scene.get("left_label", "MYTH").upper()
    right_label = scene.get("right_label", "FACT").upper()
    
    for side, px, label in [("left", left_x, left_label), ("right", right_x, right_label)]:
        # Panel background
        panel_alpha = int(200 * visible)
        d.rounded_rectangle((px, panel_y, px + panel_w, panel_y + panel_h), radius=S(24),
                            fill=(*THEME["card"], panel_alpha),
                            outline=(*THEME["card_border"], int(180 * visible)), width=LW(3))
        
        # Accent bar at top
        bar_h = S(6)
        d.rounded_rectangle((px + S(8), panel_y + S(8), px + panel_w - S(8), panel_y + S(8) + bar_h),
                            radius=S(3), fill=(*THEME["accent"], int(255 * visible)))
        
        # Label
        fl = font(20, True)
        text_at(d, px + panel_w // 2, panel_y + S(36), label, fl,
                (*THEME["accent"], int(255 * visible)), "mm")
        
        # Icon
        if icon_img:
            pop = pop_scale(prog * visible, 1.15)
            ipx = int(round(200 * SC * pop))
            im = icon_img.resize((ipx, ipx), Image.Resampling.LANCZOS)
            ix = px + panel_w // 2 - ipx // 2
            iy = panel_y + panel_h // 2 - ipx // 2 + math.sin(prog * 4) * S(5)
            img.alpha_composite(im, (int(ix), int(iy)))

def render_stat_layout(img, d, scene, icon_key, cx, cy, prog, visible, energy):
    """Big animated number/stat callout."""
    stat_text = scene.get("stat_text", "")
    stat_label = scene.get("stat_label", "").upper()
    icon_img = SCENE_ICON_IMGS.get(icon_key)
    
    # Large number animation (count-up)
    count_prog = ease_out_cubic(prog) * visible
    display_text = stat_text
    
    # Background card
    card_w = int(700 * SC)
    card_h = int(380 * SC)
    card_x = cx - card_w // 2
    card_y = cy - card_h // 2 + slide_in_ease(prog * visible, "up") * visible
    
    d.rounded_rectangle((card_x, card_y, card_x + card_w, card_y + card_h), radius=S(28),
                        fill=THEME["stat_bg"], outline=THEME["stat_border"], width=LW(4))
    
    # Stat number
    fn = font(72, True)
    text_at(d, cx, card_y + card_h * 0.38, display_text, fn,
            (*THEME["accent"], int(255 * visible)), "mm",
            LW(3), (0, 0, 0, int(200 * visible)))
    
    # Stat label
    fl = font(24, False)
    text_at(d, cx, card_y + card_h * 0.62, stat_label, fl,
            (*THEME["text_dim"], int(255 * visible)), "mm")
    
    # Icon
    if icon_img:
        pop = pop_scale(prog * visible, 1.1)
        ipx = int(round(120 * SC * pop))
        im = icon_img.resize((ipx, ipx), Image.Resampling.LANCZOS)
        ix = cx - ipx // 2
        iy = card_y + card_h - ipx - S(20)
        img.alpha_composite(im, (int(ix), int(iy)))
    
    # Animated ring around stat
    if visible > 0.3:
        ring_r = int(S(180) * count_prog)
        ring_a = int(180 * visible * (1 - count_prog))
        d.ellipse((cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r),
                  outline=(*THEME["accent"], ring_a), width=LW(4))

def render_captions(img, d, i, t, visible):
    """Word-by-word kinetic captions in lower-center safe zone."""
    chunk_idx = -1
    for j, c in enumerate(CAPTION_CHUNKS):
        if c["start"] - 0.12 <= t < c["show_end"]:
            chunk_idx = j
            break
    if chunk_idx < 0:
        return
    
    c = CAPTION_CHUNKS[chunk_idx]
    lay = CAPTION_LAYOUTS[chunk_idx]
    if not lay["lines"]:
        return
    
    # Fade in/out
    fade = 1.0
    if t < c["start"]: fade = clamp((t - (c["start"] - 0.12)) / 0.12, 0, 1)
    if t > c["show_end"] - 0.14: fade = clamp((c["show_end"] - t) / 0.14, 0, 1)
    fade *= visible
    if fade < 0.05: return
    
    # Active word
    act = -1
    for j, w in enumerate(c["words"]):
        if w["start"] - 0.03 <= t: act = j
    
    pad_x, pad_y = S(28), S(20)
    wid = max(ln["width"] for ln in lay["lines"]) + pad_x * 2
    hei = lay["h"] + pad_y * 2
    bottom = Y(1720)  # Safe zone for 1920 height
    left = (DW - wid) / 2
    top = bottom - hei
    
    # Caption background
    d.rounded_rectangle((left, top, left + wid, bottom), radius=S(24),
                        fill=(6, 8, 18, int(235 * fade)),
                        outline=(*THEME["accent"], int(180 * fade)), width=LW(3))
    
    # Accent line
    d.rounded_rectangle((left + S(20), top + S(6), left + wid - S(20), top + S(10)),
                        radius=S(3), fill=(*THEME["accent"], int(160 * fade)))
    
    fb = font(lay["size"], True)
    fr = font(lay["size"], False)
    fa = font(lay["size"] + 2, True)
    
    y = top + pad_y + lay["lh"] * 0.5
    for ln in lay["lines"]:
        x0 = (DW - ln["width"]) / 2
        for wi in ln["words"]:
            x = x0 + wi["x"]
            if wi["i"] == act:
                # Current word: highlight + pop
                pop = clamp((t - c["words"][wi["i"]]["start"]) / 0.1, 0, 1)
                pop_eased = ease_out_back(pop)
                d.rounded_rectangle((x - S(10), y - lay["lh"] * 0.5, x + wi["w"] + S(10), y + lay["lh"] * 0.5),
                                    radius=S(12), fill=(*THEME["accent"], int(70 * fade)))
                text_at(d, x + wi["w"] / 2, y - S(2) * pop_eased, wi["text"], fa,
                        (*THEME["accent"], int(255 * fade)), "mm", LW(3), (0, 0, 0, int(255 * fade)))
            else:
                col = THEME["text"] if wi["i"] < act else THEME["text_dim"]
                text_at(d, x + wi["w"] / 2, y, wi["text"], fr,
                        (*col, int(255 * fade)), "mm", LW(2), (0, 0, 0, int(220 * fade)))
        y += lay["lh"]

def render_hud(img, d, i, t, energy):
    """Title at top + progress bar at bottom + handle."""
    # Title intro
    intro = ease_out_cubic(clamp(t / 0.5, 0, 1))
    yoff = (1 - intro) * S(-50)
    
    f = font(36, True)
    wpx = min(DW - S(60), tw(d, TTXT, f) + S(60))
    x0 = (DW - wpx) / 2
    d.rounded_rectangle((x0, Y(60) + yoff, x0 + wpx, Y(130) + yoff), radius=S(24),
                        fill=(5, 8, 18, int(220 * intro)),
                        outline=(*THEME["accent"], int(255 * intro)), width=LW(3))
    text_at(d, DW / 2, Y(95) + yoff, TTXT, f,
            (*THEME["text"], int(255 * intro)), "mm", LW(2), (0, 0, 0, int(255 * intro)))
    
    # Handle
    if HANDLE:
        text_at(d, DW / 2, Y(155), HANDLE, font(20, True),
                (*THEME["accent"], 230), "mm", LW(2), (0, 0, 0, 200))
    
    # Progress bar at bottom
    prog = i / max(1, TOTAL - 1)
    bar_h = S(10)
    bar_y = DH - bar_h
    d.rectangle((0, bar_y, DW, DH), fill=(12, 15, 28))
    d.rectangle((0, bar_y, DW * prog, DH), fill=THEME["accent"])
    # Progress dot
    dot_r = S(8)
    dx = DW * prog
    d.ellipse((dx - dot_r, bar_y - dot_r + S(2), dx + dot_r, bar_y + dot_r + S(2)),
              fill=(*THEME["text"], 255), outline=(0, 0, 0, 200), width=LW(2))
    
    # CTA near end
    if CTA and HANDLE and t > (TOTAL / FPS_GLOBAL) - 2.0:
        p = 0.9 + 0.1 * math.sin(t * 8)
        f2 = font(28, True)
        s = "FOLLOW " + HANDLE.upper()
        w2 = tw(d, s, f2) * p + S(50)
        cy = Y(1580)
        d.rounded_rectangle((DW/2 - w2/2, cy - S(28), DW/2 + w2/2, cy + S(28)), radius=S(26),
                            fill=(*THEME["accent"], 255))
        text_at(d, DW/2, cy, s, f2, (8, 10, 20), "mm")

def _render_frame_bytes(i):
    return render_frame(i)

# ─────────────────────────── THUMBNAIL / COVER ───────────────────────────

def make_cover(path, seed, theme, title, handle, scenes, scene_icons, layouts):
    """Render cover frame at t=0.6s equivalent."""
    bg = make_background(theme, seed, 0, 1)
    img = bg.copy()
    d = ImageDraw.Draw(img, "RGBA")
    
    # Pick hero scene (first hero layout)
    hero_idx = 0
    for i, (sc, lay) in enumerate(zip(scenes, layouts)):
        if lay == "hero":
            hero_idx = i
            break
    
    scene = scenes[hero_idx]
    icon_key = scene_icons[hero_idx]
    layout_type = layouts[hero_idx]
    
    cx, cy = X(540), Y(800)
    
    if layout_type == "hero":
        render_hero_layout(img, d, scene, icon_key, cx, cy, 1.0, 1.0, 0.7)
    elif layout_type == "split":
        render_split_layout(img, d, scene, icon_key, cx, cy, 1.0, 1.0, 0.7)
    elif layout_type == "stat":
        render_stat_layout(img, d, scene, icon_key, cx, cy, 1.0, 1.0, 0.7)
    
    # Title overlay
    img = img.resize((W, H), Image.Resampling.LANCZOS).convert("RGB")
    d2 = ImageDraw.Draw(img, "RGBA")
    
    # Dark gradient bottom
    grad = Image.new("L", (1, H), 0)
    for y in range(H):
        grad.putpixel((0, y), int(clamp((y - H * 0.5) / (H * 0.3), 0, 1) * 240))
    dark = Image.new("RGB", (W, H), (4, 6, 14))
    img = Image.composite(dark, img, grad.resize((W, H)))
    d2 = ImageDraw.Draw(img, "RGBA")
    
    # Title text
    raw = title.upper().strip()
    words_ = raw.split()
    lines, cur = [], []
    for w in words_:
        trial = " ".join(cur + [w])
        if len(trial) > 14 and cur:
            lines.append(" ".join(cur)); cur = [w]
        else:
            cur.append(w)
    if cur: lines.append(" ".join(cur))
    lines = lines[:4]
    if len(words_) > sum(len(l.split()) for l in lines):
        lines[-1] = lines[-1].rstrip() + "…"
    
    size = 140 if len(lines) <= 2 else 120 if len(lines) == 3 else 96
    def _w(s, ff):
        try: return float(d2.textlength(s, font=ff))
        except Exception: return float(len(s) * size * 0.7)
    while size > 68:
        f = font(size, True)
        widest = max((_w(ln, f) for ln in lines), default=0)
        if widest <= W - 80:
            break
        size -= 6
    f = font(size, True)
    
    line_h = int(size * 1.2)
    total_h = line_h * len(lines)
    y = int(H * 0.88) - total_h - 20
    
    # Progress bar indicator (chapter style)
    if theme["name"] == "box-world chapters":
        bar_w = int(W * 0.2)
        d2.rounded_rectangle((W/2 - bar_w/2, y - 30, W/2 + bar_w/2, y - 20), radius=5, fill=theme["accent"])
    
    for ln in lines:
        text_at(d2, W/2 + 6, y + line_h//2 + 6, ln, f, (0, 0, 0), "mm", 12, (0, 0, 0))
        text_at(d2, W/2, y + line_h//2, ln, f, theme["accent"], "mm", 10, (0, 0, 0))
        y += line_h
    
    if handle:
        hf = font(28, True)
        hs = handle.upper()
        try: hw = float(d2.textlength(hs, font=hf)) + 56
        except Exception: hw = len(hs) * 18 + 56
        hy0, hy1 = int(H * 0.94) - 28, int(H * 0.94) + 28
        d2.rounded_rectangle((W/2 - hw/2, hy0, W/2 + hw/2, hy1), radius=26,
                             fill=(8, 10, 20, 240), outline=(*theme["accent"], 255), width=3)
        text_at(d2, W/2, int(H * 0.94), hs, hf, (255, 255, 255), "mm", 2, (0, 0, 0))
    
    img.save(path, "JPEG", quality=95, optimize=True)

# ─────────────────────────── TTS / AUDIO ───────────────────────────

FALLBACK_VOICES = ["en-US-BrianMultilingualNeural", "en-US-GuyNeural",
                   "en-US-AndrewMultilingualNeural", "en-GB-RyanNeural"]

async def tts(text, voice, path, rate, pitch):
    if edge_tts is None:
        raise RuntimeError("edge-tts missing: pip install edge-tts")
    order = [voice] + [v for v in FALLBACK_VOICES if v != voice]
    err = None
    for v in order:
        for attempt in range(3):
            try:
                comm = edge_tts.Communicate(text, v, rate=rate, pitch=pitch)
                ws = []
                with open(path, "wb") as f:
                    async for ch in comm.stream():
                        if ch["type"] == "audio":
                            f.write(ch["data"])
                        elif ch["type"] == "WordBoundary":
                            st = ch["offset"] / 1e7
                            du = ch["duration"] / 1e7
                            ws.append({"word": ch["text"], "start": st, "end": st + max(0.05, du)})
                if Path(path).stat().st_size > 2000:
                    return ws, v
            except Exception as ex:
                err = ex
                await asyncio.sleep(1.0 + attempt)
    raise RuntimeError(f"TTS failed for all voices: {err}")

def approx_align(text, duration):
    toks = text.split()
    wts = [len(t) + 2 for t in toks]
    tot = sum(wts) or 1
    out, cur = [], 0.05
    span = max(0.2, duration - 0.15)
    for t, w in zip(toks, wts):
        d = span * w / tot
        out.append({"word": t, "start": cur, "end": cur + d * 0.92})
        cur += d
    return out

def decode_audio(src, wav, sr=16000):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
                    "-vn", "-ac", "1", "-ar", str(sr), "-sample_fmt", "s16", str(wav)],
                   check=True)

def analyse(wav, fps):
    with wave.open(str(wav), "rb") as wf:
        sr = wf.getframerate()
        x = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        dur = len(x) / float(sr)
        n = max(1, int(math.ceil(dur * fps)))
        per = sr / float(fps)
        i0 = np.minimum(len(x), (np.arange(n) * per).astype(int))
        i1 = np.minimum(len(x), ((np.arange(n) + 1) * per).astype(int))
        cs = np.concatenate([[0.0], np.cumsum(x * x)])
        cnt = np.maximum(1, i1 - i0)
        rms = np.sqrt(np.maximum(0.0, cs[i1] - cs[i0]) / cnt)
        nz = rms[rms > 1e-5]
        ref = float(np.percentile(nz, 90)) if nz.size else 1.0
        raw = np.clip(rms / (ref + 1e-9), 0.0, 1.0)
        fast, slow, p, q = [], [], 0.0, 0.0
        for v in raw:
            p = p * (0.45 if v > p else 0.72) + v * (0.55 if v > p else 0.28)
            q = q * 0.86 + v * 0.14
            fast.append(float(p)); slow.append(float(clamp(q * 1.25, 0, 1)))
        return dur, fast, slow

# ─────────────────────────── MAIN PIPELINE ───────────────────────────

def slugify(s):
    s = re.sub(r"[^a-zA-Z0-9]+", "-", str(s)).strip("-").lower()
    return s[:48] or "short"

def clean_lines(lines):
    if isinstance(lines, str): lines = [lines]
    out = []
    for x in lines:
        s = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", str(x)).strip()
        s = re.sub(r"\s+", " ", s)
        if s: out.append(s)
    return out

async def run(job, args):
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg not found in PATH.")
    
    _set_geom(job.get("width", W), job.get("height", H), args.ss or job.get("supersample", SS))
    global FPS_GLOBAL
    FPS_GLOBAL = int(job.get("fps", FPS))
    
    ep    = slugify(job.get("episode", "e01"))
    slug  = slugify(job.get("slug", "short"))
    title = str(job.get("title", "A New Short")).strip()
    lines = clean_lines(job.get("lines", []))
    full  = " ".join(lines)
    if not full: raise ValueError("Job JSON needs non-empty 'lines'.")
    
    out_dir = Path(job.get("outDir", "out"))
    if not out_dir.is_absolute(): out_dir = PROJECT_ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / f"_tmp_{ep}"; tmp.mkdir(parents=True, exist_ok=True)
    
    seed = f"{ep}-{slug}-{title}"
    rng = random.Random(seed)
    theme = pick_theme(job, rng)
    mood  = "curious"  # Always curious for MaybeLoop
    handle = str(job.get("handle", "")).strip()
    cta    = bool(job.get("cta", True))
    caps   = job.get("captions") or {}
    pc     = job.get("props") or {}
    
    mp3, wav = tmp / "voice.mp3", tmp / "voice.wav"
    raw_vid, sfx_wav = tmp / "video_only.mp4", tmp / "sfx.wav"
    music_wav = tmp / "music.wav"
    final  = out_dir / f"{ep}-{slug}.mp4"
    cover  = out_dir / f"{ep}-cover.jpg"
    srt    = out_dir / f"{ep}-{slug}.srt"
    metaj  = out_dir / f"{ep}-render.json"
    
    print(f"[ENGINE v4.0] {W}x{H}@{FPS_GLOBAL} SS={SS} | theme={theme['name']} | target ~55s")
    
    # ── TTS ──
    if job.get("audioFile") and Path(job["audioFile"]).exists():
        shutil.copyfile(job["audioFile"], mp3)
        words, voice = [], str(job.get("audioFile"))
    else:
        voice_req = str(job.get("voice") or os.getenv("TTS_VOICE") or FALLBACK_VOICES[0])
        rate = str(job.get("rate") or os.getenv("TTS_RATE", "+4%"))
        pitch = str(job.get("pitch") or "+0Hz")
        words, voice = await tts(full, voice_req, mp3, rate, pitch)
        print(f"[ENGINE] voice: {voice}")
    
    decode_audio(mp3, wav)
    duration, env, envv = analyse(wav, FPS_GLOBAL)
    total = len(env)
    if not words: words = approx_align(full, duration)
    
    print(f"[ENGINE] audio {duration:.2f}s -> {total} frames, {len(words)} words")
    
    # Cap at ~65s for Shorts safety
    if duration > 65:
        print(f"[ENGINE] WARNING: duration {duration:.1f}s > 65s, truncating")
        duration = 65
        total = int(duration * FPS_GLOBAL)
        env, envv = env[:total], envv[:total]
        # Truncate words
        words = [w for w in words if w["start"] < duration]
    
    # ── Frame alignment ──
    fw, speak, wi = [], [], 0
    for i in range(total):
        t = i / FPS_GLOBAL
        while wi + 1 < len(words) and words[wi + 1]["start"] <= t: wi += 1
        fw.append(wi if words else -1)
        if words:
            w = words[wi]
            speak.append(1 if w["start"] - 0.04 <= t <= w["end"] + 0.05 else 0)
        else: speak.append(0)
    
    # ── Micro-scene segmentation ──
    target_scenes = max(15, min(20, int(duration / 3.0)))
    scene_texts = split_into_micro_scenes(full, target_scenes)
    
    # Map words to scenes
    scene_bounds = []
    words_per_scene = len(words) // len(scene_texts) if words else 0
    for i, st in enumerate(scene_texts):
        start_t = i * duration / len(scene_texts)
        end_t = (i + 1) * duration / len(scene_texts)
        # Refine to word boundaries
        if words:
            for w in words:
                if w["start"] >= start_t - 0.3:
                    start_t = w["start"]
                    break
            for w in reversed(words):
                if w["end"] <= end_t + 0.3:
                    end_t = w["end"]
                    break
        scene_bounds.append((start_t, end_t))
    
    # Adjust bounds to not overlap
    for i in range(len(scene_bounds) - 1):
        mid = (scene_bounds[i][1] + scene_bounds[i + 1][0]) / 2
        scene_bounds[i] = (scene_bounds[i][0], mid)
        scene_bounds[i + 1] = (mid, scene_bounds[i + 1][1])
    scene_bounds[-1] = (scene_bounds[-1][0], duration)
    
    # ── Build scenes with icons & layouts ──
    scenes = []
    used_icons = []
    prop_cooldown = int(pc.get("cooldown", 7))
    
    for i, (st, (sc_start, sc_end)) in enumerate(zip(scene_texts, scene_bounds)):
        layout = pick_layout(st, i, len(scene_texts))
        icon = pick_icon_for_scene(st, used_icons, prop_cooldown)
        used_icons.append(icon)
        
        # Extract label from scene text
        words_in_scene = [w for w in words if sc_start <= w["start"] < sc_end]
        label = ""
        if words_in_scene:
            # Pick longest meaningful word
            candidates = [w["word"] for w in words_in_scene if len(w["word"]) > 3]
            if candidates:
                label = max(candidates, key=len)[:14]
        
        # Stat extraction
        stat_text, stat_label = "", ""
        if layout == "stat":
            nums = re.findall(r'\d+(?:\.\d+)?%?|\$\d+(?:[,.]\d+)?', st)
            if nums:
                stat_text = nums[0]
                stat_label = "percent" if "%" in stat_text else "value"
            else:
                stat_text = "100%"
                stat_label = "increase"
        
        # Split labels
        left_label, right_label = "MYTH", "FACT"
        if layout == "split":
            if "myth" in st.lower() and "fact" in st.lower():
                left_label, right_label = "MYTH", "FACT"
            elif "before" in st.lower() and "after" in st.lower():
                left_label, right_label = "BEFORE", "AFTER"
            elif "old" in st.lower() and "new" in st.lower():
                left_label, right_label = "OLD", "NEW"
            elif "wrong" in st.lower() and "right" in st.lower():
                left_label, right_label = "WRONG", "RIGHT"
            else:
                left_label, right_label = "THEN", "NOW"
        
        scenes.append({
            "idx": i,
            "text": st,
            "start": sc_start,
            "end": sc_end,
            "layout": layout,
            "icon": icon,
            "label": label,
            "stat_text": stat_text,
            "stat_label": stat_label,
            "left_label": left_label,
            "right_label": right_label,
            "phase": rng.random() * 6.28,
            "bg_seed": rng.randrange(10000),
        })
    
    print(f"[ENGINE] scenes: {len(scenes)} -> " + ", ".join(f"{s['layout']}:{s['icon']}@{s['start']:.1f}s" for s in scenes))
    
    # ── Captions ──
    caption_chunks = build_word_chunks(words, int(caps.get("maxChars", 28)), int(caps.get("maxWords", 4)))
    
    # ── Blink / Punch / Cume ──
    blink = bytearray(total)
    bt = rng.uniform(1.2, 3.0)
    while bt < duration:
        for f in range(int(bt * FPS_GLOBAL), min(total, int((bt + 0.13) * FPS_GLOBAL))): blink[f] = 1
        if rng.random() < 0.22:
            b2 = bt + 0.22
            for f in range(int(b2 * FPS_GLOBAL), min(total, int((b2 + 0.10) * FPS_GLOBAL))): blink[f] = 1
        bt += rng.uniform(2.6, 5.4)
    
    starts = [words[0]["start"]] if words else []
    for a, b in zip(words, words[1:]):
        if re.search(r"[.!?]$", a["word"]) or b["start"] - a["end"] > 0.35:
            starts.append(b["start"])
    punch = []
    for i in range(total):
        t = i / FPS_GLOBAL
        punch.append(sum(math.exp(-(t - s) * 7) * 0.022 for s in starts if 0 <= t - s < 0.55))
    cume, acc = [], 0.0
    for v in envv: acc += 1 + v * 1.8; cume.append(acc)
    
    # ── Worker context ──
    ctx = {
        "w": W, "h": H, "ss": SS, "fps": FPS_GLOBAL,
        "theme": theme, "mood": mood, "title": title, "handle": handle,
        "cta": cta, "burn": bool(caps.get("burn", True)), "total": total,
        "env": env, "envv": envv, "fw": fw, "speak": speak,
        "blink": bytes(blink), "punch": punch, "cume": cume, "words": words,
        "scenes": scenes, "caption_chunks": caption_chunks,
        "layouts": [s["layout"] for s in scenes],
        "scene_icons": [s["icon"] for s in scenes],
    }
    
    _init_worker(ctx)
    
    # ── Write SRT ──
    def srt_ts(t):
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    with open(srt, "w", encoding="utf-8") as f:
        for i, c in enumerate(caption_chunks, 1):
            txt = " ".join(w["word"] for w in c["words"])
            f.write(f"{i}\n{srt_ts(c['start'])} --> {srt_ts(max(c['end'], c['start']+0.4))}\n{txt}\n\n")
    
    if args.cover_only:
        make_cover(cover, seed, theme, title, handle, scenes, [s["icon"] for s in scenes], [s["layout"] for s in scenes])
        print("[ENGINE] cover ->", cover); return
    
    # ── Previews ──
    preview_idx = {int(total * f): n for n, f in enumerate((.08, .32, .58, .82), 1)}
    previews = []
    def save_preview(i, data):
        p = out_dir / f"{ep}-preview-{preview_idx[i]}.png"
        Image.frombytes("RGB", (W, H), data).save(p)
        previews.append(str(p))
    if not args.preview:
        for old in out_dir.glob(f"{ep}-preview-*.png"):
            try: old.unlink()
            except OSError: pass
    if args.preview:
        for i in preview_idx:
            save_preview(i, render_frame(i))
        make_cover(cover, seed, theme, title, handle, scenes, [s["icon"] for s in scenes], [s["layout"] for s in scenes])
        print("[ENGINE] preview frames ->", ", ".join(previews)); return
    
    # ── Render video (CPU parallel) ──
    workers = args.workers if args.workers is not None else int(os.getenv("RENDER_WORKERS", "0"))
    if workers <= 0: workers = max(1, min(6, (os.cpu_count() or 2) - 1))
    
    ff = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
          "-s", f"{W}x{H}", "-r", str(FPS_GLOBAL), "-i", "-", "-an",
          "-c:v", "libx264", "-preset", PRESET, "-crf", str(CRF),
          "-pix_fmt", "yuv420p", "-tune", "animation", "-movflags", "+faststart", str(raw_vid)]
    proc = subprocess.Popen(ff, stdin=subprocess.PIPE)
    print(f"[ENGINE] rendering with {workers} worker(s)...")
    
    try:
        if workers == 1:
            for i in range(total):
                data = render_frame(i)
                proc.stdin.write(data)
                if i % (FPS_GLOBAL * 5) == 0: print(f"[ENGINE] {i}/{total} ({i*100//max(1,total)}%)")
        else:
            with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker, initargs=(ctx,)) as ex:
                for i, data in enumerate(ex.map(_render_frame_bytes, range(total), chunksize=6)):
                    proc.stdin.write(data)
                    if i % (FPS_GLOBAL * 5) == 0: print(f"[ENGINE] {i}/{total} ({i*100//max(1,total)}%)")
        proc.stdin.close()
        if proc.wait() != 0: raise RuntimeError("FFmpeg video encode failed.")
    except BrokenPipeError:
        raise RuntimeError("FFmpeg pipe closed early (encoder error).")
    except Exception:
        try:
            if proc.stdin and not proc.stdin.closed: proc.stdin.close()
        except Exception: pass
        proc.kill(); raise
    
    # ── SFX ──
    use_sfx = bool(job.get("sfx", True)) and os.getenv("VIDEO_SFX", "1") == "1"
    if use_sfx:
        generate_sfx_wav(scenes, duration, sfx_wav)
    
    # ── Music ──
    use_music = bool(job.get("music", True))
    if use_music:
        generate_music_wav(duration, music_wav, rng.randrange(100000))
    
    # ── Mix audio ──
    inputs = ["-i", str(raw_vid), "-i", str(mp3)]
    chains, labels = [], ["[1:a]"]
    if use_music:
        inputs += ["-i", str(music_wav)]
        chains.append("[2:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume=0.12[bg]")
        chains.append("[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,asplit=2[v1][sc]")
        chains.append("[bg][sc]sidechaincompress=threshold=0.03:ratio=12:attack=10:release=300[duck]")
        labels = ["[v1]", "[duck]"]
    if use_sfx:
        inputs += ["-i", str(sfx_wav)]
        n = 3 if use_music else 2
        chains.append(f"[{n}:a]volume=0.35[sfx]")
        labels.append("[sfx]")
    if len(labels) > 1:
        chains.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0[mix]")
        src = "[mix]"
    else:
        src = labels[0]
    chains.append(f"{src}loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs,
           "-filter_complex", ";".join(chains),
           "-map", "0:v:0", "-map", "[a]", "-c:v", "copy",
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
           "-shortest", "-movflags", "+faststart", str(final)]
    subprocess.run(cmd, check=True)
    
    # ── Cover ──
    make_cover(cover, seed, theme, title, handle, scenes, [s["icon"] for s in scenes], [s["layout"] for s in scenes])
    
    # ── Metadata ──
    meta = {"episode": ep, "slug": slug, "title": title, "duration": round(duration, 3),
            "frames": total, "fps": FPS_GLOBAL, "width": W, "height": H,
            "theme": theme["name"], "mood": mood, "voice": voice,
            "video": str(final), "cover": str(cover), "srt": str(srt),
            "previews": previews, "captions": len(caption_chunks),
            "scenes": [{"idx": s["idx"], "layout": s["layout"], "icon": s["icon"], "start": round(s["start"], 2), "text": s["text"][:80]} for s in scenes],
            "words": len(words)}
    metaj.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    
    print("\n" + "="*52)
    print("  DONE   →", final)
    print("  COVER  →", cover)
    print("  SRT    →", srt)
    print("  META   →", metaj)
    print("="*52)
    
    if os.getenv("KEEP_TMP", "0") != "1":
        for p in (wav, raw_vid, sfx_wav, music_wav):
            try: p.unlink()
            except OSError: pass
        try:
            if not any(tmp.iterdir()): tmp.rmdir()
        except OSError: pass

def main():
    ap = argparse.ArgumentParser(description="The Maybe Loop — 2D Flat Vector Motion Graphics Engine v4.0")
    ap.add_argument("job")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--cover-only", action="store_true")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--ss", type=int, default=None)
    args = ap.parse_args()
    job = json.loads(Path(args.job).read_text(encoding="utf-8"))
    asyncio.run(run(job, args))

if __name__ == "__main__":
    import multiprocessing as mp
    mp.freeze_support()
    main()