import { existsSync } from "node:fs";
import { SRC } from "./reading.mjs";

const FEWEST_WORDS = 5;
const TABLES = [];

const wordsOf = (reason) => new Set(reason.toLowerCase().match(/\p{L}{2,}/gu));

const spelledOut = (entries) =>
  Object.entries(entries).flatMap(([where, said]) =>
    typeof said === "string" ? [[where, said]] : said.names.map((name) => [`${where} ${name}`, said.why]),
  );

class Table {
  #named;
  #reasons;
  #needed = new Map();

  constructor(named, entries) {
    this.#named = named;
    this.#reasons = new Map(spelledOut(entries));
  }

  names(one) {
    return this.#reasons.has(one);
  }

  lets(one) {
    return this.letsOnce(one, null);
  }

  letsOnce(one, place) {
    const isNamed = this.#reasons.has(one);
    if (isNamed && !this.#needed.has(one)) {
      this.#needed.set(one, place);
    }
    return isNamed && this.#needed.get(one) === place;
  }

  letsAll(ones) {
    return ones.map((one) => this.lets(one)).every(Boolean);
  }

  *wrongIn(top) {
    const [, table, file] = /^(\S+) of (\S+)$/.exec(this.#named);
    for (const [one, reason] of this.#reasons) {
      const at = `${file}:1: `;
      const [place] = one.split(" ");
      if (wordsOf(reason).size < FEWEST_WORDS) {
        yield `${at}exceptions.reason: ${table} lets ${one} be, and "${reason}" doesn't say why. Say what goes wrong for a person if the rule is kept here, or keep the rule`;
      }
      if (place.includes("*") || place.endsWith("/") || (place.includes("/") && !existsSync(`${top}/${SRC}${place}`))) {
        yield `${at}exceptions.one: ${table} names ${one}, which is no file of the page. Name the one file and what in it is let be`;
      } else if (!this.#needed.has(one)) {
        yield `${at}exceptions.unneeded: ${table} lets ${one} be, as "${reason}". Nothing there does it now. If you took that out and its reason still holds, put it back. If not, take this out`;
      }
    }
  }
}

export function excepted(named, entries) {
  const table = new Table(named, entries);
  TABLES.push(table);
  return table;
}

export const alike = (names, why) =>
  Object.fromEntries(names.split(names.includes(",") ? ", " : " ").map((name) => [name, why]));

export function* wrongExceptions(top) {
  for (const table of TABLES) {
    yield* table.wrongIn(top);
  }
}
