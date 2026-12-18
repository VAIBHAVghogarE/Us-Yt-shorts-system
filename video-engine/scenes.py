#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║  PER-LINE SCENE MAPPER                                              ║
║  Maps each narration line → character pose + visual action + text   ║
║  So the character on screen matches what the TTS voice is saying.   ║
╚══════════════════════════════════════════════════════════════════════╝
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from typing import Optional

@dataclass
class Scene:
    idx: int
    text: str
    start: float
    end: float
    pose: str          # "stand", "walk", "look_left", "look_right", "point"
    look: str          # "center", "left", "right"
    step: float        # walk cycle offset
    big_text: str      # large keyword text to show on screen
    icon: Optional[str] = None  # object icon to show beside character

# keyword → pose mapping
POSE_MAP = [
    (["walk", "walking", "step", "stride"], "walk", "center", 0.0),
    (["look", "see", "watch", "notice", "spot"], "stand", "right", 0.0),
    (["left", "right"], "stand", "center", 0.0),
    (["point", "show", "here", "this"], "point", "center", 0.0),
    (["stop", "wait", "halt", "pause"], "stand", "center", 0.0),
]

def _detect_pose(text: str):
    tl = text.lower()
    for keywords, pose, look, step in POSE_MAP:
        for kw in keywords:
            if kw in tl:
                return pose, look, step
    return "stand", "center", 0.0

def _big_text(text: str) -> str:
    """Pick 1-2 big words to display as designed typography."""
    tl = text.lower()
    # prefer numbers / percents
    m = re.search(r"\d+(?:\.\d+)?\s?(?:%|percent|times|x|k|million|billion)", text)
    if m:
        return m.group(0).upper()
    # prefer short impactful words
    impact = ["danger", "careful", "stop", "look", "warning", "secret", "truth", "why", "how", "never", "always"]
    for w in impact:
        if w in tl:
            return w.upper()
    # fallback: longest meaningful word
    words = [w.strip(".,!?") for w in text.split() if len(w) > 5 and w.lower() not in {
        "there", "their", "about", "because", "through", "during", "before", "after", "while", "between"}]
    if words:
        return max(words, key=len).upper()[:12]
    return ""

def map_scenes(lines: list[str], word_times: list[dict], duration: float):
    """
    Convert flat narration lines + TTS word timings into Scene list.
    Each line gets roughly equal time unless word timings say otherwise.
    """
    n = len(lines)
    if n == 0:
        return []
    seg = duration / n
    scenes = []
    wi = 0  # word index cursor
    for i, text in enumerate(lines):
        start = i * seg
        end = min((i + 1) * seg, duration)
        # try to align with actual word timings
        if word_times:
            # find first word whose start >= line start
            while wi < len(word_times) and word_times[wi]["start"] < start:
                wi += 1
            if wi < len(word_times):
                start = word_times[wi]["start"]
            # end at next line's start or word end
            end = min(end, duration)
        pose, look, step = _detect_pose(text)
        big = _big_text(text)
        scenes.append(Scene(
            idx=i, text=text, start=start, end=end,
            pose=pose, look=look, step=step, big_text=big,
        ))
    return scenes

if __name__ == "__main__":
    lines = [
        "You are walking on the road and something catches your eye.",
        "You have to look left and right before crossing.",
        "This is why you should always be careful near traffic.",
    ]
    words = [
        {"word": "You", "start": 0.0, "end": 0.4},
        {"word": "are", "start": 0.4, "end": 0.7},
        {"word": "walking", "start": 0.7, "end": 1.1},
        {"word": "on", "start": 1.1, "end": 1.3},
        {"word": "the", "start": 1.3, "end": 1.5},
        {"word": "road", "start": 1.5, "end": 1.8},
        {"word": "You", "start": 2.0, "end": 2.3},
        {"word": "have", "start": 2.3, "end": 2.6},
        {"word": "to", "start": 2.6, "end": 2.8},
        {"word": "look", "start": 2.8, "end": 3.1},
        {"word": "left", "start": 3.1, "end": 3.4},
        {"word": "and", "start": 3.4, "end": 3.6},
        {"word": "right", "start": 3.6, "end": 3.9},
    ]
    scs = map_scenes(lines, words, 6.0)
    for s in scs:
        print(f"[{s.idx}] {s.pose:10s} look={s.look:7s} big={s.big_text:12s} :: {s.text[:40]}")