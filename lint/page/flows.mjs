import { NodeFlags, SyntaxKind } from "typescript/unstable/ast";
import {
  isBindingElement,
  isCallExpression,
  isIdentifier,
  isObjectLiteralExpression,
  isParameterDeclaration,
  isPropertyAssignment,
  isShorthandPropertyAssignment,
  isSourceFile,
  isSpreadAssignment,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { eitherOf } from "./moves.mjs";
import { around, bare, functionCalled, isFunction, isMember, memberOf, returnsOf } from "./reading.mjs";

const handed = (page) => page.noted("handed to each parameter", () => new Map());

const keyOf = (parameter) => `${around(parameter, isSourceFile).path}:${parameter.pos}`;

export function noteHanded(call, page) {
  const fn = functionCalled(call, page);
  for (const [at, given] of fn === null ? [] : call.arguments.entries()) {
    const parameter = fn.parameters[at];
    if (parameter !== undefined) {
      const key = keyOf(parameter);
      handed(page).set(key, [...(handed(page).get(key) ?? []), given]);
    }
  }
}

const handedTo = (parameter, page) => handed(page).get(keyOf(parameter)) ?? [];

export const givenTo = (field) => (isPropertyAssignment(field) ? field.initializer : field.name);

const isAField = (each) => isPropertyAssignment(each) || isShorthandPropertyAssignment(each);

const isAPattern = ({ kind }) =>
  kind === SyntaxKind.BindingElement ||
  kind === SyntaxKind.ObjectBindingPattern ||
  kind === SyntaxKind.ArrayBindingPattern;

function calledIn(call, page) {
  const fn = functionCalled(call, page);
  if (fn !== null) {
    return [fn];
  }
  const callee = bare(call.expression);
  const declared = isIdentifier(callee) ? page.declarationOf(callee) : undefined;
  return declared !== undefined && isParameterDeclaration(declared)
    ? handedTo(declared, page).flatMap((each) => functionsIn(each, page))
    : [];
}

function functionsIn(value, page) {
  return mayBe(value, page).flatMap((each) => {
    if (isFunction(each)) {
      return [each];
    }
    const declared = isIdentifier(each) ? page.declarationOf(each) : undefined;
    return declared !== undefined && isFunction(declared) ? [declared] : [];
  });
}

function takenFrom(whole, name, { page, seen }) {
  return mayBe(whole, page, seen).flatMap((each) => {
    if (!isObjectLiteralExpression(each)) {
      return [];
    }
    const [field] = each.properties.filter((one) => isAField(one) && page.text(one.name) === name);
    const spread = each.properties.filter(isSpreadAssignment).map(({ expression }) => expression);
    return field === undefined
      ? spread.flatMap((one) => takenFrom(one, name, { page, seen }))
      : mayBe(givenTo(field), page, seen);
  });
}

function declaredAs(name, page, seen) {
  const declared = page.declarationOf(name);
  if (declared === undefined) {
    return [];
  }
  if (isBindingElement(declared)) {
    const root = around(declared, (each) => !isAPattern(each));
    const taken = page.text(declared.propertyName ?? declared.name);
    return comesTo(root, page).flatMap((each) => takenFrom(each, taken, { page, seen }));
  }
  return comesTo(declared, page).flatMap((each) => mayBe(each, page, seen));
}

function comesTo(declared, page) {
  if (isParameterDeclaration(declared)) {
    return handedTo(declared, page);
  }
  const isSettled =
    isVariableDeclaration(declared) &&
    declared.initializer !== undefined &&
    (declared.parent.flags & NodeFlags.Const) !== 0;
  return isSettled ? [declared.initializer] : [];
}

const isAMove = (call, page) => page.fieldNames(page.typeOf(call)).some((name) => name.startsWith("__@MADE"));

function cameFrom(value, page, seen) {
  if (isIdentifier(value)) {
    return page.isGlobal(value) ? [] : declaredAs(value, page, seen);
  }
  if (isMember(value)) {
    return memberOf(value) === null ? [] : takenFrom(value.expression, memberOf(value), { page, seen });
  }
  return isCallExpression(value) && !isAMove(value, page)
    ? calledIn(value, page).flatMap((fn) => returnsOf(fn).flatMap((each) => mayBe(each, page, seen)))
    : [];
}

export function mayBe(node, page, seen = new Set()) {
  const value = bare(node);
  if (seen.has(value)) {
    return [];
  }
  seen.add(value);
  const either = eitherOf(value);
  if (either.length > 1) {
    return either.flatMap((each) => mayBe(each, page, seen));
  }
  const from = cameFrom(value, page, seen);
  return from.length === 0 ? [value] : from;
}

export function* fieldsWritten(node, page) {
  for (const whole of mayBe(node, page).filter(isObjectLiteralExpression)) {
    for (const each of whole.properties) {
      if (isSpreadAssignment(each)) {
        yield* fieldsWritten(each.expression, page);
      } else if (isAField(each)) {
        yield each;
      }
    }
  }
}
