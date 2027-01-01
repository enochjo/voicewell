import { isBubbleRow } from "../session_parts";
import {
  AT_FIRST,
  isPausedAt,
  type Measured,
  NOT_DRAWN,
  type PageWords,
  type PlaceKept,
  placeLeft,
  placeRested,
  placeScrolled,
  placeSettled,
  type Standing,
  stillFrom,
} from "./place";

const SEEN_PX = 0.1;

export interface PageFollowed {
  readonly place: PlaceKept;
  readonly hand: { readonly isDown: boolean; readonly moves: "nobody" | "the reader" | "nobody known" };
  readonly sizes: "as drawn" | "just changed";
  readonly covered: boolean;
  readonly stands: Standing;
  readonly end: number;
  readonly scrolledTo: number;
  readonly owed: number;
}

interface PageAt {
  readonly scrolledTo: number;
  readonly end: number;
}

interface Looked extends PageAt {
  readonly pageWords: PageWords | typeof NOT_DRAWN;
}

export type FollowingHappening =
  | { readonly kind: "touched" }
  | { readonly kind: "lifted"; readonly isDown: boolean }
  | { readonly kind: "hand_moved" }
  | ({ readonly kind: "scrolled"; readonly pageWords: PageWords } & PageAt)
  | ({ readonly kind: "resized" } & PageAt)
  | { readonly kind: "went_still" }
  | { readonly kind: "drawn" }
  | { readonly kind: "latest_tapped" }
  | { readonly kind: "covered"; readonly covered: boolean }
  | ({ readonly kind: "measured" } & PageAt & Measured)
  | { readonly kind: "stands"; readonly scrolledTo: number };

export type FollowingMove =
  | { readonly kind: "measures" }
  | { readonly kind: "waits_until_still" }
  | { readonly kind: "waits_until_drawn" }
  | { readonly kind: "scrolls"; readonly to: number }
  | { readonly kind: "scrolls_smoothly"; readonly to: number }
  | { readonly kind: "draws"; readonly owed: number }
  | {
      readonly kind: "glides";
      readonly was: number;
      readonly now: number;
      readonly after: "what stood" | "the invitation";
    };

export interface FollowingStep {
  readonly page: PageFollowed;
  readonly moves: readonly FollowingMove[];
}

type On<Kind extends FollowingHappening["kind"]> = Extract<FollowingHappening, { readonly kind: Kind }>;

const MEASURES: FollowingMove = { kind: "measures" };
const WAITS_UNTIL_STILL: FollowingMove = { kind: "waits_until_still" };
const WAITS_UNTIL_DRAWN: FollowingMove = { kind: "waits_until_drawn" };

export const followedAtFirst = (covered: boolean): PageFollowed => ({
  place: AT_FIRST,
  hand: { isDown: false, moves: "nobody" },
  sizes: "as drawn",
  covered,
  stands: { from: 0, clock: 0, wide: 0, rows: new Map() },
  end: 0,
  scrolledTo: 0,
  owed: 0,
});

export const isPaused = ({ place }: PageFollowed) => isPausedAt(place);

export function after(page: PageFollowed, happening: FollowingHappening): FollowingStep {
  switch (happening.kind) {
    case "touched":
      return { page: { ...page, hand: { ...page.hand, isDown: true } }, moves: [] };
    case "lifted":
      return lifted(page, happening);
    case "hand_moved":
      return movedBy(page, "the reader");
    case "scrolled":
      return scrolled(page, happening);
    case "resized":
      return resized(page, happening);
    case "went_still":
      return wentStill(page);
    case "drawn":
      return { page: { ...page, sizes: "as drawn" }, moves: [] };
    case "latest_tapped":
      return latestTapped(page);
    case "covered":
      return { page: { ...page, covered: happening.covered }, moves: [MEASURES] };
    case "measured":
      return measured(page, happening);
    case "stands":
      return { page: { ...page, scrolledTo: happening.scrolledTo }, moves: [] };
  }
}

function movedBy(page: PageFollowed, moves: PageFollowed["hand"]["moves"]): FollowingStep {
  return { page: { ...page, hand: { ...page.hand, moves } }, moves: [WAITS_UNTIL_STILL] };
}

function lifted(page: PageFollowed, { isDown }: On<"lifted">): FollowingStep {
  const moves = page.hand.moves === "nobody" ? "nobody known" : page.hand.moves;
  return movedBy({ ...page, hand: { isDown, moves } }, moves);
}

function wentStill(page: PageFollowed): FollowingStep {
  const still: PageFollowed = { ...page, hand: { ...page.hand, moves: "nobody" } };
  return page.hand.isDown
    ? { page: still, moves: [] }
    : { page: { ...still, place: placeRested(page.place) }, moves: [MEASURES] };
}

function latestTapped(page: PageFollowed): FollowingStep {
  const asked = movedBy({ ...page, place: placeLeft(page.place) }, "the reader");
  return { page: asked.page, moves: [...asked.moves, { kind: "scrolls_smoothly", to: page.end - page.owed }] };
}

function scrolled(page: PageFollowed, at: On<"scrolled">): FollowingStep {
  const goesOn = page.hand.moves === "nobody" ? [] : [WAITS_UNTIL_STILL];
  const { page: now, moves } = Math.abs(at.end - page.end) >= 1 ? resized(page, at) : lookedAt(page, at);
  return { page: now, moves: [...goesOn, ...moves] };
}

function resized(page: PageFollowed, at: PageAt): FollowingStep {
  const { page: now, moves } = lookedAt({ ...page, sizes: "just changed" }, { ...at, pageWords: NOT_DRAWN });
  return { page: now, moves: [WAITS_UNTIL_DRAWN, ...moves, MEASURES] };
}

function lookedAt(page: PageFollowed, { scrolledTo, end, pageWords }: Looked): FollowingStep {
  if (isWhereItWas(page, { scrolledTo, end })) {
    return { page, moves: [] };
  }
  const { hand, sizes, stands } = page;
  if (hand.moves !== "the reader" && sizes === "just changed") {
    const { page: now, moves } = movedBy({ ...page, sizes: "as drawn" }, "nobody known");
    const owed = stands.from - scrolledTo;
    return { page: { ...now, scrolledTo, owed }, moves: [...moves, { kind: "draws", owed }] };
  }
  const { page: now, moves } = movedBy({ ...page, scrolledTo }, "the reader");
  const owed = owedStill(page.owed, { scrolledTo, end });
  const draws: FollowingMove = { kind: "draws", owed };
  if (page.covered) {
    return { page: { ...now, owed, stands: { ...stands, from: scrolledTo + owed } }, moves: [draws, ...moves] };
  }
  if (hand.moves === "the reader" || hand.moves === "nobody") {
    return { page: readerAt({ ...now, owed }, pageWords), moves: [draws, ...moves] };
  }
  const allAlong = readerAt({ ...now, owed: 0 }, pageWords);
  const glides: FollowingMove = { kind: "glides", was: stands.from, now: scrolledTo, after: "what stood" };
  return { page: allAlong, moves: [...moves, { kind: "draws", owed: 0 }, glides] };
}

function isWhereItWas({ scrolledTo: was }: PageFollowed, { scrolledTo: now, end }: PageAt): boolean {
  const isKeptWithinTheEnd = end < was && now < was && now > end - 1;
  return isKeptWithinTheEnd || Math.abs(now - was) < SEEN_PX;
}

function owedStill(owed: number, { scrolledTo, end }: PageAt): number {
  return owed > 0 ? Math.min(owed, Math.max(0, end - scrolledTo)) : Math.max(owed, Math.min(0, -scrolledTo));
}

function readerAt(page: PageFollowed, pageWords: Looked["pageWords"]): PageFollowed {
  const from = page.scrolledTo + page.owed;
  const stands = { ...page.stands, from };
  const by = from - page.stands.from;
  return { ...page, stands, place: placeScrolled(page.place, { stands, by, end: page.end, pageWords }) };
}

function measured(page: PageFollowed, happening: On<"measured">): FollowingStep {
  const { scrolledTo, conversing, rows, clock, wide, end } = happening;
  const { place, from } = page.covered
    ? { place: page.place, from: stillFrom(page.stands, { rows, end }) }
    : placeSettled(page.place, happening);
  const begins = conversing && !isOfConversation(page.stands);
  const glides: FollowingMove = {
    kind: "glides",
    was: begins ? from : page.stands.from,
    now: from,
    after: begins ? "the invitation" : "what stood",
  };
  const now = { ...page, place, end, stands: { from, clock, wide, rows } };
  if (page.hand.isDown || page.hand.moves !== "nobody") {
    const owed = from - scrolledTo;
    return { page: { ...now, scrolledTo, owed }, moves: [{ kind: "draws", owed }, glides] };
  }
  return { page: { ...now, owed: 0 }, moves: [{ kind: "scrolls", to: from }, glides] };
}

const isOfConversation = ({ rows }: Standing) => [...rows.keys()].some(isBubbleRow);
