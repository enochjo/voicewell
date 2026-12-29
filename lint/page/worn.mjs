import {
  isBinaryExpression,
  isBindingElement,
  isCallExpression,
  isConditionalExpression,
  isExportDeclaration,
  isIdentifier,
  isImportDeclaration,
  isJsxAttribute,
  isJsxExpression,
  isJsxOpeningElement,
  isJsxSelfClosingElement,
  isJsxSpreadAttribute,
  isObjectLiteralExpression,
  isPropertyAssignment,
  isTemplateExpression,
  isVariableDeclaration,
} from "typescript/unstable/ast/is";
import {
  around,
  bare,
  functionCalled,
  isChanged,
  isFunction,
  isInAType,
  isMember,
  isWords,
  memberOf,
  nameCalled,
  returnsOf,
  within,
} from "./reading.mjs";

export const UNKNOWN = "\u0000";

const isTag = (node) => isJsxOpeningElement(node) || isJsxSelfClosingElement(node);

const isTheBrowsers = (tag) => /^[a-z]/.test(tag);

function topOf(node) {
  let named = null;
  for (let at = node; at !== undefined; at = at.parent) {
    if (
      at.parent !== undefined &&
      at.name !== undefined &&
      isIdentifier(at.name) &&
      (isFunction(at) || isVariableDeclaration(at))
    ) {
      named = at;
    }
  }
  return named;
}

const each = (lists, joined) =>
  lists.reduce((soFar, list) => soFar.flatMap((before) => list.map((one) => joined(before, one))), [""]);

export class Drawn {
  #tags = [];
  #uses = new Map();
  #above = new Map();
  #inside = new Map();
  #byCode = new Set();

  constructor(pages) {
    for (const page of pages) {
      for (const node of within(page.file)) {
        this.#note(node, page);
      }
    }
    this.elements = this.#tags.filter(({ isOurs }) => !isOurs).flatMap((tag) => this.#elementsOf(tag));
    for (const word of this.#byCode) {
      this.elements.push({ tag: "", words: this.#byCode, of: null, word });
    }
  }

  #note(node, page) {
    if (isTag(node)) {
      this.#tags.push({ node, page, isOurs: this.#isOurs(node, page), unit: this.#unitOf(node, page) });
    }
    if (isIdentifier(node) && this.#isAUse(node)) {
      const used = this.#declared(node, page);
      if (used !== null) {
        this.#uses.set(used, [...(this.#uses.get(used) ?? []), { node, page }]);
      }
    }
    for (const word of classesByCode(node)) {
      this.#byCode.add(word);
    }
  }

  #isAUse(node) {
    return (
      node.parent.name !== node &&
      !isInAType(node) &&
      around(node, (at) => isImportDeclaration(at) || isExportDeclaration(at)) === undefined
    );
  }

  #isOurs(tag, page) {
    return isIdentifier(tag.tagName) && !isTheBrowsers(tag.tagName.text) && page.sourceOf(tag.tagName) !== null;
  }

  #unitOf(node, page) {
    const top = topOf(node);
    return top === null ? null : `${page.path} ${top.name.text}`;
  }

  #declared(node, page) {
    const source = page.sourceOf(node);
    if (source === null) {
      return null;
    }
    const top = topOf(page.declarationOf(node));
    return top?.name.text === node.text ? `${source} ${node.text}` : null;
  }

  #elementsOf({ node, page, unit }) {
    const tag = page.text(node.tagName);
    return this.#classesOn(node, page).map((classes) => ({
      tag: isTheBrowsers(tag) ? tag : "svg",
      words: new Set(classes.split(/\s+/).filter((word) => word !== "")),
      of: { node, page, unit },
    }));
  }

  #classesOn(tag, page) {
    const { properties } = tag.attributes;
    const told = properties.find((one) => isJsxAttribute(one) && one.name.text === "className");
    if (told !== undefined) {
      return this.wordsOf(told.initializer, page);
    }
    const spread = properties.filter(isJsxSpreadAttribute).flatMap((one) => {
      const field = page.fieldOf(page.typeOf(one.expression), "className");
      return field === undefined ? [] : literalsIn(field, page);
    });
    return spread.length > 0 ? spread : [""];
  }

  wordsOf(told, page, seen = new Set()) {
    const node = told !== undefined && isJsxExpression(told) ? bare(told.expression) : bare(told);
    if (seen.has(node)) {
      return [UNKNOWN];
    }
    const next = new Set([...seen, node]);
    const inner = (one) => this.wordsOf(one, page, next);
    if (isWords(node)) {
      return [node.text];
    }
    if (isConditionalExpression(node)) {
      return [...inner(node.whenTrue), ...inner(node.whenFalse)];
    }
    if (isTemplateExpression(node)) {
      const parts = node.templateSpans.flatMap(({ expression, literal }) => [inner(expression), [literal.text]]);
      return each([[node.head.text], ...parts], (before, one) => before + one);
    }
    if (nameCalled(node) === "worn") {
      return each(node.arguments.map(inner), (before, one) => `${before} ${one}`);
    }
    return literalsIn(page.typeOf(node), page) ?? this.#traced(node, page, next);
  }

  #traced(node, page, seen) {
    const declared = isIdentifier(node) ? page.declarationOf(node) : undefined;
    if (declared === undefined) {
      return [UNKNOWN];
    }
    if (isVariableDeclaration(declared) && declared.initializer !== undefined) {
      return this.wordsOf(declared.initializer, page, seen);
    }
    if (!isBindingElement(declared)) {
      return [UNKNOWN];
    }
    const name = (declared.propertyName ?? declared.name).text;
    const from = declared.parent.parent;
    if (isVariableDeclaration(from)) {
      return this.#given(from.initializer, name, { page, seen });
    }
    return this.#handed(topOf(declared), name, { page, seen });
  }

  #given(call, name, { page, seen }) {
    const fn = call === undefined ? null : functionCalled(bare(call), page);
    if (fn === null) {
      return [UNKNOWN];
    }
    const objects = returnsOf(fn).flatMap((one) => choicesOf(one));
    return objects.flatMap((one) => {
      const field = isObjectLiteralExpression(one)
        ? one.properties.find((told) => told.name?.text === name)
        : undefined;
      return field !== undefined && isPropertyAssignment(field)
        ? this.wordsOf(field.initializer, page, seen)
        : [UNKNOWN];
    });
  }

  #handed(component, name, { page, seen }) {
    const unit = `${page.path} ${component.name.text}`;
    const told = (this.#uses.get(unit) ?? [])
      .filter((use) => isTag(use.node.parent))
      .map((use) => [
        use,
        use.node.parent.attributes.properties.find((one) => isJsxAttribute(one) && one.name.text === name),
      ]);
    return told.flatMap(([use, attribute]) =>
      attribute === undefined ? [UNKNOWN] : this.wordsOf(attribute.initializer, use.page, seen),
    );
  }

  #drawnBy(unit) {
    if (!this.#inside.has(unit)) {
      this.#inside.set(unit, new Set());
      const own = this.#tags.filter((tag) => tag.unit === unit);
      const nested = [...this.#uses].filter(([, uses]) =>
        uses.some((use) => this.#unitOf(use.node, use.page) === unit),
      );
      const all = [
        ...own.filter(({ isOurs }) => !isOurs).map(({ node }) => node),
        ...nested.flatMap(([used]) => [...this.#drawnBy(used)]),
      ];
      this.#inside.set(unit, new Set(all));
    }
    return this.#inside.get(unit);
  }

  #tagsAround(node, page) {
    const tags = [];
    for (let at = node.parent; at !== undefined; at = at.parent) {
      const tag = isTag(at) ? at : at.openingElement;
      if (tag !== undefined && tag !== node && !tags.includes(tag) && !this.#isItsName(tag, node, page)) {
        tags.push(tag);
      }
    }
    return tags;
  }

  #isItsName(tag, node, page) {
    return tag.tagName === node || (isTag(node.parent) && tag === node.parent && isTheBrowsers(page.text(tag.tagName)));
  }

  #aboveHere(node, page) {
    return this.#tagsAround(node, page).flatMap((tag) => {
      if (!this.#isOurs(tag, page)) {
        return [tag];
      }
      const used = this.#declared(tag.tagName, page);
      return used === null ? [] : [...this.#drawnBy(used)];
    });
  }

  above(node, page) {
    if (!this.#above.has(node)) {
      this.#above.set(node, new Set());
      const unit = this.#unitOf(node, page);
      const uses = this.#uses.get(unit) ?? [];
      const all = uses.flatMap((use) => [...this.above(use.node, use.page)]);
      this.#above.set(node, new Set([...this.#aboveHere(node, page), ...all]));
    }
    return this.#above.get(node);
  }
}

const choicesOf = (node) => {
  const value = bare(node);
  return isConditionalExpression(value) ? [...choicesOf(value.whenTrue), ...choicesOf(value.whenFalse)] : [value];
};

function literalsIn(type, page) {
  const parts = page.partsOf(type);
  const isKnown = parts.length > 0 && parts.every((part) => part.isStringLiteralType() || page.isNothing(part));
  return isKnown ? parts.map((part) => (part.isStringLiteralType() ? part.value : "")) : null;
}

const isAClassName = (node) =>
  isBinaryExpression(node) && isMember(node.left) && memberOf(node.left) === "className" && isChanged(node.left);

const isAClassList = (node) =>
  isCallExpression(node) &&
  isMember(bare(node.expression)) &&
  memberOf(bare(bare(node.expression).expression)) === "classList";

function classesByCode(node) {
  const added = isAClassList(node) ? node.arguments : [];
  const said = isAClassName(node) ? [node.right] : added;
  return said.filter(isWords).flatMap(({ text }) => text.split(/\s+/));
}
