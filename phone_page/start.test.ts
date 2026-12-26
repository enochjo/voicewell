import { describe, expect, test } from "vitest";
import { accountShown, latestReceiptShown } from "./page/src/core/account";
import type { Happening } from "./page/src/core/happening";
import type { PageHeld } from "./page/src/core/held";
import { forgetting, keeping } from "./page/src/core/kept";
import { membersShown } from "./page/src/core/members";
import { menuShown } from "./page/src/core/menu";
import type { AccountRow, StartOpen } from "./page/src/core/place";
import { groupsShown, openShown, startShown } from "./page/src/core/start";
import { pageAfter } from "./page/src/core/whole_page";
import type { AccountShown, Member } from "./page/src/wire/front_desk_asks";
import {
  answered,
  aReceipt,
  asking,
  bookClub,
  endIt,
  followAsHost,
  frontDesk,
  guestRecording,
  hostRecording,
  hostStarting,
  hostStartingUp,
  inSeoul,
  memberOn,
  opened,
  progressed,
  samsAccount,
  samsPage,
  samsSignIn,
  seeAccount,
  seeNobodys,
  seeReceipt,
  settingUpFor,
  signedInAsSam,
  signedOut,
  something,
  start,
  startAnswered,
  told,
  trial,
} from "./played_page";

describe("Start", () => {
  const lastStart = { group: bookClub, speaks: "kor_Hang" };
  const startedOn = (page: PageHeld) =>
    pageAfter(page, { kind: "start_tapped", key: "host-key-2", at: 0 }).effects.find(
      ({ kind }) => kind === "ask_front_desk",
    );
  const startingWith = (group: number) => asking({ ...start, group, host_key: "host-key-2" });
  const tapped = (page: PageHeld, opens: StartOpen) => pageAfter(page, { kind: "panel_tapped", opens });
  const tappedRow = (page: PageHeld, row: AccountRow) => pageAfter(page, { kind: "account_row_tapped", row });

  test("a returning Host starts with one tap for the remembered Group and My language", () => {
    const { page } = signedInAsSam({}, { lastStart });

    expect(startShown(page)).toEqual({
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
    expect(groupsShown(listed).groups).toEqual([
      { ...trial, chosen: false },
      { ...bookClub, chosen: true },
    ]);
    expect(openShown(chosen).panel).toBeNull();
    expect(startedOn(chosen)).toEqual(startingWith(1));
  });

  test("a Host with no Group makes one, named in any script, and starts the session for it", () => {
    const none = signedInAsSam({ groups: [] }).page;
    const makeIt = { kind: "make_group", sign_in: samsSignIn, name: "독서 모임" } as const;
    const itsGroup = { kind: "group", id: 3, name: "독서 모임" } as const;
    const naming = { kind: "group_named", name: "독서 모임" } as const;
    const named = pageAfter(tapped(none, "new_group").page, naming);
    const unreached = pageAfter(named.page, answered(makeIt, null)).page;
    const made = pageAfter(named.page, answered(makeIt, { kind: "group_made", group: itsGroup })).page;

    expect(startShown(none)).toMatchObject({
      group: { opens: "new_group" },
      problem: something,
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

  test("a remembered Group the Account no longer has gives way to its first", () => {
    const gone = { lastStart: { group: { kind: "group", id: 9, name: "Gone" }, speaks: "eng_Latn" } } as const;
    const { page } = opened(frontDesk, ["en-GB"], { signIn: samsSignIn, ...gone });
    const listed = signedInAsSam({}, gone).page;

    expect(startShown(page)).toMatchObject({ group: { name: "Gone" } });
    expect(startShown(listed)).toMatchObject({ group: { name: "Trial" }, problem: null });
  });

  test("Start's panel opens on one thing at a time, and shuts when that is tapped again or chosen in", () => {
    const page = samsPage();
    const groups = tapped(page, "groups").page;
    const languages = tapped(groups, "languages").page;
    const account = tapped(page, "account").page;
    const refund = tappedRow(tappedRow(account, "credits").page, "refund").page;
    const made = answered(
      { kind: "make_group", sign_in: samsSignIn, name: "Choir" },
      { kind: "group_made", group: { kind: "group", id: 3, name: "Choir" } },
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
    expect([groupOpenAfter(), groupOpenAfter("groups"), groupOpenAfter("groups", "members")]).toEqual([
      false,
      true,
      true,
    ]);
    expect(groupOpenAfter("languages")).toBe(false);
  });

  test("the Account opens on what it holds now, not when the page opened", () => {
    const account = tapped(samsPage(), "account");
    const spent = pageAfter(account.page, answered(seeAccount, samsAccount({ credits: "$1.10" }))).page;

    expect(account.effects).toEqual([asking(seeAccount)]);
    expect(accountShown(spent)?.credits).toBe("$1.10");
  });

  test("why a session couldn't start shows on Start until the next start or signing out", () => {
    const renting = progressed(hostStartingUp().page, settingUpFor("renting", 180, 3), 3).page;
    const noCredits = "Starting a session needs $0.14 of Credits. You have $0.00.";
    const noGpu = "No GPU is free right now.";
    const steps = [
      [progressed(renting, { kind: "start_failed", why: noCredits }), noCredits],
      [progressed(renting, { kind: "start_failed", why: noGpu }), noGpu],
      [startAnswered(hostStarting().page, { kind: "all_rooms_busy" }), something],
    ] as const;

    for (const [{ page }, problem] of steps) {
      expect(startShown(page)).toMatchObject({ problem, button: { ready: true } });
      expect(startedOn(page)).toEqual(startingWith(1));
      expect(startShown(pageAfter(page, { kind: "sign_out_tapped" }).page).problem).toBeNull();
    }
  });

  test("what stands in the way now shows in place of why the last start failed, which comes back once it is gone", () => {
    const busy = startAnswered(hostStarting().page, { kind: "all_rooms_busy" }).page;
    const named = pageAfter(tapped(busy, "new_group").page, { kind: "group_named", name: "Choir" }).page;
    const makeIt = { kind: "make_group", sign_in: samsSignIn, name: "Choir" } as const;
    const unmade = pageAfter(named, answered(makeIt, null)).page;
    const noGroups = pageAfter(busy, answered(seeAccount, samsAccount({ groups: [] }))).page;
    const again = pageAfter(unmade, { kind: "start_tapped", key: "host-key-1", at: 0 }).page;
    const busyAgain = startAnswered(again, { kind: "all_rooms_busy" }).page;
    const [failed, unreached, first] = [busy, unmade, noGroups].map((page) => startShown(page).problem);

    expect(unreached).toEqual(something);
    expect(unreached).not.toBe(failed);
    expect(first).toBe(startShown(signedInAsSam({ groups: [] }).page).problem);
    expect(first).not.toBe(failed);
    expect(startShown(pageAfter(noGroups, answered(seeAccount, samsAccount())).page).problem).toBe(failed);
    expect(startShown(busyAgain).problem).toBe(failed);
  });

  test("a session started for a Group the person was removed from says so, and Start shows the Groups left", () => {
    const refused = startAnswered(hostStarting().page, { kind: "not_a_member" });
    const after = pageAfter(refused.page, answered(seeAccount, samsAccount({ groups: [bookClub] }))).page;

    expect(refused.effects).toEqual([asking(seeAccount), forgetting("host-key-1")]);
    expect(startShown(after)).toMatchObject({
      group: { name: "Book club" },
      problem: expect.stringContaining("Member"),
      button: { ready: true },
    });
    expect(startedOn(after)).toEqual(startingWith(2));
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

describe("A Group's Members", () => {
  const member = (group: number, account: number, name: string, you = false) =>
    ({ kind: "member", group, account, name, you }) as const;
  const [me, bob, meInTheClub] = [member(1, 7, "Sam", true), member(1, 8, "Bob"), member(2, 7, "Sam", true)];
  const members = [me, bob, meInTheClub];
  const remove = ({ group, account }: Member, group_may_go = false) =>
    ({ kind: "remove_member", sign_in: samsSignIn, group, account, group_may_go }) as const;
  const tapSeeMembers = { kind: "panel_tapped", opens: "members" } as const;
  const seen = (standing: Partial<AccountShown> = {}) =>
    pageAfter(signedInAsSam({ members, ...standing }).page, tapSeeMembers).page;
  const membersOn = (page: PageHeld) => membersShown(page) ?? [];
  const tapped = (page: PageHeld, { account }: Member) => pageAfter(page, { kind: "member_tapped", account }).page;
  const removed = (page: PageHeld, whose: Member) =>
    pageAfter(tapped(page, whose), { kind: "remove_member_tapped", member: whose });

  test("each Member of the chosen Group shows by name, with what removing them or leaving will do", () => {
    const page = seen();
    const [mine, bobs] = membersOn(page);

    expect(openShown(page).panel).toBe("members");
    expect(membersOn(page)).toHaveLength(2);
    expect(bobs).toMatchObject({ ...bob, line: expect.stringContaining("Bob"), note: null, ready: true });
    expect(mine).toMatchObject({ ...me, line: something, note: null, ready: true });
    expect(membersOn(pageAfter(page, tapSeeMembers).page)).toEqual([]);
    expect(openShown(tapped(page, bob)).member).toBe(bob.account);
    expect(openShown(tapped(tapped(page, bob), bob)).member).toBeNull();
  });

  test("the last Member is told that leaving does more than it does for others, and only then may the Group go", () => {
    const shut = pageAfter(seen(), { kind: "group_chosen", group: bookClub }).page;
    const chosen = pageAfter(shut, tapSeeMembers).page;
    const [others] = membersOn(seen({ members: [meInTheClub, member(2, 8, "Bob")], groups: [bookClub] }));
    const [last] = membersOn(chosen);

    expect(last).toMatchObject({ ...meInTheClub, line: something });
    expect(last?.line).not.toBe(others?.line);
    expect(removed(chosen, meInTheClub).effects).toEqual([asking(remove(meInTheClub, true))]);
    expect(removed(seen(), me).effects).toEqual([asking(remove(me, false))]);
  });

  test("whoever became the last Member unseen stays, is told so, and leaves with another tap", () => {
    const asked = removed(seen(), me).page;
    const kept = pageAfter(asked, answered(remove(me), samsAccount({ members: [me, meInTheClub] }))).page;
    const [before] = membersOn(asked);
    const [now] = membersOn(kept);

    expect(openShown(kept)).toMatchObject({ panel: "members", member: me.account });
    expect(now).toMatchObject({ ready: true });
    expect(now?.line).not.toBe(before?.line);
    expect(pageAfter(kept, { kind: "remove_member_tapped", member: me }).effects).toEqual([asking(remove(me, true))]);
  });

  test("a Group just made is asked for at once, so it stays chosen and its Members can be seen", () => {
    const choir = { kind: "group", id: 3, name: "Choir" } as const;
    const makeIt = { kind: "make_group", sign_in: samsSignIn, name: "Choir" } as const;
    const naming = pageAfter(signedInAsSam({ members }).page, { kind: "group_named", name: "Choir" }).page;
    const made = pageAfter(naming, answered(makeIt, { kind: "group_made", group: choir }));
    const [groups, itsMembers] = [
      [trial, bookClub, choir],
      [...members, member(3, 7, "Sam", true)],
    ];
    const known = pageAfter(made.page, answered(seeAccount, samsAccount({ groups, members: itsMembers }))).page;

    expect(made.effects).toEqual([asking(seeAccount)]);
    expect(groupsShown(made.page).membersReady).toBe(false);
    expect(groupsShown(known).membersReady).toBe(true);
    expect(startShown(made.page)).toMatchObject({ group: { name: "Choir" }, button: { ready: true } });
    expect(groupsShown(known)).toMatchObject({
      groups: [{ chosen: false }, { chosen: false }, { ...choir, chosen: true }],
      making: false,
    });
    expect(membersOn(pageAfter(known, tapSeeMembers).page)).toMatchObject([{ name: "Sam", you: true }]);
  });

  test("a Member removed goes from the Group, which stays open on those left", () => {
    const asked = removed(seen(), bob);
    const gone = pageAfter(asked.page, answered(remove(bob), samsAccount({ members: [me, meInTheClub] }))).page;

    expect(asked.effects).toEqual([asking(remove(bob))]);
    expect(membersOn(asked.page)).toMatchObject([{ note: null }, { note: something, ready: false }]);
    expect(membersOn(gone)).toMatchObject([{ ...me, note: null, ready: true }]);
    expect(openShown(gone)).toMatchObject({ panel: "members", member: null });
  });

  test("whoever leaves a Group starts with another, or with a new one when it was their only one", () => {
    const left = pageAfter(
      removed(seen(), me).page,
      answered(remove(me), samsAccount({ groups: [bookClub], members: [meInTheClub] })),
    ).page;
    const onlyOne = seen({ groups: [bookClub], members: [meInTheClub] });
    const none = pageAfter(
      removed(onlyOne, meInTheClub).page,
      answered(remove(meInTheClub, true), samsAccount({ groups: [], members: [] })),
    ).page;

    expect(startShown(left)).toMatchObject({ group: { name: "Book club", opens: "groups" }, button: { ready: true } });
    expect(startShown(none)).toMatchObject({ group: { opens: "new_group" }, button: { ready: false } });
    expect([left, none].map((page) => openShown(page).panel)).toEqual([null, null]);
  });

  test("a removal that gets no answer says so on that Member's row, and may be tapped again", () => {
    const lost = pageAfter(removed(seen(), bob).page, answered(remove(bob), null));
    const onAnother = pageAfter(tapped(removed(seen(), bob).page, me), answered(remove(bob), null)).page;

    expect(lost.effects).toEqual([asking(seeAccount)]);
    expect(membersOn(lost.page)).toMatchObject([{ note: null }, { note: something, ready: true }]);
    expect(membersOn(onAnother)).toMatchObject([{ note: null }, { note: null }]);
    expect(pageAfter(lost.page, { kind: "remove_member_tapped", member: bob }).effects).toEqual([asking(remove(bob))]);
    const wentThrough = pageAfter(lost.page, answered(seeAccount, samsAccount({ members: [me, meInTheClub] }))).page;
    expect(membersOn(wentThrough)).toHaveLength(1);
  });

  test("someone removed while looking at a Group's Members sees the Group go, not another's Members", () => {
    const after = pageAfter(
      tapped(seen(), bob),
      answered(seeAccount, samsAccount({ groups: [bookClub], members: [meInTheClub] })),
    ).page;

    expect(startShown(after)).toMatchObject({ group: { name: "Book club" } });
    expect(openShown(after).panel).toBeNull();
  });
});

describe("Signing in", () => {
  const offeredGoogle = () => pageAfter(opened(frontDesk, ["en-GB"]).page, answered(seeNobodys, signedOut));

  test("a page opening signed out asks the Front desk and offers Google's sign-in button", () => {
    const opening = opened(frontDesk, ["en-GB"]);

    expect(opening.effects).toContainEqual(asking(seeNobodys));
    expect(accountShown(opening.page)).toBeNull();
    expect(startShown(opening.page)).toMatchObject({ group: null, button: { kind: "start", ready: false } });
    expect(offeredGoogle().effects).toEqual([keeping({ signIn: null })]);
    expect(startShown(offeredGoogle().page)).toEqual({
      group: null,
      speaks: "English",
      problem: null,
      button: { kind: "google", clientId: "client-1", stage: "offered" },
    });
  });

  test("a Google button that couldn't load says so and is offered again on a tap, at Start or in a session", () => {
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
    expect(signedIn.effects).toEqual([keeping({ signIn: samsSignIn })]);
    expect(opened(frontDesk, [], { signIn: samsSignIn }).effects).toContainEqual(asking(seeAccount));
    for (const { page } of [signedIn, signedInAsSam({ receipts: [aReceipt] })]) {
      expect(accountShown(page)).toMatchObject({ credits: "$5.25" });
      expect(latestReceiptShown(page, inSeoul)).toMatchObject(aReceipt);
    }
  });

  test("signing out takes effect at once, whatever the Front desk answers", () => {
    const signOut = { kind: "sign_out", sign_in: samsSignIn } as const;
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
      const buy = { kind: "buy", sign_in: samsSignIn, offer: 1 } as const;
      for (const late of [answered(signOut, null), answered(seeAccount, samsAccount()), answered(buy, null)]) {
        expect(pageAfter(page, late)).toEqual({ page, effects: [] });
      }
    }
  });

  test("a page signed out on another phone offers to sign in again, wherever it finds out", () => {
    const signedInPage = samsPage();
    const tapped = (happening: Happening) => pageAfter(signedInPage, happening);
    const signInAgain = { kind: "google", clientId: "client-1", stage: "offered" };
    const asks = [
      [tapped({ kind: "panel_tapped", opens: "account" }), seeAccount],
      [tapped({ kind: "group_named", name: "Choir" }), { kind: "make_group", sign_in: samsSignIn, name: "Choir" }],
      [tapped({ kind: "refund_tapped" }), { kind: "refund", sign_in: samsSignIn }],
      [tapped({ kind: "buy_tapped", offer: 0 }), { kind: "buy", sign_in: samsSignIn, offer: 0 }],
      [hostStarting(), { kind: "start_session", sign_in: samsSignIn, group: 1, host_key: "host-key-1" }],
    ] as const;

    for (const [{ page, effects }, asked] of asks) {
      expect(effects).toContainEqual(asking(asked));
      const out = pageAfter(page, answered(asked, signedOut));
      const closed = asked.kind === "buy" ? [{ kind: "close_checkout" }] : [];
      expect(out.effects).toEqual(expect.arrayContaining([keeping({ signIn: null }), ...closed]));
      expect(startShown(out.page)).toEqual({ group: null, speaks: "English", problem: null, button: signInAgain });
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

  test("back at Start with its last session over, the page asks for its Account, whose Credits have changed", () => {
    const over = told(hostRecording().page, [{ kind: "session_ended" }]).page;
    const kept = pageAfter(over, answered(seeReceipt, aReceipt)).page;
    const guests = told(guestRecording(), [{ kind: "session_ended" }]).page;
    const cancelled = pageAfter(hostStartingUp().page, { kind: "cancel_tapped" });
    const confirmed = pageAfter(cancelled.page, answered(endIt, { kind: "billing_stopped" }));
    const another = { kind: "start_another_tapped" } as const;

    expect(pageAfter(kept, another).effects).toEqual([asking(seeAccount)]);
    expect(pageAfter(guests, another).effects).toEqual([{ kind: "leave_invite" }]);
    expect(cancelled.effects).toEqual([asking(endIt)]);
    expect(confirmed.effects).toEqual([asking(seeAccount)]);
    expect(pageAfter(confirmed.page, answered(seeAccount, null))).toEqual({ page: confirmed.page, effects: [] });
  });
});

describe("Buying Credits", () => {
  const buy_offers = [
    { kind: "buy_offer", pays: "$5", gets: "$4.10" },
    { kind: "buy_offer", pays: "$10", gets: "$8.47" },
  ] as const;
  const buy_terms = "Stripe takes its fee, then Voicewell takes 10%.";
  const buying = signedInAsSam({ buy_offers, buy_terms }).page;
  const buy = (offer: number) => ({ kind: "buy", sign_in: samsSignIn, offer }) as const;
  const tapped = pageAfter(buying, { kind: "buy_tapped", offer: 1 });

  test("each amount shows what it gets and what is taken from it, and opens Stripe's Checkout page", () => {
    const address = "https://checkout.stripe.test/1";
    const checkout = pageAfter(tapped.page, answered(buy(1), { kind: "checkout_opened", address }));

    expect(accountShown(buying)).toMatchObject({
      buys: [
        { kind: "buy_offer", pays: "$5", gets: "$4.10" },
        { kind: "buy_offer", pays: "$10", gets: "$8.47" },
      ],
      buyLine: expect.stringContaining(buy_terms),
      buyNote: null,
    });
    expect(tapped.effects).toEqual([asking(buy(1))]);
    expect(checkout.effects).toEqual([{ kind: "open_checkout", address }]);
  });

  test("when Buy gets no answer it says so, and Buy can be tapped again", () => {
    const unreached = pageAfter(tapped.page, answered(buy(1), null));

    expect(unreached.effects).toEqual([{ kind: "close_checkout" }]);
    expect(accountShown(unreached.page)).toMatchObject({ buyNote: something });
    expect(pageAfter(unreached.page, { kind: "buy_tapped", offer: 0 }).effects).toHaveLength(1);
  });
});

describe("The Front desk out of reach", () => {
  test("a page opening says so once the Front desk has been silent for 3 seconds, until it answers", () => {
    const { page, effects } = opened(frontDesk, ["en-GB"], { signIn: samsSignIn });
    const unanswered = { kind: "sign_in_unanswered" } as const;
    const silent = pageAfter(page, unanswered).page;
    const answers = pageAfter(silent, answered(seeAccount, signedOut)).page;

    expect(effects).toContainEqual({ kind: "later", seconds: 3, happening: unanswered });
    const button = { kind: "start", ready: false };
    expect(startShown(page)).toEqual({
      group: { name: something, opens: null, open: false },
      speaks: "English",
      problem: null,
      button,
    });
    expect(startShown(silent)).toMatchObject({ problem: something, button });
    expect(startShown(answers)).toMatchObject({ problem: null, button: { kind: "google" } });
  });

  test("an ask that gets no answer, or one that can't be read, is made again 2 seconds later", () => {
    const { page } = opened(frontDesk, ["en-GB"], { signIn: samsSignIn, key: "host-key-1" });

    for (const text of [null, "<html>Bad Gateway</html>"]) {
      expect(pageAfter(page, { ...answered(seeAccount, null), text }).effects).toEqual([asking(seeAccount, 2)]);
      expect(pageAfter(page, { ...answered(followAsHost, null), text }).effects).toEqual([asking(followAsHost, 2)]);
    }
  });
});
