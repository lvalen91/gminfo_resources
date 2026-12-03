// AudioWorklet side of the browser audio stream (used when the page is a secure context:
// https or http://localhost / 127.0.0.1; over plain http on a LAN address the browser exposes
// no audioWorklet and app.js falls back to a ScriptProcessorNode with the same PcmRing).
// Main thread posts ArrayBuffers of interleaved S16_LE stereo; this posts PcmRing.stats() back
// about twice a second.
import "./pcm-ring.js";

class PcmPlayer extends AudioWorkletProcessor {
  constructor(options) {
    super();
    this.ring = new globalThis.PcmRing((options && options.processorOptions) || {});
    this.sinceStats = 0;
    this.port.onmessage = (e) => {
      if (e.data instanceof ArrayBuffer) this.ring.push(new Int16Array(e.data));
    };
  }

  process(inputs, outputs) {
    const out = outputs[0];
    if (out.length >= 2) this.ring.pull(out[0], out[1]);
    else if (out.length === 1) this.ring.pull(out[0], new Float32Array(out[0].length));
    this.sinceStats += out[0] ? out[0].length : 128;
    if (this.sinceStats >= sampleRate / 2) {
      this.sinceStats = 0;
      this.port.postMessage(this.ring.stats());
    }
    return true;
  }
}

registerProcessor("pcm-player", PcmPlayer);
