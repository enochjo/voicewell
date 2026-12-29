import type { InvitedShown } from "../core/joining";
import { languageShown } from "../core/languages";
import { LanguageChoices, MainButton, QuietButton } from "../parts/parts";
import { Pick, SentencePlace } from "../parts/sentence";
import { usePage } from "../world/page_given";
import { Panel } from "./panel";
import "./invited.css";

export function Invited({ shown }: { readonly shown: InvitedShown }) {
  const { happened, page } = usePage();
  const { group, speaks, choosing, line, ready } = shown;
  const language = languageShown(page);
  const joins = (how: { readonly mic: boolean }) => (ready ? () => happened({ kind: "join_tapped", ...how }) : null);
  return (
    <SentencePlace
      corner={null}
      sentence={
        <>
          <span className="invited-to made-name">Join {group},</span>
          <span className={language === null ? "invited-reading unchosen" : "invited-reading"}>
            <span className="sentence-words">reading in </span>
            <Pick
              holds="own_words"
              picking={{ open: choosing, tapped: () => happened({ kind: "invited_languages_tapped" }) }}
            >
              {speaks}
            </Pick>
          </span>
        </>
      }
      line={line}
      button={
        <>
          <MainButton onClick={joins({ mic: true })}>Join session</MainButton>
          <QuietButton onClick={joins({ mic: false })}>Join without mic</QuietButton>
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
