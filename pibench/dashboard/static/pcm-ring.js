// Bounded playback buffer for the browser audio stream: interleaved stereo S16 in, two float
// channels out. Loaded three ways, hence the globalThis export: as a classic <script> (the
// ScriptProcessor fallback runs it on the main thread), imported by pcm-worklet.js inside the
// AudioWorkletGlobalScope, and require()d by the node-run unit test.
//
// Latency bound (frames are L/R pairs at the stream rate):
//   * playback starts, and restarts after an underrun, only once `target` frames are buffered;
//   * a push that would take the fill past `max` first discards the OLDEST audio down to
//     `target` (one audible skip, counted in overruns / droppedFrames) -- network jitter or a
//     slower output clock can therefore never grow the delay past `max` frames;
//   * a pull with too little buffered plays what there is, pads with silence, counts one
//     underrun and goes back to waiting for `target` frames (silence meanwhile, not counted).
(function (root) {
  "use strict";

  class PcmRing {
    constructor(opts) {
      const o = opts || {};
      this.target = o.target || 7200;             // 150 ms at 48 kHz
      this.max = Math.max(o.max || 24000, this.target);   // 500 ms
      this.buf = new Int16Array(this.max * 2);
      this.r = 0;                                 // read index, in frames
      this.n = 0;                                 // frames buffered
      this.primed = false;
      this.underruns = 0;
      this.overruns = 0;
      this.droppedFrames = 0;
      this.pushedFrames = 0;
      this.playedFrames = 0;
    }

    // pcm: Int16Array, interleaved L R L R ... (an odd trailing sample is ignored)
    push(pcm) {
      let frames = pcm.length >> 1;
      let skip = 0;                               // frames of `pcm` not stored
      this.pushedFrames += frames;
      if (this.n + frames > this.max) {
        let excess = this.n + frames - this.target;
        const old = Math.min(this.n, excess);
        this.r = (this.r + old) % this.max;
        this.n -= old;
        excess -= old;
        if (excess > 0) { skip = excess; frames -= excess; }    // a push larger than target
        this.overruns += 1;
        this.droppedFrames += old + skip;
      }
      let w = (this.r + this.n) % this.max;
      for (let i = skip * 2, end = (skip + frames) * 2; i < end; i += 2) {
        this.buf[w * 2] = pcm[i];
        this.buf[w * 2 + 1] = pcm[i + 1];
        w = w + 1 === this.max ? 0 : w + 1;
      }
      this.n += frames;
    }

    // Fill left/right (Float32Array, same length). -> frames of real audio written.
    pull(left, right) {
      const len = left.length;
      if (!this.primed) {
        if (this.n < this.target) { left.fill(0); right.fill(0); return 0; }
        this.primed = true;
      }
      const k = Math.min(len, this.n);
      let r = this.r;
      for (let i = 0; i < k; i++) {
        left[i] = this.buf[r * 2] / 32768;
        right[i] = this.buf[r * 2 + 1] / 32768;
        r = r + 1 === this.max ? 0 : r + 1;
      }
      this.r = r;
      this.n -= k;
      this.playedFrames += k;
      if (k < len) {
        left.fill(0, k);
        right.fill(0, k);
        this.underruns += 1;
        this.primed = false;
      }
      return k;
    }

    stats() {
      return { buffered: this.n, primed: this.primed, underruns: this.underruns,
               overruns: this.overruns, droppedFrames: this.droppedFrames,
               pushedFrames: this.pushedFrames, playedFrames: this.playedFrames };
    }
  }

  root.PcmRing = PcmRing;
  if (typeof module !== "undefined" && module.exports) module.exports = { PcmRing };
})(typeof globalThis !== "undefined" ? globalThis : this);
