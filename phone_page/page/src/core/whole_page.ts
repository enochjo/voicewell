import { type ByKind, read } from "../wire/read";
import { type ToPhone, toPhone } from "../wire/session_messages";
import { askedAgain } from "./account";
import { conversationHandlers, conversationTold } from "./conversation";
import { endingAnswers, endingHandlers, sessionEnded } from "./ending";
import { onAnswer } from "./front_desk";
import type { Happening, PlaceHappening, SignInHappening } from "./happening";
import { type PageHeld, pageIn, sealed, type WholePage } from "./held";
import { hostLinkMark, invitationHandlers } from "./invitation";
import { joiningAnswers, joiningHandlers, letIn, opened } from "./joining";
import { keeping, readKept } from "./kept";
import { languageHandlers, readableOf } from "./languages";
import { membersAnswers, membersHandlers } from "./members";
import { membershipAnswers, membershipHandlers } from "./membership";
import { menuHandlers } from "./menu";
import { micHandlers } from "./mic";
import type { Place } from "./place";
import type { SignInState } from "./sign_in";
import { checking, signInHandlers } from "./signing_in";
import { askingForSpeechModels } from "./speech_models";
import { signInChangedOn, startAnswers, startHandlers } from "./start";
import { assertShowing, type Effect, type Handlers, type SignInStep, type Step, unchanged } from "./step";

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
  const mark = hostLinkMark(address);
  const { signIn, effects } = checking(mark === null ? kept : { ...kept, signIn: mark });
  const linked: readonly Effect[] = mark === null ? [] : [keeping({ signIn: mark }), { kind: "leave_link" }];
  const placed = opened(address, kept.lastStart?.speaks ?? readableOf(languages), kept.key);
  return { page: sealed({ place: placed.place, signIn }), effects: [...linked, ...effects, ...placed.effects] };
}

export function pageAfter(page: PageHeld, happening: Happening): PageStep {
  const whole = pageIn(page);
  const { place, signIn } = whole;
  const placed = isOf(PLACE_HANDLERS, happening) ? placeAfter(happening.kind, whole, happening) : unchanged(place);
  const signed = isOf(signInHandlers, happening)
    ? signInAfter(happening.kind, signIn, happening)
    : { signIn, effects: [] };
  const told = asksAgain({ was: place, now: placed.place })
    ? askedAgain(signed.signIn)
    : { signIn: signed.signIn, effects: [] };
  const priced =
    told.signIn.kind === "signed_in" && isOnModels(placed.place) && !isOnModels(place)
      ? [askingForSpeechModels(told.signIn, 0)]
      : [];
  return {
    page: sealed({ place: signInChangedOn(placed.place, { was: signIn, now: told.signIn }), signIn: told.signIn }),
    effects: [...signed.effects, ...told.effects, ...priced, ...placed.effects],
  };
}

function isOf<Kind extends Happening["kind"]>(
  handlers: Readonly<Record<Kind, unknown>>,
  happening: Happening,
): happening is Extract<Happening, { readonly kind: Kind }> {
  return happening.kind in handlers;
}

function placeAfter<Kind extends PlaceHappening["kind"]>(
  kind: Kind,
  { place, signIn }: WholePage,
  happening: ByKind<PlaceHappening>[Kind],
): Step {
  return PLACE_HANDLERS[kind](place, happening, signIn);
}

function signInAfter<Kind extends SignInHappening["kind"]>(
  kind: Kind,
  signIn: SignInState,
  happening: ByKind<SignInHappening>[Kind],
): SignInStep {
  return signInHandlers[kind](signIn, happening);
}

function asksAgain({ was, now }: { readonly was: Place; readonly now: Place }): boolean {
  const before = openOn(was);
  return openOn(now).some((part) => !before.includes(part)) || (allOver(now) && !allOver(was));
}

const isOnModels = (place: Place) => place.kind === "start" && place.open === "models";

function openOn(place: Place): readonly ("account" | "refund" | "credits" | "groups")[] {
  if (place.kind !== "start") {
    return place.kind === "in_session" && place.menu.out && place.menu.row === "credits" ? ["credits"] : [];
  }
  switch (place.open) {
    case "account":
      return place.row === "refund" ? ["account", "refund"] : ["account"];
    case "groups":
    case "new_group":
    case "members":
      return ["groups"];
    case "languages":
    case "models":
    case null:
      return [];
  }
}

const allOver = (place: Place) => place.kind === "start" && place.cancelling === null;

const PLACE_ANSWERS = {
  ...startAnswers,
  ...membersAnswers,
  ...joiningAnswers,
  ...endingAnswers,
  ...membershipAnswers,
};

const PLACE_HANDLERS: Handlers<PlaceHappening> = {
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
  message_arrived: (place, { text }) => {
    const message = read(text, toPhone);
    return message === null ? unchanged(place) : afterTold(place, message);
  },
  front_desk_answered: (place, answered) =>
    onAnswer({ handlers: PLACE_ANSWERS, handled: [] }, place, answered) ?? unchanged(place),
};

function afterTold(place: Place, message: ToPhone): Step {
  if (message.kind === "let_in") {
    return letIn(place, message);
  }
  assertShowing(place, "in_session");
  switch (message.kind) {
    case "hosts_credits":
      return { place: { ...place, creditsLow: message.low }, effects: [] };
    case "session_ended":
      return sessionEnded(place, false);
    default:
      return conversationTold(place, message);
  }
}
