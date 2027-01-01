export type RowPart = "invitation" | "bubble row" | "problem" | "ending";

export type SlidingPart = "speaker" | "said" | "not captioned" | "foot";

type SessionPart = RowPart | SlidingPart | "conversation" | "bubble" | "shows original" | `circle ${number}`;

export const markedAs = (part: SessionPart) => ({ "data-part": part });

export function partIn(session: HTMLElement, part: SessionPart): HTMLElement | null {
  return session.querySelector(marked([part]));
}

export const partsIn = (around: HTMLElement, parts: readonly SessionPart[]): readonly HTMLElement[] => [
  ...around.querySelectorAll<HTMLElement>(marked(parts)),
];

function partAround(inside: HTMLElement, parts: readonly SessionPart[]): HTMLElement {
  const around = inside.closest<HTMLElement>(marked(parts));
  if (around === null) {
    throw new Error(`Drawn outside a session's ${parts.join(" or ")}`);
  }
  return around;
}

export const isMarkedAs = (element: HTMLElement, part: SessionPart) => element.matches(marked([part]));

const ROWS: readonly RowPart[] = ["invitation", "bubble row", "problem", "ending"];

export const rowsOf = (session: HTMLElement) => partsIn(session, ROWS);

export const rowAround = (inside: HTMLElement) => partAround(inside, ROWS);

export type RowId = `${RowPart} ${string}`;

const idOf = (part: RowPart, which: string | number): RowId => `${part} ${which}`;

export const isBubbleRow = (id: RowId) => id.startsWith(idOf("bubble row", ""));

export function rowId(row: HTMLElement): RowId {
  const part = ROWS.find((each) => isMarkedAs(row, each));
  if (part === undefined) {
    throw new Error("Only a row of the session has a name");
  }
  const circle = row.querySelector('[data-part^="circle "]')?.getAttribute("data-part");
  return idOf(part, circle ?? placeAmongAlike(row));
}

const placeAmongAlike = (row: HTMLElement) =>
  [...(row.parentElement?.children ?? [])]
    .filter((each) => each.getAttribute("data-part") === row.getAttribute("data-part"))
    .indexOf(row);

const marked = (parts: readonly SessionPart[]) => parts.map((part) => `[data-part="${part}"]`).join();
