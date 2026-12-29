import {
  isArrowFunction,
  isBindingElement,
  isCallExpression,
  isIdentifier,
  isImportSpecifier,
  isObjectBindingPattern,
  isPropertyAccessExpression,
  isSourceFile,
  isSpreadAssignment,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { around, bare, isInAType, memberOf } from "./reading.mjs";

const MACHINE = "core/machine.ts";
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

const isGivenBackByOthers = (node, page) =>
  isCallExpression(node) && page.isState(page.typeOf(node)) && !page.isOurCall(node);

export const machines = [
  {
    id: "machines.copied",
    says: "A copy of a state leaves behind what has to be done with a change of it. Change its fields with changes() of core/machine.ts, or its kind with the function its machine offers",
    finds: (node, page) =>
      page.path !== MACHINE &&
      ((isSpreadAssignment(node) && page.isState(page.typeOf(node.expression))) || isGivenBackByOthers(node, page)),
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
