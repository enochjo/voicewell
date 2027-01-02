import type { InvitedShown } from "../core/joining";
import { languageShown, languagesShown } from "../core/languages";
import { useFolding } from "../look/motion";
import { MainButton } from "../parts/parts";
import { Rows } from "../parts/rows";
import { Named, SentenceLine, SentencePlace } from "../parts/sentence";
import { usePage } from "../world/page_given";
import { languageRow } from "./language_row";
import { Panel } from "./panel";

export function Invited({ shown }: { readonly shown: InvitedShown }) {
  const { happened, page } = usePage();
  const { group, speaks, choosing, line, ready } = shown;
  const open = choosing ? "languages" : null;
  const folding = useFolding(open, { languages: languageShown(page) });
  return (
    <SentencePlace
      corner={null}
      instead={null}
      sentence={
        <SentenceLine words="Join">
          <Named>{group}</Named>
        </SentenceLine>
      }
      line={line}
      button={<MainButton onClick={ready ? () => happened({ kind: "join_tapped" }) : null}>Join session</MainButton>}
      folds={folding.folds}
    >
      <Panel
        open="rows"
        folding={folding}
        holds={{
          rows: (
            <Rows
              open={open}
              folds={folding.folds}
              cards={[
                [
                  languageRow({
                    languages: languagesShown(page),
                    speaks,
                    tapped: { kind: "invited_languages_tapped" },
                  }),
                ],
              ]}
            />
          ),
        }}
      />
    </SentencePlace>
  );
}
