import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

process.env.GEMINI_API_KEY = "test-gemini-key";
process.env.NVIDIA_NIM_API_KEY = "test-nim-key";
process.env.GEMINI_FALLBACK_MODELS = "gemini-2.5-flash";
process.env.LLM_RETRY_BASE_MS = "1";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const { script, findPublication } = await import("../agents.mjs");
const { ask } = await import("../lib/llm.mjs");
const { validateRunId } = await import("../lib/store.mjs");
const { webSearch, webSearchMany } = await import("../lib/websearch.mjs");

const response = (status, payload) => ({
    ok: status >= 200 && status < 300,
    status,
    text: async () => typeof payload === "string" ? payload : JSON.stringify(payload),
});

const schema = {
    type: "object",
    required: ["pass", "flags", "sources"],
    properties: {
        pass: { type: "boolean" },
        flags: { type: "array", items: { type: "object" } },
        sources: { type: "array", items: { type: "string" } },
    },
};

function mockSearchFetch(url, duckEvidenceUrl = "https://duck.example/evidence") {
    if (typeof duckEvidenceUrl !== "string") duckEvidenceUrl = "https://duck.example/evidence";
    const target = String(url);
    const query = new URL(target).searchParams.get("q") ||
        new URL(target).searchParams.get("query") || "";
    if (target.includes("api.duckduckgo.com")) {
        return response(200, {
            Heading: "Duck result",
            AbstractURL: duckEvidenceUrl,
            AbstractText: `Duck evidence for ${query}.`,
            RelatedTopics: [{ FirstURL: "https://duckduckgo.com/Navigation", Text: "Navigation only" }],
        });
    }
    if (target.includes("en.wikipedia.org/w/rest.php")) {
        return response(200, {
            pages: [{ key: "Topic", title: "Topic", excerpt: `Topic evidence for ${query}` }],
        });
    }
    if (target.includes("en.wikipedia.org/api/rest_v1/page/summary")) {
        return response(200, {
            content_urls: { desktop: { page: "https://wikipedia.example/topic" } },
            extract: `Wikipedia evidence for ${query}`,
        });
    }
    if (target.includes("searxng.world")) {
        return response(200, {
            results: [{
                title: "Searx result",
                url: query.includes("specific claim")
                    ? "https://specific.example/source"
                    : "https://searx.example/source",
                content: `Searx evidence for ${query}`,
            }],
        });
    }
    if (target.includes("semanticscholar.org")) {
        return response(200, {
            data: [{
                title: "Paper result",
                abstract: `Paper evidence for ${query}`,
                url: "https://paper.example/source",
            }],
        });
    }
    throw new Error(`unexpected search URL: ${target}`);
}

test("script generation preserves raw lines and baseline schema behavior", async () => {
    for (const count of [9, 17]) {
        const lines = Array.from({ length: count }, (_, i) => `  line ${i}  `);
        let capturedPrompt = "";
        let capturedOptions = null;
        const state = {
            topic: { topic: "A topic", angle: "An angle", twist: "A twist" },
            script: null,
            note() {},
        };
        await script(state, "", async (promptText, options) => {
            capturedPrompt = promptText;
            capturedOptions = options;
            return {
                slug: "raw-script",
                title: "Raw script",
                lines,
                groundingQueries: [],
                groundingSources: [],
                llmProvider: "test-provider",
            };
        });

        assert.deepEqual(state.script.lines, lines, "generated lines must not be trimmed or filtered");
        assert.equal(state.script.groundingSources, undefined);
        assert.equal(state.script.llmProvider, undefined);
        assert.equal(state.llmProvider, "test-provider");
        assert.equal(capturedOptions.schema.properties.lines.minItems, undefined);
        assert.equal(capturedOptions.schema.properties.lines.maxItems, undefined);
        assert.equal(capturedOptions.model, undefined);
        assert.equal(capturedOptions.system, undefined);
        assert.doesNotMatch(capturedPrompt, /Research context/i);
        assert.match(capturedPrompt, /3D ENGINE VISUAL VOCABULARY/i);
    }
});

test("web search merges providers and rejects navigation pages", async () => {
    const originalFetch = globalThis.fetch;
    try {
        globalThis.fetch = mockSearchFetch;
        const result = await webSearch("specific claim evidence", { limit: 4 });
        assert.match(result.provider, /duckduckgo/);
        assert.match(result.provider, /wikipedia/);
        assert.match(result.provider, /searxng/);
        assert.match(result.provider, /semantic-scholar/);
        assert.deepEqual(result.results.map((hit) => new URL(hit.url).hostname), [
            "duck.example",
            "wikipedia.example",
            "specific.example",
            "paper.example",
        ]);
        assert.equal(result.results.some((hit) => hit.url.includes("duckduckgo.com")), false);
    } finally {
        globalThis.fetch = originalFetch;
    }
});

test("multi-query web search includes claim-specific evidence", async () => {
    const originalFetch = globalThis.fetch;
    try {
        globalThis.fetch = mockSearchFetch;
        const result = await webSearchMany(["broad topic", "specific claim"], {
            limit: 8,
            perQuery: 4,
        });
        assert.equal(result.results.some((hit) => hit.host === "specific.example" ||
            hit.url.includes("specific.example")), true);
        assert.equal(result.results.some((hit) => hit.query === "specific claim"), true);
    } finally {
        globalThis.fetch = originalFetch;
    }
});

test("grounded Gemini sources are limited to URLs returned by grounding", async () => {
    const real = "https://evidence.example/real";
    const fake = "https://invented.example/fake";
    const originalFetch = globalThis.fetch;
    try {
        globalThis.fetch = async (_url, init) => {
            const body = JSON.parse(init.body);
            if (body.tools?.length) {
                return response(200, {
                    candidates: [{
                        content: { parts: [{ text: `VERDICT: PASS\n${real}` }] },
                        groundingMetadata: {
                            groundingChunks: [{ web: { uri: real } }],
                            webSearchQueries: ["test query"],
                        },
                    }],
                });
            }
            return response(200, {
                candidates: [{
                    content: { parts: [{ text: JSON.stringify({ pass: true, flags: [], sources: [real, fake] }) }] },
                }],
            });
        };

        const result = await ask("fact check this", { schema, tools: "WebSearch" });
        assert.deepEqual(result.sources, [real]);
        assert.deepEqual(result.groundingSources, [real]);
        assert.match(result.llmProvider, /^gemini:/);
    } finally {
        globalThis.fetch = originalFetch;
    }
});

test("Gemini quota failure rotates to the fallback Gemini model", async () => {
    const real = "https://evidence.example/gemini-fallback";
    const originalFetch = globalThis.fetch;
    let primaryCalls = 0;
    let fallbackCalls = 0;
    let nimCalls = 0;
    try {
        globalThis.fetch = async (url, init) => {
            const target = String(url);
            if (target.includes("generativelanguage.googleapis.com")) {
                if (target.includes("gemini-3.5-flash-lite")) {
                    primaryCalls++;
                    return response(429, { error: { message: "RESOURCE_EXHAUSTED" } });
                }
                fallbackCalls++;
                const body = JSON.parse(init.body);
                if (body.tools?.length) {
                    return response(200, {
                        candidates: [{
                            content: { parts: [{ text: `VERDICT: PASS\n${real}` }] },
                            groundingMetadata: {
                                groundingChunks: [{ web: { uri: real } }],
                                webSearchQueries: ["fallback query"],
                            },
                        }],
                    });
                }
                return response(200, {
                    candidates: [{
                        content: { parts: [{ text: JSON.stringify({ pass: true, flags: [], sources: [real] }) }] },
                    }],
                });
            }
            if (target.includes("integrate.api.nvidia.com")) {
                nimCalls++;
                return response(500, { error: { message: "NIM should not be called" } });
            }
            throw new Error(`unexpected fetch: ${target}`);
        };

        const result = await ask("fact check this", { schema, tools: "WebSearch" });
        assert.equal(primaryCalls, 1, "quota errors must rotate immediately");
        assert.equal(fallbackCalls, 2, "fallback model needs one grounded + one structured call");
        assert.equal(nimCalls, 0);
        assert.match(result.llmProvider, /^gemini:gemini-2\.5-flash\+grounded$/);
        assert.deepEqual(result.sources, [real]);
    } finally {
        globalThis.fetch = originalFetch;
    }
});

test("Gemini quota failure automatically uses NIM with fetched evidence", async () => {
    const real = "https://evidence.example/nim";
    const fake = "https://invented.example/nim-fake";
    const originalFetch = globalThis.fetch;
    let nimCalls = 0;
    try {
        globalThis.fetch = async (url, init) => {
            const target = String(url);
            if (target.includes("generativelanguage.googleapis.com")) {
                return response(429, { error: { message: "RESOURCE_EXHAUSTED" } });
            }
            if (target.includes("api.duckduckgo.com") ||
                target.includes("en.wikipedia.org") ||
                target.includes("searxng.world") ||
                target.includes("semanticscholar.org")) {
                return mockSearchFetch(target, real);
            }
            if (target.includes("integrate.api.nvidia.com")) {
                nimCalls++;
                const body = JSON.parse(init.body);
                assert.match(body.messages.at(-1).content, /WEB EVIDENCE/);
                assert.match(body.messages.at(-1).content, /evidence\.example\/nim/);
                if (nimCalls === 1) {
                    assert.equal(body.response_format.type, "json_schema");
                    return response(400, { error: { message: "response_format unsupported" } });
                }
                if (nimCalls === 2) {
                    assert.equal(body.response_format.type, "json_object");
                    return response(400, { error: { message: "json_object unsupported" } });
                }
                assert.equal(body.response_format, undefined);
                return response(200, {
                    choices: [{ message: { content: JSON.stringify({ pass: true, flags: [], sources: [real, fake] }) } }],
                });
            }
            throw new Error(`unexpected fetch: ${target}`);
        };

        const result = await ask("fact check this", {
            schema,
            tools: "WebSearch",
            searchQueries: ["barcode reader"],
        });
        assert.equal(nimCalls, 3);
        assert.match(result.llmProvider, /^nvidia-nim:/);
        assert.deepEqual(result.sources, [real]);
        assert.deepEqual(result.groundingSources, [
            real,
            "https://wikipedia.example/topic",
            "https://searx.example/source",
            "https://paper.example/source",
        ]);
    } finally {
        globalThis.fetch = originalFetch;
    }
});

test("run ids are constrained to date-shaped metadata files", () => {
    assert.equal(validateRunId("2026-12-18"), "2026-12-18");
    assert.equal(validateRunId("2026-12-18-2"), "2026-12-18-2");
    assert.throws(() => validateRunId("../secrets"), /Invalid run id/);
    assert.throws(() => validateRunId("e01-job"), /Invalid run id/);
});

test("publication lookup uses episode and exact-topic idempotency keys", () => {
    const records = [
        { episode: "e01", topic: "Why the fridge opens" },
        { episode: "e02", topic: "How touchscreens work" },
    ];
    assert.equal(findPublication(records, { episode: "e01", topic: { topic: "Different title" } }).episode, "e01");
    assert.equal(findPublication(records, {
        episode: "e99",
        topic: { topic: "how touchscreens work" },
    }).episode, "e02");
    assert.equal(findPublication(records, {
        episode: "e99",
        topic: { topic: "A completely unrelated topic" },
    }), null);
});

test("workflow uses exact run ids and upload-artifact v4 directory roots", async () => {
    const workflow = await readFile(join(root, ".github/workflows/pipeline.yml"), "utf8");
    assert.match(workflow, /node agent\.mjs produce --run-id "\$RUN_ID"/);
    assert.match(workflow, /node agent\.mjs step approval --run-id "\$RUN_ID"/);
    assert.match(workflow, /node agent\.mjs step publish --run-id "\$RUN_ID"/);
    assert.doesNotMatch(workflow, /path: \.\s*$/m);
    assert.match(workflow, /name: content-state-\$\{\{ needs\.plan\.outputs\.run_id \}\}[\s\S]*?path: data/);
    assert.match(workflow, /name: video-\$\{\{ needs\.render\.outputs\.run_id \}\}[\s\S]*?path: out/);
    assert.match(workflow, /name: manual-upload-\$\{\{ needs\.render\.outputs\.run_id \}\}/);
    assert.match(workflow, /NVIDIA_NIM_API_KEY: \$\{\{ secrets\.NVIDIA_NIM_API_KEY \}\}/);
    assert.match(workflow, /concurrency:\s+group: daily-content-pipeline/);
    assert.match(workflow, /data\/discovered-channels\.json/);
    assert.match(workflow, /data\/channel-stats\.json/);
    assert.match(workflow, /data\/runs\/\*-job\.json/);
    assert.match(workflow, /!cancelled\(\) && steps\.queue\.outputs\.exists == 'true'/);
    assert.match(workflow, /ref: main/);
    assert.doesNotMatch(workflow, /git push[^\n]*\|\| true/);

    const renderWorkflow = await readFile(join(root, ".github/workflows/render.yml"), "utf8");
    assert.match(renderWorkflow, /GEMINI_SCENE_FALLBACK_MODEL/);
    assert.match(renderWorkflow, /github\.event_name == 'pull_request' && 'fallback'/);
});
