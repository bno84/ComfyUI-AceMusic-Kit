// Shared YuE2 and ACE Music FLAC browser. Preview and slice written ABC
// independently of playback. The full-song YAML is never rewritten by a cut.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { requireRoute } from "./pack_routes.js";
import {fillStrip, barAxis, selectionOverlay, releaseStrip, sectionColor} from "./score_strip.js";

import { referenceTargets, scoreViews, showScore, useReference } from "./saved_score.js";
import { runSettings, restoreSettings, compareSettings } from "./history_settings.js";

const NODE = "bno84.AceMusicSongHistory";
const PAGE = 20;
const PREROLL = 2;
const rootGraph = () => app.rootGraph ?? app.graph;

export function clock(seconds) {
  const whole = Math.max(0, Math.round(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

export function ago(seconds, now = Date.now() / 1000) {
  const age = Math.max(0, now - seconds);
  if (age < 60) return "just now";
  if (age < 3600) return `${Math.floor(age / 60)} min ago`;
  if (age < 86400) return `${Math.floor(age / 3600)} h ago`;
  if (age < 172800) return "yesterday";
  return new Date(seconds * 1000).toLocaleDateString();
}

export function sectionColors() { return sectionColor; }

// A node's executed output that saved a FLAC to the output folder, as Final outputs does.
export function savesSong(output) {
  return (output?.audio ?? []).some((file) => file?.type === "output" && /\.flac$/i.test(file?.filename ?? ""));
}

export function sectionRange(groups, index) {
  let start = index, end = index + 1;
  while (start > 0 && !groups[start].starts_section) start--;
  while (end < groups.length && !groups[end].starts_section) end++;
  return [start, end];
}

export function extendRange([start, end], [otherStart, otherEnd]) {
  return [Math.min(start, otherStart), Math.max(end, otherEnd)];
}

// The group boundary closest to a bar position, as a group index 0..groups.length.
export function nearestBoundary(groups, bar) {
  let best = 0, distance = Infinity;
  groups.forEach((group, index) => {
    if (Math.abs(group.bar - bar) < distance) { best = index; distance = Math.abs(group.bar - bar); }
  });
  const total = groups.length ? groups.at(-1).bar + groups.at(-1).bars : 0;
  return Math.abs(total - bar) < distance ? groups.length : best;
}

// The group a bar position falls in, clamped to the score.
export function groupAt(groups, bar) {
  let found = 0;
  groups.forEach((group, index) => { if (group.bar <= bar) found = index; });
  return found;
}

// Dragging across the strip selects every group between press and release.
export function dragRange(groups, fromBar, toBar) {
  const [a, b] = [groupAt(groups, fromBar), groupAt(groups, toBar)].sort((x, y) => x - y);
  return [a, b + 1];
}

export function rangeInfo(groups, [start, end]) {
  const first = groups[start], last = groups[end - 1];
  const labels = [];
  for (const group of groups.slice(start, end)) if (group.label && labels.at(-1) !== group.label) labels.push(group.label);
  return {
    firstBar: first.bar + 1, lastBar: last.bar + last.bars, bars: last.bar + last.bars - first.bar, labels,
    seconds: groups.slice(0, start).reduce((total, group) => total + group.seconds, 0),
    duration: groups.slice(start, end).reduce((total, group) => total + group.seconds, 0),
  };
}

async function currentSettings() {
  const { output } = await app.graphToPrompt(rootGraph());
  return runSettings(output);
}

function styles() {
  if (document.getElementById("acemusic-history-style")) return;
  const style = document.createElement("style");
  style.id = "acemusic-history-style";
  style.textContent = `
.acemusic-history {container:acemusic-history / inline-size;contain:size;box-sizing:border-box;display:flex;flex-direction:column;gap:6px;width:100%;height:100%;min-height:0;color:var(--input-text,#ddd);font:12px/1.45 sans-serif;padding:4px;}
.acemusic-history [hidden] {display:none!important;}
.acemusic-history button,.acemusic-history input,.acemusic-history select {font:inherit;color:inherit;background:var(--comfy-input-bg,#252525);border:1px solid var(--border-color,#555);border-radius:4px;padding:4px 8px;}
.acemusic-history button {cursor:pointer;white-space:nowrap;}
.acemusic-history button:disabled {opacity:.45;cursor:default;}
.acemusic-history button.primary {background:var(--p-button-primary-background,#405c83);border-color:transparent;color:var(--p-button-primary-color,#fff);}
.acemusic-history .h-bar {flex:none;display:flex;gap:6px;}
.acemusic-history .h-bar input {flex:1;min-width:0;}
.acemusic-history .h-list {position:relative;flex:1;min-height:0;overflow:auto;}
.acemusic-history .h-row {display:grid;grid-template-columns:22px 96px minmax(0,1fr) 38px;gap:8px;align-items:center;padding:4px;border-bottom:1px solid var(--border-color,#444);cursor:pointer;}
.acemusic-history .h-row:hover {background:#ffffff0a;}
.acemusic-history .h-row.open {background:#3d4a5c;border-radius:4px 4px 0 0;border-bottom-color:transparent;}
.acemusic-history button.h-icon {display:inline-flex;align-items:center;justify-content:center;box-sizing:border-box;padding:0;line-height:1;flex:none;}
.acemusic-history .h-icon svg {display:block;width:12px;height:12px;flex:none;}
.acemusic-history .h-play {width:22px;height:22px;border-radius:50%;}
.acemusic-history .h-refresh {width:28px;align-self:stretch;}
.acemusic-history .h-refresh svg {width:14px;height:14px;}
.acemusic-history .h-play.on {background:var(--p-button-primary-background,#405c83);border-color:transparent;}
.acemusic-history .h-name {overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.acemusic-history .h-name b {font-weight:600;}
.acemusic-history .muted {opacity:.65;}
.acemusic-history .h-track {display:flex;flex-direction:column;gap:3px;min-width:0;}
.acemusic-history .h-mini {position:relative;height:12px;border-radius:2px;overflow:hidden;background:#252525;}
.acemusic-history .h-mini i {position:absolute;top:0;bottom:0;border-left:1px solid #0006;}
.acemusic-history .h-progress {position:relative;height:3px;border-radius:2px;background:#252525;}
.acemusic-history .h-progress b {position:absolute;left:0;top:0;bottom:0;border-radius:2px;background:#76a5eb;}
.acemusic-history .h-zoom {background:#2c3644;border-radius:0 0 4px 4px;padding:8px 8px 10px;margin-bottom:6px;cursor:default;}
.acemusic-history .h-strip {position:relative;height:38px;border-radius:4px;overflow:hidden;background:#252525;user-select:none;touch-action:none;}
.acemusic-history .h-score {position:relative;height:38px;}
.acemusic-history .h-block {position:absolute;top:0;bottom:0;box-sizing:border-box;border-left:1px solid #0006;padding:0 4px;color:#fff;line-height:34px;white-space:nowrap;overflow:hidden;cursor:pointer;}
.acemusic-history .h-cut {position:absolute;top:0;bottom:0;right:0;box-sizing:border-box;border-left:2px solid #ffcf7a;background:repeating-linear-gradient(135deg,#000b 0 4px,#0007 4px 8px);pointer-events:none;}
.acemusic-history .h-extra {border-left-color:#edece5;background:#edece538 url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='48' height='12' viewBox='0 0 48 12'%3E%3Cpath d='M0 6h3l2-2 2 4 3-6 3 8 3-7 2 5 2-2h5l2-2 2 4 3-6 3 8 3-7 2 5 2-2h6' fill='none' stroke='%23edece5' stroke-opacity='.45' stroke-width='1'/%3E%3C/svg%3E") repeat-x center;}
.acemusic-history .h-mini .h-cut {border-left-width:1px;}
.acemusic-history .h-strip .h-cut span {position:absolute;left:4px;top:0;color:#ffcf7a;font-size:11px;line-height:34px;white-space:nowrap;}
.acemusic-history .h-strip .h-extra span {color:#f1f0ea;top:8px;line-height:14px;padding:2px 4px;border-radius:2px;background:#414449cc;}
.acemusic-history .cut {color:#ffcf7a;opacity:1;}
.acemusic-history .h-grid {position:absolute;top:0;bottom:0;width:1px;background:#0004;pointer-events:none;}
.acemusic-history .h-sel {position:absolute;top:0;bottom:0;box-sizing:border-box;border:2px solid #fff;border-radius:3px;box-shadow:0 0 0 999px #0008;pointer-events:none;}
.acemusic-history .h-handle {position:absolute;top:50%;width:8px;height:20px;margin-top:-10px;background:#fff;border-radius:2px;pointer-events:auto;cursor:ew-resize;}
.acemusic-history .h-bars {position:relative;height:14px;font-size:10px;opacity:.55;margin-bottom:6px;}
.acemusic-history .h-bars span {position:absolute;transform:translateX(-50%);}
.acemusic-history .h-bars span:first-child {transform:none;}
.acemusic-history .h-selbar {display:flex;gap:6px;align-items:center;flex-wrap:wrap;background:#222a35;border-radius:4px;padding:6px 8px;margin-bottom:8px;}
.acemusic-history .h-selbar .info {flex-basis:100%;}
.acemusic-history .h-selbar .primary {margin-left:auto;}
.acemusic-history .h-warn {color:#ffcf7a;flex-basis:100%;}
.acemusic-history .h-cols {display:grid;grid-template-columns:minmax(0,1fr);gap:8px;}
@container acemusic-history (min-width:668px) {
  .acemusic-history .h-cols {grid-template-columns:minmax(0,2fr) minmax(0,1fr);}
}
.acemusic-history .h-box {background:#262f3b;border-radius:4px;padding:8px;min-width:0;}
.acemusic-history .h-box h4 {margin:0 0 6px;font-size:11px;text-transform:uppercase;letter-spacing:.04em;opacity:.6;font-weight:600;}
.acemusic-history .h-kv {display:grid;grid-template-columns:62px minmax(0,1fr) auto;gap:4px 8px;align-items:center;}
.acemusic-history .h-kv .v {overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.acemusic-history .mono {font-family:ui-monospace,Menlo,Consolas,monospace;font-size:11px;}
.acemusic-history .h-diff {font-size:10px;border-radius:3px;padding:0 5px;white-space:nowrap;}
.acemusic-history .h-diff.same {background:#1d9e7533;color:#9fd8a8;}
.acemusic-history .h-diff.differs {background:#e0b05033;color:#ffd890;}
.acemusic-history .h-actions {display:flex;gap:6px;flex-wrap:wrap;margin-top:8px;align-items:center;}
.acemusic-history .h-actions .spacer {margin-left:auto;}
.acemusic-history .h-status {margin-top:6px;overflow-wrap:anywhere;}
.acemusic-history .h-status:empty {display:none;}
.acemusic-history .h-status[data-error=true] {color:#ff9d9d;}
.acemusic-history details {margin-top:7px;}
.acemusic-history summary {cursor:pointer;}
.acemusic-history pre {margin:5px 0;white-space:pre-wrap;overflow-wrap:anywhere;user-select:text;max-height:180px;overflow:auto;}
.acemusic-history .h-more {flex:none;align-self:center;}
.acemusic-history .h-note {padding:8px;opacity:.7;}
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

// SVG geometry avoids font-dependent baselines and uneven symbol spacing.
function setIcon(button, kind) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", {
    play: "M8 5 19 12 8 19Z",
    pause: "M6 5H10V19H6Z M14 5H18V19H14Z",
    refresh: "M20 7V3 M20 7H16 M20 7A9 9 0 1 0 21 14",
  }[kind]);
  path.setAttribute("fill", kind === "refresh" ? "none" : "currentColor");
  if (kind === "refresh") {
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-width", "2");
    path.setAttribute("stroke-linecap", "round");
    path.setAttribute("stroke-linejoin", "round");
  }
  svg.append(path);
  button.replaceChildren(svg);
}

// Hatching over the bars after the audio stops, when the render was cut short.
function cutOverlay(audioEnd, total, label = "") {
  const overlay = element("div", "h-cut");
  overlay.style.left = `${(100 * audioEnd) / total}%`;
  overlay.title = `Not in the FLAC: the render stopped at about bar ${Math.floor(audioEnd) + 1} of ${total}.`;
  if (label) overlay.append(element("span", "", label));
  return overlay;
}

export function cutText(score, seconds) {
  if (score.audio_extra_seconds != null) {
    return `The score runs ≈${clock(score.seconds)}, but the FLAC runs ${clock(seconds)} (≈${clock(score.audio_extra_seconds)} longer). The ABC does not cover the full audio.`;
  }
  if (score.audio_end_bar == null) return "";
  return `The score runs ≈${clock(score.seconds)}, but the render stopped at ${clock(seconds)}, about bar ${Math.floor(score.audio_end_bar) + 1} of ${score.bars}.`;
}

// Shown only when the score is not simply the one embedded in the FLAC.
export function scoreSource(detail) {
  if (detail.score_source === "file") return { text: ".abc file", warning: "" };
  if (detail.score_differs) {
    return { text: "Embedded · .abc differs", warning: "The .abc file beside this FLAC was changed. The score embedded in the FLAC is used." };
  }
  return null;
}

// Preserve bar spacing within the score, leaving a proportional gap for extra audio.
export function scoreShare(score) {
  return score.audio_extra_seconds != null
    ? score.seconds / (score.seconds + score.audio_extra_seconds) : 1;
}

// The repeating waveform is a decorative audio motif, not sampled FLAC data.
function scoreGap(score, label = "") {
  const overlay = element("div", "h-cut h-extra");
  overlay.style.left = `${100 * scoreShare(score)}%`;
  overlay.title = `Not in the ABC: the score ends at ≈${clock(score.seconds)}; the FLAC continues for ≈${clock(score.audio_extra_seconds)}.`;
  if (label) overlay.append(element("span", "", label));
  return overlay;
}

function miniStrip(score, color) {
  const strip = element("div", "h-mini");
  strip.style.height="16px";
  const lane=element("div", "h-mini-score");
  lane.style.width=`${100*scoreShare(score)}%`;
  fillStrip(lane,score.sections,score.bars,{color,compact:true});
  strip.append(lane);
  if (score.audio_end_bar != null) lane.append(cutOverlay(score.audio_end_bar, score.bars));
  if (score.audio_extra_seconds != null) strip.append(scoreGap(score));
  return strip;
}

function firstLine(text) {
  return (text ?? "").split(/\r?\n/).map((line) => line.trim()).filter(Boolean).join(" ");
}

class SongHistoryPanel {
  constructor(node) {
    this.node = node;
    this.songs = [];
    this.total = 0;
    this.details = new Map();
    this.request = 0;
    this.sliceRequest = 0;
    this.openRequest = 0;
    this.color = sectionColors();
    styles();
    this.root = element("div", "acemusic-history");
    // Nodes 2.0 forwards wheel events before our bubbling listener runs.
    // Its wheel-capture marker is honored while this panel or a child has focus.
    this.root.dataset.captureWheel = "true";
    this.root.tabIndex = 0;

    const bar = element("div", "h-bar");
    this.filter = element("input");
    this.filter.type = "search";
    this.filter.placeholder = "Filter by name, caption or lyrics…";
    this.filter.setAttribute("aria-label", "Filter songs");
    this.filter.oninput = () => { clearTimeout(this.filterTimer); this.filterTimer = setTimeout(() => this.load(), 250); };
    const refresh = button("", () => this.load("refresh"), "h-icon h-refresh");
    setIcon(refresh, "refresh");
    refresh.setAttribute("aria-label", "Refresh the list");
    refresh.title = "Refresh the list";
    bar.append(this.filter, refresh);
    this.list = element("div", "h-list");
    this.more = button(`Show ${PAGE} more`, () => this.load("more"), "h-more");
    this.root.append(bar, this.list, this.more);
    this.audio = new Audio();
    this.audio.preload = "none";
    this.audio.ontimeupdate = () => this.updateProgress();
    this.audio.onpause = this.audio.onended = () => this.renderPlayState();
    this.audio.onplay = () => this.renderPlayState();
    for (const event of ["pointerdown", "mousedown", "keydown", "wheel"]) this.root.addEventListener(event, (e) => e.stopPropagation());
    this.widget = node.addDOMWidget("song_history", "song_history", this.root, {
      serialize: false, hideInPanel: true, hideOnZoom: false, getMinHeight: () => 300,
    });
    this.widget.serialize = false;
    if (node.size[0] < 620 || node.size[1] < 560) node.setSize([Math.max(node.size[0], 620), Math.max(node.size[1], 560)]);
    // A finished run that saved a song refreshes the list, keeping what is shown.
    this.onExecuted = ({ detail }) => {
      if (!savesSong(detail?.output)) return;
      clearTimeout(this.refreshTimer);
      this.refreshTimer = setTimeout(() => this.load("refresh"), 300);
    };
    api.addEventListener("executed", this.onExecuted);
    this.load();
  }

  // "first" page, "more" songs after those shown, or "refresh" as many as are shown.
  async load(mode = "first") {
    const append = mode === "more";
    const offset = append ? this.songs.length : 0;
    const limit = mode === "refresh" ? Math.min(100, Math.max(PAGE, this.songs.length)) : PAGE;
    const query = new URLSearchParams({ q: this.filter.value, offset, limit });
    const request = ++this.request;
    try {
      const response = await requireRoute(await api.fetchApi(`/acemusic-kit/history?${query}`));
      if (!response.ok) throw new Error(`Cannot list songs (${response.status}).`);
      const found = await response.json();
      if (request !== this.request || this.destroyed) return;
      for (const song of found.songs) {
        const previous = this.songs.find(old => old.path === song.path);
        if (previous && previous.revision !== song.revision) {
          this.details.delete(song.path);
          if (this.open === song.path) this.open = null;
        }
      }
      this.songs = append ? [...this.songs, ...found.songs] : found.songs;
      const visible = new Set(this.songs.map(song => song.path));
      for (const path of this.details.keys()) if (!visible.has(path)) this.details.delete(path);
      if (this.open && !visible.has(this.open)) this.open = null;
      this.total = found.total;
      this.error = "";
    } catch (error) {
      if (request !== this.request || this.destroyed) return;
      this.error = error.message ?? String(error);
    }
    this.render();
  }

  render() {
    this.rows = new Map();
    const items = [];
    if (this.error) items.push(element("div", "h-note", this.error));
    else if (!this.songs.length) items.push(element("div", "h-note", this.filter.value ? "No songs match." : "No saved songs yet."));
    for (const song of this.songs) {
      const row = element("div", "h-row");
      const play = button("", () => this.togglePlay(song), "h-icon h-play");
      setIcon(play, "play");
      play.setAttribute("aria-label", `Play ${song.name}`);
      const name = element("div", "h-name");
      name.title = song.path;
      name.append(element("b", "", song.name), element("br"), element("span", "muted", ago(song.mtime)));
      const track = element("div", "h-track");
      const progress = element("div", "h-progress");
      progress.append(element("b"));
      track.append(song.score.bars ? miniStrip(song.score, this.color)
        : element("span", "muted", song.has_plan ? "YAML plan" : "No score timeline"));
      track.append(progress);
      const warning = cutText(song.score, song.seconds);
      const length = element("span", warning ? "cut" : "muted", song.seconds ? clock(song.seconds) : "–");
      length.title = warning || "Length of the FLAC";
      row.append(play, name, track, length);
      row.onclick = () => this.toggleOpen(song);
      items.push(row);
      const zoom = element("div", "h-zoom");
      zoom.onclick = (event) => event.stopPropagation();
      items.push(zoom);
      this.rows.set(song.path, { row, play, progress, zoom });
    }
    const scroll = this.list.scrollTop;
    releaseStrip(this.list);
    this.list.replaceChildren(...items);
    this.more.hidden = this.songs.length >= this.total;
    this.more.textContent = `Show ${Math.min(PAGE, this.total - this.songs.length)} more`;
    this.renderPlayState();
    this.renderOpen();
    this.list.scrollTop = scroll;
  }

  songUrl(path) {
    const parts = path.split("/");
    const filename = parts.pop();
    return api.apiURL(`/view?${new URLSearchParams({ filename, subfolder: parts.join("/"), type: "output" })}`);
  }

  play(song, from = null) {
    if (this.playing !== song.path) {
      this.audio.src = this.songUrl(song.path);
      this.playing = song.path;
    }
    if (from !== null) this.audio.currentTime = from;
    this.audio.play().catch((error) => this.message(`Cannot play ${song.name}: ${error.message ?? error}`, true));
  }

  togglePlay(song) {
    if (this.playing === song.path && !this.audio.paused) this.audio.pause();
    else this.play(song);
  }

  renderPlayState() {
    for (const [path, parts] of this.rows ?? []) {
      const on = path === this.playing && !this.audio.paused;
      parts.play.classList.toggle("on", on);
      setIcon(parts.play, on ? "pause" : "play");
      parts.play.setAttribute("aria-label", `${on ? "Pause" : "Play"} ${this.songs.find(song => song.path === path)?.name ?? "song"}`);
      parts.progress.hidden = path !== this.playing;
    }
    this.updateProgress();
  }

  updateProgress() {
    const parts = this.rows?.get(this.playing);
    if (!parts) return;
    const share = this.audio.duration ? this.audio.currentTime / this.audio.duration : 0;
    parts.progress.firstChild.style.width = `${100 * share}%`;
  }

  async toggleOpen(song) {
    this.open = this.open === song.path ? null : song.path;
    this.status = null;
    this.diff = this.current = this.selection = this.slice = this.selectionBar = null;
    clearTimeout(this.sliceTimer);
    this.sliceRequest++;
    const generation = ++this.openRequest;
    if (this.open && !this.details.has(song.path)) {
      this.renderOpen();
      try {
        const response = await requireRoute(await api.fetchApi(`/acemusic-kit/history/song?${new URLSearchParams({ path: song.path })}`));
        const detail = await response.json();
        if (!response.ok) throw new Error(detail.error ?? `Cannot open ${song.name} (${response.status}).`);
        detail.settings = runSettings(detail.prompt, detail);
        if (generation !== this.openRequest || this.open !== song.path || this.destroyed) return;
        this.details.set(song.path, detail);
      } catch (error) {
        if (generation !== this.openRequest) return;
        this.details.delete(song.path);
        this.status = { text: error.message ?? String(error), error: true };
      }
    }
    if (this.open) {
      const detail = this.details.get(this.open);
      const groups = detail?.score.groups ?? [];
      this.selection = groups.length ? [0, groups.length] : null;
      this.slice = null;
      this.compare();
      this.updateSlice();
    }
    this.renderOpen();
    const row = this.rows?.get(this.open)?.row;
    if (row) this.list.scrollTop = row.offsetTop;
  }

  async compare() {
    const detail = this.details.get(this.open);
    if (!detail) return;
    try {
      const current = await currentSettings();
      if (this.open !== detail.path || this.destroyed) return;
      this.current = current;
      this.diff = compareSettings(detail.settings, this.current);
    } catch (error) {
      if (this.open !== detail.path) return;
      this.current = null;
      this.diff = null;
    }
    this.renderOpen();
  }

  async updateSlice() {
    const detail = this.details.get(this.open);
    if (!detail || !this.selection) return;
    const [start, end] = this.selection;
    const request = ++this.sliceRequest;
    if (start === 0 && end === detail.score.groups.length) {
      this.slice = {range: [start, end], abc: detail.abc, warnings: []};
      if (this.selectionBar) this.renderSelection();
      return;
    }
    try {
      const response = await requireRoute(await api.fetchApi("/acemusic-kit/history/slice", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: detail.path, start, end }),
      }));
      const result = await response.json();
      if (!response.ok) throw new Error(result.error ?? `Cannot slice the score (${response.status}).`);
      if (request === this.sliceRequest) this.slice = { range: [start, end], ...result };
    } catch (error) {
      if (request === this.sliceRequest) this.slice = { range: [start, end], error: error.message ?? String(error) };
    }
    if (request === this.sliceRequest) this.renderSelection();
  }

  select(range) {
    if (!range || range[0] >= range[1]) return;
    this.selection = range;
    this.slice = null;
    this.renderSelection();
    clearTimeout(this.sliceTimer);
    this.sliceRequest++;
    this.sliceTimer = setTimeout(() => this.updateSlice(), 120);
  }

  message(text, error = false) {
    this.status = text ? { text, error } : null;
    if (this.statusElement) {
      this.statusElement.textContent = text;
      this.statusElement.dataset.error = String(error);
    }
  }

  renderOpen() {
    for (const [path, parts] of this.rows ?? []) {
      const open = path === this.open;
      parts.row.classList.toggle("open", open);
      parts.zoom.hidden = !open;
      if (!open) { releaseStrip(parts.zoom); parts.zoom.replaceChildren(); }
    }
    const parts = this.rows?.get(this.open);
    if (!parts) return;
    const detail = this.details.get(this.open);
    if (!detail) {
      parts.zoom.replaceChildren(element("div", "h-note", this.status?.text ?? "Loading…"));
      return;
    }
    const groups = detail.score.groups;
    if (!groups.length) {
      releaseStrip(parts.zoom);
      this.statusElement = element("div", "h-status", this.status?.text ?? "");
      parts.zoom.replaceChildren(this.renderSettings(detail), this.statusElement);
      return;
    }
    const total = detail.score.bars || 1;
    const timeline = element("div", "h-strip");
    const strip = element("div", "h-score");
    strip.style.width = `${100 * scoreShare(detail.score)}%`;
    timeline.append(strip);
    const sections = [];
    groups.forEach((group, index) => {
      if (group.starts_section || !sections.length) sections.push({ label: group.label, start: index, bar: group.bar, bars: 0, seconds:0 });
      sections.at(-1).bars += group.bars; sections.at(-1).seconds += group.seconds;
    });
    fillStrip(strip,sections,total,{color:this.color});
    for (const group of groups.slice(1)) {
      const line = element("div", "h-grid");
      line.style.left = `${(100 * group.bar) / total}%`;
      strip.append(line);
    }
    if (detail.score.audio_end_bar != null) strip.append(cutOverlay(detail.score.audio_end_bar, total, "not in FLAC"));
    releaseStrip(parts.zoom);
    const {outline,handles}=selectionOverlay(strip);
    this.selectionElement=outline;
    handles.forEach((handle, side) => {
      handle.title = "Drag to change the selection";
      handle.onpointerdown = (event) => {
        event.preventDefault();
        event.stopPropagation();
        handle.setPointerCapture(event.pointerId);
        handle.onpointermove = (move) => {
          const box = strip.getBoundingClientRect();
          const bar = ((move.clientX - box.left) / box.width) * total;
          const boundary = nearestBoundary(groups, bar);
          const range = [...this.selection];
          range[side] = side ? Math.max(boundary, range[0] + 1) : Math.min(boundary, range[1] - 1);
          if (range[0] !== this.selection[0] || range[1] !== this.selection[1]) this.select(range);
        };
        handle.onpointerup = handle.onpointercancel = () => { handle.onpointermove = null; };
      };
    });
    // Press and drag to select groups; a click without dragging picks a section.
    const barAt = (event) => {
      const box = strip.getBoundingClientRect();
      return Math.min(Math.max(((event.clientX - box.left) / box.width) * total, 0), total - 0.001);
    };
    strip.onpointerdown = (event) => {
      if (event.button !== 0) return;
      event.preventDefault();
      strip.setPointerCapture(event.pointerId);
      const startX = event.clientX, from = barAt(event);
      let dragging = false;
      strip.onpointermove = (move) => {
        if (!dragging && Math.abs(move.clientX - startX) < 4) return;
        dragging = true;
        const range = dragRange(groups, from, barAt(move));
        if (range[0] !== this.selection?.[0] || range[1] !== this.selection?.[1]) this.select(range);
      };
      strip.onpointerup = (up) => {
        strip.onpointermove = strip.onpointerup = strip.onpointercancel = null;
        if (dragging) return;
        const range = sectionRange(groups, groupAt(groups, from));
        this.select(up.shiftKey && this.selection ? extendRange(this.selection, range) : range);
      };
      strip.onpointercancel = () => { strip.onpointermove = strip.onpointerup = strip.onpointercancel = null; };
    };

    if (detail.score.audio_extra_seconds != null) timeline.append(scoreGap(detail.score, "not in ABC"));
    const axis = barAxis(total);
    axis.style.width = `${100 * scoreShare(detail.score)}%`;

    this.selectionBar = element("div", "h-selbar");
    const settings = this.renderSettings(detail);
    this.statusElement = element("div", "h-status");
    if (this.status) {
      this.statusElement.textContent = this.status.text;
      this.statusElement.dataset.error = String(this.status.error);
    }
    parts.zoom.replaceChildren(timeline, axis, this.selectionBar, settings, this.statusElement);
    this.renderSelection();
  }


  useAsReference(event, abc) {
    const plan = this.details.get(this.open)?.plan ?? "";
    const targets = referenceTargets(rootGraph());
    const apply = ({node}) => {
      try {
        useReference(node, abc, plan);
        this.message("Loaded ABC and plan in Advanced Score.");
      } catch (error) { this.message(error.message, true); }
    };
    if (targets.length === 1) return apply(targets[0]);
    new globalThis.LiteGraph.ContextMenu(targets.map(target => ({
      content: `${target.node.title || "ACE Music Advanced Score"} · ${target.id}`,
      callback: () => apply(target),
    })), {event, title: "Send to"});
  }

  renderSelection() {
    const detail = this.details.get(this.open);
    if (!detail || !this.selectionBar || !this.selection) return;
    const groups = detail.score.groups;
    if (!groups.length) {
      releaseStrip(parts.zoom);
      this.statusElement = element("div", "h-status", this.status?.text ?? "");
      parts.zoom.replaceChildren(this.renderSettings(detail), this.statusElement);
      return;
    }
    const total = detail.score.bars || 1;
    const info = rangeInfo(groups, this.selection);
    Object.assign(this.selectionElement.style, {
      left: `${(100 * (info.firstBar - 1)) / total}%`, width: `${(100 * info.bars) / total}%`,
    });
    const whole = this.selection[0] === 0 && this.selection[1] === groups.length;
    const text = element("span", "info");
    text.append(element("b", "", `Bars ${info.firstBar}–${info.lastBar}`),
      ` · ${info.labels.join(", ") || "no sections"} · ${info.bars} bars · ≈${clock(info.duration)}`);
    text.title = "The duration follows the score's tempo and meter. The rendered audio can differ by seconds.";
    const ready = this.slice && !this.slice.error && this.slice.range[0] === this.selection[0] && this.slice.range[1] === this.selection[1];
    const views = scoreViews(rootGraph());
    const preview = button("Show in ABC Preview", async () => {
      try {
        await showScore(views, this.slice.abc);
        this.message("");
      } catch (error) { this.message(error.message ?? String(error), true); }
    });
    preview.disabled = !ready || !views.length;
    preview.title = views.length ? "Show this selection in ABC Preview and ABC Timeline"
      : "Add an ABC Preview or ABC Timeline node to the workflow";
    const song = this.songs.find((entry) => entry.path === detail.path);
    const from = Math.max(0, info.seconds - PREROLL);
    const audioEnd = detail.score.audio_end_bar;
    const afterAudio = audioEnd != null && info.firstBar - 1 >= audioEnd;
    const flac = button(afterAudio ? "Not in the FLAC" : `▶ FLAC from ≈${clock(from)}`, () => this.play(song, from));
    flac.disabled = afterAudio;
    flac.title = afterAudio ? cutText(detail.score, detail.seconds)
      : "Score time and audio time can differ, so playback starts a little early.";
    const copy = button("Copy ABC", async () => {
      try {
        await navigator.clipboard.writeText(this.slice.abc);
        this.message("Copied the selected score.");
      } catch (error) {
        this.message(`Cannot copy: ${error.message ?? error}`, true);
      }
    });
    copy.disabled = !ready;
    const targets = referenceTargets(rootGraph());
    const items = whole ? [preview, flac, copy] : [text, preview, flac, copy];
    const use = button(targets.length > 1 ? "Use as reference…" : "Use as reference", (event) => this.useAsReference(event, this.slice.abc), "primary");
    use.disabled = !ready || !targets.length;
    use.title = targets.length ? "Load the selected ABC as the reference; keep generation settings."
      : "Add an ACE Music Advanced Score node to the workflow.";
    items.push(use);
    if (!whole && detail.plan) items.push(element("div", "h-warn", "The YAML plan still describes the full song."));
    if (this.slice?.error) items.push(element("div", "h-warn", `⚠ ${this.slice.error}`));
    for (const warning of ready ? this.slice.warnings : []) items.push(element("div", "h-warn", `⚠ ${warning}`));
    this.selectionBar.replaceChildren(...items);
  }

  renderSettings(detail) {
    const settings = detail.settings;
    const diff = this.diff ?? {};
    const container = element("div");
    const columns = element("div", "h-cols");
    const runBox = element("div", "h-box");
    runBox.append(element("h4", "", this.current ? "Run settings · vs current graph" : "Run settings"));
    const kv = element("div", "h-kv");
    const row = (label, value, state = "", mono = false) => {
      const shown = element("span", `v${mono ? " mono" : ""}`, value);
      shown.title = value;
      const badge = element("span", state ? `h-diff ${state}` : "", state);
      kv.append(element("span", "muted", label), shown, badge);
    };
    const values = group => [...new Set(settings.filter(item => item.group === group).map(item => item.value))];
    for (const [group, label] of [["seed", "Seeds"], ["duration", "Max sec"], ["caption", "Caption"], ["lyrics", "Lyrics"]]) {
      const shown = values(group).join(" / ");
      row(label, firstLine(shown) || "–", diff[group], group === "seed");
    }
    const sampling = settings.filter(item => item.group === "sampling");
    row("Sampling", sampling.map(item => item.field + " " + item.value).join(", ") || "–", diff.sampling);
    runBox.append(kv);
    const scoreBox = element("div", "h-box");
    scoreBox.append(element("h4", "", "Saved song"));
    const {fields, bars, seconds} = detail.score;
    const source = scoreSource(detail);
    const lines = [
      detail.seconds ? "Audio " + clock(detail.seconds) : "",
      bars ? [bars + " bars", "≈" + clock(seconds), fields.M, fields.K, fields.Q].filter(Boolean).join(" · ")
        : detail.abc ? "No score timeline" : "No ABC saved",
      source?.text, detail.plan ? "YAML plan saved" : "No YAML plan",
    ];
    for (const line of lines.filter(Boolean)) scoreBox.append(element("div", "", line));
    for (const warning of [source?.warning, cutText(detail.score, detail.seconds)]) {
      if (warning) scoreBox.append(element("div", "h-warn", warning));
    }
    columns.append(runBox, scoreBox);
    container.append(columns);
    const settingsText = settings.filter(item => ["seed", "sampling", "duration"].includes(item.group))
      .map(item => `${item.stage} #${item.owner} · ${item.field} = ${item.value}`).join("\n");
    for (const [label, text] of [
      ["Caption", values("caption").join("\n\n")], ["Lyrics", values("lyrics").join("\n\n")],
      ["Seeds and sampling", settingsText], ["YAML plan", detail.plan], ["Full ABC", detail.abc],
    ]) {
      if (!text) continue;
      const block = element("details");
      const copy = button("Copy " + label, async () => {
        try {
          await navigator.clipboard.writeText(text);
          this.message("Copied " + label + ".");
        } catch (error) { this.message(error.message, true); }
      });
      block.append(element("summary", "", label), element("pre", "", text), copy);
      container.append(block);
    }
    const actions = element("div", "h-actions");
    for (const [label, groups] of [
      ["Restore seeds (fixed)", ["seed"]],
      ["Restore lyrics + caption", ["lyrics", "caption"]],
      ["Restore duration", ["duration"]],
      ["Restore sampling", ["sampling"]],
      ["Restore settings", ["lyrics", "caption", "seed", "duration", "sampling"]],
    ]) {
      const control = button(label, () => this.restore(detail, groups), groups.length === 5 ? "primary" : "");
      control.disabled = !settings.some(item => groups.includes(item.group));
      actions.append(control);
    }
    if (Array.isArray(detail.workflow?.nodes)) {
      actions.append(button("Open song workflow", async () => {
        try { await app.loadGraphData(structuredClone(detail.workflow), true, true, detail.name); }
        catch (error) { this.message(error.message, true); }
      }));
    }
    container.append(actions);
    return container;
  }

  async restore(detail, groups) {
    const graph = rootGraph();
    try {
      const current = await currentSettings();
      if (graph !== rootGraph() || detail.path !== this.open || this.destroyed) return;
      const {count, skipped} = restoreSettings(graph, detail.settings, current, groups);
      this.message(`Restored ${count} control(s).` + (skipped.length ? " Skipped " + skipped.join(", ") : ""), !!skipped.length);
      await this.compare();
    } catch (error) { this.message(error.message, true); }
  }

  destroy() {
    this.destroyed = true;
    clearTimeout(this.refreshTimer);
    clearTimeout(this.filterTimer);
    clearTimeout(this.sliceTimer);
    this.sliceRequest++;
    api.removeEventListener("executed", this.onExecuted);
    this.audio.pause();
    this.audio.removeAttribute("src");
    releaseStrip(this.root); this.root.remove();
  }
}

app.registerExtension({
  name: "bno84.AceMusicSongHistory",
  nodeCreated(node) {
    if (node.comfyClass !== NODE) return;
    const panel = new SongHistoryPanel(node);
    node.aceMusicSongHistory = panel;
    const removed = node.onRemoved;
    node.onRemoved = function (...args) { panel.destroy(); return removed?.apply(this, args); };
  },
});
