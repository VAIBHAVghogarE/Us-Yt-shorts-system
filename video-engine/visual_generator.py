#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║  ICONIFY-BASED LITERAL SCENE VISUAL GENERATOR — v2.0               ║
║  Free 2D flat-vector icons → Full-screen 9:16 animated scenes      ║
╚══════════════════════════════════════════════════════════════════════╝
"""
from __future__ import annotations
import os
import re
import json
import hashlib
import math
import random
import urllib.request
import urllib.parse
from pathlib import Path
from typing import Any
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance
import io
import numpy as np

# ─────────────────────────── CONFIG ───────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent
CACHE_DIR = PROJECT_ROOT / ".cache"
ICON_CACHE = CACHE_DIR / "icons"
SCENE_CACHE = CACHE_DIR / "scenes"
ICON_CACHE.mkdir(parents=True, exist_ok=True)
SCENE_CACHE.mkdir(parents=True, exist_ok=True)

WIDTH = 1080
HEIGHT = 1920

# Render target size (set by render.py via set_render_size so low-quality
# phone mode can render smaller frames without breaking Ken Burns crops).
TARGET_W = 1080
TARGET_H = 1920

# Offline mode: set ICONIFY_OFFLINE=1 to skip network calls (use built-in fallbacks)
ICONIFY_OFFLINE = os.getenv("ICONIFY_OFFLINE", "0") == "1"
ICONIFY_TIMEOUT = int(os.getenv("ICONIFY_TIMEOUT", "8"))  # seconds

def set_render_size(w: int, h: int):
    """Update the render target size used for scene composition + Ken Burns crops."""
    global TARGET_W, TARGET_H
    TARGET_W = max(2, int(w))
    TARGET_H = max(2, int(h))
    _KB_SCALED_CACHE.clear()

# Iconify API endpoints
ICONIFY_SEARCH_URL = "https://api.iconify.design/search"
ICONIFY_DOWNLOAD_URL = "https://api.iconify.design"

# Preferred icon sets (flat, clean, 2D style)
PREFERRED_PREFIXES = ["noto", "fluent-emoji-flat", "twemoji", "mdi", "mdi-light", "carbon", "tabler", "lucide", "heroicons", "phosphor", "icon-park", "fluent-emoji-high-contrast"]

# Built-in fallback icons (simple geometric shapes) for offline mode
# These are generated programmatically - no network needed
FALLBACK_ICONS = {
    "default": ["circle", "square", "triangle"],
    "fridge": ["square", "rectangle"],
    "refrigerator": ["square", "rectangle"],
    "microwave": ["square", "rectangle"],
    "phone": ["rectangle", "circle"],
    "smartphone": ["rectangle", "circle"],
    "light": ["circle", "triangle"],
    "bulb": ["circle", "triangle"],
    "lamp": ["rectangle", "circle"],
    "computer": ["rectangle", "square"],
    "laptop": ["rectangle", "square"],
    "tv": ["rectangle", "square"],
    "car": ["rectangle", "circle"],
    "bus": ["rectangle", "square"],
    "train": ["rectangle", "rectangle"],
    "plane": ["triangle", "rectangle"],
    "bike": ["circle", "circle"],
    "bicycle": ["circle", "circle"],
    "walk": ["triangle", "rectangle"],
    "run": ["triangle", "rectangle"],
    "cook": ["circle", "rectangle"],
    "eat": ["circle", "triangle"],
    "drink": ["cylinder", "circle"],
    "sleep": ["moon", "rectangle"],
    "wake": ["sun", "circle"],
    "home": ["house", "square"],
    "house": ["house", "square"],
    "door": ["rectangle", "square"],
    "window": ["square", "square"],
    "bed": ["rectangle", "rectangle"],
    "chair": ["square", "rectangle"],
    "table": ["rectangle", "rectangle"],
    "book": ["rectangle", "square"],
    "pen": ["line", "triangle"],
    "pencil": ["line", "triangle"],
    "paper": ["rectangle", "square"],
    "document": ["rectangle", "square"],
    "folder": ["rectangle", "rectangle"],
    "key": ["circle", "line"],
    "lock": ["square", "circle"],
    "unlock": ["square", "circle"],
    "open": ["square", "line"],
    "close": ["x", "square"],
    "search": ["circle", "line"],
    "find": ["circle", "line"],
    "settings": ["gear", "circle"],
    "gear": ["gear", "circle"],
    "menu": ["line", "line", "line"],
    "heart": ["heart", "circle"],
    "star": ["star", "circle"],
    "check": ["check", "circle"],
    "x": ["x", "circle"],
    "plus": ["plus", "circle"],
    "minus": ["minus", "circle"],
    "arrow": ["arrow", "line"],
    "up": ["arrow-up", "triangle"],
    "down": ["arrow-down", "triangle"],
    "left": ["arrow-left", "triangle"],
    "right": ["arrow-right", "triangle"],
    "play": ["play", "triangle"],
    "pause": ["pause", "rectangle"],
    "stop": ["stop", "square"],
    "record": ["record", "circle"],
    "camera": ["rectangle", "circle"],
    "photo": ["rectangle", "square"],
    "video": ["rectangle", "triangle"],
    "music": ["note", "circle"],
    "note": ["note", "line"],
    "sound": ["speaker", "wave"],
    "volume": ["speaker", "wave"],
    "mute": ["speaker-off", "x"],
    "wifi": ["wave", "wave", "wave"],
    "signal": ["wave", "wave", "wave"],
    "battery": ["rectangle", "line"],
    "charge": ["bolt", "rectangle"],
    "bolt": ["bolt", "triangle"],
    "fire": ["fire", "triangle"],
    "flame": ["fire", "triangle"],
    "water": ["drop", "wave"],
    "drop": ["drop", "circle"],
    "cloud": ["cloud", "circle"],
    "rain": ["cloud", "drop", "drop"],
    "snow": ["cloud", "star", "star"],
    "sun": ["sun", "circle"],
    "moon": ["moon", "circle"],
    "star": ["star", "circle"],
    "tree": ["triangle", "rectangle"],
    "flower": ["star", "circle"],
    "grass": ["line", "line", "line"],
    "mountain": ["triangle", "triangle"],
    "hill": ["triangle", "triangle"],
    "river": ["wave", "wave"],
    "ocean": ["wave", "wave", "wave"],
    "lake": ["ellipse", "wave"],
    "road": ["rectangle", "line"],
    "street": ["rectangle", "line"],
    "bridge": ["arch", "rectangle"],
    "tunnel": ["arch", "rectangle"],
    "building": ["rectangle", "rectangle"],
    "city": ["rectangle", "rectangle", "rectangle"],
    "office": ["rectangle", "square"],
    "shop": ["rectangle", "square"],
    "store": ["rectangle", "square"],
    "market": ["rectangle", "square"],
    "cart": ["rectangle", "circle", "circle"],
    "basket": ["ellipse", "rectangle"],
    "money": ["rectangle", "circle"],
    "dollar": ["rectangle", "line"],
    "coin": ["circle", "circle"],
    "wallet": ["rectangle", "square"],
    "bank": ["rectangle", "square"],
    "credit": ["rectangle", "square"],
    "card": ["rectangle", "square"],
    "time": ["circle", "line", "line"],
    "clock": ["circle", "line", "line"],
    "watch": ["circle", "rectangle"],
    "timer": ["circle", "line"],
    "alarm": ["circle", "bell"],
    "calendar": ["rectangle", "square"],
    "schedule": ["rectangle", "square"],
    "date": ["rectangle", "square"],
    "morning": ["sun", "circle"],
    "night": ["moon", "circle"],
    "evening": ["sun", "moon"],
    "brain": ["brain", "circle"],
    "mind": ["brain", "circle"],
    "thought": ["cloud", "circle"],
    "idea": ["bulb", "circle"],
    "lightbulb": ["bulb", "circle"],
    "neuron": ["circle", "line"],
    "synapse": ["circle", "line"],
    "signal": ["wave", "line"],
    "impulse": ["bolt", "line"],
    "electricity": ["bolt", "zigzag"],
    "power": ["bolt", "circle"],
    "energy": ["bolt", "circle"],
    "spark": ["star", "line"],
    "wire": ["line", "line"],
    "cable": ["line", "line"],
    "plug": ["line", "rectangle"],
    "outlet": ["square", "circle", "circle"],
    "switch": ["line", "circle"],
    "button": ["circle", "circle"],
    "screen": ["rectangle", "rectangle"],
    "display": ["rectangle", "rectangle"],
    "monitor": ["rectangle", "rectangle"],
    "keyboard": ["rectangle", "square", "square"],
    "mouse": ["ellipse", "line"],
    "headphone": ["circle", "line", "circle"],
    "earbud": ["circle", "circle"],
    "speaker": ["rectangle", "wave"],
    "mic": ["line", "circle"],
    "microphone": ["line", "circle"],
    "audio": ["wave", "speaker"],
    "notification": ["bell", "circle"],
    "alert": ["triangle", "exclamation"],
    "message": ["rectangle", "line"],
    "email": ["rectangle", "line"],
    "envelope": ["rectangle", "triangle"],
    "contact": ["person", "book"],
    "person": ["circle", "rectangle"],
    "people": ["circle", "circle", "circle"],
    "group": ["circle", "circle", "circle"],
    "team": ["circle", "circle", "circle"],
    "hand": ["rectangle", "line", "line", "line", "line"],
    "finger": ["line", "line"],
    "face": ["circle", "circle", "circle"],
    "eye": ["ellipse", "circle"],
    "ear": ["ellipse", "line"],
    "mouth": ["ellipse", "line"],
    "nose": ["triangle", "circle"],
    "hair": ["line", "line", "line"],
    "food": ["circle", "triangle"],
    "meal": ["circle", "rectangle"],
    "burger": ["circle", "circle", "circle"],
    "pizza": ["triangle", "circle"],
    "sandwich": ["square", "square"],
    "snack": ["circle", "rectangle"],
    "cookie": ["circle", "circle"],
    "chips": ["triangle", "triangle"],
    "bowl": ["ellipse", "circle"],
    "plate": ["circle", "circle"],
    "cup": ["cylinder", "line"],
    "mug": ["cylinder", "line"],
    "coffee": ["cylinder", "line"],
    "tea": ["cylinder", "line"],
    "water": ["drop", "cylinder"],
    "milk": ["rectangle", "line"],
    "juice": ["cylinder", "circle"],
    "wine": ["triangle", "line"],
    "beer": ["cylinder", "circle"],
    "pill": ["ellipse", "circle"],
    "medicine": ["ellipse", "circle"],
    "tablet": ["rectangle", "square"],
    "syringe": ["line", "triangle"],
    "dose": ["line", "triangle"],
    "doctor": ["cross", "circle"],
    "hospital": ["cross", "square"],
    "health": ["heart", "circle"],
    "heart": ["heart", "circle"],
    "fit": ["heart", "line"],
    "exercise": ["dumbbell", "line"],
    "workout": ["dumbbell", "line"],
    "gym": ["dumbbell", "square"],
    "dumbbell": ["line", "circle", "circle"],
    "weight": ["line", "circle", "circle"],
    "muscle": ["line", "curve"],
    "strong": ["muscle", "line"],
    "weak": ["line", "down"],
    "tired": ["moon", "zzz"],
    "rest": ["moon", "bed"],
    "dream": ["cloud", "star"],
    "nightmare": ["ghost", "star"],
    "science": ["flask", "atom"],
    "experiment": ["flask", "drop"],
    "lab": ["flask", "square"],
    "microscope": ["rectangle", "circle"],
    "test": ["flask", "check"],
    "tube": ["cylinder", "line"],
    "beaker": ["rectangle", "triangle"],
    "chemical": ["flask", "hazard"],
    "reaction": ["flash", "flask"],
    "atom": ["circle", "circle", "circle"],
    "molecule": ["circle", "line", "circle"],
    "dna": ["helix", "line"],
    "gene": ["helix", "line"],
    "cell": ["circle", "circle"],
    "organism": ["circle", "circle"],
    "evolution": ["arrow", "circle"],
    "physics": ["atom", "magnet"],
    "chemistry": ["flask", "atom"],
    "biology": ["dna", "cell"],
    "math": ["calculator", "function"],
    "calculate": ["calculator", "function"],
    "compute": ["cpu", "rectangle"],
    "server": ["rectangle", "rectangle"],
    "cloud": ["cloud", "circle"],
    "data": ["database", "circle"],
    "storage": ["cylinder", "rectangle"],
    "backup": ["cloud", "arrow-down"],
    "sync": ["arrow", "arrow"],
    "upload": ["arrow-up", "cloud"],
    "download": ["arrow-down", "cloud"],
    "stream": ["play", "wave"],
    "network": ["circle", "line", "circle"],
    "connection": ["link", "line"],
    "link": ["link", "line"],
    "chain": ["link", "link"],
    "bluetooth": ["bluetooth", "circle"],
    "internet": ["globe", "circle"],
    "web": ["globe", "circle"],
    "browser": ["rectangle", "globe"],
    "search": ["magnify", "circle"],
    "find": ["magnify", "circle"],
    "google": ["g", "circle"],
    "ai": ["brain", "robot"],
    "robot": ["rectangle", "circle", "circle"],
    "android": ["robot", "circle"],
    "algorithm": ["function", "line"],
    "code": ["brackets", "line"],
    "program": ["brackets", "rectangle"],
    "software": ["brackets", "rectangle"],
    "hardware": ["cpu", "chip"],
    "chip": ["square", "line", "line"],
    "processor": ["cpu", "square"],
    "cpu": ["square", "line", "line"],
    "memory": ["rectangle", "line"],
    "ram": ["rectangle", "line"],
    "gpu": ["square", "line"],
    "graphics": ["rectangle", "square"],
    "resolution": ["rectangle", "grid"],
    "pixel": ["square", "square"],
    "frame": ["rectangle", "rectangle"],
    "fps": ["timer", "number"],
    "render": ["export", "video"],
    "export": ["download", "arrow"],
    "import": ["upload", "arrow"],
    "save": ["floppy", "download"],
    "load": ["upload", "arrow"],
    "delete": ["trash", "x"],
    "remove": ["trash", "x"],
    "copy": ["copy", "rectangle"],
    "paste": ["clipboard", "rectangle"],
    "cut": ["scissors", "line"],
    "undo": ["arrow-left", "circle"],
    "redo": ["arrow-right", "circle"],
    "refresh": ["refresh", "circle"],
    "reload": ["refresh", "circle"],
    "preferences": ["sliders", "circle"],
    "options": ["sliders", "circle"],
    "sidebar": ["rectangle", "line"],
    "panel": ["rectangle", "line"],
    "window": ["rectangle", "rectangle"],
    "tab": ["rectangle", "rectangle"],
    "bar": ["rectangle", "rectangle"],
    "progress": ["rectangle", "rectangle"],
    "loading": ["spinner", "circle"],
    "spinner": ["spinner", "circle"],
    "error": ["x", "circle"],
    "warning": ["triangle", "exclamation"],
    "success": ["check", "circle"],
    "done": ["check", "circle"],
    "complete": ["check", "circle"],
    "finish": ["flag", "circle"],
    "start": ["rocket", "play"],
    "stop": ["square", "circle"],
    "pause": ["pause", "rectangle"],
    "play": ["play", "triangle"],
    "record": ["circle", "record"],
    "bass": ["wave", "wave"],
    "treble": ["wave", "wave"],
    "equalizer": ["bar", "bar", "bar"],
    "playlist": ["list", "music"],
    "song": ["music", "note"],
    "melody": ["note", "wave"],
    "rhythm": ["beat", "wave"],
    "beat": ["heart", "wave"],
    "tempo": ["timer", "wave"],
    "pitch": ["note", "arrow"],
    "tune": ["note", "arrow"],
    "key": ["piano", "line"],
    "chord": ["note", "note", "note"],
    "guitar": ["guitar", "line"],
    "piano": ["piano", "rectangle"],
    "drum": ["drum", "circle"],
    "violin": ["violin", "line"],
    "band": ["person", "person", "person"],
    "concert": ["stage", "music"],
    "stage": ["rectangle", "light"],
    "theater": ["mask", "mask"],
    "movie": ["film", "play"],
    "film": ["film", "rectangle"],
    "cinema": ["popcorn", "film"],
    "actor": ["person", "star"],
    "director": ["clapperboard", "person"],
    "clapperboard": ["rectangle", "rectangle"],
    "lens": ["circle", "circle"],
    "focus": ["target", "circle"],
    "zoom": ["magnify", "circle"],
    "wide": ["landscape", "rectangle"],
    "macro": ["circle", "magnify"],
    "flash": ["bolt", "circle"],
    "shutter": ["circle", "circle"],
    "aperture": ["circle", "circle"],
    "iso": ["camera", "number"],
    "exposure": ["sun", "camera"],
    "balance": ["scale", "circle"],
    "color": ["palette", "circle"],
    "red": ["circle", "red"],
    "blue": ["circle", "blue"],
    "green": ["circle", "green"],
    "yellow": ["circle", "yellow"],
    "orange": ["circle", "orange"],
    "purple": ["circle", "purple"],
    "pink": ["circle", "pink"],
    "brown": ["circle", "brown"],
    "black": ["circle", "black"],
    "white": ["circle", "white"],
    "gray": ["circle", "gray"],
    "grey": ["circle", "grey"],
    "bright": ["sun", "circle"],
    "dark": ["moon", "circle"],
    "shadow": ["rectangle", "dark"],
    "contrast": ["circle", "circle"],
    "saturation": ["palette", "wave"],
    "hue": ["palette", "circle"],
    "filter": ["funnel", "circle"],
    "effect": ["sparkles", "magic"],
    "blur": ["circle", "soft"],
    "sharp": ["triangle", "line"],
    "noise": ["static", "dot"],
    "grain": ["dot", "dot"],
    "vignette": ["circle", "dark"],
    "crop": ["scissors", "rectangle"],
    "resize": ["arrows", "rectangle"],
    "rotate": ["rotate", "arrow"],
    "flip": ["mirror", "arrow"],
    "mirror": ["rectangle", "line"],
    "align": ["line", "line"],
    "center": ["target", "circle"],
    "space": ["rectangle", "gap"],
    "gap": ["rectangle", "space"],
    "margin": ["rectangle", "space"],
    "padding": ["rectangle", "box"],
    "border": ["rectangle", "rectangle"],
    "radius": ["corner", "circle"],
    "round": ["circle", "radius"],
    "square": ["square", "shape"],
    "circle": ["circle", "shape"],
    "triangle": ["triangle", "shape"],
    "rectangle": ["rectangle", "shape"],
    "oval": ["ellipse", "shape"],
    "polygon": ["hexagon", "shape"],
    "hexagon": ["hexagon", "shape"],
    "love": ["heart", "heart"],
    "like": ["thumb-up", "heart"],
    "dislike": ["thumb-down", "heart"],
    "favorite": ["star", "heart"],
    "bookmark": ["bookmark", "flag"],
    "flag": ["flag", "rectangle"],
    "tag": ["tag", "line"],
    "label": ["rectangle", "text"],
    "text": ["text", "line"],
    "font": ["text", "type"],
    "size": ["ruler", "number"],
    "bold": ["text", "bold"],
    "italic": ["text", "italic"],
    "underline": ["text", "line"],
    "strike": ["text", "strike"],
    "link": ["chain", "globe"],
    "url": ["link", "globe"],
    "image": ["photo", "rectangle"],
    "picture": ["photo", "rectangle"],
    "gif": ["gif", "rectangle"],
    "animation": ["play", "magic"],
    "transition": ["slide", "arrow"],
    "slide": ["rectangle", "arrow"],
    "fade": ["opacity", "circle"],
    "opacity": ["circle", "transparent"],
    "transparent": ["glass", "circle"],
    "solid": ["fill", "rectangle"],
    "fill": ["bucket", "rectangle"],
    "stroke": ["pen", "line"],
    "width": ["ruler", "line"],
    "height": ["ruler", "line"],
    "depth": ["3d", "layers"],
    "layer": ["layers", "stack"],
    "group": ["folder", "users"],
    "ungroup": ["separate", "split"],
    "merge": ["combine", "join"],
    "split": ["scissors", "divide"],
    "join": ["link", "connect"],
    "connect": ["plug", "link"],
    "disconnect": ["unplug", "remove"],
    "attach": ["paperclip", "link"],
    "detach": ["unlink", "remove"],
    "hide": ["eye-off", "circle"],
    "show": ["eye", "circle"],
    "visible": ["eye", "circle"],
    "invisible": ["eye-off", "circle"],
    "select": ["cursor", "mouse"],
    "deselect": ["cursor", "clear"],
    "all": ["check", "all"],
    "none": ["x", "clear"],
    "invert": ["flip", "reverse"],
    "reverse": ["arrow-left", "back"],
    "forward": ["arrow-right", "next"],
    "back": ["arrow-left", "previous"],
    "next": ["arrow-right", "forward"],
    "previous": ["arrow-left", "back"],
    "first": ["skip-previous", "start"],
    "last": ["skip-next", "end"],
    "north": ["compass", "up"],
    "south": ["compass", "down"],
    "east": ["compass", "right"],
    "west": ["compass", "left"],
    "corner": ["square", "radius"],
    "edge": ["line", "rectangle"],
    "side": ["rectangle", "line"],
    "front": ["forward", "arrow-up"],
    "behind": ["layers", "back"],
    "above": ["up", "top"],
    "below": ["down", "bottom"],
    "between": ["space", "gap"],
    "inside": ["internal", "enter"],
    "outside": ["external", "exit"],
    "enter": ["login", "arrow-right"],
    "exit": ["logout", "door"],
    "login": ["user", "enter"],
    "logout": ["user", "exit"],
    "register": ["user", "plus"],
    "signup": ["user", "plus"],
    "signin": ["login", "enter"],
    "account": ["user", "profile"],
    "profile": ["user", "person"],
    "admin": ["shield", "user"],
    "guest": ["user", "visitor"],
    "member": ["user", "group"],
    "organization": ["building", "group"],
    "company": ["building", "briefcase"],
    "business": ["briefcase", "suit"],
    "job": ["briefcase", "work"],
    "career": ["briefcase", "arrow-up"],
    "hire": ["user", "plus"],
    "fire": ["user", "minus"],
    "promote": ["arrow-up", "growth"],
    "demote": ["arrow-down", "down"],
    "raise": ["money", "arrow-up"],
    "bonus": ["gift", "money"],
    "benefit": ["heart", "plus"],
    "insurance": ["shield", "document"],
    "dental": ["tooth", "medical"],
    "vision": ["eye", "glasses"],
    "glasses": ["eye", "eye"],
    "contact": ["eye", "lens"],
    "lens": ["circle", "circle"],
    "hearing": ["ear", "sound"],
    "aid": ["cross", "help"],
    "help": ["question", "circle"],
    "support": ["headset", "help"],
    "chat": ["bubble", "bubble"],
    "bot": ["robot", "chat"],
    "ticket": ["tag", "support"],
    "issue": ["bug", "alert"],
    "bug": ["insect", "code"],
    "feature": ["star", "sparkles"],
    "request": ["document", "paper"],
    "feedback": ["message", "reply"],
    "review": ["star", "check"],
    "rating": ["star", "score"],
    "score": ["chart", "number"],
    "rank": ["trophy", "chart"],
    "leaderboard": ["chart", "trophy"],
    "trophy": ["trophy", "award"],
    "medal": ["medal", "award"],
    "award": ["star", "trophy"],
    "prize": ["gift", "box"],
    "gift": ["box", "present"],
    "present": ["box", "gift"],
    "surprise": ["gift", "sparkles"],
    "party": ["celebration", "cake"],
    "celebration": ["confetti", "party"],
    "cake": ["birthday", "party"],
    "birthday": ["cake", "gift"],
    "anniversary": ["heart", "date"],
    "wedding": ["ring", "heart"],
    "ring": ["circle", "diamond"],
    "diamond": ["gem", "ring"],
    "gold": ["coin", "money"],
    "silver": ["coin", "medal"],
    "bronze": ["coin", "medal"],
    "platinum": ["card", "credit-card"],
}

# Keyword → Iconify search terms mapping
KEYWORD_TO_ICONS = {
    # Kitchen / Appliances
    "fridge": ["refrigerator", "fridge"],
    "refrigerator": ["refrigerator", "fridge"],
    "microwave": ["microwave", "microwave-oven"],
    "oven": ["oven", "stove"],
    "kitchen": ["kitchen", "cooking"],
    "food": ["food", "meal", "burger", "pizza", "sandwich"],
    "snack": ["cookie", "chips", "snack"],
    "bowl": ["bowl", "bowl-food"],
    "plate": ["plate", "dinner"],
    "cup": ["cup", "mug", "coffee"],
    "coffee": ["coffee", "cup-hot"],
    "tea": ["tea", "cup"],
    "water": ["water", "droplet", "glass-water"],
    "milk": ["milk", "bottle"],
    "juice": ["juice", "glass"],
    "wine": ["wine", "glass"],
    "beer": ["beer", "mug"],
    
    # Actions / Verbs
    "open": ["door-open", "open", "unlock"],
    "close": ["door-closed", "close", "lock"],
    "walk": ["walk", "walking", "person-walking"],
    "run": ["run", "running", "person-running"],
    "sit": ["sit", "chair", "person-sitting"],
    "stand": ["stand", "person-standing"],
    "reach": ["hand", "reach", "arm"],
    "grab": ["hand", "grab", "fist"],
    "take": ["hand", "take", "shopping-bag"],
    "put": ["hand", "put", "box"],
    "look": ["eye", "look", "search"],
    "watch": ["eye", "watch", "tv"],
    "see": ["eye", "visible", "view"],
    "turn": ["rotate", "turn", "switch"],
    "press": ["finger", "press", "button"],
    "push": ["hand", "push", "arrow-up"],
    "tap": ["finger", "tap", "touch"],
    "swipe": ["hand", "swipe", "gesture"],
    "type": ["keyboard", "type", "laptop"],
    "click": ["mouse", "click", "cursor"],
    "call": ["phone", "call", "telephone"],
    "text": ["message", "sms", "chat"],
    "scroll": ["scroll", "mouse", "touch"],
    "cook": ["cooking", "chef", "pan"],
    "heat": ["fire", "heat", "thermometer"],
    "freeze": ["snowflake", "ice", "freeze"],
    "eat": ["eat", "fork-knife", "person-eating"],
    "drink": ["drink", "cup", "person-drinking"],
    "sleep": ["sleep", "bed", "moon"],
    "wake": ["alarm", "wake", "sun"],
    
    # Objects / Devices
    "phone": ["phone", "smartphone", "mobile"],
    "smartphone": ["smartphone", "phone"],
    "mobile": ["phone", "mobile"],
    "screen": ["monitor", "display", "screen"],
    "display": ["display", "screen", "monitor"],
    "computer": ["computer", "laptop", "desktop"],
    "laptop": ["laptop", "computer"],
    "tablet": ["tablet", "ipad"],
    "tv": ["tv", "television"],
    "remote": ["remote", "controller"],
    "keyboard": ["keyboard", "typewriter"],
    "mouse": ["mouse", "computer-mouse"],
    "headphone": ["headphones", "headset", "earphones"],
    "earbud": ["earbuds", "headphones"],
    "speaker": ["speaker", "audio"],
    "camera": ["camera", "photo", "video-camera"],
    "photo": ["photo", "image", "camera"],
    "video": ["video", "film", "play"],
    "light": ["lightbulb", "lamp", "light"],
    "bulb": ["lightbulb", "bulb"],
    "lamp": ["lamp", "floor-lamp", "table-lamp"],
    "switch": ["switch", "toggle", "button"],
    "button": ["button", "switch"],
    "plug": ["plug", "power", "outlet"],
    "outlet": ["outlet", "socket", "plug"],
    "charger": ["charger", "battery-charging"],
    "battery": ["battery", "energy", "power"],
    "wire": ["cable", "wire", "cord"],
    "cable": ["cable", "wire", "usb"],
    "usb": ["usb", "flash-drive", "usb-drive"],
    "drive": ["hard-drive", "storage", "database"],
    "memory": ["memory", "chip", "ram"],
    "card": ["card", "sd-card", "credit-card"],
    "key": ["key", "unlock", "password"],
    "lock": ["lock", "secure", "padlock"],
    "door": ["door", "entrance", "exit"],
    "window": ["window", "glass"],
    "mirror": ["mirror", "reflection"],
    "bed": ["bed", "bedroom", "sleep"],
    "chair": ["chair", "seat", "stool"],
    "table": ["table", "desk", "workstation"],
    "desk": ["desk", "table", "workstation"],
    "book": ["book", "read", "library"],
    "read": ["book", "read", "magazine"],
    "write": ["pen", "pencil", "write", "edit"],
    "pen": ["pen", "pencil", "write"],
    "pencil": ["pencil", "pen", "draw"],
    "paper": ["paper", "document", "file"],
    "document": ["document", "file", "paper"],
    "file": ["file", "document", "folder"],
    "folder": ["folder", "directory", "file"],
    "app": ["app", "application", "mobile"],
    "settings": ["settings", "gear", "cog"],
    "menu": ["menu", "list", "hamburger"],
    "notification": ["notification", "bell", "alert"],
    "alert": ["alert", "warning", "notification"],
    "message": ["message", "mail", "email"],
    "email": ["email", "mail", "envelope"],
    "call": ["phone", "call", "telephone"],
    "contact": ["contact", "person", "address-book"],
    "person": ["person", "user", "human"],
    "people": ["group", "people", "users", "team"],
    "hand": ["hand", "palm", "fist"],
    "finger": ["finger", "point", "touch"],
    "face": ["face", "head", "profile"],
    "eye": ["eye", "view", "visible"],
    "ear": ["ear", "listen", "hearing"],
    "mouth": ["mouth", "speak", "talk"],
    "nose": ["nose", "smell"],
    "hair": ["hair", "person"],
    "brain": ["brain", "mind", "intelligence"],
    "mind": ["brain", "mind", "thought"],
    "thought": ["thought", "idea", "bulb"],
    "idea": ["lightbulb", "idea", "innovation"],
    "memory": ["memory", "brain", "chip"],
    "neuron": ["neuron", "brain", "cell"],
    "axon": ["neuron", "connection", "wire"],
    "synapse": ["connection", "link", "neuron"],
    "signal": ["signal", "wave", "pulse"],
    "impulse": ["pulse", "signal", "bolt"],
    "fire": ["fire", "flame", "burn"],
    "burn": ["fire", "flame", "hot"],
    "spark": ["spark", "flash", "lightning"],
    "electricity": ["bolt", "lightning", "electricity"],
    "power": ["power", "bolt", "energy"],
    "energy": ["energy", "battery", "power"],
    "charge": ["battery-charging", "charge", "power"],
    "drain": ["battery-low", "drain", "empty"],
    "full": ["battery-full", "full", "complete"],
    "empty": ["battery-empty", "empty", "void"],
    
    # Locations / Environments
    "home": ["home", "house", "building"],
    "house": ["house", "home", "building"],
    "room": ["room", "door", "interior"],
    "bedroom": ["bedroom", "bed", "sleep"],
    "bathroom": ["bathroom", "shower", "toilet"],
    "living": ["living-room", "sofa", "couch"],
    "office": ["office", "building", "work"],
    "work": ["work", "office", "briefcase"],
    "school": ["school", "education", "graduation-cap"],
    "hospital": ["hospital", "medical", "cross"],
    "store": ["store", "shop", "shopping"],
    "shop": ["shop", "store", "shopping-bag"],
    "market": ["market", "shopping", "cart"],
    "cart": ["cart", "shopping-cart", "basket"],
    "basket": ["basket", "shopping", "laundry"],
    "street": ["street", "road", "map"],
    "road": ["road", "street", "highway"],
    "highway": ["highway", "road", "car"],
    "sidewalk": ["sidewalk", "walk", "person-walking"],
    "park": ["park", "tree", "nature"],
    "tree": ["tree", "nature", "forest"],
    "forest": ["forest", "trees", "nature"],
    "grass": ["grass", "nature", "plant"],
    "flower": ["flower", "plant", "nature"],
    "sun": ["sun", "sunny", "weather"],
    "moon": ["moon", "night", "dark"],
    "star": ["star", "night", "space"],
    "cloud": ["cloud", "weather", "sky"],
    "rain": ["rain", "cloud", "umbrella"],
    "snow": ["snow", "winter", "snowflake"],
    "wind": ["wind", "air", "fan"],
    "storm": ["storm", "lightning", "cloud"],
    "beach": ["beach", "water", "sand"],
    "ocean": ["ocean", "water", "wave"],
    "sea": ["sea", "water", "ocean"],
    "river": ["river", "water", "flow"],
    "lake": ["lake", "water", "nature"],
    "pool": ["pool", "swim", "water"],
    "mountain": ["mountain", "hiking", "nature"],
    "hill": ["hill", "mountain", "nature"],
    "city": ["city", "building", "urban"],
    "building": ["building", "city", "skyscraper"],
    "car": ["car", "vehicle", "automobile"],
    "bus": ["bus", "transport", "public-transport"],
    "train": ["train", "railway", "subway"],
    "subway": ["subway", "metro", "train"],
    "plane": ["plane", "flight", "airplane"],
    "flight": ["flight", "plane", "airport"],
    "airport": ["airport", "plane", "travel"],
    "bike": ["bicycle", "bike", "cycling"],
    "bicycle": ["bicycle", "bike", "cycling"],
    "motorcycle": ["motorcycle", "bike", "vehicle"],
    "truck": ["truck", "delivery", "vehicle"],
    "van": ["van", "vehicle", "delivery"],
    "taxi": ["taxi", "car", "transport"],
    "uber": ["car", "ride", "transport"],
    "traffic": ["traffic", "car", "road"],
    "parking": ["parking", "car", "garage"],
    "garage": ["garage", "car", "parking"],
    "gas": ["gas-station", "fuel", "pump"],
    "fuel": ["fuel", "gas", "pump"],
    "charge": ["charging-station", "electric", "bolt"],
    
    # Time / Schedule
    "time": ["clock", "time", "watch"],
    "clock": ["clock", "time", "alarm"],
    "watch": ["watch", "smartwatch", "time"],
    "alarm": ["alarm", "clock", "bell"],
    "timer": ["timer", "clock", "hourglass"],
    "hour": ["clock", "time", "hourglass"],
    "minute": ["clock", "time", "timer"],
    "second": ["clock", "time", "stopwatch"],
    "schedule": ["calendar", "schedule", "plan"],
    "calendar": ["calendar", "date", "schedule"],
    "date": ["calendar", "date", "event"],
    "appointment": ["calendar", "event", "meeting"],
    "meeting": ["meeting", "people", "video-call"],
    "deadline": ["deadline", "clock", "calendar"],
    "wait": ["wait", "clock", "hourglass"],
    "delay": ["delay", "clock", "slow"],
    "late": ["late", "clock", "running"],
    "early": ["early", "clock", "sunrise"],
    "morning": ["sunrise", "morning", "coffee"],
    "night": ["moon", "night", "sleep"],
    "evening": ["sunset", "evening", "dinner"],
    "afternoon": ["sun", "afternoon", "lunch"],
    "midnight": ["moon", "midnight", "dark"],
    "dawn": ["sunrise", "dawn", "morning"],
    "dusk": ["sunset", "dusk", "evening"],
    "today": ["calendar", "today", "date"],
    "tomorrow": ["calendar", "tomorrow", "future"],
    "yesterday": ["calendar", "yesterday", "past"],
    "week": ["calendar", "week", "schedule"],
    "month": ["calendar", "month", "date"],
    "year": ["calendar", "year", "date"],
    
    # Money / Value
    "money": ["money", "dollar", "cash", "currency"],
    "dollar": ["dollar", "money", "currency"],
    "cost": ["price", "tag", "money"],
    "price": ["price", "tag", "money"],
    "pay": ["payment", "credit-card", "money"],
    "buy": ["shopping-cart", "buy", "cart"],
    "sell": ["sell", "shop", "money"],
    "profit": ["profit", "chart", "money"],
    "income": ["income", "money", "wallet"],
    "salary": ["salary", "money", "paycheck"],
    "expensive": ["expensive", "diamond", "money"],
    "cheap": ["cheap", "tag", "discount"],
    "worth": ["value", "diamond", "money"],
    "value": ["value", "diamond", "chart"],
    "cash": ["cash", "money", "banknote"],
    "rich": ["rich", "money", "crown"],
    "poor": ["poor", "empty", "wallet"],
    "wallet": ["wallet", "money", "payment"],
    "bank": ["bank", "building", "money"],
    "credit": ["credit-card", "card", "payment"],
    "card": ["credit-card", "card", "payment"],
    "coin": ["coin", "money", "currency"],
    "bill": ["banknote", "money", "bill"],
    "receipt": ["receipt", "bill", "paper"],
    "invoice": ["invoice", "document", "money"],
    "tax": ["tax", "money", "government"],
    "budget": ["budget", "calculator", "money"],
    "save": ["piggy-bank", "save", "money"],
    "spend": ["spend", "shopping", "money"],
    "invest": ["invest", "chart", "money"],
    "stock": ["stock", "chart", "finance"],
    "market": ["market", "chart", "finance"],
    "crypto": ["bitcoin", "crypto", "currency"],
    "bitcoin": ["bitcoin", "crypto", "currency"],
    
    # Health / Medical
    "health": ["heart", "health", "medical"],
    "doctor": ["doctor", "medical", "user-md"],
    "hospital": ["hospital", "building", "cross"],
    "medicine": ["pill", "medicine", "capsule"],
    "pill": ["pill", "medicine", "capsule"],
    "tablet": ["tablet", "pill", "medicine"],
    "dose": ["syringe", "dose", "injection"],
    "prescription": ["prescription", "document", "medical"],
    "pharmacy": ["pharmacy", "medical", "cross"],
    "treatment": ["treatment", "medical", "heart"],
    "symptom": ["symptom", "medical", "thermometer"],
    "fever": ["thermometer", "fever", "temperature"],
    "cold": ["cold", "snowflake", "thermometer"],
    "flu": ["virus", "flu", "medical"],
    "virus": ["virus", "bug", "medical"],
    "bacteria": ["bacteria", "germ", "microscope"],
    "germ": ["germ", "bacteria", "virus"],
    "immune": ["shield", "immune", "protection"],
    "vaccine": ["vaccine", "syringe", "medical"],
    "shot": ["syringe", "shot", "injection"],
    "blood": ["blood", "drop", "medical"],
    "test": ["test", "flask", "medical"],
    "result": ["result", "chart", "check"],
    "positive": ["check", "positive", "success"],
    "negative": ["close", "negative", "fail"],
    "healthy": ["heart", "healthy", "fit"],
    "fit": ["fit", "heart", "activity"],
    "exercise": ["exercise", "dumbbell", "fitness"],
    "workout": ["workout", "dumbbell", "fitness"],
    "gym": ["gym", "dumbbell", "building"],
    "run": ["run", "running", "person-running"],
    "walk": ["walk", "walking", "person-walking"],
    "swim": ["swim", "water", "person-swimming"],
    "bike": ["bicycle", "cycling", "bike"],
    "yoga": ["yoga", "meditation", "person"],
    "stretch": ["stretch", "yoga", "exercise"],
    "weight": ["weight", "dumbbell", "scale"],
    "scale": ["scale", "weight", "measure"],
    "muscle": ["muscle", "arm", "strength"],
    "strong": ["muscle", "strong", "dumbbell"],
    "weak": ["weak", "battery-low", "person"],
    "tired": ["tired", "sleep", "bed"],
    "energy": ["energy", "battery", "bolt"],
    "rest": ["rest", "bed", "sleep"],
    "sleep": ["sleep", "bed", "moon"],
    "dream": ["dream", "cloud", "thought"],
    "nightmare": ["nightmare", "ghost", "fear"],
    "wake": ["alarm", "wake", "sun"],
    "alarm": ["alarm", "clock", "bell"],
    "snooze": ["snooze", "alarm", "clock"],
    
    # Science / Tech
    "science": ["science", "flask", "atom"],
    "experiment": ["flask", "experiment", "test-tube"],
    "lab": ["lab", "flask", "microscope"],
    "microscope": ["microscope", "science", "lab"],
    "test": ["test", "flask", "check"],
    "tube": ["test-tube", "tube", "science"],
    "beaker": ["beaker", "flask", "science"],
    "chemical": ["chemical", "flask", "hazard"],
    "reaction": ["reaction", "flash", "science"],
    "atom": ["atom", "nuclear", "science"],
    "molecule": ["molecule", "atom", "science"],
    "dna": ["dna", "helix", "genetics"],
    "gene": ["dna", "gene", "genetics"],
    "cell": ["cell", "biology", "microscope"],
    "organism": ["cell", "organism", "biology"],
    "evolution": ["evolution", "dna", "science"],
    "physics": ["physics", "atom", "magnet"],
    "chemistry": ["chemistry", "flask", "atom"],
    "biology": ["biology", "dna", "cell"],
    "math": ["math", "calculator", "function"],
    "calculate": ["calculator", "math", "compute"],
    "compute": ["cpu", "computer", "compute"],
    "computer": ["computer", "laptop", "desktop"],
    "server": ["server", "database", "cloud"],
    "cloud": ["cloud", "server", "storage"],
    "data": ["database", "data", "storage"],
    "storage": ["database", "storage", "hard-drive"],
    "backup": ["backup", "cloud", "archive"],
    "sync": ["sync", "cloud", "refresh"],
    "upload": ["upload", "cloud", "arrow-up"],
    "download": ["download", "cloud", "arrow-down"],
    "stream": ["stream", "video", "play"],
    "wifi": ["wifi", "signal", "wireless"],
    "signal": ["signal", "wifi", "antenna"],
    "network": ["network", "server", "connection"],
    "connection": ["link", "connection", "plug"],
    "bluetooth": ["bluetooth", "wireless", "connection"],
    "5g": ["5g", "signal", "network"],
    "internet": ["globe", "internet", "world"],
    "web": ["globe", "web", "browser"],
    "browser": ["browser", "web", "chrome"],
    "search": ["search", "magnify", "find"],
    "find": ["search", "find", "magnify"],
    "google": ["google", "search", "chrome"],
    "ai": ["ai", "brain", "robot"],
    "artificial": ["ai", "robot", "brain"],
    "intelligence": ["brain", "ai", "intelligence"],
    "robot": ["robot", "ai", "android"],
    "bot": ["bot", "robot", "chat"],
    "android": ["android", "robot", "phone"],
    "algorithm": ["algorithm", "code", "function"],
    "code": ["code", "brackets", "programming"],
    "program": ["code", "program", "application"],
    "software": ["software", "code", "application"],
    "hardware": ["cpu", "hardware", "chip"],
    "chip": ["chip", "cpu", "processor"],
    "processor": ["cpu", "processor", "chip"],
    "memory": ["memory", "ram", "chip"],
    "ram": ["ram", "memory", "chip"],
    "gpu": ["gpu", "graphics", "chip"],
    "graphics": ["gpu", "graphics", "monitor"],
    "display": ["monitor", "display", "screen"],
    "resolution": ["resolution", "monitor", "pixel"],
    "pixel": ["pixel", "resolution", "dot"],
    "frame": ["frame", "video", "image"],
    "fps": ["fps", "speed", "timer"],
    "render": ["render", "video", "export"],
    "export": ["export", "download", "save"],
    "import": ["import", "upload", "open"],
    "save": ["save", "floppy", "download"],
    "load": ["load", "upload", "open"],
    "open": ["open", "folder", "unlock"],
    "close": ["close", "x", "lock"],
    "delete": ["trash", "delete", "remove"],
    "remove": ["trash", "remove", "delete"],
    "copy": ["copy", "duplicate", "clipboard"],
    "paste": ["paste", "clipboard", "document"],
    "cut": ["cut", "scissors", "edit"],
    "undo": ["undo", "arrow-left", "back"],
    "redo": ["redo", "arrow-right", "forward"],
    "refresh": ["refresh", "reload", "sync"],
    "reload": ["refresh", "reload", "sync"],
    "settings": ["settings", "gear", "cog"],
    "preferences": ["settings", "preferences", "sliders"],
    "options": ["options", "settings", "menu"],
    "menu": ["menu", "list", "hamburger"],
    "hamburger": ["menu", "hamburger", "list"],
    "sidebar": ["sidebar", "panel", "layout"],
    "panel": ["panel", "window", "layout"],
    "window": ["window", "app", "browser"],
    "tab": ["tab", "browser", "label"],
    "bar": ["bar", "progress", "chart"],
    "progress": ["progress", "bar", "loading"],
    "loading": ["loading", "spinner", "progress"],
    "spinner": ["spinner", "loading", "refresh"],
    "error": ["error", "alert", "warning"],
    "warning": ["warning", "alert", "exclamation"],
    "success": ["success", "check", "done"],
    "done": ["check", "done", "complete"],
    "complete": ["check", "complete", "finish"],
    "finish": ["flag", "finish", "complete"],
    "start": ["play", "start", "rocket"],
    "stop": ["stop", "square", "pause"],
    "pause": ["pause", "stop", "wait"],
    "play": ["play", "start", "triangle"],
    "record": ["record", "circle", "video"],
    "mic": ["microphone", "audio", "voice"],
    "audio": ["audio", "speaker", "sound"],
    "sound": ["speaker", "sound", "volume"],
    "volume": ["volume", "speaker", "audio"],
    "mute": ["mute", "volume-off", "silent"],
    "silent": ["mute", "silent", "volume-off"],
    "loud": ["volume-up", "loud", "speaker"],
    "quiet": ["volume-down", "quiet", "mute"],
    "bass": ["bass", "audio", "music"],
    "treble": ["treble", "audio", "music"],
    "equalizer": ["equalizer", "audio", "bars"],
    "playlist": ["playlist", "music", "list"],
    "song": ["music", "song", "note"],
    "music": ["music", "note", "headphones"],
    "note": ["note", "music", "sound"],
    "melody": ["music", "melody", "note"],
    "rhythm": ["music", "rhythm", "beat"],
    "beat": ["music", "beat", "heart"],
    "tempo": ["tempo", "music", "speed"],
    "pitch": ["pitch", "music", "tune"],
    "tune": ["tune", "music", "pitch"],
    "key": ["key", "music", "piano"],
    "chord": ["chord", "music", "guitar"],
    "guitar": ["guitar", "music", "instrument"],
    "piano": ["piano", "music", "keyboard"],
    "drum": ["drum", "music", "beat"],
    "violin": ["violin", "music", "instrument"],
    "band": ["band", "music", "group"],
    "concert": ["concert", "music", "stage"],
    "stage": ["stage", "concert", "theater"],
    "theater": ["theater", "stage", "drama"],
    "movie": ["movie", "film", "video"],
    "film": ["film", "movie", "camera"],
    "cinema": ["cinema", "movie", "popcorn"],
    "actor": ["actor", "person", "star"],
    "director": ["director", "movie", "clapperboard"],
    "camera": ["camera", "photo", "video"],
    "lens": ["lens", "camera", "focus"],
    "focus": ["focus", "camera", "target"],
    "zoom": ["zoom", "camera", "magnify"],
    "wide": ["wide", "camera", "landscape"],
    "macro": ["macro", "camera", "close"],
    "flash": ["flash", "camera", "lightning"],
    "shutter": ["shutter", "camera", "click"],
    "aperture": ["aperture", "camera", "circle"],
    "iso": ["iso", "camera", "settings"],
    "exposure": ["exposure", "camera", "sun"],
    "white": ["white", "balance", "camera"],
    "balance": ["balance", "scale", "settings"],
    "color": ["palette", "color", "paint"],
    "red": ["red", "color", "circle"],
    "blue": ["blue", "color", "circle"],
    "green": ["green", "color", "circle"],
    "yellow": ["yellow", "color", "circle"],
    "orange": ["orange", "color", "circle"],
    "purple": ["purple", "color", "circle"],
    "pink": ["pink", "color", "circle"],
    "brown": ["brown", "color", "circle"],
    "black": ["black", "color", "circle"],
    "white": ["white", "color", "circle"],
    "gray": ["gray", "color", "circle"],
    "grey": ["grey", "color", "circle"],
    "bright": ["bright", "sun", "light"],
    "dark": ["dark", "moon", "night"],
    "light": ["lightbulb", "light", "sun"],
    "shadow": ["shadow", "dark", "contrast"],
    "contrast": ["contrast", "adjust", "settings"],
    "saturation": ["saturation", "color", "palette"],
    "hue": ["hue", "color", "palette"],
    "filter": ["filter", "camera", "funnel"],
    "effect": ["effect", "sparkles", "magic"],
    "blur": ["blur", "camera", "soft"],
    "sharp": ["sharp", "focus", "camera"],
    "noise": ["noise", "static", "grain"],
    "grain": ["grain", "texture", "noise"],
    "vignette": ["vignette", "camera", "dark"],
    "crop": ["crop", "scissors", "resize"],
    "resize": ["resize", "arrows", "scale"],
    "rotate": ["rotate", "arrow", "turn"],
    "flip": ["flip", "mirror", "reflect"],
    "mirror": ["mirror", "reflect", "flip"],
    "align": ["align", "layout", "grid"],
    "center": ["center", "align", "target"],
    "left": ["left", "align", "arrow-left"],
    "right": ["right", "align", "arrow-right"],
    "top": ["top", "align", "arrow-up"],
    "bottom": ["bottom", "align", "arrow-down"],
    "middle": ["middle", "center", "align"],
    "space": ["space", "layout", "gap"],
    "gap": ["gap", "space", "layout"],
    "margin": ["margin", "layout", "space"],
    "padding": ["padding", "layout", "box"],
    "border": ["border", "frame", "box"],
    "radius": ["radius", "corner", "round"],
    "round": ["round", "circle", "radius"],
    "square": ["square", "box", "shape"],
    "circle": ["circle", "round", "shape"],
    "triangle": ["triangle", "shape", "play"],
    "rectangle": ["rectangle", "shape", "box"],
    "oval": ["oval", "ellipse", "shape"],
    "polygon": ["polygon", "shape", "hexagon"],
    "hexagon": ["hexagon", "shape", "polygon"],
    "star": ["star", "shape", "favorite"],
    "heart": ["heart", "love", "favorite"],
    "love": ["heart", "love", "heart"],
    "like": ["thumb-up", "like", "heart"],
    "dislike": ["thumb-down", "dislike", "heart"],
    "favorite": ["star", "favorite", "bookmark"],
    "bookmark": ["bookmark", "favorite", "flag"],
    "flag": ["flag", "bookmark", "country"],
    "tag": ["tag", "label", "price"],
    "label": ["label", "tag", "text"],
    "text": ["text", "font", "type"],
    "font": ["font", "text", "type"],
    "size": ["size", "ruler", "scale"],
    "bold": ["bold", "font", "text"],
    "italic": ["italic", "font", "text"],
    "underline": ["underline", "font", "text"],
    "strike": ["strike", "font", "text"],
    "code": ["code", "brackets", "programming"],
    "link": ["link", "chain", "url"],
    "url": ["link", "globe", "web"],
    "image": ["image", "photo", "picture"],
    "picture": ["picture", "image", "photo"],
    "photo": ["photo", "camera", "image"],
    "video": ["video", "film", "play"],
    "gif": ["gif", "image", "animation"],
    "animation": ["animation", "play", "magic"],
    "transition": ["transition", "animation", "slide"],
    "slide": ["slide", "transition", "presentation"],
    "fade": ["fade", "transition", "opacity"],
    "opacity": ["opacity", "transparency", "settings"],
    "transparent": ["transparent", "opacity", "glass"],
    "solid": ["solid", "fill", "shape"],
    "fill": ["fill", "paint", "bucket"],
    "stroke": ["stroke", "border", "pen"],
    "width": ["width", "ruler", "size"],
    "height": ["height", "ruler", "size"],
    "depth": ["depth", "3d", "layers"],
    "layer": ["layer", "layers", "stack"],
    "group": ["group", "folder", "users"],
    "ungroup": ["ungroup", "separate", "split"],
    "merge": ["merge", "combine", "join"],
    "split": ["split", "divide", "scissors"],
    "join": ["join", "connect", "link"],
    "connect": ["connect", "link", "plug"],
    "disconnect": ["disconnect", "unplug", "remove"],
    "attach": ["attach", "paperclip", "link"],
    "detach": ["detach", "unlink", "remove"],
    "lock": ["lock", "secure", "padlock"],
    "unlock": ["unlock", "open", "key"],
    "hide": ["hide", "eye-off", "invisible"],
    "show": ["show", "eye", "visible"],
    "visible": ["eye", "visible", "show"],
    "invisible": ["eye-off", "invisible", "hide"],
    "select": ["select", "cursor", "mouse"],
    "deselect": ["deselect", "cursor", "clear"],
    "all": ["all", "select", "check"],
    "none": ["none", "clear", "x"],
    "invert": ["invert", "flip", "reverse"],
    "reverse": ["reverse", "undo", "back"],
    "forward": ["forward", "arrow-right", "next"],
    "back": ["back", "arrow-left", "previous"],
    "next": ["next", "arrow-right", "forward"],
    "previous": ["previous", "arrow-left", "back"],
    "first": ["first", "start", "skip-previous"],
    "last": ["last", "end", "skip-next"],
    "up": ["up", "arrow-up", "top"],
    "down": ["down", "arrow-down", "bottom"],
    "left": ["left", "arrow-left", "previous"],
    "right": ["right", "arrow-right", "next"],
    "north": ["north", "compass", "up"],
    "south": ["south", "compass", "down"],
    "east": ["east", "compass", "right"],
    "west": ["west", "compass", "left"],
    "center": ["center", "target", "middle"],
    "corner": ["corner", "radius", "square"],
    "edge": ["edge", "border", "line"],
    "side": ["side", "layout", "panel"],
    "front": ["front", "forward", "arrow-up"],
    "back": ["back", "backward", "arrow-down"],
    "behind": ["behind", "layers", "back"],
    "above": ["above", "up", "top"],
    "below": ["below", "down", "bottom"],
    "between": ["between", "space", "gap"],
    "inside": ["inside", "internal", "enter"],
    "outside": ["outside", "external", "exit"],
    "enter": ["enter", "login", "arrow-right"],
    "exit": ["exit", "logout", "door"],
    "login": ["login", "user", "enter"],
    "logout": ["logout", "user", "exit"],
    "register": ["register", "user", "plus"],
    "signup": ["signup", "user", "plus"],
    "signin": ["signin", "login", "enter"],
    "account": ["account", "user", "profile"],
    "profile": ["profile", "user", "account"],
    "user": ["user", "person", "account"],
    "admin": ["admin", "shield", "user"],
    "guest": ["guest", "user", "visitor"],
    "member": ["member", "user", "group"],
    "team": ["team", "group", "users"],
    "organization": ["organization", "building", "group"],
    "company": ["company", "building", "business"],
    "business": ["business", "briefcase", "suit"],
    "work": ["work", "briefcase", "office"],
    "job": ["job", "work", "briefcase"],
    "career": ["career", "briefcase", "growth"],
    "hire": ["hire", "user", "plus"],
    "fire": ["fire", "user", "minus"],
    "promote": ["promote", "arrow-up", "growth"],
    "demote": ["demote", "arrow-down", "down"],
    "raise": ["raise", "money", "arrow-up"],
    "bonus": ["bonus", "gift", "money"],
    "benefit": ["benefit", "heart", "plus"],
    "insurance": ["insurance", "shield", "document"],
    "health": ["heart", "health", "medical"],
    "dental": ["dental", "tooth", "medical"],
    "vision": ["eye", "vision", "glasses"],
    "glasses": ["glasses", "vision", "eye"],
    "contact": ["contact", "eye", "lens"],
    "lens": ["lens", "camera", "glasses"],
    "hearing": ["ear", "hearing", "sound"],
    "aid": ["aid", "cross", "help"],
    "help": ["help", "question", "support"],
    "support": ["support", "headset", "help"],
    "chat": ["chat", "message", "bubble"],
    "bot": ["bot", "robot", "chat"],
    "ticket": ["ticket", "support", "tag"],
    "issue": ["issue", "bug", "alert"],
    "bug": ["bug", "insect", "code"],
    "feature": ["feature", "star", "sparkles"],
    "request": ["request", "document", "paper"],
    "feedback": ["feedback", "message", "reply"],
    "review": ["review", "star", "check"],
    "rating": ["rating", "star", "score"],
    "score": ["score", "chart", "number"],
    "rank": ["rank", "trophy", "leaderboard"],
    "leaderboard": ["leaderboard", "trophy", "chart"],
    "trophy": ["trophy", "award", "win"],
    "medal": ["medal", "award", "sports"],
    "award": ["award", "trophy", "star"],
    "prize": ["prize", "gift", "box"],
    "gift": ["gift", "box", "present"],
    "present": ["present", "gift", "box"],
    "surprise": ["surprise", "gift", "sparkles"],
    "party": ["party", "celebration", "cake"],
    "celebration": ["celebration", "party", "confetti"],
    "cake": ["cake", "birthday", "party"],
    "birthday": ["birthday", "cake", "gift"],
    "anniversary": ["anniversary", "heart", "date"],
    "wedding": ["wedding", "ring", "heart"],
    "ring": ["ring", "wedding", "jewelry"],
    "diamond": ["diamond", "ring", "gem"],
    "gold": ["gold", "coin", "money"],
    "silver": ["silver", "coin", "medal"],
    "bronze": ["bronze", "coin", "medal"],
    "platinum": ["platinum", "credit-card", "card"],
    "credit": ["credit-card", "card", "payment"],
    "debit": ["credit-card", "card", "payment"],
    "cash": ["cash", "money", "banknote"],
    "check": ["check", "document", "verify"],
    "verify": ["check", "verify", "shield"],
    "authenticate": ["authenticate", "shield", "key"],
    "authorize": ["authorize", "shield", "key"],
    "permission": ["permission", "key", "lock"],
    "role": ["role", "user", "badge"],
    "admin": ["admin", "shield", "user"],
    "moderator": ["moderator", "shield", "user"],
    "editor": ["editor", "pen", "document"],
    "viewer": ["viewer", "eye", "read"],
    "creator": ["creator", "plus", "sparkles"],
    "owner": ["owner", "crown", "user"],
    "member": ["member", "user", "group"],
    "guest": ["guest", "user", "visitor"],
    "banned": ["banned", "user", "x"],
    "blocked": ["blocked", "user", "ban"],
    "muted": ["muted", "volume-off", "mic"],
    "kicked": ["kicked", "door", "exit"],
    "invited": ["invited", "mail", "plus"],
    "joined": ["joined", "user", "plus"],
    "left": ["left", "exit", "arrow-left"],
}

def search_iconify(keyword: str) -> list[dict]:
    """
    Search Iconify API for icons matching a keyword.
    Returns list of {prefix, name} dicts.
    """
    query = urllib.parse.quote(keyword)
    url = f"{ICONIFY_SEARCH_URL}?query={query}&prefixes={','.join(PREFERRED_PREFIXES)}&limit=10"
    
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read().decode())
            icons = data.get("icons", [])
            # Icons are returned as strings like "mdi:fridge"
            result = []
            for icon_str in icons:
                if ":" in icon_str:
                    prefix, name = icon_str.split(":", 1)
                    result.append({"prefix": prefix, "name": name})
            return result
    except Exception as e:
        print(f"[ICONIFY] Search failed for '{keyword}': {e}")
        return []

def _draw_fallback_icon(draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int, icon_type: str, fill_color: tuple):
    """Draw a simple geometric fallback icon."""
    r = max(r, 8)
    if icon_type in ["circle", "ellipse"]:
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill_color)
    elif icon_type in ["square", "rectangle", "box"]:
        draw.rectangle((cx - r, cy - r, cx + r, cy + r), fill=fill_color)
    elif icon_type in ["triangle", "play", "arrow", "arrow-up", "rocket"]:
        draw.polygon([(cx, cy - r), (cx - r, cy + r), (cx + r, cy + r)], fill=fill_color)
    elif icon_type in ["arrow-down", "down"]:
        draw.polygon([(cx, cy + r), (cx - r, cy - r), (cx + r, cy - r)], fill=fill_color)
    elif icon_type in ["arrow-left", "left", "back", "previous", "undo"]:
        draw.polygon([(cx - r, cy), (cx + r, cy - r), (cx + r, cy + r)], fill=fill_color)
    elif icon_type in ["arrow-right", "right", "forward", "next", "redo"]:
        draw.polygon([(cx + r, cy), (cx - r, cy - r), (cx - r, cy + r)], fill=fill_color)
    elif icon_type in ["heart", "love", "favorite"]:
        # Simple heart shape
        draw.polygon([
            (cx, cy + r//2),
            (cx - r//2, cy - r//2), (cx - r, cy - r//2), (cx - r//2, cy + r//4),
            (cx, cy + r), (cx + r//2, cy + r//4), (cx + r, cy - r//2), (cx + r//2, cy - r//2)
        ], fill=fill_color)
    elif icon_type in ["star", "sparkles"]:
        # 5-point star
        points = []
        for i in range(5):
            angle = i * 2 * math.pi / 5 - math.pi / 2
            points.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
            angle2 = (i + 0.5) * 2 * math.pi / 5 - math.pi / 2
            points.append((cx + (r//2) * math.cos(angle2), cy + (r//2) * math.sin(angle2)))
        draw.polygon(points, fill=fill_color)
    elif icon_type in ["cross", "plus", "add"]:
        w = max(3, r // 3)
        draw.rectangle((cx - w, cy - r, cx + w, cy + r), fill=fill_color)
        draw.rectangle((cx - r, cy - w, cx + r, cy + w), fill=fill_color)
    elif icon_type in ["x", "close", "delete", "remove", "multiply"]:
        w = max(3, r // 3)
        draw.line((cx - r, cy - r, cx + r, cy + r), fill=fill_color, width=w)
        draw.line((cx - r, cy + r, cx + r, cy - r), fill=fill_color, width=w)
    elif icon_type in ["minus", "subtract", "dash"]:
        w = max(3, r // 3)
        draw.rectangle((cx - r, cy - w, cx + r, cy + w), fill=fill_color)
    elif icon_type in ["check", "success", "done", "complete", "verify"]:
        # Checkmark
        w = max(3, r // 3)
        draw.line((cx - r//2, cy, cx - r//6, cy + r//2), fill=fill_color, width=w)
        draw.line((cx - r//6, cy + r//2, cx + r, cy - r//2), fill=fill_color, width=w)
    elif icon_type in ["gear", "settings", "cog", "preferences", "options"]:
        # Simple gear
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=fill_color, width=max(2, r//5))
        draw.ellipse((cx - r//2, cy - r//2, cx + r//2, cy + r//2), fill=fill_color)
        # Teeth
        for i in range(8):
            angle = i * math.pi / 4
            x1 = cx + (r - 2) * math.cos(angle)
            y1 = cy + (r - 2) * math.sin(angle)
            x2 = cx + (r + 4) * math.cos(angle)
            y2 = cy + (r + 4) * math.sin(angle)
            draw.line((x1, y1, x2, y2), fill=fill_color, width=max(2, r//5))
    elif icon_type in ["menu", "hamburger", "list"]:
        for i in range(3):
            y = cy - r + i * r
            draw.rectangle((cx - r, y - r//6, cx + r, y + r//6), fill=fill_color)
    elif icon_type in ["moon", "night", "dark"]:
        # Crescent moon
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill_color)
        draw.ellipse((cx - r//3, cy - r, cx + r + r//3, cy + r), fill=(0, 0, 0, 0), outline=fill_color)
    elif icon_type in ["sun", "bright", "light", "lightbulb", "bulb", "idea"]:
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill_color)
        # Rays
        for i in range(8):
            angle = i * math.pi / 4
            x1 = cx + (r + 2) * math.cos(angle)
            y1 = cy + (r + 2) * math.sin(angle)
            x2 = cx + (r + 8) * math.cos(angle)
            y2 = cy + (r + 8) * math.sin(angle)
            draw.line((x1, y1, x2, y2), fill=fill_color, width=max(2, r//5))
    elif icon_type in ["cloud"]:
        draw.ellipse((cx - r, cy - r//2, cx + r//2, cy + r//2), fill=fill_color)
        draw.ellipse((cx - r//2, cy - r, cx + r, cy + r//2), fill=fill_color)
    elif icon_type in ["drop", "water", "rain"]:
        draw.polygon([(cx, cy - r), (cx - r//2, cy + r//2), (cx, cy + r), (cx + r//2, cy + r//2)], fill=fill_color)
    elif icon_type in ["wave", "wifi", "signal", "sound", "audio", "volume"]:
        for i in range(3):
            draw.arc((cx - r + i * r//2, cy - r + i * r//2, cx + r - i * r//2, cy + r - i * r//2), 
                     -60, 60, fill=fill_color, width=max(2, r//5))
    elif icon_type in ["bolt", "electricity", "power", "energy", "flash", "spark", "impulse", "charge"]:
        # Lightning bolt
        points = [
            (cx, cy - r), (cx - r//3, cy - r//6), (cx, cy), (cx - r//3, cy + r//2),
            (cx, cy + r), (cx + r//3, cy + r//6), (cx, cy), (cx + r//3, cy - r//2)
        ]
        draw.polygon(points, fill=fill_color)
    elif icon_type in ["fire", "flame", "burn"]:
        # Flame shape
        points = [
            (cx, cy - r), (cx - r//2, cy - r//3), (cx - r//3, cy + r//3), (cx, cy + r),
            (cx + r//3, cy + r//3), (cx + r//2, cy - r//3)
        ]
        draw.polygon(points, fill=fill_color)
    elif icon_type in ["house", "home", "building"]:
        draw.rectangle((cx - r, cy, cx + r, cy + r), fill=fill_color)
        draw.polygon([(cx - r, cy), (cx, cy - r), (cx + r, cy)], fill=fill_color)
    elif icon_type in ["tree", "nature", "forest"]:
        draw.rectangle((cx - r//6, cy, cx + r//6, cy + r), fill=(100, 70, 30))
        draw.ellipse((cx - r, cy - r, cx + r, cy + r//2), fill=fill_color)
    elif icon_type in ["flower", "plant"]:
        draw.ellipse((cx - r//2, cy - r//2, cx + r//2, cy + r//2), fill=fill_color)
        draw.ellipse((cx - r, cy, cx, cy + r), fill=fill_color)
        draw.ellipse((cx, cy, cx + r, cy + r), fill=fill_color)
        draw.ellipse((cx - r//2, cy + r//2, cx + r//2, cy + r + r//2), fill=fill_color)
    elif icon_type in ["mountain", "hill"]:
        draw.polygon([(cx - r, cy + r//2), (cx, cy - r), (cx + r, cy + r//2)], fill=fill_color)
    elif icon_type in ["road", "street", "path"]:
        draw.rectangle((cx - r, cy - r//3, cx + r, cy + r//3), fill=fill_color)
        draw.line((cx - r, cy, cx + r, cy), fill=(255, 255, 255), width=2)
    elif icon_type in ["bridge", "arch"]:
        draw.arc((cx - r, cy - r, cx + r, cy + r), 0, 180, fill=fill_color, width=max(3, r//4))
    elif icon_type in ["car", "vehicle", "automobile"]:
        draw.rectangle((cx - r, cy - r//3, cx + r, cy + r//3), fill=fill_color)
        draw.ellipse((cx - r//2, cy + r//3, cx - r//6, cy + r//3 + r//3), fill=(30, 30, 30))
        draw.ellipse((cx + r//6, cy + r//3, cx + r//2, cy + r//3 + r//3), fill=(30, 30, 30))
    elif icon_type in ["bus", "truck", "van"]:
        draw.rectangle((cx - r, cy - r//2, cx + r, cy + r//2), fill=fill_color)
        draw.ellipse((cx - r//2, cy + r//2, cx - r//6, cy + r//2 + r//3), fill=(30, 30, 30))
        draw.ellipse((cx + r//6, cy + r//2, cx + r//2, cy + r//2 + r//3), fill=(30, 30, 30))
    elif icon_type in ["train", "subway", "metro"]:
        draw.rectangle((cx - r, cy - r//3, cx + r, cy + r//3), fill=fill_color)
        draw.rectangle((cx - r, cy - r//2, cx - r//2, cy + r//3), fill=fill_color)
        draw.ellipse((cx - r//2, cy + r//3, cx - r//6, cy + r//3 + r//3), fill=(30, 30, 30))
        draw.ellipse((cx + r//6, cy + r//3, cx + r//2, cy + r//3 + r//3), fill=(30, 30, 30))
    elif icon_type in ["plane", "flight", "airplane", "airport"]:
        draw.polygon([(cx - r, cy), (cx, cy - r//2), (cx + r, cy), (cx, cy + r//2)], fill=fill_color)
    elif icon_type in ["bike", "bicycle", "cycling"]:
        draw.ellipse((cx - r, cy, cx - r//2, cy + r//2), fill=fill_color)
        draw.ellipse((cx + r//2, cy, cx + r, cy + r//2), fill=fill_color)
        draw.line((cx - r//2, cy + r//4, cx + r//2, cy + r//4), fill=fill_color, width=max(2, r//6))
    elif icon_type in ["walk", "person-walking", "run", "person-running"]:
        # Simple person
        draw.ellipse((cx - r//3, cy - r, cx + r//3, cy - r//3), fill=fill_color)  # head
        draw.line((cx, cy - r//3, cx, cy + r//3), fill=fill_color, width=max(2, r//6))  # body
        draw.line((cx, cy - r//6, cx - r//2, cy + r//3), fill=fill_color, width=max(2, r//6))  # left arm
        draw.line((cx, cy - r//6, cx + r//2, cy + r//3), fill=fill_color, width=max(2, r//6))  # right arm
        draw.line((cx, cy + r//3, cx - r//3, cy + r), fill=fill_color, width=max(2, r//6))  # left leg
        draw.line((cx, cy + r//3, cx + r//3, cy + r), fill=fill_color, width=max(2, r//6))  # right leg
    elif icon_type in ["person", "user", "human", "profile", "account"]:
        draw.ellipse((cx - r//2, cy - r, cx + r//2, cy), fill=fill_color)  # head
        draw.ellipse((cx - r, cy, cx + r, cy + r), fill=fill_color)  # body
    elif icon_type in ["group", "people", "users", "team", "organization", "company"]:
        for dx in [-r, 0, r]:
            draw.ellipse((cx + dx - r//2, cy - r, cx + dx + r//2, cy), fill=fill_color)
            draw.ellipse((cx + dx - r, cy, cx + dx + r, cy + r), fill=fill_color)
    elif icon_type in ["hand", "palm", "fist"]:
        draw.ellipse((cx - r//2, cy - r//3, cx + r//2, cy + r//3), fill=fill_color)
        for i in range(4):
            fx = cx - r//2 + i * r//3
            draw.line((fx, cy + r//3, fx, cy + r), fill=fill_color, width=max(2, r//6))
    elif icon_type in ["finger", "point", "touch"]:
        draw.line((cx, cy - r, cx, cy + r//2), fill=fill_color, width=max(3, r//4))
        draw.ellipse((cx - r//4, cy - r, cx + r//4, cy - r//2), fill=fill_color)
    elif icon_type in ["face", "head"]:
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill_color)
        draw.ellipse((cx - r//3, cy - r//3, cx - r//6, cy), fill=(0, 0, 0))  # left eye
        draw.ellipse((cx + r//6, cy - r//3, cx + r//3, cy), fill=(0, 0, 0))  # right eye
        draw.ellipse((cx - r//4, cy + r//3, cx + r//4, cy + r//2), fill=(0, 0, 0))  # mouth
    elif icon_type in ["eye", "view", "visible", "show", "watch"]:
        draw.ellipse((cx - r, cy - r//2, cx + r, cy + r//2), fill=fill_color)
        draw.ellipse((cx - r//3, cy - r//4, cx + r//3, cy + r//4), fill=(0, 0, 0))
        draw.ellipse((cx - r//6, cy - r//6, cx + r//6, cy + r//6), fill=(255, 255, 255))
    elif icon_type in ["ear", "hearing", "listen"]:
        draw.ellipse((cx - r//2, cy - r//2, cx + r//2, cy + r//2), fill=fill_color)
        draw.arc((cx - r//2, cy - r//2, cx + r//2, cy + r//2), 45, 135, fill=(0, 0, 0), width=max(2, r//5))
    elif icon_type in ["mouth", "speak", "talk"]:
        draw.ellipse((cx - r, cy - r//3, cx + r, cy + r//3), fill=fill_color)
    elif icon_type in ["nose", "smell"]:
        draw.polygon([(cx, cy - r//3), (cx - r//3, cy + r//3), (cx + r//3, cy + r//3)], fill=fill_color)
    elif icon_type in ["brain", "mind", "intelligence", "thought", "idea", "neuron", "synapse"]:
        draw.ellipse((cx - r, cy - r//2, cx + r, cy + r//2), fill=fill_color)
        # Brain wrinkles
        for i in range(3):
            y = cy - r//3 + i * r//3
            draw.arc((cx - r//2, y, cx + r//2, y + r//2), 0, 180, fill=(0, 0, 0), width=max(1, r//8))
    elif icon_type in ["dna", "helix", "genetics", "gene", "evolution"]:
        # Double helix
        for i in range(4):
            y = cy - r + i * r//2
            draw.ellipse((cx - r//2, y, cx, y + r//2), outline=fill_color, width=max(2, r//5))
            draw.ellipse((cx, y, cx + r//2, y + r//2), outline=fill_color, width=max(2, r//5))
    elif icon_type in ["atom", "nuclear", "science", "physics", "chemistry", "molecule"]:
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=fill_color, width=max(2, r//5))
        draw.ellipse((cx - r//2, cy - r//2, cx + r//2, cy + r//2), fill=fill_color)
        # Orbit
        for i in range(3):
            angle = i * 2 * math.pi / 3
            x = cx + r * math.cos(angle)
            y = cy + r * math.sin(angle)
            draw.ellipse((x - r//4, y - r//4, x + r//4, y + r//4), fill=fill_color)
    elif icon_type in ["cell", "biology", "organism"]:
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=fill_color, width=max(2, r//5))
        draw.ellipse((cx - r//3, cy - r//3, cx + r//3, cy + r//3), fill=fill_color)
    elif icon_type in ["flask", "beaker", "test-tube", "tube", "lab", "experiment", "science", "chemical", "reaction"]:
        draw.rectangle((cx - r//2, cy - r, cx + r//2, cy + r//2), outline=fill_color, width=max(2, r//5))
        draw.ellipse((cx - r//2, cy + r//2 - r//4, cx + r//2, cy + r//2 + r//4), fill=fill_color)
        # Bubbles
        draw.ellipse((cx - r//4, cy - r//2, cx - r//8, cy - r//4), fill=fill_color)
        draw.ellipse((cx + r//8, cy - r//3, cx + r//4, cy - r//6), fill=fill_color)
    elif icon_type in ["microscope", "test", "check"]:
        draw.rectangle((cx - r//3, cy - r, cx + r//3, cy + r//2), fill=fill_color)
        draw.ellipse((cx - r//2, cy - r, cx + r//2, cy - r//2), fill=fill_color)
        draw.ellipse((cx - r//2, cy + r//2 - r//4, cx + r//2, cy + r//2 + r//4), fill=fill_color)
    elif icon_type in ["computer", "laptop", "desktop", "server", "cpu", "processor", "chip", "hardware"]:
        draw.rectangle((cx - r, cy - r//2, cx + r, cy + r//2), outline=fill_color, width=max(2, r//5))
        draw.rectangle((cx - r//2, cy + r//2, cx + r//2, cy + r), fill=fill_color)
        # Keys
        for i in range(3):
            for j in range(2):
                x = cx - r//2 + i * r//2 + r//6
                y = cy - r//4 + j * r//3
                draw.rectangle((x - r//8, y - r//8, x + r//8, y + r//8), fill=fill_color)
    elif icon_type in ["screen", "display", "monitor", "tv", "window", "browser", "web", "internet", "globe"]:
        draw.rectangle((cx - r, cy - r//2, cx + r, cy + r//2), outline=fill_color, width=max(2, r//5))
        draw.rectangle((cx - r + 2, cy - r//2 + 2, cx + r - 2, cy + r//2 - 2), fill=(0, 0, 0))
        if icon_type in ["globe", "internet", "web"]:
            draw.ellipse((cx - r//3, cy - r//3, cx + r//3, cy + r//3), outline=fill_color, width=max(1, r//8))
            draw.line((cx, cy - r//3, cx, cy + r//3), fill=fill_color, width=max(1, r//8))
            draw.line((cx - r//3, cy, cx + r//3, cy), fill=fill_color, width=max(1, r//8))
    elif icon_type in ["phone", "smartphone", "mobile", "tablet", "app"]:
        draw.rectangle((cx - r//2, cy - r, cx + r//2, cy + r), outline=fill_color, width=max(2, r//5), radius=r//4)
        draw.rectangle((cx - r//3, cy - r + r//4, cx + r//3, cy - r//2), fill=fill_color)
        draw.ellipse((cx - r//6, cy + r - r//3, cx + r//6, cy + r - r//6), fill=fill_color)
    elif icon_type in ["keyboard", "typewriter", "type", "code", "program", "programming", "brackets"]:
        draw.rectangle((cx - r, cy - r//3, cx + r, cy + r//3), fill=fill_color)
        for i in range(5):
            for j in range(2):
                x = cx - r + r//2 + i * r//2
                y = cy - r//4 + j * r//3
                draw.rectangle((x - r//8, y - r//8, x + r//8, y + r//8), fill=(0, 0, 0))
    elif icon_type in ["mouse", "cursor", "click", "select"]:
        draw.ellipse((cx - r//2, cy - r//2, cx + r//2, cy + r//2), fill=fill_color)
        draw.line((cx, cy - r//2, cx, cy - r), fill=fill_color, width=max(2, r//5))
    elif icon_type in ["headphone", "headset", "earphones", "earbud", "audio", "music", "sound", "volume", "speaker"]:
        draw.ellipse((cx - r, cy - r//2, cx - r//2, cy + r//2), outline=fill_color, width=max(2, r//5))
        draw.ellipse((cx + r//2, cy - r//2, cx + r, cy + r//2), outline=fill_color, width=max(2, r//5))
        draw.arc((cx - r, cy - r, cx + r, cy + r), -60, 60, fill=fill_color, width=max(2, r//5))
    elif icon_type in ["mic", "microphone", "record", "voice"]:
        draw.ellipse((cx - r//2, cy - r, cx + r//2, cy), fill=fill_color)
        draw.rectangle((cx - r//6, cy, cx + r//6, cy + r//2), fill=fill_color)
        draw.ellipse((cx - r//3, cy + r//2, cx + r//3, cy + r//2 + r//4), fill=fill_color)
    elif icon_type in ["camera", "photo", "video", "film", "movie", "cinema", "lens", "focus", "zoom", "aperture", "shutter", "flash"]:
        draw.rectangle((cx - r, cy - r//2, cx + r, cy + r//2), outline=fill_color, width=max(2, r//5))
        draw.ellipse((cx - r//2, cy - r//2, cx + r//2, cy + r//2), fill=fill_color)
        draw.ellipse((cx - r//4, cy - r//4, cx + r//4, cy + r//4), fill=(0, 0, 0))
    elif icon_type in ["music", "note", "melody", "rhythm", "beat", "song", "playlist", "concert", "stage", "band", "guitar", "piano", "drum", "violin"]:
        draw.ellipse((cx - r//3, cy + r//3, cx + r//3, cy + r), fill=fill_color)
        draw.line((cx - r//3, cy + r//3, cx - r//3, cy - r), fill=fill_color, width=max(2, r//5))
        draw.line((cx + r//3, cy + r//3, cx + r//3, cy - r), fill=fill_color, width=max(2, r//5))
        draw.polygon([(cx - r//3, cy - r), (cx - r, cy - r//2), (cx - r//3, cy)], fill=fill_color)
    elif icon_type in ["key", "lock", "unlock", "password", "secure", "permission", "authenticate", "authorize"]:
        draw.ellipse((cx - r//2, cy - r, cx + r//2, cy), fill=fill_color)
        draw.rectangle((cx - r//4, cy, cx + r//4, cy + r//2), fill=fill_color)
        if icon_type in ["lock", "secure", "permission"]:
            draw.rectangle((cx - r//3, cy - r//4, cx + r//3, cy), fill=(0, 0, 0))
        elif icon_type in ["unlock", "open"]:
            draw.arc((cx - r//3, cy - r//2, cx + r//3, cy + r//4), 0, 180, fill=(0, 0, 0), width=max(2, r//6))
    elif icon_type in ["door", "entrance", "exit", "enter", "logout", "login", "signin", "signup", "register"]:
        draw.rectangle((cx - r//2, cy - r, cx + r//2, cy + r), outline=fill_color, width=max(2, r//5))
        draw.ellipse((cx + r//4, cy - r//4, cx + r//2, cy), fill=fill_color)
    elif icon_type in ["window", "glass", "mirror", "reflection"]:
        draw.rectangle((cx - r, cy - r//2, cx + r, cy + r//2), outline=fill_color, width=max(2, r//5))
        draw.line((cx, cy - r//2, cx, cy + r//2), fill=fill_color, width=max(1, r//8))
        draw.line((cx - r, cy, cx + r, cy), fill=fill_color, width=max(1, r//8))
    elif icon_type in ["bed", "sleep", "rest", "dream", "nightmare", "wake", "alarm", "snooze"]:
        draw.rectangle((cx - r, cy - r//4, cx + r, cy + r//2), fill=fill_color)
        draw.rectangle((cx - r, cy - r//2, cx - r//2, cy - r//4), fill=fill_color)  # pillow
        draw.ellipse((cx + r//2, cy - r//2, cx + r, cy), fill=fill_color)  # pillow
    elif icon_type in ["chair", "seat", "stool", "sit", "person-sitting"]:
        draw.rectangle((cx - r//2, cy, cx + r//2, cy + r//2), fill=fill_color)  # seat
        draw.rectangle((cx - r//2, cy - r, cx + r//2, cy), outline=fill_color, width=max(2, r//5))  # back
        draw.line((cx - r//2, cy + r//2, cx - r//2, cy + r), fill=fill_color, width=max(2, r//6))
        draw.line((cx + r//2, cy + r//2, cx + r//2, cy + r), fill=fill_color, width=max(2, r//6))
    elif icon_type in ["table", "desk", "workstation"]:
        draw.rectangle((cx - r, cy - r//6, cx + r, cy + r//6), fill=fill_color)
        for dx in [-r + r//4, r - r//4]:
            draw.line((cx + dx, cy + r//6, cx + dx, cy + r//2), fill=fill_color, width=max(2, r//6))
    elif icon_type in ["book", "read", "library", "magazine", "document", "file", "paper", "folder", "directory"]:
        draw.rectangle((cx - r//2, cy - r, cx + r//2, cy + r), outline=fill_color, width=max(2, r//5))
        draw.line((cx, cy - r, cx, cy + r), fill=fill_color, width=max(1, r//8))
        # Pages
        for i in range(3):
            y = cy - r + r//2 + i * r//2
            draw.line((cx - r//3, y, cx + r//3, y), fill=fill_color, width=max(1, r//8))
    elif icon_type in ["pen", "pencil", "write", "edit", "draw", "create", "creator"]:
        draw.line((cx, cy - r, cx - r//4, cy + r), fill=fill_color, width=max(2, r//5))
        draw.line((cx, cy - r, cx + r//4, cy + r), fill=fill_color, width=max(2, r//5))
        draw.line((cx - r//6, cy - r//2, cx + r//6, cy - r//2), fill=fill_color, width=max(1, r//8))
    elif icon_type in ["scissors", "cut", "split", "divide", "ungroup"]:
        draw.ellipse((cx - r, cy - r//2, cx, cy + r//2), outline=fill_color, width=max(2, r//5))
        draw.ellipse((cx, cy - r//2, cx + r, cy + r//2), outline=fill_color, width=max(2, r//5))
        draw.line((cx - r, cy - r//2, cx, cy + r//2), fill=fill_color, width=max(2, r//5))
        draw.line((cx, cy - r//2, cx + r, cy + r//2), fill=fill_color, width=max(2, r//5))
    elif icon_type in ["clipboard", "copy", "paste", "document"]:
        draw.rectangle((cx - r//2, cy - r, cx + r//2, cy + r), outline=fill_color, width=max(2, r//5))
        draw.rectangle((cx - r//2, cy - r - r//4, cx + r//2, cy - r + r//4), fill=fill_color)
        draw.line((cx - r//4, cy - r//2, cx + r//4, cy - r//2), fill=fill_color, width=max(1, r//8))
        draw.line((cx - r//4, cy, cx + r//4, cy), fill=fill_color, width=max(1, r//8))
    elif icon_type in ["trash", "delete", "remove", "bin"]:
        draw.rectangle((cx - r//2, cy - r, cx + r//2, cy + r//2), outline=fill_color, width=max(2, r//5))
        draw.rectangle((cx - r//3, cy - r - r//3, cx + r//3, cy - r), fill=fill_color)
        draw.line((cx - r//4, cy - r//2, cx - r//4, cy + r//4), fill=fill_color, width=max(1, r//8))
        draw.line((cx, cy - r//2, cx, cy + r//4), fill=fill_color, width=max(1, r//8))
        draw.line((cx + r//4, cy - r//2, cx + r//4, cy + r//4), fill=fill_color, width=max(1, r//8))
    elif icon_type in ["folder", "directory", "file"]:
        draw.rectangle((cx - r//2, cy - r//2, cx + r//2, cy + r//2), outline=fill_color, width=max(2, r//5))
        draw.rectangle((cx - r//2, cy - r//2 - r//4, cx, cy - r//2), fill=fill_color)
    elif icon_type in ["tag", "label", "price", "bookmark", "flag", "bookmark"]:
        draw.polygon([(cx - r//2, cy - r), (cx + r//2, cy - r), (cx + r//2, cy + r//2), (cx, cy + r), (cx - r//2, cy + r//2)], fill=fill_color)
    elif icon_type in ["gift", "present", "box", "surprise", "party", "celebration", "cake", "birthday", "anniversary", "wedding"]:
        draw.rectangle((cx - r//2, cy - r//2, cx + r//2, cy + r//2), fill=fill_color)
        draw.rectangle((cx - r//4, cy - r//2, cx + r//4, cy + r//2), fill=(255, 255, 255))
        draw.rectangle((cx - r//2, cy - r//4, cx + r//2, cy + r//4), fill=(255, 255, 255))
    elif icon_type in ["balloon", "confetti", "sparkles", "magic", "effect"]:
        for i in range(5):
            angle = i * 2 * math.pi / 5
            x = cx + r * math.cos(angle)
            y = cy + r * math.sin(angle)
            draw.ellipse((x - r//3, y - r//3, x + r//3, y + r//3), fill=fill_color)
    elif icon_type in ["trophy", "award", "medal", "prize", "win", "rank", "leaderboard", "star"]:
        draw.polygon([(cx, cy - r), (cx - r//2, cy), (cx + r//2, cy)], fill=fill_color)
        draw.rectangle((cx - r//4, cy, cx + r//4, cy + r//2), fill=fill_color)
        draw.ellipse((cx - r//2, cy + r//2, cx + r//2, cy + r//2 + r//4), fill=fill_color)
    elif icon_type in ["shopping-cart", "cart", "buy", "shop", "store", "market", "basket"]:
        draw.rectangle((cx - r//2, cy - r//2, cx + r//2, cy + r//2), outline=fill_color, width=max(2, r//5))
        draw.ellipse((cx - r//2, cy + r//2, cx - r//4, cy + r//2 + r//4), fill=fill_color)
        draw.ellipse((cx + r//4, cy + r//2, cx + r//2, cy + r//2 + r//4), fill=fill_color)
        draw.line((cx - r//2, cy - r//2, cx - r//2, cy - r), fill=fill_color, width=max(2, r//5))
    elif icon_type in ["credit-card", "card", "payment", "pay", "wallet", "money", "dollar", "cash", "coin", "bank", "finance", "budget", "save", "spend", "invest", "stock", "crypto", "bitcoin"]:
        draw.rectangle((cx - r, cy - r//2, cx + r, cy + r//2), outline=fill_color, width=max(2, r//5), radius=r//8)
        draw.line((cx - r//2, cy - r//4, cx + r//2, cy - r//4), fill=fill_color, width=max(1, r//8))
        draw.line((cx - r//2, cy, cx + r//2, cy), fill=fill_color, width=max(1, r//8))
        draw.line((cx - r//2, cy + r//4, cx + r//2, cy + r//4), fill=fill_color, width=max(1, r//8))
    elif icon_type in ["calendar", "schedule", "plan", "date", "appointment", "meeting", "deadline", "timer", "clock", "watch", "time", "alarm", "hourglass", "stopwatch"]:
        draw.rectangle((cx - r, cy - r, cx + r, cy + r), outline=fill_color, width=max(2, r//5))
        draw.rectangle((cx - r, cy - r, cx + r, cy - r//2), fill=fill_color)
        draw.line((cx, cy - r//4, cx, cy + r//4), fill=fill_color, width=max(2, r//5))
        draw.line((cx, cy - r//4, cx + r//3, cy), fill=fill_color, width=max(2, r//5))
    elif icon_type in ["heart", "health", "medical", "doctor", "hospital", "fit", "healthy", "life", "love", "like", "favorite"]:
        # Heart
        draw.polygon([
            (cx, cy + r//2),
            (cx - r//2, cy - r//2), (cx - r, cy - r//2), (cx - r//2, cy + r//4),
            (cx, cy + r), (cx + r//2, cy + r//4), (cx + r, cy - r//2), (cx + r//2, cy - r//2)
        ], fill=fill_color)
    elif icon_type in ["pill", "medicine", "tablet", "capsule", "dose", "syringe", "shot", "vaccine", "injection", "pharmacy", "prescription", "treatment"]:
        draw.rectangle((cx - r//2, cy - r//2, cx + r//2, cy + r//2), fill=fill_color)
        draw.line((cx, cy - r//2, cx, cy + r//2), fill=(255, 255, 255), width=max(1, r//8))
    elif icon_type in ["thermometer", "fever", "temperature", "cold", "flu", "virus", "bacteria", "germ", "immune", "shield", "protection"]:
        draw.rectangle((cx - r//4, cy - r, cx + r//4, cy + r//2), fill=fill_color)
        draw.ellipse((cx - r//2, cy + r//2 - r//4, cx + r//2, cy + r//2 + r//4), fill=fill_color)
        # Mercury
        draw.rectangle((cx - r//6, cy - r//2, cx + r//6, cy + r//4), fill=(255, 50, 50))
    elif icon_type in ["dumbbell", "weight", "exercise", "workout", "gym", "fitness", "muscle", "strong", "run", "walk", "swim", "bike", "yoga", "stretch"]:
        draw.line((cx - r, cy, cx + r, cy), fill=fill_color, width=max(3, r//4))
        draw.ellipse((cx - r, cy - r//3, cx - r//2, cy + r//3), fill=fill_color)
        draw.ellipse((cx + r//2, cy - r//3, cx + r, cy + r//3), fill=fill_color)
    elif icon_type in ["scale", "measure", "ruler", "size", "width", "height", "depth"]:
        draw.line((cx - r, cy, cx + r, cy), fill=fill_color, width=max(2, r//5))
        draw.ellipse((cx - r, cy - r//3, cx - r//2, cy + r//3), fill=fill_color)
        draw.ellipse((cx + r//2, cy - r//3, cx + r, cy + r//3), fill=fill_color)
        draw.line((cx - r//2, cy - r//2, cx - r//2, cy - r), fill=fill_color, width=max(1, r//8))
        draw.line((cx + r//2, cy - r//2, cx + r//2, cy - r), fill=fill_color, width=max(1, r//8))
    elif icon_type in ["chart", "graph", "data", "statistics", "analytics", "progress", "loading", "spinner", "score", "rating", "rank"]:
        # Bar chart
        for i in range(4):
            x = cx - r + i * r//2 + r//4
            h = r//2 + (i * r//4) % r
            draw.rectangle((x - r//6, cy + r//2 - h, x + r//6, cy + r//2), fill=fill_color)
    elif icon_type in ["database", "storage", "cloud", "server", "backup", "sync", "upload", "download", "stream", "network", "connection", "wifi", "signal", "bluetooth", "5g"]:
        draw.ellipse((cx - r//2, cy - r//4, cx + r//2, cy + r//4), fill=fill_color)
        draw.ellipse((cx - r//2, cy - r//4 - r//8, cx + r//2, cy + r//4 - r//8), outline=fill_color, width=max(1, r//8))
        draw.ellipse((cx - r//2, cy + r//4, cx + r//2, cy + r//4 + r//8), outline=fill_color, width=max(1, r//8))
    elif icon_type in ["robot", "ai", "android", "bot", "artificial", "intelligence"]:
        draw.rectangle((cx - r//2, cy - r//2, cx + r//2, cy + r//2), outline=fill_color, width=max(2, r//5))
        draw.ellipse((cx - r//3, cy - r//3, cx - r//6, cy), fill=fill_color)  # left eye
        draw.ellipse((cx + r//6, cy - r//3, cx + r//3, cy), fill=fill_color)  # right eye
        draw.line((cx - r//2, cy + r//2, cx - r//2 - r//4, cy + r), fill=fill_color, width=max(2, r//5))
        draw.line((cx + r//2, cy + r//2, cx + r//2 + r//4, cy + r), fill=fill_color, width=max(2, r//5))
    elif icon_type in ["bug", "insect", "issue", "error", "warning", "alert"]:
        draw.ellipse((cx - r//2, cy - r//2, cx + r//2, cy + r//2), fill=fill_color)
        draw.ellipse((cx - r, cy - r//4, cx, cy + r//4), fill=fill_color)
        draw.ellipse((cx, cy - r//4, cx + r, cy + r//4), fill=fill_color)
        draw.line((cx - r//2, cy - r//2, cx - r, cy - r), fill=fill_color, width=max(1, r//8))
        draw.line((cx + r//2, cy - r//2, cx + r, cy - r), fill=fill_color, width=max(1, r//8))
        draw.line((cx - r//2, cy + r//2, cx - r, cy + r), fill=fill_color, width=max(1, r//8))
        draw.line((cx + r//2, cy + r//2, cx + r, cy + r), fill=fill_color, width=max(1, r//8))
    elif icon_type in ["feature", "star", "sparkles", "new", "innovation"]:
        # Star with sparkles
        points = []
        for i in range(5):
            angle = i * 2 * math.pi / 5 - math.pi / 2
            points.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
            angle2 = (i + 0.5) * 2 * math.pi / 5 - math.pi / 2
            points.append((cx + (r//2) * math.cos(angle2), cy + (r//2) * math.sin(angle2)))
        draw.polygon(points, fill=fill_color)
        # Extra sparkles
        for i in range(4):
            angle = i * math.pi / 2
            x = cx + (r + r//2) * math.cos(angle)
            y = cy + (r + r//2) * math.sin(angle)
            draw.ellipse((x - r//4, y - r//4, x + r//4, y + r//4), fill=fill_color)
    elif icon_type in ["request", "feedback", "review", "rating", "score", "support", "help", "chat", "message", "bot", "ticket"]:
        draw.rectangle((cx - r, cy - r//2, cx + r, cy + r//2), outline=fill_color, width=max(2, r//5), radius=r//4)
        draw.ellipse((cx - r//3, cy - r//4, cx + r//3, cy + r//4), fill=fill_color)
    elif icon_type in ["palette", "color", "paint", "red", "blue", "green", "yellow", "orange", "purple", "pink", "brown", "black", "white", "gray", "grey", "hue", "saturation", "contrast", "bright", "dark", "light", "shadow", "filter", "blur", "sharp", "noise", "grain", "vignette"]:
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=fill_color, width=max(2, r//5))
        for i in range(6):
            angle = i * math.pi / 3
            x = cx + r//2 * math.cos(angle)
            y = cy + r//2 * math.sin(angle)
            draw.ellipse((x - r//4, y - r//4, x + r//4, y + r//4), fill=fill_color)
    elif icon_type in ["shape", "square", "circle", "triangle", "rectangle", "oval", "ellipse", "polygon", "hexagon", "star", "heart", "round", "radius", "corner", "border", "frame", "align", "center", "left", "right", "top", "bottom", "middle", "space", "gap", "margin", "padding", "width", "height", "depth", "layer", "group", "merge", "split", "join", "connect", "disconnect", "attach", "detach", "hide", "show", "visible", "invisible", "select", "deselect", "all", "none", "invert", "reverse", "forward", "back", "first", "last", "north", "south", "east", "west", "corner", "edge", "side", "front", "behind", "above", "below", "between", "inside", "outside"]:
        # Default geometric shapes
        if "circle" in icon_type or "round" in icon_type or "oval" in icon_type or "ellipse" in icon_type:
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill_color)
        elif "triangle" in icon_type or "play" in icon_type:
            draw.polygon([(cx, cy - r), (cx - r, cy + r), (cx + r, cy + r)], fill=fill_color)
        elif "star" in icon_type:
            points = []
            for i in range(5):
                angle = i * 2 * math.pi / 5 - math.pi / 2
                points.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
                angle2 = (i + 0.5) * 2 * math.pi / 5 - math.pi / 2
                points.append((cx + (r//2) * math.cos(angle2), cy + (r//2) * math.sin(angle2)))
            draw.polygon(points, fill=fill_color)
        elif "heart" in icon_type:
            draw.polygon([
                (cx, cy + r//2),
                (cx - r//2, cy - r//2), (cx - r, cy - r//2), (cx - r//2, cy + r//4),
                (cx, cy + r), (cx + r//2, cy + r//4), (cx + r, cy - r//2), (cx + r//2, cy - r//2)
            ], fill=fill_color)
        elif "hexagon" in icon_type or "polygon" in icon_type:
            points = []
            for i in range(6):
                angle = i * math.pi / 3 - math.pi / 6
                points.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
            draw.polygon(points, fill=fill_color)
        else:
            draw.rectangle((cx - r, cy - r, cx + r, cy + r), fill=fill_color)
    else:
        # Ultimate fallback: simple circle
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill_color)


def _create_fallback_icon_image(icon_type: str, size: int, theme: dict) -> Image.Image:
    """Create a fallback icon image programmatically."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    cx, cy = size // 2, size // 2
    r = size // 2 - 4
    
    # Use accent color from theme
    fill_color = theme.get("accent", (80, 200, 255, 255))
    if len(fill_color) == 3:
        fill_color = (*fill_color, 255)
    
    _draw_fallback_icon(draw, cx, cy, r, icon_type, fill_color)
    return img


def download_icon(prefix: str, name: str, size: int = 600, theme: dict | None = None) -> Image.Image | None:
    """
    Download SVG from Iconify API and convert to PNG using cairosvg.
    Falls back to programmatic icons if offline, network fails, or cairosvg unavailable.
    """
    cache_path = ICON_CACHE / f"{prefix}_{name}_{size}.png"
    
    if cache_path.exists():
        try:
            return Image.open(cache_path).convert("RGBA")
        except Exception:
            pass
    
    # If offline mode, use fallback immediately
    if ICONIFY_OFFLINE:
        print(f"[ICONIFY] Offline mode - using fallback for {prefix}:{name}")
        fallback_types = FALLBACK_ICONS.get(name, FALLBACK_ICONS.get("default", ["circle"]))
        return _create_fallback_icon_image(fallback_types[0], size, theme or {})
    
    # Try SVG endpoint
    svg_url = f"{ICONIFY_DOWNLOAD_URL}/{prefix}/{name}.svg"
    
    try:
        req = urllib.request.Request(svg_url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=ICONIFY_TIMEOUT) as response:
            svg_data = response.read().decode('utf-8')
        
        # Convert SVG to PNG using cairosvg
        try:
            import cairosvg
            png_data = cairosvg.svg2png(
                bytestring=svg_data.encode('utf-8'),
                output_width=size,
                output_height=size,
                background_color='transparent'
            )
            
            img = Image.open(io.BytesIO(png_data)).convert("RGBA")
            img.save(cache_path, "PNG", optimize=True)
            return img
        except ImportError:
            print(f"[ICONIFY] cairosvg not available, using fallback for {prefix}:{name}")
            fallback_types = FALLBACK_ICONS.get(name, FALLBACK_ICONS.get("default", ["circle"]))
            return _create_fallback_icon_image(fallback_types[0], size, theme or {})
    except Exception as e:
        print(f"[ICONIFY] Download failed for {prefix}:{name}: {e}")
        # Fallback to programmatic icon
        fallback_types = FALLBACK_ICONS.get(name, FALLBACK_ICONS.get("default", ["circle"]))
        return _create_fallback_icon_image(fallback_types[0], size, theme or {})

def find_best_icon(keywords: list[str], theme: dict | None = None) -> tuple[str, str] | None:
    """
    Find the best matching icon for a list of keywords.
    Returns (prefix, name) or None.
    In offline mode, returns a fallback icon name.
    """
    for kw in keywords:
        icons = search_iconify(kw)
        if icons:
            # Prefer flat/emoji styles
            for icon in icons:
                if icon["prefix"] in ["noto", "fluent-emoji-flat", "twemoji"]:
                    return icon["prefix"], icon["name"]
            return icons[0]["prefix"], icons[0]["name"]
    
    # If no icons found, return a fallback
    if ICONIFY_OFFLINE:
        # Return first keyword as fallback
        return "fallback", keywords[0] if keywords else "default"
    
    return None

def extract_keywords(text: str) -> list[str]:
    """
    Extract relevant visual keywords from narration text.
    """
    text_lower = text.lower()
    found_keywords = []
    
    # Check for multi-word phrases first
    phrases = [
        "light bulb", "fridge", "refrigerator", "microwave", "cell phone", 
        "smart phone", "credit card", "traffic light", "stop sign",
        "coffee cup", "water bottle", "shopping cart", "traffic jam",
        "gas station", "charging station", "bus stop", "train station",
        "airport terminal", "movie theater", "shopping mall", "grocery store",
        "convenience store", "fast food", "traffic signal", "cross walk",
        "side walk", "bike lane", "parking lot", "parking garage",
        "drive thru", "car wash", "oil change", "tire pressure",
        "check engine", "low fuel", "flat tire", "dead battery",
        "jump start", "tow truck", "road side", "emergency brake",
        "hand brake", "gear shift", "steering wheel", "dashboard",
        "rear view", "side mirror", "blind spot", "turn signal",
        "hazard light", "high beam", "low beam", "fog light",
        "windshield", "wiper blade", "washer fluid", "ice scraper",
        "snow brush", "tire chain", "spare tire", "jack stand",
        "lug wrench", "owner manual", "glove box", "cup holder",
        "phone mount", "charger cable", "aux cord", "bluetooth",
        "apple carplay", "android auto", "navigation", "gps maps",
        "traffic alert", "speed trap", "red light", "speed camera",
        "parking meter", "parking app", "valet parking", "handicap spot",
        "electric vehicle", "hybrid car", "plug in", "charge port",
        "supercharger", "destination charger", "home charger", "wall connector",
        "mobile connector", "charge rate", "battery percent", "range estimate",
        "energy usage", "trip meter", "odometer", "tire config",
        "wheel size", "brake pads", "rotor wear", "fluid level",
        "coolant temp", "oil life", "filter status", "wiper life",
        "key fob", "remote start", "keyless entry", "push button",
        "start stop", "auto hold", "hill assist", "park assist",
        "blind spot", "lane keep", "adaptive cruise", "traffic aware",
        "autopilot", "full self", "navigate on", "auto lane",
        "auto park", "summon", "smart summon", "reverse summon",
        "sentry mode", "dashcam", "track mode", "drift mode",
        "launch control", "line lock", "burnout", "drag strip",
        "road course", "lap timer", "g meter", "brake force",
        "tire temp", "tire pressure", "coolant temp", "oil temp",
        "oil pressure", "fuel pressure", "boost pressure", "intake temp",
        "exhaust temp", "lambda", "afr", "knock", "timing",
        "fuel trim", "load", "rpm", "speed", "gear", "throttle",
        "brake", "clutch", "steering", "suspension", "alignment",
        "camber", "caster", "toe", "ride height", "spring rate",
        "damping", "sway bar", "bushing", "ball joint", "tie rod",
        "control arm", "subframe", "chassis", "roll cage", "harness",
        "seat", "belt", "helmet", "hans", "fire", "extinguisher",
        "kill switch", "battery", "disconnect", "fuel", "cell",
        "foam", "bladder", "pump", "filter", "regulator", "line",
        "rail", "injector", "return", "vent", "charcoal", "canister",
        "evap", "purge", "solenoid", "leak", "detection", "test",
        "smog", "inspection", "sticker", "registration", "title",
        "vin", "plate", "tag", "insurance", "policy", "card",
        "license", "permit", "endorsement", "restriction", "class",
        "commercial", "hazmat", "passenger", "tanker", "doubles",
        "triples", "air brake", "combination", "vehicle", "inspection",
        "pre trip", "post trip", "dvir", "log", "book", "eld",
        "hours", "service", "duty", "drive", "sleeper", "off",
        "on", "break", "lunch", "fuel", "food", "rest", "area",
        "scale", "weight", "station", "dot", "number", "mc",
        "authority", "insurance", "cargo", "securement", "strap",
        "chain", "binder", "tarp", "cover", "edge", "corner",
        "protector", "dunnage", "block", "brace", "bulkhead",
        "header", "board", "deck", "floor", "wall", "roof",
        "door", "lock", "hinge", "seal", "gasket", "latch",
        "handle", "step", "grab", "rail", "light", "reflector",
        "tape", "mud", "flap", "splash", "guard", "fender",
        "quarter", "panel", "rocker", "cab", "corner", "steps",
        "fairing", "visor", "sun", "shade", "mirror", "arm",
        "bracket", "mount", "bolt", "nut", "washer", "screw",
        "clip", "rivet", "weld", "adhesive", "sealant", "primer",
        "paint", "clear", "coat", "wrap", "vinyl", "decal",
        "sticker", "badge", "emblem", "logo", "name", "plate",
        "model", "trim", "package", "option", "code", "vin",
        "build", "date", "plant", "sequence", "number", "color",
        "interior", "exterior", "upholstery", "leather", "cloth",
        "vinyl", "suede", "alcantara", "carbon", "fiber", "wood",
        "metal", "plastic", "rubber", "carpet", "mat", "liner",
        "trim", "panel", "dash", "console", "door", "pillar",
        "headliner", "visor", "mirror", "light", "map", "dome",
        "courtesy", "puddle", "ambient", "mood", "rgb", "led",
        "strip", "tube", "fiber", "optic", "laser", "projector",
        "halogen", "xenon", "hid", "ballast", "igniter", "bulb",
        "socket", "harness", "connector", "pin", "terminal", "wire",
        "cable", "loom", "sheath", "tape", "tie", "clip", "mount",
        "ground", "strap", "bolt", "stud", "nut", "washer", "screw"
    ]
    
    for phrase in phrases:
        if phrase in text_lower:
            found_keywords.append(phrase.replace(" ", "_"))
    
    # Check single keywords
    for kw in KEYWORD_TO_ICONS.keys():
        if kw in text_lower and kw not in [k.replace("_", " ") for k in found_keywords]:
            found_keywords.append(kw)
    
    # Return unique keywords, prioritizing longer matches
    seen = set()
    unique = []
    for kw in sorted(found_keywords, key=len, reverse=True):
        base = kw.replace("_", " ")
        if base not in seen:
            seen.add(base)
            unique.append(kw)
    
    return unique[:5]  # Limit to top 5 keywords


def generate_scene_composition(scene_text: str, theme: dict, scene_idx: int, seed: int) -> Image.Image:
    """
    Generate a full-screen 9:16 scene composition with:
    - Dark slate/neon grid background
    - Relevant Iconify icons as main visual elements
    - Smooth Ken Burns zoom/pan animation parameters
    - Slide-in transitions
    """
    rng = random.Random(seed + scene_idx * 1000)
    
    # Extract keywords and find icons
    keywords = extract_keywords(scene_text)
    print(f"[ICONIFY] Scene {scene_idx}: keywords={keywords}")
    
    icon_results = []
    for kw in keywords:
        icon_names = KEYWORD_TO_ICONS.get(kw, [kw])
        icon_match = find_best_icon(icon_names, theme)
        if icon_match:
            prefix, name = icon_match
            icon_img = download_icon(prefix, name, size=512, theme=theme)
            if icon_img:
                icon_results.append({
                    "keyword": kw,
                    "prefix": prefix,
                    "name": name,
                    "image": icon_img
                })
                print(f"[ICONIFY]   Found: {prefix}:{name} for '{kw}'")
    
    # If no icons found, use a default fallback
    if not icon_results:
        fallback_type = FALLBACK_ICONS.get("default", ["circle"])[0]
        icon_img = _create_fallback_icon_image(fallback_type, 512, theme)
        if icon_img:
            icon_results.append({
                "keyword": "default",
                "prefix": "fallback",
                "name": fallback_type,
                "image": icon_img
            })
    
    # Create base background
    img = create_animated_background(theme, scene_idx, seed)
    
    # Compose icons onto background
    img = compose_icons_on_background(img, icon_results, theme, scene_idx, rng)
    
    return img


def create_animated_background(theme: dict, scene_idx: int, seed: int) -> Image.Image:
    """Create the dark slate/neon grid background with baked grain."""
    rng = random.Random(seed + scene_idx * 100)
    W, H = TARGET_W, TARGET_H
    
    # Use the existing optimized background generator
    gy_1d = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    gx_1d = np.linspace(0, 1, W, dtype=np.float32)[None, :]
    yy = gy_1d * 0.7 + gx_1d * 0.3
    yy = yy[:, :, None]
    top = np.array(theme["bg"], np.float32)[None, None, :]
    arr = top * (1 - yy * 0.4) + top * (yy * 0.4)
    
    # Vignette
    gx, gy = np.meshgrid(gx_1d[0], gy_1d[:, 0], indexing='xy')
    cx, cy = W / 2, H * 0.35
    dx = (gx * W - cx) / (W * 0.6)
    dy = (gy * H - cy) / (H * 0.5)
    vignette = 1 - np.clip(dx * dx + dy * dy, 0, 1) * 0.5
    arr *= vignette[:, :, None]
    
    # Static grid base
    grid_x = (np.abs(np.sin(gx * 40)) < 0.003).astype(np.float32)
    grid_y = (np.abs(np.sin(gy * 30)) < 0.003).astype(np.float32)
    grid = ((grid_x + grid_y) > 0).astype(np.float32)[:, :, None]
    grid_color = np.array(theme["grid"], np.float32)[None, None, :] * 0.15
    arr += grid * grid_color
    
    # Accent glow
    d2 = ((gx - 0.5) / 0.4) ** 2 + ((gy - 0.35) / 0.35) ** 2
    glow = np.exp(-d2 * 2.5)[:, :, None] * np.array(theme["accent"], np.float32)[None, None, :] * 0.08
    arr += glow
    
    # Bake film grain
    gn = np.random.default_rng(7).integers(0, 255, (max(2, H // 2), max(2, W // 2)), dtype=np.uint8)
    ga = Image.fromarray(gn, "L").resize((W, H), Image.Resampling.NEAREST).point(lambda v: 8 if v > 180 else 0)
    arr += np.asarray(ga, dtype=np.float32)[:, :, None]
    
    base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    
    # Add floating particles
    d = ImageDraw.Draw(base, "RGBA")
    for _ in range(20):
        x = rng.randint(0, W)
        y = rng.randint(0, H)
        r = rng.randint(2, 6)
        a = rng.randint(10, 50)
        c = rng.choice([theme["accent"], theme["accent2"], theme["text"]])
        d.ellipse((x - r * 2, y - r * 2, x + r * 2, y + r * 2), fill=(*c, a // 4))
        d.ellipse((x - r * 1.4, y - r * 1.4, x + r * 1.4, y + r * 1.4), fill=(*c, a // 2))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(*c, a))
    
    return base


def compose_icons_on_background(bg: Image.Image, icons: list[dict], theme: dict, scene_idx: int, rng: random.Random) -> Image.Image:
    """Compose icons onto background with proper layout and effects."""
    img = bg.copy()
    d = ImageDraw.Draw(img, "RGBA")
    W, H = TARGET_W, TARGET_H
    
    if not icons:
        return img
    
    # Determine layout based on number of icons
    n = len(icons)
    
    # Main icon (largest, center-ish)
    main_icon_data = icons[0]
    main_icon = main_icon_data["image"]
    
    # Scale main icon to ~40% of screen height
    target_h = int(H * 0.4)
    aspect = main_icon.width / main_icon.height
    target_w = int(target_h * aspect)
    main_icon = main_icon.resize((target_w, target_h), Image.Resampling.LANCZOS)
    
    # Position: center horizontally, slightly above vertical center
    main_x = (W - target_w) // 2
    main_y = int(H * 0.35) - target_h // 2
    
    # Add glow behind main icon
    glow_radius = max(target_w, target_h) // 2 + 40
    glow_x = main_x + target_w // 2
    glow_y = main_y + target_h // 2
    for i in range(5):
        r = glow_radius - i * 15
        alpha = 30 - i * 5
        d.ellipse((glow_x - r, glow_y - r, glow_x + r, glow_y + r), 
                  fill=(*theme["accent"], alpha))
    
    # Add subtle ring animation hint
    for i in range(3):
        r = glow_radius + 20 + i * 25
        d.ellipse((glow_x - r, glow_y - r, glow_x + r, glow_y + r),
                  outline=(*theme["accent2"], 40 - i * 10), width=2)
    
    # Paste main icon with slight offset for depth
    shadow_offset = 8
    shadow = Image.new("RGBA", main_icon.size, (0, 0, 0, 0))
    shadow.paste(main_icon, (0, 0), main_icon.split()[-1] if main_icon.mode == "RGBA" else None)
    # Blur shadow
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=15))
    # Darken shadow
    shadow_data = shadow.getdata()
    new_shadow = []
    for pixel in shadow_data:
        new_shadow.append((0, 0, 0, min(pixel[3], 100)))
    shadow.putdata(new_shadow)
    
    img.paste(shadow, (main_x + shadow_offset, main_y + shadow_offset), shadow)
    img.paste(main_icon, (main_x, main_y), main_icon.split()[-1] if main_icon.mode == "RGBA" else None)
    
    # Secondary icons (smaller, positioned around)
    if n > 1:
        for i, icon_data in enumerate(icons[1:4]):  # Max 3 secondary
            sec_icon = icon_data["image"]
            target_h2 = int(H * 0.18)
            aspect2 = sec_icon.width / sec_icon.height
            target_w2 = int(target_h2 * aspect2)
            sec_icon = sec_icon.resize((target_w2, target_h2), Image.Resampling.LANCZOS)
            
            # Position around main icon
            angle = (i * 2 * math.pi / max(1, n-1)) + rng.uniform(-0.3, 0.3)
            radius = max(W, H) * 0.35
            sec_x = int(glow_x + radius * math.cos(angle) - target_w2 // 2)
            sec_y = int(glow_y + radius * math.sin(angle) - target_h2 // 2)
            
            # Clamp
            sec_x = max(50, min(sec_x, W - target_w2 - 50))
            sec_y = max(100, min(sec_y, H - target_h2 - 100))
            
            # Glow for secondary
            sr = max(target_w2, target_h2) // 2 + 20
            for j in range(3):
                rr = sr - j * 8
                d.ellipse((sec_x + target_w2//2 - rr, sec_y + target_h2//2 - rr,
                          sec_x + target_w2//2 + rr, sec_y + target_h2//2 + rr),
                          fill=(*theme["accent2"], 15 - j * 5))
            
            # Shadow
            shadow2 = sec_icon.filter(ImageFilter.GaussianBlur(radius=8))
            shadow2_data = shadow2.getdata()
            new_shadow2 = []
            for pixel in shadow2_data:
                new_shadow2.append((0, 0, 0, min(pixel[3], 80)))
            shadow2.putdata(new_shadow2)
            
            img.paste(shadow2, (sec_x + 5, sec_y + 5), shadow2)
            img.paste(sec_icon, (sec_x, sec_y), sec_icon.split()[-1] if sec_icon.mode == "RGBA" else None)
    
    # Add subtle connecting lines between icons (circuit-like)
    if n > 1:
        points = [(glow_x, glow_y)]
        for i, icon_data in enumerate(icons[1:4]):
            angle = (i * 2 * math.pi / max(1, n-1))
            radius = max(W, H) * 0.35
            points.append((
                int(glow_x + radius * math.cos(angle)),
                int(glow_y + radius * math.sin(angle))
            ))
        
        # Draw subtle connections
        for i, pt in enumerate(points[1:]):
            d.line([points[0], pt], fill=(*theme["accent"], 30), width=1)
            # Add small nodes
            d.ellipse((pt[0] - 4, pt[1] - 4, pt[0] + 4, pt[1] + 4), 
                      fill=(*theme["accent"], 80))
    
    return img


_KB_SCALED_CACHE = {}  # (id(base_img), new_w, new_h) -> scaled Image
KB_MAX_CACHE = 64

def apply_ken_burns_animation(base_img: Image.Image, scene_prog: float, scene_idx: int, seed: int) -> Image.Image:
    """
    Apply smooth Ken Burns zoom/pan to the composed scene.
    Lightweight: quantized zoom steps + cached scaled versions + fast BILINEAR.
    Crops to TARGET_W x TARGET_H (the actual render size).
    """
    W, H = TARGET_W, TARGET_H
    
    # Deterministic animation type per scene
    anim_types = ["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down",
                  "zoom_in_pan", "zoom_out_pan", "diagonal_pan"]
    anim_type = anim_types[scene_idx % len(anim_types)]
    
    # Quantize progress to 24 steps -> only 24 resize ops per scene (cached)
    prog_q = round(clamp(scene_prog, 0, 1) * 24) / 24.0
    
    # Calculate transform
    if anim_type == "zoom_in":
        zoom = 1.0 + 0.08 * ease_out_cubic(prog_q)
        offset_x = 0
        offset_y = 0
    elif anim_type == "zoom_out":
        zoom = 1.08 - 0.08 * ease_out_cubic(prog_q)
        offset_x = 0
        offset_y = 0
    elif anim_type == "pan_left":
        zoom = 1.12
        offset_x = -0.15 * ease_in_out_cubic(prog_q) * W
        offset_y = 0
    elif anim_type == "pan_right":
        zoom = 1.12
        offset_x = 0.15 * ease_in_out_cubic(prog_q) * W
        offset_y = 0
    elif anim_type == "pan_up":
        zoom = 1.12
        offset_x = 0
        offset_y = -0.15 * ease_in_out_cubic(prog_q) * H
    elif anim_type == "pan_down":
        zoom = 1.12
        offset_x = 0
        offset_y = 0.15 * ease_in_out_cubic(prog_q) * H
    elif anim_type == "zoom_in_pan":
        zoom = 1.0 + 0.05 * ease_out_cubic(prog_q)
        offset_x = 0.08 * math.sin(prog_q * 2 * math.pi) * W
        offset_y = 0.08 * math.cos(prog_q * 2 * math.pi * 0.7) * H
    elif anim_type == "zoom_out_pan":
        zoom = 1.05 - 0.05 * ease_out_cubic(prog_q)
        offset_x = -0.06 * math.sin(prog_q * 2 * math.pi * 0.5) * W
        offset_y = 0.06 * math.cos(prog_q * 2 * math.pi * 0.3) * H
    else:  # diagonal_pan
        zoom = 1.10
        offset_x = 0.12 * ease_in_out_cubic(prog_q) * W * (1 if scene_idx % 2 == 0 else -1)
        offset_y = 0.12 * ease_in_out_cubic(prog_q) * H * (1 if scene_idx % 3 == 0 else -1)
    
    # Quantize zoom so resize results are cacheable
    zoom_q = round(zoom * 100) / 100.0
    new_w = int(W * zoom_q)
    new_h = int(H * zoom_q)
    
    cache_key = (id(base_img), new_w, new_h)
    scaled = _KB_SCALED_CACHE.get(cache_key)
    if scaled is None:
        scaled = base_img.resize((new_w, new_h), Image.Resampling.BILINEAR)
        if len(_KB_SCALED_CACHE) >= KB_MAX_CACHE:
            _KB_SCALED_CACHE.clear()
        _KB_SCALED_CACHE[cache_key] = scaled
    
    crop_x = (new_w - W) // 2 + int(offset_x)
    crop_y = (new_h - H) // 2 + int(offset_y)
    
    crop_x = max(0, min(crop_x, new_w - W))
    crop_y = max(0, min(crop_y, new_h - H))
    
    cropped = scaled.crop((crop_x, crop_y, crop_x + W, crop_y + H))
    
    return cropped.copy()


def generate_all_scene_visuals(
    scene_texts: list[str],
    theme: dict,
    base_seed: int,
    width: int = 1080,
    height: int = 1920
) -> list[Image.Image]:
    """
    Main entry point: Generate all scene base images (without Ken Burns).
    Ken Burns is applied per-frame in render.py.
    """
    set_render_size(width, height)
    print(f"[ICONIFY] Generating {len(scene_texts)} scene compositions at {TARGET_W}x{TARGET_H}...")
    if ICONIFY_OFFLINE:
        print("[ICONIFY] Offline mode enabled - using programmatic fallback icons")
    
    scenes = []
    for i, text in enumerate(scene_texts):
        print(f"[ICONIFY] Scene {i}: \"{text[:60]}...\"")
        try:
            scene_img = generate_scene_composition(text, theme, i, base_seed)
            scenes.append(scene_img)
        except Exception as e:
            print(f"[ICONIFY] ERROR generating scene {i}: {e}")
            # Create a fallback background-only scene
            fallback = create_animated_background(theme, i, base_seed)
            scenes.append(fallback)
    
    print(f"[ICONIFY] Successfully generated {len(scenes)} scene compositions")
    return scenes


def ensure_word_spacing(text: str) -> str:
    """Ensure proper spacing between words (fix 'Youopen' -> 'You open')."""
    # Add space after punctuation if missing
    text = re.sub(r'([.!?])([A-Za-z])', r'\1 \2', text)
    # Add space between lowercase and uppercase (camelCase boundary) - DO THIS FIRST
    text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)
    # Add space between uppercase followed by lowercase+uppercase (e.g., "YouOpen" -> "You Open")
    text = re.sub(r'([A-Z])([A-Z][a-z])', r'\1 \2', text)
    # Fix common English concatenations (pronouns + verbs, articles + nouns, etc.)
    # Pattern: Known word followed by lowercase letters without space
    # Sort by length descending to match longer words first (avoid prefix matches)
    # Include "It" to handle "Itopen" -> "It open" before single-letter "I" matches
    common_starts = [
        "These", "Those", "They", "This", "That", "You", "We", "She", "The", "An", "It"
    ]
    # Build a single regex with all words, longest first
    # Match at start of string or after whitespace, then exact word, then 2+ lowercase
    pattern = r'(^|\s)(' + '|'.join(re.escape(w) for w in common_starts) + r')([a-z]{2,})\b'
    text = re.sub(pattern, r'\1\2 \3', text)
    # Fix single-letter words at start followed by lowercase (e.g., "Iopen" -> "I open", "Aquick" -> "A quick")
    # Match single capital letter at start of string or after space, followed by 4+ lowercase
    # Require 4+ lowercase to reduce false positives (e.g., "It" won't match as "I" + "t")
    text = re.sub(r'(^|\s)([AI])([a-z]{4,})\b', r'\1\2 \3', text)
    # Fix common contractions
    text = re.sub(r'\b(\w+)([\'’])(s|re|ve|ll|d|t|m)\b', r"\1\2\3", text)
    # Normalize multiple spaces
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def build_caption_chunks_fixed(
    words: list[dict],
    max_chars: int = 28,
    max_words: int = 4,
    max_gap: float = 0.45
) -> list[dict]:
    """
    Build caption chunks with GUARANTEED proper word spacing.
    """
    # First, ensure all words have proper spacing
    for w in words:
        w["word"] = ensure_word_spacing(w["word"])
    
    groups, cur = [], []
    NO_BREAK_AFTER = {"at", "the", "a", "an", "to", "of", "in", "on", "for", "with", "your", "you", "is", "and", "or", "but"}
    
    for w in words:
        if cur:
            gap = w["start"] - cur[-1]["end"]
            joined = " ".join([c["word"] for c in cur] + [w["word"]])
            last = cur[-1]["word"].strip(".,!?").lower()
            # Don't break after articles/prepositions, but still respect max_words limit
            if last in NO_BREAK_AFTER and len(cur) < max_words:
                pass
            elif gap > max_gap or len(cur) >= max_words or len(joined) > max_chars:
                groups.append(cur)
                cur = []
        cur.append(w)
        if re.search(r"[.!?]$", w["word"]) and len(cur) >= 2:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    
    out = []
    for k, g in enumerate(groups):
        st, en = g[0]["start"], g[-1]["end"]
        nxt = groups[k + 1][0]["start"] if k + 1 < len(groups) else en + 0.8
        out.append({"words": g, "start": st, "end": en, "show_end": min(nxt, en + 0.9)})
    return out


# Easing functions (duplicated here for standalone use)
def clamp(v, lo, hi): return lo if v < lo else hi if v > hi else v
def ease_out_cubic(t): t = clamp(t, 0, 1); return 1 - (1 - t) ** 3
def ease_out_back(t): t = clamp(t, 0, 1); c = 1.70158; return 1 + c * (t - 1) ** 3 + (c - 1) * (t - 1) ** 2
def ease_in_out_cubic(t): t = clamp(t, 0, 1); return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2

# ─────────────────────────── SOFT SFX GENERATION ───────────────────────────

def generate_soft_transition_sfx(
    events: list[dict],
    duration: float,
    path: Path,
    sr: int = 44100
):
    """Generate soft, subtle transition swooshes at -20dB."""
    import numpy as np
    import wave
    
    n = int(duration * sr) + sr // 2
    buf = np.zeros(n, np.float32)
    rng = np.random.default_rng(42)
    
    for e in events:
        st = int(max(0, e["start"] - 0.02) * sr)
        L = int(0.4 * sr)
        if st + L > n:
            L = n - st
        if L <= 0:
            continue
        
        tt = np.arange(L) / sr
        env = np.exp(-((tt - 0.15) / 0.12) ** 2)
        
        noise = rng.normal(0, 1, L).astype(np.float32)
        hp = np.zeros(L, np.float32)
        hp[0] = noise[0]
        for i in range(1, L):
            hp[i] = 0.95 * (hp[i-1] + noise[i] - noise[i-1])
        
        sweep_freq = 2000 - 1500 * (tt / 0.4)
        phase = np.cumsum(2 * np.pi * sweep_freq / sr)
        tonal = np.sin(phase) * 0.3
        
        sig = (hp * 0.7 + tonal * 0.3) * env
        sig = sig * 0.1  # -20dB
        
        buf[st:st+L] += sig.astype(np.float32)
    
    # Soft background ambience
    ambience_dur = min(duration, 10.0)
    amb_n = int(ambience_dur * sr)
    amb_tt = np.arange(amb_n) / sr
    drone = np.sin(2 * np.pi * 55 * amb_tt) * 0.02 * np.exp(-amb_tt * 0.05)
    buf[:amb_n] += drone
    
    buf = np.clip(buf, -1, 1)
    
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((buf * 32767).astype(np.int16).tobytes())


def generate_smooth_music_wav(
    duration: float,
    path: Path,
    seed: int,
    sr: int = 44100
):
    """Generate smooth, unobtrusive background music."""
    import numpy as np
    import wave
    
    n = int(duration * sr)
    buf = np.zeros(n, np.float32)
    rng = np.random.default_rng(seed)
    
    chords = [
        [110.0, 164.81, 220.0],
        [98.0, 146.83, 196.0],
        [87.31, 130.81, 174.61],
        [110.0, 164.81, 220.0],
    ]
    chord_dur = duration / len(chords)
    
    for ci, chord in enumerate(chords):
        start = int(ci * chord_dur * sr)
        end = min(n, int((ci + 1) * chord_dur * sr))
        L = end - start
        if L <= 0:
            continue
        tt = np.arange(L) / sr
        env = np.exp(-tt * 0.3) * (1 - tt / (L/sr)) ** 0.3
        
        sig = np.zeros(L, np.float32)
        for freq in chord:
            sig += np.sin(2 * np.pi * freq * tt) * 0.15
            sig += np.sin(2 * np.pi * freq * 2 * tt) * 0.05
        
        pad_freq = chord[0] / 2
        sig += np.sin(2 * np.pi * pad_freq * tt) * 0.08
        
        buf[start:end] += sig * env
    
    kick_times = np.arange(0, duration, 2.0)
    for kt in kick_times:
        idx = int(kt * sr)
        if idx + int(0.3 * sr) < n:
            ktt = np.arange(int(0.3 * sr)) / sr
            kick = np.sin(2 * np.pi * (80 - 40 * ktt / 0.3) * ktt) * np.exp(-ktt * 20)
            buf[idx:idx+len(kick)] += kick * 0.08
    
    buf = np.clip(buf, -1, 1) * 0.06
    
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes((buf * 32767).astype(np.int16).tobytes())


# ─────────────────────────── MAIN EXPORTS ───────────────────────────

__all__ = [
    "generate_all_scene_visuals",
    "apply_ken_burns_animation",
    "set_render_size",
    "generate_soft_transition_sfx",
    "generate_smooth_music_wav",
    "ensure_word_spacing",
    "build_caption_chunks_fixed",
    "WIDTH",
    "HEIGHT",
]

if __name__ == "__main__":
    # Quick test
    from render import THEMES, pick_theme
    import random
    rng = random.Random(42)
    theme = pick_theme({"theme": "box-world"}, rng)
    
    test_lines = [
        "You open the fridge and the light floods the kitchen.",
        "The neuron fires and the signal races down the axon.",
        "If you walk on a road at night, your shadow stretches long.",
        "The microwave beeps and you take out hot food.",
        "Your phone buzzes with a notification.",
    ]
    
    print("Testing Iconify-based scene generation...")
    scenes = generate_all_scene_visuals(test_lines, theme, 12345)
    
    for i, img in enumerate(scenes):
        img.save(f"/tmp/test_scene_{i}.png")
        print(f"Saved test_scene_{i}.png ({img.size})")