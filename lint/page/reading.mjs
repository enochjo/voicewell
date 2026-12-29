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
  isParenthesizedExpression,
  isPropertyAccessExpression,
  isSatisfiesExpression,
  isSourceFile,
  isStringLiteral,
  isTypeNode,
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

export const nameCalled = (node) =>
  isCallExpression(node) && isIdentifier(bare(node.expression)) ? bare(node.expression).text : null;

export class Page {
  #checker;
  #states = new Map();
  #file;

  constructor(checker, file, path) {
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
    return this.#checker.getPropertiesOfType(type).map((field) => [field, this.#checker.getTypeOfSymbol(field)]);
  }

  has(type, name) {
    return this.#checker.getPropertyOfType(type, name) !== undefined;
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

  isState(type) {
    if (type === undefined) {
      return false;
    }
    if (!this.#states.has(type.id)) {
      this.#states.set(type.id, false);
      const known = this.isGeneric(type) ? (this.#checker.getBaseConstraintOfType(type) ?? type) : type;
      const isOne = this.partsOf(known).some((part) =>
        this.#checker.getPropertiesOfType(part).some(({ name }) => name.startsWith("__@STANDS_AS")),
      );
      this.#states.set(type.id, isOne);
    }
    return this.#states.get(type.id);
  }

  givesState(type) {
    return this.partsOf(type).some((part) =>
      this.#checker
        .getSignaturesOfType(part, 0)
        .some((each) => this.isState(this.#checker.getReturnTypeOfSignature(each))),
    );
  }

  symbolOf(node) {
    const symbol = this.#checker.getSymbolAtLocation(node);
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
