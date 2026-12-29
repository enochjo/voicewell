import type { PageHeld } from "../core/held";
import { type MembershipShown, membershipShown } from "../core/membership";
import { GoogleButton, MainButton } from "../parts/parts";
import { RowSays } from "../parts/rows";
import { usePage } from "../world/page_given";

export const BECOME_A_MEMBER = "Become a Member";

export function BecomeAMember({ page }: { readonly page: PageHeld }) {
  const shown = membershipShown(page);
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

function Button({ button }: { readonly button: NonNullable<MembershipShown["button"]> }) {
  const { happened } = usePage();
  return button.kind === "google" ? (
    <GoogleButton shown={button} />
  ) : (
    <MainButton onClick={button.ready ? () => happened({ kind: "become_member_tapped" }) : null}>
      {BECOME_A_MEMBER}
    </MainButton>
  );
}
