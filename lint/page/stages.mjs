import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBinaryExpression,
  isElementAccessExpression,
  isIdentifier,
  isObjectLiteralExpression,
  isPropertyAssignment,
  isShorthandPropertyAssignment,
  isSpreadAssignment,
  isSwitchStatement,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { eitherOf, isMadeByItsMachine, isMoving } from "./moves.mjs";
import {
  around,
  bare,
  functionCalled,
  isEqualTo,
  isFunction,
  isMember,
  isWords,
  memberOf,
  returnsOf,
} from "./reading.mjs";

const MAY_ASK = new Set([
  ...[SyntaxKind.BinaryExpression, SyntaxKind.CallExpression, SyntaxKind.ElementAccessExpression],
  SyntaxKind.SwitchStatement,
]);

const kindIn = (type, page) => {
  const kind = type.isObjectType() || type.isIntersectionType() ? page.fieldOf(type, "kind") : undefined;
  return kind?.isStringLiteralType() && !page.isState(type) ? kind.value : null;
};

const wordIn = (part, page) => (part.isStringLiteralType() ? part.value : kindIn(part, page));

function wordsOf(type, page) {
  const words = page
    .partsOf(type)
    .map((part) => wordIn(part, page))
    .filter((word) => word !== null);
  return words.length > 1 ? new Set(words) : null;
}

const tested = (page) => page.noted("stages tested", () => []);

function askedOf(node) {
  if (isSwitchStatement(node)) {
    return bare(node.expression);
  }
  if (isElementAccessExpression(node)) {
    return bare(node.argumentExpression);
  }
  if (!(isBinaryExpression(node) && isEqualTo(node))) {
    return null;
  }
  const sides = [bare(node.left), bare(node.right)];
  return sides.some(isWords) ? sides.find((each) => !isWords(each)) : null;
}

function stageAsked(node, page) {
  const asked = askedOf(node);
  if (asked === null) {
    return null;
  }
  const isKind = isMember(asked) && memberOf(asked) === "kind";
  const type = page.typeOf(isKind ? asked.expression : asked);
  return type === undefined ? null : wordsOf(type, page);
}

const isInAMove = (node, page) => around(node, (each) => isFunction(each) && isMoving(each, page)) !== undefined;

function noteCalled(call, page, seen) {
  const fn = functionCalled(call, page);
  if (fn === null || seen.has(fn)) {
    return;
  }
  seen.add(fn);
  for (const node of page.within(fn)) {
    noteAsked(node, page);
    if (node.kind === SyntaxKind.CallExpression) {
      noteCalled(node, page, seen);
    }
  }
}

function noteAsked(node, page) {
  const words = stageAsked(node, page);
  if (words !== null) {
    tested(page).push(words);
  }
}

const isWithin = (one, other) => [...one].every((word) => other.has(word));

const isTested = (words, page) => tested(page).some((each) => isWithin(each, words) || isWithin(words, each));

const saysAKind = (value, page) =>
  isObjectLiteralExpression(value) &&
  value.properties.some((each) => isPropertyAssignment(each) && page.text(each.name) === "kind");

function madeBy(value, page) {
  if (isIdentifier(value)) {
    const declared = page.declarationOf(value);
    const isNamed = declared !== undefined && isVariableDeclaration(declared) && declared.initializer !== undefined;
    return isNamed ? [declared.initializer] : [];
  }
  const fn = functionCalled(value, page);
  return fn === null ? [] : returnsOf(fn);
}

function saysAWord(node, page, seen = new Set()) {
  return eitherOf(node).some((value) => {
    if (isWords(value) || isElementAccessExpression(value) || saysAKind(value, page)) {
      return true;
    }
    const made = madeBy(value, page).filter((each) => !seen.has(each));
    for (const each of made) {
      seen.add(each);
    }
    return made.some((each) => saysAWord(each, page, seen));
  });
}

const NOT_A_FIELD = new Set(["kind", "to"]);

const copiedIn = ({ parent }) =>
  isObjectLiteralExpression(parent) ? parent.properties.filter((each) => isSpreadAssignment(each)) : [];

function wordsHeld(field, page) {
  for (const { expression } of copiedIn(field)) {
    const type = page.fieldOf(page.typeOf(expression), field.name.text);
    if (type !== undefined && !page.isState(type)) {
      return wordsOf(type, page);
    }
  }
  return null;
}

function isGivenAWord(node, page) {
  const isAField = isPropertyAssignment(node) || isShorthandPropertyAssignment(node);
  if (!isAField || NOT_A_FIELD.has(node.name.text) || isMadeByItsMachine(node, page)) {
    return false;
  }
  const words = wordsHeld(node, page);
  const value = node.initializer ?? node.name;
  return words !== null && isTested(words, page) && isInAMove(node, page) && saysAWord(value, page);
}

export const stages = [
  {
    id: "machines.no-table",
    says: "Code asks which word this field holds, and moves it on to another, so it is a state with no table to say which moves there are. Make it a machine of its own in core/, as core/row_ask.ts is",
    notes: (node, page) => {
      if (page.isIn("core/") && MAY_ASK.has(node.kind) && isInAMove(node, page)) {
        noteAsked(node, page);
        noteCalled(node, page, new Set());
      }
    },
    finds: (node, page) => page.isIn("core/") && isGivenAWord(node, page),
  },
];
