import type { YourSession } from "../world/front_desk_asks";
import type { InvitationHappening } from "./happening";
import type { Place } from "./place";
import { startWaitedOn } from "./start_up";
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
  readonly stands: boolean;
  readonly link: string | null;
  readonly over: boolean;
  readonly sends: string | null;
  readonly copyLabel: "Copy link" | "Copied";
}

export function inviteShown(place: Place, pageAddress: string): InviteShown {
  const known = sessionKnown(place);
  const link = known === null ? null : linkWith(known.guest_key, pageAddress);
  const over = place.kind === "session_ended";
  return {
    stands: known !== null || startWaitedOn(place),
    link,
    over,
    sends: over ? null : link,
    copyLabel: "copied" in place && place.copied ? "Copied" : "Copy link",
  };
}

function sessionKnown(place: Place): YourSession | null {
  if (place.kind === "start") {
    return null;
  }
  if (place.kind === "session_ended") {
    return place.wasIn?.session ?? null;
  }
  return typeof place.session === "object" ? place.session : null;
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
