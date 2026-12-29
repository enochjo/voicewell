import { type ByKind, read } from "../wire/read";
import { type ToPhone, toPhone } from "../wire/session_messages";
import { askedAgain } from "./account";
import { conversationHandlers, conversationTold } from "./conversation";
import { endingAnswers, endingHandlers, endingTold } from "./ending";
import { type Answered, answerIn, isAskedOf, type Replied } from "./front_desk";
import type { Happening, PlaceHappening, SignInHappening } from "./happening";
import { type PageHeld, type PageStep, pageIn, sealed, sealedAtFirst, type WholePage } from "./held";
import { invitationHandlers } from "./invitation";
import { joiningAnswers, joiningHandlers, joiningTold, opened } from "./joining";
import { readKept } from "./kept";
import { languageHandlers, readableOf } from "./languages";
import { changes, type StepTo, stays } from "./machine";
import { membersAnswers, membersHandlers } from "./members";
import { membershipAnswers, membershipHandlers } from "./membership";
import { menuHandlers } from "./menu";
import { micHandlers } from "./mic";
import type { Place, PlaceOf } from "./place";
import type { SignInState } from "./sign_in";
import { checking, signInAnswered, signInHandlers } from "./signing_in";
import { signInChanged, startAnswers, startHandlers } from "./start";
import { type Handlers, onlyHappensAt, type PlaceAnswers, stepOf } from "./step";

export interface PageOpening {
  readonly address: string;
  readonly languages: readonly string[];
  readonly kept: string | null;
}

export function pageOpened({ address, languages, kept: text }: PageOpening): PageStep {
  const kept = readKept(text);
  const speaks = kept.lastStart?.speaks ?? readableOf(languages);
  return sealedAtFirst({ place: opened({ address, speaks, key: kept.key }), signIn: checking(kept) });
}

export function pageAfter(page: PageHeld, happening: Happening): PageStep {
  const was = pageIn(page);
  const stepped = sealed({ place: placeAfter(was, happening), signIn: signInAfter(was.signIn, happening) });
  const settled = onceChanged({ was, now: pageIn(stepped.page) });
  return { page: settled.page, effects: [...stepped.effects, ...settled.effects] };
}

function onceChanged({ was, now: { place, signIn } }: Readonly<Record<"was" | "now", WholePage>>): PageStep {
  return sealed({
    place: stepOf(signInChanged, place, { was: was.signIn, now: signIn }),
    signIn: asksAgain({ was: was.place, now: place }) ? stepOf(askedAgain, signIn) : stays(signIn, []),
  });
}

function placeAfter({ place, signIn }: WholePage, happening: Happening): StepTo<Place> {
  if (happening.kind === "front_desk_answered") {
    return placeAnswered(place, happening);
  }
  const told = messageIn(happening) ?? happening;
  return isOf(PLACE_HANDLERS, told) ? placeStep(told.kind, { place, signIn }, told) : stays(place, []);
}

const messageIn = (happening: Happening) =>
  happening.kind === "message_arrived" ? read(happening.text, toPhone) : null;

function placeStep<Kind extends keyof ByKind<PlaceTold>>(
  kind: Kind,
  { place, signIn }: WholePage,
  told: ByKind<PlaceTold>[Kind],
): StepTo<Place> {
  return stepOf(PLACE_HANDLERS[kind], place, told, signIn);
}

function placeAnswered(place: Place, { asked, text, at }: Answered): StepTo<Place> {
  return isAskedOf(PLACE_ANSWERS, asked) ? answeredTo(asked.kind, place, { asked, text, at }) : stays(place, []);
}

function answeredTo<Name extends keyof typeof PLACE_ANSWERS>(
  name: Name,
  place: Place,
  { asked, text, at }: Replied<Name> & Pick<Answered, "text">,
): StepTo<Place> {
  return stepOf(PLACE_ANSWERS[name], place, answerIn(name, text), { asked, at });
}

function signInAfter(signIn: SignInState, happening: Happening): StepTo<SignInState> {
  if (happening.kind === "front_desk_answered") {
    return signInAnswered(signIn, happening);
  }
  return isOf(signInHandlers, happening) ? signInStep(happening.kind, signIn, happening) : stays(signIn, []);
}

function signInStep<Kind extends keyof typeof signInHandlers>(
  kind: Kind,
  signIn: SignInState,
  happening: ByKind<SignInHappening>[Kind],
): StepTo<SignInState> {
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

function isOnCredits({ menu }: PlaceOf<"in_session">): boolean {
  switch (menu.row) {
    case "credits":
      return menu.out;
    case "language":
    case "mic":
    case "invite":
    case "end":
    case "member":
    case null:
      return false;
  }
}

function isOnRefund({ row }: PlaceOf<"start">): boolean {
  switch (row) {
    case "refund":
      return true;
    case "credits":
    case "receipt":
    case "voices":
    case "delete_account":
    case null:
      return false;
  }
}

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

function allOver(place: Place): boolean {
  switch (place.kind) {
    case "start":
      return place.cancelling === null;
    case "starting_up":
    case "joining":
    case "in_session":
    case "session_ended":
      return false;
  }
}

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
    in_session: (place, { low }) => changes(place, { creditsLow: low }, []),
  }),
};
