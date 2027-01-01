import type { AnswerTo } from "../page/src/core/front_desk";
import type { AllRoomsBusy, Group, YourSession } from "../page/src/wire/front_desk_asks";
import type { GuestKey, HostKey, SessionKey } from "../page/src/wire/keys";
import { named } from "../page/src/wire/read";
import { aReceipt, everyRoomBusy, GUEST_KEY } from "../played_page";
import { helps, may, type Possible, seldom } from "./possible";
import { PlayedSession } from "./session";

type Starter = "this phone" | "their other phone" | "Ida";

interface Hosted {
  readonly by: Starter;
  readonly hostKey: HostKey;
  readonly guestKey: GuestKey;
  readonly group: Group;
  readonly address: string;
  readonly talk: PlayedSession;
  readonly stage: "renting" | "setting_up" | "live" | "leaving" | "over" | "failed";
  readonly wasLive: boolean;
}

interface Joined {
  readonly joins: Hosted;
  readonly by: SessionKey;
}

interface KindOfHosting {
  readonly costsCredits: boolean;
  readonly beginsAs: "renting" | "live";
  readonly endsAs: "leaving" | "over";
  readonly startedWhile: (on: readonly Hosted[], group: Group) => Joined | AllRoomsBusy | null;
}

export const ON_VOICEWELL_STREAM: KindOfHosting = {
  costsCredits: true,
  beginsAs: "renting",
  endsAs: "leaving",
  startedWhile: (on, group) => {
    const same = on.find((each) => each.group.id === group.id);
    return same === undefined ? null : { joins: same, by: same.guestKey };
  },
};

export const ON_THEIR_OWN_MACHINE: KindOfHosting = {
  costsCredits: false,
  beginsAs: "live",
  endsAs: "over",
  startedWhile: ([on], group) => {
    if (on === undefined) {
      return null;
    }
    return on.group.id === group.id
      ? { joins: on, by: on.hostKey }
      : { kind: "all_rooms_busy", why: `Your session with ${on.group.name} is still on. End it first.` };
  },
};

interface SessionsGiven {
  readonly kind: KindOfHosting;
  readonly isTranslated: boolean;
}

const ELSEWHERE = [
  { by: "Ida", hostKey: named<HostKey>("idas-host-key"), guestKey: GUEST_KEY },
  { by: "their other phone", hostKey: named<HostKey>("other-host-key"), guestKey: named<GuestKey>("other-guest-key") },
] as const;

const guestOf = (hostKey: HostKey) => named<GuestKey>(`guest-of-${hostKey}`);

const isOn = ({ stage }: Hosted) => stage === "renting" || stage === "setting_up" || stage === "live";

export class SessionsHosted {
  readonly #given: SessionsGiven;
  #all: readonly Hosted[] = [];
  #endedBeforeStart: readonly HostKey[] = [];

  constructor(given: SessionsGiven) {
    this.#given = given;
  }

  start(group: Group, hostKey: HostKey): YourSession {
    const guestKey = guestOf(hostKey);
    return this.#yours(hostKey, this.#add({ by: "this phone", group, hostKey, guestKey }));
  }

  endedBeforeStart(group: Group, hostKey: HostKey): YourSession | null {
    return this.#endedBeforeStart.includes(hostKey)
      ? this.#yours(hostKey, { hostKey, guestKey: guestOf(hostKey), group })
      : null;
  }

  startedWhileOn(group: Group, hostKey: HostKey): YourSession | AllRoomsBusy | null {
    const known = this.#withKey(hostKey);
    if (known !== undefined) {
      return this.#yours(hostKey, known);
    }
    const met = this.#given.kind.startedWhile(this.#on, group);
    return met !== null && "joins" in met ? this.#yours(met.by, met.joins) : met;
  }

  progress(key: SessionKey): AnswerTo<"follow_start"> {
    const hosted = this.#withKey(key);
    if (hosted === undefined) {
      return { kind: "session_over", was_live: false };
    }
    const { stage, wasLive, address } = hosted;
    const session = this.#yours(key, hosted);
    switch (stage) {
      case "renting":
      case "setting_up":
        return { kind: "on_its_way", session, stage, elapsed_seconds: 5, expected_seconds: 180 };
      case "live":
        return { kind: "ready", session, address };
      case "failed":
        return { kind: "start_failed", why: everyRoomBusy.why };
      case "leaving":
      case "over":
        return { kind: "session_over", was_live: wasLive };
    }
  }

  end(hostKey: HostKey): void {
    const ending = this.#all.find((each) => each.hostKey === hostKey);
    if (ending === undefined) {
      this.#endedBeforeStart = [...this.#endedBeforeStart, hostKey];
    } else if (isOn(ending)) {
      this.#change(ending, { stage: this.#given.kind.endsAs });
      ending.talk.ends();
    }
  }

  receipt(hostKey: HostKey): AnswerTo<"see_receipt"> {
    return this.#withKey(hostKey)?.stage === "over" ? aReceipt : { kind: "no_receipt_yet" };
  }

  openTo(guestKey: GuestKey): Group | null {
    const hosted = this.#withKey(guestKey);
    return hosted?.stage === "live" ? hosted.group : null;
  }

  isHostedBy(...starters: readonly Starter[]): boolean {
    return this.#all.some((each) => isOn(each) && starters.includes(each.by));
  }

  hasOpenBillOf(...starters: readonly Starter[]): boolean {
    return this.#all.some((each) => (isOn(each) || each.stage === "leaving") && starters.includes(each.by));
  }

  reached({ address, key }: { readonly address: string; readonly key: SessionKey }) {
    const hosted = this.#withKey(key);
    return hosted?.stage === "live" && new URL(hosted.address).host === new URL(address).host
      ? { talk: hosted.talk, hosts: key === hosted.hostKey }
      : null;
  }

  mayHappen(): readonly Possible[] {
    return this.#all.flatMap((hosted) => this.#mayHappenTo(hosted));
  }

  mayStartElsewhere(group: Group): readonly Possible[] {
    return ELSEWHERE.filter(({ by }) => this.#all.every((each) => each.by !== by))
      .filter(() => this.#given.kind.startedWhile(this.#on, group) === null)
      .map(({ by, hostKey, guestKey }) =>
        seldom(
          may({ sort: "a session starts elsewhere", says: `${by} starts a session with ${group.name}` }, () =>
            this.#add({ by, group, hostKey, guestKey }),
          ),
        ),
      );
  }

  #mayHappenTo(hosted: Hosted): readonly Possible[] {
    const whose = `the session of ${hosted.by}`;
    const goesOn = (what: string, to: Partial<Hosted>) =>
      may({ sort: "a session goes on", says: `${whose} ${what}` }, () => this.#change(hosted, to));
    const fails = seldom(
      may({ sort: "a start fails", says: `${whose} gets no GPU` }, () => this.#change(hosted, { stage: "failed" })),
    );
    switch (hosted.stage) {
      case "renting":
        return [helps(goesOn("gets a GPU", { stage: "setting_up" })), fails];
      case "setting_up":
        return [helps(goesOn("goes live", { stage: "live", wasLive: true })), fails];
      case "live": {
        const ends = may({ sort: "a session ends", says: `${whose} is ended elsewhere` }, () =>
          this.end(hosted.hostKey),
        );
        return [seldom(ends), ...hosted.talk.mayHappen()];
      }
      case "leaving":
        return [helps(goesOn("has its bill closed", { stage: "over" }))];
      case "over":
      case "failed":
        return [];
    }
  }

  #add(started: Pick<Hosted, "by" | "group" | "hostKey" | "guestKey">): Hosted {
    const { isTranslated, kind } = this.#given;
    const talk = new PlayedSession({ isTranslated, endedByHost: () => this.end(started.hostKey) });
    const address = `https://session-${this.#all.length + 1}.voicewell.test`;
    const added: Hosted = { ...started, address, talk, stage: kind.beginsAs, wasLive: false };
    this.#all = [...this.#all, added];
    return added;
  }

  #change(hosted: Hosted, to: Partial<Hosted>): void {
    this.#all = this.#all.map((each) => (each === hosted ? { ...each, ...to } : each));
  }

  #withKey(key: SessionKey): Hosted | undefined {
    return this.#all.find(({ hostKey, guestKey }) => key === hostKey || key === guestKey);
  }

  get #on(): readonly Hosted[] {
    return this.#all.filter(isOn);
  }

  #yours(key: SessionKey, { hostKey, guestKey, group }: Pick<Hosted, "hostKey" | "guestKey" | "group">): YourSession {
    const its = { guest_key: guestKey, group_name: group.name } as const;
    return key === hostKey
      ? { kind: "hosting", host_key: hostKey, costs_credits: this.#given.kind.costsCredits, ...its }
      : { kind: "visiting", ...its };
  }
}
