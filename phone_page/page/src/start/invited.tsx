import type { InvitedShown } from "../core/joining";
import { languageShown } from "../core/languages";
import { useFolding } from "../look/motion";
import { LanguageChoices, MainButton } from "../parts/parts";
import { Named, Pick, SentenceLine, SentencePlace } from "../parts/sentence";
import { usePage } from "../world/page_given";
import { Panel } from "./panel";

export function Invited({ shown }: { readonly shown: InvitedShown }) {
  const { happened, page } = usePage();
  const { group, speaks, choosing, line, ready } = shown;
  const open = choosing ? "languages" : null;
  const folding = useFolding(open, { languages: languageShown(page) });
  return (
    <SentencePlace
      corner={null}
      sentence={
        <>
          <SentenceLine words="Join">
            <Named>{group}</Named>
          </SentenceLine>
          <SentenceLine words="reading in">
            <Pick open={choosing} onClick={() => happened({ kind: "invited_languages_tapped" })}>
              {speaks}
            </Pick>
          </SentenceLine>
        </>
      }
      line={line}
      button={<MainButton onClick={ready ? () => happened({ kind: "join_tapped" }) : null}>Join session</MainButton>}
      folds={folding.folds}
    >
      <Panel
        open={open}
        folding={folding}
        holds={{
          languages: <LanguageChoices page={page} />,
        }}
      />
    </SentencePlace>
  );
}
