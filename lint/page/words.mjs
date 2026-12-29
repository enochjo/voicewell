import { SyntaxKind } from "typescript/unstable/ast";
import { isJsxAttribute, isJsxElement, isJsxText, isTemplateExpression } from "typescript/unstable/ast/is";
import { excepted } from "./excepted.mjs";
import { isChanged, isEqualTo, isInAType, isMember, isWords, memberOf, namedAround } from "./reading.mjs";
import { CALMLY, countOf, HOLE, isUncalm, neverSaid, sentencesIn } from "./said.mjs";

const READ_ALOUD = /^(?:alt|aria-(?:label|description|placeholder|roledescription)|placeholder|title)$/;
const RAISED = excepted("RAISED of lint/page/words.mjs", {
  "core/conversation.ts firstLetter": "a Voice's circle holds one letter, which is written as names begin",
});
const LONGEST_LABEL = 4;
const BUTTONS = /^(?:[A-Z]\w*Button|button|Choice)$/;

const isACodesWord = (node, page) => {
  const meant = page.meantBy(node);
  return (
    meant !== undefined &&
    page.partsOf(meant).some((part) => part.isStringLiteralType() || part.isTemplateLiteralType?.())
  );
};

const isTheBrowsersField = (assigned, page) => {
  const meant = page.meantBy(assigned.parent);
  const declared = meant === undefined ? [] : (page.fieldIn(meant, page.text(assigned.name))?.declarations ?? []);
  return declared.length > 0 && declared.every(({ path }) => !path.includes("/phone_page/"));
};

const isReadIn = (attribute, page) =>
  page.sourceOf(attribute.parent.parent.tagName) === null
    ? READ_ALOUD.test(page.text(attribute.name))
    : page.text(attribute.name) !== "look";

export function isSaid(node, page) {
  const { parent } = node;
  switch (parent.kind) {
    case SyntaxKind.JsxAttribute:
      return isReadIn(parent, page);
    case SyntaxKind.JsxExpression:
      return !isJsxAttribute(parent.parent) || isReadIn(parent.parent, page);
    case SyntaxKind.CallExpression:
    case SyntaxKind.NewExpression:
      return parent.expression !== node && page.isOurCall(parent);
    case SyntaxKind.PropertyAssignment:
      return parent.name !== node && !isTheBrowsersField(parent, page);
    case SyntaxKind.BinaryExpression:
      return !(isEqualTo(parent) || isChanged(parent.left)) && isSaid(parent, page);
    default:
      return HANDS_ON.has(parent.kind) ? isSaid(parent, page) : !NOT_SAID.has(parent.kind);
  }
}

const HANDS_ON = new Set([
  ...[SyntaxKind.ParenthesizedExpression, SyntaxKind.ConditionalExpression],
  ...[SyntaxKind.SatisfiesExpression, SyntaxKind.AsExpression, SyntaxKind.TemplateSpan, SyntaxKind.TemplateExpression],
]);
const NOT_SAID = new Set([
  ...[SyntaxKind.ImportDeclaration, SyntaxKind.ElementAccessExpression, SyntaxKind.CaseClause],
]);

const wordsIn = (node) =>
  isTemplateExpression(node)
    ? [node.head.text, ...node.templateSpans.map(({ literal }) => literal.text)].join(HOLE)
    : node.text;

const readsAsWords = (text) =>
  /^[^\p{L}]*\p{Lu}\p{L}|\p{L}[,.]?\s+\p{L}|^\s*[\u2000-\u200A\u3000]/u.test(text) &&
  !/var\(--|^(?:https?|\/)/.test(text);

const isATypesWord = (node) => isInAType(node) && node.parent.kind !== SyntaxKind.LiteralType;

export function shownIn(node, page) {
  if (isJsxText(node)) {
    return node.text.trim() === "" ? null : node.text.replaceAll(/[ \n]+/g, " ").trim();
  }
  if (!(isWords(node) || isTemplateExpression(node)) || isATypesWord(node) || page.isIn("wire/")) {
    return null;
  }
  const text = wordsIn(node);
  const isRead = readsAsWords(text) || (text !== "" && isALabel(node, page));
  return isRead && !isACodesWord(node, page) && isSaid(node, page) ? text : null;
}

const said = (page) => page.noted("sentences said", () => new Map());

const placeOf = (node, page) => `${page.path}:${node.pos}`;

const isElsewhere = (sentence, node, page) => (said(page).get(sentence) ?? placeOf(node, page)) !== placeOf(node, page);

const isAButtons = (node, page) => {
  const { parent } = isJsxText(node) ? node : { parent: node.parent?.parent };
  return parent !== undefined && isJsxElement(parent) && BUTTONS.test(page.text(parent.openingElement.tagName));
};

const isALabel = (node, page) => {
  const { parent } = node;
  const isNamedSo = parent.name !== undefined && /label$/i.test(page.text(parent.name));
  return isAButtons(node, page) || isNamedSo;
};

const isAWrongLabel = (text, node, page) =>
  (isAButtons(node, page) && countOf(text) > LONGEST_LABEL) || (isALabel(node, page) && /[.?]$|^\p{Ll}/u.test(text));

const RAISES = /^to(?:Locale)?UpperCase$/;

const isRaised = (node, page) =>
  page.isIn("core/") && isMember(node) && RAISES.test(memberOf(node) ?? "") && !RAISED.lets(namedAround(node, page));

export const words = [
  {
    id: "words.never",
    says: (node, page) => neverSaid(shownIn(node, page)),
    finds: (node, page) => neverSaid(shownIn(node, page) ?? "") !== null,
  },
  {
    id: "words.twice",
    says: (node, page) => {
      const [twice] = sentencesIn(shownIn(node, page)).filter((each) => isElsewhere(each, node, page));
      return `"${twice}" is written in ${said(page).get(twice).split(":")[0]} too, and one of the two gets forgotten. Write it once, and show it in both`;
    },
    notes: (node, page) => {
      for (const sentence of sentencesIn(shownIn(node, page) ?? "")) {
        said(page).set(sentence, said(page).get(sentence) ?? placeOf(node, page));
      }
    },
    finds: (node, page) => sentencesIn(shownIn(node, page) ?? "").some((each) => isElsewhere(each, node, page)),
  },
  {
    id: "words.calm",
    says: CALMLY,
    finds: (node, page) => {
      const text = shownIn(node, page);
      if (isRaised(node, page)) {
        return true;
      }
      return text !== null && (isUncalm(text) || isAWrongLabel(text, node, page));
    },
  },
];
