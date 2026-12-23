// The Invite link: what it carries, what it says, and sharing and copying it.
import type { Inviting, Place } from "./place";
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

// What an Invite link calls the Session address and the invite, in its hidden part.
const SESSION_ADDRESS = "session_address";
const INVITE = "invite";

/** The Invite link into the session at the Session address `session_address`, carrying `invite`. */
export function inviteTo({
  session_address,
  invite,
}: {
  readonly session_address: string;
  readonly invite: string;
}): Inviting {
  return { sessionAddress: session_address, invite, copied: false };
}

/** What the Invite link `pageAddress` lets a Phone into; null for any other address. */
export function invitedBy(pageAddress: string): Inviting | null {
  const hidden = new URLSearchParams(new URL(pageAddress).hash.slice(1));
  const session_address = hidden.get(SESSION_ADDRESS);
  const invite = hidden.get(INVITE);
  return session_address === null || invite === null ? null : inviteTo({ session_address, invite });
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
  const to = place.kind === "start" ? null : place.inviting;
  const over = place.kind === "session_ended";
  return {
    link: to === null ? null : linkInto(to, pageAddress),
    over,
    copyLabel: !over && to?.copied ? "Copied" : "Copy link",
  };
}

// The Invite link that lets a Phone in as `to` says, on the page's own address, `pageAddress`.
function linkInto(to: Inviting, pageAddress: string): string {
  const link = new URL(pageAddress);
  link.search = "";
  link.hash = new URLSearchParams({ [SESSION_ADDRESS]: to.sessionAddress, [INVITE]: to.invite }).toString();
  return link.toString();
}

// `place` with its Invite link `copied` or not; null where there is none to copy.
function withCopied(place: Place, copied: boolean): Place | null {
  switch (place.kind) {
    case "starting_up":
    case "joining":
    case "in_session":
      return place.inviting === null ? null : { ...place, inviting: { ...place.inviting, copied } };
    case "start":
    case "session_ended":
      return null;
  }
}
