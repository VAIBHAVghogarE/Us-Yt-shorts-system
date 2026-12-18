#!/usr/bin/env node
// Bitsnlogic content agent. Usage:
//   node agent.mjs run              daily pipeline (6 AM task): research -> ... -> auto-approved publish
//   node agent.mjs produce          research -> fact-checked script -> rendered video + cover (no publish)
//   node agent.mjs tick             every 30 min: publish pending runs, replies, analytics
//   node agent.mjs step <name>      run one agent on today's run (research hooks strategy script factcheck style video framecheck cover approval publish)
//   node agent.mjs plan             only research -> fact-checked script, no video (cheap test)
//   node agent.mjs approve <eNN>    approve without Telegram
//   node agent.mjs replies | analytics | seed | status | login | telegram-id | schedule
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { isAbsolute, join, resolve } from "node:path";
import * as A from "./agents.mjs";
import { runState, cfg, ROOT, contentMap, hookBank, lessons, posted, allRuns, currentRunId, newRunId } from "./lib/store.mjs";
import { work, costSoFar } from "./lib/llm.mjs";
import * as yt from "./lib/youtube.mjs";
import * as tg from "./lib/telegram.mjs";

const PIPE = [ "research", "hooks", "strategy", "script", "factcheck", "style", "video", "framecheck", "cover", "approval", "publish" ];
const PLAN = PIPE.slice(0, 6);
const PRODUCE = PIPE.slice(0, 9); // through cover; deliberately stops before approval/publish

function renderArtifactsReady(s) {
  if (!s.episode || !s.script?.slug) return false;
  const video = s.videoFile || `out/${s.episode}-${s.script.slug}.mp4`;
  const cover = s.coverFile || `out/${s.episode}-cover.jpg`;
  const metadata = `out/${s.episode}-render.json`;
  return [video, cover, metadata].every((path) =>
    existsSync(isAbsolute(path) ? path : join(ROOT, path)));
}

function resetMissingRenderState(s) {
  if (!s.done.includes("video") || renderArtifactsReady(s)) return false;
  for (const step of ["video", "framecheck", "cover"]) {
    const index = s.done.indexOf(step);
    if (index >= 0) s.done.splice(index, 1);
  }
  delete s.videoFile;
  delete s.coverFile;
  delete s.srtFile;
  delete s.render;
  s.note("resume: rendered media is missing; clearing video/framecheck/cover and re-rendering");
  s.save();
  return true;
}

async function pipeline(steps, id = currentRunId()) {
  const s = runState(id);
  if (!contentMap.get().length) A.seed();
  resetMissingRenderState(s);
  console.log(`Run ${s.date}${s.done.length ? " (resuming after " + s.done.at(-1) + ")" : ""}`);
  for (const step of steps) {
    if (s.done.includes(step)) continue;
    console.log(`> ${step}`);
    s.current = step; s.failed = null; s.save();
    try {
      await A[ step ](s);
      s.current = null;
    } catch (e) {
      s.current = null; s.failed = step;
      s.note(`${step} FAILED: ${e.message}`);
      await tg.notify(`Content agent stopped at "${step}": ${e.message.slice(0, 300)}`).catch(() => { });
      process.exitCode = 1;
      return s;
    }
    if (step === "approval" && !s.approved) {
      s.save();
      if (s.editRequest) await applyEdit(s);
      return s; // the 30-min tick picks it up again
    }
    s.mark(step);
  }
  console.log(`Done. Gemini usage this run: ~$${costSoFar().toFixed(2)} at API list price.`);
  return s;
}

async function applyEdit(s) {
  const note = s.editRequest;
  s.editRequest = null; s.asked = false; s.save();
  await work(`The creator asked for this change to episode ${s.episode}: "${note}".
Apply it in src/ep/${s.episode}.tsx (and in src/scripts.json only if they asked to change words; then also rerun node scripts/make-voice.mjs ${s.episode} and node scripts/make-audio.mjs). Run npx tsc --noEmit, then node scripts/sheet.mjs ${s.episode} 36 and check out/review/${s.episode}.jpg.`,
    { cwd: resolve(ROOT, cfg().video.project), tools: "Read,Edit,Write,Glob,Grep,Bash(node:*),Bash(npx tsc:*)" });
  execFileSync("node", [ "scripts/render.mjs", s.episode ], { cwd: resolve(ROOT, cfg().video.project), stdio: "inherit" });
  s.note("edit applied and re-rendered, asking again");
  await A.approval(s);
}

function parseCli(argv) {
  const positional = [];
  let runId = null;
  for (let i = 0; i < argv.length; i++) {
    const value = argv[i];
    if (value === "--run-id") {
      if (!argv[i + 1]) throw new Error("--run-id requires a value");
      runId = argv[++i];
    } else if (value.startsWith("--run-id=")) {
      runId = value.slice("--run-id=".length);
    } else {
      positional.push(value);
    }
  }
  return { cmd: positional.shift() || null, arg: positional.shift() || null, runId };
}

const cli = parseCli(process.argv.slice(2));
const cmd = cli.cmd;
const arg = cli.arg;
const explicitRunId = cli.runId || process.env.PIPELINE_RUN_ID || null;
const pipelineRunId = (positional) => {
  if (explicitRunId) return explicitRunId;
  if (positional && positional !== "--new") return positional;
  return positional === "--new" ? newRunId() : currentRunId();
};

switch (cmd) {
  case "run": await pipeline(PIPE, pipelineRunId(arg)); break;
  case "produce": await pipeline(PRODUCE, pipelineRunId(arg)); break;
  case "plan": { const s = await pipeline(PLAN, pipelineRunId(arg)); if (s.script) console.log("\n" + s.script.title + "\n" + s.script.lines.map((l, i) => `${i}: ${l}`).join("\n")); break; }
  case "run-id": console.log(explicitRunId || pipelineRunId(arg)); break;
  case "tick": {
    // Any run from the last 3 days that is waiting for approval or publish.
    for (const f of allRuns().slice(-6)) {
      const id = f.replace(".json", ""), s = runState(id);
      const runDate = String(s?.date || id || "").slice(0, 10);
      const ts = runDate ? new Date(runDate).getTime() : NaN;
      if (Number.isFinite(ts) && Date.now() - ts < 3 * 864e5 && Array.isArray(s?.done) && s.done.includes("cover") && !s.done.includes("publish")) {
        await pipeline(PIPE, id);
      }
    }
    await A.replies().catch((e) => console.log("  reply failed: " + e.message));
    await A.analytics().catch((e) => console.log("  analytics failed: " + e.message));
    break;
  }
  case "step": {
    const s = runState(explicitRunId || currentRunId()); s.current = arg; s.failed = null; s.save();
    try { await A[ arg ](s); s.current = null; s.mark(arg); }
    catch (e) { s.current = null; s.failed = arg; s.note(`${arg} FAILED: ${e.message}`); process.exitCode = 1; }
    break;
  }
  case "dashboard": (await import("./lib/dashboard.mjs")).serve(Number(arg) || 4777); break;
  case "approve": { const s = runState(arg); s.approved = true; s.save(); console.log(`Approved ${arg}.`); break; }
  case "replies": await A.replies(); break;
  case "analytics": await A.analytics(); break;
  case "seed": A.seed(); break;
  case "login": await yt.login(); break;
  case "telegram-id": {
    const r = await (await fetch(`https://api.telegram.org/bot${process.env.TELEGRAM_BOT_TOKEN}/getUpdates`)).json();
    const ids = [ ...new Set((r.result || []).map((u) => u.message?.chat?.id).filter(Boolean)) ];
    console.log(ids.length ? "Put this in .env as TELEGRAM_CHAT_ID=" + ids[ 0 ] : "Send your bot any message on Telegram first, then run this again.");
    break;
  }
  case "status": {
    const m = contentMap.get();
    console.log(`Hook bank: ${hookBank.get().length} | Content map: ${m.length} (${m.filter((x) => x.status === "proven").length} proven, ${m.filter((x) => x.status === "made").length} made) | Lessons: ${lessons.get().length} | Posted by agent: ${posted.get().length}`);
    console.log(`Keys: YouTube API ${yt.hasKey() ? "yes" : "NO"} | YouTube login ${yt.hasOAuth() ? "yes" : "NO"} | Telegram ${tg.hasTelegram() ? "yes" : "NO"}`);
    const last = allRuns().at(-1);
    if (last) { const s = runState(last.replace(".json", "")); console.log(`Last run ${s.date}: done ${s.done.join(" > ") || "-"}\n` + s.log.slice(-8).join("\n")); }
    break;
  }
  case "schedule": {
    const node = process.execPath, here = resolve(ROOT, "agent.mjs");
    const mk = (name, sched, sub) => execFileSync("schtasks", [ "/Create", "/F", "/TN", name, "/TR", `cmd /c cd /d "${ROOT}" && "${node}" "${here}" ${sub} >> "${ROOT}\\data\\agent.log" 2>&1`, ...sched ], { stdio: "inherit" });
    mk("Bitsnlogic Agent Daily", [ "/SC", "DAILY", "/ST", "06:00" ], "run");
    mk("Bitsnlogic Agent Tick", [ "/SC", "MINUTE", "/MO", "30" ], "tick");
    console.log("Scheduled: daily run at 06:00, tick every 30 min. Log: data/agent.log. Remove with: schtasks /Delete /TN \"Bitsnlogic Agent Daily\" /F");
    break;
  }
  default: console.log(readFileSyncHelp());
}
function readFileSyncHelp() { return "Commands: run | produce | plan | tick | dashboard | step <name> | approve <eNN> | replies | analytics | seed | status | login | telegram-id | schedule"; }
