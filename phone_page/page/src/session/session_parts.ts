// The parts of a session that other parts follow, move or point at. Each wears a mark, so none is found by how it looks.
import type { Stands } from "../look/motion";

/** One such part. A `circle` is the place of the one beside the Bubble numbered so. */
type SessionPart = "invitation" | "conversation" | "problems" | "problem" | `circle ${number}`;

/** What the element that is `part` is given, for it to be found. */
export const markedAs = (part: SessionPart) => ({ "data-part": part });

/** `part` of `session` as now drawn, or null while it isn't. */
export function partIn(session: HTMLElement, part: SessionPart): HTMLElement | null {
  return session.querySelector(`[data-part="${part}"]`);
}

// Those that stand on their own down the session. Its ending is not among them, as it moves by itself.
const STANDING: readonly SessionPart[] = ["invitation", "conversation", "problem"];

/** Each part that stands on its own down `session`, by its top. */
export function standingIn(session: HTMLElement | null): readonly Stands[] {
  const marked = STANDING.map((part) => `[data-part="${part}"]`).join();
  const parts = session?.querySelectorAll<HTMLElement>(marked) ?? [];
  return [...parts].map((part) => [part, "top"]);
}
