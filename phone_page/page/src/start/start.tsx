import { useRef } from "react";
import { Account, Balance } from "../account/account";
import { AccountCard } from "../account/card";
import { languageShown, languagesShown } from "../core/languages";
import { speechModelsShown } from "../core/speech_models";
import { newGroupShown, openShown, type StartShown, startShown } from "../core/start";
import { useFolding } from "../look/motion";
import { GoogleButton, MainButton } from "../parts/parts";
import { Rows } from "../parts/rows";
import { Named, Pick, SentenceLine, SentencePlace } from "../parts/sentence";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { languageRow } from "./language_row";
import { Members } from "./members";
import { modelsRow } from "./models";
import { NewGroup } from "./new_group";
import { BelowOtherGroups } from "./other_groups";
import { Panel } from "./panel";

export function Start() {
  const { page } = usePage();
  const { group, speaks, problem, button, stillEnding } = startShown(page);
  const { panel: open, leaf, row, cardsListed } = openShown(page);
  const newGroup = newGroupShown(page);
  const models = speechModelsShown(page);
  const balance = useRef<HTMLButtonElement>(null);
  const accountOpen = open === "account";
  const folding = useFolding(open, { languages: languageShown(page) });
  return (
    <SentencePlace
      corner={<Balance open={accountOpen} button={balance} />}
      instead={{
        open: accountOpen,
        drawn: (
          <AccountCard open={accountOpen} button={balance}>
            <Panel
              open="account"
              folding={folding}
              holds={{ account: <Account open={row} stillEnding={stillEnding} /> }}
            />
          </AccountCard>
        ),
      }}
      sentence={
        newGroup === null ? (
          <SentenceLine words="Start a session with">
            <WithWhom group={group} />
          </SentenceLine>
        ) : null
      }
      line={problem}
      button={button === null ? null : <StartButton button={button} />}
      folds={folding.folds}
    >
      {newGroup === null ? null : <NewGroup shown={newGroup} stillEnding={stillEnding} />}
      <BelowOtherGroups folds={folding.folds}>
        <Panel
          open={leaf}
          folding={folding}
          holds={{
            groups: <Members />,
            rows: (
              <Rows
                open={open}
                folds={folding.folds}
                cards={[
                  [
                    languageRow({
                      languages: languagesShown(page),
                      speaks,
                      tapped: { kind: "panel_tapped", opens: "languages" },
                    }),
                  ],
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
