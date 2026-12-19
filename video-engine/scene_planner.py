#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║  THE MAYBE LOOP — SCENE PLANNER  (Remotion + Three.js)               ║
║                                                                      ║
║  Maps every narration line to a 3D scene template, 3D object type,   ║
║  camera angle, colour theme and mood.                                ║
║                                                                      ║
║  Primary planner : NVIDIA NIM  (NVIDIA_NIM_API_KEY)                   ║
║  Fallback planner: deterministic smart keyword scoring (offline)     ║
║                                                                      ║
║  Output: props.json — the Remotion input-props document consumed by  ║
║  `npx remotion render src/index.ts ExplainerVideo out.mp4            ║
║                    --props=props.json --gl=swangle`                   ║
║                                                                      ║
║  CLI                                                                    ║
║    python scene_planner.py <spec.json> --out props.json               ║
║    python scene_planner.py --job <job.json> --out props.json           ║
╚══════════════════════════════════════════════════════════════════════╝
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

# ─────────────────────────── CONFIG ───────────────────────────
NIM_API_BASE = os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1")
NIM_MODEL = os.getenv("NVIDIA_NIM_SCENE_MODEL", os.getenv("NVIDIA_NIM_MODEL", "nvidia/nemotron-3.5-bolt-e4b"))
NIM_API_KEY = os.getenv("NVIDIA_NIM_API_KEY") or os.getenv("NVIDIA_API_KEY") or ""
REQUEST_TIMEOUT = int(os.getenv("NIM_TIMEOUT", "45"))
MAX_LINES_PER_LLM_CALL = int(os.getenv("NIM_MAX_LINES", "40"))
PLANNER_MODE = os.getenv("PLANNER", "nim").strip().lower()

TEMPLATES = ("human", "object", "comparison", "custom_dynamic")
OBJECT_TYPES = (
    "box", "door", "switch", "gear", "brain", "chart",
    "bulb", "orb", "cube", "lock",
    # Topic-specific procedural 3D scenes (one per narration topic):
    "undersea_cable", "ocean_globe", "shark_ocean", "ship_anchor",
    "laser_beam", "garden_hose", "fridge_door", "mechanical_switch",
    "brain_waves", "car_windshield", "bar_chart", "split_pedestals",
    "walking_character",
)
# Action animations available to custom_dynamic scenes (driven by Remotion
# spring() & interpolate() inside DynamicGeminiScene).
ACTION_ANIMATIONS = (
    "swing_door",
    "shatter_burst",
    "piston_press",
    "liquid_flow",
    "flow_particles",
    "zoom_cutaway",
    "pulse_wave",
    "collide_impact",
    "orbit_spin",
    "float",
    "none",
)
CAMERA_ANGLES = (
    "orbit-low", "orbit-high", "close-up", "wide", "top-down", "side", "dolly-in",
)
# Per-scene camera choreography for custom_dynamic scenes (handled by
# CameraRig.tsx).
CAMERA_CHOREOGRAPHY = (
    "dolly_in",
    "orbit_sweep",
    "impact_shake",
    "isometric_pan",
    "none",
)
# Composable 3D primitive kinds for custom_dynamic assemblies (3-7 per scene).
PRIMITIVE_KINDS = (
    "box", "sphere", "cylinder", "torus", "cone", "ring",
    "tube_arc", "arrow", "particle_stream", "wave_plane",
)
# Custom 3D asset concepts (complex assemblies beyond basic primitives).
# NIM picks one per custom_dynamic scene based on the narration topic.
ASSET_CONCEPTS = (
    "gear_mechanism",
    "circuit_board",
    "brain_section",
    "liquid_tank",
    "cable_cross_section",
    "engine_piston",
    "atom_model",
    "door_lock",
    "heart_rate",
    "data_stream",
    "none",
)
COLOR_THEMES = ("box-world", "box-world neon", "box-world chapters")
MOODS = ("curious", "dramatic", "energizing", "calm", "mysterious", "playful")

# ─────────────────────────── 3D COLOUR PALETTES ───────────────────────────
# Mirrors src/theme.ts in remotion-app — keep the two in sync.
THEME_PALETTES = {
    "box-world": {
        "bgTop": "#0A0C18",
        "bgBottom": "#060710",
        "grid": "#425AA0",
        "glow": "#3CA0FF",
        "accents": ["#46CDFF", "#7D8CFF", "#3CE6C8"],
        "accent2": "#FFBE46",
        "text": "#F2F6FF",
        "dim": "#98A4C0",
        "floor": "#0E1426",
        "fog": "#0A0C18",
    },
    "box-world neon": {
        "bgTop": "#12071E",
        "bgBottom": "#08030F",
        "grid": "#8C46DC",
        "glow": "#E13CE1",
        "accents": ["#FF4BD2", "#965FFF", "#FF7D5F"],
        "accent2": "#46FFD2",
        "text": "#FFFAFF",
        "dim": "#CDAFF0",
        "floor": "#1A0B28",
        "fog": "#12071E",
    },
    "box-world chapters": {
        "bgTop": "#081113",
        "bgBottom": "#040A0C",
        "grid": "#3C9678",
        "glow": "#32D296",
        "accents": ["#4BE6A0", "#7DDC5F", "#55C8FF"],
        "accent2": "#FFB43C",
        "text": "#F0FCF6",
        "dim": "#98BCAC",
        "floor": "#0C1A1A",
        "fog": "#081113",
    },
}
DEFAULT_THEME = "box-world"

# ─────────────────────────── KEYWORD TABLES ───────────────────────────
HUMAN_KEYWORDS = {
    "you", "your", "we", "us", "our", "i", "me", "my", "he", "she", "they", "them",
    "person", "people", "human", "humans", "someone", "somebody", "everyone",
    "walk", "walking", "walked", "walks", "stride", "step", "steps", "running",
    "habit", "habits", "routine", "routines", "behavior", "behaviour",
    "brain", "mind", "head", "body", "hand", "hands", "eyes", "face", "feet",
    "feel", "feels", "feeling", "feelings", "think", "thinks", "thought",
    "sleep", "eat", "eats", "eating", "drink", "cook", "read", "study",
    "morning", "night", "daily", "everyday", "life", "work", "school", "home",
    "friend", "friends", "family", "child", "kids", "student", "employees",
    "emotion", "stress", "anxiety", "lazy", "tired", "hungry", "bored",
    "emotionally", "psychology", "psychological", "instinct", "reflex",
}

OBJECT_KEYWORDS = {
    "switch", "button", "lever", "plunger", "circuit", "wire", "wires", "fuse",
    "door", "doors", "light", "lights", "bulb", "lamp", "power", "electricity",
    "battery", "motor", "engine", "machine", "mechanism", "mechanisms", "gear",
    "gears", "cog", "spring", "springs", "box", "boxes", "container", "valve",
    "pipe", "pipes", "lock", "padlock", "phone", "laptop", "computer", "tv",
    "fridge", "refrigerator", "microwave", "oven", "stove", "car", "cars",
    "watch", "clock", "thermostat", "sensor", "chip", "screen", "keyboard",
    "remote", "key", "keys", "radio", "speaker", "headphones", "battery",
    "electric", "electronic", "electronics", "gadget", "device", "appliance",
    "appliances", "hardware", "software", "code", "server", "robot",
    "feeder", "boiler", "furnace", "fan", "pump", "sensor", "detector",
}

COMPARISON_KEYWORDS = {
    "before", "after", "myth", "fact", "facts", "versus", "vs", "instead",
    "compared", "compare", "comparison", "difference", "differences",
    "than", "twice", "double", "half", "percent", "%", "million", "billion",
    "trillion", "times", "faster", "slower", "more", "less", "better", "worse",
    "old", "new", "old-school", "modern", "past", "future", "true", "false",
    "wrong", "right", "actually", "really", "bigger", "smaller", "higher",
    "lower", "cheaper", "pricier", "without", "versary", "rather",
}

NUMBER_RE = re.compile(
    r"(?:\$|€|£)?\d[\d,]*(?:\.\d+)?\s*(?:%|percent|x|×|k|m|bn|million|billion|trillion|hours?|hrs?|minutes?|mins?|seconds?|secs?|days?|weeks?|months?|years?|dollars?|usd)?",
    re.IGNORECASE,
)

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "if", "of", "to", "in", "on", "at",
    "for", "with", "from", "by", "as", "is", "are", "was", "were", "be", "been",
    "being", "it", "its", "this", "that", "these", "those", "there", "here",
    "you", "your", "yours", "we", "our", "they", "them", "their", "he", "she",
    "his", "her", "i", "me", "my", "not", "no", "so", "just", "very", "really",
    "actually", "when", "what", "why", "how", "then", "than", "now", "one",
    "two", "do", "does", "did", "can", "could", "will", "would", "should",
    "have", "has", "had", "get", "gets", "got", "make", "makes", "made",
}

# object type → trigger words (first match wins, longest phrase first)
OBJECT_TRIGGERS = [
    ("switch", ["door switch", "switch", "lever", "plunger", "button", "trigger", "contact", "circuit", "wire"]),
    ("door", ["door", "hatch", "lid", "flap", "gate"]),
    ("gear", ["gearbox", "transmission", "clutch", "motor", "rotor", "piston", "engine", "gear", "gears", "cog", "cogs"]),
    ("brain", ["brain", "neural", "neurons", "neuron", "mind", "dopamine", "amygdala"]),
    ("chart", ["chart", "charts", "graph", "graphs", "bar chart", "data", "statistics", "stats"]),
    ("bulb", ["lightbulb", "filament", "backlight", "bulb", "lamp", "led", "light"]),
    ("lock", ["lock", "padlock", "latch", "keyhole"]),
    ("orb", ["magnet", "sphere", "ball", "wave", "signal", "energy", "radiation", "frequency"]),
    ("cube", ["sensor", "detector", "chip", "screen", "window", "glass", "panel", "cube", "block", "blocks", "brick", "package", "parcel", "box", "phone", "smartphone", "laptop", "tablet", "computer"]),
]

# keyword → topic-specific 3D scene type (longest/most specific phrase first)
# Used so the visual depicts the actual topic mentioned in the narration.
TOPIC_TRIGGERS = [
    ("undersea_cable", ["undersea cable", "fiber optic", "submarine cable", "glass core", "laser pulse", "cable"]),
    ("ocean_globe", ["globe", "earth", "continent", "ocean arc", "fiber arc", "world"]),
    ("shark_ocean", ["shark", "dorsal fin", "seabed", "ocean surface", "orca"]),
    ("ship_anchor", ["anchor", "ship", "boat", "snag", "descending"]),
    ("laser_beam", ["laser", "glass tube", "total internal reflection", "beam"]),
    ("garden_hose", ["garden hose", "hose", "tube", "snapping", "tension", "bending"]),
    ("fridge_door", ["fridge", "refrigerator", "fridge door", "door hinge", "light snaps on"]),
    ("mechanical_switch", ["mechanical switch", "toggle", "lever", "plunger", "circuit"]),
    ("brain_waves", ["brain waves", "neural", "brain", "mind", "dopamine", "amygdala"]),
    ("car_windshield", ["windshield", "car", "wiper", "headlight", "car glass"]),
    ("bar_chart", ["bar chart", "graph", "stats", "statistics", "data"]),
    ("split_pedestals", ["versus", "vs", "split", "myth", "fact", "before", "after"]),
    ("walking_character", ["walk", "walking", "habit", "routine", "human", "person"]),
]

# ═══════════════════════════════════════════════════════════════════════════════
# NARRATION → VISUAL MAPPING
# Maps spoken concepts to (object_type, action_animation, camera_choreography,
# label_hint, style_preference). Used so every narration line triggers the
# matching 3D action instead of a generic placeholder.
# ═══════════════════════════════════════════════════════════════════════════════
NARRATION_TO_VISUAL = [
    # ── door / fridge / hatch ──
    ("fridge", "door", "swing_door", "dolly_in", "FRIDGE DOOR", "box-world"),
    ("refrigerator", "door", "swing_door", "dolly_in", "FRIDGE DOOR", "box-world"),
    ("door", "door", "swing_door", "dolly_in", "DOOR", "box-world"),
    ("door hinge", "door", "swing_door", "dolly_in", "DOOR HINGE", "box-world"),
    ("lid", "door", "swing_door", "dolly_in", "LID", "box-world"),
    ("hatch", "door", "swing_door", "dolly_in", "HATCH", "box-world"),
    ("gate", "door", "swing_door", "dolly_in", "GATE", "box-world"),
    ("flap", "door", "swing_door", "dolly_in", "FLAP", "box-world"),

    # ── switch / button / circuit ──
    ("switch", "switch", "piston_press", "close-up", "SWITCH", "box-world neon"),
    ("button", "switch", "piston_press", "close-up", "BUTTON", "box-world neon"),
    ("lever", "switch", "piston_press", "close-up", "LEVER", "box-world neon"),
    ("plunger", "switch", "piston_press", "close-up", "PLUNGER", "box-world neon"),
    ("circuit", "switch", "piston_press", "close-up", "CIRCUIT", "box-world neon"),
    ("wire", "switch", "piston_press", "close-up", "WIRE", "box-world neon"),
    ("trigger", "switch", "piston_press", "close-up", "TRIGGER", "box-world neon"),

    # ── glass / shatter ──
    ("glass", "cube", "shatter_burst", "impact_shake", "GLASS", "box-world chapters"),
    ("shatter", "cube", "shatter_burst", "impact_shake", "SHATTER", "box-world chapters"),
    ("crack", "cube", "shatter_burst", "impact_shake", "CRACK", "box-world chapters"),
    ("break", "cube", "shatter_burst", "impact_shake", "BREAK", "box-world chapters"),
    ("snap", "cube", "shatter_burst", "impact_shake", "SNAP", "box-world chapters"),

    # ── piston / press / compress ──
    ("press", "box", "piston_press", "close-up", "PRESS", "box-world"),
    ("piston", "gear", "piston_press", "close-up", "PISTON", "box-world"),
    ("compress", "box", "piston_press", "close-up", "COMPRESS", "box-world"),
    ("squeeze", "box", "piston_press", "close-up", "SQUEEZE", "box-world"),
    ("bond", "box", "piston_press", "close-up", "BOND", "box-world"),
    ("layer", "box", "piston_press", "close-up", "LAYER", "box-world"),

    # ── flow / liquid / electricity / laser ──
    ("flow", "orb", "flow_particles", "orbit_sweep", "FLOW", "box-world neon"),
    ("liquid", "orb", "liquid_flow", "orbit_sweep", "LIQUID", "box-world"),
    ("blood", "orb", "liquid_flow", "orbit_sweep", "BLOOD", "box-world chapters"),
    ("electricity", "orb", "flow_particles", "orbit_sweep", "ELECTRICITY", "box-world neon"),
    ("laser", "cube", "flow_particles", "orbit_sweep", "LASER", "box-world neon"),
    ("water", "orb", "liquid_flow", "orbit_sweep", "WATER", "box-world"),
    ("current", "orb", "flow_particles", "orbit_sweep", "CURRENT", "box-world neon"),

    # ── pulse / wave / signal ──
    ("pulse", "orb", "pulse_wave", "orbit_sweep", "PULSE", "box-world chapters"),
    ("wave", "orb", "pulse_wave", "orbit_sweep", "WAVE", "box-world chapters"),
    ("signal", "orb", "pulse_wave", "orbit_sweep", "SIGNAL", "box-world neon"),
    ("heartbeat", "orb", "pulse_wave", "orbit_sweep", "HEARTBEAT", "box-world chapters"),
    ("nerve", "brain", "pulse_wave", "orbit_sweep", "NERVE", "box-world chapters"),
    ("wifi", "orb", "pulse_wave", "orbit_sweep", "WI-FI", "box-world neon"),
    ("heat", "orb", "pulse_wave", "orbit_sweep", "HEAT", "box-world chapters"),

    # ── collide / hit / impact ──
    ("collide", "box", "collide_impact", "impact_shake", "COLLIDE", "box-world"),
    ("impact", "box", "collide_impact", "impact_shake", "IMPACT", "box-world"),
    ("hit", "box", "collide_impact", "impact_shake", "HIT", "box-world"),
    ("hammer", "box", "collide_impact", "impact_shake", "HAMMER", "box-world"),
    ("anchor", "ship_anchor", "collide_impact", "impact_shake", "ANCHOR", "box-world chapters"),
    ("snag", "ship_anchor", "collide_impact", "impact_shake", "SNAG", "box-world chapters"),

    # ── orbit / spin / space / atom ──
    ("orbit", "orb", "orbit_spin", "orbit_sweep", "ORBIT", "box-world chapters"),
    ("spin", "orb", "orbit_spin", "orbit_sweep", "SPIN", "box-world chapters"),
    ("atom", "orb", "orbit_spin", "orbit_sweep", "ATOM", "box-world chapters"),
    ("nucleus", "orb", "orbit_spin", "orbit_sweep", "NUCLEUS", "box-world chapters"),
    ("space", "orb", "orbit_spin", "orbit_sweep", "SPACE", "box-world chapters"),
    ("solar", "orb", "orbit_spin", "orbit_sweep", "SOLAR", "box-world chapters"),

    # ── float / zero gravity ──
    ("float", "orb", "float", "isometric_pan", "FLOAT", "box-world chapters"),
    ("zero gravity", "orb", "float", "isometric_pan", "ZERO G", "box-world chapters"),
    ("weightless", "orb", "float", "isometric_pan", "WEIGHTLESS", "box-world chapters"),

    # ── cutaway / reveal / inside ──
    ("cutaway", "cube", "zoom_cutaway", "dolly_in", "CORE", "box-world neon"),
    ("reveal", "cube", "zoom_cutaway", "dolly_in", "REVEAL", "box-world neon"),
    ("inside", "cube", "zoom_cutaway", "dolly_in", "INSIDE", "box-world neon"),
    ("core", "cube", "zoom_cutaway", "dolly_in", "CORE", "box-world neon"),
    ("armor", "cube", "zoom_cutaway", "dolly_in", "ARMOR", "box-world chapters"),

    # ── brain / neural / mind ──
    ("brain", "brain", "orbit_spin", "orbit_sweep", "BRAIN", "box-world chapters"),
    ("neural", "brain", "pulse_wave", "orbit_sweep", "NEURAL", "box-world chapters"),
    ("mind", "brain", "orbit_spin", "orbit_sweep", "MIND", "box-world chapters"),
    ("thought", "brain", "pulse_wave", "orbit_sweep", "THOUGHT", "box-world chapters"),
    ("memory", "brain", "orbit_spin", "orbit_sweep", "MEMORY", "box-world chapters"),
    ("dopamine", "brain", "pulse_wave", "orbit_sweep", "DOPAMINE", "box-world chapters"),
    ("amygdala", "brain", "pulse_wave", "orbit_sweep", "AMYGDALA", "box-world chapters"),

    # ── chart / data / stats ──
    ("chart", "chart", "orbit_spin", "isometric_pan", "CHART", "box-world chapters"),
    ("graph", "chart", "orbit_spin", "isometric_pan", "GRAPH", "box-world chapters"),
    ("data", "chart", "orbit_spin", "isometric_pan", "DATA", "box-world chapters"),
    ("statistics", "chart", "orbit_spin", "isometric_pan", "STATS", "box-world chapters"),
    ("percent", "chart", "orbit_spin", "isometric_pan", "PERCENT", "box-world chapters"),
    ("number", "chart", "orbit_spin", "isometric_pan", "NUMBER", "box-world chapters"),

    # ── comparison / myth vs fact ──
    ("myth", "split_pedestals", "orbit_spin", "isometric_pan", "MYTH", "box-world"),
    ("fact", "split_pedestals", "orbit_spin", "isometric_pan", "FACT", "box-world"),
    ("before", "split_pedestals", "orbit_spin", "isometric_pan", "BEFORE", "box-world"),
    ("after", "split_pedestals", "orbit_spin", "isometric_pan", "AFTER", "box-world"),
    ("versus", "split_pedestals", "orbit_spin", "isometric_pan", "VS", "box-world"),
    ("vs", "split_pedestals", "orbit_spin", "isometric_pan", "VS", "box-world"),

    # ── bulb / light ──
    ("bulb", "bulb", "orbit_spin", "close-up", "BULB", "box-world neon"),
    ("lamp", "bulb", "orbit_spin", "close-up", "LAMP", "box-world neon"),
    ("light", "bulb", "orbit_spin", "close-up", "LIGHT", "box-world neon"),
    ("glow", "bulb", "orbit_spin", "close-up", "GLOW", "box-world neon"),
    ("filament", "bulb", "orbit_spin", "close-up", "FILAMENT", "box-world neon"),

    # ── lock ──
    ("lock", "lock", "piston_press", "close-up", "LOCK", "box-world"),
    ("padlock", "lock", "piston_press", "close-up", "PADLOCK", "box-world"),
    ("latch", "lock", "piston_press", "close-up", "LATCH", "box-world"),
    ("keyhole", "lock", "piston_press", "close-up", "KEYHOLE", "box-world"),

    # ── car / vehicle ──
    ("car", "cube", "orbit_spin", "orbit_sweep", "CAR", "box-world chapters"),
    ("windshield", "cube", "orbit_spin", "orbit_sweep", "WINDSHIELD", "box-world chapters"),
    ("headlight", "cube", "orbit_spin", "close-up", "HEADLIGHT", "box-world chapters"),
    ("wiper", "cube", "orbit_spin", "orbit_sweep", "WIPER", "box-world chapters"),

    # ── walking / habit / human ──
    ("walk", "walking_character", "none", "orbit-low", "WALK", "box-world"),
    ("walking", "walking_character", "none", "orbit-low", "WALK", "box-world"),
    ("habit", "walking_character", "none", "orbit-low", "HABIT", "box-world"),
    ("routine", "walking_character", "none", "orbit-low", "ROUTINE", "box-world"),
    ("human", "walking_character", "none", "orbit-low", "HUMAN", "box-world"),
    ("person", "walking_character", "none", "orbit-low", "PERSON", "box-world"),
]


def match_narration_to_visual(text: str) -> dict | None:
    """Match a narration line to a 3D visual configuration.

    Returns a dict with object_type, action_animation, camera_choreography,
    label_hint, style_preference, or None when no concept matches.
    Longest trigger phrase wins so "fridge door" beats bare "door".
    """
    tl = " " + text.lower() + " "
    best = None
    best_len = 0
    for concept, otype, action, choreo, label, style in NARRATION_TO_VISUAL:
        # word-boundary aware match
        if re.search(r"(?<![a-z])" + re.escape(concept) + r"(?![a-z])", tl):
            if len(concept) > best_len:
                best = {
                    "object_type": otype,
                    "action_animation": action,
                    "camera_choreography": choreo,
                    "label_hint": label,
                    "style_preference": style,
                }
                best_len = len(concept)
    return best


def extract_object_type(text: str) -> str:
    tl = " " + text.lower() + " "
    # First try the narration-to-visual mapping for precise matching
    match = match_narration_to_visual(text)
    if match:
        return match["object_type"]
    best = None
    best_len = 0
    for otype, triggers in OBJECT_TRIGGERS:
        for trig in triggers:
            if re.search(r"(?<![a-z])" + re.escape(trig) + r"(?![a-z])", tl):
                if len(trig) > best_len:
                    best, best_len = otype, len(trig)
    return best or "box"


def extract_topic(text: str) -> str | None:
    """Return the topic-specific scene type for a line, or None.

    First match wins; longer phrases take precedence so "fiber optic" beats
    the bare "cable". Returns None when no topic keyword is present.
    """
    tl = " " + text.lower() + " "
    best = None
    best_len = 0
    for otype, triggers in TOPIC_TRIGGERS:
        for trig in triggers:
            if re.search(r"(?<![a-z])" + re.escape(trig) + r"(?![a-z])", tl):
                if len(trig) > best_len:
                    best, best_len = otype, len(trig)
    return best
    return best


# ─────────────────────────── SMALL HELPERS ───────────────────────────
def slugify(s: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", str(s)).strip("-").lower()
    return s[:48] or "short"


# Words that legitimately begin with one of the common words we try to split
# ("we", "she", "the", "an", "it", "i", "a", ...). Without this list the repair
# would turn "Weird" into "We ird".
_WORD_SPLIT_BLOCKLIST = set("""
again against agree ahead alarm album alert alike alive allow alone along aloud alter among ample anchor
android andrew anger angle animal ankle answer ancient another ant any apart apple apply april arena arise
arm armor around array arrow aside asset atlas avoid award aware
beard began begin behalf belief belong below beneath beside besides better between beyond big blood board
body book both bottle bought bound box boy brain bread break breath bridge bright bring broad brother budget
building business buy
calm came camp can candle canvas cap capital captain card care career carry case cash catch cause cell
center central century chair chance change channel chapter charge chart cheap check chest chief child
children choose city civil claim class clean clear climb clock close cloth cloud coast coat code coffee
cold collect color column combine come comfort common company complete complex concern condition confirm
connect consider contact contain content continue contract control cook cool copy corner cost could count
country couple course court cover crack create crowd culture cup current cut
daily damage dance danger dark data date daughter dawn deal dear death decide deep degree design desk detail
develop die difference different difficult dinner direct direction dirty discover discuss dish distance
doctor does dog done door double doubt down draw dream dress drink drive drop dry during dust duty
each early earth east easy eat edge education effect effort eight either electric else email empty end
energy engine english enjoy enough enter environment equal error escape especially even evening event ever
every everyone everything exact example except exist expect experience explain express extra eye
face fact fail fair fall family famous far farm fast father favor fear feature feed feel few field fight
figure file fill film final finally financial find fine finger finish fire first fish fit five fix flag
flat flesh flight floor flow flower fly focus follow food foot for force foreign forest forget form former
forward found four frame free french fresh friend from front full fun future
game garden gas gate general gentle get gift girl give glad glass global goal god gold gone good govern
government grade grand great green ground group grow growth guard guess guide
hair half hall hand handle hang happen happy hard hat have he head health hear heart heat heavy hello help
here high hill him himself his history hit hold hole holiday home honest hope horse hospital hot hotel hour
house how however huge human hundred hunt hurry hurt husband
ice idea ideal if image imagine impact important improve in include indeed index indoor industry influence
inside instead integer interest international interview into introduce invest involve issue item items it
itself
job join joint journey judge jump just
keep kept key kick kid kill kind king kitchen knee knew know
lab lack lady land language large last late later laugh launch law lay layer lead leader learn least
leave left leg legal length less lesson let letter level library lie life lift light like likely limit line
link list listen little live load local lock long look lose loss lost lot loud love low luck
machine magazine mail main maintain major make male man manage many map march mark market marriage master
match material matter may maybe me mean measure meat media medical meet member memory mention message metal
method middle might mile milk million mind mine minute miss mission mistake mix model modern moment money
monitor month moon more morning most mother motion motor mountain mouse mouth move movement movie much music
must my
name nation natural nature near necessary neck need needle neighbor neither net network never new news
next nice night nine no none nor normal north nose not note nothing notice now number nurse
object obtain occur ocean odd of off offer office often oil old on once one only onto open operate opinion
opportunity option or orange order organic origin other our out outside over own owner
pace pack page pain paint pair palm panel paper parent park part particular party pass past path patient
pattern pause pay peace people per perfect perform perhaps period person phase phone photo pick picture piece
place plan plant plastic plate play please plenty plot plus pocket point police policy political poor
popular population port position possible post pound power practice prepare present president press pressure
pretty price private probably problem process produce product program project property protect prove provide
public pull purpose push put
quality quarter question quick quiet quite
race radio rain raise range rate rather reach read ready real reality realize really reason receive recent
recently recognize record reduce refer reflect refuse regard region relate release remain remember remove
repeat replace reply report represent require research resource respond response responsible rest result
return reveal rich ride right ring rise risk road rock role room rule run
safe sail sale salt same sand save say scale scene schedule school science score sea season seat second
secret section security see seed seek seem sell send sense sentence separate series serious serve service
set settle seven several shake share sharp she sheet shell shift ship shirt shock shoe shoot shop shore
short should shoulder shout show shower shut sick side sight sign signal silence silent silver similar simple
since sing singer single sister sit site situation six size skill skin sky sleep slice slide slight slim slip
slow small smart smell smile smoke smooth snake snow social soft software soil solar solid solution solve
some song soon sorry sort soul sound soup source south space speak special specific speech speed spell spend
spirit split spoke sport spot spread spring square stand standard star start state statement station stay
steady steel step stick still stock stone stop store storm story straight strange street strength stress
stretch strike string strong structure struggle student studio study stuff stupid style subject success
sudden suffer sugar suggest summer sun super suppose sure surface surprise survive suspect swallow swear
sweat sweep sweet swim swing switch symbol system
table take talk tall taste tax tea teach team tear technology tell temperature ten tend term test text than
thank that the theater their them theme theory then there these they thick thin thing think third this those
though thought thousand three through throw thus ticket tie tight till time tiny title to today together
told tone tonight too tool top total touch toward town toy track trade train travel treat tree trial trip
trouble true trust truth try turn twelve twenty twice two type
ugly under understand union unit unless until upon use useful user usually
value various very view village visit voice volume vote
wait wake walk wall want war warm warn wash watch water wave way we weak weird wear weather week weight welcome
well west wet what whatever wheel when where whether which while white who whole why wide wife wild will
win wind window wine wing winter wire wise wish with within without witness woman wonder wood word work world
worry worth would wound wrap wrist write
yard year yes yesterday yet you young your yourself youth
""".split())


def ensure_word_spacing(text: str) -> str:
    """Repair missing spaces that TTS engines sometimes emit.

    Only splits a leading common word when the combined token is not itself a
    real word (see `_WORD_SPLIT_BLOCKLIST`), so "Weird" never becomes
    "We ird".
    """
    text = re.sub(r"([.!?])([A-Za-z])", r"\1 \2", text)
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)

    common = ["These", "Those", "They", "This", "That", "You", "We", "She", "The", "An", "It"]

    def _split(match):
        lead, word, rest = match.group(1), match.group(2), match.group(3)
        if (word + rest).lower() in _WORD_SPLIT_BLOCKLIST:
            return match.group(0)
        return f"{lead}{word} {rest}"

    text = re.sub(
        r"(^|\s)(" + "|".join(re.escape(w) for w in common) + r")([a-z]{3,})\b",
        _split,
        text,
    )
    text = re.sub(r"(^|\s)([AI])([a-z]{4,})\b", _split, text)
    text = re.sub(r"\b(\w+)([\'’])(s|re|ve|ll|d|t|m)\b", r"\1\2\3", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


# ─────────────────────── GLUED-TOKEN REPAIR ───────────────────────
# Words that can appear at the start of a glued token. Used only as a
# fallback when the script itself cannot explain the token.
_COMMON_SPLIT_WORDS = set("""
a an the this that these those they them we us you your i me my our ours
is are was were be been being am do does did doing done have has had having
will would shall should can could may might must not no nor so but and or
if then than because as of at by for from in into on onto over under up down
out off about above below between during before after again once here there
when where why how what which who whom whose all any both each few more most
other some such only own same too very just also now still yet ever never
always often sometimes usually rarely well far near close deep high low long
short wide narrow big small large little great tiny huge giant fast slow
new old good bad right wrong true false real fake first last next best worst
open shut start stop begin end keep make take get give put
light lights lit glow glows bright dark darkness shade shadow
switch switches circuit circuits power current electricity
fridge door doors hinge plunger bulb click clicks sound
money savings save saves saved cost costs cheap expensive free
wonder wonders wondered know knows known think thinks thought
people person persons human humans like likes liked unlike want wants wanted
need needs needed
""".split())


def _norm_key(text: str) -> str:
    """Lowercase, strip everything but letters/digits — the matching key."""
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def _segment_key(key: str, vocab: set, max_words: int = 4, max_piece: int = 16) -> list:
    """Split a glued token back into its words using dynamic programming.

    Picks the segmentation with the fewest pieces, so "closethe" becomes
    ["close", "the"] rather than ["c", "lo", "set", "he"].
    """
    n = len(key)
    if n < 4:
        return [key]
    best: list = [None] * (n + 1)
    best[n] = []
    for i in range(n - 1, -1, -1):
        hi = min(n, i + max_piece)
        for j in range(i + 1, hi + 1):
            piece = key[i:j]
            if piece not in vocab:
                continue
            tail = best[j]
            if tail is None:
                continue
            cand = [piece] + tail
            if len(cand) > max_words:
                continue
            if best[i] is None or len(cand) < len(best[i]):
                best[i] = cand
    return best[0] or [key]


def repair_word_spacing(words: list, script_text: str = "") -> list:
    """Repair TTS word boundaries that lost their spaces.

    Some TTS engines occasionally hand back a whole phrase as a single word
    boundary ("Close the" -> "Closethe"), which then renders as "CLOSETHE"
    in the captions. The script is the authoritative vocabulary, so the
    glued token is segmented against the script first and the original
    timing is split proportionally between the recovered words. A dictionary
    pass is used only when the script cannot explain the token.
    """
    script_tokens = re.findall(r"[A-Za-z0-9'’]+", script_text or "")

    # lowercase key -> the script's own spelling, so "Close" stays capitalised
    spell: dict = {}
    for tok in script_tokens:
        k = _norm_key(tok)
        if k and k not in spell:
            spell[k] = tok

    vocab = (set(_COMMON_SPLIT_WORDS) | set(spell.keys())) - _WORD_SPLIT_BLOCKLIST

    out: list = []
    si = 0
    for w in words:
        raw = str(w.get("word", ""))
        if not raw:
            continue
        key = _norm_key(raw)
        if not key:
            out.append(w)
            continue

        pieces: list = []
        matched = 0
        # ── 1. script-aligned split ──
        for offset in range(0, 4):
            base = si + offset
            if base >= len(script_tokens):
                break
            for k in range(1, 5):
                if base + k > len(script_tokens):
                    break
                grp = script_tokens[base:base + k]
                if _norm_key("".join(grp)) == key:
                    pieces = grp
                    matched = k
                    si = base + k
                    break
            if pieces:
                break

        if matched == 1:
            # a clean one-to-one match — keep the TTS token exactly as it is
            out.append(w)
            continue

        if not pieces:
            # ── 2. dictionary fallback ──
            if key in vocab or key in spell or len(key) < 5:
                out.append(w)
                if si < len(script_tokens):
                    si += 1
                continue
            seg = _segment_key(key, vocab)
            if len(seg) < 2:
                out.append(w)
                if si < len(script_tokens):
                    si += 1
                continue
            pieces = [spell.get(p, p) for p in seg]

        if len(pieces) == 1:
            out.append(w)
            continue

        # ── 3. split the timing proportionally to the character count ──
        weights = [max(1, len(_norm_key(p))) for p in pieces]
        total = sum(weights) or 1
        st = float(w.get("start", 0.0))
        en = float(w.get("end", 0.0))
        span = max(0.05, en - st)
        cur = st
        for idx, piece in enumerate(pieces):
            last = idx == len(pieces) - 1
            end = en if last else cur + span * (weights[idx] / total)
            text = piece
            if last:
                # keep the punctuation that was attached to the glued token
                m = re.search(r"[.,!?;:]+$", raw)
                if m:
                    text = piece + m.group(0)
            out.append({"word": text, "start": round(cur, 3), "end": round(end, 3)})
            cur = end
    return out


def tokens(text: str) -> list:
    return re.findall(r"[A-Za-z0-9$%°.,'’]+", text)


def _hex_to_rgb(h: str) -> list:
    h = str(h).lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)]
    except Exception:
        return [255, 255, 255]


def _pick(theme_name: str, index: int) -> str:
    palette = THEME_PALETTES.get(theme_name, THEME_PALETTES[DEFAULT_THEME])
    return palette["accents"][index % len(palette["accents"])]


def _norm_theme(name: str, fallback: str = DEFAULT_THEME) -> str:
    n = str(name or "").strip().lower()
    if n in THEME_PALETTES:
        return n
    if "neon" in n:
        return "box-world neon"
    if "chapter" in n:
        return "box-world chapters"
    return fallback


def _norm_enum(value: str, allowed, fallback: str) -> str:
    v = str(value or "").strip().lower().replace("_", "-").replace(" ", "-")
    if v in allowed:
        return v
    # Some vocabularies (templates, object types, actions) store underscores;
    # accept both "swing_door" and "swing-dollar"-style spellings.
    underscore = v.replace("-", "_")
    if underscore in allowed:
        return underscore
    for a in allowed:
        if v and (v in a or a in v or underscore in a or a in underscore):
            return a
    return fallback


# ─────────────────────────── VISUAL EXTRACTION ───────────────────────────
def extract_number(text: str):
    m = NUMBER_RE.search(text)
    if not m:
        return None
    raw = m.group(0).strip()
    if not any(ch.isdigit() for ch in raw):
        return None
    if len(raw) > 18:
        return None
    return raw


def has_explicit_comparison(text: str) -> bool:
    """True only when the line itself contains two comparable sides."""
    tl = text.lower()
    if extract_pair(text):
        return True
    return bool(re.search(
        r"\b(before|after|myth|fact|versus| vs\.?|expected|actual|instead)\b",
        tl,
    ))


def extract_pair(text: str):
    tl = text.lower()
    if "myth" in tl and ("fact" in tl or "truth" in tl):
        return ["MYTH", "FACT"]
    if "before" in tl and "after" in tl:
        return ["BEFORE", "AFTER"]
    m = re.search(r"\b([a-z][a-z \-]{2,18}?)\s+(?:vs\.?|versus)\s+([a-z][a-z \-]{2,18}?)\b", tl)
    if m:
        left = m.group(1).strip().split()[-1].upper()
        right = m.group(2).strip().split()[-1].upper()
        return [left[:14], right[:14]]
    m = re.search(r"\bnot\s+([a-z][a-z\-]{2,12})\s+but\s+([a-z][a-z\-]{2,12})\b", tl)
    if m:
        return [m.group(1).upper()[:14], m.group(2).upper()[:14]]
    return None


def extract_keyword(text: str, number=None, object_type="box") -> str:
    if number:
        return str(number).upper()[:16]
    words = [w.strip(".,'’\"") for w in tokens(text)]
    cands = [w for w in words if w and w.lower() not in STOPWORDS and len(w) >= 3 and w.isalpha()]
    if cands:
        # prefer the word that matches the object type, else the longest
        for w in cands:
            if object_type and object_type.lower() in w.lower():
                return w.upper()[:16]
        cands.sort(key=len, reverse=True)
        return cands[0].upper()[:16]
    return (object_type or "3D").upper()[:16]


# ─────────────────────────── FALLBACK PLANNER ───────────────────────────
def _score_line(text: str) -> dict:
    tl = text.lower()
    words = re.findall(r"[a-z']+", tl)
    counts = {k: 0 for k in ("human", "object", "comparison")}
    for w in words:
        if w in HUMAN_KEYWORDS:
            counts["human"] += 2
        if w in OBJECT_KEYWORDS:
            counts["object"] += 3
        if w in COMPARISON_KEYWORDS:
            counts["comparison"] += 2
    # phrase bonuses
    if re.search(r"\b(walk|walking|habit|routine|you always|people|human)\b", tl):
        counts["human"] += 3
    if re.search(r"\b(switch|circuit|button|lever|plunger|door|bulb|light|power|mechanism)\b", tl):
        counts["object"] += 5
    if re.search(r"\b(before|after|myth|fact|versus| vs |instead|percent|%|million|times)\b", tl):
        counts["comparison"] += 4
    # explicit myth/fact framing is a very strong comparison signal
    if re.search(r"\b(myth|fact|before|after)\b", tl):
        counts["comparison"] += 4
    # "not X, but Y" is a genuine two-sided reveal. A bare number is not: a
    # measurement can still belong to the mechanism that produces it.
    if re.search(r"\bnot\b[^.]{1,60}\bbut\b", tl):
        counts["comparison"] += 5
    return counts


def fallback_plan(lines: list, theme_name: str) -> list:
    """Deterministic keyword planner — used when NIM is unavailable."""
    plan = []
    total = len(lines) or 1
    for i, text in enumerate(lines):
        scores = _score_line(text)
        best = max(scores, key=lambda k: (scores[k], -abs(TEMPLATES.index(k))))
        # gentle rhythm: never let one template own the whole video
        if scores[best] == 0:
            best = TEMPLATES[i % len(TEMPLATES)]
        elif i > 0 and plan and plan[-1]["template"] == best and scores[best] < 4:
            alt = [t for t in TEMPLATES if t != best]
            best = alt[i % len(alt)]

        # A topic-specific keyword wins: the visual must depict the actual
        # topic mentioned, not a generic box/gear/cube.
        topic = extract_topic(text)
        if topic:
            best = "object"
            otype = topic
        else:
            otype = extract_object_type(text) if best == "object" else ("chart" if best == "comparison" else "cube")
        number = extract_number(text)
        pair = extract_pair(text) if best == "comparison" else None
        if best == "comparison" and not pair:
            pair = ["EXPECTED", "ACTUAL"]

        if best == "human":
            camera = "orbit-low" if i % 2 == 0 else "wide"
            mood = "curious" if i % 2 == 0 else "calm"
        elif best == "object":
            camera = "close-up" if i % 2 == 0 else "orbit-high"
            mood = "dramatic" if i % 2 == 0 else "energizing"
        else:
            camera = "wide" if i % 2 == 0 else "top-down"
            mood = "energizing" if i % 2 == 0 else "playful"

        accent = _pick(theme_name, i)
        plan.append({
            "line_index": i,
            "template": best,
            "object_type": otype,
            "camera": camera,
            "color_theme": theme_name,
            "mood": mood,
            "keyword": extract_keyword(text, number, otype),
            "number": number,
            "pair": pair,
            # Custom dynamic fields (fallback never emits custom_dynamic, so these
            # default to 'none' / empty and are filled in only by Gemini).
            "action": "none",
            "camera_choreography": "none",
            "label": "",
            "label_position": None,
            "accent": accent,
        })
    return plan


# ─────────────────────────── NIM PLANNER ───────────────────────────
RESPONSE_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "line_index": {"type": "integer"},
            "template": {"type": "string", "enum": list(TEMPLATES)},
            "object_type": {"type": "string", "enum": list(OBJECT_TYPES)},
            "camera": {"type": "string", "enum": list(CAMERA_ANGLES)},
            "color_theme": {"type": "string", "enum": list(COLOR_THEMES)},
            "mood": {"type": "string", "enum": list(MOODS)},
            "keyword": {"type": "string"},
            "number": {"type": "string"},
            "pair": {"type": "array", "items": {"type": "string"}, "minItems": 0, "maxItems": 2},
            # Custom dynamic 3D action scene (template === 'custom_dynamic'):
            "action": {"type": "string", "enum": list(ACTION_ANIMATIONS)},
            "camera_choreography": {"type": "string", "enum": list(CAMERA_CHOREOGRAPHY)},
            "label": {"type": "string"},
            "label_position": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
            "asset_concept": {"type": "string", "enum": list(ASSET_CONCEPTS)},
        },
        "required": [
            "line_index", "template", "object_type", "camera",
            "color_theme", "mood", "keyword",
        ],
    },
}

# OpenAI-compatible strict JSON schemas require every property to be listed in
# `required` and reject unknown properties. Keep that stricter variant for NIM
# so its structured-output mode cannot emit a partial scene contract.
NIM_RESPONSE_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": RESPONSE_SCHEMA["items"]["properties"],
        "required": [
            "line_index", "template", "object_type", "camera",
            "color_theme", "mood", "keyword",
        ],
        "additionalProperties": False,
    },
}

SYSTEM_PROMPT = """You are the scene director for a vertical 9:16 short-form video that uses
Remotion + Three.js to render glossy 3D motion-graphics explainers (viral style:
Rick's Clips / Ifverse / Capital Case).

For EVERY narration line you must choose:
  template     : "human"      -> a stylized 3D humanoid walking on a lit road / grid.
                                Use only when the line describes a person performing
                                or reacting to an everyday action.
                 "object"     -> one procedural 3D mechanism that visibly opens, clicks,
                                rotates, glows, or pulses. Use for how things work.
                 "comparison" -> two floating 3D pedestals with animated bars and number
                                callouts. Use ONLY for an explicit expected-vs-actual,
                                myth-vs-fact, before-vs-after, or measured A-vs-B contrast.
                  "custom_dynamic" -> a composable 3D action assembly (3 to 7 primitives:
                                box, sphere, cylinder, torus, cone, ring, tube_arc, arrow,
                                particle_stream, wave_plane) driven by ONE action animation
                                below. Use this whenever the line describes a specific
                                physical action (a door opening, glass shattering, a piston
                                pressing, liquid flowing, a shell peeling away, a pulse
                                radiating, two objects colliding, an orbit, a float).
  object_type  : one of box, door, switch, gear, brain, chart, bulb, orb, cube, lock
                box   = generic container/enclosure
                door  = door, lid, hatch, flap
                switch= button, lever, plunger, contact, circuit, wire
                gear  = gears, motor, rotor, piston, transmission
                brain = brain, neural activity, memory, dopamine
                chart = graph, statistics, measured comparison
                bulb  = bulb, lamp, light, filament
                orb   = ball, magnet, wave, signal, energy, radiation
                cube  = solid block, window, glass panel, sensor, chip, screen
                lock  = lock, latch, keyhole
                 # Topic-specific scenes — use these when the narration names the topic:
                 undersea_cable   = multi-layered cable (armor/copper/glass core) with laser pulses
                 ocean_globe      = Earth sphere with glowing fiber-optic arcs across continents
                 shark_ocean      = dark ocean with a shark dorsal fin heading to a glowing seabed line
                 ship_anchor      = metallic anchor descending through deep water snagging a glowing cable
                 laser_beam       = laser pulse bouncing inside a transparent glass tube (total internal reflection)
                 garden_hose      = flexible curved tube bending/snapping under tension
                 fridge_door      = fridge door swinging open with interior light snapping on
                 mechanical_switch= toggle switch lever snapping down to complete a glowing circuit
                 brain_waves      = human brain with pulsing neural wave activity radiating outward
                 car_windshield   = car hood + windshield glass with a sweeping light streak
                 bar_chart        = animated 3D bar chart with rising bars and value markers
                 split_pedestals  = two floating pedestals with a glowing energy gap between them
                 walking_character= stylized 3D humanoid walking a lit road — ONLY for human habit/walking lines,
                                   max 1-2 times per video
  camera       : orbit-low, orbit-high, close-up, wide, top-down, side, dolly-in
  color_theme  : use the exact theme supplied in the prompt for every scene
  mood         : curious, dramatic, energizing, calm, mysterious, playful
  keyword      : ONE concrete all-caps word (max 16 chars) copied from that line
  number       : the statistic in the line as a short string, or "" when there is none
  pair         : exactly 2 short labels for a real comparison scene, or []

ACTION ANIMATIONS (each driven by Remotion spring() & interpolate()):
- swing_door   : hinged 90° smooth opening/closing with interior light reveal
                 (fridge door, box lid, hatch).
- shatter_burst: pieces/shards flying outward on impact + slight camera shake
                 (glass shattering, cable snapping, pressure bursting).
- piston_press : one part pressing/squeezing into another to trigger a glowing
                 reaction (door pressing a switch, compression, layers bonding).
- liquid_flow / flow_particles : glowing particles/droplets streaming smoothly
                 along a path or tube (blood flow, electricity, laser pulses,
                 water in a hose).
- zoom_cutaway : outer shell sliding/fading away (opacity transition) to reveal
                 an inner glowing core (peeling back cable armor, inside a
                 brain/machine).
- pulse_wave   : expanding concentric energy/sound/heat rings radiating outward
                 (Wi-Fi, heartbeats, pain/nerve signals, microwave heat).
- collide_impact: two objects moving toward each other and colliding with a
                 flash (hammer hitting glass, anchor snagging a cable).
- orbit_spin   : smooth continuous orbital motion (space, atoms, abstract).
- float        : smooth continuous floating motion.

CAMERA CHOREOGRAPHY (per-scene camera move):
- dolly_in        : slow dramatic push-in on secrets/reveals.
- orbit_sweep     : smooth 25° cinematic arc around 3D models.
- impact_shake    : subtle micro-shake synced with shatter_burst / collide_impact.
- isometric_pan   : clean angled overview for diagrams/comparisons.

CUSTOM 3D ASSET CONCEPTS (complex assemblies beyond basic primitives, for custom_dynamic):
- gear_mechanism   : three interlocking gears of different sizes rotating (mechanics, engines).
- circuit_board    : circuit traces with glowing nodes (electronics, computing, data).
- brain_section    : cross-section brain with neural filaments (psychology, mind, memory).
- liquid_tank      : tank container with liquid level and bubbles (fluid, blood, chemistry).
- cable_cross_section : multi-layered cable: armor, copper, glass core (internet, fiber, wiring).
- engine_piston    : piston inside cylinder with connecting rod (compression, engines, pressure).
- atom_model       : nucleus with orbiting electrons on elliptical paths (physics, science, space).
- door_lock        : door frame with lock and keyhole (security, access, entry).
- heart_rate       : heart shape with pulse line (health, biology, emotion).
- data_stream      : flowing data particles in a tube (digital, network, information).
- none             : no custom asset (use primitives only).

DIRECTING RULES:
- The visual must depict what the narration says. Never stage a generic chart for
  a mechanism line merely because the line contains a number.
- Never use "human" for a line that only discusses a mechanism or an abstract idea.
- Never use "comparison" unless the line itself contains two comparable sides.
- Use the most specific supported object_type. Use box only as a true fallback.
- The keyword must occur in the line so the label and spoken words agree.
- ANTI-REPETITION (strict): never repeat the same objectType twice in a row, and
  never repeat the same action animation twice in a row. Vary templates, object
  types, camera angles, and actions across consecutive scenes.
- walking_character is capped at max 1-2 appearances per video and ONLY for
  walking/habit lines.
- Use a topic-specific scene type whenever the narration names it (cable, shark,
  laser, fridge, brain, car, anchor, etc.) instead of a generic box/gear/cube.
- Keep one stable colour theme for the whole video.
- Always keep the original narration meaning intact — you are only staging it."""

PROMPT_TEMPLATE = """Plan these {n} narration lines for a 3D explainer video.

Video title: "{title}"
Theme of the whole video: "{theme}".

Return one JSON object per line, in the SAME order, with "line_index" = 0..{last}.
Stage the literal action or mechanism in each line; do not invent another story.

LINES:
{lines}"""


def _extract_json(raw: str):
    text = str(raw or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        pass
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except Exception:
            pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except Exception:
            pass
    raise ValueError("model returned non-JSON payload")


# ─────────────────────────────── SPOKEN / SHOWN ───────────────────────────────
# The script contract allows [spoken|SHOWN] markup: the first half is what
# the narrator says, the second half is what should appear on screen.
# Deleting the whole bracket (the old behaviour) silently dropped the word
# from the narration, so the markup is now parsed into two channels.
MARKUP_RE = re.compile(r"\[([^\]|]+)\|([^\]]+)\]")


def parse_markup(line: str) -> tuple:
    """Return (spoken, shown) for one narration line."""
    raw = str(line or "")
    shown_parts = []

    def _grab(m):
        spoken = m.group(1).strip()
        shown = m.group(2).strip()
        shown_parts.append(shown)
        return spoken

    spoken = MARKUP_RE.sub(_grab, raw)
    # Any leftover bracketed stage direction is not spoken.
    spoken = re.sub(r"\[[^\]]*\]", " ", spoken)
    spoken = re.sub(r"\s+", " ", spoken).strip()
    shown = " ".join(shown_parts).strip()
    return spoken, shown


def clean_lines(lines) -> list:
    """Narration text with [spoken|SHOWN] markup resolved to the spoken side."""
    if isinstance(lines, str):
        lines = [lines]
    out = []
    for x in lines or []:
        spoken, _shown = parse_markup(x)
        s = re.sub(r"\([^)]*\)", " ", spoken).strip()
        s = re.sub(r"\s+", " ", s)
        if s:
            out.append(s)
    return out


def shown_texts(lines) -> list:
    """The on-screen variant of every line (falls back to the spoken text)."""
    if isinstance(lines, str):
        lines = [lines]
    out = []
    for x in lines or []:
        spoken, shown = parse_markup(x)
        out.append(shown or spoken)
    return out


def _nim_call(prompt: str, api_key: str, model: str, response_mode: str = "schema") -> str:
    """Call NVIDIA NIM's OpenAI-compatible chat endpoint.

    Hosted deployments differ in the structured-output features they accept.
    Degrade deterministically from ``json_schema`` to ``json_object`` to a
    prompt-only JSON request instead of failing the whole render.
    """
    schema_rule = "\n\nUse exactly this JSON schema for every array item:\n" + json.dumps(
        NIM_RESPONSE_SCHEMA["items"], separators=(",", ":"))
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt + schema_rule +
                "\n\nReturn ONLY a JSON array; no markdown or commentary."},
        ],
        "temperature": 0.4,
        "max_tokens": 8192,
        "stream": False,
    }
    if response_mode == "schema":
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": "scene_plan",
                "strict": True,
                "schema": NIM_RESPONSE_SCHEMA,
            },
        }
    elif response_mode == "json-object":
        body["response_format"] = {"type": "json_object"}

    url = NIM_API_BASE.rstrip("/") + "/chat/completions"
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as ex:
        if response_mode != "prompt-only" and ex.code in (400, 404, 415, 422):
            next_mode = "json-object" if response_mode == "schema" else "prompt-only"
            return _nim_call(prompt, api_key, model, response_mode=next_mode)
        detail = ex.read().decode(errors="replace")[:500]
        raise RuntimeError(f"NVIDIA NIM HTTP {ex.code}: {detail}") from ex
    content = (payload.get("choices") or [{}])[0].get("message", {}).get("content", "")
    if isinstance(content, list):
        content = "".join(str(p.get("text", "")) for p in content if isinstance(p, dict))
    out = str(content or "").strip()
    if not out:
        raise ValueError("NVIDIA NIM returned an empty payload")
    return out


def nvidia_plan(lines: list, theme_name: str, api_key: str, title: str = "") -> list:
    """Stage scenes with NVIDIA NIM when Gemini is unavailable/quota-limited."""
    prompt = PROMPT_TEMPLATE.format(
        n=len(lines), last=len(lines) - 1,
        title=title or "Untitled", theme=theme_name,
        lines="\n".join(f"{i}. {t}" for i, t in enumerate(lines)),
    )
    last_err = None
    for attempt in range(3):
        try:
            data = _extract_json(_nim_call(prompt, api_key, NIM_MODEL))
            if isinstance(data, dict):
                data = data.get("scenes") or data.get("plan") or [data]
            if not isinstance(data, list):
                raise ValueError("NVIDIA NIM plan is not a list")
            return data
        except urllib.error.HTTPError as ex:
            last_err = ex
            if ex.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            break
        except Exception as ex:
            last_err = ex
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            break
    raise RuntimeError(f"NVIDIA NIM scene planning failed: {last_err}")


# ─────────────────────────── PLAN MERGE / VALIDATION ───────────────────────────
def merge_plan(lines: list, llm_plan: list, theme_name: str) -> list:
    """Combine LLM staging with heuristic fallbacks; guarantee one entry per line."""
    fb = fallback_plan(lines, theme_name)
    by_index = {}
    for item in llm_plan or []:
        if not isinstance(item, dict):
            continue
        try:
            idx = int(item.get("line_index", -1))
        except Exception:
            continue
        if 0 <= idx < len(lines):
            by_index[idx] = item

    out = []
    for i, text in enumerate(lines):
        base = dict(fb[i])
        item = by_index.get(i)
        if item:
            base["template"] = _norm_enum(item.get("template"), TEMPLATES, base["template"])
            base["object_type"] = _norm_enum(item.get("object_type"), OBJECT_TYPES, base["object_type"])
            base["camera"] = _norm_enum(item.get("camera"), CAMERA_ANGLES, base["camera"])
            # One episode uses one visual identity. A per-scene theme switch
            # makes the result look randomly assembled instead of directed.
            base["color_theme"] = theme_name
            base["mood"] = _norm_enum(item.get("mood"), MOODS, base["mood"])
            kw = str(item.get("keyword") or "").strip().upper()
            keyword_pattern = re.escape(kw)
            if kw and re.search(r"(?i)(?<![a-z0-9])" + keyword_pattern + r"(?![a-z0-9])", text):
                base["keyword"] = kw[:16]
            else:
                base["keyword"] = extract_keyword(text, base.get("number"), base["object_type"])
            num = item.get("number")
            if num is not None and str(num).strip():
                base["number"] = str(num).strip()[:18]
            pair = item.get("pair")
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                base["pair"] = [str(pair[0]).strip().upper()[:14], str(pair[1]).strip().upper()[:14]]

            # Custom dynamic scene fields (only meaningful for template == 'custom_dynamic').
            # Accept both "swing_door" and "swing-door" spellings; store canonical underscore form.
            action_raw = str(item.get("action") or "").strip()
            action = action_raw.replace("-", "_")
            if action in ACTION_ANIMATIONS:
                base["action"] = action
            choreo_raw = str(item.get("camera_choreography") or "").strip()
            choreo = choreo_raw.replace("-", "_")
            if choreo in CAMERA_CHOREOGRAPHY:
                base["camera_choreography"] = choreo
            label = str(item.get("label") or "").strip().upper()
            if label:
                base["label"] = label[:24]
            lp = item.get("label_position")
            if isinstance(lp, (list, tuple)) and len(lp) == 3 and all(isinstance(v, (int, float)) for v in lp):
                base["label_position"] = [float(lp[0]), float(lp[1]), float(lp[2])]

            ac = str(item.get("asset_concept") or "").strip().replace("-", "_")
            if ac in ASSET_CONCEPTS:
                base["asset_concept"] = ac

            prims = item.get("primitives")
            if isinstance(prims, list) and len(prims):
                base["primitives"] = prims

        # Enforce the semantic contract even when Gemini ignores it: a
        # comparison needs two sides in the line, and a mechanism line must
        # not become a generic chart just because it contains a measurement.
        explicit_pair = extract_pair(text)
        explicit_comparison = has_explicit_comparison(text)
        if explicit_comparison:
            base["template"] = "comparison"
            base["pair"] = explicit_pair or ["EXPECTED", "ACTUAL"]
        elif base["template"] == "comparison":
            base["template"] = "object" if fb[i]["template"] != "human" else "human"
            base["pair"] = None

        # keep the video visually varied: break up 3 identical templates in a row
        if (not explicit_comparison and len(out) >= 2
                and out[-1]["template"] == base["template"] == out[-2]["template"]):
            alts = [t for t in TEMPLATES if t != base["template"]]
            base["template"] = alts[i % len(alts)]
        out.append(base)
    return out


def enforce_scene_variety(plan: list, lines: list) -> list:
    """Strict anti-repetition + topic-accuracy pass over the finished plan.

    Rules:
      * A line whose text matches a topic keyword (cable, shark, laser, ...)
        must use that topic's scene type (template 'object').
      * Never use the same scene type more than twice in a single video.
      * Never repeat the same scene type within 5 consecutive segments.
    The walking_character scene is capped at 2 uses total and only for
    human habit/walking lines.
    """
    topic_of = {i: extract_topic(t) for i, t in enumerate(lines)}
    usage: dict = {}  # scene_type -> count used so far
    recent: list = []  # last 5 scene types
    prev_action: str | None = None  # previous action animation (anti-repetition)

    out = []
    for i, base in enumerate(plan):
        text = lines[i]
        scene_type = base["object_type"]
        template = base["template"]
        action = base.get("action") or "none"

        # ── 1. topic accuracy ──
        # custom_dynamic scenes keep their action-driven staging; topic keywords
        # only retarget generic object/human/comparison templates.
        topic = topic_of.get(i)
        if topic and template != "custom_dynamic":
            scene_type = topic
            # topic scenes are object-style mechanisms unless it's an explicit comparison
            if base.get("template") != "comparison" or not extract_pair(text):
                template = "object"

        # walking character: only for walking/habit lines, max 2 total
        if scene_type == "walking_character":
            is_walk = bool(re.search(r"\b(walk|walking|habit|routine|human|person)\b", text.lower()))
            if not is_walk or usage.get("walking_character", 0) >= 2:
                scene_type = "box"
                template = "object"

        # ── 2. max twice per video ──
        if usage.get(scene_type, 0) >= 2:
            # pick a least-used alternative scene type
            alts = [t for t in OBJECT_TYPES if usage.get(t, 0) < 2 and t != scene_type]
            if alts:
                scene_type = alts[0]
                template = "object"
            else:
                # everything's at cap; allow one more but space it out
                scene_type = "box"
                template = "object"

        # ── 3. no repeat within 5 consecutive segments ──
        if scene_type in recent:
            alts = [t for t in OBJECT_TYPES if t not in recent and usage.get(t, 0) < 2]
            if alts:
                scene_type = alts[0]
                template = "object"

        # ── 4. never repeat the same action animation twice in a row ──
        if template == "custom_dynamic" and action == prev_action and action != "none":
            alts = [a for a in ACTION_ANIMATIONS if a != prev_action and a != "none"]
            action = alts[i % len(alts)] if alts else "none"
        base["action"] = action
        prev_action = action

        base["object_type"] = scene_type
        base["template"] = template
        usage[scene_type] = usage.get(scene_type, 0) + 1
        recent.append(scene_type)
        if len(recent) > 5:
            recent.pop(0)
        out.append(base)
    return out
# Fast micro-scenes: the visuals change on every new thought instead of
# lingering on one line for five seconds.
MICRO_SCENE_MIN = 2.0        # shortest scene we aim for (seconds)
MICRO_SCENE_MAX = 2.8        # longest scene before it is forced closed
MICRO_SCENE_TARGET = 2.1     # preferred scene length
SHORT_MAX_SECONDS = 45.0     # anything longer is a long-form cut
MICRO_COUNT_MIN = 14         # scenes per Short
MICRO_COUNT_MAX = 18


def split_long_lines(lines: list, max_words: int = 16) -> list:
    expanded = []
    for ln in lines:
        if len(ln.split()) > max_words:
            parts = [p.strip() for p in ln.split(",") if p.strip()]
            if len(parts) > 1:
                expanded.extend(parts)
            else:
                expanded.append(ln)
        else:
            expanded.append(ln)
    return expanded


def _bucket_span(bucket: list) -> float:
    if not bucket:
        return 0.0
    return float(bucket[-1]["end"]) - float(bucket[0]["start"])


def plan_micro_scenes(lines: list, words: list, duration: float) -> tuple:
    """Split the narration into fast micro-scenes.

    Returns `(scene_texts, buckets)` where each bucket holds the timed words
    that belong to that scene. The word timings drive the split, so every
    scene actually covers the narration it displays — nothing is estimated
    proportionally any more.

    The scenes are spread evenly across the narration: the cut points are
    placed at the word boundary closest to each ideal split, which keeps the
    pacing regular instead of producing a few very long scenes next to a
    couple of very short ones.
    """
    if not words:
        return split_long_lines(lines), []

    total = float(duration or 0.0)
    if total <= 0:
        total = float(words[-1]["end"])

    # ── 1. how many micro-scenes ──
    # A scene can never be shorter than the pacing floor, so a very short
    # clip cannot be forced into 14 scenes.
    max_possible = max(1, int(total / (MICRO_SCENE_MIN * 0.9)))
    if total <= SHORT_MAX_SECONDS:
        lo, hi = min(MICRO_COUNT_MIN, max_possible), MICRO_COUNT_MAX
    else:
        hi = max(MICRO_COUNT_MAX, int(total / MICRO_SCENE_MAX))
        lo = min(MICRO_COUNT_MIN, hi)
    n = int(round(total / MICRO_SCENE_TARGET))
    n = max(lo, min(hi, n))
    n = max(1, min(n, len(words)))

    # ── 2. cut the words into n evenly-paced scenes ──
    # The target for each cut is recomputed from the time that is left, so a
    # single long word cannot make every later scene drift.
    start_t = float(words[0]["start"])
    end_t = float(words[-1]["end"])

    buckets: list = []
    cur: list = []
    scenes_left = n
    for idx, w in enumerate(words):
        cur.append(w)
        scenes_after = scenes_left - 1
        words_after = len(words) - (idx + 1)
        if scenes_after <= 0 or words_after < scenes_after:
            continue
        cur_dur = float(w["end"]) - float(cur[0]["start"])
        remaining = end_t - float(w["end"])
        desired = remaining / scenes_after if scenes_after else 0.0
        # close the scene once it has covered its share (a little early is
        # allowed so the following scenes can catch up)
        if cur_dur >= desired * 0.92:
            buckets.append(cur)
            cur = []
            scenes_left -= 1
    if cur:
        buckets.append(cur)

    # ── 3. fold away a pathologically short scene ──
    i = 0
    while i < len(buckets) - 1 and len(buckets) > MICRO_COUNT_MIN:
        if _bucket_span(buckets[i]) < MICRO_SCENE_MIN * 0.8:
            buckets[i:i + 2] = [buckets[i] + buckets[i + 1]]
            continue
        i += 1

    if not buckets:
        return split_long_lines(lines), []

    texts = []
    for bucket in buckets:
        text = " ".join(str(w.get("word", "")).strip() for w in bucket).strip()
        if text:
            texts.append(text)

    if len(texts) != len(buckets):  # pragma: no cover - defensive
        return split_long_lines(lines), []

    return texts, buckets


def assign_words(lines: list, words: list) -> list:
    """Distribute timed words over lines proportionally to token count."""
    n = len(lines) or 1
    counts = [max(1, len(re.findall(r"[A-Za-z0-9']+", ln))) for ln in lines]
    buckets = [[] for _ in range(n)]
    if words:
        wi = 0
        for li in range(n):
            need = counts[li]
            taken = 0
            while wi < len(words) and taken < need:
                buckets[li].append(words[wi])
                wi += 1
                taken += 1
        if wi < len(words):
            buckets[-1].extend(words[wi:])
    return buckets


def compute_scene_bounds(lines: list, buckets: list, duration: float, fps: int) -> list:
    n = len(lines)
    bounds = []
    for i in range(n):
        ws = buckets[i]
        if ws:
            start = float(ws[0]["start"])
            end = float(ws[-1]["end"])
        else:
            start = i * duration / n
            end = (i + 1) * duration / n
        bounds.append({"start": max(0.0, start), "end": end})

    for i in range(n):
        if i + 1 < n:
            nxt_start = bounds[i + 1]["start"]
            bounds[i]["end"] = max(bounds[i]["start"] + 0.6, nxt_start - 0.04)
        else:
            bounds[i]["end"] = max(bounds[i]["start"] + 0.6, duration)
        bounds[i]["end"] = min(bounds[i]["end"], max(duration, bounds[i]["start"] + 0.2))
    # resolve any overlap
    for i in range(n - 1):
        if bounds[i]["end"] > bounds[i + 1]["start"]:
            mid = (bounds[i]["end"] + bounds[i + 1]["start"]) / 2
            bounds[i]["end"] = mid
            bounds[i + 1]["start"] = mid
    bounds[0]["start"] = 0.0
    return bounds


def build_caption_chunks(words: list, max_chars: int = 28, max_words: int = 4, max_gap: float = 0.45) -> list:
    """Hormozi-style chunks: short, punchy, never orphaned prepositions."""
    groups, cur = [], []
    no_break = {"at", "the", "a", "an", "to", "of", "in", "on", "for", "with",
                "your", "you", "is", "and", "or", "but", "that", "this"}
    for w in words:
        if cur:
            gap = w["start"] - cur[-1]["end"]
            joined = " ".join([c["word"] for c in cur] + [w["word"]])
            last = cur[-1]["word"].strip(".,!?").lower()
            if last in no_break and len(cur) < max_words:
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
        out.append({
            "words": g,
            "start": st,
            "end": en,
            "show_end": min(nxt, en + 0.9),
        })
    return out


# ─────────────────────────── PROPS BUILDER ───────────────────────────
def build_props(spec: dict) -> dict:
    """Turn a planner spec into the Remotion input-props document."""
    lines = clean_lines(spec.get("lines") or [])
    if not lines:
        raise ValueError("Scene planner needs at least one narration line.")

    fps = int(spec.get("fps") or 30)
    width = int(spec.get("width") or 480)
    height = int(spec.get("height") or 854)
    duration = float(spec.get("duration") or 0.0)
    if duration <= 0:
        words = spec.get("words") or []
        duration = float(words[-1]["end"]) if words else 6.0
        duration = max(1.0, duration)

    theme_name = _norm_theme(spec.get("theme") or DEFAULT_THEME)
    title = str(spec.get("title") or "Untitled").strip()
    handle = str(spec.get("handle") or "").strip()
    seed = int(spec.get("seed") or 0)

    words = []
    for w in spec.get("words") or []:
        txt = ensure_word_spacing(str(w.get("word", "")))
        if not txt:
            continue
        words.append({
            "word": txt,
            "start": round(float(w.get("start", 0.0)), 3),
            "end": round(float(w.get("end", 0.0)), 3),
        })
    if not words:
        # approximate alignment so captions still work without TTS timings
        tokens_all = " ".join(lines).split()
        span = max(1.0, duration - 0.2)
        step = span / max(1, len(tokens_all))
        for i, t in enumerate(tokens_all):
            words.append({
                "word": ensure_word_spacing(t),
                "start": round(0.05 + i * step, 3),
                "end": round(0.05 + i * step + step * 0.9, 3),
            })

    # TTS engines sometimes hand back a whole phrase as one word boundary
    # ("Close the" -> "Closethe"). Recover the missing spaces against the
    # script before anything else looks at the words.
    words = repair_word_spacing(words, " ".join(lines))

    # ── LLM or fallback staging ──
    # The narration is cut into fast micro-scenes first, so the planner and
    # the NIM call always work on exactly the same list of scenes.
    expanded, buckets = plan_micro_scenes(lines, words, duration)
    if not expanded:
        expanded = split_long_lines(lines)
    plan = None
    planner_used = "fallback"
    if PLANNER_MODE != "fallback" and NIM_API_KEY and len(expanded) <= MAX_LINES_PER_LLM_CALL:
        try:
            raw = nvidia_plan(expanded, theme_name, NIM_API_KEY, title)
            plan = merge_plan(expanded, raw, theme_name)
            planner_used = f"nvidia-nim:{NIM_MODEL}"
            print(f"[PLANNER] staged {len(plan)} scenes with NVIDIA NIM", file=sys.stderr)
        except Exception as ex:
            print(f"[PLANNER] NVIDIA NIM failed ({ex}); using keyword fallback", file=sys.stderr)
            plan = None

    if plan is None:
        plan = merge_plan(expanded, [], theme_name)
        planner_used = "fallback:keywords"

    # Strict topic accuracy + anti-repetition over the final plan.
    plan = enforce_scene_variety(plan, expanded)

    # ── timings ──
    if not buckets:
        buckets = assign_words(expanded, words)
    bounds = compute_scene_bounds(expanded, buckets, duration, fps)

    total_frames = max(1, int(round(duration * fps)))

    # ── per-video style rotation (each video looks different) ──
    import random as _random
    _rng = _random.Random(seed if seed else 42)
    _video_style = _rng.choice(list(THEME_PALETTES.keys()))

    scenes = []
    for i, text in enumerate(expanded):
        p = plan[i] if i < len(plan) else fallback_plan([text], theme_name)[0]
        ws = buckets[i]
        b = bounds[i]
        start_frame = max(0, min(total_frames - 1, int(round(b["start"] * fps))))
        end_frame = max(start_frame + 1, min(total_frames, int(round(b["end"] * fps))))
        accent = _pick(theme_name, i)
        scene_theme = _norm_theme(p.get("color_theme"), theme_name)
        accent = _pick(scene_theme, i)
        number = p.get("number") or extract_number(text)
        pair = p.get("pair")
        if p["template"] == "comparison" and not pair:
            pair = ["EXPECTED", "ACTUAL"]

        # ── NIM decides scenes based on the script ──
        # In NIM mode, respect the LLM's action/choreography/label/style choices.
        # In fallback mode, apply narration-to-visual matching as a heuristic.
        _is_nim = planner_used.startswith("nvidia-nim")
        _action = p.get("action") or "none"
        _choreo = p.get("camera_choreography") or "none"
        _label = p.get("label") or None
        _label_pos = p.get("label_position") or None
        _asset_concept = p.get("asset_concept") or "none"
        _style = scene_theme
        if not _is_nim:
            # Fallback: use narration matching heuristic when NIM is unavailable
            _vis = match_narration_to_visual(text)
            if _vis:
                _action = _vis["action_animation"]
                _choreo = _vis["camera_choreography"]
                _label = _vis["label_hint"]
                _style = _vis["style_preference"]
            else:
                _style = _video_style

        scenes.append({
            "id": i,
            "index": i,
            "text": text,
            "startFrame": start_frame,
            "endFrame": end_frame,
            "start": round(b["start"], 3),
            "end": round(b["end"], 3),
            "template": p["template"],
            "objectType": p["object_type"],
            "camera": p["camera"],
            "colorTheme": _style,
            "mood": p["mood"],
            "keyword": p.get("keyword") or extract_keyword(text, number, p["object_type"]),
            "number": number,
            "pair": pair,
            # Custom dynamic 3D action scene fields (template == 'custom_dynamic'):
            "actionAnimation": _action,
            "cameraChoreography": _choreo,
            "primitives": p.get("primitives") or [],
            "customLabel": _label,
            "customLabelPosition": _label_pos,
            "assetConcept": _asset_concept,
            "accent": accent,
            "accentRgb": _hex_to_rgb(accent),
            "words": [
                {
                    "text": w["word"],
                    "start": w["start"],
                    "end": w["end"],
                    "startFrame": int(round(w["start"] * fps)),
                    "endFrame": int(round(w["end"] * fps)),
                }
                for w in ws
            ],
        })

    # ── captions ──
    caps_cfg = spec.get("captions") or {}
    captions = []
    if caps_cfg.get("burn", True):
        chunks = build_caption_chunks(
            words,
            int(caps_cfg.get("maxChars", 28)),
            int(caps_cfg.get("maxWords", 4)),
        )
        for k, c in enumerate(chunks):
            captions.append({
                "id": k,
                "start": round(c["start"], 3),
                "end": round(c["end"], 3),
                "showEnd": round(c["show_end"], 3),
                "startFrame": max(0, int(round(c["start"] * fps))),
                "endFrame": min(total_frames, int(round(c["show_end"] * fps))),
                "words": [
                    {
                        "text": w["word"],
                        "start": round(w["start"], 3),
                        "end": round(w["end"], 3),
                        "startFrame": int(round(w["start"] * fps)),
                        "endFrame": int(round(w["end"] * fps)),
                    }
                    for w in c["words"]
                ],
            })

    # ── transitions between scenes ──
    trans_frames = max(6, int(round(fps * 0.28)))
    transitions = []
    for i in range(len(scenes) - 1):
        boundary = scenes[i + 1]["startFrame"]
        transitions.append({
            "from": i,
            "to": i + 1,
            "style": ["whip", "zoom", "flash", "rise"][i % 4],
            "startFrame": max(0, boundary - trans_frames // 2),
            "endFrame": min(total_frames, boundary + trans_frames // 2),
            "durationInFrames": trans_frames,
        })

    props = {
        "width": width,
        "height": height,
        "fps": fps,
        "durationInFrames": total_frames,
        "durationSeconds": round(duration, 3),
        "title": title,
        "handle": handle,
        "theme": theme_name,
        "seed": int(spec.get("seed") or 0),
        "cta": bool(spec.get("cta", True)),
        "audioSrc": spec.get("audioSrc") or "",
        "mixAudioInRemotion": bool(spec.get("mixAudioInRemotion", False)),
        "captionsEnabled": bool(caps_cfg.get("burn", True)),
        "planner": planner_used,
        "scenes": scenes,
        "captions": captions,
        "transitions": transitions,
    }
    return props


# ─────────────────────────── SRT ───────────────────────────
def srt_timestamp(tt: float) -> str:
    ms = int(round(max(0.0, tt) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(props: dict, path: Path) -> None:
    """Write an SRT from the planner's caption chunks (one cue per caption)."""
    lines_out = []
    idx = 1
    for cap in props.get("captions") or []:
        text = " ".join(w["text"] for w in cap["words"]).strip()
        if not text:
            continue
        start = cap["start"]
        end = max(cap["end"], start + 0.4)
        lines_out.append(f"{idx}\n{srt_timestamp(start)} --> {srt_timestamp(end)}\n{text}\n")
        idx += 1
    if not lines_out:
        for sc in props.get("scenes") or []:
            text = str(sc.get("text", "")).strip()
            if not text:
                continue
            start = float(sc.get("start", 0.0))
            end = max(float(sc.get("end", 0.0)), start + 0.4)
            lines_out.append(f"{idx}\n{srt_timestamp(start)} --> {srt_timestamp(end)}\n{text}\n")
            idx += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines_out), encoding="utf-8")


# ─────────────────────────── CLI ───────────────────────────
def _load_job_as_spec(job: dict) -> dict:
    lines = clean_lines(job.get("lines") or [])
    fps = int(job.get("fps") or 30)
    duration = float(job.get("duration") or job.get("durationSeconds") or 0.0)
    words = []
    for w in job.get("words") or []:
        words.append({
            "word": ensure_word_spacing(str(w.get("word", ""))),
            "start": float(w.get("start", 0.0)),
            "end": float(w.get("end", 0.0)),
        })
    if duration <= 0:
        # No timing information in the job file — estimate it from the script
        # so the scene pacing is still sensible (≈2.6 words per second).
        total_words = sum(len(ln.split()) for ln in lines)
        duration = max(2.0, min(65.0, total_words / 2.6)) if total_words else 6.0
    return {
        "lines": lines,
        "fps": fps,
        "width": int(job.get("width") or 480),
        "height": int(job.get("height") or 854),
        "duration": duration,
        "theme": job.get("theme") or job.get("style") or DEFAULT_THEME,
        "title": job.get("title") or "",
        "handle": job.get("handle") or "",
        "cta": job.get("cta", True),
        "seed": job.get("seed") or 0,
        "captions": job.get("captions") or {},
        "words": words,
        "audioSrc": job.get("audioSrc") or "",
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Plan 3D Remotion scenes for a narration script.",
    )
    ap.add_argument("spec", nargs="?", help="Planner spec JSON produced by render.py")
    ap.add_argument("--spec", dest="spec_opt", help="Planner spec JSON produced by render.py")
    ap.add_argument("--job", help="Raw job JSON (approximate word alignment)")
    ap.add_argument("--out", default="props.json", help="Where to write props.json")
    ap.add_argument("--srt", default="", help="Optional: also write an SRT here")
    ap.add_argument("--print", dest="do_print", action="store_true", help="Print the props JSON")
    args = ap.parse_args(argv)

    source = args.spec_opt or args.spec
    if source:
        spec = json.loads(Path(source).read_text(encoding="utf-8"))
    elif args.job:
        spec = _load_job_as_spec(json.loads(Path(args.job).read_text(encoding="utf-8")))
    else:
        ap.error("either a spec path or --job is required")

    props = build_props(spec)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(props, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.srt:
        write_srt(props, Path(args.srt))

    print(f"[PLANNER] {len(props['scenes'])} scenes, "
          f"{len(props['captions'])} caption chunks, "
          f"planner={props['planner']} -> {out_path}")
    for sc in props["scenes"]:
        print(f"  [{sc['id']:02d}] {sc['template']:10s} {sc['objectType']:7s} "
              f"{sc['camera']:10s} {sc['colorTheme']:20s} {sc['mood']:9s} "
              f"kw={sc['keyword']!r} :: {sc['text'][:44]}")

    if args.do_print:
        print(json.dumps(props, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
