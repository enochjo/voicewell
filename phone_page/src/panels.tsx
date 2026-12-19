// What the Phone page's panels hold, wherever they grow: the I speak choice and the naming card. They only draw; what
// a choice or a name does comes from the place using them.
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

/** The I speak panel: its title over SpeaksRows. */
export function SpeaksPanel({
  speaks,
  chose,
}: {
  readonly speaks: string | null;
  readonly chose: (language: string) => void;
}) {
  return (
    <div className="panel-stack">
      <p className="panel-title">{WORDS.iSpeak}</p>
      <SpeaksRows speaks={speaks} chose={chose} />
    </div>
  );
}

/**
 * The naming card: "Who is this?", what the Voice said, as `said`, a field for their name and Save, which hands the
 * name typed to `saved`; Save with nothing typed does nothing.
 */
export function NamingForm({ said, saved }: { readonly said: string; readonly saved: (name: string) => void }) {
  return (
    <form
      className="panel-stack"
      onSubmit={(event) => {
        event.preventDefault();
        const name = String(new FormData(event.currentTarget).get("name") ?? "").trim();
        if (name !== "") {
          saved(name);
        }
      }}
    >
      <p className="panel-title">{WORDS.whoIsThis}</p>
      <Calm>“{said}”</Calm>
      <TextField placeholder={WORDS.theirName} name="name" autoCapitalize="words" autoFocus />
      <MainButton>{WORDS.save}</MainButton>
    </form>
  );
}
