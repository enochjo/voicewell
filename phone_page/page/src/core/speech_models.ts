import type {
  CardOffered,
  ModelSize,
  SpeechModels,
  SpeechModelsNotOffered,
  SpeechModelsOffered,
} from "../wire/front_desk_asks";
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
  return { ...account, speechModels: resized(chosenOf(account.speechModels, account.offered), of, size) };
}

function resized(speechModels: SpeechModels, of: ModelKind, size: ModelSize): SpeechModels {
  switch (of) {
    case "ctc":
      return { ...speechModels, ctc: size };
    case "llm":
      return { ...speechModels, llm: size };
  }
}

export function speechModelsAsked({ speechModels, offered }: Account): SpeechModels | null {
  return offered !== null && offeredIn(offered, speechModels) === undefined ? null : speechModels;
}

function chosenOf(speechModels: SpeechModels | null, offered: SpeechModelsOffered): SpeechModels {
  return offeredIn(offered, speechModels)?.speech_models ?? offered.usual;
}

function offeredIn({ pairs }: SpeechModelsOffered, pair: SpeechModels | null) {
  return pairs.find(({ speech_models: { ctc, llm } }) => ctc === pair?.ctc && llm === pair.llm);
}

export function speechModelsNamed({ ctc, llm }: SpeechModels): string {
  return `CTC ${ctc}, LLM ${llm}`;
}

export interface SpeechModelsShown {
  readonly kinds: readonly SizesShown[];
  readonly cards: CardsShown | null;
}

export interface SizesShown {
  readonly kind: ModelKind;
  readonly name: string;
  readonly model: string;
  readonly sizes: readonly ModelSize[];
  readonly chosen: ModelSize;
}

export interface CardsShown {
  readonly counted: string;
  readonly from: string;
  readonly each: readonly CardOffered[];
}

const KINDS = [
  { kind: "ctc", name: "Live", model: "CTC" },
  { kind: "llm", name: "Corrected", model: "LLM" },
] as const;

export function speechModelsShown(page: PageHeld): SpeechModelsShown | null {
  const { signIn } = pageIn(page);
  if (signIn.kind !== "signed_in" || signIn.group === null || signIn.offered === null) {
    return null;
  }
  const { speechModels, offered } = signIn;
  const chosen = chosenOf(speechModels, offered);
  return {
    kinds: KINDS.map(({ kind, name, model }) => ({
      kind,
      name,
      model,
      sizes: [...new Set(offered.pairs.map((pair) => pair.speech_models[kind]))],
      chosen: chosen[kind],
    })),
    cards: cardsShown(offeredIn(offered, chosen)?.cards ?? []),
  };
}

function cardsShown(cards: readonly CardOffered[]): CardsShown | null {
  const [cheapest] = cards;
  return cheapest === undefined
    ? null
    : {
        counted: cards.length === 1 ? "Cheapest of 1 card" : `Cheapest of ${cards.length} cards`,
        from: `from ${cheapest.hourly_price}/hr`,
        each: cards,
      };
}
