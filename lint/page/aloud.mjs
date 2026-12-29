import { isJsxAttribute, isJsxElement, isJsxOpeningElement, isJsxSelfClosingElement } from "typescript/unstable/ast/is";
import { saysSomething } from "./layers.mjs";
import { around, isFunction } from "./reading.mjs";

const TAPPED = /^(?:a|button|input|Choice|Pick|[A-Z]\w*Button)$/;
const HOLDS_THE_H1 = "parts/sentence.tsx";

const isTag = (node) => isJsxOpeningElement(node) || isJsxSelfClosingElement(node);

const hidesWords = (node, page) =>
  isJsxAttribute(node) &&
  page.text(node.name) === "aria-hidden" &&
  isJsxOpeningElement(node.parent.parent) &&
  saysSomething(node.parent.parent.parent, page);

function listAround(tag, page) {
  const own = isJsxOpeningElement(tag) ? tag.parent : tag;
  const outer = around(own, (each) => isJsxElement(each) || (isFunction(each) && /^[A-Z]/.test(each.name?.text ?? "")));
  return outer !== undefined && isJsxElement(outer) ? page.text(outer.openingElement.tagName) : null;
}

function breaksAList(tag, page) {
  const name = page.text(tag.tagName);
  const outer = listAround(tag, page);
  return /^[a-z]/.test(name) && outer !== null && (outer === "ol") !== (name === "li");
}

const isTapped = (tag, page) => TAPPED.test(page.text(tag.tagName));

const isInsideATapped = (tag, page) => {
  const own = isJsxOpeningElement(tag) ? tag.parent : tag;
  return around(own, (each) => isJsxElement(each) && isTapped(each.openingElement, page)) !== undefined;
};

export const aloud = [
  {
    id: "aloud.hidden",
    says: "Whoever listens to the page never hears these words. Take aria-hidden out. It goes only on what is drawn beside words that say the same",
    finds: (node, page) => hidesWords(node, page),
  },
  {
    id: "aloud.order",
    says: "A screen reader counts what a list holds and jumps by headings, so an <ol> holds <li> alone, an <li> stands in an <ol>, and the one <h1> is the sentence that SentencePlace draws. Make this an <li>, or a heading <h2>",
    finds: (node, page) =>
      isTag(node) && (breaksAList(node, page) || (page.text(node.tagName) === "h1" && page.path !== HOLDS_THE_H1)),
  },
  {
    id: "aloud.tapped",
    says: "This is tapped, and stands inside another thing that is tapped, so one tap does both, and a screen reader finds only one. Draw them side by side",
    finds: (node, page) => isTag(node) && isTapped(node, page) && isInsideATapped(node, page),
  },
];
