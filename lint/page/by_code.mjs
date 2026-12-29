import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBinaryExpression,
  isBindingElement,
  isCallExpression,
  isIdentifier,
  isJsxAttribute,
  isJsxOpeningElement,
  isJsxSelfClosingElement,
  isJsxSpreadAttribute,
  isObjectLiteralExpression,
  isPropertyAssignment,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { around, bare, isChanged, isMember, isWords, memberOf, nameCalled, within } from "./reading.mjs";

const LOOKS_SET = {
  "look/hooks/changed.ts": {
    sets: ["backgroundColor", "opacity", "transform"],
    why: "a look stays where a finger holds it, until its motion goes on from there",
  },
  "session/bubble_slides.ts": { sets: ["left"], why: "a word slides from where it stood when its line was measured" },
  "session/following.ts": { sets: ["transform"], why: "a problem is lifted as far as the words above it have grown" },
  "session/hooks/grows_from.ts": {
    sets: ["--circle-top", "transformOrigin"],
    why: "the naming card grows out of the circle that was tapped, wherever it stands",
  },
  "session/invitation.tsx": {
    sets: ["d", "shapeRendering", "viewBox"],
    why: "a QR code's squares are worked out from its link",
  },
  "session/shape.tsx": {
    sets: ["--inked", "cx", "cy", "d", "fill", "gradientUnits", "offset", "r", "stroke-dasharray", "translate"],
    why: "a line round a bubble follows how it was measured, and how near the tab it is",
  },
  "session/start_up.tsx": { sets: ["transform"], why: "the bar is as full as the session is near" },
  "session/word_line.ts": {
    sets: ["cue", "typing", "untyped", "word"],
    why: "words are typed into a line that React doesn't draw again",
  },
  "session/word_motions.ts": {
    sets: ["left", "lineHeight", "outgoing", "top"],
    why: "a word on its way out stays where it was measured to stand",
  },
  "start/panel.tsx": { sets: ["height", "transform"], why: "a panel hangs at the height it had until it has folded" },
  "world/visible_height.ts": {
    sets: ["--visible-height", "tight"],
    why: "only the browser knows how much of the page it leaves in sight",
  },
};
const ATTRIBUTES = new RegExp(
  `^(?:aria-[a-z]+|data-[a-z]+|${[
    ...["alt", "autoCapitalize", "autoComplete", "className", "defaultValue", "dir", "disabled", "enterKeyHint"],
    ...["href", "id", "inert", "key", "onClick", "onSubmit", "placeholder", "ref", "rel", "role", "target", "type"],
  ].join("|")})$`,
);
const AN_ICONS = new Set(["aria-hidden", "children", "className", "key", "weight"]);
export const MADE = new Set(["script", "span", "wbr"]);
const SETS_BY_NAME = new Set([
  ...["removeAttribute", "removeProperty", "setAttribute", "setAttributeNS", "setProperty", "toggleAttribute"],
]);
const NEVER = new Set([
  ...["adoptedStyleSheets", "attributeStyleMap", "cssText", "innerHTML", "insertAdjacentHTML", "insertRule"],
  ...["outerHTML", "setHTMLUnsafe", "styleSheets"],
]);
const NEVER_DRAWN = new Set(["center", "font", "link", "style"]);
const KEEPS_STILL = new Set(["0", "1"]);
const WAITS = new Set(["after", "every"]);

const isTag = (node) => isJsxOpeningElement(node) || isJsxSelfClosingElement(node);

const mayBeSet = (name, page) => (LOOKS_SET[page.path]?.sets ?? []).includes(name);

const isOneNot = (names, page) => names.some((name) => !mayBeSet(name, page));

const isAStyle = (node, page) =>
  isMember(node) &&
  memberOf(node) === "style" &&
  page.partsOf(page.typeOf(node)).some((part) => part.getSymbol()?.name === "CSSStyleDeclaration");

const namesOf = (node, page) =>
  isMember(node) && memberOf(node) === null
    ? page.partsOf(page.typeOf(node.argumentExpression)).map((part) => (part.isStringLiteralType() ? part.value : ""))
    : [memberOf(node)];

const LOOKS = new Set(["classList", "style"]);

const isTakenAside = (node, page) =>
  isBindingElement(node) &&
  LOOKS.has((node.propertyName ?? node.name)?.text) &&
  page.partsOf(page.typeOf(node.parent)).some((part) => page.has(part, "nodeType"));

function isAWrongStyle(node, page) {
  if (!isAStyle(node, page)) {
    return false;
  }
  const { parent } = node;
  if (!isMember(parent)) {
    return true;
  }
  return !SETS_BY_NAME.has(memberOf(parent)) && isOneNot(namesOf(parent, page), page);
}

const wordsSaid = (node) => (isWords(node) ? node.text.split(/\s+/).filter((word) => word !== "") : [""]);

function isAWrongCall(node, page) {
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  if (callee === null || !isMember(callee) || !page.isGlobal(callee.name ?? callee)) {
    return false;
  }
  const name = memberOf(callee);
  const [first] = node.arguments;
  if (name === "createElement") {
    return wordsSaid(first).some((word) => !MADE.has(word));
  }
  if (SETS_BY_NAME.has(name)) {
    return isOneNot(wordsSaid(first), page);
  }
  const isAList = isMember(bare(callee.expression)) && memberOf(bare(callee.expression)) === "classList";
  const said = name === "toggle" ? [first] : node.arguments;
  return isAList && isOneNot(said.flatMap(wordsSaid), page);
}

const isAWrongClass = (node, page) =>
  isMember(node) &&
  memberOf(node) === "className" &&
  isChanged(node) &&
  isBinaryExpression(node.parent) &&
  isOneNot(wordsSaid(bare(node.parent.right)), page);

function mayTell(name, tag, page) {
  if (page.sourceOf(tag.tagName) !== null) {
    return true;
  }
  const isTheBrowsers = /^[a-z]/.test(page.text(tag.tagName));
  return isTheBrowsers ? ATTRIBUTES.test(name) || mayBeSet(name, page) : AN_ICONS.has(name);
}

const setsStyleWell = (attribute, page) => {
  const told = bare(attribute.initializer?.expression ?? attribute);
  return (
    isObjectLiteralExpression(told) &&
    told.properties.every((each) => isPropertyAssignment(each) && mayBeSet(page.text(each.name), page))
  );
};

function isAWrongAttribute(node, page) {
  if (isJsxSpreadAttribute(node)) {
    const names = page.partsOf(page.typeOf(node.expression)).flatMap((part) => page.fieldNames(part));
    return isTag(node.parent.parent) && names.some((each) => !mayTell(each, node.parent.parent, page));
  }
  if (!isJsxAttribute(node)) {
    return false;
  }
  const name = page.text(node.name);
  const tag = node.parent.parent;
  return !(mayTell(name, tag, page) || (name === "style" && setsStyleWell(node, page)));
}

const isAPiece = ({ kind }) =>
  kind === SyntaxKind.TemplateHead || kind === SyntaxKind.TemplateMiddle || kind === SyntaxKind.TemplateTail;

const isAConstantNumber = (node, page) => {
  const declared = isIdentifier(node) ? page.declarationOf(node) : undefined;
  const isNamed = declared !== undefined && isVariableDeclaration(declared);
  const begun = declared?.initializer?.operand ?? declared?.initializer;
  return isNamed && begun?.kind === SyntaxKind.NumericLiteral && !KEEPS_STILL.has(begun.text);
};

const holdsANumber = (node, page) =>
  [node, ...within(node)].some(
    (each) =>
      (each.kind === SyntaxKind.NumericLiteral && !KEEPS_STILL.has(each.text)) ||
      isAConstantNumber(each, page) ||
      ((isWords(each) || isAPiece(each)) && !KEEPS_STILL.has(each.text) && /[1-9]/.test(each.text)),
  );

const isAKeyframe = (type, page) =>
  page.partsOf(type).some((part) => /^(?:Keyframe|PropertyIndexedKeyframes)$/.test(part.getSymbol()?.name ?? ""));

function valueOfField(node, page) {
  const isInStyle = around(node.parent, isJsxAttribute)?.name.text === "style";
  return isInStyle || isAKeyframe(page.meantBy(node.parent), page) ? node.initializer : undefined;
}

function valueInCall(call, page) {
  const callee = bare(call.expression);
  const name = isMember(callee) ? memberOf(callee) : null;
  if (WAITS.has(name) && page.text(callee.expression) === "clock") {
    return call.arguments[0];
  }
  return SETS_BY_NAME.has(name) ? call.arguments[1] : undefined;
}

function valueSet(node, page) {
  if (isPropertyAssignment(node)) {
    return valueOfField(node, page);
  }
  if (isCallExpression(node)) {
    return valueInCall(node, page);
  }
  const isSet = isBinaryExpression(node) && isMember(node.left) && isChanged(node.left);
  return isSet && isAStyle(bare(node.left.expression), page) ? node.right : undefined;
}

const isTimedByHand = (node, page) =>
  nameCalled(node) === "asLongAs" && page.sourceOf(bare(node.arguments[0] ?? node))?.startsWith("core/") !== true;

const MOVE_TOGETHER = {
  "--motion-slide": {
    in: ["session/menu.tsx", "session/veil.tsx"],
    why: "the page darkens for as long as the Menu slides",
  },
  "--motion-take-over": {
    in: ["look/motion.ts", "session/conversation.tsx", "session/start_up.tsx"],
    why: "whatever takes another's place does so as fast, wherever it is",
  },
  "--motion-word-comes": {
    in: ["session/word_motions.ts", "session/words_drawn.ts"],
    why: "a line is written plainly once its last word has come",
  },
  "--motion-word-goes": {
    in: ["session/word_motions.ts", "session/words_drawn.ts"],
    why: "typing begins once the word before it has gone",
  },
};

const isAMotions = (node) => isWords(node) && node.text.startsWith("--motion-");

const movesWithOthers = ({ text }, page) => (MOVE_TOGETHER[text]?.in ?? []).includes(page.path);

const moved = (page) => page.noted("motions", () => new Map());

export const byCode = [
  {
    id: "looks.one-motion",
    says: "Another part moves by this token too, so a change for one moves the other. Name one for this motion in look/tokens.css. If the two must always move together, name it in MOVE_TOGETHER of lint/page/by_code.mjs, with why",
    notes: (node, page) => {
      if (isAMotions(node)) {
        moved(page).set(node.text, new Set([...(moved(page).get(node.text) ?? []), page.path]));
      }
    },
    finds: (node, page) =>
      isAMotions(node) && (moved(page).get(node.text)?.size ?? 0) > 1 && !movesWithOthers(node, page),
  },
  {
    id: "looks.by-code",
    says: "How a thing looks is the style sheets' to say. Give it a class, drawn from what core/ shows. If it can only be measured as the page stands, set it in a file LOOKS_SET of lint/page/by_code.mjs names, with why",
    finds: (node, page) =>
      isAWrongStyle(node, page) ||
      isTakenAside(node, page) ||
      isAWrongCall(node, page) ||
      isAWrongClass(node, page) ||
      isAWrongAttribute(node, page) ||
      (isMember(node) && NEVER.has(memberOf(node))) ||
      (isTag(node) && NEVER_DRAWN.has(page.text(node.tagName))),
  },
  {
    id: "looks.typed-in",
    says: "A size, a time or a place typed into the code is one no token can change. Name it in look/tokens.css, and read it with tokenNumber, motionTime or timed, or work it out from what was measured",
    finds: (node, page) => {
      if (page.isIn("core/", "wire/", "world/")) {
        return false;
      }
      const value = valueSet(node, page);
      return (value !== undefined && holdsANumber(value, page)) || isTimedByHand(node, page);
    },
  },
];
