import {
  isCallExpression,
  isIdentifier,
  isImportSpecifier,
  isJsxAttribute,
  isNewExpression,
} from "typescript/unstable/ast/is";
import { excepted } from "./excepted.mjs";
import { bare, isChanged, isInAType, isMember, memberOf } from "./reading.mjs";

const TOLD_BY_CODE = excepted("TOLD_BY_CODE of lint/page/elements.mjs", {
  "account/hooks/brought_into_view.ts": {
    names: ["scrollIntoView"],
    why: "a row that opens under the screen's edge is brought into sight",
  },
  "look/motion.ts": { names: ["animate"], why: "every motion begins here, by the times tokens.css gives" },
  "parts/hooks/field_let_go.ts": { names: ["blur"], why: "the keyboard goes once what was typed is sent" },
  "session/hooks/grown.ts": { names: ["inert"], why: "a button that is still growing isn't tapped by mistake" },
  "session/hooks/untouched.ts": {
    names: ["value"],
    why: "a name told since is shown, unless somebody has begun to type",
  },
  "session/hooks/words.ts": { names: ["replaceChildren"], why: "words that don't move are written at once" },
  "session/word_line.ts": {
    names: ["append", "insertBefore", "remove", "replaceChildren"],
    why: "words are typed letter by letter into a line that React doesn't draw again",
  },
  "start/hooks/field_ready.ts": {
    names: ["focus", "value"],
    why: "a panel's field is empty and ready each time it opens",
  },
  "world/google_button.ts": {
    names: ["append", "remove", "src"],
    why: "Google's button comes with a script of Google's",
  },
  "world/visible_height.ts": { names: ["dispatchEvent"], why: "it says that the page's visible end has moved" },
});
const LISTENS = excepted("LISTENS of lint/page/elements.mjs", {
  "page.tsx": { names: ["addEventListener once"], why: "the page is drawn once its styles are there" },
  "session/beside_the_tab.ts": {
    names: ["IntersectionObserver", "frames", "hear", "whenItsEndMoves", "whenMotionIsSwitched", "whenResized"],
    why: "a circle makes way for the Menu's tab as either moves",
  },
  "session/bubble_slides.ts": { names: ["frames"], why: "words slide on with the bubble they stand in" },
  "session/following.ts": {
    names: ["after", "frames", "hear", "whenItsEndMoves"],
    why: "the page follows what is said, until a finger scrolls it",
  },
  "session/hooks/tapped.ts": {
    names: ["addEventListener"],
    why: "a bubble is tapped, but not by a finger choosing text",
  },
  "session/pull.ts": { names: ["hear"], why: "a finger that pulls the Menu is followed past every element" },
  "session/shape.tsx": { names: ["after", "frames", "whenResized"], why: "a line round a bubble follows its size" },
  "session/start_up.tsx": { names: ["every"], why: "the loading bar moves a step at a time" },
  "session/words_drawn.ts": { names: ["after", "frames"], why: "words are typed on at a pace" },
});
const BY_CLASS_OR_NAME = new Set([
  ...["className", "removeAttribute", "removeEventListener", "setAttribute", "setAttributeNS", "toggleAttribute"],
]);
const ONLY_ASKS = new Set([
  ...["closest", "contains", "getAnimations", "getAttribute", "getBoundingClientRect", "getClientRects", "matches"],
  ...["querySelector", "querySelectorAll"],
]);
const HEARD = new Set(["addEventListener", "matchMedia", "requestAnimationFrame", "setInterval", "setTimeout"]);
const HEARD_OF_WORLD = new Set([
  ...["after", "every", "frames", "hear", "whenItsEndMoves", "whenMotionIsSwitched", "whenResized"],
]);
const WATCHES = /^(?:Intersection|Mutation|Performance|Resize)Observer$/;

export const CHECKS_FOR_ITSELF = new Set([
  ...["max", "maxLength", "min", "minLength", "noValidate", "pattern", "required", "step"],
]);

const isAnElement = (type, page) => type !== undefined && page.partsOf(type).some((part) => page.has(part, "tagName"));

const isAMotion = (type, page) => page.partsOf(type).some((part) => part.getSymbol()?.name === "Animation");

function toldTo(node, page) {
  const whole = isCallExpression(node) ? bare(node.expression) : node;
  if (!isMember(whole) || isInAType(whole) || !isAnElement(page.typeOf(whole.expression), page)) {
    return null;
  }
  const name = memberOf(whole);
  const isKnownElsewhere = BY_CLASS_OR_NAME.has(name) || HEARD.has(name);
  const isAct = isCallExpression(node) ? !ONLY_ASKS.has(name) : isChanged(node);
  return isAct && !isKnownElsewhere ? name : null;
}

const isToldUnlisted = (node, page) => {
  const name = page.isIn("core/", "wire/") ? null : toldTo(node, page);
  return name !== null && !TOLD_BY_CODE.lets(`${page.path} ${name}`);
};

const isOfAMotion = (node, page) =>
  isMember(node.parent) && node.parent.name === node && isAMotion(page.typeOf(node.parent.expression), page);

const isHeardOnce = ({ parent }, page) =>
  isMember(parent) && /\bonce\b/.test(parent.parent.arguments?.[2] ? page.text(parent.parent.arguments[2]) : "");

function heardBy(node, page) {
  if (isNewExpression(node) && WATCHES.test(page.text(node.expression))) {
    return page.text(node.expression);
  }
  if (!isIdentifier(node) || isInAType(node) || isImportSpecifier(node.parent)) {
    return null;
  }
  const isHeard = page.isGlobal(node)
    ? HEARD.has(node.text) && !isOfAMotion(node, page)
    : HEARD_OF_WORLD.has(page.symbolOf(node)?.name) && page.sourceOf(node)?.startsWith("world/") === true;
  return isHeard ? `${page.symbolOf(node).name}${isHeardOnce(node, page) ? " once" : ""}` : null;
}

const isHeardUnlisted = (node, page) => {
  const name = page.isIn("core/", "wire/", "world/") ? null : heardBy(node, page);
  return name !== null && !LISTENS.lets(`${page.path} ${name}`);
};

export const elements = [
  {
    id: "views.checks",
    says: "The browser would refuse what was typed here by itself, in its own words, and core/ would never hear of it. Report what was typed as it is, and let core/ settle whether it will do, and what to say",
    finds: (node, page) => isJsxAttribute(node) && CHECKS_FOR_ITSELF.has(page.text(node.name)),
  },
  {
    id: "views.told",
    says: "This tells an element something behind the back of React and core/, which go on drawing it as it was. Draw it from what a function of core/ shows, whose name says Shown. If only a motion or a field being typed in needs it, name it in TOLD_BY_CODE of lint/page/elements.mjs, with why",
    finds: (node, page) => isToldUnlisted(node, page),
  },
  {
    id: "views.listens",
    says: "This hears or times something that core/ never learns of. A tap goes on a button's onClick. What comes after a while is core/'s later effect, whose happening settles what is shown. If only a motion follows it, name it in LISTENS of lint/page/elements.mjs, with why",
    finds: (node, page) => isHeardUnlisted(node, page),
  },
];
