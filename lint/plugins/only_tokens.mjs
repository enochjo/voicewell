import { readFileSync } from "node:fs";
import postcss from "postcss";
import parser from "postcss-value-parser";
import stylelint from "stylelint";

const RULE = "voicewell/only-tokens";
const FUNCTIONS = new Set([
  ...["attr", "calc", "color-mix", "max", "min", "minmax", "radial-gradient", "repeat", "rotate", "round", "scale"],
  ...["translateX", "translateY", "var"],
]);
const BY_THEMSELVES = new Set(["0", "100%", "1fr"]);
const COUNTS = {
  "-webkit-line-clamp": "it is how many lines there are",
  "aspect-ratio": "it is one side to the other",
  flex: "it is a share of what is left over",
  "flex-shrink": "it is a share of what is missing",
  "grid-area": "it says which rows and columns, by number",
  "grid-column": "it says which columns, by number",
};
const IN_TOKENS = "Give it a token in phone_page/page/src/look/tokens.css, whose name says what it is for";
const SCALE = /^--(?:black|em|grey|shade|share|size|time|white)(?:-|$)/;
const COLOUR = /^(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)$/;

const isANumber = ({ type, value }) => type === "word" && parser.unit(value) !== false;

const isAColour = ({ type, value }) => type === "word" && /^#[\da-f]{3,8}$/i.test(value);

const isTurnedRound = (nodes, at) =>
  nodes[at].value === "-1" && nodes.slice(at + 1).find(({ type }) => type !== "space")?.value === "*";

const written = (nodes) => parser.stringify(nodes).trim();

function* wrongInside(nodes) {
  const worn = nodes.filter(({ type, value }) => type === "function" && value === "var").map((node) => written([node]));
  if (new Set(worn).size < worn.length) {
    yield `This makes a new size of one token, taken more than once. ${IN_TOKENS}, and work it out there`;
  }
  for (const [at, node] of nodes.entries()) {
    if (isAColour(node) || (isANumber(node) && node.value !== "1fr" && !isTurnedRound(nodes, at))) {
      yield `${node.value} is written straight into a function. ${IN_TOKENS}`;
    }
    if (
      /^[*/]$/.test(node.value) &&
      !isTurnedRound(
        nodes,
        nodes.findLastIndex((_, one) => one < at && nodes[one].type !== "space"),
      )
    ) {
      yield `This works a new size out of others. ${IN_TOKENS}, and work it out there`;
    }
    yield* wrongFunction(node);
  }
}

function* wrongFunction(node) {
  if (node.type !== "function") {
    return;
  }
  if (node.value !== "" && !FUNCTIONS.has(node.value)) {
    yield `${node.value}() isn't one that a style sheet may work with. ${IN_TOKENS}`;
  } else if (node.value === "var") {
    yield* wrongToken(node.nodes);
  } else {
    yield* wrongInside(node.nodes);
  }
}

function* wrongToken([token, ...rest]) {
  if (rest.length > 0) {
    yield `${token.value} is given something to fall back on, which hides that it is missing. Set the token where it is needed, or its usual value in phone_page/page/src/look/tokens.css`;
  }
  if (SCALE.test(token.value)) {
    yield `${token.value} says a value, not what it is for. Name the job in phone_page/page/src/look/tokens.css, with this as its value`;
  }
}

function* wrongIn({ prop, value }) {
  const { nodes } = parser(value);
  for (const node of nodes) {
    if (isAColour(node) || (isANumber(node) && !(BY_THEMSELVES.has(node.value) || Object.hasOwn(COUNTS, prop)))) {
      yield `${node.value} is a raw value. ${IN_TOKENS}`;
    }
    yield* wrongFunction(node);
  }
}

const isRaw = (value) => !(/\b(?:var|env)\(/.test(value) || /^-?[01](?:%|px)?$/.test(value)) && /\d|#/.test(value);

function* rawIn({ value }) {
  if (isRaw(value)) {
    yield value.replaceAll(/\s+/g, " ");
  }
  const colours = [];
  parser(value).walk((node) => {
    if (isAColour(node) || (node.type === "function" && COLOUR.test(node.value) && isRaw(written(node.nodes)))) {
      colours.push(written([node]));
    }
  });
  yield* colours.filter((colour) => colour !== value);
}

function scaleBeside({ source }) {
  const file = source.input.file.replace(/tokens\.css$/, "scale.css");
  return declarationsIn(postcss.parse(readFileSync(file, "utf8")));
}

const evened = (value) =>
  value
    .toLowerCase()
    .replace(/^#([\da-f])([\da-f])([\da-f])$/, "#$1$1$2$2$3$3")
    .replaceAll(/(?<![\w#.])\d*\.?\d+/g, (number) => `${Number(number)}`);

function* writtenTwice(root) {
  const scale = isNamed(root, "scale.css") ? [] : scaleBeside(root);
  const first = new Map(scale.map(({ prop, value }) => [evened(value), prop]));
  for (const declaration of declarationsIn(root).filter(({ prop }) => prop.startsWith("--"))) {
    for (const raw of rawIn(declaration)) {
      const named = first.get(evened(raw));
      if (named !== undefined && named !== declaration.prop) {
        yield [
          declaration,
          `${named} is ${raw} already. If the two must always agree, write var(${named}). If not, name the value itself in look/scale.css, as --size-12 is 12px, and write that in both`,
        ];
      }
      first.set(evened(raw), named ?? declaration.prop);
    }
  }
}

function declarationsIn(root) {
  const found = [];
  root.walkDecls((declaration) => {
    found.push(declaration);
  });
  return found;
}

const isNamed = (root, name) => root.source.input.file?.endsWith(`/look/${name}`) === true;

const TOLD_BY = new Set(["inert", "role"]);
const BREAKS_AT = { "(max-height: 31em)": "the Menu scrolls once a phone is too short for its rows" };

function wrongOutside(root) {
  const wrong = [];
  root.walkAtRules("import", (rule) => {
    if (!/^"\.{1,2}\/[\w/.]+\.css"$/.test(rule.params)) {
      wrong.push([
        rule,
        "This takes in a style sheet that lint can't read. Write what it needs in a sheet of the page's own",
      ]);
    }
  });
  root.walkAtRules(/^(?:container|media)$/, (rule) => {
    if (/\d/.test(rule.params) && !Object.hasOwn(BREAKS_AT, rule.params)) {
      wrong.push([
        rule,
        `${rule.params} is a size no token can hold, and one more place where the page changes. Let it lay itself out by its tokens. If it can't, name it in BREAKS_AT of lint/plugins/only_tokens.mjs, with why`,
      ]);
    }
  });
  root.walkRules((rule) => {
    const asked = [...rule.selector.matchAll(/\[\s*([\w-]+)/g)].map(([, name]) => name);
    const isByPlace = /:nth-/.test(rule.selector);
    if (isByPlace || asked.some((name) => !(name.startsWith("aria-") || TOLD_BY.has(name)))) {
      wrong.push([
        rule,
        "A look goes by a class, or by what is said aloud of a thing, not by data or by its place in a row. Give this a class, drawn from what core/ shows",
      ]);
    }
  });
  return wrong;
}

export default stylelint.createPlugin(RULE, () => (root, result) => {
  const wrong =
    isNamed(root, "tokens.css") || isNamed(root, "scale.css")
      ? [...writtenTwice(root)]
      : [
          ...declarationsIn(root).flatMap((node) => [...wrongIn(node)].map((message) => [node, message])),
          ...wrongOutside(root),
        ];
  for (const [node, message] of wrong) {
    stylelint.utils.report({ ruleName: RULE, result, node, message });
  }
});
