import { type LanguageCode, targetLanguages } from "../wire/session_messages";

export function isReadable(code: unknown): code is LanguageCode {
  return typeof code === "string" && Object.hasOwn(targetLanguages, code);
}

export const READABLE = Object.keys(targetLanguages).filter(isReadable);
