import { spawn } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { cfg } from "./store.mjs";

const isMock = () => process.env.MOCK_LLM === "1" || process.env.DRY_RUN_LLM === "1";

function mockFromSchema(schema) {
  if (!schema || typeof schema !== "object") return {};
  if (schema.type === "array") return [];
  if (schema.type === "string") return "test value";
  if (schema.type === "integer" || schema.type === "number") return 1;
  if (schema.type === "boolean") return true;

  const obj = {};
  const props = schema.properties || {};
  for (const [k, v] of Object.entries(props)) {
    if (v.enum?.length) obj[k] = v.enum[0];
    else if (v.type === "array") {
      if (k === "lines") {
        obj[k] = [
          "You open the fridge at 11 PM when nothing is inside. Why do you still look?",
          "You already know the milk is finished and the shelf is empty.",
          "Your hand still reaches for the handle like a reflex.",
          "Inside, the light turns on and your eyes scan the same empty racks.",
          "Nothing new appeared in the last five minutes.",
          "So why does your brain keep running this check?",
          "Small habits run on low-effort autopilot loops.",
          "When you feel bored or restless, your brain seeks a quick reward.",
          "Opening the fridge feels like checking for a surprise.",
          "But here is the part everybody gets wrong.",
          "You are not looking for food—you are looking for a state change.",
          "The fridge is just an easy micro-break from whatever you were doing.",
          "Even when you walk away empty-handed, the habit loop got triggered.",
          "Next time you are bored, notice what you are trying to escape—you open the fridge..."
        ];
      } else if (k === "hooks") {
        obj[k] = [
          {
            hook: "You do this every night even when you know the answer. Why?",
            type: "Question",
            sourceTitle: "Test Outlier",
            topic: "habit autopilot loop"
          }
        ];
      } else if (k === "tags") {
        obj[k] = ["shorts", "psychology", "everyday habits", "curiosity"];
      } else if (k === "sources") {
        obj[k] = ["https://example.com/source"];
      } else {
        obj[k] = [];
      }
    } else if (v.type === "integer" || v.type === "number") {
      obj[k] = k === "coverLine" ? 0 : 1000;
    } else if (v.type === "boolean") {
      obj[k] = true;
    } else if (v.type === "object") {
      obj[k] = mockFromSchema(v);
    } else {
      if (k === "slug") obj[k] = "empty-fridge-habit";
      else if (k === "title") obj[k] = "Why you check an empty fridge?";
      else if (k === "topic") obj[k] = "Why we check an empty fridge";
      else if (k === "angle") obj[k] = "Habit loops and boredom relief rather than hunger";
      else if (k === "twist") obj[k] = "People think it is about food, but it is a quick mental break";
      else if (k === "why") obj[k] = "Relatable daily habit with a clear twist";
      else if (k === "description") obj[k] = "Why your brain keeps opening an empty fridge on autopilot. #shorts";
      else if (k === "pinnedComment") obj[k] = "Be honest—how many times a day do you check the fridge for no reason?";
      else obj[k] = "mock text";
    }
  }
  return obj;
}

async function execGemini(args, input, cwd, envExtra = {}, retries = 2) {
  for (let attempt = 0; ; attempt++) {
    try {
      return await new Promise((resolve, reject) => {
        const p = spawn("gemini", ["--skip-trust", ...args], {
          cwd,
          env: { ...process.env, GEMINI_CLI_TRUST_WORKSPACE: "true", ...envExtra },
          windowsHide: true,
        });
        let out = "", err = "";
        p.stdout.on("data", (d) => (out += d));
        p.stderr.on("data", (d) => (err += d));
        p.on("error", (e) => reject(new Error(`failed to start gemini: ${e.message}`)));
        p.on("close", (code) => {
          if (code !== 0) {
            return reject(new Error(`gemini exited ${code}: ${(err || out).slice(0, 800)}`));
          }
          resolve({ out: out.trim(), err: err.trim() });
        });
        if (input) p.stdin.end(input);
        else p.stdin.end();
      });
    } catch (e) {
      if (attempt >= retries) throw e;
      await new Promise((r) => setTimeout(r, 1500 * (attempt + 1)));
    }
  }
}

function syncMcpToProjectSettings(mcpConfigPath, cwd) {
  if (!mcpConfigPath || !existsSync(mcpConfigPath)) return;
  try {
    const incoming = JSON.parse(readFileSync(mcpConfigPath, "utf8"));
    const baseDir = cwd || process.cwd();
    const geminiDir = join(baseDir, ".gemini");
    mkdirSync(geminiDir, { recursive: true });
    const settingsPath = join(geminiDir, "settings.json");
    const existing = existsSync(settingsPath) ? JSON.parse(readFileSync(settingsPath, "utf8")) : {};
    existing.mcpServers = { ...(existing.mcpServers || {}), ...(incoming.mcpServers || {}) };
    writeFileSync(settingsPath, JSON.stringify(existing, null, 2));
  } catch {}
}

function parseSafe(str) {
  try {
    return JSON.parse(str);
  } catch {
    let inString = false;
    let escaped = false;
    let fixed = "";
    for (let i = 0; i < str.length; i++) {
      const ch = str[i];
      const code = ch.charCodeAt(0);
      if (escaped) {
        fixed += ch;
        escaped = false;
        continue;
      }
      if (ch === "\\") {
        fixed += ch;
        escaped = true;
        continue;
      }
      if (ch === '"') {
        inString = !inString;
        fixed += ch;
        continue;
      }
      if (inString && code < 0x20) {
        if (ch === "\n") fixed += "\\n";
        else if (ch === "\r") fixed += "\\r";
        else if (ch === "\t") fixed += "\\t";
        continue;
      }
      fixed += ch;
    }
    return JSON.parse(fixed);
  }
}

function extractJson(raw) {
  const cleaned = raw
    .replace(/^```(?:json)?\s*/im, "")
    .replace(/\s*```$/m, "")
    .trim();

  try {
    return parseSafe(cleaned);
  } catch {
    const startObj = cleaned.indexOf("{");
    const endObj = cleaned.lastIndexOf("}");
    if (startObj !== -1 && endObj > startObj) {
      return parseSafe(cleaned.slice(startObj, endObj + 1));
    }
    throw new Error(`Invalid JSON from gemini: ${cleaned.slice(0, 400)}`);
  }
}

export async function ask(
  promptText,
  { schema, system = "You are a sharp short-form video strategist. Be concrete.", model, mcpConfig, cwd } = {}
) {
  if (isMock()) {
    return schema ? mockFromSchema(schema) : "MOCK_RESPONSE";
  }

  const chosenModel = model || cfg().models?.text;
  if (mcpConfig) syncMcpToProjectSettings(mcpConfig, cwd);

  const fullPrompt = [
    system ? `SYSTEM INSTRUCTIONS:\n${system}` : "",
    schema
      ? `IMPORTANT: Respond ONLY with valid JSON matching this JSON Schema (no markdown fences, no extra prose):\n${JSON.stringify(schema)}`
      : "",
    `USER PROMPT:\n${promptText}`,
  ]
    .filter(Boolean)
    .join("\n\n");

  const args = ["-p", fullPrompt];
  if (chosenModel) args.push("-m", chosenModel);

  const envExtra = mcpConfig ? { MCP_CONFIG_PATH: mcpConfig } : {};
  const { out } = await execGemini(args, "", cwd, envExtra);
  return schema ? extractJson(out) : out;
}

export async function work(promptText, { cwd, model, addDirs = [] } = {}) {
  if (isMock()) return "CLEAN";
  const chosenModel = model || cfg().models?.video || cfg().models?.text;
  const dirsNote = addDirs.length ? `\nAdditional directories: ${addDirs.join(", ")}` : "";
  const args = ["-p", `${promptText}${dirsNote}`];
  if (chosenModel) args.push("-m", chosenModel);
  const { out } = await execGemini(args, "", cwd);
  return out;
}

export const costSoFar = () => 0;
