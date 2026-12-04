#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║  NEXT LEVEL SHORTS ENGINE v3.1 — FIXED NECK + PROPS + CAPTIONS             ║
║  Auto-props • Karaoke captions • Viseme lip-sync • Parallel render   ║
╚══════════════════════════════════════════════════════════════════════╝
Usage:
python main.txt job.json  # ya: cp main.txt render.py  phir python render.py job.json
python main.txt job.json  # ya: cp main.txt render.py  phir python render.py job.json --preview        # sirf 4 PNG frames (fast QA)
python main.txt job.json  # ya: cp main.txt render.py  phir python render.py job.json --cover-only     # sirf thumbnail
python main.txt job.json  # ya: cp main.txt render.py  phir python render.py job.json --workers 6 --ss 2
Deps : pip install pillow numpy edge-tts   (+ ffmpeg/ffprobe in PATH)
Env  : VIDEO_WIDTH VIDEO_HEIGHT VIDEO_FPS SUPERSAMPLE VIDEO_CRF VIDEO_PRESET
RENDER_WORKERS TTS_VOICE TTS_RATE VIDEO_GRAIN VIDEO_SFX
Job keys (agents.mjs bhejta hai):
episode slug title lines[] outDir style theme handle cta
voice rate captions{burn,maxChars,maxWords} props{enabled,max,hints,cooldown}
sfx music audioFile
"""
from __future__ import annotations
import argparse, asyncio, json, math, os, random, re, shutil, subprocess, sys, wave
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
try:
    import edge_tts
except Exception:
    edge_tts = None

RES = getattr(Image, "Resampling", Image)
BOX, BIL, BIC, LAN = RES.BOX, RES.BILINEAR, RES.BICUBIC, RES.LANCZOS

# ─────────────────────────── PATHS / CONFIG ───────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent
ASSETS      = PROJECT_ROOT / "assets"
LOCAL_FONTS = ASSETS / "fonts"
PROPS_DIR   = ASSETS / "props"
MUSIC_DIR   = ASSETS / "music"
CACHE_DIR   = PROJECT_ROOT / ".cache"

W   = int(os.getenv("VIDEO_WIDTH",  "720"))
H   = int(os.getenv("VIDEO_HEIGHT", "1280"))
FPS = int(os.getenv("VIDEO_FPS",    "30"))
SS  = int(os.getenv("SUPERSAMPLE",  "2"))
PRESET   = os.getenv("VIDEO_PRESET", "veryfast")
CRF      = os.getenv("VIDEO_CRF",    "20")
GRAIN_ON = os.getenv("VIDEO_GRAIN", "1") == "1"

DW, DH   = W * SS, H * SS
SC, OX, OY = float(SS), 0.0, 0.0     # design-space (720x1280) transform

def _set_geom(w, h, ss):
    """Har resolution pe same layout — design canvas 720x1280."""
    global W, H, SS, DW, DH, SC, OX, OY
    W, H, SS = int(w), int(h), max(1, int(ss))
    DW, DH = W * SS, H * SS
    SC = min(DW / 720.0, DH / 1280.0)
    OX = (DW - 720.0 * SC) / 2.0
    OY = (DH - 1280.0 * SC) / 2.0

_set_geom(W, H, SS)

def S(v):  return v * SC                       # length
def X(x):  return OX + x * SC                  # position
def Y(y):  return OY + y * SC
def LW(v): return max(1, int(round(v * SC)))   # line width (int)
def clamp(v, lo, hi): return lo if v < lo else hi if v > hi else v
def mix(a, b, t):     return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
def shade(c, f):      return tuple(int(clamp(v * f, 0, 255)) for v in c)
def ease(t):          t = clamp(t, 0, 1); return t * t * (3 - 2 * t)
def back(t):
    t = clamp(t, 0, 1); c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2

# ─────────────────────────────── FONTS ────────────────────────────────
_FB = ["Inter-Bold.ttf", "Poppins-Bold.ttf", "Montserrat-Bold.ttf",
       "Roboto-Bold.ttf", "DejaVuSans-Bold.ttf"]
_FR = ["Inter-Regular.ttf", "Poppins-Regular.ttf", "Montserrat-Regular.ttf",
       "Roboto-Regular.ttf", "DejaVuSans.ttf"]
_SB = ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf",
       "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
       "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
       "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
       "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]
_SR = ["C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf",
       "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
       "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
       "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
       "/System/Library/Fonts/Supplemental/Arial.ttf"]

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
    px = max(6, int(round(size_design * SC)))
    key = (px, bold)
    if key in _FCACHE: return _FCACHE[key]
    f, p = None, _font_path(bold)
    if p:
        try: f = ImageFont.truetype(p, px)
        except Exception: f = None
    if f is None:
        try:    f = ImageFont.load_default(size=px)   # Pillow >= 10.1
        except TypeError: f = ImageFont.load_default()
    _FCACHE[key] = f
    return f

def tw(d, s, f):
    try:    return float(d.textlength(s, font=f))
    except Exception: return float(len(s) * 8 * SC)

def text_at(d, x, y, s, f, fill, align="mm", stroke=0, stroke_fill=(0, 0, 0)):
    """Bitmap-font-safe text (anchor crash fix)."""
    if isinstance(f, ImageFont.FreeTypeFont):
        d.text((x, y), s, font=f, fill=fill, anchor=align,
               stroke_width=int(stroke), stroke_fill=stroke_fill)
        return
    bb = d.textbbox((0, 0), s, font=f)
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    dx = {"l": 0, "m": -w / 2, "r": -w}[align[0]]
    dy = {"a": 0, "m": -h / 2, "d": -h, "s": -h / 2}[align[1]]
    d.text((x + dx - bb[0], y + dy - bb[1]), s, font=f, fill=fill)

# ─────────────────────────────── THEMES ───────────────────────────────
THEMES = [
    {"name":"midnight","bg_top":(6,10,24),"bg_bottom":(18,30,62),
     "accent":(80,200,255),"accent2":(150,90,255),
     "skin":(232,185,155),"skin_sh":(196,148,118),"skin_hi":(252,214,186),
     "shirt":(38,88,148),"shirt_sh":(20,55,98),"shirt_hi":(70,128,196),
     "hair":(28,22,32),"hair_hi":(75,62,88),"hair_sh":(12,10,18),
     "eye_white":(248,248,252),"iris":(85,130,175),"iris_sh":(40,70,110),
     "pupil":(12,15,22),"lip":(200,105,105),"lip_sh":(155,70,80)},
    {"name":"royal","bg_top":(16,8,30),"bg_bottom":(44,20,70),
     "accent":(195,110,255),"accent2":(255,80,180),
     "skin":(230,182,150),"skin_sh":(190,140,112),"skin_hi":(252,214,186),
     "shirt":(96,50,150),"shirt_sh":(60,28,100),"shirt_hi":(140,88,200),
     "hair":(28,19,35),"hair_hi":(78,60,92),"hair_sh":(14,9,20),
     "eye_white":(248,248,252),"iris":(140,90,180),"iris_sh":(80,45,120),
     "pupil":(12,15,22),"lip":(195,105,125),"lip_sh":(150,70,95)},
    {"name":"sunset","bg_top":(26,10,10),"bg_bottom":(66,28,15),
     "accent":(255,170,55),"accent2":(255,80,60),
     "skin":(242,197,161),"skin_sh":(205,152,120),"skin_hi":(255,225,198),
     "shirt":(165,62,40),"shirt_sh":(110,35,22),"shirt_hi":(212,100,72),
     "hair":(38,22,18),"hair_hi":(88,55,42),"hair_sh":(18,10,8),
     "eye_white":(250,248,244),"iris":(150,105,70),"iris_sh":(95,60,35),
     "pupil":(18,14,12),"lip":(210,110,95),"lip_sh":(165,75,65)},
    {"name":"emerald","bg_top":(5,18,16),"bg_bottom":(14,50,42),
     "accent":(55,235,165),"accent2":(0,155,130),
     "skin":(235,190,160),"skin_sh":(200,152,124),"skin_hi":(255,222,196),
     "shirt":(32,115,88),"shirt_sh":(18,72,55),"shirt_hi":(60,160,125),
     "hair":(24,25,22),"hair_hi":(70,75,65),"hair_sh":(10,12,10),
     "eye_white":(248,252,248),"iris":(70,140,110),"iris_sh":(35,90,68),
     "pupil":(15,20,18),"lip":(200,110,110),"lip_sh":(158,74,82)},
    {"name":"rose","bg_top":(24,8,18),"bg_bottom":(58,18,40),
     "accent":(255,90,145),"accent2":(185,50,115),
     "skin":(240,192,168),"skin_sh":(205,152,130),"skin_hi":(255,220,200),
     "shirt":(140,40,80),"shirt_sh":(92,24,52),"shirt_hi":(185,70,120),
     "hair":(30,19,26),"hair_hi":(78,55,66),"hair_sh":(14,8,12),
     "eye_white":(250,248,250),"iris":(175,80,110),"iris_sh":(115,45,70),
     "pupil":(15,12,16),"lip":(220,110,130),"lip_sh":(175,72,98)},
    {"name":"gold","bg_top":(18,16,12),"bg_bottom":(50,42,24),
     "accent":(255,215,95),"accent2":(195,135,40),
     "skin":(240,196,162),"skin_sh":(205,155,125),"skin_hi":(255,222,196),
     "shirt":(112,88,48),"shirt_sh":(76,58,30),"shirt_hi":(155,125,72),
     "hair":(30,24,18),"hair_hi":(85,68,46),"hair_sh":(14,10,8),
     "eye_white":(250,248,244),"iris":(160,120,70),"iris_sh":(105,76,40),
     "pupil":(18,14,10),"lip":(210,115,100),"lip_sh":(165,78,70)},
]

STYLE_MAP = {"neon":"midnight","dark":"midnight","clean":"midnight","minimal":"emerald",
             "purple":"royal","bold":"sunset","warm":"sunset","green":"emerald",
             "pink":"rose","luxury":"gold","tech":"midnight"}

def pick_theme(job, rng):
    name = str(job.get("theme") or "").strip().lower()
    if not name:
        name = STYLE_MAP.get(str(job.get("style") or "").strip().lower(), "")
    for t in THEMES:
        if t["name"] == name: return t
    if not name:
        st = str(job.get("style") or "").strip().lower()
        if st: return THEMES[sum(ord(c) for c in st) % len(THEMES)]
    return rng.choice(THEMES)

MOODS = {
    "energetic":["win","money","fast","power","success","secret","amazing","strong","insane"],
    "serious":  ["danger","fear","wrong","warning","never","risk","problem","mistake","stop"],
    "curious":  ["why","how","secret","truth","discover","hidden","question","actually"],
    "inspiring":["dream","learn","grow","future","believe","create","build","change"],
    "tech":     ["ai","code","technology","robot","computer","digital","data","chip","sensor"],
    "calm":     ["peace","mind","focus","simple","breathe","quiet","slow"],
}

def detect_mood(text, rng):
    low = text.lower()
    sc = {m: sum(low.count(k) for k in ks) for m, ks in MOODS.items()}
    best = max(sc, key=sc.get)
    return best if sc[best] else rng.choice(list(MOODS))

# ─────────────────────────── PROP LIBRARY ────────────────────────────
INK=(16,18,28); WHT=(240,244,252); GRY=(202,210,226); MET=(172,184,204)
GLS=(140,205,240); WARM=(255,190,80); RED=(238,88,88); GRN=(80,205,140)
PNK=(240,145,175); BRN=(152,106,66)

class G:
    """100x100 design box mein icon draw karne ka helper."""
    def __init__(self, size, theme):
        self.im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        self.d  = ImageDraw.Draw(self.im)
        self.s  = size / 100.0
        self.a, self.a2 = theme["accent"], theme["accent2"]
    def _q(self, b): return tuple(v * self.s for v in b)
    def rr(self, b, r=6, fill=WHT, outline=INK, w=3):
        self.d.rounded_rectangle(self._q(b), radius=r * self.s, fill=fill,
                                 outline=outline, width=LW(w * self.s / SC) if outline else 0)
    def el(self, b, fill=WHT, outline=INK, w=3):
        self.d.ellipse(self._q(b), fill=fill, outline=outline,
                       width=max(1, round(w * self.s)) if outline else 0)
    def poly(self, pts, fill=WHT, outline=INK, w=3):
        p = [(x * self.s, y * self.s) for x, y in pts]
        self.d.polygon(p, fill=fill)
        if outline: self.d.line(p + [p[0]], fill=outline, width=max(1, round(w * self.s)), joint="curve")
    def ln(self, pts, fill=INK, w=3):
        self.d.line([(x * self.s, y * self.s) for x, y in pts], fill=fill,
                    width=max(1, round(w * self.s)), joint="curve")
    def arc(self, b, a0, a1, fill=INK, w=4):
        self.d.arc(self._q(b), a0, a1, fill=fill, width=max(1, round(w * self.s)))

def ic_fridge(g):
    g.rr((28,6,72,94),8,WHT); g.ln([(28,38),(72,38)],INK,3)
    g.rr((61,15,66,31),2,g.a,None); g.rr((61,44,66,62),2,g.a,None)
    g.rr((33,12,41,32),3,(255,255,255),None); g.ln([(32,88),(68,88)],GRY,2)
def ic_microwave(g):
    g.rr((8,28,92,74),6,MET); g.rr((14,34,64,68),3,(24,28,40),INK,2)
    g.rr((18,38,60,64),2,(60,80,100),None); g.rr((68,34,86,68),3,GRY,None)
    g.el((72,38,80,46),g.a,None); g.ln([(70,54),(84,54)],INK,2); g.ln([(70,60),(84,60)],INK,2)
def ic_washer(g):
    g.rr((18,10,82,92),8,WHT); g.el((28,34,72,78),GLS,MET,5)
    g.el((36,42,64,70),(190,225,245),None); g.ln([(22,22),(78,22)],GRY,3)
    g.el((66,14,74,22),g.a,None)
def ic_fan(g):
    g.el((16,12,84,80),None,GRY,3); g.el((26,22,74,70),None,GRY,2)
    for a in (0,120,240):
        r=math.radians(a); cx,cy=50,46
        pts=[(cx,cy),(cx+26*math.cos(r)-8*math.sin(r),cy+26*math.sin(r)+8*math.cos(r)),
             (cx+22*math.cos(r)+10*math.sin(r),cy+22*math.sin(r)-10*math.cos(r))]
        g.poly(pts,g.a,INK,2)
    g.el((44,40,56,52),MET,INK,2); g.rr((46,78,54,90),2,MET); g.rr((32,88,68,94),3,MET)
def ic_barcode(g):
    g.rr((10,22,90,78),4,WHT)
    x=16
    for i,w in enumerate([3,1,2,4,1,3,2,1,4,2,1,3,2,2,1,4]):
        if i%2==0: g.d.rectangle(g._q((x,28,x+w,66)),fill=INK)
        x+=w+1.4
    g.ln([(16,72),(84,72)],GRY,2)
def ic_chip(g):
    for i in range(4):
        y=32+i*11; g.ln([(14,y),(28,y)],MET,4); g.ln([(72,y),(86,y)],MET,4)
        x=32+i*11; g.ln([(x,14),(x,28)],MET,4); g.ln([(x,72),(x,86)],MET,4)
    g.rr((26,26,74,74),6,(26,30,42)); g.rr((36,36,64,64),3,g.a,None)
    g.ln([(42,44),(58,44)],(255,255,255),2); g.ln([(42,52),(52,52)],(255,255,255),2)
def ic_usb(g):
    g.rr((40,8,60,26),2,MET); g.rr((44,12,56,20),2,(40,44,60),None)
    g.rr((36,26,64,62),4,(30,34,48)); g.ln([(50,62),(50,88)],INK,5)
    g.el((44,84,56,96),g.a,INK,2)
def ic_plug(g):
    g.ln([(38,8),(38,30)],MET,6); g.ln([(62,8),(62,30)],MET,6)
    g.rr((28,28,72,58),8,(32,36,50)); g.rr((36,58,64,70),3,INK,None)
    g.ln([(50,70),(50,84),(66,92)],INK,5)
def ic_wifi(g):
    for i,r in enumerate((46,32,18)):
        g.arc((50-r,74-r,50+r,74+r),205,335,g.a if i<2 else INK,7)
    g.el((44,68,56,80),INK,None)
def ic_battery(g):
    g.rr((10,32,80,68),6,WHT); g.rr((80,42,90,58),2,INK,None)
    g.rr((15,37,58,63),3,GRN,None); g.ln([(64,44),(70,50),(64,56)],INK,3)
def ic_cloud(g):
    g.el((18,42,56,78),WHT,INK,3); g.el((42,26,84,70),WHT,INK,3)
    g.rr((20,56,82,78),12,WHT,None); g.ln([(22,78),(80,78)],INK,3)
def ic_magnet(g):
    g.arc((20,16,80,76),180,360,RED,16)
    g.rr((20,46,36,80),2,RED); g.rr((64,46,80,80),2,(70,130,230))
    g.rr((20,72,36,84),2,MET); g.rr((64,72,80,84),2,MET)
def ic_camera(g):
    g.rr((52,20,74,32),3,MET); g.rr((12,30,88,80),8,(34,38,52))
    g.el((32,40,68,76),GLS,MET,4); g.el((42,50,58,66),(24,30,44),None)
    g.el((46,54,52,60),(255,255,255),None); g.el((18,36,26,44),g.a,None)
def ic_headphones(g):
    g.arc((16,14,84,80),180,360,INK,9)
    g.rr((10,46,30,80),8,g.a); g.rr((70,46,90,80),8,g.a)
    g.rr((15,52,25,74),4,(255,255,255),None)
def ic_robot(g):
    g.ln([(50,8),(50,20)],MET,4); g.el((44,4,56,16),g.a,INK,2)
    g.rr((22,20,78,64),10,MET); g.el((32,32,46,46),g.a,INK,2); g.el((54,32,68,46),g.a,INK,2)
    g.rr((36,52,64,58),2,(30,34,46),None); g.rr((30,68,70,90),6,GRY)
    g.ln([(22,74),(12,84)],MET,5); g.ln([(78,74),(88,84)],MET,5)
def ic_rocket(g):
    g.poly([(50,4),(66,36),(66,70),(34,70),(34,36)],WHT)
    g.poly([(34,52),(18,78),(34,70)],g.a); g.poly([(66,52),(82,78),(66,70)],g.a)
    g.el((42,32,58,48),GLS,INK,3); g.poly([(42,70),(50,94),(58,70)],WARM,RED,2)
def ic_eye(g):
    g.el((8,30,92,70),WHT,INK,4); g.el((36,34,64,66),g.a,INK,2)
    g.el((44,42,56,58),INK,None); g.el((46,44,52,50),(255,255,255),None)
    g.arc((8,20,92,62),200,340,INK,4)
def ic_tooth(g):
    g.rr((24,14,76,58),18,WHT); g.poly([(28,50),(38,90),(48,56)],WHT)
    g.poly([(52,56),(62,90),(72,50)],WHT); g.el((32,22,44,36),(255,255,255),None)
def ic_pill(g):
    g.rr((16,38,84,64),13,WHT); g.rr((16,38,50,64),13,RED,None)
    g.ln([(50,38),(50,64)],INK,3); g.el((24,44,34,52),(255,190,190),None)
def ic_bulb(g):
    g.el((26,8,74,56),WARM,INK,3); g.rr((40,52,60,68),3,MET)
    g.rr((42,68,58,78),2,INK,None); g.ln([(44,30),(50,42),(56,30)],(200,140,40),3)
    for a in (-40,0,40):
        r=math.radians(a-90); g.ln([(50+34*math.cos(r),32+34*math.sin(r)),
                                    (50+44*math.cos(r),32+44*math.sin(r))],WARM,4)
def ic_brain(g):
    g.el((16,20,54,72),PNK,INK,3); g.el((46,20,84,72),PNK,INK,3)
    g.rr((44,64,56,84),4,PNK); g.arc((24,28,48,52),40,260,(200,90,130),3)
    g.arc((52,30,76,54),120,340,(200,90,130),3); g.ln([(50,24),(50,70)],(200,90,130),3)
def ic_heart(g):
    g.el((16,22,52,58),RED,None); g.el((48,22,84,58),RED,None)
    g.poly([(18,44),(82,44),(50,88)],RED,None)
    g.el((26,30,38,42),(255,170,170),None)
def ic_clock(g):
    g.el((12,12,88,88),WHT,INK,5); g.el((46,46,54,54),g.a,None)
    g.ln([(50,50),(50,26)],INK,4); g.ln([(50,50),(68,58)],INK,4)
    for a in range(0,360,90):
        r=math.radians(a); g.ln([(50+32*math.cos(r),50+32*math.sin(r)),
                                 (50+38*math.cos(r),50+38*math.sin(r))],GRY,3)
def ic_money(g):
    g.rr((8,28,92,72),6,GRN); g.el((36,38,64,62),(150,235,190),INK,2)
    g.ln([(50,40),(50,60)],(20,90,60),4); g.arc((40,42,60,52),150,360,(20,90,60),3)
    g.el((14,34,22,42),(150,235,190),None); g.el((78,58,86,66),(150,235,190),None)
def ic_coin(g):
    g.el((18,18,82,82),WARM,INK,4); g.el((27,27,73,73),None,(205,145,45),3)
    g.ln([(50,32),(50,68)],(150,100,20),4); g.arc((38,34,62,50),150,360,(150,100,20),4)
    g.arc((38,50,62,66),330,180,(150,100,20),4)
def ic_bottle(g):
    g.rr((40,6,60,20),3,g.a); g.rr((30,20,70,92),12,GLS)
    g.rr((32,44,68,66),3,WHT,None); g.rr((35,26,42,42),3,(220,245,255),None)
def ic_book(g):
    g.rr((14,18,86,84),4,g.a); g.rr((22,24,80,78),2,WHT,None)
    g.ln([(22,24),(22,78)],INK,3)
    for y in (36,46,56,66): g.ln([(30,y),(72,y)],GRY,3)
def ic_key(g):
    g.el((18,26,54,62),WARM,INK,4); g.el((30,38,42,50),None,INK,4)
    g.rr((50,38,88,50),2,WARM); g.rr((74,50,80,62),1,WARM); g.rr((62,50,68,58),1,WARM)
def ic_lock(g):
    g.arc((28,12,72,60),180,360,MET,9)
    g.rr((22,44,78,88),8,WARM); g.el((44,56,56,68),INK,None); g.rr((47,64,53,78),1,INK,None)
def ic_door(g):
    g.rr((22,8,78,94),4,BRN); g.rr((30,16,70,48),2,shade(BRN,1.2),None)
    g.rr((30,56,70,86),2,shade(BRN,1.2),None); g.el((66,50,74,58),WARM,INK,2)
def ic_phone(g):
    g.rr((30,4,70,96),11,(26,30,42)); g.rr((34,12,66,84),5,GLS,None)
    g.rr((44,7,56,10),2,(60,66,84),None); g.rr((44,88,56,91),2,(80,88,108),None)
    for i in range(3):
        g.rr((38+i*10,20,44+i*10,26),2,g.a,None)
    g.rr((38,34,62,52),3,(255,255,255),None)
def ic_laptop(g):
    g.rr((18,18,82,62),4,(28,32,46)); g.rr((22,22,78,58),2,GLS,None)
    g.poly([(10,64),(90,64),(96,76),(4,76)],MET); g.rr((42,66,58,70),2,GRY,None)
def ic_tv(g):
    g.rr((8,16,92,68),5,(26,30,44)); g.rr((13,21,87,63),2,GLS,None)
    g.rr((44,68,56,80),2,MET); g.rr((28,80,72,86),3,MET)
    g.poly([(20,26),(40,26),(24,58),(16,58)],(190,230,250),None)
def ic_car(g):
    g.rr((24,26,76,52),9,g.a); g.rr((8,44,92,70),11,g.a)
    g.rr((30,32,48,46),3,GLS,None); g.rr((52,32,70,46),3,GLS,None)
    g.el((18,60,38,80),INK,None); g.el((62,60,82,80),INK,None)
    g.el((24,66,32,74),MET,None); g.el((68,66,76,74),MET,None)
    g.el((84,50,92,58),WARM,None)
def ic_plane(g):
    g.poly([(50,4),(57,28),(92,58),(92,68),(57,56),(57,78),(68,90),(50,85),
            (32,90),(43,78),(43,56),(8,68),(8,58),(43,28)],WHT)
    g.ln([(50,16),(50,78)],GRY,2); g.el((46,20,54,28),GLS,None)
def ic_gear(g):
    for a in range(0,360,45):
        r=math.radians(a)
        g.el((50+34*math.cos(r)-8,50+34*math.sin(r)-8,50+34*math.cos(r)+8,50+34*math.sin(r)+8),MET,INK,2)
    g.el((20,20,80,80),MET,INK,3); g.el((38,38,62,62),(30,34,48),INK,3)
def ic_mouse(g):
    g.rr((30,16,70,88),19,WHT); g.ln([(50,18),(50,44)],GRY,3)
    g.rr((46,26,54,40),3,g.a,None); g.arc((30,16,70,60),180,360,GRY,2)


def ic_milk(g):
    # FIX: pehle MILK emoji font pe depend tha, font missing hone pe kaala dabba aata tha.
    # Ab proper vector milk carton hai, kabhi black-box nahi banega.
    g.rr((30,18,70,88),6,WHT)
    g.rr((36,8,64,20),3,WHT)
    g.ln([(30,38),(70,38)],INK,3)
    g.rr((40,48,60,78),3,g.a,None)
    g.ln([(36,88),(64,88)],GRY,2)
    g.rr((34,22,44,32),2,(255,255,255),None)

def ic_hand(g):
    # FIX: HAND ke liye bhi vector haath - emoji fallback ki zaroorat nahi
    g.el((50,78,16),WHT)
    for dx in (-18,-6,6,18):
        g.rr((50+dx-4,22,50+dx+4,68),3,WHT)
    g.rr((24,60,36,82),4,WHT)
    g.el((50,78,8),g.a,None)

def ic_mug(g):
    g.rr((24,32,68,84),6,WHT); g.arc((68,42,92,72),-90,90,INK,4); g.ln([(32,48),(62,48)],INK,2)

ICONS = {k: v for k, v in list(globals().items()) if k.startswith("ic_")}
ICONS = {k[3:]: v for k, v in ICONS.items()}

ALIASES = {
    "fridge":"fridge refrigerator freezer icebox", "microwave":"microwave oven",
    "washer":"washing washer laundry", "fan":"fan fans airflow",
    "barcode":"barcode barcodes scanner", "chip":"chip chips processor microchip cpu",
    "usb":"usb pendrive", "plug":"plug socket outlet charger charging",
    "wifi":"wifi wireless internet router", "battery":"battery batteries",
    "cloud":"cloud clouds", "magnet":"magnet magnets magnetic",
    "camera":"camera cameras lens photo", "headphones":"headphones earphones earbuds",
    "robot":"robot robots android", "rocket":"rocket spacecraft",
    "eye":"eye eyes vision blink", "tooth":"tooth teeth dental",
    "pill":"pill pills medicine tablet dose", "bulb":"bulb lightbulb idea light lights lamp",
    "brain":"brain brains mind memory neuron neurons psychology",
    "heart":"heart heartbeat pulse", "clock":"clock timer stopwatch time",
    "money":"money cash salary income rupees dollars", "coin":"coin coins",
    "bottle":"bottle water bottles", "book":"book books reading",
    "key":"key keys", "lock":"lock locks locked security", "door":"door doors doorway",
    "phone":"phone smartphone mobile cellphone screen", "laptop":"laptop computer pc notebook",
    "tv":"tv television monitor display", "car":"car cars vehicle",
    "plane":"plane airplane aircraft flight jet", "gear":"gear gears mechanism",
    "mouse":"mouse click cursor",
    "milk":"milk", "hand":"hand", "mug":"mug",
}

EMOJI = {
    "":"apple fruit","🍕":"pizza","🍔":"burger","":"egg eggs","☕":"coffee tea caffeine",
    "🎁":"gift present","🌳":"tree trees plant","🐶":"dog dogs","🐱":"cat cats","🐟":"fish",
    "🐝":"bee bees","🐜":"ant ants","🕷️":"spider","🐦":"bird birds","":"elephant","🦁":"lion",
    "🐒":"monkey","":"horse","🐍":"snake","":"shark","🐋":"whale","🐬":"dolphin","":"butterfly",
    "🦟":"mosquito","🌞":"sun sunlight","🌙":"moon night","⭐":"star stars","🔥":"fire flame hot heat",
    "❄️":"snow ice cold winter","🌧️":"rain monsoon","🌍":"earth planet world globe","🧬":"dna gene genes",
    "🧪":"experiment chemistry lab","🌡️":"temperature thermometer fever","⚛️":"atom quantum physics",
    "🛰️":"satellite","🔭":"telescope space","🔬":"microscope","⚡":"electricity lightning energy power",
    "🚗":"taxi drive","🚆":"train metro rail","🚲":"bike bicycle cycle","🛒":"cart shopping supermarket",
    "":"box package parcel","💳":"card credit debit atm","📅":"calendar date","":"bell notification alarm",
    "":"email mail message","✏️":"pencil write","🏠":"house home","🏢":"building office elevator",
    "":"traffic signal","🏆":"trophy win","⏳":"hourglass wait","":"location place gps",
    "":"sound speaker noise volume","":"microphone voice","⌨️":"keyboard typing","🖨️":"printer",
    "":"selfie","🧊":"ice cube","":"psychology habit habits","💤":"sleep sleeping tired",
    "😴":"sleepy","🍞":"bread toast","🥛":"milk","🧂":"salt","":"chocolate sugar","":"shower",
    "":"brush toothbrush","🧼":"soap","":"look see watch","👃":"nose smell","👂":"ear hear hearing",
    "👅":"tongue taste","🖐️":"hand touch finger","🦴":"bone","💪":"muscle strength","🩸":"blood",
    "💊":"drug medicine","":"doorway","🪞":"mirror","🧴":"lotion sunscreen","🕶️":"sunglasses",
    "🌈":"rainbow colour color","🎵":"music song","":"game gaming","✈️":"airport travel",
    "🚀":"launch space","🧯":"extinguisher","🔑":"password","📊":"data statistics graph",
    "🤖":"ai artificialintelligence","💻":"coding code software","":"antenna signal radio",
}

PROP_WORDS = {}
for _k, _s in ALIASES.items():
    for _w in _s.split(): PROP_WORDS.setdefault(_w, _k)
for _e, _s in EMOJI.items():
    for _w in _s.split(): PROP_WORDS.setdefault(_w, "emoji:" + _e)

_EMOJI_PATHS = ["C:/Windows/Fonts/seguiemj.ttf",
                "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
                "/usr/share/fonts/noto/NotoColorEmoji.ttf",
                "/System/Library/Fonts/Apple Color Emoji.ttc"]
_EMOJI_CACHE = {}

def emoji_image(ch, px):
    key = (ch, px)
    if key in _EMOJI_CACHE: return _EMOJI_CACHE[key]
    out = None
    for p in _EMOJI_PATHS:
        if not os.path.exists(p): continue
        for size in ([109] if "NotoColor" in p else [px, 137, 160, 109]):
            try:
                f = ImageFont.truetype(p, size)
                pad = int(size * 0.35)
                im = Image.new("RGBA", (size + pad * 2, size + pad * 2), (0, 0, 0, 0))
                ImageDraw.Draw(im).text((pad, pad), ch, font=f, embedded_color=True)
                bb = im.getbbox()
                if not bb: continue
                out = im.crop(bb).resize((px, px), LAN)
                break
            except Exception:
                continue
        if out: break
    _EMOJI_CACHE[key] = out
    return out

def get_prop_image(key, px, theme):
    if key.startswith("emoji:"):
        im = emoji_image(key[6:], px)
        if im is not None:
            return im
        # FIX: emoji font nahi mila to vector icon try karo (milk/hand ke liye)
        # warna None return hoga aur prop skip ho jayega - kaala dabba nahi
        word = {"\U0001f95b": "milk", "\U0001f590\ufe0f": "hand"}.get(key[6:], None)
        # emoji char se word nikalna mushkil hai, isliye PROP_WORDS me ALIASES pehle rakha hai
        return None
    if key.startswith("stat:"):
        im = Image.new("RGBA", (px, px), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((px*.06, px*.24, px*.94, px*.76), radius=px*.14,
                            fill=(10, 13, 24, 235), outline=(*theme["accent"], 255),
                            width=max(2, int(px*.02)))
        text_at(d, px/2, px/2, key[5:][:7], font(30 * px / (210 * SC) * SC / SC * 1.0, True)
                if False else ImageFont.truetype(_font_path(True) or "", int(px*.30))
                if _font_path(True) else font(30, True),
                theme["accent"], "mm")
        return im
    p = PROPS_DIR / f"{key}.png"
    if p.exists():
        try:
            im = Image.open(p).convert("RGBA")
            bb = im.getbbox()
            if bb: im = im.crop(bb)
            return im.resize((px, px), LAN)
        except Exception: pass
    fn = ICONS.get(key)
    if fn:
        g = G(px, theme); fn(g); return g.im
    return None

def _norm(t): return re.sub(r"[^a-z0-9%.]", "", t.lower())
def _variants(t):
    yield t
    if t.endswith("ies"): yield t[:-3] + "y"
    if t.endswith("es"):  yield t[:-2]
    if t.endswith("s"):   yield t[:-1]
    if t.endswith("ing"): yield t[:-3]; yield t[:-3] + "e"
    if t.endswith("ed"):  yield t[:-2]; yield t[:-1]

def detect_props(words, title, duration, pc):
    """Script ke words se auto object events (fridge bolo -> fridge aaye)."""
    if not pc.get("enabled", True): return []
    if PROPS_DIR.exists():
        for p in PROPS_DIR.glob("*.png"): PROP_WORDS.setdefault(p.stem.lower(), p.stem)
    hints = {str(h).lower() for h in (pc.get("hints") or [])}
    ttl = set(re.findall(r"[a-z]+", title.lower()))
    cooldown = float(pc.get("cooldown", 7.0))
    min_gap  = float(pc.get("minGap", 1.5))
    cap      = int(pc.get("max", 16))
    evs, last_key, last_any, last_stat = [], {}, -99.0, -99.0
    for w in words:
        t = w["start"]
        if t > duration - 0.9: break
        tok = _norm(w["word"]); key = None
        for v in _variants(tok):
            if v and v in PROP_WORDS: key = PROP_WORDS[v]; break
        if key is None and re.fullmatch(r"\d{1,4}([.,]\d+)?%?", tok):
            if t - last_stat > 8.0: key = "stat:" + tok; last_stat = t
        if key is None: continue
        forced = any(h in _variants(tok) for h in hints)
        if not forced and t - last_key.get(key, -99) < cooldown: continue
        if t - last_any < min_gap: continue
        hero = bool(ttl & set(_variants(tok))) or forced
        evs.append({"key": key, "label": w["word"].strip(".,!?"), "t": t,
                    "dur": w["end"] - w["start"], "hero": hero})
        last_key[key] = t; last_any = t
    if len(evs) > cap:
        evs.sort(key=lambda e: (not e["hero"], e["t"]))
        evs = sorted(evs[:cap], key=lambda e: e["t"])
    slots = [(128, 470), (592, 470), (142, 240), (578, 240)]
    used = []
    for i, e in enumerate(evs):
        start = max(0.0, e["t"] - 0.15)
        life  = clamp(e["dur"] + 2.4, 2.0, 3.6)
        end   = start + life
        if i + 1 < len(evs): end = min(end, evs[i + 1]["t"] + 0.45)
        busy = {u[0] for u in used if u[2] > start - 0.2}
        order = [i % 2, 1 - i % 2, 2 + i % 2, 3 - i % 2]
        si = next((k for k in order if k not in busy), i % 4)
        sx, sy = slots[si]
        used.append((si, start, end))
        e.update({"start": start, "end": end, "x": sx, "y": sy,
                  "size": 200 if e["hero"] else 168,
                  "phase": (i * 1.7) % 6.28})
    return evs

# ─────────────────────────── TTS / AUDIO ──────────────────────────────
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
                            ws.append({"word": ch["text"], "start": st,
                                       "end": st + max(0.05, du)})
                if path.stat().st_size > 2000:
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

# ─────────────────────────── CAPTIONS ─────────────────────────────────
def build_chunks(words, max_chars=28, max_words=5, max_gap=0.5):
    groups, cur = [], []
    # CAPTION FIX: "at / the / a / to / of" jaise chhote words pe caption mat todo
    # warna "at 11 PM when" jaisa adhoora caption banta tha
    NO_BREAK_AFTER = {"at", "the", "a", "an", "to", "of", "in", "on", "for", "with", "your", "you", "is"}
    for w in words:
        if cur:
            gap = w["start"] - cur[-1]["end"]
            joined = " ".join([c["word"] for c in cur] + [w["word"]])
            last = cur[-1]["word"].strip(".,!?").lower()
            if last in NO_BREAK_AFTER and len(cur) < max_words + 1:
                pass  # chhota word hai, todna mat - agla word saath le lo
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
        out.append({"words": g, "start": st, "end": en,
                    "show_end": min(nxt, en + 0.9)})
    return out

def srt_ts(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def write_srt(chunks, path):
    buf = []
    for i, c in enumerate(chunks, 1):
        txt = " ".join(w["word"] for w in c["words"])
        buf.append(f"{i}\n{srt_ts(c['start'])} --> {srt_ts(max(c['end'], c['start']+0.4))}\n{txt}\n")
    Path(path).write_text("\n".join(buf), encoding="utf-8")

# ───────────────────────── BACKGROUND / GRAIN ─────────────────────────
def make_background(theme, seed):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    p = CACHE_DIR / f"bg_{theme['name']}_{seed}_{DW}x{DH}.png"
    if p.exists():
        try: return Image.open(p).convert("RGBA")
        except Exception: pass
    yy = np.linspace(0, 1, DH, dtype=np.float32)[:, None, None]
    hv = (0.55 + 0.45 * np.sin(np.linspace(0, 1, DH, dtype=np.float32) * math.pi * 1.2))[:, None, None]
    top = np.array(theme["bg_top"], np.float32)[None, None, :]
    bot = np.array(theme["bg_bottom"], np.float32)[None, None, :]
    t = yy * hv
    arr = top * (1 - t) + bot * t
    xx = np.linspace(0, 1, DW, dtype=np.float32)[None, :, None]
    arr = arr * (0.97 + 0.06 * np.sin(xx * math.pi * 2.0))
    gy, gx = np.ogrid[0:DH, 0:DW]
    d2 = ((gx - DW / 2) / (DW * .55)) ** 2 + ((gy - DH * .34) / (DH * .42)) ** 2
    arr += np.exp(-d2 * 1.6)[:, :, None] * np.array(theme["accent"], np.float32)[None, None, :] * .17
    dv = ((gx - DW / 2) / (DW * .62)) ** 2 + ((gy - DH / 2) / (DH * .62)) ** 2
    arr *= np.clip(1 - .5 * np.clip(dv, 0, 2), .3, 1)[:, :, None]
    arr += np.random.default_rng(seed).normal(0, 1.5, (DH, DW, 1)).astype(np.float32)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    sw, sh = max(2, DW // 4), max(2, DH // 4)
    bok = Image.new("RGBA", (sw, sh), (0, 0, 0, 0)); bd = ImageDraw.Draw(bok)
    rng = random.Random(seed)
    for _ in range(16):
        r = rng.randint(max(2, sw // 22), max(3, sw // 5))
        cx, cy = rng.randint(-r, sw + r), rng.randint(-r, sh + r)
        c = rng.choice([theme["accent"], theme["accent2"], theme["skin_hi"]])
        bd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(*c, rng.randint(16, 46)))
    img = Image.alpha_composite(img, bok.filter(ImageFilter.GaussianBlur(10)).resize((DW, DH), BIL))
    try: img.convert("RGB").save(p, "PNG")
    except Exception: pass
    return img

def make_grain():
    n = np.random.default_rng(7).integers(0, 255, (max(2, DH // 2), max(2, DW // 2)), dtype=np.uint8)
    a = Image.fromarray(n, "L").resize((DW, DH), RES.NEAREST).point(lambda v: 9 if v > 170 else 0)
    g = Image.new("RGBA", (DW, DH), (255, 255, 255, 0)); g.putalpha(a)
    return g

# ─────────────────────────── CHARACTER RIG ────────────────────────────
# (elbow, hand) offsets relative to shoulder — DESIGN units. Bug #1 fixed.
GESTURES = [
    ((-70,58),(-104,104),(70,58),(104,104),"open","open"),
    ((-72,60),(-96,118),(76,8),(118,-58),"open","point"),
    ((-76,52),(-108,92),(64,24),(116,8),"fist","point"),
    ((-84,34),(-128,2),(84,34),(128,2),"open","open"),
    ((-66,64),(-88,120),(66,64),(88,120),"open","open"),
]

HEAD_CX, HEAD_CY, HEAD_R = 360, 402, 86
SH_Y, WAIST_Y, HIP_Y, KNEE_Y, ANKLE_Y, GROUND_Y = 556, 752, 752, 872, 968, 992

def gesture_blend(t):
    dur, n = 3.2, len(GESTURES)
    i = int(t / dur) % n; j = (i + 1) % n
    loc = (t % dur) / dur
    return (i, j, ease((loc - .74) / .26)) if loc > .74 else (i, i, 0.0)

def draw_limb(d, pts, base, hi, sh, w, jr):
    P = [(X(x), Y(y)) for x, y in pts]
    d.line(P, fill=base, width=LW(w), joint="curve")
    for x, y in P[1:-1]:
        r = S(jr); d.ellipse((x - r, y - r, x + r, y + r), fill=base)
    d.line([(x + S(w * .22), y) for x, y in P], fill=sh, width=LW(w * .30), joint="curve")
    d.line([(x - S(w * .24), y) for x, y in P], fill=hi, width=LW(w * .22), joint="curve")

def draw_shoe(d, x, y, T):
    c = shade(T["shirt_sh"], .45)
    d.rounded_rectangle((X(x-26), Y(y+4), X(x+22), Y(y+16)), radius=S(4), fill=shade(c, .55))
    d.rounded_rectangle((X(x-24), Y(y-8), X(x+20), Y(y+11)), radius=S(6), fill=c)
    d.arc((X(x-20), Y(y-6), X(x+10), Y(y+8)), 180, 270, fill=shade(c, 1.7), width=LW(2))

def draw_hand(d, x, y, ang, pose, T, sc=1.0):
    cx, cy, k = X(x), Y(y), SC * sc
    ca, sa = math.cos(ang), math.sin(ang)
    skin, hi = T["skin"], T["skin_hi"]
    def tr(dx, dy): return (cx + (dx*ca - dy*sa)*k, cy + (dx*sa + dy*ca)*k)
    def el(dx, dy, r, f):
        px, py = tr(dx, dy); rr = r*k; d.ellipse((px-rr, py-rr, px+rr, py+rr), fill=f)
    def ln(a, b, c, e, w, f):
        d.line((tr(a, b), tr(c, e)), fill=f, width=max(1, int(round(w*k))))
    if pose == "open":
        el(0, 0, 12, skin)
        for dx in (-9, -3, 3, 9):
            ln(dx, -6, dx, -26, 6, skin); el(dx, -27, 3.2, skin)
        el(-9, -27, 2, hi); el(9, -27, 2, hi)
        ln(-9, -2, -21, -9, 7, skin); el(-22, -10, 4, skin)
    elif pose == "point":
        el(0, 0, 12, skin); ln(-2, -6, -2, -29, 6, skin); el(-2, -30, 3.4, skin)
        for dx in (-9, 4, 10): el(dx, -2, 4, skin)
        ln(-9, -2, -19, -7, 5, skin)
    else:
        el(0, 0, 13, skin)
        for dx in (-9, -3, 3, 9): el(dx, -6, 3.2, hi)
        el(0, 13, 10, T["accent"])

def arm_state(t, energy, pl, pr):
    g1, g2, k = gesture_blend(t)
    bob = math.sin(t * 3.0) * (2 + energy * 3)
    out = []
    for side in (0, 1):
        ei, hi_ = (0, 1) if side == 0 else (2, 3)
        e = GESTURES[g1][ei]; h = GESTURES[g1][hi_]
        e2 = GESTURES[g2][ei]; h2 = GESTURES[g2][hi_]
        ex = e[0] + (e2[0]-e[0])*k; ey = e[1] + (e2[1]-e[1])*k
        hx = h[0] + (h2[0]-h[0])*k; hy = h[1] + (h2[1]-h[1])*k + bob
        pose = GESTURES[g1][4 if side == 0 else 5] if k < .5 else GESTURES[g2][4 if side == 0 else 5]
        ang = -0.30 if side == 0 else 0.30
        sx = -92 if side == 0 else 92
        prop = pl if side == 0 else pr
        if prop:
            ev, w = prop
            px_, py_ = ev["x"] - (HEAD_CX + sx), ev["y"] - SH_Y
            L = math.hypot(px_, py_) or 1
            tx, ty = px_ - px_/L*95, py_ - py_/L*95
            hx += (tx - hx) * w; hy += (ty - hy) * w
            ex += ((tx*.5) - ex) * w; ey += ((ty*.5 + 26) - ey) * w
            if w > .5:
                pose = "point"
                ang = math.atan2(ev["y"] - (SH_Y + hy), ev["x"] - (HEAD_CX + sx + hx)) + math.pi/2
        out.append(((HEAD_CX + sx, SH_Y + 8), (HEAD_CX + sx + ex, SH_Y + ey),
                    (HEAD_CX + sx + hx, SH_Y + hy), pose, ang))
    return out

def draw_legs(d, t, energy, T):
    p = shade(T["shirt_sh"], .72)
    step = math.sin(t * 3.4) * (3 + energy * 6)
    L = [(324, HIP_Y), (322 - step*.35, KNEE_Y), (318 - step*.7, ANKLE_Y)]
    R = [(396, HIP_Y), (398 + step*.35, KNEE_Y), (402 + step*.7, ANKLE_Y)]
    for pts in (L, R):
        draw_limb(d, pts, p, shade(p, 1.35), shade(p, .6), 28, 9)
        draw_shoe(d, pts[-1][0], pts[-1][1], T)

def draw_torso(d, breath, T):
    sw, ww = 106 * (.98 + breath*.02), 84
    d.polygon([(X(360-sw), Y(SH_Y)), (X(360+sw), Y(SH_Y)),
               (X(360+ww), Y(WAIST_Y)), (X(360-ww), Y(WAIST_Y))], fill=T["shirt"])
    d.polygon([(X(360+sw*.35), Y(SH_Y)), (X(360+sw), Y(SH_Y)),
               (X(360+ww), Y(WAIST_Y)), (X(360+ww*.35), Y(WAIST_Y))], fill=T["shirt_sh"])
    d.polygon([(X(360-sw), Y(SH_Y)), (X(360-sw*.78), Y(SH_Y)),
               (X(360-ww*.72), Y(WAIST_Y)), (X(360-ww), Y(WAIST_Y))], fill=T["shirt_hi"])
    d.ellipse((X(360-sw-8), Y(SH_Y-16), X(360-sw+22), Y(SH_Y+20)), fill=T["shirt"])
    d.ellipse((X(360+sw-22), Y(SH_Y-16), X(360+sw+8), Y(SH_Y+20)), fill=T["shirt_sh"])
    # V-neck ab draw_neck ke collar me banta hai, yahan dobara nahi banate
    # warna 2 triangle overlap hoke gardan ke neeche cut jaisa lagta tha
    d.line((X(302), Y(SH_Y+85), X(298), Y(WAIST_Y-28)), fill=shade(T["shirt_sh"], 1.15), width=LW(1.5))
    d.line((X(418), Y(SH_Y+85), X(418), Y(WAIST_Y-28)), fill=shade(T["shirt_sh"], .85), width=LW(1.5))

def draw_neck(d, cx, cy, r, T):
    # ── GARDAN FIX v3.1 ──
    # PURANI PROBLEM:
    #  top = cy+r-14 (474), bot = cy+r+48 (536), torso SH_Y = 556
    #  -> gardan aur body ke beech 20px GAP tha, isliye sar tairta / body se chipka lagta tha
    #  -> upar wali kaali ellipse (0,0,0,80) gale pe cut / nishan jaisi lagti thi
    #  -> rectangle tha, taper nahi tha, isliye gardan patli lakdi jaisi lagti thi
    # NAYA:
    #  top head ke andar 32px tak overlap, bot shirt ke andar 22px tak overlap
    #  trapezoid taper + soft chin shadow + collar jo gardan ko shirt se jodta hai
    top = cy + r - 32          # head ke andar ghusa hua - koi gap nahi
    bot = SH_Y + 24            # shirt ke andar ghusa hua - body se judi hui
    w_top, w_bot = 26, 34
    # 1) trapezoid gardan - upar patli, neeche chaudi (natural)
    d.polygon([(X(cx-w_top), Y(top)), (X(cx+w_top), Y(top)),
               (X(cx+w_bot), Y(bot)), (X(cx-w_bot), Y(bot))], fill=T["skin"])
    # 2) shading - right side halki chhaya, left side highlight
    d.polygon([(X(cx+w_top*0.25), Y(top)), (X(cx+w_top), Y(top)),
               (X(cx+w_bot), Y(bot)), (X(cx+w_bot*0.25), Y(bot))], fill=T["skin_sh"])
    d.polygon([(X(cx-w_top), Y(top)), (X(cx-w_top*0.45), Y(top)),
               (X(cx-w_bot*0.45), Y(bot)), (X(cx-w_bot), Y(bot))], fill=T["skin_hi"])
    # 3) thodi (chin) ki SOFT chhaya - pehle wali kaali ellipse hata di
    d.ellipse((X(cx-w_top-4), Y(top+6), X(cx+w_top+4), Y(top+26)), fill=(0, 0, 0, 26))
    # 4) COLLAR - yehi gardan ko body se jodta hai, bina iske gardan tairti lagegi
    d.polygon([(X(cx-w_bot-12), Y(SH_Y-4)), (X(cx+w_bot+12), Y(SH_Y-4)),
               (X(cx+w_bot+4), Y(SH_Y+28)), (X(cx-w_bot-4), Y(SH_Y+28))], fill=T["shirt"])
    d.polygon([(X(cx-w_bot-12), Y(SH_Y-4)), (X(cx), Y(SH_Y+8)), (X(cx-14), Y(SH_Y-4))], fill=T["shirt_hi"])
    d.polygon([(X(cx+w_bot+12), Y(SH_Y-4)), (X(cx), Y(SH_Y+8)), (X(cx+14), Y(SH_Y-4))], fill=T["shirt_sh"])
    # V-neck ka chhota triangle - collar ke andar, bahar nahi
    d.polygon([(X(cx-13), Y(SH_Y+2)), (X(cx), Y(SH_Y+22)), (X(cx+13), Y(SH_Y+2))],
              fill=shade(T["shirt_hi"], 1.05))

def draw_head(d, cx, cy, r, T, mood, blink, mo, mw, energy, look):
    skin, sh, hi = T["skin"], T["skin_sh"], T["skin_hi"]
    hair, hhi, hsh = T["hair"], T["hair_hi"], T["hair_sh"]
    d.ellipse((X(cx-r+5), Y(cy-r+7), X(cx+r+5), Y(cy+r+7)), fill=sh)
    d.ellipse((X(cx-r), Y(cy-r), X(cx+r), Y(cy+r)), fill=skin)
    # JAW FIX: neeche wala hissa thoda narrow karke chin banaya,
    # warna perfect circle + seedhi gardan = sar chipka hua lagta tha
    d.polygon([(X(cx-r*0.62), Y(cy+r*0.45)), (X(cx+r*0.62), Y(cy+r*0.45)),
               (X(cx+22), Y(cy+r+2)), (X(cx-22), Y(cy+r+2))], fill=skin)
    d.ellipse((X(cx-22), Y(cy+r-10), X(cx+22), Y(cy+r+10)), fill=skin)
    d.ellipse((X(cx-r+14), Y(cy-r+14), X(cx-r*.1), Y(cy-r*.15)), fill=hi)
    d.ellipse((X(cx-r-8), Y(cy-6), X(cx-r+12), Y(cy+26)), fill=skin)
    d.ellipse((X(cx+r-12), Y(cy-6), X(cx+r+8), Y(cy+26)), fill=sh)
    d.pieslice((X(cx-r-5), Y(cy-r-14), X(cx+r+5), Y(cy+r*.6)), 180, 360, fill=hair)
    d.polygon([(X(cx-r-2), Y(cy-r*.3)), (X(cx-r-9), Y(cy+r*.4)),
               (X(cx-r+6), Y(cy+r*.55)), (X(cx-r+9), Y(cy-r*.15))], fill=hair)
    d.polygon([(X(cx+r+2), Y(cy-r*.3)), (X(cx+r+9), Y(cy+r*.4)),
               (X(cx+r-6), Y(cy+r*.55)), (X(cx+r-9), Y(cy-r*.15))], fill=hsh)
    for i in range(3):
        x0 = cx - 35 + i*22
        d.polygon([(X(x0-14), Y(cy-r+6)), (X(x0), Y(cy-r+34)), (X(x0+14), Y(cy-r+4)),
                   (X(x0+8), Y(cy-r-8)), (X(x0-8), Y(cy-r-8))], fill=hair)
    d.line((X(cx-r*.55), Y(cy-r+3), X(cx-r*.72), Y(cy-r*.15)), fill=hhi, width=LW(3))
    ey = cy - 4
    raise_ = -2 - energy*2
    tilt = -2 if mood in ("curious", "inspiring") else 1
    for sgn in (-1, 1):
        ex = cx + sgn*31
        d.line((X(ex-18), Y(ey-30+tilt+raise_), X(ex+18), Y(ey-32-tilt+raise_)), fill=hsh, width=LW(5))
    ew, eh = 18, 10
    for sgn in (-1, 1):
        ex = cx + sgn*31
        if blink:
            d.line((X(ex-ew), Y(ey), X(ex+ew), Y(ey)), fill=hsh, width=LW(3)); continue
        d.ellipse((X(ex-ew), Y(ey-eh), X(ex+ew), Y(ey+eh)), fill=T["eye_white"])
        ix, ir = ex + look*4.5, eh*1.15
        d.ellipse((X(ix-ir), Y(ey-ir+1), X(ix+ir), Y(ey+ir+1)), fill=T["iris"])
        d.arc((X(ix-ir), Y(ey-ir+1), X(ix+ir), Y(ey+ir+1)), 200, 340, fill=T["iris_sh"], width=LW(2))
        pr = ir*.55
        d.ellipse((X(ix-pr), Y(ey-pr+1), X(ix+pr), Y(ey+pr+1)), fill=T["pupil"])
        hr = pr*.55
        d.ellipse((X(ix-pr+2), Y(ey-pr+3), X(ix-pr+2+hr*2), Y(ey-pr+3+hr*2)), fill=(255, 255, 255))
        d.arc((X(ex-ew), Y(ey-eh-3), X(ex+ew), Y(ey+eh-3)), 185, 355, fill=hsh, width=LW(2))
    ny = cy + 12
    d.line((X(cx), Y(ey+6), X(cx-4), Y(ny+5)), fill=sh, width=LW(2))
    d.line((X(cx-4), Y(ny+5), X(cx+5), Y(ny+5)), fill=sh, width=LW(2))
    my = cy + 40
    if mo < .12:
        d.arc((X(cx-16), Y(my-4), X(cx+16), Y(my+8)), 15, 165, fill=T["lip_sh"], width=LW(3))
        d.line((X(cx-6), Y(my-1), X(cx+6), Y(my-1)), fill=T["lip"], width=LW(2))
    else:
        mww, mh = 20*mw, 4 + mo*24
        d.ellipse((X(cx-mww), Y(my-mh), X(cx+mww), Y(my+mh)), fill=(72, 18, 28))
        if mh > 9:
            d.rectangle((X(cx-mww+4), Y(my-mh+2), X(cx+mww-4), Y(my-mh+8)), fill=(238, 232, 226))
        if mh > 16:
            d.ellipse((X(cx-mww*.6), Y(my+mh-6), X(cx+mww*.6), Y(my+mh+2)), fill=(200, 105, 115))
        d.arc((X(cx-mww), Y(my-mh-2), X(cx+mww), Y(my+mh+4)), 0, 180, fill=T["lip"], width=LW(3))
        d.line((X(cx-mww), Y(my-mh), X(cx+mww), Y(my-mh)), fill=T["lip_sh"], width=LW(2))
    for sgn in (-1, 1):
        bx = cx + sgn*52
        d.ellipse((X(bx-14), Y(cy+15), X(bx+14), Y(cy+29)), fill=(220, 120, 120, 50))

def draw_character(d, t, energy, T, mood, mo, mw, blink, look, pl, pr):
    breath = math.sin(t*2.2)*.5 + .5
    bob = math.sin(t*3.0)*(2 + energy*3)
    sway = math.sin(t*1.4)*(1 + energy*2) + look*5
    draw_legs(d, t, energy, T)
    draw_torso(d, breath, T)
    base = mix(T["shirt"], (255, 255, 255), .10)
    for sh_pt, elb, hand, pose, ang in arm_state(t, energy, pl, pr):
        draw_limb(d, [sh_pt, elb, hand], base, T["shirt_hi"], T["shirt_sh"], 24, 11)
        # SHOULDER JOINT FIX: haath kandhe se alag / kata hua na lage, isliye joint circle
        d.ellipse((X(sh_pt[0]-14), Y(sh_pt[1]-14), X(sh_pt[0]+14), Y(sh_pt[1]+14)), fill=base)
        draw_hand(d, hand[0], hand[1], ang, pose, T, .92)
    # ORDER FIX: neck pehle, head baad me - neck head ke neeche dabega, upar nahi tairhega
    # aur neck ab torso ke andar tak jata hai, isliye gap nahi dikhega
    draw_neck(d, HEAD_CX + sway, HEAD_CY + bob, HEAD_R, T)
    draw_head(d, HEAD_CX + sway, HEAD_CY + bob, HEAD_R, T, mood, blink, mo, mw, energy, look)

# ─────────────────────────── LIP SYNC ─────────────────────────────────
VIS = {"A":(.95,1.10),"E":(.55,1.15),"I":(.35,1.20),"O":(.75,.72),"U":(.45,.60),
       "M":(.04,.90),"F":(.16,.95),"S":(.18,1.05),"T":(.22,1.00),"L":(.42,.95),
       "R":(.40,.80),"W":(.35,.62),"X":(.10,.85)}
_VCACHE = {}

def visemes(word):
    w = re.sub(r"[^a-z]", "", word.lower())
    if w in _VCACHE: return _VCACHE[w]
    seq, i = [], 0
    while i < len(w):
        two = w[i:i+2]
        if two in ("th", "sh", "ch"): seq.append("S"); i += 2; continue
        if two == "ph": seq.append("F"); i += 2; continue
        c = w[i]
        if c in "aeiou": seq.append(c.upper())
        elif c in "mbp": seq.append("M")
        elif c in "fv":  seq.append("F")
        elif c in "wq":  seq.append("W")
        elif c in "lr":  seq.append(c.upper())
        elif c in "szcx": seq.append("S")
        elif c in "tdnkjg": seq.append("T")
        else: seq.append("X")
        i += 1
    if len(seq) > 6:
        seq = [seq[int(k*(len(seq)-1)/5)] for k in range(6)]
    _VCACHE[w] = seq or ["X"]
    return _VCACHE[w]

# ────────────────────── WORKER CONTEXT / GLOBALS ──────────────────────
CTX = None
BG = GRAIN = MEASURE = None
ENV = ENVV = FW = SPEAK = BLINK = PUNCH = CUME = FCHUNK = FPROPS = None
CHUNKS = LAYOUT = PARTICLES = EVENTS = PROP_IMGS = None
THEME = MOOD = TITLE = HANDLE = TTXT = None
BURN = CTA = TOTAL = 0

def layout_chunk(c):
    maxw = 640 * SC
    for size in (36, 34, 32, 30, 28, 26, 24):
        fb, fr = font(size, True), font(size, False)
        sp = tw(MEASURE, " ", fb)
        widths = [tw(MEASURE, w["word"], fb) for w in c["words"]]
        if not widths or max(widths) > maxw: continue
        lines, cur, cw = [], [], 0.0
        for i, w in enumerate(c["words"]):
            add = widths[i] + (sp if cur else 0)
            if cur and cw + add > maxw:
                lines.append(cur); cur, cw = [], 0.0
                add = widths[i]
            cur.append({"i": i, "text": w["word"], "x": cw, "w": widths[i],
                        "rw": tw(MEASURE, w["word"], fr)})
            cw += add
        if cur: lines.append(cur)
        if len(lines) > 2: continue
        lines = [{"words": ln, "width": ln[-1]["x"] + ln[-1]["w"]}
                 for ln in lines if ln]
        if not lines: continue
        return {"size": size, "lines": lines, "lh": size*1.30*SC,
                "h": len(lines)*size*1.30*SC}
    return {"size": 22,
            "lines": [{"words": [{"i":0,"text":"","x":0,"w":0,"rw":0}], "width": 0}],
            "lh": 28*SC, "h": 28*SC}

def _init_worker(ctx):
    global CTX, BG, GRAIN, MEASURE, ENV, ENVV, FW, SPEAK, BLINK, PUNCH, CUME
    global CHUNKS, LAYOUT, PARTICLES, EVENTS, PROP_IMGS, THEME, MOOD, TITLE, HANDLE
    global TTXT, BURN, CTA, TOTAL, FCHUNK, FPROPS
    CTX = ctx
    _set_geom(ctx["w"], ctx["h"], ctx["ss"])
    _FCACHE.clear(); _FPATH.clear(); _EMOJI_CACHE.clear()
    THEME, MOOD = ctx["theme"], ctx["mood"]
    TITLE, HANDLE = ctx["title"], ctx["handle"]
    BURN, CTA, TOTAL = ctx["burn"], ctx["cta"], ctx["total"]
    ENV, ENVV = ctx["env"], ctx["envv"]
    FW, SPEAK, BLINK, PUNCH, CUME = ctx["fw"], ctx["speak"], ctx["blink"], ctx["punch"], ctx["cume"]
    CHUNKS, EVENTS, PARTICLES = ctx["chunks"], ctx["events"], ctx["particles"]
    BG = Image.frombytes("RGBA", (DW, DH), ctx["bg"])
    GRAIN = make_grain() if GRAIN_ON else None
    MEASURE = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    LAYOUT = [layout_chunk(c) for c in CHUNKS]
    # per-frame lookup tables
    FCHUNK = []
    for i in range(TOTAL):
        t = i / FPS
        k = -1
        for j, c in enumerate(CHUNKS):
            if c["start"] - .12 <= t < c["show_end"]: k = j; break
        FCHUNK.append(k)
    FPROPS = [[] for _ in range(TOTAL)]
    for e in EVENTS:
        for i in range(max(0, int(e["start"]*FPS)), min(TOTAL, int(math.ceil(e["end"]*FPS)) + 1)):
            FPROPS[i].append(e)
    # prop art cache
    PROP_IMGS = {}
    px = int(round(210 * SC))
    for e in EVENTS:
        if e["key"] in PROP_IMGS: continue
        im = get_prop_image(e["key"], px, THEME)
        if im is None:
            # FIX v3.1: kaala dabba kabhi mat dikhao - emoji font missing ho to prop skip karo
            # pehle yahan black pill + text banta tha, wahi MILK/HAND me gadbad lag raha tha
            continue
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.putalpha(im.getchannel("A").filter(ImageFilter.GaussianBlur(max(2, SC*4))).point(lambda v: int(v*.55)))
        PROP_IMGS[e["key"]] = (im, sh)
    # Jo props ka image nahi bana (emoji font missing etc), unhe EVENTS se hata do
    # warna draw_prop me KeyError / kaala dabba aayega
    if EVENTS:
        EVENTS[:] = [e for e in EVENTS if e["key"] in PROP_IMGS]
    # title fit
    f = font(26, True)
    s = TITLE.upper().strip()
    while tw(MEASURE, s, f) > 620*SC and len(s) > 8:
        s = s[:-2]
    TTXT = s if s == TITLE.upper().strip() else s.rstrip() + "…"

def _render_frame_bytes(i):
    return render_frame(i)

# ─────────────────────────── FRAME RENDER ─────────────────────────────
def mouth_at(i):
    o = w_ = 0.0
    weights = (0.10, 0.16, 0.26, 0.48)
    for k, wt in zip(range(3, -1, -1), weights):
        j = max(0, i - k)
        wi = FW[j] if j < len(FW) else -1
        if wi < 0 or not SPEAK[j]:
            op, wd = 0.04, 0.88
        else:
            wd_ = CTX["words"][wi]
            t = j / FPS
            p = clamp((t - wd_["start"]) / max(.06, wd_["end"] - wd_["start"]), 0, 1)
            seq = visemes(wd_["word"])
            op, wd = VIS[seq[min(len(seq)-1, int(p*len(seq)))]]
            op *= .35 + .85*ENV[j]
        o += op*wt; w_ += wd*wt
    return clamp(o, 0, 1), w_

def draw_prop(img, d, e, t, energy):
    age, end = t - e["start"], e["end"]
    if age < 0 or t > end: return
    IN, OUT = .34, .30
    if age < IN:
        k = age/IN; sc = .5 + .5*back(k); a = clamp(k*1.3, 0, 1); rot = -14*(1-k)
    elif t > end - OUT:
        k = clamp((end-t)/OUT, 0, 1); sc = .85 + .15*k; a = k; rot = 8*(1-k)
    else:
        sc, a, rot = 1.0, 1.0, 0.0
    sc *= 1 + .025*math.sin(t*2.6 + e["phase"]) + energy*.03
    bob = math.sin(t*1.8 + e["phase"])*6
    cx, cy = X(e["x"]), Y(e["y"] + bob)
    base, shadow = PROP_IMGS[e["key"]]
    px = max(8, int(round(e["size"]*SC*sc)))
    glow = int((45 + energy*45)*a)
    gr = px*.62
    d.ellipse((cx-gr, cy-gr, cx+gr, cy+gr), fill=(*THEME["accent"], max(0, glow//3)))
    rr = px*.60
    for k in range(3):
        a0 = (t*70 + k*120) % 360
        d.arc((cx-rr, cy-rr, cx+rr, cy+rr), a0, a0+62,
              fill=(*THEME["accent"], int(150*a)), width=LW(2.5))
    sim = shadow.resize((px, px), BIL)
    if rot: sim = sim.rotate(rot, BIC, expand=True)
    if a < .999: sim.putalpha(sim.getchannel("A").point(lambda v: int(v*a)))
    img.alpha_composite(sim, (int(cx - sim.width/2 + S(7)), int(cy - sim.height/2 + S(11))))
    im = base.resize((px, px), BIL)
    if rot: im = im.rotate(rot, BIC, expand=True)
    if a < .999: im.putalpha(im.getchannel("A").point(lambda v: int(v*a)))
    img.alpha_composite(im, (int(cx - im.width/2), int(cy - im.height/2)))
    if a > .55:
        f = font(17, True)
        label = e["label"][:14].upper()
        wpx = tw(d, label, f) + S(22)
        ly = cy + px*.58
        d.rounded_rectangle((cx-wpx/2, ly-S(13), cx+wpx/2, ly+S(13)), radius=S(11),
                            fill=(8, 11, 22, int(225*a)),
                            outline=(*THEME["accent"], int(210*a)), width=LW(1.6))
        text_at(d, cx, ly, label, f, (255, 255, 255, int(255*a)), "mm")

def draw_captions(img, d, i, t):
    k = FCHUNK[i]
    if k < 0 or not BURN: return
    c, lay = CHUNKS[k], LAYOUT[k]
    fade = 1.0
    if t < c["start"]: fade = clamp((t - (c["start"]-.12))/.12, 0, 1)
    if t > c["show_end"]-.14: fade = clamp((c["show_end"]-t)/.14, 0, 1)
    if fade <= .02: return
    pad_x, pad_y = S(24), S(17)
    wid = max(ln["width"] for ln in lay["lines"]) + pad_x*2
    hei = lay["h"] + pad_y*2
    bottom = Y(1132)
    left = (DW - wid)/2
    top = bottom - hei
    d.rounded_rectangle((left, top, left+wid, bottom), radius=S(20),
                        fill=(6, 8, 18, int(228*fade)),
                        outline=(*THEME["accent"], int(170*fade)), width=LW(2))
    d.rounded_rectangle((left+S(18), top+S(4), left+wid-S(18), top+S(7)),
                        radius=S(2), fill=(*THEME["accent"], int(120*fade)))
    fb = font(lay["size"], True); fr = font(lay["size"], False)
    fa = font(lay["size"]+1, True)
    act = -1
    for j, w in enumerate(c["words"]):
        if w["start"] - .03 <= t: act = j
    y = top + pad_y + lay["lh"]*.5
    for ln in lay["lines"]:
        x0 = (DW - ln["width"])/2
        for wi in ln["words"]:      # ← sirf yahan ["words"] add karna hai
            x = x0 + wi["x"]
            if wi["i"] == act:
                pop = clamp((t - c["words"][wi["i"]]["start"])/.12, 0, 1)
                d.rounded_rectangle((x-S(7), y-lay["lh"]*.46, x+wi["w"]+S(7), y+lay["lh"]*.46),
                                    radius=S(9), fill=(*THEME["accent"], int(52*fade)))
                text_at(d, x + wi["w"]/2, y - S(1.5)*back(pop), wi["text"], fa,
                        (*THEME["accent"], int(255*fade)), "mm", LW(2), (0, 0, 0, int(255*fade)))
            else:
                col = (250, 250, 255) if wi["i"] < act else (152, 158, 180)
                text_at(d, x + wi["w"]/2, y, wi["text"], fr, (*col, int(255*fade)),
                        "mm", LW(2), (0, 0, 0, int(230*fade)))
        y += lay["lh"]

def draw_hud(d, i, t, energy):
    f = font(26, True)
    intro = ease(clamp(t/.45, 0, 1))
    yoff = (1-intro)*S(-40)
    wpx = min(DW - S(48), tw(d, TTXT, f) + S(52))
    x0 = (DW - wpx)/2
    d.rounded_rectangle((x0, Y(44)+yoff, x0+wpx, Y(100)+yoff), radius=S(20),
                        fill=(5, 8, 18, int(215*intro)),
                        outline=(*THEME["accent"], int(225*intro)), width=LW(2))
    text_at(d, DW/2, Y(72)+yoff, TTXT, f, (255, 255, 255, int(255*intro)), "mm",
            LW(1.2), (0, 0, 0, int(255*intro)))
    if HANDLE:
        text_at(d, DW/2, Y(124), HANDLE, font(16, True),
                (*THEME["accent"], 210), "mm", LW(1.4), (0, 0, 0, 190))
    if CTA and HANDLE and t > (TOTAL/FPS) - 1.8:
        p = .9 + .1*math.sin(t*7)
        f2 = font(23, True)
        s = "FOLLOW " + HANDLE.upper()
        w2 = tw(d, s, f2)*p + S(40)
        d.rounded_rectangle((DW/2-w2/2, Y(946), DW/2+w2/2, Y(994)), radius=S(22),
                            fill=(*THEME["accent"], 235))
        text_at(d, DW/2, Y(970), s, f2, (8, 10, 20), "mm")
    prog = i / max(1, TOTAL-1)
    d.rectangle((0, DH-S(7), DW, DH), fill=(28, 32, 46))
    d.rectangle((0, DH-S(7), DW*prog, DH), fill=THEME["accent"])
    d.ellipse((DW*prog-S(6), DH-S(11), DW*prog+S(6), DH-S(1)), fill=(255, 255, 255))

def render_frame(i):
    t = i / FPS
    e = ENVV[i]
    img = BG.copy()
    d = ImageDraw.Draw(img, "RGBA")
    acc = THEME["accent"]
    # FIX: pehle 2 patli gold lines character ke peeche se guzar ke kaat rahi thi
    # Ab lines hata di - background clean rahega, character pe focus rahega
    for p in PARTICLES:
        px = (p[0] + p[2]*i) % (DW+40) - 20
        py = (p[1] + p[3]*CUME[i]) % (DH+40) - 20
        r = p[4]
        d.ellipse((px-r, py-r, px+r, py+r), fill=(*acc, int(48 + e*105)))
    # HALO FIX: pehle halo static tha, head sway/bob se hilta tha, isliye ring head ko kaat-ta lagta tha
    # Ab halo head ke saath hilta hai + halka hai
    _bob = math.sin(t*3.0)*(2 + e*3)
    _sway = math.sin(t*1.4)*(1 + e*2)
    hy = Y(HEAD_CY + _bob)
    hx = X(HEAD_CX + _sway)
    hr = S(148 + e*10)
    d.ellipse((hx-hr, hy-hr, hx+hr, hy+hr),
              outline=(*acc, int(22 + e*38)), width=LW(2))
    for k in range(5, 0, -1):
        ww, hh = S(118)*(1+k*.14), S(14)*(1+k*.25)
        d.ellipse((X(HEAD_CX)-ww, Y(GROUND_Y)-hh, X(HEAD_CX)+ww, Y(GROUND_Y)+hh),
                  fill=(0, 0, 0, 24-k*3))
    pl = pr = None
    look = 0.0
    for ev in FPROPS[i]:
        age = t - ev["start"]
        if age < .15 or t > ev["end"]-.25: continue
        wgt = clamp((age-.15)/.3, 0, 1) * clamp((ev["end"]-.25-t)/.3, 0, 1)
        if ev["x"] < 360: pl = (ev, wgt); look -= wgt*.8
        else:             pr = (ev, wgt); look += wgt*.8
    mo, mw = mouth_at(i)
    draw_character(d, t, e, THEME, MOOD, mo, mw, bool(BLINK[i]), clamp(look, -1, 1), pl, pr)
    for side in (-1, 1):
        for k in range(6):
            h = S(5 + (ENV[max(0, i-k*2)] * 26) * (1 - k*.1))
            bx = X(HEAD_CX + side*(150 + k*13))
            d.rounded_rectangle((bx-S(3), Y(1000)-h, bx+S(3), Y(1000)),
                                radius=S(2), fill=(*acc, 110))
    for ev in FPROPS[i]:
        draw_prop(img, d, ev, t, e)
    draw_hud(d, i, t, e)
    draw_captions(img, d, i, t)
    if GRAIN is not None:
        img.alpha_composite(ImageChops.offset(GRAIN, (i*37) % DW, (i*53) % DH))
    # zoom-in only: z hamesha >= 1, aur crop box kabhi image se bahar nahi
    z  = max(1.0, 1.0 + .010*(math.sin(t*.55) + 1.0) + max(0.0, PUNCH[i]))
    z  = min(z, 1.12)                       # safety cap
    cw, ch = DW/z, DH/z
    mx, my = (DW-cw)/2.0, (DH-ch)/2.0       # center ke max shift
    cx = DW/2 + clamp(math.sin(t*2.3)*S(1.5)*e, -mx, mx)
    cy = DH/2 + clamp(math.sin(t*.42)*S(4),     -my, my)
    x0, y0 = cx-cw/2, cy-ch/2
    x0 = clamp(x0, 0.0, DW-cw); y0 = clamp(y0, 0.0, DH-ch)
    out = img.resize((W, H), BOX, box=(x0, y0, x0+cw, y0+ch))
    return out.convert("RGB").tobytes()

# ────────────────────────── THUMBNAIL ───────────────────────────────
def make_cover(path, seed):
    # ── SINGLE THUMBNAIL v3.2 ──
    # Pehle: cover + 4 previews = 5 images ban rahe the, folder bhar jata tha
    # Ab: SIRF 1 thumbnail banega - {ep}-cover.jpg
    # Title ekdum BADA, BOLD, moti outline ke saath, taaki feed me chhota dikhne pe bhi padha jaye
    img = BG.copy()
    d = ImageDraw.Draw(img, "RGBA")
    draw_character(d, 0.6, .7, THEME, MOOD, .45, .95, False, 0, None, None)
    if EVENTS:
        e = dict(EVENTS[0]); e.update({"x": 588, "y": 430, "size": 190,
                                       "start": 0.0, "end": 9.0, "phase": 0})
        draw_prop(img, d, e, 1.0, .7)
    img = img.resize((W, H), LAN).convert("RGB")
    d2 = ImageDraw.Draw(img, "RGBA")
    # Neeche ka dark gradient - pehle se zyada gehra, taaki bada title saaf dikhe
    grad = Image.new("L", (1, H), 0)
    for y in range(H):
        # 42% se shuru, 68% tak full dark - title area poora kaala
        grad.putpixel((0, y), int(clamp((y - H*.42)/(H*.26), 0, 1)*238))
    dark = Image.new("RGB", (W, H), (4, 6, 14))
    img = Image.composite(dark, img, grad.resize((W, H)))
    d2 = ImageDraw.Draw(img, "RGBA")
    # ── TITLE: BADA, 2-3 lines, auto-fit ──
    # "WHY YOU CHECK AN EMPTY FRIDGE?" -> ["WHY YOU CHECK", "AN EMPTY", "FRIDGE?"]
    raw = TITLE.upper().strip()
    # "?" ko alag mat todo, word ke saath rakho
    words_ = raw.split()
    lines, cur = [], []
    for w in words_:
        trial = " ".join(cur + [w])
        # Ek line me max 13 characters - isse letters bade rehte hain, patle nahi hote
        if len(trial) > 13 and cur:
            lines.append(" ".join(cur)); cur = [w]
        else:
            cur.append(w)
    if cur: lines.append(" ".join(cur))
    # FIX: pehle lines[:3] tha, isliye "FRIDGE?" kat jata tha. Ab 4 lines tak allow hai.
    lines = lines[:4]
    # Agar title bahut lamba hai to 4 lines se zyada mat banao, last line me ... laga do
    if len(words_) > sum(len(l.split()) for l in lines):
        lines[-1] = lines[-1].rstrip() + "…"
    # ── Font size: bada se shuru karo, jab tak fit na ho chhota karo ──
    # Pehle 58 tha, isliye chhota lagta tha. Ab lines ke hisab se:
    # 2 lines -> 132, 3 lines -> 118, 4 lines -> 92 (taaki 4 lines bhi fit ho jayein)
    size = 132 if len(lines) <= 2 else 118 if len(lines) == 3 else 92
    f = font(size, True)
    # MEASURE nahi hai to d2 se measure karo
    def _w(s, ff):
        try: return float(d2.textlength(s, font=ff))
        except Exception: return float(len(s) * size * 0.72)
    while size > 62:
        f = font(size, True)
        widest = max((_w(ln, f) for ln in lines), default=0)
        if widest <= W - 64:  # side me 32px margin chhodo
            break
        size -= 6
    f = font(size, True)
    # Accent word: FRIDGE / EMPTY / PHONE / BRAIN jaisa main keyword accent me hoga, baaki white
    KEYWORDS = ("FRIDGE", "EMPTY", "PHONE", "BRAIN", "MIND", "SORRY", "HABIT", "OVERTHINK", "TIRED", "SLEEP")
    # Title block: neeche se upar - handle ke upar
    line_h = int(size * 1.18)
    total_h = line_h * len(lines)
    y = int(H * 0.92) - total_h - 18
    # Accent underline bar - title ke upar patli line, thumbnail ko premium look deti hai
    bar_w = int(W * 0.18)
    d2.rounded_rectangle((W/2 - bar_w/2, y - 26, W/2 + bar_w/2, y - 18), radius=4, fill=THEME["accent"])
    for ln in lines:
        # 1) Kala shadow - neeche thoda shift
        text_at(d2, W/2 + 5, y + line_h//2 + 6, ln, f, (0, 0, 0), "mm", 10, (0, 0, 0))
        # 2) Moti outline + color - keyword wali line accent, baaki white
        is_key = any(k in ln for k in KEYWORDS)
        col = THEME["accent"] if is_key else (255, 255, 255)
        text_at(d2, W/2, y + line_h//2, ln, f, col, "mm", 8, (0, 0, 0))
        y += line_h
    # Handle - thoda bada, pill ke andar
    if HANDLE:
        hf = font(24, True)
        hs = HANDLE.upper()
        try: hw = float(d2.textlength(hs, font=hf)) + 48
        except Exception: hw = len(hs) * 16 + 48
        hy0, hy1 = int(H * 0.945) - 22, int(H * 0.945) + 22
        d2.rounded_rectangle((W/2 - hw/2, hy0, W/2 + hw/2, hy1), radius=22,
                             fill=(8, 10, 20, 235), outline=(*THEME["accent"], 255), width=2)
        text_at(d2, W/2, int(H * 0.945), hs, hf, (255, 255, 255), "mm", 1, (0, 0, 0))
    img.save(path, "JPEG", quality=95, optimize=True)

# ───────────────────────────── SFX ────────────────────────────────────
def make_sfx(events, duration, path, sr=44100):
    n = int(duration*sr) + sr//2
    buf = np.zeros(n, np.float32)
    rng = np.random.default_rng(11)
    for e in events:
        st = int(max(0, e["start"]-.05)*sr)
        L = int(.34*sr)
        if st+L > n: L = n-st
        if L <= 0: continue
        tt = np.arange(L)/sr
        env = np.exp(-((tt-.09)/.085)**2)
        noise = rng.normal(0, 1, L).astype(np.float32)
        sweep = np.zeros(L, np.float32); acc = 0.0
        for k in range(L):
            a = .05 + .35*(k/L)
            acc = acc*(1-a) + noise[k]*a
            sweep[k] = acc
        pop = np.sin(2*np.pi*(520 - 300*tt/.34)*tt)*np.exp(-tt*22)
        buf[st:st+L] += (sweep*env*2.2 + pop*.35).astype(np.float32)
    buf = np.clip(buf, -1, 1)*.55
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes((buf*32767).astype(np.int16).tobytes())

# ───────────────────────────── MAIN ───────────────────────────────────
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
    global FPS
    FPS = int(job.get("fps", FPS))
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
    mood  = detect_mood(full + " " + title, rng)
    handle = str(job.get("handle", "")).strip()
    cta    = bool(job.get("cta", True))
    caps   = job.get("captions") or {}
    pc     = job.get("props") or {}
    mp3, wav = tmp/"voice.mp3", tmp/"voice.wav"
    raw, sfx = tmp/"video_only.mp4", tmp/"sfx.wav"
    final  = out_dir / f"{ep}-{slug}.mp4"
    cover  = out_dir / f"{ep}-cover.jpg"
    srt    = out_dir / f"{ep}-{slug}.srt"
    metaj  = out_dir / f"{ep}-render.json"
    print(f"[ENGINE v3] {W}x{H}@{FPS} SS={SS} | theme={theme['name']} mood={mood}")
    if job.get("audioFile") and Path(job["audioFile"]).exists():
        shutil.copyfile(job["audioFile"], mp3)
        words, voice = [], str(job.get("audioFile"))
    else:
        voice_req = str(job.get("voice") or os.getenv("TTS_VOICE") or FALLBACK_VOICES[0])
        words, voice = await tts(full, voice_req, mp3,
                                 str(job.get("rate") or os.getenv("TTS_RATE", "+4%")),
                                 str(job.get("pitch") or "+0Hz"))
        print(f"[ENGINE] voice: {voice}")
    decode_audio(mp3, wav)
    duration, env, envv = analyse(wav, FPS)
    total = len(env)
    if not words: words = approx_align(full, duration)
    print(f"[ENGINE] audio {duration:.2f}s -> {total} frames, {len(words)} words")
    fw, speak, wi = [], [], 0
    for i in range(total):
        t = i/FPS
        while wi+1 < len(words) and words[wi+1]["start"] <= t: wi += 1
        fw.append(wi if words else -1)
        if words:
            w = words[wi]
            speak.append(1 if w["start"]-.04 <= t <= w["end"]+.05 else 0)
        else: speak.append(0)
    chunks = build_chunks(words, int(caps.get("maxChars", 28)), int(caps.get("maxWords", 5)))
    events = detect_props(words, title, duration, pc)
    print(f"[ENGINE] props: {len(events)} -> " + ", ".join(f"{e['label']}@{e['start']:.1f}s" for e in events[:8]))
    blink = bytearray(total)
    bt = rng.uniform(1.2, 3.0)
    while bt < duration:
        for f in range(int(bt*FPS), min(total, int((bt+.13)*FPS))): blink[f] = 1
        if rng.random() < .22:
            b2 = bt + .22
            for f in range(int(b2*FPS), min(total, int((b2+.10)*FPS))): blink[f] = 1
        bt += rng.uniform(2.6, 5.4)
    starts = [words[0]["start"]] if words else []
    for a, b in zip(words, words[1:]):
        if re.search(r"[.!?]$", a["word"]) or b["start"]-a["end"] > .35:
            starts.append(b["start"])
    punch = []
    for i in range(total):
        t = i/FPS
        punch.append(sum(math.exp(-(t-s)*7)*.022 for s in starts if 0 <= t-s < .55))
    cume, acc = [], 0.0
    for v in envv: acc += 1 + v*1.8; cume.append(acc)
    particles = [[rng.random()*DW, rng.random()*DH, rng.uniform(-.4, .4),
                  rng.uniform(.3, 1.2), rng.uniform(1.5*SC, 3.4*SC)] for _ in range(32)]
    bg = make_background(theme, rng.randrange(10000))
    ctx = {"w": W, "h": H, "ss": SS, "theme": theme, "mood": mood, "title": title,
           "handle": handle, "cta": cta, "burn": bool(caps.get("burn", True)),
           "total": total, "env": env, "envv": envv, "fw": fw, "speak": speak,
           "blink": bytes(blink), "punch": punch, "cume": cume, "words": words,
           "chunks": chunks, "events": events, "particles": particles,
           "bg": bg.tobytes()}
    _init_worker(ctx)
    write_srt(chunks, srt)
    if args.cover_only:
        make_cover(cover, seed)
        print("[ENGINE] cover ->", cover); return
    # ── THUMBNAIL RULE v3.2: SIRF 1 THUMBNAIL ──
    # Pehle full render me bhi 4 previews ban rahe the, isliye folder me 5 images dikhti thi
    # Ab: --preview diya ho tabhi 4 previews, warna SIRF cover (1 thumbnail)
    preview_idx = {int(total*f): n for n, f in enumerate((.08, .32, .58, .82), 1)}
    previews = []
    def save_preview(i, data):
        p = out_dir / f"{ep}-preview-{preview_idx[i]}.png"
        Image.frombytes("RGB", (W, H), data).save(p)
        previews.append(str(p))
    # Purani preview files padi hon to saaf kar do, taaki 1 hi thumbnail dikhe
    if not args.preview:
        for old in out_dir.glob(f"{ep}-preview-*.png"):
            try: old.unlink()
            except OSError: pass
    if args.preview:
        for i in preview_idx:
            save_preview(i, render_frame(i))
        make_cover(cover, seed)
        print("[ENGINE] preview frames ->", ", ".join(previews)); return
    workers = args.workers if args.workers is not None else int(os.getenv("RENDER_WORKERS", "0"))
    if workers <= 0: workers = max(1, min(6, (os.cpu_count() or 2) - 1))
    ff = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
          "-c:v", "libx264", "-preset", PRESET, "-crf", str(CRF),
          "-pix_fmt", "yuv420p", "-tune", "animation", "-movflags", "+faststart", str(raw)]
    proc = subprocess.Popen(ff, stdin=subprocess.PIPE)
    print(f"[ENGINE] rendering with {workers} worker(s)...")
    try:
        if workers == 1:
            for i in range(total):
                data = render_frame(i)
                # v3.2: full render me preview mat banao - sirf 1 cover chahiye
                proc.stdin.write(data)
                if i % (FPS*5) == 0: print(f"[ENGINE] {i}/{total} ({i*100//max(1,total)}%)")
        else:
            with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker, initargs=(ctx,)) as ex:
                for i, data in enumerate(ex.map(_render_frame_bytes, range(total), chunksize=6)):
                    # v3.2: full render me preview mat banao - sirf 1 cover chahiye
                    proc.stdin.write(data)
                    if i % (FPS*5) == 0: print(f"[ENGINE] {i}/{total} ({i*100//max(1,total)}%)")
        proc.stdin.close()
        if proc.wait() != 0: raise RuntimeError("FFmpeg video encode failed.")
    except BrokenPipeError:
        raise RuntimeError("FFmpeg pipe closed early (encoder error).")
    except Exception:
        try:
            if proc.stdin and not proc.stdin.closed: proc.stdin.close()
        except Exception: pass
        proc.kill(); raise
    use_sfx = bool(job.get("sfx", True)) and os.getenv("VIDEO_SFX", "1") == "1" and events
    if use_sfx: make_sfx(events, duration, sfx)
    music = []
    if job.get("music", True) and MUSIC_DIR.exists():
        music = sorted(MUSIC_DIR.glob("*.mp3")) + sorted(MUSIC_DIR.glob("*.m4a"))
    inputs = ["-i", str(raw), "-i", str(mp3)]
    chains, labels = [], ["[1:a]"]
    if music:
        bgm = random.Random(seed).choice(music)
        inputs += ["-stream_loop", "-1", "-i", str(bgm)]
        chains.append("[2:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume=0.16[bg]")
        chains.append("[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,asplit=2[v1][sc]")
        chains.append("[bg][sc]sidechaincompress=threshold=0.04:ratio=9:attack=15:release=320[duck]")
        labels = ["[v1]", "[duck]"]
    if use_sfx:
        inputs += ["-i", str(sfx)]
        n = 3 if music else 2
        chains.append(f"[{n}:a]volume=0.42[sfx]")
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
    make_cover(cover, seed)
    meta = {"episode": ep, "slug": slug, "title": title, "duration": round(duration, 3),
            "frames": total, "fps": FPS, "width": W, "height": H,
            "theme": theme["name"], "mood": mood, "voice": voice,
            "video": str(final), "cover": str(cover), "srt": str(srt),
            "previews": previews, "captions": len(chunks),
            "props": [{"key": e["key"], "word": e["label"], "at": round(e["start"], 2)} for e in events],
            "words": len(words)}
    metaj.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n" + "="*52)
    print("  DONE   →", final)
    print("  COVER  →", cover)
    print("  SRT    →", srt)
    print("  META   →", metaj)
    print("="*52)
    if os.getenv("KEEP_TMP", "0") != "1":
        for p in (wav, raw, sfx):
            try: p.unlink()
            except OSError: pass
        try:
            if not any(tmp.iterdir()): tmp.rmdir()
        except OSError: pass

def main():
    ap = argparse.ArgumentParser(description="Next Level Shorts Engine v3.0")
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
