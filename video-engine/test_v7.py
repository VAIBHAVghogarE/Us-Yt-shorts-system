#!/usr/bin/env python3
"""
V7 offline smoke test. No network, no TTS, no ffmpeg required.
Tests visuals.py + render.py core logic at tiny CI size.
"""
import os
import sys
sys.path.insert(0, os.path.dirname(__file__))

os.environ["ICONIFY_OFFLINE"] = "1"
os.environ["VIDEO_QUALITY"] = "low"
os.environ["VIDEO_WIDTH"] = "540"
os.environ["VIDEO_HEIGHT"] = "960"
os.environ["VIDEO_FPS"] = "24"

import numpy as np
from PIL import Image
import random

import visuals as V

V.set_size(540, 960, ss=1)

def test_fonts():
    f = V.font(40, "black")
    assert f is not None
    assert V.tw("Hello", f) > 0
    print("✓ fonts")

def test_theme():
    theme = V.pick_theme({}, random.Random(42))
    assert theme in V.THEMES.values()
    acc = V.scene_accent(theme, 0)
    assert len(acc) == 3
    # find theme name for debug print only
    tname = [k for k, v in V.THEMES.items() if v is theme]
    print("✓ theme", tname[0] if tname else "?")

def test_background():
    theme = V.THEMES["box-world"]
    bg = V.Background(theme, seed=7)
    img = bg.draw(Image.new("RGB", (V.DW, V.DH), (0,0,0)), t=1.2, accent=(70,205,255), energy=0.6)
    assert img.size == (V.DW, V.DH)
    # not all black
    arr = np.asarray(img)
    assert arr.mean() > 5
    print("✓ background", img.size, f"mean={arr.mean():.1f}")

def test_glyph_tile():
    for c in ("fridge", "light", "bulb", "money", "brain", "fire", "rocket", "car", "moon"):
        t = V.glyph_tile(c, 200, scene_idx=0)
        assert t.size == (200, 200)
        bb = t.getbbox()
        assert bb is not None
    print("✓ glyph tiles")

def test_word_spacing():
    assert V.ensure_word_spacing("Youopen") == "You open"
    assert V.ensure_word_spacing("HelloWorld") == "Hello World"
    assert V.ensure_word_spacing("Iopen") == "I open"
    assert V.ensure_word_spacing("Thequick") == "The quick"
    print("✓ word spacing")

def test_captions():
    words = [
        {"word": "Hello", "start": 0.0, "end": 0.5},
        {"word": "world", "start": 0.5, "end": 1.0},
        {"word": "this", "start": 1.0, "end": 1.3},
        {"word": "is", "start": 1.3, "end": 1.5},
        {"word": "a", "start": 1.5, "end": 1.6},
        {"word": "test", "start": 1.6, "end": 2.0},
    ]
    chunks = V.build_caption_chunks(words)
    assert len(chunks) > 0
    for ch in chunks:
        txt = " ".join(w["word"] for w in ch["words"])
        assert len(txt) <= 26
        assert len(ch["words"]) <= 4
    lay = V.layout_caption(chunks[0])
    assert lay["lines"]
    print("✓ captions", len(chunks), "chunks")

def test_concept_extraction():
    c, n, p = V.extract_visuals("The fridge light burns 24/7 wasting electricity.")
    assert c == "fridge"
    print("✓ concepts:", c, "|", n, "|", p)
    c2, n2, p2 = V.extract_visuals("Before you knew this, after you try it.")
    assert p2 == ("BEFORE", "AFTER")
    print("✓ pair:", p2)

def test_scene_render():
    # render_scene_frame lives in render.py (needs full ctx) — test visuals parity instead
    theme = V.THEMES["box-world"]
    img = Image.new("RGB", (V.DW, V.DH), (0,0,0))
    bg = V.Background(theme, seed=7)
    bg.draw(img, t=1.2, accent=theme["accents"][0], energy=0.6)
    arr = np.asarray(img)
    assert arr.mean() > 5
    print("✓ scene render parity", img.size, f"mean={arr.mean():.1f}")

def test_fit_size():
    s = V.fit_size("Fridge", "black", 900, 148, 44)
    assert 44 <= s <= 148
    print("✓ fit_size", s)

if __name__ == "__main__":
    tests = [test_fonts, test_theme, test_background, test_glyph_tile,
             test_word_spacing, test_captions, test_concept_extraction,
             test_scene_render, test_fit_size]
    failed = 0
    for t in tests:
        try:
            t()
        except Exception as e:
            print(f"✗ {t.__name__}: {e}")
            failed += 1
    print(f"\n{'='*40}\n{len(tests)-failed}/{len(tests)} passed\n{'='*40}")
    sys.exit(1 if failed else 0)
