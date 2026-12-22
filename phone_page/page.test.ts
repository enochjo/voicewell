// The Phone page, from its pure piece: what the page shows and does as a person taps and messages arrive.
import { describe, expect, test } from "vitest";
import {
  bubbleLook,
  circleLabel,
  copyLinkLabel,
  endedShown,
  endSessionLine,
  feedShown,
  footShown,
  groupChoice,
  invitedShown,
  inviteShown,
  listeningLine,
  lostShown,
  membershipShown,
  menuRows,
  namingCard,
  next,
  nextPopUp,
  nextSignIn,
  notTranslatedMark,
  opened,
  type Place,
  type PlaceOf,
  type PopUpHappening,
  type PopUpOpen,
  popUpOpenAt,
  popUpTitle,
  refundShown,
  type SignIn,
  type Step,
  signInOpened,
  signInShown,
  speakerColour,
  speakingCue,
  startShown,
  startTapped,
  unansweredShown,
  voiceMark,
  WORDS,
  waitingShown,
  wordsShown,
} from "./page/src/pure_piece";

// The page opened at the Front desk's address, with nothing more.
const frontDesk = "https://voicewell.test/";

// The Front desk's answer listing the owner's Groups: the trial Group and a Book club.
const ownersGroups = { kind: "groups", ids: ["trial", "group-2"], names: ["Trial", "Book club"] };

// The trial Group, the one the Host's Start holds.
const trial = { id: "trial", name: "Trial" };

// The Host's page, after tapping Start session for the trial Group when the page's own clock read `at`, waiting for
// the Front desk's answer.
function hostStarting(at = 0) {
  return next(opened(frontDesk, ["en-GB"]).place, {
    kind: "start_tapped",
    signInMark: "sign-in-mark-1",
    group: trial,
    at,
  });
}

// The Front desk's answer that a start has begun, for a page keeping `mark`, `hosting` it or not: from the first answer
// it carries the Session address and the invite the session's Invite link carries.
function startingAnswer(mark: string, hosting: boolean) {
  return JSON.stringify({
    kind: "starting",
    mark,
    hosting,
    session_address: "https://session.voicewell.test",
    invite: "guest-mark-1",
  });
}

// The Host's page, told by the Front desk its start has begun, keeping the Host mark "host-mark-1".
function hostStartingUp() {
  return next(hostStarting().place, { kind: "front_desk_answered", text: startingAnswer("host-mark-1", true) });
}

// `place` told by the Front desk how its start is going, `answer`, as sent, when the page's own clock read `at`.
function progressed(place: Place, answer: object, at = 0) {
  return next(place, { kind: "progress_answered", text: JSON.stringify(answer), at });
}

// The Front desk's answer that its start is at `stage`, expected to take `expected` seconds, `elapsed` of them gone.
function settingUpFor(stage: "getting_a_gpu" | "setting_up", expected: number, elapsed: number) {
  return { kind: stage, expected_seconds: expected, elapsed_seconds: elapsed };
}

// The Front desk's answer that sends the Host's Phone in.
const hostsWayIn = { kind: "way_in", session_address: "https://session.voicewell.test", host_pass: "host-pass-1" };

// The Host's page, sent into the session by the Front desk, before it is told the session is ready.
function hostJoining() {
  return progressed(hostStartingUp().place, hostsWayIn);
}

// The Host's page in the session, told it is ready.
function hostInSession() {
  return next(hostJoining().place, {
    kind: "message_arrived",
    text: '{"kind": "hosts_phone", "invite": "invite-1", "audio_path": "/phone/audio?key=audio-key-1", "group_name": "Book club"}',
  });
}

// An Invite link, the Front desk's invite in its hidden part, after #, which the browser never sends on.
const inviteLink = "https://voicewell.test/#session_address=https%3A%2F%2Fsession.voicewell.test&invite=guest-mark-1";

// The Front desk's answer that sends a Guest's Phone in, with the session's own invite.
const guestsWayIn = { kind: "guest_way_in", session_address: "https://session.voicewell.test", invite: "invite-1" };

// The session's message that lets a Guest's Phone in.
const guestsPhone = '{"kind": "guests_phone", "audio_path": "/phone/audio?key=audio-key-2", "group_name": "Book club"}';

// A Guest's page, opened from an Invite link to a running session, sent in by the Front desk, before it is told the
// session is ready.
function guestJoining(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return progressed(opened(inviteLink, deviceLanguages).place, guestsWayIn);
}

// A Guest's page, told the session is ready, on You're invited.
function guestChoosing(deviceLanguages: readonly string[] = ["ko-KR"]) {
  return next(guestJoining(deviceLanguages).place, { kind: "message_arrived", text: guestsPhone });
}

// A Guest's page, joined speaking Korean, whose mic was refused as Join started it, so Mic in the menu records.
function readyToRecord() {
  return next(next(guestChoosing().place, { kind: "join_tapped" }).place, { kind: "recorder_failed" });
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

// Each Bubble `place` shows, in the order shown: its Voice, its words in the Target language, and the
// Partial words, not yet translated, shown after them in grey.
function bubblesOn(place: Place) {
  if (place.kind !== "in_session") {
    return [];
  }
  return place.bubbles.map((bubble) => [bubble.voice, text(bubble.translated), text(bubble.spoken)]);
}

// The session's message sending Bubble `id` of `voice`, its `translated` words then its Partial words, `spoken`.
function bubbleOf(id: number, voice: number, translated: readonly string[], spoken: readonly string[] = []) {
  return { kind: "bubble", id, voice, translated, spoken, heard: [], speaking: false, not_translated: false };
}

// `place` told each of `messages` in turn, as the session sends them; the last step, with every effect along the way.
function told(place: Place, messages: readonly object[]): Step {
  let step: Step = { place, effects: [] };
  const effects: Step["effects"][number][] = [];
  for (const message of messages) {
    step = next(step.place, { kind: "message_arrived", text: JSON.stringify(message) });
    effects.push(...step.effects);
  }
  return { place: step.place, effects };
}

// `place`, its connection to the session dropped.
function dropped(place: Place): Step {
  return next(place, { kind: "connection_closed", connection: "text", closed: "DROPPED" });
}

// A Guest's page on `place`, its connection dropped, sent back in by the Front desk, before the session lets it in.
function connectingAgain(place: Place): Step {
  return progressed(dropped(place).place, guestsWayIn);
}

// The session's message that lets a Guest's Phone in once more, with a new place for its audio.
const guestsPhoneAgain =
  '{"kind": "guests_phone", "audio_path": "/phone/audio?key=audio-key-3", "group_name": "Book club"}';

// A Guest's page, joined speaking Korean, its mic recording.
function guestRecording(): Place {
  return next(next(readyToRecord().place, { kind: "mic_tapped" }).place, {
    kind: "recorder_started",
    rate: 48000,
    at: 3,
  }).place;
}

// Whether the menu on `place` shows Mic on or off.
function micRow(place: Place) {
  return menuRows(place, signedOut).session.find(({ row }) => row === "mic")?.end;
}

// The session's message that a Phone, this one if `yours`, made `change` to its languages, speaking `language`.
function languagesTold(
  spoken: readonly string[],
  change: "joined" | "left",
  language: string | null,
  yours: boolean,
): object {
  return { kind: "session_languages", spoken, here: 2, change, language, yours };
}

// The Host's page, its mic recording since Start session was tapped.
function hostRecording() {
  return next(next(hostInSession().place, { kind: "record_tapped" }).place, {
    kind: "recorder_started",
    rate: 48000,
    at: 3,
  });
}

// `words` as one line of text, each followed by one space but the last.
function text(words: readonly string[]): string {
  return words.join(" ");
}

// The menu after each of `happenings` in turn, from closed; the last step.
function menuAfter(...happenings: readonly PopUpHappening[]) {
  let menu: PopUpOpen = "closed";
  let step = nextPopUp(menu, { kind: "menu_tapped" });
  for (const happening of happenings) {
    menu = step.popUp;
    step = nextPopUp(menu, happening);
  }
  return step;
}

// Fails the test unless `place` is in a session.
function assertInSession(place: Place): asserts place is PlaceOf<"in_session"> {
  expect(place.kind).toBe("in_session");
}

// `place`, failing the test unless it is Start.
function onStart(place: Place): PlaceOf<"start"> {
  expect(place.kind).toBe("start");
  return place as PlaceOf<"start">;
}

// `place`, failing the test unless it shows a lost session.
function onLost(place: Place): PlaceOf<"session_lost"> {
  expect(place.kind).toBe("session_lost");
  return place as PlaceOf<"session_lost">;
}

// Fails the test unless `place` shows the session has ended.
function assertEnded(place: Place): asserts place is PlaceOf<"session_ended"> {
  expect(place.kind).toBe("session_ended");
}

// What `step` does, each audio frame it sends written out as its bytes, so the frame is compared byte for byte.
function doneWithBytes(step: Step) {
  return step.effects.map((effect) =>
    effect.kind === "send_audio" ? { ...effect, frame: [...new Uint8Array(effect.frame)] } : effect,
  );
}

// One Receipt, as the Front desk sends it.
const aReceipt = {
  date: "Thu 1 Jan",
  computer: "RTX A4000 · $0.25/hour",
  start_up: "1 min",
  session: "9 min",
  computer_cost: "$0.04",
  tokens_in: "0 · $0.10/M",
  tokens_out: "0 · $0.50/M",
  translation_cost: "$0.00",
  total: "$0.04",
  credits_before: "$5.29",
  credits_after: "$5.25",
  out_of_credits: false,
};

// What an ask carries of the page's sign-in: Sam's sign-in mark, or none.
const asSam = { "Sign-In-Mark": "sign-in-mark-1" };
const asNobody = {};

// The ask `kind` the page makes of the Front desk with `headers`, at once and answered within 15 seconds, but for `more`.
function asking<Kind extends string>(kind: Kind, headers: Readonly<Record<string, string>>, more: object = {}) {
  return { kind, after: 0, within: 15, headers, ...more };
}

// The ask a Guest's page signed in with sign-in-mark-2 makes to become a Member, from the Invite link's session.
const askedToJoin = {
  kind: "ask_membership",
  after: 0,
  within: 15,
  headers: {
    "Sign-In-Mark": "sign-in-mark-2",
    "Session-Address": "https://session.voicewell.test",
    Invite: "invite-1",
  },
};

// The sign-in of a page signed in as Sam, whose Account holds $5.25 and one Receipt; or signed out.
const signedInAsSam = nextSignIn(signInOpened("sign-in-mark-1").signIn, {
  kind: "sign_in_answered",
  text:
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$5.25", "refundable": null, "history": ' +
    `["1 Jan 2026: a Gift of $5.25"], "receipts": [${JSON.stringify(aReceipt)}], "buy_offers": []}`,
  headers: asSam,
}).signIn;
const signedOut = nextSignIn(signInOpened(null).signIn, {
  kind: "sign_in_answered",
  text: '{"kind": "signed_out", "google_client_id": "client-1"}',
  headers: asNobody,
}).signIn;

describe("Joining a session", () => {
  test("the Host's page is in the session, waiting for Start session, when it is told the session is ready", () => {
    const started = hostStarting();
    const sentIn = hostJoining();

    const told = next(sentIn.place, {
      kind: "message_arrived",
      text: '{"kind": "hosts_phone", "invite": "invite-1", "audio_path": "/phone/audio?key=audio-key-1", "group_name": "Book club"}',
    });

    expect(started.effects).toEqual([
      { kind: "keep_start", kept: JSON.stringify({ group: trial, speaks: "eng_Latn" }) },
      { kind: "start_session", after: 0, within: 120, headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "trial" } },
    ]);
    expect(sentIn.effects).toEqual([
      {
        kind: "connect",
        connection: "text",
        within: 15,
        address: "wss://session.voicewell.test/phone?host_pass=host-pass-1",
      },
    ]);
    expect(sentIn.place.kind).not.toBe("in_session");
    // The Host chose My language before starting, so the session is told at once.
    expect(told).toEqual({
      place: {
        kind: "in_session",
        audioAddress: "wss://session.voicewell.test/phone/audio?key=audio-key-1",
        groupName: "Book club",
        hosting: { sessionAddress: "https://session.voicewell.test", invite: "invite-1" },
        bubbles: [],
        names: new Map(),
        correcting: null,
        justCorrected: new Map(),
        corrections: 0,
        recorder: { kind: "waiting" },
        speaks: "eng_Latn",
        joined: true,
        sourceLanguages: [],
        here: 0,
        notes: [],
        naming: null,
        mark: "host-mark-1",
        inviting: { sessionAddress: "https://session.voicewell.test", invite: "guest-mark-1", copied: false },
        membership: null,
        reconnecting: null,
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

  test("a page opened from an Invite link asks the Front desk with its invite, then joins with the session's own", () => {
    const invited = opened(inviteLink, ["ko-KR"]);
    const sentIn = guestJoining();

    const told = next(guestChoosing().place, { kind: "join_tapped" });

    expect(invited.effects).toContainEqual({
      kind: "ask_progress",
      after: 0,
      within: 15,
      headers: { "Start-Mark": "guest-mark-1" },
    });
    expect(invited.place.kind).not.toBe("start");
    expect(sentIn.effects).toEqual([
      {
        kind: "connect",
        connection: "text",
        within: 15,
        address: "wss://session.voicewell.test/phone?invite=invite-1",
      },
    ]);
    expect(told.place).toEqual({
      kind: "in_session",
      audioAddress: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      groupName: "Book club",
      hosting: null,
      bubbles: [],
      names: new Map(),
      correcting: null,
      justCorrected: new Map(),
      corrections: 0,
      recorder: { kind: "record_starting" },
      speaks: "kor_Hang",
      joined: true,
      sourceLanguages: [],
      here: 0,
      notes: [],
      naming: null,
      mark: "guest-mark-1",
      inviting: { sessionAddress: "https://session.voicewell.test", invite: "guest-mark-1", copied: false },
      membership: {
        kind: "offered",
        of: { sessionAddress: "https://session.voicewell.test", invite: "invite-1" },
      },
      reconnecting: null,
    });
  });

  test("the Host's page reopened asks with its Host mark and goes back in as Host", () => {
    const reopened = opened(frontDesk, ["en-GB"], "host-mark-1");

    const backIn = progressed(reopened.place, hostsWayIn);
    const ended = progressed(reopened.place, { kind: "session_gone" });

    expect(reopened.effects).toContainEqual({
      kind: "ask_progress",
      after: 0,
      within: 15,
      headers: { "Start-Mark": "host-mark-1" },
    });
    expect(backIn.effects).toEqual([
      {
        kind: "connect",
        connection: "text",
        within: 15,
        address: "wss://session.voicewell.test/phone?host_pass=host-pass-1",
      },
    ]);
    expect(ended).toEqual({ place: { kind: "start", speaks: "eng_Latn", problem: null }, effects: [] });
  });
});

describe("Reconnecting", () => {
  test("a page whose connection drops keeps its Bubbles, a Guest's and the Host's alike, and says it is reconnecting", () => {
    for (const place of [readyToRecord().place, hostRecording().place]) {
      const shown = told(place, [bubbleOf(1, 1, ["good", "morning"]), bubbleOf(2, 2, ["hello"])]).place;
      assertInSession(shown);

      const away = dropped(shown).place;

      expect(footShown(shown)).toBeNull();
      assertInSession(away);
      expect(bubblesOn(away)).toEqual([
        [1, "good morning", ""],
        [2, "hello", ""],
      ]);
      expect(footShown(away)).toEqual({ kind: "note", text: "Connection lost. Reconnecting." });
    }
  });

  test("a Host the session refuses as their page reconnects isn't told to check an Invite link", () => {
    const connecting = progressed(dropped(hostInSession().place).place, hostsWayIn).place;

    const refused = next(connecting, { kind: "connection_closed", connection: "text", closed: "NOT_LET_IN" }).place;

    expect(lostShown(onLost(refused)).line).toBe("The session didn't let this phone back in.");
  });

  test("a page whose connection drops rejoins without a tap, as Host or Guest, asking until it can", () => {
    const backs = [
      {
        place: hostInSession().place,
        mark: "host-mark-1",
        wayIn: hostsWayIn,
        address: "wss://session.voicewell.test/phone?host_pass=host-pass-1",
      },
      {
        place: readyToRecord().place,
        mark: "guest-mark-1",
        wayIn: guestsWayIn,
        address: "wss://session.voicewell.test/phone?invite=invite-1",
      },
    ];
    for (const { place, mark, wayIn, address } of backs) {
      const askedAgain = { kind: "ask_progress", after: 2, within: 15, headers: { "Start-Mark": mark } };

      const away = dropped(place);
      const unreached = next(away.place, { kind: "progress_unreached" });
      const notYet = progressed(unreached.place, settingUpFor("setting_up", 180, 200));
      const connecting = progressed(notYet.place, wayIn);
      const againAway = dropped(connecting.place);

      expect(away.effects).toEqual([{ kind: "let_go", connection: "text" }, askedAgain]);
      expect(unreached.effects).toEqual([askedAgain]);
      expect(notYet.effects).toEqual([askedAgain]);
      expect(connecting.effects).toEqual([{ kind: "connect", connection: "text", within: 15, address }]);
      expect(againAway.effects).toEqual([{ kind: "let_go", connection: "text" }, askedAgain]);
      for (const step of [away, unreached, notYet, connecting, againAway]) {
        assertInSession(step.place);
        expect(footShown(step.place)?.kind).toBe("note");
      }
    }
  });

  test("back in, the page shows the Bubbles said meanwhile and none doubled, then the note goes", () => {
    const shown = told(readyToRecord().place, [
      languagesTold(["kor_Hang", "eng_Latn"], "joined", "kor_Hang", true),
      bubbleOf(1, 1, ["좋은"]),
      bubbleOf(2, 2, ["아침"]),
    ]).place;

    const letIn = next(connectingAgain(shown).place, { kind: "message_arrived", text: guestsPhone });
    // The session sends again all it shows, the two Bubbles made one while the page was away, then who is here.
    const sending = told(letIn.place, [
      languagesTold(["eng_Latn"], "joined", null, true),
      bubbleOf(1, 1, ["좋은", "아침"]),
      bubbleOf(3, 2, ["안녕"]),
    ]).place;
    const back = told(sending, [languagesTold(["eng_Latn", "kor_Hang"], "joined", "kor_Hang", true)]).place;

    expect(letIn.effects).toEqual([
      {
        kind: "tell_session",
        connection: "text",
        message: { kind: "reading_language_chosen", language: "kor_Hang" },
      },
    ]);
    // Nothing on the page changes until everything has come, so it never empties and fills again.
    expect(bubblesOn(sending)).toEqual(bubblesOn(shown));
    assertInSession(back);
    expect(bubblesOn(back)).toEqual([
      [1, "좋은 아침", ""],
      [2, "안녕", ""],
    ]);
    expect(footShown(back)).toBeNull();
    // Its own return is no news to its reader.
    expect(back.notes).toEqual([]);
  });

  test("Bubbles from before My language was changed stay when the session sends only those in the new language", () => {
    const korean = told(readyToRecord().place, [bubbleOf(1, 1, ["좋은"])]).place;
    const english = told(next(korean, { kind: "speaks_chosen", language: "eng_Latn" }).place, [
      bubbleOf(2, 1, ["hello"]),
    ]).place;

    const letIn = next(connectingAgain(english).place, { kind: "message_arrived", text: guestsPhone }).place;
    const back = told(letIn, [
      bubbleOf(2, 1, ["hello", "again"]),
      languagesTold(["eng_Latn"], "joined", "eng_Latn", true),
    ]).place;

    expect(bubblesOn(back)).toEqual([
      [1, "좋은", ""],
      [1, "hello again", ""],
    ]);
  });

  test("a mic that was on comes back on as the page rejoins; one off, or turned off meanwhile, stays off", () => {
    const on = guestRecording();
    const whileAway = dropped(on);

    const back = next(connectingAgain(on).place, { kind: "message_arrived", text: guestsPhoneAgain });
    const wasOff = next(connectingAgain(readyToRecord().place).place, {
      kind: "message_arrived",
      text: guestsPhoneAgain,
    });
    const turnedOff = next(whileAway.place, { kind: "mic_tapped" });
    const stayedOff = next(progressed(turnedOff.place, guestsWayIn).place, {
      kind: "message_arrived",
      text: guestsPhoneAgain,
    });

    // The mic is let go of while there is no session to hear it.
    expect(whileAway.effects).toContainEqual({ kind: "let_go", connection: "audio" });
    expect(micRow(whileAway.place)).toBe("on");
    expect(back.effects).toContainEqual({
      kind: "record",
      connection: "audio",
      mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
      address: "wss://session.voicewell.test/phone/audio?key=audio-key-3",
    });
    expect(next(back.place, { kind: "recorder_started", rate: 48000, at: 60 }).effects).toContainEqual({
      kind: "keep_recording",
      connection: "audio",
    });
    expect(micRow(turnedOff.place)).toBe("off");
    for (const off of [wasOff, stayedOff]) {
      expect(off.effects.map((effect) => effect.kind)).toEqual(["tell_session"]);
      expect(micRow(off.place)).toBe("off");
    }
  });

  test("a mic that was on comes back on after a second drop as it was coming back, whichever connection closes first", () => {
    const comingBack = next(connectingAgain(guestRecording()).place, {
      kind: "message_arrived",
      text: guestsPhoneAgain,
    }).place;

    const audioFirst = next(comingBack, { kind: "recorder_failed" }).place;

    for (const place of [comingBack, audioFirst]) {
      const back = next(connectingAgain(place).place, { kind: "message_arrived", text: guestsPhoneAgain });
      expect(back.effects.map((effect) => effect.kind)).toContain("record");
    }
  });

  test("a phone that refuses the mic without a tap offers a button, which turns the mic on", () => {
    const letIn = next(connectingAgain(guestRecording()).place, { kind: "message_arrived", text: guestsPhoneAgain });
    const back = told(letIn.place, [languagesTold(["kor_Hang"], "joined", "kor_Hang", true)]);

    const refused = next(back.place, { kind: "recorder_failed" }).place;
    assertInSession(refused);
    const tapped = next(refused, { kind: "record_tapped" });

    expect(footShown(refused)).toEqual({ kind: "mic", button: "Turn on mic" });
    expect(tapped.effects).toMatchObject([{ kind: "record" }]);
    assertInSession(tapped.place);
    expect(footShown(tapped.place)).toBeNull();
  });

  test("a session that ended while the phone was away shows Ended, with the Host's Receipt", () => {
    const hosts = progressed(dropped(hostRecording().place).place, { kind: "session_gone" });
    const guests = progressed(dropped(readyToRecord().place).place, { kind: "session_gone" });

    assertEnded(hosts.place);
    expect(endedShown(hosts.place).kind).toBe("host");
    expect(hosts.effects).toEqual([
      { kind: "ask_receipt", after: 0, within: 15, headers: { "Start-Mark": "host-mark-1" } },
    ]);
    assertEnded(guests.place);
    expect(endedShown(guests.place)).toMatchObject({ kind: "guest", becomeMember: true });
    expect(guests.effects).toEqual([]);
  });

  test("what a person does while the page reconnects reaches the session once it is back", () => {
    const shown = told(readyToRecord().place, [bubbleOf(1, 1, ["좋은"])]).place;
    const chose = next(dropped(shown).place, { kind: "speaks_chosen", language: "eng_Latn" });
    const naming = next(chose.place, { kind: "circle_tapped", bubble: 1 }).place;
    const saved = next(next(naming, { kind: "name_saved", name: "Ann" }).place, { kind: "naming_gone" });

    const letIn = next(progressed(saved.place, guestsWayIn).place, { kind: "message_arrived", text: guestsPhone });

    expect([chose.effects, saved.effects]).toEqual([[], []]);
    expect(letIn.effects).toEqual([
      {
        kind: "tell_session",
        connection: "text",
        message: { kind: "reading_language_chosen", language: "eng_Latn" },
      },
      { kind: "tell_session", connection: "text", message: { kind: "name_voice", voice: 1, name: "Ann" } },
    ]);
  });

  test("Join tapped while the page reconnects joins and starts the mic once it is back", () => {
    const tapped = next(dropped(guestChoosing().place).place, { kind: "join_tapped" });

    const letIn = next(progressed(tapped.place, guestsWayIn).place, { kind: "message_arrived", text: guestsPhone });

    expect(tapped.effects).toEqual([]);
    assertInSession(tapped.place);
    expect(footShown(tapped.place)?.kind).toBe("note");
    expect(letIn.effects).toMatchObject([
      { kind: "tell_session", message: { kind: "reading_language_chosen", language: "kor_Hang" } },
      { kind: "record" },
    ]);
  });

  test("the Host can end the session while the page reconnects, through the Front desk", () => {
    const ending = next(dropped(hostRecording().place).place, { kind: "end_confirmed" });

    assertEnded(ending.place);
    expect(ending.effects).toContainEqual({
      kind: "end_start",
      after: 0,
      within: 15,
      headers: { "Start-Mark": "host-mark-1" },
    });
    expect(ending.effects).toContainEqual({
      kind: "ask_receipt",
      after: 0,
      within: 15,
      headers: { "Start-Mark": "host-mark-1" },
    });
  });
});

// How full the waiting card on `place` is when the page's clock reads `at`; not a number when it isn't filling.
function filledOf(place: Place, at: number): number {
  const shown = waitingShown(place, at);
  return shown?.kind === "filling" ? shown.filled : Number.NaN;
}

describe("Waiting", () => {
  test("from Start session the page shows the waiting card, titled Invite people, with each stage's words in order", () => {
    const startingUp = hostStartingUp().place;
    const gettingAGpu = progressed(startingUp, settingUpFor("getting_a_gpu", 200, 1), 1).place;
    const settingUp = progressed(gettingAGpu, settingUpFor("setting_up", 200, 10), 10).place;
    const sentIn = progressed(settingUp, hostsWayIn, 20).place;
    const filling = (status: string) => ({ kind: "filling", title: "Invite people", status });

    expect(waitingShown(hostStarting().place, 0)).toMatchObject(filling("Finding a computer"));
    expect(waitingShown(startingUp, 0)).toMatchObject(filling("Finding a computer"));
    expect(waitingShown(gettingAGpu, 5)).toMatchObject(filling("Finding a computer"));
    expect(waitingShown(settingUp, 70)).toMatchObject(filling("Setting up"));
    expect(waitingShown(sentIn, 80)).toMatchObject(filling("Starting"));
    // A page reopened with its mark doesn't know it hosts, so shows the card once the Front desk says how it's going.
    const reopened = opened(frontDesk, ["en-GB"], "host-mark-1").place;
    expect(waitingShown(reopened, 0)).toBeNull();
    expect(waitingShown(progressed(reopened, settingUpFor("getting_a_gpu", 200, 1)).place, 0)).toMatchObject(
      filling("Finding a computer"),
    );
    expect(waitingShown(opened(frontDesk).place, 0)).toBeNull();
  });

  test("the bar fills from the tap at the pace the Front desk expects, across both stages, never sitting empty", () => {
    // Tapped when the page's clock read 100; until the Front desk says, a start-up is taken to last 3 minutes.
    const starting = hostStarting(100).place;
    const startingUp = next(starting, {
      kind: "front_desk_answered",
      text: startingAnswer("host-mark-1", true),
    }).place;
    // The Front desk expects 200 s and rented the GPU 30 s ago, after the tap: the bar keeps the tap as its start.
    const gettingAGpu = progressed(startingUp, settingUpFor("getting_a_gpu", 200, 30), 160).place;
    const settingUp = progressed(gettingAGpu, settingUpFor("setting_up", 200, 80), 210).place;

    expect(filledOf(starting, 145)).toBeCloseTo(0.25);
    expect(filledOf(startingUp, 154)).toBeCloseTo(0.3);
    expect(filledOf(gettingAGpu, 160)).toBeCloseTo(0.3);
    expect(filledOf(gettingAGpu, 180)).toBeCloseTo(0.4);
    expect(filledOf(settingUp, 240)).toBeCloseTo(0.7);
  });

  test("a page reopened while its session starts fills from when the Front desk says the start-up began", () => {
    const reopened = opened(frontDesk, ["en-GB"], "host-mark-1").place;
    const told = progressed(reopened, settingUpFor("setting_up", 200, 50), 1000).place;

    // No bar until told, as the page doesn't yet know whose start it is.
    expect(waitingShown(reopened, 0)).toBeNull();
    expect(filledOf(told, 1000)).toBeCloseTo(0.25);
    // Between answers it goes on filling by the page's own clock.
    expect(filledOf(told, 1050)).toBeCloseTo(0.5);
  });

  test("a start-up running long keeps the bar creeping toward full, never reaching it until ready", () => {
    // Began when the page's clock read 0, expected to take 200 s.
    const settingUp = progressed(
      opened(frontDesk, ["en-GB"], "host-mark-1").place,
      settingUpFor("setting_up", 200, 0),
      0,
    ).place;
    const sentIn = progressed(settingUp, hostsWayIn, 590).place;
    const filled = (at: number) => filledOf(settingUp, at);

    // On pace until 80%, then slowing: a fifth of the bar is left, and it halves, then thirds, and so on.
    expect(filled(160)).toBeCloseTo(0.8);
    expect(filled(200)).toBeCloseTo(0.9);
    expect(filled(240)).toBeCloseTo(1 - 0.2 / 3);
    expect(filled(600)).toBeCloseTo(1 - 0.2 / 12);
    for (let at = 1; at <= 3600; at += 1) {
      expect(filled(at)).toBeGreaterThan(filled(at - 1));
      expect(filled(at)).toBeLessThan(1);
    }
    expect(filled(10 ** 9)).toBeLessThan(1);
    // Sent in, it goes on creeping from where it was rather than jumping back.
    expect(waitingShown(sentIn, 600)).toEqual({
      kind: "filling",
      title: "Invite people",
      status: "Starting",
      filled: filled(600),
    });
  });

  test("once ready, the card becomes Start session, and tapping it starts recording with no separate Record step", () => {
    const ready = hostInSession().place;

    const tapped = next(ready, { kind: "record_tapped" });
    const recording = next(tapped.place, { kind: "recorder_started", rate: 48000, at: 3 });
    const micOff = next(recording.place, { kind: "mic_tapped" });

    expect(waitingShown(ready, 0)).toEqual({ kind: "ready", button: "Start session" });
    expect(tapped.effects).toEqual([
      {
        kind: "record",
        connection: "audio",
        mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
        address: "wss://session.voicewell.test/phone/audio?key=audio-key-1",
      },
    ]);
    expect(recording.effects).toContainEqual({ kind: "keep_recording", connection: "audio" });
    expect(waitingShown(recording.place, 0)).toBeNull();
    // Turning the mic off later leaves the session shown, not the card again.
    expect(waitingShown(micOff.place, 0)).toBeNull();
  });

  test("a refused mic leaves the session shown, with Mic in the menu to try again", () => {
    const tapped = next(hostInSession().place, { kind: "record_tapped" });

    const refused = next(tapped.place, { kind: "recorder_failed" });

    expect(waitingShown(refused.place, 0)).toBeNull();
    expect(next(refused.place, { kind: "mic_tapped" }).effects).toMatchObject([{ kind: "record" }]);
  });

  test("End session during the wait asks the Front desk to stop the start-up and shows Ended", () => {
    const startingUp = progressed(hostStartingUp().place, settingUpFor("setting_up", 180, 10), 10).place;
    const joining = hostJoining().place;
    const stopping = { kind: "end_start", after: 0, within: 15, headers: { "Start-Mark": "host-mark-1" } };
    const ended = {
      kind: "session_ended",
      speaks: "eng_Latn",
      hosted: { receipt: null, unfolded: false },
      membership: null,
      notStarted: null,
    };

    const fromStartingUp = next(startingUp, { kind: "end_confirmed" });
    const fromJoining = next(joining, { kind: "end_confirmed" });

    for (const place of [startingUp, joining, hostInSession().place]) {
      expect(popUpOpenAt(place, signedOut, "end_session")).toBe("end_session");
      expect(endSessionLine(place)).toBe(
        "The start-up stops, and so does its billing. Anyone waiting is told the session has ended.",
      );
    }
    for (const place of [startingUp, joining]) {
      expect(menuRows(place, signedOut)).toMatchObject({
        session: [{ label: "Invite people" }, { label: "End session", danger: true }],
      });
    }
    expect(endSessionLine(next(hostInSession().place, { kind: "record_tapped" }).place)).toBe(
      "Captions stop on every phone.",
    );
    // Ended asks for this session's Receipt, as after a session.
    const askingReceipt = { kind: "ask_receipt", after: 0, within: 15, headers: stopping.headers };
    expect(fromStartingUp).toEqual({ place: ended, effects: [stopping, askingReceipt] });
    expect(fromJoining).toEqual({
      place: ended,
      effects: [{ kind: "let_go", connection: "text" }, stopping, askingReceipt],
    });
    // An answer still on its way about the start stopped changes nothing.
    expect(progressed(fromStartingUp.place, settingUpFor("setting_up", 180, 10))).toEqual({
      place: ended,
      effects: [],
    });
    // Not reached, or answered with what it can't read, the Front desk is asked again in 2 seconds, so billing stops.
    expect(next(fromStartingUp.place, { kind: "start_end_unreached", headers: stopping.headers })).toEqual({
      place: ended,
      effects: [{ ...stopping, after: 2 }],
    });
    expect(
      next(fromStartingUp.place, { kind: "start_end_answered", text: "<html>", headers: stopping.headers }).effects,
    ).toEqual([{ ...stopping, after: 2 }]);
    expect(
      next(fromStartingUp.place, { kind: "start_end_answered", text: '{"kind": "start_ended"}', headers: {} }),
    ).toEqual({ place: ended, effects: [] });
  });

  test("a Member who joined a session another Member is starting isn't offered End session while waiting", () => {
    const asGuest = next(hostStarting().place, {
      kind: "front_desk_answered",
      text: startingAnswer("guest-mark-1", false),
    }).place;
    const reopened = opened(frontDesk, ["en-GB"], "host-mark-1").place;

    // Like any Guest, they may invite.
    expect(menuRows(asGuest, signedOut).session.map(({ row }) => row)).toEqual(["invite_people"]);
    expect(menuRows(reopened, signedOut).session).toEqual([]);
    expect(menuRows(hostStarting().place, signedOut).session).toEqual([]);
  });
});

describe("Inviting people", () => {
  test("the Host and a Guest invite with the same Invite link, which joins a Guest's page", () => {
    const hosts = hostInSession().place;
    const guests = readyToRecord().place;
    assertInSession(hosts);
    assertInSession(guests);

    const shown = inviteShown(hosts, "https://voicewell.test/");

    expect(shown).toBe(inviteLink);
    expect(opened(shown ?? "").effects).toContainEqual(asking("ask_progress", { "Start-Mark": "guest-mark-1" }));
    expect(inviteShown(guests, "https://voicewell.test/")).toBe(inviteLink);
  });

  test("the Host can copy the Invite link during the wait, from the waiting card and from the menu", () => {
    const startingUp = progressed(hostStartingUp().place, settingUpFor("getting_a_gpu", 200, 1)).place;

    const tapped = next(startingUp, { kind: "copy_link_tapped", link: inviteLink });
    const copied = next(tapped.place, { kind: "link_copied" });
    // Still copied as the session gets ready.
    const settingUp = progressed(copied.place, settingUpFor("setting_up", 200, 10), 10).place;
    const over = next(settingUp, { kind: "copied_over" });

    for (const place of [hostStartingUp().place, startingUp, hostJoining().place]) {
      expect(inviteShown(place, frontDesk)).toBe(inviteLink);
      expect(popUpOpenAt(place, signedOut, "invite_people")).toBe("invite_people");
      expect(copyLinkLabel(place)).toBe("Copy link");
    }
    expect(tapped.effects).toEqual([{ kind: "copy", text: inviteLink }]);
    expect(copied.effects).toEqual([{ kind: "copied_for", seconds: 2 }]);
    expect(copyLinkLabel(settingUp)).toBe("Copied");
    expect(copyLinkLabel(over.place)).toBe("Copy link");
    // Nothing to invite to before the Front desk has answered the start.
    expect(inviteShown(hostStarting().place, frontDesk)).toBeNull();
  });

  test("the Host can share the Invite link during the wait, and the page shows no change while the share sheet is up", () => {
    const startingUp = progressed(hostStartingUp().place, settingUpFor("getting_a_gpu", 200, 1)).place;

    const tapped = next(startingUp, { kind: "share_link_tapped", link: inviteLink });

    expect(tapped.effects).toEqual([{ kind: "share", link: inviteLink }]);
    expect(tapped.place).toEqual(startingUp);
  });

  test("a Host's page reopened once ready invites with the session's own invite, which the Front desk lets in too", () => {
    const reopened = progressed(opened(frontDesk, ["en-GB"], "host-mark-1").place, hostsWayIn).place;
    const hosts = next(reopened, {
      kind: "message_arrived",
      text: '{"kind": "hosts_phone", "invite": "invite-1", "audio_path": "/phone/audio?key=audio-key-1", "group_name": "Book club"}',
    }).place;

    expect(inviteShown(hosts, frontDesk)).toBe(
      "https://voicewell.test/#session_address=https%3A%2F%2Fsession.voicewell.test&invite=invite-1",
    );
  });
});

describe("An early Guest", () => {
  test("waits on the Host's waiting card, with each stage's words in order, then joins with one tap that starts the mic", () => {
    const invited = opened(inviteLink, ["ko-KR"]);
    const gettingAGpu = progressed(invited.place, settingUpFor("getting_a_gpu", 200, 1), 1);
    const settingUp = progressed(gettingAGpu.place, settingUpFor("setting_up", 200, 10), 10);
    const sentIn = progressed(settingUp.place, guestsWayIn, 20);
    const ready = next(sentIn.place, { kind: "message_arrived", text: guestsPhone });

    const tapped = next(ready.place, { kind: "record_tapped" });

    // Before the Front desk says the session isn't ready, the page shows nothing rather than a card that may vanish.
    expect(waitingShown(invited.place, 0)).toBeNull();
    expect([gettingAGpu.place, settingUp.place, sentIn.place].map((place) => waitingShown(place, 20))).toMatchObject([
      { kind: "filling", title: "Invite people", status: "Finding a computer" },
      { kind: "filling", title: "Invite people", status: "Setting up" },
      { kind: "filling", title: "Invite people", status: "Starting" },
    ]);
    for (const place of [gettingAGpu.place, settingUp.place, sentIn.place]) {
      expect(menuRows(place, signedOut).session.map(({ row }) => row)).toEqual(["invite_people"]);
      expect(inviteShown(place, frontDesk)).toBe(inviteLink);
    }
    expect(gettingAGpu.effects).toEqual([
      { kind: "ask_progress", after: 2, within: 15, headers: { "Start-Mark": "guest-mark-1" } },
    ]);
    assertInSession(ready.place);
    expect(waitingShown(ready.place, 30)).toEqual({ kind: "ready", button: "Join" });
    expect(invitedShown(ready.place)).toBeNull();
    expect(tapped.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "reading_language_chosen", language: "kor_Hang" } },
      {
        kind: "record",
        connection: "audio",
        mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
        address: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      },
    ]);
    assertInSession(tapped.place);
    expect(tapped.place.joined).toBe(true);
    expect(waitingShown(tapped.place, 30)).toBeNull();
  });

  test("whose Host ends the session while it starts sees Ended, saying the Host ended it before it started", () => {
    const waiting = progressed(opened(inviteLink, ["ko-KR"]).place, settingUpFor("getting_a_gpu", 200, 1)).place;

    const gone = progressed(waiting, { kind: "session_gone" });

    expect(gone).toEqual({
      place: { kind: "session_ended", speaks: "kor_Hang", hosted: null, membership: null, notStarted: "ended" },
      effects: [],
    });
    assertEnded(gone.place);
    expect(endedShown(gone.place)).toEqual({
      kind: "guest",
      title: "Session ended",
      line: "The Host ended it before it started.",
      becomeMember: false,
    });
    // A link to a session already ended says only that it has ended.
    const late = progressed(opened(inviteLink, ["ko-KR"]).place, { kind: "session_gone" }).place;
    assertEnded(late);
    expect(endedShown(late)).toMatchObject({ title: "Session ended", line: null });
  });

  test("whose Host's start fails sees Ended, saying the session couldn't start", () => {
    const waiting = progressed(opened(inviteLink, ["ko-KR"]).place, settingUpFor("getting_a_gpu", 200, 1)).place;

    const failed = progressed(waiting, { kind: "start_failed", why: "No GPU is free right now." });

    expect(failed).toEqual({
      place: { kind: "session_ended", speaks: "kor_Hang", hosted: null, membership: null, notStarted: "failed" },
      effects: [],
    });
    assertEnded(failed.place);
    expect(endedShown(failed.place)).toEqual({
      kind: "guest",
      title: "Session ended",
      line: "The session couldn't start. The Host can try again.",
      becomeMember: false,
    });
  });
});

describe("You're invited", () => {
  test("a Guest arriving to a running session sees You're invited, with My language in the phone's language, and Join", () => {
    const sentIn = guestJoining(["ko-KR"]);
    const invited = guestChoosing(["ko-KR"]).place;
    assertInSession(invited);

    const changed = next(invited, { kind: "speaks_chosen", language: "eng_Latn" }).place;
    const joined = next(changed, { kind: "join_tapped" });

    // No waiting card flashes on the way in to a session already running.
    expect(waitingShown(sentIn.place, 0)).toBeNull();
    expect(waitingShown(invited, 0)).toBeNull();
    expect(invitedShown(invited)).toEqual({
      title: "You're invited",
      line: "The session is on. Choose My language, then join.",
      speaks: "한국어",
      join: "Join",
    });
    assertInSession(changed);
    expect(invitedShown(changed)).toMatchObject({ speaks: "English" });
    // Join is the one tap: it joins and starts the mic.
    expect(joined.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "reading_language_chosen", language: "eng_Latn" } },
      {
        kind: "record",
        connection: "audio",
        mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
        address: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      },
    ]);
    assertInSession(joined.place);
    expect(invitedShown(joined.place)).toBeNull();
  });

  test("a phone whose language Voicewell doesn't read starts with no My language, and Join waits for one", () => {
    const invited = guestChoosing(["xx-XX"]).place;
    assertInSession(invited);

    expect(invitedShown(invited)).toMatchObject({ speaks: null });
    expect(next(invited, { kind: "join_tapped" })).toEqual({ place: invited, effects: [] });
  });
});

describe("The menu", () => {
  const accountRows = ["Credits", "Buy Credits", "Receipts", "Refund", "Sign out", "Delete Account"];

  // What the menu on `place` offers, signed in as `signIn`: the session's rows, the Account's, by their labels, and
  // the calm line it shows when it offers none.
  function rowsOn(place: Place, signIn: SignIn) {
    const shown = menuRows(place, signIn);
    return {
      session: shown.session.map(({ label }) => label),
      account: shown.account.map(({ label }) => label),
      calm: shown.calm,
    };
  }

  test("in a session the session's rows come first, the Host's and a Guest's, and the Account's under them once signed in", () => {
    const hosts = hostInSession().place;
    const guests = readyToRecord().place;

    expect(rowsOn(hosts, signedInAsSam)).toEqual({
      session: ["My language", "Mic", "Invite people", "End session"],
      account: accountRows,
      calm: null,
    });
    expect(rowsOn(guests, signedOut)).toEqual({
      session: ["My language", "Mic", "Invite people", "Become a Member"],
      account: [],
      calm: null,
    });
    expect(rowsOn(guests, signedInAsSam)).toEqual({
      session: ["My language", "Mic", "Invite people", "Become a Member"],
      account: accountRows,
      calm: null,
    });
  });

  test("away from a session the menu offers only the Account's rows, or a calm line while signed out", () => {
    const start = opened(frontDesk, ["en-GB"]).place;
    const invited = guestChoosing().place;
    const hostsEnded = next(hostInSession().place, { kind: "message_arrived", text: '{"kind": "session_ended"}' });
    const guestsEnded = next(readyToRecord().place, { kind: "message_arrived", text: '{"kind": "session_ended"}' });
    const signInFirst = "Your Credits and Receipts show here once you sign in.";

    expect(rowsOn(start, signedInAsSam)).toEqual({ session: [], account: accountRows, calm: null });
    expect(rowsOn(start, signedOut)).toEqual({ session: [], account: [], calm: signInFirst });
    expect(rowsOn(invited, signedOut)).toEqual({
      session: [],
      account: [],
      calm: "The session's choices show here once you join.",
    });
    expect(rowsOn(invited, signedInAsSam)).toEqual({ session: [], account: accountRows, calm: null });
    expect(rowsOn(hostsEnded.place, signedInAsSam)).toEqual({ session: [], account: accountRows, calm: null });
    expect(rowsOn(guestsEnded.place, signedOut)).toEqual({ session: [], account: [], calm: signInFirst });
  });

  test("the menu's button opens it at its rows and closes it, as does a tap outside it", () => {
    const open = nextPopUp("closed", { kind: "menu_tapped" });

    expect(open.popUp).toBe("rows");
    expect(nextPopUp("rows", { kind: "menu_tapped" }).popUp).toBe("closed");
    expect(nextPopUp("receipts", { kind: "menu_tapped" }).popUp).toBe("closed");
    expect(nextPopUp("refund", { kind: "pop_up_left" }).popUp).toBe("closed");
    expect(popUpTitle(opened(frontDesk).place, signedInAsSam, open.popUp)).toBe("Account");
  });

  test("in a session the menu is titled with the Group's name, the Host's and a Guest's alike; elsewhere, Account", () => {
    const rows = nextPopUp("closed", { kind: "menu_tapped" }).popUp;

    expect(popUpTitle(opened(frontDesk).place, signedOut, rows)).toBe("Account");

    expect(popUpTitle(hostInSession().place, signedInAsSam, rows)).toBe("Book club");
    expect(popUpTitle(readyToRecord().place, signedOut, rows)).toBe("Book club");
    expect(popUpTitle(opened(frontDesk).place, signedInAsSam, rows)).toBe("Account");
  });

  test("the Account's rows open their own pages from the menu, on Start and in a session, and back goes to the rows", () => {
    const panels = [
      ["credits", "Credits"],
      ["buy_credits", "Buy Credits"],
      ["receipts", "Receipts"],
      ["refund", "Refund"],
      ["delete_account", "Delete Account"],
    ] as const;

    for (const place of [opened(frontDesk).place, hostInSession().place, readyToRecord().place]) {
      for (const [row, title] of panels) {
        const tapped = menuAfter({ kind: "menu_row_tapped", row });

        expect(tapped).toMatchObject({ popUp: row, happening: null });
        expect(popUpOpenAt(place, signedInAsSam, tapped.popUp)).toBe(row);
        expect(popUpTitle(place, signedInAsSam, tapped.popUp)).toBe(title);
        expect(nextPopUp(tapped.popUp, { kind: "menu_back_tapped" }).popUp).toBe("rows");
      }
    }
    expect(rowsOn(opened(frontDesk).place, signedInAsSam)).toMatchObject({ account: accountRows });
    expect(menuRows(opened(frontDesk).place, signedInAsSam).account[0]).toMatchObject({ value: "$5.25" });
  });

  test("Sign out signs out and closes the menu, and a page whose row has gone shows the menu's rows", () => {
    const tapped = menuAfter({ kind: "menu_row_tapped", row: "sign_out" });
    const out = nextSignIn(signedInAsSam, { kind: "sign_out_tapped" }).signIn;

    expect(tapped).toEqual({
      popUp: "closed",
      happening: null,
      signInHappening: { kind: "sign_out_tapped" },
    });
    expect(popUpOpenAt(opened(frontDesk).place, out, "receipts")).toBe("rows");
    expect(popUpOpenAt(opened(frontDesk).place, signedOut, "refund")).toBe("rows");
    expect(popUpOpenAt(hostInSession().place, signedOut, "end_session")).toBe("end_session");
  });

  test("Mic in the menu records on this phone, and turned off lets go of the mic", () => {
    const micTapped = menuAfter({ kind: "menu_row_tapped", row: "mic" });
    const tapped = next(readyToRecord().place, micTapped.happening ?? { kind: "join_tapped" });
    const started = next(tapped.place, { kind: "recorder_started", rate: 48000, at: 3 });

    const off = next(started.place, { kind: "mic_tapped" });

    expect(micTapped).toEqual({ popUp: "rows", happening: { kind: "mic_tapped" }, signInHappening: null });
    expect(tapped.effects).toEqual([
      {
        kind: "record",
        connection: "audio",
        mic: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
        address: "wss://session.voicewell.test/phone/audio?key=audio-key-2",
      },
    ]);
    expect(menuRows(started.place, signedOut).session).toContainEqual(
      expect.objectContaining({ label: "Mic", end: "on" }),
    );
    expect(off.effects).toEqual([{ kind: "let_go", connection: "audio" }]);
    expect(menuRows(off.place, signedOut).session).toContainEqual(
      expect.objectContaining({ label: "Mic", end: "off" }),
    );
  });

  test("End session's page, confirmed, closes the menu and ends the session for everyone", () => {
    const confirmed = nextPopUp("end_session", { kind: "menu_end_confirmed" });

    expect(confirmed).toEqual({ popUp: "closed", happening: { kind: "end_confirmed" }, signInHappening: null });
    expect(next(hostInSession().place, { kind: "end_confirmed" }).effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "end_session" } },
    ]);
  });
});

describe("The pop-ups a place's own rows open", () => {
  const start = opened(frontDesk, ["en-GB"]).place;

  test("Start's Group row asks for the Groups and opens them, New Group turns them into its form, and choosing or making one closes it", () => {
    const tapped = nextPopUp("closed", { kind: "group_row_tapped" });
    const making = nextPopUp(tapped.popUp, { kind: "new_group_tapped" });

    expect(tapped).toEqual({ popUp: "group", happening: null, signInHappening: { kind: "group_row_tapped" } });
    expect(popUpTitle(start, signedInAsSam, tapped.popUp)).toBe("Group");
    expect(popUpTitle(start, signedInAsSam, making.popUp)).toBe("New Group");
    expect(nextPopUp("group", { kind: "group_chosen", group: trial })).toEqual({
      popUp: "closed",
      happening: null,
      signInHappening: { kind: "group_chosen", group: trial },
    });
    expect(nextPopUp("new_group", { kind: "group_named", name: "Choir" })).toEqual({
      popUp: "closed",
      happening: null,
      signInHappening: { kind: "group_named", name: "Choir" },
    });
    expect(nextPopUp("new_group", { kind: "pop_up_left" }).popUp).toBe("closed");
  });

  test("the My language row opens the languages on Start and You're invited, and choosing one there closes them", () => {
    const { popUp } = nextPopUp("closed", { kind: "language_row_tapped" });

    expect(popUpOpenAt(start, signedInAsSam, popUp)).toBe(popUp);
    expect(popUpOpenAt(guestChoosing().place, signedOut, popUp)).toBe(popUp);
    expect(popUpTitle(start, signedInAsSam, popUp)).toBe("My language");
    expect(nextPopUp(popUp, { kind: "language_chosen", language: "kor_Hang" })).toEqual({
      popUp: "closed",
      happening: { kind: "speaks_chosen", language: "kor_Hang" },
      signInHappening: null,
    });
  });

  test("a pop-up is gone once the place no longer shows the row it grew from", () => {
    expect(popUpOpenAt(start, signedOut, "group")).toBe("closed");
    expect(popUpOpenAt(hostInSession().place, signedInAsSam, "group")).toBe("closed");
    expect(popUpOpenAt(readyToRecord().place, signedOut, "place_language")).toBe("closed");
  });
});

describe("Becoming a member", () => {
  // A Guest's page, joined, with the menu open at Become a member's own page.
  function guestOnBecomeAMember() {
    return readyToRecord();
  }

  test("a Guest signed in becomes a Member of the session's Group from the menu, and is told it is at their Start", () => {
    const panel = guestOnBecomeAMember();
    const tapped = next(panel.place, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });
    const became = next(tapped.place, {
      kind: "membership_answered",
      text: '{"kind": "became_a_member", "group": "group-2", "name": "Book club"}',
      headers: askedToJoin.headers,
    });

    assertInSession(panel.place);
    const menu = menuAfter({ kind: "menu_row_tapped", row: "become_member" }).popUp;
    expect(popUpTitle(panel.place, signedOut, menu)).toBe("Become a Member");
    expect(membershipShown(panel.place)).toEqual({
      kind: "offered",
      text: "Join this Group with Google to host its sessions too. Your voice is recognised either way.",
    });
    expect(tapped.effects).toEqual([askedToJoin]);
    assertInSession(tapped.place);
    expect(membershipShown(tapped.place)).toEqual({ kind: "asking", text: "Joining" });
    assertInSession(became.place);
    expect(membershipShown(became.place)).toEqual({
      kind: "member",
      text: "You're a Member of Book club. It's on your Start now.",
    });
    expect(menuRows(became.place, signedOut).session.find(({ row }) => row === "become_member")?.value).toBe("Member");
  });

  test("a Guest sent in by the Front desk asks with the invite it was sent in with", () => {
    const joining = progressed(opened(frontDesk, ["en-GB"], "guest-mark-1").place, {
      kind: "guest_way_in",
      session_address: "https://session.voicewell.test",
      invite: "invite-1",
    });
    const inSession = next(joining.place, {
      kind: "message_arrived",
      text: '{"kind": "guests_phone", "audio_path": "/phone/audio?key=audio-key-2", "group_name": "Book club"}',
    });

    const tapped = next(inSession.place, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });

    expect(tapped.effects).toEqual([askedToJoin]);
  });

  test("a refusal or no answer is shown in words, and the Guest may try again", () => {
    const tapped = next(guestOnBecomeAMember().place, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });
    const refused = next(tapped.place, {
      kind: "membership_answered",
      text: '{"kind": "membership_refused", "why": "Only someone in a session, or just after it ends, can join its Group."}',
      headers: askedToJoin.headers,
    });
    const again = next(refused.place, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });
    const unreached = next(again.place, { kind: "membership_unreached", headers: askedToJoin.headers });

    assertInSession(refused.place);
    expect(membershipShown(refused.place)).toEqual({
      kind: "refused",
      text: "Only someone in a session, or just after it ends, can join its Group.",
    });
    expect(again.effects).toEqual([askedToJoin]);
    assertInSession(unreached.place);
    expect(membershipShown(unreached.place)).toEqual({
      kind: "refused",
      text: "Voicewell couldn't be reached. Please try again.",
    });
  });

  test("signing out makes the offer afresh, and a late answer about the Account signed out of changes nothing", () => {
    const old = { ...askedToJoin.headers };
    const mine = { ...old, "Sign-In-Mark": "sign-in-mark-3" };
    const became = '{"kind": "became_a_member", "group": "group-2", "name": "Book club"}';
    const joining = next(guestOnBecomeAMember().place, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });
    const member = next(joining.place, { kind: "membership_answered", text: became, headers: old });

    for (const step of [joining, member]) {
      const out = next(step.place, { kind: "signed_out" }).place;
      const askingAnew = next(out, { kind: "become_member_tapped", signInMark: "sign-in-mark-3" }).place;

      assertInSession(out);
      expect(membershipShown(out)).toMatchObject({ kind: "offered" });
      for (const place of [out, askingAnew]) {
        expect(next(place, { kind: "membership_answered", text: became, headers: old }).place).toEqual(place);
        expect(next(place, { kind: "membership_unreached", headers: old }).place).toEqual(place);
      }
      const joined = next(askingAnew, { kind: "membership_answered", text: became, headers: mine }).place;
      assertInSession(joined);
      expect(membershipShown(joined)).toMatchObject({ kind: "member" });
    }
  });

  test("the Host's page offers no Become a member, as the Host hosts already", () => {
    const hosts = hostInSession().place;

    assertInSession(hosts);
    expect(menuRows(hosts, signedInAsSam).session.map(({ row }) => row)).not.toContain("become_member");
    expect(membershipShown(hosts)).toBeNull();
  });
});

describe("Ending a session", () => {
  test("the Host's page is warned when its Credits cover 5 minutes more", () => {
    const warned = next(hostInSession().place, { kind: "message_arrived", text: '{"kind": "credits_running_low"}' });

    expect(warned.place).toMatchObject({
      notes: [
        {
          after: -1,
          text: "5 minutes of Credits left. Buy Credits in the menu to carry on, or the session ends when they run out.",
        },
      ],
    });
  });

  test("the Host's page is told in the feed when the Group's Voices couldn't be loaded", () => {
    const told = next(hostInSession().place, { kind: "message_arrived", text: '{"kind": "voices_not_read"}' });

    expect(told.place).toMatchObject({ notes: [{ after: -1, text: expect.any(String) }] });
  });

  test("when the session ends, every page lets go of it and shows it has ended, offering the Host alone Start", () => {
    const recording = next(next(hostInSession().place, { kind: "record_tapped" }).place, {
      kind: "recorder_started",
      rate: 48000,
      at: 3,
    });
    const ended = '{"kind": "session_ended"}';

    const hosts = next(recording.place, { kind: "message_arrived", text: ended });
    const guests = next(readyToRecord().place, { kind: "message_arrived", text: ended });

    expect(hosts).toEqual({
      place: {
        kind: "session_ended",
        speaks: "eng_Latn",
        hosted: { receipt: null, unfolded: false },
        membership: null,
        notStarted: null,
      },
      effects: [
        { kind: "let_go", connection: "text" },
        { kind: "let_go", connection: "audio" },
        { kind: "ask_receipt", after: 0, within: 15, headers: { "Start-Mark": "host-mark-1" } },
      ],
    });
    expect(guests).toMatchObject({
      place: { kind: "session_ended", speaks: "kor_Hang", hosted: null },
      effects: [{ kind: "let_go", connection: "text" }],
    });
    expect(
      next(hosts.place, { kind: "start_tapped", signInMark: "sign-in-mark-1", group: trial, at: 0 }),
    ).toMatchObject({
      place: { kind: "starting" },
    });
  });
});

describe("Ended", () => {
  const ended = { kind: "message_arrived", text: '{"kind": "session_ended"}' } as const;

  // A Receipt as the Front desk hands it over, figure by figure, totalling `total` and leaving `after`.
  function receiptOf(total: string, after: string) {
    return {
      date: "Thu 18 Dec",
      computer: "L4 · $0.80/hour",
      start_up: "2 min",
      session: "74 min",
      computer_cost: "$1.01",
      tokens_in: "412,300 · $0.10/M",
      tokens_out: "82,900 · $0.50/M",
      translation_cost: "$0.83",
      total,
      credits_before: "$14.24",
      credits_after: after,
      out_of_credits: false,
    };
  }

  // The Front desk's answer that the Host is signed in, its Account holding `credits`, with `receipts`, newest first.
  function hostSignedIn(credits: string, receipts: readonly object[]) {
    return JSON.stringify({
      kind: "signed_in",
      mark: "sign-in-mark-1",
      name: "Enoch",
      credits,
      refundable: null,
      history: [],
      receipts,
      buy_offers: [],
    });
  }

  // The Front desk's answer to the Host's page asking for its ended session's Receipt: `receipt`, or none kept yet.
  function receiptAnswer(receipt: object | null) {
    return JSON.stringify(receipt === null ? { kind: "receipt_not_yet" } : { kind: "receipt_kept", receipt });
  }

  test("the Host's Ended asks for this session's Receipt until it is kept, then shows its cost, the Credits left, the Receipt folded, and Start another session", () => {
    const headers = { "Start-Mark": "host-mark-1" };
    const lastWeeks = receiptOf("$0.96", "$14.24");
    const ending = next(hostInSession().place, ended);
    // The Account's answer still holds only last week's Receipt: the Front desk keeps this one up to a minute later.
    const signIn = nextSignIn(signInOpened("sign-in-mark-1").signIn, {
      kind: "sign_in_answered",
      text: hostSignedIn("$14.24", [lastWeeks]),
      headers: asSam,
    }).signIn;
    const notYet = next(ending.place, { kind: "receipt_answered", text: receiptAnswer(null), headers });
    const unreached = next(notYet.place, { kind: "receipt_unreached", headers });
    const kept = next(unreached.place, {
      kind: "receipt_answered",
      text: receiptAnswer(receiptOf("$1.84", "$12.40")),
      headers,
    });
    assertEnded(ending.place);
    assertEnded(kept.place);

    expect(ending.effects).toContainEqual({ kind: "ask_receipt", after: 0, within: 15, headers });
    expect(notYet.effects).toEqual([{ kind: "ask_receipt", after: 2, within: 15, headers }]);
    expect(unreached.effects).toEqual([{ kind: "ask_receipt", after: 2, within: 15, headers }]);
    expect(kept.effects).toEqual([]);
    // Until the Front desk hands over this session's Receipt, none is shown, though the Account holds an older one.
    expect(signIn).toMatchObject({ receipts: [lastWeeks] });
    expect(endedShown(ending.place)).toEqual({
      kind: "host",
      title: "Session ended",
      receipt: null,
      start: "Start another session",
    });
    expect(endedShown(kept.place)).toEqual({
      kind: "host",
      title: "Session ended",
      receipt: {
        unfolded: false,
        cost: "$1.84",
        creditsLeft: "$12.40",
        lines: [
          { kind: "figure", label: "Date", value: "Thu 18 Dec" },
          { kind: "figure", label: "Computer", value: "L4 · $0.80/hour" },
          { kind: "figure", label: "Start-up", value: "2 min" },
          { kind: "figure", label: "Session", value: "74 min" },
          { kind: "figure", label: "Computer cost", value: "$1.01" },
          { kind: "figure", label: "Tokens in", value: "412,300 · $0.10/M" },
          { kind: "figure", label: "Tokens out", value: "82,900 · $0.50/M" },
          { kind: "figure", label: "Translation cost", value: "$0.83" },
          { kind: "total", label: "Total", value: "$1.84" },
          { kind: "figure", label: "Credits before", value: "$14.24" },
          { kind: "figure", label: "Credits after", value: "$12.40" },
        ],
      },
      start: "Start another session",
    });
    const unfolded = next(kept.place, { kind: "receipt_tapped" }).place;
    const folded = next(unfolded, { kind: "receipt_tapped" }).place;
    assertEnded(unfolded);
    assertEnded(folded);
    expect(endedShown(unfolded)).toMatchObject({ receipt: { unfolded: true } });
    expect(endedShown(folded)).toMatchObject({ receipt: { unfolded: false } });
    // Start another session starts at once, for the Group Start holds, and an answer arriving after asks no more.
    const another = next(kept.place, { kind: "start_tapped", signInMark: "sign-in-mark-1", group: trial, at: 0 });
    expect(another).toEqual({
      place: { kind: "starting", speaks: "eng_Latn", pace: { since: 0, expectedSeconds: 180 } },
      effects: [
        { kind: "keep_start", kept: JSON.stringify({ group: trial, speaks: "eng_Latn" }) },
        { kind: "start_session", after: 0, within: 120, headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "trial" } },
      ],
    });
    expect(next(another.place, { kind: "receipt_answered", text: receiptAnswer(null), headers }).effects).toEqual([]);
  });

  test("a Receipt of a session ended as the Host's Credits ran out says so last", () => {
    const place = next(next(hostInSession().place, ended).place, {
      kind: "receipt_answered",
      text: receiptAnswer({ ...receiptOf("$0.20", "$0.00"), out_of_credits: true }),
      headers: { "Start-Mark": "host-mark-1" },
    }).place;
    assertEnded(place);
    const shown = endedShown(place);

    expect(shown.kind === "host" ? shown.receipt?.lines.at(-1) : undefined).toEqual({
      kind: "note",
      label: "Ended because your Credits ran out",
    });
  });

  test("a Guest's Ended offers Become a member, which the Front desk grants for half an hour after the end", () => {
    const place = next(readyToRecord().place, ended).place;
    assertEnded(place);
    const tapped = next(place, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });
    const became = next(tapped.place, {
      kind: "membership_answered",
      text: '{"kind": "became_a_member", "group": "group-2", "name": "Book club"}',
      headers: askedToJoin.headers,
    });
    const why = "Only someone in a session, or just after it ends, can join its Group.";
    const tooLate = next(tapped.place, {
      kind: "membership_answered",
      text: JSON.stringify({ kind: "membership_refused", why }),
      headers: askedToJoin.headers,
    });

    expect(endedShown(place)).toEqual({
      kind: "guest",
      title: "Session ended",
      line: null,
      becomeMember: true,
    });
    expect(tapped.effects).toEqual([
      {
        kind: "ask_membership",
        after: 0,
        within: 15,
        headers: {
          "Sign-In-Mark": "sign-in-mark-2",
          "Session-Address": "https://session.voicewell.test",
          Invite: "invite-1",
        },
      },
    ]);
    assertEnded(became.place);
    expect(membershipShown(became.place)).toEqual({
      kind: "member",
      text: "You're a Member of Book club. It's on your Start now.",
    });
    expect(endedShown(became.place)).toMatchObject({ becomeMember: false });
    // Later, Ended says calmly why not, and still offers it.
    assertEnded(tooLate.place);
    expect(membershipShown(tooLate.place)).toEqual({ kind: "refused", text: why });
    expect(endedShown(tooLate.place)).toMatchObject({ becomeMember: true });
  });

  test("a Guest who became a Member in the session isn't offered Become a member on Ended", () => {
    const tapped = next(readyToRecord().place, { kind: "become_member_tapped", signInMark: "sign-in-mark-2" });
    const member = next(tapped.place, {
      kind: "membership_answered",
      text: '{"kind": "became_a_member", "group": "group-2", "name": "Book club"}',
      headers: askedToJoin.headers,
    });

    const place = next(member.place, ended).place;
    assertEnded(place);

    expect(endedShown(place)).toEqual({
      kind: "guest",
      title: "Session ended",
      line: null,
      becomeMember: false,
    });
  });
});

describe("Start", () => {
  // What the phone kept from the last start: the Book club Group, speaking Korean.
  const keptStart = JSON.stringify({ group: { id: "group-2", name: "Book club" }, speaks: "kor_Hang" });
  const accountAnswer =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$5.25", "refundable": null, "history": [], ' +
    '"receipts": [], "buy_offers": []}';

  // The page's sign-in, opened keeping the sign-in mark and `kept`, told it is signed in.
  function signedInKeeping(kept: string | null) {
    return nextSignIn(signInOpened("sign-in-mark-1", kept).signIn, {
      kind: "sign_in_answered",
      text: accountAnswer,
      headers: asSam,
    });
  }

  test("a returning Host starts with one tap for the remembered Group and My language", () => {
    const page = opened(frontDesk, ["en-GB"], null, keptStart);
    const signIn = signedInKeeping(keptStart);

    const started = next(page.place, startTapped(signIn.signIn, 0));

    expect(startShown(onStart(page.place), signIn.signIn)).toEqual({
      kind: "signed_in",
      title: "New session",
      problem: null,
      group: "Book club",
      speaks: "한국어",
      start: "Start session",
    });
    expect(started).toEqual({
      place: { kind: "starting", speaks: "kor_Hang", pace: { since: 0, expectedSeconds: 180 } },
      effects: [
        { kind: "keep_start", kept: keptStart },
        {
          kind: "start_session",
          after: 0,
          within: 120,
          headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "group-2" },
        },
      ],
    });
  });

  test("choosing another Group from the Group row starts the session for it", () => {
    const signIn = signedInKeeping(keptStart);
    const page = opened(frontDesk, ["en-GB"], null, keptStart);

    const listed = nextSignIn(signIn.signIn, {
      kind: "groups_answered",
      text: JSON.stringify(ownersGroups),
      headers: asSam,
    });
    const tapped = nextSignIn(listed.signIn, { kind: "group_row_tapped" });
    const chosen = nextSignIn(tapped.signIn, { kind: "group_chosen", group: trial });

    expect(signIn.effects).toContainEqual({
      kind: "ask_groups",
      ask: "groups",
      after: 0,
      within: 15,
      headers: { "Sign-In-Mark": "sign-in-mark-1" },
    });
    expect(tapped.effects).toEqual([
      { kind: "ask_groups", ask: "groups", after: 0, within: 15, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
    expect(groupChoice(listed.signIn)).toEqual([
      { id: "trial", name: "Trial", chosen: false },
      { id: "group-2", name: "Book club", chosen: true },
    ]);
    expect(startShown(onStart(page.place), chosen.signIn)).toMatchObject({ group: "Trial" });
    expect(next(page.place, startTapped(chosen.signIn, 0)).effects).toContainEqual({
      kind: "start_session",
      after: 0,
      within: 120,
      headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "trial" },
    });
  });

  test("a Host with no Group makes one from the Group row, named in any script, and starts the session for it", () => {
    const signIn = signedInKeeping(null);
    const none = nextSignIn(signIn.signIn, {
      kind: "groups_answered",
      text: '{"kind": "groups", "ids": [], "names": []}',
      headers: asSam,
    });
    const page = opened(frontDesk, ["en-GB"]);

    const blank = nextSignIn(none.signIn, { kind: "group_named", name: "   " });
    const named = nextSignIn(none.signIn, { kind: "group_named", name: " 독서 모임 " });
    const made = nextSignIn(named.signIn, {
      kind: "group_made_answered",
      text: '{"kind": "group_made", "group": "group-3", "name": "독서 모임"}',
      headers: asSam,
    });

    expect(startShown(onStart(page.place), none.signIn)).toMatchObject({
      group: "None",
      problem: "Make a Group first, from the Group row.",
    });
    // With no Group to choose, the Group row's pop-up is the New Group form from the start.
    expect(popUpOpenAt(page.place, none.signIn, "group")).toBe("new_group");
    expect(next(page.place, startTapped(none.signIn, 0))).toEqual({
      place: {
        kind: "start",
        speaks: "eng_Latn",
        problem: { kind: "missing" },
      },
      effects: [],
    });
    expect(blank.effects).toEqual([]);
    expect(named.effects).toEqual([
      {
        kind: "ask_groups",
        ask: "make_group",
        after: 0,
        within: 15,
        headers: { "Sign-In-Mark": "sign-in-mark-1", "Group-Name": "%EB%8F%85%EC%84%9C%20%EB%AA%A8%EC%9E%84" },
      },
    ]);
    expect(startShown(onStart(page.place), made.signIn)).toMatchObject({ group: "독서 모임" });
    expect(next(page.place, startTapped(made.signIn, 0)).effects).toContainEqual({
      kind: "start_session",
      after: 0,
      within: 120,
      headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "group-3" },
    });
  });

  test("a remembered Group the Account no longer has gives way to its first; and Groups not reached say so on Start", () => {
    const gone = JSON.stringify({ group: { id: "gone", name: "Gone" }, speaks: "eng_Latn" });
    const signIn = signedInKeeping(gone);
    const page = opened(frontDesk, ["en-GB"], null, gone);

    const listed = nextSignIn(signIn.signIn, {
      kind: "groups_answered",
      text: JSON.stringify(ownersGroups),
      headers: asSam,
    });
    const unreadable = nextSignIn(signIn.signIn, {
      kind: "groups_answered",
      text: "<html>Bad Gateway</html>",
      headers: asSam,
    });
    const unreached = nextSignIn(signIn.signIn, { kind: "groups_unreached", headers: asSam });

    expect(startShown(onStart(page.place), signIn.signIn)).toMatchObject({ group: "Gone" });
    expect(startShown(onStart(page.place), listed.signIn)).toMatchObject({ group: "Trial" });
    // Asked again by itself until the Groups are known, when the note goes; then only as the Group row is tapped.
    for (const step of [unreadable, unreached]) {
      expect(startShown(onStart(page.place), step.signIn)).toMatchObject({
        problem: "Voicewell can't be reached. Trying again.",
      });
      expect(step.effects).toEqual([{ kind: "ask_due_in", seconds: 2, ask: "groups" }]);
    }
    expect(startShown(onStart(page.place), listed.signIn)).toMatchObject({ problem: null });
    const listedOnce = nextSignIn(listed.signIn, { kind: "groups_unreached", headers: asSam });
    expect(listedOnce).toEqual({ signIn: listed.signIn, effects: [] });
    const notMade = nextSignIn(listed.signIn, { kind: "group_made_unreached", headers: asSam });
    expect(startShown(onStart(page.place), notMade.signIn)).toMatchObject({
      problem: "Voicewell couldn't be reached. Please try again.",
    });
  });

  test("each reminder on Start goes once it isn't true: signing in, the Groups loading, a first Group, My language", () => {
    const noGroups = '{"kind": "groups", "ids": [], "names": []}';
    const reminder = (place: Place, signIn: SignIn) => startShown(onStart(place), signIn)?.problem;
    // Start session tapped on `place` signed in as `signIn`, which lacks something to start with.
    const tappedOn = (place: Place, signIn: SignIn) => next(place, startTapped(signIn, 0)).place;
    const start = opened(frontDesk, ["en-GB"]).place;
    const loading = signedInKeeping(null).signIn;
    const grouped = nextSignIn(loading, {
      kind: "groups_answered",
      text: JSON.stringify(ownersGroups),
      headers: asSam,
    }).signIn;
    const groupless = nextSignIn(loading, { kind: "groups_answered", text: noGroups, headers: asSam }).signIn;
    const made = nextSignIn(groupless, {
      kind: "group_made_answered",
      text: '{"kind": "group_made", "group": "group-3", "name": "Choir"}',
      headers: asSam,
    }).signIn;

    const whileSignedOut = tappedOn(start, signedOut);
    expect(reminder(whileSignedOut, signedOut)).toBe("Sign in with Google to start a session.");
    expect(reminder(whileSignedOut, grouped)).toBeNull();

    const whileLoading = tappedOn(start, loading);
    expect(reminder(whileLoading, loading)).toBe("Finding your Groups");
    expect(reminder(whileLoading, grouped)).toBeNull();

    const withNoGroup = tappedOn(start, groupless);
    expect(reminder(withNoGroup, groupless)).toBe("Make a Group first, from the Group row.");
    expect(reminder(withNoGroup, made)).toBeNull();

    const withNoLanguage = tappedOn(opened(frontDesk, ["xx-XX"]).place, grouped);
    expect(reminder(withNoLanguage, grouped)).toBe("Choose My language first.");
    const chosen = next(withNoLanguage, { kind: "speaks_chosen", language: "eng_Latn" }).place;
    expect(reminder(chosen, grouped)).toBeNull();
  });

  test("why a session couldn't start goes as the person signs out, so whoever signs in next isn't told it", () => {
    const refused = next(hostStarting().place, {
      kind: "front_desk_answered",
      text: '{"kind": "start_failed", "why": "Sign in with Google to start a session."}',
    }).place;

    const signedInAgain = next(refused, { kind: "signed_out" }).place;

    expect(startShown(onStart(signedInAgain), signedInKeeping(keptStart).signIn)).toMatchObject({ problem: null });
  });

  test("a Group just made stays when Groups asked for before it was made are answered late, or never", () => {
    const start = opened(frontDesk, ["en-GB"]).place;
    const noGroups = {
      kind: "groups_answered",
      text: '{"kind": "groups", "ids": [], "names": []}',
      headers: asSam,
    } as const;
    const groupless = nextSignIn(signedInKeeping(null).signIn, noGroups).signIn;
    const asked = nextSignIn(groupless, { kind: "group_row_tapped" }).signIn;
    const made = nextSignIn(asked, {
      kind: "group_made_answered",
      text: '{"kind": "group_made", "group": "group-3", "name": "Choir"}',
      headers: asSam,
    }).signIn;

    const late = nextSignIn(made, noGroups).signIn;
    const never = nextSignIn(made, { kind: "groups_unreached", headers: asSam }).signIn;

    for (const signIn of [late, never]) {
      expect(startShown(onStart(start), signIn)).toMatchObject({ group: "Choir", problem: null });
      expect(groupChoice(signIn)).toEqual([{ id: "group-3", name: "Choir", chosen: true }]);
    }
  });

  test("a start that couldn't start shows its reason on Start and offers Start session, which starts again", () => {
    const signIn = signedInKeeping(keptStart).signIn;
    const steps = [
      progressed(hostStartingUp().place, { kind: "start_failed", why: "The GPU didn't get ready in 10 minutes." }),
      next(hostStarting().place, {
        kind: "front_desk_answered",
        text: '{"kind": "start_failed", "why": "Starting a session needs $0.14 of Credits. You have $0.00."}',
      }),
      next(hostStarting().place, { kind: "front_desk_answered", text: '{"kind": "all_rooms_busy"}' }),
      next(hostStarting().place, { kind: "front_desk_unreached" }),
    ];

    expect(steps.map((step) => startShown(onStart(step.place), signIn))).toEqual(
      [
        "The GPU didn't get ready in 10 minutes.",
        "Starting a session needs $0.14 of Credits. You have $0.00.",
        "Every computer is busy. Try again in a few minutes.",
        "Voicewell couldn't be reached. Please try again.",
      ].map((problem) => ({
        kind: "signed_in",
        title: "New session",
        problem,
        group: "Book club",
        speaks: "English",
        start: "Start session",
      })),
    );
    for (const { place } of steps) {
      expect(next(place, startTapped(signIn, 0)).effects).toContainEqual({
        kind: "start_session",
        after: 0,
        within: 120,
        headers: { "Sign-In-Mark": "sign-in-mark-1", Group: "group-2" },
      });
    }
  });

  test("a link that doesn't let in shows its reason in the session's feed, not on Start", () => {
    const notLetIn = next(guestJoining().place, {
      kind: "connection_closed",
      connection: "text",
      closed: "NOT_LET_IN",
    });

    expect(notLetIn.effects).toEqual([{ kind: "let_go", connection: "text" }]);
    expect(lostShown(onLost(notLetIn.place))).toEqual({
      feed: null,
      line: "The session didn't let this phone in. Check you have the latest Invite link.",
      back: "Try again",
    });
  });

  test("a page the session stops letting in keeps its feed, says so at its end, and Try again asks the Front desk again", () => {
    const shown = next(readyToRecord().place, { kind: "message_arrived", text: bubbleSent(0, "좋은 아침") }).place;

    const lost = next(shown, { kind: "connection_closed", connection: "text", closed: "NOT_LET_IN" });
    const again = next(lost.place, { kind: "back_in_tapped" });
    const backIn = progressed(again.place, guestsWayIn);
    const hostLost = next(hostInSession().place, {
      kind: "connection_closed",
      connection: "text",
      closed: "NOT_LET_IN",
    });

    // The Host never used an Invite link, so isn't told to check one.
    expect(lostShown(onLost(hostLost.place)).line).toBe("The session didn't let this phone back in.");
    const lostFeed = lostShown(onLost(lost.place)).feed;
    expect(lostFeed === null ? [] : feedOf(lostFeed)).toEqual(["좋은 아침"]);
    expect(again.effects).toContainEqual({
      kind: "ask_progress",
      after: 0,
      within: 15,
      headers: { "Start-Mark": "guest-mark-1" },
    });
    expect(backIn.effects).toEqual([
      {
        kind: "connect",
        connection: "text",
        within: 15,
        address: "wss://session.voicewell.test/phone?invite=invite-1",
      },
    ]);
    expect(inviteShown(backIn.place, frontDesk)).toBe(inviteLink);
  });

  test("signed out, Start offers only Continue with Google, under one line saying what Voicewell does", () => {
    const signIn = nextSignIn(signInOpened(null).signIn, {
      kind: "sign_in_answered",
      text: '{"kind": "signed_out", "google_client_id": "client-1"}',
      headers: asNobody,
    }).signIn;

    expect(startShown(onStart(opened(frontDesk, ["en-GB"]).place), signIn)).toEqual({
      kind: "signed_out",
      title: "Voicewell",
      line: "Live captions for everyone in the room, each in their own language.",
      googleClientId: "client-1",
      problem: null,
    });
    expect(startShown(onStart(opened(frontDesk, ["en-GB"]).place), signInOpened(null).signIn)).toBeNull();
  });
});

describe("Signing in", () => {
  const signedOut = '{"kind": "signed_out", "google_client_id": "client-1"}';
  const signedIn =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$5.25", "refundable": null, "history": ' +
    '["1 Jan 2026: a Gift of $0.25, a little more", "1 Jan 2026: a Gift of $5.00, for testing"], "receipts": ' +
    `[${JSON.stringify(aReceipt)}], "buy_offers": []}`;
  const shownSignedIn = {
    kind: "signed_in",
    name: "Sam",
    credits: "$5.25",
    history: ["1 Jan 2026: a Gift of $0.25, a little more", "1 Jan 2026: a Gift of $5.00, for testing"],
    receipts: [aReceipt],
    buys: [],
    buyNote: null,
    deleteNote: null,
  };
  // The sign-in of a page that opened keeping no sign-in mark, told it is signed out.
  function offeredGoogle(): SignIn {
    return nextSignIn(signInOpened(null).signIn, { kind: "sign_in_answered", text: signedOut, headers: asNobody })
      .signIn;
  }

  test("a page opening signed out asks the Front desk and offers Google's sign-in button", () => {
    const opening = signInOpened(null);
    const told = nextSignIn(opening.signIn, { kind: "sign_in_answered", text: signedOut, headers: asNobody });

    expect(opening.effects).toContainEqual({
      kind: "ask_front_desk",
      ask: "account",
      after: 0,
      within: 15,
      headers: {},
    });
    expect(signInShown(opening.signIn)).toBeNull();
    expect(told.effects).toEqual([{ kind: "keep_sign_in", mark: null }]);
    expect(signInShown(told.signIn)).toEqual({ kind: "google_button", googleClientId: "client-1" });
  });

  test("signing in with Google keeps the sign-in mark, so the page stays signed in after a reload, showing its Credits and their history", () => {
    const google = nextSignIn(offeredGoogle(), { kind: "google_signed_in", idToken: "id-token-1" });
    const told = nextSignIn(google.signIn, {
      kind: "sign_in_answered",
      text: signedIn,
      headers: { "Google-Id-Token": "id-token-1" },
    });
    const reloaded = signInOpened("sign-in-mark-1");
    const toldAfterReload = nextSignIn(reloaded.signIn, { kind: "sign_in_answered", text: signedIn, headers: asSam });

    expect(google.effects).toContainEqual({
      kind: "ask_front_desk",
      ask: "sign_in",
      after: 0,
      within: 15,
      headers: { "Google-Id-Token": "id-token-1" },
    });
    expect(told.effects).toEqual([
      { kind: "keep_sign_in", mark: "sign-in-mark-1" },
      { kind: "ask_groups", ask: "groups", after: 0, within: 15, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
    expect(signInShown(told.signIn)).toEqual(shownSignedIn);
    expect(reloaded.effects).toContainEqual(asking("ask_front_desk", asSam, { ask: "account" }));
    expect(signInShown(toldAfterReload.signIn)).toEqual(shownSignedIn);
  });

  test("signing out signs the page out at once, and offers Google's sign-in button again though the sign-out fails", () => {
    const signedInPage = signInOpened("sign-in-mark-1");
    const held = nextSignIn(signedInPage.signIn, { kind: "sign_in_answered", text: signedIn, headers: asSam });

    const out = nextSignIn(held.signIn, { kind: "sign_out_tapped" });
    const failed = nextSignIn(out.signIn, { kind: "sign_out_unreached", headers: asSam });
    const told = nextSignIn(failed.signIn, { kind: "sign_in_answered", text: signedOut, headers: asNobody });

    expect(out.effects).toContainEqual({ kind: "keep_sign_in", mark: null });
    // Whether it is signed in is asked with no sign-in at all.
    expect(out.effects).toContainEqual(asking("ask_front_desk", asNobody, { ask: "account" }));
    expect(startTapped(out.signIn, 0)).toMatchObject({ signInMark: null });
    expect(signInShown(told.signIn)).toEqual({ kind: "google_button", googleClientId: "client-1" });
  });

  test("a sign-out that fails is tried again until the Front desk confirms it, after the page is reopened too", () => {
    const signingOut = asking("ask_sign_out", asSam);
    const tryingAgain = asking("ask_sign_out", asSam, { after: 2 });

    const out = nextSignIn(signedInAsSam, { kind: "sign_out_tapped" });
    const reopened = signInOpened(null, null, ["sign-in-mark-1"]);

    expect(out.effects).toContainEqual({ kind: "keep_old_sign_in", mark: "sign-in-mark-1" });
    for (const step of [out, reopened]) {
      expect(step.effects).toContainEqual(signingOut);
      const unreached = nextSignIn(step.signIn, { kind: "sign_out_unreached", headers: asSam });
      const unreadable = nextSignIn(unreached.signIn, {
        kind: "sign_out_answered",
        text: "<html>Bad Gateway</html>",
        headers: asSam,
      });
      const confirmed = nextSignIn(unreadable.signIn, { kind: "sign_out_answered", text: signedOut, headers: asSam });
      expect(unreached).toEqual({ signIn: step.signIn, effects: [tryingAgain] });
      expect(unreadable).toEqual({ signIn: step.signIn, effects: [tryingAgain] });
      expect(confirmed).toEqual({
        signIn: step.signIn,
        effects: [{ kind: "forget_old_sign_in", mark: "sign-in-mark-1" }],
      });
    }
  });

  test("what the page was yet to ask when signed out of is asked with the old sign-in no more", () => {
    const out = nextSignIn(signedInAsSam, { kind: "sign_out_tapped" });

    for (const ask of ["account", "groups"] as const) {
      expect(nextSignIn(signedInAsSam, { kind: "ask_due", ask }).effects).toMatchObject([{ headers: asSam }]);
      expect(nextSignIn(out.signIn, { kind: "ask_due", ask })).toEqual({ signIn: out.signIn, effects: [] });
    }
  });

  test("a late answer to a request made with the old sign-in changes nothing, signed out or signed in again", () => {
    const out = nextSignIn(signedInAsSam, { kind: "sign_out_tapped" });
    const offered = nextSignIn(out.signIn, { kind: "sign_in_answered", text: signedOut, headers: {} });
    const google = nextSignIn(offered.signIn, { kind: "google_signed_in", idToken: "id-token-2" });
    const backIn = nextSignIn(google.signIn, {
      kind: "sign_in_answered",
      text: signedIn.replace("sign-in-mark-1", "sign-in-mark-2"),
      headers: { "Google-Id-Token": "id-token-2" },
    });

    for (const { signIn } of [out, offered, google, backIn]) {
      for (const late of [
        { kind: "sign_in_answered", text: signedOut, headers: asSam },
        { kind: "sign_in_answered", text: signedIn, headers: asSam },
        { kind: "sign_in_unreached", headers: asSam },
        {
          kind: "buy_answered",
          text: '{"kind": "checkout_opened", "address": "https://checkout.stripe.test/1"}',
          headers: asSam,
        },
        { kind: "buy_unreached", headers: asSam },
        { kind: "refund_answered", text: '{"kind": "refund_held"}', headers: asSam },
        { kind: "refund_unreached", headers: asSam },
        { kind: "delete_account_answered", text: '{"kind": "account_deleted"}', headers: asSam },
        { kind: "delete_account_unreached", headers: asSam },
        { kind: "groups_answered", text: JSON.stringify(ownersGroups), headers: asSam },
        {
          kind: "group_made_answered",
          text: '{"kind": "group_made", "group": "group-3", "name": "Choir"}',
          headers: asSam,
        },
        { kind: "groups_unreached", headers: asSam },
        { kind: "group_made_unreached", headers: asSam },
      ] as const) {
        expect(nextSignIn(signIn, { ...late, headers: asSam })).toEqual({ signIn, effects: [] });
      }
    }
  });

  test("when the Front desk can't be reached, the page asks whether it is signed in again in 2 seconds", () => {
    const unreached = nextSignIn(signInOpened("sign-in-mark-1").signIn, { kind: "sign_in_unreached", headers: asSam });
    const unreadable = nextSignIn(unreached.signIn, {
      kind: "sign_in_answered",
      text: "<html>Bad Gateway</html>",
      headers: asSam,
    });

    for (const step of [unreached, unreadable]) {
      expect(step.effects).toEqual([
        { kind: "ask_front_desk", ask: "account", after: 2, within: 15, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
      ]);
    }
  });

  test("once a session ends, the page asks for its Account now and again after its GPU's last minute is charged, to show its Receipt", () => {
    const signedInPage = nextSignIn(signInOpened("sign-in-mark-1").signIn, {
      kind: "sign_in_answered",
      text: signedIn,
      headers: asSam,
    });

    const ended = nextSignIn(signedInPage.signIn, { kind: "session_ended" });
    const unreached = nextSignIn(ended.signIn, { kind: "sign_in_unreached", headers: asSam });
    const whileSignedOut = nextSignIn(offeredGoogle(), { kind: "session_ended" });

    expect(ended.effects).toEqual([
      { kind: "ask_front_desk", ask: "account", after: 0, within: 15, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
      { kind: "ask_due_in", seconds: 75, ask: "account" },
    ]);
    // Receipts not reached stay as last shown.
    expect(unreached.effects).toEqual([]);
    expect(signInShown(unreached.signIn)).toEqual(signInShown(signedInPage.signIn));
    expect(whileSignedOut.effects).toEqual([]);
  });
});

describe("Recording", () => {
  test("the session is told the Phone's own rate and clock before any audio, and each stretch heard is numbered on from the tap", () => {
    const tapped = next(readyToRecord().place, { kind: "record_tapped" });

    const started = next(tapped.place, { kind: "recorder_started", rate: 44100, at: 12.5 });
    const first = next(started.place, { kind: "mic_heard", samples: Float32Array.of(0.5, 0, -0.25) });
    const second = next(first.place, { kind: "mic_heard", samples: Float32Array.of(0, 0.25) });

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
    const ann = next(readyToRecord().place, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 0, "translated": ["좋은"], "spoken": [], "heard": ["good"], "speaking": false, "not_translated": false}',
    });
    const bob = next(ann.place, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 1, "voice": 2, "translated": ["네"], "spoken": [], "heard": ["yes"], "speaking": false, "not_translated": false}',
    });
    const grown = next(bob.place, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": ["좋은", "아침입니다"], "spoken": [], "heard": ["good", "morning"], "speaking": false, "not_translated": false}',
    });
    const ended = next(grown.place, { kind: "message_arrived", text: '{"kind": "bubble_ended", "id": 0}' });

    expect(bubblesOn(ann.place)).toEqual([[0, "좋은", ""]]);
    expect(bubblesOn(grown.place)).toEqual([
      [1, "좋은 아침입니다", ""],
      [2, "네", ""],
    ]);
    expect(bubblesOn(ended.place)).toEqual([[2, "네", ""]]);
    expect([ann, bob, grown, ended].map((step) => step.effects)).toEqual([[], [], [], []]);
  });

  test("after a correction only the words it changed show as just corrected, and plain again once their time is over", () => {
    const shown = told(readyToRecord().place, [bubbleOf(0, 1, ["좋은", "아침"], ["입니다"])]);
    // Voice 2's line is moved to Voice 1, so the session sends Bubble 0 again, made one with it, then the correction.
    const corrected = told(shown.place, [
      { kind: "voice_changed", was: 2, voice: 1, lines: [3] },
      bubbleOf(0, 1, ["좋은", "저녁", "아침"], ["입니다", "네"]),
      { kind: "corrected", lines: [3], bubbles: [0] },
    ]);
    assertInSession(corrected.place);
    const over = next(corrected.place, { kind: "just_corrected_over", correction: corrected.place.corrections });

    assertInSession(shown.place);
    assertInSession(over.place);
    expect(bubbleLook(shown.place, shown.place.bubbles[0]!)).toEqual({ kind: "plain" });
    // "저녁" among its translated words and "네" among its Partial words are new.
    expect(bubbleLook(corrected.place, corrected.place.bubbles[0]!)).toEqual({
      kind: "words_corrected",
      translated: [1],
      spoken: [1],
    });
    expect(corrected.effects).toEqual([{ kind: "just_corrected_for", seconds: 2, correction: 1 }]);
    expect(bubbleLook(over.place, over.place.bubbles[0]!)).toEqual({ kind: "plain" });
  });

  test("a word a correction changed stops showing as just corrected once other words take its place", () => {
    const shown = told(readyToRecord().place, [bubbleOf(0, 1, ["좋은", "아침"], ["입니다"])]);
    const corrected = told(shown.place, [
      { kind: "voice_changed", was: 2, voice: 1, lines: [3] },
      bubbleOf(0, 1, ["좋은", "저녁", "아침"], ["입니다", "네"]),
      { kind: "corrected", lines: [3], bubbles: [0] },
    ]);
    // Its Partial words' translation arrives while the correction still shows.
    const translated = told(corrected.place, [bubbleOf(0, 1, ["좋은", "저녁", "아침", "이에요", "예"])]);

    assertInSession(translated.place);
    expect(bubbleLook(translated.place, translated.place.bubbles[0]!)).toEqual({
      kind: "words_corrected",
      translated: [1],
      spoken: [],
    });
  });

  test("a voice change that ended in no correction leaves nothing to mark at the next correction", () => {
    const shown = told(readyToRecord().place, [bubbleOf(0, 1, ["좋은"])]);
    // Voice 2 is merged into Voice 1 with no line or Bubble of its own, so no correction is sent.
    const merged = told(shown.place, [{ kind: "voice_changed", was: 2, voice: 1, lines: [] }]);
    const grown = told(merged.place, [bubbleOf(0, 1, ["좋은", "아침"])]);
    const corrected = told(grown.place, [
      { kind: "voice_changed", was: 3, voice: 1, lines: [4] },
      bubbleOf(0, 1, ["좋은", "아침", "네"]),
      { kind: "corrected", lines: [4], bubbles: [0] },
    ]);

    assertInSession(corrected.place);
    expect(bubbleLook(corrected.place, corrected.place.bubbles[0]!)).toEqual({
      kind: "words_corrected",
      translated: [2],
      spoken: [],
    });
  });

  test("a Bubble a correction moved to another Voice shows its Voice name as just corrected, not its words", () => {
    const shown = told(readyToRecord().place, [bubbleOf(0, 1, ["좋은"]), bubbleOf(1, 2, ["네", "맞아요"])]);
    // Voice 2's lines are moved to Voice 3, so the session sends Bubble 1 again as Voice 3's, then the correction.
    const corrected = told(shown.place, [
      { kind: "voice_changed", was: 2, voice: 3, lines: [1] },
      bubbleOf(1, 3, ["네", "맞아요"]),
      { kind: "corrected", lines: [1], bubbles: [] },
    ]);

    const place = corrected.place;
    assertInSession(place);
    expect(place.bubbles.map((bubble) => bubbleLook(place, bubble))).toEqual([
      { kind: "plain" },
      { kind: "voice_corrected" },
    ]);
  });

  test("a Bubble shows the Speaking cue while more of its words may show, and none once they won't", () => {
    const speaking = next(readyToRecord().place, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 1, "translated": [], "spoken": [], "heard": ["good"], "speaking": true, "not_translated": false}',
    });
    const done = next(speaking.place, { kind: "message_arrived", text: bubbleSent(0, "좋은") });

    assertInSession(speaking.place);
    assertInSession(done.place);
    expect(speakingCue(speaking.place.bubbles[0]!)).toBe("• • •");
    expect(speakingCue(done.place.bubbles[0]!)).toBeNull();
  });
  test("a Bubble shows each word kind as its own kind: its Final words plain, then its Partial words marked", () => {
    const live = next(readyToRecord().place, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 0, "voice": 0, "translated": ["좋은"], "spoken": ["아침"], "heard": [], "speaking": false, "not_translated": false}',
    });
    const saved = next(live.place, { kind: "message_arrived", text: bubbleSent(0, "좋은 아침") });

    assertInSession(live.place);
    assertInSession(saved.place);
    expect(wordsShown(live.place.bubbles[0]!)).toEqual([
      { kind: "final", words: ["좋은"] },
      { kind: "partial", words: ["아침"] },
    ]);
    expect(wordsShown(saved.place.bubbles[0]!)).toEqual([{ kind: "final", words: ["좋은 아침"] }]);
  });

  test("each Voice keeps one of six Speaker colours, reused from the seventh, the same for each of its Bubbles, and a line with no voice has none", () => {
    let place = readyToRecord().place;
    for (const [id, voice] of [
      [0, 1],
      [1, 2],
      [2, 6],
      [3, 7],
      [4, 2],
      [5, 0],
    ]) {
      place = next(place, {
        kind: "message_arrived",
        text: JSON.stringify({ ...JSON.parse(bubbleSent(id as number, "네")), voice }),
      }).place;
    }

    assertInSession(place);
    expect(place.bubbles.map((bubble) => speakerColour(bubble.voice))).toEqual([1, 2, 6, 1, 2, null]);
  });
});

describe("Runs of Bubbles", () => {
  test("only the first Bubble of a Voice's run shows the circle and name, and a note between Bubbles starts a new run", () => {
    const shown = told(readyToRecord().place, [
      bubbleOf(0, 1, ["네"]),
      bubbleOf(1, 1, ["좋아요"]),
      bubbleOf(2, 2, ["음"]),
      bubbleOf(3, 1, ["그래"]),
      bubbleOf(4, 1, ["가자"]),
      { kind: "voices_not_read" },
      bubbleOf(5, 1, ["또"]),
    ]);
    assertInSession(shown.place);

    expect(
      feedShown(shown.place).map((item) =>
        item.kind === "note" ? "note" : `${text(item.bubble.translated)} ${item.opensRun ? "circle" : "-"}`,
      ),
    ).toEqual(["네 circle", "좋아요 -", "음 circle", "그래 circle", "가자 -", "note", "또 circle"]);
  });
});

describe("The round mark beside each Bubble", () => {
  // The round mark beside each Bubble `place` shows, in order: its Voice name's first letter, else its kind.
  function marksOn(place: Place) {
    assertInSession(place);
    return place.bubbles.map((bubble) => {
      const mark = voiceMark(place, bubble.voice);
      return mark.kind === "letter" ? mark.letter : mark.kind;
    });
  }

  test("a Bubble's mark is its Voice name's first letter, or marked unnamed while its Voice has no name, and a line with no voice shows a person", () => {
    const shown = told(readyToRecord().place, [
      bubbleOf(0, 1, ["네"]),
      bubbleOf(1, 2, ["좋아요"]),
      bubbleOf(2, 0, ["음"]),
    ]);

    const named = told(shown.place, [
      { kind: "voice_named", voice: 1, name: "mina" },
      { kind: "voice_named", voice: 2, name: "Ōta" },
    ]);

    expect(marksOn(shown.place)).toEqual(["unnamed", "unnamed", "person"]);
    expect(marksOn(named.place)).toEqual(["M", "Ō", "person"]);
    assertInSession(shown.place);
    assertInSession(named.place);
    expect([circleLabel(shown.place, 1), circleLabel(named.place, 1)]).toEqual(["Name Voice 1", "Rename mina"]);
  });
});

describe("An empty session", () => {
  test("the Host and a Guest in a session with no Bubbles both see the listening line, and no Invite card", () => {
    const guest = readyToRecord().place;
    const host = hostInSession().place;
    const spoken = next(guest, { kind: "message_arrived", text: bubbleSent(0, "네") }).place;
    assertInSession(guest);
    assertInSession(host);
    assertInSession(spoken);

    expect(listeningLine(guest)).toBe("Listening. Captions show here as people speak.");
    expect(listeningLine(host)).toBe("Listening. Captions show here as people speak.");
    expect(listeningLine(spoken)).toBeNull();
  });
});

describe("Saying My language", () => {
  test("changing My language from the menu tells the session, shows in the menu, and keeps the Bubbles shown as they were", () => {
    const shown = next(readyToRecord().place, { kind: "message_arrived", text: bubbleSent(0, "좋은 아침") });
    const choosing = menuAfter({ kind: "menu_row_tapped", row: "my_language" });
    const chosen = nextPopUp(choosing.popUp, { kind: "language_chosen", language: "eng_Latn" });

    const changed = next(shown.place, chosen.happening ?? { kind: "join_tapped" });

    expect(choosing.popUp).toBe("my_language");
    expect(popUpTitle(shown.place, signedOut, choosing.popUp)).toBe("My language");
    expect(chosen.popUp).toBe("rows");
    expect(menuRows(changed.place, signedOut).session.find(({ row }) => row === "my_language")?.value).toBe("English");
    expect(feedOf(changed.place)).toEqual(["좋은 아침"]);
    expect(changed.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "reading_language_chosen", language: "eng_Latn" } },
    ]);
  });

  test("starting with no language chosen asks for My language, by the row's name", () => {
    const signIn = nextSignIn(signedInAsSam, { kind: "group_chosen", group: trial }).signIn;
    const page = opened(frontDesk, ["xx-XX"]).place;

    const tapped = next(page, startTapped(signIn, 0));

    expect(startShown(onStart(tapped.place), signIn)).toMatchObject({
      problem: expect.stringContaining(WORDS.myLanguage),
      speaks: null,
    });
  });
});

describe("The session's languages", () => {
  test("a Bubble in a language no Phone speaks is marked not translated", () => {
    const sent = next(readyToRecord().place, { kind: "message_arrived", text: bubbleSent(0, "bonjour", true) });
    const heard = next(sent.place, { kind: "message_arrived", text: bubbleSent(1, "안녕하세요") });

    expect(heard.place.kind === "in_session" ? heard.place.bubbles.map(notTranslatedMark) : []).toEqual([
      "Another language · not translated",
      null,
    ]);
  });

  test("a note names each language, never by its code, even one this page doesn't know", () => {
    const told = (spoken: readonly string[], language: string) => ({
      kind: "session_languages",
      spoken,
      here: spoken.length,
      change: "joined",
      language,
      yours: false,
    });
    const place = [
      told(["eng_Latn"], "eng_Latn"),
      told(["eng_Latn", "kor_Hang"], "kor_Hang"),
      told(["eng_Latn", "kor_Hang", "ko"], "ko"),
    ]
      .map((message) => JSON.stringify(message))
      .reduce((place, text) => next(place, { kind: "message_arrived", text }).place, readyToRecord().place);

    expect(place.kind === "in_session" ? feedShown(place) : []).toEqual([
      { kind: "note", text: "Someone joined, speaking 한국어 · now translating 한국어" },
      { kind: "note", text: "Someone joined, speaking another language · now translating another language" },
    ]);
  });
});

describe("Naming a voice", () => {
  // A Guest's page showing a Bubble of Voice 2, numbered 4, and a Bubble with no voice yet, numbered 5.
  function showingVoice2() {
    const voice2 = next(readyToRecord().place, {
      kind: "message_arrived",
      text: '{"kind": "bubble", "id": 4, "voice": 2, "translated": ["네"], "spoken": ["좋아요"], "heard": [], "speaking": false, "not_translated": false}',
    });
    return next(voice2.place, {
      kind: "message_arrived",
      text: bubbleSent(5, "음").replace('"voice":1', '"voice":0'),
    });
  }

  // What the naming card on `place` shows, as text, or null when it shows none.
  function cardOn(place: Place) {
    const card = place.kind === "in_session" ? namingCard(place) : null;
    return card === null ? null : { open: card.open, who: card.who, said: text(card.said), name: card.name };
  }

  test("tapping a Voice's circle shows what its Bubble said, and saving a name tells the session that Voice's name once the card has shrunk away", () => {
    const noVoice = next(showingVoice2().place, { kind: "circle_tapped", bubble: 5 });
    const tapped = next(showingVoice2().place, { kind: "circle_tapped", bubble: 4 });
    const blank = next(tapped.place, { kind: "name_saved", name: "  " });
    const saved = next(blank.place, { kind: "name_saved", name: " Mina " });
    const gone = next(saved.place, { kind: "naming_gone" });

    expect(cardOn(noVoice.place)).toBeNull();
    expect(cardOn(tapped.place)).toEqual({ open: true, who: "Voice 2", said: "네 좋아요", name: "" });
    expect(cardOn(blank.place)).toEqual({ open: true, who: "Voice 2", said: "네 좋아요", name: "" });
    expect(blank.effects).toEqual([]);
    expect(cardOn(saved.place)).toMatchObject({ open: false });
    expect(saved.effects).toEqual([]);
    expect(cardOn(gone.place)).toBeNull();
    expect(gone.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "name_voice", voice: 2, name: "Mina" } },
    ]);
  });

  test("tapping a named Voice's circle starts its name field on the current name, and saving renames that Voice", () => {
    const named = told(showingVoice2().place, [{ kind: "voice_named", voice: 2, name: "Mina" }]);
    const tapped = next(named.place, { kind: "circle_tapped", bubble: 4 });
    const renamed = next(next(tapped.place, { kind: "name_saved", name: "Minah" }).place, { kind: "naming_gone" });

    expect(cardOn(tapped.place)).toEqual({ open: true, who: "Mina", said: "네 좋아요", name: "Mina" });
    expect(renamed.effects).toEqual([
      { kind: "tell_session", connection: "text", message: { kind: "name_voice", voice: 2, name: "Minah" } },
    ]);
  });

  test("closing the card without saving tells the session nothing", () => {
    const tapped = next(showingVoice2().place, { kind: "circle_tapped", bubble: 4 });
    const closing = next(tapped.place, { kind: "naming_closed" });
    const gone = next(closing.place, { kind: "naming_gone" });

    expect(cardOn(closing.place)).toMatchObject({ open: false });
    expect(cardOn(gone.place)).toBeNull();
    expect(gone.effects).toEqual([]);
  });
});

// The feed `place` shows, in order: each Bubble's words and each note.
function feedOf(place: Place): string[] {
  if (place.kind !== "in_session") {
    return [];
  }
  return feedShown(place).map((item) => (item.kind === "note" ? item.text : text(item.bubble.translated)));
}

describe("Buying Credits", () => {
  const offeredBuy =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Enoch", "credits": "$0.00", "refundable": null, "history": [], "receipts": [], ' +
    '"buy_offers": ["You pay $5.00, Stripe takes $0.45, Voicewell takes $0.45, ' +
    'you get $4.10.", "You pay $10.00, Stripe takes $0.59, Voicewell takes $0.94, you get $8.47."]}';
  // The sign-in of a page signed in to an Account offered Buy.
  function buying(): SignIn {
    return nextSignIn(signInOpened("sign-in-mark-1").signIn, {
      kind: "sign_in_answered",
      text: offeredBuy,
      headers: asSam,
    }).signIn;
  }

  test("an Account offered Buy sees each amount with exactly what it gets, and tapping one opens Stripe's Checkout page for it", () => {
    const tapped = nextSignIn(buying(), { kind: "buy_tapped", offer: 1 });
    const opened = nextSignIn(tapped.signIn, {
      kind: "buy_answered",
      text: '{"kind": "checkout_opened", "address": "https://checkout.stripe.test/1"}',
      headers: asSam,
    });

    expect(signInShown(buying())).toMatchObject({
      buys: [
        "You pay $5.00, Stripe takes $0.45, Voicewell takes $0.45, you get $4.10.",
        "You pay $10.00, Stripe takes $0.59, Voicewell takes $0.94, you get $8.47.",
      ],
      buyNote: null,
    });
    expect(tapped.effects).toEqual([
      { kind: "ask_buy", after: 0, within: 15, headers: { "Sign-In-Mark": "sign-in-mark-1", "Buy-Offer": "1" } },
    ]);
    expect(opened.effects).toEqual([{ kind: "open_checkout", address: "https://checkout.stripe.test/1" }]);
  });

  test("when Buy gets no answer it says so, and Buy can be tapped again", () => {
    const unreached = nextSignIn(nextSignIn(buying(), { kind: "buy_tapped", offer: 0 }).signIn, {
      kind: "buy_unreached",
      headers: asSam,
    });
    const unreadable = nextSignIn(nextSignIn(buying(), { kind: "buy_tapped", offer: 0 }).signIn, {
      kind: "buy_answered",
      text: "<html>Bad Gateway</html>",
      headers: asSam,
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
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$13.47", "refundable": "$8.47", "history": [], ' +
    '"receipts": [], "buy_offers": []}';
  const refundedSignedIn =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$5.00", "refundable": null, "history": ' +
    '["1 Jan 2026: $8.47 of bought Credits refunded to the card paid with"], "receipts": [], "buy_offers": []}';
  // The sign-in of a page signed in to an Account holding $13.47 of Credits.
  function holding(): SignIn {
    return nextSignIn(signInOpened("sign-in-mark-1").signIn, {
      kind: "sign_in_answered",
      text: signedIn,
      headers: asSam,
    }).signIn;
  }
  // The sign-in after tapping Refund and the Front desk answering `text`.
  function answered(text: string) {
    return nextSignIn(nextSignIn(holding(), { kind: "refund_tapped" }).signIn, {
      kind: "refund_answered",
      text,
      headers: asSam,
    });
  }

  test("Refund is a danger, as Delete Account is: its row only opens its page to confirm, which sends nothing", () => {
    const rows = menuRows(opened(frontDesk).place, holding()).account;
    const tapped = menuAfter({ kind: "menu_row_tapped", row: "refund" });

    expect(rows.filter(({ danger }) => danger).map(({ label }) => label)).toEqual(["Refund", "Delete Account"]);
    expect(rows.find(({ row }) => row === "refund")).toMatchObject({ end: null });
    expect(tapped).toMatchObject({ popUp: "refund", happening: null });
    // Asks only what the Account holds now, so the amount shown is today's.
    expect(nextSignIn(holding(), tapped.signInHappening ?? { kind: "refund_tapped" }).effects).toEqual([
      asking("ask_front_desk", asSam, { ask: "account" }),
    ]);
  });

  test("Refund's page says the amount the Front desk would pay back, or that there is nothing to refund", () => {
    const start = opened(frontDesk).place;
    const nothingLeft = nextSignIn(holding(), {
      kind: "sign_in_answered",
      text: refundedSignedIn,
      headers: asSam,
    }).signIn;

    expect(refundShown(start, holding())).toEqual({
      line: "$8.47 goes back to the card you paid with. It is all your unused bought Credits. Gifts are never refunded.",
      offered: true,
      note: null,
    });
    // The session still spends some of it, and the refund waits for its end.
    expect(refundShown(hostInSession().place, holding())?.line).toBe(
      "When your session ends, what is left of your bought Credits, $8.47 now, goes back to the card you paid with. Gifts are never refunded.",
    );
    expect(refundShown(start, nothingLeft)).toEqual({
      line: "You have no unused bought Credits to refund. Gifts are never refunded.",
      offered: false,
      note: null,
    });
  });

  test("tapping Refund asks for it, then says how much is coming back and shows the Credits left", () => {
    const tapped = nextSignIn(holding(), { kind: "refund_tapped" });
    const refunded = answered(
      '{"kind": "refunded", "text": "$8.47 is on its way back to the card you paid with. Gifts are never refunded."}',
    );
    const shown = nextSignIn(refunded.signIn, { kind: "sign_in_answered", text: refundedSignedIn, headers: asSam });

    expect(tapped.effects).toEqual([
      { kind: "ask_refund", after: 0, within: 120, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
    expect(refunded.effects).toEqual([
      { kind: "ask_front_desk", ask: "account", after: 0, within: 15, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
    expect(signInShown(shown.signIn)).toMatchObject({
      credits: "$5.00",
      history: ["1 Jan 2026: $8.47 of bought Credits refunded to the card paid with"],
    });
    expect(refundShown(opened(frontDesk).place, shown.signIn)).toEqual({
      line: "$8.47 is on its way back to the card you paid with. Gifts are never refunded.",
      offered: false,
      note: null,
    });
  });

  test("a refund asked while hosting says it is made when the session ends", () => {
    const held = answered('{"kind": "refund_held"}');

    expect(refundShown(hostInSession().place, held.signIn)).toMatchObject({
      note: "Your refund will be made when your session ends.",
    });
    expect(
      refundShown(opened(frontDesk).place, nextSignIn(held.signIn, { kind: "session_ended" }).signIn),
    ).toMatchObject({
      note: null,
    });
  });

  test("when Refund gets no answer it says so, and Refund can be tapped again", () => {
    const unreached = nextSignIn(nextSignIn(holding(), { kind: "refund_tapped" }).signIn, {
      kind: "refund_unreached",
      headers: asSam,
    });
    const unreadable = answered("<html>Bad Gateway</html>");

    for (const step of [unreached, unreadable]) {
      expect(step.effects).toEqual([]);
      expect(refundShown(opened(frontDesk).place, step.signIn)).toMatchObject({
        note: "The refund couldn't be asked for. Try again.",
      });
      expect(nextSignIn(step.signIn, { kind: "refund_tapped" }).effects).toHaveLength(1);
    }
  });
});

describe("Deleting an Account", () => {
  const signedIn =
    '{"kind": "signed_in", "mark": "sign-in-mark-1", "name": "Sam", "credits": "$13.47", "refundable": null, "history": [], ' +
    '"receipts": [], "buy_offers": []}';
  // The sign-in of a page signed in as Sam.
  function signedInAsSam(): SignIn {
    return nextSignIn(signInOpened("sign-in-mark-1").signIn, {
      kind: "sign_in_answered",
      text: signedIn,
      headers: asSam,
    }).signIn;
  }
  // The sign-in after tapping Delete my Account and the Front desk answering `text`.
  function answered(text: string) {
    return nextSignIn(nextSignIn(signedInAsSam(), { kind: "delete_account_tapped" }).signIn, {
      kind: "delete_account_answered",
      text,
      headers: asSam,
    });
  }

  test("deleting the Account asks for it, then forgets the sign-in and offers Google's button again", () => {
    const tapped = nextSignIn(signedInAsSam(), { kind: "delete_account_tapped" });
    const deleted = answered('{"kind": "account_deleted"}');
    const signedOut = nextSignIn(deleted.signIn, {
      kind: "sign_in_answered",
      text: '{"kind": "signed_out", "google_client_id": "client-1"}',
      headers: asNobody,
    });

    expect(tapped.effects).toEqual([
      { kind: "ask_delete_account", after: 0, within: 120, headers: { "Sign-In-Mark": "sign-in-mark-1" } },
    ]);
    expect(deleted.effects).toEqual([
      { kind: "keep_sign_in", mark: null },
      asking("ask_front_desk", asNobody, { ask: "account" }),
      { kind: "unanswered_in", asked: "sign_in", seconds: 3 },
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
    expect(ended.effects).toContainEqual({ kind: "ask_due_in", seconds: 75, ask: "account" });
  });

  test("when deleting gets no answer it says so, and it can be tapped again", () => {
    const unreached = nextSignIn(nextSignIn(signedInAsSam(), { kind: "delete_account_tapped" }).signIn, {
      kind: "delete_account_unreached",
      headers: asSam,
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

describe("The Front desk out of reach", () => {
  const cantBeReached = "Voicewell can't be reached. Trying again.";
  const nothingYet = { title: "Voicewell", line: null };
  const outOfReach = { title: "Voicewell", line: cantBeReached };

  test("Start shows the title at once, says Voicewell can't be reached after 3 seconds, and clears it once answered", () => {
    const { place } = opened(frontDesk, ["en-GB"]);
    const page = signInOpened("sign-in-mark-1");
    const signingOut = nextSignIn(signedInAsSam, { kind: "sign_out_tapped" });
    const signingIn = nextSignIn(signedOut, { kind: "google_signed_in", idToken: "id-token-1" });

    for (const waiting of [page, signingOut, signingIn]) {
      const headers = waiting.effects.flatMap((effect) =>
        effect.kind === "ask_front_desk" ? [effect.headers] : [],
      )[0];
      if (headers === undefined) {
        throw new Error("The page asks whether it is signed in, or to sign in");
      }
      const silent = nextSignIn(waiting.signIn, { kind: "still_unanswered" });
      const failed = nextSignIn(silent.signIn, { kind: "sign_in_unreached", headers });
      const answered = nextSignIn(failed.signIn, {
        kind: "sign_in_answered",
        text: '{"kind": "signed_out", "google_client_id": "client-1"}',
        headers,
      });

      expect(waiting.effects).toContainEqual({ kind: "unanswered_in", asked: "sign_in", seconds: 3 });
      expect(unansweredShown(place, waiting.signIn)).toEqual(nothingYet);
      expect(unansweredShown(place, silent.signIn)).toEqual(outOfReach);
      expect(unansweredShown(place, failed.signIn)).toEqual(outOfReach);
      expect(failed.effects).toMatchObject([{ kind: "ask_front_desk", after: 2, headers }]);
      expect(unansweredShown(place, answered.signIn)).toBeNull();
      expect(startShown(onStart(place), answered.signIn)).toMatchObject({ problem: null });
    }
  });

  test("a page reopened while its session starts, or opened from an Invite link, shows the same until answered", () => {
    for (const page of [opened(frontDesk, ["en-GB"], "host-mark-1"), opened(inviteLink, ["ko-KR"])]) {
      const silent = next(page.place, { kind: "still_unanswered" });
      const failed = next(silent.place, { kind: "progress_unreached" });
      const answered = progressed(failed.place, settingUpFor("setting_up", 180, 90));

      expect(page.effects).toContainEqual({ kind: "unanswered_in", asked: "start", seconds: 3 });
      expect(unansweredShown(page.place, signedOut)).toEqual(nothingYet);
      expect(unansweredShown(silent.place, signedOut)).toEqual(outOfReach);
      expect(unansweredShown(failed.place, signedOut)).toEqual(outOfReach);
      expect(unansweredShown(answered.place, signedOut)).toBeNull();
      expect(waitingShown(answered.place, 0)).toMatchObject({ status: "Setting up" });
      // Sent in, it shows its title still until the session lets it in, the Front desk having answered.
      expect(unansweredShown(progressed(failed.place, guestsWayIn).place, signedOut)).toEqual(nothingYet);
    }
    // The Host's own start shows its waiting card from the tap.
    expect(unansweredShown(hostStarting().place, signedInAsSam)).toBeNull();
  });

  test("a request that never answers counts as unreached after 15 seconds, and is asked again 2 seconds later", () => {
    const hostsMark = { "Start-Mark": "host-mark-1" };
    const guestsMark = { "Start-Mark": "guest-mark-1" };
    const reconnecting = dropped(guestRecording());

    const account = signInOpened("sign-in-mark-1");
    const reopened = opened(frontDesk, ["en-GB"], "host-mark-1");
    const backIn = connectingAgain(guestRecording());

    expect(account.effects).toContainEqual(asking("ask_front_desk", asSam, { ask: "account", within: 15 }));
    expect(nextSignIn(account.signIn, { kind: "sign_in_unreached", headers: asSam }).effects).toEqual([
      asking("ask_front_desk", asSam, { ask: "account", within: 15, after: 2 }),
    ]);
    expect(reopened.effects).toContainEqual(asking("ask_progress", hostsMark, { within: 15 }));
    expect(next(reopened.place, { kind: "progress_unreached" }).effects).toEqual([
      asking("ask_progress", hostsMark, { within: 15, after: 2 }),
    ]);
    expect(reconnecting.effects).toContainEqual(asking("ask_progress", guestsMark, { within: 15, after: 2 }));
    expect(next(reconnecting.place, { kind: "progress_unreached" }).effects).toEqual([
      asking("ask_progress", guestsMark, { within: 15, after: 2 }),
    ]);
    // Nor does a connection that never opens leave the page waiting: it is dropped, and the way back in asked again.
    expect(backIn.effects).toMatchObject([{ kind: "connect", within: 15 }]);
    expect(dropped(backIn.place).effects).toContainEqual(asking("ask_progress", guestsMark, { within: 15, after: 2 }));
  });
});
