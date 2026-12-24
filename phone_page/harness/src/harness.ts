/**
 * The Harness: draws a Screen, standing still, in every Stress state, says what is wrong with how it is laid out, and pictures,
 * measures and marks it for its design review. And opens the shipped page on a phone.
 */

import { SCENES } from "../../scripted/src/scenes";

export { reviewBegun, reviewMarked } from "./design_review";
export { BROWSER_HERE, type PhoneGiven, type ShippedPage, shippedPage } from "./shipped_page";
export { screenDrawn } from "./shots";

/** @public Every Screen on the list, by name, in the order the try page offers them. */
export const SCREENS: readonly string[] = SCENES.filter(({ figures }) => figures === "usual").map(({ name }) => name);
