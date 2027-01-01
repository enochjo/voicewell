import { expect, test } from "vitest";
import { asks } from "./page/src/wire/front_desk_asks";
import { toPhone } from "./page/src/wire/session_messages";
import { CASTS } from "./played_orders/casts";
import { EVERY_HAPPENING } from "./played_orders/happenings";
import { randomOrders } from "./played_orders/orders";

const EVERY_ANSWER = Object.entries(asks).flatMap(([asked, { answers }]) =>
  [...answers.kinds, "nothing"].map((answer) => `${asked}: ${answer}`),
);

test("no order of taps, answers and lost connections breaks a promise of the page's", () => {
  const met = randomOrders(CASTS);

  expect(met.happenings).toEqual(new Set(EVERY_HAPPENING));
  expect(met.answers).toEqual(new Set(EVERY_ANSWER));
  expect(met.messages).toEqual(new Set(toPhone.kinds));
}, 60_000);
