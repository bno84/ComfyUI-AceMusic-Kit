// Use compiled IDs so a primitive in a subgraph is still addressable.
// Only follow known pass-throughs. A computed input belongs to its upstream node.
const STAGES = new Map([
  ["bno84.AceMusicPlanOnly", "Plan"], ["bno84.AceMusicPlanScore", "Planning"],
  ["bno84.AceMusicAdvancedPlan", "Plan"],
  ["AceMusicFlashGenerateABC", "Planning"], ["bno84.AceMusicAdvancedScore", "Planning"],
  ["TextEncodeAceMusicFlash", "Encoding"], ["SampleAceMusicFlash", "Sampling"],
  ["KSampler", "Sampling"], ["KSamplerAdvanced", "Sampling"],
]);
const PRIMITIVES = new Set(["PrimitiveNode", "PrimitiveInt", "PrimitiveFloat", "PrimitiveString",
  "PrimitiveStringMultiline", "PrimitiveBoolean"]);
const SAMPLING = /^(?:(?:plan_mode\.)?(?:abc|music|plan)_(?:temperature|top_p|top_k|repetition_penalty|penalty_window)|loop_depth|max_abc_tokens|steps|cfg|sampler_name|sampler|scheduler|denoise|start_at_step|end_at_step)$/;

function source(prompt, id, name) {
  for (let depth = 0; depth < 32; depth++) {
    const value = prompt[id]?.inputs?.[name];
    if (["number", "string", "boolean"].includes(typeof value)) return {id, name, value};
    if (!Array.isArray(value)) return null;
    id = String(value[0]);
    const type = prompt[id]?.class_type;
    if (PRIMITIVES.has(type)) name = "value";
    else if (type === "SeedNode") name = "seed";
    else if (type === "bno84.AceMusicPrompt") name = ["caption", "lyrics"][value[1]];
    else return null;
  }
  return null;
}

function aceConditioning(prompt, link, seen = new Set()) {
  if (!Array.isArray(link) || seen.has(link[0])) return false;
  seen.add(link[0]);
  const node = prompt[link[0]];
  return node?.class_type === "TextEncodeAceMusicFlash" ||
    Object.values(node?.inputs ?? {}).some(input => aceConditioning(prompt, input, seen));
}

export function runSettings(prompt, detail = {}) {
  const settings = [];
  for (const [id, node] of Object.entries(prompt ?? {})) {
    const type = node.class_type;
    if (type === "bno84.AceMusicAdvancedPlan" && node.inputs?.plan_mode === "use supplied plan") continue;
    const stage = STAGES.get(type);
    if (!stage || (type.startsWith("KSampler") && !aceConditioning(prompt, node.inputs?.positive))) continue;
    for (const name of Object.keys(node.inputs ?? {})) {
      const field = type === "bno84.AceMusicAdvancedPlan" ? name.replace(/^plan_mode\./, "")
        : name === "noise_seed" ? "seed" : name;
      const group = ["lyrics", "caption", "duration", "seed"].includes(field) ? field
        : SAMPLING.test(field) ? "sampling" : null;
      if (!group) continue;
      const input = source(prompt, id, name);
      if (input) settings.push({stage, owner: id, group, field, ...input});
    }
  }
  // YuE2 songs can supply text without contributing ACE sampler settings.
  for (const group of ["caption", "lyrics"]) {
    if (detail[group] && !settings.some(item => item.group === group)) {
      settings.push({group, field: group, value: detail[group], stage: "Song"});
    }
  }
  return settings;
}

function previous(past, target) {
  const fields = past.filter(item => item.field === target.field);
  const stage = fields.filter(item => item.stage === target.stage);
  const exact = stage.find(item => item.owner === target.owner);
  if (exact) return exact;
  const candidates = stage.length ? stage : target.group === "sampling" ? [] : fields;
  return candidates.length && candidates.every(item => item.value === candidates[0].value) ? candidates[0] : null;
}

export function compareSettings(past, current) {
  const result = {};
  for (const target of current) {
    const saved = previous(past, target);
    if (!saved) continue;
    if (saved.value !== target.value) result[target.group] = "differs";
    else result[target.group] ??= "same";
  }
  return result;
}

export function findNode(root, id) {
  let graph = root, node = null;
  for (const part of String(id).split(":")) {
    node = (graph?._nodes ?? []).find((candidate) => String(candidate.id) === part);
    if (!node) return null;
    graph = node.subgraph;
  }
  return node;
}
const SUBGRAPH_INPUT = -10;

function linkOf(graph, id) {
  return graph?.getLink?.(id) ?? graph?.links?.[id] ?? graph?._links?.get?.(id) ?? null;
}

function destination(root, id, name) {
  const path = String(id).split(":");
  let node = findNode(root, path.join(":"));
  for (let depth = 0; node && depth < 32; depth++) {
    const input = node.inputs?.find((candidate) => candidate.name === name);
    const link = input?.link != null ? linkOf(node.graph, input.link) : null;
    if (!link) {
      if (input?.link != null) return null;
      const widget = node.widgets?.find(w => w.name === name);
      return widget ? {node, widget} : null;
    }
    if (Number(link.origin_id) === SUBGRAPH_INPUT && path.length > 1) {
      const slot = node.graph.inputs?.[link.origin_slot];
      path.pop();
      node = findNode(root, path.join(":"));
      name = slot?.name;
      continue;
    }
    const origin = node.graph?.getNodeById?.(link.origin_id)
      ?? node.graph?._nodes?.find((candidate) => String(candidate.id) === String(link.origin_id));
    const type = origin?.comfyClass ?? origin?.type;
    if (!origin || !(PRIMITIVES.has(type) || type === "Reroute")) return null;
    path[path.length - 1] = String(origin.id);
    node = origin;
    name = type === "Reroute" ? origin.inputs?.[0]?.name : "value";
  }
  return null;
}

// The control_after_generate combo belongs to its value widget.
function fixControl(node, name) {
  const value = node.widgets?.find((widget) => widget.name === name);
  const control = value?.linkedWidgets?.find((widget) => widget.options?.values?.includes?.("fixed"))
    ?? node.widgets?.find((widget) => widget.name === "control_after_generate");
  if (!control) return;
  control.value = "fixed";
  control.callback?.("fixed");
}

export function restoreSettings(root, past, current, groups) {
  const changes = new Map();
  const skipped = new Set();
  for (const target of current) {
    if (!groups.includes(target.group)) continue;
    const saved = previous(past, target);
    const dest = destination(root, target.id, target.name);
    const key = target.stage + " " + target.field;
    if (!saved || !dest || typeof saved.value !== typeof target.value ||
        (target.group === "seed" && !Number.isSafeInteger(saved.value))) {
      skipped.add(key);
      continue;
    }
    const {widget} = dest;
    const options = widget.options?.values;
    if (Array.isArray(options) && !options.includes(saved.value)) {
      skipped.add(key);
      continue;
    }
    const existing = changes.get(widget);
    if (existing && existing.value !== saved.value) {
      throw new Error("Different saved values share one control for " + target.field + ". Separate the inputs first.");
    }
    changes.set(widget, {...dest, value: saved.value, seed: target.group === "seed"});
  }
  if (!changes.size) throw new Error("No matching editable controls. Check the graph and its input links.");
  root.beforeChange?.();
  try {
    for (const {node, widget, value, seed} of changes.values()) {
      widget.value = value;
      widget.callback?.(value);
      if (seed) fixControl(node, widget.name);
    }
  } finally {
    root.afterChange?.();
    root.setDirtyCanvas?.(true, true);
  }
  return {count: changes.size, skipped: [...skipped]};
}
