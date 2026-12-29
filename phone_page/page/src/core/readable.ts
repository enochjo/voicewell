import { type Language, languageChosen, targetLanguageDeviceTags, targetLanguages } from "../wire/session_messages";

export function languageIn(code: unknown): Language | null {
  const chosenOne = { kind: "language_chosen", language: code };
  return languageChosen.is(chosenOne) && chosenOne.language in targetLanguages ? chosenOne.language : null;
}

export function readableOf(deviceLanguages: readonly string[]): Language | null {
  const tags = Object.entries(targetLanguageDeviceTags);
  const [readable] = deviceLanguages
    .map((tag) => tag.split("-")[0]?.toLowerCase())
    .flatMap((spoken) => tags.filter(([, tag]) => tag === spoken));
  return readable === undefined ? null : languageIn(readable[0]);
}

export function nameOf(language: Language): string {
  return new Map<string, string>(Object.entries(targetLanguages)).get(language) ?? "another language";
}
