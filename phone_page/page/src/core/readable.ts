import { readableLanguageDeviceTags } from "../wire/session_messages";

type ReadableCode = keyof typeof readableLanguageDeviceTags;

export function isReadable(code: unknown): code is ReadableCode {
  return typeof code === "string" && Object.hasOwn(readableLanguageDeviceTags, code);
}

export const READABLE = Object.keys(readableLanguageDeviceTags).filter(isReadable);
