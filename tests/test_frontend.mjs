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
  data.name = "bno84.SaveAceMusicFlacAbcPlan";
  app.extension.beforeRegisterNodeDef(null, data);
  assert.deepEqual(data.input_order.required, ["audio", "filename_prefix", "flac_title", "audioUI"]);
  assert.deepEqual(data.input_order.optional, ["plan"]);
});

test("reference selection resets the bar range in a nested graph", () => {
  const widgets = ["source", "abc", "properties", "start_bar", "end_bar"].map(name => ({name}));
  const node = {id: 5, comfyClass: "bno84.AceMusicAdvancedPlanner", widgets};
  app.graph = {_nodes: [{id: 2, subgraph: {_nodes: [node]}}, {comfyClass: "bno84.YuE2AdvancedScore"}]};
  assert.deepEqual(saved.referenceTargets(app.graph), [{node, id: "2:5"}]);
  saved.useReference(node, "X:1");
  assert.deepEqual(widgets.map(w => w.value), [true, "X:1", "reference", 1, 0]);
  node.inputs = [{name: "properties", link: 0}];
  assert.throws(() => saved.useReference(node, "new"), /linked properties/);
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
      comfyClass: "bno84.SaveAceMusicFlacAbcPlan",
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

const settings = await load("history_settings.js");
const historyApp = {registerExtension(extension) { this.extension = extension; }};
globalThis.historyTest = {app: historyApp, api, ...settings, ...saved, ...routes, ...strip};
const historySource = readFileSync(new URL("song_history.js", web), "utf8")
  .replace(/^import (.*) from .*;$/gm, "const $1 = globalThis.historyTest;");
const history = await import("data:text/javascript;base64," + Buffer.from(historySource).toString("base64"));
delete globalThis.historyTest;

test("history recognizes saved audio and selects complete groups in either direction", () => {
  assert.equal(historyApp.extension.name, "bno84.AceMusicSongHistory");
  assert.ok(history.savesSong({audio: [{filename: "song.flac", type: "output"}]}));
  const groups = [0, 4, 8].map(bar => ({bar, bars: 4, seconds: 8, starts_section: bar !== 4}));
  assert.deepEqual(history.sectionRange(groups, 1), [0, 2]);
  assert.deepEqual(history.dragRange(groups, 10, 5), [1, 3]);
  assert.equal(history.rangeInfo(groups, [1, 3]).firstBar, 5);
  assert.equal(history.rangeInfo(groups, [1, 3]).duration, 16);
});

function acePrompt(seed, caption, lyrics, duration) {
  const inputs = {seed: ["5", 0], caption: ["23:28", 0], lyrics: ["23:27", 0], duration: ["23:33", 0]};
  return {
    5: {class_type: "SeedNode", inputs: {seed}},
    6: {class_type: "AceMusicFlashGenerateABC", inputs: {...inputs, abc_top_p: 0.9}},
    7: {class_type: "TextEncodeAceMusicFlash", inputs: {...inputs, music_temperature: 0.8}},
    10: {class_type: "KSampler", inputs: {positive: ["7", 0], seed: ["5", 0], steps: 15}},
    11: {class_type: "KSampler", inputs: {positive: ["99", 0], seed: 777, steps: 50}},
    "23:27": {class_type: "PrimitiveStringMultiline", inputs: {value: lyrics}},
    "23:28": {class_type: "PrimitiveStringMultiline", inputs: {value: caption}},
    "23:33": {class_type: "PrimitiveFloat", inputs: {value: duration}},
  };
}

test("history restores promoted subgraph controls, a shared seed and ACE sampling only", () => {
  const past = settings.runSettings(acePrompt(123, "jazz", "坂の上\n", 120));
  const current = settings.runSettings(acePrompt(0, "", "", 30));
  const widgets = ["value_1", "value_2", "value"].map(name => ({name}));
  const sub = {inputs: widgets, links: {}, _nodes: []};
  [27, 28, 33].forEach((id, slot) => {
    sub.links[id] = {origin_id: -10, origin_slot: slot};
    sub._nodes.push({id, graph: sub, inputs: [{name: "value", link: id}]});
  });
  const seed = {name: "seed", value: 0};
  const fixed = {name: "control_after_generate", value: "randomize"};
  const root = {_nodes: [{id: 23, widgets, subgraph: sub}, {id: 5, widgets: [seed, fixed]},
    {id: 6, widgets: [{name: "abc_top_p"}]}, {id: 7, widgets: [{name: "music_temperature"}]},
    {id: 10, widgets: [{name: "steps"}]}]};
  assert.equal(current.some(item => item.owner === "11"), false);
  assert.equal(settings.compareSettings(past, current).caption, "differs");
  const groups = ["lyrics", "caption", "seed", "duration", "sampling"];
  assert.deepEqual(settings.restoreSettings(root, past, current, groups), {count: 7, skipped: []});
  assert.deepEqual(widgets.map(w => w.value), ["坂の上\n", "jazz", 120]);
  assert.deepEqual([seed.value, fixed.value], [123, "fixed"]);
  assert.equal(root._nodes[4].widgets[0].value, 15);
});

test("incompatible stage seeds cannot overwrite one shared control", () => {
  const prompt = acePrompt(1, "", "", 60);
  prompt[7].inputs.seed = 2;
  const seed = {name: "seed", value: 7};
  const root = {_nodes: [{id: 5, widgets: [seed]}]};
  const current = settings.runSettings(acePrompt(7, "", "", 60));
  assert.throws(() => settings.restoreSettings(root, settings.runSettings(prompt), current, ["seed"]), /share one control/);
  assert.equal(seed.value, 7);
  assert.throws(() => settings.restoreSettings(root, settings.runSettings(acePrompt(2 ** 60, "", "", 60)), current, ["seed"]), /No matching/);
});

test("history panel opens a scored song and a plan-only song, then releases the player", async () => {
  function element() {
    return {
      children: [], style: {}, dataset: {}, classList: {toggle() {}},
      append(...items) { this.children.push(...items); },
      replaceChildren(...items) { this.children = items; },
      remove() {}, addEventListener() {}, setAttribute() {},
    };
  }
  globalThis.document = {getElementById: () => true, createElement: element, createElementNS: element};
  globalThis.Audio = class { pause() { this.paused = true; } removeAttribute() {} };
  const group = {bar: 0, bars: 4, seconds: 8, label: "verse", starts_section: true};
  const songs = [true, false].map(scored => ({
    path: scored ? "song.flac" : "plan.flac", name: scored ? "song" : "plan", has_plan: true,
    mtime: 123, seconds: 8, plan: "bpm: 120", abc: scored ? "X:1" : "", prompt: acePrompt(1, "test", "", 60),
    score: {fields: {}, bars: scored ? 4 : 0, seconds: 8, groups: scored ? [group] : [], sections: scored ? [group] : []},
  }));
  api.addEventListener = api.removeEventListener = () => {};
  api.fetchApi = async url => url.includes("/song?")
    ? json(songs.find(song => url.includes(song.path))) : json({songs, total: songs.length});
  historyApp.graph = {_nodes: []};
  historyApp.graphToPrompt = async () => ({output: songs[0].prompt});
  const node = {comfyClass: "bno84.AceMusicSongHistory", size: [700, 600], addDOMWidget: () => ({})};
  try {
    historyApp.extension.nodeCreated(node);
    const panel = node.aceMusicSongHistory;
    await panel.load();
    assert.equal(panel.rows.size, 2);
    await panel.toggleOpen(songs[0]);
    assert.equal(panel.slice.abc, songs[0].abc);
    assert.equal(panel.selectionElement.style.width, "100%");
    await panel.toggleOpen(songs[1]);
    assert.equal(panel.slice, null);
    assert.equal(panel.details.get(panel.open).plan, songs[1].plan);
    assert.equal(panel.rows.get(panel.open).zoom.hidden, false);
    node.onRemoved();
    assert.equal(panel.audio.paused, true);
  } finally {
    delete globalThis.Audio;
    delete globalThis.document;
  }
});

test("saver orders new and saved sockets while keeping links on the same named fields", () => {
  const inputs = ["audio", "abc", "plan", "lyrics", "caption", "instrumental"];
  const outputs = ["files", "audio", "abc", "title", "artist", "plan"];
  const node = {
    type: "bno84.SaveAceMusicFlacAbcPlan", id: 45,
    inputs: inputs.map((name, i) => ({name, link: i})),
    outputs: outputs.map((name, i) => ({name, links: [10+i], slot_index: i})),
  };
  const links = [...inputs.map((_, i) => [i, 6, 0, 45, i, "STRING"]),
    ...outputs.map((_, i) => [10+i, 45, i, 46, 0, "STRING"])];
  const inner = {nodes: [structuredClone(node)], links: links.map(([id, , origin_slot, , target_slot]) =>
    ({id, origin_slot, target_slot}))};
  const graph = {nodes: [node], links, definitions: {subgraphs: [inner]}};
  app.extension.beforeConfigureGraph(graph);
  app.extension.beforeConfigureGraph(graph);
  for (const current of [graph, inner]) {
    const [saver] = current.nodes;
    assert.deepEqual(saver.inputs.map(s => s.name), ["plan", "abc", "audio", "lyrics", "caption", "instrumental"]);
    assert.deepEqual(saver.outputs.map(s => s.name), ["plan", "abc", "audio", "files", "title", "artist"]);
    for (const link of current.links) {
      const id = link.id ?? link[0];
      if (id < 10) assert.equal(saver.inputs[link.target_slot ?? link[4]].name, inputs[id]);
      else assert.equal(saver.outputs[link.origin_slot ?? link[2]].name, outputs[id - 10]);
    }
  }
});

test("standalone plan controls have a separate history stage", () => {
  const values = settings.runSettings({
    1: {class_type: "bno84.AceMusicGeneratePlan", inputs: {
      "seed": 42, "plan_top_k": 23, "loop_depth": 3,
    }},
  });
  assert.deepEqual(values.map(v => [v.stage, v.group, v.name]), [
    ["Plan", "seed", "seed"], ["Plan", "sampling", "plan_top_k"],
    ["Plan", "sampling", "loop_depth"],
  ]);
});

test("Advanced Planner takes selected ABC without the old song's plan", () => {
  const widgets = ["source", "abc", "properties", "start_bar", "end_bar", "bpm"].map(name => ({name, value: 95}));
  const node = {id: 3, comfyClass: "bno84.AceMusicAdvancedPlanner", widgets};
  assert.deepEqual(saved.referenceTargets({_nodes: [node]}), [{node, id: "3"}]);
  saved.useReference(node, "K:Em");
  assert.deepEqual(widgets.map(w => w.value), [true, "K:Em", "reference", 1, 0, 95]);
});

const planner = await load("score_state.js");
const transcribe = await load("reference_transcribe.js");

test("planner drag supports reverse selection and clamps both handles", () => {
  assert.deepEqual(planner.rangeSelection(16, 1, 16, null, 5.8, 2.1), [3, 6]);
  assert.deepEqual(planner.rangeSelection(16, 3, 8, 0, 0, 15), [8, 8]);
  assert.deepEqual(planner.rangeSelection(16, 3, 8, 1, 0, 0), [3, 3]);
});

test("planner distinguishes overrides, selected reference fields and generated values", () => {
  const selected = {fields:{K:"Em", Q:"3/8=60", M:"6/8"}, bpm:90};
  const v = {properties:"reference", source:true, duration_source:"selected bars", caption_mode:"custom", bpm:88, keyscale:"D major", timesignature:3};
  assert.deepEqual(planner.headerRows(v, selected).map(row => row[1]), ["90 BPM", "6/8", "Em"]);
  assert.deepEqual(planner.headerRows({...v, properties:"generated"}, selected).map(row => row[1]), ["model", "model", "model"]);
  const locked = {...v, properties:"locked"};
  assert.deepEqual(planner.headerRows(locked, selected).map(row => row[1]), ["88 BPM", "6/8", "Em"]);
  const enabled = values => ["bpm", "timesignature", "keyscale"].filter(k => planner.applicable(values)[k]);
  assert.deepEqual(enabled(v), []);
  assert.deepEqual(enabled({...v, properties:"generated"}), []);
  assert.deepEqual(enabled(locked), ["bpm"]);
  assert.deepEqual(enabled({...locked, source:false}), ["bpm", "timesignature", "keyscale"]);
  assert.equal(planner.applicable(v).plan_caption, true);
  assert.equal(planner.applicable(v).max_abc_tokens, false);
});

test("dropped audio queues the connected encoder without the Flash graph", () => {
  const prompt = {"1":{class_type:"AudioEncoderLoader",inputs:{audio_encoder_name:"sheet"}},
    "2":{class_type:"CheckpointLoaderSimple",inputs:{}},
    "3":{inputs:{clip:["2",1], audio_encoder:["1",0], transcription_mode:"melody"}}};
  const {output,sinkId} = transcribe.buildTranscriptionPrompt(prompt, "3", "song.wav");
  assert.equal(output["2"], undefined);
  assert.equal(output["3"].inputs.mode, "full");
  assert.equal(output["3"].class_type, "SheetSage2AudioToABC");
  assert.deepEqual(output[sinkId].inputs.source, ["3",0]);
  assert.equal(planner.referenceFileKind({name:"song.ABC"}), "ABC");
  assert.equal(planner.referenceFileKind({name:"song.wav"}), "Transcribe");
});
// A host that runs jobs elsewhere: ComfyUI's history and queue stay empty, only events arrive.
function remoteHost({ history = {}, queue = { queue_running: [], queue_pending: [] } } = {}) {
  const listeners = new Map(), queued = [];
  return {
    queued,
    addEventListener(name, listener) { listeners.set(name, listener); },
    removeEventListener(name) { listeners.delete(name); },
    emit(name, detail) { listeners.get(name)?.({ detail }); },
    async queuePrompt(_, body) { queued.push(body); return { prompt_id: "p1" }; },
    async fetchApi(path) {
      return new Response(JSON.stringify(path.startsWith("/history") ? history : queue), { status: 200 });
    },
  };
}
const tick = (ms) => new Promise((done) => setTimeout(done, ms));

test("transcription waits for its events when the host lists no history or queue", async () => {
  const api = remoteHost();
  const job = transcribe.queueTranscription(api, { output: { a: {} }, sinkId: "sink", workflow: { nodes: [] } }, () => {}, { pollInterval: 5 });
  await tick(40);  // several empty polls
  api.emit("executed", { prompt_id: "p1", node: "sink", output: { text: ["X:1"] } });
  api.emit("execution_success", { prompt_id: "p1" });
  assert.equal(await job.promise, "X:1");
  assert.deepEqual(api.queued[0], { output: { a: {} }, workflow: { nodes: [] } });
});

test("transcription without a result fails once it reports success", async () => {
  const api = remoteHost();
  const job = transcribe.queueTranscription(api, { output: {}, sinkId: "sink" }, () => {}, { pollInterval: 5 });
  await tick(10);
  api.emit("execution_success", { prompt_id: "p1" });
  await assert.rejects(job.promise, /finished without an ABC score/);
});

test("a job ComfyUI listed and then lost still fails", async () => {
  const api = remoteHost({ queue: { queue_running: [[0, "p1"]], queue_pending: [] } });
  const job = transcribe.queueTranscription(api, { output: {}, sinkId: "sink" }, () => {}, { pollInterval: 5 });
  await tick(10);
  api.fetchApi = async (path) => new Response(JSON.stringify(path.startsWith("/history") ? {} : { queue_running: [], queue_pending: [] }));
  await assert.rejects(job.promise, /no longer in the queue/);
});

test("planner restores positional values from before the timeline layout exactly once", () => {
  const node = {
    widgets: ["duration","seed","source","properties","abc"].map(name => ({name})),
    configure(data) { return data.widgets_values; },
  };
  planner.arrangeWidgets(node);
  const old = {widgets_values: [19, 3, "reuse", "reference", "X:1"]};
  const values = node.configure(old);
  assert.deepEqual(values, ["reference", true, "X:1", 19, 3]);
  assert.deepEqual(node.configure({widgets_values: values}), values);
  assert.equal(old.widgets_values[0], 19);
});

test("planner restores old reuse workflows and preserves new stage controls across reloads", () => {
  const node = {
    widgets: ["duration", "seed", "source", "properties", "abc", "opening_generate", "opening_bars", "continue_generate"]
      .map(name => ({name})),
    configure(data) { return data.widgets_values; },
  };
  planner.arrangeWidgets(node);
  const old = ["reference", "reuse", "X:1", 19, 3];
  const defaults = ["reference", false, 8, true, "X:1", false, 19, 3];
  assert.deepEqual(node.configure({widgets_values: old}), defaults);
  assert.deepEqual(node.configure({widgets_values: [19, 3, "reuse", "reference", "X:1"]}), defaults);
  const current = ["reference", true, 6, true, "X:1", true, 19, 3];
  assert.deepEqual(node.configure({widgets_values: [...old, true, 6, true]}), current);
  assert.deepEqual(node.configure({widgets_values: current}), current);
});

test("fresh scores reserve a faded model-decided span and references retain sections", () => {
  assert.deepEqual(planner.scoreStages({source:false}), [
    {label:"Song", bar:0, bars:8, generated:true, unknown:true, fade:true, color:"#80858c"},
  ]);
  const stages = planner.scoreStages({source:true, opening_generate:true, opening_bars:2, continue_generate:true},
    4, null, [{label:"verse", bar:0, bars:4}]);
  assert.deepEqual(stages.map(s => [s.label, s.bar, s.bars]), [["Opening",0,2],["verse",2,4],["Continuation",6,8]]);
});

test("reference stages enable sampling controls and offset the reference timeline", () => {
  const v = {source: true, properties: "reference", opening_generate: true, opening_bars: 8,
             continue_generate: true, abc_loop_depth: 2};
  assert.equal(planner.applicable(v).opening_bars, true);
  assert.equal(planner.applicable(v).abc_loop_depth, true);
  assert.equal(planner.applicable({...v, opening_generate: false}).max_abc_tokens, true);
  assert.equal(planner.applicable({...v, source: false}).continue_generate, false);
  const stages = planner.scoreStages(v, 12);
  assert.deepEqual(stages.map(({label, bar}) => [label, bar]), [["Opening", 0], ["Reference", 8], ["Continuation", 20]]);
  assert.equal(stages.at(-1).unknown, true);
  assert.deepEqual(planner.scoreStages(v, 25, [{stage: "Continuation", start: 20, end: 25}]),
    [{label: "Continuation", bar: 20, bars: 5, color: "#456185"}]);
});

test("both earlier layouts copy shared depth and keep top p, top k and budget distinct", () => {
  const make = stage => ["temperature","top_p","top_k","repetition_penalty","penalty_window"].map(
    key => stage + "_" + key).concat("max_" + stage + "_tokens", stage + "_loop_depth");
  for (const advanced of [true, false]) {
    const names = ["duration", ...make("plan"), ...(advanced ? ["properties", ...make("abc"), "abc"] : [])];
    const node = {widgets:names.map(name => ({name, value:name === "max_plan_tokens" ? 1024 : null})),
      configure(data) {return Object.fromEntries(this.widgets.map((w,i) => [w.name,data.widgets_values[i]]));}};
    planner.arrangeWidgets(node);
    const plan = [5, 0.6, 32, 0.8, 1.1, 12], abc = [3456, 0.7, 42, 0.9, 1.2, 20];
    const layouts = advanced ? [[30,...plan,"reference",...abc,"X:1"], ["reference","X:1",30,...plan,...abc]] : [[30,...plan]];
    for (const widgets_values of layouts) {
      const v = node.configure({widgets_values});
      assert.equal(v.plan_loop_depth, 5);
      assert.equal(v.max_plan_tokens, 1024);
      assert.equal(v.plan_top_p, 0.8);
      assert.equal(v.plan_top_k, 32);
      if (advanced) {
        assert.equal(v.abc_loop_depth, 5);
        assert.equal(v.max_abc_tokens, 3456);
        assert.equal(v.abc_top_p, 0.9);
        assert.equal(v.abc_top_k, 42);
      }
    }
  }
});

test("discard either old transcription selector without shifting the bar range or ABC", () => {
  const node = {
    widgets: ["properties", "source", "start_bar", "end_bar", "abc"].map(name => ({name})),
    configure(data) { return data.widgets_values; },
  };
  planner.arrangeWidgets(node);
  const old = ["reference", "reuse", "melody", 3, 9, "X:1"];
  const values = node.configure({widgets_values: old});
  assert.deepEqual(values, ["reference", true, 3, 9, "X:1"]);
  assert.deepEqual(node.configure({widgets_values: [...values, "full"]}), values);
  assert.deepEqual(node.configure({widgets_values: values}), values);
  const prompt = {1:{inputs:{audio_encoder:["2",0]}}, 2:{inputs:{}}};
  assert.equal(transcribe.buildTranscriptionPrompt(prompt,"1","song.wav").output["1"].inputs.mode, "full");
});

test("socket-only duration and seed do not shift stored sampling controls", () => {
  for (const prefix of [[], ["properties", "duration_source"]]) {
    const node = {widgets:[...prefix, "plan_temperature", "plan_top_p", "plan_top_k", "max_plan_tokens", "plan_loop_depth"].map(name=>({name})),
      configure(data) {return data.widgets_values;}};
    planner.arrangeWidgets(node);
    const head = prefix.length ? ["generated", "input"] : [];
    const settings = [0.7, 0.9, 21, 512, 3];
    assert.deepEqual(node.configure({widgets_values:[...head, 60, 42, "randomize", ...settings]}), [...head, ...settings]);
  }
});

test("planner socket order preserves workflow and subgraph links by name", () => {
  const names = ["duration", "seed", "clip", "audio_encoder", "caption", "lyrics", "abc"];
  const graph = nested => ({
    nodes: [{type:"bno84.AceMusicAdvancedPlanner", inputs:names.map((name,i)=>({name,link:i+1}))}],
    links:names.map((_,i)=>nested ? {id:i+1,target_slot:i} : [i+1, 10, 0, 20, i, "STRING"]),
  });
  const root = graph(false), child = graph(true);
  root.definitions = {subgraphs:[child]};
  planner.orderPlannerLinks(root);
  for (const g of [root, child]) {
    const inputs = g.nodes[0].inputs;
    assert.deepEqual(inputs.map(i=>i.name), ["clip","lyrics","caption","duration","seed","audio_encoder","abc"]);
    g.links.forEach((link,i)=>assert.equal(inputs[link.target_slot ?? link[4]].name, names[i]));
  }
});

test("older planners retain plan duration links and keep Report connected", () => {
  const node = () => ({id: 2, type: "bno84.AceMusicAdvancedPlanner",
    inputs: [{name:"duration",link:1}], outputs: [{}, {}, {type:"FLOAT",links:[2]}, {links:[3]}]});
  const child = {nodes: [node()], inputNode: {id:-10}, inputs:[{linkIds:[1]}],
    links:[{id:1,origin_id:-10,origin_slot:0}, {id:2,origin_id:2,origin_slot:2}, {id:3,origin_id:2,origin_slot:3}]};
  const graph = {nodes:[{id:1,outputs:[{links:[1]}]}, node()], definitions:{subgraphs:[child]},
    links:[[1,1,0,2,0,"FLOAT"], [2,2,2,3,0,"FLOAT"], [3,2,3,4,0,"STRING"]]};
  planner.orderPlannerLinks(graph);
  planner.orderPlannerLinks(graph);
  assert.deepEqual(graph.nodes[0].outputs[0].links, [1]);
  assert.deepEqual(graph.links[1], [2,2,3,3,0,"FLOAT"]);
  assert.equal(graph.links[2][2], 2);
  assert.deepEqual(child.inputs[0].linkIds, [1]);
  assert.equal(child.links[1].origin_slot, 3);
  assert.equal(child.links[2].origin_slot, 2);
});

test("old duration selector does not shift plan sampling settings", () => {
  const node = {widgets:["duration_mode","properties","plan_temperature","plan_top_p"].map(name=>({name})),
    configure(data) {return data.widgets_values;}};
  planner.arrangeWidgets(node);
  const values = ["generated", "selected bars", 0.7, 0.9];
  assert.deepEqual(node.configure({widgets_values:values}), ["target", "generated", 0.7, 0.9]);
});

test("soft maximum needs sampling even when other fields are fixed", () => {
  const values = {properties:"locked", language:"en", caption_mode:"custom", plan_temperature:1};
  assert.equal(planner.applicable({...values, duration_mode:"soft maximum"}).plan_temperature, true);
  assert.equal(planner.applicable({...values, duration_mode:"target"}).plan_temperature, false);
  const items = settings.runSettings({1:{class_type:"bno84.AceMusicAdvancedPlanner",
    inputs:{duration_mode:"target",duration:45}}});
  assert.deepEqual(items.map(item => item.group), ["duration", "duration"]);
});

test("saved song templates update promoted duration labels and keep custom titles", () => {
  const old = "Maximum duration (seconds)";
  const port = {id:"04fe7a30-dbbc-5d0c-ae1e-920b196374b0", name:"value", label:old, linkIds:[51]};
  const inner = {id:33, title:old};
  const graph = {id:"song", inputs:[port], nodes:[inner], links:[{id:51,target_id:33}]};
  const input = {name:"value", label:old};
  const root = {nodes:[{type:"song", inputs:[input]}], definitions:{subgraphs:[graph]}};
  planner.orderPlannerLinks(root);
  for (const value of [port.label, input.label, inner.title]) assert.equal(value, "Duration (seconds)");
  inner.title = "My duration";
  planner.orderPlannerLinks(root);
  assert.equal(inner.title, "My duration");
});

test("bpm follows score properties and loads both saved panel orders", () => {
  const names = ["duration_mode", "plan_temperature", "plan_loop_depth", "properties",
    "bpm", "keyscale", "timesignature", "language", "abc_temperature"];
  const node = {widgets:names.map(name => ({name})), configure(data) {return data.widgets_values;}};
  planner.arrangeWidgets(node);
  assert.deepEqual(node.widgets.slice(0, 5).map(w => w.name),
    ["duration_mode", "properties", "bpm", "timesignature", "keyscale"]);
  const old = ["target", "locked", 3, "D major", "Auto", 0.9, 2, 125, 0.7];
  const current = ["target", "locked", 125, 3, "D major", "Auto", 0.9, 2, 0.7];
  for (const values of [old, current]) assert.deepEqual(node.configure({widgets_values:values}), current);
});

test("planner replaces only zero tempo and meter placeholders", () => {
  const node = {widgets:["bpm", "timesignature"].map(name => ({name})), configure(data) {return data;}};
  planner.arrangeWidgets(node);
  const old = node.configure({widgets_values:[0, 3], widgets_values_named:{bpm:95, timesignature:0}});
  assert.deepEqual(old.widgets_values, [120, 3]);
  assert.deepEqual(old.widgets_values_named, {bpm:95, timesignature:4});
});
