import type { InvitedShown } from "../core/joining";
import { LanguageChoices, MainButton, QuietButton } from "../parts/parts";
import { Pick, SentencePlace } from "../parts/sentence";
import { usePage } from "../world/page_given";
import { Panel } from "./panel";
import "./invited.css";

export function Invited({ shown, speaks }: { readonly shown: InvitedShown; readonly speaks: string | null }) {
  const { happened } = usePage();
  const { group, speaks: language, choosing, micAsks, problem } = shown;
  const joins = (mic: boolean) => (problem === null ? () => happened({ kind: "join_tapped", mic }) : null);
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
      line={problem ?? micAsks}
      button={
        <>
          <MainButton onClick={joins(true)}>Join session</MainButton>
          <QuietButton onClick={joins(false)}>Join without mic</QuietButton>
        </>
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
