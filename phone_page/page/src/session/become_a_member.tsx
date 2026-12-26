import { type MembershipButton, membershipShown } from "../core/membership";
import type { PlaceOf } from "../core/place";
import { GoogleButton, MainButton } from "../parts/parts";
import { RowSays } from "../parts/rows";
import { usePage } from "../world/page_given";

export function BecomeAMember({ place }: { readonly place: PlaceOf<"in_session"> }) {
  const { signIn } = usePage();
  const shown = membershipShown(place, signIn);
  if (shown === null) {
    return null;
  }
  const { offer, note, button } = shown;
  return (
    <RowSays line={offer} note={note}>
      {button === null ? null : <Button button={button} />}
    </RowSays>
  );
}

function Button({ button }: { readonly button: MembershipButton }) {
  const { happened } = usePage();
  return button.kind === "google" ? (
    <GoogleButton clientId={button.clientId} stage={button.stage} />
  ) : (
    <MainButton onClick={button.ready ? () => happened({ kind: "become_member_tapped" }) : null}>
      Become a Member
    </MainButton>
  );
}
