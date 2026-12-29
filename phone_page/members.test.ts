import { describe, expect, test } from "vitest";
import type { PageHeld } from "./page/src/core/held";
import { membersShown } from "./page/src/core/members";
import { groupsShown, openShown, startShown } from "./page/src/core/start";
import { pageAfter } from "./page/src/core/whole_page";
import type { AccountShown, Member } from "./page/src/wire/front_desk_asks";
import {
  answered,
  asking,
  askOf,
  bookClub,
  endOn,
  groupOf,
  hostRecording,
  INVITE_LINK,
  memberOf,
  memberOn,
  opened,
  progressed,
  readyToRecord,
  SAMS_SIGN_IN,
  samsAccount,
  seeAccount,
  seeNobodys,
  signedInAsSam,
  signedOut,
  something,
  told,
  trial,
} from "./played_page";

const me = memberOf({ group: trial.id, account: 7, name: "Sam", you: true });
const meInTheClub = { ...me, group: bookClub.id };
const bob = memberOf({ group: trial.id, account: 8, name: "Bob", you: false });
const members = [me, bob, meInTheClub];
const remove = ({ group, account }: Member, { group_may_go } = { group_may_go: false }) =>
  ({ kind: "remove_member", sign_in: SAMS_SIGN_IN, group, account, group_may_go }) as const;
const tapSeeMembers = { kind: "panel_tapped", opens: "members" } as const;
const seen = (standing: Partial<AccountShown> = {}) =>
  pageAfter(signedInAsSam({ members, ...standing }).page, tapSeeMembers).page;
const membersOn = (page: PageHeld) => {
  const { others, you } = membersShown(page) ?? { others: [], you: [] };
  return [...you, ...others];
};
const tapped = (page: PageHeld, { account }: Member) => pageAfter(page, { kind: "member_tapped", account }).page;
const removed = (page: PageHeld, whose: Member) =>
  pageAfter(tapped(page, whose), { kind: "remove_member_tapped", member: whose });

describe("A Group's Members", () => {
  test("each Member of the chosen Group shows by name, with what removing them or leaving will do", () => {
    const page = seen();
    const [mine, bobs] = membersOn(page);

    expect(openShown(page).panel).toBe("members");
    expect(membersOn(page)).toHaveLength(2);
    expect(bobs).toMatchObject({ ...bob, line: expect.stringContaining("Bob"), ask: { kind: "ready", note: null } });
    expect(mine).toMatchObject({ ...me, line: something, ask: { kind: "ready", note: null } });
    expect(membersOn(pageAfter(page, tapSeeMembers).page)).toEqual([]);
    expect(openShown(tapped(page, bob)).member).toBe(bob.account);
    expect(openShown(tapped(tapped(page, bob), bob)).member).toBeNull();
  });

  test("a Group just made is asked for at once, so it stays chosen and its Members can be seen", () => {
    const choir = groupOf(3, "Choir");
    const makeIt = { kind: "make_group", sign_in: SAMS_SIGN_IN, name: "Choir" } as const;
    const naming = pageAfter(signedInAsSam({ members }).page, { kind: "group_named", name: "Choir" }).page;
    const made = pageAfter(naming, answered(makeIt, { kind: "group_made", group: choir }));
    const [groups, itsMembers] = [
      [trial, bookClub, choir],
      [...members, { ...me, group: choir.id }],
    ];
    const known = pageAfter(made.page, answered(seeAccount, samsAccount({ groups, members: itsMembers }))).page;

    expect(made.effects).toEqual([asking(seeAccount)]);
    expect(groupsShown(made.page).chosen?.membersReady).toBe(false);
    expect(groupsShown(known).chosen?.membersReady).toBe(true);
    expect(startShown(made.page)).toMatchObject({ group: { name: "Choir" }, button: { ready: true } });
    expect(groupsShown(known)).toMatchObject({
      groups: [{ chosen: false }, { chosen: false }, { ...choir, chosen: true }],
      making: false,
    });
    expect(membersOn(pageAfter(known, tapSeeMembers).page)).toMatchObject([{ name: "Sam", you: true }]);
  });
});

describe("Removing a Member", () => {
  test("a Member removed goes from the Group, which stays open on those left", () => {
    const asked = removed(seen(), bob);
    const gone = pageAfter(asked.page, answered(remove(bob), samsAccount({ members: [me, meInTheClub] }))).page;

    expect(asked.effects).toEqual([asking(remove(bob))]);
    expect(membersOn(asked.page)).toMatchObject([
      { ask: { kind: "ready", note: null } },
      { ask: { kind: "asking", note: something } },
    ]);
    expect(membersOn(gone)).toMatchObject([{ ...me, ask: { kind: "ready", note: null } }]);
    expect(openShown(gone)).toMatchObject({ panel: "members", member: null });
  });

  test("a removal that gets no answer says so on that Member's row, and may be tapped again", () => {
    const lost = pageAfter(removed(seen(), bob).page, answered(remove(bob), null));
    const onAnother = pageAfter(tapped(removed(seen(), bob).page, me), answered(remove(bob), null)).page;

    expect(lost.effects).toEqual([asking(seeAccount)]);
    expect(membersOn(lost.page)).toMatchObject([
      { ask: { kind: "ready", note: null } },
      { ask: { kind: "ready", note: something } },
    ]);
    expect(membersOn(onAnother)).toMatchObject([
      { ask: { kind: "ready", note: null } },
      { ask: { kind: "ready", note: null } },
    ]);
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

describe("Leaving a Group", () => {
  test("the last Member is told that leaving does more than it does for others, and only then may the Group go", () => {
    const shut = pageAfter(seen(), { kind: "group_chosen", group: bookClub }).page;
    const chosen = pageAfter(shut, tapSeeMembers).page;
    const shared = seen({ members: [meInTheClub, { ...bob, group: bookClub.id }], groups: [bookClub] });
    const [others] = membersOn(shared);
    const [last] = membersOn(chosen);

    expect(last).toMatchObject({ ...meInTheClub, line: something });
    expect(last?.line).not.toBe(others?.line);
    expect(removed(chosen, meInTheClub).effects).toEqual([asking(remove(meInTheClub, { group_may_go: true }))]);
    expect(removed(seen(), me).effects).toEqual([asking(remove(me))]);
  });

  test("whoever became the last Member unseen stays, is told so, and leaves with another tap", () => {
    const asked = removed(seen(), me).page;
    const kept = pageAfter(asked, answered(remove(me), samsAccount({ members: [me, meInTheClub] }))).page;
    const [before] = membersOn(asked);
    const [now] = membersOn(kept);

    expect(openShown(kept)).toMatchObject({ panel: "members", member: me.account });
    expect(now).toMatchObject({ ask: { kind: "ready" } });
    expect(now?.line).not.toBe(before?.line);
    expect(pageAfter(kept, { kind: "remove_member_tapped", member: me }).effects).toEqual([
      asking(remove(me, { group_may_go: true })),
    ]);
  });

  test("whoever leaves a Group starts with another, or with a new one when it was their only one", () => {
    const left = pageAfter(
      removed(seen(), me).page,
      answered(remove(me), samsAccount({ groups: [bookClub], members: [meInTheClub] })),
    ).page;
    const onlyOne = seen({ groups: [bookClub], members: [meInTheClub] });
    const none = pageAfter(
      removed(onlyOne, meInTheClub).page,
      answered(remove(meInTheClub, { group_may_go: true }), samsAccount({ groups: [], members: [] })),
    ).page;

    expect(startShown(left)).toMatchObject({
      group: { name: "Book club", picks: { panel: "groups" } },
      button: { ready: true },
    });
    expect(startShown(none)).toMatchObject({ group: { picks: { panel: "new_group" } }, button: { ready: false } });
    expect([left, none].map((page) => openShown(page).panel)).toEqual([null, null]);
  });
});

describe("Becoming a member", () => {
  const join = askOf("become_a_member", { sign_in: "sign-in-mark-2", guest_key: "guest-key-1" });
  const tap = { kind: "become_member_tapped" } as const;
  const signedInWithGoogle = (page: PageHeld) =>
    [
      { kind: "google_signed_in", idToken: "id-token-2" } as const,
      answered({ kind: "sign_in", google_id_token: "id-token-2" }, samsAccount({ sign_in: join.sign_in })),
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
    expect(memberOn(joined)).toMatchObject({ note: expect.stringContaining("Book club"), button: null });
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
    const why = "Not while the moon is out.";
    const answers = [became, { kind: "membership_refused", why }, null] as const;

    for (const answer of answers) {
      expect(pageAfter(whileAsking, answered(join, answer))).toEqual({ page: whileAsking, effects: [] });
    }
    for (const page of [wasThere, whileAsking, opensLate]) {
      expect(memberOn(page)).toBeNull();
      expect(endOn(page)).toEqual({ kind: "guests", line: something });
      expect(startShown(pageAfter(page, { kind: "start_another_tapped" }).page)).toMatchObject({ problem: null });
    }
  });

  test("a Guest signed out on another phone may sign in and ask again", () => {
    const asked = pageAfter(signedIn(readyToRecord().page), tap).page;
    const out = pageAfter(asked, answered(join, signedOut)).page;

    expect(memberOn(out)).toMatchObject({ note: null, button: { kind: "google", clientId: "client-1" } });
    expect(pageAfter(signedInWithGoogle(out), tap).effects).toEqual([asking(join)]);
  });

  test("a refusal or no answer is shown in words, and the Guest may try again", () => {
    const why = "Not while the moon is out.";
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
