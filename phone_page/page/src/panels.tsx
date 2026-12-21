// What the Phone page's pop-ups hold, wherever they grow: the My language choice and the naming card. They only draw;
// what a choice or a name does comes from the place using them.
import { Calm, MainButton, Row, Rows, TextField } from "./parts";
import { targetLanguages } from "./phone_link";
import { nameOf, WORDS } from "./pure_piece";

// Every Target language a reader may say they speak, in the order offered, each with its name in its own script.
const SPEAK_CHOICES = Object.keys(targetLanguages).map((code) => ({ code, name: nameOf(code) }));

/** Every Target language as a row, the one `speaks` ticked; choosing one hands its code to `chose`. */
export function SpeaksRows({
  speaks,
  chose,
}: {
  readonly speaks: string | null;
  readonly chose: (language: string) => void;
}) {
  return (
    <Rows>
      {SPEAK_CHOICES.map(({ code, name }) => (
        <Row key={code} label={name} end={code === speaks ? "chosen" : undefined} onClick={() => chose(code)} />
      ))}
    </Rows>
  );
}

/**
 * The naming card, under its title, "Who is this?": what the Voice said, as `said`, a field for their name starting on
 * `name`, and Save, which hands the name typed to `saved`; Save with nothing typed does nothing.
 */
export function NamingForm({
  said,
  name,
  saved,
}: {
  readonly said: string;
  readonly name: string;
  readonly saved: (name: string) => void;
}) {
  return (
    <form
      className="pop-up-form"
      onSubmit={(event) => {
        event.preventDefault();
        const name = String(new FormData(event.currentTarget).get("name") ?? "").trim();
        if (name !== "") {
          saved(name);
        }
      }}
    >
      <Calm>“{said}”</Calm>
      <TextField placeholder={WORDS.theirName} name="name" defaultValue={name} autoCapitalize="words" autoFocus />
      <MainButton>{WORDS.save}</MainButton>
    </form>
  );
}
