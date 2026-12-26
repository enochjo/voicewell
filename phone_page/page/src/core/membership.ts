import { type AnswerHandlers, type AnswerTo, asking, unreached } from "./front_desk";
import type { MembershipHappening } from "./happening";
import { type PageHeld, pageIn, placeIn } from "./held";
import type { Membership, Place } from "./place";
import { type GoogleButtonShown, googleButtonOf, type SignInState } from "./sign_in";
import { type Handlers, type Step, unchanged } from "./step";

export const membershipHandlers: Handlers<MembershipHappening> = {
  become_member_tapped: (place, _, signIn) => {
    if (place.kind !== "in_session" || signIn.kind !== "signed_in") {
      throw new Error(`The page got a happening for Become a Member while showing ${place.kind}, ${signIn.kind}`);
    }
    if (place.membership === null || !mayAsk(place.membership)) {
      return unchanged(place);
    }
    return {
      place: { ...place, membership: { kind: "asking" } },
      effects: [asking({ kind: "become_a_member", sign_in: signIn.sign_in, guest_key: place.key })],
    };
  },
};

export const membershipAnswers: AnswerHandlers<"become_a_member", Place, Step> = {
  become_a_member: (place, answer) =>
    place.kind === "in_session" && place.membership?.kind === "asking"
      ? { place: { ...place, membership: afterAsked(answer) }, effects: [] }
      : unchanged(place),
};

function afterAsked(answer: AnswerTo<"become_a_member"> | null): Membership {
  switch (answer?.kind) {
    case undefined:
      return { kind: "refused", why: unreached };
    case "membership_refused":
      return { kind: "refused", why: answer.why };
    case "became_a_member":
      return { kind: "member", group: answer.group.name };
    case "signed_out":
      return { kind: "offered" };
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
  return membership === null
    ? null
    : { offer: OFFER, note: noteOn(membership), button: buttonFor(membership, pageIn(page).signIn) };
}

function noteOn(membership: Membership): string | null {
  switch (membership.kind) {
    case "offered":
      return null;
    case "asking":
      return "Joining";
    case "refused":
      return membership.why;
    case "member":
      return `You're a Member of ${membership.group}. It's on your Start now.`;
  }
}

function buttonFor(membership: Membership, signIn: SignInState): MembershipButton | null {
  if (membership.kind === "member") {
    return null;
  }
  return signIn.kind === "signed_out"
    ? googleButtonOf(signIn)
    : { kind: "become_a_member", ready: signIn.kind === "signed_in" && mayAsk(membership) };
}

const mayAsk = ({ kind }: Membership) => kind === "offered" || kind === "refused";
