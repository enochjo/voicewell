import type { ModelSize, SpeechModels, SpeechModelsNotOffered, SpeechModelsOffered } from "../wire/front_desk_asks";
import { ASKED_AGAIN_AFTER_SECONDS, type AskEffect, askingLater } from "./front_desk";
import { type PageHeld, pageIn } from "./held";
import type { Account, ModelKind, SignedIn } from "./sign_in";
import type { SignInStep } from "./step";

export function askingForSpeechModels({ sign_in }: Pick<Account, "sign_in">, after: number): AskEffect {
  return askingLater({ kind: "see_speech_models", sign_in }, after);
}

export function speechModelsTold(
  account: SignedIn,
  answer: SpeechModelsOffered | SpeechModelsNotOffered | null,
): SignInStep {
  switch (answer?.kind) {
    case undefined:
      return {
        signIn: account,
        effects: account.offered === null ? [askingForSpeechModels(account, ASKED_AGAIN_AFTER_SECONDS)] : [],
      };
    case "speech_models_offered":
      return { signIn: { ...account, offered: answer }, effects: [] };
    case "speech_models_not_offered":
      return { signIn: { ...account, offered: null }, effects: [] };
  }
}

export function sizeChosen(account: SignedIn, of: ModelKind, size: ModelSize): SignedIn {
  if (account.offered === null) {
    throw new Error("The person chose a size where none is offered");
  }
  return { ...account, speechModels: { ...chosenOf(account.speechModels, account.offered), [of]: size } };
}

export function speechModelsAsked({ speechModels, offered }: Account): SpeechModels | null {
  return offered !== null && pricedIn(offered, speechModels) === undefined ? null : speechModels;
}

function chosenOf(speechModels: SpeechModels | null, offered: SpeechModelsOffered): SpeechModels {
  return pricedIn(offered, speechModels)?.speech_models ?? offered.usual;
}

function pricedIn({ pairs }: SpeechModelsOffered, pair: SpeechModels | null) {
  return pairs.find(({ speech_models: { ctc, llm } }) => ctc === pair?.ctc && llm === pair.llm);
}

export function speechModelsNamed({ ctc, llm }: SpeechModels): string {
  return `CTC ${ctc}, LLM ${llm}`;
}

export interface SpeechModelsShown {
  readonly named: string;
  readonly kinds: readonly SizesShown[];
  readonly price: string;
}

export interface SizesShown {
  readonly kind: ModelKind;
  readonly name: string;
  readonly sizes: readonly { readonly size: ModelSize; readonly chosen: boolean }[];
}

function priceSays(price: string, { highest_hourly_price: highest }: SpeechModelsOffered): string {
  return `About ${price} an hour, or up to ${highest} if cheaper cards are taken, plus translation.`;
}

const KINDS = [
  { kind: "ctc", name: "CTC" },
  { kind: "llm", name: "LLM" },
] as const;

export function speechModelsShown(page: PageHeld): SpeechModelsShown | null {
  const { signIn } = pageIn(page);
  if (signIn.kind !== "signed_in" || signIn.group === null || signIn.offered === null) {
    return null;
  }
  const { speechModels, offered } = signIn;
  const chosen = chosenOf(speechModels, offered);
  const price = pricedIn(offered, chosen)?.hourly_price ?? null;
  return {
    named: speechModelsNamed(chosen),
    kinds: KINDS.map(({ kind, name }) => ({
      kind,
      name,
      sizes: [...new Set(offered.pairs.map((pair) => pair.speech_models[kind]))].map((size) => ({
        size,
        chosen: size === chosen[kind],
      })),
    })),
    price: price === null ? "The price can't be shown right now." : priceSays(price, offered),
  };
}
