import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";

// A Vitest run waits its turn behind any other test run on the Mac, saying first which run it waits for, and holds its
// turn until its tests end or it dies. Plain JavaScript: the Phone page's type check knows only the browser's names.
export default async function takeTurn() {
  const script = fileURLToPath(new URL("taking_turns.py", import.meta.url));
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
