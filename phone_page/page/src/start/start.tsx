import { useRef } from "react";
import { Account, Balance } from "../account/account";
import { languageShown } from "../core/languages";
import { groupsShown, openShown, type StartShown, startShown } from "../core/start";
import { useFolding } from "../look/motion";
import { useFieldLetGo } from "../parts/hooks/field_let_go";
import { Choice, Choices, GoogleButton, LanguageChoices, MainButton, NameField, QuietButton } from "../parts/parts";
import { Named, Pick, SentenceLine, SentencePlace } from "../parts/sentence";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { useFieldReady } from "./hooks/field_ready";
import { Members } from "./members";
import { Models } from "./models";
import { Panel } from "./panel";
import "./start.css";

export function Start() {
  const { happened, page } = usePage();
  const { group, speaks, problem, button } = startShown(page);
  const { panel: open, leaf, row, cards } = openShown(page);
  const { chosen, making } = groupsShown(page);
  const folding = useFolding(leaf, { groups: chosen, new_group: chosen, languages: languageShown(page) });
  return (
    <SentencePlace
      corner={<Balance open={open === "account"} />}
      sentence={
        <>
          <SentenceLine words="Start a session with">
            <WithWhom group={group} />
          </SentenceLine>
          <SentenceLine words="reading in">
            <Pick open={open === "languages"} onClick={() => happened({ kind: "panel_tapped", opens: "languages" })}>
              {speaks}
            </Pick>
          </SentenceLine>
        </>
      }
      line={problem}
      button={<StartButton button={button} />}
      folds={folding.folds}
    >
      <Panel
        open={leaf}
        folding={folding}
        holds={{
          groups: <Groups />,
          new_group: <NewGroup open={open === "new_group"} making={making} />,
          members: <Members />,
          account: <Account open={row} />,
          languages: <LanguageChoices page={page} />,
          models: <Models open={open === "models"} listed={cards} />,
        }}
      />
    </SentencePlace>
  );
}

function WithWhom({ group }: { readonly group: StartShown["group"] }) {
  const { happened } = usePage();
  if (group === null) {
    return <Named>anyone</Named>;
  }
  const { name, opens, open } = group;
  return opens === null ? (
    <Named>{name}</Named>
  ) : (
    <Pick open={open} onClick={() => happened({ kind: "panel_tapped", opens })}>
      {name}
    </Pick>
  );
}

function StartButton({ button }: { readonly button: StartShown["button"] }) {
  const { happened, world } = usePage();
  switch (button.kind) {
    case "google":
      return <GoogleButton shown={button} />;
    case "host_link":
      return null;
    case "start":
      return (
        <MainButton
          onClick={button.ready ? () => happened({ kind: "start_tapped", key: world.newKey(), at: clock.now() }) : null}
        >
          Start session
        </MainButton>
      );
  }
}

function Groups() {
  const { happened, page } = usePage();
  const { groups, members } = groupsShown(page);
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
        {members === null ? null : (
          <QuietButton
            onClick={members === "ready" ? () => happened({ kind: "panel_tapped", opens: "members" }) : null}
          >
            See Members
          </QuietButton>
        )}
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
