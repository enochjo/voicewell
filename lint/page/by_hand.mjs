import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBinaryExpression,
  isCallExpression,
  isIdentifier,
  isNewExpression,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { bare, functionCalled, isMember, memberOf, ofItsOwn, returnsOf } from "./reading.mjs";
import { CHECKS, isAnExpect, isATest, isNamedCall } from "./tests.mjs";

const SUMS = new Set([
  ...[SyntaxKind.AsteriskToken, SyntaxKind.MinusToken, SyntaxKind.PlusToken, SyntaxKind.SlashToken],
  SyntaxKind.PercentToken,
]);

const isMadeByTheRuntime = (node, page) => {
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  return (
    callee !== null &&
    page.isGlobal(isMember(callee) ? (callee.name ?? callee) : callee) &&
    !isNamedCall(node, ["expect"])
  );
};

const isReckoned = (node) => isNewExpression(node) || (isBinaryExpression(node) && SUMS.has(node.operatorToken.kind));

const isMadeHere = (node, page) => {
  const fn = functionCalled(node, page);
  const isItsOwn = fn !== null && isATest(page) && page.declaredIn(bare(node.expression)) === page.whole;
  return isItsOwn && returnsOf(fn).some((each) => [each, ...ofItsOwn(each)].some(isReckoned));
};

function isWorkedOutAgain(node, page, seen = new Set()) {
  const value = bare(node);
  if (seen.has(value)) {
    return false;
  }
  seen.add(value);
  const declared = isIdentifier(value) ? page.declarationOf(value) : undefined;
  if (declared !== undefined && isVariableDeclaration(declared) && declared.initializer !== undefined) {
    return page.sourceOf(value) === null && isWorkedOutAgain(declared.initializer, page, seen);
  }
  return [value, ...ofItsOwn(value)].some(
    (each) => isMadeHere(each, page) || isReckoned(each) || isMadeByTheRuntime(each, page),
  );
}

const isUndefined = (node) => isIdentifier(node) && node.text === "undefined";

const asksAnAnswerWorkedOut = (node, page) =>
  isAnExpect(node) &&
  isMember(bare(node.expression)) &&
  CHECKS.has(memberOf(bare(node.expression))) &&
  node.arguments.some((each) => isUndefined(bare(each)) || isWorkedOutAgain(each, page));

export const byHand = [
  {
    id: "claims.by-hand",
    everywhere: true,
    says: "This works its answer out as the page does, or asks only that there is none, so it is wrong wherever the page is. Write the whole answer out by hand",
    finds: (node, page) => page.path === "" && asksAnAnswerWorkedOut(node, page),
  },
];
