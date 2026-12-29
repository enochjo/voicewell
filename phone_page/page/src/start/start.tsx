import { useRef } from "react";
import { Account, Balance } from "../account/account";
import { languageShown } from "../core/languages";
import { groupsShown, type OpenShown, openShown, type StartShown, startShown } from "../core/start";
import { useFieldLetGo } from "../parts/hooks/field_let_go";
import { Choice, Choices, GoogleButton, LanguageChoices, MainButton, NameField, QuietButton } from "../parts/parts";
import { Pick, SentenceLine, SentencePlace } from "../parts/sentence";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { useFieldReady } from "./hooks/field_ready";
import { Members } from "./members";
import { Panel } from "./panel";
import "./start.css";

export function Start() {
  const { happened, world, page } = usePage();
  const { group, speaks, problem, button } = startShown(page);
  const opened = openShown(page);
  const open = opened.panel;
  const isOpen = (panel: OpenShown["panel"]) => open === panel;
  const { chosen, making } = groupsShown(page);
  return (
    <SentencePlace
      corner={<Balance open={isOpen("account")} />}
      sentence={
        <>
          <SentenceLine>Start a session with</SentenceLine>
          {group === null ? (
            <SentenceLine>anyone, reading in </SentenceLine>
          ) : (
            <SentenceLine>
              <GroupPick group={group} />
              <span className="sentence-words">, reading in </span>
            </SentenceLine>
          )}
          <SentenceLine>
            <Pick
              holds="own_words"
              open={isOpen("languages")}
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
        open={open}
        chosen={{ groups: chosen, new_group: chosen, languages: languageShown(page) }}
        holds={{
          groups: <Groups />,
          new_group: <NewGroup open={isOpen("new_group")} making={making} />,
          members: <Members />,
          account: <Account opened={opened} />,
          languages: <LanguageChoices page={page} />,
        }}
      />
    </SentencePlace>
  );
}

function GroupPick({ group: { name, tapped, open } }: { readonly group: NonNullable<StartShown["group"]> }) {
  const { happened } = usePage();
  return (
    <Pick holds="made_name" open={open} onClick={tapped === null ? null : () => happened(tapped)}>
      {name}
    </Pick>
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
              holds="made_name"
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
