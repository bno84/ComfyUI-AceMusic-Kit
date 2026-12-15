import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { requireRoute } from "./pack_routes.js";
import { readValues, setValues, applicable, rangeSelection, headerRows, scoreStages, referenceFileKind, arrangeWidgets, orderPlannerInputs, orderPlannerLinks } from "./score_state.js";
import { referenceExecutionId, buildTranscriptionPrompt, queueTranscription, transcriptionError } from "./reference_transcribe.js";


import {fillStrip, barAxis, selectionOverlay, releaseStrip, keyWords, sourceSummary} from "./score_strip.js";

const OPEN = "Open ABC or audio…";
const element = (tag, text = "") => { const el = document.createElement(tag); el.textContent = text; return el; };
function insertBefore(node, widget, before) {
  node.widgets.splice(node.widgets.indexOf(widget), 1);
  node.widgets.splice(node.widgets.findIndex(w => w.name === before), 0, widget);
}
function separator(node, before) {
  const widget = node.addCustomWidget({name: `__separator_${before}`, type: "custom", serialize: false,
    options: {serialize: false}, computeSize: () => [0, 12], draw(ctx, node, width, y) {
      ctx.save(); ctx.strokeStyle = "#888"; ctx.globalAlpha = .4; ctx.beginPath();
      ctx.moveTo(12, y + 6); ctx.lineTo(node.size[0] - 12, y + 6); ctx.stroke(); ctx.restore();
    }});
  insertBefore(node, widget, before);
}
export function bindReferenceTextbox(input, panel) {
  if (!input) return () => {};
  input.placeholder = "Paste reference ABC or drop an ABC file";
  const over = event => {
    if (!Array.from(event.dataTransfer?.types ?? []).includes("Files")) return;
    event.preventDefault(); event.stopImmediatePropagation();
    event.dataTransfer.dropEffect = "copy";
  };
  const drop = event => {
    const file = event.dataTransfer?.files?.[0];
    if (referenceFileKind(file) !== "ABC") return;
    event.preventDefault(); event.stopImmediatePropagation();
    void panel.load(file);
  };
  // Capture before the native textarea's drop handling and stop canvas routing
  // from importing the same file a second time.
  const options = {capture: true};
  input.addEventListener("dragover", over, options);
  input.addEventListener("drop", drop, options);
  return () => {
    input.removeEventListener("dragover", over, options);
    input.removeEventListener("drop", drop, options);
  };
}

export function updateWidgets(node) {
  const v = readValues(node);
  // Only native disabled support. Never install a custom disabled draw override.
  for (const [name, enabled] of Object.entries(applicable(v, node.aceMusicScorePanel?.data?.selected))) {
    const w = node.widgets?.find(w => w.name === name);
    if (w && "disabled" in w) w.disabled = !enabled;
  }
  // With no reference, the generated span is the entire score.
  const continuation = node.widgets.find(w => w.name === "continue_generate");
  if (!v.source && continuation && continuation.value !== true) continuation.value = true;
  // Keep the numeric controls for linked ABC and unsupported notation.
  for (const w of node.widgets) {
    if (["start_bar", "end_bar"].includes(w.name)) {
      const hide = v.source && !!node.aceMusicScorePanel?.data?.source?.bars;
      if (w.hidden !== hide) {
        w.hidden = hide;
        node.setDirtyCanvas?.(true, true);
      }
    }
  }
}

export class ScorePanel {
  constructor(node) {
    this.node = node; this.request = 0;
    arrangeWidgets(node);
    const labels = {language:"Language"};
    for (const w of node.widgets) {
      if (labels[w.name]) w.label = labels[w.name];
      if (w.name === "abc") {
        w.options.getMinHeight = () => 150;
        if (w.element) w.element.style.font = "11px/1.3 monospace";
      }
      if (w.name === "plan_caption") {
        w.options.getMinHeight = () => w.disabled ? 0 : 60;
        w.options.getMaxHeight = () => w.disabled ? 0 : 110;
        if (w.element) w.element.placeholder = "Custom plan caption";
      }
    }
    this.root = element("div"); this.root.className = "acemusic-score-timeline";
    this.root.style.cssText = "width:100%;font:12px sans-serif;color:#ccd6e0;box-sizing:border-box;overflow:hidden";
    this.track = element("div"); this.track.className="acemusic-score-stages"; this.track.style.cssText="display:flex;gap:10px;background:#202730;padding:6px;box-sizing:border-box;width:100%";
    this.status = element("div"); this.status.style.cssText = "white-space:pre-wrap;padding:4px 0";
    this.root.append(this.track, this.status);
    const timeline = node.addDOMWidget("score_timeline", "score_timeline", this.root,
      {serialize: false, getMinHeight: () => 94, getMaxHeight: () => 94, hideOnZoom:false});
    timeline.serialize = false; insertBefore(node, timeline, "properties");
    for (const before of ["properties", "language", "opening_generate", "source", "continue_generate", "duration_source", "plan_temperature", "abc_temperature"]) separator(node, before);
    this.range = element("div"); this.range.className = "acemusic-score-range";
    this.range.style.cssText = "width:100%;box-sizing:border-box;color:#ccd6e0;font:11px/18px sans-serif";
    this.rangeSummary = element("div"); this.rangeSummary.className="acemusic-source-summary";
    this.rangeTrack = element("div"); this.rangeTrack.className="acemusic-source-track";
    this.range.append(this.rangeSummary,this.rangeTrack);
    const rangeWidget = node.addDOMWidget("reference_range", "reference_range", this.range,
      {serialize: false, getMinHeight: () => this.rangeHeight(), getMaxHeight: () => this.rangeHeight(), hideOnZoom:false});
    rangeWidget.serialize = false; insertBefore(node, rangeWidget, "abc");
    for (const w of node.widgets.filter(w => ["start_bar", "end_bar"].includes(w.name))) {
      const draw = w.draw, compute = w.computeSize;
      w.draw = function (...args) { if (!this.hidden) return draw?.apply(this, args); };
      w.computeSize = function (...args) { return this.hidden ? [0, -4] : compute?.apply(this, args) ?? [0, 20]; };
    }
    this.chooser = Object.assign(document.createElement("input"), {type: "file", hidden: true,
      accept: ".abc,audio/*,video/*,.wav,.mp3,.flac,.ogg,.opus,.m4a,.aac,.aif,.aiff"});
    this.chooser.onchange = () => { const file = this.chooser.files[0]; this.chooser.value = ""; if (file) void this.load(file); };
    document.body.append(this.chooser);
    this.open = node.addWidget("button", OPEN, null, () => this.job ? void this.job.cancel() : this.chooser.click(), {serialize: false});
    this.open.serialize = false; insertBefore(node, this.open, "__separator_continue_generate");
    this.refresh();
  }
  rangeHeight() { return this.rangeSource()?.bars ? 84 : 24; }
  rangeSource() { return this.executed ? this.executedReference : this.data?.source; }
  note(text) { this.noteText = text; this.render(); }
  linked(names) { return this.node.inputs?.some(i => names.includes(i.name) && i.link != null); }
  refresh(executedABC, spans) {
    if (this.destroyed || this.dragging) return;
    updateWidgets(this.node);
    clearTimeout(this.timer);
    const serial = ++this.request, v = readValues(this.node);
    const reuse = v.source && !this.linked(["abc", "source", "start_bar", "end_bar"]);
    const showResult = !!executedABC && (!reuse || !!spans?.length);
    if (showResult && reuse && !this.executed) this.executedReference = this.data?.source;
    if (!showResult || !reuse) this.executedReference = null;
    this.executed = showResult;
    this.executedSpans = showResult ? spans : null;
    const abc = reuse && !showResult ? v.abc : executedABC;
    if (!abc?.trim()) {
      this.data = null;
      this.render();
      return;
    }
    this.timer = setTimeout(async () => {
      try {
        const response = await requireRoute(await api.fetchApi("/acemusic-kit/score/preview", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({abc, start: reuse && !showResult ? v.start_bar : 1, end: reuse && !showResult ? v.end_bar : 0}),
        }));
        const data = await response.json();
        if (!response.ok) throw Error(data.error || "Cannot preview this score.");
        if (serial !== this.request || this.destroyed) return;
        this.data = data;
      } catch (error) {
        if (serial !== this.request || this.destroyed) return;
        this.data = {warnings:[error.message]};
      }
      this.render();
    }, 160);
  }
  render() {
    if (this.destroyed) return;
    const v = readValues(this.node), selected = this.data?.selected;
    const linked = this.linked(["abc","source","start_bar","end_bar"]);
    for (const input of this.node.inputs ?? []) {
      if (input.link != null && ["bpm", "timesignature", "keyscale"].includes(input.name)) v[input.name] = "";
    }
    const header = element("div");
    header.style.cssText = "flex:0 0 150px;min-width:0;padding-right:8px;box-sizing:border-box;font:11px/18px sans-serif;border-right:1px solid #78889a55;overflow:hidden";
    for (const [label, raw, fixed] of headerRows(v, selected, this.executed)) {
      const row = element("div", label + " ");
      row.style.cssText = "white-space:nowrap;overflow:hidden;text-overflow:ellipsis";
      const name = {Tempo:"bpm", Key:"keyscale", Meter:"timesignature"}[label];
      const text = fixed && this.linked([name]) && !this.executed ? "linked" : label === "Key" && !fixed ? keyWords(raw) : raw;
      row.append(element(fixed ? "strong" : "span", text));
      if (label === "Meter") row.append(element("span", " · unit " + (selected?.fields?.L || "model")));
      row.title = row.textContent;
      header.append(row);
    }
    const body = element("div");
    body.style.cssText = "flex:1;min-width:0;font:12px/18px sans-serif";
    releaseStrip(this.track);
    this.track.replaceChildren(header, body);
    const fresh = !v.source && !linked && !this.executed && !this.data?.warnings?.length;
    if (selected?.bars || fresh) {
      const track = element("div");
      const stages = scoreStages(v, selected?.bars, this.executed ? this.executedSpans ?? [] : null, selected?.sections);
      if (this.executed && stages.length) {
        const stageTrack = element("div");
        fillStrip(stageTrack, stages, selected.bars, {compact:true, grid:false});
        body.append(stageTrack);
      }
      const planned = !this.executed && stages.length;
      const last = planned && stages.at(-1);
      const total = planned ? last.bar + last.bars : selected.bars;
      fillStrip(track, planned ? stages : selected.sections, total, {grid:false});
      body.append(track, barAxis(total));
    } else {
      body.textContent = this.data?.warnings?.[0] || (linked ? "Linked score and range resolve when run."
        : v.source ? "Paste ABC below or open a reference file."
        : "Generate a new score");
    }
    this.status.textContent = this.noteText || (this.executed ? "Last run" : (selected ? this.data?.warnings : this.data?.warnings?.slice(1))?.join(" ") || "");
    this.status.title = this.status.textContent;
    this.status.style.cssText = "padding:4px 0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis";
    this.renderRange(v, this.rangeSource());
    updateWidgets(this.node);
    if (this.node.graph) {
      const [width, height] = this.node.size;
      this.node.setSize([width, Math.max(height, this.node.computeSize()[1])]);
    }
  }
  renderRange(v, source) {
    releaseStrip(this.rangeTrack); this.rangeTrack.replaceChildren();
    const oldAxis=this.range.querySelector(".acemusic-bar-axis"); releaseStrip(oldAxis); oldAxis?.remove();
    const total = source?.bars;
    const start=Math.min(total || 1,Math.max(1,v.start_bar)), end=Math.max(start,Math.min(total || 1,v.end_bar || total || 1));
    this.rangeSummary.textContent=sourceSummary(source,start,end);
    this.range.style.opacity=v.source ? "1" : ".5";
    if (!total) {
      this.rangeSummary.textContent = "Reference ABC · paste or drop a score, or open audio below";
      this.rangeTrack.style.height = "0";
      return;
    }
    fillStrip(this.rangeTrack,source.sections ?? [],total);
    this.range.append(barAxis(total));
    const {outline:selected,handles}=selectionOverlay(this.rangeTrack);
    selected.style.left=`${100*(start-1)/total}%`; selected.style.width=`${100*(end-start+1)/total}%`;
    const begin = (event, side) => {
      if (!v.source || event.button !== 0 || this.linkedRange()) return;
      event.preventDefault(); event.stopPropagation();
      const target = event.currentTarget;
      const box = this.rangeTrack.getBoundingClientRect(), from = (event.clientX-box.left)/box.width*total;
      target.setPointerCapture(event.pointerId);
      this.node.graph?.beforeChange?.();
      const move = e => {
        const [a,b] = rangeSelection(total, start, end, side, from, (e.clientX-box.left)/box.width*total);
        setValues(this.node, {start_bar:a, end_bar:b});
        // Keep the drag target alive until pointerup.
        selected.style.left = `${100*(a-1)/total}%`; selected.style.width = `${100*(b-a+1)/total}%`;
        this.rangeSummary.textContent=sourceSummary(source,a,b);
      };
      target.onpointermove = move;
      target.onpointerup = target.onpointercancel = () => { target.onpointermove = null; target.onpointerup = null; target.onpointercancel = null; this.dragging = false; this.node.graph?.afterChange?.(); this.refresh(); };
      this.dragging = true; move(event);
    };
    handles.forEach((handle,side)=>{handle.onpointerdown=e=>begin(e,side);});
    this.rangeTrack.onpointerdown = e => begin(e, null);
  }
  linkedRange() { return this.node.inputs?.some(i => ["start_bar","end_bar"].includes(i.name) && i.link != null); }
  // A file becomes an editable reference, after transcription for audio.
  async load(file) {
    const kind = referenceFileKind(file);
    if (!kind) return false;
    if (this.linked(["abc","source","properties","start_bar","end_bar"])) {
      this.note("Disconnect linked reference controls before loading a file."); return true;
    }
    if (this.loading || this.job || this.node.isUploading) { this.note("Wait for the current file to finish."); return true; }
    try {
      this.loading = true;
      this.note("");
      if (kind === "ABC") this.useReference(await file.text());
      else await this.transcribe(file);
    } catch (error) {
      // Cancelling was the user's own action; only failures need a word.
      if (error?.message === "Transcription cancelled.") this.note("");
      else if (!this.destroyed) this.note(`${file.name}: ${transcriptionError(error)}`);
    } finally { this.loading = false; }
    return true;
  }
  useReference(abc) {
    if (this.destroyed) return;
    if (this.linked(["abc","source","properties","start_bar","end_bar"])) {
      this.note("Kept the linked reference controls."); return;
    }
    this.node.graph?.beforeChange?.();
    setValues(this.node, {abc, source: true, properties: "reference", start_bar: 1, end_bar: 0});
    this.node.graph?.afterChange?.();
  }
  async transcribe(file) {
    const root = this.node.graph?.rootGraph ?? this.node.graph;
    const id = referenceExecutionId(root, this.node);
    const before = readValues(this.node).abc;
    const {output, workflow} = await app.graphToPrompt(root);
    const encoder = output[id]?.inputs?.audio_encoder;
    if (!encoder) throw Error("connect a SheetSage2 audio encoder to transcribe audio.");
    this.node.isUploading = true;
    let path;
    try {
      const data = new FormData(); data.append("image", file); data.append("type", "input");
      const response = await api.fetchApi("/upload/image", {method: "POST", body: data});
      if (!response.ok) throw Error(`upload failed (${response.status}).`);
      const uploaded = await response.json();
      path = [uploaded.subfolder, uploaded.name].filter(Boolean).join("/");
    } finally { this.node.isUploading = false; }
    if (this.destroyed) return;
    const job = buildTranscriptionPrompt(output, id, path);
    this.job = queueTranscription(api, {...job, workflow}, text => this.note(text));
    this.open.label = this.open.name = "Cancel transcription"; this.node.setDirtyCanvas?.(true, true);
    try {
      const abc = await this.job.promise;
      if (this.destroyed) return;
      if (readValues(this.node).abc !== before) { this.note(`${file.name}: transcribed, but the reference was edited meanwhile; kept your edits.`); return; }
      this.note(""); this.useReference(abc);
    } finally {
      this.job = null;
      if (!this.destroyed) { this.open.label = this.open.name = OPEN; this.node.setDirtyCanvas?.(true, true); }
    }
  }
  destroy() { this.destroyed = true; void this.job?.cancel(); this.chooser.remove(); clearTimeout(this.timer); this.request++; releaseStrip(this.root); releaseStrip(this.range); this.root.remove(); this.range.remove(); }
}
app.registerExtension({
  name: "bno84.AceMusicPlannerPanel",
  beforeConfigureGraph: orderPlannerLinks,
  nodeCreated(node) {
    if (node.comfyClass === "bno84.AceMusicGeneratePlan") return arrangeWidgets(node);
    if (node.comfyClass !== "bno84.AceMusicAdvancedPlanner") return;
    orderPlannerInputs(node);
    const panel = node.aceMusicScorePanel = new ScorePanel(node);
    for (const hook of ["onConfigure", "onGraphConfigured", "onWidgetChanged", "onConnectionsChange"]) {
      const previous = node[hook]; node[hook] = function (...args) {
        const value = previous?.apply(this,args);
        if (hook === "onGraphConfigured") {
          orderPlannerInputs(this, id => this.graph?.getLink?.(id) ?? this.graph?.links?.[id]);
          // LiteGraph restores obsolete sockets from saved workflows. Remove
          // them after links are configured so LiteGraph reindexes them.
          for (const name of ["audio", "transcription_mode"]) {
            const slot = this.findInputSlot(name);
            if (slot >= 0) this.removeInput(slot);
          }
          for (const w of this.widgets) {
            if (w.name === "language") {
              // Older workflows saved bare codes. Map them to their labels.
              const raw = String(w.value ?? "").trim();
              const code = raw.toLowerCase() === "no" ? "nb" : raw.toLowerCase();
              const label = w.options.values.find(option => option === raw
                || option.toLowerCase() === code || option.endsWith(` (${code})`)
                || (code === "zxx" && option === "Instrumental"));
              w.value = label ?? "Auto";
            }
            if (w.name === "duration_source" && w.value === "audio") w.value = "input";
          }
          const [width, height] = this.computeSize();
          this.setSize([Math.max(this.size[0], width), Math.max(this.size[1], height)]);
        }
        if (!panel.dragging) panel.refresh(); return value;
      };
    }
    for (const widget of node.widgets ?? []) {
      const previous = widget.callback;
      widget.callback = function (...args) { const result = previous?.apply(this,args); if (!panel.dragging) panel.refresh(); return result; };
    }
    const abc=node.widgets.find(w=>w.name==="abc");
    const changed=()=>panel.refresh();
    abc?.element?.addEventListener("input",changed);
    const unbindTextbox = bindReferenceTextbox(abc?.element, panel);
    // Full-width widgets always follow the node. ComfyUI's side panel writes its own
    // narrower width into widgets it shows, which would otherwise stick on the canvas.
    for (const w of node.widgets ?? []) {
      if (w.name.startsWith("__separator_") || ["score_timeline","reference_range"].includes(w.name) || w === panel.open) {
        Object.defineProperty(w, "width", {configurable: true, get: () => node.size[0], set() {}});
      }
    }
    const executed = node.onExecuted;
    node.onExecuted = function (message, ...args) {
      const result = executed?.call(this, message, ...args);
      if (message?.planner_abc?.[0]) panel.refresh(message.planner_abc[0], message.planner_spans?.[0]);
      return result;
    };
    const removed = node.onRemoved;
    node.onRemoved = function (...args) { abc?.element?.removeEventListener("input",changed); unbindTextbox(); panel.destroy(); return removed?.apply(this,args); };
    const over = node.onDragOver, drop = node.onDragDrop;
    node.onDragOver = function (event) { return Array.from(event.dataTransfer?.types ?? []).includes("Files") || over?.call(this, event); };
    node.onDragDrop = async function (event) {
      const file = event.dataTransfer?.files?.[0];
      return (referenceFileKind(file) === "ABC" && await panel.load(file)) || await drop?.call(this, event) || false;
    };
    const compute = node.computeSize;
    node.computeSize = function (...args) { const size = compute.apply(this,args); return [Math.max(560,size[0]),Math.max(920,size[1])]; };
    node.setSize(node.computeSize());
  },
});
