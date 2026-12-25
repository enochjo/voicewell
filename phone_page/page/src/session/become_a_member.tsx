import { membershipOffer, membershipShown } from "../core/membership";
import type { PlaceOf } from "../core/place";
import { GoogleButton, MainButton } from "../parts/parts";
import { RowSays } from "../parts/rows";
import { usePage } from "../world/page_given";

export function BecomeAMember({ place }: { readonly place: PlaceOf<"in_session"> }) {
  const { happened, signIn } = usePage();
  const shown = membershipShown(place);
  if (shown === null) {
    return null;
  }
  const ready = signIn.kind === "signed_in" && shown.kind !== "asking";
  return (
    <RowSays line={membershipOffer} note={shown.note}>
      {shown.kind === "member" ? null : signIn.kind === "signed_out" ? (
        <GoogleButton clientId={signIn.googleClientId} stage={signIn.googleButton} />
      ) : (
        <MainButton onClick={ready ? () => happened({ kind: "become_member_tapped" }) : null}>
          Become a Member
        </MainButton>
      )}
    </RowSays>
  );
}
