import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBindingElement,
  isBlock,
  isIdentifier,
  isNewExpression,
  isParameterDeclaration,
  isReturnStatement,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { bare, isFunction, within } from "./reading.mjs";

const FEWEST_PARTS = 12;

const isNamingItsOwn = ({ parent }) =>
  isBindingElement(parent) || isParameterDeclaration(parent) || isVariableDeclaration(parent);

function stepOf({ body }) {
  const [only, ...rest] = isBlock(body) ? body.statements : [];
  return only !== undefined && rest.length === 0 && isReturnStatement(only) && only.expression !== undefined
    ? bare(only.expression)
    : body;
}

function shapeOf(fn, page) {
  const own = new Set(
    [...within(fn)]
      .filter((node) => isIdentifier(node) && isNamingItsOwn(node) && node.parent.name === node)
      .map(({ text }) => text),
  );
  const order = new Map();
  const step = stepOf(fn);
  const parts = [step, ...within(step)].map((node) => {
    if (!isIdentifier(node)) {
      return node.kind >= SyntaxKind.FirstNode ? `${node.kind}` : page.text(node);
    }
    if (!own.has(node.text) || node.parent.name === node) {
      return node.text;
    }
    order.set(node.text, order.get(node.text) ?? order.size);
    return `own ${order.get(node.text)}`;
  });
  return parts.length < FEWEST_PARTS ? null : parts.join(" ");
}

const isNamed = (node) => node.name !== undefined || isVariableDeclaration(node.parent);

const placeOf = (node, page) => `${page.path}:${page.lineOf(node)}`;

const written = (page) => page.noted("functions and formats", () => new Map());

function whatIs(node, page) {
  if (isNewExpression(node) && page.text(node.expression).startsWith("Intl.")) {
    return page.text(node);
  }
  return isFunction(node) && node.body !== undefined && isNamed(node) ? shapeOf(node, page) : null;
}

const firstOf = (node, page) => written(page).get(whatIs(node, page));

const isLooked = (page) => page.path !== "" && !page.isIn("wire/");

export const twice = [
  {
    id: "layers.twice",
    says: (node, page) =>
      `${firstOf(node, page)} does just this already, by other names, so a change to one misses the other. Keep one, and use it in both`,
    notes: (node, page) => {
      const what = isLooked(page) ? whatIs(node, page) : null;
      if (what !== null && !written(page).has(what)) {
        written(page).set(what, placeOf(node, page));
      }
    },
    finds: (node, page) => isLooked(page) && whatIs(node, page) !== null && firstOf(node, page) !== placeOf(node, page),
  },
];
