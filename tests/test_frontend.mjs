// Run with: node --test tests/test_frontend.mjs
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import test from "node:test";

const web = new URL("../web/", import.meta.url);

async function load(name, fragment = "") {
  // ComfyUI serves these files as ES modules; use the same source without a
  // package.json or any stubs for ComfyUI's runtime.
  const source = readFileSync(new URL(name, web));
  return import(`data:text/javascript;base64,${source.toString("base64")}${fragment}`);
}

const strip = await load("score_strip.js");
const routes = await load("pack_routes.js");

test("frontend modules load without ComfyUI, the DOM or network requests", async () => {
  const descriptor = Object.getOwnPropertyDescriptor(globalThis, "fetch");
  Object.defineProperty(globalThis, "fetch", {
    configurable: true,
    value() { assert.fail("module load must not make a request"); },
  });
  try {
    for (const name of readdirSync(web).filter(name => name.endsWith(".js"))) {
      await load(name, "#load-check");
    }
  } finally {
    Object.defineProperty(globalThis, "fetch", descriptor);
  }
});

test("strip labels shorten on word boundaries and the summary stays in words", () => {
  assert.equal(strip.shortLabel("Continuation", 75), "Continue");
  assert.equal(strip.shortLabel("Opening", 20), "");
  assert.equal(strip.sectionColor("Verse 2"), strip.sectionColor("verse"));
  assert.equal(strip.sourceSummary({ bars: 16, fields: { M: "4/4", K: "G" }, anchor_bpm: 100, voices: 2 }, 6, 13),
    "16 bars · 4/4 · 100 BPM · G major · 2 voices · bars 6–13 of 16");
  assert.equal(strip.sourceSummary(null), "No ABC score");
});

const json = (body, status) => Response.json(body, { status });
const civitai = () => json({ error: { type: "backend_route_unavailable" } }, 501);
const missing = () => new Response("404: Not Found", { status: 404 });

test("pack routes count as unavailable on a host's 501 or a plain 404", async () => {
  assert.equal(await routes.unavailableHost(civitai()), "civitai");
  assert.equal(await routes.unavailableHost(missing()), "other");
  assert.equal(await routes.routeUnavailable(civitai()), true);
  assert.equal(await routes.routeUnavailable(missing()), true);
  assert.equal(await routes.routeUnavailable(json({ error: "Not found" }, 404)), false);
  assert.equal(await routes.routeUnavailable(json({ error: { type: "other" } }, 501)), false);
  assert.equal(await routes.routeUnavailable(json({ error: "Bad ABC" }, 400)), false);
});

test("route errors identify ACE Music Kit and leave the original response readable", async () => {
  const response = civitai();
  await assert.rejects(routes.requireRoute(response), {
    name: "RouteUnavailable",
    host: "civitai",
    message: "Not available on this host: it needs the ACE Music Kit server routes.",
  });
  assert.equal((await response.json()).error.type, "backend_route_unavailable");
  const handlerError = json({ error: "Not found" }, 404);
  assert.equal(await routes.requireRoute(handlerError), handlerError);
});
