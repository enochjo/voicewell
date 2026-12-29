import type { GuestKey, PageKey } from "../wire/front_desk_asks";
import { COPY_LINK, type Copying, copyingFailed, copyingOver, copyingWorked, copyLabelFor } from "./copying";
import type { EffectAtAnyTime } from "./effect";
import { pageKeyIn } from "./front_desk";
import type { InvitationHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { changes, type StepTo, stays } from "./machine";
import { guestKeyIn } from "./over";
import type { PlaceOf } from "./place";
import { sessionTold } from "./session_known";
import { startWaitedOn } from "./start_up";
import { type AtPlaces, type Handlers, mayComeLate, mayComeLateAndStill, onlyHappensAt } from "./step";

export const invitationHandlers: Handlers<InvitationHappening> = {
  copy_link_tapped: onlyHappensAt(besideTheLink(({ link }) => [{ kind: "copy", text: link }])),
  share_link_tapped: onlyHappensAt(besideTheLink(({ link }) => [{ kind: "share", link }])),
  link_not_shared: mayComeLateAndStill((_, { link }) => [{ kind: "copy", text: link }], {}),
  link_copied: mayComeLate(copyingNow(copyingWorked)),
  link_not_copied: mayComeLate(copyingNow(copyingFailed)),
  copied_over: mayComeLate(copyingNow(copyingOver)),
};

type LinkTapped = Extract<InvitationHappening, { readonly kind: "copy_link_tapped" | "share_link_tapped" }>;

function besideTheLink(effectsOf: (tapped: LinkTapped) => readonly EffectAtAnyTime[]): AtPlaces<readonly [LinkTapped]> {
  return {
    starting_up: (place, tapped) => stays(place, effectsOf(tapped)),
    joining: (place, tapped) => stays(place, effectsOf(tapped)),
    in_session: (place, tapped) => stays(place, effectsOf(tapped)),
  };
}

function copyingNow(moves: (was: Copying) => StepTo<Copying>): AtPlaces<readonly []> {
  return {
    starting_up: (place) => changes(place, { copying: moves(place.copying) }, []),
    joining: (place) => changes(place, { copying: moves(place.copying) }, []),
    in_session: (place) => changes(place, { copying: moves(place.copying) }, []),
  };
}

const GUEST_KEY = "key";

export function invitedBy(pageAddress: URL): PageKey | null {
  return pageKeyIn(new URLSearchParams(pageAddress.hash.slice(1)).get(GUEST_KEY));
}

type InviteShown =
  | { readonly kind: "open"; readonly link: string | null; readonly copyLabel: string }
  | { readonly kind: "over"; readonly link: string; readonly copyLabel: string };

export function inviteShown(page: PageHeld, pageAddress: URL): InviteShown | null {
  const { place } = pageIn(page);
  switch (place.kind) {
    case "start":
      return null;
    case "starting_up":
      return openShown(place, linkWith({ guestKey: sessionTold(place.known)?.guest_key ?? null, pageAddress }));
    case "joining":
    case "in_session":
      return openShown(place, linkWith({ guestKey: place.ready.session.guest_key, pageAddress }));
    case "session_ended": {
      const link = linkWith({ guestKey: guestKeyIn(place.was), pageAddress });
      return link === null ? null : { kind: "over", link, copyLabel: COPY_LINK };
    }
  }
}

const openShown = (
  place: PlaceOf<"starting_up" | "joining" | "in_session">,
  link: string | null,
): InviteShown | null =>
  link === null && !startWaitedOn(place) ? null : { kind: "open", link, copyLabel: copyLabelFor(place.copying) };

interface LinkWith {
  readonly guestKey: GuestKey | null;
  readonly pageAddress: URL;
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
