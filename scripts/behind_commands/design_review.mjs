import { runnerImport } from "vite";
import { aRun } from "../running_tests/memory_budget.mjs";

// design_review.mjs draw <Screen>... | mark <marks file>...: has the Harness picture and mark Screens for a design
// review, as scripts/design-review says, and says where each file is.

const [asked, ...given] = process.argv.slice(2);
const givenBack = await aRun();
const { module: harness } = await runnerImport("./phone_page/harness/src/harness.ts");

async function drawn() {
  const unknown = given.find((name) => !harness.SCREENS.includes(name));
  if (given.length === 0 || unknown !== undefined) {
    const why = unknown === undefined ? "Name one or more Screens." : `No Screen is named "${unknown}".`;
    console.error([`${why} The Screens are:`, ...harness.SCREENS.map((name) => `  ${name}`)].join("\n"));
    return 2;
  }
  for (const screen of new Set(given)) {
    const { picture, measured, marks } = await harness.reviewBegun(screen);
    console.log(`${screen}\n  picture:              ${picture}\n  measured:             ${measured}`);
    console.log(`  write its marks to:   ${marks}`);
  }
  return 0;
}

async function marked() {
  let refusals = 0;
  for (const marks of given) {
    const { screen, marked, findings, refused } = await harness.reviewMarked(marks);
    refusals += refused === undefined ? 0 : 1;
    const says = findings?.length === 0 ? ["Follows the standards"] : (findings ?? refused);
    console.log(`${marked ? `marked   ${screen}: ${marked}` : `REFUSED  ${screen ?? marks}`}\n  ${says.join("\n  ")}`);
  }
  return refusals > 0 ? 1 : 0;
}

let status = 1;
try {
  status = await (asked === "draw" ? drawn() : marked());
} finally {
  await givenBack();
}
// WebKit is left open for the next picture, so it would keep this running.
process.exit(status);
