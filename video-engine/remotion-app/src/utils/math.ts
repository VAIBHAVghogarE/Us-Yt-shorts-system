/** Small numeric helpers shared by the 2D overlay + 3D scene components. */

export const clamp = (v: number, lo: number, hi: number): number =>
  v < lo ? lo : v > hi ? hi : v;

export const lerp = (a: number, b: number, t: number): number => a + (b - a) * t;

export const inverseLerp = (a: number, b: number, v: number): number =>
  a === b ? 0 : (v - a) / (b - a);

export const smoothstep = (t: number): number => {
  const x = clamp(t, 0, 1);
  return x * x * (3 - 2 * x);
};

export const easeOutCubic = (t: number): number => 1 - Math.pow(1 - clamp(t, 0, 1), 3);
export const easeInOutCubic = (t: number): number => {
  const x = clamp(t, 0, 1);
  return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
};

/** Deterministic pseudo random in [0,1) from an integer seed + salt. */
export const seededRandom = (seed: number, salt: number): number => {
  let x = Math.sin(seed * 127.1 + salt * 311.7) * 43758.5453123;
  x -= Math.floor(x);
  return x;
};

/** Deterministic random in a range from an integer seed + salt. */
export const seededRange = (
  seed: number,
  salt: number,
  min: number,
  max: number,
): number => min + seededRandom(seed, salt) * (max - min);

/** Smooth pseudo-noise (sum of sines) used for organic camera drift. */
export const drift = (t: number, seed: number): number =>
  Math.sin(t * 0.53 + seed * 1.7) * 0.6 + Math.sin(t * 0.31 + seed * 3.1) * 0.4;
