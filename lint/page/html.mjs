import { existsSync } from "node:fs";
import { posix } from "node:path";
import { excepted } from "./excepted.mjs";
import { wrongLink } from "./links.mjs";
import { CALMLY, isUncalm, neverSaid, sentencesIn } from "./said.mjs";
import { rulesIn } from "./sheets.mjs";

const PART = /<!doctype html>|<(\/?)([a-z][a-z\d]*)((?:\s+[a-z-]+(?:="[^"]*")?)*)\s*\/?>|[^<]+/gi;
const MAY_HOLD = {
  a: ["href"],
  body: [],
  dd: [],
  div: ["id"],
  dl: [],
  dt: [],
  h1: ["class"],
  h2: ["id"],
  h3: ["id"],
  head: [],
  header: ["class"],
  html: ["lang"],
  li: [],
  link: ["href", "rel", "type"],
  main: ["class"],
  meta: ["charset", "content", "name"],
  p: ["class"],
  script: ["src", "type"],
  title: [],
  ul: [],
};
const HOLDS_ONLY = { dl: ["dd", "dt"], ul: ["li"] };
const NEVER_CLOSED = new Set(["link", "meta"]);
const LANGUAGE = "en";
const VIEWPORT = "width=device-width, initial-scale=1, viewport-fit=cover";
const PAGE = "phone_page/page";
const INSIDE_A_LINE = new Set(["a"]);
const TWICE = excepted("TWICE of lint/page/html.mjs", {
  "by meta under the apache license 2 0": "each model is named with who made it and its licence, as the licence asks",
});

const partsIn = (html) =>
  [...html.matchAll(PART)].map(({ 0: whole, 1: closes, 2: tag, 3: told = "", index }) => ({
    line: html.slice(0, index).split("\n").length,
    text: tag === undefined && !/^<!doctype/i.test(whole) ? whole : null,
    tag: tag?.toLowerCase(),
    closes: closes === "/",
    told: Object.fromEntries(
      [...told.matchAll(/([a-z-]+)(?:="([^"]*)")?/gi)].map(([, name, value = ""]) => [name, value]),
    ),
    long: whole.length,
  }));

function wordsRead(parts) {
  const read = [{ text: "", line: 1 }];
  for (const { text, tag, line } of parts) {
    const last = read.at(-1);
    if (text !== null) {
      read.splice(-1, 1, { text: `${last.text}${text}`, line: last.text.trim() === "" ? line : last.line });
    } else if (tag !== undefined && !INSIDE_A_LINE.has(tag)) {
      read.push({ text: "", line });
    }
  }
  const told = parts.filter((each) => each.told.content !== undefined && each.told.name !== "viewport");
  return [...read, ...told.map((each) => ({ text: each.told.content, line: each.line }))]
    .map(({ text, line }) => ({ text: text.replaceAll(/\s+/g, " ").trim(), line }))
    .filter(({ text }) => text !== "");
}

function* saidTwice(read) {
  const known = new Set();
  for (const { sentence, line } of read.flatMap(({ text, line: at }) =>
    sentencesIn(text).map((each) => ({ sentence: each, line: at })),
  )) {
    if (sentence.endsWith(".") && known.has(sentence) && !TWICE.lets(sentence.slice(0, -1))) {
      yield `${line}: words.twice: "${sentence}" is written on this page already. Say it once`;
    }
    known.add(sentence);
  }
}

function* wrongWords(read) {
  for (const { text, line } of read) {
    const never = neverSaid(text);
    yield* never === null ? [] : [`${line}: words.never: ${never}`];
    yield* isUncalm(text) ? [`${line}: words.calm: ${CALMLY}`] : [];
  }
}

const isOurs = (address) => /^(?:\/(?!\/)|\.\/)/.test(address);

function* wrongTag({ tag, told, line }, ids) {
  if (!Object.hasOwn(MAY_HOLD, tag)) {
    yield `${line}: html.tags: <${tag}> isn't one a page of ours has. Say it with ${Object.keys(MAY_HOLD).join(", ")}, and dress it in a sheet. What can be tapped is drawn from core/, in src/`;
    return;
  }
  for (const name of Object.keys(told).filter((each) => !MAY_HOLD[tag].includes(each))) {
    yield `${line}: html.tags: ${name} isn't for <${tag}> to say here. How it looks goes in a sheet, and what it does in src/`;
  }
  for (const address of tag === "a" ? [] : [told.href, told.src].filter((each) => each !== undefined)) {
    yield* isOurs(address)
      ? []
      : [
          `${line}: html.loads: This loads ${address} from another company, which then knows who opened Voicewell. Keep what is needed in our own files`,
        ];
  }
  const wrong = tag === "a" ? wrongLink(told.href ?? "", ids) : null;
  yield* wrong === null ? [] : [`${line}: links.dead: ${wrong}. Lead it somewhere, or take it out`];
}

function* idsTwice(opened) {
  const seen = new Set();
  for (const { told, line } of opened.filter((each) => each.told.id !== undefined)) {
    if (seen.has(told.id)) {
      yield `${line}: html.order: ${told.id} is the id of something above too, so a link to it finds that one. Give each its own`;
    }
    seen.add(told.id);
  }
}

function* headingsSkipped(opened) {
  let last = 0;
  for (const { tag, line } of opened.filter((each) => /^h\d$/.test(each.tag))) {
    const level = Number(tag.slice(1));
    if (level > last + 1 || (level === 1 && last > 0)) {
      yield `${line}: html.order: This heading skips a step, so whoever listens to the page looks for one that isn't there. Make it <h${last + 1}> at most, under one <h1>`;
    }
    last = level;
  }
}

function wrongInside(tag, around) {
  const [list] = Object.keys(HOLDS_ONLY).filter((each) => HOLDS_ONLY[each].includes(tag));
  if (list === undefined ? HOLDS_ONLY[around] === undefined : list === around) {
    return null;
  }
  return `<${tag}> can't stand in <${around}>, as a screen reader counts what a list holds. A <dl> holds <dt> and <dd> alone, and a <ul> holds <li>, which stand nowhere else. Move it, or make it a <p>`;
}

function* wrongLists(parts) {
  const open = [];
  for (const { tag, closes, line } of parts.filter((each) => each.tag !== undefined && !NEVER_CLOSED.has(each.tag))) {
    if (closes) {
      open.splice(open.lastIndexOf(tag));
    } else {
      const wrong = wrongInside(tag, open.at(-1));
      yield* wrong === null ? [] : [`${line}: html.order: ${wrong}`];
      open.push(tag);
    }
  }
}

function* leavesOut(parts) {
  const said = (tag, name) =>
    parts.find((each) => each.tag === tag && (tag === "html" || each.told.name === name))?.told;
  const { lang } = said("html") ?? {};
  const { content } = said("meta", "viewport") ?? {};
  if (lang !== LANGUAGE || content !== VIEWPORT) {
    yield `1: html.tags: A page of ours is <html lang="${LANGUAGE}">, which tells a screen reader how to say it, and its viewport is "${VIEWPORT}" alone, so that whoever needs larger words can zoom in`;
  }
  const at = parts.findIndex(({ tag, closes }) => tag === "title" && !closes);
  if (at === -1 || (parts[at + 1].text ?? "").trim() === "") {
    yield "1: html.tags: This page has no <title>, which is what a tab, a bookmark and a screen reader call it. Name it";
  }
}

function* wrongPage(html, { styled, isThere }) {
  const parts = partsIn(html);
  if (parts.reduce((long, each) => long + each.long, 0) !== html.length) {
    yield "1: html.tags: Lint can't read all of this page. Write each tag plainly, with its attributes in double quotes and no comment";
  }
  const opened = parts.filter(({ tag, closes }) => tag !== undefined && !closes);
  const ids = new Set(opened.map(({ told }) => told.id));
  for (const each of opened) {
    yield* wrongTag(each, ids);
    for (const name of (each.told.class ?? "").split(/\s+/).filter((word) => word !== "" && !styled.has(word))) {
      yield `${each.line}: looks.unstyled: No sheet dresses the class ${name}, so it does nothing. Take it out, or write it as the sheet does`;
    }
  }
  for (const { told, line } of opened.filter(({ tag }) => tag === "link" || tag === "script")) {
    const address = told.href ?? told.src;
    yield* isThere(address)
      ? []
      : [`${line}: links.dead: There is no file at ${address}, so nothing loads. Name one there is, or take this out`];
  }
  yield* idsTwice(opened);
  yield* wrongLists(parts);
  yield* leavesOut(parts);
  yield* headingsSkipped(opened);
  const read = wordsRead(parts);
  yield* wrongWords(read);
  yield* saidTwice(read);
}

export function* wrongHtml(pages, sheets, top) {
  const styled = new Set(
    sheets
      .flatMap(rulesIn)
      .flatMap(({ selector }) => [...selector.matchAll(/\.([a-z][\w-]*)/g)].map(([, name]) => name)),
  );
  for (const [path, html] of pages) {
    const isThere = (address) =>
      [
        posix.join(top, posix.dirname(path), address),
        posix.join(top, PAGE, address),
        posix.join(top, PAGE, "public", address),
      ].some(existsSync);
    yield* [...wrongPage(html, { styled, isThere })].map((says) => `${path}:${says}`);
  }
}
