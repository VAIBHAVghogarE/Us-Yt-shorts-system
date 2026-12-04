#!/usr/bin/env node
// SVG -> transparent PNG using the Playwright Chromium you already have.
// Usage: node svg2png.mjs manifest.json [size]
// manifest: [{ "svg": "/abs/in.svg", "png": "/abs/out.png" }]
// Always exits 0 — failures are reported in JSON so the pipeline never dies.

import { readFileSync, existsSync, mkdirSync } from "node:fs";
import { dirname } from "node:path";

const manifestPath = process.argv[2];
const SIZE = Math.max(128, Number(process.argv[3] || 512));
const out = { ok: false, done: [], failed: [] };

async function getChromium() {
  for (const pkg of ["playwright", "playwright-core"]) {
    try { const m = await import(pkg); if (m?.chromium) return m.chromium; } catch {}
  }
  return null;
}

function wrap(svg) {
  return `<!doctype html><html><head><meta charset="utf-8"><style>
    html,body{margin:0;padding:0;background:transparent;overflow:hidden}
    svg{width:${SIZE}px;height:${SIZE}px;display:block}
  </style></head><body>${svg}</body></html>`;
}

(async () => {
  if (!manifestPath || !existsSync(manifestPath)) {
    console.log(JSON.stringify({ ...out, error: "manifest missing" })); return;
  }
  const items = JSON.parse(readFileSync(manifestPath, "utf8"))
    .filter((i) => i?.svg && i?.png && existsSync(i.svg));
  if (!items.length) { console.log(JSON.stringify({ ...out, ok: true })); return; }

  const chromium = await getChromium();
  if (!chromium) {
    console.log(JSON.stringify({ ...out, error: "playwright not installed (npx playwright install chromium)" }));
    return;
  }

  let browser = null;
  try {
    try { browser = await chromium.launch({ channel: "chrome", headless: true }); }
    catch { browser = await chromium.launch({ headless: true }); }

    const ctx = await browser.newContext({
      viewport: { width: SIZE, height: SIZE },
      deviceScaleFactor: 1,
      javaScriptEnabled: false,      // untrusted SVG hardening
      bypassCSP: true,
    });
    // no external network from generated art
    await ctx.route("**/*", (route) => {
      const u = route.request().url();
      if (/^https?:/i.test(u)) return route.abort();
      return route.continue();
    });

    const page = await ctx.newPage();
    for (const it of items) {
      try {
        mkdirSync(dirname(it.png), { recursive: true });
        await page.setContent(wrap(readFileSync(it.svg, "utf8")), { waitUntil: "load", timeout: 15000 });
        const el = page.locator("svg").first();
        await el.waitFor({ state: "visible", timeout: 5000 });
        await el.screenshot({ path: it.png, omitBackground: true, timeout: 15000 });
        if (existsSync(it.png)) out.done.push(it.png);
        else out.failed.push({ svg: it.svg, error: "empty output" });
      } catch (e) {
        out.failed.push({ svg: it.svg, error: String(e.message || e).slice(0, 160) });
      }
    }
    out.ok = out.done.length > 0;
  } catch (e) {
    out.error = String(e.message || e).slice(0, 200);
  } finally {
    try { await browser?.close(); } catch {}
  }
  console.log(JSON.stringify(out));
})();