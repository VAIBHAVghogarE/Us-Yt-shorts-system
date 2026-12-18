import type { ColorThemeName, Mood } from './types';

/**
 * Colour palettes for the 3D stage.
 *
 * These mirror `THEME_PALETTES` in `video-engine/scene_planner.py` — if you
 * change one, change the other.
 */
export type ThemePalette = {
  name: ColorThemeName;
  bgTop: string;
  bgBottom: string;
  grid: string;
  glow: string;
  accents: string[];
  accent2: string;
  text: string;
  dim: string;
  floor: string;
  fog: string;
};

export const THEMES: Record<ColorThemeName, ThemePalette> = {
  'box-world': {
    name: 'box-world',
    bgTop: '#0A0C18',
    bgBottom: '#060710',
    grid: '#425AA0',
    glow: '#3CA0FF',
    accents: ['#46CDFF', '#7D8CFF', '#3CE6C8'],
    accent2: '#FFBE46',
    text: '#F2F6FF',
    dim: '#98A4C0',
    floor: '#0E1426',
    fog: '#0A0C18',
  },
  'box-world neon': {
    name: 'box-world neon',
    bgTop: '#12071E',
    bgBottom: '#08030F',
    grid: '#8C46DC',
    glow: '#E13CE1',
    accents: ['#FF4BD2', '#965FFF', '#FF7D5F'],
    accent2: '#46FFD2',
    text: '#FFFAFF',
    dim: '#CDAFF0',
    floor: '#1A0B28',
    fog: '#12071E',
  },
  'box-world chapters': {
    name: 'box-world chapters',
    bgTop: '#081113',
    bgBottom: '#040A0C',
    grid: '#3C9678',
    glow: '#32D296',
    accents: ['#4BE6A0', '#7DDC5F', '#55C8FF'],
    accent2: '#FFB43C',
    text: '#F0FCF6',
    dim: '#98BCAC',
    floor: '#0C1A1A',
    fog: '#081113',
  },
};

export const getTheme = (name?: string): ThemePalette =>
  THEMES[(name as ColorThemeName) ?? 'box-world'] ?? THEMES['box-world'];

/** Hex string -> {r,g,b} in 0..255 (for CSS rgba() strings). */
export const hexToRgb = (hex: string): [number, number, number] => {
  let h = String(hex || '#ffffff').replace('#', '').trim();
  if (h.length === 3) {
    h = h
      .split('')
      .map((c) => c + c)
      .join('');
  }
  const n = parseInt(h.slice(0, 6), 16);
  if (Number.isNaN(n)) return [255, 255, 255];
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};

/** Hex string -> "r, g, b" for use inside rgba(). */
export const rgba = (hex: string, alpha: number): string => {
  const [r, g, b] = hexToRgb(hex);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
};

/** Mood tweaks applied on top of the base palette. */
export type MoodTuning = {
  keyIntensity: number;
  rimIntensity: number;
  ambientIntensity: number;
  fogDensity: number;
  pulseSpeed: number;
  emissiveBoost: number;
  cameraSpeed: number;
};

export const MOOD_TUNING: Record<Mood, MoodTuning> = {
  curious: {
    keyIntensity: 1.5,
    rimIntensity: 1.35,
    ambientIntensity: 0.42,
    fogDensity: 0.028,
    pulseSpeed: 1.0,
    emissiveBoost: 1.0,
    cameraSpeed: 0.7,
  },
  dramatic: {
    keyIntensity: 2.4,
    rimIntensity: 2.1,
    ambientIntensity: 0.24,
    fogDensity: 0.045,
    pulseSpeed: 1.35,
    emissiveBoost: 1.5,
    cameraSpeed: 1.25,
  },
  energizing: {
    keyIntensity: 1.9,
    rimIntensity: 1.8,
    ambientIntensity: 0.5,
    fogDensity: 0.022,
    pulseSpeed: 1.6,
    emissiveBoost: 1.3,
    cameraSpeed: 1.35,
  },
  calm: {
    keyIntensity: 1.25,
    rimIntensity: 1.05,
    ambientIntensity: 0.55,
    fogDensity: 0.018,
    pulseSpeed: 0.65,
    emissiveBoost: 0.85,
    cameraSpeed: 0.5,
  },
  mysterious: {
    keyIntensity: 1.1,
    rimIntensity: 2.4,
    ambientIntensity: 0.2,
    fogDensity: 0.055,
    pulseSpeed: 0.85,
    emissiveBoost: 1.7,
    cameraSpeed: 0.6,
  },
  playful: {
    keyIntensity: 1.7,
    rimIntensity: 1.6,
    ambientIntensity: 0.55,
    fogDensity: 0.02,
    pulseSpeed: 1.8,
    emissiveBoost: 1.2,
    cameraSpeed: 1.15,
  },
};

export const getMoodTuning = (mood?: string): MoodTuning =>
  MOOD_TUNING[(mood as Mood) ?? 'curious'] ?? MOOD_TUNING.curious;
