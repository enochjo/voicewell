import type { AccountId, Group, GroupId, Member, VoiceId, VoiceInGroup } from "../page/src/wire/front_desk_asks";
import { accountId, bookClub, groupId, trial, voiceId } from "../played_page";
import { may, type Possible, seldom } from "./possible";

const [SAM, IDA] = [accountId(1), accountId(2)];

interface WhichVoice {
  readonly group: GroupId;
  readonly voice: VoiceId;
}

const elsewhere = (says: string, happens: () => void): Possible =>
  seldom(may({ sort: "something changes elsewhere", says }, happens));

export class GroupsKept {
  readonly #hasMembers: boolean;
  #groups: readonly Group[] = [trial, bookClub];
  #members = [
    { group: trial.id, account: SAM },
    { group: trial.id, account: IDA },
    { group: bookClub.id, account: SAM },
  ];
  #voices: readonly VoiceInGroup[] = [
    { kind: "voice_in_group", group: trial.id, id: voiceId("bob"), name: "Bob", whose: "nobodys" },
    { kind: "voice_in_group", group: bookClub.id, id: voiceId("ann"), name: "Ann", whose: "nobodys" },
  ];

  constructor({ hasMembers }: { readonly hasMembers: boolean }) {
    this.#hasMembers = hasMembers;
  }

  get theirs(): readonly Group[] {
    return this.#groups.filter(({ id }) => this.#isIn(id));
  }

  get members(): readonly Member[] | null {
    return this.#hasMembers
      ? this.#members
          .filter(({ group }) => this.#isIn(group))
          .map(({ group, account }) => {
            const you = account === SAM;
            return { kind: "member", group, account, name: you ? "Sam" : "Ida", you };
          })
      : null;
  }

  get voices(): readonly VoiceInGroup[] {
    return this.#voices.filter(({ group }) => this.#isIn(group));
  }

  make(name: string): Group {
    const group: Group = { kind: "group", id: groupId(this.#groups.length + 3), name: name.trim() };
    this.join(group);
    return group;
  }

  join(group: Group): void {
    if (this.#groups.every(({ id }) => id !== group.id)) {
      this.#groups = [...this.#groups, group];
    }
    if (!this.#isIn(group.id)) {
      this.#members = [...this.#members, { group: group.id, account: SAM }];
    }
  }

  remove({ group, account, mayGo }: { readonly group: GroupId; readonly account: AccountId; readonly mayGo: boolean }) {
    const isLast = this.#members.filter((each) => each.group === group).length === 1;
    if (this.#isIn(group) && (mayGo || !isLast)) {
      this.#members = this.#members.filter((each) => each.group !== group || each.account !== account);
      this.#groups = this.#groups.filter(({ id }) => this.#members.some((each) => each.group === id));
      this.#voices = this.#voices.filter((voice) => this.#groups.some(({ id }) => id === voice.group));
    }
  }

  leaveAll(): void {
    this.#voices = this.#voices.filter(({ whose }) => whose !== "yours");
    for (const { id } of this.theirs) {
      this.remove({ group: id, account: SAM, mayGo: true });
    }
  }

  deleteVoice(which: WhichVoice): void {
    this.#changeVoice(which, () => []);
  }

  claimVoice(which: WhichVoice, whose: VoiceInGroup["whose"]): void {
    this.#changeVoice(which, (voice) => [voice.whose === "someones" ? voice : { ...voice, whose }]);
  }

  mayHappen(): readonly Possible[] {
    const removals = this.theirs.map(({ id, name }) =>
      elsewhere(`Ida removes them from ${name}`, () => this.remove({ group: id, account: SAM, mayGo: true })),
    );
    const voices = this.voices.flatMap(({ group, id, name, whose }) => {
      const which = { group, voice: id };
      const deletes = elsewhere(`Ida deletes the voice of ${name}`, () => this.deleteVoice(which));
      const claims = elsewhere(`Ida says the voice of ${name} is hers`, () => this.claimVoice(which, "someones"));
      return whose === "nobodys" && this.#hasMembers ? [deletes, claims] : [deletes];
    });
    return this.#hasMembers ? [...removals, ...voices] : voices;
  }

  #changeVoice({ group, voice }: WhichVoice, change: (voice: VoiceInGroup) => readonly VoiceInGroup[]): void {
    if (this.#isIn(group)) {
      this.#voices = this.#voices.flatMap((each) =>
        each.group === group && each.id === voice ? change(each) : [each],
      );
    }
  }

  #isIn(group: GroupId): boolean {
    return !this.#hasMembers || this.#members.some((each) => each.group === group && each.account === SAM);
  }
}
