import type { Happening } from "../core/happening";
import type { LanguageShown } from "../core/languages";
import { LanguageIcon } from "../parts/icons";
import { LanguageChoices } from "../parts/parts";
import { type TappableRow, UnderWords } from "../parts/rows";

export function languageRow({
  languages,
  speaks,
  tapped,
}: {
  readonly languages: readonly LanguageShown[];
  readonly speaks: string;
  readonly tapped: Happening;
}): TappableRow<"languages"> {
  return {
    name: "languages",
    icon: <LanguageIcon />,
    label: "Language",
    danger: false,
    end: speaks,
    opens: (
      <UnderWords>
        <LanguageChoices languages={languages} />
      </UnderWords>
    ),
    tapped,
  };
}
