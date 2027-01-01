import { describe, expect, test } from "vitest";
import type { PageHeld } from "./page/src/core/held";
import { type MembersShown, membersShown } from "./page/src/core/members";
import { openShown, otherGroupsShown, startShown } from "./page/src/core/start";
import { pageAfter } from "./page/src/core/whole_page";
import type { Member, SignInMark } from "./page/src/wire/front_desk_asks";
import { named } from "./page/src/wire/read";
import {
  accountId,
  answered,
  askedEarlier,
  asking,
  bookClub,
  endOn,
  GUEST_KEY,
  groupId,
  hostRecording,
  INVITE_LINK,
  memberOn,
  opened,
  progressed,
  readyToRecord,
  SAMS_SIGN_IN,
  type Standing,
  samsAccount,
  seeAccount,
  seeNobodys,
  signedInAsSam,
  signedOut,
  something,
  told,
  trial,
} from "./played_page";

const sam = { kind: "member", account: accountId(7), name: "Sam", you: true } as const;
const [me, meInTheClub] = [
  { ...sam, group: trial.id },
  { ...sam, group: bookClub.id },
];
const bob = { kind: "member", group: trial.id, account: accountId(8), name: "Bob", you: false } as const;
const members = [me, bob, meInTheClub];
const remove = ({ group, account }: Member, group_may_go = false) =>
  ({ kind: "remove_member", sign_in: SAMS_SIGN_IN, group, account, group_may_go }) as const;
const tapGroup = { kind: "panel_tapped", opens: "groups" } as const;
const seen = (standing: Partial<Standing> = {}) =>
  pageAfter(signedInAsSam({ members, ...standing }).page, tapGroup).page;
const panelOn = (page: PageHeld): MembersShown => {
  const shown = membersShown(page);
  if (shown === null) {
    throw new Error("The page shows no Members");
  }
  return shown;
};
const removalOf = (page: PageHeld, { account }: Member) => {
  const { others, own } = panelOn(page);
  return others.find(({ id }) => id === account)?.removal ?? own;
};
const tapped = (page: PageHeld, whose: Member) =>
  pageAfter(page, { kind: "removal_tapped", of: removalOf(page, whose).of });
const elsewhere = (page: PageHeld) => pageAfter(page, { kind: "elsewhere_tapped" }).page;
const removed = (page: PageHeld, whose: Member) => tapped(tapped(page, whose).page, whose);

describe("A Group's Members", () => {
  test("the chosen Group's other Members show by name, and the person may leave", () => {
    const page = seen();

    expect(openShown(page)).toMatchObject({ panel: "groups", leaf: "groups" });
    expect(panelOn(page)).toMatchObject({
      others: [{ name: "Bob", removal: { stage: "offered", note: null } }],
      own: { of: { kind: "leave_group" }, stage: "offered", note: null },
    });
    expect(membersShown(pageAfter(page, tapGroup).page)).toBeNull();
  });

  test("a Group just made is asked for at once, so it stays chosen and its Members can be seen", () => {
    const choir = { kind: "group", id: groupId(3), name: "Choir" } as const;
    const makeIt = { kind: "make_group", sign_in: SAMS_SIGN_IN, name: "Choir" } as const;
    const naming = pageAfter(signedInAsSam({ members }).page, { kind: "group_named", name: "Choir" }).page;
    const made = pageAfter(naming, answered(makeIt, { kind: "group_made", group: choir }));
    const [groups, itsMembers] = [
      [trial, bookClub, choir],
      [...members, { ...sam, group: choir.id }],
    ];
    const known = pageAfter(made.page, answered(seeAccount, samsAccount({ groups, members: itsMembers }))).page;

    expect(made.effects).toEqual([asking(seeAccount)]);
    expect(openShown(pageAfter(made.page, tapGroup).page)).toMatchObject({ panel: "groups", leaf: null });
    expect(startShown(made.page)).toMatchObject({ group: { name: "Choir" }, button: { ready: true } });
    expect(otherGroupsShown(pageAfter(known, tapGroup).page)).toEqual([trial, bookClub]);
    expect(panelOn(pageAfter(known, tapGroup).page)).toMatchObject({
      others: [],
      own: { of: { kind: "delete_group" } },
    });
  });
});

describe("Removing a Member", () => {
  test("one tap only asks for a second, and the second removes that Member, with the panel still open", () => {
    const once = tapped(seen(), bob);
    const twice = tapped(once.page, bob);
    const gone = pageAfter(twice.page, answered(remove(bob), samsAccount({ members: [me, meInTheClub] }))).page;

    expect(once.effects).toEqual([]);
    expect(removalOf(once.page, bob)).toMatchObject({ stage: "waiting", says: expect.stringContaining("Bob") });
    expect(twice.effects).toEqual([asking(remove(bob))]);
    expect(removalOf(twice.page, bob).stage).toBe("asking");
    expect(tapped(twice.page, bob).effects).toEqual([]);
    expect(panelOn(gone).others).toEqual([]);
    expect(openShown(gone).panel).toBe("groups");
  });

  test("whoever is removed, or left, stays gone when newer news of the Account came first", () => {
    const overtaken = (whose: Member, standing: Partial<Standing>) =>
      pageAfter(removed(seen(), whose).page, askedEarlier(answered(remove(whose), samsAccount(standing)))).page;
    const left = overtaken(me, { groups: [bookClub], members: [meInTheClub] });

    expect(panelOn(overtaken(bob, { members: [me, meInTheClub] })).others).toEqual([]);
    expect(panelOn(overtaken(bob, { members })).others).toMatchObject([{ name: "Bob" }]);
    expect(startShown(left)).toMatchObject({ group: { name: "Book club" } });
    expect(otherGroupsShown(pageAfter(left, tapGroup).page)).toEqual([]);
  });

  test("a tap on anything else puts back what waited for its second tap", () => {
    const once = tapped(seen(), bob).page;
    const leaving = tapped(once, me).page;

    expect(elsewhere(once)).toEqual(seen());
    expect(tapped(elsewhere(once), bob).effects).toEqual([]);
    expect([removalOf(leaving, bob).stage, removalOf(leaving, me).stage]).toEqual(["offered", "waiting"]);
  });

  test("a removal that gets no answer says so, and one more tap tries it again", () => {
    const asked = removed(seen(), bob).page;
    const lost = pageAfter(elsewhere(asked), answered(remove(bob), null));
    const wentThrough = pageAfter(lost.page, answered(seeAccount, samsAccount({ members: [me, meInTheClub] }))).page;

    expect(lost.effects).toEqual([asking(seeAccount)]);
    expect(removalOf(lost.page, bob)).toMatchObject({ stage: "waiting", note: something });
    expect(removalOf(lost.page, me)).toMatchObject({ stage: "offered", note: null });
    expect(tapped(lost.page, bob).effects).toEqual([asking(remove(bob))]);
    expect(removalOf(elsewhere(lost.page), bob)).toMatchObject({ stage: "offered", note: null });
    expect(panelOn(wentThrough).others).toEqual([]);
  });

  test("someone removed while looking at a Group's Members sees the Group go, not another's Members", () => {
    const after = pageAfter(
      tapped(seen(), bob).page,
      answered(seeAccount, samsAccount({ groups: [bookClub], members: [meInTheClub] })),
    ).page;

    expect(startShown(after)).toMatchObject({ group: { name: "Book club" } });
    expect(openShown(after).panel).toBeNull();
  });
});

describe("Leaving a Group", () => {
  test("leaving takes two taps, and only the last Member's deletes the Group", () => {
    const last = seen({ groups: [bookClub], members: [meInTheClub] });

    expect(tapped(seen(), me).effects).toEqual([]);
    expect(removed(seen(), me).effects).toEqual([asking(remove(me, false))]);
    expect(panelOn(last).own.of.kind).toBe("delete_group");
    expect(tapped(last, meInTheClub).effects).toEqual([]);
    expect(removed(last, meInTheClub).effects).toEqual([asking(remove(meInTheClub, true))]);
  });

  test("whoever became the last Member unseen stays, and deletes the Group only with two more taps", () => {
    const alone = samsAccount({ members: [me, meInTheClub] });
    const kept = pageAfter(removed(seen(), me).page, answered(remove(me), alone)).page;
    const whileWaiting = pageAfter(tapped(seen(), me).page, answered(seeAccount, alone)).page;

    for (const page of [kept, whileWaiting]) {
      expect(panelOn(page).own).toMatchObject({ of: { kind: "delete_group" }, stage: "offered" });
      expect(removed(page, me).effects).toEqual([asking(remove(me, true))]);
    }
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
});

describe("Becoming a member", () => {
  const join = { kind: "become_a_member", sign_in: named<SignInMark>("sign-in-mark-2"), guest_key: GUEST_KEY } as const;
  const tap = { kind: "become_member_tapped" } as const;
  const signedInWithGoogle = (page: PageHeld) =>
    [
      { kind: "google_signed_in", idToken: "id-token-2" } as const,
      answered(
        { kind: "sign_in", google_id_token: "id-token-2" },
        samsAccount({ sign_in: named<SignInMark>("sign-in-mark-2") }),
      ),
    ].reduce((at, happening) => pageAfter(at, happening).page, page);
  const signedIn = (page: PageHeld) => signedInWithGoogle(pageAfter(page, answered(seeNobodys, signedOut)).page);
  const became = { kind: "became_a_member", group: bookClub } as const;

  test("a Guest becomes a Member of the session's Group while it is live", () => {
    const inIt = signedIn(readyToRecord().page);
    const asked = pageAfter(inIt, tap);
    const joined = pageAfter(asked.page, answered(join, became)).page;

    expect(memberOn(inIt)).toMatchObject({ note: null, button: { kind: "become_a_member", ready: true } });
    expect(asked.effects).toEqual([asking(join)]);
    expect(memberOn(asked.page)).toMatchObject({ note: something, button: { ready: false } });
    expect(memberOn(joined)).toMatchObject({ note: something, button: null });
    expect(memberOn(hostRecording().page)).toBeNull();
  });

  test("a session that has ended offers no Guest to become a Member, and leads every Guest to Start", () => {
    const inIt = signedIn(readyToRecord().page);
    const theEnd = [{ kind: "session_ended" }];
    const wasThere = told(inIt, theEnd).page;
    const whileAsking = told(pageAfter(inIt, tap).page, theEnd).page;
    const opensLate = progressed(signedIn(opened(INVITE_LINK, ["ko-KR"]).page), {
      kind: "session_over",
      was_live: true,
    }).page;
    const why = "A Group can be joined only while its session is live.";
    const answers = [became, { kind: "membership_refused", why }, null] as const;

    for (const answer of answers) {
      expect(pageAfter(whileAsking, answered(join, answer))).toEqual({ page: whileAsking, effects: [] });
    }
    for (const page of [wasThere, whileAsking, opensLate]) {
      expect(memberOn(page)).toBeNull();
      expect(endOn(page)).toEqual({ line: something, receipt: null });
      expect(startShown(pageAfter(page, { kind: "done_tapped" }).page)).toMatchObject({ problem: null });
    }
  });

  test("a Guest signed out on another phone may sign in and ask again", () => {
    const asked = pageAfter(signedIn(readyToRecord().page), tap).page;
    const out = pageAfter(asked, answered(join, signedOut)).page;

    expect(memberOn(out)).toMatchObject({ note: null, button: { kind: "google", clientId: "client-1" } });
    expect(pageAfter(signedInWithGoogle(out), tap).effects).toEqual([asking(join)]);
  });

  test("whoever signs in after someone became a Member, or was refused, is offered to become one", () => {
    const why = "A Group can be joined only while its session is live.";
    const asked = pageAfter(signedIn(readyToRecord().page), tap).page;
    const mark = named<SignInMark>("sign-in-mark-2");

    for (const answer of [became, { kind: "membership_refused", why }] as const) {
      const before = pageAfter(asked, answered(join, answer)).page;
      const next = signedInWithGoogle(
        pageAfter(before, answered({ kind: "see_account", sign_in: mark }, signedOut)).page,
      );

      expect(memberOn(next)).toMatchObject({ note: null, button: { kind: "become_a_member", ready: true } });
    }
  });

  test("a refusal or no answer is shown in words, and the Guest may try again", () => {
    const why = "A Group can be joined only while its session is live.";
    const asked = pageAfter(signedIn(readyToRecord().page), tap).page;
    const refused = pageAfter(asked, answered(join, { kind: "membership_refused", why })).page;
    const again = pageAfter(refused, tap);

    expect(memberOn(refused)).toMatchObject({ note: why, button: { ready: true } });
    expect(again.effects).toEqual([asking(join)]);
    expect(memberOn(pageAfter(again.page, answered(join, null)).page)).toMatchObject({
      note: something,
      button: { ready: true },
    });
  });
});
