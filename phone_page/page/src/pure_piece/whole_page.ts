// The whole page: its place and its sign-in, what each does on whatever happens, and what a change in one means for the
// other (CODING_STANDARDS.md, functional core, imperative shell). Each part of the page answers its own happenings in a file
// beside this one, and joins in here by a line of PlaceHappening and PLACE_HANDLERS.
import { readToPhone, type ToPhone } from "../world/phone_link";
import { askedAgain } from "./account";
import { type ConversationHappening, conversationHandlers, conversationTold } from "./conversation";
import { type EndingHappening, endingAnswers, endingHandlers, sessionEnded } from "./ending";
import { type Answered, type AnswerHandlers, onAnswer, type PlaceAsk } from "./front_desk";
import { type InvitationHappening, invitationHandlers } from "./invitation";
import { type JoiningHappening, joiningAnswers, joiningHandlers, letIn, opened } from "./joining";
import { type LanguageHappening, languageHandlers, readableOf } from "./languages";
import { type MembershipHappening, membershipAnswers, membershipHandlers } from "./membership";
import { type MenuHappening, menuHandlers } from "./menu";
import { type MicHappening, micHandlers } from "./mic";
import type { Place } from "./place";
import { checking, type SignIn, type SignInHappening, type SignInStep, signInHandlers } from "./sign_in";
import { readKept, type StartHappening, signedOutOn, startAnswers, startHandlers } from "./start";
import { assertShowing, type Effect, type Handlers, type Step, unchanged } from "./step";

/** @public All that decides what the page shows. */
export interface WholePage {
  readonly place: Place;
  readonly signIn: SignIn;
}

/** @public The page next, and what it does, in this order. */
export interface PageStep {
  readonly page: WholePage;
  readonly effects: readonly Effect[];
}

/** @public Something that happened to the page: what a person did, or what the World brought. */
export type Happening = PlaceHappening | SignInHappening;

type PlaceHappening =
  | ToldHappening
  | Answered
  | LanguageHappening
  | StartHappening
  | JoiningHappening
  | MicHappening
  | ConversationHappening
  | MenuHappening
  | InvitationHappening
  | EndingHappening
  | MembershipHappening;

// `text` arrived on the page's text connection, as received.
interface ToldHappening {
  readonly kind: "message_arrived";
  readonly text: string;
}

/** @public What the page opens on: its whole address, the device's languages, most preferred first, and what it kept, each null
 * for none. */
export interface PageOpening {
  readonly address: string;
  readonly languages: readonly string[];
  /** The mark of the last session it was starting or in. */
  readonly keptMark: string | null;
  /** The Group and My language of its last start, as kept. */
  readonly keptStart: string | null;
  readonly keptSignIn: string | null;
}

/** @public The page as it opens. */
export function pageOpened({ address, languages, keptMark, keptStart, keptSignIn }: PageOpening): PageStep {
  const kept = readKept(keptStart);
  const { signIn, effects } = checking(keptSignIn, kept.group);
  const placed = opened(address, kept.speaks ?? readableOf(languages), keptMark);
  return { page: { place: placed.place, signIn }, effects: [...effects, ...placed.effects] };
}

/** @public The page after `happening`. One that can't come then, such as a tap to record before the session is ready, throws. */
export function pageAfter({ place, signIn }: WholePage, happening: Happening): PageStep {
  // Each handler takes just the happenings of its own kind, which its name holds it to.
  const placed =
    happening.kind in PLACE_HANDLERS
      ? (PLACE_HANDLERS as AnyHandlers<Step>)[happening.kind](place, happening, signIn)
      : unchanged(place);
  const signed =
    happening.kind in signInHandlers
      ? (signInHandlers as AnyHandlers<SignInStep>)[happening.kind](signIn, happening)
      : { signIn, effects: [] };
  const why = whyAskedAgain(place, placed.place);
  const told = why === null ? { signIn: signed.signIn, effects: [] } : askedAgain(signed.signIn, why);
  const signedOut = signIn.kind === "signed_in" && told.signIn.kind !== "signed_in";
  return {
    page: { place: signedOut ? signedOutOn(placed.place) : placed.place, signIn: told.signIn },
    effects: [...signed.effects, ...told.effects, ...placed.effects],
  };
}

type AnyHandlers<Takes> = Readonly<
  Record<Happening["kind"], (held: unknown, happening: Happening, signIn?: SignIn) => Takes>
>;

// Why the Account is asked for again as the page goes from `was` to `place`: something it fills opens, or the page is back
// at Start with its last session over, whose bill has changed it. Null for no reason.
function whyAskedAgain(was: Place, place: Place): "opened" | "groups" | "over" | null {
  const before = openOn(was);
  const opens = openOn(place).find((part) => !before.includes(part));
  if (opens !== undefined) {
    return opens === "groups" ? "groups" : "opened";
  }
  return allOver(place) && !allOver(was) ? "over" : null;
}

// What `place` is open on that the Account fills.
function openOn(place: Place): readonly ("account" | "refund" | "credits" | "groups")[] {
  if (place.kind !== "start") {
    return place.kind === "in_session" && place.menu.out && place.menu.row === "credits" ? ["credits"] : [];
  }
  switch (place.open) {
    case "account":
      return place.row === "refund" ? ["account", "refund"] : ["account"];
    case "groups":
    case "new_group":
      return ["groups"];
    case "languages":
    case null:
      return [];
  }
}

// Whether `place` is Start, with no session or start of its Host's still to end.
const allOver = (place: Place) => place.kind === "start" && place.cancelling === null;

// What the place does on the answer to each ask.
const PLACE_ANSWERS: AnswerHandlers<PlaceAsk | "make_group", Place, Step> = {
  ...startAnswers,
  ...joiningAnswers,
  ...endingAnswers,
  ...membershipAnswers,
};

// What the place does on each happening.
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
    const message = readToPhone(text);
    return message === undefined ? unchanged(place) : afterTold(place, message);
  },
  front_desk_answered: (place, answered) => onAnswer(PLACE_ANSWERS, place, answered) ?? unchanged(place),
};

// The session told the page `message`: its state once, while joining, then whatever changes.
function afterTold(place: Place, message: ToPhone): Step {
  if (message.kind === "hosts_phone" || message.kind === "guests_phone") {
    return letIn(place, message);
  }
  assertShowing(place, "in_session");
  switch (message.kind) {
    // The page shows Bubbles alone, which the session sends again as their lines change.
    case "line_saved":
    case "live_line":
    case "live_line_ended":
      return unchanged(place);
    case "hosts_credits":
      return { place: { ...place, creditsLow: message.low }, effects: [] };
    case "session_ended":
      return sessionEnded(place, false);
    default:
      return conversationTold(place, message);
  }
}
