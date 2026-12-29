import type { OnItsWay, StartStage, YourSession } from "../wire/front_desk_asks";
import { type Beginning, changes, machine, type StateOf, type StepTo } from "./machine";

type KnownStands =
  | { readonly kind: "start_tap" }
  | { readonly kind: "invite_link" }
  | { readonly kind: "kept_key" }
  | { readonly kind: "yours"; readonly session: YourSession }
  | { readonly kind: "on_its_way"; readonly told: OnItsWay };

interface KnownLeadsTo {
  readonly start_tap: "yours" | "on_its_way";
  readonly invite_link: "on_its_way";
  readonly kept_key: "on_its_way";
  readonly yours: "on_its_way";
  readonly on_its_way: never;
}

export type SessionKnown = StateOf<KnownStands>;

type KnownAt<Kind extends SessionKnown["kind"]> = Extract<SessionKnown, { readonly kind: Kind }>;

const { begins, goes } = machine<KnownStands, KnownLeadsTo, "start_tap" | "invite_link" | "kept_key" | "yours">(null);

export const knownByStartTap: Beginning<KnownAt<"start_tap">> = begins({ kind: "start_tap" }, []);

export const knownByInviteLink: Beginning<KnownAt<"invite_link">> = begins({ kind: "invite_link" }, []);

export const knownByKeptKey: Beginning<KnownAt<"kept_key">> = begins({ kind: "kept_key" }, []);

export const knownAgain = (session: YourSession): Beginning<KnownAt<"yours">> => begins({ kind: "yours", session }, []);

export const knownToBeYours = (was: KnownAt<"start_tap">, session: YourSession): StepTo<KnownAt<"yours">> =>
  goes(was, { kind: "yours", session }, []);

export function knownOnItsWay(was: SessionKnown, told: OnItsWay): StepTo<KnownAt<"on_its_way">> {
  switch (was.kind) {
    case "start_tap":
    case "invite_link":
    case "kept_key":
    case "yours":
      return goes(was, { kind: "on_its_way", told }, []);
    case "on_its_way":
      return changes(was, { told }, []);
  }
}

export function sessionTold(known: SessionKnown): YourSession | null {
  switch (known.kind) {
    case "start_tap":
    case "invite_link":
    case "kept_key":
      return null;
    case "yours":
      return known.session;
    case "on_its_way":
      return known.told.session;
  }
}

export function stageTold(known: SessionKnown): StartStage | null {
  switch (known.kind) {
    case "start_tap":
    case "invite_link":
    case "kept_key":
    case "yours":
      return null;
    case "on_its_way":
      return known.told.stage;
  }
}

export function isHosted(known: SessionKnown): boolean {
  switch (known.kind) {
    case "start_tap":
      return true;
    case "invite_link":
    case "kept_key":
      return false;
    case "yours":
    case "on_its_way":
      return sessionTold(known)?.hosting === true;
  }
}
