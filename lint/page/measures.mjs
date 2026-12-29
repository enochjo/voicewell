import values from "postcss-value-parser";
import { tokensIn } from "./colours.mjs";
import { excepted } from "./excepted.mjs";
import { compoundsIn, declarationsIn, rulesIn, selectorsOf } from "./sheets.mjs";
import { jobOf } from "./styles.mjs";

const ROOT_TEXT = 17;
const PIXELS = { "": 1, "%": 0.16, em: ROOT_TEXT, px: 1, rem: ROOT_TEXT, s: 1, vw: 3.75 };
const UNITS = new Set([...Object.keys(PIXELS), "cqh", "deg", "dvh", "svh"]);
const WORKS_OUT = { max: Math.max, min: Math.min, round: (length) => length };
const LEAST_TYPED = 16;
const LEAST_TAPPED = 44;
const LEAST_SET_CLOSE = 30;
const MAY_BE = {
  layer: { least: -1, most: 2, why: "Under, veil and over are all the layers, so nothing outbids another" },
  letters: { least: -0.5, most: 4, why: "Letters closer than this touch, and further apart they are no longer a word" },
  motion: {
    least: 0.01,
    most: 0.5,
    why: "Whoever tapped waits for as long as this lasts. If nobody waits for its end, name it in LASTS_LONGER of lint/page/measures.mjs, with why",
  },
  strength: { least: 0.1, most: 1, why: "What is fainter is hidden, and only core/ settles what is shown" },
  text: { least: 12, most: 48, why: "Smaller words can't be read, and larger ones don't fit a phone" },
  weight: { least: 400, most: 600, why: "The page has two weights, --weight-plain and --weight-strong" },
};
const ONLY = { font: ["--font-page", "--font-receipt"], weight: ["--weight-plain", "--weight-strong"] };
const LASTS_LONGER = excepted("LASTS_LONGER of lint/page/measures.mjs", {
  "--motion-cue": "it goes round for as long as somebody is speaking, and nobody waits for its end",
  "--motion-fill": "the loading bar moves on as slowly as the start it stands for",
  "--motion-unroll": "the Receipt comes out as paper from a till does, and can be read meanwhile",
  "--motion-wait": "a dot breathes until the Receipt has come, and nobody waits for its end",
  "--motion-words-turned": "each word turns over quickly, one after another along a whole line",
});
const SET_CLOSE = excepted("SET_CLOSE of lint/page/measures.mjs", {
  "--about-link": "the link stands alone at the end of the page, with nothing near it to tap by mistake",
  "--choice": "every language stands in sight at once on a short phone, and each is half the panel wide",
  "--circle": "it grows with its letter, and can be tapped for --circle-tap-room around it, which makes 44px",
  "--head": "the Credits at the top stand alone, with nothing near them to tap by mistake",
  "--naming-remember": "the whole line is the switch, and the keyboard leaves its card little room",
  "--row": "a row is as wide as the page, and a short phone must hold them all",
  "--row-inside": "a row is as wide as the panel, and a short phone must hold them all",
});

function ofWord(word) {
  const { number, unit } = values.unit(word) || {};
  return PIXELS[unit] === undefined ? null : Number(number) * PIXELS[unit];
}

function measured(nodes, declared) {
  const [{ type, value, nodes: inner } = {}, ...rest] = nodes;
  if (rest.length > 0 || type !== "function") {
    return rest.length === 0 && type === "word" ? ofWord(value) : null;
  }
  if (value === "var") {
    return measuredAs(inner[0].value, declared);
  }
  const parts = values.stringify(inner).split(",");
  const lengths = parts.map((each) => measured(values(each.trim()).nodes, declared));
  return lengths.includes(null) ? null : (WORKS_OUT[value]?.(...lengths) ?? null);
}

const measuredAs = (token, declared) => measured(values(declared.get(token) ?? "").nodes, declared);

function* wrongUnits({ value, prop, at }) {
  const found = [];
  values(value).walk(({ type, value: word }) => {
    found.push(type === "word" ? values.unit(word) : false);
  });
  for (const { number, unit } of found.filter((each) => each !== false && !UNITS.has(each.unit))) {
    yield `${at}: tokens.measure: ${prop} is measured by ${number}${unit}. A phone's height is what Safari leaves of it, dvh or svh, as vh runs on under its controls. Measure the rest in em, px or vw`;
  }
}

function isOutOfBounds({ prop }, job, declared) {
  const { least, most } = MAY_BE[job];
  const found = measuredAs(prop, declared);
  return found === null || found < least || (found > most && !(job === "motion" && LASTS_LONGER.lets(prop)));
}

function* wrongJob(token, declared) {
  const { prop, at } = token;
  for (const job of jobOf(prop)) {
    if (ONLY[job]?.includes(prop) === false) {
      yield `${at}: tokens.measure: The page has only ${ONLY[job].join(" and ")}, so that it reads as one. Wear one of those, and take ${prop} out`;
    } else if (MAY_BE[job] !== undefined && isOutOfBounds(token, job, declared)) {
      const { least, most, why } = MAY_BE[job];
      yield `${at}: tokens.measure: ${prop} isn't from ${least} to ${most}, as every such token is. ${why}`;
    }
  }
}

function tokensWorn(sheets, { elements }, { tags, property }) {
  const worn = elements.filter(({ tag }) => tags.includes(tag));
  const isWorn = (selector) => {
    const classes = compoundsIn(selector)
      .at(-1)
      .parts.filter(({ type }) => type === "class");
    return classes.length > 0 && worn.some(({ words }) => classes.every(({ value }) => words.has(value)));
  };
  const rules = sheets.flatMap(rulesIn).filter((rule) => selectorsOf(rule).some(isWorn));
  const said = rules.flatMap(declarationsIn).filter(({ prop }) => property.test(prop));
  return new Set(said.flatMap(({ value }) => /^var\((--[\w-]+)\)$/.exec(value)?.[1] ?? []));
}

function* wrongTouched({ prop, at }, long, { tapped, typed }) {
  if (tapped.has(prop) && (long < LEAST_SET_CLOSE || (long < LEAST_TAPPED && !SET_CLOSE.lets(prop)))) {
    yield `${at}: tokens.measure: ${prop} is how high something tapped is, and a finger misses what is under ${LEAST_TAPPED}px. Make it higher. If many must stand close, name it in SET_CLOSE of lint/page/measures.mjs, with why, and never go under ${LEAST_SET_CLOSE}px`;
  }
  if (typed.has(prop) && long < LEAST_TYPED) {
    yield `${at}: tokens.measure: ${prop} is the size of what somebody types, and Safari zooms in on a field whose words are under ${LEAST_TYPED}px. Write max(${LEAST_TYPED}px, ...)`;
  }
}

export function* wrongMeasures(sheets, drawn) {
  const worn = {
    tapped: tokensWorn(sheets, drawn, { tags: ["a", "button", "input"], property: /^(?:min-)?height$/ }),
    typed: tokensWorn(sheets, drawn, { tags: ["input"], property: /^font-size$/ }),
  };
  for (const tokens of tokensIn(sheets).stands) {
    const declared = new Map(tokens.map(({ prop, value }) => [prop, value]));
    for (const each of tokens) {
      yield* wrongUnits(each);
      yield* wrongJob(each, declared);
      yield* wrongTouched(each, measuredAs(each.prop, declared) ?? LEAST_SET_CLOSE, worn);
    }
  }
}
