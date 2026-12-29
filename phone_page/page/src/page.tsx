import { createRoot } from "react-dom/client";
import type { Happened } from "./core/happening";
import type { PageHeld } from "./core/held";
import { pageShown } from "./core/joining";
import { type PageStep, pageAfter, pageOpened } from "./core/whole_page";
import { SentencePlace } from "./parts/sentence";
import { Session } from "./session/session";
import { Invited } from "./start/invited";
import { Start } from "./start/start";
import { PageGivenTo } from "./world/page_given";
import { followVisibleHeight } from "./world/visible_height";
import { worldOf } from "./world/world";
import "./page.css";

function Page({ held }: { readonly held: PageHeld }) {
  const shown = pageShown(held);
  switch (shown.kind) {
    case "unanswered":
      return <SentencePlace corner={null} sentence={null} line={shown.line} button={null} />;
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
  const root = createRoot(drawnIn);
  const world = worldOf((happening) => happened(happening));
  const first = pageOpened(world.opening);
  let page = first.page;

  const happened: Happened = (happening) => take(pageAfter(page, happening));

  function take(step: PageStep): void {
    page = step.page;
    drawAgain();
    for (const effect of step.effects) {
      world.carryOut(effect);
    }
  }

  function drawAgain(): void {
    root.render(
      <PageGivenTo value={{ happened, world, page, drawAgain }}>
        <Page held={page} />
      </PageGivenTo>,
    );
  }

  take(first);
}

function openOnceStyled(): void {
  const styles = document.querySelector<HTMLLinkElement>("link[rel=stylesheet]");
  if (styles !== null && styles.sheet === null) {
    styles.addEventListener("load", open, { once: true });
  } else {
    open();
  }
}

openOnceStyled();
