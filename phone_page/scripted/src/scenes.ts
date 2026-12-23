// Every Screen, by its Scene: the one list of names and starting states the checks open the Phone page on and the try
// page offers.

import type { AccountRow, MenuRow, StartOpen } from "../../page/src/pure_piece/place";
import type { Happening } from "../../page/src/pure_piece/whole_page";
import {
  type Bubble,
  markHeader,
  type ReceiptKept,
  type ReceiptNotYet,
  type SessionLanguages,
  type SignedIn,
  type SignedOut,
  type StartProgress,
  type ToPhone,
  type targetLanguages,
} from "../../page/src/world/phone_link";
import type { Answers, Scene, Session } from "./scripted_world";

const VOICES = { mum: 1, sam: 2, jin: 3 } as const;
// What a family says before a trip, long enough to scroll several screens on every phone: each line's Voice, Jin's yet
// unnamed, the line as read in English and, where it was said in Korean, as heard.
const TALK: readonly (readonly [who: keyof typeof VOICES, words: string, heard?: string])[] = [
  ["mum", "Did you remember to bring the charger?", "충전기 가져왔니?"],
  ["sam", "Yes, it's in the blue bag by the door."],
  ["sam", "I packed yours too."],
  ["mum", "Perfect.", "좋아."],
  ["jin", "What time does the train leave tomorrow?", "내일 기차 몇 시에 출발해?"],
  ["sam", "Ten past nine, so we should leave the house by eight."],
  ["jin", "That's early!", "너무 일러!"],
  ["jin", "Can we get breakfast at the station instead of cooking?", "요리하지 말고 역에서 아침 먹어도 돼?"],
  ["mum", "Good idea. There's a bakery next to platform two.", "좋은 생각이야. 2번 승강장 옆에 빵집이 있어."],
  ["sam", "I'll book the seats tonight."],
  ["mum", "Try to get a table, so we can sit together.", "같이 앉게 테이블 자리로 해 봐."],
  ["jin", "And a window for me, please.", "난 창가 자리로 부탁해."],
  ["sam", "Two tables are left, both by a window."],
  ["mum", "Take the one further from the door. It gets cold.", "문에서 먼 쪽으로 해. 추워."],
  ["sam", "Done."],
  ["jin", "How long is the ride?", "얼마나 걸려?"],
  ["sam", "Two hours and forty minutes, with one change in Daejeon."],
  ["mum", "Then bring something to read, and the cards.", "그럼 읽을 거랑 카드도 챙겨."],
  [
    "jin",
    "The cards are at Grandma's. She'll have them out before we sit down.",
    "카드는 할머니 댁에 있어. 앉기도 전에 꺼내 놓으실걸.",
  ],
  ["mum", "She always wins, too.", "맨날 이기시기도 하고."],
  ["sam", "Is she meeting us at the station?"],
  ["mum", "No, her knee is bad again. We'll take a taxi from there.", "아니, 무릎이 또 안 좋으셔. 거기서 택시 타자."],
  ["sam", "Then I'll carry the big suitcase and you take the cake."],
  ["jin", "I can carry the cake.", "케이크는 내가 들게."],
  ["mum", "Last time it arrived upside down.", "지난번엔 뒤집혀서 도착했잖아."],
  ["jin", "That was one time!", "딱 한 번이었거든!"],
  ["sam", "Let's put it in a box this time, and nobody runs."],
  ["mum", "Did anyone water the plants?", "화분에 물 준 사람?"],
  ["jin", "I did, this morning.", "내가 줬어, 오늘 아침에."],
  ["mum", "Thank you. Then we only have the windows left to close.", "고마워. 그럼 창문만 닫으면 되겠다."],
];

// What a Scene shows that may be short or long.
interface Figures {
  readonly graphicsCard: string;
  readonly group: string;
  readonly voice: string;
  // What the Account holds, and how much of it a refund pays back, leaving its Gifts of $5.00.
  readonly credits: string;
  readonly refundable: string;
  // The two lines its short feeds are made of.
  readonly said: readonly [string, string];
  // What is said after the family's talk, by the Voices numbered so, and what the first says once that is long typed in.
  readonly saidLast: readonly (readonly [voice: number, words: string])[];
  readonly saidLater: { readonly words: string; readonly heard: string };
  // The Bubble whose circle the Host taps, and the Guest, whose Voice has a name already.
  readonly tapped: { readonly host: number; readonly guest: number };
  // What is chosen before the Menu is pulled out.
  readonly chosen: readonly Happening[];
  // What its Receipt says besides.
  readonly receipt: Omit<ReceiptKept["receipt"], "group" | "graphics_card" | "credits_after" | "out_of_credits">;
}
// Haiku and its prices, as every Receipt has them.
const HAIKU = { translator: "Haiku 5.5", input_price: "$0.10", output_price: "$0.50" } as const;
// Those a session usually has.
const USUAL: Figures = {
  graphicsCard: "RTX A4000",
  group: "Family",
  voice: "Mum",
  credits: "$9.93",
  refundable: "$4.93",
  said: ["Did you remember to bring the charger?", "Yes, it's in the blue bag by the door."],
  saidLast: [],
  saidLater: {
    words: "Shoes on, everyone. We leave in ten minutes.",
    heard: "다들 신발 신어. 10분 뒤에 출발이야.",
  },
  tapped: { host: TALK.length - 1, guest: TALK.length },
  chosen: [],
  receipt: {
    ...HAIKU,
    started_at: "2026-12-22T05:34:00+00:00",
    ended_at: "2026-12-22T06:10:00+00:00",
    hourly_price: "$0.25",
    start_up_minutes: 4,
    start_up_cost: "$0.02",
    session_minutes: 32,
    session_cost: "$0.13",
    input_tokens: 340_000,
    output_tokens: 32_000,
    translation_cost: "$0.05",
    total: "$0.20",
    credits_before: "$10.13",
  },
};
const LONG_LINE =
  "i just love how responsive things are but i don't know whether it will hold up once everybody in the room starts talking over each other";
const LONG_WORD = "Antidisestablishmentarianism-adjacent-supercalifragilistic";
// Ones at least as long as any real session's.
const LONGEST: Figures = {
  graphicsCard: "RTX 2000 Ada Generation",
  group: "Thursday evening Korean conversation club",
  voice: "Maximilian Alexander-Featherstonehaugh",
  credits: "$1234.56",
  refundable: "$1229.56",
  said: [LONG_LINE, LONG_WORD],
  saidLast: [
    [1, LONG_LINE],
    [2, LONG_WORD],
    [2, LONG_LINE],
  ],
  saidLater: { words: `${LONG_WORD} ${LONG_LINE}`, heard: `${LONG_WORD} ${LONG_LINE}` },
  tapped: { host: TALK.length + 1, guest: TALK.length + 2 },
  // The longest language to read in.
  chosen: [{ kind: "speaks_chosen", language: "ind_Latn" }],
  // Past midnight, in the phone's own time zone.
  receipt: {
    ...HAIKU,
    started_at: "2026-12-22T13:34:00+00:00",
    ended_at: "2026-12-22T15:32:00+00:00",
    hourly_price: "$0.99",
    start_up_minutes: 15,
    start_up_cost: "$0.25",
    session_minutes: 103,
    session_cost: "$1.70",
    input_tokens: 12_345_678,
    output_tokens: 1_234_567,
    translation_cost: "$1.85",
    total: "$3.80",
    credits_before: "$1238.36",
  },
};

// More Groups than any phone shows at once.
const MANY_GROUPS = {
  kind: "groups",
  ids: Array.from({ length: 40 }, (_, at) => `group-${at + 1}`),
  names: Array.from({ length: 40 }, (_, at) => (at === 0 ? "Family" : `Book club ${at + 1}`)),
} as const;

const SESSION_ADDRESS = "https://session.voicewell.test";
const INVITE = "the-invite";
// Start's address, and the session's Invite link, which carries the Session address and the invite after #.
const AT_START = "/";
const INVITE_LINK = `/#${new URLSearchParams({ session_address: SESSION_ADDRESS, invite: INVITE })}`;

const HOSTS_WAY_IN: StartProgress = {
  kind: "way_in",
  session_address: SESSION_ADDRESS,
  host_pass: "the-host-pass",
  invite: INVITE,
};
const GUESTS_WAY_IN: StartProgress = { kind: "guest_way_in", session_address: SESSION_ADDRESS, invite: INVITE };

// The Host's taps: Start session on Start, for the Group Start offers, then Join session.
const START_TAPPED: Happening = { kind: "start_tapped", mark: "the-start-mark", at: 0 };
const RECORD_TAPPED: Happening = { kind: "record_tapped" };
// The Front desk telling the page that keeps `mark` how its start goes, `answer`.
const told = (answer: StartProgress, mark: string): Happening => ({
  kind: "front_desk_answered",
  ask: "start_progress",
  text: JSON.stringify(answer),
  headers: { [markHeader]: mark },
  at: 0,
});
const DROPPED: Happening = { kind: "connection_closed", connection: "text" };
const JOIN_TAPPED: Happening = { kind: "join_tapped" };

// What each row that opens is called in a Scene's name.
const ACCOUNT_ROWS: Readonly<Record<AccountRow, string>> = {
  credits: "Credits",
  receipt: "Latest receipt",
  refund: "Refund",
  delete_account: "Delete Account",
};
const MENU_ROWS: Readonly<Record<MenuRow, string>> = {
  language: "My language",
  invite: "Invite people",
  credits: "Credits",
  end: "End session",
  member: "Become a Member",
};

// Each Scene, with its `usual` figures or its `longest`.
function scenesWith(which: Scene["figures"]): readonly Scene[] {
  const figures = { usual: USUAL, longest: LONGEST }[which];
  const expected = {
    expected_seconds: 120,
    group_name: figures.group,
    session_address: SESSION_ADDRESS,
    invite: INVITE,
  };
  // 40% of the way through the start-up recent ones took.
  const gettingItsGpu = (hosting: boolean): StartProgress => ({
    kind: "getting_a_gpu",
    elapsed_seconds: 48,
    hosting,
    ...expected,
  });
  const settingUp = (hosting: boolean): StartProgress => ({
    kind: "setting_up",
    elapsed_seconds: 120,
    hosting,
    ...expected,
  });
  const receipt: ReceiptKept = {
    kind: "receipt_kept",
    receipt: {
      ...figures.receipt,
      group: figures.group,
      graphics_card: figures.graphicsCard,
      credits_after: figures.credits,
      out_of_credits: false,
    },
  };
  const signedIn: SignedIn = {
    kind: "signed_in",
    mark: "the-sign-in",
    name: "Alex",
    credits: figures.credits,
    refundable: figures.refundable,
    refunded: null,
    receipts: [receipt.receipt],
    buy_offers: [
      { pays: "$5", gets: "$4.10" },
      { pays: "$10", gets: "$8.47" },
      { pays: "$20", gets: "$17.21" },
      { pays: "$50", gets: "$43.43" },
    ],
    buy_terms: "Stripe takes 2.9% and $0.30, then Voicewell takes 10% of the rest.",
  };
  // The Bubble `id` of the Voice `voice`, saying `words`, read as they were said.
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
  // Someone who speaks `language` joining, this Phone itself if `yours`. Those here now speak `spoken`, one each.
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
  // The Phone is in, and has been sent all that was said before.
  const here = { ...joined(["eng_Latn"], "eng_Latn", true), here: Object.keys(VOICES).length };
  const named: readonly ToPhone[] = [
    { kind: "voice_named", voice: 1, name: figures.voice },
    { kind: "voice_named", voice: 2, name: "Sam" },
  ];
  const talk: readonly ToPhone[] = [
    ...named,
    ...TALK.map(([who, words, heard], at) =>
      bubble({ id: at + 1, voice: VOICES[who] }, words, { heard: heard === undefined ? [] : heard.split(" ") }),
    ),
    ...figures.saidLast.map(([voice, words], at) => bubble({ id: TALK.length + 1 + at, voice }, words)),
    here,
  ];
  // Notes that someone joined and that the reader changed My language, a Bubble not translated, one still being said by an
  // unnamed Voice, and one just corrected.
  const everyKind: readonly ToPhone[] = [
    ...named,
    joined(["eng_Latn"], "eng_Latn", true),
    bubble({ id: 1, voice: 1 }, first),
    joined(["eng_Latn", "kor_Hang"], "kor_Hang", false),
    bubble({ id: 2, voice: 2 }, second, { heard: [], not_translated: true }),
    // Español can be read but isn't heard, so it joins no Source languages.
    { ...joined(["kor_Hang"], "spa_Latn", true), here: 2, change: "changed" },
    bubble({ id: 3, voice: 3 }, second, { translated: first.split(" "), spoken: second.split(" "), speaking: true }),
    { kind: "voice_changed", was: 1, voice: 1, lines: [] },
    bubble({ id: 1, voice: 1 }, `${first} ${second}`),
    { kind: "corrected", lines: [], bubbles: [1] },
  ];
  const later = bubble({ id: 100, voice: 1 }, figures.saidLater.words, { heard: figures.saidLater.heard.split(" ") });
  const creditsAre = (low: boolean): ToPhone => ({ kind: "hosts_credits", low });

  const signedOut: SignedOut = { kind: "signed_out", google_client_id: "the-client" };
  const host: Answers = {
    reached: true,
    account: signedIn,
    signedIn,
    signedOut,
    groups: { kind: "groups", ids: ["the-group", "book-club", "work"], names: [figures.group, "Book club", "Work"] },
    sessionStart: {
      kind: "starting",
      mark: "the-mark",
      hosting: true,
      session_address: SESSION_ADDRESS,
      invite: INVITE,
    },
    progress: [HOSTS_WAY_IN],
    startEnded: { kind: "start_ended" },
    receipt: [receipt],
    refund: { ...signedIn, credits: "$5.00", refundable: null, refunded: figures.refundable },
    deletion: signedOut,
    membership: { kind: "became_a_member", group: "the-group", name: figures.group },
    session: {
      joined: { kind: "hosts_phone", invite: INVITE, audio_path: "/audio", group_name: figures.group },
      said: talk,
      saidLater: [later],
      refusesMic: false,
    },
  };
  const guest: Answers = {
    ...host,
    account: signedOut,
    progress: [GUESTS_WAY_IN],
    session: { ...host.session, joined: { kind: "guests_phone", audio_path: "/audio", group_name: figures.group } },
  };
  // A Scene that goes on from `before`: `more` happens, and the World answers otherwise.
  const after = (
    before: Scene,
    name: string,
    more: Scene["happenings"] = [],
    { session, ...answers }: Partial<Omit<Answers, "session">> & { readonly session?: Partial<Session> } = {},
  ): Scene => ({
    ...before,
    name,
    answers: { ...before.answers, ...answers, session: { ...before.answers.session, ...session } },
    happenings: [...before.happenings, ...more],
  });
  const opened = (name: string, address: string, answers: Answers): Scene => ({
    name,
    figures: which,
    address,
    languages: null,
    answers,
    happenings: [],
  });
  const atStart = opened("Host at Start", AT_START, { ...host, progress: [gettingItsGpu(true)] });
  const invited = opened("Guest, invited", INVITE_LINK, guest);

  // Start's panel open on one thing it holds, by a tap on the sentence.
  const opens = (what: StartOpen): Happening => ({ kind: "panel_tapped", opens: what });
  const signedOutAtStart = after(atStart, "Signed out at Start", [], { account: signedOut });
  const unreached = after(atStart, "Opening, Front desk can't be reached", [], { reached: false });
  const noGroup = after(atStart, "Host with no Group at Start", [], { groups: { kind: "groups", ids: [], names: [] } });
  const choosingAGroup = after(atStart, "Host at Start, choosing a Group", [opens("groups")]);
  const account = after(atStart, "Host at Start, Account", [opens("account")]);
  const accountRow = (row: AccountRow) =>
    after(account, `${account.name}, ${ACCOUNT_ROWS[row]}`, [{ kind: "account_row_tapped", row }]);
  const refund = accountRow("refund");
  const refunded = [{ kind: "refund_tapped" }] as const;
  const start: readonly Scene[] = [
    after(atStart, "Opening, Front desk yet to answer", [], { account: null }),
    unreached,
    after(unreached, "Opening, Front desk can't be reached, choosing a language", [opens("languages")]),
    signedOutAtStart,
    after(signedOutAtStart, "Signed out at Start, choosing a language", [opens("languages")]),
    atStart,
    choosingAGroup,
    after(choosingAGroup, "Host at Start, more Groups than fit", [], { groups: MANY_GROUPS }),
    after(atStart, "Host at Start, creating a Group", [opens("new_group")]),
    after(atStart, "Host at Start, choosing a language", [opens("languages")]),
    noGroup,
    after(noGroup, "Host with no Group at Start, creating one", [opens("new_group")]),
    account,
    accountRow("credits"),
    accountRow("receipt"),
    refund,
    accountRow("delete_account"),
    after(refund, "Host at Start, Account, refunded", refunded),
    after(refund, "Host at Start, Account, refund while hosting", refunded, { refund: { kind: "end_session_first" } }),
    after(atStart, "Host, all rooms busy", [START_TAPPED], { sessionStart: { kind: "all_rooms_busy" } }),
  ];

  const gettingAGpu = after(atStart, "Host, getting a GPU", [START_TAPPED]);
  const waiting: readonly Scene[] = [
    after(gettingAGpu, "Host, Front desk yet to answer", [], { sessionStart: null }),
    gettingAGpu,
    // Drawn waiting, then ready as the Front desk, asked again, says so.
    after(gettingAGpu, "Host, session ready while waiting", [], { progress: [gettingItsGpu(true), HOSTS_WAY_IN] }),
  ];
  // Ready before anyone has said anything, as a session nearly always is.
  const ready = after(gettingAGpu, "Host, session ready", [], {
    progress: [HOSTS_WAY_IN],
    session: { said: [here] },
  });
  const inSession = after(ready, "Host, in session", [RECORD_TAPPED], { session: { said: talk } });
  const guestInSession = after(invited, "Guest, in session", [JOIN_TAPPED]);
  // The Menu pulled out, with `row` of it open or none.
  const menuOver = (before: Scene, row?: MenuRow) =>
    after(before, `${before.name}, Menu${row === undefined ? "" : `, ${MENU_ROWS[row]}`}`, [
      ...figures.chosen,
      { kind: "menu_pulled", out: true },
      ...(row === undefined ? [] : [{ kind: "menu_row_tapped", row } as const]),
    ]);
  const becomesAMember = menuOver(guestInSession, "member");
  const talking: readonly Scene[] = [
    ready,
    inSession,
    after(inSession, "Host, in session, naming a Voice", [{ kind: "circle_tapped", bubble: figures.tapped.host }]),
    menuOver(inSession),
    menuOver(inSession, "language"),
    menuOver(inSession, "invite"),
    menuOver(inSession, "credits"),
    menuOver(inSession, "end"),
    // The person turned their own mic off, which only the Menu's tab says.
    after(inSession, "Host, in session, mic off", [{ kind: "mic_tapped" }]),
    after(ready, "Host, nothing said yet", [RECORD_TAPPED]),
    after(inSession, "Host, every kind of feed item", [], { session: { said: everyKind } }),
    guestInSession,
    after(guestInSession, "Guest, in session, naming a Voice", [
      { kind: "circle_tapped", bubble: figures.tapped.guest },
    ]),
    menuOver(guestInSession),
    menuOver(guestInSession, "language"),
    menuOver(guestInSession, "invite"),
    becomesAMember,
    after(becomesAMember, `${becomesAMember.name}, signed in`, [], { account: signedIn }),
  ];

  const creditsLow = after(inSession, "Host, Credits low", [], { session: { said: [...talk, creditsAre(true)] } });
  // The connection dropped, and the Front desk yet to give the page its way back in.
  const reconnecting = after(inSession, "Host, reconnecting", [DROPPED], {
    progress: [HOSTS_WAY_IN, settingUp(true)],
  });
  const wrong: readonly Scene[] = [
    creditsLow,
    // Two things wrong at once, the first put right as more Credits are bought.
    after(creditsLow, "Host, mic refused, Credits low", [], {
      session: { saidLater: [creditsAre(false)], refusesMic: true },
    }),
    reconnecting,
    after(guestInSession, "Guest, reconnecting", [DROPPED], { progress: [GUESTS_WAY_IN, settingUp(false)] }),
    // Back in, its mic off until tapped, which Voicewell offers.
    after(inSession, "Host, back in session, mic offered", [DROPPED, told(HOSTS_WAY_IN, "the-mark")]),
  ];

  const ended = { said: [...talk, { kind: "session_ended" } as const], saidLater: [] };
  const hostsEnd = after(inSession, "Host, session ended", [], { session: ended });
  const { total } = receipt.receipt;
  const ranOut = { ...receipt.receipt, credits_before: total, credits_after: "$0.00", out_of_credits: true };
  const notYet: ReceiptNotYet = { kind: "receipt_not_yet" };
  const ends: readonly Scene[] = [
    hostsEnd,
    after(hostsEnd, "Host, session ended, Credits ran out", [], { receipt: [{ ...receipt, receipt: ranOut }] }),
    // It comes once the page has asked for about two seconds, so the page stands still without it first.
    after(hostsEnd, "Host, Receipt being prepared", [], { receipt: [notYet, notYet, notYet, notYet, receipt] }),
    after(guestInSession, "Guest, session ended", [], { session: ended }),
  ];

  const choosing: Happening = { kind: "invited_languages_tapped" };
  // On a phone in Dutch, which Voicewell doesn't read.
  const inDutch = { ...invited, name: "Guest, invited, no language yet", languages: ["nl-NL"] };
  // You're invited to a session still starting, then its wait.
  const early = after(invited, "Guest, invited, session starting", [], { progress: [gettingItsGpu(false)] });
  const waits = after(early, "Guest, getting a GPU", [JOIN_TAPPED]);
  const invites: readonly Scene[] = [
    invited,
    after(invited, "Guest, invited, choosing a language", [choosing]),
    inDutch,
    after(inDutch, "Guest, invited, no language yet, choosing one", [choosing]),
    early,
    after(early, "Guest, invited, session starting, choosing a language", [choosing]),
    waits,
    after(waits, "Guest, start failed", [told({ kind: "start_failed", why: "No GPU is free right now." }, INVITE)]),
    // An Invite link opened just after its session ended.
    after(invited, "Guest, invited, session just ended", [], {
      progress: [{ kind: "session_just_ended", session_address: SESSION_ADDRESS, invite: INVITE }],
    }),
  ];

  return [...start, ...waiting, ...talking, ...wrong, ...ends, ...invites];
}

/** @public */
export const SCENES: readonly Scene[] = [...scenesWith("usual"), ...scenesWith("longest")];
