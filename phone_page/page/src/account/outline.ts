export interface Measures {
  readonly right: number;
  readonly neckLeft: number;
  readonly buttonHigh: number;
  readonly cardTop: number;
  readonly cardBottom: number;
  readonly cardRound: number;
  readonly innerRound: number;
}

export function asButton({ right, neckLeft, buttonHigh }: Measures): string {
  const round = buttonHigh / 2;
  return outline({
    neck: { left: neckLeft, right, round },
    card: { left: neckLeft, top: buttonHigh, bottom: buttonHigh },
    rounds: { top: 0, bottom: round, inner: 0 },
  });
}

export function asCard({ right, neckLeft, buttonHigh, cardTop, cardBottom, cardRound, innerRound }: Measures): string {
  return outline({
    neck: { left: neckLeft, right, round: buttonHigh / 2 },
    card: { left: 0, top: cardTop, bottom: cardBottom },
    rounds: { top: cardRound, bottom: cardRound, inner: innerRound },
  });
}

interface CardEdges {
  readonly neck: { readonly left: number; readonly right: number; readonly round: number };
  readonly card: { readonly left: number; readonly top: number; readonly bottom: number };
  readonly rounds: { readonly top: number; readonly bottom: number; readonly inner: number };
}

const QUARTER_CIRCLES_HANDLE = 0.5523;

function outline({ neck, card: { left, top, bottom }, rounds }: CardEdges): string {
  const corners: readonly Corner[] = [
    { x: neck.right, y: 0, round: neck.round, from: [-1, 0], to: [0, 1] },
    { x: neck.right, y: bottom, round: rounds.bottom, from: [0, -1], to: [-1, 0] },
    { x: left, y: bottom, round: rounds.bottom, from: [1, 0], to: [0, -1] },
    { x: left, y: top, round: rounds.top, from: [0, 1], to: [1, 0] },
    { x: neck.left, y: top, round: rounds.inner, from: [-1, 0], to: [0, -1] },
    { x: neck.left, y: 0, round: neck.round, from: [0, 1], to: [1, 0] },
  ];
  return `path("M ${neck.right - neck.round} 0 ${corners.map(turn).join(" ")} Z")`;
}

interface Corner {
  readonly x: number;
  readonly y: number;
  readonly round: number;
  readonly from: readonly [x: number, y: number];
  readonly to: readonly [x: number, y: number];
}

function turn({ x, y, round, from, to }: Corner): string {
  const at = ([right, down]: Corner["from"]) => `${x + right} ${y + down}`;
  const reach = ([right, down]: Corner["from"]) => ({
    edge: at([right * round, down * round]),
    handle: at([right * round * (1 - QUARTER_CIRCLES_HANDLE), down * round * (1 - QUARTER_CIRCLES_HANDLE)]),
  });
  const [starts, ends] = [reach(from), reach(to)];
  return `L ${starts.edge} C ${starts.handle} ${ends.handle} ${ends.edge}`;
}
