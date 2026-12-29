import { MS_PER_SECOND } from "../look/token_values";

export const clock = {
  now: (): number => performance.now() / MS_PER_SECOND,
  momentWritten: (written: string): number => Date.parse(written),
  after(seconds: number, then: () => void): () => void {
    const waiting = setTimeout(then, seconds * MS_PER_SECOND);
    return () => clearTimeout(waiting);
  },
  every(seconds: number, then: () => void): () => void {
    const repeating = setInterval(then, seconds * MS_PER_SECOND);
    return () => clearInterval(repeating);
  },
  frames(then: (now: number) => void): () => void {
    let frame = requestAnimationFrame(function drawn(at) {
      frame = requestAnimationFrame(drawn);
      then(at / MS_PER_SECOND);
    });
    return () => cancelAnimationFrame(frame);
  },
} as const;
