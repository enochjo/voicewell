export interface Measures {
  readonly right: number;
  readonly neckLeft: number;
  readonly buttonHigh: number;
  readonly cardTop: number;
  readonly cardRound: number;
  readonly innerRound: number;
}

export function asButton({ right, neckLeft, buttonHigh }: Measures): string {
  const round = buttonHigh / 2;
  return outline({
    neck: { left: neckLeft, right, round },
    card: { left: neckLeft, top: round, bottom: buttonHigh },
    rounds: { top: 0, bottom: round, inner: 0 },
  });
}

export function asCard(
  { right, neckLeft, buttonHigh, cardTop, cardRound, innerRound }: Measures,
  high: number,
): string {
  return outline({
    neck: { left: neckLeft, right, round: buttonHigh / 2 },
    card: { left: 0, top: cardTop, bottom: high },
    rounds: { top: cardRound, bottom: cardRound, inner: innerRound },
  });
}

interface Outline {
  readonly neck: { readonly left: number; readonly right: number; readonly round: number };
  readonly card: { readonly left: number; readonly top: number; readonly bottom: number };
  readonly rounds: { readonly top: number; readonly bottom: number; readonly inner: number };
}

// A browser moves one path into another only when both have the same commands.
function outline({ neck, card: { left, top, bottom }, rounds }: Outline): string {
  const drawn = [
    `M ${neck.left + neck.round} 0`,
    `L ${neck.right - neck.round} 0`,
    `A ${neck.round} ${neck.round} 0 0 1 ${neck.right} ${neck.round}`,
    `L ${neck.right} ${bottom - rounds.bottom}`,
    `A ${rounds.bottom} ${rounds.bottom} 0 0 1 ${neck.right - rounds.bottom} ${bottom}`,
    `L ${left + rounds.bottom} ${bottom}`,
    `A ${rounds.bottom} ${rounds.bottom} 0 0 1 ${left} ${bottom - rounds.bottom}`,
    `L ${left} ${top + rounds.top}`,
    `A ${rounds.top} ${rounds.top} 0 0 1 ${left + rounds.top} ${top}`,
    `L ${neck.left - rounds.inner} ${top}`,
    `A ${rounds.inner} ${rounds.inner} 0 0 0 ${neck.left} ${top - rounds.inner}`,
    `L ${neck.left} ${neck.round}`,
    `A ${neck.round} ${neck.round} 0 0 1 ${neck.left + neck.round} 0`,
    "Z",
  ];
  return `path("${drawn.join(" ")}")`;
}
