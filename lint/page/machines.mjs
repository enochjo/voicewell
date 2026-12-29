import {
  isBindingElement,
  isCallExpression,
  isComputedPropertyName,
  isIdentifier,
  isImportDeclaration,
  isImportSpecifier,
  isObjectBindingPattern,
  isObjectLiteralExpression,
  isSpreadAssignment,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { bare, isInAType, nameCalled, within } from "./reading.mjs";

const MOVED_BY = {
  "core/place.ts": ["core/start.ts", "core/joining.ts", "core/ending.ts"],
  "core/sign_in.ts": ["core/signing_in.ts", "core/account.ts"],
  "core/recorder.ts": ["core/mic.ts"],
  "core/offer.ts": ["core/membership.ts"],
  "core/receipt.ts": ["core/ending.ts"],
};
const MACHINE = "core/machine.ts";
const MOVES = new Set(["begins", "goes"]);

const isTheMachine = (node, page) =>
  isIdentifier(node) && !isInAType(node) && page.sourceOf(node) === MACHINE && page.symbolOf(node)?.name === "machine";

const exportsIt = (statement) => statement?.modifiers?.length > 0;

function isItsOwn(call, page) {
  const declared = call.parent;
  return (
    isCallExpression(call) &&
    Object.hasOwn(MOVED_BY, page.path) &&
    isVariableDeclaration(declared) &&
    isObjectBindingPattern(declared.name) &&
    declared.name.elements.every((each) => each.propertyName === undefined && MOVES.has(page.text(each.name))) &&
    !exportsIt(declared.parent.parent)
  );
}

const isUsedAsAMove = ({ parent }, node) =>
  isBindingElement(parent) || (isCallExpression(parent) && parent.expression === node);

const isOfAMachine = (node, page) => isIdentifier(node) && Object.hasOwn(MOVED_BY, page.sourceOf(node) ?? "");

const isMoveCalled = (node, page) =>
  isCallExpression(node) && isOfAMachine(bare(node.expression), page) && page.isState(page.typeOf(node));

function begins(node, page) {
  const named = isCallExpression(node) ? bare(node.expression) : node;
  const declared = isOfAMachine(named, page) ? page.declarationOf(named) : undefined;
  return declared !== undefined && [...within(declared)].some((each) => nameCalled(each) === "begins");
}

function madeOf(node, page) {
  const value = bare(node);
  const declared = isIdentifier(value) && !isOfAMachine(value, page) ? page.declarationOf(value) : undefined;
  const isNamed = declared !== undefined && isVariableDeclaration(declared) && declared.initializer !== undefined;
  return isNamed ? madeOf(declared.initializer, page) : value;
}

const valuesIn = (node) =>
  node.properties
    .filter((each) => !isSpreadAssignment(each))
    .map((each) => each.initializer ?? each.name)
    .filter(Boolean);

export const machines = [
  {
    id: "machines.skipped",
    says: "This starts a machine afresh, or makes two moves as one, and so passes by what each move must do. Make one move from the state it is in",
    finds: (node, page) => {
      if (!page.isIn("core/") || Object.hasOwn(MOVED_BY, page.path)) {
        return false;
      }
      if (isMoveCalled(node, page)) {
        const [from] = node.arguments.map((each) => madeOf(each, page));
        return from !== undefined && (isMoveCalled(from, page) || begins(from, page));
      }
      return (
        isObjectLiteralExpression(node) &&
        node.properties.some((each) => isSpreadAssignment(each) && page.isState(page.typeOf(each.expression))) &&
        valuesIn(node).some((each) => begins(madeOf(each, page), page))
      );
    },
  },
  {
    id: "machines.copied",
    says: "A copy of a state may change only fields it names, never its kind. Make the move with the function its machine offers, in core/",
    finds: (node, page) => {
      if (!isObjectLiteralExpression(node) || page.path === MACHINE) {
        return false;
      }
      const spread = node.properties.filter((each) => isSpreadAssignment(each));
      const renames = (each) =>
        each.name !== undefined && (isComputedPropertyName(each.name) || /^["']?kind["']?$/.test(page.text(each.name)));
      return (
        spread.some((each) => page.isState(page.typeOf(each.expression))) &&
        (spread.length > 1 || node.properties.some(renames))
      );
    },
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
    id: "machines.moved",
    says: "Only the files that own this machine move it, as each move has effects that must go with it. Ask one of them, or, for a new machine, say who moves it in MOVED_BY of lint/page/machines.mjs",
    finds: (node, page) => {
      if (!(isIdentifier(node) && page.isIn("core/") && isImportSpecifier(node.parent))) {
        return false;
      }
      const from = page.sourceOf(node);
      const movers = MOVED_BY[from];
      if (movers === undefined || movers.includes(page.path)) {
        return false;
      }
      const type = page.typeOf(node);
      return page.givesState(type) || (page.isState(type) && !isTypeOnly(node.parent));
    },
  },
  {
    id: "machines.own",
    says: "A machine is kept inside the one file that owns it, as const { begins, goes } = machine<...>(), and offers a function for each move. Name a new one's movers in MOVED_BY of lint/page/machines.mjs",
    finds: (node, page) => {
      if (!page.isIn("core/") || page.path === MACHINE || !isIdentifier(node) || isInAType(node)) {
        return false;
      }
      if (isTheMachine(node, page)) {
        return !(isImportSpecifier(node.parent) || (node.parent.expression === node && isItsOwn(node.parent, page)));
      }
      return Object.hasOwn(MOVED_BY, page.path) && MOVES.has(node.text) && !isUsedAsAMove(node, node);
    },
  },
];

function isTypeOnly(specifier) {
  let at = specifier;
  while (at !== undefined && !isImportDeclaration(at)) {
    if (at.isTypeOnly || at.phaseModifier !== undefined) {
      return true;
    }
    at = at.parent;
  }
  return false;
}
