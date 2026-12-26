import type { Stands } from "../look/hooks/sent";

type SessionPart = "invitation" | "conversation" | "problems" | "problem" | `circle ${number}`;

export const markedAs = (part: SessionPart) => ({ "data-part": part });

export function partIn(session: HTMLElement, part: SessionPart): HTMLElement | null {
  return session.querySelector(`[data-part="${part}"]`);
}

const STANDING: readonly SessionPart[] = ["invitation", "conversation", "problem"];

export function standingIn(session: HTMLElement | null): readonly Stands[] {
  const marked = STANDING.map((part) => `[data-part="${part}"]`).join();
  const parts = session?.querySelectorAll<HTMLElement>(marked) ?? [];
  return [...parts].map((part) => ({ part, line: "top", cuts: null }));
}
