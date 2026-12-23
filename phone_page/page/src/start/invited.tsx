// You're invited: "Join Family, reading in English", the button that does it, and the languages to choose from.
import { LanguageChoices, MainButton } from "../parts/parts";
import { Pick, SentenceLine, SentencePlace } from "../parts/sentence";
import { invitedShown } from "../pure_piece/joining";
import type { PlaceOf } from "../pure_piece/place";
import { usePage } from "../world/page_given";
import { Panel } from "./panel";

/** You're invited on `place`, where a Guest's page shows it. */
export function Invited({ place }: { readonly place: PlaceOf<"starting_up" | "joining" | "in_session"> }) {
  const { happened } = usePage();
  const shown = invitedShown(place);
  if (shown === null) {
    return null;
  }
  const { group, speaks, choosing, problem } = shown;
  return (
    <SentencePlace
      sentence={
        <>
          <SentenceLine room={1}>
            {"Join "}
            <span className="made-name">{group}</span>,
          </SentenceLine>
          {/* As tall as Start's, so the longest language's name moves nothing. */}
          <SentenceLine room={2}>
            {"reading in "}
            <Pick madeName={false} open={choosing} onClick={() => happened({ kind: "invited_languages_tapped" })}>
              {speaks}
            </Pick>
          </SentenceLine>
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
          languages: <LanguageChoices speaks={place.speaks} />,
        }}
      />
    </SentencePlace>
  );
}
