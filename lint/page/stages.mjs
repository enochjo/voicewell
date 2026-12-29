import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrayLiteralExpression,
  isBinaryExpression,
  isCallExpression,
  isElementAccessExpression,
  isIdentifier,
  isNewExpression,
  isPrefixUnaryExpression,
  isSpreadElement,
  isTemplateExpression,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { fieldsWritten, givenTo, mayBe, noteHanded } from "./flows.mjs";
import { bare, functionCalled, isAtTheTop, isMember, isWords, nameCalled } from "./reading.mjs";
import { rootOf } from "./state.mjs";

const SUMS = new Set([
  ...[SyntaxKind.PlusToken, SyntaxKind.MinusToken, SyntaxKind.AsteriskToken, SyntaxKind.SlashToken],
  ...[SyntaxKind.PercentToken, SyntaxKind.AsteriskAsteriskToken, SyntaxKind.AmpersandToken, SyntaxKind.BarToken],
  SyntaxKind.CaretToken,
]);

const isANumber = (node) => node.kind === SyntaxKind.NumericLiteral;

const isWrittenNumber = (node) => isANumber(node) || (isPrefixUnaryExpression(node) && isANumber(bare(node.operand)));

const isWrittenText = (node) => isWords(node) || isTemplateExpression(node);

function isKeptAtTheTop(node, page) {
  const root = rootOf(node);
  const declared = isIdentifier(root) && !page.isGlobal(root) ? page.declarationOf(root) : undefined;
  return declared !== undefined && isVariableDeclaration(declared) && isAtTheTop(declared);
}

const isSummed = (node, page) =>
  isBinaryExpression(node) &&
  SUMS.has(node.operatorToken.kind) &&
  [node.left, node.right].some((each) => mayBe(each, page).some((one) => isWrittenNumber(one) || isWrittenText(one)));

const saysItself = (type, page) =>
  page.partsOf(type).some((part) => part.isStringLiteralType() || part.isNumberLiteralType());

const answersOrIs = (node, page) => [page.typeOf(node), ...page.answersOf(page.typeOf(node))];

const isLookedUp = (node, page) =>
  isMember(node) && isKeptAtTheTop(node, page) && answersOrIs(node, page).some((type) => saysItself(type, page));

const isAWord = (node, page) =>
  page.partsOf(page.typeOf(node)).some(({ flags }) => (flags & TypeFlags.StringLike) !== 0);

const heldIn = (node) => {
  if (isArrayLiteralExpression(node)) {
    return node.elements.map((each) => (isSpreadElement(each) ? each.expression : each));
  }
  return isNewExpression(node) ? [...(node.arguments ?? [])] : [];
};

function madeFrom(node, page) {
  if (!isCallExpression(node) || functionCalled(node, page) !== null) {
    return [];
  }
  const callee = bare(node.expression);
  return [...(isMember(callee) ? [callee.expression] : []), ...node.arguments];
}

const isLookedUpBy = (node, page) =>
  isCallExpression(node) && isMember(bare(node.expression)) && isLookedUp(bare(node.expression), page);

function isFixed(node, page, seen) {
  return mayBe(node, page).some((value) => {
    if (seen.has(value)) {
      return false;
    }
    seen.add(value);
    return (
      isWrittenText(value) ||
      isWrittenNumber(value) ||
      isLookedUp(value, page) ||
      isLookedUpBy(value, page) ||
      (isElementAccessExpression(value) && isFixed(value.expression, page, seen)) ||
      [...heldIn(value), ...(isAWord(value, page) ? madeFrom(value, page) : [])].some((each) =>
        isFixed(each, page, seen),
      )
    );
  });
}

function writesAFixedOne(node, page, seen) {
  for (const field of fieldsWritten(node, page)) {
    const value = givenTo(field);
    const isIt = isFixed(value, page, seen) || mayBe(value, page).some((each) => isSummed(each, page));
    if (isIt || writesAFixedOne(value, page, seen)) {
      return true;
    }
  }
  return false;
}

const isAChange = (node, page) =>
  isCallExpression(node) &&
  nameCalled(node) === "changes" &&
  page.sourceOf(bare(node.expression)) === "core/machine.ts" &&
  node.arguments.length > 1;

export const stages = [
  {
    id: "machines.no-table",
    says: "This change moves a field on to a word, a number or a text written here, so the field is a state with no table to say which moves there are. Make it a machine of its own in core/, as core/copying.ts is, whose moves carry their effects. A fact comes in with what happened",
    notes: (node, page) => {
      if (node.kind === SyntaxKind.CallExpression) {
        noteHanded(node, page);
      }
    },
    finds: (node, page) =>
      page.isIn("core/") && isAChange(node, page) && writesAFixedOne(node.arguments[1], page, new Set()),
  },
];
