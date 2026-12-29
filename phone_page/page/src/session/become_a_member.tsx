import type { PageHeld } from "../core/held";
import { type MembershipShown, membershipShown } from "../core/membership";
import { GoogleButton, MainButton } from "../parts/parts";
import { RowSays } from "../parts/rows";
import { usePage } from "../world/page_given";

export const BECOME_A_MEMBER = "Become a Member";

const OFFER =
  "Become a Member to host this Group's sessions too. You don't need to be one for the Group to remember your voice.";

export function BecomeAMember({ page }: { readonly page: PageHeld }) {
  const shown = membershipShown(page);
  if (shown === null) {
    return null;
  }
  const { note, button } = shown;
  return (
    <RowSays line={OFFER} note={note}>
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
