import { describe, expect, test } from "vitest";
import { accountShown, latestReceiptShown } from "./page/src/core/account";
import { forgetting, keeping } from "./page/src/core/kept";
import { menuShown } from "./page/src/core/menu";
import { groupsShown, startShown } from "./page/src/core/start";
import { pageAfter } from "./page/src/core/whole_page";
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
  something,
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
const alone = answered(seeAccount, { ...samsAccount({ members: null, voices: [annsVoice] }), money: null });

function hostingForFree() {
  const session = { ...yours(true), costs_credits: false };
  const going = startAnswered(hostStarting().page, session).page;
  const joining = progressed(going, { ...hostsWayIn, session }).page;
  return recording(pageAfter(told(joining, [letIn]).page, { kind: "join_tapped", mic: true }).page).page;
}

describe("Hosting by the Host link", () => {
  test("opening it signs in for good, and takes the secret out of the address", () => {
    const linked = opened(`${FRONT_DESK}#host=${SAMS_SIGN_IN}`);

    expect(linked.effects).toContainEqual(asking(seeAccount));
    expect(linked.effects).toContainEqual(keeping({ signIn: SAMS_SIGN_IN }));
    expect(linked.effects).toContainEqual({ kind: "leave_link" });
  });

  test("signed out, Start says to open it, and offers no other way in", () => {
    const start = startShown(pageAfter(opened(FRONT_DESK).page, answered(seeNobodys, byHostLink)).page);

    expect(start).toMatchObject({ problem: expect.stringContaining("Host link"), button: { kind: "host_link" } });
  });

  test("with no money and no Members, neither is spoken of, and a voice can only be deleted", () => {
    const signedIn = pageAfter(opened(FRONT_DESK, [], { signIn: SAMS_SIGN_IN }).page, alone).page;
    const tapped = pageAfter(signedIn, { kind: "voice_tapped", voice: annsVoice }).page;

    expect(accountShown(signedIn)).toMatchObject({ money: null, deletion: null });
    expect(latestReceiptShown(signedIn, inSeoul)).toBeNull();
    expect(groupsShown(signedIn).members).toBeNull();
    expect(accountShown(tapped)?.voices[0]?.voices[0]?.chosen).toEqual({
      line: something,
      note: null,
      claim: null,
      ready: true,
    });
  });

  test("the Menu offers its Host no Credits, and a Guest no Membership", () => {
    const guest = pageAfter(guestRecording(), answered(seeNobodys, byHostLink)).page;

    expect(menuShown(hostingForFree())?.rows.map(({ name }) => name)).toEqual(["language", "mic", "invite", "end"]);
    expect(menuShown(guest)?.rows.map(({ name }) => name)).toEqual(["language", "mic", "invite"]);
    expect(memberOn(guest)).toBeNull();
  });

  test("a session that costs nothing ends without a receipt, asked for or awaited", () => {
    const ended = pageAfter(hostingForFree(), { kind: "end_confirmed" });
    const another = pageAfter(ended.page, { kind: "start_another_tapped" });

    expect(endOn(ended.page)).toEqual({ line: "The session has ended.", receipt: null });
    expect(ended.effects).toContainEqual(asking(endIt));
    expect(ended.effects).toContainEqual(forgetting(endIt.host_key));
    expect(ended.effects).not.toContainEqual(asking(seeReceipt));
    expect(startShown(another.page).button.kind).toBe("start");
  });
});
