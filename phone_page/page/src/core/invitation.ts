import type { GuestKey, PageKey } from "../wire/front_desk_asks";
import { pageKeyIn } from "./front_desk";
import type { InvitationHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { type Copying, seenIn, sessionTold } from "./place";
import { startWaitedOn } from "./start_up";
import { type AtPlaces, type Effect, type Handlers, mayComeLate, mayComeLateAndStill, onlyHappensAt } from "./step";

const COPYING_TOLD_FOR_SECONDS = 2;

export const invitationHandlers: Handlers<InvitationHappening> = {
  copy_link_tapped: onlyHappensAt(besideTheLink(({ link }) => [{ kind: "copy", text: link }])),
  share_link_tapped: onlyHappensAt(besideTheLink(({ link }) => [{ kind: "share", link }])),
  link_not_shared: mayComeLateAndStill((_, { link }) => [{ kind: "copy", text: link }], {}),
  link_copied: mayComeLate(toldOfCopying("copied")),
  link_not_copied: mayComeLate(toldOfCopying("failed")),
  copied_over: mayComeLate(copyingShown(null, [])),
};

type LinkTapped = Extract<InvitationHappening, { readonly kind: "copy_link_tapped" | "share_link_tapped" }>;

function besideTheLink(effectsOf: (tapped: LinkTapped) => readonly Effect[]): AtPlaces<readonly [LinkTapped]> {
  return {
    starting_up: (place, tapped) => ({ to: place, effects: effectsOf(tapped) }),
    joining: (place, tapped) => ({ to: place, effects: effectsOf(tapped) }),
    in_session: (place, tapped) => ({ to: place, effects: effectsOf(tapped) }),
  };
}

function toldOfCopying(copying: Copying): AtPlaces<readonly []> {
  return copyingShown(copying, [
    { kind: "later", seconds: COPYING_TOLD_FOR_SECONDS, happening: { kind: "copied_over" } },
  ]);
}

function copyingShown(copying: Copying, effects: readonly Effect[]): AtPlaces<readonly []> {
  return {
    starting_up: (place) => ({ to: { ...place, copying }, effects }),
    joining: (place) => ({ to: { ...place, copying }, effects }),
    in_session: (place) => ({ to: { ...place, copying }, effects }),
  };
}

const GUEST_KEY = "key";

export function invitedBy(pageAddress: string): PageKey | null {
  return pageKeyIn(new URLSearchParams(new URL(pageAddress).hash.slice(1)).get(GUEST_KEY));
}

interface InviteShown {
  readonly stands: boolean;
  readonly link: string | null;
  readonly over: boolean;
  readonly sends: string | null;
  readonly copyLabel: string;
}

export function inviteShown(page: PageHeld, pageAddress: string): InviteShown {
  const { place } = pageIn(page);
  switch (place.kind) {
    case "start":
      return { stands: false, link: null, over: false, sends: null, copyLabel: copyLabelFor(null) };
    case "starting_up":
    case "joining":
    case "in_session": {
      const link = linkWith({ guestKey: sessionTold(place.session)?.guest_key ?? null, pageAddress });
      const stands = link !== null || startWaitedOn(place);
      return { stands, link, over: false, sends: link, copyLabel: copyLabelFor(place.copying) };
    }
    case "session_ended": {
      const link = linkWith({ guestKey: seenIn(place.was)?.guestKey ?? null, pageAddress });
      return { stands: link !== null, link, over: true, sends: null, copyLabel: copyLabelFor(null) };
    }
  }
}

interface LinkWith {
  readonly guestKey: GuestKey | null;
  readonly pageAddress: string;
}

function linkWith({ guestKey, pageAddress }: LinkWith): string | null {
  if (guestKey === null) {
    return null;
  }
  const link = new URL(pageAddress);
  link.search = "";
  link.hash = new URLSearchParams({ [GUEST_KEY]: guestKey }).toString();
  return link.toString();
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
