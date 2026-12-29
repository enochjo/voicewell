import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBinaryExpression,
  isElementAccessExpression,
  isJsxAttribute,
  isJsxElement,
  isJsxOpeningElement,
  isJsxSelfClosingElement,
  isJsxSpreadAttribute,
  isPropertyAccessExpression,
  isPropertyAssignment,
  isSpreadElement,
  isTemplateExpression,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { excepted } from "./excepted.mjs";
import { componentAround, saysSomething } from "./layers.mjs";
import { around, bare, isWords, namedAround } from "./reading.mjs";
import { isSaid } from "./words.mjs";

const NAMES_WHAT_IT_HOLDS = new Set(["form", "input", "main", "ol", "section", "svg"]);
const SAYS_IT_TOO = excepted("SAYS_IT_TOO of lint/page/speaks.mjs", {
  "account/account.tsx Balance": "its label says the very Credits it shows, and that they open the Account",
  "session/conversation.tsx NamingCircle": "its label says the whole name, of which the circle shows the first letter",
});
const NEVER_READ = excepted("NEVER_READ of lint/page/speaks.mjs", {
  "session/conversation.tsx drawnAs":
    "nobody reads it, and a bubble slides whenever anything it is drawn from has changed",
});
const ICONS = "parts/icons.tsx";
const WEIGHTS = new Set(["bold", "light"]);

const isAView = (page) => page.whole.endsWith(".tsx") && page.path !== "" && !page.isIn("core/", "world/");

const isAnyText = (type, page) =>
  type !== undefined && page.partsOf(type).some(({ flags }) => (flags & TypeFlags.String) !== 0);

const isDrawnAsALine = (node) => around(node, isJsxAttribute)?.name.text === "d";

function joinsWords(node, page) {
  const type = node.name.text === "join" ? page.typeOf(node.expression) : undefined;
  const isOfWords = type !== undefined && page.argumentsOf(type).some((each) => isAnyText(each, page));
  return isOfWords && !isDrawnAsALine(node);
}

function rewrites(node, page) {
  if (isTemplateExpression(node)) {
    const holdsWords = node.templateSpans.some(({ expression }) => isAnyText(page.typeOf(expression), page));
    return holdsWords && isSaid(node, page) && !page.text(node).includes("var(--");
  }
  if (isBinaryExpression(node)) {
    const isJoined = node.operatorToken.kind === SyntaxKind.PlusToken;
    return isJoined && [node.left, node.right].some((each) => isAnyText(page.typeOf(each), page));
  }
  if (isElementAccessExpression(node) || isSpreadElement(node)) {
    return isAnyText(page.typeOf(node.expression), page);
  }
  return isPropertyAccessExpression(node) && (isAnyText(page.typeOf(node.expression), page) || joinsWords(node, page));
}

const isLabelled = (tag, page) =>
  tag.attributes.properties.some((each) => isJsxAttribute(each) && page.text(each.name) === "aria-label");

const hidesItsWords = (node, page) =>
  isJsxElement(node) &&
  /^[a-z]/.test(page.text(node.openingElement.tagName)) &&
  !NAMES_WHAT_IT_HOLDS.has(page.text(node.openingElement.tagName)) &&
  isLabelled(node.openingElement, page) &&
  saysSomething(node, page);

const isAnIcon = (tag, page) => page.path === ICONS && page.sourceOf(tag.tagName) === null;

function isDrawnItsOwnWay(node, page) {
  if (isJsxOpeningElement(node) || isJsxSelfClosingElement(node)) {
    const [only, ...rest] = node.attributes.properties;
    return isAnIcon(node, page) && !(only !== undefined && isJsxSpreadAttribute(only) && rest.length === 0);
  }
  const isAWeight = page.path === ICONS && isPropertyAssignment(node) && page.text(node.name) === "weight";
  return isAWeight && !(isWords(bare(node.initializer)) && WEIGHTS.has(bare(node.initializer).text));
}

const isAlwaysOne = ({ initializer: told }, page) =>
  told === undefined || /^(?:\{(?:true|false)\}|"(?:true|false)")$/.test(page.text(told));

const saysOneState = (node, page) =>
  isJsxAttribute(node) &&
  /^aria-(?:busy|checked|current|disabled|expanded|pressed|selected)$/.test(page.text(node.name)) &&
  isAlwaysOne(node, page);

export const speaks = [
  {
    id: "parts.says-its-state",
    says: "Whoever listens to the page hears here that this is so, or isn't, whatever is so. Give it what core/ says, as what is seen is drawn from, or take it out",
    finds: (node, page) => saysOneState(node, page),
  },
  {
    id: "views.rewrites",
    says: "This view cuts, joins or rewrites words that core/ gave it, so what a person reads is written in two places. Have the function of core/ that gives them give the whole sentence",
    finds: (node, page) => isAView(page) && rewrites(node, page) && !NEVER_READ.lets(namedAround(node, page)),
  },
  {
    id: "parts.hides-words",
    says: "Whoever listens to the page hears this label instead of the words on it, and can't call it by what others see. Take the label out, and let the words speak. If the label says those words too, name it in SAYS_IT_TOO of lint/page/speaks.mjs, with why",
    finds: (node, page) =>
      isAView(page) && hidesItsWords(node, page) && !SAYS_IT_TOO.letsOnce(componentAround(node, page), node.pos),
  },
  {
    id: "looks.icons",
    says: "Every icon is of the one set, in its light weight, or bold where it is tiny on the Menu's tab. Draw it with {...light} or {...small} alone",
    finds: (node, page) => isDrawnItsOwnWay(node, page),
  },
];
