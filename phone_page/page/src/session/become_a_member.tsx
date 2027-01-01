import type { MembershipShown } from "../core/membership";
import { GoogleButton, MainButton } from "../parts/parts";
import { RowSays } from "../parts/rows";
import { usePage } from "../world/page_given";

export function BecomeAMember({ membership: { offer, note, button } }: { readonly membership: MembershipShown }) {
  return (
    <RowSays line={offer} note={note}>
      {button === null ? null : <Button button={button} />}
    </RowSays>
  );
}

function Button({ button }: { readonly button: NonNullable<MembershipShown["button"]> }) {
  const { happened } = usePage();
  return button.kind === "google" ? (
    <GoogleButton shown={button} />
  ) : (
    <MainButton onClick={button.ready ? () => happened({ kind: "become_member_tapped" }) : null}>
      Become a Member
    </MainButton>
  );
}
