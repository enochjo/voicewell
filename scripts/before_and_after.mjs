import { writeFile } from "node:fs/promises";
import { runnerImport } from "vite";
import { aRun } from "./memory_budget.mjs";

// before_and_after.mjs <the ref's name> <the try page built from it> <the program that makes a Before-and-after clip> <Screen>...: has
// the Harness compare each Screen on that page with this tree's, says how each went as it is compared, writes the comments
// that show each changed or new one, and prints the commands that post them, or fails if one couldn't be compared.

const FOLDER = "phone_page/before-and-after";
// The most files gh attaches to one comment.
const MOST_ATTACHED = 50;

const [ref, site, clipMaker, ...named] = process.argv.slice(2);
const screens = [...new Set(named)];
const givenBack = await aRun();
const { module: harness } = await runnerImport("./phone_page/harness/src/harness.ts");
const changes = [];
const failed = [];
for await (const { screen, change, failure } of harness.screensCompared(screens, site, clipMaker)) {
  if (failure !== undefined) {
    failed.push(screen);
    console.log(`FAILED     ${screen}\n${failure.message}`);
  } else if (change === null) {
    console.log(`unchanged  ${screen}`);
  } else {
    changes.push(change);
    const clip = `${FOLDER}/${change.beforeAndAfterClip}`;
    console.log(change.isNew ? `new        ${screen}, which ${ref} lacks: ${clip}` : `changed    ${screen}: ${clip}`);
  }
}
await givenBack();

if (failed.length > 0) {
  console.log(`${failed.length} of ${screens.length} Screens couldn't be compared, so there is nothing to post yet.`);
  process.exit(1);
}
const added = changes.filter(({ isNew }) => isNew).length;
const unchanged = screens.length - changes.length;
const said = `Screens compared with ${ref}: ${changes.length - added} changed, ${added} new, ${unchanged} unchanged.`;
console.log(said);
for (let from = 0; from < changes.length; from += MOST_ATTACHED) {
  const its = changes.slice(from, from + MOST_ATTACHED);
  const comment = `${FOLDER}/comment-${from / MOST_ATTACHED + 1}.md`;
  const shown = its.map(
    ({ screen, isNew, beforeAndAfterClip }) =>
      `**${screen}**${isNew ? `, which ${ref} lacks` : ""}\n\n![](./${beforeAndAfterClip})\n`,
  );
  await writeFile(comment, [said, "", ...shown].join("\n"));
  const attached = its.map(({ beforeAndAfterClip }) => `--attach ${FOLDER}/${beforeAndAfterClip}`).join(" ");
  console.log(`\ngh pr comment <number> --body-file ${comment} ${attached}`);
}
// WebKit is left open for the next Screen, so it would keep this running.
process.exit();
