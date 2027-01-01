import { type ByKind, read } from "../wire/read";
import { type ToPhone, toPhone } from "../wire/session_messages";
import { askedAgain } from "./account_asks";
import { judged, onAnswer } from "./answers_wanted";
import { conversationHandlers, conversationTold } from "./conversation";
import { endingAnswers, endingHandlers, sessionEnded } from "./ending";
import type { Happening, PlaceHappening, SignInHappening } from "./happening";
import { type PageHeld, pageIn, sealed, type WholePage } from "./held";
import { hostLinkIn, invitationHandlers } from "./invitation";
import { joiningAnswers, joiningHandlers, letIn, opened } from "./joining";
import { readKept } from "./kept";
import { languageHandlers, readableOf } from "./languages";
import { membershipAnswers, membershipHandlers } from "./membership";
import { menuHandlers } from "./menu";
import { micHandlers } from "./mic";
import type { Place } from "./place";
import type { SignInState } from "./sign_in";
import { checking, signInAnswered, signInHandlers } from "./signing_in";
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
  const hostLink = hostLinkIn(address);
  const { signIn, effects } = checking(kept, hostLink);
  const linked: readonly Effect[] = hostLink === null ? [] : [{ kind: "leave_link" }];
  const speaks = kept.lastStart === null ? readableOf(languages) : kept.lastStart.speaks;
  const placed = opened(address, speaks, kept.key);
  return {
    page: sealed({ address, place: placed.place, signIn }),
    effects: [...linked, ...effects, ...placed.effects],
  };
}

export function pageAfter(page: PageHeld, happening: Happening): PageStep {
  const whole = pageIn(page);
  const { place, signIn } = whole;
  if (happening.kind !== "front_desk_answered") {
    return bothAfter(whole, {
      placed: isOf(PLACE_HANDLERS, happening) ? placeAfter(happening.kind, whole, happening) : unchanged(place),
      signed: isOf(signInHandlers, happening)
        ? signInAfter(happening.kind, signIn, happening)
        : { signIn, effects: [] },
    });
  }
  const judgment = judged(whole, happening);
  switch (judgment.kind) {
    case "done_instead":
      return { page, effects: judgment.effects };
    case "wanted":
      return bothAfter(whole, {
        placed: onAnswer({ handlers: PLACE_ANSWERS, handled: [] }, place, judgment.answered) ?? unchanged(place),
        signed: signInAnswered(signIn, judgment.answered),
      });
  }
}

function bothAfter(
  { address, place, signIn }: WholePage,
  { placed, signed }: { readonly placed: Step; readonly signed: SignInStep },
): PageStep {
  const told = asksAgain({ was: place, now: placed.place })
    ? askedAgain(signed.signIn)
    : { signIn: signed.signIn, effects: [] };
  const priced =
    told.signIn.kind === "signed_in" && isOnModels(placed.place) && !isOnModels(place)
      ? [askingForSpeechModels(told.signIn)]
      : [];
  return {
    page: sealed({
      address,
      place: signInChangedOn(placed.place, { was: signIn, now: told.signIn }),
      signIn: told.signIn,
    }),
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

function openOn(place: Place): readonly ("account" | "credits" | "groups")[] {
  if (place.kind !== "start") {
    return place.kind === "in_session" && place.menu.out && place.menu.row === "credits" ? ["credits"] : [];
  }
  switch (place.open) {
    case "account":
      return place.row === "credits" ? ["account", "credits"] : ["account"];
    case "groups":
    case "new_group":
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
  ...joiningAnswers,
  ...endingAnswers,
  ...membershipAnswers,
};

const PLACE_HANDLERS: Handlers<PlaceHappening> = {
  ...languageHandlers,
  ...startHandlers,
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
