import type { InvitedShown } from "../core/joining";
import { LanguageChoices, MainButton } from "../parts/parts";
import { Pick, SentencePlace } from "../parts/sentence";
import { usePage } from "../world/page_given";
import { Panel } from "./panel";
import "./invited.css";

export function Invited({ shown, speaks }: { readonly shown: InvitedShown; readonly speaks: string | null }) {
  const { happened } = usePage();
  const { group, speaks: language, choosing, problem } = shown;
  return (
    <SentencePlace
      sentence={
        <>
          <span className="invited-to made-name">Join {group},</span>
          <span className={speaks === null ? "invited-reading unchosen" : "invited-reading"}>
            <span className="sentence-words">{"reading in "}</span>
            <Pick madeName={false} open={choosing} onClick={() => happened({ kind: "invited_languages_tapped" })}>
              {language}
            </Pick>
          </span>
        </>
      }
      line={problem}
      button={
        <MainButton onClick={problem === null ? () => happened({ kind: "join_tapped" }) : null}>
          Join session
        </MainButton>
      }
    >
      <Panel
        open={choosing ? "languages" : null}
        chosen={{ languages: speaks }}
        holds={{
          languages: <LanguageChoices speaks={speaks} />,
        }}
      />
    </SentencePlace>
  );
}
