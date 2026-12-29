import { type Asked, asking } from "./front_desk";
import { type AsksFor, type Beginning, type HoldsOpen, machine, type StateOf, type StepTo, stays } from "./machine";

type BuyingStands = { readonly kind: "idle" } | { readonly kind: "asking" } | { readonly kind: "failed" };

interface BuyingLeadsTo {
  readonly idle: "asking";
  readonly asking: "idle" | "failed";
  readonly failed: "idle" | "asking";
}

interface BuyingHolds {
  readonly asking: HoldsOpen<"checkout"> & AsksFor<"buy">;
}

export type Buying = StateOf<BuyingStands, BuyingLeadsTo, BuyingHolds>;

type BuyingAt<Kind extends Buying["kind"]> = Extract<Buying, { readonly kind: Kind }>;

const { begins, goes } = machine<BuyingStands, BuyingLeadsTo, "idle", BuyingHolds>({ asking: "checkout" });

export const nothingBought: Beginning<BuyingAt<"idle">> = begins({ kind: "idle" }, []);

export function buyingAsked(was: Buying, buy: Asked<"buy">): StepTo<BuyingAt<"asking">> {
  switch (was.kind) {
    case "idle":
    case "failed":
      return goes(was, { kind: "asking" }, [{ kind: "begin_checkout" }, asking(buy)]);
    case "asking":
      return stays(was, []);
  }
}

export const buyingOffered = (was: BuyingAt<"asking">, address: string): StepTo<BuyingAt<"idle">> =>
  goes(was, { kind: "idle" }, [{ kind: "open_checkout", address }]);

export const buyingFailed = (was: BuyingAt<"asking">): StepTo<BuyingAt<"failed">> => goes(was, { kind: "failed" }, []);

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
