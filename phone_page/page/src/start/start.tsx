import { useRef } from "react";
import { Account, Balance } from "../account/account";
import { AccountCard } from "../account/card";
import { languageShown } from "../core/languages";
import { speechModelsShown } from "../core/speech_models";
import { groupsShown, openShown, type StartShown, startShown } from "../core/start";
import { useFolding } from "../look/motion";
import { useFieldLetGo } from "../parts/hooks/field_let_go";
import { GoogleButton, MainButton, NameField, QuietButton } from "../parts/parts";
import { Rows } from "../parts/rows";
import { Named, Pick, SentenceLine, SentencePlace } from "../parts/sentence";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { useFieldReady } from "./hooks/field_ready";
import { languageRow } from "./language_row";
import { Members } from "./members";
import { modelsRow } from "./models";
import { BelowOtherGroups } from "./other_groups";
import { Panel } from "./panel";
import "./start.css";

export function Start() {
  const { page } = usePage();
  const { heading, group, speaks, problem, button } = startShown(page);
  const { panel: open, leaf, row, cardsListed } = openShown(page);
  const { chosen, making } = groupsShown(page);
  const models = speechModelsShown(page);
  const balance = useRef<HTMLButtonElement>(null);
  const accountOpen = heading === "account";
  const folding = useFolding(open, { new_group: chosen, languages: languageShown(page) });
  return (
    <SentencePlace
      corner={<Balance open={accountOpen} button={balance} />}
      instead={{
        open: accountOpen,
        drawn: (
          <AccountCard open={accountOpen} button={balance}>
            <Panel open="account" folding={folding} holds={{ account: <Account open={row} /> }} />
          </AccountCard>
        ),
      }}
      sentence={
        <SentenceLine words="Start a session with">
          <WithWhom group={group} />
        </SentenceLine>
      }
      line={problem}
      button={button === null ? null : <StartButton button={button} />}
      folds={folding.folds}
    >
      <BelowOtherGroups folds={folding.folds}>
        <Panel
          open={leaf}
          folding={folding}
          holds={{
            groups: <Members />,
            new_group: <NewGroup open={open === "new_group"} making={making} />,
            rows: (
              <Rows
                open={open}
                folds={folding.folds}
                cards={[
                  [languageRow({ page, speaks, tapped: { kind: "panel_tapped", opens: "languages" } })],
                  ...(models === null ? [] : [[modelsRow(models, cardsListed)]]),
                ]}
              />
            ),
          }}
        />
      </BelowOtherGroups>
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

function StartButton({ button }: { readonly button: NonNullable<StartShown["button"]> }) {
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
      <NameField field={field} label="Group name" name="" />
      <QuietButton onClick={making ? null : create}>Create</QuietButton>
    </form>
  );
}
