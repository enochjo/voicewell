import parser from "postcss-selector-parser";
import values from "postcss-value-parser";
import { excepted } from "./excepted.mjs";
import { MAY_SAY, ONLY_AT } from "./may_say.mjs";
import { SRC } from "./reading.mjs";
import { compoundsIn, DECLARE_TOKENS, declarationsIn, rulesIn } from "./sheets.mjs";
import { jobsOf } from "./token_jobs.mjs";

const TOKENS = "phone_page/page/src/look/tokens.css";
const MENDS = [
  [
    /^overflow/,
    "A place scrolls as the whole page, so that what scrolls passes under the clock and Safari's controls; in a box it stops short of them. Let the page scroll, and to cut off what sticks out write overflow: hidden",
  ],
  [
    /^position$/,
    "Safari cuts off whatever is pinned, its shadow too, in a hard line where its controls start. Let it scroll with the page, or place it as absolute inside something that does",
  ],
  [
    /^(?:transition|animation|view-transition|offset|scroll-timeline|scroll-behavior|interpolate-size)/,
    "Motion runs through phone_page/page/src/look/motion.ts",
  ],
  [/^content$/, "Words are drawn by the page, where lint and a screen reader find them. Write them in the view"],
  [/^text-transform$/, "Voicewell never shouts. Write the words as they are to be read"],
  [/^outline/, "Without its ring, nobody using a keyboard sees where they are. Leave it"],
  [
    /^(?:display: none|visibility: |pointer-events: none|opacity: 0|height: 0)/,
    "This hides what core/ says is shown, or stops it being tapped, and core/ wouldn't know. Leave it out of what a function of core/ shows. If it only fades, folds or lies under what is tapped, name it in ONLY_AT of lint/page/may_say.mjs, with why",
  ],
  [
    /^opacity$/,
    "What is see-through is pale, and its contrast isn't checked. Give words that matter less --dim. If a whole part is out of use for a while, name it in ONLY_AT of lint/page/may_say.mjs, with why",
  ],
  [
    /^(?:text-overflow|-webkit-line-clamp|white-space: )/,
    "Words cut off here can't be read anywhere else. Let them wrap. If only a name somebody made is cut, wear made-name, or name this in ONLY_AT of lint/page/may_say.mjs, with why",
  ],
];
const COLOURS = {
  words: /^--(?:ink|dim|mic-on|on-[a-z]+|speaker-(?:\d+|ink)|[\w-]+-text)$/,
  ground:
    /^--(?:page|page-dimmed|bubble|panel|pill|surface|track|disabled|bar-rest|accent|accent-wash|danger|switch-on|tab|veil|qr-ink|separator|corrected-glow|speaker-ink|ink-spent|inked|speaker-tint|[\w-]+-(?:fill|cut))$/,
  line: /^--(?:outline-ink|field-line(?:-typing)?|[\w-]+-stroke)$/,
};
const LENGTHS = {
  space:
    /^--(?:space-[a-z]+|seam|start-up-lap|[\w-]+-(?:gap|in|in-[a-z]+|apart|room)|page-(?:top|right|bottom|left)|place-bottom)$/,
};
const OTHERS = {
  ...COLOURS,
  ...LENGTHS,
  strength: /^--(?:shown|pressed)$/,
  motion: /^--motion-/,
  shadow: /^--(?:[\w-]+-shadow|glow-spread|corrected-glow)$/,
};
const SAID = {
  corner: "a corner, --...-r",
  font: "a font, --font-...",
  ground: "a colour behind something, --...-fill",
  height: "a height of line, --line-...",
  layer: "a layer, --layer-...",
  letters: "a space between letters, --...-letter-spacing",
  line: "a line drawn, --...-stroke",
  shadow: "a shadow, --...-shadow",
  size: "a size, by a name that isn't a space's or a colour's",
  space: "a space, --...-gap",
  strength: "how see-through something is, --shown or --pressed",
  text: "a size of text, --text-...",
  weight: "a weight of text, --weight-...",
  words: "a colour of text, --...-text",
};
const FUNCTIONS = {
  space: ["calc", "max", "min"],
  place: ["calc", "max", "min"],
  size: ["calc", "max", "min", "minmax", "repeat", "round"],
  ground: ["color-mix", "radial-gradient"],
  moved: ["calc", "rotate", "scale", "translateX", "translateY"],
};
const INSIDE = {
  "color-mix": ["in", "srgb"],
  "radial-gradient": ["at", "bottom", "circle", "left", "right", "top"],
  repeat: ["1fr", "auto-fit"],
  minmax: ["1fr"],
  round: ["down"],
};
const WORKS_OUT = new Set(["calc", "max", "min", "minmax", "round"]);
const NEVER_WORN = /^--(?:black|grey|shade|white)(?:-|$)/;
const PSEUDOS = new Set([
  ...["::-webkit-scrollbar", "::after", "::before", "::placeholder", ":active", ":disabled", ":focus", ":has", ":is"],
  ...[":last-child", ":not", ":root"],
]);
const TOLD_BY = /^(?:aria-[a-z]+|inert|role)$/;
const ANY_TOUCHED = /:(?:active|focus)/;
const TOUCHED = /:(?:active|focus)$/;
const WHILE_TOUCHED = new Set(["border", "opacity", "pointer-events"]);
const BY_ANOTHER = /:has\(|[~+](?![^[]*\])/;
const HIDES = /^(?:opacity|pointer-events|visibility)$|^display: none$|^(?:max-)?(?:height|width): 0$/;
const AT_RULES = new Set([
  "media (prefers-reduced-motion: no-preference)",
  "media (prefers-reduced-motion: reduce)",
  "property --safe-area-bottom",
  "property --shortest-page",
  "property --visible-height",
]);
const BREAKS_AT = excepted("BREAKS_AT of lint/page/styles.mjs", {
  "(max-height: 31em)": "the Menu scrolls once a phone is too short for its rows",
});
const DRESSED_EVERYWHERE = new Set(["a", "body", "button", "html", "input"]);
const PLAIN_PAGE = "phone_page/page/about/about.css";
export const WHOLE_PAGE = `${SRC}page.css`;

const written = (nodes) => values.stringify(nodes).trim();

export const jobOf = (token) => {
  const named = jobsOf(token);
  const others = Object.entries(OTHERS).flatMap(([job, names]) => (names.test(token) ? [job] : []));
  const jobs = [...named, ...others];
  return jobs.length > 0 ? jobs : ["size"];
};

const isALength = (job) => job === "size" || job === "space";

function fits(job, wanted, isWorkedOut) {
  if (wanted === job || wanted === "moved") {
    return true;
  }
  return isALength(job) && (wanted === "place" || (isWorkedOut && isALength(wanted)));
}

function wrongToken(node, { property, jobs, isWorkedOut }) {
  const [{ value: token }, ...rest] = node.nodes;
  if (rest.length > 0) {
    return `${token} is given something to fall back on, which hides that it is missing. Set the token where it is needed, or its usual value in ${TOKENS}`;
  }
  if (NEVER_WORN.test(token)) {
    return `${token} says a colour, not what it is for. Name the job in ${TOKENS}, with this as its value`;
  }
  const its = jobOf(token);
  if (jobs.length === 0 || its.some((job) => jobs.some((each) => fits(job, each, isWorkedOut)))) {
    return null;
  }
  const [wanted] = jobs;
  const mend = `Name one for this in ${TOKENS}, defined from ${token} if the two must agree`;
  return `${token} isn't the token of ${SAID[wanted] ?? "a place"}, which ${property} takes. ${mendOf(property) ?? mend}`;
}

const isTurnedRound = (nodes, at) =>
  nodes[at].value === "-1" && nodes.slice(at + 1).find(({ type }) => type !== "space")?.value === "*";

const beforeIt = (nodes, at) => nodes.findLastIndex((_, one) => one < at && nodes[one].type !== "space");

function wrongWord(nodes, at, by) {
  const { value } = nodes[at];
  if (/^[+\-*/]$/.test(value)) {
    const makesOne = /^[*/]$/.test(value) && !isTurnedRound(nodes, beforeIt(nodes, at));
    return makesOne ? `This works a new size out of others. Give it a token in ${TOKENS}, and work it out there` : null;
  }
  return isTurnedRound(nodes, at) || (INSIDE[by] ?? []).includes(value)
    ? null
    : `${value} is written straight into ${by}(). Give it a token in ${TOKENS}, whose name says what it is for`;
}

const said = new Set();

function* wrongInside({ value: by, nodes }, told) {
  const worn = nodes.filter(({ type, value }) => type === "function" && value === "var").map((node) => written([node]));
  if (new Set(worn).size < worn.length) {
    yield `This makes a new size of one token, taken more than once. Give it a token in ${TOKENS}, and work it out there`;
  }
  const asked = { ...told, isWorkedOut: told.isWorkedOut || WORKS_OUT.has(by) };
  for (const [at, node] of nodes.entries()) {
    const wrong = node.type === "word" ? wrongWord(nodes, at, by) : null;
    yield* wrong === null ? [] : [wrong];
    yield* node.type === "function" ? wrongFunction(node, asked) : [];
  }
}

function* wrongFunction(node, told) {
  if (node.value === "var") {
    const wrong = wrongToken(node, told);
    yield* wrong === null ? [] : [wrong];
  } else if (node.value === "" || told.jobs.some((job) => (FUNCTIONS[job] ?? []).includes(node.value))) {
    yield* wrongInside(node, told);
  } else {
    const mend = mendOf(told.property) ?? `Give what it makes a token in ${TOKENS}`;
    yield `${node.value}() isn't one that ${told.property} may work with. ${mend}`;
  }
}

const isAllowed = ({ type, value }, may) => {
  if (type === "string") {
    return may.includes("<marks>") && !/\p{L}/u.test(value.replaceAll(/\\[\da-f]+/gi, ""));
  }
  return may.includes(value) || (may.includes("count") && /^-?\d$/.test(value)) || value === "/";
};

function* wrongValue({ prop: property, value }) {
  const words = MAY_SAY[property] ?? [];
  const jobs = property.startsWith("--")
    ? jobOf(property)
    : words.filter((each) => each.startsWith("<")).map((each) => each.slice(1, -1));
  for (const node of values(value).nodes) {
    said.add(`${property}: ${node.value}`);
    if (node.type === "function") {
      yield* wrongFunction(node, { property, jobs, isWorkedOut: false });
    } else if (!(["div", "space"].includes(node.type) || isAllowed(node, words))) {
      const may = words.map((each) => (each.startsWith("<") ? (SAID[each.slice(1, -1)] ?? each) : each));
      const mend = `It may say ${may.join(", ")}. A size, a colour or a strength is a token of ${TOKENS}, whose name says what it is for`;
      yield `${property} may not say ${written([node])} here. ${mendOf(property, node.value) ?? mend}`;
    }
  }
}

const mendOf = (property, value) => MENDS.find(([of]) => of.test(property) || of.test(`${property}: ${value}`))?.[1];

function wrongProperty({ prop }) {
  if (prop.startsWith("--") || Object.hasOwn(MAY_SAY, prop)) {
    return null;
  }
  return `${prop} isn't for a sheet of the page to say. ${mendOf(prop) ?? "Lay this out as the rest is, with what MAY_SAY of lint/page/may_say.mjs lists. If this one place can't be drawn without it, name it in ONLY_AT there, with why"}`;
}

function* wrongIn(rule, declaration) {
  const { prop, value } = declaration;
  const wrong = [wrongProperty(declaration)].filter((each) => each !== null);
  const all = wrong.length > 0 ? wrong : [...wrongValue(declaration)];
  if (all.length > 0 && !ONLY_AT.lets(`${rule.selector} ${prop}: ${value}`)) {
    yield* all;
  }
  if (declaration.important) {
    yield "This wins over every other rule, so the next change here does nothing. Mend the rule it fights";
  }
}

function wrongPart(node) {
  if (node.type === "pseudo" && !PSEUDOS.has(node.value)) {
    return `${node.value} goes by something core/ doesn't know, or by a place in a row. Draw it from what core/ shows, by a class. A sheet may ask for ${[...PSEUDOS].join(" ")}`;
  }
  if (node.type === "attribute" && !TOLD_BY.test(node.attribute)) {
    return "A look goes by a class, or by what is said aloud of a thing, not by data. Give this a class, drawn from what core/ shows";
  }
  return null;
}

const subjectOf = (selector) => compoundsIn(selector).at(-1);

function dressesEveryTag(selector, isWholePage) {
  const { parts } = subjectOf(selector);
  const [{ type, value }] = parts;
  if (isWholePage) {
    return type === "tag" && !DRESSED_EVERYWHERE.has(value) && parts.every((each) => each.type !== "class");
  }
  return !/\.[a-z]/.test(String(selector)) || value === "html";
}

function reachesAnyTag(selector) {
  const { by, parts } = subjectOf(selector);
  return by === " " && parts.some(({ type }) => type === "tag") && parts.every(({ type }) => type !== "class");
}

function* wrongSelector(path, rule) {
  const root = parser().astSync(rule.selector);
  const wrong = [];
  root.walk((node) => {
    wrong.push(wrongPart(node));
  });
  yield* wrong.filter((each) => each !== null);
  for (const selector of path === PLAIN_PAGE ? [] : root.nodes.filter(reachesAnyTag)) {
    yield `${String(selector).trim()} reaches into every part drawn inside, whoever draws it. Go one step down with >, or give what is meant a class`;
  }
  for (const selector of root.nodes.filter((each) => dressesEveryTag(each, path === WHOLE_PAGE))) {
    yield `${String(selector).trim()} dresses every such tag on the page, whoever draws it. Give what is meant a class. Only ${[...DRESSED_EVERYWHERE].join(", ")} are the same everywhere, and page.css says how`;
  }
}

function* wrongWhileTouched(rule) {
  const touched = rule.selectors.filter((each) => ANY_TOUCHED.test(each));
  const isAnyOther = touched.some((each) => ANY_TOUCHED.test(each.replace(TOUCHED, "")));
  for (const { prop } of touched.length > 0 ? declarationsIn(rule) : []) {
    if (isAnyOther || !WHILE_TOUCHED.has(prop)) {
      yield "What a finger or the keyboard is on may look pressed, and shows or hides nothing, as core/ wouldn't know. Report the tap, and draw what it opens from core/, by a class";
    }
  }
}

const hidesByAnother = (rule) =>
  BY_ANOTHER.test(rule.selector) &&
  declarationsIn(rule).some(({ prop, value }) => HIDES.test(prop) || HIDES.test(`${prop}: ${value}`));

function* wrongAtRules({ path, root }) {
  const found = [];
  root.walkAtRules((rule) => {
    found.push(rule);
  });
  for (const { name, params, source } of found) {
    const isOurSheet = name === "import" && /^"\.{1,2}\/[\w/.]+\.css"$/.test(params);
    if (!(isOurSheet || AT_RULES.has(`${name} ${params}`) || (name === "container" && BREAKS_AT.lets(params)))) {
      yield `${path}:${source.start.line}: styles.asks: @${name} ${params} isn't one a sheet may ask. The page lays itself out by its tokens, is only ever light, and moves by look/motion.ts. What a short phone needs goes under :root.tight in ${TOKENS}. If it can't, name it in BREAKS_AT of lint/page/styles.mjs, with why`;
    }
  }
}

const wrongDeclared = (path, rule) =>
  declarationsIn(rule).flatMap((declaration) =>
    [...wrongIn(rule, declaration)].map((says) => `${path}:${declaration.source.start.line}: styles.says: ${says}`),
  );

function* wrongRule(path, rule) {
  const at = `${path}:${rule.source.start.line}`;
  yield* [...wrongSelector(path, rule)].map((says) => `${at}: styles.selector: ${says}`);
  yield* [...wrongWhileTouched(rule)].map((says) => `${at}: styles.touched: ${says}`);
  if (hidesByAnother(rule)) {
    yield `${at}: styles.neighbours: This hides or stops one part by what else stands on the page, and core/ wouldn't know. Settle it in a function of core/ whose name says Shown, and give the part a class of its own`;
  }
  yield* wrongDeclared(path, rule);
}

function* wrongAmongTokens(path, rule) {
  const isTheirs = /^:root(?:\.tight)?$/.test(rule.selector);
  const wrong = declarationsIn(rule).find(({ prop }) => !(prop.startsWith("--") || prop === "color-scheme"));
  if (!isTheirs || wrong !== undefined) {
    yield `${path}:${rule.source.start.line}: styles.selector: This sheet names the tokens and dresses nothing, so nobody would look for a style here. Say it in the sheet of the part that draws it`;
  }
}

const isSaid = (property, word) =>
  /^<|^count$/.test(word)
    ? [...said].some((each) => each.startsWith(`${property}: `))
    : said.has(`${property}: ${word}`);

function* unsaid() {
  for (const [property, words] of Object.entries(MAY_SAY)) {
    for (const word of words.filter((each) => !isSaid(property, each))) {
      yield `lint/page/may_say.mjs:1: exceptions.unneeded: MAY_SAY lets ${property} say ${word}, and no sheet does. Take it out`;
    }
  }
}

export function* wrongStyles(sheets) {
  for (const sheet of sheets) {
    yield* wrongAtRules(sheet);
    const isOfTokens = DECLARE_TOKENS.has(sheet.path);
    yield* rulesIn(sheet).flatMap((rule) => [...(isOfTokens ? wrongAmongTokens : wrongRule)(sheet.path, rule)]);
  }
  yield* unsaid();
}
