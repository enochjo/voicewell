import type { BubbleShown } from "../core/conversation";
import type { Stands } from "../look/hooks/sent";

type SessionPart = "invitation" | "conversation" | "problems" | "problem" | `circle ${string}` | BubblePart;

type BubblePart = "bubble" | "speaker" | "said" | "shows original" | "not captioned";

export const circleOf = (turn: BubbleShown["id"]): SessionPart => `circle ${turn}`;

export const markedAs = (part: SessionPart) => ({ "data-part": part });

export function partIn(session: HTMLElement | null, part: SessionPart): HTMLElement | null {
  return session?.querySelector<HTMLElement>(`[data-part="${part}"]`) ?? null;
}

export function partAround(inside: HTMLElement, part: BubblePart): HTMLElement {
  const around = inside.closest<HTMLElement>(`[data-part="${part}"]`);
  if (around === null) {
    throw new Error(`Drawn outside a session's ${part}`);
  }
  return around;
}

const STANDING: readonly SessionPart[] = ["invitation", "conversation", "problem"];

export function standingIn(session: HTMLElement | null): readonly Stands[] {
  return session === null ? [] : partsIn(session, STANDING).map((part) => ({ part, line: "top", cuts: null }));
}

const SLIDING: readonly SessionPart[] = ["speaker", "said", "not captioned"];

export const slidingIn = (bubble: HTMLElement): readonly HTMLElement[] => partsIn(bubble, SLIDING);

const partsIn = (around: HTMLElement, parts: readonly SessionPart[]) => [
  ...around.querySelectorAll<HTMLElement>(parts.map((part) => `[data-part="${part}"]`).join()),
];
