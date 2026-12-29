import { excepted } from "./excepted.mjs";
import { componentAround } from "./layers.mjs";
import { isWords, SRC, within } from "./reading.mjs";
import { compoundsIn, declarationsIn, rulesIn, selectorsOf } from "./sheets.mjs";
import { WHOLE_PAGE } from "./styles.mjs";
import { UNKNOWN } from "./worn.mjs";

const PLACES =
  /^(?:align-self|flex|flex-shrink|grid-area|grid-column|margin(?:-\w+)*|max-width|min-width|order|width)$/;
const PLACES_AN_ICON = /^(?:display|height|left|position|top|transform)$/;

const blockOf = (selector) =>
  compoundsIn(selector)
    .map(({ parts }) => parts.find(({ type }) => type === "class")?.value)
    .findLast((block) => block !== undefined);

const onlyPlaces = (rule, block) =>
  declarationsIn(rule).every(({ prop }) => PLACES.test(prop) || (block === "icon" && PLACES_AN_ICON.test(prop)));

function* dressed(sheet) {
  for (const rule of rulesIn(sheet)) {
    for (const selector of selectorsOf(rule)) {
      const block = blockOf(selector);
      if (block !== undefined && !onlyPlaces(rule, block)) {
        yield { block, path: sheet.path, line: rule.source.start.line };
      }
    }
  }
}

function ownersIn(sheets) {
  const owners = new Map();
  for (const { block, path } of sheets.flatMap((sheet) => [...dressed(sheet)])) {
    owners.set(block, new Set([...(owners.get(block) ?? []), path]));
  }
  return owners;
}

export function* dressedElsewhere(sheets) {
  const owners = ownersIn(sheets);
  for (const { block, path, line } of sheets.flatMap((sheet) => [...dressed(sheet)])) {
    const [other] = [...(owners.get(block) ?? [])].filter((each) => each !== path);
    if (block === "icon") {
      yield `${path}:${line}: styles.icon: An icon has the colour of its words, and is as big as whoever draws it says. Colour the words, and only size or place the icon here`;
    } else if (other !== undefined) {
      yield `${path}:${line}: styles.owner: ${other} dresses ${block} too, so its look is settled in two places. Say this in the sheet of the part that draws it, by a class of its own. Here it may only be placed, by margins, flex, width or align-self`;
    }
  }
}

const folderOf = (path) => path.slice(0, path.lastIndexOf("/"));

const isNear = (path, page) => path === WHOLE_PAGE || folderOf(path) === folderOf(`${SRC}${page.path}`);

export function* dressedForOne(sheets, { elements }) {
  const wholePage = sheets.filter(({ path }) => path === WHOLE_PAGE);
  for (const { block, path, line } of wholePage.flatMap((sheet) => [...dressed(sheet)])) {
    const folders = new Set(
      elements.filter(({ of, words }) => of !== null && words.has(block)).map(({ of }) => folderOf(of.page.path)),
    );
    if (folders.size === 1) {
      yield `${path}:${line}: styles.owner: Only ${[...folders][0]}/ draws ${block}, and page.css says what every place shares. Dress it in the sheet of the part that draws it`;
    }
  }
}

const HAS_NO_GROUND = excepted("HAS_NO_GROUND of lint/page/dress.mjs", {
  "parts/rows.tsx Row": "a row lies among others of its kind on one card, with a mark at its end that turns",
  "session/menu.tsx MenuTab": "the tab's shape is drawn inside it, so that it can be tapped beyond its edge",
  "session/naming_card.tsx NamingCard": "the switch at the end of the line shows that the line is tapped",
  "session/start_up.tsx Foot": "the loading bar grows into the button, and is its ground",
  "session/start_up.tsx WhileFilling":
    "Cancel is in the blue of what is tapped, and quieter than the bar it stands over",
  "session/words.tsx ShowsOriginal": "a mark among a caption's words would break the line if it had a ground",
});

const isPlainly = ({ type }) => type === "class" || type === "tag";

function* grounded(sheet) {
  for (const rule of rulesIn(sheet)) {
    if (declarationsIn(rule).some(({ prop, value }) => prop === "background" && value !== "none")) {
      yield* selectorsOf(rule)
        .map((selector) => compoundsIn(selector).at(-1).parts)
        .filter((parts) => parts.every(isPlainly))
        .flatMap((parts) => parts.filter(({ type }) => type === "class").map(({ value }) => value));
    }
  }
}

export function* tappedBare(sheets, { elements }) {
  const grounds = new Set(sheets.flatMap((sheet) => [...grounded(sheet)]));
  const bare = elements.filter(({ tag, words }) => tag === "button" && [...words].every((word) => !grounds.has(word)));
  for (const { of, words } of bare) {
    if (!HAS_NO_GROUND.lets(componentAround(of.node, of.page))) {
      yield `${SRC}${of.page.path}:${of.page.lineOf(of.node)}: parts.no-shape: Worn as ${[...words].join(" ")}, this button is bare words with no ground behind them, so nobody sees that it can be tapped. Draw it with QuietButton, or give its class a background. If what it stands on shows it, name the part in HAS_NO_GROUND of lint/page/dress.mjs, with why`;
    }
  }
}

export function* wornInVain(sheets, { elements }) {
  const owners = ownersIn(sheets);
  const named = sheets.map((sheet) => [sheet.path, new Set(classesNamed(sheet))]);
  const worn = elements
    .filter(({ of }) => of !== null)
    .flatMap(({ words, of }) => [...words].map((word) => ({ word, ...of })))
    .filter(({ word }) => !(word.includes(UNKNOWN) || word === "icon"));
  for (const { word, page, node } of worn) {
    const at = `${SRC}${page.path}:${page.lineOf(node)}`;
    const dressing = named.filter(([, names]) => names.has(word)).map(([path]) => path);
    const [sheet] = owners.get(word) ?? [];
    if (dressing.length === 0) {
      yield `${at}: looks.unstyled: No sheet dresses the class ${word}, so it does nothing. Take it out, or write it as the sheet does`;
    } else if (sheet !== undefined && dressing.every((path) => !isNear(path, page))) {
      yield `${at}: parts.worn: ${word} is how a part drawn beside ${sheet} looks, and here it is worn by a copy of that part. Draw the part itself, and teach it whatever this needs`;
    }
  }
}

function* classesNamed(sheet) {
  for (const [, name] of rulesIn(sheet).flatMap(({ selector }) => [...selector.matchAll(/\.([a-z][\w-]*)/g)])) {
    yield name;
  }
}

export function* classesInCore(sheets, pages) {
  const named = new Set(sheets.flatMap((sheet) => [...classesNamed(sheet)]).filter((name) => name.includes("-")));
  for (const page of pages.filter((each) => each.isIn("core/"))) {
    for (const node of [...within(page.file)].filter((each) => isWords(each) && named.has(each.text))) {
      yield `${SRC}${page.path}:${page.lineOf(node)}: looks.in-core: ${node.text} is a class of a sheet, and core/ knows nothing of how things look. Give a kind that says what is so, and let the view choose the class`;
    }
  }
}
