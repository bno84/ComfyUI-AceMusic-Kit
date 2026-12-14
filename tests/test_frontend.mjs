// Run with: node --test tests/test_frontend.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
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

test("shared helpers load without ComfyUI, the DOM or network requests", async () => {
  const descriptor = Object.getOwnPropertyDescriptor(globalThis, "fetch");
  Object.defineProperty(globalThis, "fetch", {
    configurable: true,
    value() { assert.fail("module load must not make a request"); },
  });
  try {
    for (const name of ["pack_routes.js", "score_strip.js"]) {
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

const app = {registerExtension(extension) { this.extension = extension; }};
globalThis.aceTestApp = app;
const source = readFileSync(new URL("saved_score.js", web), "utf8")
  .replace('import { app } from "../../scripts/app.js";', "const app = globalThis.aceTestApp;");
const saved = await import("data:text/javascript;base64," + Buffer.from(source).toString("base64"));
delete globalThis.aceTestApp;

test("player controls precede audioUI and leave YuE2 nodes alone", () => {
  const data = {name: "bno84.SaveYuE2Bundle", input_order: {},
    input: {required: {audio: [], filename_prefix: []}, optional: {flac_title: [], plan: []}}};
  app.extension.beforeRegisterNodeDef(null, data);
  assert.equal(data.input.required.audioUI, undefined);
  data.name = "bno84.SaveAceMusicBundle";
  app.extension.beforeRegisterNodeDef(null, data);
  assert.deepEqual(data.input_order.required, ["audio", "filename_prefix", "flac_title", "audioUI"]);
  assert.deepEqual(data.input_order.optional, ["plan"]);
});

test("reference selection restores the whole score and plan in a nested graph", () => {
  const widgets = ["source", "abc", "plan", "start_bar", "end_bar"].map(name => ({name}));
  const node = {id: 5, comfyClass: "bno84.AceMusicAdvancedScore", widgets};
  app.graph = {_nodes: [{id: 2, subgraph: {_nodes: [node]}}, {comfyClass: "bno84.YuE2AdvancedScore"}]};
  assert.deepEqual(saved.referenceTargets(app.graph), [{node, id: "2:5"}]);
  saved.useReference(node, "X:1", "bpm: 120\n");
  assert.deepEqual(widgets.map(w => w.value), ["reuse", "X:1", "bpm: 120\n", 1, 0]);
  node.inputs = [{name: "plan", link: 0}];
  assert.throws(() => saved.useReference(node, "new", ""), /linked plan/);
  assert.equal(widgets[1].value, "X:1");
});

test("preview sends the saved text to both ABC views", async () => {
  const calls = [];
  const views = saved.scoreViews({_nodes: [
    {type: "bno84.ABCPreview", abcPreview: {setAbc: abc => calls.push(abc)}},
    {type: "bno84.ABCTimeline", setAbcTimeline: async abc => calls.push(abc)},
  ]});
  await saved.showScore(views, "X:1");
  assert.deepEqual(calls, ["X:1", "X:1"]);
});

test("the saver panel restores workflow properties and replaces stale text on execution", () => {
  const element = () => ({
    dataset: {}, setAttribute() {}, append() {}, replaceChildren() {}, addEventListener() {},
  });
  globalThis.document = {getElementById: () => true, createElement: element, createElementNS: element};
  try {
    const node = {
      comfyClass: "bno84.SaveAceMusicBundle",
      properties: {acemusic_abc: "old", acemusic_plan: "old plan"},
      addDOMWidget: () => ({options: {}}),
    };
    app.extension.nodeCreated(node);
    const panel = node.aceMusicSavedScore;
    node.inputs = [{name: "style", link: 23}];
    globalThis.requestAnimationFrame = callback => callback();
    try { node.onConfigure(); } finally { delete globalThis.requestAnimationFrame; }
    assert.deepEqual(node.inputs, [{name: "caption", link: 23}]);
    panel.setExpanded("acemusic_plan");
    assert.equal(panel.text.value, "old plan");
    node.onExecuted({acemusic_abc: ["first", "last"], acemusic_plan: ["one", "two"]});
    assert.equal(panel.text.value, "two");
    panel.setExpanded("acemusic_abc");
    assert.equal(panel.text.value, "last");
    node.onExecuted({acemusic_abc: [""], acemusic_plan: ["only plan"]});
    assert.ok(panel.preview.disabled && panel.use.disabled && panel.text.hidden);
    assert.equal(panel.planToggle.disabled, false);
    node.onExecuted({acemusic_abc: ["only score"], acemusic_plan: [""]});
    assert.equal(node.properties.acemusic_plan, "");
    assert.equal(panel.planToggle.disabled, true);
  } finally {
    delete globalThis.document;
  }
});

const embedApp = {registerExtension(extension) { this.extension = extension; }};
const api = {};
globalThis.embedTest = {app: embedApp, api, requireRoute: routes.requireRoute, ...saved};
const embedSource = readFileSync(new URL("embed_song.js", web), "utf8")
  .replace(/^import (.*) from .*;$/gm, "const $1 = globalThis.embedTest;");
const loadSong = await import("data:text/javascript;base64," + Buffer.from(embedSource).toString("base64"));
delete globalThis.embedTest;

test("the song node names its stored song and warns when another FLAC is chosen", () => {
  assert.equal(loadSong.songName("audio/yue2/song_00624.flac [output]"), "song_00624");
  assert.equal(loadSong.songName("night folding.flac"), "night folding");
  assert.deepEqual(loadSong.songSummary({ song: "a.flac", source: "a.flac", abc: "X:1", label: "12 bars · 158 BPM · 4/4 · Bm" }),
    { text: "a · 12 bars · 158 BPM · 4/4 · Bm", warning: "" });
  assert.equal(loadSong.songSummary({ song: "a.flac", source: "a.flac", abc: "X:1" }).text, "a");
  assert.match(loadSong.songSummary({ song: "b.flac", source: "a.flac", abc: "X:1" }).warning, /from a, not b. Choose the FLAC again/);
  assert.match(loadSong.songSummary({ song: "a.flac", source: undefined, abc: "" }).text, /No song data stored/);
});

test("the song node opens only a stored workflow it can read", () => {
  assert.deepEqual(loadSong.storedWorkflow('{"nodes": [], "links": []}'), { workflow: { nodes: [], links: [] } });
  assert.match(loadSong.storedWorkflow("").error, /No song workflow/);
  for (const bad of ["{", '{"prompt": 1}', "null"]) assert.match(loadSong.storedWorkflow(bad).error, /cannot be read/);
});

test("the native player precedes upload and all four stored fields", () => {
  const data = {name: "bno84.EmbedAceMusicKitSong", input_order: {}, input: {required: {
    audio: [], song_prompt: [], song_workflow: [], song_abc: [], song_plan: [], upload: [],
  }}};
  embedApp.extension.beforeRegisterNodeDef(null, data);
  assert.deepEqual(data.input_order.required,
    ["audio", "audioUI", "upload", "song_prompt", "song_workflow", "song_abc", "song_plan"]);
});

test("choosing a song stores the latest FLAC only and can reopen its workflow", async () => {
  const widgets = ["audio", "song_prompt", "song_workflow", "song_abc", "song_plan"]
    .map(name => ({name, value: ""}));
  const panel = Object.create(loadSong.EmbedSongPanel.prototype);
  Object.assign(panel, {node: {widgets}, request: 0, render() {}, message() {}});
  let finish;
  api.fetchApi = () => new Promise(resolve => { finish = resolve; });
  widgets[0].value = "old.flac";
  const old = panel.store();
  widgets[0].value = "new.flac";
  const plan = "caption: |\n  café\n";
  const workflow = JSON.stringify({nodes: [], links: []});
  api.fetchApi = async () => json({prompt: "{}", workflow, abc: "", plan, label: "YAML plan only"});
  await panel.store();
  finish(json({prompt: "old", workflow: "", abc: "old", plan: ""}));
  await old;
  assert.deepEqual(widgets.map(w => w.value), ["new.flac", "{}", workflow, "", plan]);
  assert.equal(panel.node.properties[loadSong.SOURCE], "new.flac");
  assert.equal(loadSong.songSummary({source: "new.flac", plan}).text, "new");
  let opened;
  embedApp.loadGraphData = (...args) => { opened = args; };
  await panel.openWorkflow();
  assert.deepEqual(opened, [{nodes: [], links: []}, true, true, "new"]);
});
