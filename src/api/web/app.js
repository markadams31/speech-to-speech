const SAMPLE_RATE = 24000;

const statusEl = document.getElementById("status");
const micMeterEl = document.getElementById("micMeter");
const micLevelEl = document.getElementById("micLevel");
const pillEl = document.getElementById("pill");
const activityLogEl = document.getElementById("activityLog");
const btnStart = document.getElementById("btnStart");
const btnStop = document.getElementById("btnStop");
const btnClearLog = document.getElementById("btnClearLog");

const LOG_MAX_LINES = 40;
let logLines = [];
let micLevelSmooth = 0;

function setPill(mode, label) {
  if (!pillEl) return;
  pillEl.textContent = label;
  pillEl.classList.remove("pill-idle", "pill-live", "pill-error");
  if (mode === "live") pillEl.classList.add("pill-live");
  else if (mode === "error") pillEl.classList.add("pill-error");
  else pillEl.classList.add("pill-idle");
}

function setMicLevel(rms01) {
  if (!micLevelEl) return;
  const v = Math.max(0, Math.min(1, rms01));
  micLevelEl.value = String(v);
}

function setStatus(text, tone = "neutral") {
  statusEl.textContent = text;

  const t = (text || "").toLowerCase();
  if (tone === "error" || t.includes("error") || t.includes("denied") || t.includes("missing")) {
    setPill("error", "Needs attention");
    return;
  }
  if (
    tone === "live" ||
    t.includes("connected") ||
    t.includes("speak") ||
    t.startsWith("vad:") ||
    t.includes("streaming")
  ) {
    setPill("live", "Live");
    return;
  }
  if (
    tone === "neutral" &&
    (t.includes("requesting microphone") || t.includes("connecting") || t.includes("checking"))
  ) {
    setPill("idle", "Setting up");
    return;
  }
  if (t.includes("stopping") || t.includes("idle") || t.includes("disconnected")) {
    setPill("idle", "Idle");
    return;
  }
  setPill("idle", "Working…");
}

function logAppend(line) {
  const t = new Date().toISOString().slice(11, 23);
  logLines.push(`[${t}] ${line}`);
  if (logLines.length > LOG_MAX_LINES) {
    logLines = logLines.slice(-LOG_MAX_LINES);
  }
  activityLogEl.textContent = logLines.join("\n");
  activityLogEl.scrollTop = activityLogEl.scrollHeight;
}

function summarizeMessage(msg) {
  const t = msg.type || "?";
  if (t === "error" && msg.error) {
    return `${t}: ${msg.error.code || ""} ${msg.error.message || JSON.stringify(msg.error)}`;
  }
  if (t === "client.error") {
    return `${t}: ${msg.message || ""}`;
  }
  if (t === "client.status") {
    return `${t}: ${msg.detail || ""}`;
  }
  if (t === "response.audio_transcript.delta" && typeof msg.delta === "string") {
    return `${t}: ${msg.delta.slice(0, 160)}`;
  }
  const d = msg.delta;
  if (typeof d === "string" && d.length > 80) {
    return `${t} (delta len=${d.length})`;
  }
  try {
    return `${t} ${JSON.stringify(msg).slice(0, 200)}`;
  } catch {
    return t;
  }
}

/** Pull base64 PCM chunk from Realtime / Voice Live audio delta events (not transcripts). */
function extractAudioDeltaBase64(msg) {
  if (typeof msg.delta !== "string" || !msg.delta) {
    return null;
  }
  const t = msg.type || "";
  if (t === "response.audio_transcript.delta" || t === "response.audio_transcript.done") {
    return null;
  }
  if (t === "response.audio.delta" || t === "response.output_audio.delta") {
    return msg.delta;
  }
  return null;
}

function resampleLinear(input, inputRate, outputRate) {
  if (inputRate === outputRate) {
    return input;
  }
  const ratio = inputRate / outputRate;
  const outLength = Math.floor(input.length / ratio);
  const out = new Float32Array(outLength);
  for (let i = 0; i < outLength; i++) {
    const src = i * ratio;
    const i0 = Math.floor(src);
    const i1 = Math.min(i0 + 1, input.length - 1);
    const t = src - i0;
    out[i] = input[i0] * (1 - t) + input[i1] * t;
  }
  return out;
}

function floatToPcm16(float32) {
  const buf = new ArrayBuffer(float32.length * 2);
  const view = new DataView(buf);
  for (let i = 0; i < float32.length; i++) {
    let s = Math.max(-1, Math.min(1, float32[i]));
    view.setInt16(i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Int16Array(buf);
}

function pcm16ToFloat32(int16) {
  const out = new Float32Array(int16.length);
  for (let i = 0; i < int16.length; i++) {
    out[i] = int16[i] / 32768;
  }
  return out;
}

function buildWsUrl() {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws/voice-live`;
}

function rmsFloat32(buf) {
  if (!buf || buf.length === 0) return 0;
  let sum = 0;
  for (let i = 0; i < buf.length; i++) {
    const x = buf[i];
    sum += x * x;
  }
  return Math.sqrt(sum / buf.length);
}

class AudioPlayback {
  constructor() {
    this.ctx = new AudioContext({ sampleRate: SAMPLE_RATE });
    this.nextTime = 0;
  }

  enqueuePcm16Base64(b64) {
    let binary;
    try {
      binary = atob(b64);
    } catch {
      logAppend("playback: invalid base64 in audio delta");
      return;
    }
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) {
      bytes[i] = binary.charCodeAt(i);
    }
    const pcm = new Int16Array(bytes.buffer);
    const floats = pcm16ToFloat32(pcm);
    const buffer = this.ctx.createBuffer(1, floats.length, SAMPLE_RATE);
    buffer.getChannelData(0).set(floats);

    const src = this.ctx.createBufferSource();
    src.buffer = buffer;
    src.connect(this.ctx.destination);

    const now = this.ctx.currentTime;
    if (this.nextTime < now) {
      this.nextTime = now;
    }
    src.start(this.nextTime);
    this.nextTime += buffer.duration;
  }

  async resume() {
    if (this.ctx.state === "suspended") {
      await this.ctx.resume();
    }
  }

  close() {
    return this.ctx.close();
  }
}

let mediaStream = null;
let inputCtx = null;
let processor = null;
let sourceNode = null;
let gainZero = null;
let ws = null;
let playback = null;
let micBytesSent = 0;
let sawFirstAudioDelta = false;
let wsCloseIsIntentional = false;

function waitForWebSocketOpen(socket) {
  return new Promise((resolve, reject) => {
    socket.addEventListener("open", () => resolve(), { once: true });
    socket.addEventListener(
      "error",
      () => reject(new Error("WebSocket failed to connect")),
      { once: true },
    );
  });
}

async function start() {
  let openedWs = null;

  btnStart.disabled = true;
  btnStart.setAttribute("aria-busy", "true");
  try {
    try {
      const cfgResp = await fetch("/config");
      if (!cfgResp.ok) {
        throw new Error(`Failed to read /config (HTTP ${cfgResp.status})`);
      }
      const cfg = await cfgResp.json();
      if (!cfg.voiceLiveConfigured) {
        setStatus(
          "Server isn’t configured for Voice Live yet (set VOICE_LIVE_WS_ENDPOINT + FOUNDRY_API_KEY).",
          "error",
        );
        logAppend("client: /config says voiceLiveConfigured=false");
        return;
      }
    } catch (e) {
      setStatus(`Couldn’t read server configuration. ${String(e)}`, "error");
      return;
    }

    micBytesSent = 0;
    sawFirstAudioDelta = false;
    micLevelSmooth = 0;
    setMicLevel(0);
    logLines = [];
    activityLogEl.textContent = "";
    micMeterEl.textContent = "";
    setStatus("Requesting microphone…");
    mediaStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
      },
      video: false,
    });

    playback = new AudioPlayback();
    await playback.resume();

    setStatus("Connecting…");
    wsCloseIsIntentional = false;
    openedWs = new WebSocket(buildWsUrl());
    openedWs.binaryType = "arraybuffer";
    ws = openedWs;

    openedWs.onmessage = (ev) => {
      if (typeof ev.data !== "string") {
        logAppend("(non-text WebSocket frame from server)");
        return;
      }
      let msg;
      try {
        msg = JSON.parse(ev.data);
      } catch {
        logAppend(`(non-JSON text, len=${ev.data.length})`);
        return;
      }

      if (msg.type === "client.status") {
        setStatus(msg.detail || "Working…", "neutral");
        logAppend(summarizeMessage(msg));
        return;
      }

      logAppend(summarizeMessage(msg));

      if (msg.type === "error" && msg.error) {
        setStatus(`Voice Live error: ${msg.error.message || msg.error.code || "unknown"}`, "error");
        return;
      }
      if (msg.type === "client.error") {
        setStatus(`Error: ${msg.message ?? JSON.stringify(msg)}`, "error");
        return;
      }

      const audioB64 = extractAudioDeltaBase64(msg);
      if (audioB64) {
        if (!sawFirstAudioDelta) {
          sawFirstAudioDelta = true;
          logAppend("First audio delta — playing PCM16.");
        }
        playback.enqueuePcm16Base64(audioB64);
      }

      if (msg.type === "response.audio_transcript.delta" && typeof msg.delta === "string") {
        micMeterEl.textContent = `Assistant (text): ${msg.delta}`;
      }

      if (
        msg.type === "input_audio_buffer.speech_started" ||
        msg.type === "input_audio_buffer.speech_stopped" ||
        msg.type === "input_audio_buffer.committed"
      ) {
        setStatus(`VAD: ${msg.type.replace("input_audio_buffer.", "")}`, "live");
      }
    };

    openedWs.onerror = () => setStatus("WebSocket error.", "error");
    openedWs.onclose = () => {
      if (wsCloseIsIntentional) {
        return;
      }
      setStatus("Disconnected unexpectedly — check the Activity log for details.", "error");
    };

    await waitForWebSocketOpen(openedWs);
    setStatus("Connected — speak into the microphone.", "live");
    logAppend("websocket: open");

    inputCtx = new AudioContext();
    const trackSource = inputCtx.createMediaStreamSource(mediaStream);
    processor = inputCtx.createScriptProcessor(4096, 1, 1);

    let micFrames = 0;
    processor.onaudioprocess = (e) => {
      if (!ws || ws.readyState !== WebSocket.OPEN) {
        return;
      }
      const input = e.inputBuffer.getChannelData(0);
      const resampled = resampleLinear(input, inputCtx.sampleRate, SAMPLE_RATE);
      const rms = rmsFloat32(resampled);
      // Map RMS-ish levels into a pleasant meter range (speech is rarely "full scale").
      const inst = Math.min(1, rms * 4.2);
      micLevelSmooth = micLevelSmooth * 0.88 + inst * 0.12;
      setMicLevel(micLevelSmooth);

      const pcm = floatToPcm16(resampled);
      ws.send(pcm.buffer);
      micBytesSent += pcm.byteLength;
      micFrames += 1;
      if (micFrames % 25 === 0) {
        micMeterEl.textContent = `Streaming: ~${(micBytesSent / 1024).toFixed(0)} KB sent to the server`;
      }
    };

    gainZero = inputCtx.createGain();
    gainZero.gain.value = 0;

    trackSource.connect(processor);
    processor.connect(gainZero);
    gainZero.connect(inputCtx.destination);

    sourceNode = trackSource;

    btnStart.disabled = true;
    btnStop.disabled = false;
  } catch (e) {
    const name = e && e.name ? String(e.name) : "";
    if (name === "NotAllowedError") {
      setStatus("Microphone permission was blocked. Allow the mic for this site and try again.", "error");
    } else if (name === "NotFoundError") {
      setStatus("No microphone found. Plug one in (or enable it) and try again.", "error");
    } else {
      setStatus(String(e), "error");
    }
    if (openedWs && openedWs.readyState === WebSocket.OPEN) {
      openedWs.close();
    }
    ws = null;
    if (mediaStream) {
      mediaStream.getTracks().forEach((t) => t.stop());
      mediaStream = null;
    }
    if (playback) {
      await playback.close();
      playback = null;
    }
  } finally {
    btnStart.removeAttribute("aria-busy");
    // If we didn't successfully enter the streaming state, re-enable Start.
    if (!ws) {
      btnStart.disabled = false;
    }
  }
}

async function stop() {
  btnStart.disabled = false;
  btnStop.disabled = true;
  setStatus("Stopping…");
  micMeterEl.textContent = "";
  micLevelSmooth = 0;
  setMicLevel(0);

  if (ws) {
    wsCloseIsIntentional = true;
    ws.close();
    ws = null;
  }

  if (processor) {
    processor.disconnect();
    processor.onaudioprocess = null;
    processor = null;
  }
  if (gainZero) {
    gainZero.disconnect();
    gainZero = null;
  }
  if (sourceNode) {
    sourceNode.disconnect();
    sourceNode = null;
  }
  if (inputCtx) {
    await inputCtx.close();
    inputCtx = null;
  }
  if (mediaStream) {
    mediaStream.getTracks().forEach((t) => t.stop());
    mediaStream = null;
  }
  if (playback) {
    await playback.close();
    playback = null;
  }

  setStatus("Idle");
}

btnStart.addEventListener("click", () => start().catch((e) => setStatus(String(e))));
btnStop.addEventListener("click", () => stop().catch((e) => setStatus(String(e))));

if (btnClearLog) {
  btnClearLog.addEventListener("click", () => {
    logLines = [];
    activityLogEl.textContent = "";
  });
}

// Initial UI state
setPill("idle", "Idle");
