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
  const fixed = known && v.language && !["auto", "Auto"].includes(v.language) && v.caption_mode !== "generate";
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
    "properties", "bpm", "timesignature", "keyscale", "language",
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

// Older planners passed duration through to Generate Music. Share its source
// directly and move the report links together with the report socket.
function migrateDuration(graph, node, links) {
  if (node.outputs?.[2]?.type !== "FLOAT" || node.outputs.length !== 4) return;
  const incoming = links.get(node.inputs.find(input => input.name === "duration")?.link);
  const origin = incoming?.origin_id ?? incoming?.[1];
  const slot = incoming?.origin_slot ?? incoming?.[2];
  const port = graph.inputNode?.id === origin && incoming
    ? graph.inputs?.[slot] : graph.nodes.find(n => n.id === origin)?.outputs?.[slot];
  const [duration] = node.outputs.splice(2, 1);
  for (const id of duration.links ?? []) {
    const link = links.get(id);
    if (!link) continue;
    if (port) {
      if (Array.isArray(link)) { link[1] = origin; link[2] = slot; }
      else { link.origin_id = origin; link.origin_slot = slot; }
      const key = graph.inputNode?.id === origin ? "linkIds" : "links";
      (port[key] ??= []).push(id);
    } else {
      // A graph saved without a duration source cannot supply the old output.
      graph.links = graph.links.filter(item => item !== link);
      const target = graph.nodes.find(n => n.id === (link.target_id ?? link[3]));
      const input = target?.inputs?.[link.target_slot ?? link[4]];
      if (input) input.link = null;
      for (const output of graph.outputs ?? []) {
        if (output.linkIds) output.linkIds = output.linkIds.filter(value => value !== id);
      }
    }
  }
  const report = node.outputs[2];
  if (report.slot_index != null) report.slot_index = 2;
  for (const id of report.links ?? []) {
    const link = links.get(id);
    if (link) link[Array.isArray(link) ? 2 : "origin_slot"] = 2;
  }
}

// Workflow links address slots by index, including inside subgraphs.
export function orderPlannerLinks(workflow) {
  for (const graph of [workflow, ...(workflow.definitions?.subgraphs ?? [])]) {
    const planners = graph.nodes?.filter(n => n.type === "bno84.AceMusicAdvancedPlanner");
    if (!planners?.length) continue;
    const links = new Map((graph.links ?? []).map(link => [link.id ?? link[0], link]));
    for (const node of planners) {
      migrateDuration(graph, node, links);
      orderPlannerInputs(node, id => links.get(id));
    }
  }
}
