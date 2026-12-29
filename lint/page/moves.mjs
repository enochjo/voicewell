import { SyntaxKind } from "typescript/unstable/ast";
import {
  isBinaryExpression,
  isCallExpression,
  isConditionalExpression,
  isFunctionDeclaration,
  isIdentifier,
  isImportSpecifier,
  isObjectLiteralExpression,
  isParameterDeclaration,
  isPropertySignatureDeclaration,
  isSourceFile,
  isTypeAliasDeclaration,
  isTypeLiteralNode,
  isTypeReferenceNode,
  isVariableDeclaration,
  isVariableStatement,
} from "typescript/unstable/ast/is";
import { TypeFlags } from "typescript/unstable/sync";
import { around, bare, isInAType, nameCalled } from "./reading.mjs";

const EITHER = new Set([SyntaxKind.QuestionQuestionToken, SyntaxKind.BarBarToken, SyntaxKind.AmpersandAmpersandToken]);
const MAKES_MACHINES = new Set(["core/machine.ts", "core/step.ts", "core/held.ts"]);
const ONLY_IN = {
  pageAfter: { path: "page.tsx", inside: ["happened"] },
  pageOpened: { path: "page.tsx", inside: ["open"] },
  sealed: { path: "core/whole_page.ts", inside: ["pageAfter", "onceChanged"] },
  sealedAtFirst: { path: "core/whole_page.ts", inside: ["pageOpened"] },
  taken: { path: "core/held.ts", inside: ["sealed", "sealedAtFirst"] },
};
const WHOLE_PAGE = new Set(["PageHeld", "PageStep"]);

export function eitherOf(node) {
  const value = bare(node);
  if (isConditionalExpression(value)) {
    return [value.whenTrue, value.whenFalse].flatMap(eitherOf);
  }
  return isBinaryExpression(value) && EITHER.has(value.operatorToken.kind)
    ? [value.left, value.right].flatMap(eitherOf)
    : [value];
}

const isHandedOver = (literal) =>
  around(
    literal,
    (each) => isParameterDeclaration(each) || isTypeReferenceNode(each) || isFunctionDeclaration(each),
  ) !== undefined;

const isOneState = (type, page) =>
  page.partsOf(type).every((part) => page.isState(part) || (part.flags & TypeFlags.Null) !== 0);

function holdsAState(type, page, seen = new Set()) {
  return page.partsOf(type).some((part) => {
    if (seen.has(part.id)) {
      return false;
    }
    seen.add(part.id);
    return (
      page.isState(part) ||
      [...page.argumentsOf(part), ...page.answersOf(part)].some((each) => holdsAState(each, page, seen)) ||
      (part.isObjectType() &&
        page.isOurs(part) &&
        page.fieldsOf(part).some(([, each]) => each !== undefined && holdsAState(each, page, seen)))
    );
  });
}

const isInAMachine = (record, page) => {
  const statement = around(record, ({ parent }) => parent !== undefined && isSourceFile(parent)) ?? record;
  return statement.parent.statements.some(
    (each) => isVariableStatement(each) && /\bmachine<[^(]*\(/.test(page.text(each)),
  );
};

function keepsAState(node, page) {
  if (!isPropertySignatureDeclaration(node) || MAKES_MACHINES.has(page.path)) {
    return false;
  }
  const type = page.typeOf(node);
  const isInline = isTypeLiteralNode(node.parent) && isHandedOver(node.parent);
  if (type === undefined || isInline || !holdsAState(type, page)) {
    return false;
  }
  return !(isOneState(type, page) && isInAMachine(node, page));
}

const isOurRecord = (part, page) => part.isObjectType() && page.isOurs(part);

const insideOf = (part, page) =>
  [...page.argumentsOf(part), ...(isOurRecord(part, page) ? page.fieldsOf(part).map(([, each]) => each) : [])].filter(
    (each) => each !== undefined,
  );

function partsHeld(type, page, seen) {
  return page
    .partsOf(type)
    .filter((part) => !(seen.has(part.id) || page.isState(part)))
    .flatMap((part) => {
      const its = isOurRecord(part, page) && page.isDeclaredIn(part, "core/") ? [page.nameOf(part)] : [];
      const known = new Set([...seen, part.id]);
      return [...its, ...insideOf(part, page).flatMap((each) => partsHeld(each, page, known))];
    });
}

function keepsAPartTwice(node, page) {
  if (!(isTypeAliasDeclaration(node) && page.isIn("core/") && !MAKES_MACHINES.has(page.path))) {
    return false;
  }
  const type = page.typeOf(node.name);
  return page.partsOf(type).some((state) => {
    if (!page.isState(state)) {
      return false;
    }
    const held = page.fieldsOf(state).flatMap(([, each]) => partsHeld(each, page, new Set()));
    return new Set(held).size < held.length;
  });
}

const isNamed = (node, name) =>
  (isFunctionDeclaration(node) && node.name?.text === name) ||
  (isVariableDeclaration(node) && isIdentifier(node.name) && node.name.text === name);

const isRenamed = (node, page) =>
  isImportSpecifier(node) && node.propertyName !== undefined && Object.hasOwn(ONLY_IN, page.text(node.propertyName));

function isUsedElsewhere(node, page) {
  if (!(isIdentifier(node) && Object.hasOwn(ONLY_IN, node.text)) || page.path === "" || isInAType(node)) {
    return false;
  }
  const { path, inside } = ONLY_IN[node.text];
  if (page.sourceOf(node) === page.path || !/^core\/(?:held|machine|whole_page)\.ts$/.test(page.sourceOf(node) ?? "")) {
    return false;
  }
  if (page.path !== path) {
    return true;
  }
  const isHandedStraightOn = path !== "page.tsx" || isCallExpression(node.parent.parent);
  return !(
    isImportSpecifier(node.parent) ||
    (nameCalled(node.parent) === node.text &&
      isHandedStraightOn &&
      around(node, (each) => inside.some((name) => isNamed(each, name))))
  );
}

const isAStepWrittenOut = (node, page) =>
  isObjectLiteralExpression(node) &&
  page.partsOf(page.meantBy(node)).some((part) => part.getSymbol()?.name === "PageStep");

function keepsAPage(node, page) {
  if (page.path !== "page.tsx" || !isVariableDeclaration(node)) {
    return page.path === "page.tsx" && isAStepWrittenOut(node, page);
  }
  const held = page.partsOf(page.typeOf(node)).some((part) => WHOLE_PAGE.has(part.getSymbol()?.name));
  return held && !(isIdentifier(node.name) && node.name.text === "page" && node.initializer === undefined);
}

export const moves = [
  {
    id: "machines.kept",
    says: "What a state was, kept here, could be put back later past every table. Keep the one fact that is needed from it",
    finds: (node, page) => page.isIn("core/") && (keepsAState(node, page) || keepsAPartTwice(node, page)),
  },
  {
    id: "machines.page",
    says: "The page is opened once and stepped in one place, page.tsx, which holds only the last answer, and only core/held.ts takes a step apart. Report what happened, and draw from the page as it stands",
    finds: (node, page) => isUsedElsewhere(node, page) || isRenamed(node, page) || keepsAPage(node, page),
  },
];
