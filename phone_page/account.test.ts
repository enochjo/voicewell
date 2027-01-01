import { describe, expect, test } from "vitest";
import { accountShown } from "./page/src/core/account";
import type { Happening } from "./page/src/core/happening";
import { keeping } from "./page/src/core/kept";
import { openShown, startShown } from "./page/src/core/start";
import { type PageStep, pageAfter } from "./page/src/core/whole_page";
import {
  answered,
  asking,
  everyRoomBusy,
  FRONT_DESK,
  hostStarting,
  hostStartingUp,
  opened,
  SAMS_SIGN_IN,
  type Standing,
  samsAccount,
  seeAccount,
  signedInAsSam,
  signedOut,
  something,
  startAnswered,
} from "./played_page";

function accountOfSam(standing: Partial<Standing>) {
  return answered(seeAccount, samsAccount({ credits: "$13.47", refundable: "$8.47", ...standing }));
}

function onAccount(...happenings: readonly Happening[]): PageStep {
  return [accountOfSam({}), ...happenings].reduce(
    (step, happening) => pageAfter(step.page, happening),
    opened(FRONT_DESK, [], { signIn: SAMS_SIGN_IN }),
  );
}

const refund = { kind: "refund", sign_in: SAMS_SIGN_IN } as const;
const deletion = { kind: "delete_account", sign_in: SAMS_SIGN_IN } as const;
const whileHosting = { kind: "end_session_first" } as const;

describe("The Account's card", () => {
  const accountTap = { kind: "panel_tapped", opens: "account" } as const;

  test("while the Account is open, its heading stands in place of the Group's, and nothing starts a session", () => {
    const busy = startAnswered(hostStarting().page, everyRoomBusy).page;
    const open = pageAfter(busy, accountTap).page;

    expect(startShown(open)).toMatchObject({ heading: "account", problem: null, button: null });
    expect(pageAfter(open, accountTap).page).toEqual(busy);
    expect(startShown(busy)).toMatchObject({ heading: "group", problem: something, button: { ready: true } });
  });

  test("a last session still ending is told of while the Account is open", () => {
    const ending = pageAfter(hostStartingUp().page, { kind: "cancel_tapped" }).page;
    const { problem } = startShown(ending);

    expect(problem).toEqual(something);
    expect(startShown(pageAfter(ending, accountTap).page)).toMatchObject({ problem, button: null });
  });
});

describe("Buying Credits", () => {
  const buy_offers = [
    { kind: "buy_offer", pays: "$5", gets: "$4.10" },
    { kind: "buy_offer", pays: "$10", gets: "$8.47" },
  ] as const;
  const buy_terms = "After Stripe's fee and Voicewell's 10%";
  const buying = signedInAsSam({ buy_offers, buy_terms }).page;
  const buy = (offer: number) => ({ kind: "buy", sign_in: SAMS_SIGN_IN, offer }) as const;
  const tapped = pageAfter(buying, { kind: "buy_tapped", offer: 1 });

  test("each amount shows what it gets and what is taken from it, and opens Stripe's Checkout page", () => {
    const address = "https://checkout.stripe.test/1";
    const checkout = pageAfter(tapped.page, answered(buy(1), { kind: "checkout_opened", address }));

    expect(accountShown(buying)?.money?.buying).toEqual({
      offers: [
        { kind: "buy_offer", pays: "$5", gets: "$4.10" },
        { kind: "buy_offer", pays: "$10", gets: "$8.47" },
      ],
      terms: buy_terms,
      note: null,
    });
    expect(tapped.effects).toEqual([asking(buy(1))]);
    expect(checkout.effects).toEqual([{ kind: "open_checkout", address }]);
  });

  test("when Buy gets no answer it says so, and Buy can be tapped again", () => {
    const unreached = pageAfter(tapped.page, answered(buy(1), null));

    expect(unreached.effects).toEqual([{ kind: "close_checkout" }]);
    expect(accountShown(unreached.page)?.money?.buying).toMatchObject({ terms: buy_terms, note: something });
    expect(pageAfter(unreached.page, { kind: "buy_tapped", offer: 0 }).effects).toHaveLength(1);
  });

  test("someone who may not buy yet sees their Credits with nothing to open", () => {
    expect(accountShown(signedInAsSam({ credits: "$5.00" }).page)?.money).toMatchObject({
      credits: "$5.00",
      buying: null,
    });
  });
});

describe("Refunds", () => {
  const tap = { kind: "refund_tapped" } as const;
  const askingTheAccount = asking(seeAccount);
  const once = samsAccount({ credits: "$5.00", refundable: null, refunded: "$8.47" });
  const refunded = answered(seeAccount, once);
  const refundAfter = (...happenings: readonly Happening[]) =>
    accountShown(onAccount(...happenings).page)?.money?.refund;

  const theAmount = expect.stringContaining("$8.47");

  test("the row offers what can be refunded, then says how much was and how long it can take", () => {
    const made = onAccount(tap, answered(refund, once));

    expect(refundAfter()).toEqual({ refundable: "$8.47", says: null, ready: true });
    expect(onAccount(tap).effects).toEqual([asking(refund)]);
    expect(refundAfter(tap)).toEqual({ refundable: "$8.47", says: null, ready: false });
    expect(accountShown(made.page)?.money).toMatchObject({
      credits: "$5.00",
      refund: { refundable: null, says: expect.stringMatching(/\$8\.47.*10 days/) },
    });
  });

  test("with nothing to refund and nothing on its way there is no row", () => {
    expect(refundAfter(accountOfSam({ refundable: null, refunded: null }))).toBeNull();
  });

  test("Credits bought while a refund is on its way can be refunded too", () => {
    expect(refundAfter(accountOfSam({ refundable: "$4.10", refunded: "$8.47" }))).toEqual({
      refundable: "$4.10",
      says: theAmount,
      ready: true,
    });
  });

  test("a refund is refused while hosting, saying why until the Account is opened again", () => {
    const refused = answered(refund, whileHosting);

    expect(refundAfter(tap, refused)).toEqual({ refundable: "$8.47", says: something, ready: true });
    expect(refundAfter(tap, refused)?.says).not.toBe(refundAfter(tap, answered(refund, null))?.says);
    expect(refundAfter(tap, refused, { kind: "panel_tapped", opens: "account" })).toEqual(refundAfter());
  });

  test("a refund with no answer says so and may be tapped again, unless the Account says it was made", () => {
    const lost = answered(refund, null);
    const another = accountOfSam({ refundable: "$4.10", refunded: "$8.47" });

    expect(onAccount(tap, lost).effects).toEqual([askingTheAccount]);
    expect(refundAfter(tap, lost, accountOfSam({}))).toEqual({ refundable: "$8.47", says: something, ready: true });
    expect(refundAfter(tap, lost, refunded)).toEqual(refundAfter(refunded));
    expect(refundAfter(another, tap, lost, another)?.says).not.toEqual(theAmount);
  });
});

describe("Deleting an Account", () => {
  const tap = { kind: "delete_account_tapped" } as const;
  const deletionAfter = (...happenings: readonly Happening[]) => accountShown(onAccount(...happenings).page)?.deletion;

  test("deleting the Account forgets the sign-in and offers Google's button again", () => {
    const deleted = onAccount({ kind: "panel_tapped", opens: "account" }, tap, answered(deletion, signedOut));

    expect(onAccount(tap).effects).toEqual([asking(deletion)]);
    expect(deletionAfter(tap)).toMatchObject({ line: something, note: something, ready: false });
    expect(deleted.effects).toEqual([keeping({ signIn: null })]);
    expect(startShown(deleted.page).button).toEqual({ kind: "google", clientId: "client-1", stage: "offered" });
    expect(openShown(deleted.page).panel).toBeNull();
  });

  test("whoever has Credits to refund is told how much before deleting, and nobody else is promised any", () => {
    const told = (refundable: string | null) =>
      accountShown(onAccount(accountOfSam({ refundable })).page)?.deletion?.line;

    expect(told("$8.47")).toContain("$8.47");
    expect(told(null)).not.toMatch(/refund|\$/);
  });

  test("an Account that couldn't be deleted says why, and may be deleted again", () => {
    const refused = deletionAfter(tap, answered(deletion, whileHosting));
    const unreached = deletionAfter(tap, answered(deletion, null), accountOfSam({}));

    expect([refused, unreached]).toMatchObject([
      { line: something, note: something, ready: true },
      { line: something, note: something, ready: true },
    ]);
    expect(refused?.note).not.toBe(unreached?.note);
  });
});
