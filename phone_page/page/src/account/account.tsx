import { Fragment, useRef } from "react";
import {
  type AccountPanelShown,
  accountShown,
  type BuyingShown,
  type ChosenVoiceShown,
  latestReceiptShown,
  type MoneyShown,
  type RefundShown,
} from "../core/account";
import type { Happened, Happening } from "../core/happening";
import type { PageHeld } from "../core/held";
import type { ReceiptShown } from "../core/receipt";
import type { OpenShown } from "../core/start";
import { useKeptUntilGone } from "../look/hooks/kept_until_gone";
import { FOLDS } from "../look/motion";
import {
  CreditsIcon,
  GetsIcon,
  PersonIcon,
  ReceiptIcon,
  RefundIcon,
  SignOutIcon,
  TrashIcon,
  VoicesIcon,
} from "../parts/icons";
import { Choice, Choices, DangerButton, QuietButton } from "../parts/parts";
import { RowLine, RowSays, type RowShown, Rows } from "../parts/rows";
import { usePage } from "../world/page_given";
import { useBroughtIntoView } from "./hooks/brought_into_view";
import { ReceiptPaper, timeShown } from "./receipt";
import "./account.css";

export function Balance({ open }: { readonly open: boolean }) {
  const { happened, page } = usePage();
  const account = accountShown(page);
  return account === null ? null : (
    <button
      type="button"
      className="balance"
      aria-label={account.money === null ? "Account" : `Account, ${account.money.credits}`}
      aria-expanded={open}
      onClick={() => happened({ kind: "panel_tapped", opens: "account" })}
    >
      <PersonIcon />
      {account.money === null ? "Account" : account.money.credits}
    </button>
  );
}

export function Account({ open }: { readonly open: OpenShown["row"] }) {
  const { happened, page, world } = usePage();
  const signedInTo = accountShown(page);
  const latestReceipt = latestReceiptShown(page, timeShown(world));
  const [shown] = useKeptUntilGone(signedInTo === null ? null : { account: signedInTo, latest: latestReceipt, open });
  if (shown === null) {
    return null;
  }
  const { account, latest } = shown;
  const { money, voices, deletion } = account;
  const moneyRows =
    money === null
      ? []
      : [
          creditsRowOf(money, { kind: "account_row_tapped", row: "credits" }),
          ...(latest === null ? [] : [receiptRow(latest)]),
          ...(money.refund === null ? [] : [refundRow(money.refund, happened)]),
        ];
  const ownRows = [
    signOutRow,
    ...(voices.length === 0 ? [] : [voicesRow(account)]),
    ...(deletion === null ? [] : [deleteRow(deletion, shown.open === "delete_account")]),
  ];
  return <Rows open={shown.open} folds={FOLDS} cards={[moneyRows, ownRows].filter((card) => card.length > 0)} />;
}

function refundRow({ refundable, says, ready }: RefundShown, happened: Happened): RowShown<"refund"> {
  return {
    name: "refund",
    icon: <RefundIcon />,
    label: "Refund",
    danger: false,
    end: refundable,
    opens: (
      <>
        <div className="refund-says" role="status">
          {says === null ? null : <p className="quiet-line">{says}</p>}
        </div>
        {refundable === null ? null : (
          <DangerButton onClick={ready ? () => happened({ kind: "refund_tapped" }) : null}>
            Refund {refundable}
          </DangerButton>
        )}
      </>
    ),
    tapped: { kind: "account_row_tapped", row: "refund" },
  };
}

function deleteRow(deletion: DeletionShown, open: boolean): RowShown<"delete_account"> {
  return {
    name: "delete_account",
    icon: <TrashIcon />,
    label: "Delete Account",
    danger: true,
    end: null,
    opens: <Deletion open={open} deletion={deletion} />,
    tapped: { kind: "account_row_tapped", row: "delete_account" },
  };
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
    end: receipt.total,
    opens: <ReceiptPaper receipt={receipt} />,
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

function Voices({ account: { voicesLine, voices } }: { readonly account: AccountPanelShown }) {
  const { happened } = usePage();
  return (
    <RowSays line={voicesLine} note={null}>
      {voices.map(({ group, voices: groupsVoices }) => (
        <section key={group.id} className="groups-voices" aria-label={group.name}>
          <h2 className="voices-group made-name">{group.name}</h2>
          <Choices>
            {groupsVoices.map(({ voice, chosen }) => (
              <Fragment key={voice.id}>
                <Choice
                  madeName={true}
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

function ChosenVoice({ chosen: { line, note, claim, ready } }: { readonly chosen: ChosenVoiceShown }) {
  const { happened } = usePage();
  const offered = useRef<HTMLDivElement>(null);
  useBroughtIntoView(offered, true);
  return (
    <div className="chosen-voice" ref={offered}>
      <RowSays line={line} note={note}>
        {claim === null ? null : (
          <QuietButton onClick={ready ? () => happened({ kind: "whose_voice_tapped" }) : null}>{claim}</QuietButton>
        )}
        <DangerButton onClick={ready ? () => happened({ kind: "delete_voice_tapped" }) : null}>
          Delete voice
        </DangerButton>
      </RowSays>
    </div>
  );
}

type DeletionShown = NonNullable<AccountPanelShown["deletion"]>;

function Deletion({
  open,
  deletion: { line, note, ready },
}: {
  readonly open: boolean;
  readonly deletion: DeletionShown;
}) {
  const { happened } = usePage();
  const says = useRef<HTMLDivElement>(null);
  useBroughtIntoView(says, open);
  return (
    <div ref={says}>
      <RowSays line={line} note={note}>
        <DangerButton onClick={ready ? () => happened({ kind: "delete_account_tapped" }) : null}>
          Delete Account
        </DangerButton>
      </RowSays>
    </div>
  );
}

export function creditsRow(page: PageHeld, tapped: Happening): readonly RowShown<"credits">[] {
  const money = accountShown(page)?.money ?? null;
  return money === null ? [] : [creditsRowOf(money, tapped)];
}

function creditsRowOf(money: MoneyShown, tapped: Happening): RowShown<"credits"> {
  return {
    name: "credits",
    icon: <CreditsIcon />,
    label: "Credits",
    danger: false,
    end: money.credits,
    opens: money.buying === null ? null : <BuyCredits buying={money.buying} />,
    tapped: money.buying === null ? null : tapped,
  };
}

function BuyCredits({ buying: { offers, terms, note } }: { readonly buying: BuyingShown }) {
  const { happened } = usePage();
  return (
    <>
      <div className="buys">
        {offers.map(({ pays, gets }, offer) => (
          <QuietButton key={pays} onClick={() => happened({ kind: "buy_tapped", offer })}>
            <span className="buy">
              <span className="buy-pays">{pays}</span> <GetsIcon /> <span className="buy-gets">{gets}</span>
            </span>
          </QuietButton>
        ))}
      </div>
      <RowLine line={terms} note={note} />
    </>
  );
}
