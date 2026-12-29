import { NodeFlags, SyntaxKind } from "typescript/unstable/ast";
import {
  isBinaryExpression,
  isBindingElement,
  isCallExpression,
  isConditionalExpression,
  isFunctionDeclaration,
  isIdentifier,
  isImportSpecifier,
  isObjectLiteralExpression,
  isParameterDeclaration,
  isPropertyAssignment,
  isPropertySignatureDeclaration,
  isShorthandPropertyAssignment,
  isSpreadAssignment,
  isTypeLiteralNode,
  isTypeReferenceNode,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { MOVED_BY } from "./machines.mjs";
import {
  around,
  bare,
  functionCalled,
  isFunction,
  isInAType,
  isMember,
  isStepped,
  memberOf,
  nameCalled,
  onlyNarrows,
  returnsOf,
} from "./reading.mjs";

const EITHER = new Set([SyntaxKind.QuestionQuestionToken, SyntaxKind.BarBarToken, SyntaxKind.AmpersandAmpersandToken]);
const MAKES_MACHINES = new Set(["core/machine.ts", "core/step.ts", "core/held.ts"]);
const ONLY_IN = {
  pageAfter: { path: "page.tsx", inside: "happened" },
  pageOpened: { path: "page.tsx", inside: "open" },
  sealed: { path: "core/whole_page.ts", inside: "pageAfter" },
  sealedAtFirst: { path: "core/whole_page.ts", inside: "pageOpened" },
};
const WHOLE_PAGE = new Set(["PageHeld", "PageStep"]);

const isNothing = (node) => node.kind === SyntaxKind.NullKeyword;

export function eitherOf(node) {
  const value = bare(node);
  if (isConditionalExpression(value)) {
    return [value.whenTrue, value.whenFalse].flatMap(eitherOf);
  }
  return isBinaryExpression(value) && EITHER.has(value.operatorToken.kind)
    ? [value.left, value.right].flatMap(eitherOf)
    : [value];
}

const isStanding = (node, page) =>
  nameCalled(node) === "standing" && page.sourceOf(bare(node.expression)) === "core/machine.ts";

function stateGivenBy(type, page) {
  if (type === undefined || isStepped(type, page)) {
    return null;
  }
  if (page.isState(type)) {
    return page.machineOf(type);
  }
  const to = page.fieldOf(type, "to");
  return to !== undefined && page.isState(to) ? page.machineOf(to) : null;
}

export const isMoving = (fn, page) =>
  page.isIn("core/") && !MAKES_MACHINES.has(page.path) && stateGivenBy(page.answerOf(fn), page) !== null;

const isOfMachine = (node, machine, page) => {
  const type = page.typeOf(node);
  return type !== undefined && page.isState(type) && page.machineOf(type) === machine;
};

const isStepCalled = (call, page) => isStepped(page.typeOf(call), page);

const givesOne = (call, machine, page) =>
  isCallExpression(call) && !isStanding(call, page) && stateGivenBy(page.typeOf(call), page) === machine;

function declaredAs(node, page) {
  const declared = page.declarationOf(node);
  const root =
    declared !== undefined && isBindingElement(declared)
      ? around(declared, (each) => !isPartOfAPattern(each))
      : declared;
  return { declared, root };
}

const isPartOfAPattern = ({ kind }) =>
  kind === SyntaxKind.BindingElement ||
  kind === SyntaxKind.ObjectBindingPattern ||
  kind === SyntaxKind.ArrayBindingPattern;

const fieldTaken = (declared) => {
  const named = declared.propertyName ?? declared.name;
  return isBindingElement(declared) && isIdentifier(named) ? named.text : null;
};

const isFromAPattern = (declared) =>
  isBindingElement(declared) && declared.parent.kind === SyntaxKind.ObjectBindingPattern;

const isSameField = (name, field) => field === null || name === null || name === "to" || name === field;

function isTheSameField(value, { field, copied }, page) {
  const name = memberOf(value);
  const isOfAnother = name !== "to" && copied !== undefined && !copied.includes(page.text(bare(value.expression)));
  return name !== null && isSameField(name, field) && !isOfAnother;
}

function comesOfIdentifier(node, wanted, page) {
  const { declared, root } = declaredAs(node, page);
  if (root === undefined || !(declared === root || isFromAPattern(declared))) {
    return false;
  }
  const taken = isBindingElement(declared) ? fieldTaken(declared) : null;
  if (isParameterDeclaration(root)) {
    return taken === null || isSameField(taken, wanted.field);
  }
  if (!isVariableDeclaration(root) || root.initializer === undefined) {
    return false;
  }
  const isWhole = taken === null || taken === "to";
  return isWhole ? comesOfOne(root.initializer, wanted, page) : isSameField(taken, wanted.field);
}

function comesOfCall(call, wanted, page) {
  if (isStanding(call, page)) {
    return comesOfOne(call.arguments[0], wanted, page);
  }
  return (
    isStepCalled(call, page) ||
    call.arguments.some((each) => isOfMachine(each, wanted.machine, page) && comesOfOne(each, wanted, page))
  );
}

function comesOfOne(node, wanted, page) {
  return eitherOf(node).every((value) => {
    if (isNothing(value)) {
      return true;
    }
    if (isIdentifier(value)) {
      return comesOfIdentifier(value, wanted, page);
    }
    if (isCallExpression(value)) {
      return comesOfCall(value, wanted, page);
    }
    if (isMember(value)) {
      return isTheSameField(value, wanted, page);
    }
    return isObjectLiteralExpression(value) && comesOfCopy(value, wanted, page);
  });
}

function comesOfCopy(copy, wanted, page) {
  const from = copy.properties.filter((each) => isSpreadAssignment(each));
  const [to] = copy.properties.filter((each) => page.text(each.name ?? each) === "to");
  if (to !== undefined) {
    return comesOfOne(valueIn(to), wanted, page);
  }
  return from.some(({ expression }) => comesOfOne(expression, { ...wanted, field: null }, page));
}

const valueIn = (field) => (isPropertyAssignment(field) ? field.initializer : field.name);

export const isMadeByItsMachine = (node, page) => {
  const makes = around(node, (each) => ["begins", "goes"].includes(nameCalled(each)));
  return makes !== undefined && Object.hasOwn(MOVED_BY, page.path);
};

function isPutFromElsewhere(node, page) {
  if (!((isPropertyAssignment(node) || isShorthandPropertyAssignment(node)) && isIdentifier(node.name))) {
    return false;
  }
  const value = valueIn(node);
  const type = page.typeOf(value);
  const isHanded = isCallExpression(node.parent.parent) && node.parent.parent.arguments.includes(node.parent);
  if (type === undefined || !page.isState(type) || isHanded || isMadeByItsMachine(node, page)) {
    return false;
  }
  const field = node.name.text === "to" ? null : node.name.text;
  const spread = node.parent.properties.filter((each) => isSpreadAssignment(each));
  const copied =
    field === null || spread.length === 0 ? undefined : spread.map((each) => page.text(bare(each.expression)));
  return !comesOfOne(value, { machine: page.machineOf(type), field, copied }, page);
}

function isGivenFromNowhere(node, page) {
  if (!isFunction(node)) {
    return false;
  }
  const machine = stateGivenBy(page.answerOf(node), page);
  return machine !== null && returnsOf(node).some((each) => !comesOfOne(each, { machine, field: null }, page));
}

const isNarrowed = (call, page) => {
  const fn = functionCalled(call, page);
  return isStanding(call, page) || (fn !== null && onlyNarrows(fn, page));
};

function madeFrom(node, page) {
  if (isNarrowed(node, page)) {
    return [...node.arguments];
  }
  if (isMember(node)) {
    return memberOf(node) === "to" ? [node.expression] : [];
  }
  if (isObjectLiteralExpression(node)) {
    return node.properties.filter((each) => isSpreadAssignment(each)).map(({ expression }) => expression);
  }
  if (isIdentifier(node)) {
    const { root } = declaredAs(node, page);
    return root !== undefined && isVariableDeclaration(root) && root.initializer !== undefined
      ? [root.initializer]
      : [];
  }
  return [];
}

const standsOn = (node, page) =>
  eitherOf(node).flatMap((value) =>
    isCallExpression(value) && !isNarrowed(value, page)
      ? [value]
      : madeFrom(value, page).flatMap((each) => standsOn(each, page)),
  );

function makesTwoMoves(call, page) {
  if (!isCallExpression(call) || isStanding(call, page) || isStepCalled(call, page)) {
    return false;
  }
  const machine = stateGivenBy(page.typeOf(call), page);
  return (
    machine !== null &&
    call.arguments.some((each) =>
      standsOn(each, page).some((from) => givesOne(from, machine, page) && !isStepCalled(from, page)),
    )
  );
}

const isAStateThatChanges = (node, page) =>
  isVariableDeclaration(node) && (node.parent.flags & NodeFlags.Const) === 0 && page.isState(page.typeOf(node));

const isHandedOver = (literal) =>
  around(
    literal,
    (each) => isParameterDeclaration(each) || isTypeReferenceNode(each) || isFunctionDeclaration(each),
  ) !== undefined;

const holdsOne = (type, page) =>
  page.isState(type) ||
  page.answersOf(type).some((each) => page.isState(each)) ||
  page.partsOf(type).some((part) => page.argumentsOf(part).some((each) => page.isState(each)));

function keepsAState(node, page) {
  if (!isPropertySignatureDeclaration(node) || MAKES_MACHINES.has(page.path)) {
    return false;
  }
  const type = page.typeOf(node);
  const isInline = isTypeLiteralNode(node.parent) && isHandedOver(node.parent);
  if (type === undefined || isInline || !holdsOne(type, page)) {
    return false;
  }
  const isPartOfAState = Object.hasOwn(MOVED_BY, page.path) && page.isState(type) && page.machineOf(type) !== page.path;
  return !isPartOfAState;
}

const isBegun = (node, page) =>
  isIdentifier(node) &&
  !isInAType(node) &&
  !isImportSpecifier(node.parent) &&
  page.sourceOf(node) === "core/machine.ts" &&
  page.symbolOf(node).name === "begun" &&
  page.path !== "core/machine.ts";

const isNamed = (node, name) =>
  (isFunctionDeclaration(node) && node.name?.text === name) ||
  (isVariableDeclaration(node) && isIdentifier(node.name) && node.name.text === name);

const isRenamed = (node, page) =>
  isImportSpecifier(node) && node.propertyName !== undefined && Object.hasOwn(ONLY_IN, page.text(node.propertyName));

function isUsedElsewhere(node, page) {
  if (!(isIdentifier(node) && Object.hasOwn(ONLY_IN, node.text)) || page.path === "" || isInAType(node)) {
    return false;
  }
  const { path, inside } = ONLY_IN[node.text];
  if (page.sourceOf(node) === page.path || !/^core\/(?:held|whole_page)\.ts$/.test(page.sourceOf(node) ?? "")) {
    return false;
  }
  if (page.path !== path) {
    return true;
  }
  const isHandedStraightOn = path !== "page.tsx" || isCallExpression(node.parent.parent);
  return !(
    isImportSpecifier(node.parent) ||
    (nameCalled(node.parent) === node.text && isHandedStraightOn && around(node, (each) => isNamed(each, inside)))
  );
}

const isAStepWrittenOut = (node, page) =>
  isObjectLiteralExpression(node) &&
  page.partsOf(page.meantBy(node)).some((part) => part.getSymbol()?.name === "PageStep");

function keepsAPage(node, page) {
  if (page.path !== "page.tsx" || !isVariableDeclaration(node)) {
    return page.path === "page.tsx" && isAStepWrittenOut(node, page);
  }
  const held = page.partsOf(page.typeOf(node)).some((part) => WHOLE_PAGE.has(part.getSymbol()?.name));
  return held && !(isIdentifier(node.name) && node.name.text === "page" && node.initializer === undefined);
}

export const moves = [
  {
    id: "machines.from",
    says: "This gives a state without saying which state it came from, so no table checks the move. Give back the state that was handed in, a copy of it, or what a move makes of it",
    finds: (node, page) =>
      page.isIn("core/") &&
      !MAKES_MACHINES.has(page.path) &&
      (isPutFromElsewhere(node, page) || isGivenFromNowhere(node, page) || isAStateThatChanges(node, page)),
  },
  {
    id: "machines.twice",
    says: "This makes two moves as one, and so passes by what the first must do. Make one move from the state it is in",
    finds: (node, page) => page.isIn("core/") && !MAKES_MACHINES.has(page.path) && makesTwoMoves(node, page),
  },
  {
    id: "machines.begun",
    says: "A machine begins only where the state that holds it is made. Call begun() inside the goes() or begins() that makes it",
    finds: (node, page) => isBegun(node, page) && page.path !== "core/held.ts" && !isMadeByItsMachine(node, page),
  },
  {
    id: "machines.kept",
    says: "A state kept here could be put back later, past its table. Keep the one fact that is needed from it",
    finds: (node, page) => page.isIn("core/") && keepsAState(node, page),
  },
  {
    id: "machines.page",
    says: "The page is opened once and stepped in one place, page.tsx, which holds only the last answer. Report what happened, and draw from the page as it stands",
    finds: (node, page) => isUsedElsewhere(node, page) || isRenamed(node, page) || keepsAPage(node, page),
  },
];
