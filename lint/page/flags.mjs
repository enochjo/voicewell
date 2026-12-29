import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrayLiteralExpression,
  isBinaryExpression,
  isCallExpression,
  isConditionalExpression,
  isIdentifier,
  isIfStatement,
  isJsxAttribute,
  isJsxExpression,
  isLiteralTypeNode,
  isNewExpression,
  isParameterDeclaration,
  isPrefixUnaryExpression,
  isSpreadElement,
  isUnionTypeNode,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";

import { bare, functionCalled, isEqualTo, isMember, isWords, namesOf } from "./reading.mjs";

const JOINS = new Set([SyntaxKind.AmpersandAmpersandToken, SyntaxKind.BarBarToken]);
const isANumber = (node) => node.kind === SyntaxKind.NumericLiteral;

const isMadeYesOrNo = (value) =>
  isCallExpression(value) &&
  isIdentifier(value.expression) &&
  value.expression.text === "Boolean" &&
  value.arguments.every((each) => isYesOrNo(each) || isANumber(bare(each)));

export const isYesOrNo = (node) => {
  const value = bare(node);
  return (
    value.kind === SyntaxKind.TrueKeyword ||
    value.kind === SyntaxKind.FalseKeyword ||
    isMadeYesOrNo(value) ||
    (isPrefixUnaryExpression(value) &&
      value.operator === SyntaxKind.ExclamationToken &&
      (isYesOrNo(value.operand) || isANumber(bare(value.operand))))
  );
};

function isAlwaysTheSame(node, page) {
  const value = bare(node);
  if (!isMember(value)) {
    return false;
  }
  return (
    page.partsOf(page.typeOf(value)).every((part) => part.isBooleanLiteralType?.() === true) &&
    page.partsOf(page.typeOf(value)).length === 1
  );
}

const saysYesOrNo = (node, page) => isYesOrNo(node) || isAlwaysTheSame(node, page);

const handsYesOrNo = (node, page) =>
  saysYesOrNo(node, page) ||
  (isSpreadElement(node) &&
    isArrayLiteralExpression(bare(node.expression)) &&
    bare(node.expression).elements.some((each) => saysYesOrNo(each, page)));

function isPassed(node, page) {
  if (isCallExpression(node) || isNewExpression(node)) {
    return (node.arguments ?? []).some((each) => handsYesOrNo(each, page)) && page.isOurCall(node);
  }
  if (!isJsxAttribute(node)) {
    return false;
  }
  const tag = node.parent.parent.tagName;
  const told = node.initializer;
  const value = told !== undefined && isJsxExpression(told) ? told.expression : told;
  const isOurs = isIdentifier(tag) && /^[A-Z]/.test(tag.text) && !page.isGlobal(tag);
  return isOurs && (value === undefined || saysYesOrNo(value, page));
}

const isZeroOrOne = (node) => isANumber(node) && (node.text === "0" || node.text === "1");

function isTested(name) {
  const { parent } = name;
  if (isBinaryExpression(parent)) {
    const isCompared = isEqualTo(parent) && [parent.left, parent.right].some((each) => isZeroOrOne(bare(each)));
    return isCompared || (JOINS.has(parent.operatorToken.kind) && parent.left === name);
  }
  if (isPrefixUnaryExpression(parent)) {
    return parent.operator === SyntaxKind.ExclamationToken;
  }
  return (
    (isIfStatement(parent) && parent.expression === name) ||
    (isConditionalExpression(parent) && parent.condition === name)
  );
}

function isABit(node, page) {
  if (isUnionTypeNode(node)) {
    const numbers = node.types.filter((each) => each.literal !== undefined && isANumber(each.literal));
    return numbers.length > 1;
  }
  const fn = isCallExpression(node) ? functionCalled(node, page) : null;
  return (
    fn !== null &&
    node.arguments.some((each, at) => {
      const taken = fn.parameters[at];
      const isNamed = taken !== undefined && isParameterDeclaration(taken) && isIdentifier(taken.name);
      return isZeroOrOne(bare(each)) && isNamed && namesOf(taken.name, page).some(isTested);
    })
  );
}

const isConst = (declared) => (declared.parent.flags & 2) !== 0;

const YES_OR_NO = /^(?:yes|no|on|off|true|false|y|n|0|1)$/i;

const said = (node) => (isLiteralTypeNode(node) && isWords(node.literal) ? node.literal.text : null);

const DENIES = /^(?:not?|un|non)[_-]?/;

const isDenied = (word, others) => DENIES.test(word) && others.includes(word.replace(DENIES, ""));

const isYesOrNoWord = (node) => {
  const word = said(node);
  const others = isUnionTypeNode(node.parent) ? node.parent.types.map(said) : [];
  return word !== null && (YES_OR_NO.test(word) || isDenied(word, others));
};

export const flags = [
  {
    id: "flags.passed",
    everywhere: true,
    says: 'Nobody reading this can tell what the yes or no means. Write two functions or components, hand in an object whose field names it, or a word that names the choice, as "opens" does',
    finds: (node, page) => isPassed(node, page),
  },
  {
    id: "flags.named",
    everywhere: true,
    says: "A yes or no that never changes only hides a flag from its call. Write two functions, or hand in an object whose field names it",
    finds: (node) =>
      isVariableDeclaration(node) && node.initializer !== undefined && isYesOrNo(node.initializer) && isConst(node),
  },
  {
    id: "flags.bit",
    everywhere: true,
    says: "This number stands for a yes or no, or for one of a few states. Name the states there are, as words",
    finds: (node, page) => isABit(node, page),
  },
  {
    id: "flags.word",
    says: "A yes or no spelt out is a flag still. Name what each of the two is, as opens and continues do",
    finds: (node, page) => !page.isIn("wire/") && isYesOrNoWord(node),
  },
];
