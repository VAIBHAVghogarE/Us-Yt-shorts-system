// Tiny JSON-file database: config, hook bank, content map, lessons, and one state file per day.

import { readFileSync, writeFileSync, existsSync, mkdirSync, readdirSync, renameSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

export const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
export const DATA = join(ROOT, "data");
mkdirSync(join(DATA, "runs"), { recursive: true });

export function readJSON(path, fallback) {
  try { return existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : fallback; }
  catch { renameSync(path, path + ".corrupt"); console.warn("corrupt JSON:", path); return fallback; }
}
export function writeJSON(path, v) {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path + ".tmp", JSON.stringify(v, null, 2));
  renameSync(path + ".tmp", path);   // atomic
}
let _cfg;
export function cfg() {
  if (!_cfg) _cfg = readJSON(join(ROOT, "config.json"));
  return _cfg;
}

const envFile = join(ROOT, ".env");
if (existsSync(envFile))
  for (const line of readFileSync(envFile, "utf8").split(/\r?\n/)) {
    const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/);
    if (m && !process.env[ m[ 1 ] ]) process.env[ m[ 1 ] ] = m[ 2 ].replace(/^["']|["']$/g, "");
  }

const col = (name, fallback) => ({
  path: join(DATA, name + ".json"),
  get() { return readJSON(this.path, fallback); },
  set(v) { writeJSON(this.path, v); },
});
export const hookBank = col("hook-bank", []);
export const contentMap = col("content-map", []);
export const lessons = col("lessons", []);
export const posted = col("posted", []);

export const today = () => new Date().toLocaleDateString("sv-SE");

const RUN_ID_RE = /^\d{4}-\d{2}-\d{2}(?:-\d+)?$/;

/** Reject ids that could escape data/runs or address a non-run artifact. */
export function validateRunId(id) {
  const value = String(id || "");
  if (!RUN_ID_RE.test(value)) {
    throw new Error(`Invalid run id ${JSON.stringify(value)}; expected YYYY-MM-DD or YYYY-MM-DD-N`);
  }
  return value;
}

export function runState(date = today()) {
  validateRunId(date);
  const path = join(DATA, "runs", date + ".json");
  const s = readJSON(path, { date, done: [], log: [] });
  s.date = String(s.date || date);
  s.done = Array.isArray(s.done) ? s.done : [];
  s.log = Array.isArray(s.log) ? s.log : [];
  s.save = () => writeJSON(path, { ...s, save: undefined, mark: undefined, note: undefined });
  s.mark = (step) => { if (!s.done.includes(step)) s.done.push(step); s.save(); };
  s.note = (msg) => { s.log.push(`${new Date().toLocaleTimeString()} ${msg}`); console.log("  " + msg); s.save(); };
  return s;
}
const runKey = (f) => { const m = f.replace(".json", "").match(/^(\d{4}-\d{2}-\d{2})(?:-(\d+))?$/) || []; return [ m[ 1 ] || f, +(m[ 2 ] || 1) ]; };
// Only date-shaped files are run metadata. Engine job artifacts (e01-job.json)
// live in the same folder and used to be treated as runs, which broke
// status/tick because they have no "done" array.
export const allRuns = () => readdirSync(join(DATA, "runs"))
  .filter((f) => /^\d{4}-\d{2}-\d{2}(?:-\d+)?\.json$/.test(f))
  .sort((a, b) => { const [ x, i ] = runKey(a), [ y, j ] = runKey(b); return x < y ? -1 : x > y ? 1 : i - j; });
const todays = () => allRuns().map((f) => f.replace(".json", "")).filter((r) => r.startsWith(today()));
export const currentRunId = () => todays().at(-1) || today();
export const newRunId = () => { const n = todays().length; return n ? `${today()}-${n + 1}` : today(); };
