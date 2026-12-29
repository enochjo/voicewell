import {
  isArrayLiteralExpression,
  isCallExpression,
  isIdentifier,
  isNewExpression,
  isObjectLiteralExpression,
  isPropertyAccessExpression,
  isPropertyAssignment,
  isStringLiteral,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { around, bare, isChanged, isFunction, isInAType, isMember, memberOf } from "./reading.mjs";
import { changedByCall } from "./state.mjs";

const GIVEN_NOTHING = new Set([
  ...["Array", "ArrayBuffer", "Boolean", "DataView", "Error", "Infinity", "Int16Array", "Intl", "JSON", "Map", "Math"],
  ...["NaN", "Number", "Object", "Set", "String", "Symbol", "URL", "URLSearchParams", "undefined"],
]);
const OURS = new Set(["en", "en-US"]);
export const SURE = new Set([
  ...["abs", "ceil", "exp", "floor", "hypot", "log", "max", "min", "pow", "round", "sign", "sqrt", "trunc"],
]);

const isRead = (node) => {
  const { parent } = node;
  const isAName =
    (parent.name === node && !("initializer" in parent && parent.initializer === node)) || parent.propertyName === node;
  return !(isAName || isInAType(node));
};

const isRunHere = (fn) => fn !== undefined && isCallExpression(fn.parent) && isMember(fn.parent.expression);

const ownerOf = (node) => {
  const fn = around(node, isFunction);
  return isRunHere(fn) ? ownerOf(fn) : fn;
};

const isFresh = (node, page) => {
  if (isNewExpression(node) || isArrayLiteralExpression(node)) {
    return true;
  }
  const declared = isIdentifier(node) ? page.declarationOf(node) : undefined;
  if (declared === undefined || !isVariableDeclaration(declared) || ownerOf(declared) !== ownerOf(node)) {
    return false;
  }
  const begun = declared.initializer === undefined ? undefined : bare(declared.initializer);
  return begun !== undefined && (isNewExpression(begun) || isArrayLiteralExpression(begun));
};

export const core = [
  {
    id: "core.pure",
    says: "core/ answers from what it is handed alone, so that every order of events can be tried without a browser. Hand this in through a happening, or ask world/ for it with an effect",
    finds: (node, page) =>
      page.isIn("core/") && isIdentifier(node) && isRead(node) && page.isGlobal(node) && !GIVEN_NOTHING.has(node.text),
  },
  {
    id: "core.chance",
    says: "core/ gives the same answer every time. Hand in what chance settles through a happening, as start_tapped does with its key",
    finds: (node, page) =>
      page.isIn("core/") &&
      isIdentifier(node) &&
      node.text === "Math" &&
      isRead(node) &&
      !(isPropertyAccessExpression(node.parent) && SURE.has(node.parent.name.text)),
  },
  {
    id: "core.where",
    says: "This answers differently on each phone, by its language or time zone. Name the page's own, en-US, and hand the time zone in",
    finds: (node, page) =>
      page.isIn("core/") &&
      !isInAType(node) &&
      ((isMember(node) && /^(?:toLocale\w*|localeCompare)$/.test(memberOf(node) ?? "")) ||
        (isIdentifier(node) && node.text === "Intl" && isRead(node) && !namesWhere(node.parent.parent, page))),
  },
  {
    id: "core.changes",
    says: "This may change what core/ was handed, behind the back of whoever holds it. Give back a changed copy",
    finds: (node, page) => {
      if (!page.isIn("core/")) {
        return false;
      }
      if (isMember(node) && isChanged(node)) {
        return !isFresh(bare(node.expression), page);
      }
      const by = changedByCall(node);
      return by !== null && !isFresh(by, page);
    },
  },
];

function namesWhere(makes, page) {
  if (!isNewExpression(makes) || page.text(makes.expression.expression ?? makes) !== "Intl") {
    return false;
  }
  const [language, options] = makes.arguments ?? [];
  const isNamed = language !== undefined && isStringLiteral(language) && OURS.has(language.text);
  return isNamed && (makes.expression.name.text !== "DateTimeFormat" || namesTimeZone(options, page));
}

function namesTimeZone(options, page) {
  return (
    options !== undefined &&
    isObjectLiteralExpression(options) &&
    options.properties.some((each) => page.text(each.name ?? each) === "timeZone" && !isUndefined(each, page))
  );
}

const isUndefined = (field, page) => isPropertyAssignment(field) && page.text(field.initializer) === "undefined";
