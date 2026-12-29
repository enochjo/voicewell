import { type ByKind, read } from "../wire/read";
import { type ToPhone, toPhone } from "../wire/session_messages";
import { askedAgain } from "./account";
import { conversationHandlers, conversationTold } from "./conversation";
import { endingAnswers, endingHandlers, endingTold } from "./ending";
import { type Answered, answerIn, isAskedOf, type Replied } from "./front_desk";
import type { Happening, PlaceHappening, SignInHappening } from "./happening";
import { type PageHeld, pageIn, sealed, sealedAtFirst, type WholePage } from "./held";
import { invitationHandlers } from "./invitation";
import { joiningAnswers, joiningHandlers, joiningTold, opened } from "./joining";
import { readKept } from "./kept";
import { languageHandlers, readableOf } from "./languages";
import { membersAnswers, membersHandlers } from "./members";
import { membershipAnswers, membershipHandlers } from "./membership";
import { menuHandlers } from "./menu";
import { micHandlers } from "./mic";
import type { Place, PlaceOf } from "./place";
import type { SignInState } from "./sign_in";
import { checking, signInAnswered, signInHandlers } from "./signing_in";
import { signInChanged, startAnswers, startHandlers } from "./start";
import { type Effect, type Handlers, onlyHappensAt, type PlaceAnswers, type Stepped, stays, stepOf } from "./step";

export interface PageStep {
  readonly page: PageHeld;
  readonly effects: readonly Effect[];
}

export interface PageOpening {
  readonly address: string;
  readonly languages: readonly string[];
  readonly kept: string | null;
}

export function pageOpened({ address, languages, kept: text }: PageOpening): PageStep {
  const kept = readKept(text);
  const signed = checking(kept);
  const placed = opened(address, kept.lastStart?.speaks ?? readableOf(languages), kept.key);
  return {
    page: sealedAtFirst({ place: placed.to, signIn: signed.to }),
    effects: [...signed.effects, ...placed.effects],
  };
}

export function pageAfter(page: PageHeld, happening: Happening): PageStep {
  const whole = pageIn(page);
  const { place, signIn } = whole;
  const placed = placeAfter(whole, happening);
  const signed = signInAfter(signIn, happening);
  const told = asksAgain({ was: place, now: placed.to }) ? stepOf(askedAgain, signed.to) : stays(signed.to);
  return {
    page: sealed({ place: stepOf(signInChanged, placed.to, { was: signIn, now: told.to }), signIn: told }),
    effects: [...signed.effects, ...told.effects, ...placed.effects],
  };
}

function placeAfter({ place, signIn }: WholePage, happening: Happening): Stepped<Place> {
  if (happening.kind === "front_desk_answered") {
    return placeAnswered(place, happening);
  }
  const told = messageIn(happening) ?? happening;
  return isOf(PLACE_HANDLERS, told) ? placeStep(told.kind, { place, signIn }, told) : stays(place);
}

const messageIn = (happening: Happening) =>
  happening.kind === "message_arrived" ? read(happening.text, toPhone) : null;

function placeStep<Kind extends keyof ByKind<PlaceTold>>(
  kind: Kind,
  { place, signIn }: WholePage,
  told: ByKind<PlaceTold>[Kind],
): Stepped<Place> {
  return stepOf(PLACE_HANDLERS[kind], place, told, signIn);
}

function placeAnswered(place: Place, { asked, text, at }: Answered): Stepped<Place> {
  return isAskedOf(PLACE_ANSWERS, asked) ? answeredTo(asked.kind, place, { asked, text, at }) : stays(place);
}

function answeredTo<Name extends keyof typeof PLACE_ANSWERS>(
  name: Name,
  place: Place,
  { asked, text, at }: Replied<Name> & Pick<Answered, "text">,
): Stepped<Place> {
  return stepOf(PLACE_ANSWERS[name], place, answerIn(name, text), { asked, at });
}

function signInAfter(signIn: SignInState, happening: Happening): Stepped<SignInState> {
  if (happening.kind === "front_desk_answered") {
    return signInAnswered(signIn, happening);
  }
  return isOf(signInHandlers, happening) ? signInStep(happening.kind, signIn, happening) : stays(signIn);
}

function signInStep<Kind extends keyof typeof signInHandlers>(
  kind: Kind,
  signIn: SignInState,
  happening: ByKind<SignInHappening>[Kind],
): Stepped<SignInState> {
  return stepOf(signInHandlers[kind], signIn, happening);
}

function isOf<Each extends { readonly kind: string }, Kind extends Each["kind"]>(
  handlers: Readonly<Record<Kind, unknown>>,
  told: Each,
): told is Extract<Each, { readonly kind: Kind }> {
  return told.kind in handlers;
}

function asksAgain({ was, now }: { readonly was: Place; readonly now: Place }): boolean {
  const before = openOn(was);
  return openOn(now).some((part) => !before.includes(part)) || (allOver(now) && !allOver(was));
}

function openOn(place: Place): readonly ("account" | "refund" | "credits" | "groups")[] {
  switch (place.kind) {
    case "start":
      return openAtStart(place);
    case "in_session":
      return isOnCredits(place) ? ["credits"] : [];
    case "starting_up":
    case "joining":
    case "session_ended":
      return [];
  }
}

const isOnCredits = ({ menu }: PlaceOf<"in_session">): boolean => menu.out && menu.row === "credits";

const isOnRefund = ({ row }: PlaceOf<"start">): boolean => row === "refund";

function openAtStart(place: PlaceOf<"start">): ReturnType<typeof openOn> {
  switch (place.open) {
    case "account":
      return isOnRefund(place) ? ["account", "refund"] : ["account"];
    case "groups":
    case "new_group":
    case "members":
      return ["groups"];
    case "languages":
    case null:
      return [];
  }
}

const allOver = (place: Place) => place.kind === "start" && place.cancelling === null;

const PLACE_ANSWERS: PlaceAnswers<
  keyof (typeof startAnswers &
    typeof membersAnswers &
    typeof joiningAnswers &
    typeof endingAnswers &
    typeof membershipAnswers)
> = {
  ...startAnswers,
  ...membersAnswers,
  ...joiningAnswers,
  ...endingAnswers,
  ...membershipAnswers,
};

type PlaceTold = PlaceHappening | ToPhone;

const PLACE_HANDLERS: Handlers<PlaceTold> = {
  ...languageHandlers,
  ...startHandlers,
  ...membersHandlers,
  ...joiningHandlers,
  ...micHandlers,
  ...conversationHandlers,
  ...menuHandlers,
  ...invitationHandlers,
  ...endingHandlers,
  ...membershipHandlers,
  ...joiningTold,
  ...conversationTold,
  ...endingTold,
  hosts_credits: onlyHappensAt({
    in_session: (place, { low }) => ({ to: { ...place, creditsLow: low }, effects: [] }),
  }),
};
