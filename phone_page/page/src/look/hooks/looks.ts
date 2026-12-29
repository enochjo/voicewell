export type Look = "opacity" | "transform" | "backgroundColor";

export interface Timed {
  readonly plays: (element: HTMLElement, keyframes: readonly Keyframe[], times: number) => Animation;
}

export const lookOf = (element: HTMLElement, look: Look): string => getComputedStyle(element)[look];

const FOR_MOTION: unique symbol = Symbol("only look/ and hooks/ open this");

export interface ForMotion<Given> {
  readonly [FOR_MOTION]: Given;
}

export type Whether = ForMotion<boolean>;

const SO: Whether = { [FOR_MOTION]: true };

const NOT_SO: Whether = { [FOR_MOTION]: false };

export const whether = (is: boolean): Whether => (is ? SO : NOT_SO);

export const isSo = (given: Whether): boolean => given[FOR_MOTION];

export const wornWhile = (given: Whether, name: string): string => (isSo(given) ? ` ${name}` : "");

export type OnceThere = ForMotion<() => void>;

export const onceThere = (then: () => void): OnceThere => ({ [FOR_MOTION]: then });

export const arrived = (there: OnceThere | null): void => there?.[FOR_MOTION]();

export const allOnceThere = (...each: readonly (OnceThere | null)[]): OnceThere =>
  onceThere(() => {
    for (const there of each) {
      arrived(there);
    }
  });

export const RISING = SO;

export const STANDING = NOT_SO;
