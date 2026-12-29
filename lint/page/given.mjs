import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBindingElement,
  isCallExpression,
  isIdentifier,
  isJsxAttribute,
  isJsxExpression,
  isJsxOpeningElement,
  isJsxSelfClosingElement,
  isJsxSpreadAttribute,
  isObjectBindingPattern,
  isObjectLiteralExpression,
  isParameterDeclaration,
  isPropertyAssignment,
  isShorthandPropertyAssignment,
  isSpreadAssignment,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { around, bare, functionCalled, isFunction, isInAType, isWords, SRC } from "./reading.mjs";

const A_CODES_WORD = /^[a-z][a-z\d_-]*(?: [a-z][a-z\d_-]*)*$/;
const ANYTHING = Symbol("anything");

const isTag = (node) => isJsxOpeningElement(node) || isJsxSelfClosingElement(node);

const given = (page) => page.noted("given to each input", () => new Map());

const placeOf = (fn, name) => `${around(fn, ({ parent }) => parent === undefined).path}:${fn.pos} ${name}`;

function note({ fn, name }, words, page) {
  const place = placeOf(fn, name);
  given(page).set(place, [...(given(page).get(place) ?? []), ...words]);
}

const noteAnything = (fn, page) => note({ fn, name: "" }, [ANYTHING], page);

const wordOf = (part, page) => {
  if (part.isLiteralType()) {
    return JSON.stringify(part.value);
  }
  return page.isNothing(part) || (part.flags & TypeFlags.BooleanLiteral) !== 0 ? page.nameOfPlain(part) : ANYTHING;
};

const isFromElsewhere = (value, page) =>
  isIdentifier(value) && (page.isGlobal(value) || page.sourceOf(value) !== page.path);

function mayBe(value, page) {
  if (isWords(value)) {
    return [JSON.stringify(value.text)];
  }
  return isFromElsewhere(value, page) ? [ANYTHING] : page.partsOf(page.typeOf(value)).map((part) => wordOf(part, page));
}

function functionNamed(name, page) {
  const declared = page.isGlobal(name) ? undefined : page.declarationOf(name);
  const fn = declared !== undefined && isVariableDeclaration(declared) ? declared.initializer : declared;
  return fn !== undefined && isFunction(fn) && fn.body !== undefined ? fn : null;
}

function noteFields(fn, literal, page) {
  for (const field of literal.properties) {
    if (isSpreadAssignment(field)) {
      noteAnything(fn, page);
    } else if (isPropertyAssignment(field) || isShorthandPropertyAssignment(field)) {
      note({ fn, name: field.name.text }, mayBe(field.initializer ?? field.name, page), page);
    }
  }
}

function noteCall(call, fn, page) {
  for (const [at, parameter] of fn.parameters.entries()) {
    const value = call.arguments[at] === undefined ? undefined : bare(call.arguments[at]);
    if (value === undefined) {
      noteAnything(fn, page);
    } else if (isIdentifier(parameter.name)) {
      note({ fn, name: parameter.name.text }, mayBe(value, page), page);
    } else if (isObjectLiteralExpression(value)) {
      noteFields(fn, value, page);
    } else {
      noteAnything(fn, page);
    }
  }
}

const saidIn = ({ initializer: told }) => (told !== undefined && isJsxExpression(told) ? told.expression : told);

function noteAttribute(fn, told, page) {
  if (isJsxSpreadAttribute(told)) {
    noteAnything(fn, page);
  } else if (isJsxAttribute(told)) {
    const value = saidIn(told);
    note({ fn, name: page.text(told.name) }, value === undefined ? ["true"] : mayBe(bare(value), page), page);
  }
}

function noteTag(tag, page) {
  const fn = isIdentifier(tag.tagName) ? functionNamed(tag.tagName, page) : null;
  for (const told of fn === null ? [] : tag.attributes.properties) {
    noteAttribute(fn, told, page);
  }
}

const isOnlyMentioned = (node) =>
  node.parent.name !== node &&
  !(isCallExpression(node.parent) && node.parent.expression === node) &&
  !(isTag(node.parent) && node.parent.tagName === node) &&
  ![SyntaxKind.ImportSpecifier, SyntaxKind.ExportSpecifier, SyntaxKind.JsxClosingElement].includes(node.parent.kind) &&
  !isInAType(node);

function noteGiven(node, page) {
  if (isTag(node)) {
    noteTag(node, page);
    return;
  }
  const fn = isCallExpression(node) ? functionCalled(node, page) : null;
  if (fn !== null && fn.body !== undefined) {
    noteCall(node, fn, page);
  }
  const mentioned = isIdentifier(node) && isOnlyMentioned(node) ? functionNamed(node, page) : null;
  if (mentioned !== null) {
    noteAnything(mentioned, page);
  }
}

function inputOf(node) {
  if (isParameterDeclaration(node) && isIdentifier(node.name)) {
    return isFunction(node.parent) ? { fn: node.parent, name: node.name.text } : null;
  }
  const isAField =
    isBindingElement(node) && isObjectBindingPattern(node.parent) && isParameterDeclaration(node.parent.parent);
  return isAField && isFunction(node.parent.parent.parent)
    ? { fn: node.parent.parent.parent, name: (node.propertyName ?? node.name).text }
    : null;
}

function valuesOf(node, page) {
  const input = inputOf(node);
  if (input === null || given(page).has(placeOf(input.fn, ""))) {
    return [];
  }
  const values = given(page).get(placeOf(input.fn, input.name)) ?? [];
  return values.includes(ANYTHING) ? [] : values;
}

const typeTaken = (node, page) => page.typeOf(node.name);

const isOnlyOne = (node, page) => new Set(valuesOf(node, page)).size === 1;

function neverGiven(node, page) {
  const values = valuesOf(node, page);
  const taken = values.length === 0 ? [] : page.partsOf(typeTaken(node, page));
  return taken.some((part) => !part.isStringLiteralType())
    ? []
    : taken.map((part) => JSON.stringify(part.value)).filter((word) => !values.includes(word));
}

const isAnyText = (node, page) =>
  page.partsOf(typeTaken(node, page)).some(({ flags }) => (flags & TypeFlags.String) !== 0);

const isAFewCodeWords = (node, page) => {
  const words = valuesOf(node, page).filter((word) => word !== "null");
  return (
    words.length > 0 &&
    isAnyText(node, page) &&
    words.every((word) => word.startsWith('"') && A_CODES_WORD.test(JSON.parse(word)))
  );
};

const isLooked = (page) => page.whole.includes(SRC) && !page.isIn("wire/");

export const inputs = [
  {
    id: "inputs.one-value",
    says: (node, page) =>
      `Whoever calls this hands ${node.name.text} the same ${valuesOf(node, page)[0]} each time, so a reader looks for the other ways that never come. Write it where it is used, and take the input out`,
    notes: (node, page) => noteGiven(node, page),
    finds: (node, page) => isLooked(page) && isOnlyOne(node, page),
  },
  {
    id: "inputs.never-given",
    says: (node, page) =>
      `Nobody ever hands ${node.name.text} ${neverGiven(node, page).join(" or ")}, so what is done with it is never seen. Take it out`,
    finds: (node, page) => isLooked(page) && neverGiven(node, page).length > 0,
  },
  {
    id: "inputs.few-words",
    says: (node, page) =>
      `${node.name.text} may be any text here, and is only ever one of ${[...new Set(valuesOf(node, page))].join(", ")}, so a slip in one does nothing and says nothing. Name the few in its type`,
    finds: (node, page) => isLooked(page) && isAFewCodeWords(node, page),
  },
];
