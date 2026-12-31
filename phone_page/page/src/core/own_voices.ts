import type { Group, VoiceId, VoiceInGroup } from "../wire/front_desk_asks";
import { type Asked, asking } from "./front_desk";
import type { Account, SignedIn } from "./sign_in";
import type { SignInStep } from "./step";

export function ownVoiceTapped(account: SignedIn, voice: VoiceInGroup): SignInStep {
  if (isGoing(account)) {
    return { signIn: account, effects: [] };
  }
  const tapped = { voice, mine: !isYours(account, voice) };
  return keepingTaps({ ...account, deletion: null, ownTaps: [...tapsBut(account, idOf(voice)), tapped] });
}

export function deletingOnceTapsAreKept(account: SignedIn): SignInStep {
  return keepingTaps({ ...account, deletion: "keeping_taps" });
}

export function isGoing({ deletion }: Account): boolean {
  return deletion === "keeping_taps" || deletion === "asking";
}

function keepingTaps(account: SignedIn): SignInStep {
  const { sign_in, ownTaps, keepsTap, deletion } = account;
  const [next] = ownTaps;
  if (keepsTap) {
    return { signIn: account, effects: [] };
  }
  if (next !== undefined) {
    const { voice, mine } = next;
    const asked = { kind: "say_whose_voice", sign_in, ...idOf(voice), mine } as const;
    return { signIn: { ...account, keepsTap: true }, effects: [asking(asked)] };
  }
  return deletion === "keeping_taps"
    ? { signIn: { ...account, deletion: "asking" }, effects: [asking({ kind: "delete_account", sign_in })] }
    : { signIn: account, effects: [] };
}

export function tapUnanswered(account: SignedIn): SignInStep {
  const deletion = account.deletion === "keeping_taps" ? "unreached" : account.deletion;
  return { signIn: { ...account, keepsTap: false, deletion }, effects: [] };
}

export function tapAnswered(account: SignedIn, asked: Asked<"say_whose_voice">): SignInStep {
  const free = { ...account, keepsTap: false };
  const latest = account.ownTaps.find(({ voice }) => isVoice(voice, asked));
  if (latest?.mine !== asked.mine) {
    return keepingTaps(free);
  }
  const wasKept = account.voices.some((voice) => isVoice(voice, asked) && (voice.whose === "yours") === asked.mine);
  return keepingTaps({
    ...free,
    ownTaps: tapsBut(account, asked),
    deletion: wasKept ? account.deletion : "not_yours",
  });
}

interface WhichVoice {
  readonly group: Group["id"];
  readonly voice: VoiceId;
}

export const idOf = ({ group, id }: VoiceInGroup): WhichVoice => ({ group, voice: id });

export const isVoice = (one: VoiceInGroup, { group, voice }: WhichVoice) => one.group === group && one.id === voice;

export function tapsStillThere({ ownTaps }: Account, voices: readonly VoiceInGroup[]): Account["ownTaps"] {
  return ownTaps.filter(({ voice }) => voices.some((there) => isVoice(there, idOf(voice))));
}

const tapsBut = ({ ownTaps }: Account, tapped: WhichVoice) => ownTaps.filter(({ voice }) => !isVoice(voice, tapped));

function isYours({ ownTaps }: Account, voice: VoiceInGroup): boolean {
  return ownTaps.find((tap) => isVoice(tap.voice, idOf(voice)))?.mine ?? voice.whose === "yours";
}

export interface GroupAskedOf {
  readonly id: Group["id"];
  readonly heading: string | null;
  readonly people: readonly { readonly voice: VoiceInGroup; readonly isYou: boolean }[];
}

export function whichIsYou(account: Account): readonly GroupAskedOf[] {
  const asked = account.groups
    .map(({ id, name }) => ({
      id,
      heading: name,
      people: account.voices
        .filter(({ group, whose }) => group === id && whose !== "someones")
        .map((voice) => ({ voice, isYou: isYours(account, voice) })),
    }))
    .filter(({ people }) => people.length > 0);
  return asked.length > 1 ? asked : asked.map((only) => ({ ...only, heading: null }));
}
