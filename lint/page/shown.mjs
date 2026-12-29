import {
  isArrayLiteralExpression,
  isBinaryExpression,
  isCallExpression,
  isCaseClause,
  isElementAccessExpression,
  isIdentifier,
  isInterfaceDeclaration,
  isNewExpression,
  isObjectLiteralExpression,
  isPropertySignatureDeclaration,
  isRegularExpressionLiteral,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { eitherOf } from "./moves.mjs";
import { bare, isEqualTo, isMember, isWords, memberOf, nameCalled } from "./reading.mjs";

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

const TOLD_IN_WORDS = { "look/token_values.ts": "a style sheet's times end in ms or in s" };

function begunAs(node, page) {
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

const reached = (page) => page.noted("reached from the page", () => new Set());

const placeOf = (declared) => `${declared.path}:${declared.resolve()?.pos}`;

const partsWithin = (type, page) =>
  page
    .partsOf(type)
    .flatMap((part) => (part.isIntersectionType() ? part.getTypes() : [part]))
    .flatMap((part) => [part, ...page.argumentsOf(part).flatMap((each) => partsWithin(each, page))]);

function reach(type, page, known) {
  for (const part of partsWithin(type, page).filter((each) => each.isObjectType())) {
    for (const [{ declarations }, field] of page.fieldsOf(part)) {
      const [declared] = declarations;
      if (declared?.path.includes("/phone_page/") && !known.has(placeOf(declared))) {
        known.add(placeOf(declared));
        reach(field, page, known);
      }
    }
  }
}

const isDrawnOnly = (node, page) => {
  const [declared] = page
    .partsOf(page.typeOf(node))
    .flatMap((part) => [part, ...page.argumentsOf(part), ...part.getAliasTypeArguments()])
    .map((part) => part.getSymbol())
    .filter((symbol) => symbol?.name.endsWith("Shown") && symbol.declarations[0]?.path.includes("/core/"));
  return declared !== undefined;
};

export const shown = [
  {
    id: "words.any",
    says: "This asks a word of what may be any text, perhaps text for a person, so a new wording or a slip changes what happens. Ask a kind, or give the few words there are a type",
    finds: (node, page) => !(page.isIn("wire/") || Object.hasOwn(TOLD_IN_WORDS, page.path)) && asksOfText(node, page),
  },
  {
    id: "records.shown-kept",
    says: "What a function of core/ shows is worked out afresh each time, and here it is kept as what is so. Keep the facts it is worked out from",
    notes: (node, page) => {
      if (page.path === "core/held.ts" && isInterfaceDeclaration(node) && node.name.text === "WholePage") {
        reach(page.typeOf(node), page, reached(page));
      }
    },
    finds: (node, page) =>
      page.isIn("core/") &&
      isPropertySignatureDeclaration(node) &&
      isDrawnOnly(node, page) &&
      reached(page).has(`${page.whole}:${node.pos}`),
  },
];
