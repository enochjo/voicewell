import { runnerImport } from "vite";
import { aRun } from "./memory_budget.mjs";

// design_review.mjs draw <Screen>... | mark <Screen>...: has the Harness picture and measure each Screen for its design
// review, or draw the marks its reviewer wrote, and says where each file is, and what was found; exits 1 if a mark is
// refused, saying why.

const [step, ...named] = process.argv.slice(2);
const screens = [...new Set(named)];
const givenBack = await aRun();
const { module: harness } = await runnerImport("./phone_page/harness/src/harness.ts");
let refusedAny = false;
if (step === "draw") {
  for (const [screen, { picture, measured, marks }] of await harness.screensForReview(screens)) {
    console.log(`${screen}\n  picture:              ${picture}\n  measured:             ${measured}`);
    console.log(`  write its marks to:   ${marks}`);
  }
} else {
  for (const screen of screens) {
    const { marked, findings, refused } = await harness.screenMarked(screen);
    refusedAny ||= refused !== undefined;
    const said = findings?.length === 0 ? ["Follows the standards"] : (findings ?? refused);
    console.log(`${refused === undefined ? `marked   ${screen}: ${marked}` : `REFUSED  ${screen}`}\n  ${said.join("\n  ")}`);
  }
}
await givenBack();
// WebKit is left open for the next Screen, so it would keep this running.
process.exit(refusedAny ? 1 : 0);
