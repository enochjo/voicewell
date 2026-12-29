import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBinaryExpression,
  isCallExpression,
  isConditionalExpression,
  isElementAccessExpression,
  isForStatement,
  isIdentifier,
  isObjectLiteralExpression,
  isParameterDeclaration,
  isPropertyAssignment,
  isTemplateSpan,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { excepted } from "./excepted.mjs";
import {
  around,
  bare,
  isAtTheTop,
  isFunction,
  isMember,
  isWords,
  memberOf,
  nameCalled,
  namedAround,
  within,
} from "./reading.mjs";

const GOES_THROUGH = new Set(["every", "filter", "flatMap", "forEach", "map", "some"]);
const READS_NUMBERS = new Set(["Number", "parseFloat", "parseInt"]);
const SAYS_A_NUMBER = new Set(["String", "counted", "figure"]);
const SPELLS = new Set(["format", "formatRange", "toFixed", "toLocaleString", "toPrecision", "toString"]);

const BY_PLACE = excepted("BY_PLACE of lint/page/figures.mjs", {
  "core/word_changes.ts pairsIn": "it finds which words two lines have in common, and where each stands is the answer",
});
const NOUGHT_IS_TRUE = excepted("NOUGHT_IS_TRUE of lint/page/figures.mjs", {
  "core/word_changes.ts longestInCommon": "past the end of either line there are no words in common, which is nought",
});

const begunAs = (name, page) => {
  const declared = isIdentifier(name) ? page.declarationOf(name) : undefined;
  return declared !== undefined && isVariableDeclaration(declared) ? declared.initializer : undefined;
};

const isAnIndex = (name, page) => {
  const declared = isIdentifier(name) ? page.declarationOf(name) : undefined;
  if (declared === undefined) {
    return null;
  }
  if (isParameterDeclaration(declared) && isFunction(declared.parent) && declared.parent.parameters[1] === declared) {
    const call = declared.parent.parent;
    const goes = isCallExpression(call) && GOES_THROUGH.has(memberOf(bare(call.expression)));
    return goes ? page.text(bare(call.expression).expression) : null;
  }
  return isVariableDeclaration(declared) && isForStatement(declared.parent.parent) ? "" : null;
};

function pairsByPlace(node, page) {
  if (!isElementAccessExpression(node)) {
    const callee = isCallExpression(node) ? bare(node.expression) : null;
    const isAt = callee !== null && isMember(callee) && memberOf(callee) === "at" && node.arguments[0] !== undefined;
    const goneThrough = isAt ? isAnIndex(bare(node.arguments[0]), page) : null;
    return goneThrough !== null && goneThrough !== page.text(callee.expression);
  }
  const goneThrough = isAnIndex(bare(node.argumentExpression), page);
  return goneThrough !== null && goneThrough !== page.text(node.expression);
}

const isSure = (node, page) => {
  const value = bare(node);
  if (value.kind === SyntaxKind.NumericLiteral) {
    return Number(value.text) !== 0;
  }
  const begun = begunAs(value, page);
  return begun !== undefined && isAtTheTop(begun) && isSure(begun, page);
};

const asksOf = (condition, divisor, page) =>
  [...within(condition)].some((each) => page.text(each) === page.text(bare(divisor)));

const isAskedFirst = (division, page) =>
  around(division, (each) => isConditionalExpression(each) && asksOf(each.condition, division.right, page)) !==
  undefined;

function mayBeNoNumber(node, page, seen = new Set()) {
  const value = bare(node);
  if (seen.has(value)) {
    return false;
  }
  seen.add(value);
  const begun = begunAs(value, page);
  if (begun !== undefined) {
    return mayBeNoNumber(begun, page, seen);
  }
  if (isBinaryExpression(value)) {
    const divides = [SyntaxKind.SlashToken, SyntaxKind.PercentToken].includes(value.operatorToken.kind);
    return (
      (divides && !isSure(value.right, page) && !isAskedFirst(value, page)) ||
      [value.left, value.right].some((each) => mayBeNoNumber(each, page, seen))
    );
  }
  if (isConditionalExpression(value)) {
    return [value.whenTrue, value.whenFalse].some((each) => mayBeNoNumber(each, page, seen));
  }
  return (
    isCallExpression(value) &&
    (READS_NUMBERS.has(nameCalled(value) ?? memberOf(bare(value.expression))) ||
      value.arguments.some((each) => mayBeNoNumber(each, page, seen)))
  );
}

export const isANumber = (node, page) =>
  page.partsOf(page.typeOf(node)).some(({ flags }) => (flags & TypeFlags.NumberLike) !== 0);

export function spelt(node) {
  if (isTemplateSpan(node)) {
    return [node.expression];
  }
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  if (callee === null) {
    return [];
  }
  if (isMember(callee) && SPELLS.has(memberOf(callee))) {
    return [callee.expression, ...node.arguments];
  }
  return SAYS_A_NUMBER.has(nameCalled(node)) ? [...node.arguments] : [];
}

const isAFigure = (node) => {
  const value = bare(node);
  return value.kind === SyntaxKind.NumericLiteral || (isWords(value) && /\d/.test(value.text));
};

const standsForMissing = (node, page) =>
  isBinaryExpression(node) &&
  [SyntaxKind.BarBarToken, SyntaxKind.QuestionQuestionToken].includes(node.operatorToken.kind) &&
  (page.isIn("core/") ? isAFigure(node.right) : isAView(page) && isSomeWords(bare(node.right)));

const isAView = (page) => page.path.endsWith(".tsx") && !page.isIn("core/", "world/");

const isSomeWords = (node) => isWords(node) && node.text.trim() !== "";

const UNITS = {
  ms: "ms",
  millis: "ms",
  milliseconds: "ms",
  second: "s",
  seconds: "s",
  minute: "min",
  minutes: "min",
  hour: "h",
  hours: "h",
};

const unitOf = (name) => {
  const words = name
    .replaceAll(/([a-z])([A-Z])/g, "$1_$2")
    .toLowerCase()
    .split("_");
  return UNITS[words.at(-1)] ?? null;
};

const nameOf = (node) => {
  const value = bare(node);
  if (isIdentifier(value)) {
    return value.text;
  }
  return isMember(value) ? (memberOf(value) ?? "") : "";
};

const isOfAnotherUnit = (value, name) => {
  const [given, taken] = [unitOf(nameOf(value)), unitOf(name)];
  const isUnsaid = given === null && /^[A-Z][A-Z\d_]*$/.test(nameOf(value));
  return taken !== null && (isUnsaid || (given !== null && given !== taken));
};

const TAKES_ONE_UNIT = new Set([
  ...[SyntaxKind.PlusToken, SyntaxKind.MinusToken, SyntaxKind.LessThanToken, SyntaxKind.GreaterThanToken],
  ...[SyntaxKind.LessThanEqualsToken, SyntaxKind.GreaterThanEqualsToken],
]);

function mixesUnits(node, page) {
  if (isBinaryExpression(node)) {
    const units = [node.left, node.right].map((each) => unitOf(nameOf(each)));
    return TAKES_ONE_UNIT.has(node.operatorToken.kind) && !units.includes(null) && units[0] !== units[1];
  }
  if (isPropertyAssignment(node)) {
    return isObjectLiteralExpression(node.parent) && isOfAnotherUnit(node.initializer, page.text(node.name));
  }
  if (isVariableDeclaration(node) && node.initializer !== undefined && isIdentifier(node.name)) {
    return isOfAnotherUnit(node.initializer, node.name.text);
  }
  if (!isCallExpression(node)) {
    return false;
  }
  const taken = page.namesTaken(node);
  return node.arguments.some((each, at) => taken[at] !== undefined && isOfAnotherUnit(each, taken[at]));
}

const isOfMilliseconds = (node, page) =>
  isIdentifier(node) &&
  node.parent.name === node &&
  unitOf(node.text) === "ms" &&
  !page.isIn("look/", "wire/", "world/clock.ts");

export const figures = [
  {
    id: "lists.by-place",
    says: "This goes through one list and takes from another whatever stands at the same place, so one entry more in either puts every later pair wrong. Keep what belongs together in one record, and go through a list of those",
    finds: (node, page) =>
      page.path !== "" && !page.isIn("wire/") && pairsByPlace(node, page) && !BY_PLACE.lets(namedAround(node, page)),
  },
  {
    id: "numbers.none",
    says: "This divides by what may be nought, or reads a number out of text, and shows what comes of it, so a person may read NaN or Infinity. Say in words, or with null, what is shown when there is nothing to divide by",
    finds: (node, page) =>
      page.isIn("core/", "account/", "parts/", "start/") &&
      spelt(node).some((each) => isANumber(each, page) && mayBeNoNumber(each, page)),
  },
  {
    id: "blanks.made-up",
    says: "What is missing is given a figure or words here that nobody said, and a person can't tell them from true ones. Give null on, and draw nothing where there is nothing. If a person should read that it isn't known, core/ says so",
    finds: (node, page) => standsForMissing(node, page) && !NOUGHT_IS_TRUE.lets(namedAround(node, page)),
  },
  {
    id: "units.mixed",
    says: "This adds or hands a time to what counts in another unit, or in one its name doesn't say, and nothing would tell. Outside world/clock.ts the page counts in seconds alone. Take the time in those, and end its name in _SECONDS",
    finds: (node, page) => page.path !== "" && (mixesUnits(node, page) || isOfMilliseconds(node, page)),
  },
];
