import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrowFunction,
  isBinaryExpression,
  isBindingElement,
  isCallExpression,
  isConditionalExpression,
  isExpression,
  isFunctionExpression,
  isIdentifier,
  isIfStatement,
  isJsxAttribute,
  isJsxExpression,
  isJsxSpreadAttribute,
  isObjectLiteralExpression,
  isParameterDeclaration,
  isPropertyAssignment,
  isReturnStatement,
  isShorthandPropertyAssignment,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import {
  around,
  bare,
  isAtTheTop,
  isEqualTo,
  isFunction,
  isInAType,
  isMember,
  isWords,
  memberOf,
  ofItsOwn,
  within,
  wordsIn,
} from "./reading.mjs";

const TAPPED_ON = { button: "onClick", form: "onSubmit" };
const REPORTS_A_TOUCH = {
  "session/hooks/tapped.ts": "the words of a bubble are tapped, but not by a finger that is choosing text",
  "session/hooks/pull.ts": "a finger that pulls the Menu is followed until it lifts, past every element",
  "session/pull.ts": "it is what follows that finger",
};
const TOUCHES = { useTapped: "session/conversation.tsx", usePull: "session/menu.tsx" };
const HANDED_IN = {
  now: "the page is told the time, as core/ has no clock",
  newKey: "chance is handed in, as core/ has none",
  typedIn: "what somebody typed stands in the field until it is told",
};
const BRANCHES = new Set([
  ...[SyntaxKind.IfStatement, SyntaxKind.ConditionalExpression, SyntaxKind.SwitchStatement, SyntaxKind.TryStatement],
  ...[SyntaxKind.ForOfStatement, SyntaxKind.ForInStatement, SyntaxKind.ForStatement, SyntaxKind.WhileStatement],
]);
const JOINS = new Set([SyntaxKind.AmpersandAmpersandToken, SyntaxKind.BarBarToken, SyntaxKind.QuestionQuestionToken]);
const DEEPEST = 3;

const isLooked = (page) => page.path !== "" && page.path !== "page.tsx" && !page.isIn("core/", "world/", "wire/");

const isJoined = (node) => isBinaryExpression(node) && JOINS.has(node.operatorToken.kind);

const isTold = (type, page) =>
  type !== undefined &&
  page
    .partsOf(type)
    .some((part) => part.isObjectType() && page.fieldNames(part).some((name) => name.startsWith("__@TOLD")));

const isTeller = (type, page, deep = 0) =>
  type !== undefined &&
  deep < DEEPEST &&
  page.answersOf(type).some((answer) => isTold(answer, page) || isTeller(answer, page, deep + 1));

const holdsATeller = (type, page) =>
  type !== undefined &&
  page
    .partsOf(type)
    .some((part) => part.isObjectType() && page.fieldsOf(part).some(([, field]) => isTeller(field, page)));

const isNamedOnly = (node) => {
  const { parent } = node;
  return (
    (isIdentifier(node) && parent.name === node && !isShorthandPropertyAssignment(parent)) ||
    parent.propertyName === node ||
    (isMember(parent) && parent.expression !== node)
  );
};

const isPassedOn = (node) => {
  const { parent } = node;
  return (
    parent.kind === SyntaxKind.ParenthesizedExpression ||
    (isConditionalExpression(parent) && parent.condition !== node) ||
    (isBinaryExpression(parent) && JOINS.has(parent.operatorToken.kind))
  );
};

const outermost = (node) => (isPassedOn(node) ? outermost(node.parent) : node);

const calledName = (call) => {
  const callee = bare(call.expression);
  return isIdentifier(callee) ? callee.text : memberOf(callee);
};

const isATouch = (call, page) =>
  isCallExpression(call) &&
  TOUCHES[calledName(call)] === page.path &&
  Object.hasOwn(REPORTS_A_TOUCH, page.sourceOf(bare(call.expression)) ?? "");

const isOurTag = (attribute) => /^[A-Z]/.test(attribute.parent.parent.tagName.text ?? "");

function goesOnAnElement(attribute, page) {
  const tag = page.text(attribute.parent.parent.tagName);
  return TAPPED_ON[tag] === attribute.name.text;
}

function isAskedAfter({ parent }) {
  const isTheTest = (isConditionalExpression(parent) && parent.condition !== undefined) || isIfStatement(parent);
  return isTheTest || (isBinaryExpression(parent) && isEqualTo(parent));
}

const mayBeHeard = (value, attribute, page) =>
  isOurTag(attribute) ? isTeller(page.meantBy(value), page) : goesOnAnElement(attribute, page);

const isGivenOn = (value) =>
  (isArrowFunction(value.parent) && value.parent.body === value) || isReturnStatement(value.parent);

function mayStandHere(value, page) {
  const { parent } = value;
  if (isCallExpression(parent)) {
    return parent.expression === value || isATouch(parent, page);
  }
  if (isJsxExpression(parent) && isJsxAttribute(parent.parent)) {
    return mayBeHeard(value, parent.parent, page);
  }
  if (isVariableDeclaration(parent)) {
    return parent.type === undefined || isTeller(page.typeOf(parent.name), page);
  }
  const isAField = isPropertyAssignment(parent) || isShorthandPropertyAssignment(parent);
  return isAField ? isTeller(page.meantBy(value), page) : isGivenOn(value) || isAskedAfter(value);
}

const isAValue = (node) =>
  isIdentifier(node) || isMember(node) || isArrowFunction(node) || isFunctionExpression(node) || isCallExpression(node);

const isHandedToAnother = (node, page) =>
  isCallExpression(node.parent) &&
  node.parent.arguments.includes(node) &&
  !isATouch(node.parent, page) &&
  holdsATeller(page.typeOf(node), page);

function strays(node, page) {
  if (!isExpression(node) || isInAType(node) || isNamedOnly(node)) {
    return false;
  }
  return isAValue(node) && isTeller(page.typeOf(node), page)
    ? !mayStandHere(outermost(node), page)
    : isHandedToAnother(node, page);
}

const isDropped = (node, page) =>
  isCallExpression(node) && isTold(page.typeOf(node), page) && !isGivenOn(outermost(node));

const functionAround = (node) => around(node, isFunction);

const isUnderAChoice = (call, teller) =>
  around(call, (each) => each === teller || BRANCHES.has(each.kind) || isJoined(each)) !== teller;

const leavesEarly = (call, teller) =>
  [...ofItsOwn(teller)].some(
    (node) =>
      isIfStatement(node) &&
      node.pos < call.pos &&
      [node.thenStatement, ...within(node.thenStatement)].some((each) => isReturnStatement(each)),
  );

const isAChoice = (call, page) => {
  if (!(isCallExpression(call) && isTold(page.typeOf(call), page))) {
    return false;
  }
  const teller = functionAround(call);
  return teller !== undefined && (isUnderAChoice(call, teller) || leavesEarly(call, teller));
};

const isHappening = (type, page) =>
  type !== undefined &&
  page
    .partsOf(type)
    .filter((part) => part.isObjectType())
    .some((part) => page.fieldIsIn(part, "kind", "core/happening.ts"));

function isSettledBefore(name, page) {
  const declared = page.declarationOf(name);
  if (declared === undefined || isParameterDeclaration(declared)) {
    return true;
  }
  if (isBindingElement(declared)) {
    const root = around(declared, (each) => isVariableDeclaration(each) || isParameterDeclaration(each));
    return isParameterDeclaration(root) || !isObjectLiteralExpression(bare(root.initializer ?? root));
  }
  if (!isVariableDeclaration(declared) || declared.initializer === undefined) {
    return true;
  }
  return isAtTheTop(declared) || isPlain(declared.initializer, page);
}

const isNothing = (node) => bare(node).kind === SyntaxKind.NullKeyword;

const isThereOrNot = (value) =>
  isConditionalExpression(value)
    ? isNothing(value.whenTrue) || isNothing(value.whenFalse)
    : isBinaryExpression(value) &&
      value.operatorToken.kind === SyntaxKind.QuestionQuestionToken &&
      isNothing(value.right);

const partsPicked = (value) =>
  isConditionalExpression(value) ? [value.whenTrue, value.whenFalse] : [value.left, value.right];

function isPlain(node, page) {
  const value = bare(node);
  if (isThereOrNot(value)) {
    return partsPicked(value).every((each) => isPlain(each, page));
  }
  if (isWords(value)) {
    return true;
  }
  if (isMember(value)) {
    return memberOf(value) !== null && isPlain(value.expression, page);
  }
  if (isIdentifier(value)) {
    return isSettledBefore(value, page);
  }
  return isCallExpression(value)
    ? Object.hasOwn(HANDED_IN, calledName(value)) || page.sourceOf(rootOfCall(value))?.startsWith("core/") === true
    : [SyntaxKind.TrueKeyword, SyntaxKind.FalseKeyword, SyntaxKind.NullKeyword].includes(value.kind);
}

const rootOfCall = (call) => bare(call.expression);

const isWhole = (literal, page) =>
  literal.properties.every((each) => {
    if (isPropertyAssignment(each)) {
      const isKind = page.text(each.name) === "kind";
      return isKind ? isWords(bare(each.initializer)) : isPlain(each.initializer, page);
    }
    return isShorthandPropertyAssignment(each) && each.name.text !== "kind" && isPlain(each.name, page);
  });

const isReportedWord = (type, page) =>
  type !== undefined && page.isDeclaredIn(type, "core/happening.ts") && wordsIn(type, page).length > 1;

const isPicked = (node) => isConditionalExpression(node) || isJoined(node);

function isPickedToTell(node, page) {
  const parts = partsPicked(node);
  return (
    isReportedWord(page.meantBy(node), page) ||
    parts.every((each) => isHappening(page.typeOf(each), page) || isTeller(page.typeOf(each), page))
  );
}

const isGivenChosen = (call, page) =>
  isHappening(page.typeOf(call), page)
    ? page.sourceOf(rootOfCall(call))?.startsWith("core/") !== true
    : isTold(page.typeOf(call), page) && call.arguments.some((each) => !isSaidWhole(each, page));

function isWorkedOut(node, page) {
  if (!isExpression(node) || isInAType(node)) {
    return false;
  }
  if (isObjectLiteralExpression(node)) {
    return isHappening(page.meantBy(node), page) && !isWhole(node, page);
  }
  return isPicked(node) ? isPickedToTell(node, page) : isCallExpression(node) && isGivenChosen(node, page);
}

const isSaidWhole = (node, page) => isObjectLiteralExpression(bare(node)) || isPlain(node, page);

function isHeardOtherwise(node, page) {
  if (isJsxSpreadAttribute(node)) {
    return !/^[A-Z]/.test(node.parent.parent.tagName.text ?? "") && holdsATeller(page.typeOf(node.expression), page);
  }
  if (!isJsxAttribute(node) || isOurTag(node)) {
    return false;
  }
  const { text } = node.name;
  const told = node.initializer;
  const isAnotherButton = text === "type" && page.text(node.parent.parent.tagName) === "button";
  return (
    (/^on[A-Z]/.test(text) && !goesOnAnElement(node, page)) ||
    (isAnotherButton && !(told !== undefined && isWords(told) && told.text === "button"))
  );
}

const onlyMoves = (page) =>
  (page.isAHook || page.isIn("look/") || !page.file.fileName.endsWith(".tsx")) &&
  !Object.hasOwn(REPORTS_A_TOUCH, page.path);

export const reports = [
  {
    id: "views.while-drawing",
    says: "This reports something when nobody has tapped, as the page is drawn, moves or waits, so drawing could change what is drawn. A function that reports goes only on a button's onClick or a form's onSubmit, or to a component that says it gives Told, and gives back what it told. What the page itself learns, world/ tells core/",
    finds: (node, page) =>
      isLooked(page) &&
      !Object.hasOwn(REPORTS_A_TOUCH, page.path) &&
      !onlyMoves(page) &&
      (isDropped(node, page) || strays(node, page)),
  },
  {
    id: "views.moves-only",
    says: "This moves what is drawn, and never reports. Report the tap from the view itself. What comes with time is an effect of core/, as later is",
    finds: (node, page) =>
      isLooked(page) &&
      onlyMoves(page) &&
      isIdentifier(node) &&
      (page.symbolOf(node)?.name === "Told" || isTeller(page.typeOf(node), page) || isTold(page.typeOf(node), page)),
  },
  {
    id: "views.heard",
    says: 'A tap is heard once, by the onClick of a <button type="button"> or the onSubmit of a <form>. Anything else comes with a tap, or without one, and would tell it twice',
    finds: (node, page) => isLooked(page) && isHeardOtherwise(node, page),
  },
  {
    id: "views.chooses",
    says: "This view chooses what a tap means. Report the one tap there was, its kind and each of its fields as core/ gave them, and let core/ settle what follows",
    finds: (node, page) =>
      isLooked(page) &&
      !Object.hasOwn(REPORTS_A_TOUCH, page.path) &&
      (isAChoice(node, page) || isWorkedOut(node, page)),
  },
];
