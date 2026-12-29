import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { API } from "typescript/unstable/sync";
import { answers } from "./page/answers.mjs";
import { core } from "./page/core.mjs";
import { lies } from "./page/lies.mjs";
import { machines } from "./page/machines.mjs";
import { Page, SRC, within } from "./page/reading.mjs";
import { state } from "./page/state.mjs";

const RULES = [...machines, ...lies, ...state, ...core, ...answers];

const top = resolve(process.argv[2] ?? ".");
const api = new API({ cwd: top });

function* breachesIn(name, { program, checker }) {
  const file = program.getSourceFile(name);
  const isShipped = name.startsWith(`${top}/${SRC}`);
  const page = new Page(checker, { file, path: isShipped ? name.slice(`${top}/${SRC}`.length) : "" });
  for (const node of within(file)) {
    for (const { id, says, finds, everywhere } of RULES) {
      if ((isShipped || everywhere) && finds(node, page)) {
        yield `${name.slice(top.length + 1)}:${page.lineOf(node)}: ${id}: ${says}`;
      }
    }
  }
}

function breachesOf(settings, isOurs) {
  const project = api.updateSnapshot({ openProjects: [`${top}/${settings}`] }).getProject(`${top}/${settings}`);
  const files = project.program.getSourceFileNames().filter((name) => name.startsWith(top) && isOurs(name));
  return files.flatMap((name) => [...breachesIn(name, project)]);
}

const breaches = new Set([
  ...breachesOf("phone_page/page/tsconfig.json", (name) => name.startsWith(`${top}/${SRC}`)),
  ...(existsSync(`${top}/tsconfig.json`)
    ? breachesOf("tsconfig.json", (name) => /\/phone_page\/[^/]+\.ts$/.test(name))
    : []),
]);
process.stdout.write([...breaches].map((line) => `${line}\n`).join(""));
process.exitCode = breaches.size > 0 ? 1 : 0;
api.close();
