// The Phone page's thin runner: it does what the pure piece decides and draws the screen it gives, deciding nothing
// itself (CODING_STANDARDS.md, functional core, imperative shell).
import { createRoot } from "react-dom/client";
import { startSession } from "./phone_link";
import { type Effect, type Happening, next, opened, type Screen, type Step } from "./pure_piece";

const root = createRoot(document.getElementById("page") as HTMLElement);
let screen: Screen;

function happen(happening: Happening): void {
  take(next(screen, happening));
}

function take(step: Step): void {
  screen = step.screen;
  root.render(<Page screen={screen} />);
  for (const effect of step.effects) {
    perform(effect);
  }
}

function perform(effect: Effect): void {
  switch (effect.kind) {
    case "start_session":
      void fetch(startSession.path, { method: startSession.method })
        .then((response) => response.json())
        .then(
          (answer: unknown) => happen({ kind: "front_desk_answered", answer }),
          () => happen({ kind: "front_desk_unreached" }),
        );
      return;
    case "connect": {
      const connection = new WebSocket(effect.address);
      connection.addEventListener("message", (event: MessageEvent<string>) => {
        happen({ kind: "message_arrived", text: event.data });
      });
      return;
    }
  }
}

function Page({ screen }: { readonly screen: Screen }) {
  const startButton = (
    <button type="button" onClick={() => happen({ kind: "start_tapped" })}>
      Start a session
    </button>
  );
  switch (screen.kind) {
    case "start":
      return <main>{startButton}</main>;
    case "starting":
      return (
        <main>
          <p role="status">Starting the session…</p>
        </main>
      );
    case "start_failed":
      return (
        <main>
          <p role="alert">{screen.why}</p>
          {startButton}
        </main>
      );
    case "ready":
      return (
        <main>
          <p role="status">The session is ready.</p>
        </main>
      );
  }
}

take(opened(window.location.href));
