import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBindingElement,
  isCallExpression,
  isCatchClause,
  isIdentifier,
  isIfStatement,
  isNewExpression,
  isParameterDeclaration,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { around, bare, functionCalled, isFunction, isMember, isWords, memberOf, ofItsOwn, within } from "./reading.mjs";

const TELLS = new Set(["Hears", "Reports"]);

const isTold = (node, page) =>
  isCallExpression(node) && TELLS.has(page.typeOf(bare(node.expression))?.getAliasSymbol()?.name);

const isAskedByClass = ({ expression }) =>
  [expression, ...within(expression)].some(({ operatorToken }) => operatorToken?.kind === SyntaxKind.InstanceOfKeyword);

function isThrownWell(node, body) {
  const test = around(node, (each) => each === body || isIfStatement(each));
  return (
    test === body || test === undefined || !isIfStatement(test) || (isAskedByClass(test) && isThrownWell(test, body))
  );
}

function goesOn(body, page, seen = new Set()) {
  return [body, ...ofItsOwn(body)].some((node) => {
    if ((node.kind === SyntaxKind.ThrowStatement && isThrownWell(node, body)) || isTold(node, page)) {
      return true;
    }
    const inner = functionCalled(node, page);
    if (inner === null || seen.has(inner)) {
      return false;
    }
    seen.add(inner);
    return goesOn(inner.body, page, seen);
  });
}

const isUsed = (name, scope, page) =>
  [...within(scope)].some(
    (each) => isIdentifier(each) && each.text === name.text && page.symbolOf(each)?.id === page.symbolOf(name)?.id,
  );

const isRead = (named, scope, page) =>
  named !== undefined &&
  [named, ...within(named)].some(
    (each) => isIdentifier(each) && (each === named || isBindingElement(each.parent)) && isUsed(each, scope, page),
  );

const meets = (fn, page) => isRead(fn.parameters[0]?.name, fn.body, page) && goesOn(fn.body, page);

function isPromisesOwn(declared) {
  const maker = isParameterDeclaration(declared) ? declared.parent : undefined;
  return (
    maker !== undefined &&
    isFunction(maker) &&
    maker.parameters[1]?.pos === declared.pos &&
    isNewExpression(maker.parent) &&
    maker.parent.expression.text === "Promise"
  );
}

function isMetBy(handler, page) {
  const value = bare(handler);
  if (isFunction(value)) {
    return meets(value, page);
  }
  if (isCallExpression(value)) {
    const handed = value.arguments.filter((each) => isFunction(bare(each)));
    return page.isOurCall(value) && handed.length > 0 && handed.every((each) => isMetBy(each, page));
  }
  const declared = isIdentifier(value) ? page.declarationOf(value) : undefined;
  if (declared === undefined) {
    return false;
  }
  const named = isVariableDeclaration(declared) ? declared.initializer : declared;
  return isPromisesOwn(declared) || (named !== undefined && isFunction(named) && meets(named, page));
}

function handlerOf(node) {
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  if (callee === null || !isMember(callee)) {
    return;
  }
  const [first, second] = node.arguments;
  switch (memberOf(callee)) {
    case "catch":
      return first ?? node;
    case "then":
      return second;
    default:
      return;
  }
}

function isUnmet(node, page) {
  if (isCatchClause(node)) {
    return !(isRead(node.variableDeclaration?.name, node.block, page) && goesOn(node.block, page));
  }
  const handler = handlerOf(node);
  return handler !== undefined && !isMetBy(handler, page);
}

const isAReason = (node) =>
  (isMember(node) && memberOf(node) === "reason") ||
  (isBindingElement(node) && (node.propertyName ?? node.name).text === "reason");

const isSettled = (node) => isCallExpression(node) && memberOf(bare(node.expression)) === "allSettled";

const isLost = (node, page) =>
  isCallExpression(node) && /^Promise\.(?:any|race)$/.test(page.text(bare(node.expression)));

const HEARS_ALL = new Set(["error", "rejectionhandled", "unhandledrejection"]);

function isHeardByWindow({ parent }) {
  const callee = isCallExpression(parent) ? bare(parent.expression) : null;
  return callee !== null && (isIdentifier(callee) || /^(?:document|self|window)$/.test(callee.expression.text ?? ""));
}

export const failures = [
  {
    id: "failures.unmet",
    says: "Whatever went wrong here, a bug too, ends as if nothing had. Read the failure, throw again any but the one expected, told by instanceof, and report that one as a happening",
    finds: (node, page) => isUnmet(node, page),
  },
  {
    id: "failures.hushed",
    says: "This keeps every failure on the page from being heard of, bugs too. Take it out, and meet each failure where it can happen",
    finds: (node) => isWords(node) && HEARS_ALL.has(node.text) && isHeardByWindow(node),
  },
  {
    id: "failures.settled",
    says: "One promise answers here for the rest, and nobody hears which of them failed. Use Promise.all, or allSettled with each result's reason read",
    finds: (node, page) => {
      if (isLost(node, page)) {
        return true;
      }
      const fn = isSettled(node) ? around(node, (each) => isFunction(each) || each.parent === undefined) : undefined;
      return fn !== undefined && ![...within(fn)].some(isAReason);
    },
  },
];
