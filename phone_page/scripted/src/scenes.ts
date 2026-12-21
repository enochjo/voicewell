// Every Scene: the one list of starting points the checks open the Phone page on and the try page offers.
import type { Bubble, ReceiptKept, SignedIn, SignedOut, StartProgress, ToPhone } from "../../page/src/phone_link";
import type { Happening } from "../../page/src/pure_piece";
import type { Answers, Scene } from "./scripted_world";

// The figures a Scene shows: the ones a session usually has, or the longest a real one does, and what the names of
// Scenes showing them end in.
interface Figures {
  readonly sceneEnding: string;
  readonly computer: string;
  readonly tokensIn: string;
  readonly tokensOut: string;
  readonly group: string;
  readonly voice: string;
  readonly said: readonly [string, string];
}
const USUAL: Figures = {
  sceneEnding: "",
  computer: "RTX A4000 · $0.25/h",
  tokensIn: "3,627 · $0.10/M",
  tokensOut: "244 · $0.50/M",
  group: "Family",
  voice: "Mum",
  said: ["Did you remember to bring the charger?", "Yes, it's in the blue bag by the door."],
};
const LONGEST: Figures = {
  sceneEnding: ", longest figures",
  computer: "NVIDIA RTX 2000 Ada Generation · $0.24/h",
  tokensIn: "36,273 · $0.10/M",
  tokensOut: "24,440 · $0.50/M",
  group: "Thursday evening Korean conversation club",
  voice: "Maximilian Alexander-Featherstonehaugh",
  said: [
    "i just love how responsive things are but i don't know whether it will hold up once everybody in the room starts talking over each other",
    "Antidisestablishmentarianism-adjacent-supercalifragilistic",
  ],
};

const SESSION_ADDRESS = "https://session.voicewell.test";
const INVITE = "the-invite";
// Start's address, and the session's Invite link, which carries the Session address and the invite after #.
const AT_START = "/";
const INVITE_LINK = `/#${new URLSearchParams({ session_address: SESSION_ADDRESS, invite: INVITE })}`;

// Still getting a GPU, 40% of the way through the start-up recent ones took.
const GETTING_A_GPU: StartProgress = { kind: "getting_a_gpu", expected_seconds: 120, elapsed_seconds: 48 };
const HOSTS_WAY_IN: StartProgress = { kind: "way_in", session_address: SESSION_ADDRESS, host_pass: "the-host-pass" };
const GUESTS_WAY_IN: StartProgress = { kind: "guest_way_in", session_address: SESSION_ADDRESS, invite: INVITE };

// The Host's taps: Start session on Start, for the Group Start offers, then the waiting card's Start session.
const startTapped = (figures: Figures): Happening => ({
  kind: "start_tapped",
  signInMark: "the-sign-in",
  group: { id: "the-group", name: figures.group },
  at: 0,
});
const RECORD_TAPPED: Happening = { kind: "record_tapped" };

// Each Scene showing `figures`.
function scenesShowing(figures: Figures): readonly Scene[] {
  const receipt: ReceiptKept = {
    kind: "receipt_kept",
    receipt: {
      date: "Sat 19 Dec",
      computer: figures.computer,
      start_up: "2 min",
      session: "3 min",
      computer_cost: "$0.02",
      tokens_in: figures.tokensIn,
      tokens_out: figures.tokensOut,
      translation_cost: "$0.00",
      total: "$0.02",
      credits_before: "$9.95",
      credits_after: "$9.93",
      out_of_credits: false,
    },
  };
  const signedIn: SignedIn = {
    kind: "signed_in",
    mark: "the-sign-in",
    name: "Alex",
    credits: "$9.93",
    history: ["$5.00 gift to try Voicewell", "−$0.02 session on Sat 19 Dec"],
    receipts: [receipt.receipt],
    buy_offers: ["$5", "$10", "$20"],
  };
  // The Bubble numbered `id`, of the Voice numbered `voice`, saying `words`, translated as they were said.
  const bubble = ({ id, voice }: Pick<Bubble, "id" | "voice">, words: string, more: Partial<Bubble> = {}): Bubble => ({
    kind: "bubble",
    id,
    voice,
    translated: words.split(" "),
    spoken: [],
    heard: words.split(" "),
    speaking: false,
    not_translated: false,
    ...more,
  });
  const [first, second] = figures.said;
  // Two named Voices, each saying a line in turn, then the second saying the first line again.
  const twoVoices: readonly ToPhone[] = [
    { kind: "voice_named", voice: 1, name: figures.voice },
    { kind: "voice_named", voice: 2, name: "Sam" },
    bubble({ id: 1, voice: 1 }, first),
    bubble({ id: 2, voice: 2 }, second),
    bubble({ id: 3, voice: 2 }, first),
  ];
  // A note that someone joined, a Bubble not translated, an unnamed Voice's Partial words still being said, and the
  // first Bubble just corrected.
  const everyKind: readonly ToPhone[] = [
    { kind: "voice_named", voice: 1, name: figures.voice },
    { kind: "voice_named", voice: 2, name: "Sam" },
    { kind: "session_languages", spoken: ["en"], here: 1, change: "joined", language: "en", yours: true },
    bubble({ id: 1, voice: 1 }, first),
    { kind: "session_languages", spoken: ["en", "ko"], here: 2, change: "joined", language: "ko", yours: false },
    bubble({ id: 2, voice: 2 }, second, { heard: [], not_translated: true }),
    bubble({ id: 3, voice: 3 }, second, { translated: first.split(" "), spoken: second.split(" "), speaking: true }),
    { kind: "voice_changed", was: 1, voice: 1, lines: [] },
    bubble({ id: 1, voice: 1 }, `${first} ${second}`),
    { kind: "corrected", lines: [], bubbles: [1] },
  ];
  const ended: readonly ToPhone[] = [...twoVoices, { kind: "session_ended" }];

  const signedOut: SignedOut = { kind: "signed_out", google_client_id: "the-client" };
  const host: Answers = {
    account: signedIn,
    signedIn,
    signedOut,
    groups: { kind: "groups", ids: ["the-group"], names: [figures.group] },
    sessionStart: {
      kind: "starting",
      mark: "the-mark",
      hosting: true,
      session_address: SESSION_ADDRESS,
      invite: INVITE,
    },
    progress: [HOSTS_WAY_IN],
    receipt,
    membership: { kind: "became_a_member", group: "the-group", name: figures.group },
    session: {
      joined: { kind: "hosts_phone", invite: INVITE, audio_path: "/audio", group_name: figures.group },
      said: twoVoices,
      lost: false,
    },
  };
  const guest: Answers = {
    ...host,
    account: signedOut,
    progress: [GUESTS_WAY_IN],
    session: { ...host.session, joined: { kind: "guests_phone", audio_path: "/audio", group_name: figures.group } },
  };
  const start = startTapped(figures);
  const scene = (name: string, address: string, answers: Answers, happenings: readonly Happening[]): Scene => ({
    name: `${name}${figures.sceneEnding}`,
    address,
    menuPlace: null,
    answers,
    happenings,
  });
  return [
    scene("Signed out at Start", AT_START, { ...host, account: guest.account }, []),
    scene("Host at Start", AT_START, { ...host, progress: [GETTING_A_GPU] }, []),
    scene("Host, all rooms busy", AT_START, { ...host, sessionStart: { kind: "all_rooms_busy" } }, [start]),
    // The Front desk yet to answer the start, and the session yet to tell the Phone it is in, as when either is slow.
    scene("Host, Front desk yet to answer", AT_START, { ...host, sessionStart: null }, [start]),
    scene("Host, joining the session", AT_START, { ...host, session: { ...host.session, joined: null } }, [start]),
    scene("Host, session ready", AT_START, host, [start]),
    // The card is drawn filling, then turns into the button as the Front desk, asked again, says the session is ready.
    scene("Host, session ready while waiting", AT_START, { ...host, progress: [GETTING_A_GPU, HOSTS_WAY_IN] }, [start]),
    scene("Host, in session", AT_START, host, [start, RECORD_TAPPED]),
    // The menu's button kept at the top of the screen, so the menu grows down from it.
    {
      ...scene("Host, in session, menu at the top", AT_START, host, [start, RECORD_TAPPED]),
      menuPlace: { side: "left", y: 0 },
    },
    scene("Host, nothing said yet", AT_START, { ...host, session: { ...host.session, said: [] } }, [
      start,
      RECORD_TAPPED,
    ]),
    scene("Host, every kind of feed item", AT_START, { ...host, session: { ...host.session, said: everyKind } }, [
      start,
      RECORD_TAPPED,
    ]),
    scene("Host, session lost", AT_START, { ...host, session: { ...host.session, lost: true } }, [
      start,
      RECORD_TAPPED,
    ]),
    scene("Ended, with Receipt", AT_START, { ...host, session: { ...host.session, said: ended } }, [
      start,
      RECORD_TAPPED,
    ]),
    scene(
      "Ended, Receipt not yet kept",
      AT_START,
      { ...host, receipt: { kind: "receipt_not_yet" }, session: { ...host.session, said: ended } },
      [start, RECORD_TAPPED],
    ),
    scene("Guest, invited", INVITE_LINK, guest, []),
    scene("Guest, getting a GPU", INVITE_LINK, { ...guest, progress: [GETTING_A_GPU] }, []),
    // The Front desk lets in a Guest who waited when the page asks again, once the session is ready.
    scene("Guest, session ready after waiting", INVITE_LINK, { ...guest, progress: [GETTING_A_GPU] }, [
      { kind: "progress_answered", text: JSON.stringify(GUESTS_WAY_IN), at: 0 },
    ]),
    scene("Ended, as a Guest", INVITE_LINK, { ...guest, session: { ...guest.session, said: ended } }, [
      { kind: "join_tapped" },
    ]),
  ];
}

/** @public */
export const SCENES: readonly Scene[] = [...scenesShowing(USUAL), ...scenesShowing(LONGEST)];
