import { NodeFlags, SyntaxKind } from "typescript/unstable/ast";
import {
  isArrayBindingPattern,
  isArrayLiteralExpression,
  isBinaryExpression,
  isCallExpression,
  isFunctionDeclaration,
  isIdentifier,
  isIfStatement,
  isInterfaceDeclaration,
  isJsxAttribute,
  isJsxSpreadAttribute,
  isNewExpression,
  isObjectLiteralExpression,
  isPropertyAccessExpression,
  isPropertySignatureDeclaration,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import {
  around,
  bare,
  isAtTheTop,
  isChanged,
  isEqualTo,
  isFunction,
  isInAType,
  isMember,
  isWords,
  memberOf,
  nameCalled,
  namesOf,
  within,
} from "./reading.mjs";
import { changedByCall, rootOf } from "./state.mjs";

const KEPT_OUTSIDE = {
  "page.tsx": { names: ["page"], why: "it is the one page, and machines.page lets it hold only core's last answer" },
  "world/clock.ts": { names: ["frame"], why: "it is the frame asked for next, so that it can be called off" },
  "world/google_button.ts": {
    names: ["loading", "wanted"],
    why: "Google's script loads once, and draws its button only while the button's place stands",
  },
  "world/phone_connections.ts": {
    names: ["audio", "held", "isStopped", "socket"],
    why: "they are a connection's own socket, mic and sound",
  },
  "world/world.ts": { names: ["tab"], why: "it is the browser's tab that Checkout opens in" },
  "look/hooks/sent.ts": { names: ["going"], why: "it counts the motions that have yet to end" },
  "session/beside_the_tab.ts": {
    names: ["away", "bubbles", "isOnScreen", "last", "leftAt", "motion", "movedAt", "stopFrames", "tab", "to"],
    why: "each circle moves on from where its last frame left it",
  },
  "session/bubble_slides.ts": {
    names: ["outlines", "sliding"],
    why: "a slide goes on from where the one before had brought it",
  },
  "session/following.ts": {
    names: ["caught", "following", "glidesFrom", "gliding", "last", "lifted", "stoodHigh", "stopFrames"],
    why: "the page glides on from where its last frame, or the reader's finger, left it",
  },
  "session/pull.ts": { names: ["liftedAt", "pressing"], why: "a pull lasts from a finger's press until it lifts" },
  "session/shape.tsx": {
    names: ["count", "nearness", "now", "stopEvening", "stopSliding"],
    why: "a line is drawn again from how its bubble was last measured",
  },
  "session/shape_dashes.ts": {
    names: ["drawnTo"],
    why: "it is how far one line has been dashed, while it is worked out",
  },
  "session/shape_edges.ts": { names: ["above"], why: "it is a turn found while one line is worked out" },
  "session/shape_line.ts": { names: ["at", "long", "path"], why: "a line is written point by point, and then is done" },
  "session/word_line.ts": { names: ["drawn", "stop"], why: "words are typed on from the letters that stand" },
  "session/words_drawn.ts": {
    names: ["stopNext", "turnsOver", "unfinished"],
    why: "the next word is typed once the one before has been",
  },
};
const GIVEN_BACK = {
  "world/clock.ts": { names: ["clock"], why: "it asks the browser the time each time" },
  "world/page_given.ts": { names: ["PageGivenTo", "usePage"], why: "it hands on the page as core/ last gave it" },
  "world/world.ts": {
    names: ["newKey", "opening", "scrolledTo", "timeZone", "worldOf"],
    why: "the browser alone knows them, and is asked each time but for what the page was opened with",
  },
};
const READ_AS_DRAWN = {
  "page.tsx": {
    names: ["getElementById", "querySelector"],
    why: "index.html holds the place to draw in, and the styles that must load first",
  },
  "parts/parts.tsx": { names: ["value"], why: "what somebody types is the browser's until they send it" },
  "session/conversation.tsx": { names: ["querySelectorAll"], why: "only the messages near the screen slide" },
  "session/hooks/untouched.ts": { names: ["value"], why: "a name somebody has begun to type is left alone" },
  "session/session_parts.ts": {
    names: ["closest", "querySelector", "querySelectorAll"],
    why: "a motion finds the parts it moves here",
  },
  "session/word_line.ts": { names: ["textContent"], why: "a word is written again only when its letters change" },
  "session/word_motions.ts": {
    names: ["querySelectorAll", "textContent"],
    why: "words on their way out are drawn by their motion alone, and slide the way their line reads",
  },
};

const HOLDERS = new Set(["Array", "Map", "Set", "WeakMap", "WeakSet", "WeakRef"]);
const RUNS_AT_ONCE = new Set([
  ...["every", "filter", "find", "findIndex", "findLast", "flatMap", "forEach", "map", "reduce", "some", "toSorted"],
]);
const KEEPS_ITS_OWN = new Set(["details", "dialog", "select", "audio", "video", "iframe"]);
const KEEPS_BY = new Set(["checked", "contentEditable", "defaultChecked", "popover", "popoverTarget"]);
const TICKED = new Set(["checkbox", "radio"]);
const SAYS_WHAT_IS_DRAWN = new Set([
  ...["checked", "className", "hidden", "id", "innerHTML", "innerText", "nodeValue", "open", "outerHTML", "outerText"],
  ...["selectedIndex", "textContent", "value"],
]);
const LOOKS_AT_WHAT_IS_DRAWN = new Set([
  ...["closest", "getAttribute", "getAttributeNames", "getElementById", "getElementsByClassName"],
  ...["getElementsByTagName", "hasAttribute", "matches", "querySelector", "querySelectorAll"],
]);
const SAYS_WHETHER_IT_SHOWS = new Set(["display", "visibility"]);
const WRITES = new Set(["add", "remove", "replace", "toggle"]);
const THE_BROWSERS = new Set([
  ...["CacheStorage", "CookieStore", "History", "IDBFactory", "Location", "Navigator", "Storage", "Window"],
]);
const DOCUMENT_KNOWS = new Set([
  ...["activeElement", "cookie", "hidden", "lastModified", "readyState", "referrer", "title", "URL", "visibilityState"],
]);
const REACHES_THE_BROWSER = new Set(["world/world.ts", "world/phone_connections.ts", "world/clock.ts"]);

const isListed = (table, name, page) => (table[page.path]?.names ?? []).includes(name);

const isAContainer = (value) =>
  isArrayLiteralExpression(value) ||
  isObjectLiteralExpression(value) ||
  (isNewExpression(value) && HOLDERS.has(value.expression.text));

const isLet = (declared) => (declared.parent.flags & NodeFlags.Const) === 0;

const isRunAtOnce = (fn) =>
  isCallExpression(fn.parent) && isMember(fn.parent.expression) && RUNS_AT_ONCE.has(memberOf(fn.parent.expression));

function outlives(user, owner) {
  if (user === owner || user === undefined) {
    return false;
  }
  return !isRunAtOnce(user) || outlives(around(user, isFunction), owner);
}

const isRemembered = (declared, page) => {
  const uses = namesOf(declared.name, page);
  const owner = around(declared, isFunction);
  const isCaught = uses.some((each) => outlives(around(each, isFunction), owner));
  if (!isCaught || isLet(declared)) {
    return isCaught;
  }
  const { initializer } = declared;
  return initializer !== undefined && isAContainer(bare(initializer)) && uses.some((each) => isChangedThere(each));
};

function isChangedThere(name) {
  const whole = around(name, (each) => !isMember(each));
  const held = isMember(name.parent) ? name.parent : name;
  const by = isCallExpression(whole) ? changedByCall(whole) : null;
  return isChanged(held) || (by !== null && rootOf(by) === name);
}

const isKeptOutside = (node, page) =>
  isVariableDeclaration(node) &&
  isIdentifier(node.name) &&
  !(page.isIn("core/", "wire/") || isAtTheTop(node)) &&
  !isListed(KEPT_OUTSIDE, node.name.text, page) &&
  isRemembered(node, page);

const isExported = (node) =>
  (node.modifiers ?? []).some(({ kind }) => kind === SyntaxKind.ExportKeyword) ||
  (isVariableDeclaration(node) && isExported(node.parent.parent));

const isNothing = ({ flags }) => (flags & (TypeFlags.Void | TypeFlags.Undefined | TypeFlags.Never)) !== 0;

const onlyDoes = (type, page) =>
  page.fieldsOf(type).every(([, field]) => page.answersOf(field).some((answer) => isNothing(answer)));

const isNothingOrAStop = (type, page) =>
  page.partsOf(type).every((part) => {
    const isAnObject = part.isObjectType() && page.answersOf(part).length === 0;
    return isNothing(part) || (isAnObject ? onlyDoes(part, page) : page.answersOf(part).length > 0);
  });

function givesSomething(type, page) {
  const answers = page.answersOf(type);
  if (answers.length > 0) {
    return answers.some((answer) => !isNothingOrAStop(answer, page));
  }
  return type.isObjectType() && page.fieldsOf(type).some(([, field]) => givesSomething(field, page));
}

function asksOffered(node) {
  if (isPropertySignatureDeclaration(node)) {
    const offers = around(node, isInterfaceDeclaration);
    return offers !== undefined && offers === node.parent && offers.name.text === "World" ? node.name.text : null;
  }
  const isOffered =
    (isFunctionDeclaration(node) || isVariableDeclaration(node)) && isAtTheTop(node) && isExported(node);
  return isOffered && node.name !== undefined && isIdentifier(node.name) ? node.name.text : null;
}

function isRemembering(node, page) {
  const name = page.isIn("world/") ? asksOffered(node) : null;
  if (name === null || isListed(GIVEN_BACK, name, page)) {
    return false;
  }
  const type = page.typeOf(node.name);
  return (isPropertySignatureDeclaration(node) && page.answersOf(type).length === 0) || givesSomething(type, page);
}

const isAnElement = (type, page) => type !== undefined && page.partsOf(type).some((part) => page.has(part, "nodeType"));

const isAClassList = (node, page) =>
  isMember(node) && memberOf(node) === "classList" && isAnElement(page.typeOf(node.expression), page);

const isAskedForItsStyle = (node) =>
  SAYS_WHETHER_IT_SHOWS.has(memberOf(node)) && nameCalled(bare(node.expression)) === "getComputedStyle";

const isAsked = (node, name) =>
  LOOKS_AT_WHAT_IS_DRAWN.has(name) ||
  (!isChanged(node) && (SAYS_WHAT_IS_DRAWN.has(name) || /^aria[A-Z]/.test(name ?? "")));

function readsAsDrawn(node, page) {
  if (!isMember(node) || isInAType(node)) {
    return null;
  }
  const name = memberOf(node);
  if (isAClassList(node, page)) {
    const does = isMember(node.parent) ? memberOf(node.parent) : null;
    return WRITES.has(does) ? null : name;
  }
  if (isAskedForItsStyle(node)) {
    return name;
  }
  return isAsked(node, name) && isAnElement(page.typeOf(node.expression), page) ? name : null;
}

const isTold = (node, page) => {
  const told = around(node, isCallExpression);
  return told !== undefined && page.typeOf(bare(told.expression))?.getAliasSymbol()?.name === "Reports";
};

const isReadAsDrawn = (node, page) => {
  const name = page.isIn("core/", "wire/") ? null : readsAsDrawn(node, page);
  return name !== null && !isListed(READ_AS_DRAWN, name, page) && !(name === "value" && isTold(node, page));
};

const isPlain = (type, page) =>
  page
    .partsOf(type)
    .some((part) => !(part.isObjectType() || part.isIntersectionType() || page.isGeneric(part) || isNull(part)));

const isNull = ({ flags }) => (flags & (TypeFlags.Null | TypeFlags.Undefined)) !== 0;

const isComparedWithNothing = (node) =>
  isBinaryExpression(node.parent) &&
  isEqualTo(node.parent) &&
  [node.parent.left, node.parent.right].some(({ kind }) => kind === SyntaxKind.NullKeyword);

const leavesAtOnce = ({ parent }) => {
  const test = parent.parent;
  return (
    isIfStatement(test) &&
    parent.operatorToken.kind === SyntaxKind.EqualsEqualsEqualsToken &&
    [test.thenStatement, ...within(test.thenStatement)].some(({ kind }) => kind === SyntaxKind.ReturnStatement)
  );
};

const isNeverLetGo = ({ parent }) =>
  !(isVariableDeclaration(parent) && isArrayBindingPattern(parent.name) && parent.name.elements.length > 1);

function isAMemory(call, page) {
  if (nameCalled(call) === "useKeptUntilGone") {
    return isNeverLetGo(call);
  }
  if (nameCalled(call) !== "useLastShown") {
    return false;
  }
  if (call.arguments.some((each) => isPlain(page.typeOf(each), page))) {
    return true;
  }
  const { parent } = call;
  if (!(isVariableDeclaration(parent) && isIdentifier(parent.name))) {
    return true;
  }
  return namesOf(parent.name, page).some((each) => isComparedWithNothing(each) && !leavesAtOnce(each));
}

const nameOfTheBrowsers = (type, page) =>
  page
    .partsOf(type)
    .flatMap((part) => (part.isIntersectionType() ? part.getTypes() : [part]))
    .some((part) => THE_BROWSERS.has(part.getSymbol()?.name));

function isTheBrowsers(node, page) {
  if (!isPropertyAccessExpression(node) || isInAType(node) || REACHES_THE_BROWSER.has(page.path)) {
    return false;
  }
  const isOfDocument = page.partsOf(page.typeOf(node.expression)).some((part) => part.getSymbol()?.name === "Document");
  return (isOfDocument && DOCUMENT_KNOWS.has(node.name.text)) || nameOfTheBrowsers(page.typeOf(node), page);
}

function isKeptByTheBrowser(node, page) {
  if (node.kind === SyntaxKind.JsxOpeningElement || node.kind === SyntaxKind.JsxSelfClosingElement) {
    return KEEPS_ITS_OWN.has(page.text(node.tagName));
  }
  if (isJsxSpreadAttribute(node)) {
    return page.text(node.parent.parent.tagName) === "input";
  }
  if (!isJsxAttribute(node)) {
    return false;
  }
  const { text } = node.name;
  const told = node.initializer;
  return KEEPS_BY.has(text) || (text === "type" && told !== undefined && isWords(told) && TICKED.has(told.text));
}

export const knows = [
  {
    id: "state.caught",
    says: "This function goes on knowing something that core/ doesn't. Keep it in core/, and report what happened. If it is about a connection, or only motion needs it, name it in KEPT_OUTSIDE of lint/page/knows.mjs, with why",
    finds: (node, page) => isKeptOutside(node, page),
  },
  {
    id: "state.told-by-world",
    says: "world/ gives back a fact here, and a view that asks for it goes round core/. Tell core/ by a happening. If the browser alone can say it, name it in GIVEN_BACK of lint/page/knows.mjs, with why",
    finds: (node, page) => isRemembering(node, page),
  },
  {
    id: "state.browser",
    says: "The browser would keep here what is open or ticked, where core/ can't see it. Draw it from core/ with a button, as parts/rows.tsx and Switch do",
    finds: (node, page) => isKeptByTheBrowser(node, page),
  },
  {
    id: "state.drawn",
    says: "This reads what is drawn to learn what is so. Ask core/ for it with a function whose name says Shown. If a motion needs it, name it in READ_AS_DRAWN of lint/page/knows.mjs, with why",
    finds: (node, page) => isReadAsDrawn(node, page),
  },
  {
    id: "state.ever",
    says: "This hook keeps what is leaving in sight, and here it remembers that something was ever there. Hand it a record from core/ and draw that, or keep the fact in core/",
    finds: (node, page) => isCallExpression(node) && isAMemory(node, page),
  },
  {
    id: "state.window",
    says: "This reaches the browser round world/, which alone asks it. Ask for what is needed through world/world.ts",
    finds: (node, page) => isTheBrowsers(node, page),
  },
];
