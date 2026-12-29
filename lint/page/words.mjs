import { readFileSync } from "node:fs";
import { SyntaxKind } from "typescript/unstable/ast";
import { isJsxAttribute, isJsxElement, isJsxText, isTemplateExpression } from "typescript/unstable/ast/is";
import { isChanged, isEqualTo, isInAType, isWords } from "./reading.mjs";

const HOLE = "…";
const READ_ALOUD = /^(?:alt|aria-(?:label|description|placeholder|roledescription)|placeholder|title)$/;
const NEVER_SHOWN = {
  ...Object.fromEntries(["oops", "something went wrong", "uh oh", "whoops"].map((word) => [word, "what happened"])),
  ...Object.fromEntries(
    ["error", "exception", "failure", "invalid"].map((word) => [word, "what didn't work, and what to do"]),
  ),
  ...Object.fromEntries(["ok", "okay", "submit"].map((word) => [word, "what the button does"])),
  ...Object.fromEntries(["log in", "login", "log on"].map((word) => [word, "Sign in"])),
  ...Object.fromEntries(["log out", "logout", "log off"].map((word) => [word, "Sign out"])),
  ...Object.fromEntries(["click", "press"].map((word) => [word, "Tap"])),
  ...Object.fromEntries(
    ["administrator", "null", "request", "sorry", "timed out", "undefined", "unexpected", "unknown"].map((word) => [
      word,
      "what is so, in plain words",
    ]),
  ),
};
const MEANT_OTHERWISE = {
  card: "it is the card a person pays with, or the graphics card a session runs on",
  invite: "it is the Invite link, or what a person does with it",
  score: "it is Anthropic's own, for what may break its rules",
  settings: "they are the browser's own, where a person lets it use the mic",
  token: "it is what a translator charges by, and a Receipt lists each figure",
  tokens: "they are what a translator charges by, and a Receipt lists each figure",
  translation: "it is what the translator was paid for, on a Receipt",
};
const LONGEST_SENTENCE = 25;
const LONGEST_LABEL = 4;
const BUTTONS = /^(?:[A-Z]\w*Button|button|Choice)$/;

const glossary = readFileSync(new URL("../../GLOSSARY.md", import.meta.url), "utf8");

const AVOIDED = Object.fromEntries(
  [...glossary.matchAll(/^\*\*([^*]+)\*\*:\n(?:(?!\*\*).*\n)*?_Avoid_: (.+)$/gm)].flatMap(([, term, avoided]) =>
    avoided
      .replaceAll(/\([^)]*\)|, (?:or \w+, )?which .*/g, "")
      .split(",")
      .map((word) => [word.trim().toLowerCase(), term]),
  ),
);

const BETTER = { ...AVOIDED, ...NEVER_SHOWN };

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

function isSaid(node, page) {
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
  ...[SyntaxKind.ImportDeclaration, SyntaxKind.ElementAccessExpression, SyntaxKind.CaseClause, SyntaxKind.LiteralType],
]);

const wordsIn = (node) =>
  isTemplateExpression(node)
    ? [node.head.text, ...node.templateSpans.map(({ literal }) => literal.text)].join(HOLE)
    : node.text;

const readsAsWords = (text) =>
  /^[\s+“…]*\p{Lu}\p{L}|\p{L}[,.]?\s+\p{L}/u.test(text) && !/var\(--|^(?:https?|\/)/.test(text);

export function shownIn(node, page) {
  if (isJsxText(node)) {
    return node.text.trim() === "" ? null : node.text.replaceAll(/\s+/g, " ").trim();
  }
  if (!(isWords(node) || isTemplateExpression(node)) || isInAType(node) || page.isIn("wire/")) {
    return null;
  }
  const text = wordsIn(node).trim();
  return readsAsWords(text) && !isACodesWord(node, page) && isSaid(node, page) ? text : null;
}

const plain = (text) =>
  ` ${text
    .toLowerCase()
    .replaceAll(/[^\p{L}\p{N}'’]+/gu, " ")
    .trim()} `;

function betterFor(text) {
  const said = plain(text);
  return Object.entries(BETTER).find(
    ([word]) => (said.includes(` ${word} `) || said.includes(` ${word}s `)) && !Object.hasOwn(MEANT_OTHERWISE, word),
  );
}

const sentencesIn = (text) =>
  text
    .split(/(?<=[.!?])\s+/)
    .map((sentence) => `${plain(sentence.replaceAll(HOLE, " 0 ")).trim()}${/[.!?]$/.test(sentence) ? "." : ""}`)
    .filter((sentence) => sentence.includes(" "));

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

const countOf = (text) => plain(text).trim().split(" ").length;

function isUncalm(text, node, page) {
  const isTooLong = sentencesIn(text).some((sentence) => countOf(sentence) > LONGEST_SENTENCE);
  return (
    /!|\b\p{Lu}{3,}\b|\p{Extended_Pictographic}|\bcode \d|\b[45]\d\d\b/u.test(text) ||
    isTooLong ||
    (isAButtons(node, page) && countOf(text) > LONGEST_LABEL) ||
    (isALabel(node, page) && /[.?]$|^\p{Ll}/u.test(text))
  );
}

export const words = [
  {
    id: "words.never",
    says: (node, page) => {
      const [word, better] = betterFor(shownIn(node, page));
      return `Nobody using Voicewell should read "${word}". Say ${better}. If it means something else here, name it in MEANT_OTHERWISE of lint/page/words.mjs, with why`;
    },
    finds: (node, page) => {
      const text = shownIn(node, page);
      return text !== null && betterFor(text) !== undefined;
    },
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
    says: "Voicewell speaks shortly and calmly. Take out the exclamation, the capitals, the picture or the code, make a button's label a verb phrase of four words at most, with a capital and no full stop, and a sentence 25 words at most",
    finds: (node, page) => {
      const text = shownIn(node, page);
      return text !== null && isUncalm(text, node, page);
    },
  },
];

export function* wordsOfHtml(path, html) {
  const body = html.replaceAll(/<(script|style|title)\b[\s\S]*?<\/\1>/g, (found) => found.replaceAll(/[^\n]/g, " "));
  for (const { 1: text, index } of body.matchAll(/>([^<>]+)</g)) {
    const better = betterFor(text);
    if (better !== undefined) {
      const line = body.slice(0, index).split("\n").length;
      yield `${path}:${line}: words.never: Nobody using Voicewell should read "${better[0]}". Say ${better[1]}`;
    }
  }
}
