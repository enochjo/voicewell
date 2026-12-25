import { type AccountPanelShown, accountShown } from "../core/account";
import type { AccountRow } from "../core/place";
import type { SignInState } from "../core/sign_in";
import { FOLDS, useKeptUntilGone } from "../look/motion";
import { CreditsIcon, PersonIcon, ReceiptIcon, RefundIcon, SignOutIcon, TrashIcon } from "../parts/icons";
import { DangerButton, QuietButton } from "../parts/parts";
import { RowSays, type RowShown, Rows } from "../parts/rows";
import type { Receipt } from "../world/front_desk_asks";
import { usePage } from "../world/page_given";
import { ReceiptInShort } from "./receipt";
import "./account.css";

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

export function Account({ open }: { readonly open: AccountRow | null }) {
  const { happened, signIn } = usePage();
  const signedInTo = accountShown(signIn);
  const [shown] = useKeptUntilGone(signedInTo === null ? null : { account: signedInTo, open });
  if (shown === null) {
    return null;
  }
  const { account } = shown;
  const { refund, deletion } = account;
  const [latest] = account.receipts;
  const refundRow: RowShown<"refund"> = {
    name: "refund",
    icon: <RefundIcon />,
    label: "Refund",
    danger: false,
    end: null,
    opens: (
      <RowSays line={refund.line} note={refund.note}>
        {refund.button === null ? null : (
          <DangerButton onClick={refund.button.ready ? () => happened({ kind: "refund_tapped" }) : null}>
            {refund.button.says}
          </DangerButton>
        )}
      </RowSays>
    ),
  };
  const deleteRow: RowShown<"delete_account"> = {
    name: "delete_account",
    icon: <TrashIcon />,
    label: "Delete Account",
    danger: true,
    end: null,
    opens: (
      <RowSays line={DELETING_DOES} note={deletion.note}>
        <DangerButton onClick={deletion.ready ? () => happened({ kind: "delete_account_tapped" }) : null}>
          Delete Account
        </DangerButton>
      </RowSays>
    ),
  };
  return (
    <Rows
      open={shown.open}
      folds={FOLDS}
      tapped={(name) =>
        happened(name === "sign_out" ? { kind: "sign_out_tapped" } : { kind: "account_row_tapped", row: name })
      }
      cards={[
        [creditsRowOf(account), ...(latest === undefined ? [] : [receiptRow(latest)]), refundRow],
        [signOutRow, deleteRow],
      ]}
    />
  );
}

const signOutRow: RowShown<"sign_out"> = {
  name: "sign_out",
  icon: <SignOutIcon />,
  label: "Sign out",
  danger: false,
  end: null,
  opens: null,
};

function receiptRow(receipt: Receipt): RowShown<"receipt"> {
  return {
    name: "receipt",
    icon: <ReceiptIcon />,
    label: "Latest receipt",
    danger: false,
    end: receipt.total,
    opens: <ReceiptInShort receipt={receipt} />,
  };
}

const DELETING_DOES =
  "Your bought Credits go back to your card. Groups with no other Member go too, with their voices. This can't be undone.";

export function creditsRow(signIn: SignInState): readonly RowShown<"credits">[] {
  const account = accountShown(signIn);
  return account === null ? [] : [creditsRowOf(account)];
}

function creditsRowOf(account: AccountPanelShown): RowShown<"credits"> {
  return {
    name: "credits",
    icon: <CreditsIcon />,
    label: "Credits",
    danger: false,
    end: account.credits,
    opens: <BuyCredits account={account} />,
  };
}

function BuyCredits({ account: { buys, buyLine, buyNote } }: { readonly account: AccountPanelShown }) {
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
