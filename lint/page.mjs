import { resolve } from "node:path";
import { API } from "typescript/unstable/sync";
import { answers } from "./page/answers.mjs";
import { core } from "./page/core.mjs";
import { lies } from "./page/lies.mjs";
import { machines } from "./page/machines.mjs";
import { Page, SRC, within } from "./page/reading.mjs";
import { state } from "./page/state.mjs";

const RULES = [...machines, ...lies, ...state, ...core, ...answers];

const KNOWN = [new Map(), new Map(), new Map()];

const top = resolve(process.argv[2] ?? ".");
const api = new API({ cwd: top });
const [project] = api.updateSnapshot({ openProjects: [`${top}/phone_page/page/tsconfig.json`] }).getProjects();
const { program, checker } = project;

function* breachesIn(name) {
  const file = program.getSourceFile(name);
  const page = new Page(checker, { file, path: name.slice(name.lastIndexOf(SRC) + SRC.length) }, KNOWN);
  for (const node of within(file)) {
    for (const { id, says, finds } of RULES) {
      if (finds(node, page)) {
        yield `${SRC}${page.path}:${page.lineOf(node)}: ${id}: ${says}`;
      }
    }
  }
}

const files = program.getSourceFileNames().filter((name) => name.startsWith(`${top}/${SRC}`));
const breaches = new Set(files.flatMap((name) => [...breachesIn(name)]));
process.stdout.write([...breaches].map((line) => `${line}\n`).join(""));
process.exitCode = breaches.size > 0 ? 1 : 0;
api.close();
