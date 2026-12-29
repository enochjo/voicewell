import type { MicHappening } from "./happening";
import { invitedAnswered } from "./invited";
import { chosen } from "./languages";
import { changes, type StepTo, standing } from "./machine";
import { hasJoined, type PlaceOf, speaking } from "./place";
import {
  type RecorderAt,
  type RecorderPart,
  recorderAsked,
  recorderExplained,
  recorderHeard,
  recorderLost,
  recorderNotAllowed,
  recorderStarted,
  recorderTapped,
} from "./recorder";
import { rowShut } from "./row_open";
import { type Handlers, onlyHappensAt } from "./step";

export const TURN_ON_MIC_SHOWN = "Turn on mic";

export function whereSoundGoes(hosting: boolean): string {
  const everyone =
    "What your mic hears goes to a rented computer, which writes down who says what. " +
    "The words go to Anthropic to be written as captions.";
  return hosting ? `${everyone} Tell anyone here without a phone.` : everyone;
}

export const micHandlers: Handlers<MicHappening> = {
  recorder_started: onlyHappensAt({
    in_session: (place, { rate, at }) => {
      const told = { audio_key: place.audioKey, rate, at };
      return changes(place, { recorder: recorderStarted(standing(place.recorder, "record_starting"), told) }, []);
    },
  }),
  recorder_failed: onlyHappensAt({
    in_session: (place, { why }) => {
      const starting = standing(place.recorder, "record_starting");
      return changes(place, { recorder: afterFailing(starting, why) }, []);
    },
  }),
  recorder_stopped: onlyHappensAt({
    in_session: (place) => changes(place, { recorder: recorderLost(standing(place.recorder, "recording")) }, []),
  }),
  mic_heard: onlyHappensAt({
    in_session: (place, { samples }) =>
      changes(place, { recorder: recorderHeard(standing(place.recorder, "recording"), samples) }, []),
  }),
  mic_tapped: onlyHappensAt({
    in_session: (place) => changes(place, { recorder: recorderTapped(place.recorder, place.ready.address) }, []),
  }),
  turn_on_mic_tapped: onlyHappensAt({
    in_session: (place) => {
      const reading = standing(place.recorder, "reading");
      return changes(place, { recorder: recorderAsked(reading, place.ready.address), row: rowShut(place.row) }, []);
    },
  }),
};

type WhyNot = Extract<MicHappening, { readonly kind: "recorder_failed" }>["why"];

function afterFailing(starting: RecorderAt<"record_starting">, why: WhyNot): StepTo<RecorderPart> {
  switch (why) {
    case "not_allowed":
      return recorderNotAllowed(starting);
    case "failed":
      return recorderLost(starting);
  }
}

export function joined(
  place: PlaceOf<"in_session">,
  { mic }: { readonly mic: boolean },
): StepTo<PlaceOf<"in_session">> {
  const waiting = standing(place.recorder, "waiting");
  const telling = hasJoined(place) ? [] : [speaking(chosen(place.speaks))];
  return changes(
    place,
    {
      invited: invitedAnswered(place.invited),
      recorder: mic ? recorderAsked(waiting, place.ready.address) : recorderExplained(waiting),
    },
    telling,
  );
}
