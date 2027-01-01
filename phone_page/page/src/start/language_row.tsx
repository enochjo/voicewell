import type { Happening } from "../core/happening";
import type { PageHeld } from "../core/held";
import { languagesShown } from "../core/languages";
import { LanguageIcon } from "../parts/icons";
import { LanguageChoices } from "../parts/parts";
import { type TappableRow, UnderWords } from "../parts/rows";

export function languageRow({
  page,
  speaks,
  tapped,
}: {
  readonly page: PageHeld;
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
        <LanguageChoices languages={languagesShown(page)} />
      </UnderWords>
    ),
    tapped,
  };
}
