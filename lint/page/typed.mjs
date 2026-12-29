import { SyntaxKind } from "typescript/unstable/ast";
import { SymbolFlags, TypeFlags } from "typescript/unstable/sync";
import { SRC, within } from "./reading.mjs";

const ONLY_TO_SHOW = new Set(["MadeName", "Money"]);

export class Page {
  #checker;
  #file;
  #states = new Map();
  #holding = new Map();
  #giving = new Map();
  #noted;
  #answered = new Map();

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

  askedOnce(question, ask) {
    if (!this.#answered.has(question)) {
      this.#answered.set(question, false);
      this.#answered.set(question, ask());
    }
    return this.#answered.get(question);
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
    const isEmpty = node.kind === SyntaxKind.ArrayLiteralExpression && node.elements.length === 0;
    return isEmpty ? undefined : this.#checker.getTypeAtLocation(node);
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

  fieldIn(type, name) {
    return this.partsOf(type)
      .map((part) => this.#checker.getPropertyOfType(part, name))
      .find((field) => field !== undefined);
  }

  answersOf(type) {
    return this.partsOf(type)
      .flatMap((part) => this.#checker.getSignaturesOfType(part, 0))
      .map((each) => this.#checker.getReturnTypeOfSignature(each));
  }

  answerOf(fn) {
    const signature = this.#checker.getSignatureFromDeclaration(fn);
    return signature === undefined ? undefined : this.#checker.getReturnTypeOfSignature(signature);
  }

  isDeclaredIn(type, folder) {
    const [named] = (type.getAliasSymbol() ?? type.getSymbol())?.declarations ?? [];
    return named?.path.includes(`${SRC}${folder}`) === true;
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

  isAList(type) {
    return this.#checker.isArrayLikeType(type);
  }

  fieldIsIn(type, name, file) {
    const [declared] = this.#checker.getPropertyOfType(type, name)?.declarations ?? [];
    return declared?.path.endsWith(`${SRC}${file}`) === true;
  }

  argumentsOf(type) {
    return type.isTypeReference() ? this.#checker.getTypeArguments(type) : [];
  }

  get whole() {
    return this.#file.path;
  }

  isNamed(type) {
    return (
      type.isIntersectionType() &&
      this.#checker.getPropertiesOfType(type).some(({ name }) => name.startsWith("__@NAMED"))
    );
  }

  isToShow(type) {
    const brand = this.isNamed(type)
      ? this.fieldsOf(type).find(([{ name }]) => name.startsWith("__@NAMED"))?.[1]
      : undefined;
    return brand?.isStringLiteralType() === true && ONLY_TO_SHOW.has(brand.value);
  }

  isDrawable(type) {
    return this.partsOf(type).some((part) => /^React(?:Element|Portal)$/.test(part.getSymbol()?.name ?? ""));
  }

  isAStep(type) {
    return this.partsOf(type).some((part) =>
      this.fieldsOf(part)
        .filter(([{ name }]) => name.startsWith("__@MADE"))
        .some(([, made]) => this.partsOf(this.fieldOf(made, "how")).some(({ value }) => value === "moved")),
    );
  }

  isNothing({ flags }) {
    return (flags & (TypeFlags.Null | TypeFlags.Undefined)) !== 0;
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

  nameOfPlain(type) {
    return this.#checker.typeToString(type);
  }

  boundOf(type) {
    return this.#checker.getBaseConstraintOfType(type) ?? type;
  }

  #asked(answers, type, ask) {
    if (!answers.has(type.id)) {
      answers.set(type.id, false);
      answers.set(type.id, ask());
    }
    return answers.get(type.id);
  }

  isOurs(type) {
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
        this.isOurs(part) &&
        this.#checker.getPropertiesOfType(part).some(({ name }) => name.startsWith("__@STANDS_AS")),
    );
  }

  holdsState(type) {
    return this.#asked(this.#holding, type, () =>
      this.partsOf(type).some(
        (part) =>
          this.isState(part) ||
          this.fieldNames(part).some((name) => name.startsWith("__@MADE")) ||
          (part.isObjectType() && this.isOurs(part) && this.fieldsOf(part).some(([, field]) => this.isState(field))),
      ),
    );
  }

  givesAState(type) {
    return this.#asked(this.#giving, type, () =>
      this.partsOf(type).some(
        (part) =>
          part.isObjectType() &&
          this.isOurs(part) &&
          this.#checker
            .getSignaturesOfType(part, 0)
            .some((each) => this.holdsState(this.#checker.getReturnTypeOfSignature(each))),
      ),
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

  namesTaken(call) {
    return (this.#checker.getResolvedSignature(call)?.getParameters() ?? []).map(({ name }) => name);
  }

  givenTo(type) {
    const [signature] = this.partsOf(type).flatMap((part) => this.#checker.getSignaturesOfType(part, 0));
    return signature === undefined ? [] : signature.getParameters().map((each) => this.#checker.getTypeOfSymbol(each));
  }
}
