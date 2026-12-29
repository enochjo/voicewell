import { SyntaxKind } from "typescript/unstable/ast";
import {
  isAsExpression,
  isCallExpression,
  isComputedPropertyName,
  isExpression,
  isFunctionDeclaration,
  isIdentifier,
  isMethodDeclaration,
  isModuleDeclaration,
  isNewExpression,
  isNonNullExpression,
  isObjectLiteralExpression,
  isPropertyAccessExpression,
  isSpreadAssignment,
  isTypePredicateNode,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { SymbolFlags, TypeFlags } from "typescript/unstable/sync";
import { excepted } from "./excepted.mjs";
import { around, isInAType, namedAround } from "./reading.mjs";

const TRUSTED_GUARDS = excepted("TRUSTED_GUARDS of lint/page/lies.mjs", {
  "wire/read.ts": { names: ["OneOf", "oneOf"], why: "it checks every field of what it reads" },
  "core/machine.ts": {
    names: ["machine", "isAt", "isMade", "isPart"],
    why: "it compares the very kind it names, or looks for the mark only a machine puts there",
  },
  "core/front_desk.ts isAskedOf": "it looks the ask up among the handlers it is for",
  "core/signing_in.ts isSignedIn": "it compares the very kind it leaves out",
  "core/whole_page.ts isOf": "it looks the happening up among the handlers it is for",
});
const TRUSTED_DECLARATIONS = excepted("TRUSTED_DECLARATIONS of lint/page/lies.mjs", {
  "wire/read.ts NAMED": "NAMED marks a type alone, and is never there while the page runs",
  "world/google_button.ts google": "Google's script puts google on the page, and publishes no types",
  "world/recorder_worklet.ts": {
    names: ["AudioWorkletProcessor", "registerProcessor"],
    why: "TypeScript's own types leave out what a worklet is given",
  },
});
const COPIES_ANY = excepted("COPIES_ANY of lint/page/lies.mjs", {
  "core/machine.ts changes": "its types let only fields of that very state change, whichever state it is",
});
const HARMLESS = new Set(["entries", "freeze", "hasOwn", "is", "keys", "values"]);
const PUTS_STATES_TOGETHER = excepted("PUTS_STATES_TOGETHER of lint/page/lies.mjs", {
  "core/machine.ts fromEntries": "a machine puts together what its table of moves names, and checks each",
});
const UNTYPED = new Set(["Function", "Proxy", "Reflect", "eval"]);

const isGlobalNamed = (node, page, names) =>
  isIdentifier(node) && names.has(node.text) && !isInAType(node) && isReadAsAValue(node) && page.isGlobal(node);

const isReadAsAValue = ({ parent, text }) =>
  !(isPropertyAccessExpression(parent) && parent.name.text === text && parent.expression.text !== text);

const isKnownName = (type) => type.isLiteralType() || (type.flags & TypeFlags.UniqueESSymbol) !== 0;

const fieldsCopied = ({ expression }, page) =>
  page.partsOf(page.typeOf(expression)).flatMap((part) => page.fieldsOf(part).map(([field]) => field));

const isAChange = ({ flags }) => (flags & SymbolFlags.Optional) !== 0;

function writtenTwice(literal, page) {
  const written = new Set();
  for (const each of literal.properties) {
    const fields = isSpreadAssignment(each) ? fieldsCopied(each, page) : [];
    const again = fields.find((field) => written.has(field.name) && !isAChange(field));
    if (again !== undefined) {
      return again.name;
    }
    for (const name of [each.name?.text, ...fields.map((field) => field.name)]) {
      written.add(name);
    }
  }
  return null;
}

const nameDeclared = ({ parent }) => (parent.name ?? parent.declarationList?.declarations[0]?.name)?.text ?? "";

export const lies = [
  {
    id: "types.asserted",
    everywhere: true,
    says: "This tells the types what it hasn't checked. Let them follow from the code, or read what comes from outside with wire/read.ts",
    finds: (node, page) =>
      (isAsExpression(node) && page.text(node.type) !== "const") ||
      isNonNullExpression(node) ||
      (isVariableDeclaration(node) && node.exclamationToken !== undefined),
  },
  {
    id: "types.guard",
    everywhere: true,
    says: "Nothing checks that a hand-written guard is true. Compare the kind where it is needed, and the types follow",
    finds: (node, page) => isTypePredicateNode(node) && !TRUSTED_GUARDS.lets(namedAround(node, page)),
  },
  {
    id: "types.any",
    says: "This has the type any, which passes for anything. Hold it as unknown, and check it",
    finds: (node, page) => {
      if (
        !(isExpression(node) && (isCallExpression(node) || isIdentifier(node) || isPropertyAccessExpression(node))) ||
        isInAType(node)
      ) {
        return false;
      }
      const type = page.typeOf(node);
      return type !== undefined && page.holdsAny(type) && !page.isUnknown(page.meantBy(node)) && !type.isErrorType();
    },
  },
  {
    id: "types.heard",
    says: "What is handed in here has the type any, so this type is a guess. Say unknown, and check it",
    finds: (node, page) => {
      if (!((isCallExpression(node.parent) || isNewExpression(node.parent)) && node.parent.arguments?.includes(node))) {
        return false;
      }
      const given = page.givenTo(page.meantBy(node));
      const says = page.givenTo(page.typeOf(node));
      return given.some(
        (each, at) =>
          page.holdsAny(each) && says[at] !== undefined && !(page.holdsAny(says[at]) || page.isUnknown(says[at])),
      );
    },
  },
  {
    id: "types.declared",
    everywhere: true,
    says: "Nothing checks that what is declared here is there. Import it, or take it in through world/",
    finds: (node, page) =>
      isModuleDeclaration(node) ||
      page.path.endsWith(".d.ts") ||
      (node.kind === SyntaxKind.DeclareKeyword && !TRUSTED_DECLARATIONS.lets(`${page.path} ${nameDeclared(node)}`)),
  },
  {
    id: "types.overloaded",
    says: "The types trust each overload without checking it. Write a function for each",
    finds: (node) =>
      (isFunctionDeclaration(node) || isMethodDeclaration(node)) &&
      node.body === undefined &&
      !node.modifiers?.some(({ kind }) => kind === SyntaxKind.DeclareKeyword || kind === SyntaxKind.AbstractKeyword) &&
      around(node, (each) => each.modifiers?.some(({ kind }) => kind === SyntaxKind.DeclareKeyword)) === undefined,
  },
  {
    id: "types.method",
    says: "The types let a method take less than it says. Write it as a field that holds a function: readonly name: (given: Given) => Gives",
    finds: (node) => node.kind === SyntaxKind.MethodSignature,
  },
  {
    id: "types.unchecked",
    everywhere: true,
    says: "This makes or changes a thing past the types. Write the object out",
    finds: (node, page) =>
      isGlobalNamed(node, page, UNTYPED) ||
      (isGlobalNamed(node, page, new Set(["Object"])) &&
        !(
          isPropertyAccessExpression(node.parent) &&
          (HARMLESS.has(node.parent.name.text) || PUTS_STATES_TOGETHER.lets(`${page.path} ${node.parent.name.text}`))
        )),
  },
  {
    id: "types.written-over",
    says: (node, page) =>
      `Two copies here both bring ${writtenTwice(node, page)}, and the last one silently wins, so what the first would do is lost. Take it out of one of them, or write each field by its name`,
    finds: (node, page) => isObjectLiteralExpression(node) && writtenTwice(node, page) !== null,
  },
  {
    id: "types.spread",
    says: "The types don't see what this copy overwrites. Copy a thing of a known type, and name each field that changes",
    finds: (node, page) =>
      isObjectLiteralExpression(node) &&
      node.properties.length > 1 &&
      node.properties.some(
        (each) =>
          (isSpreadAssignment(each) && page.isGeneric(page.typeOf(each.expression))) ||
          (each.name !== undefined &&
            isComputedPropertyName(each.name) &&
            !isKnownName(page.typeOf(each.name.expression))),
      ) &&
      !COPIES_ANY.lets(namedAround(node, page)),
  },
];
