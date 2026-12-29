import { NodeFlags, SyntaxKind } from "typescript/unstable/ast";
import {
  isArrayBindingPattern,
  isBinaryExpression,
  isCallExpression,
  isConditionalExpression,
  isElementAccessExpression,
  isForOfStatement,
  isIdentifier,
  isIfStatement,
  isJsxAttribute,
  isObjectBindingPattern,
  isPrefixUnaryExpression,
  isPropertyAccessExpression,
  isVariableDeclaration,
  isVariableDeclarationList,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { excepted } from "./excepted.mjs";
import { around, bare, isEqualTo, isFunction, isInAType, isMember, memberOf, namesOf, wordsIn } from "./reading.mjs";

const WEIGHS = new Set([
  ...[SyntaxKind.LessThanToken, SyntaxKind.LessThanEqualsToken, SyntaxKind.GreaterThanToken],
  ...[SyntaxKind.GreaterThanEqualsToken, SyntaxKind.PlusToken, SyntaxKind.MinusToken, SyntaxKind.AsteriskToken],
  ...[SyntaxKind.SlashToken, SyntaxKind.PercentToken, SyntaxKind.AsteriskAsteriskToken],
]);
const RUNS_AT_ONCE = new Set(["filter", "flatMap", "forEach", "map"]);
const GOES_THROUGH = new Set(["entries", "flatMap", "map", "values"]);
const GIVES_MORE = excepted("GIVES_MORE of lint/page/drawing.mjs", {
  useEachKeptUntilGone: "a problem put right is drawn until it has faded",
  useKeptUntilGone: "what is leaving is drawn until its motion ends",
  useLastShown: "what is leaving keeps what it last said",
  useNewSessionMotions: "a session's parts share what moves them, which measures them",
  useSessionMotions: "a session's parts share what moves them, which measures them",
  useShownAhead: "the loading bar is drawn where its next step takes it",
});

const DEEPEST = 6;

const isAView = (page) =>
  page.whole.endsWith(".tsx") && !page.isAHook && !page.isIn("core/", "look/", "world/") && page.path !== "";

const isDrawer = (fn) => {
  const name = fn.name?.text ?? (isVariableDeclaration(fn.parent) ? fn.parent.name.text : "");
  return /^(?:[A-Z]|use[A-Z])/.test(name ?? "") && around(fn, isFunction) === undefined;
};

const isRunAtOnce = ({ parent }) =>
  isCallExpression(parent) && isMember(parent.expression) && RUNS_AT_ONCE.has(memberOf(parent.expression));

function drawsNow(fn, page, seen = new Set()) {
  if (fn === undefined || seen.has(fn)) {
    return false;
  }
  seen.add(fn);
  if (isDrawer(fn)) {
    return true;
  }
  if (isRunAtOnce(fn)) {
    return drawsNow(around(fn, isFunction), page, seen);
  }
  const named = isVariableDeclaration(fn.parent) ? fn.parent.name : fn.name;
  return (
    named !== undefined &&
    isIdentifier(named) &&
    namesOf(named, page).some(
      (each) =>
        isCallExpression(each.parent) &&
        each.parent.expression === each &&
        drawsNow(around(each, isFunction), page, seen),
    )
  );
}

const isWhileDrawing = (node, page) => drawsNow(around(node, isFunction), page);

const isAnElement = (type, page) => type !== undefined && page.partsOf(type).some((part) => page.has(part, "nodeType"));

const isARef = (type, page) => page.partsOf(type).some((part) => part.getSymbol()?.name === "RefObject");

function looksAtThePage(node, page) {
  if (!isMember(node) || isInAType(node)) {
    return false;
  }
  const type = page.typeOf(node.expression);
  const isLook =
    (memberOf(node) === "current" && isARef(type, page)) ||
    (isAnElement(type, page) && !isAnElement(page.typeOf(node), page));
  return isLook && isWhileDrawing(node, page);
}

const heldIn = (type, page) =>
  page.partsOf(type).flatMap((part) => {
    const isAList = ["Array", "ReadonlyArray", "Map", "ReadonlyMap", "Set", "ReadonlySet"].includes(
      part.getSymbol()?.name,
    );
    return isAList || page.isAList(part) ? [...page.argumentsOf(part)] : [];
  });

const isCores = (type, page) =>
  page.partsOf(type).some((part) => page.isDeclaredIn(part, "core/") || page.isDeclaredIn(part, "wire/"));

const isAListOfCores = (node, page) => {
  const type = page.typeOf(node);
  return type !== undefined && heldIn(type, page).some((each) => isCores(each, page));
};

const isMadeOfCores = (node, page) => {
  const value = bare(node);
  if (isAListOfCores(value, page)) {
    return true;
  }
  return isCallExpression(value) && isMember(bare(value.expression))
    ? isMadeOfCores(bare(value.expression).expression, page)
    : isMember(value) && isMadeOfCores(value.expression, page);
};

const isNought = (node) => node.kind === SyntaxKind.NumericLiteral && node.text === "0";

const isAskedIfEmpty = ({ parent }) =>
  isBinaryExpression(parent) && isEqualTo(parent) && [parent.left, parent.right].some((each) => isNought(bare(each)));

const isTakenByPlace = (node, page) =>
  isArrayBindingPattern(node) &&
  page.partsOf(page.typeOf(node)).some((part) => /Array$/.test(part.getSymbol()?.name ?? "")) &&
  heldIn(page.typeOf(node), page).some((each) => isCores(each, page));

const isGoneThrough = (node, page) =>
  page.path !== "page.tsx" &&
  ((isForOfStatement(node) && isMadeOfCores(node.expression, page)) ||
    (isVariableDeclarationList(node) && (node.flags & NodeFlags.Const) === 0 && isWhileDrawing(node, page)));

function searches(node, page) {
  if (isTakenByPlace(node, page) || isGoneThrough(node, page)) {
    return true;
  }
  if (isObjectBindingPattern(node)) {
    return node.elements.some((each) => /^(?:length|size)$/.test(page.text(each.propertyName ?? each.name)))
      ? heldIn(page.typeOf(node), page).some((each) => isCores(each, page))
      : false;
  }
  if (isElementAccessExpression(node)) {
    return isAListOfCores(node.expression, page);
  }
  if (!(isPropertyAccessExpression(node) && isMadeOfCores(node.expression, page))) {
    return false;
  }
  const { text } = node.name;
  return /^(?:length|size)$/.test(text) ? !isAskedIfEmpty(node) : !GOES_THROUGH.has(text);
}

const isOneOfAFew = (node, page) => {
  const type = page.typeOf(node);
  return type !== undefined && wordsIn(type, page).length > 1 && !page.isGeneric(type);
};

const isAnId = (node, page) => page.partsOf(page.typeOf(node)).some((part) => page.isNamed(part));

const weighs = (node, page) =>
  isBinaryExpression(node) &&
  (WEIGHS.has(node.operatorToken.kind) ||
    (isEqualTo(node) && [isOneOfAFew, isAnId].some((is) => is(node.left, page) && is(node.right, page)))) &&
  isWhileDrawing(node, page);

const isNothing = ({ flags }) => (flags & (TypeFlags.Void | TypeFlags.Undefined | TypeFlags.Null)) !== 0;

function onlyMoves(type, page, deep = 0) {
  return (
    deep < DEEPEST &&
    page.partsOf(type).every((part) => {
      if (isNothing(part) || page.isDeclaredIn(part, "look/hooks/looks.ts")) {
        return true;
      }
      const answers = page.answersOf(part);
      if (answers.length > 0) {
        return answers.every((answer) => onlyMoves(answer, page, deep + 1));
      }
      const fields = part.isObjectType() && page.isOurs(part) ? page.fieldsOf(part) : [];
      return fields.length > 0 && fields.every(([, each]) => onlyMoves(each, page, deep + 1));
    })
  );
}

function givesAFact(node, page) {
  if (!isCallExpression(node)) {
    return false;
  }
  const callee = bare(node.expression);
  const isAHook = isIdentifier(callee) && /\/hooks\/(?!looks\.ts$)/.test(page.sourceOf(callee) ?? "");
  return isAHook && !onlyMoves(page.typeOf(node), page) && !GIVES_MORE.lets(callee.text);
}

const isWornElsewhere = (node, page) =>
  isIdentifier(node) &&
  isCallExpression(node.parent) &&
  node.parent.expression === node &&
  page.sourceOf(node) === "look/hooks/looks.ts" &&
  (node.text === "arrived" || (node.text === "isSo" && around(node, isJsxAttribute)?.name.text !== "className"));

const isForMotion = (node, page) =>
  page.partsOf(page.typeOf(node)).some((part) => page.isDeclaredIn(part, "look/hooks/looks.ts"));

function askedOf(node) {
  if (isConditionalExpression(node)) {
    return [node.condition];
  }
  if (isIfStatement(node)) {
    return [node.expression];
  }
  if (isPrefixUnaryExpression(node)) {
    return [node.operand];
  }
  const { kind } = node.operatorToken ?? {};
  const isATest = kind === SyntaxKind.AmpersandAmpersandToken || kind === SyntaxKind.BarBarToken;
  return isBinaryExpression(node) && (isATest || isEqualTo(node)) ? [node.left, node.right] : [];
}

const settlesByAMotion = (node, page) =>
  askedOf(node).some((each) => isForMotion(bare(each), page)) && isWhileDrawing(node, page);

export const drawing = [
  {
    id: "views.looks",
    says: "This looks at the page to settle what to draw on it. Draw what core/ says is shown, and hand a hook in hooks/ a function that measures, which it runs once the page is drawn",
    finds: (node, page) => isAView(page) && looksAtThePage(node, page),
  },
  {
    id: "views.works-out",
    says: "This view works out an answer of its own from what core/ shows it, by searching, counting, or comparing words or ids. Add the answer to what a function of core/ gives, whose name says Shown",
    finds: (node, page) => isAView(page) && (searches(node, page) || weighs(node, page)),
  },
  {
    id: "views.moved",
    says: "A hook of hooks/ gives a view nothing it could say or settle anything by, only what a motion takes: Whether, OnceThere, Timed or a function. If a person should see it, core/ keeps it",
    finds: (node, page) =>
      isAView(page) && (givesAFact(node, page) || isWornElsewhere(node, page) || settlesByAMotion(node, page)),
  },
];
