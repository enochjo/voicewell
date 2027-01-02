import { accountShown } from "../page/src/core/account";
import { endedShown } from "../page/src/core/ending";
import type { Answered } from "../page/src/core/front_desk";
import type { Happening } from "../page/src/core/happening";
import type { PageHeld } from "../page/src/core/held";
import { pageShown } from "../page/src/core/joining";
import { menuShown } from "../page/src/core/menu";
import type { MenuRow, StartOpen } from "../page/src/core/place";
import { sessionShown } from "../page/src/core/session";
import type { Removable } from "../page/src/core/sign_in";
import { speechModelsShown } from "../page/src/core/speech_models";
import { newGroupShown, openShown, otherGroupsShown, startShown } from "../page/src/core/start";
import type { Effect } from "../page/src/core/step";
import type { SignInMark } from "../page/src/wire/front_desk_asks";
import type { TurnId } from "../page/src/wire/session_messages";
import { inSeoul } from "../played_page";
import { AccountTold, asksAnewOnce } from "./account_asks";
import type { PlayedFrontDesk } from "./front_desk";
import { answerTo, isAnswerTo, isTheirs, type OpensOrShuts, opensOrShuts } from "./happenings";
import type { JustHappened, OpenedAgain, PhoneNow } from "./phone";
import { keepsRefusals } from "./refusals";
import { seenOn } from "./seen";
import type { SessionsHosted } from "./sessions_hosted";
import { accountRowsOn, isAtStart, languageShownOn, removalsOn } from "./taps";
import { waitsFor } from "./waits";

export interface Broken {
  readonly promise: string;
  readonly saw: string;
}

const isOver = (page: PageHeld) => endedShown(page, inSeoul) !== null;

function deletionGoesOn({ before, happening, phone: { page } }: JustHappened): string | null {
  const [was, now] = [accountShown(before)?.deletion, accountShown(page)?.deletion];
  if (was?.ready !== false || now?.ready !== true || happening.kind !== "front_desk_answered") {
    return null;
  }
  const { asked } = happening;
  const answer = answerTo(happening);
  const isSomeones =
    asked.kind === "say_whose_voice" &&
    answer?.kind === "account_shown" &&
    answer.voices.some(({ group, id, whose }) => group === asked.group && id === asked.voice && whose === "someones");
  return answer === null || answer.kind === "end_session_first" || answer.kind === "refundable_changed" || isSomeones
    ? null
    : `it stopped, and says “${now.note}”`;
}

function doesWhatItSays({ before, happening, phone: { page } }: JustHappened): string | null {
  return !opensOrShuts(happening) || hasDone(happening, { before, now: page })
    ? null
    : `it didn't, on ${happening.kind}`;
}

function isPanelThere(page: PageHeld, panel: StartOpen): boolean {
  const { leaf } = openShown(page);
  switch (panel) {
    case "languages":
      return leaf === "rows";
    case "models":
      return leaf === "rows" && speechModelsShown(page) !== null;
    case "groups":
      return leaf === "groups" || otherGroupsShown(page) !== null;
    case "new_group":
      return newGroupShown(page) !== null;
    case "account":
      return accountShown(page) !== null && startShown(page).button === null;
  }
}

function hasDone(
  happening: OpensOrShuts,
  { before, now }: { readonly before: PageHeld; readonly now: PageHeld },
): boolean {
  switch (happening.kind) {
    case "panel_tapped": {
      const { panel } = openShown(now);
      return openShown(before).panel === happening.opens
        ? panel === null
        : panel === happening.opens && isPanelThere(now, panel);
    }
    case "account_row_tapped": {
      const { row } = openShown(now);
      return row === null || accountRowsOn(now).some((each) => each.row === row);
    }
    case "menu_row_tapped":
      return menuShown(before)?.open === happening.row || hasMenuRow(now, happening.row);
    case "buy_credits_tapped":
      return hasMenuRow(now, "credits");
    case "circle_tapped":
      return sessionShown(now).naming?.bubble === happening.bubble;
    case "menu_pulled":
      return menuShown(now)?.out === happening.out;
    case "veil_tapped":
      return sessionShown(before).naming === null ? !sessionShown(now).menuOut : sessionShown(now).naming === null;
    case "elsewhere_tapped":
      return !isAtStart(now) || removalsOn(now).every(({ stage }) => stage !== "waiting");
    case "cards_tapped":
      return openShown(now).cardsListed !== openShown(before).cardsListed;
    case "invited_languages_tapped":
      return isChoosing(now) !== isChoosing(before);
    case "bubble_tapped":
      return isOriginalShown(now, happening.bubble) !== isOriginalShown(before, happening.bubble);
  }
}

function isChoosing(page: PageHeld): boolean {
  const shown = pageShown(page);
  return shown.kind === "invited" && shown.invited.choosing;
}

const isOriginalShown = (page: PageHeld, tapped: TurnId): boolean =>
  sessionShown(page).conversation?.feed.find(({ bubble: { id } }) => id === tapped)?.bubble.original?.shown ?? false;

const buysCredits = (page: PageHeld): boolean => (accountShown(page)?.money?.buying ?? null) !== null;

function hasMenuRow(page: PageHeld, row: MenuRow): boolean {
  const menu = menuShown(page);
  if (row === "credits" && !buysCredits(page)) {
    return false;
  }
  return menu?.out === true && menu.open === row && menu.rows.flat().some(({ name }) => name === row);
}

function micIsAsShown({ phone: { page, micIsOpen } }: JustHappened): string | null {
  const isShownOn = menuShown(page)?.micOn ?? false;
  return micIsOpen === isShownOn
    ? null
    : `it is ${micIsOpen ? "open" : "shut"}, and the page says it is ${isShownOn ? "on" : "off"}`;
}

function readsInTheirLanguage({ phone: { page, sessionReadsIn } }: JustHappened): string | null {
  const shown = languageShownOn(page);
  return menuShown(page) === null || sessionReadsIn === shown
    ? null
    : `${sessionReadsIn}, where the page shows ${shown}`;
}

function readsAllThatIsSaid({ phone: { page, toldBySession } }: JustHappened): string | null {
  const { conversation, problems } = sessionShown(page);
  if (conversation === null || problems === null || toldBySession === null) {
    return null;
  }
  const read = conversation.feed.map(({ bubble: { id, words, voice } }) => ({
    id,
    words,
    by: voice?.named ? voice.name : null,
  }));
  const [shown, said] = [JSON.stringify(read), JSON.stringify(toldBySession)];
  return shown === said ? null : `${shown}, where ${said} was said`;
}

function savesNames(): (just: JustHappened) => string | null {
  let heard = 0;
  return ({ happening, phone: { namesHeard } }) => {
    const isHeard = happening.kind !== "name_saved" || namesHeard > heard;
    heard = namesHeard;
    return isHeard ? null : "it never did";
  };
}

const amountOf = (of: Removable | undefined): string | null => (of?.kind === "refund" ? of.amount : null);

const refundTapped = (happening: Happening) => (happening.kind === "removal_tapped" ? amountOf(happening.of) : null);

const amountOffered = (page: PageHeld) => amountOf(accountShown(page)?.money?.refund?.button?.of);

function confirmsRefunds(): (just: JustHappened) => string | null {
  let asked = 0;
  let tapped: string | null = null;
  return ({ happening, phone: { page, refundsAsked } }) => {
    const taps = refundTapped(happening);
    const isAsked = refundsAsked > asked;
    const isConfirmed = taps !== null && taps === tapped;
    asked = refundsAsked;
    tapped = isAsked ? null : stillTapped(isTheirs(happening) ? taps : tapped, page);
    return !isAsked || isConfirmed ? null : `it was, on ${happening.kind}`;
  };
}

function refundsOneByOne(): (just: JustHappened) => string | null {
  let asked = 0;
  let isWaitedFor = false;
  return ({ happening, phone: { page, refundsAsked } }) => {
    isWaitedFor &&= !isAnswerTo(happening, "refund") && accountShown(page) !== null;
    const isAsked = refundsAsked > asked;
    const isAnother = isAsked && isWaitedFor;
    isWaitedFor ||= isAsked;
    asked = refundsAsked;
    return isAnother ? `another was, on ${happening.kind}` : null;
  };
}

const amountRead = (page: PageHeld) => accountShown(page)?.deletion?.line.match(/\$[\d.]+\d/)?.[0] ?? null;

function refundsOnDeletionWhatWasRead(desk: PlayedFrontDesk): (just: JustHappened) => string | null {
  let deletions = desk.refundsOnDeletion.length;
  let read: string | null = null;
  return ({ before, happening }) => {
    const isDeleted = desk.refundsOnDeletion.length > deletions;
    deletions = desk.refundsOnDeletion.length;
    const refunded = desk.refundsOnDeletion.at(-1) ?? null;
    const said = isDeleted && refunded !== read ? `${refunded} was refunded, where ${read} was read` : null;
    read = happening.kind === "delete_account_tapped" ? amountRead(before) : read;
    return said;
  };
}

const stillTapped = (amount: string | null, page: PageHeld) => (amount === amountOffered(page) ? amount : null);

function countsEachTap({ before, happening, effects, phone: { page } }: JustHappened): string | null {
  const isBlankName = happening.kind === "group_named" && happening.name.trim() === "";
  const isButton = isTheirs(happening) && happening.kind !== "elsewhere_tapped" && !isBlankName;
  const isPromised = (isAtStart(before) && isButton) || happening.kind === "mic_tapped";
  return !isPromised || effects.length > 0 || (isAtStart(before) && seenOn(before) !== seenOn(page))
    ? null
    : `nothing happened, on ${happening.kind}`;
}

const askedByMark = ({ asked }: Answered): SignInMark | null =>
  "sign_in" in asked && asked.kind !== "start_session" ? asked.sign_in : null;

const signInKept = (effect: Effect) =>
  effect.kind === "keep" && effect.change.signIn !== undefined ? [effect.change.signIn] : [];

const AROUND_A_CHANGE = 40;

function changeOf({ was, now }: { readonly was: string; readonly now: string }): string | null {
  const at = [...was].findIndex((each, place) => each !== now[place]);
  const around = (seen: string) => seen.slice(Math.max(0, at - AROUND_A_CHANGE), at + AROUND_A_CHANGE);
  return was === now ? null : `${around(was)} gave way to ${around(now)}`;
}

function keepsSignInsApart(): (just: JustHappened) => string | null {
  let held: SignInMark | null = null;
  const left = new Set<SignInMark | null>();
  return ({ before, happening, effects, phone: { page } }) => {
    const mark = happening.kind === "front_desk_answered" ? askedByMark(happening) : null;
    const isLate = mark !== null && left.has(mark);
    for (const kept of effects.flatMap(signInKept)) {
      left.add(held);
      left.delete(kept);
      held = kept;
    }
    return isLate ? changeOf({ was: seenOn(before), now: seenOn(page) }) : null;
  };
}

function neverGoesBack(desk: PlayedFrontDesk): (just: JustHappened) => string | null {
  const timesToldOn = (page: PageHeld) => desk.timesToldBy(accountShown(page)?.money?.credits ?? "");
  return ({ before, happening, phone: { page } }) => {
    const [was, now] = [timesToldOn(before), timesToldOn(page)];
    return now === 0 || now >= was || isAnswerTo(happening, "refund")
      ? null
      : `what was told ${was} times gave way to what was told ${now} times`;
  };
}

const WAITS = {
  sign_in_unanswered: { seconds: 3, begunBy: ["google_signed_in", "sign_out_tapped"] },
  still_unanswered: { seconds: 3, begunBy: ["start_tapped"] },
  copied_over: { seconds: 2, begunBy: ["link_copied", "link_not_copied"] },
} as const satisfies Partial<
  Record<Happening["kind"], { readonly seconds: number; readonly begunBy: readonly Happening["kind"][] }>
>;

const isWaitOver = (kind: Happening["kind"]): kind is keyof typeof WAITS => kind in WAITS;

function waitsInFull(): (just: JustHappened) => string | null {
  const last = new Map<Happening["kind"], number>();
  return ({ before, happening: { kind }, at, phone: { page } }) => {
    last.set(kind, at);
    if (!isWaitOver(kind)) {
      return null;
    }
    const { seconds, begunBy } = WAITS[kind];
    const begunAt = Math.max(...begunBy.map((each) => last.get(each) ?? Number.NEGATIVE_INFINITY));
    return at >= begunAt + seconds ? null : changeOf({ was: seenOn(before), now: seenOn(page) });
  };
}

const groupChosenOn = (page: PageHeld) => (isAtStart(page) ? startShown(page).group?.name : undefined);

function keepsGroupsMade(): (just: JustHappened) => string | null {
  let made = { name: "", at: 0 };
  return ({ before, happening, phone: { page } }) => {
    if (happening.kind !== "front_desk_answered") {
      return null;
    }
    const answer = answerTo(happening);
    const [was, now] = [groupChosenOn(before), groupChosenOn(page)];
    if (answer?.kind === "group_made" && was !== now) {
      made = { name: answer.group.name, at: happening.at };
    }
    const isGone = was === made.name && now !== undefined && now !== made.name;
    return isGone && answer?.kind === "account_shown" && happening.askedAt < made.at
      ? `${made.name} gave way to ${now}`
      : null;
  };
}

export class PromisesKept {
  readonly #told = new AccountTold();
  readonly #promises: Readonly<Record<string, (just: JustHappened) => string | null>>;

  constructor(desk: PlayedFrontDesk) {
    this.#promises = {
      "An older answer about the Account never undoes a newer one": neverGoesBack(desk),
      "The Account isn't asked for anew while a newer such ask is on its way": asksAnewOnce(),
      "A Group just made stays chosen when an older answer comes": keepsGroupsMade(),
      "An answer to an earlier sign-in's ask changes nothing they see": keepsSignInsApart(),
      "A wait changes nothing they see before its time is up": waitsInFull(),
      "A refusal stays until they tap something": keepsRefusals(),
      "Delete Account never stops over a voice that is gone": deletionGoesOn,
      "Deleting the Account refunds the amount they read as they tapped it": refundsOnDeletionWhatWasRead(desk),
      "A tap opens or shuts what it says": doesWhatItSays,
      "What looks as if it can be tapped on Start, or turns the mic on or off, does something": countsEachTap,
      "A name they save reaches their session": savesNames(),
      "The mic is open only in a session, while its Menu says so": micIsAsShown,
      "They read the language the page shows": readsInTheirLanguage,
      "They read all that is said": readsAllThatIsSaid,
      "A refund is asked for only by a second tap on the amount the first one named": confirmsRefunds(),
      "No refund is asked for while another is waited for": refundsOneByOne(),
    };
  }

  brokenAt(just: JustHappened): Broken | null {
    this.#told.sees(just);
    const seen = Object.entries(this.#promises).map(([promise, sees]) => ({ promise, saw: sees(just) }));
    return seen.reduce<Broken | null>(
      (broken, { promise, saw }) => broken ?? (saw === null ? null : { promise, saw }),
      null,
    );
  }

  brokenByOpeningAgain({ before, now }: OpenedAgain): Broken | null {
    const isInSession = !(isAtStart(before) || isOver(before));
    return isInSession && isAtStart(now)
      ? { promise: "Opening the page again leads back to their session", saw: "Start" }
      : null;
  }

  brokenOnceAllWentWell({ page }: PhoneNow, sessions: SessionsHosted): Broken | null {
    const waits = waitsFor(page);
    if (waits !== null) {
      return { promise: "Once all goes well, nothing is waited for", saw: `the page still waits for ${waits}` };
    }
    if (this.#told.isOldOn(page)) {
      return { promise: "Once all goes well, the Account shown is the latest", saw: "one asked for before newer news" };
    }
    return isAtStart(page) && sessions.isHostedBy("this phone")
      ? {
          promise: "Nobody pays for a session they left",
          saw: "Start, with their session going on",
        }
      : null;
  }
}
