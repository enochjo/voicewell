import values from "postcss-value-parser";
import { DECLARE_TOKENS, declarationsIn, rulesIn } from "./sheets.mjs";

const LEAST_CONTRAST = 4.5;
const LEAST_FOR_A_MARK = 3;
const LEAST_STEP = 0.02;
const GROUNDS = ["--page", "--bubble", "--panel", "--pill", "--surface"];
const OF_WORDS = /^--(?:ink|dim|on-[a-z]+|speaker-\d+|[\w-]+-text)$/;
const SAME_HUE = 15;
const STRONG = 0.1;
const MARKS = { "--mic-on": "--tab" };
const HUES = {
  accent: "--accent",
  corrected: "--corrected",
  danger: "--danger",
  mic: "--mic-on",
  switch: "--switch-on",
};
const MEANINGS = Object.keys(HUES).filter((each) => each !== "accent");
const SAYS_A_VALUE =
  /-(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|twelve|sixteen|twenty|hundred|thousand|half|double|px|r?em|percent|ms|black|blue|brown|gr[ae]y|green|orange|pink|purple|red|white|yellow|light|dark|thin|thick|bold|\d+[a-z]*)(?=-|$)/;
const NAMED_BY_NUMBER = /^--speaker-\d+(?:-fill)?$/;
const CLEAR = [0, 0, 0, 0];
const TOKENS = "phone_page/page/src/look/tokens.css";

const channel = (text) => (text.endsWith("%") ? Number.parseFloat(text) / 100 : Number(text));

const ofHex = (hex) => {
  const pairs = hex.length === 4 ? [...hex.slice(1)].map((each) => each + each) : hex.slice(1).match(/../g);
  const [red, green, blue, seen] = pairs.map((each) => Number.parseInt(each, 16));
  return [red, green, blue, seen === undefined ? 1 : seen / 255];
};

const mixed = (one, other, share) => {
  const seen = one[3] * share + other[3] * (1 - share);
  const each = [0, 1, 2].map((at) =>
    seen === 0 ? 0 : (one[at] * one[3] * share + other[at] * other[3] * (1 - share)) / seen,
  );
  return [...each, seen];
};

const over = ([red, green, blue, seen], ground) =>
  [red, green, blue].map((one, at) => one * seen + ground[at] * (1 - seen));

function ofWord(word) {
  if (word === "transparent") {
    return CLEAR;
  }
  return /^#[\da-f]{3,8}$/i.test(word) ? ofHex(word) : null;
}

class Colours {
  #declared;

  constructor(declared) {
    this.#declared = declared;
  }

  of(token) {
    const said = this.#declared.get(token);
    return said === undefined ? null : this.#read(values(said).nodes.filter(({ type }) => type !== "comment"));
  }

  #read(nodes) {
    const [node, ...rest] = nodes;
    if (rest.length > 0 || node === undefined) {
      return null;
    }
    if (node.type === "word") {
      return ofWord(node.value);
    }
    return node.type === "function" ? this.#worked(node) : null;
  }

  #said(node) {
    return node.type === "function" && node.value === "var"
      ? (this.#declared.get(node.nodes[0].value) ?? "")
      : values.stringify(node);
  }

  #worked({ value, nodes }) {
    if (value === "var") {
      return this.of(nodes[0].value);
    }
    const parts = nodes.filter(({ type }) => type !== "space" && type !== "div");
    if (/^rgba?$/.test(value)) {
      const [red, green, blue, seen = "1"] = parts.map((each) => this.#said(each));
      return [Number(red), Number(green), Number(blue), channel(seen)];
    }
    return value === "color-mix" ? this.#mixed(parts.slice(2)) : null;
  }

  #mixed([one, second, third]) {
    const share = channel(this.#said(second));
    const from = this.#read([one]);
    const to = this.#read([third]);
    return from === null || to === null ? null : mixed(from, to, share);
  }
}

const straight = (one) => {
  const share = one / 255;
  return share <= 0.040_45 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
};

const brightness = ([red, green, blue]) => 0.2126 * straight(red) + 0.7152 * straight(green) + 0.0722 * straight(blue);

function contrast(one, other) {
  const [dark, light] = [brightness(one), brightness(other)].toSorted((a, b) => a - b);
  return (light + 0.05) / (dark + 0.05);
}

function seenAs(colour) {
  const [red, green, blue] = colour.map(straight);
  const long = Math.cbrt(0.412_221_470_8 * red + 0.536_332_536_3 * green + 0.051_445_994_5 * blue);
  const middle = Math.cbrt(0.211_903_498_2 * red + 0.680_699_545_1 * green + 0.107_396_956_6 * blue);
  const short = Math.cbrt(0.088_302_461_9 * red + 0.281_718_837_6 * green + 0.629_978_700_5 * blue);
  return [
    0.210_454_255_3 * long + 0.793_617_785 * middle - 0.004_072_046_8 * short,
    1.977_998_495_1 * long - 2.428_592_205 * middle + 0.450_593_709_9 * short,
    0.025_904_037_1 * long + 0.782_771_766_2 * middle - 0.808_675_766 * short,
  ];
}

const stepBetween = (one, other) => {
  const [first, second] = [seenAs(one), seenAs(other)];
  return Math.hypot(...first.map((each, at) => each - second[at]));
};

function groundsOf(token, declared) {
  const [, on] = /^--on-([a-z]+)$/.exec(token) ?? [];
  if (on !== undefined) {
    return [`--${on}`];
  }
  const own = [`${token}-fill`, token.replace(/-text$/, "-wash")].filter(
    (each) => each !== token && declared.has(each),
  );
  return /^--speaker-/.test(token) ? ["--page", ...own] : [...GROUNDS, ...own];
}

const seenOn = (token, { declared }) =>
  OF_WORDS.test(token)
    ? groundsOf(token, declared).map((ground) => ({ ground, least: LEAST_CONTRAST }))
    : [MARKS[token]].filter(Boolean).map((ground) => ({ ground, least: LEAST_FOR_A_MARK }));

function* tooPale({ prop, at }, told) {
  const { colours } = told;
  const drawn = colours.of(prop);
  for (const { ground, least } of drawn === null ? [] : seenOn(prop, told)) {
    const behind = over(colours.of(ground), over(colours.of("--page"), [255, 255, 255]));
    const found = contrast(over(drawn, behind), behind);
    if (found < least) {
      yield `${at}: tokens.pale: ${prop} on ${ground} stands out ${found.toFixed(2)} to 1, and many people can't make it out below ${least} to 1. Use --ink or --dim, or make it darker`;
    }
  }
}

function* tooClose(named, { colours }) {
  const own = named.filter(({ value }) => !/^var\([^)]*\)$/.test(value));
  const seen = own.map((each) => [each, colours.of(each.prop)]).filter(([, colour]) => colour !== null);
  for (const [at, [one, colour]] of seen.entries()) {
    const near = seen
      .slice(0, at)
      .find(([, before]) => before[3] === colour[3] && stepBetween(colour, before) < LEAST_STEP);
    if (near !== undefined) {
      yield `${one.at}: tokens.close: Nobody can tell ${one.prop} from ${near[0].prop}, so the page has two colours for one. Write var(${near[0].prop}), or make them clearly differ`;
    }
  }
}

function* misnamed({ prop, value, at }) {
  if (SAYS_A_VALUE.test(prop) && !NAMED_BY_NUMBER.test(prop)) {
    yield `${at}: tokens.job: ${prop} says how much or which colour, so it lies once the value changes. Name what it is for`;
  }
  for (const meaning of MEANINGS.filter((each) => value.includes(`var(--${each}`))) {
    if (!prop.startsWith(`--${meaning}`) && prop !== `--on-${meaning}`) {
      yield `${at}: tokens.borrowed: ${prop} borrows the colour of ${meaning}, which means one thing only. Give it a colour with no meaning, such as --ink or --dim`;
    }
  }
}

function hueOf(colour) {
  const [, across, along] = seenAs(colour);
  return { hue: (Math.atan2(along, across) * 180) / Math.PI, strong: Math.hypot(across, along) };
}

function* meansNothing({ prop, value, at }, { colours }) {
  const colour = colours.of(prop);
  const [meaning] = Object.keys(HUES).filter((each) => prop.startsWith(`--${each}`));
  if (colour === null || value.startsWith("var(") || prop.startsWith("--speaker-")) {
    return;
  }
  const { hue, strong } = hueOf(colour);
  const meant = meaning === undefined ? null : colours.of(HUES[meaning]);
  if (strong > STRONG && (meant === null || Math.abs(hue - hueOf(meant).hue) > SAME_HUE)) {
    yield `${at}: tokens.borrowed: ${prop} is a colour of its own, and only ${Object.keys(HUES).join(", ")} and each speaker have one, which means one thing. Give it --ink or --dim, or begin its name with what it means and keep that hue`;
  }
}

function* wornForAnother(sheet) {
  for (const rule of DECLARE_TOKENS.has(sheet.path) ? [] : rulesIn(sheet)) {
    for (const { value, source } of declarationsIn(rule)) {
      const [, meaning] = new RegExp(`var\\(--(${MEANINGS.join("|")})\\b`).exec(value) ?? [];
      if (meaning !== undefined && !rule.selector.includes(meaning)) {
        yield `${sheet.path}:${source.start.line}: tokens.borrowed: The colour of ${meaning} means one thing only, and nothing in "${rule.selector}" says that it is so. Use --ink or --dim, or a class whose name says ${meaning}`;
      }
    }
  }
}

const isSetWhenTight = ({ node }) => node.parent.selector === ":root.tight";

const isAlwaysSet = ({ parent }) =>
  parent.type === "rule" && parent.selector === ":root" && parent.parent.type === "root";

export function tokensIn(sheets) {
  const sheet = sheets.filter(({ path }) => DECLARE_TOKENS.has(path));
  const all = sheet.flatMap(({ path, root }) =>
    declarationsIn(root)
      .filter(({ prop }) => prop.startsWith("--"))
      .map((each) => ({ prop: each.prop, value: each.value, node: each, at: `${path}:${each.source.start.line}` })),
  );
  const always = all.filter(({ node }) => isAlwaysSet(node));
  const tight = new Map(all.filter(isSetWhenTight).map((each) => [each.prop, each]));
  return { all, stands: [always, always.map((each) => tight.get(each.prop) ?? each)] };
}

export function* wrongTokens(sheets) {
  const { all, stands } = tokensIn(sheets);
  yield* stands.flatMap((tokens) => [...wrongColours(tokens)]);
  yield* sheets.flatMap((each) => [...wornForAnother(each)]);
  const declared = new Set(stands[0].map(({ prop }) => prop));
  for (const { prop, at } of all.filter((each) => !declared.has(each.prop))) {
    yield `${at}: tokens.at-times: ${prop} is set only for one way the page stands, and means nothing otherwise. Give it its usual value under :root of ${TOKENS} too`;
  }
}

function* wrongColours(tokens) {
  const declared = new Map(tokens.map(({ prop, value }) => [prop, value]));
  const told = { declared, colours: new Colours(declared) };
  const named = tokens.filter(({ at }) => at.startsWith(TOKENS));
  yield* named.flatMap((each) => [...tooPale(each, told), ...misnamed(each), ...meansNothing(each, told)]);
  yield* tooClose(tokens, told);
}
