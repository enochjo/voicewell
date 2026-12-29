import { type InvitedShown, JOINS_SHOWN } from "../core/joining";
import { languageShown } from "../core/languages";
import { LanguageChoices, MainButton, QuietButton } from "../parts/parts";
import { Pick, READING_IN, SentencePlace, SentenceWords } from "../parts/sentence";
import { usePage } from "../world/page_given";
import { Panel } from "./panel";
import "./invited.css";

export function Invited({ shown }: { readonly shown: InvitedShown }) {
  const { happened, page } = usePage();
  const { group, speaks, choosing, line, ready } = shown;
  const language = languageShown(page);
  return (
    <SentencePlace
      corner={null}
      sentence={
        <span className="invited">
          <span className="invited-to made-name">Join {group},</span>
          <span className="invited-reading">
            <SentenceWords>{READING_IN}</SentenceWords>
            <span className={language === null ? "invited-pick unchosen" : "invited-pick"}>
              <Pick
                holds="own_words"
                picking={{ open: choosing, tapped: () => happened({ kind: "invited_languages_tapped" }) }}
              >
                {speaks}
              </Pick>
            </span>
          </span>
        </span>
      }
      line={line}
      button={
        <>
          <MainButton onClick={ready ? () => happened({ kind: "join_tapped", mic: true }) : null}>
            {JOINS_SHOWN.withMic}
          </MainButton>
          <QuietButton onClick={ready ? () => happened({ kind: "join_tapped", mic: false }) : null}>
            {JOINS_SHOWN.withoutMic}
          </QuietButton>
        </>
      }
    >
      <Panel
        open={choosing ? "languages" : null}
        chosen={{ languages: language }}
        holds={{
          languages: <LanguageChoices page={page} />,
        }}
      />
    </SentencePlace>
  );
}
