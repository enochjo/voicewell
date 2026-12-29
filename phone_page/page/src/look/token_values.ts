export const MS_PER_SECOND = 1000;

export function tokenNumber(name: `--${string}`): number {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const number = Number.parseFloat(value);
  if (Number.isNaN(number)) {
    throw new Error(`${name} holds no number: "${value}"`);
  }
  return value.endsWith("ms") ? number / MS_PER_SECOND : number;
}

export type MotionToken = `--motion-${string}`;

export const moving = (seconds: number): number => seconds * tokenNumber("--moves");

export const motionTime = (lasts: MotionToken): number => moving(tokenNumber(lasts));
