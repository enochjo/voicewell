import { readdirSync, readFileSync } from "node:fs";
import { posix } from "node:path";
import postcss from "postcss";
import parser from "postcss-selector-parser";
import { MADE } from "./by_code.mjs";
import { alike, excepted } from "./excepted.mjs";
import { SRC } from "./reading.mjs";
import { UNKNOWN } from "./worn.mjs";

const SITE = SRC.replace(/src\/$/, "");
export const DECLARE_TOKENS = new Set([`${SRC}look/palette.css`, `${SRC}look/tokens.css`]);
const LOOKS_INSIDE = new Set([":has", ":is", ":not", ":where"]);
const INSIDE = new Set([" ", ">"]);
const SHARED = excepted("SHARED of lint/page/sheets.mjs", {
  ...alike(
    "--accent --accent-text --accent-wash --on-accent --dim --disabled --ink --shown",
    "a colour or a strength of ink means one thing on every screen, so all that means it changes at once",
  ),
  ...alike(
    "--page --pill --surface --bubble",
    "each is what things lie on, and what lies on the same ground must match it",
  ),
  ...alike(
    "--space-s --space-m --space-l --layer-over --layer-under",
    "the steps of space, and what lies over what, are one scale for the whole page",
  ),
  ...alike(
    "--text-caption --text-control --text-small --text-title --weight-strong",
    "words of one importance are of one size and weight everywhere",
  ),
  ...alike(
    "--round --button --choice --icon --head --over-r",
    "one kind of thing is of one size and one corner wherever it is drawn, and its neighbours are measured by it",
  ),
  ...alike(
    "--bubble-in --bubble-in-bottom --bubble-in-side --bubble-r --bubble-r-sharp --circle-column --message-gap",
    "all that Voicewell and people say hangs on the same lines, so every message is laid out by these",
  ),
  ...alike(
    "--panel-in-end --panel-tallest --seam --own-size --turned-over",
    "it is one fact about how things fit, fold or turn, and what fits together must hold the same one",
  ),
  ...alike(
    "--page-height --page-left --page-right --page-top",
    "it is where the screen itself ends, clear of the clock and Safari's controls",
  ),
  "--speaker-fill": "whatever a person said is in that person's own colour",
});

export function sheetsIn(top) {
  return readdirSync(`${top}/${SITE}`, { recursive: true, encoding: "utf8" })
    .filter((path) => path.endsWith(".css") && !/(?:^|\/)(?:dist|node_modules)\//.test(path))
    .toSorted()
    .map((path) => ({ path: `${SITE}${path}`, root: postcss.parse(readFileSync(`${top}/${SITE}${path}`, "utf8")) }));
}

const isWritten = (words, name) =>
  words.has(name) ||
  [...words].some((word) => {
    const at = word.indexOf(UNKNOWN);
    return (
      at !== -1 &&
      word !== UNKNOWN &&
      name.startsWith(word.slice(0, at)) &&
      name.endsWith(word.slice(word.lastIndexOf(UNKNOWN) + 1))
    );
  });

export function compoundsIn(selector) {
  const compounds = [{ by: null, parts: [] }];
  for (const node of selector.nodes) {
    if (node.type === "combinator") {
      compounds.push({ by: node.value.trim() || " ", parts: [] });
    } else {
      compounds.at(-1).parts.push(node);
    }
  }
  return compounds.filter(({ parts }) => parts.length > 0);
}

export class Worn {
  #drawn;
  #inHtml;
  #htmlTags;

  constructor(drawn, html) {
    this.#drawn = drawn;
    this.#inHtml = new Set([...html.matchAll(/\sclass="([^"]*)"/g)].flatMap(([, classes]) => classes.split(/\s+/)));
    this.#htmlTags = new Set(["html", ...[...html.matchAll(/<([a-z][a-z\d]*)/g)].map(([, tag]) => tag)]);
  }

  get untraced() {
    return this.#drawn.elements.filter(({ words }) => words.has(UNKNOWN)).map(({ of }) => of.page);
  }

  #wearing({ parts }) {
    const names = parts.filter(({ type }) => type === "class").map(({ value }) => value);
    const [tag] = parts.filter(({ type }) => type === "tag").map(({ value }) => value);
    if (names.length === 0 && (tag === undefined || this.#htmlTags.has(tag))) {
      return null;
    }
    const found = this.#drawn.elements.filter(
      (one) =>
        names.every((name) => isWritten(one.words, name)) &&
        (tag === undefined || one.tag === tag || (one.of === null && MADE.has(tag))),
    );
    const isInHtml = names.every((name) => this.#inHtml.has(name));
    return {
      names: names.length === 0 ? [tag] : names,
      found: isInHtml && names.length > 0 ? [...found, { of: null }] : found,
    };
  }

  #isInside(outer, inner) {
    return inner.some(
      ({ of }) =>
        of === null || outer.some((one) => one.of === null || this.#drawn.above(of.node, of.page).has(one.of.node)),
    );
  }

  *wrongIn(selector) {
    let outer = null;
    for (const compound of compoundsIn(selector)) {
      const worn = this.#wearing(compound);
      if (worn !== null) {
        yield* this.#wrongTogether(worn, INSIDE.has(compound.by) ? outer : null);
      }
      yield* this.#wrongWithin(compound, worn);
      outer = worn ?? outer;
    }
  }

  *#wrongTogether(worn, outer) {
    if (worn.found.length === 0) {
      yield `Nothing drawn is or has the class ${worn.names.join(" and ")}. Take its style out`;
    } else if (outer !== null && outer.found.length > 0 && !this.#isInside(outer.found, worn.found)) {
      yield `Nothing with the class ${worn.names.join(" and ")} is ever drawn inside ${outer.names.join(" and ")}. Take its style out`;
    }
  }

  *#wrongWithin({ parts }, worn) {
    const looked = parts.filter(({ type, value }) => type === "pseudo" && LOOKS_INSIDE.has(value));
    for (const { value, nodes } of looked) {
      for (const inner of nodes) {
        yield* this.wrongIn(inner);
        yield* value === ":has" ? this.#wrongHeld(inner, worn) : [];
      }
    }
  }

  *#wrongHeld(inner, worn) {
    const held = this.#wearing(compoundsIn(inner)[0]);
    if (held !== null && held.found.length > 0) {
      yield* this.#wrongTogether(held, worn);
    }
  }
}

export function rulesIn({ root }) {
  const rules = [];
  root.walkRules((rule) => {
    rules.push(rule);
  });
  return rules;
}

export function declarationsIn(within) {
  const found = [];
  within.walkDecls((declaration) => {
    found.push(declaration);
  });
  return found;
}

export const selectorsOf = (rule) => parser().astSync(rule.selector).nodes;

function* selectorsIn(sheet) {
  for (const rule of rulesIn(sheet)) {
    for (const selector of selectorsOf(rule)) {
      yield { selector, at: `${sheet.path}:${rule.source.start.line}` };
    }
  }
}

export function* wornByNothing(sheets, worn) {
  const unseen = new Set(worn.untraced.flatMap((page) => [...sheetsTakenIn(page)]));
  for (const sheet of sheets.filter(({ path }) => !unseen.has(path))) {
    for (const { selector, at } of selectorsIn(sheet)) {
      for (const says of worn.wrongIn(selector)) {
        yield `${at}: looks.dead: ${says}`;
      }
    }
  }
}

export const sheetsTakenIn = (page) =>
  new Set(
    page.file.statements
      .filter((each) => each.moduleSpecifier?.text?.endsWith(".css"))
      .map((each) => posix.join(SRC, posix.dirname(page.path), each.moduleSpecifier.text)),
  );

export function* takenInByNothing(sheets, pages) {
  const taken = new Set(pages.flatMap((page) => [...sheetsTakenIn(page)]));
  for (const { path } of sheets.filter(({ path: each }) => each.startsWith(SRC) && !DECLARE_TOKENS.has(each))) {
    if (!taken.has(path)) {
      yield `${path}:1: looks.not-taken-in: No part of the page imports this sheet, so nothing wears it. Import it where its classes are drawn, or take it out`;
    }
  }
}

export function* wornUnseen({ elements }) {
  for (const { of } of elements.filter(({ words }) => words.has(UNKNOWN))) {
    yield `${SRC}${of.page.path}:${of.page.lineOf(of.node)}: looks.untraced: Lint can't tell which classes this wears, so it can't tell which styles nothing wears. Join them with worn() of look/worn.ts, and hand it words written out here, or a value whose type names the few there are`;
  }
}

const SET_BY_SHEETS = excepted("SET_BY_SHEETS of lint/page/sheets.mjs", {
  "--cue-fill": "words still to come are cued in the colour of whoever speaks, once Voicewell knows who that is",
  "--ink-spent": "it is mixed from the colour of the one person whose shape it inks",
  "--speaker-fill": "it is the colour of the one person who said this",
  "--speaker-ink": "it is the colour of the one person who said this",
  "--under-widest": "what folds away under a bubble is as wide as bubbles may be, not as what it lies under",
});

export function* tokensSetInSheets(sheets) {
  for (const { path, root } of sheets.filter(({ path: each }) => !DECLARE_TOKENS.has(each))) {
    const set = declarationsIn(root).filter(({ prop }) => prop.startsWith("--"));
    for (const { prop, source } of set.filter((declaration) => !SET_BY_SHEETS.lets(declaration.prop))) {
      yield `${path}:${source.start.line}: looks.set-here: ${prop} means something else from here in, and look/tokens.css doesn't say so. Name a token there for this job. If a part must choose its value, name it in SET_BY_SHEETS of lint/page/sheets.mjs, with why`;
    }
  }
}

const wornIn = ({ path, root }) =>
  declarationsIn(root).flatMap(({ value, source }) =>
    [...value.matchAll(/var\(\s*(--[\w-]+)/g)].map(([, token]) => ({ token, path, line: source.start.line })),
  );

export function* tokensOfOneSheet(sheets) {
  const worn = sheets.filter(({ path }) => !DECLARE_TOKENS.has(path)).flatMap(wornIn);
  for (const { token, path, line } of worn) {
    const other = worn.find((each) => each.token === token && each.path !== path)?.path;
    if (other !== undefined && !SHARED.lets(token)) {
      yield `${path}:${line}: looks.one-sheet: ${token} is worn here and in ${other}, so a change for one moves the other. Name one for the borrower's own job in look/tokens.css. If it means the same wherever it is worn, name it in SHARED of lint/page/sheets.mjs, with why`;
    }
  }
}
