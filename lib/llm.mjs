const API_BASE = "https://generativelanguage.googleapis.com/v1beta/models";
const DEFAULT_MODEL = process.env.GEMINI_MODEL || "gemini-3.5-flash-lite";
const FALLBACK_MODEL = process.env.GEMINI_FALLBACK_MODEL || "gemini-2.5-flash-lite";

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

function parseJsonSafe(raw) {
  const cleaned = String(raw || "")
    .replace(/^\s*```(?:json)?\s*/i, "")
    .replace(/\s*```\s*$/, "")
    .trim();
  try {
    return JSON.parse(cleaned);
  } catch {
    const s = cleaned.indexOf("{");
    const e = cleaned.lastIndexOf("}");
    if (s !== -1 && e > s) return JSON.parse(cleaned.slice(s, e + 1));
    throw new Error(`Invalid JSON from Gemini: ${cleaned.slice(0, 250)}`);
  }
}

async function callGeminiRest({ prompt, system, schema, useSearch = false, timeoutMs = 45000 }) {
  const apiKey = (process.env.GEMINI_API_KEY || "").trim();
  if (!apiKey) throw new Error("GEMINI_API_KEY is missing in environment");

  const models = [DEFAULT_MODEL, FALLBACK_MODEL].filter(
    (m, i, arr) => m && arr.indexOf(m) === i
  );

  const finalPrompt =
    useSearch && schema
      ? `${prompt}\n\nRespond ONLY with a valid JSON object matching this schema (no markdown, no extra text):\n${JSON.stringify(schema)}`
      : prompt;

  const body = {
    contents: [{ role: "user", parts: [{ text: finalPrompt }] }],
    generationConfig: {
      temperature: 0.7,
      ...(!useSearch && schema
        ? { responseMimeType: "application/json", responseSchema: schema }
        : {}),
    },
  };
  if (system) body.systemInstruction = { parts: [{ text: system }] };
  if (useSearch) body.tools = [{ google_search: {} }];

  let lastErr = null;
  for (const model of models) {
    for (let attempt = 0; attempt < 3; attempt++) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeoutMs);
      try {
        const res = await fetch(
          `${API_BASE}/${encodeURIComponent(model)}:generateContent?key=${encodeURIComponent(apiKey)}`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
            signal: controller.signal,
          }
        );
        const text = await res.text();
        let data = null;
        try {
          data = JSON.parse(text);
        } catch {}

        if (!res.ok) {
          const msg = data?.error?.message || text.slice(0, 250);
          const err = new Error(`Gemini HTTP ${res.status} (${model}): ${msg}`);
          err.retryable = res.status === 429 || res.status >= 500;
          throw err;
        }

        const out = (data?.candidates?.[0]?.content?.parts || [])
          .map((p) => p.text || "")
          .join("")
          .trim();
        if (!out) {
          const err = new Error(`Gemini empty response (${model})`);
          err.retryable = true;
          throw err;
        }

        return schema ? parseJsonSafe(out) : out;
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
  throw lastErr || new Error("Gemini request failed");
}

export async function generateJSON(opts) {
  return callGeminiRest(opts);
}

export async function generateText(opts) {
  return callGeminiRest({ ...opts, schema: undefined });
}

export default { generateJSON, generateText, callGeminiRest };
