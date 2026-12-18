#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║  VIDEO ENGINE v8 — character-driven Shorts (GitHub Actions ready)   ║
║  Per-line character poses synced to TTS voice. Offline-safe.         ║
╚══════════════════════════════════════════════════════════════════════╝
"""
from __future__ import annotations
import argparse, asyncio, hashlib, json, math, os, re, shutil, subprocess, sys, tempfile, wave
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image

try:
    import edge_tts
except Exception:
    edge_tts = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
import frame_composer as FC
import scenes as SC

# ─────────────────────────── CONFIG ───────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent
if os.getenv("VIDEO_QUALITY", "high").lower() == "low":
    W = int(os.getenv("VIDEO_WIDTH", "540"))
    H = int(os.getenv("VIDEO_HEIGHT", "960"))
    FPS = int(os.getenv("VIDEO_FPS", "24"))
else:
    W = int(os.getenv("VIDEO_WIDTH", "1080"))
    H = int(os.getenv("VIDEO_HEIGHT", "1920"))
    FPS = int(os.getenv("VIDEO_FPS", "30"))

PRESET = os.getenv("VIDEO_PRESET", "veryfast")
CRF = os.getenv("VIDEO_CRF", "20")

def slugify(s):
    s = re.sub(r"[^a-zA-Z0-9]+", "-", str(s)).strip("-").lower()
    return s[:48] or "short"

def clean_lines(lines):
    if isinstance(lines, str):
        lines = [lines]
    out = []
    for x in lines:
        s = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", str(x)).strip()
        s = re.sub(r"\s+", " ", s)
        if s:
            out.append(s)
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
            fast.append(float(p)); slow.append(float(__import__("visuals", fromlist=["clamp"]).clamp(q * 1.25, 0, 1)))
        return dur, fast, slow

# ─────────────────────────── WORKER STATE ───────────────────────────
CTX = None

def _init_worker(ctx):
    global CTX
    CTX = ctx
    FC.set_size(ctx["w"], ctx["h"], ctx["ss"])

def _energy_at(t):
    envv = CTX["envv"]
    fps = CTX["fps"]
    idx = min(len(envv) - 1, max(0, int(t * fps)))
    return envv[idx] if envv else 0.5

def _word_idx_at(t, words):
    idx = 0
    for i, w in enumerate(words):
        if w["start"] <= t < w["end"]:
            idx = i
    return idx

def render_frame(i):
    t = i / CTX["fps"]
    scenes = CTX["scenes"]
    words = CTX["words"]
    # find active scene
    s = scenes[0]
    for sc in scenes:
        if sc.start <= t < sc.end:
            s = sc
            break
    energy = _energy_at(t)
    wi = _word_idx_at(t, words)
    img = FC.compose_frame(s, CTX["theme_name"], t, CTX["total"], words=words, word_idx=wi)
    return img.tobytes()

def _render_bytes(i):
    return render_frame(i)

# ─────────────────────────── MAIN PIPELINE ───────────────────────────
def run(job, args):
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg not found in PATH.")

    FC.set_size(job.get("width", W), job.get("height", H), job.get("ss", 1))

    ep = slugify(job.get("episode", "e01"))
    slug = slugify(job.get("slug", "short"))
    title = str(job.get("title", "A New Short")).strip()
    handle = str(job.get("handle", "")).strip()
    cta = bool(job.get("cta", True))
    caps = job.get("captions") or {}
    lines = clean_lines(job.get("lines", []))
    full = " ".join(lines)
    if not full:
        raise ValueError("Job JSON needs non-empty 'lines'.")

    out_dir = Path(job.get("outDir", "out"))
    if not out_dir.is_absolute():
        out_dir = PROJECT_ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / f"_tmp_{ep}"
    tmp.mkdir(parents=True, exist_ok=True)

    seed = f"{ep}-{slug}-{title}"
    import random
    rng = random.Random(seed)
    theme_name = str(job.get("theme") or job.get("style") or "box-world")

    final = out_dir / f"{ep}-{slug}.mp4"
    cover = out_dir / f"{ep}-cover.jpg"
    srt = out_dir / f"{ep}-{slug}.srt"
    metaj = out_dir / f"{ep}-render.json"

    print(f"[ENGINE v8] {FC.W}x{FC.H}@{FC.SS} | theme={theme_name} | lines={len(lines)}")

    # ─── TTS ───
    mp3, wav = tmp / "voice.mp3", tmp / "voice.wav"
    if job.get("audioFile") and Path(job["audioFile"]).exists():
        shutil.copyfile(job["audioFile"], mp3)
        words, voice = [], str(job["audioFile"])
    else:
        voice_req = str(job.get("voice") or os.getenv("TTS_VOICE") or FALLBACK_VOICES[0])
        rate = str(job.get("rate") or os.getenv("TTS_RATE", "+4%"))
        pitch = str(job.get("pitch") or "+0Hz")
        words, voice = asyncio.run(tts(full, voice_req, mp3, rate, pitch))
        print(f"[ENGINE] voice: {voice}")

    decode_audio(mp3, wav)
    fps = int(job.get("fps", FPS))
    duration, env, envv = analyse(wav, fps)
    total = len(env)
    if not words:
        words = approx_align(full, duration)
    for i, w in enumerate(words):
        w["i"] = i

    if duration > 65:
        print(f"[ENGINE] WARNING: duration {duration:.1f}s > 65s, truncating")
        duration = 65
        total = int(duration * fps)
        env, envv = env[:total], envv[:total]
        words = [w for w in words if w["start"] < duration]

    print(f"[ENGINE] audio {duration:.2f}s -> {total} frames, {len(words)} words")

    # ─── Build scenes ───
    scenes = SC.map_scenes(lines, words, duration)
    for s in scenes:
        print(f"[SCENE {s.idx:02d}] {s.pose:10s} {s.start:5.1f}-{s.end:5.1f}s big={s.big_text:12s} :: {s.text[:40]}")

    # ─── SRT ───
    def srt_ts(tt):
        ms = int(round(tt * 1000))
        h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); sec, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"
    with open(srt, "w", encoding="utf-8") as f:
        for i, c in enumerate(scenes, 1):
            f.write(f"{i}\n{srt_ts(s.start)} --> {srt_ts(min(s.end, s.start + 0.4))}\n{s.text}\n\n")

    ctx = {
        "w": FC.W, "h": FC.H, "ss": FC.SS, "fps": fps,
        "theme_name": theme_name, "title": title, "handle": handle,
        "cta": cta, "total": total, "duration": duration,
        "envv": envv, "words": words, "scenes": scenes,
    }
    _init_worker(ctx)

    # ─── Cover ───
    from character import poses
    char_spr = poses(int(420 * (FC.W / 1080)))["stand"]
    char_spr.save(tmp / "cover_char.png")
    # simple cover: bg + char + title
    cov = Image.new("RGB", (FC.W, FC.H), (0, 0, 0))
    FC._draw_bg(cov, FC._get_theme(theme_name), 1.0, 0.5)
    scale = (FC.H * 0.5) / max(1, char_spr.height)
    ts_ = max(1, int(char_spr.width * scale))
    char_spr = char_spr.resize((ts_, max(1, int(char_spr.height * scale))), Image.LANCZOS)
    cov.paste(char_spr, (int(FC.W / 2 - ts_ / 2), int(FC.H * 0.45 - char_spr.height / 2)), char_spr)
    cov.save(cover, "JPEG", quality=92)

    if args.cover_only:
        print("[ENGINE] cover ->", cover); return

    # ─── Previews ───
    previews = []
    if args.preview:
        for i in [int(total * 0.2), int(total * 0.5), int(total * 0.8)]:
            data = render_frame(i)
            p = out_dir / f"{ep}-preview-{len(previews) + 1}.png"
            Image.frombytes("RGB", (FC.W, FC.H), data).save(p)
            previews.append(str(p))
        print("[ENGINE] previews ->", ", ".join(previews)); return
    for old in out_dir.glob(f"{ep}-preview-*.png"):
        try:
            old.unlink()
        except OSError:
            pass

    # ─── Render video ───
    workers = args.workers if args.workers is not None else int(os.getenv("RENDER_WORKERS", "0"))
    if workers <= 0:
        if os.getenv("VIDEO_QUALITY", "high").lower() == "low":
            workers = 1
        else:
            workers = max(1, min(4, (os.cpu_count() or 2) - 1))

    raw_vid = tmp / "video_only.mp4"
    ff = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
          "-s", f"{FC.W}x{FC.H}", "-r", str(fps), "-i", "-", "-an",
          "-c:v", "libx264", "-preset", PRESET, "-crf", str(CRF),
          "-pix_fmt", "yuv420p", "-tune", "animation", "-movflags", "+faststart", str(raw_vid)]
    proc = subprocess.Popen(ff, stdin=subprocess.PIPE)
    print(f"[ENGINE] rendering {total} frames with {workers} worker(s)…")

    try:
        if workers == 1:
            for i in range(total):
                proc.stdin.write(render_frame(i))
                if i % (fps * 5) == 0:
                    print(f"[ENGINE] {i}/{total} ({i * 100 // max(1, total)}%)")
        else:
            chunk = max(1, total // (workers * 4))
            with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker, initargs=(ctx,)) as ex:
                for i, data in enumerate(ex.map(_render_bytes, range(total), chunksize=chunk)):
                    proc.stdin.write(data)
                    if i % (fps * 5) == 0:
                        print(f"[ENGINE] {i}/{total} ({i * 100 // max(1, total)}%)")
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("FFmpeg video encode failed.")
    except BrokenPipeError:
        raise RuntimeError("FFmpeg pipe closed early.")
    except Exception:
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
        except Exception:
            pass
        proc.kill()
        raise

    # ─── Audio mix ───
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-i", str(raw_vid), "-i", str(mp3),
           "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
           "-shortest", "-movflags", "+faststart", str(final)]
    subprocess.run(cmd, check=True)

    metaj = {
        "episode": ep, "slug": slug, "title": title, "duration": round(duration, 3),
        "frames": total, "fps": fps, "width": FC.W, "height": FC.H,
        "theme": theme_name, "voice": voice, "video": str(final),
        "cover": str(cover), "srt": str(srt), "previews": previews,
        "scenes": [{"idx": s.idx, "pose": s.pose, "start": round(s.start, 2), "text": s.text[:80]} for s in scenes],
        "words": len(words),
    }
    metaj_path = out_dir / f"{ep}-render.json"
    metaj_path.write_text(json.dumps(metaj, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n" + "=" * 52)
    print("  DONE   →", final)
    print("  COVER  →", cover)
    print("  SRT    →", srt)
    print("  META   →", metaj_path)
    print("=" * 52)

    if os.getenv("KEEP_TMP", "0") != "1":
        for p in (wav, raw_vid):
            try:
                p.unlink()
            except OSError:
                pass

def main():
    ap = argparse.ArgumentParser(description="Video Engine v8 — character-driven Shorts")
    ap.add_argument("job")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--cover-only", action="store_true")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--ss", type=int, default=None)
    args = ap.parse_args()
    job = json.loads(Path(args.job).read_text(encoding="utf-8"))
    run(job, args)

if __name__ == "__main__":
    import multiprocessing as mp
    mp.freeze_support()
    main()