// The Invite link: the Guests' key it carries, what it says, and sharing and copying it.
import type { Place } from "./place";
import { type Handlers, unchanged } from "./step";

/** Something that happened to the Invite link. */
export type InvitationHappening =
  // The person tapped Copy link or Share link, for the Invite link `link`.
  | { readonly kind: "copy_link_tapped"; readonly link: string }
  | { readonly kind: "share_link_tapped"; readonly link: string }
  | { readonly kind: "link_copied" }
  // Copied has shown for its time.
  | { readonly kind: "copied_over" };

/** What the page does on each. */
export const invitationHandlers: Handlers<InvitationHappening> = {
  copy_link_tapped: (place, { link }) => ({ place, effects: [{ kind: "copy", text: link }] }),
  share_link_tapped: (place, { link }) => ({ place, effects: [{ kind: "share", link }] }),
  // The session may have ended since.
  link_copied: (place) => {
    const copied = withCopied(place, true);
    return copied === null
      ? unchanged(place)
      : { place: copied, effects: [{ kind: "later", seconds: COPIED_FOR, happening: { kind: "copied_over" } }] };
  },
  copied_over: (place) => ({ place: withCopied(place, false) ?? place, effects: [] }),
};

// How long Copy link says it copied, in seconds. Guessed.
const COPIED_FOR = 2;

// What an Invite link calls the Guests' key, in the part after #, which no browser sends or logs.
const GUEST_KEY = "key";

/** The Guests' key the Invite link `pageAddress` carries; null for any other address. */
export function invitedBy(pageAddress: string): string | null {
  return new URLSearchParams(new URL(pageAddress).hash.slice(1)).get(GUEST_KEY);
}

/** What the Invite link says. */
interface InviteShown {
  // Null until it is known.
  readonly link: string | null;
  // Whether its session is over, so the link, though still shown, invites no one.
  readonly over: boolean;
  // What Copy link says: for a moment, that it copied.
  readonly copyLabel: "Copy link" | "Copied";
}

/** @public What the Invite link on `place` says, for the Phone page opened at `pageAddress`. */
export function inviteShown(place: Place, pageAddress: string): InviteShown {
  const session = place.kind === "start" ? null : place.kind === "session_ended" ? place.wasIn?.session : place.session;
  const known = typeof session === "object" ? session : null;
  return {
    link: known === null ? null : linkWith(known.guest_key, pageAddress),
    over: place.kind === "session_ended",
    copyLabel: "copied" in place && place.copied ? "Copied" : "Copy link",
  };
}

// The Invite link carrying `guestKey`, on the page's own address, `pageAddress`.
function linkWith(guestKey: string, pageAddress: string): string {
  const link = new URL(pageAddress);
  link.search = "";
  link.hash = new URLSearchParams({ [GUEST_KEY]: guestKey }).toString();
  return link.toString();
}

// `place` with its Invite link `copied` or not; null where there is none to copy.
function withCopied(place: Place, copied: boolean): Place | null {
  return "copied" in place ? { ...place, copied } : null;
}
