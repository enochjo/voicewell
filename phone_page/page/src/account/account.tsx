import { Fragment, useRef } from "react";
import {
  type AccountPanelShown,
  accountShown,
  type ChosenVoiceShown,
  deletionOpenShown,
  latestReceiptShown,
} from "../core/account";
import type { Reported } from "../core/happening";
import type { PageHeld } from "../core/held";
import type { ReceiptShown } from "../core/receipt";
import type { OpenShown } from "../core/start";
import { useLastShown } from "../look/hooks/kept";
import { FOLDS } from "../look/motion";
import { CreditsIcon, PersonIcon, ReceiptIcon, RefundIcon, SignOutIcon, TrashIcon, VoicesIcon } from "../parts/icons";
import { Choice, Choices, DangerButton, QuietButton, TwoLineButton } from "../parts/parts";
import { RowSays, type RowShown, Rows } from "../parts/rows";
import { usePage } from "../world/page_given";
import { useBroughtIntoView, useBroughtIntoViewOnceOpen } from "./hooks/brought_into_view";
import { ReceiptInShort, timeShown } from "./receipt";
import "./account.css";

const DELETE_ACCOUNT = "Delete Account";

export function Balance({ open }: { readonly open: boolean }) {
  const { happened, page } = usePage();
  const account = accountShown(page);
  return account === null ? null : (
    <button
      type="button"
      className="balance"
      aria-label={account.called}
      aria-expanded={open}
      onClick={() => happened({ kind: "panel_tapped", opens: "account" })}
    >
      <PersonIcon />
      {account.credits}
    </button>
  );
}

export function Account({ open }: { readonly open: OpenShown["row"] }) {
  const { happened, page, world } = usePage();
  const signedInTo = accountShown(page);
  const latestReceipt = latestReceiptShown(page, timeShown(world));
  const shown = useLastShown(signedInTo === null ? null : { account: signedInTo, latest: latestReceipt, open });
  if (shown === null) {
    return null;
  }
  const { account, latest } = shown;
  const { refund } = account;
  const refundRow: RowShown<"refund"> = {
    name: "refund",
    icon: <RefundIcon />,
    label: "Refund",
    danger: false,
    end: null,
    opens: (
      <RowSays line={refund.line} note={refund.ask.note}>
        {refund.button === null ? null : (
          <DangerButton onClick={refund.ask.kind === "ready" ? () => happened({ kind: "refund_tapped" }) : null}>
            {refund.button}
          </DangerButton>
        )}
      </RowSays>
    ),
    tapped: { kind: "account_row_tapped", row: "refund" },
  };
  const deleteRow: RowShown<"delete_account"> = {
    name: "delete_account",
    icon: <TrashIcon />,
    label: DELETE_ACCOUNT,
    danger: true,
    end: null,
    opens: <Deletion deletion={account.deletion} />,
    tapped: { kind: "account_row_tapped", row: "delete_account" },
  };
  return (
    <Rows
      open={shown.open}
      folds={FOLDS}
      cards={[
        [
          creditsRowOf(account, { kind: "account_row_tapped", row: "credits" }),
          ...(latest === null ? [] : [receiptRow(latest)]),
          refundRow,
        ],
        [signOutRow, ...(account.voices.length === 0 ? [] : [voicesRow(account)]), deleteRow],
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
  tapped: { kind: "sign_out_tapped" },
};

function receiptRow(receipt: ReceiptShown): RowShown<"receipt"> {
  return {
    name: "receipt",
    icon: <ReceiptIcon />,
    label: "Latest receipt",
    danger: false,
    end: { kind: "says", says: receipt.total },
    opens: <ReceiptInShort receipt={receipt} />,
    tapped: { kind: "account_row_tapped", row: "receipt" },
  };
}

function voicesRow(account: AccountPanelShown): RowShown<"voices"> {
  return {
    name: "voices",
    icon: <VoicesIcon />,
    label: "Voices",
    danger: false,
    end: null,
    opens: <Voices account={account} />,
    tapped: { kind: "account_row_tapped", row: "voices" },
  };
}

function Voices({ account: { voices } }: { readonly account: AccountPanelShown }) {
  const { happened } = usePage();
  return (
    <RowSays
      line="Your Groups know these people by voice. Tap one to say it's you, or to delete it for good."
      note={null}
    >
      {voices.map(({ group, voices: groupsVoices }) => (
        <section key={group.id} className="groups-voices" aria-label={group.name}>
          <h2 className="voices-group made-name">{group.name}</h2>
          <Choices>
            {groupsVoices.map(({ voice, chosen }) => (
              <Fragment key={voice.id}>
                <Choice
                  holds="made_name"
                  is={chosen === null ? "another" : "chosen"}
                  onClick={() => happened({ kind: "voice_tapped", voice })}
                >
                  {voice.name}
                </Choice>
                {chosen === null ? null : <ChosenVoice chosen={chosen} />}
              </Fragment>
            ))}
          </Choices>
        </section>
      ))}
    </RowSays>
  );
}

function ChosenVoice({ chosen: { line, claim, ask } }: { readonly chosen: ChosenVoiceShown }) {
  const { happened } = usePage();
  const offered = useRef<HTMLDivElement>(null);
  useBroughtIntoView(offered);
  return (
    <div className="chosen-voice" ref={offered}>
      <RowSays line={line} note={ask.note}>
        {claim === null ? null : (
          <QuietButton onClick={ask.kind === "ready" ? () => happened({ kind: "whose_voice_tapped" }) : null}>
            {claim}
          </QuietButton>
        )}
        <DangerButton onClick={ask.kind === "ready" ? () => happened({ kind: "delete_voice_tapped" }) : null}>
          Delete voice
        </DangerButton>
      </RowSays>
    </div>
  );
}

function Deletion({ deletion: { line, ask } }: { readonly deletion: AccountPanelShown["deletion"] }) {
  const { happened, page } = usePage();
  const says = useRef<HTMLDivElement>(null);
  useBroughtIntoViewOnceOpen(says, deletionOpenShown(page));
  return (
    <div ref={says}>
      <RowSays line={line} note={ask.note}>
        <DangerButton onClick={ask.kind === "ready" ? () => happened({ kind: "delete_account_tapped" }) : null}>
          {DELETE_ACCOUNT}
        </DangerButton>
      </RowSays>
    </div>
  );
}

export function creditsRow(page: PageHeld, tapped: Reported): readonly RowShown<"credits">[] {
  const account = accountShown(page);
  return account === null ? [] : [creditsRowOf(account, tapped)];
}

function creditsRowOf(account: AccountPanelShown, tapped: Reported): RowShown<"credits"> {
  return {
    name: "credits",
    icon: <CreditsIcon />,
    label: "Credits",
    danger: false,
    end: { kind: "says", says: account.credits },
    opens: <BuyCredits account={account} />,
    tapped,
  };
}

function BuyCredits({ account: { buys, buyLine, buyNote } }: { readonly account: AccountPanelShown }) {
  const { happened } = usePage();
  return (
    <RowSays line={buyLine} note={buyNote}>
      {buys.length === 0 ? null : (
        <div className="buys">
          {buys.map(({ pays, gets, offer }) => (
            <TwoLineButton key={offer} onClick={() => happened({ kind: "buy_tapped", offer })}>
              {pays}
              <span className="buy-gets">get {gets}</span>
            </TwoLineButton>
          ))}
        </div>
      )}
    </RowSays>
  );
}
