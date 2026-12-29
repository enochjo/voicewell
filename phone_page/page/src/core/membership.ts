import type { GuestKey } from "../wire/front_desk_asks";
import { type AnswerTo, UNREACHED } from "./front_desk";
import type { MembershipHappening } from "./happening";
import { type PageHeld, pageIn, placeIn } from "./held";
import { changes, type StepTo, standing, stays } from "./machine";
import {
  type Membership,
  type MembershipAt,
  membershipAsked,
  membershipGiven,
  membershipOfferedAgain,
  membershipRefused,
  membershipUnreached,
} from "./offer";
import { type Place, sessionOn } from "./place";
import { accountIn, type GoogleButtonShown, googleButtonIn, type SignInState } from "./sign_in";
import { type Handlers, mayComeLateFor, onlyHappensAt, type PlaceAnswers } from "./step";

export const membershipHandlers: Handlers<MembershipHappening> = {
  become_member_tapped: onlyHappensAt({
    in_session: (place, _, signIn) => {
      const { sign_in } = standing(signIn, "signed_in").told;
      const join = { kind: "become_a_member", sign_in, guest_key: place.ready.session.guest_key } as const;
      const offered = standing(place.membership, "offered", "refused", "unreached");
      return changes(place, { membership: membershipAsked(offered, join) }, []);
    },
  }),
};

export const membershipAnswers: PlaceAnswers<"become_a_member"> = {
  become_a_member: mayComeLateFor((place, _, { asked }) => guestKeyAt(place) === asked.guest_key, {
    in_session: (place, answer) => {
      const { membership } = place;
      switch (membership.kind) {
        case "asking":
          return changes(place, { membership: afterAsked(membership, answer) }, []);
        case "offered":
        case "refused":
        case "unreached":
        case "member":
        case "hosting":
          return stays(place, []);
      }
    },
  }),
};

const guestKeyAt = (place: Place): GuestKey | null => sessionOn(place)?.ready.session.guest_key ?? null;

function afterAsked(asked: MembershipAt<"asking">, answer: AnswerTo<"become_a_member"> | null): StepTo<Membership> {
  switch (answer?.kind) {
    case undefined:
      return membershipUnreached(asked);
    case "membership_refused":
      return membershipRefused(asked, answer);
    case "became_a_member":
      return membershipGiven(asked, answer);
    case "signed_out":
      return membershipOfferedAgain(asked);
  }
}

const OFFER =
  "Become a Member to host this Group's sessions too. You don't need to be one for the Group to remember your voice.";

type MembershipButton = GoogleButtonShown | { readonly kind: "become_a_member"; readonly ready: boolean };

export interface MembershipShown {
  readonly offer: string;
  readonly note: string | null;
  readonly button: MembershipButton | null;
}

export function membershipShown(page: PageHeld): MembershipShown | null {
  const { membership } = placeIn(page, "in_session");
  switch (membership.kind) {
    case "hosting":
      return null;
    case "offered":
    case "asking":
    case "refused":
    case "unreached":
    case "member":
      return { offer: OFFER, note: noteOn(membership), button: buttonFor(membership, pageIn(page).signIn) };
  }
}

function noteOn(membership: Membership): string | null {
  switch (membership.kind) {
    case "hosting":
    case "offered":
      return null;
    case "asking":
      return "Joining";
    case "refused":
      return membership.told.why;
    case "unreached":
      return UNREACHED;
    case "member":
      return `You're a Member of ${membership.told.group.name}. It's on your Start now.`;
  }
}

function buttonFor(membership: Membership, signIn: SignInState): MembershipButton | null {
  switch (membership.kind) {
    case "hosting":
    case "member":
      return null;
    case "offered":
    case "refused":
    case "unreached":
      return googleButtonIn(signIn) ?? { kind: "become_a_member", ready: accountIn(signIn) !== null };
    case "asking":
      return googleButtonIn(signIn) ?? { kind: "become_a_member", ready: false };
  }
}
