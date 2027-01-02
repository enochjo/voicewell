import { named } from "../page/src/wire/read";
import type {
  Bubble,
  FromPhone,
  LanguageCode,
  ToPhone,
  TurnId,
  VoiceNumber,
  Words,
} from "../page/src/wire/session_messages";
import { AUDIO_KEY, sure } from "../played_page";
import { may, type Possible } from "./possible";

const MOST_BUBBLES = 3;
const VOICES = [1, 2].map((voice) => named<VoiceNumber>(voice));
const SPOKEN: LanguageCode = "eng_Latn";

interface Said {
  readonly id: TurnId;
  readonly words: string;
  readonly progress: Bubble["progress"];
  readonly voice: VoiceNumber | null;
}

interface PhoneIn {
  readonly hosts: boolean;
  readonly language: LanguageCode | null;
  readonly tell: (message: ToPhone) => void;
}

export interface BubbleRead {
  readonly id: TurnId;
  readonly words: Words;
  readonly by: string | null;
}

export interface SessionGiven {
  readonly isTranslated: boolean;
  readonly endedByHost: () => void;
}

export class PlayedSession {
  readonly #given: SessionGiven;
  readonly #names = new Map<VoiceNumber, string>();
  #phone: PhoneIn | null = null;
  #all: readonly Said[] = [];
  #saidSoFar = 0;
  #here = 1;
  namesHeard = 0;
  #credits: "low" | "enough" = "enough";

  constructor(given: SessionGiven) {
    this.#given = given;
  }

  get languageOfPhone(): LanguageCode | null {
    return this.#phone?.language ?? null;
  }

  get toldPhone(): readonly BubbleRead[] | null {
    const language = this.languageOfPhone;
    return language === null
      ? null
      : this.#all.map((said) => {
          const { caption, heard } = this.#bubbleOf(said, language);
          const by = said.voice === null ? null : (this.#names.get(said.voice) ?? null);
          return { id: said.id, words: caption.length > 0 ? caption : (heard ?? []), by };
        });
  }

  letIn(arrived: Pick<PhoneIn, "hosts" | "tell">): void {
    this.#phone = { ...arrived, language: null };
    this.#tell({ kind: "let_in", audio_key: AUDIO_KEY });
    if (!this.#given.isTranslated) {
      this.#tell({ kind: "not_translated" });
    }
    this.#tellCredits();
    for (const [voice, name] of this.#names) {
      this.#tell({ kind: "voice_named", voice, name });
    }
    for (const { id, voice } of this.#all) {
      this.#tell({ kind: "said_by", voice, bubbles: [id] });
    }
    this.#tell({ kind: "people_here", count: this.#here });
  }

  left(): void {
    this.#phone = null;
  }

  ends(): void {
    this.#tell({ kind: "session_ended" });
  }

  hears(message: FromPhone): void {
    switch (message.kind) {
      case "arrived":
        return;
      case "language_chosen":
        this.#speaks(message.language);
        return;
      case "name_voice": {
        this.namesHeard += 1;
        const voice = this.#all.find(({ id }) => id === message.bubble)?.voice ?? null;
        if (voice !== null) {
          this.#name(voice, message.name);
        }
        return;
      }
      case "end_session":
        this.#given.endedByHost();
        return;
    }
  }

  mayHappen(): readonly Possible[] {
    if (this.#phone === null) {
      return [];
    }
    return [
      ...(this.#all.length < MOST_BUBBLES ? [this.#somebodyTalks()] : []),
      ...this.#all.flatMap((said) => this.#mayHappenTo(said)),
      ...VOICES.map((voice) =>
        may({ sort: "a Voice is named", says: `Ida names Voice ${voice}` }, () => this.#name(voice, `Friend ${voice}`)),
      ),
      may({ sort: "people come", says: "someone else joins" }, () => {
        this.#here += 1;
        this.#tell({ kind: "people_here", count: this.#here });
      }),
      may({ sort: "Credits change", says: this.#credits === "low" ? "Credits are bought" : "Credits run low" }, () => {
        this.#credits = this.#credits === "low" ? "enough" : "low";
        this.#tellCredits();
      }),
    ];
  }

  #somebodyTalks(): Possible {
    const next = this.#saidSoFar + 1;
    const words = `point ${next}`;
    return may({ sort: "somebody talks", says: `someone says ${words}` }, () => {
      this.#saidSoFar = next;
      const said: Said = { id: named<TurnId>(next), words, progress: "on_its_way", voice: null };
      this.#all = [...this.#all, said];
      this.#tellBubble(said);
    });
  }

  #mayHappenTo(said: Said): readonly Possible[] {
    const { id, words, progress, voice } = said;
    const captioned = this.#given.isTranslated ? (["written", "not_captioned"] as const) : (["written"] as const);
    return [
      ...(progress === "on_its_way" ? captioned : []).map((next) =>
        may({ sort: "a Caption comes", says: `${words} is ${next}` }, () =>
          this.#tellBubble(this.#change(said, { progress: next })),
        ),
      ),
      ...[...VOICES, null]
        .filter((by) => by !== voice)
        .map((by) => {
          const who = by === null ? "nobody knows who" : `Voice ${by}`;
          return may({ sort: "who said it", says: `${who} said ${words}` }, () => {
            this.#change(said, { voice: by });
            this.#tell({ kind: "said_by", voice: by, bubbles: [id] });
          });
        }),
      may({ sort: "a Bubble goes", says: `${words} is taken back` }, () => {
        this.#all = this.#all.filter((each) => each !== said);
        this.#tell({ kind: "bubble_gone", id });
      }),
    ];
  }

  #change(said: Said, to: Partial<Said>): Said {
    const changed = { ...said, ...to };
    this.#all = this.#all.map((each) => (each === said ? changed : each));
    return changed;
  }

  #speaks(language: LanguageCode): void {
    if (this.#phone !== null) {
      this.#phone = { ...this.#phone, language };
      for (const said of this.#all) {
        this.#tellBubble(said);
      }
      this.#tell({ kind: "caught_up" });
    }
  }

  #name(voice: VoiceNumber, name: string): void {
    this.#names.set(voice, name);
    this.#tell({ kind: "voice_named", voice, name });
  }

  #tellCredits(): void {
    if (this.#phone?.hosts) {
      this.#tell({ kind: "hosts_credits", low: this.#credits === "low" });
    }
  }

  #tellBubble(said: Said): void {
    const language = this.languageOfPhone;
    if (language !== null) {
      this.#tell(this.#bubbleOf(said, language));
    }
  }

  #tell(message: ToPhone): void {
    this.#phone?.tell(message);
  }

  #bubbleOf({ id, words, progress }: Said, language: LanguageCode): Bubble {
    const inTheirs = this.#given.isTranslated && language !== SPOKEN ? `[${language}] ${words}` : words;
    return { kind: "bubble", id, caption: sure(progress === "written" ? inTheirs : ""), heard: sure(words), progress };
  }
}
