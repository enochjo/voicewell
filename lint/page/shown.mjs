import {
  isBinaryExpression,
  isCallExpression,
  isCaseClause,
  isIdentifier,
  isInterfaceDeclaration,
  isPropertySignatureDeclaration,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { bare, isEqualTo, isMember, isWords, memberOf, nameCalled } from "./reading.mjs";

const LOOKS_AMONG = new Set(["has", "includes", "indexOf"]);

const isAnyText = (type, page) =>
  page.partsOf(type).some(({ flags }) => (flags & TypeFlags.String) !== 0) &&
  page.partsOf(type).every((part) => (part.flags & (TypeFlags.String | TypeFlags.Null | TypeFlags.Undefined)) !== 0);

function isOurText(node, page) {
  if (isMember(node)) {
    return page.isOurField(page.typeOf(node.expression), memberOf(node) ?? "") && isAnyText(page.typeOf(node), page);
  }
  if (isCallExpression(node)) {
    return nameCalled(node) !== null && page.isOurCall(node) && isAnyText(page.typeOf(node), page);
  }
  return isIdentifier(node) && !page.isGlobal(node) && isAnyText(page.typeOf(node), page);
}

const isAWord = (node) => isWords(node) && /\p{L}/u.test(node.text);

function asksOfText(node, page) {
  if (isBinaryExpression(node) && isEqualTo(node)) {
    const sides = [bare(node.left), bare(node.right)];
    return sides.some(isAWord) && sides.some((each) => isOurText(each, page));
  }
  if (isCaseClause(node)) {
    return isAWord(bare(node.expression)) && isOurText(bare(node.parent.parent.expression), page);
  }
  const callee = isCallExpression(node) ? bare(node.expression) : null;
  if (callee === null || !isMember(callee) || !LOOKS_AMONG.has(memberOf(callee))) {
    return false;
  }
  const { elements } = bare(callee.expression);
  return (
    (elements ?? []).some((each) => isAWord(bare(each))) && node.arguments.some((each) => isOurText(bare(each), page))
  );
}

const reached = (page) => page.noted("reached from the page", () => new Set());

const placeOf = (declared) => `${declared.path}:${declared.resolve()?.pos}`;

const partsWithin = (type, page) =>
  page
    .partsOf(type)
    .flatMap((part) => (part.isIntersectionType() ? part.getTypes() : [part]))
    .flatMap((part) => [part, ...page.argumentsOf(part).flatMap((each) => partsWithin(each, page))]);

function reach(type, page, known) {
  for (const part of partsWithin(type, page).filter((each) => each.isObjectType())) {
    for (const [{ declarations }, field] of page.fieldsOf(part)) {
      const [declared] = declarations;
      if (declared?.path.includes("/phone_page/") && !known.has(placeOf(declared))) {
        known.add(placeOf(declared));
        reach(field, page, known);
      }
    }
  }
}

const isDrawnOnly = (node, page) => {
  const [declared] = page
    .partsOf(page.typeOf(node))
    .flatMap((part) => [part, ...page.argumentsOf(part)])
    .map((part) => part.getSymbol())
    .filter((symbol) => symbol?.name.endsWith("Shown") && symbol.declarations[0]?.path.includes("/core/"));
  return declared !== undefined;
};

export const shown = [
  {
    id: "words.any",
    says: "This asks a word of what may be any text, perhaps text for a person, so a new wording or a slip changes what happens. Ask a kind, or give the few words there are a type",
    finds: (node, page) => !page.isIn("wire/") && asksOfText(node, page),
  },
  {
    id: "records.shown-kept",
    says: "What a function of core/ shows is worked out afresh each time, and here it is kept as what is so. Keep the facts it is worked out from",
    notes: (node, page) => {
      if (page.path === "core/held.ts" && isInterfaceDeclaration(node) && node.name.text === "WholePage") {
        reach(page.typeOf(node), page, reached(page));
      }
    },
    finds: (node, page) =>
      page.isIn("core/") &&
      isPropertySignatureDeclaration(node) &&
      isDrawnOnly(node, page) &&
      reached(page).has(`${page.whole}:${node.pos}`),
  },
];
