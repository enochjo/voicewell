// The Viewer's Clip view: a Clip's Recording played, the phone with its picker and Who is who, the timeline of
// what was said, shown and done inside, and the current-time panel, in the frame both benchmarks share.
import { Fragment, type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import {
  BAD,
  CONTROL,
  GOOD,
  INK,
  LeftColumn,
  MUTED,
  NOW,
  PANEL,
  Phone,
  type Player,
  PlayerBar,
  RULE,
  SELECTED,
  STILL,
  Stepper,
  useDrag,
  useGlide,
  useOpenedErrorMovesTime,
  useSize,
  useSpaceBarToggles,
  type View,
  ViewerFrame,
} from "./frame";
import {
  type Block,
  type ClipShown,
  type CurrentTimeShown,
  clipShown,
  clock,
  type DiarizationTimeline,
  FIRST_ZOOM,
  heardAt,
  INSIDE_NEAR,
  playFrom,
  type Row,
  type SaidWord,
  type ShownError,
  type Silent,
  type SpotBlock,
  scoresShown,
  scrubbed,
  sessionAt,
  sessionBar,
  silentAt,
  TIMELINE_LABELS,
  ticks,
  timelineFrame,
  whoIsWho,
  ZOOMS,
} from "./shown";
import type { Lane, ShownFigure, ViewerClip, ViewerPhone, WrongWord } from "./viewer_file";

// A run's Clip `viewed`, its Recording played, as the Clip view shows it.
export function ClipViewer({ viewed, ...view }: View & { readonly viewed: ViewerClip }) {
  const { error, wentTo } = view;
  // Whether the phone shows the reader Phone's screen, in the Target language, rather than the chosen Phone's.
  const [reading, setReading] = useState(false);
  // Phone 1 first. One audio player for every Phone, so its own volume, the one volume, carries across switches.
  const [chosen, setChosen] = useState(0);
  const phone = viewed.phones[chosen] as ViewerPhone;
  const shown = useMemo(() => clipShown(viewed), [viewed]);
  const audio = useRef<HTMLAudioElement>(null);
  // The Phone whose Recording the player holds, so its time is read on that Phone's clock; and whether the next
  // Recording is still loading, when the player's time is no Phone's.
  const loaded = useRef(phone);
  const loading = useRef(true);
  // The session's moment shown while the player can't give it: before the Phone's tap, or while a Recording loads. A
  // clip opens at the session's start.
  const held = useRef<number | null>(0);
  // Set while time runs on without the Recording, before the tap or while one loads, from the moment play was pressed.
  const silent = useRef<Silent | null>(null);
  const [playing, setPlaying] = useState(false);
  // The session's moment shown, in seconds.
  const [moment, setMoment] = useState(0);
  // At the Recording's end, the session's end, so the screen shows what arrived after it, such as the Voice names.
  const now = () => {
    const player = audio.current as HTMLAudioElement;
    return held.current ?? (player.ended ? shown.end : sessionAt(loaded.current, player.currentTime));
  };
  const isPlaying = () => silent.current !== null || !(audio.current as HTMLAudioElement).paused;
  const following = useRef({ now, isPlaying });
  following.current = { now, isPlaying };
  useEffect(() => {
    let frame = requestAnimationFrame(function follow() {
      const player = audio.current as HTMLAudioElement;
      const running = silent.current;
      if (running !== null) {
        const at = silentAt(running, performance.now());
        const second = heardAt(loaded.current, at, !loading.current);
        if (second === null) {
          held.current = at;
        } else {
          silent.current = null;
          held.current = null;
          player.currentTime = second;
          void player.play();
        }
      }
      setPlaying(following.current.isPlaying());
      setMoment(following.current.now());
      frame = requestAnimationFrame(follow);
    });
    return () => cancelAnimationFrame(frame);
  }, []);
  const pause = () => {
    silent.current = null;
    (audio.current as HTMLAudioElement).pause();
  };
  // Time runs on from the moment shown, or from the start once at the end; the Recording takes over where it holds it.
  const play = () => {
    silent.current = playFrom(now(), shown.end, performance.now());
  };
  const toggle = () => (isPlaying() ? pause() : play());
  // Paused at the session's moment `session`: its Recording's second, or, before its tap or while a Recording loads,
  // the moment held until played or moved.
  const seek = (session: number) => {
    pause();
    const second = heardAt(loaded.current, session, !loading.current);
    if (second === null) {
      held.current = session;
      return;
    }
    held.current = null;
    (audio.current as HTMLAudioElement).currentTime = second;
  };
  // Switching keeps the session's moment, and keeps playing if it was, in silence until the new Phone's Recording
  // loads and holds that moment.
  const choose = (next: number) => {
    const wasPlaying = isPlaying();
    const from = now();
    pause();
    loading.current = true;
    held.current = from;
    if (wasPlaying) {
      silent.current = { from, startedAt: performance.now() };
    }
    setChosen(next);
  };
  // A Recording just loaded holds the moment shown, unless that falls before its tap or time runs on in silence.
  const arrived = () => {
    loaded.current = phone;
    loading.current = false;
    const second = heardAt(phone, held.current as number, true);
    if (silent.current === null && second !== null) {
      held.current = null;
      (audio.current as HTMLAudioElement).currentTime = second;
    }
  };
  useSpaceBarToggles(toggle);
  useOpenedErrorMovesTime(error, seek);
  // An Error opened shows the reader's screen for an Error of translation, else the chosen Phone's; a Clause gone to
  // shows the reader's screen at its moment.
  useEffect(() => {
    if (error !== null) {
      setReading(error.error.target !== null);
    }
  }, [error]);
  const seeking = useRef(seek);
  seeking.current = seek;
  useEffect(() => {
    if (wentTo !== null && wentTo.place === viewed.name) {
      setReading(true);
      seeking.current(wentTo.at);
    }
  }, [wentTo, viewed.name]);
  return (
    <>
      {/* biome-ignore lint/a11y/useMediaCaption: the screen beside it is the captions. */}
      <audio
        ref={audio}
        src={`/recordings/${viewed.name}/${phone.name}`}
        onLoadedMetadata={arrived}
        style={{ display: "none" }}
      />
      <ClipView
        viewed={viewed}
        shown={shown}
        {...view}
        player={{ moment, end: shown.end, playing, toggle, seek, phone, chosen, choose, reading, setReading }}
      />
    </>
  );
}

// The room the Clip view keeps under the phone for its picker and Who is who, in px. Guessed.
const UNDER_THE_PHONE = 200;

// A run's Clip: the left column with the clip's scores; the phone, its picker and Who is who; the player
// bar over the timeline; and the current-time panel. A click anywhere moves time to what was clicked and selects it.
function ClipView({
  run,
  viewed,
  shown,
  showing,
  error,
  open,
  choose,
  goTo: goToMoment,
  filter,
  title,
  player,
}: View & {
  readonly viewed: ViewerClip;
  readonly shown: ClipShown;
  readonly player: Player & {
    readonly phone: ViewerPhone;
    readonly chosen: number;
    readonly choose: (phone: number) => void;
    readonly reading: boolean;
    readonly setReading: (reading: boolean) => void;
  };
}) {
  const who = useMemo(() => whoIsWho(viewed), [viewed]);
  const scores = useMemo(() => scoresShown(viewed), [viewed]);
  const colourOf = (speaker: string | undefined) =>
    speaker === undefined
      ? UNSETTLED
      : (SPEAKER_COLOURS[who.speakers.indexOf(speaker) % SPEAKER_COLOURS.length] as string);
  // Everything on the timeline and in the current-time panel is on the Reference's clock.
  const now = shown.toReference(player.moment);
  const goTo = (at: number) => player.seek(shown.fromReference(at));
  // A block clicked stays selected only while the Error open when it was clicked is.
  const [picked, setPicked] = useState<{ readonly key: string; readonly error: ShownError | null } | null>(null);
  const selected = picked?.error === error ? picked.key : null;
  // Set by a click, so the timeline glides to where it goes rather than jump.
  const glideNext = useRef(false);
  const select = (key: string, at: number) => {
    glideNext.current = true;
    setPicked({ key, error });
    goTo(at);
  };
  const screen = player.reading ? shown.readerAt(player.moment) : shown.screenAt(player.chosen, player.moment);
  const target = run.languages[1]?.name ?? "its Target language";
  return (
    <ViewerFrame
      filter={filter}
      title={title}
      left={
        <LeftColumn
          run={run}
          showing={showing}
          error={error}
          open={open}
          choose={choose}
          goTo={goToMoment}
          more={[
            {
              key: "Clip scores",
              title: "This clip's scores",
              aside: "this run",
              body: <ClipScores scores={scores} />,
            },
          ]}
        />
      }
      underPhone={UNDER_THE_PHONE}
      phoneColumn={(width) => (
        <>
          <Phone width={width} screen={screen} />
          <ReaderSwitch target={target} reading={player.reading} setReading={player.setReading} />
          {player.reading ? null : <PhonePicker phones={viewed.phones} chosen={player.chosen} choose={player.choose} />}
          <WhoIsWho who={who} colourOf={colourOf} />
        </>
      )}
      main={
        <>
          <PlayerBar
            ticked={ticks(run, viewed.name, showing, player.end)}
            error={error}
            open={open}
            player={player}
            before={sessionBar(player.phone, player.moment, player.end)}
          />
          <Timeline
            timeline={shown.timeline(player.phone.name)}
            colourOf={colourOf}
            now={now}
            playing={player.playing}
            selected={selected}
            select={select}
            scrub={goTo}
            glideNext={glideNext}
          />
        </>
      }
      currentTime={
        <CurrentTimePanel
          panel={shown.currentTime(player.phone.name, now)}
          now={now}
          colourOf={colourOf}
          selected={selected}
          select={select}
        />
      }
    />
  );
}

// Whether the phone shows the reader Phone's screen, reading in `target`, or a Phone of the Clip's; switching asks to
// `setReading`. The Recording heard stays the chosen Phone's.
function ReaderSwitch({
  target,
  reading,
  setReading,
}: {
  readonly target: string;
  readonly reading: boolean;
  readonly setReading: (reading: boolean) => void;
}) {
  return (
    <div style={{ display: "flex", justifyContent: "center", flex: "none" }}>
      <button
        type="button"
        onClick={() => setReading(!reading)}
        title={reading ? "Show the Clip's Phones" : `Show the reader's Phone, reading in ${target}`}
        style={{ ...CONTROL, fontSize: 12, padding: "2px 10px" }}
      >
        {reading ? `Reader's Phone, in ${target}` : "Show the reader's Phone"}
      </button>
    </div>
  );
}

// Which Phone's screen and Recording, `chosen` picked, stepped through by Previous and Next; stepping asks to
// `choose`. A clip heard by one Phone has nothing to step through.
function PhonePicker({
  phones,
  chosen,
  choose,
}: {
  readonly phones: readonly ViewerPhone[];
  readonly chosen: number;
  readonly choose: (phone: number) => void;
}) {
  if (phones.length < 2) {
    return null;
  }
  const phone = phones[chosen] as ViewerPhone;
  return (
    <div style={{ display: "flex", justifyContent: "center", flex: "none" }}>
      <Stepper
        noun="Phone"
        previous={chosen > 0 ? () => choose(chosen - 1) : null}
        next={chosen < phones.length - 1 ? () => choose(chosen + 1) : null}
      >
        <span
          title={phone.name}
          style={{
            fontSize: 13,
            fontWeight: 600,
            color: INK,
            padding: "0 6px",
            minWidth: 96,
            textAlign: "center",
            fontVariantNumeric: "tabular-nums",
            whiteSpace: "nowrap",
          }}
        >
          Phone {chosen + 1} <span style={{ color: MUTED, fontWeight: 400 }}>of {phones.length}</span>
        </span>
      </Stepper>
    </div>
  );
}

// Each real speaker's colour, in the order Who is who gives them, wherever they show; and a voice no one is yet.
const SPEAKER_COLOURS = ["#2b7bd6", "#8e44ad", "#1e9e5a", "#d68a00", "#c2185b", "#0f8b8d", "#6b4f2a", "#555"];
const UNSETTLED = "#9aa0aa";

// A voice as the phone names it, in its speaker's colour.
function VoiceChip({ voice, colour }: { readonly voice: string; readonly colour: string }) {
  return (
    <span
      style={{
        display: "inline-block",
        padding: "0 5px",
        borderRadius: 4,
        fontSize: 11,
        fontWeight: 700,
        lineHeight: "16px",
        color: "#fff",
        background: colour,
        marginRight: 4,
        whiteSpace: "nowrap",
      }}
    >
      {voice}
    </span>
  );
}

// Who is who, a line per real speaker in their colour, under the phone; scrolls when long.
function WhoIsWho({
  who,
  colourOf,
}: {
  readonly who: ReturnType<typeof whoIsWho>;
  readonly colourOf: (speaker: string) => string;
}) {
  const allOne = who.people.every(({ oneVoice }) => oneVoice);
  return (
    <section
      style={{
        ...PANEL,
        flex: 1,
        minHeight: 0,
        padding: 0,
        display: "flex",
        flexDirection: "column",
        overflow: "hidden",
        fontSize: 12,
      }}
    >
      <div style={{ flex: "none", fontWeight: 700, fontSize: 13, padding: "6px 10px", borderBottom: "1px solid #eee" }}>
        Who is who <span style={{ fontWeight: 400, color: allOne ? GOOD : BAD }}>{who.summary}</span>
      </div>
      <div
        style={{
          flex: 1,
          minHeight: 0,
          overflowY: "auto",
          padding: "6px 10px",
          alignContent: "start",
          display: "grid",
          gridTemplateColumns: "auto auto 1fr",
          gap: "3px 6px",
          alignItems: "center",
        }}
      >
        {who.people.map(({ speaker, voices, verdict, oneVoice }) => (
          <Fragment key={speaker}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
              <span style={{ width: 9, height: 9, borderRadius: 5, background: colourOf(speaker) }} />
              <b>{speaker}</b>
            </span>
            <span style={{ color: oneVoice ? GOOD : BAD, whiteSpace: "nowrap" }}>{verdict}</span>
            <span style={{ display: "flex", flexWrap: "wrap", gap: 2 }}>
              {voices.map((voice) => (
                <VoiceChip key={voice} voice={voice} colour={colourOf(speaker)} />
              ))}
            </span>
          </Fragment>
        ))}
      </div>
    </section>
  );
}

// The Reference's `words`, each marked with what became of it; a substitution followed by what was shown, when
// `instead`.
function SaidWords({ words, instead }: { readonly words: readonly SaidWord[]; readonly instead: boolean }) {
  return words.map((word, place) => (
    // A turn's words never move, so a word is known by its place.
    <span key={place}>
      {place > 0 ? " " : ""}
      <span style={word.fate === null ? undefined : FATE_LOOK[word.fate]} title={word.told || undefined}>
        {word.text}
      </span>
      {instead && word.instead !== "" ? <span style={{ color: BAD, fontSize: "0.8em" }}> →{word.instead}</span> : null}
    </span>
  ));
}

// How each fate of a word marks it.
const FATE_LOOK: Readonly<Record<WrongWord["kind"], React.CSSProperties>> = {
  deletion: { textDecoration: "line-through", color: "#b33", opacity: 0.8 },
  substitution: { background: BAD, color: "#fff", borderRadius: 3, padding: "0 2px" },
  "speaker confusion": { background: "#f6d77a", borderRadius: 3, padding: "0 2px" },
};

// A drift flag's colour: only watched, so not the red of a mistake.
const DRIFT = "#e67e22";
// The timeline's key to its marks.
const TIMELINE_KEY = (
  <span
    style={{ display: "inline-flex", gap: 14, fontSize: 12, color: "#555", alignItems: "center", flexWrap: "wrap" }}
  >
    <span style={FATE_LOOK.deletion}>deletion</span>
    <span style={FATE_LOOK.substitution}>substitution</span>
    <span style={FATE_LOOK["speaker confusion"]}>speaker confusion</span>
    <span style={{ border: `2px solid ${BAD}`, borderRadius: 3, padding: "0 3px" }}>given to someone else's voice</span>
    <span style={{ color: BAD, fontWeight: 700 }}>late</span>
    <span
      style={{ background: hatched(UNSETTLED), border: `1px solid ${UNSETTLED}`, borderRadius: 3, padding: "0 3px" }}
    >
      voice not settled yet
    </span>
    <span style={{ borderLeft: `3px solid ${DRIFT}`, color: DRIFT, fontWeight: 700, paddingLeft: 3 }}>drift</span>
  </span>
);

// One of a spot's candidates, its chance beside it and the one shown marked, as a timeline block's tooltip lists it.
function candidateSaid({ word, chance, isShown }: SpotBlock["candidates"][number]): string {
  return `${word === null ? "nothing said here" : `“${word}”`} ${Math.round(chance * 100)}%${isShown ? " (shown)" : ""}`;
}

// Stripes of `colour`, for a voice not settled yet.
function hatched(colour: string): string {
  return `repeating-linear-gradient(45deg, #fff 0 4px, ${colour}44 4px 8px)`;
}

// The timeline's rows: each one's name and what it holds, its share of the height, and whether it is inside the app.
const ROWS = [
  { name: "Said", sub: "the Reference: who really spoke, and what became of each word", share: 0.26, colour: "#222" },
  {
    name: "On the phone",
    sub: "each line when it appeared, under the voice it was given",
    share: 0.22,
    colour: "#222",
  },
  { name: "Heard", sub: "inside: the words as the hearing model wrote them", share: 0.17, colour: "#2b7bd6" },
  { name: "Words", sub: "inside: each spot's word shown, “–” for nothing", share: 0.14, colour: "#2b7bd6" },
  {
    name: "Who said it",
    sub: "inside: the voice each turn's Local speaker joined; drift, a turn that sounded like another voice",
    share: 0.21,
    colour: "#8e44ad",
  },
] as const;
// The ruler's height, the gap between rows, a row's least height, in px; and how narrow a block is drawn as a plain
// bar, never words broken a letter a line. Guessed.
const RULER = 18;
const ROW_GAP = 10;
const LEAST_ROW = 48;
const BARE_BELOW = 46;

// The Diarization timeline at the Reference's second `now`, under a red line in its middle: Said and On the phone, then
// inside the app, Heard and Who said it. A block clicked asks to `select` it and go to it, the timeline gliding there;
// a drag asks to `scrub`; the block `selected` is outlined.
function Timeline({
  timeline,
  colourOf,
  now,
  playing,
  selected,
  select,
  scrub,
  glideNext,
}: {
  readonly timeline: DiarizationTimeline;
  readonly colourOf: (speaker: string | undefined) => string;
  readonly now: number;
  readonly playing: boolean;
  readonly selected: string | null;
  readonly select: (key: string, at: number) => void;
  readonly scrub: (at: number) => void;
  readonly glideNext: { current: boolean };
}) {
  const [zoom, setZoom] = useState(FIRST_ZOOM);
  const pxPerSecond = ZOOMS[zoom] as number;
  const box = useRef<HTMLDivElement>(null);
  const size = useSize(box, { width: 900, height: 500 });
  const view = useGlide(now, playing, glideNext);
  const frame = timelineFrame(view, size.width, pxPerSecond);
  const { onPointerDown, dragged } = useDrag("x", () => {
    const from = now;
    return (moved) => {
      glideNext.current = false;
      scrub(scrubbed(from, moved, pxPerSecond));
    };
  });
  const usable = size.height - RULER - ROW_GAP * ROWS.length;
  const heights = ROWS.map(({ share }) => Math.max(LEAST_ROW, Math.floor(usable * share)));
  const tops = heights.reduce<number[]>(
    (all, height, index) => [...all, (all[index] as number) + height + ROW_GAP],
    [RULER],
  );
  const drawn = <Kind extends Block>(
    row: number,
    { blocks, layers }: Row<Kind>,
    look: (block: Kind) => { readonly style: React.CSSProperties; readonly words: ReactNode; readonly title: string },
  ) =>
    blocks.filter(frame.seen).map((block) => {
      const height = (heights[row] as number) / layers;
      const width = Math.max(6, (block.to - block.from) * pxPerSecond - 3);
      const isSelected = selected === block.key;
      const { style, words, title } = look(block);
      return (
        <button
          type="button"
          key={block.key}
          title={title}
          // A click doesn't take focus, so the browser never scrolls the timeline to show the block.
          onMouseDown={(event) => event.preventDefault()}
          onClick={() => {
            if (!dragged.current) {
              select(block.key, block.goTo);
            }
          }}
          style={{
            position: "absolute",
            left: frame.x(block.from),
            width,
            top: (tops[row] as number) + block.layer * height,
            height: height - 4,
            boxSizing: "border-box",
            overflow: "hidden",
            textAlign: "left",
            display: "block",
            font: "inherit",
            fontSize: 13,
            lineHeight: "17px",
            padding: width < BARE_BELOW ? 0 : "3px 5px",
            borderRadius: 5,
            cursor: "pointer",
            whiteSpace: "normal",
            outline: isSelected ? `3px solid ${INK}` : undefined,
            outlineOffset: 1,
            zIndex: isSelected ? 3 : 1,
            ...style,
          }}
        >
          {width < BARE_BELOW ? null : words}
        </button>
      );
    });
  return (
    <section
      style={{
        ...PANEL,
        padding: 0,
        flex: 1,
        minHeight: 0,
        display: "flex",
        flexDirection: "column",
        overflow: "hidden",
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 8,
          padding: "6px 8px",
          borderBottom: "1px solid #eee",
          flexWrap: "wrap",
        }}
      >
        <button
          type="button"
          title="Zoom out"
          onClick={() => setZoom(Math.max(0, zoom - 1))}
          style={{ ...CONTROL, height: 26 }}
        >
          −
        </button>
        <button
          type="button"
          title="Zoom in"
          onClick={() => setZoom(Math.min(ZOOMS.length - 1, zoom + 1))}
          style={{ ...CONTROL, height: 26 }}
        >
          +
        </button>
        <span style={{ fontSize: 12, color: "#666", width: 96 }}>{Math.round(frame.across)} s across</span>
        <span style={{ fontSize: 12, color: "#888" }}>Click anything to go there · drag to look around ·</span>
        {TIMELINE_KEY}
      </div>
      <div
        ref={box}
        onPointerDown={onPointerDown}
        style={{ position: "relative", flex: 1, minHeight: 0, overflow: "hidden", cursor: "grab", userSelect: "none" }}
      >
        {frame.marks.map((mark) => (
          <span
            key={mark}
            style={{
              position: "absolute",
              left: frame.x(mark),
              top: 0,
              bottom: 0,
              borderLeft: "1px solid #f0f0f0",
              fontSize: 10,
              color: "#999",
              paddingLeft: 2,
            }}
          >
            {clock(mark)}
          </span>
        ))}
        {/* Inside the app from here down. */}
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            top: (tops[2] as number) - ROW_GAP / 2,
            borderTop: "1px dashed #ccc",
          }}
        />
        {drawn(0, timeline.said, ({ speaker, words }) => ({
          style: { border: "none", borderLeft: `4px solid ${colourOf(speaker)}`, background: `${colourOf(speaker)}14` },
          words: (
            <>
              <b style={{ color: colourOf(speaker) }}>{speaker} </b>
              <SaidWords words={words} instead={false} />
            </>
          ),
          title: `${speaker} said this`,
        }))}
        {drawn(1, timeline.shown, ({ voice, speaker, words, givenToOther }) => ({
          style: { border: givenToOther ? `2px solid ${BAD}` : `1px solid ${colourOf(speaker)}`, background: "#fff" },
          words: (
            <>
              <VoiceChip voice={voice} colour={colourOf(speaker)} />
              {words}
            </>
          ),
          title: "Shown on the phone",
        }))}
        {drawn(2, timeline.heard, ({ words }) => ({
          style: { border: "1px solid #2b7bd6", background: "#eaf2fc" },
          words: <>“{words}”</>,
          title: "What the hearing model wrote",
        }))}
        {drawn(3, timeline.words, ({ candidates }) => ({
          style: { border: "1px solid #2b7bd6", background: "#f5f9fe" },
          words: candidates[0]?.word ?? "–",
          title: `The word scorer's candidates here: ${candidates.map(candidateSaid).join(", ")}`,
        }))}
        {drawn(4, timeline.turnsGivenToVoices, ({ voice, speaker, unsettled, givenToOther }) => ({
          style: {
            border: givenToOther ? `2px solid ${BAD}` : `1px solid ${colourOf(speaker)}`,
            background: unsettled ? hatched(colourOf(speaker)) : `${colourOf(speaker)}22`,
            color: unsettled ? "#555" : colourOf(speaker),
            fontWeight: 700,
          },
          words: voice,
          title: "Which voice this speech was given",
        }))}
        {timeline.driftFlags
          .filter((flag) => frame.seen({ from: flag.at, to: flag.at }))
          .map((flag) => (
            <button
              type="button"
              key={flag.key}
              title={`Drift flagged: this Local speaker's turn sounded more like ${flag.soundsLike} than its own voice. Only watched: nothing was moved.`}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => {
                if (!dragged.current) {
                  select(flag.key, flag.at);
                }
              }}
              style={{
                position: "absolute",
                left: frame.x(flag.at) - 1,
                top: tops[4] as number,
                height: (heights[4] as number) - 4,
                padding: "0 0 0 3px",
                border: "none",
                borderLeft: `3px solid ${DRIFT}`,
                background: "transparent",
                color: DRIFT,
                font: "inherit",
                fontSize: 11,
                fontWeight: 700,
                textAlign: "left",
                whiteSpace: "nowrap",
                cursor: "pointer",
                outline: selected === flag.key ? `3px solid ${INK}` : undefined,
                zIndex: 2,
              }}
            >
              drift → {flag.soundsLike}
            </button>
          ))}
        <div
          style={{
            position: "absolute",
            left: 0,
            top: 0,
            bottom: 0,
            width: TIMELINE_LABELS,
            background: "#fff",
            borderRight: "1px solid #eee",
            zIndex: 5,
          }}
        >
          {ROWS.map((row, index) => (
            <div
              key={row.name}
              style={{
                position: "absolute",
                top: tops[index],
                left: 8,
                right: 6,
                fontSize: 13,
                fontWeight: 700,
                color: row.colour,
              }}
            >
              {row.name}
              <div style={{ fontWeight: 400, fontSize: 11, color: "#888", lineHeight: 1.3 }}>{row.sub}</div>
            </div>
          ))}
        </div>
        <div
          style={{
            position: "absolute",
            left: frame.x(now) - 1,
            top: 0,
            bottom: 0,
            width: 2,
            background: NOW,
            zIndex: 4,
            pointerEvents: "none",
          }}
        />
      </div>
    </section>
  );
}

// How anything selected is lit in the current-time panel, the same in each benchmark.
const LIT = { background: SELECTED, outline: `2px solid ${INK}`, borderRadius: 4 } as const;
// Each lane of the Trace as the current-time panel names it, and its colour.
const LANE_LOOK: Readonly<Record<Lane, { readonly name: string; readonly colour: string }>> = {
  Hearing: { name: "Heard", colour: "#2b7bd6" },
  "Who said it": { name: "Who said it", colour: "#8e44ad" },
  Lines: { name: "Saved", colour: "#1e9e5a" },
  Translation: { name: "Translation", colour: "#d68a00" },
};

// The current-time panel at the Reference's second `now`: what was being said, what the phone had just shown, and what happened
// inside near it, each lit while what it explains is `selected`, and scrolled to; a moment clicked asks to `select` it.
function CurrentTimePanel({
  panel,
  now,
  colourOf,
  selected,
  select,
}: {
  readonly panel: CurrentTimeShown;
  readonly now: number;
  readonly colourOf: (speaker: string | undefined) => string;
  readonly selected: string | null;
  readonly select: (key: string, at: number) => void;
}) {
  const lit = (litBy: readonly string[]) => selected !== null && litBy.includes(selected);
  const list = useRef<HTMLDivElement>(null);
  // Once a selection shows here, the panel scrolls to its first lit entry, once, and only itself, never the page.
  const scrolledFor = useRef<string | null>(null);
  useEffect(() => {
    const box = list.current;
    const entry = box?.querySelector<HTMLElement>("[data-lit]");
    if (box == null || entry == null || scrolledFor.current === selected) {
      return;
    }
    scrolledFor.current = selected;
    if (entry.offsetTop < box.scrollTop || entry.offsetTop + entry.offsetHeight > box.scrollTop + box.clientHeight) {
      box.scrollTop = entry.offsetTop - box.clientHeight / 4;
    }
  });
  const part = (name: string) => (
    <div
      style={{
        fontSize: 11,
        fontWeight: 700,
        color: STILL,
        textTransform: "uppercase",
        letterSpacing: 0.5,
        margin: "10px 0 4px",
      }}
    >
      {name}
    </div>
  );
  return (
    <section style={{ ...PANEL, padding: 0, display: "flex", flexDirection: "column", minHeight: 0, height: "100%" }}>
      <div
        style={{ background: "#222", color: "#fff", padding: "8px 12px", fontWeight: 700, borderRadius: "8px 8px 0 0" }}
      >
        At {clock(now)}
      </div>
      <div
        ref={list}
        style={{ position: "relative", padding: "0 12px 10px", overflowY: "auto", flex: 1, minHeight: 0, fontSize: 13 }}
      >
        {part("Being said")}
        {panel.saying.length === 0 ? <div style={{ color: "#999" }}>nobody is speaking</div> : null}
        {panel.saying.map(({ speaker, words, litBy }) => (
          <div
            key={litBy[0]}
            data-lit={lit(litBy) ? "" : undefined}
            style={{
              borderLeft: `4px solid ${colourOf(speaker)}`,
              padding: "2px 6px 2px 8px",
              marginBottom: 4,
              ...(lit(litBy) ? LIT : {}),
            }}
          >
            <b style={{ color: colourOf(speaker) }}>{speaker} </b>
            <SaidWords words={words} instead />
          </div>
        ))}
        {part("Just shown on the phone")}
        {panel.showing.length === 0 ? <div style={{ color: "#999" }}>nothing new</div> : null}
        {panel.showing.map(({ voice, speaker, words, wait, mismatch, litBy }) => (
          <div
            key={litBy[0]}
            data-lit={lit(litBy) ? "" : undefined}
            style={{ marginBottom: 6, padding: "2px 6px", ...(lit(litBy) ? LIT : {}) }}
          >
            <VoiceChip voice={voice} colour={colourOf(speaker)} />
            {words}
            <div style={{ fontSize: 12 }}>
              <span style={{ color: wait.unshown ? BAD : GOOD, fontWeight: wait.unshown ? 700 : 400 }}>
                {wait.text}
              </span>
              {mismatch === null ? null : <span style={{ color: BAD }}> · {mismatch}</span>}
            </div>
          </div>
        ))}
        {part(`Inside, within ${INSIDE_NEAR} s (${panel.inside.length})`)}
        {panel.inside.map(({ at, lane, label, explanation, coming, goTo, litBy }) => (
          <button
            type="button"
            key={litBy[0]}
            data-lit={lit(litBy) ? "" : undefined}
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => select(litBy[0] as string, goTo)}
            style={{
              display: "block",
              width: "100%",
              textAlign: "left",
              font: "inherit",
              fontSize: 12,
              padding: "4px 6px",
              marginBottom: 2,
              border: "none",
              borderRadius: 4,
              background: "transparent",
              opacity: coming && !lit(litBy) ? 0.5 : 1,
              cursor: "pointer",
              ...(lit(litBy) ? LIT : {}),
            }}
          >
            <span style={{ color: "#888", fontVariantNumeric: "tabular-nums" }}>{clock(at)} </span>
            <span style={{ fontWeight: 700, color: LANE_LOOK[lane].colour }}>{LANE_LOOK[lane].name}: </span>
            <b>{label}</b>
            <div style={{ color: "#555" }}>{explanation}</div>
          </button>
        ))}
      </div>
    </section>
  );
}

// The Clip's scores in this run, a row per Metric.
function ClipScores({ scores }: { readonly scores: ReturnType<typeof scoresShown> }) {
  const cell = { padding: "3px 8px", borderBottom: "1px solid #f0f0f0" } as const;
  return (
    <table style={{ borderCollapse: "collapse", fontSize: 12, width: "100%", margin: "4px 0" }}>
      <thead>
        <tr>
          {["Metric", ...scores.rows].map((heading) => (
            <th key={heading} style={{ ...cell, textAlign: "left", borderBottom: `1px solid ${RULE}` }}>
              {heading}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {scores.every.map((score) => (
          <tr key={score.metric}>
            <td style={cell} title={score.meaning}>
              {score.metric}
            </td>
            {score.byRow.map(({ row, figures }) => (
              <td key={row} style={cell}>
                <Figures figures={figures} named />
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// A Metric's figures, each named when `named`.
function Figures({ figures, named }: { readonly figures: readonly ShownFigure[]; readonly named: boolean }) {
  return figures.map((each, index) => (
    <span key={each.name}>
      {index > 0 ? ", " : ""}
      {named ? `${each.name} ${each.value}` : each.value}
    </span>
  ));
}
