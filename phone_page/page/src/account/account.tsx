import { Fragment, type Ref, useRef } from "react";
import {
  accountShown,
  type BuyingShown,
  type DeletionShown,
  latestReceiptShown,
  type MoneyShown,
  type RefundShown,
} from "../core/account";
import type { Happened, Happening } from "../core/happening";
import type { PageHeld } from "../core/held";
import type { ReceiptShown } from "../core/receipt";
import { rememberedShown } from "../core/remembered";
import type { NameShown } from "../core/removal";
import type { OpenShown } from "../core/start";
import { useKeptUntilGone } from "../look/hooks/kept_until_gone";
import { FOLDS } from "../look/motion";
import {
  CreditsIcon,
  GetsIcon,
  PersonIcon,
  ReceiptIcon,
  RefundIcon,
  RememberedIcon,
  SignOutIcon,
  TrashIcon,
} from "../parts/icons";
import { DangerButton, QuietButton } from "../parts/parts";
import { NamesWithX } from "../parts/removal";
import { RowLine, RowSays, type RowShown, Rows, UnderWords } from "../parts/rows";
import { usePage } from "../world/page_given";
import { useBroughtIntoView } from "./hooks/brought_into_view";
import { ReceiptPaper, timeShown } from "./receipt";
import "./account.css";

export function Balance({ open, button }: { readonly open: boolean; readonly button: Ref<HTMLButtonElement> }) {
  const { happened, page } = usePage();
  const account = accountShown(page);
  return account === null ? null : (
    <button
      type="button"
      className="balance"
      aria-label={account.money === null ? "Account" : `Account, ${account.money.credits}`}
      aria-expanded={open}
      onClick={() => happened({ kind: "panel_tapped", opens: "account" })}
      ref={button}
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
  const people = rememberedShown(page);
  const [shown] = useKeptUntilGone(
    signedInTo === null ? null : { account: signedInTo, latest: latestReceipt, people, open },
  );
  if (shown === null) {
    return null;
  }
  const { money, deletion } = shown.account;
  const moneyRows =
    money === null
      ? []
      : [
          creditsRowOf(money, { kind: "account_row_tapped", row: "credits" }),
          ...(shown.latest === null ? [] : [receiptRow(shown.latest)]),
          ...(money.refund === null ? [] : [refundRow(money.refund, happened)]),
        ];
  const ownRows = [
    signOutRow,
    ...(shown.people.length === 0 ? [] : [rememberedRow(shown.people)]),
    ...(deletion === null ? [] : [deleteRow(deletion, shown.open === "delete_account")]),
  ];
  return <Rows open={shown.open} folds={FOLDS} cards={[[...moneyRows, ...ownRows].map(openingUnderItsWords)]} />;
}

function openingUnderItsWords<Name extends string>(row: RowShown<Name>): RowShown<Name> {
  return row.tapped === null || row.opens === null ? row : { ...row, opens: <UnderWords>{row.opens}</UnderWords> };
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

function rememberedRow(people: readonly NameShown[]): RowShown<"remembered"> {
  return {
    name: "remembered",
    icon: <RememberedIcon />,
    label: "Remembered people",
    danger: false,
    end: null,
    opens: <NamesWithX names={people} />,
    tapped: { kind: "account_row_tapped", row: "remembered" },
  };
}

function Deletion({
  open,
  deletion: { line, note, ready, whichIsYou },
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
        {whichIsYou.length === 0 ? null : <WhichIsYou groups={whichIsYou} ready={ready} />}
        <DangerButton onClick={ready ? () => happened({ kind: "delete_account_tapped" }) : null}>
          Delete Account
        </DangerButton>
      </RowSays>
    </div>
  );
}

function WhichIsYou({ groups, ready }: { readonly groups: DeletionShown["whichIsYou"]; readonly ready: boolean }) {
  const { happened } = usePage();
  return (
    <section className="which-is-you">
      <h2>Which one is you?</h2>
      {groups.map(({ id, heading, people }) => (
        <Fragment key={id}>
          {heading === null ? null : <h3 className="quiet-line made-name">{heading}</h3>}
          <div className="names">
            {people.map(({ voice, isYou }) => (
              <button
                key={voice.id}
                type="button"
                className="name-pick"
                aria-pressed={isYou}
                disabled={!ready}
                onClick={() => happened({ kind: "own_voice_tapped", voice })}
              >
                <span className="made-name" data-widest={voice.name}>
                  {voice.name}
                </span>
              </button>
            ))}
          </div>
        </Fragment>
      ))}
    </section>
  );
}

export function creditsRow(page: PageHeld, tapped: Happening): readonly RowShown<"credits">[] {
  const money = accountShown(page)?.money ?? null;
  return money === null ? [] : [creditsRowOf(money, tapped)];
}

function creditsRowOf({ credits, buying }: MoneyShown, tapped: Happening): RowShown<"credits"> {
  const says = { name: "credits", icon: <CreditsIcon />, label: "Credits", end: credits } as const;
  return buying === null
    ? { ...says, tapped: null }
    : { ...says, danger: false, opens: <BuyCredits buying={buying} />, tapped };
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
