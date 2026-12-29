import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBinaryExpression,
  isCallExpression,
  isConditionalExpression,
  isExpression,
  isIdentifier,
  isJsxAttribute,
  isJsxExpression,
  isNewExpression,
  isParenthesizedExpression,
  isPrefixUnaryExpression,
  isPropertyAccessExpression,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { bare, isChanged, isEqualTo, isMember, isWords, memberOf } from "./reading.mjs";

const JOINS = new Set([SyntaxKind.AmpersandAmpersandToken, SyntaxKind.BarBarToken]);
const ORDERS = new Set([
  ...[SyntaxKind.LessThanToken, SyntaxKind.GreaterThanToken],
  ...[SyntaxKind.LessThanEqualsToken, SyntaxKind.GreaterThanEqualsToken],
]);
const GENERATED = ["wire/front_desk", "wire/session_m"];
const WHOLE_NUMBERS = new Set(["0", "1", "2"]);
const COUNTS_FROM_THE_END = new Set([
  "at",
  "copyWithin",
  "fill",
  "lastIndexOf",
  "slice",
  "splice",
  "toSpliced",
  "with",
]);

const isMinusOne = (node) =>
  isPrefixUnaryExpression(node) &&
  node.operator === SyntaxKind.MinusToken &&
  node.operand.kind === SyntaxKind.NumericLiteral &&
  node.operand.text === "1";

const isNoText = (node) => isWords(node) && node.text === "";

const isAChoice = (at, node) =>
  isParenthesizedExpression(at) ||
  (isConditionalExpression(at) && at.condition !== node) ||
  (isBinaryExpression(at) && (JOINS.has(at.operatorToken.kind) || isElse(at)));

const isElse = (node) => isBinaryExpression(node) && node.operatorToken.kind === SyntaxKind.QuestionQuestionToken;

const whole = (node) => (isAChoice(node.parent, node) ? whole(node.parent) : node);

const isTheBrowsers = (node, page) => isMember(node) && page.isGlobal(node.name ?? node);

const isTheBrowsersTag = (attribute) => /^[a-z]/.test(attribute.parent.parent.tagName.text ?? "");

const isBesideTheBrowsers = (node, page) => {
  const { parent } = node;
  const other = bare(parent.left === node ? parent.right : parent.left);
  return isEqualTo(parent) || (isChanged(other) && isTheBrowsers(other, page));
};

function isTakenByTheBrowser(node, page) {
  const { parent } = node;
  if (isBinaryExpression(parent)) {
    return isBesideTheBrowsers(node, page);
  }
  if (isJsxAttribute(parent)) {
    return isTheBrowsersTag(parent);
  }
  if (isJsxExpression(parent)) {
    return isJsxAttribute(parent.parent) && isTheBrowsersTag(parent.parent);
  }
  return (isCallExpression(parent) || isNewExpression(parent)) && parent.expression !== node && !page.isOurCall(parent);
}

function isCountedWith(node) {
  const { parent } = node;
  if (isBinaryExpression(parent)) {
    return parent.right === node ? parent.operatorToken.kind !== SyntaxKind.QuestionQuestionToken : true;
  }
  return isCallExpression(parent) && COUNTS_FROM_THE_END.has(memberOf(bare(parent.expression)));
}

const isNoNumber = (node, page) => /^(?:Number\.)?NaN$/.test(page.text(node)) && !isMember(node.parent);

const isABlankInstead = (node) => isWords(node) && node.text !== "" && node.text.trim() === "" && isElse(node.parent);

const isAnEmptyCall = (node) =>
  isCallExpression(node) && node.expression.text === "String" && node.arguments.length === 0;

const isAnOrder = (node) =>
  isConditionalExpression(node) &&
  [node.whenTrue, node.whenFalse].some(({ kind }) => kind === SyntaxKind.NumericLiteral);

const standsForNothing = (node, page) =>
  isAnEmptyCall(node) ||
  isNoNumber(node, page) ||
  isABlankInstead(node) ||
  (isNoText(node) && isExpression(node) && !isTakenByTheBrowser(whole(node), page)) ||
  (isMinusOne(node) && !(isCountedWith(node) || isAnOrder(node.parent)));

function isACondition(node) {
  const { parent } = node;
  switch (parent.kind) {
    case SyntaxKind.ParenthesizedExpression:
      return isACondition(parent);
    case SyntaxKind.PrefixUnaryExpression:
      return parent.operator === SyntaxKind.ExclamationToken;
    case SyntaxKind.BinaryExpression:
      return JOINS.has(parent.operatorToken.kind) && (parent.left === node || isACondition(parent));
    case SyntaxKind.ConditionalExpression:
      return parent.condition === node;
    case SyntaxKind.IfStatement:
    case SyntaxKind.WhileStatement:
      return parent.expression === node;
    case SyntaxKind.CallExpression:
      return parent.expression.text === "Boolean" && parent.arguments.includes(node);
    default:
      return false;
  }
}

const isAnyText = (type, page) =>
  type !== undefined && page.partsOf(type).some(({ flags }) => (flags & TypeFlags.String) !== 0);

const isComparedWithAFew = ({ parent }) =>
  isBinaryExpression(parent) &&
  (isEqualTo(parent) || ORDERS.has(parent.operatorToken.kind)) &&
  [parent.left, parent.right].some((each) => WHOLE_NUMBERS.has(bare(each).text));

function isTestedForText(node, page) {
  if (
    isPropertyAccessExpression(node) &&
    node.name.text === "length" &&
    isAnyText(page.typeOf(node.expression), page)
  ) {
    return isComparedWithAFew(node) || isACondition(node);
  }
  if (isCallExpression(node) && memberOf(bare(node.expression)) === "filter") {
    const [by] = node.arguments;
    const [held] = page
      .partsOf(page.typeOf(bare(node.expression).expression))
      .flatMap((each) => page.argumentsOf(each));
    return by?.text === "Boolean" && isAnyText(held, page);
  }
  return (
    (isIdentifier(node) || isMember(node) || isCallExpression(node)) &&
    isACondition(node) &&
    isAnyText(page.typeOf(node), page)
  );
}

const EITHER = TypeFlags.Null | TypeFlags.Undefined | TypeFlags.Void;
const ANYTHING = TypeFlags.Any | TypeFlags.Unknown | TypeFlags.Never;

function mayBe(node, missing, page) {
  const type = page.typeOf(node);
  return (
    type === undefined ||
    page.partsOf(type).some((part) => (part.flags & (missing | ANYTHING)) !== 0 || page.isGeneric(part))
  );
}

const isNull = ({ kind }) => kind === SyntaxKind.NullKeyword;

const isUndefined = (node) => isIdentifier(node) && node.text === "undefined";

function isComparedInVain(node, page) {
  const sides = [bare(node.left), bare(node.right)];
  const asked = sides.find((each) => !(isNull(each) || isUndefined(each)));
  if (!isEqualTo(node) || asked === undefined) {
    return false;
  }
  return (
    (sides.some(isNull) && !mayBe(asked, TypeFlags.Null, page)) ||
    (sides.some(isUndefined) && !mayBe(asked, TypeFlags.Undefined | TypeFlags.Void, page))
  );
}

const isSurelyThere = (node, page) =>
  page.partsOf(page.typeOf(node)).every((part) => part.isObjectType() && !page.isGeneric(part));

const isAskedInVain = (node, page) =>
  (isMember(node) || isIdentifier(node)) &&
  isExpression(node) &&
  node.parent !== undefined &&
  isACondition(node) &&
  isSurelyThere(node, page);

function isGuardedInVain(node, page) {
  if (isBinaryExpression(node)) {
    const isGuard = isElse(node) || node.operatorToken.kind === SyntaxKind.QuestionQuestionEqualsToken;
    return isGuard ? !mayBe(node.left, EITHER, page) : isComparedInVain(node, page);
  }
  const mayLeap = isMember(node) || isCallExpression(node);
  return mayLeap && node.questionDotToken !== undefined && !mayBe(node.expression, EITHER, page);
}

export const blanks = [
  {
    id: "blanks.made",
    says: "An empty text or a -1 here stands for nothing, and no type reminds a reader of it. Say null, and draw or skip it where it is null",
    finds: (node, page) => !page.isIn(...GENERATED) && standsForNothing(node, page),
  },
  {
    id: "blanks.tested",
    says: "This asks whether there is any text by its truth or its length, so an empty one passes for none. Give it null for none, and compare with null",
    finds: (node, page) => isTestedForText(node, page),
  },
  {
    id: "blanks.never",
    says: "The type says that this is never missing, so this guard only makes a reader wonder when it is. Take it out",
    finds: (node, page) => !page.isIn(...GENERATED) && (isGuardedInVain(node, page) || isAskedInVain(node, page)),
  },
];
