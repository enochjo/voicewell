import { accountShown } from "../page/src/core/account";
import { endedShown } from "../page/src/core/ending";
import type { PageHeld } from "../page/src/core/held";
import { pageShown } from "../page/src/core/joining";
import { membershipShown } from "../page/src/core/membership";
import { sessionShown } from "../page/src/core/session";
import { speechModelsShown } from "../page/src/core/speech_models";
import { newGroupShown, openShown, startShown } from "../page/src/core/start";
import { startUpShown } from "../page/src/core/start_up";
import { pageAfter } from "../page/src/core/whole_page";
import { inSeoul } from "../played_page";
import { languageShownOn, removalsOn } from "./taps";

export function waitsFor(page: PageHeld): string | null {
  const shown = pageShown(page);
  switch (shown.kind) {
    case "unanswered":
      return "whether there is a session";
    case "invited":
      return null;
    case "start":
      return startWaitsFor(page);
    case "session":
      return sessionWaitsFor(page);
  }
}

function startWaitsFor(page: PageHeld): string | null {
  const { panel } = openShown(page);
  const withAllShut = panel === null ? page : pageAfter(page, { kind: "panel_tapped", opens: panel }).page;
  const naming = pageAfter(withAllShut, { kind: "panel_tapped", opens: "new_group" }).page;
  const { button, group } = startShown(withAllShut);
  const hasGroup = group?.opens === "groups";
  const mayStart = hasGroup && languageShownOn(page) !== null;
  const account = accountShown(page);
  const mayChooseModels = account?.money && hasGroup;
  const waits = [
    [button?.kind === "start" && !button.ready && (mayStart || account === null), "Start session"],
    [newGroupShown(naming)?.making === true, "a new Group"],
    [account?.deletion?.ready === false, "Delete Account"],
    [account?.money?.refund?.ready === false, "Refund"],
    [removalsOn(page).some(({ stage }) => stage === "asking"), "a removal"],
    [mayChooseModels && speechModelsShown(page) === null, "the Models they can choose"],
  ] as const;
  return waits.find(([isWaitedFor]) => isWaitedFor)?.[1] ?? null;
}

function sessionWaitsFor(page: PageHeld): string | null {
  if (startUpShown(page, 0)?.kind === "filling") {
    return "the session to start";
  }
  const { ended, problems } = sessionShown(page);
  if (ended) {
    const receipt = endedShown(page, true, inSeoul).receipt;
    return receipt === null || receipt.stage === "come" ? null : "a Receipt";
  }
  const button = problems === null ? null : (membershipShown(page)?.button ?? null);
  return button?.kind === "become_a_member" && !button.ready && accountShown(page) !== null ? "Become a Member" : null;
}
