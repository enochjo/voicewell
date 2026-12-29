import type { GuestKey, HostKey } from "../wire/front_desk_asks";
import { type Beginning, changes, machine, type StateOf, type StepTo } from "./machine";
import { type ReceiptPart, receiptPreparing } from "./receipt";

interface Hosted {
  readonly key: HostKey;
  readonly guestKey: GuestKey;
  readonly receipt: ReceiptPart;
}

type OverStands =
  | ({ readonly kind: "ended_here" } & Hosted)
  | ({ readonly kind: "hosted" } & Hosted)
  | { readonly kind: "visited"; readonly guestKey: GuestKey }
  | { readonly kind: "unseen" }
  | { readonly kind: "ended_unseen" }
  | { readonly kind: "failed_unseen" };

interface OverLeadsTo {
  readonly ended_here: never;
  readonly hosted: never;
  readonly visited: never;
  readonly unseen: never;
  readonly ended_unseen: never;
  readonly failed_unseen: never;
}

export type SessionWas = StateOf<OverStands, OverLeadsTo>;

export type SessionWasAt<Kind extends SessionWas["kind"]> = Extract<SessionWas, { readonly kind: Kind }>;

const { begins } = machine<OverStands, OverLeadsTo, SessionWas["kind"]>(null);

type UnseenKind = "unseen" | "ended_unseen" | "failed_unseen";

export const wasUnseen: Readonly<Record<UnseenKind, Beginning<SessionWasAt<UnseenKind>>>> = {
  unseen: begins({ kind: "unseen" }, []),
  ended_unseen: begins({ kind: "ended_unseen" }, []),
  failed_unseen: begins({ kind: "failed_unseen" }, []),
};

export const wasVisited = (guestKey: GuestKey): Beginning<SessionWasAt<"visited">> =>
  begins({ kind: "visited", guestKey }, []);

type Keys = Pick<Hosted, "key" | "guestKey">;

export const wasHosted = ({ key, guestKey }: Keys): Beginning<SessionWasAt<"hosted">> =>
  begins({ kind: "hosted", key, guestKey, receipt: receiptPreparing(key) }, []);

export const wasEndedHere = ({ key, guestKey }: Keys): Beginning<SessionWasAt<"ended_here">> =>
  begins({ kind: "ended_here", key, guestKey, receipt: receiptPreparing(key) }, []);

export const receiptMoved = (
  was: SessionWasAt<"hosted" | "ended_here">,
  moves: (receipt: ReceiptPart) => StepTo<ReceiptPart>,
): StepTo<SessionWas> => changes(was, { receipt: moves(was.receipt) }, []);

export function hostedIn(was: SessionWas): SessionWasAt<"hosted" | "ended_here"> | null {
  switch (was.kind) {
    case "hosted":
    case "ended_here":
      return was;
    case "visited":
    case "unseen":
    case "ended_unseen":
    case "failed_unseen":
      return null;
  }
}

export function guestKeyIn(was: SessionWas): GuestKey | null {
  switch (was.kind) {
    case "hosted":
    case "ended_here":
    case "visited":
      return was.guestKey;
    case "unseen":
    case "ended_unseen":
    case "failed_unseen":
      return null;
  }
}

export const ENDED_LINE = "The session has ended.";
