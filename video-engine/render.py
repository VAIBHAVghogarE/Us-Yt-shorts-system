#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║  THE MAYBE LOOP — VIDEO ENGINE v9 "3D EXPLAINER"                     ║
║  Remotion + Three.js (@remotion/three) renderer for vertical Shorts.  ║
║                                                                      ║
║  PIPELINE                                                            ║
║    1. voiceover  : edge-tts (word timings) or job["audioFile"]       ║
║    2. planner    : scene_planner.py  → props.json                    ║
║                    (Gemini 3.5 Flash Lite + keyword fallback)        ║
║    3. render     : npx remotion render --gl=swangle (CPU WebGL)     ║
║    4. cover      : npx remotion still --gl=swangle                   ║
║    5. mix        : ffmpeg (voice + music + sfx + loudnorm)           ║
║                                                                      ║
║  OUTPUTS (unchanged contract)                                        ║
║    {ep}-{slug}.mp4     {ep}-cover.jpg                                ║
║    {ep}-{slug}.srt     {ep}-render.json                              ║
║                                                                      ║
║  CLI                                                                  ║
║    python video-engine/render.py <job.json>                          ║
╚══════════════════════════════════════════════════════════════════════╝
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

try:
    import edge_tts
except Exception:  # pragma: no cover - optional dependency
    edge_tts = None

# ─────────────────────────── CONFIG ───────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent
REMOTION_APP = PROJECT_ROOT / "remotion-app"
REMOTION_ENTRY = "src/index.ts"
COMPOSITION_ID = "ExplainerVideo"
PLANNER = PROJECT_ROOT / "scene_planner.py"

# ── Resolution presets ───────────────────────────────────────
# Shorts are vertical 9:16. 480x854 is the default because it:
#   • renders ~5x faster than 1080x1920 on CPU WebGL (swangle),
#   • still looks crisp on a phone (YouTube's own recommended minimum
#     for vertical video is 480p),
#   • keeps the exact same framing — every overlay scales off `width`,
#     and the Three.js camera is fov-based (resolution independent).
#
# Override individually with VIDEO_WIDTH / VIDEO_HEIGHT / VIDEO_FPS.
PRESETS: dict[str, tuple[int, int, int, str]] = {
    "360p": (360, 640, 24, "28"),
    "480p": (480, 854, 30, "23"),
    "720p": (720, 1280, 30, "21"),
    "1080p": (1080, 1920, 30, "20"),
}
# Legacy aliases so older job files / scripts keep working.
QUALITY_ALIASES = {
    "low": "360p",
    "sd": "480p",
    "medium": "480p",
    "hd": "720p",
    "fullhd": "1080p",
    "high": "1080p",
}

_default_preset = os.getenv("VIDEO_QUALITY", "480p").strip().lower()
_default_preset = QUALITY_ALIASES.get(_default_preset, _default_preset)
if _default_preset not in PRESETS:
    _default_preset = "480p"
_pw, _ph, _pf, _pcrf = PRESETS[_default_preset]

# Resolution precedence (highest first):
#   1. VIDEO_WIDTH / VIDEO_HEIGHT / VIDEO_FPS  — explicit operator override
#   2. the job file's own width / height / fps   — per-video intent
#   3. the VIDEO_QUALITY preset                  — convenience default
# The preset values are kept separate so the job file can still choose its
# own size while an explicit env var always wins.
PRESET_W, PRESET_H, PRESET_FPS = _pw, _ph, _pf
W = int(os.getenv("VIDEO_WIDTH") or PRESET_W)
H = int(os.getenv("VIDEO_HEIGHT") or PRESET_H)
FPS = int(os.getenv("VIDEO_FPS") or PRESET_FPS)
CRF = os.getenv("VIDEO_CRF", _pcrf)
# 480p and below are light enough to render two frames at a time on CI.
CONCURRENCY = os.getenv("REMOTION_CONCURRENCY", "2" if W <= 720 else "1")
FRAME_TIMEOUT = os.getenv("REMOTION_TIMEOUT", "180000")
GL_BACKEND = os.getenv("REMOTION_GL", "swangle")

FALLBACK_VOICES = [
    "en-US-BrianMultilingualNeural",
    "en-US-GuyNeural",
    "en-US-AndrewMultilingualNeural",
    "en-GB-RyanNeural",
]


# ─────────────────────────── HELPERS ───────────────────────────
def slugify(s) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", str(s)).strip("-").lower()
    return s[:48] or "short"


def clean_lines(lines) -> list:
    """Narration text with [spoken|SHOWN] markup resolved to the spoken side.

    The script contract allows [spoken|SHOWN]: the first half is what the
    narrator says, the second half is what should appear on screen. The old
    behaviour deleted the whole bracket, which silently dropped the word from
    the narration, so the spoken side is kept instead.
    """
    if isinstance(lines, str):
        lines = [lines]
    out = []
    for x in lines or []:
        raw = str(x)
        spoken = re.sub(r"\[([^\]|]+)\|[^\]]+\]", r"\1", raw)
        spoken = re.sub(r"\[[^\]]*\]", " ", spoken)
        s = re.sub(r"\([^)]*\)", " ", spoken).strip()
        s = re.sub(r"\s+", " ", s)
        if s:
            out.append(s)
    return out


def _resolve_audio_file(raw: str) -> Path | None:
    p = Path(str(raw)).expanduser()
    if p.is_absolute():
        return p if p.exists() else None
    for base in (Path.cwd(), PROJECT_ROOT, PROJECT_ROOT.parent):
        cand = base / p
        if cand.exists():
            return cand
    return None


def log(msg: str) -> None:
    print(f"[ENGINE v9] {msg}", flush=True)


# ─────────────────────────── TTS ───────────────────────────
async def _tts(text: str, voice: str, path: Path, rate: str, pitch: str):
    if edge_tts is None:
        raise RuntimeError("edge-tts missing: pip install -r video-engine/requirements.txt")
    order = [voice] + [v for v in FALLBACK_VOICES if v != voice]
    err = None
    for v in order:
        for attempt in range(3):
            try:
                comm = edge_tts.Communicate(text, v, rate=rate, pitch=pitch)
                words = []
                with open(path, "wb") as f:
                    async for ch in comm.stream():
                        if ch["type"] == "audio":
                            f.write(ch["data"])
                        elif ch["type"] == "WordBoundary":
                            st = ch["offset"] / 1e7
                            du = ch["duration"] / 1e7
                            words.append({
                                "word": ch["text"],
                                "start": round(st, 3),
                                "end": round(st + max(0.05, du), 3),
                            })
                if path.stat().st_size > 2000:
                    # Sanity check the synthesised audio: it must actually
                    # contain speech, not silence or a placeholder tone.
                    # (edge-tts has been known to return a valid MP3 that
                    # carries no usable speech.)
                    if not _looks_like_speech(path):
                        raise RuntimeError(
                            "TTS returned audio that contains no detectable speech"
                        )
                    return words, v
            except Exception as ex:
                err = ex
                await asyncio.sleep(1.0 + attempt)
    raise RuntimeError(f"TTS failed for all voices: {err}")


def _looks_like_speech(path: Path, sr: int = 16000) -> bool:
    """Heuristic check that an audio file actually contains speech.

    Speech has a wide dynamic range (pauses between words) and energy in the
    100 Hz - 8 kHz band. A silent or constant-tone placeholder has neither.
    """
    wav = path.with_suffix(".probe.wav")
    try:
        decode_audio(path, wav, sr)
        with wave.open(str(wav), "rb") as wf:
            frames = wf.readframes(wf.getnframes())
            n = wf.getnframes()
            rate = wf.getframerate()
    except Exception:
        return True  # cannot probe — assume the caller knows better
    finally:
        try:
            wav.unlink()
        except OSError:
            pass

    if n < rate // 10:  # less than 0.1 s of audio
        return False

    samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32)
    if samples.size == 0:
        return False
    rms = float(np.sqrt((samples ** 2).mean()))
    if rms < 150:  # essentially silent
        return False

    # Real speech has loud and quiet stretches; a placeholder tone does not.
    win = max(1, rate // 20)  # 50 ms windows
    usable = samples[: (len(samples) // win) * win].reshape(-1, win)
    if usable.shape[0] < 8:
        return False
    window_rms = np.sqrt((usable ** 2).mean(axis=1))
    loud = window_rms[window_rms > (window_rms.max() * 0.25)]
    quiet = window_rms[window_rms < (window_rms.max() * 0.10)]
    if len(quiet) == 0:
        # No pauses at all -> constant tone rather than speech.
        return False
    if len(loud) == 0:
        return False
    return True


def approx_align(text: str, duration: float) -> list:
    toks = text.split()
    if not toks:
        return []
    weights = [len(t) + 2 for t in toks]
    total = sum(weights) or 1
    out, cur = [], 0.05
    span = max(0.2, duration - 0.15)
    for tok, w in zip(toks, weights):
        d = span * w / total
        out.append({
            "word": tok,
            "start": round(cur, 3),
            "end": round(cur + d * 0.92, 3),
        })
        cur += d
    return out


def synth_silent_audio(path: Path, duration: float, sr: int = 44100) -> None:
    """Create a silent audio track — fallback when the TTS endpoint is unreachable.

    Lets the render still complete (video + captions + music/sfx) instead of
    failing the whole pipeline because edge-tts is rate-limited or blocked.
    The silence is written as PCM WAV first and then encoded to the target
    container, because raw PCM cannot be muxed straight into an MP3.
    """
    duration = max(0.5, float(duration))
    n = max(1, int(duration * sr))
    tmp_wav = path.with_suffix(".silent.wav")
    with wave.open(str(tmp_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x00" * n)
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp_wav),
             "-c:a", "libmp3lame" if path.suffix.lower() == ".mp3" else "pcm_s16le",
             str(path)],
            check=True,
        )
    except Exception:
        # Keep the WAV bytes — ffmpeg probes by content, so the mix still works.
        shutil.copyfile(tmp_wav, path)
    finally:
        try:
            tmp_wav.unlink()
        except OSError:
            pass


def estimate_duration(text: str, words_per_sec: float = 2.6) -> float:
    """Rough spoken-length estimate used when there is no real audio."""
    words = len(text.split())
    return max(2.0, min(65.0, words / words_per_sec))


def decode_audio(src: Path, wav: Path, sr: int = 16000) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
         "-vn", "-ac", "1", "-ar", str(sr), "-sample_fmt", "s16", str(wav)],
        check=True,
    )


def audio_duration(path: Path) -> float:
    """Duration of an audio file in seconds (via ffprobe, falling back to wave)."""
    if shutil.which("ffprobe"):
        try:
            res = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=nw=1:nk=1", str(path)],
                check=True, capture_output=True, text=True,
            )
            return float(res.stdout.strip())
        except Exception:
            pass
    try:
        with wave.open(str(path), "rb") as wf:
            return wf.getnframes() / float(wf.getframerate())
    except Exception:
        return 0.0


# ─────────────────────────── MUSIC / SFX ───────────────────────────
def generate_smooth_music_wav(duration: float, path: Path, seed: int, sr: int = 44100) -> None:
    n = max(1, int(duration * sr))
    buf = np.zeros(n, np.float32)
    chords = [[110.0, 164.81, 220.0], [98.0, 146.83, 196.0],
              [87.31, 130.81, 174.61], [110.0, 164.81, 220.0]]
    cd = max(0.5, duration / len(chords))
    for ci, chord in enumerate(chords):
        s0 = int(ci * cd * sr)
        e0 = min(n, int((ci + 1) * cd * sr))
        length = e0 - s0
        if length <= 0:
            continue
        tt = np.arange(length) / sr
        env = np.exp(-tt * 0.3) * (1 - tt / (length / sr)) ** 0.3
        sig = np.zeros(length, np.float32)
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
            buf[idx:idx + len(kick)] += kick * 0.08
    buf = np.clip(buf, -1, 1) * 0.06
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((buf * 32767).astype(np.int16).tobytes())


def generate_soft_transition_sfx(events: list, duration: float, path: Path, sr: int = 44100) -> None:
    n = max(1, int(duration * sr) + sr // 2)
    buf = np.zeros(n, np.float32)
    rng = np.random.default_rng(42)
    for e in events:
        st = int(max(0, e["start"] - 0.02) * sr)
        length = int(0.4 * sr)
        if st + length > n:
            length = n - st
        if length <= 0:
            continue
        tt = np.arange(length) / sr
        # a wide, smooth Gaussian envelope — a soft whoosh rather than a hit
        env = np.exp(-((tt - 0.17) / 0.16) ** 2)
        noise = rng.normal(0, 1, length).astype(np.float32)
        hp = np.zeros(length, np.float32)
        hp[0] = noise[0]
        for i in range(1, length):
            hp[i] = 0.95 * (hp[i - 1] + noise[i] - noise[i - 1])
        sweep = 2000 - 1500 * (tt / 0.4)
        phase = np.cumsum(2 * np.pi * sweep / sr)
        sig = (hp * 0.7 + np.sin(phase) * 0.3) * env * 0.08
        buf[st:st + length] += sig
    amb = int(min(duration, 10.0) * sr)
    tt = np.arange(amb) / sr
    buf[:amb] += np.sin(2 * np.pi * 55 * tt) * 0.02 * np.exp(-tt * 0.05)
    buf = np.clip(buf, -1, 1)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((buf * 32767).astype(np.int16).tobytes())


# ─────────────────────────── PLANNER ───────────────────────────
def run_planner(spec: dict, out_props: Path) -> dict:
    """Run `scene_planner.py` to turn the spec into the Remotion props file."""
    spec_path = out_props.with_name("planner_spec.json")
    spec_path.write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")

    cmd = [sys.executable, str(PLANNER), str(spec_path), "--out", str(out_props)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.stdout.strip():
        print(res.stdout.strip(), flush=True)
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr, flush=True)
    if res.returncode != 0:
        raise RuntimeError(f"scene_planner.py failed with exit code {res.returncode}")
    return json.loads(out_props.read_text(encoding="utf-8"))


# ─────────────────────────── REMOTION CLI ───────────────────────────
def remotion_command() -> list:
    """Path to the Remotion CLI (local node_modules first, then npx)."""
    local = REMOTION_APP / "node_modules" / ".bin" / "remotion"
    if local.exists():
        return [str(local)]
    local_cmd = REMOTION_APP / "node_modules" / ".bin" / "remotion.cmd"
    if local_cmd.exists():
        return [str(local_cmd)]
    if shutil.which("npx"):
        return ["npx", "--no-install", "remotion"]
    raise RuntimeError(
        "Remotion CLI not found. Run `npm install` inside video-engine/remotion-app/."
    )


def check_remotion_installed() -> None:
    if not (REMOTION_APP / "node_modules").exists():
        raise RuntimeError(
            "video-engine/remotion-app/node_modules is missing — run "
            "`npm install` inside video-engine/remotion-app/ first."
        )
    if not (REMOTION_APP / REMOTION_ENTRY).exists():
        raise RuntimeError(f"Remotion entry point missing: {REMOTION_APP / REMOTION_ENTRY}")


def run_remotion(args: list, label: str) -> None:
    cmd = remotion_command() + args
    log(f"{label}: {' '.join(cmd)}")
    res = subprocess.run(cmd, cwd=str(REMOTION_APP))
    if res.returncode != 0:
        raise RuntimeError(f"Remotion {label} failed with exit code {res.returncode}")


def render_video(props_path: Path, out_path: Path) -> None:
    args = [
        "render",
        REMOTION_ENTRY,
        COMPOSITION_ID,
        str(out_path),
        f"--props={props_path}",
        f"--gl={GL_BACKEND}",
        "--codec=h264",
        f"--crf={CRF}",
        "--pixel-format=yuv420p",
        "--image-format=jpeg",
        f"--concurrency={CONCURRENCY}",
        f"--timeout={FRAME_TIMEOUT}",
        "--muted",
        "--log=info",
    ]
    run_remotion(args, "render")


def render_still(props_path: Path, out_path: Path, frame: int) -> None:
    args = [
        "still",
        REMOTION_ENTRY,
        COMPOSITION_ID,
        str(out_path),
        f"--props={props_path}",
        f"--gl={GL_BACKEND}",
        f"--frame={max(0, frame)}",
        "--image-format=jpeg",
        "--jpeg-quality=92",
        f"--timeout={FRAME_TIMEOUT}",
        "--log=info",
    ]
    run_remotion(args, "still")


# ─────────────────────────── AUDIO MIX ───────────────────────────
SFX_TARGET_DB = -22.0   # peak level the transition whoosh/pop is mixed at


def _audio_peak_db(path: Path) -> float:
    """Peak level of an audio file in dBFS (via ffmpeg's volumedetect)."""
    res = subprocess.run(
        ["ffmpeg", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    match = re.search(r"max_volume:\s*(-?\d+(?:\.\d+)?) dB", res.stderr or "")
    return float(match.group(1)) if match else 0.0


def mix_audio(video: Path, voice: Path, out_path: Path, scenes: list,
              music_path: Path | None, sfx_path: Path | None) -> None:
    """Mux the rendered video with voice + music + sfx.

    The graph is:
        voice ──┬─────────────────────────────► [voice] ──┐
                 └─► [sc] ──► sidechaincompress(music) ─┐ │
        music ──────────────────────────────────────────► [duck]
        sfx ────────────────────────────────────────────► [sfx]
        [voice] + [duck] + [sfx] ─► amix ─► loudnorm ─► [a]

    Note: every filter output must be consumed by the graph — ffmpeg refuses
    to bind a filtergraph that leaves an output unconnected (it fails with
    "Filter 'asplit' has output 0 (v1) unconnected"). The voice is therefore
    split into two branches: one that is mixed in, one that drives the
    sidechain compressor that ducks the music under the narration.
    """
    inputs = ["-i", str(video), "-i", str(voice)]
    chains: list[str] = []

    fmt = "aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo"

    # ── voice: split into the mix branch and the sidechain branch ──
    has_music = bool(music_path and music_path.exists())
    has_sfx = bool(sfx_path and sfx_path.exists())

    if has_music:
        chains.append(f"[1:a]{fmt},asplit=2[voice][sc]")
        voice_mix = "[voice]"
        sc = "[sc]"
    else:
        chains.append(f"[1:a]{fmt}[voice]")
        voice_mix = "[voice]"
        sc = ""

    mix_labels = [voice_mix]

    # ── music, ducked by the narration ──
    if has_music:
        inputs += ["-i", str(music_path)]
        chains.append(f"[2:a]{fmt},volume=0.08[bg]")
        chains.append(
            f"[bg]{sc}sidechaincompress=threshold=0.02:ratio=8:"
            f"attack=20:release=500[duck]"
        )
        mix_labels.append("[duck]")

    # ── transition sfx ──
    if has_sfx:
        idx = 3 if has_music else 2
        inputs += ["-i", str(sfx_path)]
        # Normalise the whoosh/pop to a -22 dBFS peak so it stays a soft
        # punctuation under the narration instead of cutting through it.
        peak_db = _audio_peak_db(sfx_path)
        gain_db = SFX_TARGET_DB - peak_db
        chains.append(f"[{idx}:a]{fmt},volume={gain_db:.2f}dB[sfx]")
        mix_labels.append("[sfx]")

    # ── mix everything, then normalise ──
    if len(mix_labels) > 1:
        # duration=first → the mix is exactly as long as the voice (the first
        # input), which is what the rendered video's duration is based on.
        chains.append(
            "".join(mix_labels)
            + f"amix=inputs={len(mix_labels)}:duration=first:"
            f"dropout_transition=0:normalize=0[mix]"
        )
        src = "[mix]"
    else:
        src = voice_mix

    chains.append(f"{src}loudnorm=I=-16:TP=-1.5:LRA=11[a]")

    def _run(cmd: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(cmd, capture_output=True, text=True)

    cmd = [
        "ffmpeg", "-y", "-loglevel", "error", *inputs,
        "-filter_complex", ";".join(chains),
        "-map", "0:v:0", "-map", "[a]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
        "-shortest", "-movflags", "+faststart", str(out_path),
    ]
    res = _run(cmd)
    if res.returncode == 0:
        return

    # The full mix failed. Rather than losing the whole render, fall back to
    # a plain voice-over mux — the visuals are the expensive part and are
    # still perfectly reviewable.
    print(f"[ENGINE v9] WARNING: full audio mix failed ({res.returncode}): "
          f"{res.stderr.strip()[:400]}", flush=True)
    print(f"[ENGINE v9] filtergraph: {';'.join(chains)}", flush=True)

    simple = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(video), "-i", str(voice),
        "-map", "0:v:0", "-map", "1:a",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "44100",
        "-shortest", "-movflags", "+faststart", str(out_path),
    ]
    res2 = _run(simple)
    if res2.returncode != 0:
        raise RuntimeError(
            f"ffmpeg audio mix failed ({res.returncode}) and the voice-only "
            f"fallback failed too ({res2.returncode}):\n"
            f"{res.stderr.strip()}\n{res2.stderr.strip()}"
        )
    print("[ENGINE v9] WARNING: fell back to voice-only audio", flush=True)


# ─────────────────────────── MAIN PIPELINE ───────────────────────────
def run(job: dict, args) -> None:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg not found in PATH.")

    ep = slugify(job.get("episode", "e01"))
    slug = slugify(job.get("slug", "short"))
    title = str(job.get("title", "A New Short")).strip()
    handle = str(job.get("handle", "")).strip()
    cta = bool(job.get("cta", True))
    caps = job.get("captions") or {}
    lines = clean_lines(job.get("lines") or [])
    if not lines:
        raise ValueError("Job JSON needs a non-empty 'lines' array.")

    out_dir = Path(job.get("outDir", "out"))
    if not out_dir.is_absolute():
        out_dir = PROJECT_ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / f"_tmp_{ep}"
    tmp.mkdir(parents=True, exist_ok=True)

    final = out_dir / f"{ep}-{slug}.mp4"
    cover = out_dir / f"{ep}-cover.jpg"
    srt = out_dir / f"{ep}-{slug}.srt"
    metaj = out_dir / f"{ep}-render.json"

    # Explicit env overrides win; otherwise the job file decides; otherwise
    # fall back to the VIDEO_QUALITY preset.
    fps = int(job.get("fps") or FPS)
    width = int(job.get("width") or W)
    height = int(job.get("height") or H)
    if os.getenv("VIDEO_WIDTH"):
        width = W
    if os.getenv("VIDEO_HEIGHT"):
        height = H
    if os.getenv("VIDEO_FPS"):
        fps = FPS
    # h264 with yuv420p needs even dimensions.
    width = max(16, width - (width % 2))
    height = max(16, height - (height % 2))

    theme = str(job.get("theme") or job.get("style") or "box-world").strip().lower()
    if theme not in ("box-world", "box-world neon", "box-world chapters"):
        theme = "box-world neon" if "neon" in theme else (
            "box-world chapters" if "chapter" in theme else "box-world")

    # Stable seed: Python's hash() is randomised per process, so the same job
    # used to produce a different visual seed on every render.
    seed = int(hashlib.sha256(f"{ep}-{slug}-{title}".encode("utf-8")).hexdigest()[:8], 16) % 100000

    log(f"{width}x{height}@{fps} | theme={theme} | lines={len(lines)} | gl={GL_BACKEND}")

    # ─── 1. voiceover ───────────────────────────────────────────
    voice_mp3 = tmp / "voice.mp3"
    words: list = []
    voice_name = "none"
    audio_src = job.get("audioFile")
    resolved_audio = _resolve_audio_file(audio_src) if audio_src else None

    if resolved_audio is not None:
        shutil.copyfile(resolved_audio, voice_mp3)
        voice_name = str(resolved_audio)
        log(f"using audioFile: {resolved_audio}")
    else:
        if audio_src:
            log(f"WARNING: audioFile '{audio_src}' not found — generating TTS instead")
        voice_req = str(job.get("voice") or os.getenv("TTS_VOICE") or FALLBACK_VOICES[0])
        rate = str(job.get("rate") or os.getenv("TTS_RATE", "+4%"))
        pitch = str(job.get("pitch") or "+0Hz")
        try:
            words, voice_name = asyncio.run(
                _tts(" ".join(lines), voice_req, voice_mp3, rate, pitch)
            )
            log(f"voice: {voice_name}")
        except Exception as ex:
            # edge-tts can be blocked/rate-limited. Fall back to silence so the
            # render still completes and the visuals can be reviewed.
            est = estimate_duration(" ".join(lines))
            log(f"WARNING: TTS failed ({ex}) — using {est:.1f}s silent track")
            synth_silent_audio(voice_mp3, est)
            voice_name = "silent-fallback"

    duration = audio_duration(voice_mp3)
    if duration <= 0:
        duration = 6.0
        log("WARNING: could not measure audio duration — using 6s")
    if duration > 65:
        log(f"WARNING: duration {duration:.1f}s > 65s, truncating")
        duration = 65.0

    if not words:
        words = approx_align(" ".join(lines), duration)
    log(f"audio {duration:.2f}s -> {int(round(duration * fps))} frames, {len(words)} words")

    # ─── 2. scene planner → props.json ───────────────────────────
    spec = {
        "lines": lines,
        "words": words,
        "duration": round(duration, 3),
        "fps": fps,
        "width": width,
        "height": height,
        "theme": theme,
        "title": title,
        "handle": handle,
        "cta": cta,
        "seed": seed,
        "captions": {
            "burn": bool(caps.get("burn", True)),
            "maxChars": int(caps.get("maxChars", 28)),
            "maxWords": int(caps.get("maxWords", 4)),
        },
        "audioSrc": "",
        "mixAudioInRemotion": False,
    }
    props_path = tmp / "props.json"
    props = run_planner(spec, props_path)

    # expose the voiceover to Remotion (optional in-render playback)
    public_dir = REMOTION_APP / "public"
    public_dir.mkdir(parents=True, exist_ok=True)
    public_voice = public_dir / f"_render_voice_{ep}.mp3"
    try:
        shutil.copyfile(voice_mp3, public_voice)
        props["audioSrc"] = public_voice.name
        props_path.write_text(json.dumps(props, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as ex:
        log(f"WARNING: could not stage audio into public/: {ex}")

    # ─── 3. SRT ──────────────────────────────────────────────────
    sys.path.insert(0, str(PROJECT_ROOT))
    try:
        from scene_planner import write_srt  # noqa: E402
        write_srt(props, srt)
    except Exception as ex:
        log(f"WARNING: SRT generation failed ({ex}) — writing plain scene SRT")
        with open(srt, "w", encoding="utf-8") as f:
            for i, sc in enumerate(props.get("scenes", []), 1):
                f.write(f"{i}\n{_srt_ts(sc['start'])} --> {_srt_ts(sc['end'])}\n{sc['text']}\n\n")
    if args.plan_only:
        log(f"plan-only mode — props written to {props_path}")
        try:
            public_voice.unlink()
        except OSError:
            pass
        return

    # ─── 4. render ───────────────────────────────────────────────
    check_remotion_installed()
    video_only = tmp / "video_only.mp4"

    scenes = props.get("scenes") or []
    total_frames = int(props.get("durationInFrames") or max(1, int(round(duration * fps))))
    if scenes:
        cover_frame = min(total_frames - 1, int(scenes[0].get("startFrame", 0)) + 26)
    else:
        cover_frame = 0

    if not args.cover_only:
        render_video(props_path, video_only)

    # ─── 5. cover ────────────────────────────────────────────────
    render_still(props_path, cover, max(0, cover_frame))

    if args.cover_only:
        log(f"cover-only mode — cover written to {cover}")
        try:
            public_voice.unlink()
        except OSError:
            pass
        return

    # ─── 6. music / sfx + mux ────────────────────────────────────
    use_music = bool(job.get("music", True))
    use_sfx = bool(job.get("sfx", True))
    music_wav = tmp / "music.wav"
    sfx_wav = tmp / "sfx.wav"
    if use_music:
        generate_smooth_music_wav(duration, music_wav, seed)
    if use_sfx:
        events = [{"start": sc.get("start", 0.0)} for sc in scenes[1:]]
        generate_soft_transition_sfx(events, duration, sfx_wav)

    mix_audio(video_only, voice_mp3, final, scenes,
              music_wav if use_music else None,
              sfx_wav if use_sfx else None)

    # ─── 7. metadata ─────────────────────────────────────────────
    meta = {
        "engine": "v9-3d-remotion-three",
        "episode": ep,
        "slug": slug,
        "title": title,
        "handle": handle,
        "duration": round(duration, 3),
        "frames": total_frames,
        "fps": fps,
        "width": width,
        "height": height,
        "theme": theme,
        "planner": props.get("planner", "fallback:keywords"),
        "voice": voice_name,
        "gl": GL_BACKEND,
        "video": str(final),
        "cover": str(cover),
        "srt": str(srt),
        "captions": len(props.get("captions") or []),
        "words": len(words),
        "scenes": [
            {
                "idx": sc.get("index", sc.get("id", i)),
                "template": sc.get("template"),
                "objectType": sc.get("objectType"),
                "camera": sc.get("camera"),
                "colorTheme": sc.get("colorTheme"),
                "mood": sc.get("mood"),
                "keyword": sc.get("keyword"),
                "number": sc.get("number"),
                "pair": sc.get("pair"),
                "start": round(float(sc.get("start", 0.0)), 2),
                "end": round(float(sc.get("end", 0.0)), 2),
                "text": str(sc.get("text", ""))[:90],
            }
            for i, sc in enumerate(scenes)
        ],
    }
    metaj.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    # ─── 8. cleanup ──────────────────────────────────────────────
    if os.getenv("KEEP_TMP", "0") != "1":
        for p in (voice_mp3, video_only, music_wav, sfx_wav):
            try:
                p.unlink()
            except OSError:
                pass
        try:
            public_voice.unlink()
        except OSError:
            pass
        for p in (props_path, tmp / "planner_spec.json"):
            try:
                p.unlink()
            except OSError:
                pass
        try:
            if not any(tmp.iterdir()):
                tmp.rmdir()
        except OSError:
            pass

    print("\n" + "=" * 56)
    print("  DONE   →", final)
    print("  COVER  →", cover)
    print("  SRT    →", srt)
    print("  META   →", metaj)
    print("=" * 56)


def _srt_ts(tt: float) -> str:
    ms = int(round(max(0.0, float(tt)) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def main() -> None:
    ap = argparse.ArgumentParser(
        description="The Maybe Loop — Video Engine v9 (Remotion + Three.js 3D explainers)",
    )
    ap.add_argument("job", help="Job JSON file")
    ap.add_argument("--plan-only", action="store_true",
                    help="Only run the scene planner (no Remotion render)")
    ap.add_argument("--cover-only", action="store_true",
                    help="Render only the cover image")
    ap.add_argument("--workers", type=int, default=None, help="(legacy) ignored")
    ap.add_argument("--ss", type=int, default=None, help="(legacy) ignored")
    args = ap.parse_args()

    job_path = Path(args.job)
    if not job_path.exists():
        alt = PROJECT_ROOT / args.job
        if alt.exists():
            job_path = alt
    job = json.loads(job_path.read_text(encoding="utf-8"))
    run(job, args)


if __name__ == "__main__":
    import multiprocessing as mp
    mp.freeze_support()
    main()
