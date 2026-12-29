import { SyntaxKind } from "typescript/unstable/ast";
import {
  isArrowFunction,
  isAsExpression,
  isCallExpression,
  isElementAccessExpression,
  isFunctionDeclaration,
  isFunctionExpression,
  isIdentifier,
  isMethodDeclaration,
  isNonNullExpression,
  isNoSubstitutionTemplateLiteral,
  isParameterDeclaration,
  isParenthesizedExpression,
  isPropertyAccessExpression,
  isReturnStatement,
  isSatisfiesExpression,
  isSourceFile,
  isStringLiteral,
  isTypeNode,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import { SymbolFlags, TypeFlags } from "typescript/unstable/sync";

export const SRC = "phone_page/page/src/";

export const isWords = (node) => isStringLiteral(node) || isNoSubstitutionTemplateLiteral(node);

export const isFunction = (node) =>
  isArrowFunction(node) || isFunctionDeclaration(node) || isFunctionExpression(node) || isMethodDeclaration(node);

export function* within(node) {
  const inner = [];
  node.forEachChild((child) => {
    inner.push(child);
  });
  for (const child of inner) {
    yield child;
    yield* within(child);
  }
}

export function* ofItsOwn(node) {
  const inner = [];
  node.forEachChild((child) => {
    inner.push(child);
  });
  for (const child of inner) {
    yield child;
    if (!isFunction(child)) {
      yield* ofItsOwn(child);
    }
  }
}

export function around(node, isSought) {
  let at = node.parent;
  while (at !== undefined && !isSought(at)) {
    at = at.parent;
  }
  return at;
}

export const isAtTheTop = (node) => around(node, isFunction) === undefined;

export const isInAType = (node) =>
  around(node, (each) => isTypeNode(each) || isFunction(each) || isSourceFile(each)) !== undefined &&
  isTypeNode(around(node, (each) => isTypeNode(each) || isFunction(each) || isSourceFile(each)));

export function bare(node) {
  const wraps =
    isParenthesizedExpression(node) || isAsExpression(node) || isSatisfiesExpression(node) || isNonNullExpression(node);
  return wraps ? bare(node.expression) : node;
}

export function memberOf(node) {
  if (isPropertyAccessExpression(node)) {
    return node.name.text;
  }
  return isElementAccessExpression(node) && isWords(node.argumentExpression) ? node.argumentExpression.text : null;
}

export const isMember = (node) => isPropertyAccessExpression(node) || isElementAccessExpression(node);

const IN_A_PATTERN = new Set([
  ...[SyntaxKind.ParenthesizedExpression, SyntaxKind.ArrayLiteralExpression, SyntaxKind.ObjectLiteralExpression],
  ...[SyntaxKind.PropertyAssignment, SyntaxKind.SpreadElement, SyntaxKind.SpreadAssignment, SyntaxKind.AsExpression],
]);

const assigns = ({ kind }) => kind >= SyntaxKind.FirstAssignment && kind <= SyntaxKind.LastAssignment;

const counts = ({ operator }) => operator === SyntaxKind.PlusPlusToken || operator === SyntaxKind.MinusMinusToken;

export function isChanged(node) {
  const { parent } = node;
  switch (parent?.kind) {
    case SyntaxKind.BinaryExpression:
      return parent.left === node && assigns(parent.operatorToken);
    case SyntaxKind.PrefixUnaryExpression:
    case SyntaxKind.PostfixUnaryExpression:
      return counts(parent);
    case SyntaxKind.DeleteExpression:
      return true;
    case SyntaxKind.ForOfStatement:
    case SyntaxKind.ForInStatement:
      return parent.initializer === node;
    default:
      return parent !== undefined && IN_A_PATTERN.has(parent.kind) && parent.name !== node && isChanged(parent);
  }
}

const EQUALS = new Set([
  ...[SyntaxKind.EqualsEqualsEqualsToken, SyntaxKind.ExclamationEqualsEqualsToken],
  ...[SyntaxKind.EqualsEqualsToken, SyntaxKind.ExclamationEqualsToken],
]);

export const isEqualTo = ({ operatorToken }) => EQUALS.has(operatorToken.kind);

export const returnsOf = (fn) =>
  isArrowFunction(fn) && fn.body.kind !== SyntaxKind.Block
    ? [fn.body]
    : [...ofItsOwn(fn)]
        .filter((node) => isReturnStatement(node) && node.expression !== undefined)
        .map((each) => each.expression);

export const namesOf = (named, page) => {
  const symbol = page.symbolOf(named);
  return [...within(page.file)].filter(
    (node) =>
      isIdentifier(node) && node !== named && node.text === named.text && page.symbolOf(node)?.id === symbol?.id,
  );
};

export const wordsIn = (type, page) =>
  page
    .partsOf(type)
    .filter((part) => part.isStringLiteralType() && /^[\w-]*$/.test(part.value))
    .map(({ value }) => value);

const isWhatItWasHanded = (node, page) => {
  const value = bare(node);
  const declared = isIdentifier(value) ? page.declarationOf(value) : undefined;
  return value.kind === SyntaxKind.NullKeyword || (declared !== undefined && isParameterDeclaration(declared));
};

export function onlyNarrows(fn, page) {
  return isFunction(fn) && returnsOf(fn).every((each) => isWhatItWasHanded(each, page));
}

export function functionCalled(call, page) {
  const callee = isCallExpression(call) ? bare(call.expression) : null;
  if (callee === null || !isIdentifier(callee) || page.isGlobal(callee)) {
    return null;
  }
  const declared = page.declarationOf(callee);
  const fn = declared !== undefined && isVariableDeclaration(declared) ? declared.initializer : declared;
  return fn !== undefined && isFunction(fn) ? fn : null;
}

export const isStepped = (type, page) => page.fieldNames(type).some((name) => name.startsWith("__@STEPPED"));

export const nameCalled = (node) =>
  isCallExpression(node) && isIdentifier(bare(node.expression)) ? bare(node.expression).text : null;

export class Page {
  #checker;
  #file;
  #states = new Map();
  #holding = new Map();
  #giving = new Map();
  #noted;

  constructor(checker, { file, path, noted }) {
    this.#noted = noted;
    this.#checker = checker;
    this.#file = file;
    this.path = path;
  }

  get file() {
    return this.#file;
  }

  isIn(...folders) {
    return folders.some((folder) => this.path.startsWith(folder));
  }

  get isAHook() {
    return this.path.includes("/hooks/");
  }

  noted(name, begins) {
    if (!this.#noted.has(name)) {
      this.#noted.set(name, begins());
    }
    return this.#noted.get(name);
  }

  within(node) {
    return within(node);
  }

  text(node) {
    return node.getText(this.#file);
  }

  lineOf(node) {
    return this.#file.getLineAndCharacterOfPosition(node.getStart(this.#file)).line + 1;
  }

  typeOf(node) {
    return this.#checker.getTypeAtLocation(node);
  }

  meantBy(node) {
    return this.#checker.getContextualType(node);
  }

  partsOf(type) {
    return type?.isUnionType() ? type.getTypes() : [type].filter(Boolean);
  }

  fieldsOf(type) {
    const fields = this.#checker.getPropertiesOfType(type);
    const types = this.#checker.getTypeOfSymbol(fields);
    return fields.map((field, at) => [field, types[at]]);
  }

  fieldNames(type) {
    return this.#checker.getPropertiesOfType(type).map(({ name }) => name);
  }

  fieldOf(type, name) {
    const field = this.#checker.getPropertyOfType(type, name);
    return field === undefined ? undefined : this.#checker.getTypeOfSymbol(field);
  }

  answerOf(fn) {
    const signature = this.#checker.getSignatureFromDeclaration(fn);
    return signature === undefined ? undefined : this.#checker.getReturnTypeOfSignature(signature);
  }

  machineOf(type) {
    const [part] = this.partsOf(type).filter((each) => this.isState(each));
    const known = this.isGeneric(part) ? (this.#checker.getBaseConstraintOfType(part) ?? part) : part;
    const [one] = this.partsOf(known);
    const [declared] = this.#checker.getPropertyOfType(one, "kind")?.declarations ?? [];
    return declared === undefined ? "" : declared.path.slice(declared.path.lastIndexOf(SRC) + SRC.length);
  }

  has(type, name) {
    return this.#checker.getPropertyOfType(type, name) !== undefined;
  }

  isOurField(type, name) {
    return this.partsOf(type).some((part) => {
      const [declared] = this.#checker.getPropertyOfType(part, name)?.declarations ?? [];
      return declared?.path.includes("/phone_page/") === true;
    });
  }

  argumentsOf(type) {
    return type.isTypeReference() ? this.#checker.getTypeArguments(type) : [];
  }

  isAny(type) {
    return (type.flags & TypeFlags.Any) !== 0;
  }

  #heldIn(part) {
    const symbol = part.getSymbol();
    const held = this.argumentsOf(part);
    return /^(?:Async)?(?:Iter|Generator)/.test(symbol?.name ?? "") ? held.slice(0, 1) : held;
  }

  isUnknown(type) {
    return (
      type !== undefined &&
      this.partsOf(type).some((part) =>
        [part, ...this.#heldIn(part)].some(({ flags }) => (flags & TypeFlags.Unknown) !== 0),
      )
    );
  }

  holdsAny(type) {
    const isReacts = (part) => part.getSymbol()?.declarations.some(({ path }) => path.includes("/@types/react/"));
    return this.partsOf(type).some(
      (part) => this.isAny(part) || (!isReacts(part) && this.#heldIn(part).some((each) => this.isAny(each))),
    );
  }

  isGeneric(type) {
    const generic = TypeFlags.TypeParameter | TypeFlags.IndexedAccess | TypeFlags.Conditional;
    return (
      (type.flags & generic) !== 0 ||
      (type.isIntersectionType() && type.getTypes().some((each) => this.isGeneric(each)))
    );
  }

  #asked(answers, type, ask) {
    if (!answers.has(type.id)) {
      answers.set(type.id, false);
      answers.set(type.id, ask());
    }
    return answers.get(type.id);
  }

  #isOurs(type) {
    const [declared] = type.getSymbol()?.declarations ?? [];
    return declared === undefined || declared.path.includes("/phone_page/");
  }

  isState(type) {
    return type !== undefined && this.#asked(this.#states, type, () => this.#isAState(type));
  }

  #isAState(type) {
    const known = this.isGeneric(type) ? (this.#checker.getBaseConstraintOfType(type) ?? type) : type;
    return this.partsOf(known).some(
      (part) =>
        (part.isObjectType() || part.isIntersectionType()) &&
        this.#isOurs(part) &&
        this.#checker.getPropertiesOfType(part).some(({ name }) => name.startsWith("__@STANDS_AS")),
    );
  }

  holdsState(type) {
    return this.#asked(this.#holding, type, () =>
      this.partsOf(type).some(
        (part) =>
          this.isState(part) ||
          (part.isObjectType() && this.#isOurs(part) && this.fieldsOf(part).some(([, field]) => this.isState(field))),
      ),
    );
  }

  givesAState(type) {
    return this.#asked(this.#giving, type, () =>
      this.partsOf(type).some(
        (part) =>
          part.isObjectType() &&
          this.#isOurs(part) &&
          this.#checker
            .getSignaturesOfType(part, 0)
            .some((each) => this.holdsState(this.#checker.getReturnTypeOfSignature(each))),
      ),
    );
  }

  givesState(type) {
    return this.partsOf(type).some((part) =>
      this.#checker
        .getSignaturesOfType(part, 0)
        .some((each) => this.isState(this.#checker.getReturnTypeOfSignature(each))),
    );
  }

  symbolOf(node) {
    const isShort = node.parent?.kind === SyntaxKind.ShorthandPropertyAssignment;
    const symbol = isShort
      ? this.#checker.getShorthandAssignmentValueSymbol(node.parent)
      : this.#checker.getSymbolAtLocation(node);
    return symbol !== undefined && (symbol.flags & SymbolFlags.Alias) !== 0
      ? this.#checker.getAliasedSymbol(symbol)
      : symbol;
  }

  declaredIn(node) {
    const [first] = this.symbolOf(node)?.declarations ?? [];
    return first === undefined ? null : first.path;
  }

  declarationOf(node) {
    return this.symbolOf(node)?.declarations[0]?.resolve();
  }

  sourceOf(node) {
    const path = this.declaredIn(node);
    return path?.includes(SRC) ? path.slice(path.lastIndexOf(SRC) + SRC.length) : null;
  }

  isGlobal(node) {
    const path = this.declaredIn(node);
    return path === null || !path.includes("/phone_page/");
  }

  isOurCall(node) {
    return this.#checker.getResolvedSignature(node)?.declaration?.path.includes("/phone_page/") === true;
  }

  givenTo(type) {
    const [signature] = this.partsOf(type).flatMap((part) => this.#checker.getSignaturesOfType(part, 0));
    return signature === undefined ? [] : signature.getParameters().map((each) => this.#checker.getTypeOfSymbol(each));
  }
}
