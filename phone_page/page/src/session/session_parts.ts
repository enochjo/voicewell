export type RowPart = "invitation" | "message" | "problem" | "ending";

export type SlidingPart = "speaker" | "said" | "not captioned" | "foot";

type SessionPart = RowPart | SlidingPart | "conversation" | "bubble" | "shows original" | `circle ${number}`;

export const markedAs = (part: SessionPart) => ({ "data-part": part });

export function partIn(session: HTMLElement, part: SessionPart): HTMLElement | null {
  return session.querySelector(marked([part]));
}

export const partsIn = (around: HTMLElement, parts: readonly SessionPart[]): readonly HTMLElement[] => [
  ...around.querySelectorAll<HTMLElement>(marked(parts)),
];

export function partAround(inside: HTMLElement, parts: readonly SessionPart[]): HTMLElement {
  const around = inside.closest<HTMLElement>(marked(parts));
  if (around === null) {
    throw new Error(`Drawn outside a session's ${parts.join(" or ")}`);
  }
  return around;
}

export const isMarkedAs = (element: HTMLElement, part: SessionPart) => element.matches(marked([part]));

const marked = (parts: readonly SessionPart[]) => parts.map((part) => `[data-part="${part}"]`).join();
