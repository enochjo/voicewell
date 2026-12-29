import type { GuestKey, HostKey } from "../wire/front_desk_asks";
import { type Beginning, machine, type StateOf } from "./machine";
import { type ReceiptPart, receiptPreparing } from "./receipt";
import type { ConversationPart } from "./said";

interface WasIn {
  readonly guestKey: GuestKey;
  readonly conversation: ConversationPart;
}

interface Hosted extends WasIn {
  readonly kind: "hosted";
  readonly key: HostKey;
  readonly endedHere: boolean;
  readonly receipt: ReceiptPart;
}

interface Visited extends WasIn {
  readonly kind: "visited";
}

interface Unseen {
  readonly kind: "unseen";
  readonly notStarted: "ended" | "failed" | null;
}

type OverStands = Hosted | Visited | Unseen;

interface OverLeadsTo {
  readonly hosted: never;
  readonly visited: never;
  readonly unseen: never;
}

export type SessionWas = StateOf<OverStands>;

export type SessionWasAt<Kind extends SessionWas["kind"]> = Extract<SessionWas, { readonly kind: Kind }>;

const { begins } = machine<OverStands, OverLeadsTo, SessionWas["kind"]>(null);

export const wasUnseen = (notStarted: Unseen["notStarted"]): Beginning<SessionWasAt<"unseen">> =>
  begins({ kind: "unseen", notStarted }, []);

export const wasVisited = (was: WasIn): Beginning<SessionWasAt<"visited">> => begins({ ...was, kind: "visited" }, []);

export const wasHosted = (was: Omit<Hosted, "kind" | "receipt">): Beginning<SessionWasAt<"hosted">> =>
  begins({ ...was, kind: "hosted", receipt: receiptPreparing(was.key) }, []);

export function seenIn(was: SessionWas): SessionWasAt<"hosted" | "visited"> | null {
  switch (was.kind) {
    case "hosted":
    case "visited":
      return was;
    case "unseen":
      return null;
  }
}
