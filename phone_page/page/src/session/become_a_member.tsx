import type { ReactNode } from "react";
import { membershipOffer, membershipShown } from "../core/membership";
import type { PlaceOf } from "../core/place";
import { GoogleButton, MainButton } from "../parts/parts";
import { RowSays } from "../parts/rows";
import { usePage } from "../world/page_given";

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
    <RowSays line={membershipOffer} note={shown.note}>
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
