import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBinaryExpression,
  isCallExpression,
  isConditionalExpression,
  isExpression,
  isIdentifier,
  isJsxAttribute,
  isJsxExpression,
  isNewExpression,
  isTemplateSpan,
} from "typescript/unstable/ast/is";
import { excepted } from "./excepted.mjs";
import { isEqualTo, isInAType, isMember, memberOf, namedAround } from "./reading.mjs";

const CUT_FOR = excepted("CUT_FOR of lint/page/to_show.mjs", {
  "core/conversation.ts firstLetter": "a Voice's circle has room for the first letter of its name alone",
});
const ON_ITS_OWN = excepted("ON_ITS_OWN of lint/page/to_show.mjs", {
  "core/conversation.ts typedAs": "what a field holds is any text, which somebody is about to change",
  "core/conversation.ts voiceShown": "a Voice is called by its name, or by its number until it has one",
});
const HANDS_ON = new Set([
  ...[SyntaxKind.ArrayLiteralExpression, SyntaxKind.ArrowFunction, SyntaxKind.ParenthesizedExpression],
  ...[SyntaxKind.PropertyAssignment, SyntaxKind.ReturnStatement, SyntaxKind.SatisfiesExpression],
  ...[SyntaxKind.ShorthandPropertyAssignment, SyntaxKind.VariableDeclaration],
]);
const KEYED = new Set(["Map", "ReadonlyMap", "ReadonlySet", "Set"]);
const ORDERS = new Set(["includes", "indexOf", "lastIndexOf", "sort", "toSorted"]);
const READ_ALOUD = /^(?:aria-[a-z]+|data-strongest|defaultValue)$/;

const saysMore = ({ head, templateSpans }) =>
  [head.text, ...templateSpans.map(({ literal }) => literal.text)].some((text) => /\p{L}/u.test(text));

const isToShow = (type, page) => type !== undefined && page.partsOf(type).some((part) => page.isToShow(part));

const isNothing = ({ kind, text }) => kind === SyntaxKind.NullKeyword || text === "undefined";

function isWellJoined(node, { left, right, operatorToken }) {
  if (operatorToken.kind === SyntaxKind.QuestionQuestionToken || operatorToken.kind === SyntaxKind.EqualsToken) {
    return true;
  }
  return isEqualTo({ operatorToken }) && isNothing(left === node ? right : left);
}

const isDrawn = ({ parent }, page) =>
  !isJsxAttribute(parent) ||
  (/^[A-Z]/.test(page.text(parent.parent.parent.tagName))
    ? page.text(parent.name) !== "key"
    : READ_ALOUD.test(page.text(parent.name)));

function standsWell(node, page) {
  const { parent } = node;
  if (isMember(parent)) {
    return parent.expression !== node && parent.argumentExpression !== node;
  }
  if (isBinaryExpression(parent)) {
    return isWellJoined(node, parent);
  }
  if (isConditionalExpression(parent)) {
    return parent.condition !== node;
  }
  if (isTemplateSpan(parent)) {
    return page.isIn("core/") && (saysMore(parent.parent) || ON_ITS_OWN.lets(namedAround(node, page)));
  }
  if (isJsxExpression(parent)) {
    return isDrawn(parent, page);
  }
  if (isCallExpression(parent) || isNewExpression(parent)) {
    return page.isOurCall(parent);
  }
  return HANDS_ON.has(parent.kind);
}

const heldIn = (type, page) =>
  type === undefined
    ? []
    : page
        .partsOf(type)
        .flatMap((part) => (KEYED.has(part.getSymbol()?.name) ? page.argumentsOf(part).slice(0, 1) : []));

const isKeyedByAText = (node, page) =>
  isNewExpression(node) && heldIn(page.typeOf(node), page).some((key) => isToShow(key, page));

const isALine = (type, page) =>
  type !== undefined && page.isAList(type) && page.argumentsOf(type).some((each) => isToShow(each, page));

const isTheFrontDesks = (type, page) =>
  page.isAList(type) && page.argumentsOf(type).some((each) => page.isDeclaredIn(each, "wire/"));

const isPutInOrder = (node, page) => {
  const callee = isCallExpression(node) ? node.expression : null;
  const type = callee !== null && isMember(callee) ? page.typeOf(callee.expression) : undefined;
  return (
    type !== undefined &&
    ((ORDERS.has(memberOf(callee)) && isALine(type, page)) ||
      (/^(?:sort|toSorted)$/.test(memberOf(callee)) && isTheFrontDesks(type, page)))
  );
};

const makesAnAmount = (node) =>
  (node.kind === SyntaxKind.TemplateHead || node.kind === SyntaxKind.TemplateMiddle) && /[$€£]$/.test(node.text);

const isNamedOnly = (node) => node.parent.name === node || node.parent.propertyName === node;

const isRead = (node) =>
  isExpression(node) && (isIdentifier(node) || isMember(node) || isCallExpression(node)) && !isInAType(node);

export const toShow = [
  {
    id: "texts.only-shown",
    says: "An amount of money and a name somebody made are only to be read. Hand this on whole and show it, or put it in a sentence in core/. Tell things apart by their id, as two people may have one name. The Front desk works out sums, and gives every list in the order it is shown. A sheet cuts what is too long",
    finds: (node, page) =>
      !page.isIn("wire/") &&
      isRead(node) &&
      !isNamedOnly(node) &&
      isToShow(page.typeOf(node), page) &&
      !standsWell(node, page) &&
      !CUT_FOR.lets(namedAround(node, page)),
  },
  {
    id: "texts.told-by",
    says: "This tells things apart by an amount of money or a name somebody made, or puts in another order what the Front desk gave in the order to show it. Go by the id, as two people may have one name, and keep the order it came in, whose first is the latest. If it must be another, give it so in Python",
    finds: (node, page) => !page.isIn("wire/") && (isKeyedByAText(node, page) || isPutInOrder(node, page)),
  },
  {
    id: "texts.amounts",
    says: "This writes an amount of money out of a number, and only Python knows how much anything is. Have the Front desk give it as Money",
    finds: (node, page) => page.path !== "" && makesAnAmount(node),
  },
];
