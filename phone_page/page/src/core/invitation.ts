import type { YourSession } from "../world/front_desk_asks";
import type { InvitationHappening } from "./happening";
import type { Copying, Place } from "./place";
import { startWaitedOn } from "./start_up";
import { type Handlers, type Step, unchanged } from "./step";

export const invitationHandlers: Handlers<InvitationHappening> = {
  copy_link_tapped: (place, { link }) => ({ place, effects: [{ kind: "copy", text: link }] }),
  share_link_tapped: (place, { link }) => ({ place, effects: [{ kind: "share", link }] }),
  link_copied: (place) => toldOfCopying(place, "copied"),
  link_not_copied: (place) => toldOfCopying(place, "failed"),
  copied_over: (place) => ({ place: withCopying(place, null) ?? place, effects: [] }),
};

const COPYING_TOLD_FOR = 2;

function toldOfCopying(place: Place, copying: Copying): Step {
  const told = withCopying(place, copying);
  return told === null
    ? unchanged(place)
    : { place: told, effects: [{ kind: "later", seconds: COPYING_TOLD_FOR, happening: { kind: "copied_over" } }] };
}

const GUEST_KEY = "key";

export function invitedBy(pageAddress: string): string | null {
  return new URLSearchParams(new URL(pageAddress).hash.slice(1)).get(GUEST_KEY);
}

interface InviteShown {
  readonly stands: boolean;
  readonly link: string | null;
  readonly over: boolean;
  readonly sends: string | null;
  readonly copyLabel: string;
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
    copyLabel: copyLabelFor("copying" in place ? place.copying : null),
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

function withCopying(place: Place, copying: Copying): Place | null {
  return "copying" in place ? { ...place, copying } : null;
}

function copyLabelFor(copying: Copying): string {
  switch (copying) {
    case "copied":
      return "Copied";
    case "failed":
      return "Couldn't copy";
    case null:
      return "Copy link";
  }
}
