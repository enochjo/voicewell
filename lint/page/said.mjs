import { readFileSync } from "node:fs";
import { alike, excepted } from "./excepted.mjs";

export const HOLE = "…";
const LONGEST_SENTENCE = 25;
const NEVER_SHOWN = {
  ...alike("oops, something went wrong, uh oh, whoops", "what happened"),
  ...alike("error, exception, fail, failure, invalid", "what didn't work, and what to do"),
  ...alike("ok, okay, submit", "what the button does"),
  ...alike("log in, log into, login, log on", "Sign in"),
  ...alike("log out, logout, log off", "Sign out"),
  ...alike("click, press", "Tap"),
  retry: "Try again",
  ...alike(
    "administrator, null, request, sorry, timed out, undefined, unexpected, unknown",
    "what is so, in plain words",
  ),
};
const MEANT_OTHERWISE = excepted("MEANT_OTHERWISE of lint/page/said.mjs", {
  card: "it is the card a person pays with, or the graphics card a session runs on",
  invite: "it is the Invite link, or what a person does with it",
  room: "it is the room that people sit in as they talk, on what a search shows of Voicewell",
  score: "it is Anthropic's own, for what may break its rules",
  settings: "they are the browser's own, where a person lets it use the mic",
  token: "it is what a translator charges by, and a Receipt lists each figure",
  tokens: "they are what a translator charges by, and a Receipt lists each figure",
  translation: "it is what the translator was paid for, on a Receipt",
});
const NAMED = /\b(?:credits|gifts?|groups?|invite links?|members?|menu|accounts?(?! id\b))\b/g;
const SHOUTED = excepted("SHOUTED of lint/page/said.mjs", {
  ...alike("ASR, CTC, LLM", "it is part of the name its makers gave a model, which a person looks it up by"),
  NVIDIA: "it is how the company that made the model writes its own name",
});

const glossary = readFileSync(new URL("../../GLOSSARY.md", import.meta.url), "utf8");

const AVOIDED = Object.fromEntries(
  [...glossary.matchAll(/^\*\*([^*]+)\*\*:\n(?:(?!\*\*).*\n)*?_Avoid_: (.+)$/gm)].flatMap(([, term, avoided]) =>
    avoided
      .replaceAll(/\([^)]*\)|, (?:or \w+, )?which .*/g, "")
      .split(",")
      .map((word) => [word.trim().toLowerCase(), term]),
  ),
);

export const plain = (text) =>
  ` ${text
    .toLowerCase()
    .replaceAll(/[^\p{L}\p{N}'’]+/gu, " ")
    .trim()} `;

function formsOf(word) {
  const doubled = /[^aeiou][aeiou][bdgkmnprt]$/.test(word) ? `${word}${word.at(-1)}` : word;
  const short = word.replace(/e$/, "");
  const changed = word.replace(/y$/, "i");
  return [
    ...[word, `${word}s`, `${word}'s`, `${word}es`, `${changed}es`, word.replace(/s$/, "")],
    ...[`${doubled}ed`, `${short}ed`, `${changed}ed`, `${doubled}ing`, `${short}ing`, `${word}ing`],
  ];
}

const phrasesOf = (phrase) => {
  const [first, ...rest] = phrase.split(" ");
  return formsOf(first).map((form) => ` ${[form, ...rest].join(" ")} `);
};

const BETTER = Object.entries({ ...AVOIDED, ...NEVER_SHOWN }).map(([word, better]) => ({
  word,
  better,
  forms: phrasesOf(word),
}));

const isWholeSentence = (text) => /[.!?]$/.test(text);

export const sentencesIn = (text) =>
  text
    .split(/(?<=[.!?])\s+/)
    .map((sentence) => `${plain(sentence.replaceAll(HOLE, " 0 ")).trim()}${isWholeSentence(sentence) ? "." : ""}`)
    .filter((sentence) => sentence.includes(" "));

export const countOf = (text) => plain(text).trim().split(" ").length;

const AN_AMOUNT = /[$€£¥₩]|\d\s?(?:dollars?|cents?|euros?|pounds?|won)\b/i;

export function neverSaid(text) {
  if (AN_AMOUNT.test(text)) {
    return "This amount of money is typed in by hand, and goes on being read once the price has changed. Show the Money that the Front desk gives, or say it without the amount";
  }
  const said = plain(text.replaceAll("’", "'"));
  const found = BETTER.find(
    ({ word, forms }) => forms.some((form) => said.includes(form)) && !MEANT_OTHERWISE.lets(word),
  );
  if (found !== undefined) {
    return `Nobody using Voicewell should read "${found.word}", in any form. Say ${found.better}. If it means something else here, name it in MEANT_OTHERWISE of lint/page/said.mjs, with why`;
  }
  const [small] = text.match(NAMED) ?? [];
  return small === undefined
    ? null
    : `"${small}" is a name of ours, and is written as GLOSSARY.md writes it, with a capital, wherever a person reads it`;
}

export const isUncalm = (text) =>
  /[^\p{L}\p{M}\p{N}\s.,:;?'‘’“”"()–·/%&@+…$€£¥₩-]|\bcode \d|\b[45]\d\d\b|[\u2000-\u200A\u3000]/u.test(text) ||
  !SHOUTED.letsAll(text.match(/\b\p{Lu}{3,}\b/gu) ?? []) ||
  sentencesIn(text).some((sentence) => countOf(sentence) > LONGEST_SENTENCE);

export const CALMLY =
  "Voicewell speaks shortly and calmly. Take out the exclamation, the capitals, the picture or sign, which parts/icons.tsx draws, the code or the spaces that only make room, make a button's label a verb phrase of four words at most, with a capital and no full stop, and a sentence 25 words at most";
