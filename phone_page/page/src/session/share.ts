const PERCENT = 100;

export const held = (share: number) => Math.min(1, Math.max(0, share));

export function eased(share: number): number {
  const reached = held(share);
  return reached ** 2 * (1 + 2 * (1 - reached));
}

export const asPercent = (share: number): string => `${share * PERCENT}%`;
