import parser from "postcss-selector-parser";
import values from "postcss-value-parser";
import { excepted } from "./excepted.mjs";
import { SRC } from "./reading.mjs";
import { compoundsIn, DECLARE_TOKENS, declarationsIn, rulesIn } from "./sheets.mjs";
import { jobsOf } from "./token_jobs.mjs";

const TOKENS = "phone_page/page/src/look/tokens.css";
const MAY_SAY = Object.fromEntries(
  `
-webkit-box-orient: vertical
-webkit-line-clamp: count
-webkit-tap-highlight-color: transparent
-webkit-text-size-adjust: 100%
align-items: baseline center flex-start
align-self: center stretch
aspect-ratio: count
background: <ground> none
background-image: <ground>
background-position: left right
background-repeat: no-repeat
background-size: <size>
border: <line> none
border-bottom-left-radius: <corner> 0
border-bottom-right-radius: <corner> 0
border-radius: <corner> 0
border-top-left-radius: <corner> 0
border-top-right-radius: <corner> 0
bottom: <place> 0 100%
box-shadow: <shadow>
box-sizing: border-box
color: <words> inherit
column-gap: <space>
container-type: inline-size size
content: <marks>
display: -webkit-box block flex grid inline-block inline-grid none
fill: <ground> none
filter: <shadow>
flex: <size> auto count none
flex-direction: column
flex-shrink: count
flex-wrap: wrap
font: inherit
font-family: <font>
font-size: <text> inherit
font-weight: <weight>
gap: <space> 0
grid-area: count
grid-auto-flow: dense
grid-column: count
grid-template-columns: <size> 1fr auto-fit
height: <size> 0 100% auto
inset: <place> 0 auto
inset-inline-start: <place>
isolation: isolate
justify-content: center flex-end space-between
left: <place> 0
letter-spacing: <letters>
line-height: <height>
list-style: none
margin: <space> 0
margin-block: <space>
margin-bottom: <space>
margin-inline-start: <space>
margin-left: auto
margin-right: <space>
margin-top: <space> auto
max-height: <size> 100%
max-width: <size> 100%
min-height: <size> 0
min-width: 0 100%
opacity: <strength> 0
overflow: clip hidden visible
overflow-anchor: none
overflow-wrap: anywhere break-word
overflow-x: clip
overscroll-behavior: none
padding: <space> 0
padding-bottom: <space>
padding-inline-end: <space>
padding-left: <space>
padding-right: <space>
padding-top: <space>
pointer-events: auto none
position: absolute relative
right: <place> 0 100%
scroll-padding: <space> 0
stop-color: <ground>
stroke: <line>
stroke-width: <size>
text-align: center end start
text-decoration: none
text-overflow: ellipsis
text-wrap: balance pretty
top: <place> 0
touch-action: none pan-y
transform: <moved> none
transform-origin: <place> left
vertical-align: <place>
visibility: hidden
white-space: normal nowrap pre
width: <size> 100% auto
word-break: break-all keep-all
z-index: <layer> auto
`
    .trim()
    .split("\n")
    .map((line) => line.split(": "))
    .map(([property, said]) => [property, said.split(" ")]),
);
const ONLY_AT = excepted("ONLY_AT of lint/page/styles.mjs", {
  '.row-label::after content: attr(data-strongest) / ""':
    "a label keeps the room it takes once it is strong, so nothing beside it moves, and nobody hears it twice",
  ".field outline: none": "the line around a field turns blue once somebody types in it, which shows where they are",
  ".groups-list overflow-y: auto": "a person's Groups can be too many for the panel",
  ".menu position: fixed":
    "the Menu is pulled out from anywhere on the page, and ends above Safari's controls (ADR 194)",
  ".menu-list overflow-y: auto": "the Menu is pinned, and its rows can be too many for a short phone",
  ".naming position: fixed": "a Voice is named above the keyboard, over whatever the page shows (ADR 194)",
  ".panel-leaf scroll-behavior: smooth":
    "only the browser can glide a box that it scrolls to bring what was opened into view",
  ".panel-leaf.open overflow-y: auto": "what an open panel holds can be too long for its room",
  ".receipt > .receipt-name text-transform: uppercase": "a paper receipt prints the shop's name in capitals",
});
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
  strength: /^--(?:shown|pressed|over-dim)$/,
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
  strength: "how see-through something is",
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
const PLAIN_PAGE = "phone_page/page/about/about.css";
export const WHOLE_PAGE = `${SRC}page.css`;

const written = (nodes) => values.stringify(nodes).trim();

const jobOf = (token) => {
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
  return `${token} isn't the token of ${SAID[wanted] ?? "a place"}, which ${property} takes. Name one for this in ${TOKENS}, defined from ${token} if the two must agree`;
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

const isAllowed = ({ type, value }, said) => {
  if (type === "string") {
    return said.includes("<marks>") && !/\p{L}/u.test(value.replaceAll(/\\[\da-f]+/gi, ""));
  }
  return said.includes(value) || (said.includes("count") && /^-?\d$/.test(value)) || value === "/";
};

function* wrongValue({ prop: property, value }) {
  const said = MAY_SAY[property] ?? [];
  const jobs = property.startsWith("--")
    ? jobOf(property)
    : said.filter((each) => each.startsWith("<")).map((each) => each.slice(1, -1));
  for (const node of values(value).nodes) {
    if (node.type === "function") {
      yield* wrongFunction(node, { property, jobs, isWorkedOut: false });
    } else if (!(["div", "space"].includes(node.type) || isAllowed(node, said))) {
      const may = said.map((each) => (each.startsWith("<") ? (SAID[each.slice(1, -1)] ?? each) : each));
      const mend = `It may say ${may.join(", ")}. A size, a colour or a strength is a token of ${TOKENS}, whose name says what it is for`;
      yield `${property} may not say ${written([node])} here. ${mendOf(property) ?? mend}`;
    }
  }
}

const mendOf = (property) => MENDS.find(([of]) => of.test(property))?.[1];

function wrongProperty({ prop }) {
  if (prop.startsWith("--") || Object.hasOwn(MAY_SAY, prop)) {
    return null;
  }
  return `No sheet of the page says ${prop}. ${mendOf(prop) ?? "Lay it out as the rest is, or add it to MAY_SAY of lint/page/styles.mjs with the few things it may say"}`;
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
  for (const selector of path === WHOLE_PAGE ? [] : root.nodes) {
    if (!/\.[a-z]/.test(String(selector)) || subjectOf(selector).parts[0].value === "html") {
      yield `${String(selector).trim()} dresses every such tag on the page. Give what is meant a class. What all of them share is page.css's to say`;
    }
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

export function* wrongStyles(sheets) {
  for (const sheet of sheets) {
    yield* wrongAtRules(sheet);
    const isOfTokens = DECLARE_TOKENS.has(sheet.path);
    yield* rulesIn(sheet).flatMap((rule) => [...(isOfTokens ? wrongAmongTokens : wrongRule)(sheet.path, rule)]);
  }
}
