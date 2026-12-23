import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

// A Vitest run's part in the Mac's memory budget (memory_budget.py, beside this), each held by a program of its own
// until given back or until the run dies. Plain JavaScript: the Phone page's type check knows only the browser's names.

const CHECKOUT = fileURLToPath(new URL("../..", import.meta.url));

// The budget's program, started with `args`, once it says it holds; its answers come one line at a time.
async function held(args) {
  const program = "scripts/running_tests/memory_budget.py";
  const holder = spawn("uv", ["run", "--locked", "--quiet", "python", program, ...args], {
    cwd: CHECKOUT,
    stdio: ["pipe", "pipe", "inherit"],
  });
  const ended = new Promise((resolve) => holder.once("close", resolve));
  const lines = createInterface({ input: holder.stdout })[Symbol.asyncIterator]();
  const first = await new Promise((resolve, reject) => {
    lines.next().then(({ value }) => resolve(value), reject);
    holder.once("error", reject);
    holder.once("exit", (code) => reject(new Error(`${program} ended (${code}) before holding`)));
  });
  const answer = async (asked) => {
    holder.stdin.write(`${asked}\n`);
    return (await lines.next()).value;
  };
  const givenBack = async () => {
    holder.stdin.end();
    await ended;
  };
  return { first, answer, givenBack };
}

// Vitest's global setup: its part of the run scripts/test started. Started any other way on the Mac, it is refused.
export default () => runHeld("tests");

// A run, refused when another from this checkout runs or waits, saying any wait last.
export const aRun = () => runHeld("run");

async function runHeld(kind) {
  const { first, givenBack } = await held([kind, String(process.pid), "vitest", ...process.argv.slice(2)]);
  const [, run] = first.split(" ");
  if (run) {
    process.env.VOICEWELL_RUN = run;
  }
  return givenBack;
}

// A WebKit browser with one page, waiting while the budget can't hold them. `grownToward(pages)` holds more pages, up
// to `pages`, as far as the budget holds them now, and gives how many are held; `givenBack()` ends the reservation.
export async function webkitReserved() {
  const { answer, givenBack } = await held(["webkit"]);
  let pages = 1;
  const grownToward = async (wanted) => {
    while (pages < wanted && (await answer("page")) === "yes") {
      pages++;
    }
    return pages;
  };
  return { grownToward, givenBack };
}
