// A token's value as the page runs, for the motion code that needs it as a number.

/** @public Milliseconds in a second, as the browser's clocks and timers count. */
export const MS_PER_SECOND = 1000;

/**
 * The token `name` as it applies at `element`, as a number: a timing in milliseconds, a length in pixels. Reduce
 * motion's timings and the element's scheme hold.
 */
export function tokenNumber(element: Element, name: string): number {
  const value = getComputedStyle(element).getPropertyValue(name).trim();
  const number = Number.parseFloat(value) || 0;
  return value.endsWith("ms") || value.endsWith("px") ? number : value.endsWith("s") ? number * MS_PER_SECOND : number;
}
