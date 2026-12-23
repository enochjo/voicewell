// Becoming a Member of the session's Group, as a Guest is offered it in the Menu and once the session has ended.
import type { ReactNode } from "react";
import { GoogleButton, MainButton } from "../parts/parts";
import { RowSays } from "../parts/rows";
import { membershipOffer, membershipShown } from "../pure_piece/membership";
import type { PlaceOf } from "../pure_piece/place";
import { usePage } from "../world/page_given";

/** The offer to become a Member on `place`, or how asking went, over the button that asks. Signed out, that button is
 * Google's. Once a Member, `then` takes its place. */
export function BecomeAMember({
  place,
  then,
}: {
  readonly place: PlaceOf<"in_session" | "session_ended">;
  readonly then: ReactNode;
}) {
  const { happened, signIn } = usePage();
  const shown = membershipShown(place);
  if (shown === null) {
    return null;
  }
  const ready = signIn.kind === "signed_in" && shown.kind !== "asking";
  return (
    <RowSays line={membershipOffer} note={shown.kind === "offered" ? null : shown.text}>
      {shown.kind === "member" ? (
        then
      ) : signIn.kind === "signed_out" ? (
        <GoogleButton clientId={signIn.googleClientId} />
      ) : (
        <MainButton onClick={ready ? () => happened({ kind: "become_member_tapped" }) : null}>
          Become a Member
        </MainButton>
      )}
    </RowSays>
  );
}
