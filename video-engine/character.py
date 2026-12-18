#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║  CHARACTER SPRITE GENERATOR — procedural animated character         ║
║  No external assets — pure PIL shapes, works offline on GitHub CI   ║
║  Poses: stand, walk (4 frames), look_left, look_right, point       ║
╚══════════════════════════════════════════════════════════════════════╝
"""
from __future__ import annotations
import math
from PIL import Image, ImageDraw

SKIN = (245, 220, 190, 255)
SKIN_D = (210, 185, 155, 255)
HAIR = (40, 30, 30, 255)
SHIRT = (70, 130, 220, 255)
SHIRT_D = (50, 100, 180, 255)
PANTS = (60, 60, 90, 255)
SHOES = (40, 40, 40, 255)
EYE = (20, 20, 25, 255)

# size = height of sprite in design px (1080x1920 design space)
def _head(d, cx, cy, r, pose="stand", look="center"):
    """Draw head with hair and eyes."""
    # neck
    d.rectangle((cx - r * 0.3, cy + r * 0.9, cx + r * 0.3, cy + r * 1.25), fill=SKIN)
    # head
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=SKIN)
    # hair
    d.arc((cx - r * 1.05, cy - r * 1.15, cx + r * 1.05, cy - r * 0.1), 180, 360, fill=HAIR, width=max(2, int(r * 0.14)))
    # eyes
    ex = cx + (0 if look == "center" else (-r * 0.25 if look == "left" else r * 0.25))
    ey = cy - r * 0.15
    d.ellipse((ex - r * 0.22, ey - r * 0.22, ex + r * 0.22, ey + r * 0.22), fill=EYE)
    d.ellipse((cx - ex + cx - r * 0.22, ey - r * 0.22, cx - ex + cx + r * 0.22, ey + r * 0.22), fill=EYE)
    # mouth
    d.arc((cx - r * 0.18, cy + r * 0.15, cx + r * 0.18, cy + r * 0.45), 0, 180, fill=(180, 120, 100, 255), width=max(2, int(r * 0.08)))

def _body(d, cx, cy, r, pose="stand"):
    """Draw torso + arms."""
    # torso
    d.rounded_rectangle((cx - r * 0.9, cy + r * 1.1, cx + r * 0.9, cy + r * 2.9), radius=r * 0.15, fill=SHIRT)
    # arms
    if pose == "stand":
        d.rectangle((cx - r * 1.35, cy + r * 1.4, cx - r * 0.9, cy + r * 2.6), fill=SHIRT)
        d.rectangle((cx + r * 0.9, cy + r * 1.4, cx + r * 1.35, cy + r * 2.6), fill=SHIRT)
    elif pose == "point":
        d.rectangle((cx - r * 1.35, cy + r * 1.4, cx - r * 0.9, cy + r * 2.6), fill=SHIRT)
        d.rectangle((cx + r * 0.9, cy + r * 1.4, cx + r * 1.35, cy + r * 2.2), fill=SHIRT)
        d.rectangle((cx + r * 1.3, cy + r * 2.2, cx + r * 1.9, cy + r * 2.6), fill=SKIN)  # pointing arm
    elif pose == "look_left":
        d.rectangle((cx - r * 1.35, cy + r * 1.4, cx - r * 0.9, cy + r * 2.6), fill=SHIRT)
        d.rectangle((cx + r * 0.9, cy + r * 1.4, cx + r * 1.35, cy + r * 2.6), fill=SHIRT)
    elif pose == "look_right":
        d.rectangle((cx - r * 1.35, cy + r * 1.4, cx - r * 0.9, cy + r * 2.6), fill=SHIRT)
        d.rectangle((cx + r * 0.9, cy + r * 1.4, cx + r * 1.35, cy + r * 2.6), fill=SHIRT)

def _legs(d, cx, cy, r, pose="stand", step=0.0):
    """Draw legs + shoes, step animates walking."""
    lx = cx - r * 0.55 + step * r * 0.5
    rx_ = cx + r * 0.55 - step * r * 0.5
    d.rectangle((lx - r * 0.35, cy + r * 2.9, lx + r * 0.35, cy + r * 4.4), fill=PANTS)
    d.rectangle((rx_ - r * 0.35, cy + r * 2.9, rx_ + r * 0.35, cy + r * 4.4), fill=PANTS)
    # shoes
    d.rectangle((lx - r * 0.45, cy + r * 4.4, lx + r * 0.45, cy + r * 4.85), fill=SHOES)
    d.rectangle((rx_ - r * 0.45, cy + r * 4.4, rx_ + r * 0.45, cy + r * 4.85), fill=SHOES)

def character(pose="stand", look="center", step=0.0, size=340):
    """Return RGBA sprite for a character pose."""
    s = max(120, int(size))
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    cx, cy = s / 2, s * 0.52
    r = s * 0.16
    _head(d, cx, cy, r, pose, look)
    _body(d, cx, cy, r, pose)
    _legs(d, cx, cy, r, pose, step)
    return img

def walk_cycle(size=340):
    """4-frame walking animation sprites."""
    return [
        character("stand", "center", -0.25, size),
        character("stand", "center", 0.25, size),
        character("stand", "center", -0.25, size),
        character("stand", "center", 0.25, size),
    ]

def poses(size=340):
    """All poses dict."""
    return {
        "stand": character("stand", "center", 0.0, size),
        "walk": walk_cycle(size),
        "look_left": character("stand", "left", 0.0, size),
        "look_right": character("stand", "right", 0.0, size),
        "point": character("point", "center", 0.0, size),
    }

if __name__ == "__main__":
    import os
    os.makedirs("/tmp/char_test", exist_ok=True)
    p = poses(340)
    p["stand"].save("/tmp/char_test/stand.png")
    for i, f in enumerate(p["walk"]):
        f.save(f"/tmp/char_test/walk_{i}.png")
    p["look_left"].save("/tmp/char_test/look_left.png")
    p["look_right"].save("/tmp/char_test/look_right.png")
    p["point"].save("/tmp/char_test/point.png")
    print("Saved character sprites to /tmp/char_test/")