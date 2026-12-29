import { isVariableDeclaration } from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { isATuple } from "./ids.mjs";
import { isFunction, returnsOf } from "./reading.mjs";

const SAYS_ONE = TypeFlags.Null | TypeFlags.StringLiteral;
const ANYTHING = TypeFlags.Any | TypeFlags.Unknown | TypeFlags.TypeParameter;

const spelt = (part, page) => (part.isLiteralType() ? JSON.stringify(part.value) : page.nameOfPlain(part));

function neverGiven(fn, page) {
  const returns = isFunction(fn) && fn.type !== undefined && fn.body !== undefined ? returnsOf(fn) : [];
  const gives = returns.flatMap((each) => page.partsOf(page.typeOf(each)));
  if (gives.length === 0 || gives.some(({ flags }) => (flags & ANYTHING) !== 0)) {
    return [];
  }
  const given = new Set(gives.map((part) => spelt(part, page)));
  const isAnyText = gives.some(({ flags }) => (flags & TypeFlags.String) !== 0);
  return page
    .partsOf(page.typeOf(fn.type))
    .filter(({ flags }) => (flags & (isAnyText ? TypeFlags.Null : SAYS_ONE)) !== 0)
    .map((part) => spelt(part, page))
    .filter((word) => page.text(fn.type).includes(word) && !given.has(word));
}

const isNamed = (fn) => fn.name !== undefined || isVariableDeclaration(fn.parent);

const givesATuple = (fn, page) =>
  isFunction(fn) &&
  isNamed(fn) &&
  page.partsOf(page.answerOf(fn)).some((part) => isATuple(part) && page.argumentsOf(part).length > 1);

export const gives = [
  {
    id: "answers.never-given",
    says: (node, page) =>
      `This says it may give ${neverGiven(node, page).join(" or ")}, and never does, so every caller handles what can't come. Take it out of the type, and out of the callers`,
    finds: (node, page) => page.path !== "" && !page.isIn("wire/") && neverGiven(node, page).length > 0,
  },
  {
    id: "answers.nameless",
    says: "Only the order says which part is which, so a caller can swap them. Give back an object whose fields are named",
    finds: (node, page) => page.path !== "" && givesATuple(node, page),
  },
];
