import { describe, expect, test } from "vitest";
import { accountShown, latestReceiptShown } from "./page/src/core/account";
import type { Asked } from "./page/src/core/front_desk";
import type { Happening } from "./page/src/core/happening";
import type { PageHeld } from "./page/src/core/held";
import { forgetting, keeping } from "./page/src/core/kept";
import { menuShown } from "./page/src/core/menu";
import { rememberedShown } from "./page/src/core/remembered";
import { openShown, startShown } from "./page/src/core/start";
import { type PageStep, pageAfter } from "./page/src/core/whole_page";
import type { SignInMark } from "./page/src/wire/front_desk_asks";
import { named } from "./page/src/wire/read";
import {
  answered,
  asking,
  endIt,
  endOn,
  FRONT_DESK,
  guestRecording,
  hostStarting,
  hostsWayIn,
  inSeoul,
  letIn,
  memberOn,
  opened,
  progressed,
  recording,
  SAMS_SIGN_IN,
  samsAccount,
  seeAccount,
  seeNobodys,
  seeReceipt,
  signedOut,
  startAnswered,
  told,
  trial,
  voiceId,
  yours,
} from "./played_page";

const byHostLink = { kind: "signed_out", signs_in: { kind: "by_host_link" } } as const;
const annsVoice = {
  kind: "voice_in_group",
  group: trial.id,
  id: voiceId("ann"),
  name: "Ann",
  whose: "nobodys",
} as const;
const atHome = { ...samsAccount({ members: null, voices: [annsVoice] }), money: null };
const alone = answered(seeAccount, atHome);

const HOST_LINK = `${FRONT_DESK}#host=${SAMS_SIGN_IN}`;
const OLDER_SIGN_IN = named<SignInMark>("older-sign-in");

function asksIn({ effects }: PageStep): readonly Asked[] {
  return effects.flatMap((effect) => (effect.kind === "ask_front_desk" ? [effect.asked] : []));
}

function answersWithGoogle(asked: Asked): readonly Happening[] {
  const refused = [answered(asked, null), answered(asked, signedOut)];
  return asked.kind === "see_speech_models" || asked.kind === "sign_out"
    ? refused
    : [...refused, answered(asked, samsAccount({ sign_in: OLDER_SIGN_IN }))];
}

function tapsOffered(page: PageHeld): readonly Happening[] {
  return [
    ...(startShown(page).button?.kind === "google" ? [{ kind: "google_signed_in", idToken: "token-1" } as const] : []),
    ...(accountShown(page) === null ? [] : [{ kind: "sign_out_tapped" } as const]),
  ];
}

interface Followed {
  readonly plain: PageStep;
  readonly linked: PageStep;
  readonly unanswered: readonly Asked[];
}

function everyOrder(so: Followed, happenings: number): readonly Followed[] {
  if (happenings === 0) {
    return [so];
  }
  const waiting = [...so.unanswered, ...asksIn(so.plain)];
  const nexts = [
    ...waiting.flatMap((asked) =>
      answersWithGoogle(asked).map((next) => ({ next, unanswered: waiting.filter((other) => other !== asked) })),
    ),
    ...tapsOffered(so.plain.page).map((next) => ({ next, unanswered: waiting })),
  ];
  const later = nexts.flatMap(({ next, unanswered }) =>
    everyOrder(
      { plain: pageAfter(so.plain.page, next), linked: pageAfter(so.linked.page, next), unanswered },
      happenings - 1,
    ),
  );
  return [so, ...later];
}

const asSeen = ({ page, effects }: PageStep) => ({
  start: startShown(page),
  effects: effects
    .filter(({ kind }) => kind !== "leave_link")
    .map((effect) => (effect.kind === "later" ? { later: effect.seconds } : effect)),
});

const endedForAGuest = endOn(told(guestRecording(), [{ kind: "session_ended" }]).page).line;

function hostingForFree() {
  const session = { ...yours(true), costs_credits: false };
  const going = startAnswered(hostStarting().page, session).page;
  const joining = progressed(going, { ...hostsWayIn, session }).page;
  return recording(pageAfter(told(joining, [letIn]).page, { kind: "join_tapped" }).page).page;
}

const rowsOn = (page: PageHeld) => menuShown(page)?.rows.map((rows) => rows.map(({ name }) => name));

describe("Hosting by the Host link", () => {
  test("opening it signs in for good, once Voicewell says that people sign in by it", () => {
    const linked = opened(HOST_LINK);
    const tried = pageAfter(linked.page, answered(seeNobodys, byHostLink));
    const signedIn = pageAfter(tried.page, alone);

    expect(linked.effects).toContainEqual(asking(seeNobodys));
    expect(linked.effects).toContainEqual({ kind: "leave_link" });
    expect(tried.effects).toContainEqual(asking(seeAccount));
    expect(signedIn.effects).toContainEqual(keeping({ signIn: SAMS_SIGN_IN }));
    expect(startShown(signedIn.page).button?.kind).toBe("start");
  });

  test("a newer one takes the place of a sign-in only once that no longer works", () => {
    const linked = opened(HOST_LINK, [], { signIn: OLDER_SIGN_IN }).page;
    const older = { ...seeAccount, sign_in: OLDER_SIGN_IN };
    const replaced = pageAfter(linked, answered(older, byHostLink));
    const stillWorks = pageAfter(linked, answered(older, { ...atHome, sign_in: OLDER_SIGN_IN }));

    expect(replaced.effects).toContainEqual(asking(seeAccount));
    expect(pageAfter(replaced.page, alone).effects).toContainEqual(keeping({ signIn: SAMS_SIGN_IN }));
    expect(stillWorks.effects).toContainEqual(keeping({ signIn: OLDER_SIGN_IN }));
    expect(JSON.stringify(stillWorks.effects)).not.toContain(SAMS_SIGN_IN);
  });

  test("one that is wrong is tried once, and Start says to open the right one", () => {
    const tried = pageAfter(opened(HOST_LINK).page, answered(seeNobodys, byHostLink)).page;
    const refused = pageAfter(tried, answered(seeAccount, byHostLink));

    expect(refused.effects).toEqual([keeping({ signIn: null })]);
    expect(startShown(refused.page).button?.kind).toBe("host_link");
  });

  test.each([
    { kept: "a sign-in", signIn: OLDER_SIGN_IN },
    { kept: "no sign-in", signIn: null },
  ])(
    "where people sign in with Google, one changes nothing for a Phone with $kept, in any order of answers",
    ({ signIn }) => {
      const plain = opened(FRONT_DESK, [], { signIn });
      const linked = opened(HOST_LINK, [], { signIn });

      const orders = everyOrder({ plain, linked, unanswered: [] }, 7);

      expect(orders.length).toBeGreaterThan(1000);
      expect(orders.map((each) => asSeen(each.linked))).toEqual(orders.map((each) => asSeen(each.plain)));
    },
  );

  test("signed out, Start says to open it, and offers no other way in", () => {
    const start = startShown(pageAfter(opened(FRONT_DESK).page, answered(seeNobodys, byHostLink)).page);

    expect(start).toMatchObject({ problem: expect.stringContaining("Host link"), button: { kind: "host_link" } });
  });

  test("with no money and no Members, neither is spoken of, and a voice can only be deleted", () => {
    const signedIn = pageAfter(opened(FRONT_DESK, [], { signIn: SAMS_SIGN_IN }).page, alone).page;

    expect(accountShown(signedIn)).toMatchObject({ money: null, deletion: null });
    expect(latestReceiptShown(signedIn, inSeoul)).toBeNull();
    expect(openShown(pageAfter(signedIn, { kind: "panel_tapped", opens: "groups" }).page).leaf).toBeNull();
    expect(rememberedShown(signedIn)).toMatchObject([{ name: "Ann", removal: { stage: "offered" } }]);
  });

  test("the Menu offers its Host no Credits, and a Guest no Membership", () => {
    const guest = pageAfter(guestRecording(), answered(seeNobodys, byHostLink)).page;

    expect(rowsOn(hostingForFree())).toEqual([["language", "mic", "invite"], ["end"]]);
    expect(rowsOn(guest)).toEqual([["language", "mic", "invite"]]);
    expect(memberOn(guest)).toBeNull();
  });

  test("a session that costs nothing ends without a receipt, asked for or awaited", () => {
    const ended = pageAfter(hostingForFree(), { kind: "end_confirmed" });
    const another = pageAfter(ended.page, { kind: "done_tapped" });

    expect(endOn(ended.page)).toEqual({ line: endedForAGuest, receipt: null });
    expect(ended.effects).toContainEqual(asking(endIt));
    expect(ended.effects).toContainEqual(forgetting(endIt.host_key));
    expect(ended.effects).not.toContainEqual(asking(seeReceipt));
    expect(startShown(another.page).button?.kind).toBe("start");
  });
});
