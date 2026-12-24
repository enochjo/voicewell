// The Account, opened in Start's panel by its balance. Its look is account.css.
import type { ReactNode } from "react";
import { type AccountShown, accountShown } from "../core/account";
import type { SignIn } from "../core/sign_in";
import type { AccountRow } from "../core/start";
import { FOLDS, useKeptUntilGone } from "../look/motion";
import { CreditsIcon, PersonIcon, ReceiptIcon, RefundIcon, SignOutIcon, TrashIcon } from "../parts/icons";
import { DangerButton, QuietButton } from "../parts/parts";
import { RowSays, type RowShown, Rows } from "../parts/rows";
import { usePage } from "../world/page_given";
import { ReceiptInShort } from "./receipt";
import "./account.css";

/** The balance at a place's corner, while signed in. A tap opens the Account in the panel, or shuts it while `open`. */
export function Balance({ open }: { readonly open: boolean }) {
  const { happened, signIn } = usePage();
  const account = accountShown(signIn);
  return account === null ? null : (
    <button
      type="button"
      className="balance"
      aria-label={`Account, ${account.credits}`}
      aria-expanded={open}
      onClick={() => happened({ kind: "panel_tapped", opens: "account" })}
    >
      <PersonIcon />
      {account.credits}
    </button>
  );
}

/** The rows of the Account signed in to, the one named `open` open. Signed out, it shows as it last was, while the panel
 * shuts on it. */
export function Account({ open }: { readonly open: AccountRow | null }) {
  const { happened, signIn } = usePage();
  const signedInTo = accountShown(signIn);
  const [shown] = useKeptUntilGone(signedInTo === null ? null : { account: signedInTo, open });
  if (shown === null) {
    return null;
  }
  const { account } = shown;
  const row = (
    name: AccountRow | "sign_out",
    icon: ReactNode,
    label: string,
    opens: ReactNode,
    end: ReactNode = null,
  ): RowShown<AccountRow | "sign_out"> => ({ name, icon, label, danger: name === "delete_account", end, opens });
  const { refund, deletion } = account;
  const [latest] = account.receipts;
  return (
    <Rows
      open={shown.open}
      folds={FOLDS}
      tapped={(name) =>
        happened(name === "sign_out" ? { kind: "sign_out_tapped" } : { kind: "account_row_tapped", row: name })
      }
      cards={[
        // Its money, apart from the ways to leave.
        [
          creditsRowOf(account),
          ...(latest === undefined
            ? []
            : [row("receipt", <ReceiptIcon />, "Latest receipt", <ReceiptInShort receipt={latest} />, latest.total)]),
          row(
            "refund",
            <RefundIcon />,
            "Refund",
            <RowSays line={refund.line} note={refund.note}>
              {refund.button === null ? null : (
                <DangerButton onClick={refund.button.ready ? () => happened({ kind: "refund_tapped" }) : null}>
                  {refund.button.says}
                </DangerButton>
              )}
            </RowSays>,
          ),
        ],
        [
          row("sign_out", <SignOutIcon />, "Sign out", null),
          row(
            "delete_account",
            <TrashIcon />,
            "Delete Account",
            <RowSays line={DELETING_DOES} note={deletion.note}>
              <DangerButton onClick={deletion.ready ? () => happened({ kind: "delete_account_tapped" }) : null}>
                Delete Account
              </DangerButton>
            </RowSays>,
          ),
        ],
      ]}
    />
  );
}

const DELETING_DOES =
  "Your bought Credits go back to your card. Groups with no other Member go too, with their voices. This can't be undone.";

/** The Credits row for a session's Menu: how many the Account has, opening on what it may buy. None while `signIn` is
 * signed in to none. */
export function creditsRow(signIn: SignIn): readonly RowShown<"credits">[] {
  const account = accountShown(signIn);
  return account === null ? [] : [creditsRowOf(account)];
}

function creditsRowOf(account: AccountShown): RowShown<"credits"> {
  return {
    name: "credits",
    icon: <CreditsIcon />,
    label: "Credits",
    danger: false,
    end: account.credits,
    opens: <BuyCredits account={account} />,
  };
}

function BuyCredits({ account: { buys, buyLine, buyNote } }: { readonly account: AccountShown }) {
  const { happened } = usePage();
  return (
    <RowSays line={buyLine} note={buyNote}>
      {buys.length === 0 ? null : (
        <div className="buys">
          {buys.map(({ pays, gets }, offer) => (
            <QuietButton key={pays} onClick={() => happened({ kind: "buy_tapped", offer })}>
              {pays}
              <span className="buy-gets">get {gets}</span>
            </QuietButton>
          ))}
        </div>
      )}
    </RowSays>
  );
}
