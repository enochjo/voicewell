import type { GuestKey, PageKey } from "../wire/front_desk_asks";
import { COPY_LINK, type Copying, copyingFailed, copyingOver, copyingWorked, copyLabelFor } from "./copying";
import type { Effect } from "./effect";
import { pageKeyIn } from "./front_desk";
import type { InvitationHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { changes, type StepTo, stays } from "./machine";
import { seenIn } from "./over";
import { sessionTold } from "./place";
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

function besideTheLink(effectsOf: (tapped: LinkTapped) => readonly Effect[]): AtPlaces<readonly [LinkTapped]> {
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
      return { stands: false, link: null, over: false, sends: null, copyLabel: COPY_LINK };
    case "starting_up":
    case "joining":
    case "in_session": {
      const link = linkWith({ guestKey: sessionTold(place.session)?.guest_key ?? null, pageAddress });
      const stands = link !== null || startWaitedOn(place);
      return { stands, link, over: false, sends: link, copyLabel: copyLabelFor(place.copying) };
    }
    case "session_ended": {
      const link = linkWith({ guestKey: seenIn(place.was)?.guestKey ?? null, pageAddress });
      return { stands: link !== null, link, over: true, sends: null, copyLabel: COPY_LINK };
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
