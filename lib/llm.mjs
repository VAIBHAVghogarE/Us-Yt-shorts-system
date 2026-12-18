import { cfg } from "./store.mjs";

const API_BASE = "https://generativelanguage.googleapis.com/v1beta/models";
const DEFAULT_MODEL = process.env.GEMINI_MODEL || "gemini-3.5-flash-lite";
const FALLBACK_MODEL = process.env.GEMINI_FALLBACK_MODEL || "gemini-3.5-flash-lite";

const isMock = () => process.env.MOCK_LLM === "1" || process.env.DRY_RUN_LLM === "1";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/**
 * Convert the Claude-style tool names used by the agents into Gemini's
 * built-in tools. The fact checker uses WebSearch; Gemini implements that as
 * server-side Google Search grounding.
 */
function geminiTools(tools) {
  if (!tools) return [];
  const items = Array.isArray(tools) ? tools : String(tools).split(",");
  const names = items.map((x) => String(x).trim().toLowerCase());
  if (names.some((x) => x === "websearch" || x === "google_search" || x === "googlesearch")) {
    return [{ google_search: {} }];
  }
  return [];
}

function groundingDetails(data) {
  const metadata = data?.candidates?.[0]?.groundingMetadata || {};
  const sources = (metadata.groundingChunks || [])
    .map((chunk) => chunk?.web?.uri)
    .filter((url) => typeof url === "string" && /^https?:\/\//i.test(url));
  const queries = Array.isArray(metadata.webSearchQueries)
    ? metadata.webSearchQueries.filter(Boolean).map(String)
    : [];
  return { sources: [...new Set(sources)], queries };
}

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
  const cleaned = String(raw || "")
    .replace(/^\s*```(?:json)?\s*/im, "")
    .replace(/\s*```\s*$/, "")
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

async function execGeminiRest(promptText, { system, schema, model, tools, timeoutMs = 45000 } = {}) {
  const apiKey = (process.env.GEMINI_API_KEY || "").trim();
  if (!apiKey) {
    throw new Error("GEMINI_API_KEY is missing in environment");
  }

  const primary = (model || process.env.GEMINI_MODEL || cfg().models?.text || DEFAULT_MODEL).trim();
  const candidates = [primary, FALLBACK_MODEL].filter((m, idx, arr) => m && arr.indexOf(m) === idx);

  const body = {
    contents: [{ role: "user", parts: [{ text: promptText }] }],
    generationConfig: {
      temperature: 0.7,
      ...(schema ? { responseMimeType: "application/json", responseSchema: schema } : {}),
    },
  };
  if (system) {
    body.systemInstruction = { parts: [{ text: system }] };
  }
  const apiTools = geminiTools(tools);
  if (apiTools.length) body.tools = apiTools;

  let lastErr = null;

  for (const m of candidates) {
    for (let attempt = 0; attempt < 3; attempt++) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeoutMs);
      try {
        const res = await fetch(
          `${API_BASE}/${encodeURIComponent(m)}:generateContent?key=${encodeURIComponent(apiKey)}`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
            signal: controller.signal,
          }
        );

        const rawText = await res.text();
        let data = null;
        try {
          data = JSON.parse(rawText);
        } catch {}

        if (!res.ok) {
          const msg = data?.error?.message || rawText.slice(0, 300);
          const err = new Error(`Gemini HTTP ${res.status} (${m}): ${msg}`);
          err.retryable = res.status === 429 || res.status >= 500;
          throw err;
        }

        const out = (data?.candidates?.[0]?.content?.parts || [])
          .map((p) => p.text || "")
          .join("")
          .trim();

        if (!out) {
          const err = new Error(`Gemini empty output (${m})`);
          err.retryable = true;
          throw err;
        }

        const grounding = groundingDetails(data);
        return { text: out, ...grounding };
      } catch (err) {
        lastErr = err;
        if (err?.retryable && attempt < 2) {
          await sleep(1500 * (attempt + 1));
          continue;
        }
        break;
      } finally {
        clearTimeout(timer);
      }
    }
  }

  throw lastErr || new Error("Gemini REST request failed");
}

export async function ask(
  promptText,
  {
    schema,
    system = "You are a sharp short-form video strategist. Be concrete.",
    model,
    tools,
    timeoutMs,
    mcpConfig,
  } = {}
) {
  if (isMock()) {
    return schema ? mockFromSchema(schema) : "MOCK_RESPONSE";
  }
  if (mcpConfig) {
    throw new Error(
      "The Gemini REST adapter cannot drive a local MCP browser. Set research.mode to 'api' and provide YT_API_KEY."
    );
  }

  const result = await execGeminiRest(promptText, {
    system,
    schema,
    model,
    tools,
    timeoutMs: timeoutMs || (tools ? 90000 : 45000),
  });
  if (!schema) return result.text;

  const parsed = extractJson(result.text);
  if (parsed && Array.isArray(parsed.sources) && result.sources.length) {
    parsed.sources = [...new Set([...parsed.sources, ...result.sources])];
  }
  if (parsed && typeof parsed === "object") {
    parsed.groundingQueries = result.queries;
  }
  return parsed;
}

export async function work(promptText, { model, addDirs = [] } = {}) {
  if (isMock()) return "CLEAN";
  const chosenModel = model || cfg().models?.video || cfg().models?.text;
  const dirsNote = addDirs.length ? `\nAdditional directories: ${addDirs.join(", ")}` : "";
  const result = await execGeminiRest(`${promptText}${dirsNote}`, { model: chosenModel });
  return result.text;
}

export const costSoFar = () => 0;
