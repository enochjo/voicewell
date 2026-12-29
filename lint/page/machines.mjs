import {
  isArrowFunction,
  isBindingElement,
  isCallExpression,
  isIdentifier,
  isImportSpecifier,
  isObjectBindingPattern,
  isObjectLiteralExpression,
  isPropertyAccessExpression,
  isSourceFile,
  isSpreadAssignment,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { excepted } from "./excepted.mjs";
import { around, bare, isInAType, memberOf, namedAround } from "./reading.mjs";

const MACHINE = "core/machine.ts";
const COPIES = excepted("COPIES of lint/page/machines.mjs", {
  "core/machine.ts changes":
    "it copies a state but for the fields that change, and gives what has to be done with those",
});
const MAKES_STEPS = excepted("MAKES_STEPS of lint/page/machines.mjs", {
  "core/machine.ts machine": "its types let only a move of the machine's own table through",
  "core/machine.ts changes": "its types let the fields of a state change, and never its kind",
  "core/machine.ts stays": "it gives back the very state it was handed",
  "core/machine.ts stillDoes": "it adds what is left to do when an answer comes late, and leaves the state be",
});
const MOVES = new Set(["begins", "goes"]);

const isTheMachine = (node, page) =>
  isIdentifier(node) && !isInAType(node) && page.sourceOf(node) === MACHINE && page.symbolOf(node)?.name === "machine";

const isAtTheTopOf = (statement) => statement !== undefined && isSourceFile(statement.parent);

const exportsIt = (statement) => statement?.modifiers?.length > 0;

const statementOf = (declared) => declared.parent.parent;

const isCalled = (node) => isCallExpression(node.parent) && node.parent.expression === node;

function isKeptInItsFile(call) {
  const isFor = isArrowFunction(call.parent) && call.parent.body === call;
  const declared = isFor ? call.parent.parent : call.parent;
  if (!(isVariableDeclaration(declared) && isAtTheTopOf(statementOf(declared)) && !exportsIt(statementOf(declared)))) {
    return false;
  }
  return isFor ? isIdentifier(declared.name) : onlyTakesMoves(declared.name);
}

const onlyTakesMoves = (pattern) =>
  isObjectBindingPattern(pattern) &&
  pattern.elements.every((each) => each.propertyName === undefined && MOVES.has(each.name.text));

const isFromTheMachine = (declared, page) => {
  const root = isBindingElement(declared) ? around(declared, isVariableDeclaration) : declared;
  const from = root !== undefined && isVariableDeclaration(root) ? root.initializer : undefined;
  const call = from !== undefined && isArrowFunction(from) ? from.body : from;
  return call !== undefined && isCallExpression(call) && isTheMachine(bare(call.expression), page);
};

function isAMoveHandedOn(node, page) {
  if (isBindingElement(node.parent) || isVariableDeclaration(node.parent)) {
    return false;
  }
  const declared = page.declarationOf(node);
  if (declared === undefined || page.isGlobal(node) || !isFromTheMachine(declared, page)) {
    return false;
  }
  const isMoved = !isBindingElement(declared) && isCalled(node);
  return !(isBindingElement(declared) ? isCalled(node) : isMoved && isAMoveMade(node.parent));
}

const isAMoveMade = (made) =>
  isPropertyAccessExpression(made.parent) && MOVES.has(memberOf(made.parent)) && isCalled(made.parent);

const setsAState = (node, page) =>
  isObjectLiteralExpression(node) &&
  node.properties.some(({ name }) => name !== undefined && page.text(name) === "[MADE]") &&
  !MAKES_STEPS.lets(namedAround(node, page));

export const machines = [
  {
    id: "machines.set",
    says: "This would set a state past its machine's table, whatever it was before. Leave core/machine.ts as it is, and write the move in the file of the machine it belongs to, with that machine's own begins or goes",
    finds: (node, page) => setsAState(node, page),
  },
  {
    id: "machines.copied",
    says: "A copy of a state leaves behind what has to be done with a change of it. Change its fields with changes() of core/machine.ts, or its kind with the function its machine offers",
    finds: (node, page) =>
      isSpreadAssignment(node) && page.isState(page.typeOf(node.expression)) && !COPIES.lets(namedAround(node, page)),
  },
  {
    id: "machines.outside",
    says: "Only core/ holds a state of the page. Report what happened, or ask a function of core/ whose name says Shown",
    finds: (node, page) => {
      if (page.isIn("core/", "wire/") || !isIdentifier(node) || isInAType(node)) {
        return false;
      }
      const type = page.typeOf(node);
      return (
        page.sourceOf(node) === MACHINE || (type !== undefined && (page.holdsState(type) || page.givesAState(type)))
      );
    },
  },
  {
    id: "machines.own",
    says: "A machine is kept inside the one file that owns it, as const { begins, goes } = machine<...>(), and offers a function for each move, with its effects",
    finds: (node, page) => {
      if (!page.isIn("core/") || page.path === MACHINE || !isIdentifier(node) || isInAType(node)) {
        return false;
      }
      if (isTheMachine(node, page)) {
        return !(isImportSpecifier(node.parent) || (isCalled(node) && isKeptInItsFile(node.parent)));
      }
      return isAMoveHandedOn(node, page);
    },
  },
];
