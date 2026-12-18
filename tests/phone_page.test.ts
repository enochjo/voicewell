// The Phone page, from its pure piece: what the page shows and does as a person taps and messages arrive.
import { describe, expect, test } from "vitest";
import {
  bubbleLook,
  feedShown,
  inviteShown,
  membershipShown,
  menuItems,
  menuTitle,
  namingCard,
  next,
  nextSignIn,
  notTranslatedMark,
  opened,
  type Screen,
  type SignIn,
  type Step,
  signInOpened,
  signInShown,
  speakerColour,
  speakingCue,
  startLabel,
  wordsShown,
} from "../phone_page/src/pure_piece";

// The page opened at the Front desk's address, with nothing more.
const frontDesk = "https://voicewell.test/";

// The Front desk's answer listing the owner's Groups: the trial Group and a Book club.
const ownersGroups = { kind: "groups", ids: ["trial", "group-2"], names: ["Trial", "Book club"] };

// The Host's page, after tapping Start, shown its Groups to choose from.
function hostChoosingAGroup() {
  const tapped = next(opened(frontDesk, ["en-GB"]).screen, { kind: "start_tapped", signInMark: "sign-in-mark-1" });
  return next(tapped.screen, { kind: "groups_answered", text: JSON.stringify(ownersGroups) });
}

// The Host's page, after choosing the trial Group to start a session for, waiting for the Front desk's answer.
function hostStarting() {
  return next(hostChoosingAGroup().screen, { kind: "group_chosen", group: "trial" });
}

// The Host's page, told by the Front desk its start has begun, keeping the Host mark "host-mark-1".
function hostStartingUp() {
  return next(hostStarting().screen, {
    kind: "front_desk_answered",
    text: '{"kind": "starting", "mark": "host-mark-1"}',
  });
}

// `screen` told by the Front desk how its start is going, `answer`, as sent, when the page's own clock read `at`.
function progressed(screen: Screen, answer: object, at = 0) {
  return next(screen, { kind: "progress_answered", text: JSON.stringify(answer), at });
}

// The Front desk's answer that sends the Host's Phone in.
const hostsWayIn = { kind: "way_in", session_address: "https://session.voicewell.test", host_pass: "host-pass-1" };

// The Host's page, sent into the session by the Front desk, before it is told the session is ready.
function hostJoining() {
  return progressed(hostStartingUp().screen, hostsWayIn);
}

// The Host's page in the session, told it is ready.
function hostInSession() {
  return next(hostJoining().screen, {
    kind: "message_arrived",
    text: '{"kind": "hosts_phone", "invite": "invite-1", "audio_path": "/phone/audio?key=audio-key-1"}',
  });
}

// An Invite link, the session's invite in its hidden part, after #, which the browser never sends on.
const inviteLink = "https://voicewell.test/#session_address=https%3A%2F%2Fsession.voicewell.test&invite=invite-1";

// A Guest's page, opened from an Invite link, before it is told the session is ready.
function guestJoining() {
  return opened(inviteLink);
}

// A Guest's page, told the session is ready, choosing what it speaks.
function guestChoosing(deviceLanguages: readonly string[] = ["ko-KR"]) {
  const invited = opened(inviteLink, deviceLanguages);
  return next(invited.screen, {
    kind: "message_arrived",
    text: '{"kind": "guests_phone", "audio_path": "/phone/audio?key=audio-key-2"}',
  });
}

// A Guest's page, joined speaking Korean, before anyone taps to record.
function readyToRecord() {
  return next(guestChoosing().screen, { kind: "join_tapped" });
}

// A Bubble message, as sent, with `words` as heard, marked `notTranslated` or not.
function bubbleSent(id: number, words: string, notTranslated = false) {
  return JSON.stringify({
    kind: "bubble",
    id,
    voice: 1,
    translated: [words],
    spoken: [],
    heard: [],
    speaking: false,
    not_translated: notTranslated,
  });
}

// Each Bubble `screen` shows, in the order shown: its Voice, its words in the Target language, and the
// Partial words, not yet translated, shown after them in grey.
function bubblesOn(screen: Screen) {
  if (screen.kind !== "in_session") {
    return [];
  }
  return screen.bubbles.map((bubble) => [bubble.voice, text(bubble.translated), text(bubble.spoken)]);
}

// The session's message sending Bubble `id` of `voice`, its `translated` words then its Partial words, `spoken`.
function bubbleOf(id: number, voice: number, translated: readonly string[], spoken: readonly string[] = []) {
  return { kind: "bubble", id, voice, translated, spoken, heard: [], speaking: false, not_translated: false };
}

// `screen` told each of `messages` in turn, as the session sends them; the last step, with every effect along the way.
function told(screen: Screen, messages: readonly object[]): Step {
  let step: Step = { screen, effects: [] };
  const effects: Step["effects"][number][] = [];
  for (const message of messages) {
    step = next(step.screen, { kind: "message_arrived", text: JSON.stringify(message) });
    effects.push(...step.effects);
  }
  return { screen: step.screen, effects };
}

// `words` as one line of text, each followed by one space but the last.
function text(words: readonly string[]): string {
  return words.join(" ");
}

// Fails the test unless `screen` is in a session.
function assertInSession(screen: Screen): asserts screen is Extract<Screen, { readonly kind: "in_session" }> {
  expect(screen.kind).toBe("in_session");
}

// What `step` does, each audio frame it sends written out as its bytes, so the frame is compared byte for byte.
function doneWithBytes(step: Step) {
  return step.effects.map((effect) =>
    effect.kind === "send_audio" ? { ...effect, frame: [...new Uint8Array(effect.frame)] } : effect,
  );
}

describe("Joining a session", () => {
  test("the page shows the session is ready when it is told so", () => {
    const started = hostStarting();
    const sentIn = hostJoining();

    const told = next(sentIn.screen, {
      kind: "message_arrived",
      text: '{"kind": "hosts_phone", "invite": "invite-1", "audio_path": "/phone/audio?key=audio-key-1"}',
    });

    expect(started.effects).toEqual([
      { kind: "start_session", headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "trial" } },
    ]);
    expect(sentIn.effects).toEqual([
      { kind: "connect", connection: "text", address: "wss://session.voicewell.test/phone?host_pass=host-pass-1" },
    ]);
    expect(sentIn.screen.kind).not.toBe("in_session");
    // The Host chose "I speak" before starting, so the session is told at once.
    expect(told).toEqual({
      screen: {
        kind: "in_session",
        audioAddress: "wss://session.voicewell.test/phone/audio?key=audio-key-1",
        hosting: { sessionAddress: "https://session.voicewell.test", invite: "invite-1" },
        bubbles: [],
        names: new Map(),
        correcting: null,
        justCorrected: new Map(),
        corrections: 0,
        recorder: { kind: "ready" },
        speaks: "eng_Latn",
        joined: true,
        sourceLanguages: [],
        here: 0,
        notes: [],
        naming: null,
        mark: "host-mark-1",
        menu: "closed",
        linkCopied: false,
        membership: null,
      },
      effects: [
        {
          kind: "tell_session",
          connection: "text",
          message: { kind: "reading_language_chosen", language: "eng_Latn" },
        },
      ],
    });
  });

  test("a page opened from an Invite link joins the session with the invite in its hidden part", () => {
    const invited = guestJoining();

    const told = readyToRecord();

    expect(invited.effects).toEqual([
      { kind: "connect", connection: "text", address: "wss://session.voicewell.test/phone?invite=invite-1" },
    ]);
    expect(invited.screen.kind).not.toBe("start");
    expect(told.screen).toEqual({
      kind: "in_session",
      audioAddress: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      hosting: null,
      bubbles: [],
      names: new Map(),
      correcting: null,
      justCorrected: new Map(),
      corrections: 0,
      recorder: { kind: "ready" },
      speaks: "kor_Hang",
      joined: true,
      sourceLanguages: [],
      here: 0,
      notes: [],
      naming: null,
      mark: null,
      menu: "closed",
      linkCopied: false,
      membership: {
        kind: "offered",
        of: { sessionAddress: "https://session.voicewell.test", invite: "invite-1" },
      },
    });
  });

  test("the Host's page reopened, or its connection dropped, asks with its Host mark and goes back in as Host", () => {
    const reopened = opened(frontDesk, ["en-GB"], "host-mark-1");
    const dropped = next(hostInSession().screen, {
      kind: "connection_closed",
      connection: "text",
      closed: "DROPPED",
    });

    const backIn = [progressed(reopened.screen, hostsWayIn), progressed(dropped.screen, hostsWayIn)];
    const ended = progressed(reopened.screen, { kind: "session_gone" });

    expect(reopened.effects).toEqual([{ kind: "ask_progress", after: 0, headers: { "Start-Mark": "host-mark-1" } }]);
    expect(dropped.effects).toEqual([
      { kind: "let_go", connection: "text" },
      { kind: "ask_progress", after: 2, headers: { "Start-Mark": "host-mark-1" } },
    ]);
    for (const { effects } of backIn) {
      expect(effects).toEqual([
        { kind: "connect", connection: "text", address: "wss://session.voicewell.test/phone?host_pass=host-pass-1" },
      ]);
    }
    expect(ended).toEqual({ screen: { kind: "start", speaks: "eng_Latn" }, effects: [] });
  });
});

describe("Inviting people", () => {
  test("the Host's first Bubble is the Invite link, which joins a Guest's page, and a Guest sees no invite", () => {
    const hosts = next(hostJoining().screen, {
      kind: "message_arrived",
      text: '{"kind": "hosts_phone", "invite": "invite-1", "audio_path": "/phone/audio?key=audio-key-1"}',
    }).screen;
    const guests = readyToRecord().screen;
    assertInSession(hosts);
    assertInSession(guests);

    const shown = inviteShown(hosts, "https://voicewell.test/");

    expect(shown).toBe(inviteLink);
    expect(opened(shown ?? "").effects).toEqual([
      { kind: "connect", connection: "text", address: "wss://session.voicewell.test/phone?invite=invite-1" },
    ]);
    expect(inviteShown(guests, "https://voicewell.test/")).toBeNull();
  });
});

describe("The menu", () => {
  // What the menu on `screen` shows: which panel is open, and each item it offers, by its label and value.
  function menuOn(screen: Screen) {
    assertInSession(screen);
    return {
      open: screen.menu,
      title: menuTitle(screen),
      items: menuItems(screen).map(({ label, value, look }) => [label, value, look]),
    };
  }

  test("Mic in the menu records on this phone, and turned off lets go of the mic", () => {
    const opened = next(readyToRecord().screen, { kind: "menu_tapped" });
    const tapped = next(opened.screen, { kind: "menu_item_tapped", item: "mic" });
    const started = next(tapped.screen, { kind: "recorder_started", rate: 48000, at: 3 });

    const off = next(started.screen, { kind: "menu_item_tapped", item: "mic" });

    expect(tapped.effects).toEqual([
      {
        kind: "record",
        connection: "audio",
        mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
        address: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      },
    ]);
    expect(menuOn(started.screen).items).toContainEqual(["Mic", "On", "switches"]);
    expect(off.effects).toEqual([{ kind: "let_go", connection: "audio" }]);
    expect(menuOn(off.screen).items).toContainEqual(["Mic", "Off", "switches"]);
  });
});

describe("Becoming a member", () => {
  // A Guest's page, joined, with the menu open at Become a member's own panel.
  function guestOnBecomeAMember() {
    const opened = next(readyToRecord().screen, { kind: "menu_tapped" });
    return next(opened.screen, { kind: "menu_item_tapped", item: "become_member" });
  }

  // The ask a Guest's page signed in with sign-in-mark-2 makes to become a Member, from the Invite link's session.
  const askedToJoin = {
    kind: "ask_membership",
    headers: {
      "Sign-In-Mark": "sign-in-mark-2",
      "Session-Address": "https://session.voicewell.test",
      Invite: "invite-1",
    },
  };

  test("a Guest signed in becomes a Member of the session's Group from the menu, and is told it is at their Start", () => {
    const panel = guestOnBecomeAMember();
    const tapped = next(panel.screen, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });
    const became = next(tapped.screen, {
      kind: "membership_answered",
      text: '{"kind": "became_a_member", "group": "group-2", "name": "Book club"}',
    });

    assertInSession(panel.screen);
    expect(menuItems(panel.screen).map(({ label }) => label)).toEqual(["I speak", "Mic", "Become a member"]);
    expect(menuTitle(panel.screen)).toBe("Become a member");
    expect(membershipShown(panel.screen)).toEqual({
      kind: "offered",
      text: "Join this Group with Google to host its sessions too. Your voice is recognised either way.",
    });
    expect(tapped.effects).toEqual([askedToJoin]);
    assertInSession(tapped.screen);
    expect(membershipShown(tapped.screen)).toEqual({ kind: "asking", text: "Joining…" });
    assertInSession(became.screen);
    expect(membershipShown(became.screen)).toEqual({
      kind: "member",
      text: "You're a member of Book club. It's at your Start now.",
    });
    expect(menuItems(became.screen).find(({ item }) => item === "become_member")?.value).toBe("Member");
  });

  test("a Guest sent in by the Front desk asks with the invite it was sent in with", () => {
    const joining = progressed(opened(frontDesk, ["en-GB"], "guest-mark-1").screen, {
      kind: "guest_way_in",
      session_address: "https://session.voicewell.test",
      invite: "invite-1",
    });
    const inSession = next(joining.screen, {
      kind: "message_arrived",
      text: '{"kind": "guests_phone", "audio_path": "/phone/audio?key=audio-key-2"}',
    });

    const tapped = next(inSession.screen, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });

    expect(tapped.effects).toEqual([askedToJoin]);
  });

  test("a refusal or no answer is shown in words, and the Guest may try again", () => {
    const tapped = next(guestOnBecomeAMember().screen, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });
    const refused = next(tapped.screen, {
      kind: "membership_answered",
      text: '{"kind": "membership_refused", "why": "Only someone in a live session can join its Group."}',
    });
    const again = next(refused.screen, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });
    const unreached = next(again.screen, { kind: "membership_unreached" });

    assertInSession(refused.screen);
    expect(membershipShown(refused.screen)).toEqual({
      kind: "refused",
      text: "Only someone in a live session can join its Group.",
    });
    expect(again.effects).toEqual([askedToJoin]);
    assertInSession(unreached.screen);
    expect(membershipShown(unreached.screen)).toEqual({
      kind: "refused",
      text: "Voicewell couldn't be reached. Please try again.",
    });
  });

  test("the Host's page offers no Become a member, as the Host hosts already", () => {
    const hosts = hostInSession().screen;

    assertInSession(hosts);
    expect(menuItems(hosts).map(({ item }) => item)).not.toContain("become_member");
    expect(membershipShown(hosts)).toBeNull();
  });
});

describe("Ending a session", () => {
  test("the Host's page is warned when its Credits cover 5 minutes more", () => {
    const warned = next(hostInSession().screen, { kind: "message_arrived", text: '{"kind": "credits_running_low"}' });

    expect(warned.screen).toMatchObject({
      notes: [
        {
          after: -1,
          text: "5 minutes of Credits left. Buy Credits in the menu to carry on, or the session ends when they run out",
        },
      ],
    });
  });

  test("the Host's menu offers Buy Credits, which opens its own panel in the session", () => {
    const hosts = next(hostInSession().screen, { kind: "menu_tapped" }).screen;
    const buying = next(hosts, { kind: "menu_item_tapped", item: "buy_credits" });
    const guests = readyToRecord().screen;

    assertInSession(hosts);
    assertInSession(guests);
    expect(menuItems(hosts)).toContainEqual({ item: "buy_credits", label: "Buy Credits", value: null, look: "opens" });
    expect(buying.effects).toEqual([]);
    expect(buying.screen).toMatchObject({ kind: "in_session", menu: "buy_credits" });
    assertInSession(buying.screen);
    expect(menuTitle(buying.screen)).toBe("Buy Credits");
    expect(menuItems(guests).map(({ item }) => item)).not.toContain("buy_credits");
  });

  test("when the session ends, every page lets go of it and shows it has ended, offering the Host alone Start", () => {
    const recording = next(next(hostInSession().screen, { kind: "record_tapped" }).screen, {
      kind: "recorder_started",
      rate: 48000,
      at: 3,
    });
    const ended = '{"kind": "session_ended"}';

    const hosts = next(recording.screen, { kind: "message_arrived", text: ended });
    const guests = next(readyToRecord().screen, { kind: "message_arrived", text: ended });

    expect(hosts).toEqual({
      screen: { kind: "session_ended", speaks: "eng_Latn", hosted: true },
      effects: [
        { kind: "let_go", connection: "text" },
        { kind: "let_go", connection: "audio" },
      ],
    });
    expect(guests).toEqual({
      screen: { kind: "session_ended", speaks: "kor_Hang", hosted: false },
      effects: [{ kind: "let_go", connection: "text" }],
    });
    expect(next(hosts.screen, { kind: "start_tapped", signInMark: "sign-in-mark-1" }).effects).toEqual([
      { kind: "ask_groups", ask: "groups", headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
  });
});

describe("Choosing a Group at Start", () => {
  test("Start asks the Front desk for the Account's Groups and offers each to start a session for", () => {
    const tapped = next(opened(frontDesk, ["en-GB"]).screen, { kind: "start_tapped", signInMark: "sign-in-mark-1" });

    const shown = next(tapped.screen, { kind: "groups_answered", text: JSON.stringify(ownersGroups) });

    expect(tapped).toEqual({
      screen: { kind: "choosing_group", speaks: "eng_Latn", signInMark: "sign-in-mark-1", groups: null },
      effects: [{ kind: "ask_groups", ask: "groups", headers: { "Sign-In-Mark": "sign-in-mark-1" } }],
    });
    expect(shown).toEqual({
      screen: {
        kind: "choosing_group",
        speaks: "eng_Latn",
        signInMark: "sign-in-mark-1",
        groups: [
          { id: "trial", name: "Trial" },
          { id: "group-2", name: "Book club" },
        ],
      },
      effects: [],
    });
  });

  test("choosing a Group starts the session for it", () => {
    const chosen = next(hostChoosingAGroup().screen, { kind: "group_chosen", group: "group-2" });

    expect(chosen).toEqual({
      screen: { kind: "starting", speaks: "eng_Latn" },
      effects: [{ kind: "start_session", headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "group-2" } }],
    });
  });

  test("a name typed at Start makes a Group, sent in any script, and starts the session for it", () => {
    const blank = next(hostChoosingAGroup().screen, { kind: "group_named", name: "   " });
    const named = next(hostChoosingAGroup().screen, { kind: "group_named", name: " 독서 모임 " });

    const made = next(named.screen, {
      kind: "group_made_answered",
      text: '{"kind": "group_made", "group": "group-3", "name": "독서 모임"}',
    });

    expect(blank).toEqual({ screen: hostChoosingAGroup().screen, effects: [] });
    expect(named).toEqual({
      screen: { kind: "making_group", speaks: "eng_Latn", signInMark: "sign-in-mark-1" },
      effects: [
        {
          kind: "ask_groups",
          ask: "make_group",
          headers: { "Sign-In-Mark": "sign-in-mark-1", "Group-Name": "%EB%8F%85%EC%84%9C%20%EB%AA%A8%EC%9E%84" },
        },
      ],
    });
    expect(made).toEqual({
      screen: { kind: "starting", speaks: "eng_Latn" },
      effects: [{ kind: "start_session", headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "group-3" } }],
    });
  });

  test("an answer about Groups the page can't read or get says Voicewell couldn't be reached", () => {
    const tapped = next(opened(frontDesk, ["en-GB"]).screen, { kind: "start_tapped", signInMark: "sign-in-mark-1" });
    const making = next(hostChoosingAGroup().screen, { kind: "group_named", name: "Book club" });

    const steps = [
      next(tapped.screen, { kind: "groups_answered", text: "<html>Bad Gateway</html>" }),
      next(tapped.screen, { kind: "groups_unreached" }),
      next(making.screen, { kind: "group_made_answered", text: "" }),
      next(making.screen, { kind: "groups_unreached" }),
    ];

    for (const step of steps) {
      expect(step).toEqual({
        screen: { kind: "start_failed", why: "Voicewell couldn't be reached. Please try again.", speaks: "eng_Latn" },
        effects: [],
      });
    }
  });

  test("closing the choice of Group goes back to Start", () => {
    const closed = next(hostChoosingAGroup().screen, { kind: "group_choice_closed" });

    expect(closed).toEqual({ screen: { kind: "start", speaks: "eng_Latn" }, effects: [] });
  });

  test("a start while another Group's session is live says all rooms are busy", () => {
    const busy = next(hostStarting().screen, {
      kind: "front_desk_answered",
      text: '{"kind": "all_rooms_busy"}',
    });

    expect(busy).toEqual({
      screen: { kind: "start_failed", why: "All rooms are busy, try again soon.", speaks: "eng_Latn" },
      effects: [],
    });
  });
});

describe("Starting a session", () => {
  test("a start that couldn't start shows why in one line and offers Try again, which starts again", () => {
    const failed = progressed(hostStartingUp().screen, {
      kind: "start_failed",
      why: "The GPU didn't get ready in 10 minutes.",
    });

    expect(failed).toEqual({
      screen: { kind: "start_failed", why: "The GPU didn't get ready in 10 minutes.", speaks: "eng_Latn" },
      effects: [],
    });
    expect(startLabel(failed.screen)).toBe("Try again");
    expect(startLabel(opened(frontDesk, ["en-GB"]).screen)).toBe("Start session");
    expect(next(failed.screen, { kind: "start_tapped", signInMark: "sign-in-mark-1" }).effects).toEqual([
      { kind: "ask_groups", ask: "groups", headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
  });

  test("while starting up, an answer the page can't read or can't get is asked again in 2 seconds", () => {
    const startingUp = hostStartingUp().screen;

    const unreadable = next(startingUp, { kind: "progress_answered", text: "<html>Bad Gateway</html>", at: 3 });
    const unreached = next(startingUp, { kind: "progress_unreached" });

    for (const step of [unreadable, unreached]) {
      expect(step).toEqual({
        screen: startingUp,
        effects: [{ kind: "ask_progress", after: 2, headers: { "Start-Mark": "host-mark-1" } }],
      });
    }
  });
});

describe("Signing in", () => {
  const signedOut = '{"kind": "signed_out", "google_client_id": "client-1"}';
  const signedIn =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$5.25", "history": ' +
    '["1 Jan 2026: a Gift of $0.25, a little more", "1 Jan 2026: a Gift of $5.00, for testing"], "receipts": ' +
    '["1 Jan 2026, NVIDIA RTX A4000 at $0.25 an hour\\nTotal: $0.04"], "buy_offers": []}';
  const shownSignedIn = {
    kind: "signed_in",
    name: "Sam",
    credits: "$5.25",
    history: ["1 Jan 2026: a Gift of $0.25, a little more", "1 Jan 2026: a Gift of $5.00, for testing"],
    receipts: ["1 Jan 2026, NVIDIA RTX A4000 at $0.25 an hour\nTotal: $0.04"],
    buys: [],
    buyNote: null,
    refundNote: null,
    deleteNote: null,
  };
  // The sign-in of a page that opened keeping no sign-in mark, told it is signed out.
  function offeredGoogle(): SignIn {
    return nextSignIn(signInOpened(null).signIn, { kind: "sign_in_answered", text: signedOut }).signIn;
  }

  test("a page opening signed out asks the Front desk and offers Google's sign-in button", () => {
    const opening = signInOpened(null);
    const told = nextSignIn(opening.signIn, { kind: "sign_in_answered", text: signedOut });

    expect(opening.effects).toEqual([{ kind: "ask_front_desk", ask: "account", after: 0, headers: {} }]);
    expect(signInShown(opening.signIn)).toBeNull();
    expect(told.effects).toEqual([{ kind: "keep_sign_in", mark: null }]);
    expect(signInShown(told.signIn)).toEqual({ kind: "google_button", googleClientId: "client-1" });
  });

  test("signing in with Google keeps the sign-in mark, so the page stays signed in after a reload, showing its Credits and their history", () => {
    const google = nextSignIn(offeredGoogle(), { kind: "google_signed_in", idToken: "id-token-1" });
    const told = nextSignIn(google.signIn, { kind: "sign_in_answered", text: signedIn });
    const reloaded = signInOpened("sign-in-mark-1");
    const toldAfterReload = nextSignIn(reloaded.signIn, { kind: "sign_in_answered", text: signedIn });

    expect(google.effects).toEqual([
      { kind: "ask_front_desk", ask: "sign_in", after: 0, headers: { "Google-Id-Token": "id-token-1" } },
    ]);
    expect(told.effects).toEqual([{ kind: "keep_sign_in", mark: "sign-in-mark-1" }]);
    expect(signInShown(told.signIn)).toEqual(shownSignedIn);
    expect(reloaded.effects).toEqual([
      { kind: "ask_front_desk", ask: "account", after: 0, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
    expect(signInShown(toldAfterReload.signIn)).toEqual(shownSignedIn);
  });

  test("signing out forgets the sign-in mark and offers Google's sign-in button again", () => {
    const signedInPage = nextSignIn(signInOpened("sign-in-mark-1").signIn, {
      kind: "sign_in_answered",
      text: signedIn,
    });

    const out = nextSignIn(signedInPage.signIn, { kind: "sign_out_tapped" });
    const told = nextSignIn(out.signIn, { kind: "sign_in_answered", text: signedOut });

    expect(out.effects).toEqual([
      { kind: "keep_sign_in", mark: null },
      { kind: "ask_front_desk", ask: "sign_out", after: 0, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
    expect(signInShown(told.signIn)).toEqual({ kind: "google_button", googleClientId: "client-1" });
  });

  test("when the Front desk can't be reached, the page asks whether it is signed in again in 2 seconds", () => {
    const unreached = nextSignIn(signInOpened("sign-in-mark-1").signIn, { kind: "sign_in_unreached" });
    const unreadable = nextSignIn(unreached.signIn, { kind: "sign_in_answered", text: "<html>Bad Gateway</html>" });

    for (const step of [unreached, unreadable]) {
      expect(step.effects).toEqual([
        { kind: "ask_front_desk", ask: "account", after: 2, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
      ]);
    }
  });

  test("once a session ends, the page asks for its Account now and again after its GPU's last minute is charged, to show its Receipt", () => {
    const signedInPage = nextSignIn(signInOpened("sign-in-mark-1").signIn, {
      kind: "sign_in_answered",
      text: signedIn,
    });

    const ended = nextSignIn(signedInPage.signIn, { kind: "session_ended" });
    const unreached = nextSignIn(ended.signIn, { kind: "sign_in_unreached" });
    const whileSignedOut = nextSignIn(offeredGoogle(), { kind: "session_ended" });

    expect(ended).toEqual({
      signIn: signedInPage.signIn,
      effects: [
        { kind: "ask_front_desk", ask: "account", after: 0, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
        { kind: "ask_front_desk", ask: "account", after: 75, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
      ],
    });
    // A Receipt not reached stays as last shown.
    expect(unreached).toEqual({ signIn: signedInPage.signIn, effects: [] });
    expect(whileSignedOut.effects).toEqual([]);
  });

  test("a start while signed out asks to sign in first, and one the Front desk refuses says why", () => {
    const signedOutStart = next(opened(frontDesk, ["en-GB"]).screen, { kind: "start_tapped", signInMark: null });
    const refused = next(hostStarting().screen, {
      kind: "front_desk_answered",
      text: '{"kind": "start_failed", "why": "Starting a session needs $0.14 of Credits. You have $0.00."}',
    });

    expect(signedOutStart).toEqual({
      screen: { kind: "start_failed", why: "Sign in with Google to start a session.", speaks: "eng_Latn" },
      effects: [],
    });
    expect(refused.screen).toEqual({
      kind: "start_failed",
      why: "Starting a session needs $0.14 of Credits. You have $0.00.",
      speaks: "eng_Latn",
    });
  });
});

describe("Recording", () => {
  test("the session is told the Phone's own rate and clock before any audio, and each stretch heard is numbered on from the tap", () => {
    const tapped = next(readyToRecord().screen, { kind: "record_tapped" });

    const started = next(tapped.screen, { kind: "recorder_started", rate: 44100, at: 12.5 });
    const first = next(started.screen, { kind: "mic_heard", samples: Float32Array.of(0.5, 0, -0.25) });
    const second = next(first.screen, { kind: "mic_heard", samples: Float32Array.of(0, 0.25) });

    expect(started.effects).toEqual([
      { kind: "tell_session", connection: "audio", message: { kind: "tapped_to_record", rate: 44100, at: 12.5 } },
      { kind: "keep_recording", connection: "audio" },
    ]);
    // Each frame: its first sample's number in 4 bytes, then each sample in 2, little-endian; 0.5 of full scale is
    // 16384 (0x4000), -0.25 is -8192 (0xE000), and 0.25 is 8192 (0x2000).
    expect(doneWithBytes(first)).toEqual([
      { kind: "send_audio", connection: "audio", frame: [0, 0, 0, 0, 0x00, 0x40, 0x00, 0x00, 0x00, 0xe0] },
    ]);
    expect(doneWithBytes(second)).toEqual([
      { kind: "send_audio", connection: "audio", frame: [3, 0, 0, 0, 0x00, 0x00, 0x00, 0x20] },
    ]);
  });
});

describe("Showing Bubbles", () => {
  test("a Bubble shows its words, a later one with its id replaces it in place, and it goes when it ends", () => {
    const ann = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 0, "translated": ["좋은"], "spoken": [], "heard": ["good"], "speaking": false, "not_translated": false}',
    });
    const bob = next(ann.screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 1, "voice": 2, "translated": ["네"], "spoken": [], "heard": ["yes"], "speaking": false, "not_translated": false}',
    });
    const grown = next(bob.screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": ["좋은", "아침입니다"], "spoken": [], "heard": ["good", "morning"], "speaking": false, "not_translated": false}',
    });
    const ended = next(grown.screen, { kind: "message_arrived", text: '{"kind": "bubble_ended", "id": 0}' });

    expect(bubblesOn(ann.screen)).toEqual([[0, "좋은", ""]]);
    expect(bubblesOn(grown.screen)).toEqual([
      [1, "좋은 아침입니다", ""],
      [2, "네", ""],
    ]);
    expect(bubblesOn(ended.screen)).toEqual([[2, "네", ""]]);
    expect([ann, bob, grown, ended].map((step) => step.effects)).toEqual([[], [], [], []]);
  });

  test("after a correction only the words it changed show as just corrected, and plain again once their time is over", () => {
    const shown = told(readyToRecord().screen, [bubbleOf(0, 1, ["좋은", "아침"], ["입니다"])]);
    // Voice 2's line is moved to Voice 1, so the session sends Bubble 0 again, made one with it, then the correction.
    const corrected = told(shown.screen, [
      { kind: "voice_changed", was: 2, voice: 1, lines: [3] },
      bubbleOf(0, 1, ["좋은", "저녁", "아침"], ["입니다", "네"]),
      { kind: "corrected", lines: [3], bubbles: [0] },
    ]);
    assertInSession(corrected.screen);
    const over = next(corrected.screen, { kind: "just_corrected_over", correction: corrected.screen.corrections });

    assertInSession(shown.screen);
    assertInSession(over.screen);
    expect(bubbleLook(shown.screen, shown.screen.bubbles[0]!)).toEqual({ kind: "plain" });
    // "저녁" among its translated words and "네" among its Partial words are new.
    expect(bubbleLook(corrected.screen, corrected.screen.bubbles[0]!)).toEqual({
      kind: "words_corrected",
      translated: [1],
      spoken: [1],
    });
    expect(corrected.effects).toEqual([{ kind: "just_corrected_for", seconds: 2, correction: 1 }]);
    expect(bubbleLook(over.screen, over.screen.bubbles[0]!)).toEqual({ kind: "plain" });
  });

  test("a word a correction changed stops showing as just corrected once other words take its place", () => {
    const shown = told(readyToRecord().screen, [bubbleOf(0, 1, ["좋은", "아침"], ["입니다"])]);
    const corrected = told(shown.screen, [
      { kind: "voice_changed", was: 2, voice: 1, lines: [3] },
      bubbleOf(0, 1, ["좋은", "저녁", "아침"], ["입니다", "네"]),
      { kind: "corrected", lines: [3], bubbles: [0] },
    ]);
    // Its Partial words' translation arrives while the correction still shows.
    const translated = told(corrected.screen, [bubbleOf(0, 1, ["좋은", "저녁", "아침", "이에요", "예"])]);

    assertInSession(translated.screen);
    expect(bubbleLook(translated.screen, translated.screen.bubbles[0]!)).toEqual({
      kind: "words_corrected",
      translated: [1],
      spoken: [],
    });
  });

  test("a voice change that ended in no correction leaves nothing to mark at the next correction", () => {
    const shown = told(readyToRecord().screen, [bubbleOf(0, 1, ["좋은"])]);
    // Voice 2 is merged into Voice 1 with no line or Bubble of its own, so no correction is sent.
    const merged = told(shown.screen, [{ kind: "voice_changed", was: 2, voice: 1, lines: [] }]);
    const grown = told(merged.screen, [bubbleOf(0, 1, ["좋은", "아침"])]);
    const corrected = told(grown.screen, [
      { kind: "voice_changed", was: 3, voice: 1, lines: [4] },
      bubbleOf(0, 1, ["좋은", "아침", "네"]),
      { kind: "corrected", lines: [4], bubbles: [0] },
    ]);

    assertInSession(corrected.screen);
    expect(bubbleLook(corrected.screen, corrected.screen.bubbles[0]!)).toEqual({
      kind: "words_corrected",
      translated: [2],
      spoken: [],
    });
  });

  test("a Bubble a correction moved to another Voice shows its Voice name as just corrected, not its words", () => {
    const shown = told(readyToRecord().screen, [bubbleOf(0, 1, ["좋은"]), bubbleOf(1, 2, ["네", "맞아요"])]);
    // Voice 2's lines are moved to Voice 3, so the session sends Bubble 1 again as Voice 3's, then the correction.
    const corrected = told(shown.screen, [
      { kind: "voice_changed", was: 2, voice: 3, lines: [1] },
      bubbleOf(1, 3, ["네", "맞아요"]),
      { kind: "corrected", lines: [1], bubbles: [] },
    ]);

    const screen = corrected.screen;
    assertInSession(screen);
    expect(screen.bubbles.map((bubble) => bubbleLook(screen, bubble))).toEqual([
      { kind: "plain" },
      { kind: "voice_corrected" },
    ]);
  });

  test("a Bubble shows the Speaking cue while more of its words may show, and none once they won't", () => {
    const speaking = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": [], "spoken": [], "heard": ["good"], "speaking": true, "not_translated": false}',
    });
    const done = next(speaking.screen, { kind: "message_arrived", text: bubbleSent(0, "좋은") });

    assertInSession(speaking.screen);
    assertInSession(done.screen);
    expect(speakingCue(speaking.screen.bubbles[0]!)).toBe("• • •");
    expect(speakingCue(done.screen.bubbles[0]!)).toBeNull();
  });
  test("a Bubble shows each word kind as its own kind: its Final words plain, then its Partial words marked", () => {
    const live = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 0, "translated": ["좋은"], "spoken": ["아침"], "heard": [], "speaking": false, "not_translated": false}',
    });
    const saved = next(live.screen, { kind: "message_arrived", text: bubbleSent(0, "좋은 아침") });

    assertInSession(live.screen);
    assertInSession(saved.screen);
    expect(wordsShown(live.screen.bubbles[0]!)).toEqual([
      { kind: "final", words: ["좋은"] },
      { kind: "partial", words: ["아침"] },
    ]);
    expect(wordsShown(saved.screen.bubbles[0]!)).toEqual([{ kind: "final", words: ["좋은 아침"] }]);
  });

  test("each Voice keeps one of eight Speaker colours, the same for each of its Bubbles, and a line with no voice has none", () => {
    let screen = readyToRecord().screen;
    for (const [id, voice] of [
      [0, 1],
      [1, 2],
      [2, 8],
      [3, 9],
      [4, 2],
      [5, 0],
    ]) {
      screen = next(screen, {
        kind: "message_arrived",
        text: JSON.stringify({ ...JSON.parse(bubbleSent(id as number, "네")), voice }),
      }).screen;
    }

    assertInSession(screen);
    expect(screen.bubbles.map((bubble) => speakerColour(bubble.voice))).toEqual([1, 2, 8, 1, 2, null]);
  });
});

describe("Saying I speak", () => {
  test("changing I speak from the menu tells the session, shows in the menu, and keeps the Bubbles shown as they were", () => {
    const shown = next(readyToRecord().screen, { kind: "message_arrived", text: bubbleSent(0, "좋은 아침") });
    const opened = next(shown.screen, { kind: "menu_tapped" });
    const choosing = next(opened.screen, { kind: "menu_item_tapped", item: "i_speak" });

    const changed = next(choosing.screen, { kind: "speaks_chosen", language: "eng_Latn" });

    expect(choosing.screen).toMatchObject({ menu: "i_speak" });
    assertInSession(changed.screen);
    expect(changed.screen.menu).toBe("items");
    expect(menuItems(changed.screen).find(({ item }) => item === "i_speak")?.value).toBe("English");
    expect(feedOf(changed.screen)).toEqual(["좋은 아침"]);
    expect(changed.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "reading_language_chosen", language: "eng_Latn" } },
    ]);
  });
});

describe("The session's languages", () => {
  test("a Bubble in a language no Phone speaks is marked not translated", () => {
    const sent = next(readyToRecord().screen, { kind: "message_arrived", text: bubbleSent(0, "bonjour", true) });
    const heard = next(sent.screen, { kind: "message_arrived", text: bubbleSent(1, "안녕하세요") });

    expect(heard.screen.kind === "in_session" ? heard.screen.bubbles.map(notTranslatedMark) : []).toEqual([
      "Another language · not translated",
      null,
    ]);
  });
});

describe("Naming a voice", () => {
  // A Guest's page showing a Bubble of Voice 2, numbered 4, and a Bubble with no voice yet, numbered 5.
  function showingVoice2() {
    const voice2 = next(readyToRecord().screen, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 4, "voice": 2, "translated": ["네"], "spoken": ["좋아요"], "heard": [], "speaking": false, "not_translated": false}',
    });
    return next(voice2.screen, {
      kind: "message_arrived",
      text: bubbleSent(5, "음").replace('"voice":1', '"voice":0'),
    });
  }

  // What the naming card on `screen` shows, as text, or null when it shows none.
  function cardOn(screen: Screen) {
    const card = screen.kind === "in_session" ? namingCard(screen) : null;
    return card === null ? null : { who: card.who, said: text(card.said) };
  }

  test("tapping a voice's Bubble shows what it said, and saving a name tells the session that voice's name", () => {
    const noVoice = next(showingVoice2().screen, { kind: "bubble_tapped", bubble: 5 });
    const tapped = next(showingVoice2().screen, { kind: "bubble_tapped", bubble: 4 });
    const blank = next(tapped.screen, { kind: "name_saved", name: "  " });
    const saved = next(blank.screen, { kind: "name_saved", name: " Mina " });

    expect(cardOn(noVoice.screen)).toBeNull();
    expect(cardOn(tapped.screen)).toEqual({ who: "Voice 2", said: "네 좋아요" });
    expect(cardOn(blank.screen)).toEqual({ who: "Voice 2", said: "네 좋아요" });
    expect(blank.effects).toEqual([]);
    expect(cardOn(saved.screen)).toBeNull();
    expect(saved.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "name_voice", voice: 2, name: "Mina" } },
    ]);
  });
});

// The feed `screen` shows, in order: each Bubble's words and each note.
function feedOf(screen: Screen): string[] {
  if (screen.kind !== "in_session") {
    return [];
  }
  return feedShown(screen).map((item) => (item.kind === "note" ? item.text : text(item.bubble.translated)));
}

describe("Buying Credits", () => {
  const offeredBuy =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Enoch", "credits": "$0.00", "history": [], "receipts": [], ' +
    '"buy_offers": ["You pay $5.00, Stripe takes $0.45, Voicewell takes $0.45, ' +
    'you get $4.10.", "You pay $10.00, Stripe takes $0.59, Voicewell takes $0.94, you get $8.47."]}';
  // The sign-in of a page signed in to an Account offered Buy.
  function buying(): SignIn {
    return nextSignIn(signInOpened("sign-in-mark-1").signIn, { kind: "sign_in_answered", text: offeredBuy }).signIn;
  }

  test("an Account offered Buy sees each amount with exactly what it gets, and tapping one opens Stripe's Checkout page for it", () => {
    const tapped = nextSignIn(buying(), { kind: "buy_tapped", offer: 1 });
    const opened = nextSignIn(tapped.signIn, {
      kind: "buy_answered",
      text: '{"kind": "checkout_opened", "address": "https://checkout.stripe.test/1"}',
    });

    expect(signInShown(buying())).toMatchObject({
      buys: [
        "You pay $5.00, Stripe takes $0.45, Voicewell takes $0.45, you get $4.10.",
        "You pay $10.00, Stripe takes $0.59, Voicewell takes $0.94, you get $8.47.",
      ],
      buyNote: null,
    });
    expect(tapped.effects).toEqual([
      { kind: "ask_buy", headers: { "Sign-In-Mark": "sign-in-mark-1", "Buy-Offer": "1" } },
    ]);
    expect(opened.effects).toEqual([{ kind: "open_checkout", address: "https://checkout.stripe.test/1" }]);
  });

  test("when Buy gets no answer it says so, and Buy can be tapped again", () => {
    const unreached = nextSignIn(nextSignIn(buying(), { kind: "buy_tapped", offer: 0 }).signIn, {
      kind: "buy_unreached",
    });
    const unreadable = nextSignIn(nextSignIn(buying(), { kind: "buy_tapped", offer: 0 }).signIn, {
      kind: "buy_answered",
      text: "<html>Bad Gateway</html>",
    });

    for (const step of [unreached, unreadable]) {
      expect(step.effects).toEqual([{ kind: "close_checkout" }]);
      expect(signInShown(step.signIn)).toMatchObject({ buyNote: "Buying couldn't start. Try again." });
      expect(nextSignIn(step.signIn, { kind: "buy_tapped", offer: 0 }).effects).toHaveLength(1);
    }
  });
});

describe("Refunds", () => {
  const signedIn =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$13.47", "history": [], ' +
    '"receipts": [], "buy_offers": []}';
  const refundedSignedIn =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$5.00", "history": ' +
    '["1 Jan 2026: $8.47 of bought Credits refunded to the card paid with"], "receipts": [], "buy_offers": []}';
  // The sign-in of a page signed in to an Account holding $13.47 of Credits.
  function holding(): SignIn {
    return nextSignIn(signInOpened("sign-in-mark-1").signIn, { kind: "sign_in_answered", text: signedIn }).signIn;
  }
  // The sign-in after tapping Refund and the Front desk answering `text`.
  function answered(text: string) {
    return nextSignIn(nextSignIn(holding(), { kind: "refund_tapped" }).signIn, { kind: "refund_answered", text });
  }

  test("tapping Refund asks for it, then says how much is coming back and shows the Credits left", () => {
    const tapped = nextSignIn(holding(), { kind: "refund_tapped" });
    const refunded = answered(
      '{"kind": "refunded", "text": "$8.47 is on its way back to the card you paid with. Gifts are never refunded."}',
    );
    const shown = nextSignIn(refunded.signIn, { kind: "sign_in_answered", text: refundedSignedIn });

    expect(tapped.effects).toEqual([{ kind: "ask_refund", headers: { "Sign-In-Mark": "sign-in-mark-1" } }]);
    expect(refunded.effects).toEqual([
      { kind: "ask_front_desk", ask: "account", after: 0, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
    expect(signInShown(shown.signIn)).toMatchObject({
      credits: "$5.00",
      history: ["1 Jan 2026: $8.47 of bought Credits refunded to the card paid with"],
      refundNote: "$8.47 is on its way back to the card you paid with. Gifts are never refunded.",
    });
  });

  test("a refund asked while hosting says it is made when the session ends", () => {
    const held = answered('{"kind": "refund_held"}');

    expect(signInShown(held.signIn)).toMatchObject({
      refundNote: "Your refund will be made when your session ends.",
    });
    expect(signInShown(nextSignIn(held.signIn, { kind: "session_ended" }).signIn)).toMatchObject({ refundNote: null });
  });

  test("when Refund gets no answer it says so, and Refund can be tapped again", () => {
    const unreached = nextSignIn(nextSignIn(holding(), { kind: "refund_tapped" }).signIn, { kind: "refund_unreached" });
    const unreadable = answered("<html>Bad Gateway</html>");

    for (const step of [unreached, unreadable]) {
      expect(step.effects).toEqual([]);
      expect(signInShown(step.signIn)).toMatchObject({ refundNote: "The refund couldn't be asked for. Try again." });
      expect(nextSignIn(step.signIn, { kind: "refund_tapped" }).effects).toHaveLength(1);
    }
  });
});

describe("Deleting an Account", () => {
  const signedIn =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$13.47", "history": [], ' +
    '"receipts": [], "buy_offers": []}';
  // The sign-in of a page signed in as Sam.
  function signedInAsSam(): SignIn {
    return nextSignIn(signInOpened("sign-in-mark-1").signIn, { kind: "sign_in_answered", text: signedIn }).signIn;
  }
  // The sign-in after tapping Delete my Account and the Front desk answering `text`.
  function answered(text: string) {
    return nextSignIn(nextSignIn(signedInAsSam(), { kind: "delete_account_tapped" }).signIn, {
      kind: "delete_account_answered",
      text,
    });
  }

  test("deleting the Account asks for it, then forgets the sign-in and offers Google's button again", () => {
    const tapped = nextSignIn(signedInAsSam(), { kind: "delete_account_tapped" });
    const deleted = answered('{"kind": "account_deleted"}');
    const signedOut = nextSignIn(deleted.signIn, {
      kind: "sign_in_answered",
      text: '{"kind": "signed_out", "google_client_id": "client-1"}',
    });

    expect(tapped.effects).toEqual([{ kind: "ask_delete_account", headers: { "Sign-In-Mark": "sign-in-mark-1" } }]);
    expect(deleted.effects).toEqual([
      { kind: "keep_sign_in", mark: null },
      { kind: "ask_front_desk", ask: "account", after: 0, headers: {} },
    ]);
    expect(signInShown(signedOut.signIn)).toEqual({ kind: "google_button", googleClientId: "client-1" });
  });

  test("deleting while hosting says the Account is deleted when the session ends, and it then signs out", () => {
    const held = answered('{"kind": "deletion_held"}');
    const ended = nextSignIn(held.signIn, { kind: "session_ended" });

    expect(held.effects).toEqual([]);
    expect(signInShown(held.signIn)).toMatchObject({
      deleteNote: "Your Account will be deleted when your session ends.",
    });
    expect(ended.effects).toContainEqual({
      kind: "ask_front_desk",
      ask: "account",
      after: 75,
      headers: { "Sign-In-Mark": "sign-in-mark-1" },
    });
  });

  test("when deleting gets no answer it says so, and it can be tapped again", () => {
    const unreached = nextSignIn(nextSignIn(signedInAsSam(), { kind: "delete_account_tapped" }).signIn, {
      kind: "delete_account_unreached",
    });
    const unreadable = answered("<html>Bad Gateway</html>");

    for (const step of [unreached, unreadable]) {
      expect(step.effects).toEqual([]);
      expect(signInShown(step.signIn)).toMatchObject({
        deleteNote: "Deleting your Account couldn't be asked for. Try again.",
      });
      expect(nextSignIn(step.signIn, { kind: "delete_account_tapped" }).effects).toHaveLength(1);
    }
  });
});
