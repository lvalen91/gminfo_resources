// pibench dashboard -- plain JS, no framework. Every button carries data-call="METHOD /path";
// data-body names a BODIES function, data-out the <pre> for the reply, data-after a renderer.
// Destructive buttons (.danger) are disabled until armed in-page; ONLY they ever send confirm.
"use strict";

const $ = (id) => document.getElementById(id);
const val = (id) => { const e = $(id); return e ? e.value.trim() : ""; };
const num = (id) => { const v = val(id); return v === "" ? null : Number(v); };
const ARM_TIMEOUT_MS = 20000;

async function api(method, path, body) {
  const opt = { method, headers: {} };
  if (body !== undefined && method !== "GET") {
    opt.headers["Content-Type"] = "application/json";
    opt.body = JSON.stringify(body);
  }
  let res, data;
  try {
    res = await fetch(path, opt);
  } catch (e) {
    return { ok: false, error: "dashboard unreachable: " + e };
  }
  try { data = await res.json(); } catch (e) { data = { ok: false, error: "HTTP " + res.status }; }
  if (!res.ok && data && data.ok === undefined) data = { ok: false, http: res.status, ...data };
  return data;
}

// Plain-text summary instead of a raw JSON dump: "OK" / "FAILED: <why>", then only the
// scalar top-level fields, one per line; nested objects/arrays collapse to a count so one
// response never floods the box with structure the owner has to parse by eye.
function summarize(body) {
  if (body === null || body === undefined) return "(no response)";
  if (typeof body !== "object") return String(body);
  const lines = [];
  if (body.ok === true) lines.push("OK");
  else if (body.ok === false) lines.push("FAILED" + (body.error ? ": " + body.error : ""));
  for (const [k, v] of Object.entries(body)) {
    if (k === "ok" || k === "error") continue;
    if (v === null || v === undefined) continue;
    if (Array.isArray(v)) { lines.push(`${k}: ${v.length} item(s)`); continue; }
    if (typeof v === "object") {
      const scalars = Object.entries(v).filter(([, vv]) => vv !== null && typeof vv !== "object");
      if (scalars.length && Object.keys(v).length <= 8) {
        lines.push(`${k}: ` + scalars.map(([kk, vv]) => `${kk}=${vv}`).join(", "));
      } else {
        lines.push(`${k}: {${Object.keys(v).length} field(s)}`);
      }
      continue;
    }
    lines.push(`${k}: ${v}`);
  }
  return lines.join("\n") || "(empty)";
}
function show(outId, data) {
  const el = $(outId);
  if (!el) return;
  const body = data && data.ok === true && data.result !== undefined ? data.result : data;
  el.textContent = summarize(body);
  const failed = !data || data.ok === false || (body && body.ok === false);
  el.classList.toggle("err", !!failed);
}

// ----- request bodies ---------------------------------------------------------------------
const clean = (o) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== null && v !== ""));
const BODIES = {
  energize: () => clean({ wake: $("en-wake").checked, duration: num("en-duration") }),
  wake: () => clean({ duration: num("en-duration") || 40 }),
  arOn: () => ({ enabled: true }),
  arOff: () => ({ enabled: false }),
  powerRepeat: () => clean({ mode: val("pm-mode"), period: num("pm-period") }),
  timeSet: () => clean({ utc: val("ts-utc"), local: val("ts-local") }),
  door: () => ({ state: val("door-state") }),
  cosend: () => ({ id: val("cs-id"), data: val("cs-data"), ext: $("cs-ext").checked }),
  press: () => clean({ dwell: num("swc-dwell") }),
  holdReset: () => clean({ hold_s: num("swc-hold") }),
  calTarget: () => {
    const path = val("cal-path");
    const b = clean({ slots: val("cal-slots") });
    if (path) {
      const kind = document.querySelector("input[name=cal-path-kind]:checked").value;
      b[kind] = path;
    } else {
      b.upload_id = val("cal-target");
    }
    return b;
  },
  listen: () => clean({ positions: val("al-pos"), seconds: num("al-sec"), device: val("al-dev") }),
  snapshot: () => clean({ seconds: num("as-sec") }),
  analyze: () => clean({ capture: val("aa-cap"), buckets: num("aa-buckets") }),
  vlanUp: () => clean({ id: num("t1-vlan"), addr: val("t1-addr") }),
  vlanDown: () => ({ id: num("t1-vlan"), remove: $("t1-remove").checked }),
  capStart: () => clean({ seconds: num("cap-sec"), maxpkts: num("cap-max"), vlan: num("cap-vlan"),
                          filter: val("cap-filter") }),
  capStopAll: () => ({ all: true }),
  plugCycle: () => clean({ delay: num("plug-delay") }),
};

// ----- generic button wiring ----------------------------------------------------------------
async function runButton(btn) {
  const [method, path] = btn.dataset.call.split(" ");
  let body = btn.dataset.body ? BODIES[btn.dataset.body]() : (method === "GET" ? undefined : {});
  const isDanger = btn.classList.contains("danger");
  if (isDanger) {
    const wrap = btn.closest(".danger-wrap");
    if (!isArmed(wrap)) return;           // belt and braces: the button is disabled anyway
    body = { ...(body || {}), confirm: true };
    disarm(wrap);
  }
  btn.classList.add("busy");
  btn.disabled = true;
  const outId = btn.dataset.out;
  if (outId) { $(outId).textContent = method + " " + path + " ..."; $(outId).classList.remove("err"); }
  const data = await api(method, path, body);
  btn.classList.remove("busy");
  if (!isDanger) btn.disabled = false;
  if (outId) show(outId, data);
  if (btn.dataset.after && RENDER[btn.dataset.after]) RENDER[btn.dataset.after](data);
}

// ----- destructive arming: checkbox (+ typed phrase for the irreversible one) -------------
function isArmed(wrap) {
  const cb = wrap.querySelector("input.arm");
  const ph = wrap.querySelector("input.phrase");
  return cb.checked && (!ph || ph.value === wrap.dataset.phrase);
}
function syncArm(wrap) {
  const btn = wrap.querySelector("button.danger");
  const armed = isArmed(wrap);
  btn.disabled = !armed;
  btn.classList.toggle("armed", armed);
}
function disarm(wrap) {
  wrap.querySelector("input.arm").checked = false;
  const ph = wrap.querySelector("input.phrase");
  if (ph) ph.value = "";
  clearTimeout(wrap._t);
  syncArm(wrap);
}
function setupDanger(wrap) {
  const btn = wrap.querySelector("button.danger");
  const label = document.createElement("label");
  const cb = document.createElement("input");
  cb.type = "checkbox";
  cb.className = "arm";
  label.append(cb, " arm");
  wrap.insertBefore(label, btn);
  if (wrap.dataset.phrase) {
    const ph = document.createElement("input");
    ph.className = "phrase";
    ph.placeholder = "type " + wrap.dataset.phrase;
    ph.autocomplete = "off";
    ph.addEventListener("input", () => syncArm(wrap));
    wrap.insertBefore(ph, btn);
  }
  const desc = document.createElement("span");
  desc.className = "desc";
  desc.textContent = wrap.dataset.label || "";
  wrap.append(desc);
  cb.addEventListener("change", () => {
    clearTimeout(wrap._t);
    if (cb.checked) wrap._t = setTimeout(() => disarm(wrap), ARM_TIMEOUT_MS);
    syncArm(wrap);
  });
  syncArm(wrap);
}

// ----- renderers ----------------------------------------------------------------------------
function dot(label, state, value) {
  const cls = state === true ? "on" : state === false ? "off" : "unk";
  const v = value !== undefined && value !== null ? ` <span class="v">${esc(String(value))}</span>` : "";
  return `<span class="dot ${cls}">${esc(label)}${v}</span>`;
}
function esc(s) {
  return s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}
const extra = { listen: null, plug: null, browser: null };
// Marks a button's action as already matching current backend state (so clicking it again
// would be a no-op/restart, not a real change) -- the only other use of the one accent color.
function setLive(id, state) {
  const b = $(id);
  if (b) b.classList.toggle("live", !!state);
}

const RENDER = {
  renderStatus(data) {
    const dots = [];
    if (!data || data.ok !== true) {
      $("summary").textContent = "core: " + ((data && data.error) || "unreachable");
      dots.push(dot("core", false, "unreachable"));
      ["en-energize-btn", "en-deenergize-btn", "pm-start-btn", "pm-stop-btn"].forEach((id) => setLive(id, false));
    } else {
      const r = data.result || {};
      const lc = r.lifecycle || {};
      const st = r.state || {};
      const can = st.can || {};
      const pm = st.power_mode || {};
      const ts = st.timesync || {};
      const radio = st.radio || {};
      const dm = r.daemon || {};
      $("summary").textContent = r.summary || "";
      dots.push(dot("core", true));
      dots.push(dot("energized", lc.state === "energized", lc.state));
      dots.push(dot("radio responding", lc.radio_responding === undefined ? null : !!lc.radio_responding));
      dots.push(dot("keepalive", lc.keepalive === "running", lc.keepalive));
      dots.push(dot("CAN wire", can.wire === undefined ? null : can.wire === "ok", can.link_state));
      dots.push(dot("power repeat", !!pm.running, pm.running ? pm.mode : "off"));
      setLive("en-energize-btn", lc.state === "energized");
      setLive("en-deenergize-btn", lc.state !== "energized");
      setLive("pm-start-btn", !!pm.running && pm.mode === val("pm-mode"));
      setLive("pm-stop-btn", !pm.running);
      dots.push(dot("time sync", ts.advancing === undefined ? null : !!(ts.advancing && !ts.finished),
                    ts.utc || "off"));
      dots.push(dot("UART", radio.uart_resolved === undefined ? null : !!radio.uart_resolved));
      dots.push(dot("ELK active", !!radio.elk_active));
      if (dm.restart_unacknowledged) dots.push(`<span class="dot off">RESTART UNACKNOWLEDGED</span>`);
    }
    if (extra.listen !== null) dots.push(extra.listen);
    if (extra.browser !== null) dots.push(extra.browser);
    if (extra.plug !== null) dots.push(extra.plug);
    $("dots").innerHTML = dots.join("");
  },
  renderListen(data) {
    const r = data && data.ok ? data.result || {} : null;
    if (!r) {
      extra.listen = dot("AVB listen", null, "?"); $("avb-live").textContent = "";
      $("avb-handoff").textContent = "";
      setLive("al-start-btn", false); setLive("al-stop-btn", false);
      return;
    }
    const lis = r.listener || {};
    // jack <-> browser handoff (core avb.py): the jack listener is paused while a browser
    // stream runs and restored after it; one line, empty when there is nothing to say.
    const ho = r.handoff || {};
    const last = ho.last_restore || null;
    const paused = !!ho.jack_paused;
    $("avb-handoff").textContent = paused
      ? `jack auto-paused for browser audio (pos ${(ho.positions || []).join(",")}` +
        `${ho.device ? " -> " + ho.device : ""}); ` +
        (ho.restore_pending ? "resuming ..." : "resumes when the browser stream ends")
      : last && last.ok === false ? `jack auto-resume FAILED: ${last.error || "?"}`
      : last && last.restored && r.running && last.pid === lis.pid ? "jack auto-resumed after browser audio"
      : "";
    extra.listen = dot("AVB listen", !!r.running, paused ? "auto-paused" : lis.state || "idle");
    setLive("al-start-btn", !!r.running);
    setLive("al-stop-btn", !r.running);
    const s = lis.stats || {};
    const peaks = (s.peak || []).map((p, i) => `${i}:${p}`).join(" ");
    $("avb-live").textContent = r.running
      ? `listening ${lis.iface || ""} pos ${(lis.positions || []).join(",")} -> ${lis.device || ""} | ` +
        `${s.match_per_s ?? "?"} match/s, underruns ${s.underruns ?? "?"}, lost ${s.seq_lost ?? "?"}, ` +
        `peaks ${peaks} | up ${lis.duration_s ?? "?"}s`
      : `listener ${lis.state || "not started"}`;
  },
  renderPlug(data) {
    const r = data && data.ok ? data.result || {} : null;
    const on = r && (r.on === true || r.state === "on") ? true : r && (r.on === false || r.state === "off") ? false : null;
    extra.plug = dot("12V plug", on, r ? (r.state ?? r.on ?? "?") : "?");
    setLive("plug-on-btn", on === true);
  },
  fillModes(data) {
    const modes = data && data.ok ? (data.result.modes || data.result || []) : [];
    const sel = $("pm-mode");
    const cur = sel.value;
    sel.innerHTML = "";
    (Array.isArray(modes) ? modes : []).forEach((m) => {
      const o = document.createElement("option");
      o.value = m.name || m.mode;
      o.textContent = (m.name || m.mode) + (m.verified ? "" : " (unverified)");
      o.disabled = m.verified === false;
      sel.append(o);
    });
    sel.value = cur || "run";            // never preselect "off" by accident
    if (!sel.value && sel.options.length) sel.selectedIndex = 0;
  },
  fillUploads(data) {
    const ups = data && data.ok ? data.result.uploads || [] : [];
    const sel = $("cal-target");
    const cur = sel.value;
    sel.innerHTML = "";
    if (!ups.length) sel.innerHTML = "<option value=''>(no uploads)</option>";
    ups.forEach((u) => {
      const o = document.createElement("option");
      o.value = u.id;
      const when = new Date(u.uploaded * 1000).toLocaleString();
      o.textContent = `${u.kind}: ${u.name} [${(u.files || []).length} file(s)] ${when}`;
      sel.append(o);
    });
    if (cur) sel.value = cur;
  },
  renderCaptures(data) {
    const caps = data && data.ok ? data.result.captures || [] : [];
    const rows = caps.map((c) => `<tr><td>${esc(c.id)}</td><td>${esc(c.state)}</td><td>${esc(c.iface || "")}</td>` +
      `<td>${c.packets ?? ""}</td><td>${c.size_bytes ?? ""}</td><td>${c.duration_s ?? ""}</td>` +
      `<td>${c.running ? `<button onclick="stopCap('${esc(c.id)}')">stop</button>`
                       : `<a href="/api/t1/captures/${encodeURIComponent(c.id)}/download">download</a>`}</td></tr>`);
    $("cap-table").innerHTML = "<tr><th>id</th><th>state</th><th>iface</th><th>pkts</th><th>bytes</th><th>s</th><th></th></tr>" + rows.join("");
  },
  renderCaptureFiles(data) {
    const fl = data && data.ok ? data.result.files || [] : [];
    const rows = fl.map((f) => `<tr><td colspan="4">${esc(f.name)}</td><td>${f.size_bytes}</td>` +
      `<td>${new Date(f.mtime * 1000).toLocaleString()}</td>` +
      `<td><a href="/api/t1/capture-files/${encodeURIComponent(f.name)}">download</a></td></tr>`);
    $("cap-table").innerHTML = "<tr><th colspan='4'>file</th><th>bytes</th><th>modified</th><th></th></tr>" + rows.join("");
  },
};

async function stopCap(id) {
  show("t1-out", await api("POST", "/api/t1/capture/stop", { id }));
  RENDER.renderCaptures(await api("GET", "/api/t1/captures"));
}

// ----- calibration upload -------------------------------------------------------------------
async function uploadCal() {
  const f = $("cal-file").files[0];
  if (!f) { show("cal-out", { ok: false, error: "choose a file first" }); return; }
  const fd = new FormData();
  fd.append("upload", f, f.name);
  $("cal-out").textContent = "uploading " + f.name + " ...";
  let data;
  try {
    const res = await fetch("/api/cal/upload", { method: "POST", body: fd });
    data = await res.json();
  } catch (e) { data = { ok: false, error: String(e) }; }
  show("cal-out", data);
  RENDER.fillUploads(await api("GET", "/api/cal/uploads"));
  if (data.ok) {
    $("cal-target").value = data.result.id;
    $("cal-path").value = "";
    show("cal-out", await api("POST", "/api/cal/preview", { upload_id: data.result.id }));
  }
}
async function deleteUpload() {
  const id = val("cal-target");
  if (!id) return;
  show("cal-out", await api("DELETE", "/api/cal/uploads/" + encodeURIComponent(id)));
  RENDER.fillUploads(await api("GET", "/api/cal/uploads"));
}

// ----- UART log (polling; the core has no UART push topic) ----------------------------------
const UART_MAX_LINES = 5000;
let uartSeq = 0, uartBusy = false;
async function pollUart() {
  if (uartBusy || !$("uart-poll").checked) return;
  uartBusy = true;
  const data = await api("GET", `/api/uart/tail?n=${uartSeq ? 2000 : 500}&since=${uartSeq}`);
  uartBusy = false;
  if (!data || data.ok !== true) { $("uart-info").textContent = (data && data.error) || "error"; return; }
  const r = data.result || {};
  if (r.ok === false) { $("uart-info").textContent = r.error || "uart error"; return; }
  const lines = r.lines_tail || [];
  if (r.lines !== undefined && r.lines < uartSeq) uartSeq = 0;   // core restarted: ring reset
  const flt = val("uart-filter");
  const log = $("uart-log");
  const add = lines.filter((l) => !flt || l.line.includes(flt))
                   .map((l) => `${l.seq} ${l.line}`);
  if (lines.length) uartSeq = lines[lines.length - 1].seq;
  if (add.length) {
    log.textContent += (log.textContent ? "\n" : "") + add.join("\n");
    const all = log.textContent.split("\n");
    if (all.length > UART_MAX_LINES) log.textContent = all.slice(-UART_MAX_LINES).join("\n");
    if ($("uart-follow").checked) log.scrollTop = log.scrollHeight;
  }
  $("uart-info").textContent = `${r.device || "no device"} ${r.open ? "open" : "closed"} | ` +
    `lines ${r.lines ?? "?"} buffered ${r.buffered ?? "?"} | last seq ${uartSeq}`;
}

// ----- browser audio: /ws/avb/audio (S16_LE 48 kHz stereo) -> Web Audio ----------------------
// The WebSocket's lifetime is the stream's (the server starts the capture child on connect and
// stops it on close), so this is its own start/stop code instead of a data-call button.
// Playback: AudioWorkletNode (pcm-worklet.js) where the browser offers it -- only in a secure
// context (https or localhost) -- else a ScriptProcessorNode on the main thread. Both pull
// from a PcmRing (pcm-ring.js), which is what bounds the latency.
const BA_RATE = 48000;
const BA_RING = { target: 7200, max: 24000 };    // frames: start at 150 ms, never past 500 ms
const BA = { ws: null, ctx: null, node: null, ring: null, engine: "", pos: "", t0: 0, bytes: 0,
             chunks: 0, lastBytes: 0, lastChunks: 0, lastT: 0, rate: 0, cps: 0, ring_stats: null,
             srv: null, timer: null, state: "off", polls: 0 };

function renderBrowserAudio() {
  const on = BA.state === "playing";
  setLive("ab-start-btn", on);
  setLive("ab-stop-btn", BA.state === "off");
  extra.browser = BA.state === "off" ? null : dot("browser audio", on, BA.state);
  if (BA.state === "off") return;
  const st = BA.ring_stats || {};
  const ms = (f) => (f === undefined ? "?" : Math.round(f * 1000 / BA_RATE));
  const srv = BA.srv ? ` | Pi: ${BA.srv.fifo_bytes_per_s ?? "?"} B/s, dropped ${BA.srv.fifo_dropped ?? "?"}, ` +
                       `lost ${BA.srv.seq_lost ?? "?"}` : "";
  $("ab-live").textContent = `browser audio ${BA.state} pos ${BA.pos} via ${BA.engine} | ` +
    `${Math.round(BA.rate)} B/s, ${Math.round(BA.cps)} chunks/s, buffered ${ms(st.buffered)} ms, ` +
    `underruns ${st.underruns ?? "?"}, skips ${st.overruns ?? "?"} (${ms(st.droppedFrames)} ms)` +
    `${srv} | up ${Math.round((performance.now() - BA.t0) / 1000)}s`;
}

async function browserAudioTick() {
  const now = performance.now();
  const dt = (now - BA.lastT) / 1000;
  if (dt > 0) { BA.rate = (BA.bytes - BA.lastBytes) / dt; BA.cps = (BA.chunks - BA.lastChunks) / dt; }
  BA.lastT = now; BA.lastBytes = BA.bytes; BA.lastChunks = BA.chunks;
  if (BA.ring) BA.ring_stats = BA.ring.stats();          // ScriptProcessor: ring is local
  renderBrowserAudio();
  if (BA.polls++ % 3 === 0 && BA.state === "playing") {  // the capture child's own counters
    const d = await api("GET", "/api/avb/stream");
    const s = d && d.ok && d.result && d.result.stream ? d.result.stream.stats : null;
    if (BA.state === "playing") BA.srv = s;
  }
}

function browserAudioStop(why, failed) {
  const was = BA.state;
  if (was === "off") return;
  BA.state = "off";
  clearInterval(BA.timer);
  const ws = BA.ws;
  BA.ws = null;
  if (ws) { ws.onmessage = ws.onclose = ws.onerror = null; try { ws.close(1000); } catch (e) { /* closed */ } }
  if (BA.node) { try { BA.node.disconnect(); } catch (e) { /* gone */ } BA.node.onaudioprocess = null; }
  if (BA.ctx) BA.ctx.close().catch(() => {});
  const st = BA.ring_stats || {};
  const up = BA.t0 ? Math.round((performance.now() - BA.t0) / 1000) : 0;
  BA.node = BA.ctx = BA.ring = BA.srv = null;
  BA.t0 = 0;
  renderBrowserAudio();
  $("ab-live").textContent = "browser audio stopped";
  show("avb-out", failed
    ? { ok: false, error: why }
    : { ok: true, result: { browser_audio: "stopped", reason: why, played_s: up, bytes: BA.bytes,
                            underruns: st.underruns ?? 0, skips: st.overruns ?? 0 } });
}

async function browserAudioStart() {
  if (BA.state !== "off") return;
  const AC = window.AudioContext || window.webkitAudioContext;
  if (!AC || !window.WebSocket) {
    show("avb-out", { ok: false, error: "this browser has no Web Audio API / WebSocket" });
    return;
  }
  BA.state = "starting";
  BA.pos = val("ab-pos") || "0,1";
  BA.bytes = BA.chunks = BA.lastBytes = BA.lastChunks = BA.rate = BA.cps = BA.polls = 0;
  BA.ring_stats = BA.srv = null;
  BA.t0 = BA.lastT = performance.now();
  $("avb-out").textContent = "browser audio: starting ...";
  $("avb-out").classList.remove("err");
  renderBrowserAudio();
  try {
    // Created inside the click handler, so the browser's autoplay policy lets it run. 48 kHz
    // is the stream's rate: the context is asked for it so the samples need no resampling here.
    BA.ctx = new AC({ sampleRate: BA_RATE, latencyHint: "interactive" });
    if (BA.ctx.sampleRate !== BA_RATE) throw new Error(`audio context runs at ${BA.ctx.sampleRate} Hz, not ${BA_RATE}`);
    if (BA.ctx.audioWorklet && window.AudioWorkletNode) {
      try {
        await BA.ctx.audioWorklet.addModule("pcm-worklet.js");
        BA.node = new AudioWorkletNode(BA.ctx, "pcm-player", {
          numberOfInputs: 0, numberOfOutputs: 1, outputChannelCount: [2], processorOptions: BA_RING });
        BA.node.port.onmessage = (e) => { BA.ring_stats = e.data; };
        BA.engine = "AudioWorklet";
      } catch (e) { BA.node = null; }
    }
    if (BA.state !== "starting") return;                 // stopped while the module loaded
    if (!BA.node) {
      const ring = BA.ring = new PcmRing(BA_RING);
      BA.node = BA.ctx.createScriptProcessor(2048, 0, 2);
      BA.node.onaudioprocess = (e) => ring.pull(e.outputBuffer.getChannelData(0), e.outputBuffer.getChannelData(1));
      BA.engine = "ScriptProcessor";
    }
    BA.node.connect(BA.ctx.destination);
    await BA.ctx.resume();
  } catch (e) {
    browserAudioStop("audio setup failed: " + (e && e.message ? e.message : e), true);
    return;
  }
  if (BA.state !== "starting") return;
  const ws = BA.ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host +
                                   "/ws/avb/audio?positions=" + encodeURIComponent(BA.pos));
  ws.binaryType = "arraybuffer";
  let refusal = null;
  ws.onmessage = (e) => {
    if (typeof e.data === "string") {
      let m = null;
      try { m = JSON.parse(e.data); } catch (err) { return; }
      if (m.ok === false) { refusal = m.error || "refused"; return; }   // the close follows
      if (m.type === "hello") {
        BA.state = "playing";
        BA.pos = (m.positions || []).join(",");
        show("avb-out", { ok: true, result: { browser_audio: "playing", positions: BA.pos, engine: BA.engine,
                                              format: `${m.format} ${m.rate} Hz ${m.channels} ch`,
                                              chunk_bytes: m.chunk_bytes } });
        renderBrowserAudio();
      }
      return;
    }
    BA.bytes += e.data.byteLength;
    BA.chunks += 1;
    if (BA.ring) BA.ring.push(new Int16Array(e.data));
    else BA.node.port.postMessage(e.data, [e.data]);
  };
  ws.onclose = (e) => browserAudioStop(refusal || `stream closed (code ${e.code})`, true);
  BA.timer = setInterval(browserAudioTick, 1000);
}

// ----- periodic refresh ---------------------------------------------------------------------
async function refreshStatus() {
  if (!$("auto-refresh").checked) return;
  RENDER.renderListen(await api("GET", "/api/avb/listen"));
  RENDER.renderStatus(await api("GET", "/api/status"));
}

document.addEventListener("DOMContentLoaded", async () => {
  document.querySelectorAll(".danger-wrap").forEach(setupDanger);
  document.querySelectorAll("button[data-call]").forEach((b) => b.addEventListener("click", () => runButton(b)));
  $("cal-upload-btn").addEventListener("click", uploadCal);
  $("cal-delete-btn").addEventListener("click", deleteUpload);
  $("uart-clear").addEventListener("click", () => { $("uart-log").textContent = ""; });
  $("ab-start-btn").addEventListener("click", browserAudioStart);
  $("ab-stop-btn").addEventListener("click", () => browserAudioStop("stopped here"));
  renderBrowserAudio();
  RENDER.fillModes(await api("GET", "/api/power/modes"));
  RENDER.fillUploads(await api("GET", "/api/cal/uploads"));
  await refreshStatus();
  pollUart();
  setInterval(refreshStatus, 3000);
  setInterval(pollUart, 1500);
});
