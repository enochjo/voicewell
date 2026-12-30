import { useRef } from "react";
import { Account, Balance } from "../account/account";
import { languageShown } from "../core/languages";
import { groupsShown, openShown, startShown } from "../core/start";
import { useFieldLetGo } from "../parts/hooks/field_let_go";
import { Choice, Choices, GoogleButton, LanguageChoices, MainButton, NameField, QuietButton } from "../parts/parts";
import { Pick, SentenceLine, SentencePlace } from "../parts/sentence";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { useFieldReady } from "./hooks/field_ready";
import { Members } from "./members";
import { Models } from "./models";
import { Panel } from "./panel";
import "./start.css";

export function Start() {
  const { happened, world, page } = usePage();
  const { group, speaks, problem, button } = startShown(page);
  const { panel: open, leaf, row } = openShown(page);
  const opens = group?.opens ?? null;
  const { chosen, making } = groupsShown(page);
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
              <Pick madeName={true} open={group.open} onClick={groupTapped}>
                {group.name}
              </Pick>
              <span className="sentence-words">, reading in </span>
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
          <GoogleButton shown={button} />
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
        open={leaf}
        chosen={{ groups: chosen, new_group: chosen, languages: languageShown(page) }}
        holds={{
          groups: <Groups />,
          new_group: <NewGroup open={open === "new_group"} making={making} />,
          members: <Members />,
          account: <Account open={row} />,
          languages: <LanguageChoices page={page} />,
          models: <Models open={open === "models"} />,
        }}
      />
    </SentencePlace>
  );
}

function Groups() {
  const { happened, page } = usePage();
  const { groups, membersReady } = groupsShown(page);
  return (
    <div className="groups">
      <div className="groups-list">
        <Choices>
          {groups.map(({ chosen, ...group }) => (
            <Choice
              key={group.id}
              madeName={true}
              is={chosen ? "chosen" : "another"}
              onClick={() => happened({ kind: "group_chosen", group })}
            >
              {group.name}
            </Choice>
          ))}
        </Choices>
      </div>
      <div className="groups-buttons">
        <QuietButton onClick={membersReady ? () => happened({ kind: "panel_tapped", opens: "members" }) : null}>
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
