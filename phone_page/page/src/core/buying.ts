import type { AskEffect } from "./front_desk";
import { type Beginning, type Into, machine, type StateOf, type StepTo, stays } from "./machine";

type BuyingStands = { readonly kind: "idle" } | { readonly kind: "asking" } | { readonly kind: "failed" };

interface BuyingLeadsTo {
  readonly idle: "asking";
  readonly asking: "idle" | "failed";
  readonly failed: "idle" | "asking";
}

export type Buying = StateOf<BuyingStands>;

type BuyingAt<Kind extends Buying["kind"]> = Extract<Buying, { readonly kind: Kind }>;

type LeadsBuyingTo<Kind extends Buying["kind"]> = BuyingAt<Into<BuyingLeadsTo, Kind>>;

const { begins, goes } = machine<BuyingStands, BuyingLeadsTo, "idle">({
  idle: [],
  asking: [{ kind: "close_checkout" }],
  failed: [],
});

export const nothingBought: Beginning<BuyingAt<"idle">> = begins({ kind: "idle" }, []);

export const buyingAsked = (was: LeadsBuyingTo<"asking">, ask: AskEffect): StepTo<BuyingAt<"asking">> =>
  goes(was, { kind: "asking" }, [{ kind: "begin_checkout" }, ask]);

export const buyingOffered = (was: BuyingAt<"asking">, address: string): StepTo<BuyingAt<"idle">> =>
  goes(was, { kind: "idle" }, [{ kind: "open_checkout", address }]);

export const buyingFailed = (was: LeadsBuyingTo<"failed">): StepTo<BuyingAt<"failed">> =>
  goes(was, { kind: "failed" }, []);

export function buyingRead(was: Buying): StepTo<Buying> {
  switch (was.kind) {
    case "failed":
      return goes(was, { kind: "idle" }, []);
    case "idle":
    case "asking":
      return stays(was, []);
  }
}

export function buyingSays({ kind }: Buying): string | null {
  switch (kind) {
    case "idle":
    case "asking":
      return null;
    case "failed":
      return "Buying couldn't start. Try again.";
  }
}
