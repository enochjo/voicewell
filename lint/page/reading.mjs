import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrowFunction,
  isAsExpression,
  isBinaryExpression,
  isCallExpression,
  isConditionalExpression,
  isElementAccessExpression,
  isFunctionDeclaration,
  isFunctionExpression,
  isIdentifier,
  isInterfaceDeclaration,
  isMethodDeclaration,
  isNonNullExpression,
  isNoSubstitutionTemplateLiteral,
  isParenthesizedExpression,
  isPropertyAccessExpression,
  isReturnStatement,
  isSatisfiesExpression,
  isSourceFile,
  isStringLiteral,
  isTypeAliasDeclaration,
  isTypeNode,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";

export const SRC = "phone_page/page/src/";

export const isWords = (node) => isStringLiteral(node) || isNoSubstitutionTemplateLiteral(node);

export const isFunction = (node) =>
  isArrowFunction(node) || isFunctionDeclaration(node) || isFunctionExpression(node) || isMethodDeclaration(node);

export function* within(node) {
  const inner = [];
  node.forEachChild((child) => {
    inner.push(child);
  });
  for (const child of inner) {
    yield child;
    yield* within(child);
  }
}

export function* ofItsOwn(node) {
  const inner = [];
  node.forEachChild((child) => {
    inner.push(child);
  });
  for (const child of inner) {
    yield child;
    if (!isFunction(child)) {
      yield* ofItsOwn(child);
    }
  }
}

export function around(node, isSought) {
  let at = node.parent;
  while (at !== undefined && !isSought(at)) {
    at = at.parent;
  }
  return at;
}

export const isAtTheTop = (node) => around(node, isFunction) === undefined;

const NAMES_WHAT_IT_HOLDS = [
  isFunctionDeclaration,
  isInterfaceDeclaration,
  isTypeAliasDeclaration,
  isVariableDeclaration,
];

export function namedAround(node, page) {
  let named = "";
  for (let at = node; at !== undefined; at = at.parent) {
    if (NAMES_WHAT_IT_HOLDS.some((is) => is(at)) && at.name !== undefined && isIdentifier(at.name)) {
      named = at.name.text;
    }
  }
  return `${page.path} ${named}`;
}

export function doerAround(node, page) {
  const doer = around(node, (each) => isFunction(each) && nameOfDoer(each) !== undefined);
  return `${page.path} ${doer === undefined ? "" : nameOfDoer(doer)}`;
}

const nameOfDoer = (fn) => (fn.name ?? (fn.parent.initializer === fn ? fn.parent.name : undefined))?.text;

export const isInAType = (node) =>
  around(node, (each) => isTypeNode(each) || isFunction(each) || isSourceFile(each)) !== undefined &&
  isTypeNode(around(node, (each) => isTypeNode(each) || isFunction(each) || isSourceFile(each)));

export function bare(node) {
  const wraps =
    isParenthesizedExpression(node) || isAsExpression(node) || isSatisfiesExpression(node) || isNonNullExpression(node);
  return wraps ? bare(node.expression) : node;
}

const EITHER = new Set([SyntaxKind.QuestionQuestionToken, SyntaxKind.BarBarToken, SyntaxKind.AmpersandAmpersandToken]);

export function eitherOf(node) {
  const value = bare(node);
  if (isConditionalExpression(value)) {
    return [value.whenTrue, value.whenFalse].flatMap(eitherOf);
  }
  return isBinaryExpression(value) && EITHER.has(value.operatorToken.kind)
    ? [value.left, value.right].flatMap(eitherOf)
    : [value];
}

export function memberOf(node) {
  if (isPropertyAccessExpression(node)) {
    return node.name.text;
  }
  return isElementAccessExpression(node) && isWords(node.argumentExpression) ? node.argumentExpression.text : null;
}

export const isMember = (node) => isPropertyAccessExpression(node) || isElementAccessExpression(node);

const IN_A_PATTERN = new Set([
  ...[SyntaxKind.ParenthesizedExpression, SyntaxKind.ArrayLiteralExpression, SyntaxKind.ObjectLiteralExpression],
  ...[SyntaxKind.PropertyAssignment, SyntaxKind.SpreadElement, SyntaxKind.SpreadAssignment, SyntaxKind.AsExpression],
]);

const assigns = ({ kind }) => kind >= SyntaxKind.FirstAssignment && kind <= SyntaxKind.LastAssignment;

const counts = ({ operator }) => operator === SyntaxKind.PlusPlusToken || operator === SyntaxKind.MinusMinusToken;

export function isChanged(node) {
  const { parent } = node;
  switch (parent?.kind) {
    case SyntaxKind.BinaryExpression:
      return parent.left === node && assigns(parent.operatorToken);
    case SyntaxKind.PrefixUnaryExpression:
    case SyntaxKind.PostfixUnaryExpression:
      return counts(parent);
    case SyntaxKind.DeleteExpression:
      return true;
    case SyntaxKind.ForOfStatement:
    case SyntaxKind.ForInStatement:
      return parent.initializer === node;
    default:
      return parent !== undefined && IN_A_PATTERN.has(parent.kind) && parent.name !== node && isChanged(parent);
  }
}

const EQUALS = new Set([
  ...[SyntaxKind.EqualsEqualsEqualsToken, SyntaxKind.ExclamationEqualsEqualsToken],
  ...[SyntaxKind.EqualsEqualsToken, SyntaxKind.ExclamationEqualsToken],
]);

export const isEqualTo = ({ operatorToken }) => EQUALS.has(operatorToken.kind);

export const returnsOf = (fn) =>
  isArrowFunction(fn) && fn.body.kind !== SyntaxKind.Block
    ? [fn.body]
    : [...ofItsOwn(fn)]
        .filter((node) => isReturnStatement(node) && node.expression !== undefined)
        .map((each) => each.expression);

export const namesOf = (named, page) => {
  const symbol = page.symbolOf(named);
  return [...within(page.file)].filter(
    (node) =>
      isIdentifier(node) && node !== named && node.text === named.text && page.symbolOf(node)?.id === symbol?.id,
  );
};

export const wordsIn = (type, page) =>
  page
    .partsOf(type)
    .filter((part) => part.isStringLiteralType() && /^[\w-]*$/.test(part.value))
    .map(({ value }) => value);

export function functionCalled(call, page) {
  const callee = isCallExpression(call) ? bare(call.expression) : null;
  if (callee === null || !isIdentifier(callee) || page.isGlobal(callee)) {
    return null;
  }
  const declared = page.declarationOf(callee);
  const fn = declared !== undefined && isVariableDeclaration(declared) ? declared.initializer : declared;
  return fn !== undefined && isFunction(fn) ? fn : null;
}

export const nameCalled = (node) =>
  isCallExpression(node) && isIdentifier(bare(node.expression)) ? bare(node.expression).text : null;
