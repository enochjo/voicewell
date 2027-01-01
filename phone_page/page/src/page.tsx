import { createRoot, type Root } from "react-dom/client";
import type { Happened } from "./core/happening";
import type { PageHeld } from "./core/held";
import { pageShown } from "./core/joining";
import { type PageStep, pageAfter, pageOpened } from "./core/whole_page";
import { FOLDS } from "./look/motion";
import { SentencePlace } from "./parts/sentence";
import { Session } from "./session/session";
import { Invited } from "./start/invited";
import { Start } from "./start/start";
import { PageGivenTo } from "./world/page_given";
import { followVisibleHeight } from "./world/visible_height";
import { type World, whenSeenAgain, worldOf } from "./world/world";
import "./page.css";

let root: Root;
let world: World;
let page: PageHeld;

const happened: Happened = (happening) => take(pageAfter(page, happening));

function take(step: PageStep): void {
  page = step.page;
  root.render(
    <PageGivenTo value={{ happened, world, page }}>
      <Page held={page} />
    </PageGivenTo>,
  );
  for (const effect of step.effects) {
    world.carryOut(effect);
  }
}

function Page({ held }: { readonly held: PageHeld }) {
  const shown = pageShown(held);
  switch (shown.kind) {
    case "unanswered":
      return (
        <SentencePlace corner={null} instead={null} sentence={null} line={shown.line} button={null} folds={FOLDS}>
          <h1 className="said-aloud">Opening the session</h1>
        </SentencePlace>
      );
    case "invited":
      return <Invited shown={shown.invited} />;
    case "start":
      return <Start />;
    case "session":
      return <Session />;
  }
}

function open(): void {
  followVisibleHeight();
  const drawnIn = document.getElementById("page");
  if (drawnIn === null) {
    throw new Error("index.html has nowhere to draw the page");
  }
  root = createRoot(drawnIn);
  world = worldOf(happened);
  take(pageOpened(world.opening));
  whenSeenAgain(() => happened({ kind: "page_seen_again" }));
}

const styles = document.querySelector<HTMLLinkElement>("link[rel=stylesheet]");
if (styles !== null && styles.sheet === null) {
  styles.addEventListener("load", open, { once: true });
} else {
  open();
}
