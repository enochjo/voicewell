// Start: "Start a session with Family, reading in English", the button that does it, and what a tap on the Group, the
// language or the balance opens. Its look is start.css.
import { useLayoutEffect, useRef } from "react";
import { Account, Balance } from "../account/account";
import type { PlaceOf } from "../core/place";
import { groupsShown, startShown } from "../core/start";
import { Choice, Choices, GoogleButton, LanguageChoices, MainButton, NameField, QuietButton } from "../parts/parts";
import { Pick, SentenceLine, SentencePlace } from "../parts/sentence";
import { clock } from "../world/clock";
import { usePage } from "../world/page_given";
import { Panel } from "./panel";
import "./start.css";

/** Start on `place`. */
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
              <Pick madeName open={open === "groups" || open === "new_group"} onClick={groupTapped}>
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
          <GoogleButton clientId={button.clientId} />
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
          account: <Account open={place.row} />,
          languages: <LanguageChoices speaks={place.speaks} />,
        }}
      />
    </SentencePlace>
  );
}

// The Account's Groups, which alone scroll when there are more than fit, over the button to create another.
function Groups() {
  const { happened, signIn } = usePage();
  return (
    <div className="groups">
      <div className="groups-list">
        <Choices>
          {groupsShown(signIn).groups.map(({ chosen, ...group }) => (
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
      <QuietButton onClick={() => happened({ kind: "panel_tapped", opens: "new_group" })}>+ Create Group</QuietButton>
    </div>
  );
}

// The form to create a Group. Each time it opens, its field is empty and the keyboard comes up.
function NewGroup({ open, making }: { readonly open: boolean; readonly making: boolean }) {
  const { happened } = usePage();
  const field = useRef<HTMLInputElement>(null);
  useLayoutEffect(() => {
    if (open && field.current !== null) {
      field.current.value = "";
      // As part of the tap, or an iPhone brings up no keyboard.
      field.current.focus({ preventScroll: true });
    }
  }, [open]);
  useLayoutEffect(() => {
    if (making) {
      // The keyboard goes, so what went wrong, if anything, shows under it.
      field.current?.blur();
    }
  }, [making]);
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
