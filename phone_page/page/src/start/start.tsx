import { useRef } from "react";
import { Account, Balance } from "../account/account";
import type { PlaceOf } from "../core/place";
import { groupsShown, startShown } from "../core/start";
import { useFieldLetGo } from "../parts/hooks/field_let_go";
import { Choice, Choices, GoogleButton, LanguageChoices, MainButton, NameField, QuietButton } from "../parts/parts";
import { Pick, SentenceLine, SentencePlace } from "../parts/sentence";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { useFieldReady } from "./hooks/field_ready";
import { Members } from "./members";
import { Panel } from "./panel";
import "./start.css";

export function Start({ place }: { readonly place: PlaceOf<"start"> }) {
  const { happened, world, signIn } = usePage();
  const { group, speaks, problem, button } = startShown(place, signIn);
  const { open } = place;
  const opens = group?.opens ?? null;
  const chosenGroup = signIn.kind === "signed_in" ? (signIn.group?.id ?? null) : null;
  const groupTapped = opens === null ? null : () => happened({ kind: "panel_tapped", opens });
  return (
    <SentencePlace
      corner={<Balance open={open === "account"} />}
      sentence={
        <>
          <SentenceLine>Start a session with</SentenceLine>
          {group === null ? (
            <SentenceLine>anyone, reading in </SentenceLine>
          ) : (
            <SentenceLine>
              <Pick madeName open={open !== null && open === opens} onClick={groupTapped}>
                {group.name}
              </Pick>
              {", reading in "}
            </SentenceLine>
          )}
          <SentenceLine>
            <Pick
              madeName={false}
              open={open === "languages"}
              onClick={() => happened({ kind: "panel_tapped", opens: "languages" })}
            >
              {speaks}
            </Pick>
          </SentenceLine>
        </>
      }
      line={problem}
      button={
        button.kind === "google" ? (
          <GoogleButton clientId={button.clientId} stage={button.stage} />
        ) : (
          <MainButton
            onClick={
              button.ready ? () => happened({ kind: "start_tapped", key: world.newKey(), at: clock.now() }) : null
            }
          >
            Start session
          </MainButton>
        )
      }
    >
      <Panel
        open={open}
        chosen={{ groups: chosenGroup, new_group: chosenGroup, languages: place.speaks }}
        holds={{
          groups: <Groups />,
          new_group: <NewGroup open={open === "new_group"} making={groupsShown(signIn).making} />,
          members: <Members place={place} />,
          account: <Account open={place.row} />,
          languages: <LanguageChoices speaks={place.speaks} />,
        }}
      />
    </SentencePlace>
  );
}

function Groups() {
  const { happened, signIn } = usePage();
  const { groups, membersKnown } = groupsShown(signIn);
  return (
    <div className="groups">
      <div className="groups-list">
        <Choices>
          {groups.map(({ chosen, ...group }) => (
            <Choice
              key={group.id}
              madeName
              is={chosen ? "chosen" : "another"}
              onClick={() => happened({ kind: "group_chosen", group })}
            >
              {group.name}
            </Choice>
          ))}
        </Choices>
      </div>
      <div className="groups-buttons">
        <QuietButton onClick={membersKnown ? () => happened({ kind: "panel_tapped", opens: "members" }) : null}>
          See Members
        </QuietButton>
        <QuietButton onClick={() => happened({ kind: "panel_tapped", opens: "new_group" })}>+ Create Group</QuietButton>
      </div>
    </div>
  );
}

function NewGroup({ open, making }: { readonly open: boolean; readonly making: boolean }) {
  const { happened } = usePage();
  const field = useRef<HTMLInputElement>(null);
  useFieldReady(field, open);
  useFieldLetGo(field, making);
  const create = () => happened({ kind: "group_named", name: field.current?.value ?? "" });
  return (
    <form
      className="new-group"
      onSubmit={(event) => {
        event.preventDefault();
        create();
      }}
    >
      <NameField field={field} label="Name of the Group" name="" />
      <QuietButton onClick={making ? null : create}>Create</QuietButton>
    </form>
  );
}
