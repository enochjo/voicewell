import { writeFile } from "node:fs/promises";
import { runnerImport } from "vite";
import aRun from "./memory_budget.mjs";

// before_and_after.mjs <the ref's name> <the try page built from it> <the program that makes a Before-and-after clip>: has the Harness
// compare that page with this tree's, writes the comments that show each one, and prints the commands that post them.

const FOLDER = "phone_page/before-and-after";
// The most files gh attaches to one comment.
const MOST_ATTACHED = 50;

const [ref, site, clipMaker] = process.argv.slice(2);
const givenBack = await aRun();
const { module: harness } = await runnerImport("./phone_page/harness/src/harness.ts");
const { changed, screens } = await harness.beforeAndAfter(site, clipMaker);
await givenBack();

const said = `${changed.length} of ${screens} Screens changed from ${ref} to this tree.`;
console.log(said);
for (let from = 0; from < changed.length; from += MOST_ATTACHED) {
  const its = changed.slice(from, from + MOST_ATTACHED);
  const comment = `${FOLDER}/comment-${from / MOST_ATTACHED + 1}.md`;
  const shown = its.map(({ screen, beforeAndAfterClip }) => `**${screen}**\n\n![](./${beforeAndAfterClip})\n`);
  await writeFile(comment, [said, "", ...shown].join("\n"));
  const attached = its.map(({ beforeAndAfterClip }) => `--attach ${FOLDER}/${beforeAndAfterClip}`).join(" ");
  console.log(`\ngh pr comment <number> --body-file ${comment} ${attached}`);
}
// WebKit is left open for the next Screen, so it would keep this running.
process.exit();
