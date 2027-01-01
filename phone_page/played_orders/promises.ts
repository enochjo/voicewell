import { accountShown } from "../page/src/core/account";
import type { Happening } from "../page/src/core/happening";
import type { PageHeld } from "../page/src/core/held";
import { pageShown } from "../page/src/core/joining";
import { membershipShown } from "../page/src/core/membership";
import { menuShown } from "../page/src/core/menu";
import type { MenuRow } from "../page/src/core/place";
import { sessionShown } from "../page/src/core/session";
import { groupsShown, openShown } from "../page/src/core/start";
import { answerTo, isAnswerTo } from "./happenings";
import type { Moment, OpenedAgain, PhoneNow } from "./phone";
import { keepsRefusals } from "./refusals";
import type { SessionsHosted } from "./sessions_hosted";
import { accountRowsOn, buysCredits, isAtStart, languageShownOn, removalsOn } from "./taps";
import { waitsFor } from "./waits";

export interface Broken {
  readonly promise: string;
  readonly saw: string;
}

const isOver = (page: PageHeld) => pageShown(page).kind === "session" && sessionShown(page).ended;

function deletionGoesOn({ before, happening, phone: { page } }: Moment): string | null {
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
  return answer === null || answer.kind === "end_session_first" || isSomeones
    ? null
    : `it stopped, and says “${now.note}”`;
}

function doesWhatItSays({ before, happening, phone: { page } }: Moment): string | null {
  return hasDone(happening, { before, now: page }) ? null : `it didn't, on ${happening.kind}`;
}

function hasDone(
  happening: Happening,
  { before, now }: { readonly before: PageHeld; readonly now: PageHeld },
): boolean {
  switch (happening.kind) {
    case "panel_tapped": {
      const { panel, leaf } = openShown(now);
      const isThere = leaf === happening.opens || (happening.opens === "groups" && groupsShown(now).others !== null);
      return openShown(before).panel === happening.opens || (panel === happening.opens && isThere);
    }
    case "account_row_tapped": {
      const { row } = openShown(now);
      return row === null || accountRowsOn(now).includes(row);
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
    default:
      return true;
  }
}

function hasMenuRow(page: PageHeld, row: MenuRow): boolean {
  const menu = menuShown(page);
  const isEmpty = (row === "credits" && !buysCredits(page)) || (row === "member" && membershipShown(page) === null);
  if (isEmpty) {
    return false;
  }
  return menu?.out === true && menu.open === row && menu.rows.flat().some(({ name }) => name === row);
}

function micIsAsShown({ phone: { page, micIsOpen } }: Moment): string | null {
  const isShownOn = menuShown(page)?.micOn ?? false;
  return micIsOpen === isShownOn
    ? null
    : `it is ${micIsOpen ? "open" : "shut"}, and the page says it is ${isShownOn ? "on" : "off"}`;
}

function readsInTheirLanguage({ phone: { page, sessionReadsIn } }: Moment): string | null {
  const shown = languageShownOn(page);
  return menuShown(page) === null || sessionReadsIn === shown
    ? null
    : `${sessionReadsIn}, where the page shows ${shown}`;
}

function readsAllThatIsSaid({ phone: { page, toldBySession } }: Moment): string | null {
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

function savesNames(): (moment: Moment) => string | null {
  let heard = 0;
  return ({ happening, phone: { namesHeard } }) => {
    const isHeard = happening.kind !== "name_saved" || namesHeard > heard;
    heard = namesHeard;
    return isHeard ? null : "it never did";
  };
}

function opensCheckouts(): (moment: Moment) => string | null {
  let isSignedIn = true;
  return ({ happening, phone: { page, checkoutIsBlank } }) => {
    isSignedIn = (isSignedIn || happening.kind === "buy_tapped") && accountShown(page) !== null;
    return isSignedIn && isAnswerTo(happening, "buy") && checkoutIsBlank ? "a blank one" : null;
  };
}

export class PromisesKept {
  readonly #promises: Readonly<Record<string, (moment: Moment) => string | null>> = {
    "A refusal stays until they tap something": keepsRefusals(),
    "Delete Account never stops over a voice that is gone": deletionGoesOn,
    "A tap opens or shuts what it says": doesWhatItSays,
    "A name they save reaches their session": savesNames(),
    "The mic is open only in a session, while its Menu says so": micIsAsShown,
    "They read the language the page shows": readsInTheirLanguage,
    "They read all that is said": readsAllThatIsSaid,
    "A tab opened to buy Credits never stays blank while they stay signed in": opensCheckouts(),
  };

  brokenAt(moment: Moment): Broken | null {
    const seen = Object.entries(this.#promises).map(([promise, sees]) => ({ promise, saw: sees(moment) }));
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

  brokenOnceAllWentWell({ page, shutBeforeAnEnd }: PhoneNow, sessions: SessionsHosted): Broken | null {
    const waits = waitsFor(page);
    if (waits !== null) {
      return { promise: "Once all goes well, nothing is waited for", saw: `the page still waits for ${waits}` };
    }
    return isAtStart(page) && !shutBeforeAnEnd && sessions.isHostedBy("this phone")
      ? {
          promise: "Nobody pays for a session they left, unless they shut the page before it could say so",
          saw: "Start, with their session going on",
        }
      : null;
  }
}
