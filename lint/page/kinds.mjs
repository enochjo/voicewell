import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBinaryExpression,
  isBindingElement,
  isCallExpression,
  isElementAccessExpression,
  isIdentifier,
  isParameterDeclaration,
  isTypeOfExpression,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { around, bare, isEqualTo, isFunction, isInAType, isMember, isWords, memberOf, wordsIn } from "./reading.mjs";

const LOOKS_HANDLERS_UP = {
  "core/front_desk.ts": "it finds which handlers an ask is for, and their types name every ask",
  "core/whole_page.ts": "it finds which handlers a happening is for, and their types name every happening",
};
const MACHINERY = new Set(["core/machine.ts", "core/step.ts"]);

const isAFewWords = (type, page) => type !== undefined && wordsIn(type, page).length > 1;

const isAWordOfAFew = (node, page) => isAFewWords(page.typeOf(node), page);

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

const isTakenFromAPattern = (node) => isBindingElement(node) || /Pattern$/.test(SyntaxKind[node.kind]);

function isHandedIn(node, page) {
  const declared = isIdentifier(node) ? page.declarationOf(node) : undefined;
  if (declared === undefined || page.isGlobal(node)) {
    return false;
  }
  const root = isBindingElement(declared) ? around(declared, (each) => !isTakenFromAPattern(each)) : declared;
  if (isVariableDeclaration(root)) {
    return root.initializer === undefined;
  }
  const isToldIt = [node, declared.parent].some((each) => page.isDeclaredIn(page.typeOf(each), "core/happening.ts"));
  return isParameterDeclaration(root) && !isToldIt;
}

const isAskedByAHelper = (node, page) => {
  const sides = [bare(node.left), bare(node.right)];
  return (
    sides.every((each) => wordOf(each, page) === null && isAWordOfAFew(each, page)) &&
    sides.some((each) => wordsIn(page.typeOf(each), page).length > 2) &&
    sides.some((each) => isHandedIn(each, page))
  );
};

const isAnyText = (type, page) => page.partsOf(type).some(({ flags }) => (flags & TypeFlags.String) !== 0);

const isHeldAgainstText = ({ left, right }, page) =>
  [left, right].some((each) => memberOf(bare(each)) === "kind" && wordsIn(page.typeOf(each), page).length > 2) &&
  [left, right].some((each) => isAnyText(page.typeOf(each), page));

const isTheRest = (node, page) =>
  isBinaryExpression(node) &&
  isEqualTo(node) &&
  (leftOver(node, page) > 1 || isAskedByAHelper(node, page) || isHeldAgainstText(node, page));

const isAStateOrAWord = (node, page) => isAWordOfAFew(node, page) || page.isState(page.typeOf(node));

function isHandedOutside(node, page) {
  if (!isCallExpression(node) || page.isOurCall(node) || MACHINERY.has(page.path)) {
    return false;
  }
  const callee = bare(node.expression);
  return (
    node.arguments.some((each) => !isFunction(bare(each)) && isAStateOrAWord(each, page)) ||
    (isMember(callee) && isAWordOfAFew(callee.expression, page))
  );
}

const isFoundAmong = (node, page) =>
  isBinaryExpression(node) &&
  node.operatorToken.kind === SyntaxKind.InKeyword &&
  isAWordOfAFew(node.left, page) &&
  page.isOurs(page.typeOf(node.right)) &&
  !Object.hasOwn(LOOKS_HANDLERS_UP, page.path);

const isDrawn = (node) =>
  around(node, ({ kind }) => kind === SyntaxKind.JsxAttribute || kind === SyntaxKind.TemplateExpression) !== undefined;

function isWidened(node, page) {
  const isLookedFor = isElementAccessExpression(node.parent) && node.parent.argumentExpression === node;
  if (!(isIdentifier(node) || isMember(node)) || isInAType(node) || isDrawn(node) || isLookedFor) {
    return false;
  }
  const meant = page.meantBy(node);
  return meant !== undefined && isAnyText(meant, page) && isAWordOfAFew(node, page);
}

export const kinds = [
  {
    id: "kinds.rest",
    says: "This names one kind and treats two or more others alike, so one added later is taken in without a word. Write a switch that names every one",
    finds: (node, page) => isTheRest(node, page),
  },
  {
    id: "kinds.listed",
    says: "This hands a state, or a word from a known few, to something that treats every one alike, so one added later is taken in without a word. Write a switch that names every one, beside its machine if it is a state's, or a Record that must hold every one",
    finds: (node, page) => isHandedOutside(node, page) || isFoundAmong(node, page),
  },
  {
    id: "kinds.widened",
    says: "This takes a word from a known few as any text, and then nothing asks after each. Say the few in the type here too",
    finds: (node, page) => isWidened(node, page),
  },
];
