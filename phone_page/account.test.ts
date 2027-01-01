import { describe, expect, test } from "vitest";
import { accountShown } from "./page/src/core/account";
import { accountRowsShown } from "./page/src/core/account_rows";
import type { Happening } from "./page/src/core/happening";
import type { PageHeld } from "./page/src/core/held";
import { keeping } from "./page/src/core/kept";
import { rememberedShown } from "./page/src/core/remembered";
import { openShown, startShown } from "./page/src/core/start";
import { type PageStep, pageAfter } from "./page/src/core/whole_page";
import {
  answered,
  askedEarlier,
  asking,
  everyRoomBusy,
  FRONT_DESK,
  HOST_KEY,
  hostStarting,
  hostStartingUp,
  inSeoul,
  opened,
  SAMS_SIGN_IN,
  type Standing,
  samsAccount,
  seeAccount,
  signedInAsSam,
  signedOut,
  something,
  startAnswered,
  trial,
  voiceId,
} from "./played_page";

function accountOfSam(standing: Partial<Standing>) {
  return answered(seeAccount, samsAccount({ credits: "$15.00", refundable: "$10.00", ...standing }));
}

function onAccount(...happenings: readonly Happening[]): PageStep {
  return [accountOfSam({}), ...happenings].reduce(
    (step, happening) => pageAfter(step.page, happening),
    opened(FRONT_DESK, [], { signIn: SAMS_SIGN_IN }),
  );
}

const refundOf = (amount: string) => ({ kind: "refund", sign_in: SAMS_SIGN_IN, amount }) as const;
const refund = refundOf("$10.00");
const deletionOf = (refundable: string | null) =>
  ({ kind: "delete_account", sign_in: SAMS_SIGN_IN, refundable }) as const;
const deletion = deletionOf("$10.00");
const whileHosting = { kind: "end_session_first" } as const;

describe("The Account's card", () => {
  const accountTap = { kind: "panel_tapped", opens: "account" } as const;

  test("while the Account is open, nothing starts a session, and another tap brings Start back as it was", () => {
    const busy = startAnswered(hostStarting().page, everyRoomBusy).page;
    const open = pageAfter(busy, accountTap).page;

    expect(startShown(open)).toMatchObject({ problem: null, button: null });
    expect(pageAfter(open, accountTap).page).toEqual(busy);
    expect(startShown(busy)).toMatchObject({ problem: something, button: { ready: true } });
  });

  test("a last session still ending is told of while the Account is open", () => {
    const ending = pageAfter(hostStartingUp().page, { kind: "cancel_tapped" }).page;
    const { problem } = startShown(ending);

    expect(problem).toEqual(something);
    expect(startShown(pageAfter(ending, accountTap).page)).toMatchObject({
      problem: null,
      button: null,
      stillEnding: problem,
    });
  });
});

describe("Buying Credits", () => {
  const buy_offers = [
    { kind: "buy_offer", pays: "$6", gets: "$5" },
    { kind: "buy_offer", pays: "$12", gets: "$10" },
  ] as const;
  const buy_terms = "Prices include a 20% fee, which isn't refunded.";
  const buying = signedInAsSam({ buy_offers, buy_terms }).page;

  test("each offer shows what is paid, what it gets and what isn't refunded, and is bought by whoever is signed in", () => {
    expect(accountShown(buying)?.money?.buying).toMatchObject({
      offers: [
        { kind: "buy_offer", pays: "$6", gets: "$5" },
        { kind: "buy_offer", pays: "$12", gets: "$10" },
      ],
      terms: buy_terms,
      form: { signIn: { value: SAMS_SIGN_IN } },
    });
  });

  test("coming back to the page shows Credits bought in another tab, and asks nothing for someone signed out", () => {
    const back = pageAfter(buying, { kind: "page_seen_again" });
    const shown = pageAfter(back.page, answered(seeAccount, samsAccount({ credits: "$13.72" }))).page;
    const out = pageAfter(buying, answered(seeAccount, signedOut)).page;

    expect(back.effects).toEqual([asking(seeAccount)]);
    expect(accountShown(shown)?.money?.credits).toBe("$13.72");
    expect(pageAfter(out, { kind: "page_seen_again" }).effects).toEqual([]);
  });

  test("someone who may not buy yet sees their Credits with nothing to open", () => {
    expect(accountShown(signedInAsSam({ credits: "$5.00" }).page)?.money).toMatchObject({
      credits: "$5.00",
      buying: null,
    });
  });
});

const once = samsAccount({ credits: "$5.00", refundable: null, refunded: "$10.00" });
const refunded = answered(seeAccount, once);
const theAmount = expect.stringContaining("$10.00");
const refundOn = (page: PageHeld) => accountShown(page)?.money?.refund ?? null;
const refundAfter = (...happenings: readonly Happening[]) => refundOn(onAccount(...happenings).page);

function refundTapped(page: PageHeld): PageStep {
  const button = refundOn(page)?.button ?? null;
  if (button === null) {
    throw new Error("The page shows no refund to tap");
  }
  return pageAfter(page, { kind: "removal_tapped", of: button.of });
}
const before = onAccount().page;
const confirming = refundTapped(before).page;
const asked = refundTapped(confirming);
const then = (page: PageHeld, ...happenings: readonly Happening[]) =>
  happenings.reduce((at, happening) => pageAfter(at, happening).page, page);

describe("Asking for a refund", () => {
  test("the first tap only asks for a second, which asks for the refund, and no further tap asks again", () => {
    const [first, second] = [refundOn(before)?.button, refundOn(confirming)?.button];

    expect(refundOn(before)).toMatchObject({ says: null, button: { says: theAmount, stage: "offered" } });
    expect(refundTapped(before).effects).toEqual([]);
    expect(second).toMatchObject({ says: theAmount, stage: "waiting" });
    expect(second?.says).not.toBe(first?.says);
    expect(asked.effects).toEqual([asking(refund)]);
    expect(refundOn(asked.page)?.button).toMatchObject({ says: theAmount, stage: "asking" });
    expect(refundTapped(asked.page).effects).toEqual([]);
  });

  test("a tap anywhere else puts the first tap back", () => {
    expect(then(confirming, { kind: "elsewhere_tapped" })).toEqual(before);
  });

  test("the first tap never stands for another amount, even once the first amount is back", () => {
    const more = then(confirming, accountOfSam({ refundable: "$15.00" }));
    const back = then(more, accountOfSam({}));

    expect(refundOn(more)?.button).toMatchObject({ says: expect.stringContaining("$15.00"), stage: "offered" });
    expect([refundTapped(more).effects, refundTapped(back).effects]).toEqual([[], []]);
    expect(refundTapped(then(confirming, accountOfSam({}))).effects).toEqual([asking(refund)]);
  });

  test("while a refund is asked for, neither leaving Start nor another amount lets it be asked for again", () => {
    const open = { kind: "panel_tapped", opens: "account" } as const;
    const left = then(
      asked.page,
      { kind: "speaks_chosen", language: "kor_Hang" },
      { kind: "start_tapped", key: HOST_KEY, at: 0 },
      { kind: "cancel_tapped" },
      open,
    );
    const more = then(asked.page, accountOfSam({ refundable: "$5.00", refunded: "$10.00" }));

    for (const page of [then(asked.page, { kind: "elsewhere_tapped" }), left, more]) {
      expect(refundOn(page)?.button).toMatchObject({ stage: "asking" });
      expect(refundTapped(refundTapped(page).page).effects).toEqual([]);
    }
  });

  test("a refund and someone's removal are asked for at once, and the answer to one leaves the other waiting", () => {
    const voice = { kind: "voice_in_group", group: trial.id, id: voiceId("a"), name: "Ann", whose: "nobodys" } as const;
    const ofAnn = { kind: "removal_tapped", of: { kind: "delete_voice", voice } } as const;
    const first = then(asked.page, accountOfSam({ voices: [voice] }), ofAnn);
    const both = pageAfter(first, ofAnn);
    const isAskedOn = (page: PageHeld) => [refundOn(page)?.button?.stage, rememberedShown(page)[0]?.removal.stage];

    expect(both.effects).toMatchObject([{ asked: { kind: "delete_voice", voice: "a" } }]);
    expect(isAskedOn(both.page)).toEqual(["asking", "asking"]);
    expect(isAskedOn(then(both.page, answered(refund, { ...once, voices: [voice] })))).toEqual([undefined, "asking"]);
  });
});

describe("A refund overtaken by other news of the Account", () => {
  test("a refund already made isn't offered again by an older answer, and the Account is asked for anew", () => {
    const made = then(asked.page, answered(refund, once));
    const late = pageAfter(made, askedEarlier(accountOfSam({})));

    expect(refundOn(late.page)).toEqual(refundAfter(refunded));
    expect(late.effects).toContainEqual(asking(seeAccount));
  });

  test("a refund made after the Account was told of isn't offered again, though it was asked for before", () => {
    const told = then(asked.page, accountOfSam({}));
    const made = pageAfter(told, askedEarlier(answered(refund, once)));

    expect(refundOn(made.page)).toEqual(refundAfter(refunded));
    expect(made.effects).toContainEqual(asking(seeAccount));
  });

  test("a refund made stays made when an answer comes that was asked for before that was known", () => {
    const told = { ...accountOfSam({}), askedAt: 2, at: 3 };
    const made = then(asked.page, told, { ...answered(refund, once), askedAt: 1, at: 5 });
    const late = pageAfter(made, { ...told, askedAt: 4, at: 6 });

    expect(refundOn(late.page)).toEqual(refundAfter(refunded));
  });

  test("a refund of an amount that has changed says so after newer news too, and the Account is asked for anew", () => {
    const changed = answered(refund, { kind: "refundable_changed", account: samsAccount({ refundable: "$15.00" }) });
    const late = pageAfter(then(asked.page, accountOfSam({})), askedEarlier(changed));

    expect(refundOn(late.page)).toEqual(refundOn(then(asked.page, changed)));
    expect(late.effects).toContainEqual(asking(seeAccount));
  });
});

describe("What a refund says", () => {
  test("once made, it says how much was refunded and how long it can take", () => {
    expect(accountShown(then(asked.page, answered(refund, once)))?.money).toMatchObject({
      credits: "$5.00",
      refund: { button: null, says: expect.stringMatching(/\$10\.00.*10 days/) },
    });
  });

  test("with nothing to refund and nothing on its way there is nothing to show", () => {
    expect(refundAfter(accountOfSam({ refundable: null, refunded: null }))).toBeNull();
  });

  test("Credits bought while a refund is on its way can be refunded too", () => {
    expect(refundAfter(accountOfSam({ refundable: "$5.00", refunded: "$10.00" }))).toMatchObject({
      says: theAmount,
      button: { says: expect.stringContaining("$5.00"), stage: "offered" },
    });
  });

  test("a refund refused while hosting says why until the Account is opened again, and takes two taps again", () => {
    const refused = then(asked.page, answered(refund, whileHosting));

    expect(refundOn(refused)).toMatchObject({ says: something, button: { says: theAmount, stage: "offered" } });
    expect(refundOn(refused)?.says).not.toBe(refundOn(then(asked.page, answered(refund, null)))?.says);
    expect(refundTapped(refused).effects).toEqual([]);
    expect(refundTapped(refundTapped(refused).page).effects).toEqual([asking(refund)]);
    expect(refundOn(then(refused, { kind: "panel_tapped", opens: "account" }))).toEqual(refundOn(before));
  });

  test("a refund of an amount that has changed says it wasn't made, and takes two taps on the new amount", () => {
    const changed = (standing: Partial<Standing>) =>
      then(asked.page, answered(refund, { kind: "refundable_changed", account: samsAccount(standing) }));
    const more = changed({ refundable: "$15.00" });

    expect(refundOn(more)).toMatchObject({
      says: something,
      button: { says: expect.stringContaining("$15.00"), stage: "offered" },
    });
    expect(refundTapped(more).effects).toEqual([]);
    expect(refundTapped(refundTapped(more).page).effects).toEqual([asking(refundOf("$15.00"))]);
    expect(refundOn(changed({ refundable: null }))).toEqual({ says: refundOn(more)?.says, button: null });
    expect(refundOn(changed({ refundable: null, refunded: "$10.00" }))).toEqual(refundAfter(refunded));
  });

  test("a refund with no answer says so and takes two taps again, unless the Account says it was made", () => {
    const lost = pageAfter(asked.page, answered(refund, null));
    const another = accountOfSam({ refundable: "$5.00", refunded: "$10.00" });
    const anotherLost = then(
      refundTapped(refundTapped(then(before, another)).page).page,
      answered(refundOf("$5.00"), null),
      another,
    );

    expect(lost.effects).toEqual([asking(seeAccount)]);
    expect(refundOn(lost.page)).toMatchObject({ says: something, button: { says: theAmount, stage: "offered" } });
    expect(refundTapped(lost.page).effects).toEqual([]);
    expect(refundOn(then(lost.page, refunded))).toEqual(refundAfter(refunded));
    expect(refundOn(anotherLost)?.says).not.toEqual(theAmount);
  });
});

describe("The Credits row", () => {
  const creditsTap = { kind: "account_row_tapped", row: "credits" } as const;
  const buy_offers = [{ kind: "buy_offer", pays: "$6", gets: "$5" }] as const;
  const opensWith = (standing: Partial<Standing>) =>
    accountRowsShown(onAccount(accountOfSam(standing)).page, inSeoul)?.find(({ name }) => name === "credits");

  test("it opens when there is something to buy, to refund or to read about a refund, and otherwise doesn't", () => {
    const nothing = { refundable: null, refunded: null, buy_offers: [] };

    expect(opensWith({ ...nothing, buy_offers })).toMatchObject({ opens: true });
    expect(opensWith({ ...nothing, refundable: "$10.00" })).toMatchObject({ opens: true });
    expect(opensWith({ ...nothing, refunded: "$10.00" })).toMatchObject({ opens: true });
    expect(opensWith(nothing)).toMatchObject({ opens: false });
  });

  test("opening it asks for the Account again, so that the amount is fresh, and shutting it doesn't", () => {
    const withCredits = pageAfter(onAccount({ kind: "panel_tapped", opens: "account" }).page, creditsTap);

    expect(withCredits.effects).toEqual([asking(seeAccount)]);
    expect(pageAfter(withCredits.page, creditsTap).effects).toEqual([]);
  });
});

describe("Deleting an Account", () => {
  const tapOn = (refundable: string | null) => ({ kind: "delete_account_tapped", refundable }) as const;
  const tap = tapOn("$10.00");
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

    expect(told("$10.00")).toContain("$10.00");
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

  test.each(["$10.00", null])(
    "deleting with %s shown, once it has changed, shows the new amount to tap again",
    (shown) => {
      const changed = { kind: "refundable_changed", account: samsAccount({ refundable: "$15.00" }) } as const;
      const refused = [accountOfSam({ refundable: shown }), tapOn(shown), answered(deletionOf(shown), changed)];

      expect(deletionAfter(...refused)).toMatchObject({
        line: expect.stringContaining("$15.00"),
        refundable: "$15.00",
        note: something,
        ready: true,
      });
      expect(onAccount(...refused, tapOn("$15.00")).effects).toEqual([asking(deletionOf("$15.00"))]);
    },
  );
});
