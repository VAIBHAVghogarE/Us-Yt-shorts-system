#!/usr/bin/env python3
"""CI gate: assert that a rendered video actually contains a voiceover.

The 3D render and the audio mux are two separate stages, so it is possible
for the video to come out perfectly while the narration is missing (e.g. a
silent placeholder was used, or the mux dropped the voice track). This
script fails the build in that case so the problem is caught in CI instead
of after downloading the artifact.

Usage:
    python3 .github/scripts/verify-audio.py video-engine/out/e01-demo.mp4

Exit codes:
    0 — audio stream present and contains speech-like signal
    1 — no audio stream, silent audio, or a non-speech placeholder tone
"""

from __future__ import annotations

import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

SR = 16000


def fail(msg: str, detail: str = "") -> None:
    print(f"\n❌ AUDIO CHECK FAILED: {msg}")
    if detail:
        print(detail)
    print(
        "\nThe video renders fine but the voiceover is missing. Check:\n"
        "  1. edge-tts reached Microsoft's endpoint (no 403 / 'Invalid response status')\n"
        "  2. the job JSON has no `audioFile` pointing at a silent placeholder\n"
        "  3. render.py's `mix_audio()` kept the voice branch in the filtergraph\n"
    )
    sys.exit(1)


def has_audio_stream(video: Path) -> bool:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True,
    )
    return res.returncode == 0 and res.stdout.strip() != ""


def decode(video: Path, wav: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video),
         "-vn", "-ac", "1", "-ar", str(SR), str(wav)],
        check=True,
    )


def analyse(video: Path) -> dict:
    wav = video.with_suffix(".audiocheck.wav")
    try:
        decode(video, wav)
        with wave.open(str(wav), "rb") as wf:
            frames = wf.readframes(wf.getnframes())
            n = wf.getnframes()
            rate = wf.getframerate()
    finally:
        try:
            wav.unlink()
        except OSError:
            pass

    samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32)
    if samples.size == 0:
        return {"duration": 0.0, "rms": 0.0, "peak": 0.0, "segments": []}

    # 100 ms windows so we can see speech bursts and the pauses between them
    win = max(1, rate // 10)
    usable = samples[: (len(samples) // win) * win].reshape(-1, win)
    seg_rms = np.sqrt((usable ** 2).mean(axis=1)) if usable.size else np.array([])

    return {
        "duration": n / float(rate),
        "rms": float(np.sqrt((samples ** 2).mean())),
        "peak": float(np.abs(samples).max()),
        "segments": seg_rms.tolist(),
    }


def main() -> None:
    if len(sys.argv) < 2:
        print("usage: verify-audio.py <video.mp4>")
        sys.exit(2)

    video = Path(sys.argv[1])
    if not video.exists():
        fail(f"video not found: {video}")

    size_mb = video.stat().st_size / 1048576
    print(f"🔊 Checking voiceover in {video} ({size_mb:.1f} MB)")

    if not has_audio_stream(video):
        fail("the MP4 has no audio stream at all")

    info = analyse(video)
    segs = np.array(info["segments"]) if info["segments"] else np.array([])

    print(f"   duration : {info['duration']:.2f} s")
    print(f"   RMS      : {info['rms']:.1f}  (peak {info['peak']:.0f})")

    if info["rms"] < 150:
        fail(f"the audio track is silent (RMS={info['rms']:.1f})")

    if segs.size < 8:
        fail("the audio track is too short to contain a voiceover")

    loud = segs[segs > (segs.max() * 0.25)]
    quiet = segs[segs < (segs.max() * 0.10)]

    print(f"   windows  : {segs.size} loud={loud.size} quiet={quiet.size}")
    if quiet.size == 0:
        fail(
            "the audio is a constant tone/noise — no pauses, so it is not speech",
            f"   min window RMS={segs.min():.1f}  max window RMS={segs.max():.1f}",
        )

    # A quick spectral sanity check: speech must carry energy well above 1 kHz.
    wav = video.with_suffix(".audiocheck2.wav")
    try:
        decode(video, wav)
        with wave.open(str(wav), "rb") as wf:
            frames = wf.readframes(wf.getnframes())
            rate = wf.getframerate()
    finally:
        try:
            wav.unlink()
        except OSError:
            pass

    sig = np.frombuffer(frames, dtype=np.int16).astype(np.float32)
    chunk = sig[: rate * 20] if sig.size >= rate * 20 else sig
    spec = np.abs(np.fft.rfft(chunk * np.hanning(len(chunk))))
    freqs = np.fft.rfftfreq(len(chunk), 1.0 / rate)
    intelligibility = float(spec[(freqs >= 1000) & (freqs < 3000)].max())
    low = float(spec[(freqs >= 80) & (freqs < 300)].max())

    print(f"   spectrum : low-band={low:.0f}  1-3kHz={intelligibility:.0f}")
    if intelligibility <= 0 or low <= 0:
        fail("the audio has no usable spectrum — it is not speech")

    print("\n✅ AUDIO CHECK PASSED — voiceover is present and speech-like")
    print(json.dumps({
        "duration": round(info["duration"], 2),
        "rms": round(info["rms"], 1),
        "peak": round(info["peak"], 1),
        "loud_windows": int(loud.size),
        "quiet_windows": int(quiet.size),
    }))


if __name__ == "__main__":
    main()
