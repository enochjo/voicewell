import { describe, expect, test } from "vitest";
import type { PageHeld } from "./page/src/core/held";
import type { StartOpen } from "./page/src/core/place";
import { newGroupShown, openShown, otherGroupsShown, startShown } from "./page/src/core/start";
import { pageAfter } from "./page/src/core/whole_page";
import {
  answered,
  askedEarlier,
  asking,
  everyRoomBusy,
  groupId,
  hostStarting,
  NEXT_HOST_KEY,
  SAMS_SIGN_IN,
  samsAccount,
  samsPage,
  seeAccount,
  signedInAsSam,
  something,
  start,
  startAnswered,
} from "./played_page";

const makeChoir = { kind: "make_group", sign_in: SAMS_SIGN_IN, name: "Choir" } as const;
const choir = { kind: "group", id: groupId(3), name: "Choir" } as const;
const tapped = (page: PageHeld, opens: StartOpen) => pageAfter(page, { kind: "panel_tapped", opens });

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
    expect(newGroupShown(named.page)).toEqual({ making: true, note: null });
    expect(pageAfter(named.page, naming).effects).toEqual([]);
    expect(newGroupShown(unreached)).toEqual({ making: false, note: something });
    expect(pageAfter(unreached, naming).effects).toHaveLength(1);
    expect(startShown(made)).toMatchObject({ group: { name: "독서 모임" }, problem: null });
    expect([newGroupShown(made), openShown(made).leaf]).toEqual([null, "rows"]);
    expect(pageAfter(made, { kind: "start_tapped", key: NEXT_HOST_KEY, at: 0 }).effects).toContainEqual(
      asking({ ...start, group: groupId(3), host_key: NEXT_HOST_KEY }),
    );
  });

  test("a Group just made stays chosen when an older answer about the Account comes without it", () => {
    const naming = pageAfter(samsPage(), { kind: "group_named", name: "Choir" }).page;
    const made = pageAfter(naming, answered(makeChoir, { kind: "group_made", group: choir }));
    const late = pageAfter(made.page, askedEarlier(answered(seeAccount, samsAccount())));

    expect(startShown(late.page)).toMatchObject({ group: { name: "Choir" } });
    expect(made.effects).toContainEqual(asking(seeAccount));
  });

  test("while a Group is named, Start session and what stands beneath it are gone, for a first Group and a further one", () => {
    const first = tapped(signedInAsSam({ groups: [] }).page, "new_group").page;
    const further = tapped(tapped(samsPage(["xx-XX"]), "groups").page, "new_group").page;
    const afterAFailedStart = tapped(startAnswered(hostStarting().page, everyRoomBusy).page, "new_group").page;

    for (const page of [first, further, afterAFailedStart]) {
      expect(newGroupShown(page)).toEqual({ making: false, note: null });
      expect(startShown(page)).toMatchObject({ button: null, problem: null });
      expect(openShown(page).leaf).toBeNull();
      expect(otherGroupsShown(page)).toBeNull();
    }
  });

  test("Cancel goes back to Start as it was, even after the Front desk couldn't be reached", () => {
    const withNone = signedInAsSam({ groups: [] }).page;

    for (const [before, naming] of [
      [withNone, tapped(withNone, "new_group").page],
      [samsPage(), tapped(tapped(samsPage(), "groups").page, "new_group").page],
    ] as const) {
      const unreached = pageAfter(
        pageAfter(naming, { kind: "group_named", name: "Choir" }).page,
        answered(makeChoir, null),
      ).page;

      for (const page of [naming, unreached]) {
        const back = tapped(page, "new_group").page;

        expect(startShown(back)).toEqual(startShown(before));
        expect([newGroupShown(back), openShown(back).leaf]).toEqual([null, "rows"]);
        expect(newGroupShown(tapped(back, "new_group").page)).toEqual({ making: false, note: null });
      }
    }
  });

  test("whose last session is still ending is told so while naming a Group too", () => {
    const ending = pageAfter(hostStarting().page, { kind: "cancel_tapped" }).page;

    expect(startShown(tapped(ending, "new_group").page)).toMatchObject({
      button: null,
      problem: null,
      stillEnding: something,
    });
  });
});
