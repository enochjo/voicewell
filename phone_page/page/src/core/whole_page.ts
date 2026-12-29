import { type ByKind, read } from "../wire/read";
import { type ToPhone, toPhone } from "../wire/session_messages";
import { askedAgain } from "./account";
import { conversationHandlers, conversationTold } from "./conversation";
import { endingAnswers, endingHandlers, endingTold } from "./ending";
import { type Answered, answerIn, asking, isAskedOf, type Replied } from "./front_desk";
import type { Happening, PlaceHappening, SignInHappening } from "./happening";
import { type PageHeld, type PageStep, pageBegun, pageMoved, type WholePage } from "./held";
import { invitationHandlers } from "./invitation";
import { joiningAnswers, joiningHandlers, joiningTold, openedAt } from "./joining";
import type { Kept } from "./kept";
import { languageHandlers } from "./languages";
import { isEnding } from "./last_session";
import { changes, type StepTo, stays } from "./machine";
import { membersAnswers, membersHandlers } from "./members";
import { membershipAnswers, membershipHandlers } from "./membership";
import { menuHandlers } from "./menu";
import { isOut } from "./menu_out";
import { micHandlers } from "./mic";
import type { Place, PlaceOf } from "./place";
import { readableOf } from "./readable";
import { openIn } from "./row_open";
import type { SignInState } from "./sign_in";
import { checking, signInAnswered, signInHandlers } from "./signing_in";
import { signInChanged, signInNoted, startAnswers, startHandlers } from "./start";
import { type AllAnswers, type Handlers, mayComeLateAndStill, onlyHappensAt, stepOf } from "./step";

export interface PageOpening {
  readonly address: URL;
  readonly languages: readonly string[];
  readonly kept: Kept;
}

export function pageOpened({ address, languages, kept }: PageOpening): PageStep {
  const speaks = kept.lastStart?.speaks ?? readableOf(languages);
  return pageBegun({ place: openedAt({ address, speaks, key: kept.key }), signIn: checking(kept) });
}

export function pageAfter(page: PageHeld, happening: Happening): PageStep {
  return pageMoved(page, {
    notes: noted,
    first: ({ place, signIn }) => ({
      place: placeAfter({ place, signIn }, happening),
      signIn: signInAfter(signIn, happening),
    }),
    next: ({ place, signIn }, before) => ({
      place: stepOf(signInChanged, place, { was: before, now: signInNoted(signIn) }),
      signIn: asksAgain({ was: before, now: noted({ place, signIn }) })
        ? stepOf(askedAgain, signIn)
        : stays(signIn, []),
    }),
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

const noted = ({ place, signIn }: WholePage) => ({
  ...signInNoted(signIn),
  ...openOn(place),
  isAllOver: isAllOver(place),
});

const asksAgain = ({ was, now }: Readonly<Record<"was" | "now", ReturnType<typeof noted>>>): boolean =>
  (now.onAccount && !was.onAccount) ||
  (now.onRefund && !was.onRefund) ||
  (now.onCredits && !was.onCredits) ||
  (now.onGroups && !was.onGroups) ||
  (now.isAllOver && !was.isAllOver);

interface OpenNow {
  readonly onAccount: boolean;
  readonly onRefund: boolean;
  readonly onCredits: boolean;
  readonly onGroups: boolean;
}

const NOTHING_OPEN: OpenNow = { onAccount: false, onRefund: false, onCredits: false, onGroups: false };

function openOn(place: Place): OpenNow {
  switch (place.kind) {
    case "start":
      return openAtStart(place);
    case "in_session":
      return { ...NOTHING_OPEN, onCredits: isOnCredits(place) };
    case "starting_up":
    case "joining":
    case "session_ended":
      return NOTHING_OPEN;
  }
}

function isOnCredits({ menu, row }: PlaceOf<"in_session">): boolean {
  switch (openIn(row)) {
    case "credits":
      return isOut(menu);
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
  switch (openIn(row)) {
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

function openAtStart(place: PlaceOf<"start">): OpenNow {
  switch (openIn(place.open)) {
    case "account":
      return { ...NOTHING_OPEN, onAccount: true, onRefund: isOnRefund(place) };
    case "groups":
    case "new_group":
    case "members":
      return { ...NOTHING_OPEN, onGroups: true };
    case "languages":
    case null:
      return NOTHING_OPEN;
  }
}

function isAllOver(place: Place): boolean {
  switch (place.kind) {
    case "start":
      return !isEnding(place.last);
    case "starting_up":
    case "joining":
    case "in_session":
    case "session_ended":
      return false;
  }
}

const PLACE_ANSWERS: AllAnswers<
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
    in_session: (place, credits) => changes(place, { credits }, []),
  }),
  time_to_ask: mayComeLateAndStill((_, { asked }) => [asking(asked)], {}),
};
