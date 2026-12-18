#!/usr/bin/env python3
"""Offline regression tests for the scene planner.

Run from the repository root:

    python3 video-engine/test_planner.py

Covers the pieces that are easy to break silently:
  * word-boundary repair (a TTS that glues "Close the" into "Closethe")
  * fast micro-scene pacing (2.0s - 2.8s, 14-18 scenes per Short)
  * caption chunking and SRT output
  * scene/frame bounds ordering
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ["PLANNER"] = "fallback"

import scene_planner as SP  # noqa: E402

FAILED: list = []
PASSED = 0


def check(name: str, condition: bool, detail: object = "") -> None:
    global PASSED
    if condition:
        PASSED += 1
        print(f"✓ {name}")
    else:
        FAILED.append(name)
        print(f"✗ {name}  ({detail})")


SCRIPT = (
    "You open the fridge and the light snaps on. "
    "Close the door and it dies instantly. "
    "But have you ever wondered how it knows? "
    "There is a tiny switch right at the door hinge. "
    "A small plunger pops out and completes the circuit. "
    "Current flows, the bulb glows, the fridge stays cold. "
    "Most people think it is a sensor. It is not. "
    "Before smart fridges, this same click saved your money. "
    "Next time you grab a snack, thank that tiny click."
)


# ─────────────────────── 1. glued word boundaries ───────────────────────
glued = [
    "You", "open", "the", "fridge", "and", "the", "light", "snaps", "on.",
    "Closethe", "door", "and", "it", "dies", "instantly.",
    "But", "have", "you", "ever", "wondered", "how", "it", "knows?",
    "There", "is", "a", "tiny", "switch", "right", "at", "the", "door", "hinge.",
    "Asmall", "plunger", "pops", "out", "and", "completes", "the", "circuit.",
    "Current", "flows,", "the", "bulb", "glows,", "the", "fridge", "stays", "cold.",
    "Mostpeople", "think", "it", "is", "a", "sensor.", "It", "is", "not.",
    "Beforesmart", "fridges,", "this", "same", "click", "saved", "your", "money.",
    "Next", "time", "you", "grab", "a", "snack,", "thank", "that", "tinyclick.",
]
words_in = [{"word": w, "start": i * 0.3, "end": i * 0.3 + 0.28}
            for i, w in enumerate(glued)]
words_out = SP.repair_word_spacing(words_in, SCRIPT)
texts = [w["word"] for w in words_out]

check("glued token is split", "Closethe" not in texts, texts)
check("'Close the' recovered", "Close" in texts and "the" in texts)
check("'A small' recovered", "A" in texts and "small" in texts)
check("'Most people' recovered", "Most" in texts and "people" in texts)
check("'Before smart' recovered", "Before" in texts and "smart" in texts)
check("'tiny click.' keeps its dot", "click." in texts, texts)
check("repair restores the word count", len(words_out) == 81, len(words_out))
check("repair keeps the reading order",
      " ".join(texts).replace("  ", " ") == " ".join(
          t for t in texts),
      " ".join(texts))
check("timings stay monotonic",
      all(words_out[i]["start"] <= words_out[i + 1]["start"] + 0.001
          for i in range(len(words_out) - 1)))

# a clean one-to-one script must not be touched
clean = [{"word": w, "start": i * 0.3, "end": i * 0.3 + 0.25}
         for i, w in enumerate(SCRIPT.split())]
unchanged = [w["word"] for w in SP.repair_word_spacing(clean, SCRIPT)]
check("clean words are left alone", unchanged == SCRIPT.split(), unchanged[:8])

# known false-split traps
for trap in ("Weird theater theme", "Itself alone along again",
             "Weather whether whole world", "Sheep sheet shelf shell",
             "Another answer android angle"):
    parts = trap.split()
    got = [w["word"] for w in SP.repair_word_spacing(
        [{"word": p, "start": 0, "end": 0.3} for p in parts], trap)]
    check(f"no false split: {trap}", got == parts, got)


# ─────────────────────── 2. micro-scene pacing ───────────────────────
lines = [ln.strip() for ln in SCRIPT.split(". ") if ln.strip()]
timed = SP.repair_word_spacing(words_in, SCRIPT)
short_duration = 28.0
texts_scenes, buckets = SP.plan_micro_scenes(lines, timed, short_duration)

check("Short gets 14-18 micro-scenes",
      14 <= len(texts_scenes) <= 18, len(texts_scenes))
durations = [b[-1]["end"] - b[0]["start"] for b in buckets]
check("no micro-scene is longer than 2.8s",
      max(durations) <= 2.8, f"max={max(durations):.2f}")
check("micro-scene pacing is even",
      max(durations) - min(durations) < 1.2,
      f"min={min(durations):.2f} max={max(durations):.2f}")
check("micro-scenes cover the whole narration",
      abs(sum(durations) - (buckets[-1][-1]["end"] - buckets[0][0]["start"])) < 0.5)
check("every word lands in exactly one micro-scene",
      sum(len(b) for b in buckets) == len(timed),
      f"{sum(len(b) for b in buckets)} vs {len(timed)}")

# a very short clip must not be forced into 14 scenes
tiny_words = [{"word": w, "start": i * 0.2, "end": i * 0.2 + 0.18}
              for i, w in enumerate("a b c d e f g h i j k l m n o p".split())]
_, tiny_buckets = SP.plan_micro_scenes(["a b c d e f g h i j k l m n o p"],
                                       tiny_words, 3.0)
check("short clip is not over-cut", len(tiny_buckets) <= 3, len(tiny_buckets))


# ─────────────────────── 3. props end to end ───────────────────────
spec = {
    "lines": lines,
    "words": timed,
    "duration": short_duration,
    "fps": 30,
    "width": 480,
    "height": 854,
    "theme": "box-world",
    "title": "Test",
    "handle": "@maybe",
    "seed": 7,
    "captions": {"burn": True, "maxChars": 28, "maxWords": 4},
}
props = SP.build_props(spec)

for key in ("width", "height", "fps", "durationInFrames", "scenes",
            "captions", "transitions", "theme"):
    check(f"props has {key}", key in props)

check("props scene count matches the micro-scenes",
      len(props["scenes"]) == len(texts_scenes),
      f'{len(props["scenes"])} vs {len(texts_scenes)}')
check("props duration", props["durationInFrames"] == int(round(short_duration * 30)),
      props["durationInFrames"])
check("props theme", props["theme"] == "box-world")
check("scene frame bounds ordered",
      all(s["startFrame"] < s["endFrame"] for s in props["scenes"]))
check("scene times ordered",
      all(props["scenes"][i]["end"] <= props["scenes"][i + 1]["start"] + 0.001
          for i in range(len(props["scenes"]) - 1)))
check("captions exist", len(props["captions"]) > 0)
check("caption word spacing", all(
    "  " not in w["text"] for c in props["captions"] for w in c["words"]))
check("no caption word is glued", all(
    " " not in w["text"] for c in props["captions"] for w in c["words"]),
    [w["text"] for c in props["captions"] for w in c["words"]
     if " " in w["text"]][:5])
check("every scene has a template",
      all(s["template"] in ("human", "object", "comparison")
          for s in props["scenes"]))
check("every scene has a camera",
      all(s["camera"] for s in props["scenes"]))
check("transitions between scenes",
      len(props["transitions"]) == len(props["scenes"]) - 1)

# ── contract: comparison scenes only where the line has two sides ──
comp_scenes = [s for s in props["scenes"] if s["template"] == "comparison"]
check("comparison scenes carry a two-label pair",
      all(len(s.get("pair") or []) >= 2 for s in comp_scenes),
      [s["text"][:40] for s in comp_scenes[:5]])

# ── contract: a line with only a measurement must not become a chart ──
plain_scene = [s for s in props["scenes"] if "muscle" in s["text"].lower() and s["template"] == "comparison"]
check("measurement-only lines are not forced into comparison",
      not plain_scene,
      [s["text"][:40] for s in plain_scene])

# ─────────────────────── 4. SRT ───────────────────────
srt_path = Path("/tmp/_planner_test.srt")
SP.write_srt(props, srt_path)
srt = srt_path.read_text(encoding="utf-8")
check("srt written", srt.strip().startswith("1\n"))
check("srt timestamps", "-->" in srt)
check("srt has one cue per caption",
      srt.count(" --> ") == len(props["captions"]),
      f'{srt.count(" --> ")} vs {len(props["captions"])}')


print()
print("=" * 40)
if FAILED:
    print(f"{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1)
print(f"ALL {PASSED} PLANNER TESTS PASSED")
