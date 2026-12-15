export function referenceFileKind(file) {
  if (/\.abc$/i.test(file?.name ?? "")) return "ABC";
  if ((file?.type?.startsWith("audio/") || file?.type?.startsWith("video/")) || /\.(wav|mp3|flac|ogg|opus|m4a|aac|aiff?|weba|mp4|webm|mov|mkv)$/i.test(file?.name ?? "")) return "Transcribe";
  return null;
}
export function rangeSelection(total, start, end, side, from, to) {
  const clamp = n => Math.max(0, Math.min(total - 1, Math.floor(n)));
  if (side === 0) return [Math.min(Math.max(1, Math.round(to) + 1), end), end];
  if (side === 1) return [start, Math.max(start, Math.min(total, Math.round(to)))];
  return [Math.min(clamp(from), clamp(to)) + 1, Math.max(clamp(from), clamp(to)) + 1];
}

export function readValues(node) {
  return Object.fromEntries(node.widgets.filter(w => w.serialize !== false).map(w => [w.name, w.value]));
}

export function setValues(node, values) {
  const changed = node.widgets.filter(w => Object.hasOwn(values, w.name));
  for (const w of changed) w.value = values[w.name];
  for (const w of changed) w.callback?.(w.value);
  node.graph?.setDirtyCanvas?.(true, true);
}

function propertyControls(v) {
  const locked = v.properties === "locked";
  const manual = locked && !v.source;
  return {bpm: locked, keyscale: manual, timesignature: manual};
}

const STAGE_DEFAULTS = {opening_generate: false, opening_bars: 8, continue_generate: false};
const STAGE_COLORS = {Opening: "#7165ac", Reference: "#287d66", Continuation: "#456185"};

export function scoreStages(v, referenceBars, spans, sections = []) {
  if (spans) return spans.map(({stage, start, end}) => ({
    label: stage, bar: start, bars: end - start, color: STAGE_COLORS[stage],
  }));
  // YuE2 reserves eight ruler divisions for a model-decided length.
  const unknown = (label, bar) => ({label, bar, bars: 8, generated: true, unknown: true,
    fade: true, color: "#80858c"});
  if (!v.source) return [unknown("Song", 0)];
  if (!referenceBars || !(v.opening_generate || v.continue_generate)) return [];
  const opening = v.opening_generate ? v.opening_bars : 0;
  const reference = sections.length ? sections : [{label: "Reference", bar: 0, bars: referenceBars}];
  return [
    ...(opening ? [{label: "Opening", bar: 0, bars: opening, generated: true, fade: true}] : []),
    ...reference.map(section => ({...section, bar: opening + section.bar})),
    ...(v.continue_generate ? [unknown("Continuation", opening + referenceBars)] : []),
  ];
}

export function applicable(v, selected) {
  const ref = selected?.fields;
  const known = v.properties === "locked" || (v.properties === "reference" && ref?.Q && ref.K && ref.M);
  const fixed = v.duration_mode !== "soft maximum" && known && v.language && !["auto", "Auto"].includes(v.language) && v.caption_mode !== "generate";
  const reuse = v.source;
  const sampleABC = !reuse || v.opening_generate || v.continue_generate;
  const active = {
    ...propertyControls(v),
    plan_caption: v.caption_mode === "custom",
    start_bar: reuse, end_bar: reuse,
    max_plan_tokens: !fixed,
    opening_generate: reuse, opening_bars: reuse && !!v.opening_generate, continue_generate: reuse,
    max_abc_tokens: !!sampleABC,
  };
  for (const name of Object.keys(v)) {
    if (name.startsWith("abc_")) active[name] = !!sampleABC;
    if (/^plan_(temperature|top_k|top_p|repetition_penalty|penalty_window|loop_depth)$/.test(name)) active[name] = !fixed;
  }
  return active;
}

export function headerRows(v, selected, executed) {
  const fields = selected?.fields ?? {};
  const controls = propertyControls(v);
  const reference = v.properties === "reference" || (v.properties === "locked" && v.source) || executed;
  const fallback = v.properties === "locked" ? "required" : "model";
  const meter = fields.M;
  const beats = meter === "C" ? 4 : meter === "C|" ? 2 : Number(meter?.split("/")[0]);
  const tempo = controls.bpm ? v.bpm : reference && fields.Q && selected.bpm;
  const key = (controls.keyscale && v.keyscale?.trim()) || (reference && fields.K);
  const count = (controls.timesignature && v.timesignature) || (reference && beats);
  return [
    ["Tempo", tempo ? tempo + " BPM" : fallback, controls.bpm],
    ["Meter", count ? (reference && count === beats ? meter : count + " beats") : fallback, controls.timesignature],
    ["Key", key || fallback, controls.keyscale],
  ];
}

// Older workflows saved positional widget values starting with duration.
// Record the original order before arranging the panel, including seed controls.
export function arrangeWidgets(node) {
  const original = node.widgets.map(w => w.name);
  const groups = [
    "duration_mode", "properties", "bpm", "timesignature", "keyscale", "language",
    "caption_mode", "plan_caption",
    "opening_generate", "opening_bars",
    "source", "start_bar", "end_bar", "abc", "continue_generate",
    "duration", "seed", "control_after_generate",
  ];
  const rank = name => groups.includes(name) ? groups.indexOf(name) : groups.length;
  node.widgets.sort((a, b) => rank(a.name) - rank(b.name));
  // The earlier schema put one shared depth before plan sampling, top k
  // before top p, and the ABC budget before the ABC sampler.
  const legacy = names => names.flatMap(name => {
    if (name === "plan_temperature") return ["loop_depth", name];
    if (name === "abc_temperature") return ["max_abc_tokens", name];
    if (name.endsWith("_top_p")) return [name.replace(/_p$/, "_k"), name];
    if (name.endsWith("_top_k") || name.endsWith("_loop_depth") || name.startsWith("max_")) return [];
    return [name];
  });
  const ordered = node.widgets.map(w => w.name);
  const configure = node.configure;
  node.configure = function (data, ...args) {
    let values = data?.widgets_values;
    if (Array.isArray(values)) {
      const positional = typeof values[0] === "number";
      // Remove the former duration, seed and seed action before mapping
      // either previous sampling layout. Their links live on the input slots.
      const offset = positional ? 0 : values.findIndex((v, i) =>
        ["input", "selected bars", "audio"].includes(v) && typeof values[i + 1] === "number" &&
        typeof values[i + 2] === "number" && typeof values[i + 3] === "string") + 1;
      if (!original.includes("seed") && (positional || offset > 0) &&
          ["fixed", "increment", "decrement", "randomize"].includes(values[offset + 2])) {
        values = values.slice();
        values.splice(offset, 3);
        data = {...data, widgets_values: values};
      }
      // Duration source used to sit immediately before the sampling controls.
      if (original.includes("properties") && !original.includes("duration_source")) {
        const at = values.findLastIndex((v, i) => ["input", "selected bars", "audio"].includes(v)
          && typeof values[i + 1] === "number" && typeof values[i + 2] === "number");
        if (at >= 0) {
          values = values.slice();
          values.splice(at, 1);
          data = {...data, widgets_values: values};
        }
      }
      if (ordered.includes("duration_mode") && !["soft maximum", "target"].includes(values[0])) {
        // Old workflows always targeted the input duration.
        values = ["target", ...values];
        data = {...data, widgets_values: values};
      }
      // A previous panel serialized bpm between the plan and ABC controls.
      // Its keyscale string occupies the position now used for beats per bar.
      const bpm = ordered.indexOf("bpm");
      const abc = ordered.indexOf("abc_temperature");
      if (!positional && bpm >= 0 && abc > bpm && values.length === ordered.length &&
          typeof values[ordered.indexOf("timesignature")] === "string" &&
          typeof values[abc - 1] === "number") {
        values = values.slice();
        values.splice(bpm, 0, values.splice(abc - 1, 1)[0]);
        data = {...data, widgets_values: values};
      }
      const current = positional ? original : ordered;
      const withoutStages = current.filter(name => !Object.hasOwn(STAGE_DEFAULTS, name));
      let layout = values.length === current.length ? current : withoutStages;
      // The first stage-enabled panel appended all three values after sampling.
      if (!positional && layout === current && current.includes("opening_generate") &&
          typeof values[current.indexOf("opening_generate")] === "string" && typeof values.at(-1) === "boolean") {
        layout = [...withoutStages, ...Object.keys(STAGE_DEFAULTS)];
      }
      const old = legacy(layout);
      // Mode used to follow either Score source or the ABC editor.
      const saved = values.length === old.length + 1 ? old : layout;
      if (values.length === saved.length + 1 && saved.includes("source")) {
        const mode = ["source", "abc"].map(name => saved.indexOf(name) + 1)
          .find(i => i > 0 && ["full", "melody"].includes(values[i]));
        if (mode !== undefined) {
          values = values.slice();
          values.splice(mode, 1);
          data = {...data, widgets_values: values};
        }
      }
      if (values.length === old.length && old.includes("loop_depth")) {
        const saved = Object.fromEntries(old.map((name, i) => [name, values[i]]));
        const migrated = ordered.map(name => name.endsWith("_loop_depth")
          ? saved.loop_depth : saved[name] ?? STAGE_DEFAULTS[name] ?? node.widgets.find(w => w.name === name)?.value);
        data = {...data, widgets_values: migrated};
      } else if (values.length === layout.length && (positional || layout !== current)) {
        const saved = Object.fromEntries(layout.map((name, i) => [name, values[i]]));
        data = {...data, widgets_values: ordered.map(name => Object.hasOwn(saved, name) ? saved[name] : STAGE_DEFAULTS[name])};
      }
    }
    // Replace the former zero placeholders before numeric widgets clamp them.
    for (const [name, fallback] of [["bpm", 120], ["timesignature", 4]]) {
      const slot = ordered.indexOf(name);
      if (slot < 0) continue;
      if (data.widgets_values?.[slot] === 0) {
        data = {...data, widgets_values: data.widgets_values.with(slot, fallback)};
      }
      if (data.widgets_values_named?.[name] === 0) {
        data = {...data, widgets_values_named: {...data.widgets_values_named, [name]: fallback}};
      }
    }
    // Migrate both forms before ComfyUI coerces a nonempty string to true.
    const index = ordered.indexOf("source");
    if (index >= 0) {
      const toggle = value => value === "reuse" || value === "transcribe";
      if (typeof data.widgets_values?.[index] === "string") {
        data = {...data, widgets_values: data.widgets_values.with(index, toggle(data.widgets_values[index]))};
      }
      if (typeof data.widgets_values_named?.source === "string") {
        data = {...data, widgets_values_named: {...data.widgets_values_named, source: toggle(data.widgets_values_named.source)}};
      }
    }
    return configure.call(this, data, ...args);
  };
}

const SOCKETS = ["clip", "lyrics", "caption", "duration", "seed", "audio_encoder"];

export function orderPlannerInputs(node, linkFor) {
  const rank = input => {
    const index = SOCKETS.indexOf(input.name);
    return index < 0 ? SOCKETS.length : index;
  };
  node.inputs?.sort((a, b) => rank(a) - rank(b));
  node.inputs?.forEach((input, index) => {
    if (input.slot_index != null) input.slot_index = index;
    const link = input.link != null && linkFor?.(input.link);
    if (link) link[Array.isArray(link) ? 4 : "target_slot"] = index;
  });
}

// Keep Report at slot 2 and preserve duration links from the four-output planner.
function migrateDuration(node, links) {
  if (!node.outputs || node.outputs.length < 3) return;
  if (node.outputs[2].type === "FLOAT") {
    node.outputs.push(node.outputs.splice(2, 1)[0]);
  }
  if (node.outputs.length === 3) node.outputs.push({type: "FLOAT", links: []});
  Object.assign(node.outputs[3], {name: "plan_duration", localized_name: "plan_duration"});
  for (const index of [2, 3]) {
    const output = node.outputs[index];
    if (output.slot_index != null) output.slot_index = index;
    for (const id of output.links ?? []) {
      const link = links.get(id);
      if (link) link[Array.isArray(link) ? 2 : "origin_slot"] = index;
    }
  }
}

// Existing copies of the song template store the promoted label on the
// instance, the subgraph port and the Float node inside the subgraph.
function updateDurationLabels(workflow) {
  const graphs = workflow.definitions?.subgraphs ?? [];
  const old = "Maximum duration (seconds)";
  const label = "Duration (seconds)";
  for (const graph of graphs) {
    const port = graph.inputs?.find(input => input.id === "04fe7a30-dbbc-5d0c-ae1e-920b196374b0");
    if (!port) continue;
    const oldIntro = "Edit **Lyrics + caption** and choose a maximum duration.";
    const intro = "Edit **Lyrics + caption** and set **Duration (seconds)**.";
    for (const note of workflow.nodes ?? []) {
      if (note.widgets_values?.[0]?.startsWith?.("## Make a song")) {
        note.widgets_values[0] = note.widgets_values[0].replace(oldIntro, intro);
        if (typeof note.widgets_values_named?.text === "string")
          note.widgets_values_named.text = note.widgets_values_named.text.replace(oldIntro, intro);
      }
    }
    if (port.label === old) port.label = label;
    for (const link of graph.links ?? []) {
      if (!port.linkIds?.includes(link.id)) continue;
      const target = graph.nodes.find(n => n.id === link.target_id);
      if (target?.title === old) target.title = label;
    }
    for (const parent of [workflow, ...graphs]) {
      for (const node of parent.nodes ?? []) {
        if (node.type !== graph.id) continue;
        const input = node.inputs?.find(i => i.name === port.name);
        if (input?.label === old) input.label = label;
      }
    }
  }
}

const PLANNER_LABELS = {"source": "use_reference", "properties": "score_properties", "abc": "reference_abc", "timesignature": "beats_per_bar", "opening_generate": "generate_opening", "continue_generate": "generate_continuation"};
const KIT_OUTPUTS = new Map([
  ["bno84.AceMusicAdvancedPlanner", ["abc", "plan", "report", "plan_duration"]],
  ["bno84.AceMusicGeneratePlan", ["plan"]],
  ["bno84.LoadSheetSage2Optional", ["audio_encoder"]],
  ["bno84.SaveAceMusicFlacAbcPlan", []],
]);

// Workflow links address slots by index, including inside subgraphs.
export function orderPlannerLinks(workflow) {
  updateDurationLabels(workflow);
  for (const graph of [workflow, ...(workflow.definitions?.subgraphs ?? [])]) {
    const planners = graph.nodes?.filter(n => n.type === "bno84.AceMusicAdvancedPlanner");
    const links = new Map((graph.links ?? []).map(link => [link.id ?? link[0], link]));
    for (const node of planners ?? []) {
      migrateDuration(node, links);
      orderPlannerInputs(node, id => links.get(id));
    }
    for (const node of graph.nodes ?? []) {
      const names = KIT_OUTPUTS.get(node.type);
      if (!names) continue;
      node.outputs?.forEach((output, i) => {
        if (names[i]) output.name = output.localized_name = names[i];
      });
      for (const input of node.inputs ?? []) {
        const aliases = node.type === "bno84.AceMusicAdvancedPlanner" ? PLANNER_LABELS : {};
        input.localized_name = aliases[input.name] ?? input.name;
      }
    }
  }
}
