import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";

// Test runs on the Mac take turns (#424): a Vitest run, however it was started, holds the one lock pytest's runs hold,
// as scripts/taking_turns.py takes it, which says first when the run has to wait and for which run. The lock is held
// by that script in a process of its own for as long as this run holds its input open: until the tests end, or, if
// this run dies first, as it dies. Vitest runs this before its tests, as vitest.config.ts's global setup. It is plain
// JavaScript, as the Phone page's type check knows only the browser's names, not Node's.
export default async function takeTurn() {
  const script = fileURLToPath(new URL("scripts/taking_turns.py", import.meta.url));
  const holder = spawn("python3", [script, "vitest", ...process.argv.slice(2)], {
    stdio: ["pipe", "pipe", "inherit"],
  });
  const ended = new Promise((resolve) => holder.once("close", resolve));
  await new Promise((resolve, reject) => {
    holder.stdout.once("data", resolve);
    holder.once("error", reject);
    holder.once("exit", (code) => reject(new Error(`scripts/taking_turns.py ended (${code}) before the run's turn`)));
  });
  return async () => {
    holder.stdin.end();
    await ended;
  };
}
