#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║  THE MAYBE LOOP — ICONIFY LITERAL SCENE VIDEO ENGINE v6.0          ║
║  Free Iconify 2D flat-vector icons → Full-screen 9:16 scenes       ║
║  Smooth Ken Burns + Fixed Captions + Soft Audio                    ║
╚══════════════════════════════════════════════════════════════════════╝
"""
from __future__ import annotations
import argparse, asyncio, hashlib, json, math, os, random, re, shutil, subprocess, sys, tempfile, time, wave
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from typing import Any
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops, ImageEnhance
try:
    import edge_tts
except Exception:
    edge_tts = None

# Import our new visual generator
from visual_generator import (
    generate_all_scene_visuals,
    apply_ken_burns_animation,
    set_render_size,
    generate_soft_transition_sfx,
    generate_smooth_music_wav,
    ensure_word_spacing,
    build_caption_chunks_fixed,
    WIDTH, HEIGHT,
)

# ─────────────────────────── PATHS / CONFIG ───────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent
ASSETS       = PROJECT_ROOT / "assets"
LOCAL_FONTS  = ASSETS / "fonts"
MUSIC_DIR    = ASSETS / "music"
CACHE_DIR    = PROJECT_ROOT / ".cache"
SCENE_CACHE  = CACHE_DIR / "scenes"
SCENE_CACHE.mkdir(parents=True, exist_ok=True)

# Target: 1080x1920 vertical Shorts @ 30fps
# CI MODE (default): full quality — GitHub Actions runners handle this fine (~3-5 min).
# PHONE MODE: set VIDEO_QUALITY=low for lightweight local testing on weak devices.
if os.getenv("VIDEO_QUALITY", "high").lower() == "low":
    W   = int(os.getenv("VIDEO_WIDTH",  "540"))
    H   = int(os.getenv("VIDEO_HEIGHT", "960"))
    FPS = int(os.getenv("VIDEO_FPS",    "24"))
else:
    W   = int(os.getenv("VIDEO_WIDTH",  "1080"))
    H   = int(os.getenv("VIDEO_HEIGHT", "1920"))
    FPS = int(os.getenv("VIDEO_FPS",    "30"))

# Supersampling
SS_REQUESTED = int(os.getenv("VIDEO_SS", os.getenv("SUPERSAMPLE", "1")))
SS  = SS_REQUESTED
SS_CAPPED = False
if SS > 1 and os.getenv("VIDEO_FORCE_SS", "0") != "1":
    SS = 1
    SS_CAPPED = True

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
    # Keep the Ken Burns / scene compositor in sync with the render target
    try:
        set_render_size(DW, DH)
    except NameError:
        pass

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

# ─────────────────────── SCENE SPLITTING ───────────────────────────

def split_into_micro_scenes(full_text: str, target_count: int = 17) -> list[str]:
    sentences = re.split(r'(?<=[.!?])\s+', full_text.strip())
    sentences = [s.strip() for s in sentences if s.strip()]
    if len(sentences) <= target_count:
        return sentences
    merged = []
    buf = ""
    for s in sentences:
        buf += (" " if buf else "") + s
        if len(buf.split()) >= 8 or s.endswith((".", "!", "?")):
            merged.append(buf)
            buf = ""
    if buf:
        merged.append(buf)
    while len(merged) > target_count + 2:
        best_i, best_len = 0, float('inf')
        for i in range(len(merged) - 1):
            l = len(merged[i]) + len(merged[i + 1])
            if l < best_len:
                best_len, best_i = l, i
        merged[best_i] += " " + merged.pop(best_i + 1)
    return merged[:target_count]

# ─────────────────────────── CAPTIONS ───────────────────────────

def build_word_chunks(words: list[dict], max_chars: int = 28, max_words: int = 4, max_gap: float = 0.45) -> list[dict]:
    """Fixed version with proper word spacing."""
    return build_caption_chunks_fixed(words, max_chars, max_words, max_gap)

# ─────────────────────────── FRAME RENDERING ───────────────────────────

# Background cache (static base without particles)
_BG_BASE_CACHE = {}  # (theme_name, seed) -> base Image

# Worker globals (minimal - only what's needed per frame)
CTX = None
THEME = MOOD = TITLE = HANDLE = TTXT = None
BURN = CTA = TOTAL = 0
FPS_GLOBAL = 30
SCENES = []
CAPTION_CHUNKS = []
SCENE_IMAGE_PATHS = {}  # scene_idx -> image path (lazy load)
CAPTION_LAYOUTS = []
WORDS = []
ENV = ENVV = FW = SPEAK = BLINK = PUNCH = CUME = None
FRAME_SCENE_IDX = None
MEASURE_DRAW = None

# Scene image cache (per worker, LRU)
_SCENE_IMG_CACHE = {}
_MAX_SCENE_CACHE = 8

def _load_scene_image(scene_idx: int) -> Image.Image | None:
    """Lazy load scene image with LRU cache."""
    if scene_idx in _SCENE_IMG_CACHE:
        return _SCENE_IMG_CACHE[scene_idx]
    
    img_path = SCENE_IMAGE_PATHS.get(scene_idx)
    if not img_path or not Path(img_path).exists():
        return None
    
    try:
        img = Image.open(img_path).convert("RGB")
        if img.size != (W, H):
            img = img.resize((W, H), Image.Resampling.LANCZOS)
    except Exception as e:
        print(f"[ENGINE] Failed to load scene image {scene_idx}: {e}")
        return None
    
    # LRU eviction
    if len(_SCENE_IMG_CACHE) >= _MAX_SCENE_CACHE:
        _SCENE_IMG_CACHE.pop(next(iter(_SCENE_IMG_CACHE)))
    
    _SCENE_IMG_CACHE[scene_idx] = img
    return img

def _get_bg_base(theme: dict, seed: str | int) -> Image.Image:
    """Get or create cached static background base (gradient + grid + glow + grain)."""
    key = (theme["name"], hash(str(seed)) & 0x7fffffff)
    if key in _BG_BASE_CACHE:
        return _BG_BASE_CACHE[key]
    
    seed_int = hash(str(seed)) & 0x7fffffff
    
    # Gradient
    gy_1d = np.linspace(0, 1, DH, dtype=np.float32)[:, None]
    gx_1d = np.linspace(0, 1, DW, dtype=np.float32)[None, :]
    yy = gy_1d * 0.7 + gx_1d * 0.3
    yy = yy[:, :, None]
    top = np.array(theme["bg"], np.float32)[None, None, :]
    arr = top * (1 - yy * 0.4) + top * (yy * 0.4)
    
    # Vignette
    gx, gy = np.meshgrid(gx_1d[0], gy_1d[:, 0], indexing='xy')
    cx, cy = DW / 2, DH * 0.35
    dx = (gx * DW - cx) / (DW * 0.6)
    dy = (gy * DH - cy) / (DH * 0.5)
    vignette = 1 - np.clip(dx * dx + dy * dy, 0, 1) * 0.5
    arr *= vignette[:, :, None]
    
    # Static grid base
    grid_x = (np.abs(np.sin(gx * 40)) < 0.003).astype(np.float32)
    grid_y = (np.abs(np.sin(gy * 30)) < 0.003).astype(np.float32)
    grid = ((grid_x + grid_y) > 0).astype(np.float32)[:, :, None]
    grid_color = np.array(theme["grid"], np.float32)[None, None, :] * 0.15
    arr += grid * grid_color
    
    # Accent glow
    d2 = ((gx - 0.5) / 0.4) ** 2 + ((gy - 0.35) / 0.35) ** 2
    glow = np.exp(-d2 * 2.5)[:, :, None] * np.array(theme["accent"], np.float32)[None, None, :] * 0.08
    arr += glow
    
    # Bake film grain into the base
    if GRAIN_ON:
        gn = np.random.default_rng(7).integers(0, 255, (max(2, DH // 2), max(2, DW // 2)), dtype=np.uint8)
        ga = Image.fromarray(gn, "L").resize((DW, DH), Image.Resampling.NEAREST).point(lambda v: 8 if v > 180 else 0)
        arr += np.asarray(ga, dtype=np.float32)[:, :, None]
    
    base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    
    # Limit cache size
    if len(_BG_BASE_CACHE) >= 16:
        _BG_BASE_CACHE.clear()
    _BG_BASE_CACHE[key] = base
    return base

def make_background(theme: dict, seed: str | int, frame_idx: int, total_frames: int) -> Image.Image:
    """Fast background: cached static base + direct particle draw."""
    base = _get_bg_base(theme, seed).copy()
    
    # Draw particles directly on the base (only dynamic part)
    d = ImageDraw.Draw(base, "RGBA")
    rng = random.Random((hash(str(seed)) & 0x7fffffff) + frame_idx)
    for _ in range(14):
        x = rng.randint(0, DW)
        y = rng.randint(0, DH)
        r = rng.randint(max(1, int(S(2))), max(2, int(S(4))))
        a = rng.randint(10, 40)
        c = rng.choice([theme["accent"], theme["accent2"], theme["text"]])
        d.ellipse((x - r * 2, y - r * 2, x + r * 2, y + r * 2), fill=(*c, a // 4))
        d.ellipse((x - r * 1.4, y - r * 1.4, x + r * 1.4, y + r * 1.4), fill=(*c, a // 2))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(*c, a))
    return base

def _init_worker(ctx):
    global CTX, THEME, MOOD, TITLE, HANDLE, TTXT, BURN, CTA, TOTAL, FPS_GLOBAL
    global SCENES, CAPTION_CHUNKS, SCENE_IMAGE_PATHS, CAPTION_LAYOUTS, WORDS
    global ENV, ENVV, FW, SPEAK, BLINK, PUNCH, CUME
    global FRAME_SCENE_IDX, MEASURE_DRAW
    global _SCENE_IMG_CACHE, _BG_BASE_CACHE
    
    CTX = ctx
    _set_geom(ctx["w"], ctx["h"], ctx["ss"])
    _FCACHE.clear(); _FPATH.clear()
    _SCENE_IMG_CACHE.clear()
    _BG_BASE_CACHE.clear()
    
    THEME, MOOD = ctx["theme"], ctx["mood"]
    TITLE, HANDLE = ctx["title"], ctx["handle"]
    BURN, CTA, TOTAL = ctx["burn"], ctx["cta"], ctx["total"]
    FPS_GLOBAL = ctx["fps"]
    ENV, ENVV = ctx["env"], ctx["envv"]
    FW, SPEAK, BLINK, PUNCH, CUME = ctx["fw"], ctx["speak"], ctx["blink"], ctx["punch"], ctx["cume"]
    WORDS = ctx["words"]
    SCENES = ctx["scenes"]
    CAPTION_CHUNKS = ctx["caption_chunks"]
    
    # Store image paths for lazy loading (not the images themselves)
    SCENE_IMAGE_PATHS = {}
    for idx, scene in enumerate(SCENES):
        img_path = scene.get("image_path")
        if img_path and Path(img_path).exists():
            SCENE_IMAGE_PATHS[idx] = img_path
        else:
            SCENE_IMAGE_PATHS[idx] = None
    
    # Pre-compute caption layouts
    MEASURE_DRAW = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    CAPTION_LAYOUTS = [layout_caption_chunk(c) for c in CAPTION_CHUNKS]
    
    # Map frame -> scene index (vectorized)
    FRAME_SCENE_IDX = np.zeros(TOTAL, dtype=np.int32)
    scene_starts = np.array([s["start"] for s in SCENES])
    scene_ends = np.array([s["end"] for s in SCENES])
    frame_times = np.arange(TOTAL) / FPS_GLOBAL
    for j, (st, en) in enumerate(zip(scene_starts, scene_ends)):
        mask = (frame_times >= st) & (frame_times < en)
        FRAME_SCENE_IDX[mask] = j
    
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
    scene_idx = int(FRAME_SCENE_IDX[i])
    scene = SCENES[scene_idx]
    
    scene_prog = clamp((t - scene["start"]) / max(0.001, scene["end"] - scene["start"]), 0, 1)
    trans_in = clamp(scene_prog / 0.15, 0, 1) if scene_prog < 0.15 else 1
    trans_out = clamp((1 - scene_prog) / 0.12, 0, 1) if scene_prog > 0.88 else 1
    visible = trans_in * trans_out
    
    # Get scene base image (pre-composed with icons) - lazy load
    base_img = _load_scene_image(scene_idx)
    
    # Apply Ken Burns animation to the scene
    if base_img is not None:
        # Use a deterministic seed for animation
        anim_seed = hash(f"{scene_idx}-{scene['text'][:20]}") & 0x7fffffff
        img = apply_ken_burns_animation(base_img, scene_prog, scene_idx, anim_seed)
    else:
        # Fallback: plain background
        img = make_background(THEME, scene["bg_seed"], i, TOTAL)
    
    d = ImageDraw.Draw(img, "RGBA")
    
    if BURN:
        render_captions(img, d, i, t, visible)
    
    render_hud(img, d, i, t, e)
    
    if SS == 1:
        return img.tobytes()
    out = img.resize((W, H), Image.Resampling.BOX)
    return out.tobytes()

def render_captions(img, d, i, t, visible):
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
    
    fade = 1.0
    if t < c["start"]: fade = clamp((t - (c["start"] - 0.12)) / 0.12, 0, 1)
    if t > c["show_end"] - 0.14: fade = clamp((c["show_end"] - t) / 0.14, 0, 1)
    fade *= visible
    if fade < 0.05: return
    
    act = -1
    for j, w in enumerate(c["words"]):
        if w["start"] - 0.03 <= t: act = j
    
    pad_x, pad_y = S(28), S(20)
    wid = max(ln["width"] for ln in lay["lines"]) + pad_x * 2
    hei = lay["h"] + pad_y * 2
    bottom = Y(1720)
    left = (DW - wid) / 2
    top = bottom - hei
    
    # Dark translucent pill backdrop
    d.rounded_rectangle((left, top, left + wid, bottom), radius=S(24),
                        fill=(6, 8, 18, int(235 * fade)),
                        outline=(*THEME["accent"], int(180 * fade)), width=LW(3))
    
    # Accent indicator bar at top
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
                # Active word: yellow/cyan highlight with pop animation
                pop = clamp((t - c["words"][wi["i"]]["start"]) / 0.1, 0, 1)
                pop_eased = ease_out_back(pop)
                
                # Highlight pill behind active word
                d.rounded_rectangle((x - S(10), y - lay["lh"] * 0.5, x + wi["w"] + S(10), y + lay["lh"] * 0.5),
                                    radius=S(12), fill=(*THEME["accent"], int(70 * fade)))
                
                # Active word in accent color, bold, slightly raised
                text_at(d, x + wi["w"] / 2, y - S(2) * pop_eased, wi["text"], fa,
                        (*THEME["accent"], int(255 * fade)), "mm", LW(3), (0, 0, 0, int(255 * fade)))
            else:
                # Inactive words: white (spoken) or dim (upcoming)
                col = THEME["text"] if wi["i"] < act else THEME["text_dim"]
                text_at(d, x + wi["w"] / 2, y, wi["text"], fr,
                        (*col, int(255 * fade)), "mm", LW(2), (0, 0, 0, int(220 * fade)))
        y += lay["lh"]

def render_hud(img, d, i, t, energy):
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
    
    if HANDLE:
        text_at(d, DW / 2, Y(155), HANDLE, font(20, True),
                (*THEME["accent"], 230), "mm", LW(2), (0, 0, 0, 200))
    
    prog = i / max(1, TOTAL - 1)
    bar_h = S(10)
    bar_y = DH - bar_h
    d.rectangle((0, bar_y, DW, DH), fill=(12, 15, 28))
    d.rectangle((0, bar_y, DW * prog, DH), fill=THEME["accent"])
    dot_r = S(8)
    dx = DW * prog
    d.ellipse((dx - dot_r, bar_y - dot_r + S(2), dx + dot_r, bar_y + dot_r + S(2)),
              fill=(*THEME["text"], 255), outline=(0, 0, 0, 200), width=LW(2))
    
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

def make_cover(path, seed, theme, title, handle, scenes):
    # Use first scene image if available, otherwise generate placeholder
    bg = make_background(theme, seed, 0, 1)
    img = bg.copy()
    d = ImageDraw.Draw(img, "RGBA")
    
    # Try to use first scene image
    if scenes and scenes[0].get("image_path"):
        try:
            scene_img = Image.open(scenes[0]["image_path"]).convert("RGB")
            if scene_img.size != (W, H):
                scene_img = scene_img.resize((W, H), Image.Resampling.LANCZOS)
            img.paste(scene_img, (0, 0))
        except Exception:
            pass
    
    d2 = ImageDraw.Draw(img, "RGBA")
    
    # Dark gradient bottom
    grad_arr = np.linspace(0, 1, H)[:, None]
    grad_arr = np.clip((grad_arr - 0.5) / 0.3, 0, 1) * 240
    grad = Image.fromarray(grad_arr.astype(np.uint8), "L")
    dark = Image.new("RGB", (W, H), (4, 6, 14))
    img = Image.composite(dark, img, grad.resize((W, H)))
    d2 = ImageDraw.Draw(img, "RGBA")
    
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
    global FPS_GLOBAL, SS_CAPPED, SS_REQUESTED
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg not found in PATH.")
    
    job_ss = int(args.ss or job.get("supersample", SS) or SS)
    eff_ss = job_ss
    if eff_ss > 1 and os.getenv("VIDEO_FORCE_SS", "0") != "1":
        eff_ss = 1
        SS_CAPPED = True
        SS_REQUESTED = job_ss
    _set_geom(job.get("width", W), job.get("height", H), eff_ss)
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
    mood  = "curious"
    handle = str(job.get("handle", "")).strip()
    cta    = bool(job.get("cta", True))
    caps   = job.get("captions") or {}
    
    mp3, wav = tmp / "voice.mp3", tmp / "voice.wav"
    raw_vid = tmp / "video_only.mp4"
    sfx_wav = tmp / "sfx.wav"
    music_wav = tmp / "music.wav"
    final  = out_dir / f"{ep}-{slug}.mp4"
    cover  = out_dir / f"{ep}-cover.jpg"
    srt    = out_dir / f"{ep}-{slug}.srt"
    metaj  = out_dir / f"{ep}-render.json"
    
    print(f"[ENGINE v6.0] {W}x{H}@{FPS_GLOBAL} SS={SS}"
          + (f" (requested {SS_REQUESTED}, CI-fast mode — set VIDEO_FORCE_SS=1 to honour)"
             if SS_CAPPED else "")
          + f" | theme={theme['name']} | target ~55s")
    
    # ─── TTS ───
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
    
    if duration > 65:
        print(f"[ENGINE] WARNING: duration {duration:.1f}s > 65s, truncating")
        duration = 65
        total = int(duration * FPS_GLOBAL)
        env, envv = env[:total], envv[:total]
        words = [w for w in words if w["start"] < duration]
    
    print(f"[ENGINE] audio {duration:.2f}s -> {total} frames, {len(words)} words")
    
    # ─── Ensure proper word spacing in TTS output ───
    for w in words:
        w["word"] = ensure_word_spacing(w["word"])
    
    fw, speak, wi = [], [], 0
    for i in range(total):
        t = i / FPS_GLOBAL
        while wi + 1 < len(words) and words[wi + 1]["start"] <= t: wi += 1
        fw.append(wi if words else -1)
        if words:
            w = words[wi]
            speak.append(1 if w["start"] - 0.04 <= t <= w["end"] + 0.05 else 0)
        else: speak.append(0)
    
    # ─── Scene splitting ───
    target_scenes = max(15, min(20, int(duration / 3.0)))
    scene_texts = split_into_micro_scenes(full, target_scenes)
    
    scene_bounds = []
    for i, st in enumerate(scene_texts):
        start_t = i * duration / len(scene_texts)
        end_t = (i + 1) * duration / len(scene_texts)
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
    
    for i in range(len(scene_bounds) - 1):
        mid = (scene_bounds[i][1] + scene_bounds[i + 1][0]) / 2
        scene_bounds[i] = (scene_bounds[i][0], mid)
        scene_bounds[i + 1] = (mid, scene_bounds[i + 1][1])
    scene_bounds[-1] = (scene_bounds[-1][0], duration)
    
    # ─── Scene metadata (layout, etc.) ───
    scenes = []
    for i, (st, (sc_start, sc_end)) in enumerate(zip(scene_texts, scene_bounds)):
        text_lower = st.lower()
        
        # Determine layout
        layout = "hero"
        if re.search(r'\d+(?:\.\d+)?%|\$\d+|\d+[km]?\b', text_lower) and ("percent" in text_lower or "%" in st or "$" in st or "million" in text_lower or "billion" in text_lower or "thousand" in text_lower):
            layout = "stat"
        elif any(w in text_lower for w in ["vs", "versus", "compare", "difference", "left", "right", "myth", "fact", "before", "after", "then", "now", "old", "new", "wrong", "right", "truth", "lie"]):
            layout = "split"
        
        words_in_scene = [w for w in words if sc_start <= w["start"] < sc_end]
        label = ""
        if words_in_scene:
            candidates = [w["word"] for w in words_in_scene if len(w["word"]) > 3]
            if candidates:
                label = max(candidates, key=len)[:14]
        
        stat_text, stat_label = "", ""
        if layout == "stat":
            nums = re.findall(r'\d+(?:\.\d+)?%?|\$\d+(?:[,.]\d+)?', st)
            if nums:
                stat_text = nums[0]
                stat_label = "percent" if "%" in stat_text else "value"
            else:
                stat_text = "100%"
                stat_label = "increase"
        
        left_label, right_label = "MYTH", "FACT"
        if layout == "split":
            if "myth" in text_lower and "fact" in text_lower:
                left_label, right_label = "MYTH", "FACT"
            elif "before" in text_lower and "after" in text_lower:
                left_label, right_label = "BEFORE", "AFTER"
            elif "old" in text_lower and "new" in text_lower:
                left_label, right_label = "OLD", "NEW"
            elif "wrong" in text_lower and "right" in text_lower:
                left_label, right_label = "WRONG", "RIGHT"
            else:
                left_label, right_label = "THEN", "NOW"
        
        scenes.append({
            "idx": i,
            "text": st,
            "start": sc_start,
            "end": sc_end,
            "layout": layout,
            "label": label,
            "stat_text": stat_text,
            "stat_label": stat_label,
            "left_label": left_label,
            "right_label": right_label,
            "phase": rng.random() * 6.28,
            "bg_seed": rng.randrange(10000),
        })
    
    print(f"[ENGINE] scenes: {len(scenes)} -> " + ", ".join(f"{s['layout']}@{s['start']:.1f}s: {s['text'][:50]}..." for s in scenes))
    
    # ─── Generate scene visuals (Iconify → composed scenes) ───
    print("[ENGINE] Generating literal scene illustrations via Iconify...")
    base_seed = rng.randrange(100000)
    scene_base_images = generate_all_scene_visuals(
        scene_texts=[s["text"] for s in scenes],
        theme=theme,
        base_seed=base_seed,
        width=DW,
        height=DH
    )
    
    # Save scene base images to temp directory and attach paths
    for i, (scene, img) in enumerate(zip(scenes, scene_base_images)):
        img_path = tmp / f"scene_{i:02d}.png"
        img.save(img_path, "PNG", optimize=True)
        scene["image_path"] = str(img_path)
    
    # ─── Caption chunks ───
    caption_chunks = build_word_chunks(words, int(caps.get("maxChars", 28)), int(caps.get("maxWords", 4)))
    
    # ─── Blink / punch / cume ───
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
    
    ctx = {
        "w": W, "h": H, "ss": SS, "fps": FPS_GLOBAL,
        "theme": theme, "mood": mood, "title": title, "handle": handle,
        "cta": cta, "burn": bool(caps.get("burn", True)), "total": total,
        "env": env, "envv": envv, "fw": fw, "speak": speak,
        "blink": bytes(blink), "punch": punch, "cume": cume, "words": words,
        "scenes": scenes, "caption_chunks": caption_chunks,
    }
    
    _init_worker(ctx)
    
    # ─── Write SRT ───
    def srt_ts(t):
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    with open(srt, "w", encoding="utf-8") as f:
        for i, c in enumerate(caption_chunks, 1):
            txt = " ".join(w["word"] for w in c["words"])
            f.write(f"{i}\n{srt_ts(c['start'])} --> {srt_ts(max(c['end'], c['start']+0.4))}\n{txt}\n\n")
    
    if args.cover_only:
        make_cover(cover, seed, theme, title, handle, scenes)
        print("[ENGINE] cover ->", cover); return
    
    # ─── Previews ───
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
        make_cover(cover, seed, theme, title, handle, scenes)
        print("[ENGINE] preview frames ->", ", ".join(previews)); return
    
    # ─── Render video frames ───
    # CI (high quality): multi-worker, capped at 4 for GH Actions runners.
    # PHONE MODE (VIDEO_QUALITY=low): single worker to avoid CPU overload.
    workers = args.workers if args.workers is not None else int(os.getenv("RENDER_WORKERS", "0"))
    if workers <= 0:
        if os.getenv("VIDEO_QUALITY", "high").lower() == "low":
            workers = 1
        else:
            workers = max(1, min(4, (os.cpu_count() or 2) - 1))
    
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
            chunksize = max(1, total // (workers * 4))
            with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker, initargs=(ctx,)) as ex:
                for i, data in enumerate(ex.map(_render_frame_bytes, range(total), chunksize=chunksize)):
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
    
    # ─── Soft SFX & Smooth Music ───
    use_sfx = bool(job.get("sfx", True)) and os.getenv("VIDEO_SFX", "1") == "1"
    if use_sfx:
        sfx_events = [{"start": s["start"], "type": "scene_change"} for s in scenes[1:]]
        generate_soft_transition_sfx(sfx_events, duration, sfx_wav)
    
    use_music = bool(job.get("music", True))
    if use_music:
        generate_smooth_music_wav(duration, music_wav, rng.randrange(100000))
    
    # ─── Final audio mix ───
    inputs = ["-i", str(raw_vid), "-i", str(mp3)]
    chains, labels = [], ["[1:a]"]
    if use_music:
        inputs += ["-i", str(music_wav)]
        chains.append("[2:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume=0.08[bg]")
        chains.append("[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,asplit=2[v1][sc]")
        chains.append("[bg][sc]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=500[duck]")
        labels = ["[v1]", "[duck]"]
    if use_sfx:
        inputs += ["-i", str(sfx_wav)]
        n = 3 if use_music else 2
        chains.append(f"[{n}:a]volume=0.25[sfx]")
        labels.append("[sfx]")
    if len(labels) > 1:
        chains.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0[mix]")
        src = "[mix]"
    else:
        src = labels[0]
    chains.append(f"{src}loudnorm=I=-16:TP=-1.5:LRA=11[a]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs,
           "-filter_complex", ";".join(chains),
           "-map", "0:v:0", "-map", "[a]", "-c:v", "copy",
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
           "-shortest", "-movflags", "+faststart", str(final)]
    subprocess.run(cmd, check=True)
    
    make_cover(cover, seed, theme, title, handle, scenes)
    
    meta = {"episode": ep, "slug": slug, "title": title, "duration": round(duration, 3),
            "frames": total, "fps": FPS_GLOBAL, "width": W, "height": H,
            "theme": theme["name"], "mood": mood, "voice": voice,
            "video": str(final), "cover": str(cover), "srt": str(srt),
            "previews": previews, "captions": len(caption_chunks),
            "scenes": [{"idx": s["idx"], "layout": s["layout"], "start": round(s["start"], 2), "text": s["text"][:80]} for s in scenes],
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
    ap = argparse.ArgumentParser(description="The Maybe Loop — Iconify Literal Scene Video Engine v6.0")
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