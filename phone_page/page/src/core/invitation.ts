import { HOST_LINK_MARK, type SignInMark } from "../wire/front_desk_asks";
import type { GuestKey } from "../wire/keys";
import { named } from "../wire/read";
import type { InvitationHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { type Copying, isHeardOf, type Place } from "./place";
import type { HostLink } from "./sign_in";
import { startWaitedOn } from "./start_up";
import { type Handlers, type Step, unchanged } from "./step";

export const invitationHandlers: Handlers<InvitationHappening> = {
  copy_link_tapped: (place, { link }) => copyingLink(place, link),
  share_link_tapped: (place, { link }) => ({ place, effects: [{ kind: "share", link }] }),
  link_not_shared: (place, { link }) => copyingLink(place, link),
  link_copied: (place) => toldOfCopying(place, { went: "copied" }),
  link_not_copied: (place) => toldOfCopying(place, { went: "failed" }),
  copied_over: (place, { begunFor }) =>
    "copying" in place && place.copying === begunFor
      ? { place: { ...place, copying: null }, effects: [] }
      : unchanged(place),
};

function copyingLink(place: Place, link: string): Step {
  return { place, effects: [{ kind: "copy", text: link }] };
}

const COPYING_TOLD_FOR_SECONDS = 2;

function toldOfCopying(place: Place, copying: Copying): Step {
  return "copying" in place
    ? {
        place: { ...place, copying },
        effects: [
          { kind: "later", seconds: COPYING_TOLD_FOR_SECONDS, happening: { kind: "copied_over", begunFor: copying } },
        ],
      }
    : unchanged(place);
}

const GUEST_KEY = "key";

export function invitedBy(pageAddress: string): GuestKey | null {
  const key = carriedBy({ pageAddress, name: GUEST_KEY });
  return key === null ? null : named<GuestKey>(key);
}

export function hostLinkIn(pageAddress: string): HostLink | null {
  const mark = carriedBy({ pageAddress, name: HOST_LINK_MARK });
  return mark === null ? null : { mark: named<SignInMark>(mark) };
}

function carriedBy({ pageAddress, name }: { readonly pageAddress: string; readonly name: string }): string | null {
  return new URLSearchParams(new URL(pageAddress).hash.slice(1)).get(name);
}

export interface InviteShown {
  readonly stands: boolean;
  readonly link: string | null;
  readonly over: boolean;
  readonly sends: string | null;
  readonly copyLabel: string;
}

export function inviteShown(page: PageHeld): InviteShown {
  const { address, place } = pageIn(page);
  const guestKey = guestKeyKnown(place);
  const link = guestKey === null ? null : linkWith({ guestKey, pageAddress: address });
  const over = place.kind === "session_ended";
  return {
    stands: guestKey !== null || startWaitedOn(place),
    link,
    over,
    sends: over ? null : link,
    copyLabel: copyLabelFor("copying" in place ? place.copying : null),
  };
}

function guestKeyKnown(place: Place): GuestKey | null {
  if (place.kind === "start") {
    return null;
  }
  if (place.kind === "session_ended") {
    return place.was.kind === "unseen" ? null : place.was.guestKey;
  }
  return isHeardOf(place.session) ? place.session.guest_key : null;
}

function linkWith({ guestKey, pageAddress }: { readonly guestKey: GuestKey; readonly pageAddress: string }): string {
  const link = new URL(pageAddress);
  link.search = "";
  link.hash = new URLSearchParams({ [GUEST_KEY]: guestKey }).toString();
  return link.toString();
}

function copyLabelFor(copying: Copying | null): string {
  switch (copying?.went) {
    case "copied":
      return "Copied";
    case "failed":
      return "Couldn't copy";
    case undefined:
      return "Copy link";
  }
}
