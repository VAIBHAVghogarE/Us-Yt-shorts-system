#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║  THE MAYBE LOOP — VIDEO ENGINE v7 "MOTION"                           ║
║  Script-synced animated Shorts engine (GitHub Actions ready).        ║
║                                                                      ║
║  Scene = narration LINE (word-timed via TTS alignment)               ║
║   → icon pops when its keyword is SPOKEN                             ║
║   → big keyword typography + animated stat counters                  ║
║   → layouts: hook / hero / stat / vs / process / payoff              ║
║   → whip-slide & zoom-swap transitions between lines                 ║
║   → parallax background, live particles, light sweeps, grain         ║
║   → karaoke captions + progress HUD + follow CTA                     ║
║                                                                      ║
║  CI: RENDER_WORKERS=2, VIDEO_QUALITY=low → 540x960@24                ║
║  All frame math is STATELESS → ProcessPoolExecutor-safe.             ║
╚══════════════════════════════════════════════════════════════════════╝
"""
from __future__ import annotations
import argparse
import asyncio
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image, ImageDraw

try:
    import edge_tts
except Exception:
    edge_tts = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
import visuals as V
from visuals import img_dn

# ─────────────────────────── CONFIG ───────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent
ASSETS = PROJECT_ROOT / "assets"
MUSIC_DIR = ASSETS / "music"

if os.getenv("VIDEO_QUALITY", "high").lower() == "low":
    W = int(os.getenv("VIDEO_WIDTH", "540"))
    H = int(os.getenv("VIDEO_HEIGHT", "960"))
    FPS = int(os.getenv("VIDEO_FPS", "24"))
else:
    W = int(os.getenv("VIDEO_WIDTH", "1080"))
    H = int(os.getenv("VIDEO_HEIGHT", "1920"))
    FPS = int(os.getenv("VIDEO_FPS", "30"))

SS_REQUESTED = int(os.getenv("VIDEO_SS", os.getenv("SUPERSAMPLE", "1")))
SS = SS_REQUESTED if os.getenv("VIDEO_FORCE_SS", "0") == "1" else 1

PRESET = os.getenv("VIDEO_PRESET", "veryfast")
CRF = os.getenv("VIDEO_CRF", "20")
GRAIN_ON = os.getenv("VIDEO_GRAIN", "1") == "1"
TRANS = 0.34          # scene transition seconds
TRANS_STYLES = ["whip", "zoom", "rise"]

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
            fast.append(float(p)); slow.append(float(V.clamp(q * 1.25, 0, 1)))
        return dur, fast, slow

# ─────────────────────────── SFX / MUSIC ───────────────────────────
def generate_soft_transition_sfx(events, duration, path, sr=44100):
    n = int(duration * sr) + sr // 2
    buf = np.zeros(n, np.float32)
    rng = np.random.default_rng(42)
    for e in events:
        st = int(max(0, e["start"] - 0.02) * sr)
        L = int(0.4 * sr)
        if st + L > n: L = n - st
        if L <= 0: continue
        tt = np.arange(L) / sr
        env = np.exp(-((tt - 0.15) / 0.12) ** 2)
        noise = rng.normal(0, 1, L).astype(np.float32)
        hp = np.zeros(L, np.float32)
        hp[0] = noise[0]
        for i in range(1, L):
            hp[i] = 0.95 * (hp[i-1] + noise[i] - noise[i-1])
        sweep = 2000 - 1500 * (tt / 0.4)
        phase = np.cumsum(2 * np.pi * sweep / sr)
        sig = (hp * 0.7 + np.sin(phase) * 0.3) * env * 0.1
        buf[st:st+L] += sig
    amb = int(min(duration, 10.0) * sr)
    tt = np.arange(amb) / sr
    buf[:amb] += np.sin(2 * np.pi * 55 * tt) * 0.02 * np.exp(-tt * 0.05)
    buf = np.clip(buf, -1, 1)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes((buf * 32767).astype(np.int16).tobytes())

def generate_smooth_music_wav(duration, path, seed, sr=44100):
    n = int(duration * sr)
    buf = np.zeros(n, np.float32)
    chords = [[110.0, 164.81, 220.0], [98.0, 146.83, 196.0],
              [87.31, 130.81, 174.61], [110.0, 164.81, 220.0]]
    cd = duration / len(chords)
    for ci, chord in enumerate(chords):
        s0, e0 = int(ci * cd * sr), min(n, int((ci + 1) * cd * sr))
        L = e0 - s0
        if L <= 0: continue
        tt = np.arange(L) / sr
        env = np.exp(-tt * 0.3) * (1 - tt / (L / sr)) ** 0.3
        sig = np.zeros(L, np.float32)
        for f0 in chord:
            sig += np.sin(2 * np.pi * f0 * tt) * 0.15
            sig += np.sin(2 * np.pi * f0 * 2 * tt) * 0.05
        sig += np.sin(2 * np.pi * (chord[0] / 2) * tt) * 0.08
        buf[s0:e0] += sig * env
    for kt in np.arange(0, duration, 2.0):
        idx = int(kt * sr)
        if idx + int(0.3 * sr) < n:
            ktt = np.arange(int(0.3 * sr)) / sr
            kick = np.sin(2 * np.pi * (80 - 40 * ktt / 0.3) * ktt) * np.exp(-ktt * 20)
            buf[idx:idx+len(kick)] += kick * 0.08
    buf = np.clip(buf, -1, 1) * 0.06
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes((buf * 32767).astype(np.int16).tobytes())

# ─────────────────────────── WORKER STATE ───────────────────────────
CTX = None
SCENES = []
WORDS = []
CHUNKS = []
CHUNK_LAYOUTS = []
ENVS = []
BG = None
THEME = None
TTXT = ""
SPR_CACHE: dict = {}

def _sprite(path):
    if path in SPR_CACHE: return SPR_CACHE[path]
    try:
        img = Image.open(path).convert("RGBA")
    except Exception:
        return None
    if len(SPR_CACHE) > 48: SPR_CACHE.clear()
    SPR_CACHE[path] = img
    return img

def _fit_sprite(spr, max_h_design):
    """Scale sprite so its height ≈ max_h_design px in design space."""
    if spr is None: return None, 1.0
    target_px = max(24, int(max_h_design * V.SC))
    scale = target_px / max(1, spr.height)
    return spr, scale

def _init_worker(ctx):
    global CTX, SCENES, WORDS, CHUNKS, CHUNK_LAYOUTS, ENVS, BG, THEME, TTXT, SPR_CACHE
    CTX = ctx
    V.set_size(ctx["w"], ctx["h"], ctx["ss"])
    THEME = ctx["theme"]
    SCENES = ctx["scenes"]
    WORDS = ctx["words"]
    CHUNKS = ctx["chunks"]
    CHUNK_LAYOUTS = [V.layout_caption(c) for c in CHUNKS]
    ENVS = ctx["envv"]
    BG = V.Background(THEME, ctx["seed"])
    SPR_CACHE = {}
    # pre-trim HUD title
    f = V.font(34, "xbold")
    s = ctx["title"].upper().strip()
    while V.tw(s, f) > 1000 * V.SC and len(s) > 8:
        s = s[:-2]
    TTXT = s if s == ctx["title"].upper().strip() else s.rstrip() + "…"

def _energy_at(t):
    idx = min(len(ENVS) - 1, max(0, int(t * CTX["fps"])))
    return ENVS[idx] if ENVS else 0.5

# ─────────────────────────── SCENE ELEMENTS (stateless per frame) ───────────────────────────
def _drift(sidx, t_local):
    return (math.sin(t_local * 0.5 + sidx) * 0.6 + math.sin(sidx * 1.7) * 0.4,
            math.cos(t_local * 0.4 + sidx * 2.0) * 0.5)

def _icon_place(sc):
    st = sc["type"]
    if st == "stat":   return (540, 560)
    if st == "vs":     return (300, 720)
    if st == "process": return (330, 750)
    if st == "payoff": return (540, 640)
    return (540, 700)  # hero / hook

def _draw_big_keyword(img, sc, t_local, t_global, accent):
    kw = sc.get("keyword")
    if not kw: return
    at = sc.get("kw_at", 0.3)
    dx, dy, sm, rot, al = V.entrance(t_local, at, 0.5, "rise")
    if al <= 3: return
    lo_x, lo_y = V.loop_off(t_global, "float", V.S(5), 1.1, sc["idx"])
    pulse = V.word_pulse(WORDS, sc.get("kw_wsi"), t_global, 0.10, 0.28)
    size = V.fit_size(kw, "black", 920, 148, 44)
    f = V.font(size, "black")
    y = V.Y(1150 if sc["type"] in ("hero", "hook", "payoff") else 1010) + dy + lo_y
    x = V.DW / 2 + dx
    d = img_dn(img)
    V.draw_text(d, x + V.LW(4), y + V.LW(5), kw, f, (0, 0, 0, int(190 * al / 255)), "mm")
    V.draw_text(d, x, y, kw, f, (*V.shade3(accent, 1.18), al), "mm", V.LW(7), (12, 16, 34, int(255 * al / 255)))

def img_dn(img):
    return ImageDraw.Draw(img, "RGBA")

def _draw_count_up(img, sc, t_local, t_global, accent):
    num = sc.get("number")
    if not num: return
    at = sc.get("kw_at", 0.3) + 0.05
    p = V.clamp((t_local - at) / 0.9, 0, 1)
    if p <= 0: return
    e = V.ease_out_expo(p)
    m = re.match(r"^([^\d]*)([\d][\d,]*(?:\.\d+)?)(.*)$", num.strip())
    if m:
        pre, val, post = m.group(1), m.group(2).replace(",", ""), m.group(3)
        try:
            fval = float(val)
            ival = fval * e
            shown = f"{int(ival)}" if "." not in val else f"{ival:.1f}"
            shown = pre + shown + post
        except Exception:
            shown = num
    else:
        shown = num
    pop = V.ease_out_back(min(1, p * 1.6))
    size = min(210, 1000 / max(4, len(shown)) * 2.6)
    f = V.font(size, "black")
    d = img_dn(img)
    y = V.Y(980)
    col = (*V.shade3(accent, 1.25), 255)
    V.draw_text(d, V.DW / 2 + V.LW(5), y + V.LW(6), shown, f, (0, 0, 0, 210), "mm", V.LW(12), (0, 0, 0, 0))
    V.draw_text(d, V.DW / 2, y, shown, f, col, "mm", V.LW(8), (12, 16, 34, 255))
    # underline sweep
    wtext = V.tw(shown, f)
    uw = wtext * pop
    uy = y + V.S(120)
    d.rounded_rectangle((V.DW/2 - uw/2, uy, V.DW/2 + uw/2, uy + V.LW(10)), radius=V.LW(5), fill=(*accent, 220))

def _draw_badge(img, text, cx, cy, accent, t_local, at, side, alpha_mul=1.0):
    dx, dy, sm, rot, al = V.entrance(t_local, at, 0.5, "slide_l" if side < 0 else "slide_r")
    al = int(al * alpha_mul)
    if al <= 3: return
    d = img_dn(img)
    f = V.font(40, "black")
    pad_x, pad_y = V.S(30), V.S(14)
    w = V.tw(text, f) + pad_x * 2
    h = V.S(64)
    d.rounded_rectangle((cx + dx - w/2, cy + dy - h/2, cx + dx + w/2, cy + dy + h/2),
                        radius=V.S(32), fill=(6, 8, 18, int(230 * al / 255)),
                        outline=(*accent, al), width=V.LW(3))
    V.draw_text(d, cx + dx, cy + dy, text, f, (*V.shade3(accent, 1.2), al), "mm")

def _draw_arrow(img, x, y, accent, t_local, at):
    dx, dy, sm, rot, al = V.entrance(t_local, at, 0.5, "pop")
    if al <= 3: return
    d = img_dn(img)
    s = V.S(56) * sm
    pts = [(x + dx - s*0.5, y + dy - s*0.42), (x + dx + s*0.15, y + dy - s*0.42),
           (x + dx + s*0.15, y + dy - s*0.75), (x + dx + s*0.7, y + dy),
           (x + dx + s*0.15, y + dy + s*0.75), (x + dx + s*0.15, y + dy + s*0.42),
           (x + dx - s*0.5, y + dy + s*0.42)]
    d.polygon(pts, fill=(*accent, al))

def _draw_confetti(img, t_local, t_global, seed):
    if t_local < 0.1 or t_local > 1.6: return
    d = img_dn(img)
    rng = random.Random(seed * 77 + 5)
    life = 1.5
    for i in range(40):
        a0 = rng.uniform(-math.pi, 0.0) - math.pi / 2 + rng.uniform(-0.5, 0.5)
        sp = rng.uniform(500, 1150) * V.SC
        g = 1400 * V.SC
        t0 = 0.1 + rng.uniform(0, 0.12)
        dt = t_local - t0
        if dt < 0 or dt > life: continue
        x0 = V.DW / 2 + rng.uniform(-80, 80) * V.SC
        y0 = V.Y(880)
        x = x0 + math.cos(a0) * sp * dt
        y = y0 + math.sin(a0) * sp * dt + 0.5 * g * dt * dt
        sz = V.S(rng.uniform(7, 15))
        ang = rng.uniform(0, 360) + dt * rng.uniform(-420, 420)
        col = rng.choice([(255, 90, 120), (255, 200, 80), (90, 220, 160), (110, 170, 255), (230, 120, 255)])
        al = int(255 * (1 - dt / life))
        rect = Image.new("RGBA", (int(sz*2), int(sz)), (0, 0, 0, 0))
        rd = ImageDraw.Draw(rect)
        rd.rounded_rectangle((0, 0, rect.width - 1, rect.height - 1), radius=max(1, sz // 3), fill=(*col, al))
        rect = rect.rotate(ang, resample=Image.Resampling.BILINEAR, expand=True)
        img.paste(rect, (int(x - rect.width/2), int(y - rect.height/2)), rect)

def render_scene_frame(sidx, t_local, t_global, energy):
    """One scene's visual (no captions/HUD). t_local since scene start."""
    sc = SCENES[sidx]
    accent = sc["accent"]
    img = Image.new("RGB", (V.DW, V.DH), (0, 0, 0))
    BG.draw(img, t_global, accent, energy, cam=_drift(sidx, t_local))
    d = img_dn(img)

    # icon
    spr = _sprite(sc.get("icon_path"))
    if spr is not None:
        ix, iy = _icon_place(sc)
        ent = sc.get("icon_ent", "pop")
        dx, dy, sm, rot, al = V.entrance(t_local, sc.get("icon_at", 0.12), 0.6, ent)
        lo_x, lo_y = V.loop_off(t_global, sc.get("icon_loop", "float"), V.S(9), 1.5, sc["idx"])
        pulse = V.word_pulse(WORDS, sc.get("icon_wsi"), t_global, 0.16, 0.30) if sc.get("icon_pulse", True) else 1.0
        _, base_scale = _fit_sprite(spr, sc.get("icon_size", 430))
        paste_s = base_scale * sm * pulse
        V.paste_sprite(img, spr, V.X(ix) + lo_x + dx, V.Y(iy) + lo_y + dy,
                       scale=paste_s, rot=rot, alpha=al, shadow=True)

    # secondary icon (vs / process)
    spr2 = _sprite(sc.get("icon2_path")) if sc.get("icon2_path") else None
    if spr2 is not None:
        st = sc["type"]
        ix2 = 780 if st == "vs" else 750
        iy2 = 720 if st == "vs" else 750
        at2 = sc.get("icon2_at", 0.55)
        dx, dy, sm, rot, al = V.entrance(t_local, at2, 0.6, "pop")
        lo_x, lo_y = V.loop_off(t_global + 2.0, "float", V.S(8), 1.7, sc["idx"] + 9)
        pulse = V.word_pulse(WORDS, sc.get("icon2_wsi"), t_global, 0.16, 0.30)
        _, bs = _fit_sprite(spr2, 330)
        V.paste_sprite(img, spr2, V.X(ix2) + lo_x + dx, V.Y(iy2) + lo_y + dy,
                       scale=bs * sm * pulse, rot=rot, alpha=al, shadow=True)

    # type-specific layers
    st = sc["type"]
    if st in ("hero", "hook", "payoff"):
        _draw_big_keyword(img, sc, t_local, t_global, accent)
    elif st == "stat":
        _draw_count_up(img, sc, t_local, t_global, accent)
        kw = sc.get("keyword")
        if kw:
            dx, dy, sm, rot, al = V.entrance(t_local, sc.get("kw_at", 0.3) + 0.35, 0.5, "rise")
            if al > 3:
                f = V.font(44, "bold")
                V.draw_text(d, V.DW / 2, V.Y(1180) + dy, kw.upper()[:22], f,
                            (*THEME["dim"], int(230 * al / 255)), "mm", V.LW(2), (0, 0, 0, 200))
    elif st == "vs":
        pair = sc.get("pair") or ("MYTH", "FACT")
        _draw_badge(img, pair[0], V.X(300), V.Y(470), THEME["accent2"], t_local, 0.15, -1)
        _draw_badge(img, pair[1], V.X(780), V.Y(470), accent, t_local, 0.5, 1)
    elif st == "process":
        _draw_arrow(img, V.X(540), V.Y(750), accent, t_local, max(0.4, (sc.get("icon2_at", 1.2) - 0.25)))
    if st == "payoff":
        _draw_confetti(img, t_local, t_global, sc["idx"])

    # hook zoom punch: whole-frame subtle zoom during first 0.6s
    if st == "hook" and t_local < 0.6:
        z = 1.10 - 0.10 * V.ease_out_cubic(t_local / 0.6)
        img = _zoom_frame(img, z)
    return img

def _zoom_frame(img, z):
    w, h = img.size
    nw, nh = int(w * z), int(h * z)
    big = img.resize((nw, nh), Image.Resampling.BILINEAR)
    x0, y0 = (nw - w) // 2, (nh - h) // 2
    return big.crop((x0, y0, x0 + w, y0 + h))

def _find_scene(t):
    for sc in SCENES:
        if sc["start"] <= t < sc["end"]:
            return sc["idx"], t - sc["start"]
    last = SCENES[-1]
    if t >= last["end"]:
        return last["idx"], last["end"] - last["start"]
    return 0, max(0.0, t)

def render_frame(i):
    t = i / CTX["fps"]
    sidx, t_local = _find_scene(t)
    energy = _energy_at(t)
    img = render_scene_frame(sidx, t_local, t, energy)

    # transition with previous scene
    if t_local < TRANS and sidx > 0:
        p = V.clamp(t_local / TRANS, 0, 1)
        e = V.ease_in_out(p)
        prev = SCENES[sidx - 1]
        prev_img = render_scene_frame(sidx - 1, prev["end"] - prev["start"], t, energy)
        style = TRANS_STYLES[(sidx - 1) % len(TRANS_STYLES)]
        if style == "whip":
            shift = int(V.DW * 0.22 * e)
            out = img.copy()
            prev_shift = prev_img.transform(prev_img.size, Image.AFFINE,
                                            (1, 0, -shift, 0, 1, 0), Image.Resampling.BILINEAR)
            a = int(255 * (1 - p))
            out.paste(prev_shift, (0, 0))
            # incoming slides in from right
            inc = img.transform(img.size, Image.AFFINE,
                                (1, 0, V.DW * 0.18 * (1 - e), 0, 1, 0), Image.Resampling.BILINEAR)
            mask = Image.new("L", img.size, int(255 * (0.35 + 0.65 * e)))
            out.paste(inc, (0, 0), mask)
            # motion streaks
            d = ImageDraw.Draw(out, "RGBA")
            for k in range(3):
                a2 = int(60 * (1 - p))
                if a2 <= 2: break
                off = int(V.DW * (0.05 + k * 0.05) * (1 - e))
                d.line((off, 0, off, V.DH), fill=(*prev["accent"], a2), width=V.LW(2))
            img = out
        elif style == "zoom":
            z_prev = 1.0 + 0.14 * e
            out = img.copy()
            pz = _zoom_frame(prev_img, z_prev)
            out.paste(pz, (0, 0))
            inc = _zoom_frame(img, 0.92 + 0.08 * e)
            mask = Image.new("L", img.size, int(255 * (0.25 + 0.75 * e)))
            out.paste(inc, (0, 0), mask)
            img = out
        else:  # rise
            out = img.copy()
            dy = int(V.DH * 0.12 * (1 - e))
            out.paste(prev_img, (0, -dy))
            inc = img.transform(img.size, Image.AFFINE,
                                (1, 0, 0, 0, 1, V.DH * 0.10 * (1 - e)), Image.Resampling.BILINEAR)
            mask = Image.new("L", img.size, int(255 * (0.3 + 0.7 * e)))
            out.paste(inc, (0, 0), mask)
            img = out

    # global overlays: captions, HUD, CTA
    d = ImageDraw.Draw(img, "RGBA")
    scene = SCENES[sidx]
    prog_in = V.ease_out_cubic(V.clamp(t_local / 0.25, 0, 1)) * \
              V.ease_out_cubic(V.clamp((scene["end"] - t) / 0.25, 0, 1))
    if CTX.get("burn", True):
        V.draw_captions(img, CHUNKS, CHUNK_LAYOUTS, t, scene["accent"], THEME, visible=prog_in)
    V.draw_hud(img, THEME, TTXT, CTX.get("handle", ""), t, i, CTX["total"], scene["accent"])
    V.draw_cta(img, THEME, CTX.get("handle", ""), t, CTX.get("duration", 60))
    return img.tobytes()

# ─────────────────────────── SCENE PLANNING ───────────────────────────
def plan_scenes(lines, words, duration, fps, rng):
    """One scene per line; long lines split at commas. Word-timed boundaries."""
    # expand lines: split >16-word lines at commas
    expanded = []
    for ln in lines:
        if len(ln.split()) > 16:
            parts = [p.strip() for p in ln.split(",") if p.strip()]
            if len(parts) > 1:
                expanded.extend(parts)
            else:
                expanded.append(ln)
        else:
            expanded.append(ln)
    lines = expanded

    n = len(lines)
    toks_per = [len(re.findall(r"[A-Za-z0-9']+", ln)) for ln in lines]
    total_toks = sum(toks_per) or n

    # assign words to lines sequentially by token counts
    scene_words = [[] for _ in range(n)]
    wi = 0
    for li in range(n):
        need = toks_per[li]
        taken = 0
        while wi < len(words) and (taken < need or (need == 0 and taken == 0)):
            scene_words[li].append(words[wi]); wi += 1; taken += 1
            if need == 0: break
    # leftover words → last non-empty line
    if wi < len(words):
        for li in range(n - 1, -1, -1):
            scene_words[li].extend(words[wi:]); break

    scenes = []
    for li, txt in enumerate(lines):
        ws = scene_words[li]
        if ws:
            st = ws[0]["start"]
            en = ws[-1]["end"]
        else:
            st = li * duration / n
            en = (li + 1) * duration / n
        scenes.append({"text": txt, "w0": ws[0] if ws else None, "ws": ws,
                       "type": V.classify_scene(txt, li, n)})
    # boundaries: scene ends when next scene's first word starts
    for i in range(len(scenes)):
        sc = scenes[i]
        nxt = scenes[i + 1] if i + 1 < len(scenes) else None
        sc_start = sc["w0"]["start"] if sc["w0"] else (nxt["w0"]["start"] - 3.0 if nxt and nxt["w0"] else i * duration / n)
        if nxt and nxt["w0"]:
            sc_end = nxt["w0"]["start"] - 0.05
        else:
            sc_end = duration
        sc_end = max(sc_end, sc_start + 1.0)
        if i == 0: sc_start = 0.0
        sc["start"], sc["end"] = max(0.0, sc_start), min(duration, sc_end)
    # clamp overlaps
    for i in range(len(scenes) - 1):
        if scenes[i]["end"] > scenes[i + 1]["start"]:
            mid = (scenes[i]["end"] + scenes[i + 1]["start"]) / 2
            scenes[i]["end"] = mid
            scenes[i + 1]["start"] = mid

    # build visuals plan (network fetch happens here in main proc)
    for i, sc in enumerate(scenes):
        sc["idx"] = i
        concept, number, pair = V.extract_visuals(sc["text"])
        sc["concept"] = concept
        sc["number"] = number
        sc["pair"] = pair
        sc["keyword"] = V.plan_keyword_text(sc, sc["ws"])
        # sync word index for icon pop
        icon_wsi = None
        if concept and sc["ws"]:
            key = concept.split()[0][:5].lower()
            for w in sc["ws"]:
                if key in w["word"].lower():
                    icon_wsi = w["i"] if "i" in w else None
                    break
            if icon_wsi is None:
                icon_wsi = sc["ws"][0].get("i")
        sc["icon_wsi"] = icon_wsi
        sc["icon_at"] = 0.12 if i == 0 else 0.15
        sc["icon_ent"] = rng.choice(["pop", "drop", "spin"]) if i > 0 else "pop"
        sc["icon_loop"] = rng.choice(["float", "bobble", "sway"])
        sc["icon_size"] = 430
        sc["accent"] = V.scene_accent(THEME_G, i)
        # keyword text timing
        kw_at = 0.35
        kw_wsi = None
        if sc["keyword"] and sc["ws"]:
            kk = sc["keyword"].split()[0].strip(".,!?$%").lower()[:5]
            for w in sc["ws"]:
                if kk and kk in w["word"].lower():
                    kw_wsi = w.get("i"); kw_at = max(0.05, w["start"] - sc["start"]); break
        sc["kw_at"], sc["kw_wsi"] = kw_at, kw_wsi
        # second concept for vs/process
        sc["concept2"] = None
        sc["icon2_at"] = 1.2
        sc["icon2_wsi"] = None
        if sc["type"] in ("vs", "process"):
            tl = sc["text"].lower()
            second = None
            for kw in V.CONCEPTS:
                if kw == concept: continue
                if re.search(rf"\b{re.escape(kw)}\b", tl):
                    if second is None or len(kw) > len(second): second = kw
            sc["concept2"] = second
            if second and sc["ws"]:
                k2 = second.split()[0][:5].lower()
                for w in sc["ws"]:
                    if k2 in w["word"].lower():
                        sc["icon2_wsi"] = w.get("i")
                        sc["icon2_at"] = max(0.4, w["start"] - sc["start"] - 0.15)
                        break
    return scenes

THEME_G = None  # set in run() before plan_scenes

def fetch_scene_icons(scenes, tmp, theme):
    """Download/generate icon sprites (main process; network) and save to tmp."""
    for sc in scenes:
        accent = sc["accent"]
        spr = V.get_icon_sprite(sc.get("concept"), int(430 * (W / 1080) * 1.0) or 430, sc["idx"], accent)
        # NOTE: sprite pixel size relative to render size; V.get_icon_sprite expects px
        p1 = tmp / f"icon_{sc['idx']:02d}.png"
        if spr is not None:
            spr.save(p1, "PNG", optimize=True)
            sc["icon_path"] = str(p1)
        if sc.get("concept2"):
            spr2 = V.get_icon_sprite(sc["concept2"], 330, sc["idx"] + 31, theme["accent2"])
            p2 = tmp / f"icon2_{sc['idx']:02d}.png"
            if spr2 is not None:
                spr2.save(p2, "PNG", optimize=True)
                sc["icon2_path"] = str(p2)
        # preview-size friendly: also produce scaled version at render scale
        # (workers scale at paste time, so one size is enough)

# ─────────────────────────── MAIN PIPELINE ───────────────────────────
def run(job, args):
    global THEME_G
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg not found in PATH.")

    V.set_size(job.get("width", W), job.get("height", H), SS)

    ep = slugify(job.get("episode", "e01"))
    slug = slugify(job.get("slug", "short"))
    title = str(job.get("title", "A New Short")).strip()
    handle = str(job.get("handle", "")).strip()
    cta = bool(job.get("cta", True))
    caps = job.get("captions") or {}
    lines = clean_lines(job.get("lines", []))
    full = " ".join(lines)
    if not full: raise ValueError("Job JSON needs non-empty 'lines'.")

    out_dir = Path(job.get("outDir", "out"))
    if not out_dir.is_absolute(): out_dir = PROJECT_ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / f"_tmp_{ep}"; tmp.mkdir(parents=True, exist_ok=True)

    seed = f"{ep}-{slug}-{title}"
    rng = random.Random(seed)
    THEME_G = theme = V.pick_theme(job, rng)

    final = out_dir / f"{ep}-{slug}.mp4"
    cover = out_dir / f"{ep}-cover.jpg"
    srt = out_dir / f"{ep}-{slug}.srt"
    metaj = out_dir / f"{ep}-render.json"

    print(f"[ENGINE v7] {V.W}x{V.H}@{job.get('fps', FPS)} | theme={theme and ''}{list(V.THEMES.keys())[list(V.THEMES.values()).index(theme)]} | icons={'online' if V.ICONIFY_ON else 'offline'}")

    # ─── TTS ───
    mp3, wav = tmp / "voice.mp3", tmp / "voice.wav"
    if job.get("audioFile") and Path(job["audioFile"]).exists():
        shutil.copyfile(job["audioFile"], mp3)
        words, voice = [], str(job["audioFile"])
    else:
        voice_req = str(job.get("voice") or os.getenv("TTS_VOICE") or FALLBACK_VOICES[0])
        rate = str(job.get("rate") or os.getenv("TTS_RATE", "+4%"))
        pitch = str(job.get("pitch") or "+0Hz")
        words, voice = await_tts(full, voice_req, mp3, rate, pitch)
        print(f"[ENGINE] voice: {voice}")

    decode_audio(mp3, wav)
    fps = int(job.get("fps", FPS))
    duration, env, envv = analyse(wav, fps)
    total = len(env)
    if not words: words = approx_align(full, duration)
    for i, w in enumerate(words): w["i"] = i
    for w in words: w["word"] = V.ensure_word_spacing(w["word"])

    if duration > 65:
        print(f"[ENGINE] WARNING: duration {duration:.1f}s > 65s, truncating")
        duration = 65
        total = int(duration * fps)
        env, envv = env[:total], envv[:total]
        words = [w for w in words if w["start"] < duration]

    print(f"[ENGINE] audio {duration:.2f}s -> {total} frames, {len(words)} words")

    # ─── Scene planning (script-synced) ───
    scenes = plan_scenes(lines, words, duration, fps, rng)
    fetch_scene_icons(scenes, tmp, theme)
    for sc in scenes:
        print(f"[SCENE {sc['idx']:02d}] {sc['type']:7s} {sc['start']:5.1f}-{sc['end']:5.1f}s "
              f"icon={sc.get('concept')} kw={sc.get('keyword')} :: {sc['text'][:48]}")

    # ─── Captions ───
    chunks = V.build_caption_chunks(words, int(caps.get("maxChars", 26)), int(caps.get("maxWords", 4)))

    # ─── SRT ───
    def srt_ts(tt):
        ms = int(round(tt * 1000))
        h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    with open(srt, "w", encoding="utf-8") as f:
        for i, c in enumerate(chunks, 1):
            txt = " ".join(w["word"] for w in c["words"])
            f.write(f"{i}\n{srt_ts(c['start'])} --> {srt_ts(max(c['end'], c['start']+0.4))}\n{txt}\n\n")

    ctx = {
        "w": V.W, "h": V.H, "ss": V.SS, "fps": fps, "theme": theme,
        "title": title, "handle": handle, "cta": cta, "burn": bool(caps.get("burn", True)),
        "total": total, "duration": duration, "seed": rng.randrange(100000),
        "envv": envv, "words": words, "scenes": scenes, "chunks": chunks,
    }

    _init_worker(ctx)

    # ─── Cover ───
    icon0 = _sprite(scenes[0].get("icon_path")) if scenes else None
    if args.cover_only:
        V.make_cover(cover, theme, title, handle, icon0, ctx["seed"])
        print("[ENGINE] cover ->", cover); return

    # ─── Previews ───
    preview_idx = sorted({int(total * f) for f in (.06, .3, .55, .82)})
    previews = []
    if args.preview:
        for i in preview_idx:
            data = render_frame(i)
            p = out_dir / f"{ep}-preview-{len(previews)+1}.png"
            Image.frombytes("RGB", (V.W, V.H), data).save(p)
            previews.append(str(p))
        V.make_cover(cover, theme, title, handle, icon0, ctx["seed"])
        print("[ENGINE] previews ->", ", ".join(previews)); return
    for old in out_dir.glob(f"{ep}-preview-*.png"):
        try: old.unlink()
        except OSError: pass

    # ─── Render ───
    workers = args.workers if args.workers is not None else int(os.getenv("RENDER_WORKERS", "0"))
    if workers <= 0:
        if os.getenv("VIDEO_QUALITY", "high").lower() == "low":
            workers = 1
        else:
            workers = max(1, min(4, (os.cpu_count() or 2) - 1))

    raw_vid = tmp / "video_only.mp4"
    ff = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
          "-s", f"{V.W}x{V.H}", "-r", str(fps), "-i", "-", "-an",
          "-c:v", "libx264", "-preset", PRESET, "-crf", str(CRF),
          "-pix_fmt", "yuv420p", "-tune", "animation", "-movflags", "+faststart", str(raw_vid)]
    proc = subprocess.Popen(ff, stdin=subprocess.PIPE)
    print(f"[ENGINE] rendering {total} frames with {workers} worker(s)…")

    try:
        if workers == 1:
            for i in range(total):
                proc.stdin.write(render_frame(i))
                if i % (fps * 5) == 0: print(f"[ENGINE] {i}/{total} ({i*100//max(1,total)}%)")
        else:
            chunk = max(1, total // (workers * 4))
            with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker,
                                     initargs=(ctx,)) as ex:
                for i, data in enumerate(ex.map(_render_bytes, range(total), chunksize=chunk)):
                    proc.stdin.write(data)
                    if i % (fps * 5) == 0: print(f"[ENGINE] {i}/{total} ({i*100//max(1,total)}%)")
        proc.stdin.close()
        if proc.wait() != 0: raise RuntimeError("FFmpeg video encode failed.")
    except BrokenPipeError:
        raise RuntimeError("FFmpeg pipe closed early (encoder error).")
    except Exception:
        try:
            if proc.stdin and not proc.stdin.closed: proc.stdin.close()
        except Exception: pass
        proc.kill(); raise

    # ─── Audio ───
    raw_sfx, raw_music = tmp / "sfx.wav", tmp / "music.wav"
    use_sfx = bool(job.get("sfx", True)) and os.getenv("VIDEO_SFX", "1") == "1"
    use_music = bool(job.get("music", True))
    if use_sfx:
        events = [{"start": sc["start"], "type": "scene"} for sc in scenes[1:]]
        generate_soft_transition_sfx(events, duration, raw_sfx)
    if use_music:
        generate_smooth_music_wav(duration, raw_music, rng.randrange(100000))

    inputs = ["-i", str(raw_vid), "-i", str(mp3)]
    chains, labels = [], ["[1:a]"]
    if use_music:
        inputs += ["-i", str(raw_music)]
        chains.append("[2:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume=0.08[bg]")
        chains.append("[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,asplit=2[v1][sc]")
        chains.append("[bg][sc]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=500[duck]")
        labels = ["[v1]", "[duck]"]
    if use_sfx:
        inputs += ["-i", str(raw_sfx)]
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

    V.make_cover(cover, theme, title, handle, icon0, ctx["seed"])

    meta = {"episode": ep, "slug": slug, "title": title, "duration": round(duration, 3),
            "frames": total, "fps": fps, "width": V.W, "height": V.H,
            "theme": list(V.THEMES.keys())[list(V.THEMES.values()).index(theme)],
            "voice": voice, "video": str(final), "cover": str(cover), "srt": str(srt),
            "previews": previews, "captions": len(chunks),
            "scenes": [{"idx": sc["idx"], "type": sc["type"], "concept": sc.get("concept"),
                        "keyword": sc.get("keyword"), "start": round(sc["start"], 2),
                        "text": sc["text"][:80]} for sc in scenes],
            "words": len(words)}
    metaj.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n" + "=" * 52)
    print("  DONE   →", final)
    print("  COVER  →", cover)
    print("  SRT    →", srt)
    print("  META   →", metaj)
    print("=" * 52)

    if os.getenv("KEEP_TMP", "0") != "1":
        for p in (wav, raw_vid, raw_sfx if use_sfx else wav, raw_music if use_music else wav):
            try: p.unlink()
            except OSError: pass
        try:
            for p in tmp.glob("icon*.png"):
                p.unlink()
            if not any(tmp.iterdir()): tmp.rmdir()
        except OSError: pass

def await_tts(full, voice_req, mp3, rate, pitch):
    return asyncio.run(tts(full, voice_req, mp3, rate, pitch))

def _render_bytes(i):
    return render_frame(i)

def main():
    ap = argparse.ArgumentParser(description="The Maybe Loop — Video Engine v7 MOTION")
    ap.add_argument("job")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--cover-only", action="store_true")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--ss", type=int, default=None)
    args = ap.parse_args()
    job = json.loads(Path(args.job).read_text(encoding="utf-8"))
    if args.ss is not None:
        global SS
        SS = args.ss
    run(job, args)

if __name__ == "__main__":
    import multiprocessing as mp
    mp.freeze_support()
    main()
