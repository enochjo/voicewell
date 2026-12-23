// The Phone page's thin runner: it hands what the pure piece decides to its World and draws the place it gives,
// deciding nothing itself (CODING_STANDARDS.md, functional core, imperative shell).
import { createRoot, type Root } from "react-dom/client";
import { SentencePlace } from "./parts/sentence";
import { invitedShown, unansweredShown } from "./pure_piece/joining";
import type { Place } from "./pure_piece/place";
import { type PageStep, pageAfter, pageOpened, type WholePage } from "./pure_piece/whole_page";
import { Session } from "./session/session";
import { Invited } from "./start/invited";
import { Start } from "./start/start";
import { PageGivenTo } from "./world/page_given";
import { visibleHeightFollowed } from "./world/visible_height";
import type { Happened, MakeWorld, World } from "./world/world";
import "./page.css";

// The page as opened: where it is drawn, the World it is in, and all that decides what it shows, as last taken.
let root: Root;
let world: World;
let page: WholePage;
// Whether it is drawn yet: only once its World has played what it opens on.
let drawn: boolean;

const happened: Happened = (happening) => take(pageAfter(page, happening));

function take(step: PageStep): void {
  page = step.page;
  draw();
  for (const effect of step.effects) {
    world.carryOut(effect);
  }
}

function draw(): void {
  if (!drawn) {
    return;
  }
  root.render(
    <PageGivenTo value={{ happened, world, signIn: page.signIn }}>
      <Page place={page.place} />
    </PageGivenTo>,
  );
}

function Page({ place }: { readonly place: Place }) {
  // A page on its way into a session shows nothing until told, rather than a Bubble that may vanish.
  const unanswered = unansweredShown(place);
  if (unanswered !== null) {
    return <SentencePlace line={unanswered.line} />;
  }
  if (place.kind === "start") {
    return <Start place={place} />;
  }
  // One part all the while, from a session still starting to one that is ready, so nothing on it moves.
  return "invited" in place && invitedShown(place) !== null ? <Invited place={place} /> : <Session place={place} />;
}

/** @public
 * Opens the Phone page in `#page`, in the World `makeWorld` makes, drawing it once its styles have loaded. One page is
 * open at a time: the function it gives closes it, leaving nothing of it.
 */
export function openPage(makeWorld: MakeWorld): () => void {
  let closed = false;
  let close = () => {};
  const open = () => {
    if (closed) {
      return;
    }
    drawn = false;
    const heightLeft = visibleHeightFollowed();
    root = createRoot(document.getElementById("page") as HTMLElement);
    // What a World still tells a page once closed is meant for no other.
    world = makeWorld((happening) => {
      if (!closed) {
        happened(happening);
      }
    });
    take(pageOpened(world.opening));
    world.opened(() => {
      drawn = true;
      draw();
    });
    close = () => {
      heightLeft();
      root.unmount();
    };
  };
  // Built, the page's script may run before its styles have loaded, with no sizes or timings to draw by.
  const styles = document.querySelector<HTMLLinkElement>("link[rel=stylesheet]");
  if (styles !== null && styles.sheet === null) {
    styles.addEventListener("load", open, { once: true });
  } else {
    open();
  }
  return () => {
    closed = true;
    close();
  };
}
