import { accountShown } from "../page/src/core/account";
import type { PageHeld } from "../page/src/core/held";
import { groupsShown, startShown } from "../page/src/core/start";
import { answerTo, isAnswerTo, isTheirs } from "./happenings";
import type { Moment } from "./phone";
import { isAtStart } from "./taps";

interface Refusal {
  readonly says: string;
  readonly matters: (page: PageHeld) => boolean;
}

function refusalIn({ before, happening, phone: { page } }: Moment): Refusal | null {
  if (happening.kind !== "front_desk_answered" || isAtStart(before) || !isAtStart(page)) {
    return null;
  }
  const answer = answerTo(happening);
  switch (answer?.kind) {
    case "not_a_member":
      return { says: startShown(page).problem ?? "Why it didn't start", matters: () => true };
    case "all_rooms_busy":
    case "start_failed":
      return { says: answer.why, matters: (now) => groupsShown(now).chosen !== null };
    default:
      return null;
  }
}

const stillMatters = ({ matters }: Refusal, page: PageHeld) =>
  isAtStart(page) && accountShown(page) !== null && matters(page);

export function keepsRefusals(): (moment: Moment) => string | null {
  let refusal: Refusal | null = null;
  return (moment) => {
    const { happening, phone } = moment;
    const isAnotherMatter = isTheirs(happening) || isAnswerTo(happening, "make_group");
    refusal = isAnotherMatter ? null : (refusalIn(moment) ?? refusal);
    if (refusal === null || !stillMatters(refusal, phone.page)) {
      return null;
    }
    const { problem } = startShown(phone.page);
    return problem === refusal.says ? null : `“${refusal.says}” gave way to: ${problem ?? "nothing"}`;
  };
}
