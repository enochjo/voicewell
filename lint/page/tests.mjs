import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrayLiteralExpression,
  isCallExpression,
  isForOfStatement,
  isIdentifier,
  isIfStatement,
  isSpreadElement,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { around, bare, functionCalled, isFunction, isMember, isWords, memberOf, ofItsOwn, within } from "./reading.mjs";

const SNAPSHOTS = /^to(?:MatchSnapshot|Match\w*Snapshot|ThrowErrorMatching\w*)$/;
const WAITS = new Set(["after", "every", "frames"]);
const REAL_TIME = new Set(["performance", "requestAnimationFrame"]);
const MAY_NOT_RUN = new Set([
  ...[SyntaxKind.IfStatement, SyntaxKind.ConditionalExpression, SyntaxKind.CatchClause, SyntaxKind.CaseClause],
  ...[SyntaxKind.ForStatement, SyntaxKind.ForInStatement, SyntaxKind.WhileStatement],
]);
const NEVER_LESS = new Set(["toBeGreaterThan", "toBeGreaterThanOrEqual"]);
const COUNTS = new Set(["length", "size"]);
const SAME = new Set(["toBe", "toEqual", "toStrictEqual", "toMatchObject"]);

const isATest = (page) => page.whole.endsWith(".test.ts");

const rootOf = (node) => (isMember(node) || isCallExpression(node) ? rootOf(bare(node.expression)) : node);

const isNamedCall = (node, names) => {
  const root = isCallExpression(node) ? rootOf(node) : null;
  return root !== null && isIdentifier(root) && names.includes(root.text);
};

const isAnExpect = (node) => isNamedCall(node, ["expect"]) && isMember(bare(node.expression)) && !isMember(node.parent);

function isSure(list, page) {
  const value = bare(list);
  if (isArrayLiteralExpression(value)) {
    return value.elements.some((each) => !isSpreadElement(each) || isSure(each.expression, page));
  }
  const declared = isIdentifier(value) ? page.declarationOf(value) : undefined;
  return (
    declared !== undefined &&
    isVariableDeclaration(declared) &&
    declared.initializer !== undefined &&
    isSure(declared.initializer, page)
  );
}

const leavesBefore = (node, from) =>
  [...ofItsOwn(from)].some(
    (each) =>
      isIfStatement(each) &&
      each.pos < node.pos &&
      [each.thenStatement, ...within(each.thenStatement)].some(({ kind }) => kind === SyntaxKind.ReturnStatement),
  );

function mayNotRun(node, { from, page }) {
  const outer = around(
    node,
    (each) => each === from || MAY_NOT_RUN.has(each.kind) || isForOfStatement(each) || isFunction(each),
  );
  if (outer === from || outer === undefined) {
    return outer !== undefined && leavesBefore(node, from);
  }
  if (isForOfStatement(outer)) {
    return !isSure(outer.expression, page) || mayNotRun(outer, { from, page });
  }
  if (isFunction(outer) && isCallExpression(outer.parent) && isMember(outer.parent.expression)) {
    return !isSure(outer.parent.expression.expression, page) || mayNotRun(outer.parent, { from, page });
  }
  return true;
}

const checksIn = (fn, page, seen = new Set()) =>
  [...within(fn)].filter((node) => {
    if (isAnExpect(node)) {
      return true;
    }
    const helper = functionCalled(node, page);
    if (helper === null || seen.has(helper)) {
      return false;
    }
    seen.add(helper);
    return checksIn(helper, page, seen).some((each) => !mayNotRun(each, { from: helper, page }));
  });

function mayCheckNothing(call, page) {
  if (!isNamedCall(call, ["it", "test"])) {
    return false;
  }
  const body = call.arguments.find((each) => isFunction(each));
  const checks = body === undefined ? [] : checksIn(body, page);
  return checks.length > 0 && checks.every((each) => mayNotRun(each, { from: body, page }));
}

const isWrittenOut = (node, page) => {
  const value = bare(node);
  const declared = isIdentifier(value) ? page.declarationOf(value) : undefined;
  if (declared !== undefined && isVariableDeclaration(declared) && declared.initializer !== undefined) {
    return isWrittenOut(declared.initializer, page);
  }
  return (
    isWords(value) ||
    [SyntaxKind.TrueKeyword, SyntaxKind.FalseKeyword, SyntaxKind.NullKeyword, SyntaxKind.NumericLiteral].includes(
      value.kind,
    )
  );
};

const expectedOf = (matcher) => {
  const [call] = [matcher, ...within(matcher)].filter(
    (each) => isCallExpression(each) && isIdentifier(each.expression) && each.expression.text === "expect",
  );
  return call?.arguments[0];
};

function cannotFail(node, page) {
  if (!isAnExpect(node)) {
    return false;
  }
  const checked = expectedOf(node);
  if (checked === undefined) {
    return false;
  }
  const matcher = memberOf(bare(node.expression));
  const [against] = node.arguments;
  const isCounted = isMember(bare(checked)) && COUNTS.has(memberOf(bare(checked)));
  const isNeverLess =
    NEVER_LESS.has(matcher) && isCounted && against !== undefined && /^(?:0|-\d+)$/.test(page.text(against));
  const isItself = SAME.has(matcher) && against !== undefined && page.text(against) === page.text(checked);
  return (
    isWrittenOut(checked, page) ||
    (isNeverLess && !(matcher === "toBeGreaterThan" && page.text(against) === "0")) ||
    isItself
  );
}

function guessesATime(node, page) {
  if (isIdentifier(node) && REAL_TIME.has(node.text) && page.isGlobal(node)) {
    return true;
  }
  if (isVariableDeclaration(node) && node.initializer !== undefined && page.text(node.initializer) === "clock") {
    return true;
  }
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  return (
    callee !== null &&
    isMember(callee) &&
    WAITS.has(memberOf(callee)) &&
    isIdentifier(callee.expression) &&
    callee.expression.text === "clock"
  );
}

export const tests = [
  {
    id: "claims.may-not-run",
    everywhere: true,
    says: "Every check here is in a loop or branch that may never run. Check the whole list against the one expected",
    finds: (node, page) => isATest(page) && isCallExpression(node) && mayCheckNothing(node, page),
  },
  {
    id: "claims.cannot-fail",
    everywhere: true,
    says: "This holds whatever the code does. Check what the page shows, or what it asks for, against the answer written by hand",
    finds: (node, page) => isATest(page) && cannotFail(node, page),
  },
  {
    id: "claims.snapshot",
    everywhere: true,
    says: "This holds the page to whatever it did last, right or wrong. Write by hand the few things a person would notice",
    finds: (node, page) => isATest(page) && isMember(node) && SNAPSHOTS.test(memberOf(node) ?? ""),
  },
  {
    id: "claims.waits-by-the-clock",
    everywhere: true,
    says: "This guesses how long something takes. Hand the page the happening that it waits for",
    finds: (node, page) => page.path === "" && guessesATime(node, page),
  },
];
