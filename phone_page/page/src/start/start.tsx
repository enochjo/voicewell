// Start: "Start a session with Family, reading in English", the button that does it, and what a tap on the Group, the
// language or the balance opens. Its look is start.css.
import { useLayoutEffect, useRef } from "react";
import { Account, Balance } from "../account/account";
import { Choice, Choices, GoogleButton, LanguageChoices, MainButton, NameField, QuietButton } from "../parts/parts";
import { Pick, SentenceLine, SentencePlace } from "../parts/sentence";
import type { PlaceOf } from "../pure_piece/place";
import { groupsShown, startShown } from "../pure_piece/start";
import { useClock, usePage } from "../world/page_given";
import { Panel } from "./panel";
import "./start.css";

/** Start on `place`. */
export function Start({ place }: { readonly place: PlaceOf<"start"> }) {
  const { happened, world, signIn } = usePage();
  const clock = useClock();
  const { group, speaks, problem, button } = startShown(place, signIn);
  const { open } = place;
  const opens = group?.opens ?? null;
  const chosenGroup = group?.name ?? null;
  const groupTapped = opens === null ? null : () => happened({ kind: "panel_tapped", opens });
  return (
    <SentencePlace
      corner={<Balance open={open === "account"} />}
      sentence={
        <>
          <SentenceLine room={1}>Start a session with</SentenceLine>
          {group === null ? (
            <SentenceLine room={1}>anyone, reading in </SentenceLine>
          ) : (
            <SentenceLine room={1}>
              <Pick madeName open={open === "groups" || open === "new_group"} onClick={groupTapped}>
                {group.name}
              </Pick>
              {", reading in "}
            </SentenceLine>
          )}
          <SentenceLine room={1}>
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
              button.ready ? () => happened({ kind: "start_tapped", mark: world.newMark(), at: clock.now() }) : null
            }
          >
            Start session
          </MainButton>
        )
      }
    >
      <Panel
        open={open}
        chosen={{ groups: chosenGroup, new_group: chosenGroup, languages: speaks }}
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

// The Account's Groups, and creating another.
function Groups() {
  const { happened, signIn } = usePage();
  return (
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
      <Choice is="adds" madeName={false} onClick={() => happened({ kind: "panel_tapped", opens: "new_group" })}>
        + Create Group
      </Choice>
    </Choices>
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
