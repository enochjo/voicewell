import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBinaryExpression,
  isBindingElement,
  isCallExpression,
  isConditionalExpression,
  isElementAccessExpression,
  isIdentifier,
  isIfStatement,
  isJsxAttribute,
  isJsxExpression,
  isObjectLiteralExpression,
  isParameterDeclaration,
  isPropertyAssignment,
  isReturnStatement,
  isShorthandPropertyAssignment,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { around, bare, isFunction, isWords, namesOf, ofItsOwn, returnsOf, within } from "./reading.mjs";

const HEARS_A_TAP = /^on[A-Z]|[tT]apped$/;
const LETS_GO = "letGo";
const BRANCHES = new Set([
  ...[SyntaxKind.IfStatement, SyntaxKind.ConditionalExpression, SyntaxKind.SwitchStatement, SyntaxKind.TryStatement],
  ...[SyntaxKind.ForOfStatement, SyntaxKind.ForInStatement, SyntaxKind.ForStatement, SyntaxKind.WhileStatement],
]);
const JOINS = new Set([SyntaxKind.AmpersandAmpersandToken, SyntaxKind.BarBarToken, SyntaxKind.QuestionQuestionToken]);

const tells = (node, page) => !page.isIn("core/", "world/") && page.typeOf(node)?.getAliasSymbol()?.name === "Reports";

const isTold = (node, page) => isCallExpression(node) && tells(bare(node.expression), page);

const isPassedOn = ({ kind }) =>
  kind === SyntaxKind.ParenthesizedExpression || kind === SyntaxKind.ConditionalExpression;

const functionAround = (node) => around(node, isFunction);

const isCalled = (node) => isCallExpression(node.parent) && node.parent.expression === node;

function goesToAHandler(value, page) {
  const at = isPassedOn(value.parent) ? null : value.parent;
  if (at === null) {
    return goesToAHandler(value.parent, page);
  }
  if (isJsxExpression(at)) {
    return isJsxAttribute(at.parent) && HEARS_A_TAP.test(at.parent.name.text);
  }
  if (isPropertyAssignment(at)) {
    return HEARS_A_TAP.test(page.text(at.name)) || page.text(at.name) === LETS_GO;
  }
  if (isShorthandPropertyAssignment(at)) {
    return HEARS_A_TAP.test(at.name.text);
  }
  if (isVariableDeclaration(at)) {
    return namesOf(at.name, page).every((each) => isHeardAs(each, page));
  }
  const giver = functionAround(value);
  return giver !== undefined && returnsOf(giver).some((each) => leadsTo(each, value)) && isMadeForAHandler(giver, page);
}

const leadsTo = (answer, value) => answer === value || [...within(answer)].includes(value);

const isMadeForAHandler = (giver, page) =>
  isVariableDeclaration(giver.parent) &&
  namesOf(giver.parent.name, page).every((each) => isCalled(each) && goesToAHandler(each.parent, page));

function isHeardAs(name, page) {
  if (!isCalled(name)) {
    return goesToAHandler(name, page);
  }
  const caller = functionAround(name);
  return caller !== undefined && goesToAHandler(caller, page);
}

function isWhileDrawing(call, page) {
  const teller = functionAround(call);
  return teller === undefined || !goesToAHandler(teller, page);
}

const isJoined = (node) => isBinaryExpression(node) && JOINS.has(node.operatorToken.kind);

const isUnderAChoice = (call, teller) => {
  const chooses = around(call, (each) => each === teller || BRANCHES.has(each.kind) || isJoined(each));
  return chooses !== teller;
};

const leavesEarly = (call, teller) =>
  [...ofItsOwn(teller)].some(
    (node) =>
      isIfStatement(node) &&
      node.pos < call.pos &&
      [node.thenStatement, ...within(node.thenStatement)].some((each) => isReturnStatement(each)),
  );

const isSecond = (call, teller, page) =>
  [...ofItsOwn(teller)].some((node) => node !== call && node.pos < call.pos && isTold(node, page));

function isChosenBefore(told, page) {
  const value = bare(told);
  if (isObjectLiteralExpression(value)) {
    const [kind] = value.properties.filter((each) => each.name !== undefined && page.text(each.name) === "kind");
    return !(kind !== undefined && isPropertyAssignment(kind) && isWords(bare(kind.initializer)));
  }
  if (!isIdentifier(value)) {
    return isConditionalExpression(value) || isJoined(value) || isElementAccessExpression(value);
  }
  const declared = page.declarationOf(value);
  return (
    declared !== undefined &&
    isVariableDeclaration(declared) &&
    !isBindingElement(declared) &&
    declared.initializer !== undefined
  );
}

function functionIn(node, page) {
  const value = bare(node);
  if (isFunction(value)) {
    return value;
  }
  const declared = isIdentifier(value) ? page.declarationOf(value) : undefined;
  const named = declared !== undefined && isVariableDeclaration(declared) ? declared.initializer : undefined;
  return named !== undefined && isFunction(named) ? named : null;
}

const isTelling = (node, page) => {
  const fn = functionIn(node, page);
  return fn !== null && [...ofItsOwn(fn)].some((each) => isTold(each, page));
};

const picksATeller = (node, page) =>
  isConditionalExpression(node) && isTelling(node.whenTrue, page) && isTelling(node.whenFalse, page);

function isAChoice(call, page) {
  const teller = functionAround(call);
  return (
    teller !== undefined &&
    (isUnderAChoice(call, teller) ||
      leavesEarly(call, teller) ||
      isSecond(call, teller, page) ||
      call.arguments.some((each) => isChosenBefore(each, page)))
  );
}

const givesNothing = (type, page) =>
  page.answersOf(type).length > 0 && page.answersOf(type).every(({ flags }) => (flags & TypeFlags.Void) !== 0);

function runsWhatItWasHanded(call, page) {
  const callee = isCallExpression(call) ? bare(call.expression) : null;
  if (callee === null || !isIdentifier(callee) || page.isIn("core/", "world/", "look/") || page.isAHook) {
    return false;
  }
  const drawer = functionAround(call);
  const declared = page.declarationOf(callee);
  const taken =
    declared !== undefined && isBindingElement(declared) ? around(declared, isParameterDeclaration) : undefined;
  return (
    taken !== undefined &&
    taken.parent === drawer &&
    /^[A-Z]/.test(drawer.name?.text ?? "") &&
    givesNothing(page.typeOf(callee), page)
  );
}

const isHandedOn = (node, page) =>
  isIdentifier(node) && tells(node, page) && !isCalled(node) && !isBindingElement(node.parent);

export const reports = [
  {
    id: "views.while-drawing",
    says: "This reports something while the page is drawn, or when nobody has tapped, so drawing could change what is drawn. Report it from a handler, as onClick",
    finds: (node, page) =>
      (isTold(node, page) && isWhileDrawing(node, page)) || isHandedOn(node, page) || runsWhatItWasHanded(node, page),
  },
  {
    id: "views.chooses",
    says: "This view chooses what a tap means. Report the one tap there was, its kind written out, and let core/ settle what follows",
    finds: (node, page) =>
      !page.isIn("core/", "world/") && ((isTold(node, page) && isAChoice(node, page)) || picksATeller(node, page)),
  },
];
