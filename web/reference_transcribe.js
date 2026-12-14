// Submit a self-contained SheetSage2 job through ComfyUI's normal queue.


function isLink(value) {
  return Array.isArray(value) && value.length === 2 && typeof value[0] === "string" && Number.isInteger(value[1]);
}

export function referenceExecutionId(root, node) {
  const matches = [];
  function visit(graph, prefix, seen) {
    if (seen.has(graph)) return;
    const next = new Set(seen).add(graph);
    for (const candidate of graph._nodes ?? []) {
      const id = prefix + candidate.id;
      if (candidate === node) matches.push(id);
      if (candidate.subgraph) visit(candidate.subgraph, id + ":", next);
    }
  }
  visit(root, "", new Set());
  if (matches.length !== 1) throw new Error("Cannot identify this reference input in the workflow.");
  return matches[0];
}

export function buildTranscriptionPrompt(prompt, referenceId, audio) {
  const inputs = prompt[referenceId]?.inputs;
  const model = inputs?.audio_encoder;
  if (!isLink(model)) throw new Error("Connect a SheetSage2 audio encoder first.");
  const mode = inputs.transcription_mode ?? "full";
  const output = {}, visiting = new Set();
  function copyDependency(value) {
    if (!isLink(value)) return;
    const id = value[0];
    if (output[id]) return;
    if (id === referenceId || visiting.has(id)) throw new Error("The transcription settings contain a cycle.");
    const node = prompt[id];
    if (!node) throw new Error(`Missing transcription input: ${id}.`);
    visiting.add(id);
    for (const input of Object.values(node.inputs)) copyDependency(input);
    output[id] = structuredClone(node);
    visiting.delete(id);
  }
  // Only explicit settings and their dependencies belong in this job.
  for (const value of [model, mode]) copyDependency(value);
  const prefix = `ace_transcription_${referenceId.replaceAll(":", "_")}`;
  const audioId = prefix + "_audio", sinkId = prefix + "_result";
  if (prompt[audioId] || prompt[sinkId]) throw new Error("The transcription job ID is already in use.");
  output[audioId] = { class_type: "LoadAudio", inputs: { audio } };
  output[referenceId] = { class_type: "SheetSage2AudioToABC", inputs: {
    audio: [audioId, 0], audio_encoder: model, mode,
  } };
  output[sinkId] = { class_type: "PreviewAny", inputs: { source: [referenceId, 0] } };
  return { output, sinkId };
}

export function transcriptionError(error) {
  const response = error?.response ?? error;
  const details = Object.values(response?.node_errors ?? {}).flatMap((node) =>
    (node.errors ?? []).map((item) => item.details || item.message)).filter(Boolean);
  return details.join("; ") || response?.exception_message || response?.error?.message || error?.message || "Transcription failed.";
}

function scoreFrom(output) {
  const text = typeof output?.text === "string" ? output.text : output?.text?.length === 1 ? output.text[0] : undefined;
  if (typeof text !== "string" || !text.trim()) throw new Error("SheetSage2 returned no ABC score.");
  return text;
}

export function queueTranscription(api, { output, sinkId, workflow }, onStatus = () => {}, { pollInterval = 2000 } = {}) {
  // seen: ComfyUI's history or queue listed the job. Hosts that run jobs elsewhere, such as
  // Comfy on Civitai, list neither, so only the job's own events can end it there.
  let promptId, done = false, cancelled = false, timer, checking = false, missing = 0, seen = false, result;
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  const listeners = new Map(), buffered = [];
  function finish(error, text) {
    if (done) return;
    done = true;
    clearInterval(timer);
    for (const [name, listener] of listeners) api.removeEventListener(name, listener);
    if (error) reject(error);
    else resolve(text);
  }
  async function history() {
    const response = await api.fetchApi(`/history/${encodeURIComponent(promptId)}`);
    if (!response.ok) throw new Error(`Cannot read transcription status (${response.status}).`);
    return (await response.json())[promptId];
  }
  function readHistory(entry) {
    if (!entry) return false;
    seen = true;
    if (entry.status?.status_str === "error") {
      const failure = entry.status.messages?.find(([name]) => name === "execution_error" || name === "execution_interrupted");
      finish(new Error(failure ? transcriptionError(failure[1]) : "Transcription was interrupted."));
    } else if (entry.outputs?.[sinkId]) {
      try { finish(null, scoreFrom(entry.outputs[sinkId])); }
      catch (error) { finish(error); }
    } else if (entry.status?.completed) finish(new Error("Transcription finished without an ABC score."));
    else return false;
    return true;
  }
  async function refresh() {
    if (done || !promptId || checking || cancelled) return;
    checking = true;
    try {
      if (readHistory(await history()) || done) return;
      const response = await api.fetchApi("/queue");
      if (!response.ok) return;
      const queue = await response.json();
      if ((queue.queue_running ?? []).some((entry) => entry[1] === promptId)) {
        seen = true; missing = 0; onStatus("Transcribing audio…");
      } else if ((queue.queue_pending ?? []).some((entry) => entry[1] === promptId)) {
        seen = true; missing = 0; onStatus("Transcription queued…");
      } else if (seen && ++missing >= 2 && !readHistory(await history())) {
        finish(new Error("Transcription is no longer in the queue."));
      }
    } catch { if (!done) onStatus("Waiting for ComfyUI…"); }
    finally { checking = false; }
  }
  function event(name, data) {
    if (done) return;
    if (!promptId) { buffered.push([name, data]); return; }
    if (data.prompt_id !== promptId) return;
    if (name === "execution_error" || name === "execution_interrupted") {
      finish(new Error(name === "execution_interrupted" ? "Transcription was interrupted." : transcriptionError(data)));
    } else if (name === "execution_start") onStatus("Transcribing audio…");
    else if (name === "executed" && data.node === sinkId) result = data.output;
    else if (name === "execution_success") {
      if (result) {
        try { finish(null, scoreFrom(result)); }
        catch (error) { finish(error); }
      } else void (async () => {
        // The result normally arrives as an executed event; history is only a fallback.
        try { if (readHistory(await history())) return; } catch { /* no history on this host */ }
        finish(new Error("Transcription finished without an ABC score."));
      })();
    }
  }
  for (const name of ["execution_start", "executed", "execution_success", "execution_error", "execution_interrupted"]) {
    const listener = (e) => event(name, e.detail ?? {});
    listeners.set(name, listener); api.addEventListener(name, listener);
  }
  const submitted = (async () => {
    onStatus("Queueing transcription…");
    try {
      const response = await api.queuePrompt(0, { output, ...(workflow ? { workflow } : {}) });
      if (!response?.prompt_id) throw new Error("ComfyUI did not return a transcription job ID.");
      promptId = response.prompt_id;
      if (cancelled || done) return;
      onStatus("Transcription queued…");
      for (const [name, data] of buffered.splice(0)) event(name, data);
      if (!done) { timer = setInterval(refresh, pollInterval); void refresh(); }
    } catch (error) { finish(new Error(transcriptionError(error))); }
  })();
  async function cancel() {
    if (done) return;
    cancelled = true;
    onStatus("Cancelling transcription…");
    await submitted;
    if (done) return;
    try {
      for (const [path, body] of [["/queue", { delete: [promptId] }], ["/interrupt", { prompt_id: promptId }]]) {
        const response = await api.fetchApi(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
        if (!response.ok) throw new Error(`Could not cancel transcription (${response.status}).`);
      }
      finish(new Error("Transcription cancelled."));
    } catch (error) { finish(new Error(transcriptionError(error))); }
  }
  return { promise, cancel };
}
