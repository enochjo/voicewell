import { RECORDER_NAME } from "./recorder_name";

declare abstract class AudioWorkletProcessor {
  readonly port: MessagePort;
  abstract process(inputs: readonly (readonly Float32Array[])[]): boolean;
}
declare function registerProcessor(name: string, processor: new () => AudioWorkletProcessor): void;

const STRETCH = 4096;

registerProcessor(
  RECORDER_NAME,
  class extends AudioWorkletProcessor {
    heard = new Float32Array(STRETCH);
    filled = 0;
    override process(inputs: readonly (readonly Float32Array[])[]): boolean {
      for (const sample of inputs[0]?.[0] ?? []) {
        this.heard[this.filled] = sample;
        this.filled += 1;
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
