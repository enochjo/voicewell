import { describe, expect, test } from "vitest";
import { accountShown } from "./page/src/core/account";
import type { Happening } from "./page/src/core/happening";
import type { PageStep } from "./page/src/core/held";
import { keeping } from "./page/src/core/kept";
import { openShown, startShown } from "./page/src/core/start";
import { pageAfter } from "./page/src/core/whole_page";
import type { AccountShown } from "./page/src/wire/front_desk_asks";
import {
  answered,
  asking,
  askOf,
  FRONT_DESK,
  opened,
  SAMS_SIGN_IN,
  samsAccount,
  seeAccount,
  signedInAsSam,
  signedOut,
  something,
  voiceOf,
} from "./played_page";

function accountOfSam(standing: Partial<AccountShown>) {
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

describe("Buying Credits", () => {
  const buy_offers = [
    { kind: "buy_offer", pays: "$5", gets: "$4.10" },
    { kind: "buy_offer", pays: "$10", gets: "$8.47" },
  ] as const;
  const buy_terms = "A little goes to pay for paying.";
  const buying = signedInAsSam({ buy_offers, buy_terms }).page;
  const buy = (offer: number) => ({ kind: "buy", sign_in: SAMS_SIGN_IN, offer }) as const;
  const tapped = pageAfter(buying, { kind: "buy_tapped", offer: 1 });

  test("each amount shows what it gets and what is taken from it, and opens Stripe's Checkout page", () => {
    const address = "https://checkout.stripe.test/1";
    const checkout = pageAfter(tapped.page, answered(buy(1), { kind: "checkout_opened", address }));

    expect(accountShown(buying)).toMatchObject({
      buys: [
        { kind: "buy_offer", pays: "$5", gets: "$4.10" },
        { kind: "buy_offer", pays: "$10", gets: "$8.47" },
      ],
      buyLine: expect.stringContaining(buy_terms),
      buyNote: null,
    });
    expect(tapped.effects).toEqual([{ kind: "begin_checkout" }, asking(buy(1))]);
    expect(checkout.effects).toEqual([{ kind: "open_checkout", address }, { kind: "close_checkout" }]);
  });

  test("when Buy gets no answer it says so, and Buy can be tapped again", () => {
    const unreached = pageAfter(tapped.page, answered(buy(1), null));

    expect(unreached.effects).toEqual([{ kind: "close_checkout" }]);
    expect(accountShown(unreached.page)).toMatchObject({ buyNote: something });
    expect(pageAfter(unreached.page, { kind: "buy_tapped", offer: 0 }).effects).toContainEqual(asking(buy(0)));
  });
});

describe("Refunds", () => {
  const tap = { kind: "refund_tapped" } as const;
  const askingTheAccount = asking(seeAccount);
  const once = samsAccount({ credits: "$5.00", refundable: null, refunded: "$8.47" });
  const refunded = answered(seeAccount, once);
  const refundAfter = (...happenings: readonly Happening[]) => accountShown(onAccount(...happenings).page)?.refund;

  test("Refund says what goes back to the card, then that it has, with the Credits left", () => {
    const made = onAccount(tap, answered(refund, once));
    const theAmount = expect.stringContaining("$8.47");

    expect(refundAfter()).toEqual({ line: theAmount, button: theAmount, ask: { kind: "ready", note: null } });
    expect(onAccount(tap).effects).toEqual([asking(refund)]);
    expect(refundAfter(tap)).toMatchObject({ button: something, ask: { kind: "asking", note: something } });
    expect(accountShown(made.page)).toMatchObject({
      credits: "$5.00",
      refund: { line: expect.not.stringContaining("$"), button: null, ask: { kind: "ready", note: theAmount } },
    });
  });

  test("a refund is refused while hosting, saying why until the Account is opened again", () => {
    const refused = answered(refund, whileHosting);

    expect(refundAfter(tap, refused)).toMatchObject({ button: something, ask: { kind: "ready", note: something } });
    expect(refundAfter(tap, refused)?.ask.note).not.toBe(refundAfter(tap, answered(refund, null))?.ask.note);
    expect(refundAfter(tap, refused, { kind: "panel_tapped", opens: "account" })).toEqual(refundAfter());
  });

  test("a refund with no answer says so and may be tapped again, unless the Account says it was made", () => {
    const lost = answered(refund, null);

    expect(onAccount(tap, lost).effects).toEqual([askingTheAccount]);
    expect(refundAfter(tap, lost, accountOfSam({}))).toMatchObject({
      button: something,
      ask: { kind: "ready", note: something },
    });
    expect(refundAfter(tap, lost, refunded)).toEqual(refundAfter(refunded));
  });
});

describe("Voices", () => {
  const ann = voiceOf({ group: 1, id: "a", name: "Ann", whose: "nobodys" });
  const bob = voiceOf({ group: 2, id: "b", name: "Bob", whose: "someones" });
  const annIsSams = { ...ann, whose: "yours" } as const;
  const both = accountOfSam({ voices: [ann, bob] });
  const samsNow = samsAccount({ voices: [annIsSams, bob] });
  const annTapped = { kind: "voice_tapped", voice: ann } as const;
  const [claim, deleteIt] = [{ kind: "whose_voice_tapped" }, { kind: "delete_voice_tapped" }] as const;
  const annIsMine = askOf("say_whose_voice", { sign_in: SAMS_SIGN_IN, group: 1, voice: "a", mine: true });
  const deleteAnn = askOf("delete_voice", { sign_in: SAMS_SIGN_IN, group: 1, voice: "a" });
  const voicesAfter = (...happenings: readonly Happening[]) => {
    const account = accountShown(onAccount(both, ...happenings).page);
    const listed = account?.voices.map(({ group, voices }) => [group.name, ...voices.map(({ voice }) => voice.name)]);
    const chosen = account?.voices.flatMap(({ voices }) => voices.filter((one) => one.chosen !== null));
    return { listed, chosen: chosen?.map(({ voice }) => voice.name), offers: chosen?.[0]?.chosen ?? null };
  };

  test("each Group's voices are listed, and tapping one offers to say it's yours, until it is tapped again", () => {
    const listed = [
      ["Trial", "Ann"],
      ["Book club", "Bob"],
    ];
    const free = { line: something, claim: something, ask: { kind: "ready", note: null } };

    expect(voicesAfter()).toEqual({ listed, chosen: [], offers: null });
    expect(voicesAfter(annTapped)).toEqual({ listed, chosen: ["Ann"], offers: free });
    expect(voicesAfter(annTapped, annTapped)).toEqual({ listed, chosen: [], offers: null });
    expect(voicesAfter(annTapped, { kind: "voice_tapped", voice: bob })).toEqual({
      listed,
      chosen: ["Bob"],
      offers: { ...free, claim: null },
    });
  });

  test("a voice said to be yours can be taken back", () => {
    const claimed = [annTapped, claim, answered(annIsMine, samsNow)];
    const offered = voicesAfter(annTapped).offers;

    expect(onAccount(both, annTapped, claim).effects).toEqual([asking(annIsMine)]);
    expect(voicesAfter(annTapped, claim).offers).toMatchObject({ ask: { kind: "asking", note: something } });
    expect(voicesAfter(...claimed)).toMatchObject({
      chosen: ["Ann"],
      offers: { claim: something, ask: { kind: "ready", note: null } },
    });
    expect(voicesAfter(...claimed).offers?.claim).not.toBe(offered?.claim);
    expect(onAccount(both, ...claimed, claim).effects).toEqual([asking({ ...annIsMine, mine: false })]);
  });

  test("a deleted voice is gone from the list, and nothing more is offered of it", () => {
    const gone = answered(deleteAnn, samsAccount({ voices: [bob] }));

    expect(onAccount(both, annTapped, deleteIt).effects).toEqual([asking(deleteAnn)]);
    expect(voicesAfter(annTapped, deleteIt, gone)).toEqual({
      listed: [["Book club", "Bob"]],
      chosen: [],
      offers: null,
    });
  });

  test("an ask with no answer says so and may be tapped again, unless the Account says it was done", () => {
    const lost = [annTapped, claim, answered(annIsMine, null)];

    expect(onAccount(both, ...lost).effects).toEqual([asking(seeAccount)]);
    expect(voicesAfter(...lost, both).offers).toMatchObject({ ask: { kind: "ready", note: something } });
    expect(voicesAfter(...lost, both, { kind: "panel_tapped", opens: "account" }).offers?.ask.note).toBeNull();
    expect(voicesAfter(...lost, answered(seeAccount, samsNow)).offers).toMatchObject({
      ask: { kind: "ready", note: null },
    });
  });
});

describe("Deleting an Account", () => {
  const tap = { kind: "delete_account_tapped" } as const;
  const deletionAfter = (...happenings: readonly Happening[]) => accountShown(onAccount(...happenings).page)?.deletion;

  test("deleting the Account forgets the sign-in and offers Google's button again", () => {
    const deleted = onAccount({ kind: "panel_tapped", opens: "account" }, tap, answered(deletion, signedOut));

    expect(onAccount(tap).effects).toEqual([asking(deletion)]);
    expect(deletionAfter(tap)).toEqual({ line: something, ask: { kind: "asking", note: something } });
    expect(deleted.effects).toEqual([keeping({ signIn: null })]);
    expect(startShown(deleted.page).button).toEqual({ kind: "google", clientId: "client-1", stage: "offered" });
    expect(openShown(deleted.page).panel).toBeNull();
  });

  test("an Account that couldn't be deleted says why, and may be deleted again", () => {
    const refused = deletionAfter(tap, answered(deletion, whileHosting));
    const unreached = deletionAfter(tap, answered(deletion, null), accountOfSam({}));

    expect([refused, unreached]).toEqual([
      { line: something, ask: { kind: "ready", note: something } },
      { line: something, ask: { kind: "ready", note: something } },
    ]);
    expect(refused?.ask.note).not.toBe(unreached?.ask.note);
  });
});
