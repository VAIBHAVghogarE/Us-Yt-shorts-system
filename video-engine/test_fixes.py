#!/usr/bin/env python3
"""
Test script to verify video engine fixes work correctly.
Run with: python3 test_fixes.py
"""
import os
import sys

# Enable offline mode for testing
os.environ["ICONIFY_OFFLINE"] = "1"
os.environ["VIDEO_QUALITY"] = "low"
os.environ["VIDEO_WIDTH"] = "540"
os.environ["VIDEO_HEIGHT"] = "960"
os.environ["VIDEO_FPS"] = "24"

# Add video-engine to path
sys.path.insert(0, os.path.dirname(__file__))

def test_imports():
    """Test that all modules import correctly."""
    print("Testing imports...")
    import render
    import visual_generator
    print("✓ Imports OK")

def test_font_loading():
    """Test font loading works."""
    print("Testing font loading...")
    import render
    f = render.font(24, True)
    assert f is not None
    print("✓ Font loading OK")

def test_theme_picking():
    """Test theme picking works."""
    print("Testing theme picking...")
    import render
    import random
    theme = render.pick_theme({}, random.Random(42))
    assert theme["name"] in render.THEMES
    print(f"✓ Theme picking OK: {theme['name']}")

def test_background_generation():
    """Test background generation (no network)."""
    print("Testing background generation...")
    import visual_generator as vg
    from render import THEMES
    
    theme = THEMES['box-world']
    bg = vg.create_animated_background(theme, 0, 42)
    assert bg.size == (vg.TARGET_W, vg.TARGET_H)
    print(f"✓ Background generation OK: {bg.size}")

def test_ken_burns():
    """Test Ken Burns animation."""
    print("Testing Ken Burns animation...")
    import visual_generator as vg
    from render import THEMES
    
    theme = THEMES['box-world']
    bg = vg.create_animated_background(theme, 0, 42)
    result = vg.apply_ken_burns_animation(bg, 0.5, 0, 42)
    assert result.size == (vg.TARGET_W, vg.TARGET_H)
    print(f"✓ Ken Burns OK: {result.size}")

def test_word_spacing():
    """Test word spacing fix."""
    print("Testing word spacing...")
    import visual_generator as vg
    
    assert vg.ensure_word_spacing('Youopen') == 'You open'
    assert vg.ensure_word_spacing('HelloWorld') == 'Hello World'
    assert vg.ensure_word_spacing('hello.world') == 'hello. world'
    assert vg.ensure_word_spacing("don't") == "don't"
    print("✓ Word spacing OK")

def test_scene_generation():
    """Test full scene generation (offline mode)."""
    print("Testing scene generation...")
    import visual_generator as vg
    from render import THEMES
    
    theme = THEMES['box-world']
    scenes = vg.generate_all_scene_visuals(
        ['Test scene with fridge', 'Another scene with phone'],
        theme, 42, 540, 960
    )
    assert len(scenes) == 2
    assert all(s.size == (540, 960) for s in scenes)
    print(f"✓ Scene generation OK: {len(scenes)} scenes")

def test_caption_chunks():
    """Test caption chunk building."""
    print("Testing caption chunks...")
    import visual_generator as vg
    
    words = [
        {"word": "Hello", "start": 0.0, "end": 0.5},
        {"word": "world", "start": 0.5, "end": 1.0},
        {"word": "this", "start": 1.0, "end": 1.3},
        {"word": "is", "start": 1.3, "end": 1.5},
        {"word": "a", "start": 1.5, "end": 1.6},
        {"word": "test", "start": 1.6, "end": 2.0},
    ]
    chunks = vg.build_caption_chunks_fixed(words, max_chars=28, max_words=4)
    assert len(chunks) > 0
    for chunk in chunks:
        text = " ".join(w["word"] for w in chunk["words"])
        assert len(text) <= 28
        assert len(chunk["words"]) <= 4
    print(f"✓ Caption chunks OK: {len(chunks)} chunks")

def test_render_pipeline():
    """Test the render pipeline initialization."""
    print("Testing render pipeline...")
    import render
    
    # Create a minimal context
    ctx = {
        "w": 540, "h": 960, "ss": 1, "fps": 24,
        "theme": render.THEMES['box-world'], "mood": "curious",
        "title": "Test", "handle": "@test",
        "cta": True, "burn": True, "total": 10,
        "env": [0.1]*10, "envv": [0.1]*10,
        "fw": [0]*10, "speak": [1]*10,
        "blink": bytes([0]*10), "punch": [0.0]*10, "cume": [1.0]*10,
        "words": [{"word": "test", "start": 0, "end": 1}],
        "scenes": [{"idx": 0, "text": "test", "start": 0, "end": 1, "bg_seed": 42, "layout": "hero"}],
        "caption_chunks": [{"words": [{"word": "test", "start": 0, "end": 1}], "start": 0, "end": 1, "show_end": 1}],
    }
    
    render._init_worker(ctx)
    frame_data = render.render_frame(0)
    assert len(frame_data) > 0
    print("✓ Render pipeline OK")

def main():
    """Run all tests."""
    print("=" * 50)
    print("VIDEO ENGINE FIXES TEST SUITE")
    print("=" * 50)
    
    tests = [
        test_imports,
        test_font_loading,
        test_theme_picking,
        test_background_generation,
        test_ken_burns,
        test_word_spacing,
        test_scene_generation,
        test_caption_chunks,
        test_render_pipeline,
    ]
    
    passed = 0
    failed = 0
    
    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            print(f"✗ FAILED: {test.__name__}: {e}")
            failed += 1
    
    print("=" * 50)
    print(f"Results: {passed} passed, {failed} failed")
    print("=" * 50)
    
    if failed > 0:
        sys.exit(1)
    else:
        print("All tests passed! ✓")
        sys.exit(0)

if __name__ == "__main__":
    main()