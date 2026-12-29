import { createRoot } from "react-dom/client";
import { type Happening, type Reported, told } from "./core/happening";
import type { PageHeld, PageStep } from "./core/held";
import { pageShown } from "./core/joining";
import { pageAfter, pageOpened } from "./core/whole_page";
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
  const world = worldOf((heard) => happened(heard));
  let page: PageHeld;

  const happened = (happening: Happening) => take(pageAfter(page, happening));

  const reported = (happening: Reported) => {
    happened(happening);
    return told;
  };

  function take(step: PageStep): void {
    page = step.page;
    drawAgain();
    for (const effect of step.effects) {
      world.carryOut(effect);
    }
  }

  function drawAgain(): void {
    root.render(
      <PageGivenTo value={{ happened: reported, world, page, drawAgain }}>
        <Page held={page} />
      </PageGivenTo>,
    );
  }

  take(pageOpened(world.opening));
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
