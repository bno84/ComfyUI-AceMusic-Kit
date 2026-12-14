// Like YuE2-Kit, keep the last executed values in the workflow so reopening
// the saved FLAC also restores the panel. ACE Music Flash adds the YAML plan.
import { app } from "../../scripts/app.js";

const NODE = "bno84.SaveAceMusicBundle";
const SAVED_ABC = "acemusic_abc";
const PLAN = "acemusic_plan";
const LABEL = "acemusic_label";
const COMBO = "bno84.AceMusicPlanScore";
const SCORE = "bno84.AceMusicAdvancedScore";
const rootGraph = () => app.rootGraph ?? app.graph;

export function nodesOfClass(root, type) {
  const found = [];
  (function visit(graph, seen) {
    if (!graph || seen.has(graph)) return;
    seen.add(graph);
    for (const node of graph._nodes ?? []) {
      if (node.comfyClass === type || node.type === type) found.push(node);
      if (node.subgraph) visit(node.subgraph, seen);
    }
  })(root, new Set());
  return found;
}

// Paths are option values: local IDs alone collide across subgraphs.
export function referenceTargets(root) {
  const found = [];
  function visit(graph, path, ancestors) {
    if (!graph || ancestors.has(graph)) return;
    const seen = new Set(ancestors).add(graph);
    for (const node of graph._nodes ?? []) {
      const id = [...path, String(node.id)].join(":");
      if ([SCORE, COMBO].includes(node.comfyClass ?? node.type)) found.push({ id, node });
      if (node.subgraph) visit(node.subgraph, [...path, String(node.id)], seen);
    }
  }
  visit(root, [], new Set());
  return found;
}


export function scoreViews(graph) {
  return [
    ...nodesOfClass(graph, "bno84.ABCPreview").filter(node => node.abcPreview),
    ...nodesOfClass(graph, "bno84.ABCTimeline").filter(node => node.setAbcTimeline),
  ];
}

export async function showScore(views, abc) {
  const results = await Promise.allSettled(views.map(async node => {
    if (node.abcPreview) node.abcPreview.setAbc(abc);
    if (node.setAbcTimeline) await node.setAbcTimeline(abc);
  }));
  const failed = results.find(result => result.status === "rejected");
  if (failed) throw failed.reason;
}

export function useReference(node, abc, plan) {
  const values = (node.comfyClass ?? node.type) === COMBO
    ? {source: "reuse", abc, properties: "reference", start_bar: 1, end_bar: 0}
    : {source: "reuse", abc, plan, start_bar: 1, end_bar: 0};
  const widgets = Object.keys(values).map(name => {
    if (node.inputs?.some(input => input.name === name && input.link != null)) {
      throw new Error(`Disconnect the linked ${name} input before loading a reference.`);
    }
    const widget = node.widgets?.find(w => w.name === name);
    if (!widget) throw new Error(`Missing score widget: ${name}`);
    return widget;
  });
  const graph = rootGraph();
  graph?.beforeChange?.();
  try {
    for (const widget of widgets) {
      widget.value = values[widget.name];
      widget.callback?.(widget.value);
    }
  } finally {
    graph?.afterChange?.();
    node.graph?.setDirtyCanvas?.(true, true);
  }
}

function styles() {
  if (document.getElementById("acemusic-saved-style")) return;
  const style = document.createElement("style");
  style.id = "acemusic-saved-style";
  style.textContent = `
.acemusic-saved {box-sizing:border-box;display:flex;flex-direction:column;gap:6px;width:100%;height:100%;min-height:0;color:var(--input-text,#ddd);font:12px/1.45 sans-serif;padding:4px;}
.acemusic-saved [hidden] {display:none!important;}
.acemusic-saved button {font:inherit;color:inherit;background:var(--comfy-input-bg,#252525);border:1px solid var(--border-color,#555);border-radius:4px;padding:4px 8px;cursor:pointer;white-space:nowrap;}
.acemusic-saved button:disabled {opacity:.45;cursor:default;}
.acemusic-saved button.primary {background:var(--p-button-primary-background,#405c83);border-color:transparent;color:var(--p-button-primary-color,#fff);}
.acemusic-saved > :not(textarea) {flex:none;}
.acemusic-saved .s-summary {overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.acemusic-saved .s-summary b {font-weight:600;}
.acemusic-saved .muted {opacity:.65;}
.acemusic-saved .s-actions {display:flex;gap:6px;flex-wrap:wrap;}
.acemusic-saved button.s-disclosure {display:flex;align-items:center;gap:4px;width:100%;padding:2px 0;border:none;border-top:1px solid var(--border-color,#444);border-radius:0;background:none;text-align:left;}
.acemusic-saved .s-disclosure svg {width:12px;height:12px;flex:none;transition:transform .15s;}
.acemusic-saved .s-disclosure[aria-expanded=true] svg {transform:rotate(90deg);}
.acemusic-saved textarea {flex:1;min-height:0;resize:none;box-sizing:border-box;width:100%;font:11px/1.4 ui-monospace,Menlo,Consolas,monospace;color:inherit;background:var(--comfy-input-bg,#252525);border:1px solid var(--border-color,#555);border-radius:4px;padding:4px;}
.acemusic-saved .s-status {overflow-wrap:anywhere;}
.acemusic-saved .s-status:empty {display:none;}
.acemusic-saved .s-status[data-error=true] {color:#ff9d9d;}
`;
  document.head.append(style);
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function button(text, onClick, className = "") {
  const node = element("button", className, text);
  node.type = "button";
  node.onclick = (event) => { event.stopPropagation(); onClick(event); };
  return node;
}

function chevron() {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", "M9 6 15 12 9 18");
  for (const [name, value] of Object.entries({fill: "none", stroke: "currentColor", "stroke-width": "2.5", "stroke-linecap": "round", "stroke-linejoin": "round"})) {
    path.setAttribute(name, value);
  }
  svg.append(path);
  return svg;
}

export class SavedScorePanel {
  constructor(node) {
    this.node = node;
    this.expanded = null;
    styles();
    this.root = element("div", "acemusic-saved");
    this.root.dataset.captureWheel = "true";
    this.summary = element("div", "s-summary");
    this.preview = button("Show in ABC Preview", () => this.show());
    this.preview.title = "Show the saved score in ABC Preview and ABC Timeline.";
    this.use = button("Use as reference", (event) => this.useAsReference(event), "primary");
    this.use.title = "Send the saved ABC to Plan + Score or restore ABC and plan in Advanced Score.";
    this.toggle = button("", () => this.setExpanded(SAVED_ABC), "s-disclosure");
    this.toggle.append(chevron(), "Embedded ABC");
    this.toggle.title = "Show the raw ABC text, read-only.";
    this.planToggle = button("", () => this.setExpanded(PLAN), "s-disclosure");
    this.planToggle.append(chevron(), "Embedded YAML plan");
    const actions = element("div", "s-actions");
    actions.append(this.preview, this.use);
    this.text = element("textarea");
    this.text.readOnly = true;
    this.text.spellcheck = false;
    this.text.setAttribute("aria-label", "Saved ABC score");
    this.status = element("div", "s-status");
    this.root.append(actions, this.summary, this.toggle, this.planToggle, this.text, this.status);
    for (const event of ["pointerdown", "mousedown", "keydown", "wheel"]) this.root.addEventListener(event, (e) => e.stopPropagation());
    this.widget = node.addDOMWidget("saved_score", "saved_score", this.root, {
      serialize: false, hideInPanel: true, hideOnZoom: false,
      getMinHeight: () => this.expanded ? 330 : 140,
    });
    this.widget.serialize = false;
    this.widget.options.serialize = false;
    this.render();
  }

  get abc() {
    const abc = this.node.properties?.[SAVED_ABC];
    return typeof abc === "string" ? abc : "";
  }

  set(abc, plan, label) {
    this.node.properties ??= {};
    this.node.properties[SAVED_ABC] = abc;
    this.node.properties[PLAN] = plan;
    this.node.properties[LABEL] = label;
    this.message("");
    this.render();
  }

  render() {
    const abc = this.abc;
    const plan = this.node.properties?.[PLAN] || "";
    const label = this.node.properties?.[LABEL];
    if (abc) {
      this.summary.replaceChildren(element("b", "", "Saved score"));
      this.summary.title = "The score this node last saved. It is embedded in the saved FLAC's workflow.";
      if (label) this.summary.append(` · ${label}`);
    } else {
      this.summary.replaceChildren(element("span", "muted", plan ? "Saved plan without ABC" : "No saved score. Run the workflow, or open a FLAC this node saved."));
      this.summary.title = "";
    }
    if (!this.node.properties?.[this.expanded]) this.expanded = null;
    this.text.value = this.expanded === PLAN ? plan : abc;
    this.text.setAttribute("aria-label", this.expanded === PLAN ? "Saved YAML plan" : "Saved ABC score");
    this.planToggle.disabled = !plan;
    this.planToggle.setAttribute("aria-expanded", String(this.expanded === PLAN));
    this.text.hidden = !this.expanded;
    this.toggle.setAttribute("aria-expanded", String(this.expanded === SAVED_ABC));
    for (const control of [this.preview, this.use, this.toggle]) control.disabled = !abc;
    this.node.graph?.setDirtyCanvas?.(true, true);
  }

  setExpanded(expanded) {
    this.expanded = this.expanded === expanded ? null : expanded;
    this.render();
    this.fit();
  }

  // Extra height would be split between the DOM widgets as blank space, so the
  // collapsed node fits its contents; the open ABC keeps any larger size.
  fit() {
    const height = this.node.computeSize?.()[1];
    if (!height) return;
    this.node.setSize([this.node.size[0], this.expanded ? Math.max(this.node.size[1], height) : height]);
    this.node.graph?.setDirtyCanvas?.(true, true);
  }

  message(text, error = false) {
    this.status.textContent = text;
    this.status.dataset.error = String(error);
  }

  async show() {
    const views = scoreViews(rootGraph());
    if (!views.length) return this.message("Add an ABC Preview or ABC Timeline node to the workflow.", true);
    try {
      await showScore(views, this.abc);
      this.message("");
    } catch (error) { this.message(error.message ?? String(error), true); }
  }

  useAsReference(event) {
    const abc = this.abc;
    const plan = this.node.properties?.[PLAN] || "";
    const targets = referenceTargets(rootGraph());
    if (!targets.length) return this.message("Add ACE Music Plan + Score or Advanced Score to the workflow.", true);
    const apply = ({node}) => {
      try {
        useReference(node, abc, plan);
        this.message("Loaded reference score.");
      } catch (error) { this.message(error.message ?? String(error), true); }
    };
    if (targets.length === 1) return apply(targets[0]);
    new globalThis.LiteGraph.ContextMenu(targets.map(target => ({
      content: `${target.node.title || "ACE Music score"} · ${target.id}`,
      callback: () => apply(target),
    })), {event, title: "Send to"});
  }
}

const INPUTS = ["plan", "abc", "audio", "lyrics", "caption", "instrumental"];
const OUTPUTS = ["plan", "abc", "audio", "files", "title", "artist"];

// ComfyUI builds required inputs before optional ones. Keep audio required
// while putting the two optional strings above it in the editor.
function orderSlots(slots, names) {
  if (!slots?.length) return;
  const rank = slot => {
    const index = names.indexOf(slot.name === "style" ? "caption" : slot.name);
    return index < 0 ? names.length : index;
  };
  slots.sort((a, b) => rank(a) - rank(b));
  slots.forEach((slot, index) => {
    if (slot.slot_index != null) slot.slot_index = index;
  });
}

// Workflows store links by index. Update both compact and object-form links
// before LiteGraph configures the nodes, including inside subgraphs.
export function orderSaverLinks(workflow) {
  for (const graph of [workflow, ...(workflow.definitions?.subgraphs ?? [])]) {
    const savers = (graph.nodes ?? []).filter(node => node.type === NODE);
    if (!savers.length) continue;
    const links = new Map((graph.links ?? []).map(link => [link.id ?? link[0], link]));
    for (const node of savers) {
      orderSlots(node.inputs, INPUTS);
      orderSlots(node.outputs, OUTPUTS);
      node.inputs?.forEach((input, index) => {
        const link = links.get(input.link);
        if (link) link[Array.isArray(link) ? 4 : "target_slot"] = index;
      });
      node.outputs?.forEach((output, index) => {
        for (const id of output.links ?? []) {
          const link = links.get(id);
          if (link) link[Array.isArray(link) ? 2 : "origin_slot"] = index;
        }
      });
    }
  }
}

app.registerExtension({
  name: "bno84.AceMusicSavedScore",
  beforeConfigureGraph: orderSaverLinks,
  beforeRegisterNodeDef(_type, data) {
    if (data.name !== NODE) return;
    // The native player needs audioUI after the player metadata controls.
    const {required, optional} = data.input;
    for (const name of ["flac_player_info", "flac_artist", "flac_title", "flac_instrumental_lyrics"]) {
      if (!optional?.[name]) continue;
      required[name] = optional[name];
      delete optional[name];
    }
    required.audioUI = ["AUDIO_UI", {}];
    if (data.input_order) {
      data.input_order.required = Object.keys(required);
      data.input_order.optional = Object.keys(optional ?? {});
    }
  },
  nodeCreated(node) {
    if (node.comfyClass !== NODE) return;
    orderSlots(node.inputs, INPUTS);
    const panel = new SavedScorePanel(node);
    node.aceMusicSavedScore = panel;
    const configure = node.onConfigure;
    node.onConfigure = function (...args) {
      const result = configure?.apply(this, args);
      // Preserve existing links when opening a workflow from the first ACE saver.
      const legacy = this.inputs?.find(input => input.name === "style");
      if (legacy && !this.inputs.some(input => input.name === "caption")) {
        legacy.name = "caption";
        if (legacy.label === "style") legacy.label = "caption";
      }
      panel.render();
      requestAnimationFrame(() => panel.fit());
      return result;
    };
    // Once the whole workflow is loaded, show the saved score in its previews.
    const graphConfigured = node.onGraphConfigured;
    node.onGraphConfigured = function (...args) {
      const result = graphConfigured?.apply(this, args);
      if (panel.abc) showScore(scoreViews(rootGraph()), panel.abc).catch(error => panel.message(error.message ?? String(error), true));
      return result;
    };
    const executed = node.onExecuted;
    node.onExecuted = function (output, ...args) {
      const result = executed?.call(this, output, ...args);
      const last = key => Array.isArray(output?.[key]) ? output[key].at(-1) : undefined;
      const abc = last(SAVED_ABC);
      if (typeof abc === "string") panel.set(abc, last(PLAN) ?? "", last(LABEL) ?? "");
      return result;
    };
  },
});
