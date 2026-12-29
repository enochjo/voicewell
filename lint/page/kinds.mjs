import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrayLiteralExpression,
  isBinaryExpression,
  isCallExpression,
  isElementAccessExpression,
  isIdentifier,
  isNewExpression,
  isParameterDeclaration,
  isTypeOfExpression,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { mayBe } from "./flows.mjs";
import {
  around,
  bare,
  isAtTheTop,
  isEqualTo,
  isInAType,
  isMember,
  isWords,
  memberOf,
  within,
  wordsIn,
} from "./reading.mjs";

const GOES_THROUGH = new Set(["every", "filter", "find", "findIndex", "some"]);
const LOOKS_UP = new Set(["get", "has", "includes", "indexOf"]);
const LOOKS_HANDLERS_UP = {
  "core/front_desk.ts": "it finds which handlers an ask is for, and their types name every ask",
  "core/whole_page.ts": "it finds which handlers a happening is for, and their types name every happening",
};

const isAFewWords = (type, page) => type !== undefined && wordsIn(type, page).length > 1;

const isOurs = (node, page) => !isMember(node) || page.isOurField(page.typeOf(node.expression), memberOf(node) ?? "");

const isAHappening = (node, page) =>
  page.path === "core/whole_page.ts" &&
  isMember(node) &&
  page.typeOf(node.expression).getAliasSymbol()?.name === "Happening";

function wordOf(node, page) {
  if (isWords(node)) {
    return node.text;
  }
  const [only, ...others] = page.partsOf(page.typeOf(node));
  return others.length === 0 && only?.isStringLiteralType() ? only.value : null;
}

function leftOver(node, page) {
  const sides = [bare(node.left), bare(node.right)];
  const word = sides.map((each) => wordOf(each, page)).find((each) => each !== null);
  const asked = sides.find((each) => wordOf(each, page) === null);
  if (word === undefined || asked === undefined) {
    return 0;
  }
  if (isTypeOfExpression(asked)) {
    return word === "string" ? wordsIn(page.typeOf(asked.expression), page).length : 0;
  }
  if (!isOurs(asked, page) || isAHappening(asked, page)) {
    return 0;
  }
  return wordsIn(page.typeOf(asked), page).filter((each) => each !== word).length;
}

const isAWordHandedIn = (node, page) => {
  const declared = isIdentifier(bare(node)) ? page.declarationOf(bare(node)) : undefined;
  return declared !== undefined && isParameterDeclaration(declared) && mayBe(node, page).some(isWords);
};

const isAskedByAHelper = (node, page) =>
  [node.left, node.right].every((each) => wordsIn(page.typeOf(each), page).length > 2) &&
  [node.left, node.right].some((each) => isAWordHandedIn(each, page));

const isTheRest = (node, page) =>
  isBinaryExpression(node) && isEqualTo(node) && (leftOver(node, page) > 1 || isAskedByAHelper(node, page));

function isWrittenOut(holder, page) {
  if (isArrayLiteralExpression(holder) || isNewExpression(holder)) {
    return true;
  }
  const declared = isIdentifier(holder) ? page.declarationOf(holder) : undefined;
  return declared !== undefined && isVariableDeclaration(declared) && isAtTheTop(declared);
}

const comparesAFew = (call, page) =>
  [...within(call)].some(
    (node) =>
      isBinaryExpression(node) &&
      isEqualTo(node) &&
      [node.left, node.right].every((each) => isAFewWords(page.typeOf(each), page)),
  );

function isLookedUp(node, page) {
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  if (callee === null || !isMember(callee)) {
    return false;
  }
  if (memberOf(callee) === "is" && page.text(callee.expression) === "Object") {
    return node.arguments.some((each) => isAFewWords(page.typeOf(each), page));
  }
  if (GOES_THROUGH.has(memberOf(callee))) {
    return isWrittenOut(bare(callee.expression), page) && comparesAFew(node, page);
  }
  if (!LOOKS_UP.has(memberOf(callee))) {
    return false;
  }
  return (
    isWrittenOut(bare(callee.expression), page) && node.arguments.some((each) => isAFewWords(page.typeOf(each), page))
  );
}

const isFoundAmong = (node, page) =>
  isBinaryExpression(node) &&
  node.operatorToken.kind === SyntaxKind.InKeyword &&
  isAFewWords(page.typeOf(node.left), page) &&
  isWrittenOut(bare(node.right), page) &&
  !Object.hasOwn(LOOKS_HANDLERS_UP, page.path);

const isAnyText = (type, page) => page.partsOf(type).some(({ flags }) => (flags & TypeFlags.String) !== 0);

const isAsText = (node) => isCallExpression(node) && isIdentifier(node.expression) && node.expression.text === "String";

const isSpelt = (node, page) =>
  isCallExpression(node) &&
  isMember(node.expression) &&
  ["toString", "valueOf"].includes(memberOf(node.expression)) &&
  isAFewWords(page.typeOf(node.expression.expression), page);

const isDrawn = (node) =>
  around(node, ({ kind }) => kind === SyntaxKind.JsxAttribute || kind === SyntaxKind.TemplateExpression) !== undefined;

function isWidened(node, page) {
  if (isSpelt(node, page)) {
    return true;
  }
  if (isAsText(node)) {
    return node.arguments.some((each) => isAFewWords(page.typeOf(each), page));
  }
  const isLookedFor = isElementAccessExpression(node.parent) && node.parent.argumentExpression === node;
  if (!(isIdentifier(node) || isMember(node)) || isInAType(node) || isDrawn(node) || isLookedFor) {
    return false;
  }
  const meant = page.meantBy(node);
  return meant !== undefined && isAnyText(meant, page) && isAFewWords(page.typeOf(node), page);
}

export const kinds = [
  {
    id: "kinds.rest",
    says: "This names one kind and treats two or more others alike, so one added later is taken in without a word. Write a switch that names every one",
    finds: (node, page) => isTheRest(node, page),
  },
  {
    id: "kinds.listed",
    says: "This looks a kind up among some, and treats the rest alike. Write a switch that names every one, or a Record that must hold every one",
    finds: (node, page) => isLookedUp(node, page) || isFoundAmong(node, page),
  },
  {
    id: "kinds.widened",
    says: "This takes a word from a known few as any text, and then nothing asks after each. Say the few in the type here too",
    finds: (node, page) => isWidened(node, page),
  },
];
