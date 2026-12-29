import {
  isBinaryExpression,
  isBindingElement,
  isBlock,
  isCallExpression,
  isExpressionStatement,
  isIdentifier,
  isInterfaceDeclaration,
  isJsxAttribute,
  isJsxElement,
  isJsxExpression,
  isJsxOpeningElement,
  isJsxSelfClosingElement,
  isJsxSpreadAttribute,
  isJsxText,
  isObjectLiteralExpression,
  isPropertyAccessExpression,
  isPropertyAssignment,
  isPropertySignatureDeclaration,
  isReturnStatement,
  isSpreadAssignment,
  isSpreadElement,
  isTypeAliasDeclaration,
  isTypeReferenceNode,
  isVariableDeclaration,
  isVariableStatement,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { excepted } from "./excepted.mjs";
import {
  around,
  bare,
  isAtTheTop,
  isChanged,
  isFunction,
  isWords,
  nameCalled,
  namesOf,
  returnsOf,
  within,
} from "./reading.mjs";

const GIVES_NOTHING = TypeFlags.Void | TypeFlags.Undefined | TypeFlags.Never | TypeFlags.Any;
const HAPPENINGS = "core/happening.ts";
const BUTTONS = excepted("BUTTONS of lint/page/layers.mjs", {
  "account/account.tsx Balance": "it is the Account's own mark at the top of Start, and shows the Credits left",
  "session/conversation.tsx NamingCircle": "it is a Voice's circle, which is tapped to name the Voice",
  "session/menu.tsx MenuTab": "it is the tab that the Menu is pulled out by",
  "session/naming_card.tsx NamingCard": "a whole line is the switch, words and all",
  "session/start_up.tsx Foot": "it grows out of the loading bar as the session is ready",
  "session/start_up.tsx WhileFilling": "it stands in the line that says how far the session has got",
  "session/veil.tsx Veil": "the whole darkened page is what is tapped",
  "session/words.tsx ShowsOriginal": "it is a mark at the end of a caption's words",
});

const isTag = (node) => isJsxOpeningElement(node) || isJsxSelfClosingElement(node);

const nameOf = (fn) => fn.name?.text ?? (isVariableDeclaration(fn.parent) ? (fn.parent.name.text ?? null) : null);

const isAComponent = (node) => isFunction(node) && /^[A-Z]/.test(nameOf(node) ?? "");

function inputsOf(fn) {
  return fn.parameters.flatMap(({ name }) =>
    isIdentifier(name)
      ? [name]
      : [...within(name)].filter(
          (each) => isIdentifier(each) && isBindingElement(each.parent) && each.parent.name === each,
        ),
  );
}

const isSameName = ({ name, initializer }, given) =>
  initializer !== undefined && given !== undefined && isIdentifier(name) && bare(given).text === name.text;

const isGiven = ([step, last]) => isVariableStatement(step) && last !== undefined && isReturnStatement(last);

function stepIn(statements) {
  if (statements.length === 2 && isGiven(statements)) {
    const [named] = statements[0].declarationList.declarations;
    return isSameName(named, statements[1].expression) ? named.initializer : undefined;
  }
  const [step, ...rest] = statements;
  const isOne = step !== undefined && rest.length === 0 && (isReturnStatement(step) || isExpressionStatement(step));
  return isOne ? step.expression : undefined;
}

function onlyStepOf({ body }) {
  const step = body !== undefined && isBlock(body) ? stepIn(body.statements) : body;
  return step === undefined ? null : bare(step);
}

function isAnInput(node, names) {
  const value = bare(node);
  if (isJsxExpression(value) || isSpreadElement(value)) {
    return value.expression !== undefined && isAnInput(value.expression, names);
  }
  return isIdentifier(value) && names.has(value.text);
}

const isToldAnInput = (attribute, names) =>
  isJsxSpreadAttribute(attribute)
    ? isAnInput(attribute.expression, names)
    : attribute.initializer !== undefined && isAnInput(attribute.initializer, names);

const isBlank = (node) => isJsxText(node) && node.text.trim() === "";

function onlyDraws(step, names, page) {
  const tag = isJsxElement(step) ? step.openingElement : step;
  return (
    isTag(tag) &&
    page.sourceOf(tag.tagName) !== null &&
    tag.attributes.properties.every((each) => isToldAnInput(each, names)) &&
    (step.children ?? []).every((each) => isBlank(each) || isAnInput(each, names))
  );
}

const isATypeAgain = (node, page) =>
  isTypeAliasDeclaration(node) &&
  isTypeReferenceNode(node.type) &&
  node.type.typeArguments === undefined &&
  page.sourceOf(node.type.typeName) !== null;

function onlyPassesOn(node, page) {
  if (isVariableDeclaration(node)) {
    const value = node.initializer === undefined ? undefined : bare(node.initializer);
    const isNamedAgain = value !== undefined && isIdentifier(value) && page.sourceOf(value) !== null;
    return isAtTheTop(node) && isNamedAgain && page.answersOf(page.typeOf(value)).length > 0;
  }
  const step = isFunction(node) && nameOf(node) !== null ? onlyStepOf(node) : null;
  if (step === null) {
    return false;
  }
  const names = new Set(inputsOf(node).map(({ text }) => text));
  const isACall = isCallExpression(step) && step.arguments.length > 0 && page.isOurCall(step);
  return isACall ? step.arguments.every((each) => isAnInput(each, names)) : onlyDraws(step, names, page);
}

function toldTo(use) {
  const attribute = isJsxExpression(use.parent) ? use.parent.parent : undefined;
  return attribute !== undefined && isJsxAttribute(attribute) ? attribute : null;
}

function isOnlyHandedOn(input, fn, page) {
  const tops = returnsOf(fn).map((each) => bare(each).openingElement ?? bare(each));
  const told = namesOf(input, page).map(toldTo);
  const tags = told.map((each) => each?.parent.parent);
  const isAllTold = told.length > 0 && told.every((each) => each !== null);
  const isToOurs = isAllTold && tags.every((tag) => page.sourceOf(tag.tagName) !== null && !tops.includes(tag));
  return isToOurs && new Set(tags.map((tag) => page.text(tag.tagName))).size === 1;
}

const propsOf = (fn) =>
  fn.parameters.flatMap(({ name }) => name.elements ?? []).flatMap(({ name }) => (isIdentifier(name) ? [name] : []));

const isDrilled = (node, page) =>
  isIdentifier(node) &&
  isBindingElement(node.parent) &&
  isAComponent(around(node, isFunction) ?? node) &&
  propsOf(around(node, isFunction)).includes(node) &&
  isOnlyHandedOn(node, around(node, isFunction), page);

const read = (page) => page.noted("fields read", () => new Set());

const reported = (page) => page.noted("happenings reported", () => new Set());

const placeOf = (declared) => `${declared.path}:${declared.resolve()?.pos}`;

function noteRead(field, page) {
  for (const declared of field?.declarations ?? []) {
    if (declared.path.includes("/phone_page/")) {
      read(page).add(placeOf(declared));
    }
  }
}

const fieldsNamed = (type, name, page) => page.partsOf(type).map((part) => page.fieldIn(part, name));

function fieldsReadBy(node, page) {
  if (isPropertyAccessExpression(node)) {
    return [page.symbolOf(node.name)];
  }
  if (isBindingElement(node)) {
    const name = (node.propertyName ?? node.name)?.text;
    return name === undefined ? [] : fieldsNamed(page.typeOf(node.parent), name, page);
  }
  if (isBinaryExpression(node) && isChanged(node.left) && isObjectLiteralExpression(bare(node.left))) {
    return bare(node.left).properties.flatMap(({ name }) =>
      fieldsNamed(page.typeOf(node.right), page.text(name), page),
    );
  }
  return isJsxSpreadAttribute(node) && page.sourceOf(node.parent.parent.tagName) === null
    ? page.partsOf(page.typeOf(node.expression)).flatMap((part) => page.fieldsOf(part).map(([field]) => field))
    : [];
}

const handedOnAs = (page) => page.noted("fields spread", () => new Map());

const placesOf = (field) =>
  (field?.declarations ?? []).filter(({ path }) => path.includes("/phone_page/")).map(placeOf);

function noteSpread(spread, page) {
  const meant = page.meantBy(spread.parent) ?? page.typeOf(spread.expression);
  for (const [field] of page.partsOf(page.typeOf(spread.expression)).flatMap((part) => page.fieldsOf(part))) {
    const becomes = fieldsNamed(meant, field.name, page).flatMap(placesOf);
    for (const place of placesOf(field)) {
      handedOnAs(page).set(place, [...(handedOnAs(page).get(place) ?? []), ...becomes]);
    }
  }
}

const isReadAt = (place, page, seen = new Set()) =>
  read(page).has(place) ||
  (handedOnAs(page).get(place) ?? []).some(
    (each) => !seen.has(each) && isReadAt(each, page, new Set([...seen, place, each])),
  );

function noteReads(node, page) {
  if (isSpreadAssignment(node)) {
    noteSpread(node, page);
  }
  for (const field of fieldsReadBy(node, page)) {
    noteRead(field, page);
  }
}

const made = (page) => page.noted("kinds made", () => new Set());

function noteMade(node, page) {
  if (page.isIn("core/") && isPropertyAssignment(node) && page.text(node.name) === "kind") {
    made(page).add(bare(node.initializer).text);
  }
}

const EFFECTS = new Set(["core/effect.ts", "core/kept.ts"]);

const isUnmade = (node, page) =>
  EFFECTS.has(page.path) &&
  isPropertySignatureDeclaration(node) &&
  page.text(node.name) === "kind" &&
  page.partsOf(page.typeOf(node.type)).some((part) => !made(page).has(part.value));

function noteReported(node, page) {
  if (!(isPropertyAssignment(node) && page.text(node.name) === "kind" && isObjectLiteralExpression(node.parent))) {
    return;
  }
  const meant = page.meantBy(node.parent);
  const declared = page.partsOf(meant).flatMap((part) => page.fieldIn(part, "kind")?.declarations ?? []);
  const said = bare(node.initializer);
  if (isWords(said) && declared.some(({ path }) => path.endsWith(HAPPENINGS))) {
    reported(page).add(said.text);
  }
}

export const READ_BY_OTHERS = excepted("READ_BY_OTHERS of lint/page/layers.mjs", {
  "core/machine.ts": "a record there is only a shape to hold two types against each other",
  "world/google_button.ts": "Google's script reads what it is told there",
});

const isATable = (field) =>
  /(?:LeadsTo|Holds)$/.test(around(field, isInterfaceDeclaration)?.name.text ?? "") || !isIdentifier(field.name);

const isUnread = (node, page) =>
  isPropertySignatureDeclaration(node) &&
  !(page.isIn("wire/") || isATable(node) || node.name.text === "kind") &&
  !(isReadAt(`${page.whole}:${node.pos}`, page) || READ_BY_OTHERS.lets(page.path));

const isARefUnread = (node, page) =>
  isVariableDeclaration(node) &&
  isIdentifier(node.name) &&
  node.initializer !== undefined &&
  nameCalled(bare(node.initializer)) === "useRef" &&
  namesOf(node.name, page).every((each) => toldTo(each)?.name.text === "ref" && !isOurs(toldTo(each), page));

const isOurs = (attribute, page) => page.sourceOf(attribute.parent.parent.tagName) !== null;

const isForNothing = (node, page) => {
  const call = isExpressionStatement(node) ? bare(node.expression) : null;
  return (
    call !== null &&
    isCallExpression(call) &&
    page.sourceOf(bare(call.expression))?.startsWith("core/") === true &&
    page.partsOf(page.typeOf(call)).every(({ flags }) => (flags & GIVES_NOTHING) === 0)
  );
};

const isUnreported = (node, page) =>
  page.path === HAPPENINGS &&
  isPropertySignatureDeclaration(node) &&
  page.text(node.name) === "kind" &&
  page.partsOf(page.typeOf(node.type)).some((part) => !reported(page).has(part.value));

const isAText = (type, page) =>
  type !== undefined &&
  page
    .partsOf(type)
    .some((part) => (part.flags & (TypeFlags.StringLike | TypeFlags.NumberLike)) !== 0 || page.isToShow(part));

export function saysSomething(node, page) {
  if (isJsxText(node)) {
    return node.text.trim() !== "";
  }
  if (isJsxElement(node)) {
    return node.children.some((each) => saysSomething(each, page));
  }
  const value = isJsxExpression(node) && node.expression !== undefined ? bare(node.expression) : undefined;
  return value !== undefined && (isAText(page.typeOf(value), page) || value.text === "children");
}

function isNamed(tag, page) {
  const isLabelled = tag.attributes.properties.some(
    (each) => isJsxAttribute(each) && /^aria-label(?:ledby)?$/.test(page.text(each.name)),
  );
  return isLabelled || (isJsxOpeningElement(tag) && saysSomething(tag.parent, page));
}

const isDressed = (tag, page) =>
  tag.attributes.properties.some((each) => isJsxAttribute(each) && page.text(each.name) === "className");

const isToldToBeOne = (each, page) =>
  isJsxAttribute(each) &&
  ((page.text(each.name) === "role" && each.initializer?.text === "button") ||
    (page.text(each.name) === "type" && /^(?:button|image|reset|submit)$/.test(each.initializer?.text ?? "")));

const isAButton = (node, page) =>
  isTag(node) &&
  (/^(?:a|button)$/.test(page.text(node.tagName)) ||
    (/^[a-z]/.test(page.text(node.tagName)) && node.attributes.properties.some((each) => isToldToBeOne(each, page))));

const isAField = (node, page) => isTag(node) && page.text(node.tagName) === "input";

export function componentAround(node, page) {
  const fn = around(node, isAComponent);
  return `${page.path} ${fn === undefined ? "" : nameOf(fn)}`;
}

export const layers = [
  {
    id: "layers.passes-on",
    says: "This only calls another with what it was handed, or names a type again, so a reader learns two names for one thing. Use that one, and take this out",
    finds: (node, page) => !page.isIn("wire/") && (isATypeAgain(node, page) || onlyPassesOn(node, page)),
  },
  {
    id: "layers.handed-on",
    says: "This part is handed something only to hand it on, so a change to it touches every part in between. Let the one that uses it ask core/ through usePage, or hand it in as a child already drawn",
    finds: (node, page) => isDrilled(node, page),
  },
  {
    id: "layers.unread",
    says: "Nothing reads this. If a view now works out for itself what it says, read it from here again. If nobody needs to know it, take it out, and what works it out",
    notes: (node, page) => noteReads(node, page),
    finds: (node, page) => isUnread(node, page) || isARefUnread(node, page),
  },
  {
    id: "layers.for-nothing",
    says: "core/ only answers, and this drops the answer, so the call does nothing. Use what it gives, or take the call out",
    finds: (node, page) => isForNothing(node, page),
  },
  {
    id: "layers.unmade",
    says: "world/ carries out this effect, and nothing in core/ ever gives it. Take it out, and what carries it out",
    notes: (node, page) => noteMade(node, page),
    finds: (node, page) => isUnmade(node, page),
  },
  {
    id: "layers.unreported",
    says: "core/ handles this happening, and nothing ever reports it. Take it and its handler out",
    notes: (node, page) => noteReported(node, page),
    finds: (node, page) => isUnreported(node, page),
  },
  {
    id: "parts.button",
    says: "Buttons and links are drawn by parts/, so that all of them look and answer alike. Use MainButton, QuietButton, DangerButton or Choice. If this one is like no other, draw it in a part of its own, and name that in BUTTONS of lint/page/layers.mjs, with why. What is named there may draw one button",
    finds: (node, page) =>
      isAButton(node, page) && !page.isIn("parts/") && !BUTTONS.letsOnce(componentAround(node, page), node.pos),
  },
  {
    id: "parts.bare",
    says: "This button or field has no look, or nothing that says aloud what it is for. Give it a class, and words or an aria-label",
    finds: (node, page) =>
      (isAButton(node, page) || isAField(node, page)) && !(isDressed(node, page) && isNamed(node, page)),
  },
];
