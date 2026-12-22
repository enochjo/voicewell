// Every Screen, by its Scene: the one list of names and starting states the checks open the Phone page on and the try
// page offers.
import type {
  Bubble,
  ReceiptKept,
  SessionLanguages,
  SignedIn,
  SignedOut,
  StartProgress,
  ToPhone,
  targetLanguages,
} from "../../page/src/phone_link";
import type { Happening, PopUpOpen } from "../../page/src/pure_piece";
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
const SETTING_UP: StartProgress = { kind: "setting_up", expected_seconds: 120, elapsed_seconds: 120 };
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
const DROPPED: Happening = { kind: "connection_closed", connection: "text", closed: "DROPPED" };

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
    refundable: "$4.93",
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
  // Someone joining who speaks `language`, on the Phone itself if `yours`, each here speaking one of `spoken`.
  type Language = keyof typeof targetLanguages;
  const joined = (spoken: readonly Language[], language: Language, yours: boolean): SessionLanguages => ({
    kind: "session_languages",
    spoken,
    here: spoken.length,
    change: "joined",
    language,
    yours,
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
    joined(["eng_Latn"], "eng_Latn", true),
    bubble({ id: 1, voice: 1 }, first),
    joined(["eng_Latn", "kor_Hang"], "kor_Hang", false),
    bubble({ id: 2, voice: 2 }, second, { heard: [], not_translated: true }),
    bubble({ id: 3, voice: 3 }, second, { translated: first.split(" "), spoken: second.split(" "), speaking: true }),
    { kind: "voice_changed", was: 1, voice: 1, lines: [] },
    bubble({ id: 1, voice: 1 }, `${first} ${second}`),
    { kind: "corrected", lines: [], bubbles: [1] },
  ];
  // What the first Voice says next, once what was said before has long been typed in.
  const later: readonly ToPhone[] = [bubble({ id: 4, voice: 1 }, `${second} ${first}`)];
  const creditsAre = (low: boolean): ToPhone => ({ kind: "hosts_credits", low });
  const ended: readonly ToPhone[] = [...twoVoices, { kind: "session_ended" }];

  const signedOut: SignedOut = { kind: "signed_out", google_client_id: "the-client" };
  const host: Answers = {
    reached: true,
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
      saidLater: later,
      lost: null,
      refusesMicBack: false,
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
    name,
    address,
    menuPlace: null,
    answers,
    happenings,
    popUp: "closed",
  });
  // `from` with `popUp` open over it, named by what `opens`.
  const over = (from: Scene, opens: string, popUp: PopUpOpen): Scene => ({
    ...from,
    name: `${from.name}, ${opens}`,
    popUp,
  });
  // `from` with its Account signed out.
  const signedOutOf = (from: Scene): Scene => ({
    ...from,
    name: `${from.name}, signed out`,
    answers: { ...from.answers, account: signedOut },
  });
  // `from` with the name being given to the Voice of the first Bubble.
  const naming = (from: Scene): Scene => ({
    ...from,
    name: `${from.name}, naming a Voice`,
    happenings: [...from.happenings, { kind: "circle_tapped", bubble: 1 }],
  });

  const signedOutAtStart = scene("Signed out at Start", AT_START, { ...host, account: signedOut }, []);
  // The Front desk silent as the page opens, on Start and from an Invite link: for a moment, then for long.
  const silentAtStart = scene("Opening, Front desk yet to answer", AT_START, { ...host, account: null }, []);
  const unreachedAtStart = scene("Opening, Front desk can't be reached", AT_START, { ...host, reached: false }, []);
  const silentInvited = scene(
    "Guest opening, Front desk yet to answer",
    INVITE_LINK,
    { ...guest, account: null, progress: null },
    [],
  );
  const unreachedInvited = scene(
    "Guest opening, Front desk can't be reached",
    INVITE_LINK,
    { ...guest, reached: false },
    [],
  );
  const hostAtStart = scene("Host at Start", AT_START, { ...host, progress: [GETTING_A_GPU] }, []);
  const gettingAGpu = scene("Host, getting a GPU", AT_START, hostAtStart.answers, [start]);
  // The Front desk yet to answer the start, and the session yet to tell the Phone it is in, as when either is slow.
  const yetToAnswer = scene("Host, Front desk yet to answer", AT_START, { ...host, sessionStart: null }, [start]);
  const joining = scene(
    "Host, joining the session",
    AT_START,
    { ...host, session: { ...host.session, joined: null } },
    [start],
  );
  const ready = scene("Host, session ready", AT_START, host, [start]);
  const inSession = scene("Host, in session", AT_START, host, [start, RECORD_TAPPED]);
  // The Host's Credits low, then covered as more are bought.
  const creditsLow = scene(
    "Host, Credits low",
    AT_START,
    {
      ...host,
      session: { ...host.session, said: [...twoVoices, creditsAre(true)], saidLater: [creditsAre(false)] },
    },
    [start, RECORD_TAPPED],
  );
  // The menu's button kept at the top of the screen, so the menu grows down from it.
  const menuAtTheTop: Scene = {
    ...inSession,
    name: "Host, in session, menu at the top",
    menuPlace: { side: "left", y: 0 },
  };
  const lost = scene(
    "Host, session lost",
    AT_START,
    { ...host, session: { ...host.session, saidLater: [], lost: "at_once" } },
    [start, RECORD_TAPPED],
  );
  // The menu's button kept low on a page too short to scroll: over the foot's Try again, or on a taller phone a Bubble.
  const menuByTheFoot: Scene = {
    ...lost,
    name: "Host, session lost, menu by the foot",
    menuPlace: { side: "right", y: 560 },
  };
  // The most a session's foot ever holds.
  const lostWithCreditsLow = scene(
    "Host, session lost, Credits low",
    AT_START,
    {
      ...host,
      session: { ...host.session, said: [...twoVoices, creditsAre(true)], saidLater: [], lost: "at_once" },
    },
    [start, RECORD_TAPPED],
  );
  // Live, then reconnecting, then lost, as its page is waited on.
  const losing = scene(
    "Host, losing the session",
    AT_START,
    { ...host, session: { ...host.session, saidLater: [], lost: "later" } },
    [start, RECORD_TAPPED],
  );
  const hostsEnded = scene(
    "Ended, with Receipt",
    AT_START,
    { ...host, session: { ...host.session, said: ended, saidLater: [] } },
    [start, RECORD_TAPPED],
  );
  const unfolded: Scene = {
    ...hostsEnded,
    name: "Ended, with Receipt unfolded",
    happenings: [...hostsEnded.happenings, { kind: "receipt_tapped" }],
  };
  // The connection dropped, and the Front desk yet to give the page its way back in.
  const reconnecting = scene("Host, reconnecting", AT_START, { ...host, progress: [HOSTS_WAY_IN, SETTING_UP] }, [
    start,
    RECORD_TAPPED,
    DROPPED,
  ]);
  const guestReconnecting = scene(
    "Guest, reconnecting",
    INVITE_LINK,
    { ...guest, progress: [GUESTS_WAY_IN, SETTING_UP] },
    [{ kind: "join_tapped" }, DROPPED],
  );
  // Back in, on a phone that won't open the mic again without a tap.
  const micOffered = scene(
    "Host, back in session, mic offered",
    AT_START,
    { ...host, session: { ...host.session, refusesMicBack: true } },
    [start, RECORD_TAPPED, DROPPED, { kind: "progress_answered", text: JSON.stringify(HOSTS_WAY_IN), at: 0 }],
  );
  const invited = scene("Guest, invited", INVITE_LINK, guest, []);
  const guestInSession = scene("Guest, in session", INVITE_LINK, guest, [{ kind: "join_tapped" }]);
  const guestSignedIn = scene("Guest, in session, signed in", INVITE_LINK, { ...guest, account: signedIn }, [
    { kind: "join_tapped" },
  ]);
  const guestGettingAGpu = scene("Guest, getting a GPU", INVITE_LINK, { ...guest, progress: [GETTING_A_GPU] }, []);
  // The Front desk lets in a Guest who waited when the page asks again, once the session is ready.
  const guestReady = scene("Guest, session ready after waiting", INVITE_LINK, guestGettingAGpu.answers, [
    { kind: "progress_answered", text: JSON.stringify(GUESTS_WAY_IN), at: 0 },
  ]);
  const guestsEnded = scene(
    "Ended, as a Guest",
    INVITE_LINK,
    { ...guest, session: { ...guest.session, said: ended, saidLater: [] } },
    [{ kind: "join_tapped" }],
  );
  const scenes: readonly Scene[] = [
    silentAtStart,
    over(silentAtStart, "menu", "rows"),
    unreachedAtStart,
    over(unreachedAtStart, "menu", "rows"),
    silentInvited,
    over(silentInvited, "menu", "rows"),
    over(silentInvited, "Invite people", "invite_people"),
    unreachedInvited,
    over(unreachedInvited, "menu", "rows"),
    signedOutAtStart,
    over(signedOutAtStart, "menu", "rows"),
    hostAtStart,
    over(hostAtStart, "Groups", "group"),
    over(hostAtStart, "New Group", "new_group"),
    over(hostAtStart, "My language", "place_language"),
    over(hostAtStart, "menu", "rows"),
    over(hostAtStart, "Credits", "credits"),
    over(hostAtStart, "Buy Credits", "buy_credits"),
    over(hostAtStart, "Receipts", "receipts"),
    over(hostAtStart, "Refund", "refund"),
    over(hostAtStart, "Delete Account", "delete_account"),
    scene("Host, all rooms busy", AT_START, { ...host, sessionStart: { kind: "all_rooms_busy" } }, [start]),
    yetToAnswer,
    over(yetToAnswer, "menu", "rows"),
    signedOutOf(yetToAnswer),
    over(signedOutOf(yetToAnswer), "menu", "rows"),
    gettingAGpu,
    over(gettingAGpu, "menu", "rows"),
    joining,
    over(joining, "menu", "rows"),
    over(joining, "Invite people", "invite_people"),
    over(joining, "End session", "end_session"),
    signedOutOf(joining),
    over(signedOutOf(joining), "menu", "rows"),
    over(signedOutOf(joining), "End session", "end_session"),
    ready,
    over(ready, "menu", "rows"),
    over(ready, "My language", "my_language"),
    // The card is drawn filling, then turns into the button as the Front desk, asked again, says the session is ready.
    scene("Host, session ready while waiting", AT_START, { ...host, progress: [GETTING_A_GPU, HOSTS_WAY_IN] }, [start]),
    inSession,
    over(inSession, "menu", "rows"),
    naming(inSession),
    creditsLow,
    menuAtTheTop,
    over(menuAtTheTop, "open", "rows"),
    scene("Host, nothing said yet", AT_START, { ...host, session: { ...host.session, said: [] } }, [
      start,
      RECORD_TAPPED,
    ]),
    scene("Host, every kind of feed item", AT_START, { ...host, session: { ...host.session, said: everyKind } }, [
      start,
      RECORD_TAPPED,
    ]),
    reconnecting,
    guestReconnecting,
    micOffered,
    losing,
    lost,
    menuByTheFoot,
    lostWithCreditsLow,
    over(lost, "menu", "rows"),
    signedOutOf(lost),
    over(signedOutOf(lost), "menu", "rows"),
    hostsEnded,
    over(hostsEnded, "menu", "rows"),
    unfolded,
    signedOutOf(unfolded),
    scene(
      "Ended, Receipt not yet kept",
      AT_START,
      { ...host, receipt: { kind: "receipt_not_yet" }, session: { ...host.session, said: ended, saidLater: [] } },
      [start, RECORD_TAPPED],
    ),
    invited,
    over(invited, "menu", "rows"),
    over(invited, "My language", "place_language"),
    guestGettingAGpu,
    over(guestGettingAGpu, "menu", "rows"),
    over(guestGettingAGpu, "Invite people", "invite_people"),
    guestReady,
    over(guestReady, "menu", "rows"),
    guestInSession,
    over(guestInSession, "menu", "rows"),
    over(guestInSession, "My language", "my_language"),
    over(guestInSession, "Become a Member", "become_member"),
    over(guestSignedIn, "Become a Member", "become_member"),
    naming(guestInSession),
    guestsEnded,
    over(guestsEnded, "menu", "rows"),
  ];
  return scenes.map((each) => ({ ...each, name: `${each.name}${figures.sceneEnding}` }));
}

/** @public */
export const SCENES: readonly Scene[] = [...scenesShowing(USUAL), ...scenesShowing(LONGEST)];
