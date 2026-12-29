import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrowFunction,
  isBinaryExpression,
  isBindingElement,
  isBlock,
  isCallExpression,
  isConditionalExpression,
  isExpression,
  isFunctionDeclaration,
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
import { excepted } from "./excepted.mjs";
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
  wordsIn,
} from "./reading.mjs";

const TAPPED_ON = { button: "onClick", form: "onSubmit" };
const REPORTS_A_TOUCH = excepted("REPORTS_A_TOUCH of lint/page/reports.mjs", {
  "session/hooks/tapped.ts": "the words of a bubble are tapped, but not by a finger that is choosing text",
  "session/hooks/pull.ts": "a finger that pulls the Menu is followed until it lifts, past every element",
  "session/pull.ts": "it is what follows that finger",
});
const TOLD_ONLY_IF = excepted("TOLD_ONLY_IF of lint/page/reports.mjs", {
  "session/hooks/tapped.ts !isForAButton && getSelection()?.isCollapsed !== false":
    "a button in a bubble tells its own tap, and a finger that is choosing text taps nothing",
  'session/hooks/tapped.ts target instanceof Element && target.closest("button") !== null':
    "a button in a bubble tells its own tap",
  "session/hooks/tapped.ts taps?.tapped": "a bubble that shows nothing more when tapped has nobody to tell",
  "session/pull.ts": {
    names: ["pressing === null || !isSameFinger(event, pressing.from)", "pulledTo !== null"],
    why: "a second finger, or one that only taps, has pulled nothing",
  },
  'session/pull.ts event.type === "pointerup" && Math.abs(across) / (event.timeStamp - from.timeStamp) > FAST':
    "a quick pull goes on the way it went, however short",
  "session/pull.ts fast": "a slow pull is settled by how far it got, and a quick one by its way",
});
const TOUCHES = { useTapped: "session/conversation.tsx", usePull: "session/menu.tsx" };
const HANDED_IN = excepted("HANDED_IN of lint/page/reports.mjs", {
  now: "the page is told the time, as core/ has no clock",
  newKey: "chance is handed in, as core/ has none",
  typedIn: "what somebody typed stands in the field until it is told",
});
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
  REPORTS_A_TOUCH.names(page.sourceOf(bare(call.expression)) ?? "");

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

const isStopped = (statement, page) => /^\w+\.preventDefault\(\);$/.test(page.text(statement));

function onlyTells(teller, page) {
  if (!isBlock(teller.body)) {
    return isCallExpression(bare(teller.body));
  }
  const statements = [...teller.body.statements];
  const last = statements.pop();
  return (
    statements.every((each) => isStopped(each, page)) &&
    isReturnStatement(last) &&
    last.expression !== undefined &&
    isCallExpression(bare(last.expression))
  );
}

const doesMoreThanTell = (node, page) =>
  isFunction(node) &&
  isTeller(page.typeOf(isFunctionDeclaration(node) ? node.name : node), page) &&
  !onlyTells(node, page);

function askedBy(node) {
  if (isIfStatement(node)) {
    return node.expression;
  }
  if (isConditionalExpression(node)) {
    return node.condition;
  }
  const isWithinAnother = isJoined(node.parent) || (isIfStatement(node.parent) && node.parent.expression === node);
  const isAsked = (isJoined(node) && !isWithinAnother) || (isMember(node) && node.questionDotToken !== undefined);
  return isAsked && around(node, (each) => isIfStatement(each) && isInTheTest(node, each)) === undefined ? node : null;
}

const isInTheTest = (node, { expression }) => node.pos >= expression.pos && node.end <= expression.end;

const isATouchHeard = (fn, page) =>
  fn !== undefined && [...ofItsOwn(fn)].some((each) => isCallExpression(each) && isTold(page.typeOf(each), page));

function losesATouch(node, page) {
  const asked = REPORTS_A_TOUCH.names(page.path) ? askedBy(node) : null;
  return (
    asked !== null &&
    isATouchHeard(around(node, isFunction), page) &&
    !TOLD_ONLY_IF.lets(`${page.path} ${page.text(asked)}`)
  );
}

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
    ? HANDED_IN.lets(calledName(value)) || page.sourceOf(rootOfCall(value))?.startsWith("core/") === true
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

const onlyMoves = (page) => page.isAHook || page.isIn("look/") || !page.file.fileName.endsWith(".tsx");

export const reports = [
  {
    id: "views.while-drawing",
    says: "This reports something when nobody has tapped, as the page is drawn, moves or waits, so drawing could change what is drawn. A function that reports goes only on a button's onClick or a form's onSubmit, or to a component that says it gives Told, and gives back what it told. What the page itself learns, world/ tells core/",
    finds: (node, page) =>
      isLooked(page) &&
      !REPORTS_A_TOUCH.names(page.path) &&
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
      (page.symbolOf(node)?.name === "Told" || isTeller(page.typeOf(node), page) || isTold(page.typeOf(node), page)) &&
      !REPORTS_A_TOUCH.lets(page.path),
  },
  {
    id: "views.heard",
    says: 'A tap is heard once, by the onClick of a <button type="button"> or the onSubmit of a <form>. Anything else comes with a tap, or without one, and would tell it twice',
    finds: (node, page) => isLooked(page) && isHeardOtherwise(node, page),
  },
  {
    id: "views.loses-taps",
    says: "A tap that is heard here goes untold unless this is so, and whoever tapped sees nothing happen. Tell core/ every tap, and let core/ settle what follows. If a finger truly meant no tap, name this in TOLD_ONLY_IF of lint/page/reports.mjs, with why",
    finds: (node, page) => losesATouch(node, page),
  },
  {
    id: "views.chooses",
    says: "A tap is told to core/ and nothing else is done here, or chosen, as only core/ settles what follows. Write () => happened({ ... }) alone, with its kind and each of its fields as core/ gave them",
    finds: (node, page) =>
      isLooked(page) && (doesMoreThanTell(node, page) || isWorkedOut(node, page)) && !REPORTS_A_TOUCH.names(page.path),
  },
];
