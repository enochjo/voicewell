import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { API } from "typescript/unstable/sync";
import { aloud } from "./page/aloud.mjs";
import { answers } from "./page/answers.mjs";
import { blanks } from "./page/blanks.mjs";
import { byCode } from "./page/by_code.mjs";
import { byHand } from "./page/by_hand.mjs";
import { wrongTokens } from "./page/colours.mjs";
import { core } from "./page/core.mjs";
import { drawing } from "./page/drawing.mjs";
import { classesInCore, dressedElsewhere, dressedForOne, tappedBare, wornInVain } from "./page/dress.mjs";
import { elements } from "./page/elements.mjs";
import { wrongExceptions } from "./page/excepted.mjs";
import { failures } from "./page/failures.mjs";
import { fields } from "./page/fields.mjs";
import { figures } from "./page/figures.mjs";
import { flags } from "./page/flags.mjs";
import { inputs } from "./page/given.mjs";
import { gives } from "./page/gives.mjs";
import { wrongHtml } from "./page/html.mjs";
import { ids } from "./page/ids.mjs";
import { kinds } from "./page/kinds.mjs";
import { knows } from "./page/knows.mjs";
import { layers } from "./page/layers.mjs";
import { lies } from "./page/lies.mjs";
import { looks } from "./page/looks.mjs";
import { machines } from "./page/machines.mjs";
import { wrongMeasures } from "./page/measures.mjs";
import { moves } from "./page/moves.mjs";
import { names as naming } from "./page/names.mjs";
import { outside } from "./page/outside.mjs";
import { SRC, within } from "./page/reading.mjs";
import { records } from "./page/records.mjs";
import { reports } from "./page/reports.mjs";
import { sentences } from "./page/sentences.mjs";
import {
  sheetsIn,
  takenInByNothing,
  tokensOfOneSheet,
  tokensSetInSheets,
  Worn,
  wornByNothing,
  wornUnseen,
} from "./page/sheets.mjs";
import { shown } from "./page/shown.mjs";
import { small } from "./page/small.mjs";
import { speaks } from "./page/speaks.mjs";
import { state } from "./page/state.mjs";
import { wrongStyles } from "./page/styles.mjs";
import { tests } from "./page/tests.mjs";
import { toShow } from "./page/to_show.mjs";
import { twice } from "./page/twice.mjs";
import { Page } from "./page/typed.mjs";
import { words } from "./page/words.mjs";
import { world } from "./page/world.mjs";
import { Drawn } from "./page/worn.mjs";

const RULES = [
  ...machines,
  ...moves,
  ...fields,
  ...tests,
  ...small,
  ...failures,
  ...outside,
  ...world,
  ...blanks,
  ...records,
  ...ids,
  ...shown,
  ...flags,
  ...looks,
  ...byCode,
  ...layers,
  ...words,
  ...aloud,
  ...sentences,
  ...knows,
  ...kinds,
  ...reports,
  ...drawing,
  ...elements,
  ...outside,
  ...lies,
  ...state,
  ...core,
  ...answers,
  ...toShow,
  ...naming,
  ...inputs,
  ...gives,
  ...figures,
  ...twice,
  ...speaks,
  ...byHand,
];
const NOTERS = RULES.filter(({ notes }) => notes !== undefined);

const PAGES_OF_HTML = ["index.html", "about/index.html"];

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

const ALL_OVER = RULES.filter(({ everywhere }) => everywhere);

function* breachesIn(name, page) {
  const rules = page.path === "" ? ALL_OVER : RULES;
  for (const node of within(page.file)) {
    for (const { id, says } of rules.filter(({ finds }) => finds(node, page))) {
      const told = typeof says === "string" ? says : says(node, page);
      yield `${name.slice(top.length + 1)}:${page.lineOf(node)}: ${id}: ${told}`;
    }
  }
}

function* asDrawn(pages) {
  const drawn = new Drawn(pages);
  const sheets = sheetsIn(top);
  const written = PAGES_OF_HTML.map((path) => [
    `phone_page/page/${path}`,
    readFileSync(`${top}/phone_page/page/${path}`, "utf8"),
  ]);
  const html = written.map(([, text]) => text).join("\n");
  yield* wrongHtml(written, sheets, top);
  yield* wornByNothing(sheets, new Worn(drawn, html));
  yield* wornUnseen(drawn);
  yield* takenInByNothing(sheets, pages);
  yield* tokensOfOneSheet(sheets);
  yield* tokensSetInSheets(sheets);
  yield* wrongStyles(sheets);
  yield* wrongTokens(sheets);
  yield* wrongMeasures(sheets, drawn);
  yield* dressedElsewhere(sheets);
  yield* dressedForOne(sheets, drawn);
  yield* wornInVain(sheets, drawn);
  yield* tappedBare(sheets, drawn);
  yield* classesInCore(sheets, pages);
}

function breachesOf(settings, isOurs) {
  const project = api.updateSnapshot({ openProjects: [`${top}/${settings}`] }).getProject(`${top}/${settings}`);
  const names = project.program.getSourceFileNames().filter((name) => name.startsWith(top) && isOurs(name));
  const noted = new Map();
  const pages = names.map((name) => [name, pageOf(name, project, noted)]);
  for (const [, page] of pages) {
    note(page);
  }
  return [
    ...pages.flatMap(([name, page]) => [...breachesIn(name, page)]),
    ...(pages.some(([, page]) => page.path !== "") ? asDrawn(pages.map(([, page]) => page)) : []),
  ];
}

const breaches = new Set([
  ...breachesOf("phone_page/page/tsconfig.json", (name) => name.startsWith(`${top}/${SRC}`)),
  ...(existsSync(`${top}/tsconfig.json`)
    ? breachesOf("tsconfig.json", (name) => /\/phone_page\/[^/]+\.ts$/.test(name))
    : []),
  ...wrongExceptions(top),
]);
process.stdout.write([...breaches].map((line) => `${line}\n`).join(""));
process.exitCode = breaches.size > 0 ? 1 : 0;
api.close();
