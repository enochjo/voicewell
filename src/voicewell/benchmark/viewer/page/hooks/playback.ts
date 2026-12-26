import { recordingAt, sessionAt } from "../session_clock";
import type { ViewedClip } from "../viewed_run";
import type { ViewerPhone } from "../viewer_file";

type Time =
  | { readonly by: "recording"; readonly phone: ViewerPhone }
  | { readonly by: "holding"; readonly at: number }
  | { readonly by: "silence"; readonly from: number; readonly startedAt: number };

export interface Played {
  readonly moment: number;
  readonly playing: boolean;
  readonly heard: ViewerPhone;
}

const MS_PER_SECOND = 1000;

export class Playback {
  readonly #recording = new Audio();
  readonly #clip: ViewedClip;
  readonly #end: number;
  #heard: ViewerPhone;
  #loaded: ViewerPhone | null = null;
  #time: Time;

  constructor(clip: ViewedClip, { end, first }: { readonly end: number; readonly first: number }) {
    this.#clip = clip;
    this.#end = end;
    this.#time = { by: "holding", at: first };
    this.#heard = clip.phones[0];
    this.#recording.addEventListener("loadedmetadata", () => {
      this.#loaded = this.#heard;
      if (this.#time.by === "holding") {
        this.#givenToRecording(this.#time.at);
      }
    });
    this.#load(this.#heard);
  }

  played(): Played {
    return { moment: this.#now(), playing: this.#isPlaying(), heard: this.#heard };
  }

  follow(): Played {
    if (this.#time.by === "silence" && this.#givenToRecording(this.#now())) {
      this.#recording.play().catch((refused: DOMException) => {
        if (refused.name !== "AbortError") {
          throw refused;
        }
      });
    }
    return this.played();
  }

  toggle(): void {
    if (!this.#isPlaying()) {
      this.#runOn(this.#now());
    } else if (this.#time.by === "recording") {
      this.#recording.pause();
    } else {
      this.#time = { by: "holding", at: this.#now() };
    }
  }

  seek(session: number): void {
    this.#recording.pause();
    if (!this.#givenToRecording(session)) {
      this.#time = { by: "holding", at: session };
    }
  }

  hear(phone: ViewerPhone): void {
    const from = this.#now();
    const wasPlaying = this.#isPlaying();
    this.#recording.pause();
    this.#time = { by: "holding", at: from };
    if (wasPlaying) {
      this.#runOn(from);
    }
    this.#load(phone);
  }

  stop(): void {
    this.#recording.pause();
  }

  #load(phone: ViewerPhone): void {
    this.#heard = phone;
    this.#loaded = null;
    this.#recording.src = `/recordings/${this.#clip.name}/${phone.name}`;
  }

  #now(): number {
    const time = this.#time;
    switch (time.by) {
      case "holding":
        return time.at;
      case "silence":
        return time.from + (performance.now() - time.startedAt) / MS_PER_SECOND;
      case "recording":
        return this.#recording.ended ? this.#end : sessionAt(time.phone, this.#recording.currentTime);
    }
  }

  #isPlaying(): boolean {
    return this.#time.by === "silence" || !this.#recording.paused;
  }

  #runOn(from: number): void {
    this.#time = { by: "silence", from: from >= this.#end ? 0 : from, startedAt: performance.now() };
  }

  #givenToRecording(session: number): boolean {
    const phone = this.#loaded;
    if (phone === null || recordingAt(phone, session) < 0) {
      return false;
    }
    this.#time = { by: "recording", phone };
    this.#recording.currentTime = recordingAt(phone, session);
    return true;
  }
}
