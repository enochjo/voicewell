import {
  isCallExpression,
  isJsxAttribute,
  isJsxExpression,
  isTemplateExpression,
  isTemplateSpan,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { isANumber, spelt } from "./figures.mjs";
import { bare, eitherOf, isMember, isWords, nameCalled } from "./reading.mjs";
import { begunAs } from "./shown.mjs";
import { isSaid } from "./words.mjs";

const COUNTS = "core/counted.ts";

const isWrittenOut = (node, page) =>
  eitherOf(begunAs(node, page)).every((each) => isWords(each) || isTemplateExpression(each));

const isNoWords = (node, page) =>
  nameCalled(begunAs(node, page)) === "figure" ||
  page
    .partsOf(page.typeOf(node))
    .some((part) =>
      part.isStringLiteralType()
        ? !isWrittenOut(node, page)
        : (part.flags & TypeFlags.String) === 0 && !page.isNamed(part),
    );

const isATimes = (call, page) => {
  const callee = bare(call.expression);
  return (
    isMember(callee) &&
    page.partsOf(page.typeOf(callee.expression)).some((part) => part.getSymbol()?.name === "DateTimeFormat")
  );
};

const isOnlyANumber = (node, page) =>
  page
    .partsOf(page.typeOf(node))
    .filter((part) => !page.isNothing(part))
    .every(({ flags }) => (flags & TypeFlags.NumberLike) !== 0) && isANumber(node, page);

function isSaidRaw(node, page) {
  if (isTemplateSpan(node)) {
    return page.isIn("core/") && isSaid(node.parent, page) && isNoWords(node.expression, page);
  }
  if (isJsxExpression(node)) {
    return node.expression !== undefined && !isJsxAttribute(node.parent) && isOnlyANumber(node.expression, page);
  }
  return (
    page.isIn("core/") &&
    isCallExpression(node) &&
    !(page.isOurCall(node) || isATimes(node, page)) &&
    spelt(node).some((each) => isANumber(each, page))
  );
}

export const sentences = [
  {
    id: "words.raw",
    says: "A person would read this as null, true, a word of the code, 1 minutes or 0.333. In a sentence stand only words, Money, a name somebody made, and counted() of core/counted.ts, which rounds a number and says one or many. Say each other case in words of its own",
    finds: (node, page) => page.path !== COUNTS && !page.isIn("wire/") && isSaidRaw(node, page),
  },
];
