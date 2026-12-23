// The Phone page as an iPhone draws it, on the try page, drawn by the Harness. Every Screen, or those scripts/test
// names, has one test, always the same: opened directly, and drawn, standing still, in every Stress state.

import { expect, test } from "vitest";
import { SCREENS, screenDrawn } from "./harness/src/harness";

// The Screens scripts/test names, one a line, or every Screen when it names the file alone.
const {
  env: { VOICEWELL_DRAWING_SCREENS: NAMED = "" },
}: { env: { VOICEWELL_DRAWING_SCREENS?: string } } = await import("node:process" as string);
const TESTED = NAMED === "" ? SCREENS : NAMED.split("\n");
// In milliseconds: the first may wait for the Mac's memory while other runs hold it.
const LONGEST = 10 * 60_000;

test.for(TESTED)("%s", { timeout: LONGEST }, async (name) => {
  const { faults, sheet } = await screenDrawn(name);

  console.log(`Look at ${sheet}`);
  expect(faults).toEqual([]);
});
