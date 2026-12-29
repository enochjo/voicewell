import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { API } from "typescript/unstable/sync";
import { answers } from "./page/answers.mjs";
import { blanks } from "./page/blanks.mjs";
import { core } from "./page/core.mjs";
import { failures } from "./page/failures.mjs";
import { flags } from "./page/flags.mjs";
import { ids } from "./page/ids.mjs";
import { kinds } from "./page/kinds.mjs";
import { knows } from "./page/knows.mjs";
import { lies } from "./page/lies.mjs";
import { looks } from "./page/looks.mjs";
import { machines } from "./page/machines.mjs";
import { moves } from "./page/moves.mjs";
import { outside } from "./page/outside.mjs";
import { SRC, within } from "./page/reading.mjs";
import { records } from "./page/records.mjs";
import { reports } from "./page/reports.mjs";
import { shown } from "./page/shown.mjs";
import { small } from "./page/small.mjs";
import { stages } from "./page/stages.mjs";
import { state } from "./page/state.mjs";
import { tests } from "./page/tests.mjs";
import { Page } from "./page/typed.mjs";

const RULES = [
  ...machines,
  ...moves,
  ...stages,
  ...tests,
  ...small,
  ...failures,
  ...outside,
  ...blanks,
  ...records,
  ...ids,
  ...shown,
  ...flags,
  ...looks,
  ...knows,
  ...kinds,
  ...reports,
  ...lies,
  ...state,
  ...core,
  ...answers,
];
const NOTERS = RULES.filter(({ notes }) => notes !== undefined);

const top = resolve(process.argv[2] ?? ".");
const api = new API({ cwd: top });

function pageOf(name, { program, checker }, noted) {
  const isShipped = name.startsWith(`${top}/${SRC}`);
  const path = isShipped ? name.slice(`${top}/${SRC}`.length) : "";
  return new Page(checker, { file: program.getSourceFile(name), path, noted });
}

function note(page) {
  for (const node of page.path === "" ? [] : within(page.file)) {
    for (const { notes } of NOTERS) {
      notes(node, page);
    }
  }
}

function* breachesIn(name, page) {
  for (const node of within(page.file)) {
    for (const { id, says, finds, everywhere } of RULES) {
      if ((page.path !== "" || everywhere) && finds(node, page)) {
        yield `${name.slice(top.length + 1)}:${page.lineOf(node)}: ${id}: ${says}`;
      }
    }
  }
}

function breachesOf(settings, isOurs) {
  const project = api.updateSnapshot({ openProjects: [`${top}/${settings}`] }).getProject(`${top}/${settings}`);
  const names = project.program.getSourceFileNames().filter((name) => name.startsWith(top) && isOurs(name));
  const noted = new Map();
  const pages = names.map((name) => [name, pageOf(name, project, noted)]);
  for (const [, page] of pages) {
    note(page);
  }
  return pages.flatMap(([name, page]) => [...breachesIn(name, page)]);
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
