#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║  THE MAYBE LOOP — VISUAL SYSTEM v7 "MOTION"                          ║
║  Script-synced animated scenes for 9:16 Shorts.                      ║
║   • icon pops exactly when its keyword word is spoken (TTS timings)  ║
║   • big keyword text + animated stat counters                        ║
║   • layouts: hook / hero / stat / vs / process / payoff              ║
║   • whip-slide & zoom-swap transitions, parallax bg, live particles  ║
║   • offline-safe: Iconify icons online, styled glyph tiles offline   ║
║  All per-frame math is STATELESS → multiprocessing-safe for CI.      ║
╚══════════════════════════════════════════════════════════════════════╝
"""
from __future__ import annotations
import io
import json
import math
import os
import random
import re
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

# ─────────────────────────── GEOMETRY ───────────────────────────
DESIGN_W, DESIGN_H = 1080.0, 1920.0
W = H = 0
SS = 1
DW = DH = 0
SC = 1.0
OX = OY = 0.0

def set_size(w: int, h: int, ss: int = 1):
    global W, H, SS, DW, DH, SC, OX, OY
    W, H, SS = int(w), int(h), max(1, int(ss))
    DW, DH = W * SS, H * SS
    SC = min(DW / DESIGN_W, DH / DESIGN_H)
    OX = (DW - DESIGN_W * SC) / 2.0
    OY = (DH - DESIGN_H * SC) / 2.0
    _fcache.clear(); _fpath.clear(); _shadow_cache.clear()

def S(v):  return v * SC
def X(x):  return OX + x * SC
def Y(y):  return OY + y * SC
def LW(v): return max(1, int(round(v * SC)))

# ─────────────────────────── EASING ───────────────────────────
def clamp(v, lo, hi): return lo if v < lo else hi if v > hi else v
def mix(a, b, t): return a + (b - a) * t
def ease_out_cubic(t):  t = clamp(t, 0, 1); return 1 - (1 - t) ** 3
def ease_in_out(t):     t = clamp(t, 0, 1); return 4*t*t*t if t < .5 else 1 - ((-2*t + 2) ** 3) / 2
def ease_out_back(t):
    t = clamp(t, 0, 1); c1 = 1.70158
    return 1 + (c1 + 1) * (t - 1) ** 3 + c1 * (t - 1) ** 2
def ease_out_expo(t):
    t = clamp(t, 0, 1)
    return 1 if t >= 1 else 1 - (2 ** (-10 * t))
def pingpong(t):
    t = t % 2.0
    return 2 * t if t < 1 else 2 - 2 * t

# ─────────────────────────── THEMES ───────────────────────────
THEMES = {
    "box-world": {
        "bg_top": (10, 12, 24), "bg_bot": (6, 7, 16),
        "grid": (66, 90, 160), "glow": (60, 160, 255),
        "accents": [(70, 205, 255), (125, 140, 255), (60, 230, 200)],
        "accent2": (255, 190, 70),
        "text": (242, 246, 255), "dim": (152, 164, 192),
    },
    "box-world neon": {
        "bg_top": (18, 7, 30), "bg_bot": (8, 3, 15),
        "grid": (140, 70, 220), "glow": (225, 60, 225),
        "accents": [(255, 75, 210), (150, 95, 255), (255, 125, 95)],
        "accent2": (70, 255, 210),
        "text": (255, 250, 255), "dim": (205, 175, 240),
    },
    "box-world chapters": {
        "bg_top": (8, 17, 19), "bg_bot": (4, 10, 12),
        "grid": (60, 150, 120), "glow": (50, 210, 150),
        "accents": [(75, 230, 160), (125, 220, 95), (85, 200, 255)],
        "accent2": (255, 180, 60),
        "text": (240, 252, 246), "dim": (152, 188, 172),
    },
    "sunset pop": {
        "bg_top": (32, 13, 9), "bg_bot": (13, 6, 11),
        "grid": (190, 90, 60), "glow": (255, 125, 65),
        "accents": [(255, 145, 75), (255, 95, 125), (255, 200, 95)],
        "accent2": (125, 200, 255),
        "text": (255, 245, 237), "dim": (212, 165, 145),
    },
    "midnight ink": {
        "bg_top": (7, 9, 15), "bg_bot": (3, 4, 10),
        "grid": (80, 100, 150), "glow": (135, 165, 255),
        "accents": [(165, 185, 255), (115, 220, 255), (238, 238, 255)],
        "accent2": (255, 125, 145),
        "text": (240, 244, 252), "dim": (145, 155, 182),
    },
}
STYLE_MAP = {
    "neon": "box-world neon", "dark": "box-world", "clean": "box-world",
    "minimal": "box-world", "purple": "box-world neon", "bold": "box-world neon",
    "warm": "sunset pop", "green": "box-world chapters", "tech": "box-world",
    "chapters": "box-world chapters", "progress": "box-world chapters",
    "sunset": "sunset pop", "ink": "midnight ink", "mono": "midnight ink",
}

def pick_theme(job, rng):
    name = str(job.get("theme") or "").strip().lower()
    if not name:
        name = STYLE_MAP.get(str(job.get("style") or "").strip().lower(), "")
    if name in THEMES:
        return THEMES[name]
    st = str(job.get("style") or "").strip().lower()
    if st:
        return list(THEMES.values())[sum(ord(c) for c in st) % len(THEMES)]
    return rng.choice(list(THEMES.values()))

def scene_accent(theme, scene_idx):
    return theme["accents"][scene_idx % len(theme["accents"])]

def shade3(c, f):
    return tuple(int(clamp(v * f, 0, 255)) for v in c[:3])

# ─────────────────────────── FONTS ───────────────────────────
LOCAL_FONTS = Path(__file__).resolve().parent / "assets" / "fonts"
_FONT_FILES = {
    "black": ["Inter_24pt-Black.ttf", "Inter_18pt-Black.ttf"],
    "xbold": ["Inter_24pt-ExtraBold.ttf", "Inter_18pt-ExtraBold.ttf"],
    "bold":  ["Inter_24pt-Bold.ttf", "Inter_18pt-Bold.ttf"],
    "semi":  ["Inter_24pt-SemiBold.ttf", "Inter_18pt-SemiBold.ttf"],
    "med":   ["Inter_24pt-Medium.ttf", "Inter_18pt-Medium.ttf"],
    "reg":   ["Inter_24pt-Regular.ttf", "Inter_18pt-Regular.ttf"],
}
_SYS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"]
_fpath, _fcache = {}, {}
_measure = None

def _resolve_font(style):
    if style in _fpath: return _fpath[style]
    found = None
    for n in _FONT_FILES.get(style, _FONT_FILES["bold"]):
        p = LOCAL_FONTS / n
        if p.exists(): found = str(p); break
    if not found:
        for p in _SYS:
            if os.path.exists(p): found = p; break
    _fpath[style] = found
    return found

def font(px_design, style="bold"):
    px = max(8, int(round(px_design * SC)))
    key = (style, px)
    if key in _fcache: return _fcache[key]
    path = _resolve_font(style)
    f = None
    if path:
        try: f = ImageFont.truetype(path, px)
        except Exception: f = None
    if f is None:
        try: f = ImageFont.load_default(size=px)
        except TypeError: f = ImageFont.load_default()
    _fcache[key] = f
    return f

def measure():
    global _measure
    if _measure is None:
        _measure = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    return _measure

def tw(text, f):
    try: return float(measure().textlength(text, font=f))
    except Exception: return float(len(text)) * 10 * SC

def draw_text(d, x, y, text, f, fill, anchor="mm", stroke=0, stroke_fill=(0, 0, 0, 255)):
    try:
        d.text((x, y), text, font=f, fill=fill, anchor=anchor,
               stroke_width=int(stroke), stroke_fill=stroke_fill)
    except Exception:
        d.text((x, y), text, font=f, fill=fill)

def wrap_text(text, f, max_w):
    lines, cur = [], ""
    for w_ in text.split():
        trial = (cur + " " + w_).strip()
        if cur and tw(trial, f) > max_w:
            lines.append(cur); cur = w_
        else:
            cur = trial
    if cur: lines.append(cur)
    return lines or [""]

def fit_size(text, style, max_w_design, max_px, min_px=40):
    """Largest design-px font size so text width fits max_w_design."""
    for size in range(int(max_px), int(min_px) - 1, -6):
        if tw(text, font(size, style)) <= max_w_design * SC:
            return size
    return int(min_px)

# ─────────────────────────── ICONS ───────────────────────────
ICON_CACHE = Path(__file__).resolve().parent / ".cache" / "icons2"
ICON_CACHE.mkdir(parents=True, exist_ok=True)
ICONIFY_TIMEOUT = int(os.getenv("ICONIFY_TIMEOUT", "6"))
ICONIFY_ON = os.getenv("ICONIFY_OFFLINE", "0") != "1"
_FLAT_SETS = ("noto", "fluent-emoji-flat", "twemoji")
_search_mem: dict = {}

CONCEPTS = {
    "fridge": "refrigerator", "refrigerator": "refrigerator", "freezer": "snowflake",
    "microwave": "microwave", "oven": "oven", "kitchen": "cooking-pot", "stove": "stove",
    "food": "plate-of-food", "meal": "plate-of-food", "pizza": "pizza", "burger": "hamburger",
    "egg": "egg", "bread": "bread-toast", "fruit": "apple", "apple": "apple",
    "coffee": "coffee", "tea": "tea-cup", "water": "glass-water", "milk": "milk",
    "juice": "juice", "drink": "soda-can", "sugar": "sugar-cube", "salt": "salt-shaker",
    "light": "light-bulb", "bulb": "light-bulb", "lamp": "desk-lamp", "switch": "toggle-switch",
    "plug": "power-plug", "battery": "battery-charging", "power": "power", "bolt": "lightning-bolt",
    "electric": "lightning-bolt", "circuit": "circuit-board", "wire": "cable",
    "phone": "mobile-phone", "smartphone": "mobile-phone", "screen": "smartphone-screen",
    "computer": "laptop", "laptop": "laptop", "tv": "television", "remote": "remote-control",
    "camera": "camera", "photo": "framed-picture", "video": "video-camera", "movie": "clapper-board",
    "music": "musical-note", "song": "musical-note", "headphone": "headphone",
    "speaker": "speaker", "mic": "studio-microphone", "sound": "loudspeaker",
    "internet": "internet", "wifi": "wifi", "signal": "signal", "network": "network",
    "server": "server", "cloud": "cloud", "data": "database", "password": "password",
    "robot": "robot", "ai": "robotic-arm", "chip": "chip", "code": "programming",
    "app": "application-window", "download": "download", "upload": "upload",
    "brain": "brain", "mind": "brain", "think": "thought-bubble", "memory": "brain",
    "idea": "idea", "neuron": "neuron", "nerve": "neuron", "logic": "puzzle-piece",
    "science": "test-tube", "lab": "test-tube", "experiment": "test-tube", "atom": "atom",
    "dna": "dna", "cell": "petri-dish", "germ": "germ", "virus": "virus", "bacteria": "germ",
    "microscope": "microscope", "magnet": "magnet", "gravity": "earth",
    "heart": "heart", "blood": "drop-of-blood", "lung": "lungs", "bone": "bone",
    "muscle": "flexed-biceps", "doctor": "doctor", "medicine": "pill", "pill": "pill",
    "vaccine": "syringe", "hospital": "hospital", "fever": "thermometer",
    "sleep": "sleeping-face", "dream": "dream", "tired": "sleeping-face", "snore": "zzz",
    "eye": "eye", "ear": "ear", "nose": "nose", "smell": "nose", "taste": "mouth",
    "tongue": "mouth", "skin": "hand", "hair": "hair-cut", "nail": "nail-polish",
    "tooth": "tooth", "teeth": "tooth", "smile": "grinning-face", "laugh": "rolling-on-the-floor-laughing",
    "cry": "crying-face", "angry": "angry-face", "fear": "fearful-face", "happy": "grinning-face",
    "stress": "head-side-virus", "mood": "smiling-face", "face": "smiling-face",
    "walk": "person-walking", "run": "person-running", "swim": "person-swimming",
    "gym": "gym", "strong": "flexed-biceps", "exercise": "exercise", "yoga": "lotus",
    "stretch": "stretch", "breathe": "wind-face", "sneeze": "sneezing-face", "yawn": "sleeping-face",
    "home": "house", "house": "house", "door": "door", "window": "window",
    "doorbell": "door-hinged", "key": "key", "lock": "locked", "bed": "bed", "chair": "chair",
    "table": "table", "mirror": "mirror-ball", "clock": "alarm-clock", "time": "alarm-clock",
    "alarm": "alarm-clock", "timer": "stopwatch", "calendar": "calendar", "watch": "wristwatch",
    "night": "crescent-moon", "day": "sun", "sun": "sun", "moon": "crescent-moon",
    "star": "star", "clouds": "cloud", "rain": "cloud-with-rain", "snow": "snowflake",
    "storm": "cloud-with-lightning", "wind": "wind-face", "fire": "fire", "flame": "fire",
    "smoke": "fog", "ice": "snowflake", "rainbow": "rainbow",
    "money": "money-bag", "dollar": "money-bag", "coin": "coin", "cash": "money-bag",
    "bank": "bank", "card": "credit-card", "wallet": "wallet", "price": "price-tag",
    "shop": "department-store", "store": "department-store", "cart": "shopping-cart",
    "market": "grocery-store", "buy": "shopping-cart", "sell": "money-bag", "rich": "money-bag",
    "car": "car", "bus": "bus", "train": "train", "plane": "airplane", "bike": "bicycle",
    "traffic": "traffic-light", "road": "road", "fuel": "fuel-pump", "gas": "fuel-pump",
    "tire": "tire", "engine": "engine", "wheel": "tire", "helmet": "helmet",
    "school": "school", "book": "open-book", "read": "open-book", "write": "pen",
    "pen": "pen", "pencil": "pencil", "paper": "page", "note": "note",
    "math": "abacus", "calculator": "calculator", "learn": "graduation-cap",
    "call": "phone-receiver", "message": "speech-bubble", "chat": "speech-bubble",
    "email": "email", "mail": "email", "bell": "bell", "notification": "bell",
    "person": "person", "people": "people-holding-hands", "crowd": "crowd", "team": "team",
    "baby": "baby", "child": "child", "family": "family", "hand": "hand",
    "finger": "hand-with-fingers-splayed", "thumb": "thumbs-up", "palm": "hand",
    "plant": "potted-plant", "tree": "deciduous-tree", "flower": "blossom", "leaf": "leaf",
    "seed": "seedling", "garden": "potted-plant", "grass": "leaf",
    "dog": "dog", "cat": "cat", "bird": "bird", "fish": "fish", "bee": "honeybee",
    "ant": "ant", "insect": "ant", "lion": "lion", "elephant": "elephant", "shark": "shark",
    "ocean": "water-wave", "sea": "water-wave", "wave": "water-wave", "river": "water-wave",
    "lake": "water-wave", "mountain": "mountain", "hill": "mountain", "desert": "desert",
    "forest": "evergreen-tree", "space": "ringed-planet", "planet": "ringed-planet",
    "earth": "earth", "rocket": "rocket", "astronaut": "astronaut", "satellite": "satellite",
    "city": "cityscape", "building": "office-building", "bridge": "bridge",
    "elevator": "elevator", "stairs": "staircase", "tower": "tokyo-tower",
    "shower": "shower", "bath": "bathtub", "soap": "soap", "towel": "towel",
    "toilet": "toilet", "brush": "toothbrush", "glasses": "glasses", "shoe": "athletic-shoe",
    "shirt": "t-shirt", "hat": "top-hat", "bag": "shopping-bag", "umbrella": "closed-umbrella",
    "bottle": "water-bottle", "cup": "cup-with-straw", "glass": "cup-with-straw",
    "spoon": "spoon", "fork": "fork-and-knife", "knife": "kitchen-knife",
    "pan": "frying-pan", "pot": "cooking-pot", "kettle": "teapot", "toaster": "toaster",
    "blender": "blender", "fan": "electric-fan", "ac": "air-conditioner",
    "vacuum": "vacuum", "washing": "washing-machine", "iron": "iron",
    "scissors": "scissors", "tape": "tape", "glue": "glue", "hammer": "hammer",
    "wrench": "wrench", "tool": "wrench", "ladder": "ladder", "cable": "cable-plug",
    "usb": "usb", "bluetooth": "bluetooth", "gps": "world-map", "map": "world-map",
    "compass": "compass", "weather": "sun-behind-cloud", "forecast": "sun-behind-cloud",
    "solar": "solar-panel", "energy": "high-voltage", "recycle": "recycling-symbol",
    "trash": "wastebasket", "waste": "wastebasket", "noise": "loudsound",
    "echo": "loudsound", "radar": "radar", "laser": "laser-beam", "lens": "camera-lens",
    "prism": "prism", "color": "palette", "paint": "paintbrush", "art": "palette",
    "game": "video-game", "controller": "game-controller", "play": "play-button",
    "pause": "pause-button", "trophy": "trophy", "win": "trophy", "medal": "medal",
    "crown": "crown", "gift": "gift", "party": "party-popper", "cake": "birthday-cake",
    "birthday": "birthday-cake", "love": "heart", "kiss": "heart", "hug": "hug",
    "friend": "friends", "wedding": "wedding", "ring": "ring",
    "smoke-detector": "fire-extinguisher", "alarm2": "police-car-light", "siren": "police-car-light",
}

STOPWORDS = set("""a an the and or but if then than that this these those there here it its
is are was were be been being am do does did done have has had having i you he she we they
them his her their our your my me him us who whom which what when where why how not no yes
so just only very really quite also too more most much many some any each every all both
few other another such own same can could should would may might must will shall
to of in on for with at by from up about into over after before between out against
during without within along across behind beyond plus via per as onto off above below
again further once because while until though although even ever never always often
get got go goes going gone make made makes making take took taken takes taking see saw seen
know knew known think thought want wanted need needed like likes liked your you're it's
don't doesn't didn't won't can't isn't aren't wasn't weren't
""".split())

NUMBER_RE = re.compile(r"\$\s?\d[\d,.]*|\d+(?:[.,]\d+)?\s?(?:%|percent|x|times|k\b|billion|million|thousand|hour|hours|day|days|year|years|minute|minutes|second|seconds|°f|°c)", re.I)

def extract_visuals(text: str):
    """(concept, number, label_pair) for a narration line."""
    low = " " + re.sub(r"[^a-z0-9\s'$%.,]", " ", text.lower()) + " "
    concept, best = None, 0
    for kw in CONCEPTS:
        if len(kw) > best and re.search(rf"\b{re.escape(kw)}\b", low):
            concept, best = kw, len(kw)
    if concept is None:
        cands = [t for t in low.split() if len(t) > 3 and t not in STOPWORDS]
        if cands:
            concept = max(cands, key=len)
    m = NUMBER_RE.search(text)
    number = m.group(0).strip() if m else None
    pair = None
    tl = low
    for a, b in (("myth", "fact"), ("before", "after"), ("old", "new"), ("wrong", "right")):
        if a in tl and b in tl:
            pair = (a.upper(), b.upper()); break
    return concept, number, pair

def _iconify_search(term):
    q = urllib.parse.quote(term)
    url = f"https://api.iconify.design/search?query={q}&limit=8"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 maybe-loop"})
        with urllib.request.urlopen(req, timeout=ICONIFY_TIMEOUT) as r:
            data = json.loads(r.read().decode("utf-8"))
        return [i for i in data.get("icons", []) if isinstance(i, str) and ":" in i]
    except Exception:
        return []

def search_chain(term):
    key = f"s::{term}"
    if key in _search_mem: return _search_mem[key]
    icons = _iconify_search(term) if ICONIFY_ON else []
    icons.sort(key=lambda s: (0 if s.split(":")[0] in _FLAT_SETS else 1))
    _search_mem[key] = icons
    return icons

def fetch_icon(icon_str, size):
    prefix, name = icon_str.split(":", 1)
    cache = ICON_CACHE / f"{prefix}__{name}__{size}.png"
    if cache.exists():
        try: return Image.open(cache).convert("RGBA")
        except Exception: pass
    try:
        url = f"https://api.iconify.design/{prefix}/{name}.svg?height={size}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 maybe-loop"})
        with urllib.request.urlopen(req, timeout=ICONIFY_TIMEOUT) as r:
            svg = r.read()
        import cairosvg
        png = cairosvg.svg2png(bytestring=svg, output_width=size, output_height=size,
                               background_color="transparent")
        img = Image.open(io.BytesIO(png)).convert("RGBA")
        img.save(cache, "PNG", optimize=True)
        return img
    except Exception:
        return None

def get_icon_sprite(concept, size_px, scene_idx=0, tint=None):
    """RGBA sprite ≈ size_px tall for a concept. Iconify → styled glyph tile fallback."""
    size_px = max(48, int(size_px))
    if ICONIFY_ON and concept:
        term = CONCEPTS.get(concept)
        if term:
            for icon_str in search_chain(term):
                img = fetch_icon(icon_str, size_px)
                if img is not None and img.getbbox():
                    bb = img.getbbox()
                    if bb: img = img.crop(bb)
                    return img
    return glyph_tile(concept, size_px, scene_idx, tint)

# ───────────── glyph tiles (offline fallback — app-icon style) ─────────────
def glyph_tile(concept, size, scene_idx=0, tint=None):
    size = max(48, int(size))
    accent = tint or (70, 205, 255)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    # gradient rounded-square tile
    grad = np.zeros((size, size, 4), np.uint8)
    top = np.array(shade3(accent, 0.62), np.float32)
    bot = np.array(shade3(accent, 1.05), np.float32)
    t = np.linspace(0, 1, size, dtype=np.float32)[:, None]
    col = top[None, :] * (1 - t) + bot[None, :] * t
    grad[:, :, :3] = np.repeat(col[:, None, :], size, axis=1).astype(np.uint8)
    grad[:, :, 3] = 255
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=int(size * 0.235), fill=255)
    img.paste(Image.fromarray(grad, "RGBA"), (0, 0), mask)
    # subtle top shine
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle((int(size*0.08), int(size*0.06), int(size*0.92), int(size*0.30)),
                        radius=int(size*0.10), fill=(255, 255, 255, 26))
    # glyph
    pad = int(size * 0.16)
    inner = size - pad * 2
    white = (255, 255, 255, 244)
    soft = (255, 255, 255, 120)
    bg = shade3(accent, 0.82)          # color used to "punch" holes (moon etc.)
    _draw_glyph(d, concept, pad, pad, inner, white, soft, bg)
    return img

def _draw_glyph(d, concept, ox, oy, s, fill, soft, bg):
    c = ox + s / 2
    cy = oy + s / 2
    r = s * 0.40
    name = concept or "sparkle"
    def line(x1, y1, x2, y2, w, col=None):
        d.line((c + x1, cy + y1, c + x2, cy + y2), fill=col or fill, width=max(2, int(w)))
    if name in ("bulb", "idea", "light", "light-bulb"):
        d.ellipse((c-r*0.7, cy-r*0.95, c+r*0.7, cy+r*0.45), fill=fill)
        d.rounded_rectangle((c-r*0.28, cy+r*0.35, c+r*0.28, cy+r*0.85), radius=s*0.04, fill=fill)
        for a in (-1.4, -0.7, 0, 0.7, 1.4):
            line(r*math.sin(a)*0.95, -r*1.05 + r*0.3*math.cos(a) - r*0.25,
                 r*math.sin(a)*1.35, -r*1.45 + r*0.3*math.cos(a), s*0.05, soft)
    elif name in ("heart", "love"):
        d.polygon([(c, cy+r*0.75), (c-r*0.98, cy-r*0.15), (c-r*0.55, cy-r*0.85),
                   (c, cy-r*0.25), (c+r*0.55, cy-r*0.85), (c+r*0.98, cy-r*0.15)], fill=fill)
    elif name in ("fridge", "refrigerator", "freezer"):
        d.rounded_rectangle((c-r*0.62, cy-r, c+r*0.62, cy+r), radius=s*0.06, fill=fill)
        line(-r*0.62, -r*0.25, r*0.62, -r*0.25, s*0.045, (30, 40, 70, 220))
        line(-r*0.34, -r*0.75, -r*0.34, -r*0.45, s*0.045, (30, 40, 70, 220))
        line(-r*0.34, -r*0.05, -r*0.34, r*0.35, s*0.045, (30, 40, 70, 220))
    elif name in ("phone", "mobile", "smartphone"):
        d.rounded_rectangle((c-r*0.52, cy-r, c+r*0.52, cy+r), radius=s*0.09, fill=fill)
        d.ellipse((c-s*0.035, cy+r*0.62, c+s*0.035, cy+r*0.62+s*0.07), fill=(30, 40, 70, 220))
    elif name in ("clock", "time", "watch", "timer", "alarm"):
        d.ellipse((c-r, cy-r, c+r, cy+r), outline=fill, width=max(3, int(s*0.07)))
        line(0, 0, 0, -r*0.62, s*0.055)
        line(0, 0, r*0.45, r*0.2, s*0.055)
    elif name in ("money", "dollar", "coin", "cash", "price", "rich"):
        d.ellipse((c-r, cy-r, c+r, cy+r), fill=fill)
        try:
            f_ = font(52, "black")
            d.text((c, cy), "$", font=f_, fill=(24, 34, 64, 235), anchor="mm")
        except Exception: pass
    elif name in ("brain", "mind", "memory", "neuron", "think"):
        d.ellipse((c-r, cy-r*0.72, c+r*0.05, cy+r*0.72), fill=fill)
        d.ellipse((c-r*0.05, cy-r*0.72, c+r, cy+r*0.72), fill=fill)
        for dy in (-0.35, 0.05, 0.45):
            d.arc((c-r*0.8, cy+r*dy-r*0.3, c+r*0.8, cy+r*dy+r*0.3), 15, 165, fill=(30, 40, 70, 200), width=max(2, int(s*0.045)))
    elif name in ("fire", "flame", "burn", "smoke"):
        d.polygon([(c, cy-r), (c+r*0.62, cy+r*0.12), (c+r*0.3, cy+r*0.72), (c, cy+r),
                   (c-r*0.3, cy+r*0.72), (c-r*0.62, cy+r*0.12)], fill=fill)
        d.ellipse((c-r*0.26, cy-r*0.05, c+r*0.26, cy+r*0.55), fill=(255, 235, 150, 220))
    elif name in ("water", "drop", "blood", "rain"):
        d.polygon([(c, cy-r), (c+r*0.68, cy+r*0.22), (c, cy+r), (c-r*0.68, cy+r*0.22)], fill=fill)
        d.ellipse((c-r*0.2, cy-r*0.05, c+r*0.08, cy+r*0.28), fill=(255, 255, 255, 110))
    elif name in ("sun", "day", "solar", "forecast"):
        d.ellipse((c-r*0.55, cy-r*0.55, c+r*0.55, cy+r*0.55), fill=fill)
        for i in range(8):
            a = i * math.pi / 4
            line(r*math.cos(a)*0.8, r*math.sin(a)*0.8,
                 r*math.cos(a)*1.15, r*math.sin(a)*1.15, s*0.05, soft)
    elif name in ("moon", "night", "sleep", "dream", "tired", "snore"):
        d.ellipse((c-r, cy-r, c+r, cy+r), fill=fill)
        d.ellipse((c-r*0.1-r*0.85, cy-r*1.2, c+r*0.9-r*0.85, cy+r*0.8), fill=(*bg, 255))
    elif name in ("star", "win", "trophy", "medal", "crown"):
        pts = []
        for i in range(10):
            rr = r if i % 2 == 0 else r*0.45
            a = -math.pi/2 + i*math.pi/5
            pts.append((c + rr*math.cos(a), cy + rr*math.sin(a)))
        d.polygon(pts, fill=fill)
    elif name in ("bolt", "power", "energy", "electric", "charging", "battery"):
        d.polygon([(c+r*0.18, cy-r), (c-r*0.5, cy+r*0.12), (c-r*0.04, cy+r*0.12),
                   (c-r*0.18, cy+r), (c+r*0.5, cy-r*0.12), (c+r*0.04, cy-r*0.12)], fill=fill)
    elif name in ("eye", "see", "look"):
        d.polygon([(c-r, cy), (c, cy-r*0.62), (c+r, cy), (c, cy+r*0.62)], fill=fill)
        d.ellipse((c-r*0.3, cy-r*0.3, c+r*0.3, cy+r*0.3), fill=(28, 20, 60, 235))
        d.ellipse((c-r*0.1, cy-r*0.1, c+r*0.1, cy+r*0.1), fill=(255, 255, 255, 220))
    elif name in ("car", "traffic", "road", "fuel", "gas", "engine", "tire", "wheel", "helmet"):
        d.rounded_rectangle((c-r, cy-r*0.1, c+r, cy+r*0.55), radius=s*0.07, fill=fill)
        d.rounded_rectangle((c-r*0.55, cy-r*0.75, c+r*0.55, cy-r*0.02), radius=s*0.09, fill=fill)
        d.ellipse((c-r*0.62, cy+r*0.38, c-r*0.18, cy+r*0.82), fill=(24, 30, 56, 235))
        d.ellipse((c+r*0.18, cy+r*0.38, c+r*0.62, cy+r*0.82), fill=(24, 30, 56, 235))
    elif name in ("home", "house", "door", "doorbell", "key", "lock", "bed", "room"):
        d.polygon([(c-r*1.02, cy-r*0.05), (c, cy-r), (c+r*1.02, cy-r*0.05)], fill=fill)
        d.rounded_rectangle((c-r*0.78, cy-r*0.05, c+r*0.78, cy+r*0.9), radius=s*0.04, fill=fill)
        d.rounded_rectangle((c-r*0.16, cy+r*0.28, c+r*0.16, cy+r*0.9), radius=s*0.03, fill=(30, 40, 70, 210))
    elif name in ("check", "success"):
        d.ellipse((c-r, cy-r, c+r, cy+r), fill=fill)
        line(-r*0.5, r*0.05, -r*0.1, r*0.45, s*0.09, (24, 34, 64, 235))
        line(-r*0.1, r*0.45, r*0.55, -r*0.4, s*0.09, (24, 34, 64, 235))
    elif name in ("rocket", "space", "planet", "satellite", "astronaut"):
        d.polygon([(c, cy-r), (c+r*0.4, cy-r*0.05), (c+r*0.26, cy+r*0.5),
                   (c-r*0.26, cy+r*0.5), (c-r*0.4, cy-r*0.05)], fill=fill)
        d.ellipse((c-r*0.14, cy-r*0.5, c+r*0.14, cy-r*0.18), fill=(28, 38, 72, 235))
        d.polygon([(c-r*0.26, cy+r*0.5), (c-r*0.58, cy+r*0.95), (c-r*0.08, cy+r*0.66)], fill=fill)
        d.polygon([(c+r*0.26, cy+r*0.5), (c+r*0.58, cy+r*0.95), (c+r*0.08, cy+r*0.66)], fill=fill)
        d.ellipse((c-r*0.09, cy+r*0.72, c+r*0.09, cy+r*1.12), fill=(255, 175, 65, 235))
    elif name in ("chat", "message", "call", "email", "mail", "bell", "notification"):
        d.rounded_rectangle((c-r, cy-r*0.72, c+r, cy+r*0.42), radius=s*0.1, fill=fill)
        d.polygon([(c-r*0.45, cy+r*0.38), (c-r*0.1, cy+r*0.38), (c-r*0.5, cy+r*0.9)], fill=fill)
        for dx in (-0.42, 0, 0.42):
            d.ellipse((c+r*dx-s*0.035, cy-r*0.2, c+r*dx+s*0.035, cy-r*0.2+s*0.07), fill=(30, 40, 70, 220))
    elif name in ("music", "song", "sound", "noise", "echo"):
        d.ellipse((c-r*0.6, cy+r*0.1, c-r*0.02, cy+r*0.85), fill=fill)
        d.rectangle((c-r*0.06, cy-r, c+r*0.08, cy+r*0.45), fill=fill)
        d.polygon([(c+r*0.08, cy-r), (c+r*0.7, cy-r*0.72), (c+r*0.7, cy-r*0.34), (c+r*0.08, cy-r*0.6)], fill=fill)
    elif name in ("book", "read", "school", "learn", "write", "pen", "pencil", "paper", "note"):
        d.rounded_rectangle((c-r, cy-r*0.78, c+r, cy+r*0.78), radius=s*0.06, fill=fill)
        line(0, -r*0.78, 0, r*0.78, s*0.05, (30, 40, 70, 210))
        for dy in (-0.4, 0, 0.4):
            line(-r*0.72, r*dy, -r*0.2, r*dy, s*0.035, (30, 40, 70, 160))
    elif name in ("food", "meal", "pizza", "burger", "bread", "egg", "kitchen", "cooking", "plate", "pot", "pan"):
        d.ellipse((c-r, cy-r*0.4, c+r, cy+r*0.9), fill=fill)
        d.ellipse((c-r*0.55, cy-r*0.12, c+r*0.55, cy+r*0.62), fill=(30, 40, 70, 150))
    elif name in ("coffee", "tea", "cup", "milk", "bottle", "juice", "drink", "glass"):
        d.rounded_rectangle((c-r*0.66, cy-r*0.55, c+r*0.5, cy+r*0.8), radius=s*0.07, fill=fill)
        d.arc((c+r*0.3, cy-r*0.2, c+r*0.95, cy+r*0.35), -90, 90, fill=fill, width=max(3, int(s*0.06)))
    else:
        # generic sparkle-in-square
        d.rounded_rectangle((c-r, cy-r, c+r, cy+r), radius=s*0.12, outline=soft, width=max(2, int(s*0.045)))
        d.polygon([(c, cy-r*0.85), (c+r*0.18, cy-r*0.18), (c+r*0.85, cy),
                   (c+r*0.18, cy+r*0.18), (c, cy+r*0.85), (c-r*0.18, cy+r*0.18),
                   (c-r*0.85, cy), (c-r*0.18, cy-r*0.18)], fill=fill)

# ─────────────────────────── SPRITES / SHADOWS ───────────────────────────
_shadow_cache: dict = {}

def _shadow_for(sprite):
    key = id(sprite)
    sh = _shadow_cache.get(key)
    if sh is None:
        a = sprite.getchannel("A")
        sh = Image.new("RGBA", sprite.size, (0, 0, 0, 0))
        sh.paste(Image.new("RGBA", sprite.size, (2, 4, 12, 150)), (0, 0), a)
        sh = sh.filter(ImageFilter.GaussianBlur(radius=max(2, sprite.width // 30)))
        if len(_shadow_cache) > 128: _shadow_cache.clear()
        _shadow_cache[key] = sh
    return sh

def paste_sprite(img, sprite, cx, cy, scale=1.0, rot=0.0, alpha=255, shadow=True):
    if sprite is None or scale <= 0.01 or alpha <= 2: return
    tw_, th_ = max(1, int(sprite.width * scale)), max(1, int(sprite.height * scale))
    if abs(scale - 1.0) > 0.01:
        s2 = sprite.resize((tw_, th_), Image.Resampling.BILINEAR)
    else:
        s2 = sprite
    if abs(rot) > 0.5:
        s2 = s2.rotate(rot, resample=Image.Resampling.BILINEAR, expand=True)
    if alpha < 255:
        s2 = s2.copy()
        s2.putalpha(s2.getchannel("A").point(lambda v: int(v * alpha / 255)))
    x, y = int(cx - s2.width / 2), int(cy - s2.height / 2)
    if shadow and alpha > 70:
        sh = _shadow_for(sprite)
        if sh.size != s2.size:
            sh = sh.resize(s2.size, Image.Resampling.BILINEAR)
        img.paste(sh, (x + LW(4), y + LW(9)), sh)
    img.paste(s2, (x, y), s2)

# ─────────────────────────── ANIMATION PRIMITIVES ───────────────────────────
def entrance(t_local, at, dur, kind):
    """→ (dx, dy, scale_mul, rot_deg, alpha)"""
    if t_local < at: return (0.0, 0.0, 0.0, 0.0, 0)
    p = clamp((t_local - at) / max(0.05, dur), 0, 1)
    ea = ease_out_cubic(min(1, p * 1.7))
    if kind == "pop":
        return (0.0, (1 - ease_out_cubic(p)) * S(26), ease_out_back(p), (1 - p) * -7, int(255 * ea))
    if kind == "drop":
        return (0.0, (1 - ease_out_back(p)) * -S(150), 1.0, (1 - p) * -5, int(255 * min(1, p * 2.2)))
    if kind == "rise":
        e = ease_out_expo(p)
        return (0.0, (1 - e) * S(90), 1.0, 0.0, int(255 * min(1, p * 2.2)))
    if kind == "slide_l":
        e = ease_out_expo(p)
        return ((1 - e) * S(200), 0.0, 1.0, 0.0, int(255 * min(1, p * 2.2)))
    if kind == "slide_r":
        e = ease_out_expo(p)
        return (-(1 - e) * S(200), 0.0, 1.0, 0.0, int(255 * min(1, p * 2.2)))
    if kind == "spin":
        return (0.0, 0.0, ease_out_back(p), (1 - ease_out_cubic(p)) * 210, int(255 * min(1, p * 1.8)))
    return (0.0, 0.0, ease_out_back(p), 0.0, int(255 * p))

def loop_off(t, kind, amp, speed, phase):
    if amp <= 0: return (0.0, 0.0)
    if kind == "float":  return (0.0, math.sin(t * speed + phase) * amp)
    if kind == "sway":   return (math.sin(t * speed + phase) * amp, 0.0)
    if kind == "bobble": return (math.sin(t * speed + phase) * amp * 0.35,
                                 math.sin(t * speed * 1.63 + phase * 1.3) * amp)
    return (0.0, 0.0)

def word_pulse(words, wi, t, strength=0.13, decay=0.30):
    if wi is None or not words or wi >= len(words): return 1.0
    st = words[wi]["start"]
    if t < st: return 1.0
    dt = t - st
    if dt > decay * 3: return 1.0
    return 1.0 + strength * math.exp(-dt / decay) * math.sin(min(1.0, dt / 0.12) * math.pi * 0.5)

# ─────────────────────────── BACKGROUND ───────────────────────────
class Background:
    """Animated layered background. Positions are pure f(t) → worker-safe."""
    def __init__(self, theme, seed=0):
        self.theme = theme
        self.seed = seed
        arr = np.zeros((DH, DW, 3), np.float32)
        top = np.array(theme["bg_top"], np.float32)[None, None, :]
        bot = np.array(theme["bg_bot"], np.float32)[None, None, :]
        tt = np.linspace(0, 1, DH, dtype=np.float32)[:, None, None]
        arr[:] = top * (1 - tt) + bot * tt
        yy, xx = np.mgrid[0:DH, 0:DW].astype(np.float32)
        gx, gy = xx / DW, yy / DH
        d2 = ((gx - 0.5) / 0.42) ** 2 + ((gy - 0.32) / 0.34) ** 2
        arr += np.exp(-d2 * 2.6)[:, :, None] * np.array(theme["glow"], np.float32)[None, None, :] * 0.17
        dv = ((gx - 0.5) / 0.62) ** 2 + ((gy - 0.45) / 0.55) ** 2
        arr *= (1 - np.clip(dv, 0, 1) * 0.42)[:, :, None]
        self.base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
        self.grain = []
        for i in range(6):
            g = np.random.default_rng(1000 + seed * 7 + i).integers(0, 60, (max(2, DH // 2), max(2, DW // 2)), dtype=np.uint8)
            ga = Image.fromarray(g, "L").resize((DW, DH), Image.Resampling.NEAREST).point(lambda v: 1 if v > 47 else 0)
            self.grain.append(np.asarray(ga, dtype=np.uint8)[:, :, None])
        self.orb = self._orb(int(DH * 0.34))
        self.orb2 = self._orb(int(DH * 0.22))
        rng = random.Random(seed * 99991 + 17)
        self.particles = [(
            rng.random(), rng.random(),
            rng.uniform(-0.012, 0.012), rng.uniform(-0.055, -0.014),
            rng.uniform(0.4, 1.0), rng.uniform(0, math.tau),
            rng.randrange(2),
        ) for _ in range(26)]

    def _orb(self, dia):
        o = Image.new("RGBA", (dia, dia), (0, 0, 0, 0))
        d = ImageDraw.Draw(o, "RGBA")
        r = dia // 2
        for i in range(4):
            rr = int(r * (1 - i * 0.18))
            d.ellipse((r - rr, r - rr, r + rr, r + rr), fill=(*self.theme["glow"], int(34 - i * 6)))
        return o.filter(ImageFilter.GaussianBlur(radius=max(2, int(dia * 0.06))))

    def draw(self, img, t, accent, energy=0.5, cam=(0.0, 0.0)):
        ox, oy = int(round(cam[0] * S(24))), int(round(cam[1] * S(24)))
        if ox or oy:
            img.paste(ImageChops.offset(self.base, ox, oy), (0, 0))
        else:
            img.paste(self.base, (0, 0))
        d = ImageDraw.Draw(img, "RGBA")
        spacing = max(2, int(S(120)))
        off_y = int((t * S(34)) % spacing)
        grid_c = (*self.theme["grid"], 42)
        for x in range(0, DW + spacing, spacing):
            d.line((x, 0, x, DH), fill=grid_c, width=LW(1))
        for y in range(-spacing + off_y, DH + spacing, spacing):
            d.line((0, y, DW, y), fill=grid_c, width=LW(1))
        e = 0.5 + energy * 0.5
        p1 = (DW * (0.72 + 0.05 * math.sin(t * 0.31)) - self.orb.width / 2,
              DH * (0.24 + 0.05 * math.cos(t * 0.24)) - self.orb.height / 2)
        p2 = (DW * (0.22 + 0.06 * math.cos(t * 0.27)) - self.orb2.width / 2,
              DH * (0.68 + 0.05 * math.sin(t * 0.21)) - self.orb2.height / 2)
        img.paste(self.orb, (int(p1[0]), int(p1[1])), self.orb)
        img.paste(self.orb2, (int(p2[0]), int(p2[1])), self.orb2)
        acc = accent
        for (x0, y0, vx, vy, sf, ph, ci) in self.particles:
            px = ((x0 + vx * t) % 1.0) * DW
            py = ((y0 + vy * t) % 1.0) * DH
            twk = 0.55 + 0.45 * math.sin(t * 2.2 + ph)
            r = S(2.6) * sf * (0.8 + 0.4 * twk)
            col = (*acc, int(120 * twk)) if ci == 0 else (*self.theme["accent2"], int(90 * twk))
            d.ellipse((px - r, py - r, px + r, py + r), fill=col)
        cyc = (t % 7.0) / 7.0
        if cyc < 0.30:
            p = cyc / 0.30
            bx = int(mix(-DW * 0.4, DW * 1.1, ease_in_out(p)))
            bw = max(4, int(DW * 0.30))
            band = Image.new("RGBA", (bw, DH), (0, 0, 0, 0))
            bd = ImageDraw.Draw(band)
            for i in range(bw):
                a = int(24 * math.sin(math.pi * i / bw))
                bd.line((i, 0, i, DH), fill=(*acc, a))
            img.paste(band, (bx, 0), band)
        g = self.grain[int(t * 24) % len(self.grain)]
        a2 = np.asarray(img, dtype=np.int16)
        img2 = Image.fromarray(np.clip(a2 + g.astype(np.int16) * 5, 0, 255).astype(np.uint8), "RGB")
        img.paste(img2, (0, 0))
        return img

# ─────────────────────────── SCENE PLANNER ───────────────────────────
def classify_scene(text, idx, total):
    tl = text.lower()
    if idx == 0:
        return "hook"
    if NUMBER_RE.search(text) and any(k in tl for k in ("%", "percent", "million", "billion", "times", "x ", "$", "hours", "days", "years")):
        return "stat"
    if any(k in tl for k in ("myth", "fact", "before", "after", "versus", " vs ", "instead", "while")) and idx < total - 2:
        return "vs"
    if any(k in tl for k in ("then", "next", "finally", "first", "step", "now,", "after that", "when you")):
        return "process"
    if idx >= total - 2:
        return "payoff"
    return "hero"

def plan_keyword_text(scene, words):
    """Pick 1-3 big words from the line to show as designed typography."""
    txt = scene["text"]
    toks = re.findall(r"[A-Za-z0-9$%°.,']+", txt)
    cands = []
    for t_ in toks:
        clean = t_.strip(".,'").lower()
        if clean in STOPWORDS or len(clean) < 3: continue
        cands.append(t_.strip(".,'"))
    if scene["number"]:
        return scene["number"].upper()
    if cands:
        cands.sort(key=len, reverse=True)
        return cands[0].upper()[:14]
    return ""

# ─────────────────────────── CAPTIONS ───────────────────────────
def ensure_word_spacing(text: str) -> str:
    text = re.sub(r'([.!?])([A-Za-z])', r'\1 \2', text)
    text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)
    common = ["These", "Those", "They", "This", "That", "You", "We", "She", "The", "An", "It"]
    text = re.sub(r'(^|\s)(' + '|'.join(re.escape(w) for w in common) + r')([a-z]{2,})\b', r'\1\2 \3', text)
    text = re.sub(r'(^|\s)([AI])([a-z]{4,})\b', r'\1\2 \3', text)
    text = re.sub(r'\b(\w+)([\'’])(s|re|ve|ll|d|t|m)\b', r"\1\2\3", text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def build_caption_chunks(words, max_chars=26, max_words=4, max_gap=0.45):
    groups, cur = [], []
    NO_BREAK = {"at", "the", "a", "an", "to", "of", "in", "on", "for", "with", "your",
                "you", "is", "and", "or", "but"}
    for w in words:
        if cur:
            gap = w["start"] - cur[-1]["end"]
            joined = " ".join([c["word"] for c in cur] + [w["word"]])
            last = cur[-1]["word"].strip(".,!?").lower()
            if last in NO_BREAK and len(cur) < max_words:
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

def layout_caption(c):
    maxw = 880 * SC
    for size in (46, 43, 40, 37, 34, 31, 28):
        f = font(size, "xbold")
        sp = tw(" ", f)
        widths = [tw(w["word"], f) for w in c["words"]]
        if not widths or max(widths) > maxw: continue
        lines, cur_l, cw = [], [], 0.0
        for i, w in enumerate(c["words"]):
            add = widths[i] + (sp if cur_l else 0)
            if cur_l and cw + add > maxw:
                lines.append(cur_l); cur_l, cw = [], 0.0
                add = widths[i]
            cur_l.append({"i": i, "text": w["word"], "x": cw, "w": widths[i]})
            cw += add
        if cur_l: lines.append(cur_l)
        if len(lines) > 2: continue
        lines = [{"words": ln, "width": ln[-1]["x"] + ln[-1]["w"]} for ln in lines if ln]
        if not lines: continue
        lh = size * 1.28 * SC
        return {"size": size, "lines": lines, "lh": lh, "h": len(lines) * lh}
    return {"size": 28, "lines": [], "lh": 36 * SC, "h": 72 * SC}

def draw_captions(img, chunks, layouts, t, accent, theme, visible=1.0):
    idx = -1
    for j, c in enumerate(chunks):
        if c["start"] - 0.12 <= t < c["show_end"]:
            idx = j; break
    if idx < 0: return
    c, lay = chunks[idx], layouts[idx]
    if not lay["lines"]: return
    fade = 1.0
    if t < c["start"]: fade = clamp((t - (c["start"] - 0.12)) / 0.12, 0, 1)
    if t > c["show_end"] - 0.14: fade = clamp((c["show_end"] - t) / 0.14, 0, 1)
    fade *= visible
    if fade < 0.05: return
    act = -1
    for j, w in enumerate(c["words"]):
        if w["start"] - 0.03 <= t: act = j
    d = ImageDraw.Draw(img, "RGBA")
    pad_x, pad_y = S(30), S(22)
    wid = max(ln["width"] for ln in lay["lines"]) + pad_x * 2
    hei = lay["h"] + pad_y * 2
    bottom = Y(1735)
    left = (DW - wid) / 2
    top = bottom - hei
    pop_in = ease_out_cubic(clamp((t - (c["start"] - 0.12)) / 0.16, 0, 1))
    bw = wid * (0.86 + 0.14 * pop_in)
    bl = (DW - bw) / 2
    d.rounded_rectangle((bl, top, bl + bw, bottom), radius=S(26),
                        fill=(6, 8, 18, int(226 * fade)),
                        outline=(*accent, int(165 * fade)), width=LW(3))
    fb = font(lay["size"] + 3, "black")
    fr = font(lay["size"], "semi")
    y = top + pad_y + lay["lh"] * 0.5
    for ln in lay["lines"]:
        x0 = (DW - ln["width"]) / 2
        for wi in ln["words"]:
            x = x0 + wi["x"]
            if wi["i"] == act:
                pop = clamp((t - c["words"][wi["i"]]["start"]) / 0.1, 0, 1)
                pe = ease_out_back(pop)
                d.rounded_rectangle((x - S(12), y - lay["lh"] * 0.52, x + wi["w"] + S(12), y + lay["lh"] * 0.52),
                                    radius=S(13), fill=(*accent, int(85 * fade)))
                draw_text(d, x + wi["w"] / 2, y - S(2) * pe, wi["text"], fb,
                          (255, 255, 255, int(255 * fade)), "mm", LW(3), (0, 0, 0, int(255 * fade)))
            else:
                col = theme["text"] if wi["i"] < act else theme["dim"]
                draw_text(d, x + wi["w"] / 2, y, wi["text"], fr,
                          (*col, int(242 * fade)), "mm", LW(2), (0, 0, 0, int(215 * fade)))
        y += lay["lh"]

# ─────────────────────────── HUD / CTA ───────────────────────────
def draw_hud(img, theme, title_txt, handle, t, i, total, accent):
    d = ImageDraw.Draw(img, "RGBA")
    intro = ease_out_cubic(clamp(t / 0.5, 0, 1))
    yoff = (1 - intro) * S(-46)
    f = font(34, "xbold")
    wpx = min(DW - S(56), tw(title_txt, f) + S(56))
    x0 = (DW - wpx) / 2
    d.rounded_rectangle((x0, Y(54) + yoff, x0 + wpx, Y(126) + yoff), radius=S(24),
                        fill=(5, 8, 18, int(215 * intro)),
                        outline=(*accent, int(235 * intro)), width=LW(3))
    draw_text(d, DW / 2, Y(90) + yoff, title_txt, f, (*theme["text"], int(250 * intro)), "mm", LW(2), (0, 0, 0, 230))
    if handle:
        draw_text(d, DW / 2, Y(150), handle, font(19, "bold"), (*accent, 235), "mm", LW(2), (0, 0, 0, 200))
    prog = i / max(1, total - 1)
    bar_h = S(9)
    bar_y = DH - bar_h
    d.rectangle((0, bar_y, DW, DH), fill=(10, 13, 24, 255))
    d.rectangle((0, bar_y, DW * prog, DH), fill=(*accent, 255))
    dot_r = S(8)
    dx = DW * prog
    d.ellipse((dx - dot_r, bar_y - dot_r + S(2), dx + dot_r, bar_y + dot_r + S(2)),
              fill=(*theme["text"], 255), outline=(0, 0, 0, 210), width=LW(2))

def draw_cta(img, theme, handle, t, dur):
    if not handle: return
    remain = dur - t
    if remain > 2.2 or remain < 0.15: return
    a = int(255 * clamp(remain / 0.5, 0, 1) * clamp((2.2 - remain) / 0.4, 0, 1))
    d = ImageDraw.Draw(img, "RGBA")
    p = 1.0 + 0.05 * math.sin(t * 7)
    f = font(27, "black")
    s = "FOLLOW " + handle.upper()
    w2 = tw(s, f) * p + S(52)
    cy = Y(1560)
    d.rounded_rectangle((DW/2 - w2/2, cy - S(30), DW/2 + w2/2, cy + S(30)), radius=S(30),
                        fill=(*theme["accents"][0], a))
    draw_text(d, DW/2, cy, s, f, (8, 10, 20, a), "mm")

# ─────────────────────────── COVER ───────────────────────────
def make_cover(path, theme, title, handle, icon_spr, seed=0):
    bg = Background(theme, seed)
    img = bg.draw(Image.new("RGB", (DW, DH), (0, 0, 0)), 1.2, scene_accent(theme, 0), 0.6)
    if icon_spr is not None:
        scale = (H * 0.42) / max(1, icon_spr.height)
        paste_sprite(img, icon_spr, DW / 2, DH * 0.36, scale=scale, shadow=True)
    d = ImageDraw.Draw(img, "RGBA")
    grad = np.clip((np.linspace(0, 1, H)[:, None] - 0.42) / 0.30, 0, 1) * 235
    mask = Image.fromarray(np.repeat(grad.astype(np.uint8)[:, :, None], W, axis=1)[:, :, 0], "L")
    dark = Image.new("RGB", (W, H), (4, 6, 14))
    img = Image.composite(dark, img, mask)
    d = ImageDraw.Draw(img, "RGBA")
    accent = theme["accents"][0]
    f = font(104 if len(title) < 26 else 88, "black")
    lines = wrap_text(title.upper(), f, W * 0.86)[:3]
    lh = int(104 * 1.12 * SC)
    y = int(H * 0.86) - lh * len(lines) - S(30)
    d.rounded_rectangle((W/2 - S(120), y - S(34), W/2 + S(120), y - S(22)), radius=S(6), fill=(*accent, 255))
    for ln in lines:
        draw_text(d, W/2 + S(4), y + lh/2 + S(5), ln, f, (0, 0, 0, 200), "mm", LW(12), (0, 0, 0, 200))
        draw_text(d, W/2, y + lh/2, ln, f, (255, 255, 255, 255), "mm", LW(9), (20, 24, 44, 255))
        y += lh
    if handle:
        hf = font(30, "bold")
        hs = handle.upper()
        hw = tw(hs, hf) + S(56)
        hy = int(H * 0.93)
        d.rounded_rectangle((W/2 - hw/2, hy - S(30), W/2 + hw/2, hy + S(30)), radius=S(28),
                            fill=(8, 10, 20, 235), outline=(*accent, 255), width=LW(3))
        draw_text(d, W/2, hy, hs, hf, (255, 255, 255, 255), "mm")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(path, "JPEG", quality=92, optimize=True)
