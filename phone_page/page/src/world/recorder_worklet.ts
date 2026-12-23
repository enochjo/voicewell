// The Phone recorder's audio worklet, which the browser runs beside the page, not in it: it hands on what the mic
// hears in stretches of 4096 samples, about a tenth of a second. Any size is heard alike; this one only spares the page
// a redraw for every 128 samples the browser hears at a time.

// What a worklet may use that TypeScript's DOM library leaves out, declared here so only the worklet sees it
// (https://webaudio.github.io/web-audio-api/#AudioWorkletGlobalScope).
declare abstract class AudioWorkletProcessor {
  readonly port: MessagePort;
  // Called with each input's channels, 128 samples each; while it returns true the browser keeps calling it.
  abstract process(inputs: readonly (readonly Float32Array[])[]): boolean;
}
declare function registerProcessor(name: string, processor: new () => AudioWorkletProcessor): void;

// The samples in each stretch handed on.
const STRETCH = 4096;

registerProcessor(
  "phone-recorder",
  class extends AudioWorkletProcessor {
    heard = new Float32Array(STRETCH);
    filled = 0;
    override process(inputs: readonly (readonly Float32Array[])[]): boolean {
      for (const sample of inputs[0]?.[0] ?? []) {
        this.heard[this.filled++] = sample;
        if (this.filled === this.heard.length) {
          this.port.postMessage(this.heard);
          this.heard = new Float32Array(this.heard.length);
          this.filled = 0;
        }
      }
      return true;
    }
  },
);

// A module, so the declarations above stay its own.
export {};
