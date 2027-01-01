import { Fragment, type Ref, useRef } from "react";
import { accountShown, type BuyingShown, type DeletionShown, type MoneyShown, type RefundShown } from "../core/account";
import { type AccountRowShown, accountRowsShown } from "../core/account_rows";
import type { Happening } from "../core/happening";
import type { PageHeld } from "../core/held";
import type { ReceiptShown } from "../core/receipt";
import type { NameShown, RemovalShown } from "../core/removal";
import type { OpenShown, StartShown } from "../core/start";
import { useKeptUntilGone } from "../look/hooks/kept_until_gone";
import { FOLDS } from "../look/motion";
import { CreditsIcon, GetsIcon, PersonIcon, ReceiptIcon, RememberedIcon, SignOutIcon, TrashIcon } from "../parts/icons";
import { DangerButton, QuietSubmit } from "../parts/parts";
import { NamesWithX, RemoveButton } from "../parts/removal";
import { RowLine, RowSays, type RowShown, Rows, type TappableRow, UnderWords } from "../parts/rows";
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

export function Account({
  open,
  stillEnding,
}: {
  readonly open: OpenShown["row"];
  readonly stillEnding: StartShown["stillEnding"];
}) {
  const { page, world } = usePage();
  const rows = accountRowsShown(page, timeShown(world));
  const [shown] = useKeptUntilGone(rows === null ? null : { rows, open });
  if (shown === null) {
    return null;
  }
  const drawn = shown.rows.map((row) => openingUnderItsWords(rowDrawn(row, shown.open)));
  return (
    <>
      {stillEnding === null ? null : (
        <p className="quiet-line still-ending" role="status">
          {stillEnding}
        </p>
      )}
      <Rows open={shown.open} folds={FOLDS} cards={[drawn]} />
    </>
  );
}

function rowDrawn(row: AccountRowShown, open: OpenShown["row"]): RowShown<AccountRowShown["name"]> {
  switch (row.name) {
    case "credits":
      return creditsRowOf(
        row.money,
        row.opens
          ? { tapped: { kind: "account_row_tapped", row: "credits" }, opens: <BuyAndRefund money={row.money} /> }
          : null,
      );
    case "receipt":
      return receiptRow(row.receipt);
    case "sign_out":
      return signOutRow;
    case "remembered":
      return rememberedRow(row.people);
    case "delete_account":
      return deleteRow(row.deletion, open === "delete_account");
  }
}

function openingUnderItsWords<Name extends string>(row: RowShown<Name>): RowShown<Name> {
  return row.tapped === null || row.opens === null ? row : { ...row, opens: <UnderWords>{row.opens}</UnderWords> };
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
  deletion: { line, refundable, note, ready, whichIsYou },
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
        <DangerButton onClick={ready ? () => happened({ kind: "delete_account_tapped", refundable }) : null}>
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
  if (money === null) {
    return [];
  }
  const { buying } = money;
  return [creditsRowOf(money, buying === null ? null : { tapped, opens: <BuyCredits buying={buying} /> })];
}

function creditsRowOf(
  { credits }: MoneyShown,
  opening: Pick<TappableRow<"credits">, "tapped" | "opens"> | null,
): RowShown<"credits"> {
  const says = { name: "credits", icon: <CreditsIcon />, label: "Credits", end: credits } as const;
  return opening === null ? { ...says, tapped: null } : { ...says, danger: false, ...opening };
}

function BuyAndRefund({ money: { buying, refund } }: { readonly money: MoneyShown }) {
  return (
    <>
      {buying === null ? null : <BuyCredits buying={buying} />}
      {refund === null ? null : <Refund refund={refund} />}
    </>
  );
}

function Refund({ refund: { says, button } }: { readonly refund: RefundShown }) {
  return (
    <div className="refund">
      <div role="status">{says === null ? null : <p className="quiet-line">{says}</p>}</div>
      {button === null ? null : <RefundButton button={button} />}
    </div>
  );
}

function RefundButton({ button }: { readonly button: RemovalShown }) {
  const { happened } = usePage();
  const { of, says, stage } = button;
  return stage === "offered" ? (
    <DangerButton onClick={() => happened({ kind: "removal_tapped", of })}>{says}</DangerButton>
  ) : (
    <RemoveButton removal={button} />
  );
}

function BuyCredits({ buying: { offers, terms, form } }: { readonly buying: BuyingShown }) {
  return (
    <>
      <form className="buys" method="post" action={form.to} target="_blank" rel="noopener">
        <input type="hidden" {...form.signIn} />
        {offers.map(({ pays, gets }, offer) => (
          <QuietSubmit key={pays} {...form.offer} value={offer}>
            <span className="buy">
              <span className="buy-pays">{pays}</span> <GetsIcon /> <span className="buy-gets">{gets}</span>
            </span>
          </QuietSubmit>
        ))}
      </form>
      <RowLine line={terms} note={null} />
    </>
  );
}
