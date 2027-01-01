import { accountShown } from "../page/src/core/account";
import { answerIn } from "../page/src/core/front_desk";
import type { Happening } from "../page/src/core/happening";
import type { PageHeld } from "../page/src/core/held";
import { groupsShown, startShown } from "../page/src/core/start";
import { isAnswerTo, isTheirs } from "./happenings";
import type { JustHappened } from "./phone";
import { isAtStart } from "./taps";

interface Refusal {
  readonly says: string;
  readonly matters: (page: PageHeld) => boolean;
}

function startAnswer(happening: Happening) {
  if (happening.kind !== "front_desk_answered") {
    return null;
  }
  const { asked, text } = happening;
  return asked.kind === "start_session" || asked.kind === "follow_start" ? answerIn(asked.kind, text) : null;
}

function refusalIn({ before, happening, phone: { page } }: JustHappened): Refusal | null {
  const answer = startAnswer(happening);
  if (isAtStart(before) || !isAtStart(page)) {
    return null;
  }
  switch (answer?.kind) {
    case "not_a_member":
      return { says: "Member", matters: () => true };
    case "all_rooms_busy":
    case "start_failed":
      return { says: answer.why, matters: (now) => groupsShown(now).chosen !== null };
    case undefined:
    case "hosting":
    case "visiting":
    case "signed_out":
    case "on_its_way":
    case "ready":
    case "session_over":
      return null;
  }
}

const stillMatters = ({ matters }: Refusal, page: PageHeld) =>
  isAtStart(page) && accountShown(page) !== null && matters(page);

const gaveWay = ({ says }: Refusal, problem: string | null) =>
  problem?.includes(says) ? null : `“${says}” gave way to: ${problem ?? "nothing"}`;

export function keepsRefusals(): (just: JustHappened) => string | null {
  let refusal: Refusal | null = null;
  return (just) => {
    const { happening, phone } = just;
    const isAnotherMatter = isTheirs(happening) || isAnswerTo(happening, "make_group");
    refusal = isAnotherMatter ? null : (refusalIn(just) ?? refusal);
    if (refusal === null || !stillMatters(refusal, phone.page)) {
      return null;
    }
    return gaveWay(refusal, startShown(phone.page).problem);
  };
}
