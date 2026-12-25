import type { InvitationHappening } from "./happening";
import type { Place } from "./place";
import { type Handlers, unchanged } from "./step";

export const invitationHandlers: Handlers<InvitationHappening> = {
  copy_link_tapped: (place, { link }) => ({ place, effects: [{ kind: "copy", text: link }] }),
  share_link_tapped: (place, { link }) => ({ place, effects: [{ kind: "share", link }] }),
  link_copied: (place) => {
    const copied = withCopied(place, true);
    return copied === null
      ? unchanged(place)
      : { place: copied, effects: [{ kind: "later", seconds: COPIED_FOR, happening: { kind: "copied_over" } }] };
  },
  copied_over: (place) => ({ place: withCopied(place, false) ?? place, effects: [] }),
};

const COPIED_FOR = 2;

const GUEST_KEY = "key";

export function invitedBy(pageAddress: string): string | null {
  return new URLSearchParams(new URL(pageAddress).hash.slice(1)).get(GUEST_KEY);
}

interface InviteShown {
  readonly link: string | null;
  readonly over: boolean;
  readonly copyLabel: "Copy link" | "Copied";
}

export function inviteShown(place: Place, pageAddress: string): InviteShown {
  const session = place.kind === "start" ? null : place.kind === "session_ended" ? place.wasIn?.session : place.session;
  const known = typeof session === "object" ? session : null;
  return {
    link: known === null ? null : linkWith(known.guest_key, pageAddress),
    over: place.kind === "session_ended",
    copyLabel: "copied" in place && place.copied ? "Copied" : "Copy link",
  };
}

function linkWith(guestKey: string, pageAddress: string): string {
  const link = new URL(pageAddress);
  link.search = "";
  link.hash = new URLSearchParams({ [GUEST_KEY]: guestKey }).toString();
  return link.toString();
}

function withCopied(place: Place, copied: boolean): Place | null {
  return "copied" in place ? { ...place, copied } : null;
}
