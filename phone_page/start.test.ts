import { describe, expect, test } from "vitest";
import { accountShown, latestReceiptShown } from "./page/src/core/account";
import type { Happening } from "./page/src/core/happening";
import type { PageHeld } from "./page/src/core/held";
import { forgetting, keeping } from "./page/src/core/kept";
import { menuShown } from "./page/src/core/menu";
import type { AccountRow, StartOpen } from "./page/src/core/place";
import { groupsShown, openShown, startShown } from "./page/src/core/start";
import { pageAfter } from "./page/src/core/whole_page";
import {
  answered,
  aReceipt,
  asking,
  bookClub,
  endIt,
  everyRoomBusy,
  FRONT_DESK,
  followAsHost,
  groupId,
  guestRecording,
  HOST_KEY,
  hostRecording,
  hostStarting,
  hostStartingUp,
  inSeoul,
  memberOn,
  NEXT_HOST_KEY,
  opened,
  progressed,
  SAMS_SIGN_IN,
  samsAccount,
  samsPage,
  seeAccount,
  seeNobodys,
  seeReceipt,
  seeSpeechModels,
  settingUpFor,
  signedInAsSam,
  signedOut,
  something,
  start,
  startAnswered,
  told,
  trial,
} from "./played_page";

const lastStart = { group: bookClub, speaks: "kor_Hang", speechModels: null } as const;
const startedOn = (page: PageHeld) =>
  pageAfter(page, { kind: "start_tapped", key: NEXT_HOST_KEY, at: 0 }).effects.find(
    ({ kind }) => kind === "ask_front_desk",
  );
const startingWith = (group: number) => asking({ ...start, group: groupId(group), host_key: NEXT_HOST_KEY });
const tapped = (page: PageHeld, opens: StartOpen) => pageAfter(page, { kind: "panel_tapped", opens });
const tappedRow = (page: PageHeld, row: AccountRow) => pageAfter(page, { kind: "account_row_tapped", row });

describe("Starting a session", () => {
  test("a returning Host starts with one tap for the remembered Group and language", () => {
    const { page } = signedInAsSam({}, { lastStart });

    expect(startShown(page)).toEqual({
      heading: "group",
      group: { name: "Book club", opens: "groups", open: false },
      speaks: "한국어",
      problem: null,
      button: { kind: "start", ready: true },
    });
    expect(startedOn(page)).toEqual(startingWith(2));
  });

  test("choosing another Group shuts the list and starts the session for it", () => {
    const listed = signedInAsSam({}, { lastStart }).page;
    const open = tapped(listed, "groups");
    const chosen = pageAfter(open.page, { kind: "group_chosen", group: trial }).page;

    expect(open.effects).toEqual([asking(seeAccount)]);
    expect(groupsShown(open.page).others).toEqual([trial]);
    expect(groupsShown(tapped(chosen, "groups").page).others).toEqual([bookClub]);
    expect(openShown(chosen).panel).toBeNull();
    expect(startedOn(chosen)).toEqual(startingWith(1));
  });

  test("a remembered Group the Account no longer has gives way to its first", () => {
    const gone = {
      lastStart: { group: { kind: "group", id: groupId(9), name: "Gone" }, speaks: "eng_Latn", speechModels: null },
    } as const;
    const { page } = opened(FRONT_DESK, ["en-GB"], { signIn: SAMS_SIGN_IN, ...gone });
    const listed = signedInAsSam({}, gone).page;

    expect(startShown(page)).toMatchObject({ group: { name: "Gone" } });
    expect(startShown(listed)).toMatchObject({ group: { name: "Trial" }, problem: null });
  });

  test("Start with no language chosen says to choose one, and can't start until then", () => {
    const page = samsPage(["xx-XX"]);
    const chosen = pageAfter(page, { kind: "speaks_chosen", language: "kor_Hang" }).page;

    expect(startShown(page)).toMatchObject({ problem: something, button: { kind: "start", ready: false } });
    expect(startShown(chosen)).toMatchObject({
      problem: null,
      speaks: "한국어",
      button: { kind: "start", ready: true },
    });
  });
});

describe("Making a Group", () => {
  test("a Host with no Group makes one, named in any script, and starts the session for it", () => {
    const none = signedInAsSam({ groups: [] }).page;
    const makeIt = { kind: "make_group", sign_in: SAMS_SIGN_IN, name: "독서 모임" } as const;
    const itsGroup = { kind: "group", id: groupId(3), name: "독서 모임" } as const;
    const naming = { kind: "group_named", name: "독서 모임" } as const;
    const named = pageAfter(tapped(none, "new_group").page, naming);
    const unreached = pageAfter(named.page, answered(makeIt, null)).page;
    const made = pageAfter(named.page, answered(makeIt, { kind: "group_made", group: itsGroup })).page;

    expect(startShown(none)).toMatchObject({
      group: { opens: "new_group" },
      problem: null,
      button: { kind: "start", ready: false },
    });
    expect(pageAfter(none, { kind: "group_named", name: "   " }).effects).toEqual([]);
    expect(named.effects).toEqual([asking(makeIt)]);
    expect(groupsShown(named.page).making).toBe(true);
    expect(pageAfter(named.page, naming).effects).toEqual([]);
    expect(startShown(unreached).problem).toEqual(something);
    expect(openShown(unreached).panel).toBe("new_group");
    expect(pageAfter(unreached, naming).effects).toHaveLength(1);
    expect(startShown(made)).toMatchObject({ group: { name: "독서 모임" }, problem: null });
    expect(openShown(made).panel).toBeNull();
    expect(startedOn(made)).toEqual(startingWith(3));
  });
});

describe("Start's panel", () => {
  test("Start's panel opens on one thing at a time, and shuts when that is tapped again or chosen in", () => {
    const page = samsPage();
    const groups = tapped(page, "groups").page;
    const languages = tapped(groups, "languages").page;
    const account = tapped(page, "account").page;
    const refund = tappedRow(tappedRow(account, "credits").page, "refund").page;
    const made = answered(
      { kind: "make_group", sign_in: SAMS_SIGN_IN, name: "Choir" },
      { kind: "group_made", group: { kind: "group", id: groupId(3), name: "Choir" } },
    );

    expect([page, groups, languages].map((each) => openShown(each).panel)).toEqual([null, "groups", "languages"]);
    expect(openShown(tapped(groups, "groups").page).panel).toBeNull();
    const chosen = pageAfter(languages, { kind: "speaks_chosen", language: "kor_Hang" }).page;
    expect([startShown(chosen).speaks, openShown(chosen).panel]).toEqual(["한국어", null]);
    expect(openShown(pageAfter(account, made).page).panel).toBe("account");
    expect(openShown(refund)).toMatchObject({ panel: "account", row: "refund" });
    expect(openShown(tappedRow(refund, "refund").page)).toMatchObject({ panel: "account", row: null });
    expect(openShown(pageAfter(refund, { kind: "sign_out_tapped" }).page).panel).toBeNull();
    const groupOpenAfter = (...panels: readonly StartOpen[]) =>
      startShown(
        panels.reduce<PageHeld>((soFar, opens) => pageAfter(soFar, { kind: "panel_tapped", opens }).page, samsPage()),
      ).group?.open;
    expect([groupOpenAfter(), groupOpenAfter("groups"), groupOpenAfter("groups", "new_group")]).toEqual([
      false,
      true,
      true,
    ]);
    expect(groupOpenAfter("languages")).toBe(false);
  });

  test("opening one of Language, Models, the Groups and the Account shuts the others", () => {
    const four = ["languages", "models", "groups", "account"] as const;

    for (const first of four) {
      for (const then of four.filter((each) => each !== first)) {
        expect(openShown(tapped(tapped(samsPage(), first).page, then).page).panel).toBe(then);
      }
    }
  });

  test("while the Account is open, its heading stands in place of the Group's, and nothing starts a session", () => {
    const busy = startAnswered(hostStarting().page, everyRoomBusy).page;
    const open = tapped(busy, "account").page;

    expect(startShown(open)).toMatchObject({ heading: "account", problem: null, button: null });
    expect(tapped(open, "account").page).toEqual(busy);
    expect(startShown(busy)).toMatchObject({ heading: "group", problem: something, button: { ready: true } });
  });

  test("a last session still ending is told of while the Account is open", () => {
    const ending = pageAfter(hostStartingUp().page, { kind: "cancel_tapped" }).page;
    const { problem } = startShown(ending);

    expect(problem).toEqual(something);
    expect(startShown(tapped(ending, "account").page)).toMatchObject({ problem, button: null });
  });

  test("Language is there signed out, with no Models and with no Group, and while its list or Models is open", () => {
    const out = pageAfter(opened(FRONT_DESK, ["en-GB"]).page, answered(seeNobodys, signedOut)).page;
    const noModels = samsPage();
    const noGroup = signedInAsSam({ groups: [] }).page;

    for (const page of [out, noModels, noGroup, tapped(out, "languages").page, tapped(noModels, "models").page]) {
      expect(openShown(page).leaf).toBe("rows");
    }
    expect(startShown(out).speaks).toBe("English");
  });
});

describe("Why a session couldn't start", () => {
  test("why a session couldn't start shows on Start until the next start or signing out", () => {
    const renting = progressed(hostStartingUp().page, settingUpFor("renting", { expected: 180, elapsed: 3 }), 3).page;
    const noCredits = "Starting a session needs $0.14 of Credits. You have $0.00.";
    const noGpu = "No GPU available.";
    const steps = [
      [progressed(renting, { kind: "start_failed", why: noCredits }), noCredits],
      [progressed(renting, { kind: "start_failed", why: noGpu }), noGpu],
      [startAnswered(hostStarting().page, everyRoomBusy), something],
    ] as const;

    for (const [{ page }, problem] of steps) {
      expect(startShown(page)).toMatchObject({ problem, button: { ready: true } });
      expect(startedOn(page)).toEqual(startingWith(1));
      expect(startShown(pageAfter(page, { kind: "sign_out_tapped" }).page).problem).toBeNull();
    }
  });

  test("what stands in the way now shows in place of why the last start failed, which comes back once it is gone", () => {
    const busy = startAnswered(hostStarting().page, everyRoomBusy).page;
    const named = pageAfter(tapped(busy, "new_group").page, { kind: "group_named", name: "Choir" }).page;
    const makeIt = { kind: "make_group", sign_in: SAMS_SIGN_IN, name: "Choir" } as const;
    const unmade = pageAfter(named, answered(makeIt, null)).page;
    const noGroups = pageAfter(busy, answered(seeAccount, samsAccount({ groups: [] }))).page;
    const again = pageAfter(unmade, { kind: "start_tapped", key: HOST_KEY, at: 0 }).page;
    const busyAgain = startAnswered(again, everyRoomBusy).page;
    const [failed, unreached, withNoGroup] = [busy, unmade, noGroups].map((page) => startShown(page).problem);

    expect(unreached).toEqual(something);
    expect(unreached).not.toBe(failed);
    expect(withNoGroup).toBeNull();
    expect(startShown(pageAfter(noGroups, answered(seeAccount, samsAccount())).page).problem).toBe(failed);
    expect(startShown(busyAgain).problem).toBe(failed);
  });

  test("a session started for a Group the person was removed from says so, and Start shows the Groups left", () => {
    const refused = startAnswered(hostStarting().page, { kind: "not_a_member" });
    const after = pageAfter(refused.page, answered(seeAccount, samsAccount({ groups: [bookClub] }))).page;

    expect(refused.effects).toEqual([asking(seeAccount), forgetting(HOST_KEY)]);
    expect(startShown(after)).toMatchObject({
      group: { name: "Book club" },
      problem: expect.stringContaining("Member"),
      button: { ready: true },
    });
    expect(startedOn(after)).toEqual(startingWith(2));
  });
});

describe("Signing in", () => {
  const offeredGoogle = () => pageAfter(opened(FRONT_DESK, ["en-GB"]).page, answered(seeNobodys, signedOut));

  test("a page opening signed out asks the Front desk and offers Google's sign-in button", () => {
    const opening = opened(FRONT_DESK, ["en-GB"]);

    expect(opening.effects).toContainEqual(asking(seeNobodys));
    expect(accountShown(opening.page)).toBeNull();
    expect(startShown(opening.page)).toMatchObject({ group: null, button: { kind: "start", ready: false } });
    expect(offeredGoogle().effects).toEqual([keeping({ signIn: null })]);
    expect(startShown(offeredGoogle().page)).toEqual({
      heading: "group",
      group: null,
      speaks: "English",
      problem: null,
      button: { kind: "google", clientId: "client-1", stage: "offered" },
    });
  });

  test("a Google button that couldn't load is offered again on a tap, at Start or in a session", () => {
    const guests = pageAfter(guestRecording(), answered(seeNobodys, signedOut)).page;

    for (const [page, buttonOn] of [
      [offeredGoogle().page, (on: PageHeld) => startShown(on).button],
      [guests, (on: PageHeld) => memberOn(on)?.button],
    ] as const) {
      const failed = pageAfter(page, { kind: "google_button_failed" }).page;

      expect(buttonOn(page)).toEqual({ kind: "google", clientId: "client-1", stage: "offered" });
      expect(buttonOn(failed)).toEqual({ kind: "google", clientId: "client-1", stage: "failed" });
      expect(pageAfter(failed, { kind: "google_again_tapped" })).toEqual({ page, effects: [] });
    }
  });

  test("signing in with Google shows the Account, and lasts after a reload", () => {
    const token = { kind: "sign_in", google_id_token: "id-token-1" } as const;
    const google = pageAfter(offeredGoogle().page, { kind: "google_signed_in", idToken: "id-token-1" });
    const signedIn = pageAfter(google.page, answered(token, samsAccount({ receipts: [aReceipt] })));

    expect(google.effects).toContainEqual(asking(token));
    expect(signedIn.effects).toEqual([keeping({ signIn: SAMS_SIGN_IN }), asking(seeSpeechModels)]);
    expect(opened(FRONT_DESK, [], { signIn: SAMS_SIGN_IN }).effects).toContainEqual(asking(seeAccount));
    for (const { page } of [signedIn, signedInAsSam({ receipts: [aReceipt] })]) {
      expect(accountShown(page)?.money).toMatchObject({ credits: "$5.25" });
      expect(latestReceiptShown(page, inSeoul)).toMatchObject(aReceipt);
    }
  });
});

describe("Signing out", () => {
  test("signing out takes effect at once, whatever the Front desk answers", () => {
    const signOut = { kind: "sign_out", sign_in: SAMS_SIGN_IN } as const;
    const out = pageAfter(samsPage(), { kind: "sign_out_tapped" });
    const signedOutPage = pageAfter(out.page, answered(seeNobodys, signedOut)).page;

    expect(out.effects).toMatchObject([
      keeping({ signIn: null }),
      asking(signOut),
      asking(seeNobodys),
      { kind: "later" },
    ]);
    expect(startShown(signedOutPage).button).toEqual({ kind: "google", clientId: "client-1", stage: "offered" });
    for (const page of [out.page, signedOutPage]) {
      const buy = { kind: "buy", sign_in: SAMS_SIGN_IN, offer: 1 } as const;
      for (const late of [answered(signOut, null), answered(seeAccount, samsAccount()), answered(buy, null)]) {
        expect(pageAfter(page, late)).toEqual({ page, effects: [] });
      }
    }
  });

  test("a page signed out on another phone offers to sign in again, wherever it finds out", () => {
    const signedInPage = samsPage();
    const onceTapped = (happening: Happening) => pageAfter(signedInPage, happening);
    const signInAgain = { kind: "google", clientId: "client-1", stage: "offered" };
    const asks = [
      [onceTapped({ kind: "panel_tapped", opens: "account" }), seeAccount],
      [
        onceTapped({ kind: "group_named", name: "Choir" }),
        { kind: "make_group", sign_in: SAMS_SIGN_IN, name: "Choir" },
      ],
      [onceTapped({ kind: "refund_tapped" }), { kind: "refund", sign_in: SAMS_SIGN_IN }],
      [onceTapped({ kind: "buy_tapped", offer: 0 }), { kind: "buy", sign_in: SAMS_SIGN_IN, offer: 0 }],
      [hostStarting(), start],
    ] as const;

    for (const [{ page, effects }, asked] of asks) {
      expect(effects).toContainEqual(asking(asked));
      const out = pageAfter(page, answered(asked, signedOut));
      const closed = asked.kind === "buy" ? [{ kind: "close_checkout" }] : [];
      expect(out.effects).toEqual(expect.arrayContaining([keeping({ signIn: null }), ...closed]));
      expect(startShown(out.page)).toEqual({
        heading: "group",
        group: null,
        speaks: "English",
        problem: null,
        button: signInAgain,
      });
      expect(openShown(out.page).panel).toBeNull();
    }
  });

  test("a page signed out on another phone during its session stays in it, and only its Account goes", () => {
    const credits = pageAfter(told(hostRecording().page, [{ kind: "hosts_credits", low: true }]).page, {
      kind: "buy_credits_tapped",
    });
    const hosts = pageAfter(credits.page, answered(seeAccount, signedOut)).page;

    expect(credits.effects).toContainEqual(asking(seeAccount));
    expect(accountShown(hosts)).toBeNull();
    expect(menuShown(hosts)).toMatchObject({ micOn: true });
    expect(pageAfter(hosts, { kind: "end_confirmed" }).effects).toContainEqual(asking(endIt));
  });
});

describe("Back at Start", () => {
  test("back at Start with its last session over, the page asks for its Account, whose Credits have changed", () => {
    const over = told(hostRecording().page, [{ kind: "session_ended" }]).page;
    const kept = pageAfter(over, answered(seeReceipt, aReceipt)).page;
    const guests = told(guestRecording(), [{ kind: "session_ended" }]).page;
    const cancelled = pageAfter(hostStartingUp().page, { kind: "cancel_tapped" });
    const confirmed = pageAfter(cancelled.page, answered(endIt, { kind: "billing_stopped" }));
    const another = { kind: "done_tapped" } as const;

    expect(pageAfter(kept, another).effects).toEqual([asking(seeAccount)]);
    expect(pageAfter(guests, another).effects).toEqual([{ kind: "leave_link" }]);
    expect(cancelled.effects).toEqual([asking(endIt)]);
    expect(confirmed.effects).toEqual([asking(seeAccount)]);
    expect(pageAfter(confirmed.page, answered(seeAccount, null))).toEqual({ page: confirmed.page, effects: [] });
  });
});

describe("The Front desk out of reach", () => {
  test("a page opening says so once the Front desk has been silent for 3 seconds, until it answers", () => {
    const { page, effects } = opened(FRONT_DESK, ["en-GB"], { signIn: SAMS_SIGN_IN });
    const unanswered = { kind: "sign_in_unanswered" } as const;
    const silent = pageAfter(page, unanswered).page;
    const answers = pageAfter(silent, answered(seeAccount, signedOut)).page;

    expect(effects).toContainEqual({ kind: "later", seconds: 3, happening: unanswered });
    const button = { kind: "start", ready: false };
    expect(startShown(page)).toEqual({
      heading: "group",
      group: { name: something, opens: null, open: false },
      speaks: "English",
      problem: null,
      button,
    });
    expect(startShown(silent)).toMatchObject({ problem: something, button });
    expect(startShown(answers)).toMatchObject({ problem: null, button: { kind: "google" } });
  });

  test("an ask that gets no answer, or one that can't be read, is made again 2 seconds later", () => {
    const { page } = opened(FRONT_DESK, ["en-GB"], { signIn: SAMS_SIGN_IN, key: HOST_KEY });

    for (const text of [null, "<html>Bad Gateway</html>"]) {
      expect(pageAfter(page, { ...answered(seeAccount, null), text }).effects).toEqual([asking(seeAccount, 2)]);
      expect(pageAfter(page, { ...answered(followAsHost, null), text }).effects).toEqual([asking(followAsHost, 2)]);
    }
  });
});
