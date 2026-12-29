import { NodeFlags, SyntaxKind } from "typescript/unstable/ast";
import {
  isArrayLiteralExpression,
  isBinaryExpression,
  isCallExpression,
  isExportDeclaration,
  isForOfStatement,
  isIdentifier,
  isIfStatement,
  isImportClause,
  isImportDeclaration,
  isImportSpecifier,
  isNamespaceImport,
  isObjectLiteralExpression,
  isPrefixUnaryExpression,
  isPropertyAccessExpression,
  isPropertyAssignment,
  isRegularExpressionLiteral,
  isSpreadAssignment,
  isSpreadElement,
  isTemplateExpression,
  isTypeOfExpression,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { SURE } from "./core.mjs";
import {
  around,
  bare,
  functionCalled,
  isChanged,
  isFunction,
  isInAType,
  isMember,
  isWords,
  memberOf,
  ofItsOwn,
  within,
} from "./reading.mjs";

const WAITS = new Set(["after", "every", "frames"]);
const REAL_TIME = new Set(["Date", "crypto", "performance", "requestAnimationFrame"]);
const MAY_NOT_RUN = new Set([
  ...[SyntaxKind.IfStatement, SyntaxKind.ConditionalExpression, SyntaxKind.CatchClause, SyntaxKind.CaseClause],
  ...[SyntaxKind.ForStatement, SyntaxKind.ForInStatement, SyntaxKind.WhileStatement],
]);
const SAME = new Set(["toBe", "toBeCloseTo", "toContainEqual", "toEqual", "toMatchObject"]);

export const CHECKS = new Set([
  ...["toBe", "toBeCloseTo", "toBeNull", "toContainEqual", "toEqual", "toMatchObject", "toThrow"],
]);
const EXPECTED_BY = new Set(["arrayContaining", "not", "objectContaining", "stringContaining", "stringMatching"]);
const RUNS = new Set(["describe", "it", "test"]);
const TAKEN_FROM = [
  { from: /^vitest$/, takes: /^(?:describe|expect|test)$/ },
  { from: /^\.\/played_page$/, takes: /./ },
  {
    from: /\/core\/[a-z_]+$/,
    takes: /^(?:[a-z]\w*Shown|eachToDo|pageAfter|pageOpened|forgetting|keeping|keptAfter|readKept|NOTHING_KEPT)$/,
  },
];
const PLAYS_THE_PAGE = {
  from: /\/(?:wire\/(?:front_desk_asks|read|session_messages)|world\/clock)$/,
  takes: /^(?:asks|clock|languageChosen|oneOf|read|records)$/,
};
const PUTS_TOGETHER = new Set(["concat", "join", "replace", "replaceAll"]);

export const isATest = (page) => page.whole.endsWith(".test.ts");

const rootOf = (node) => (isMember(node) || isCallExpression(node) ? rootOf(bare(node.expression)) : node);

export const isNamedCall = (node, names) => {
  const root = isCallExpression(node) ? rootOf(node) : null;
  return root !== null && isIdentifier(root) && names.includes(root.text);
};

export const isAnExpect = (node) =>
  isNamedCall(node, ["expect"]) && isMember(bare(node.expression)) && !isMember(node.parent);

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

const isPlayed = (page) => page.whole.endsWith("/played_page.ts");

const isHandedOnOrLate = (node) =>
  (isExportDeclaration(node) && node.moduleSpecifier !== undefined) ||
  (isCallExpression(node) && node.expression.kind === SyntaxKind.ImportKeyword);

function isTakenFromInside(node, page) {
  if (isNamespaceImport(node) || isHandedOnOrLate(node)) {
    return true;
  }
  if (!isImportSpecifier(node) || node.isTypeOnly || around(node, isImportClause).phaseModifier !== undefined) {
    return false;
  }
  const from = around(node, isImportDeclaration).moduleSpecifier.text;
  const name = (node.propertyName ?? node.name).text;
  const allowed = isPlayed(page) ? [...TAKEN_FROM, PLAYS_THE_PAGE] : TAKEN_FROM;
  const known = allowed.filter((each) => each.from.test(from) && each.takes.test(name));
  return known.length === 0;
}

const isAnyName = (node, name) => isIdentifier(node) && node.text === name;

function isCheckedOddly(node) {
  if (!isMember(node)) {
    return false;
  }
  const name = memberOf(node) ?? "";
  const holder = bare(node.expression);
  if (isIdentifier(holder)) {
    return (holder.text === "expect" && !EXPECTED_BY.has(name)) || RUNS.has(holder.text);
  }
  const isOfAnExpect = isAnyName(rootOf(node), "expect");
  if (name === "not" && isCallExpression(holder)) {
    return isOfAnExpect && !(isMember(node.parent) && memberOf(node.parent) === "toBe");
  }
  return /^(?:to[A-Z]|resolves|rejects)/.test(name) && isOfAnExpect && !CHECKS.has(name);
}

const ASKS = new Set([
  ...[SyntaxKind.EqualsEqualsEqualsToken, SyntaxKind.ExclamationEqualsEqualsToken, SyntaxKind.GreaterThanToken],
  ...[SyntaxKind.GreaterThanEqualsToken, SyntaxKind.LessThanToken, SyntaxKind.LessThanEqualsToken],
  ...[SyntaxKind.QuestionQuestionToken, SyntaxKind.BarBarToken, SyntaxKind.AmpersandAmpersandToken],
  ...[SyntaxKind.InKeyword, SyntaxKind.InstanceOfKeyword],
]);

const isOnlyACopy = (node) =>
  isObjectLiteralExpression(node) && node.properties.length === 1 && isSpreadAssignment(node.properties[0]);

function isWorkedOut(checked, page) {
  const value = bare(checked);
  if (isBinaryExpression(value)) {
    return ASKS.has(value.operatorToken.kind);
  }
  return (
    isPrefixUnaryExpression(value) ||
    isOnlyACopy(value) ||
    (isCallExpression(value) && /^Object\./.test(page.text(value.expression)))
  );
}

const asksNoAnswer = (node, page) => {
  const checked = isAnExpect(node) ? expectedOf(node) : undefined;
  return checked !== undefined && (isWorkedOut(checked, page) || saysOnlyWhatIsNot(node, page));
};

function saysOnlyWhatIsNot(node, page) {
  const matcher = bare(node.expression);
  const isNot = isMember(bare(matcher.expression)) && memberOf(bare(matcher.expression)) === "not";
  const isAnyThrow =
    memberOf(matcher) === "toThrow" &&
    node.arguments.every((each) => !(isWords(each) || isRegularExpressionLiteral(each)));
  return isAnyThrow || (isNot && node.arguments.every((each) => isWrittenOut(each, page)));
}

const ownerOf = (node) => around(node, isFunction);

const isLeftChanged = (node, page) => {
  const declared = isMember(node) && isChanged(node) ? page.declarationOf(rootOf(node)) : undefined;
  return declared !== undefined && ownerOf(declared) !== ownerOf(node);
};

const isKeptBetweenTests = (node) =>
  isVariableDeclaration(node) &&
  (node.parent.flags & NodeFlags.Const) === 0 &&
  (ownerOf(node) === undefined || isNamedCall(ownerOf(node).parent, ["describe"]));

const isRunWithAnOption = (node) =>
  isCallExpression(node) &&
  isIdentifier(node.expression) &&
  RUNS.has(node.expression.text) &&
  node.arguments.some((each) => isObjectLiteralExpression(bare(each)));

const isAWord = (node, page) => isWrittenOut(node, page) && isAnyText(node, page);

function isPutTogether(node, page) {
  if (isTemplateExpression(node)) {
    return node.templateSpans.some(({ expression }) => isAWord(expression, page));
  }
  if (isBinaryExpression(node)) {
    return (
      node.operatorToken.kind === SyntaxKind.PlusToken && [node.left, node.right].some((each) => isWords(bare(each)))
    );
  }
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  return (
    callee !== null && isMember(callee) && PUTS_TOGETHER.has(memberOf(callee)) && around(node, isAnExpect) !== undefined
  );
}

function writtenAs(node, page, seen = new Set()) {
  const value = bare(node);
  const declared = isIdentifier(value) ? page.declarationOf(value) : undefined;
  if (
    declared === undefined ||
    seen.has(value.text) ||
    !isVariableDeclaration(declared) ||
    declared.initializer === undefined
  ) {
    return page.text(value);
  }
  return writtenAs(declared.initializer, page, new Set([...seen, value.text]));
}

const isEmptied = (node) =>
  (isArrayLiteralExpression(node) && node.elements.some((each) => isEmptied(bare(each)))) ||
  (isObjectLiteralExpression(node) && node.properties.length === 0) ||
  (isObjectLiteralExpression(node) &&
    node.properties.some((each) => isPropertyAssignment(each) && isEmptied(bare(each.initializer))));

const allowsNothing = (node) =>
  isWords(node) ? node.text === "" : isRegularExpressionLiteral(node) && patternOf(node).test("");

const patternOf = ({ text }) => new RegExp(text.slice(1, text.lastIndexOf("/")), "u");

function asksOnlyItsType(checked, page) {
  const value = bare(checked);
  if (isTypeOfExpression(value)) {
    return true;
  }
  return isBinaryExpression(value)
    ? value.operatorToken.kind === SyntaxKind.InstanceOfKeyword
    : isCallExpression(value) && page.text(value.expression) === "Array.isArray";
}

const isAnyText = (node, page) =>
  page.partsOf(page.typeOf(bare(node))).some((part) => (part.flags & TypeFlags.StringLike) !== 0);

function asksTooLittle({ checked, against, matcher, page }) {
  const isLoose = matcher === "toMatchObject" && against !== undefined && isEmptied(bare(against));
  return isLoose || asksOnlyItsType(checked, page);
}

const isAnEmptyList = (node) => isArrayLiteralExpression(node) && node.elements.length === 0;

const holdsAnyText = (node) =>
  isCallExpression(node) &&
  /^(?:string|object|array)(?:Containing|Matching)$/.test(memberOf(bare(node.expression)) ?? "") &&
  node.arguments.some((each) => allowsNothing(bare(each)) || isEmptied(bare(each)) || isAnEmptyList(bare(each)));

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
  const isItself = SAME.has(matcher) && against !== undefined && writtenAs(against, page) === writtenAs(checked, page);
  return isWrittenOut(checked, page) || asksTooLittle({ checked, against, matcher, page }) || isItself;
}

const isByChance = ({ parent, text }) =>
  text === "Math" && isPropertyAccessExpression(parent) && !SURE.has(parent.name.text);

function guessesATime(node, page) {
  if (isIdentifier(node) && (REAL_TIME.has(node.text) || isByChance(node)) && page.isGlobal(node) && !isInAType(node)) {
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
    finds: (node, page) => isATest(page) && (cannotFail(node, page) || holdsAnyText(node)),
  },
  {
    id: "claims.odd",
    everywhere: true,
    says: "This checks less than it seems to, or lets a test be passed over. Run it with test alone, wait for nothing, and check with toEqual, toMatchObject, toContainEqual, toBe, toBeCloseTo or toBeNull what a person would notice, written out by hand. Say what it is, not what it isn't, and which failure is thrown. Only two answers of the page that must differ are told apart by not.toBe",
    finds: (node, page) =>
      page.path === "" && (isCheckedOddly(node) || isRunWithAnOption(node) || asksNoAnswer(node, page)),
  },
  {
    id: "claims.inside",
    everywhere: true,
    says: "This takes in something of the page's own, so the test holds the page to how it is made. Step it with pageAfter, look at what a function whose name says Shown gives, and write the words you expect by hand",
    finds: (node, page) => page.path === "" && isTakenFromInside(node, page),
  },
  {
    id: "claims.put-together",
    everywhere: true,
    says: "This puts its words together, so nobody can search for them, and lint can't read them. Write them out whole",
    finds: (node, page) => isATest(page) && isPutTogether(node, page),
  },
  {
    id: "claims.leans",
    everywhere: true,
    says: "One test leaves this for the next, so it fails when run alone or in another order. Work out what a test begins with inside it, or as a const that nothing changes",
    finds: (node, page) => isATest(page) && (isKeptBetweenTests(node) || isLeftChanged(node, page)),
  },
  {
    id: "claims.waits-by-the-clock",
    everywhere: true,
    says: "This guesses how long something takes, or goes by today's time or by chance, so the test may pass now and fail tomorrow. Hand the page the happening it waits for, and write the moment or the choice out by hand",
    finds: (node, page) => page.path === "" && guessesATime(node, page),
  },
];
