import { type ChangesShown, changesShown } from "../core/word_changes";
import { motionTime } from "../look/token_values";
import { clock } from "../world/clock";
import type { BubbleSlides } from "./bubble_slides";
import type { Says, WordsDrawn } from "./hooks/words";
import { wordLine } from "./word_line";

export function drawnIn(element: HTMLElement, slides: BubbleSlides): WordsDrawn {
  let unfinished = false;
  let turnsOver = false;
  let stopNext: () => void = () => undefined;
  const line = wordLine(element, slides, () => unfinished);
  const next = (seconds: number, then: () => void) => {
    stopNext = clock.after(seconds, then);
  };
  const types = () => {
    const untyped = line.untyped();
    const perSecond = Math.max(
      1 / motionTime("--motion-typing-letter"),
      untyped / motionTime("--motion-typing-catch-up"),
    );
    const typed = line.types();
    const start = clock.now();
    stopNext = clock.frames((now) => {
      const letters = (now - start) * perSecond;
      typed(letters);
      if (letters >= untyped) {
        stopNext();
        next(motionTime("--motion-word-comes"), line.rests);
      }
    });
  };
  const changes = ({ stages: [stage = [], ...later], typed }: ChangesShown, stageTime: number) => {
    const staying = new Set(stage.map(({ id }) => id));
    const crosses = line.words().some(({ id }) => !staying.has(id));
    if (later.length > 0) {
      line.comes(stage, new Set());
      next(stageTime, () => changes({ stages: later, typed }, stageTime));
    } else {
      line.comes(stage, new Set(typed));
      next(crosses ? motionTime("--motion-word-goes") : 0, types);
    }
  };
  const draws = ({ words, unfinished: more, turnsOver: turns, moves }: Says) => {
    unfinished = more;
    const change = changesShown(line.words(), { says: words, turnsOver: turns });
    if (moves && motionTime("--motion-typing-letter") > 0) {
      const turned = motionTime("--motion-words-turned") / change.stages.length;
      changes(change, Math.min(motionTime("--motion-word-turns"), turned));
    } else {
      line.stands([...(change.stages.at(-1) ?? []), ...change.typed]);
    }
  };
  return {
    say: (says) => {
      stopNext();
      turnsOver ||= says.turnsOver;
      stopNext = clock.frames(() => {
        stopNext();
        draws({ ...says, turnsOver });
        turnsOver = false;
      });
    },
    stop: () => {
      stopNext();
      line.stop();
    },
  };
}
