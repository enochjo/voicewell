import { useRef } from "react";
import { Account, Balance } from "../account/account";
import { languageShown } from "../core/languages";
import { groupsShown, openShown, startShown } from "../core/start";
import { useFieldLetGo } from "../parts/hooks/field_let_go";
import {
  Choice,
  Choices,
  GoogleButton,
  LanguageChoices,
  MainButton,
  NameField,
  QuietButton,
  ShortButton,
  typedIn,
} from "../parts/parts";
import { Pick, READING_IN, SentenceLine, SentencePlace } from "../parts/sentence";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { useFieldReady } from "./hooks/field_ready";
import { Members } from "./members";
import { Panel } from "./panel";
import "./start.css";

export function Start() {
  const { happened, world, page } = usePage();
  const { group, speaks, problem, button } = startShown(page);
  const { panel, isOpen, row } = openShown(page);
  const { chosen, making } = groupsShown(page);
  const picks = group?.picks ?? null;
  return (
    <SentencePlace
      corner={<Balance open={isOpen.account} />}
      sentence={
        <>
          <SentenceLine>Start a session with</SentenceLine>
          {group === null ? (
            <SentenceLine>{`anyone, ${READING_IN}`}</SentenceLine>
          ) : (
            <SentenceLine>
              <Pick
                holds="made_name"
                picking={
                  picks === null
                    ? null
                    : { open: picks.open, tapped: () => happened({ kind: "panel_tapped", opens: picks.panel }) }
                }
              >
                {group.name}
              </Pick>
              {`, ${READING_IN}`}
            </SentenceLine>
          )}
          <SentenceLine>
            <Pick
              holds="own_words"
              picking={{
                open: isOpen.languages,
                tapped: () => happened({ kind: "panel_tapped", opens: "languages" }),
              }}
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
        open={panel}
        chosen={{ groups: chosen?.group ?? null, new_group: chosen?.group ?? null, languages: languageShown(page) }}
        holds={{
          groups: <Groups />,
          new_group: <NewGroup open={isOpen.new_group} making={making} />,
          members: <Members />,
          account: <Account open={row} />,
          languages: <LanguageChoices page={page} />,
        }}
      />
    </SentencePlace>
  );
}

function Groups() {
  const { happened, page } = usePage();
  const { groups, chosen: picked } = groupsShown(page);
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
        <QuietButton onClick={picked?.membersReady ? () => happened({ kind: "panel_tapped", opens: "members" }) : null}>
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
  const create = () => happened({ kind: "group_named", name: typedIn(field) });
  return (
    <form
      className="new-group"
      onSubmit={(event) => {
        event.preventDefault();
        return create();
      }}
    >
      <NameField field={field} label="Name of the Group" name={null} stands="beside_a_button" />
      <ShortButton onClick={making ? null : create}>Create</ShortButton>
    </form>
  );
}
