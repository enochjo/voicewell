import { type PageHeld, pageIn } from "./held";
import { type NameShown, removalShown } from "./removal";

export function rememberedShown(page: PageHeld): readonly NameShown[] {
  const { signIn } = pageIn(page);
  if (signIn.kind !== "signed_in") {
    return [];
  }
  return signIn.voices
    .filter(({ group }) => group === signIn.group?.id)
    .map((voice) => ({
      id: voice.id,
      name: voice.name,
      removal: removalShown(signIn, { kind: "delete_voice", voice }),
    }));
}
