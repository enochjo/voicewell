import { readFileSync } from "node:fs";
import { SyntaxKind } from "typescript/unstable/ast";
import {
  isFunctionDeclaration,
  isInterfaceDeclaration,
  isPrefixUnaryExpression,
  isTypeAliasDeclaration,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { bare, isAtTheTop, isFunction } from "./reading.mjs";

const LISTED = readFileSync(new URL("../names.txt", import.meta.url), "utf8")
  .trim()
  .split("\n")
  .map((line) => line.split(" "));
const EMPTY = new Set(LISTED.map(([word]) => word));
const EMPTY_ANYWHERE = new Set(LISTED.filter(([, where]) => where === "any").map(([word]) => word));
const A_NUMBER = new Set([
  ...["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "twelve", "twenty"],
  ...["fifty", "sixty", "hundred", "thousand", "million", "half", "number", "minus", "point", "and"],
]);

const wordsOf = (name) => (name.match(/[a-z]+|[A-Z]+(?![a-z])|[A-Z][a-z]*/g) ?? []).map((word) => word.toLowerCase());

const isNamedHere = (node) =>
  isFunctionDeclaration(node) ||
  isInterfaceDeclaration(node) ||
  isTypeAliasDeclaration(node) ||
  (isVariableDeclaration(node) &&
    (isAtTheTop(node) || (node.initializer !== undefined && isFunction(node.initializer))));

const nameOf = (node) => (isNamedHere(node) ? (node.name?.text ?? null) : null);

function isVague(node) {
  const words = wordsOf(nameOf(node) ?? "");
  return words.some((word) => EMPTY_ANYWHERE.has(word)) || (words.length > 1 && words.every((word) => EMPTY.has(word)));
}

function saysItsNumber(node) {
  const begun = isVariableDeclaration(node) && node.initializer !== undefined ? bare(node.initializer) : undefined;
  const number = begun !== undefined && isPrefixUnaryExpression(begun) ? begun.operand : begun;
  const words = wordsOf(nameOf(node) ?? "");
  return number?.kind === SyntaxKind.NumericLiteral && words.length > 0 && words.every((word) => A_NUMBER.has(word));
}

export const names = [
  {
    id: "names.vague",
    says: (node) => `${nameOf(node)} says nothing of what this does. Name it for its job`,
    finds: (node) => isVague(node),
  },
  {
    id: "names.value",
    says: (node) => `${nameOf(node)} only says the number again, so it lies once that changes. Name what it is for`,
    finds: (node) => saysItsNumber(node),
  },
];
