// A token's value as the page runs, for the motion code that needs it as a number.

/**
 * The token `name` as it applies at `element`, as a number: a timing in milliseconds, a length in pixels. Reduce
 * motion's timings and the element's scheme hold.
 */
export function tokenNumber(element: Element, name: string): number {
  const value = getComputedStyle(element).getPropertyValue(name).trim();
  const number = Number.parseFloat(value) || 0;
  return value.endsWith("ms") || value.endsWith("px") ? number : value.endsWith("s") ? number * 1000 : number;
}
