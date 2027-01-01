import { accountShown } from "../page/src/core/account";
import { accountRowsShown } from "../page/src/core/account_rows";
import { endedShown } from "../page/src/core/ending";
import type { PageHeld } from "../page/src/core/held";
import { pageShown } from "../page/src/core/joining";
import { languagesShown } from "../page/src/core/languages";
import { membersShown } from "../page/src/core/members";
import { membershipShown } from "../page/src/core/membership";
import { menuShown } from "../page/src/core/menu";
import { sessionShown } from "../page/src/core/session";
import { speechModelsShown } from "../page/src/core/speech_models";
import { newGroupShown, openShown, otherGroupsShown, startShown } from "../page/src/core/start";
import { startUpShown } from "../page/src/core/start_up";
import { inSeoul, inviteOn } from "../played_page";

export function seenOn(page: PageHeld): string {
  const shown = pageShown(page);
  switch (shown.kind) {
    case "unanswered":
    case "invited":
      return JSON.stringify([shown, languagesShown(page)]);
    case "start":
      return JSON.stringify([
        languagesShown(page),
        startShown(page),
        openShown(page),
        otherGroupsShown(page),
        membersShown(page),
        newGroupShown(page),
        speechModelsShown(page),
        accountShown(page),
        accountRowsShown(page, inSeoul),
      ]);
    case "session":
      return JSON.stringify([
        languagesShown(page),
        sessionShown(page),
        startUpShown(page, 0),
        menuShown(page),
        inviteOn(page).copyLabel,
        menuShown(page) === null ? null : membershipShown(page),
        accountShown(page),
        sessionShown(page).ended ? endedShown(page, true, inSeoul) : null,
      ]);
  }
}
