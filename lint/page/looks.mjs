import { SyntaxKind } from "typescript/unstable/ast";
import {
  isCallExpression,
  isIdentifier,
  isJsxAttribute,
  isJsxExpression,
  isNewExpression,
  isPropertyAssignment,
} from "typescript/unstable/ast/is";
import { bare, isChanged, isMember, isWords, memberOf } from "./reading.mjs";

const MOVES = "look/motion.ts";
const MOVING_TAGS = new Set(["animate", "animateMotion", "animateTransform", "marquee", "mpath", "set"]);
const MOVING_STYLES = /^(?:animation|transition|offset[A-Z]|viewTransition|scrollBehavior)/;
const MOVING_CALLS = new Set(["animate", "startViewTransition"]);
const MOVERS = new Set(["Animation", "KeyframeEffect", "ScrollTimeline", "ViewTimeline"]);
const A_COLOUR =
  /#(?:[\da-f]{3,4}|[\da-f]{6}|[\da-f]{8})\b|\b(?:rgb|hsl|hwb|lab|lch|oklab|oklch|color|color-mix|light-dark)a?\(/i;
const COLOURED = /(?:color|^fill|^stroke|^background|^border|^outline|shadow|^filter|^backdropFilter)$/i;
const TAKES_A_COLOUR = new Set(["bgcolor", "color", "fill", "floodColor", "lightingColor", "stopColor", "stroke"]);
const NOT_A_COLOUR = /^(?:none|currentColor|url\(.*)$/;
const SETS_BY_NAME = new Set(["setAttribute", "setProperty"]);
const COLOURED_BY_CODE = {
  "session/veil.tsx": "the page darkens as far as the finger has pulled, which no style sheet can know",
};

const MOVES_BY_FRAMES = {
  "session/beside_the_tab.ts": "a circle nears the Menu's tab as the page is scrolled, however fast that is",
  "session/bubble_slides.ts": "a line is measured again for as long as its bubble slides",
  "session/following.ts": "the page glides after its end, which goes on moving",
  "session/shape.tsx": "dashes even out along a line that no style sheet can measure",
  "session/words_drawn.ts": "letters are typed as fast as they still have to be",
};
const STYLES_WHOLE = new Set(["cssText", "style"]);

const isAFrameOfItsOwn = (callee, page) =>
  callee !== null &&
  isMember(callee) &&
  memberOf(callee) === "frames" &&
  page.text(callee.expression) === "clock" &&
  !Object.hasOwn(MOVES_BY_FRAMES, page.path);

const isAPiece = ({ kind }) =>
  kind === SyntaxKind.TemplateHead || kind === SyntaxKind.TemplateMiddle || kind === SyntaxKind.TemplateTail;

const isTag = ({ kind }) => kind === SyntaxKind.JsxOpeningElement || kind === SyntaxKind.JsxSelfClosingElement;

const isAStyle = (node, page) =>
  page.partsOf(page.typeOf(node)).some((part) => part.getSymbol()?.name === "CSSStyleDeclaration");

const styleSet = (node, page) =>
  isMember(node) && isChanged(node) && isAStyle(node.expression, page) ? (memberOf(node) ?? "") : null;

const nameSet = (node) => {
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  const [name] = node.arguments ?? [];
  return callee !== null &&
    isMember(callee) &&
    SETS_BY_NAME.has(memberOf(callee)) &&
    name !== undefined &&
    isWords(name)
    ? name.text
    : null;
};

const camel = (name) => name.replaceAll(/-(\w)/g, (_, letter) => letter.toUpperCase());

const setsStyle = (node, page) => {
  const name = styleSet(node, page) ?? nameSet(node);
  return name === null || name.startsWith("--") ? null : camel(name);
};

function isAMotion(node, page) {
  if (isTag(node)) {
    return MOVING_TAGS.has(page.text(node.tagName));
  }
  if (isPropertyAssignment(node)) {
    return page.text(node.name) === "behavior" && page.text(node.initializer) === '"smooth"';
  }
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  const isCalled = callee !== null && isMember(callee) && MOVING_CALLS.has(memberOf(callee));
  const isMade = isNewExpression(node) && isIdentifier(node.expression) && MOVERS.has(node.expression.text);
  return isCalled || isMade || isAFrameOfItsOwn(callee, page) || MOVING_STYLES.test(setsStyle(node, page) ?? "");
}

function isPainted(attribute) {
  const told = isJsxAttribute(attribute) ? attribute.initializer : undefined;
  if (told === undefined || !TAKES_A_COLOUR.has(attribute.name.text)) {
    return false;
  }
  const value = isJsxExpression(told) ? told.expression : told;
  return !(
    (isWords(value) || value.kind === SyntaxKind.TemplateExpression) &&
    NOT_A_COLOUR.test(value.text ?? value.head.text)
  );
}

const isAColour = (node, page) =>
  ((isWords(node) || isAPiece(node)) && A_COLOUR.test(node.text)) ||
  isPainted(node) ||
  STYLES_WHOLE.has(setsStyle(node, page)) ||
  COLOURED.test(setsStyle(node, page) ?? "");

export const looks = [
  {
    id: "looks.moves",
    says: "Motion runs through look/motion.ts, which gives it its token's time and stills it for whoever asks for less. Move this with a Timed from there. If it can only be worked out frame by frame, name the file in MOVES_BY_FRAMES of lint/page/looks.mjs, with why",
    finds: (node, page) => page.path !== MOVES && isAMotion(node, page),
  },
  {
    id: "looks.colour",
    says: "Colours, and whole styles, are the style sheets'. Give this a class, and its colour a token there. If only code can know it, name the file in COLOURED_BY_CODE of lint/page/looks.mjs, with why",
    finds: (node, page) =>
      !(page.isIn("core/", "wire/") || Object.hasOwn(COLOURED_BY_CODE, page.path)) && isAColour(node, page),
  },
];
