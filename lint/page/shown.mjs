import {
  isArrayLiteralExpression,
  isBinaryExpression,
  isCallExpression,
  isCaseClause,
  isElementAccessExpression,
  isIdentifier,
  isNewExpression,
  isObjectLiteralExpression,
  isRegularExpressionLiteral,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { excepted } from "./excepted.mjs";
import { bare, eitherOf, isEqualTo, isMember, isWords, memberOf, nameCalled, namedAround } from "./reading.mjs";

const SPELLS_A_WORD = /\p{L}{3}/u;
const LOOKS_INSIDE = new Set(["endsWith", "startsWith"]);
const LOOKS_AMONG = new Set(["get", "has", "includes", "indexOf"]);

const CUTS = new Set([
  ...["at", "charAt", "normalize", "replace", "replaceAll", "slice", "substring", "toLowerCase", "toUpperCase", "trim"],
]);

const isAnyText = (type, page) =>
  page.partsOf(type).some(({ flags }) => (flags & TypeFlags.String) !== 0) &&
  page.partsOf(type).every((part) => (part.flags & (TypeFlags.String | TypeFlags.Null | TypeFlags.Undefined)) !== 0);

function isOurText(node, page) {
  if (isMember(node)) {
    return page.isOurField(page.typeOf(node.expression), memberOf(node) ?? "") && isAnyText(page.typeOf(node), page);
  }
  if (isCallExpression(node) && CUTS.has(memberOf(bare(node.expression)))) {
    return isOurText(bare(bare(node.expression).expression), page);
  }
  if (isCallExpression(node)) {
    return nameCalled(node) !== null && page.isOurCall(node) && isAnyText(page.typeOf(node), page);
  }
  return isIdentifier(node) && !page.isGlobal(node) && isAnyText(page.typeOf(node), page);
}

const patternOf = (node) =>
  isRegularExpressionLiteral(bare(node)) ? bare(node).text.replaceAll(/\\p\{[^}]*\}|\/\w*$/giu, "") : "";

const mayBeOurs = (node, page) => eitherOf(node).some((each) => isOurText(each, page));

const TOLD_IN_WORDS = excepted("TOLD_IN_WORDS of lint/page/shown.mjs", {
  "look/token_values.ts tokenNumber": "a style sheet's times end in ms or in s",
});

export function begunAs(node, page) {
  const value = bare(node);
  const declared = isIdentifier(value) ? page.declarationOf(value) : undefined;
  const isNamed = declared !== undefined && isVariableDeclaration(declared) && declared.initializer !== undefined;
  return isNamed ? begunAs(declared.initializer, page) : value;
}

const isAWord = (node, page) => {
  const value = begunAs(node, page);
  return isWords(value) && /\p{L}/u.test(value.text);
};

function wordsHeldIn(holder, page) {
  const value = begunAs(holder, page);
  if (isNewExpression(value)) {
    return value.arguments?.[0] === undefined ? [] : wordsHeldIn(value.arguments[0], page);
  }
  if (isObjectLiteralExpression(value)) {
    return value.properties.map(({ name }) => name).filter((name) => name !== undefined && isWords(name));
  }
  return isArrayLiteralExpression(value) ? value.elements.flatMap((each) => each.elements?.[0] ?? each) : [];
}

const isAskedIfSame = (node, page) => {
  const sides = [bare(node.left), bare(node.right)];
  return sides.some((each) => isAWord(each, page)) && sides.some((each) => isOurText(each, page));
};

const isAnyAWord = (nodes, page) => nodes.some((each) => isAWord(each, page));

const isAnyOurText = (nodes, page) => nodes.some((each) => mayBeOurs(each, page));

function isAskedByName(call, page) {
  const { expression } = bare(call.expression);
  const name = memberOf(bare(call.expression));
  if (name === "test") {
    return SPELLS_A_WORD.test(patternOf(expression)) && isAnyOurText(call.arguments, page);
  }
  if (LOOKS_INSIDE.has(name)) {
    return isOurText(bare(expression), page) && isAnyAWord(call.arguments, page);
  }
  return LOOKS_AMONG.has(name) && isAnyAWord(wordsHeldIn(expression, page), page) && isAnyOurText(call.arguments, page);
}

function asksOfText(node, page) {
  if (isBinaryExpression(node)) {
    return isEqualTo(node) && isAskedIfSame(node, page);
  }
  if (isCaseClause(node)) {
    return isAWord(node.expression, page) && isOurText(bare(node.parent.parent.expression), page);
  }
  if (isElementAccessExpression(node)) {
    return isAnyAWord(wordsHeldIn(node.expression, page), page) && mayBeOurs(node.argumentExpression, page);
  }
  return isCallExpression(node) && isMember(bare(node.expression)) && isAskedByName(node, page);
}

export const shown = [
  {
    id: "words.any",
    says: "This asks a word of what may be any text, perhaps text for a person, so a new wording or a slip changes what happens. Ask a kind, or give the few words there are a type",
    finds: (node, page) =>
      !page.isIn("wire/") && asksOfText(node, page) && !TOLD_IN_WORDS.lets(namedAround(node, page)),
  },
];
