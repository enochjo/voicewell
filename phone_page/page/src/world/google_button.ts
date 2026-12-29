import type { Hears } from "../core/happening";

type ShowsGoogleButton = (parent: HTMLElement, clientId: string) => () => void;

export function googleButtons(happened: Hears): ShowsGoogleButton {
  const identity = googleOnce();
  return (parent, clientId) => googleButtonShown(identity(), { parent, clientId }, happened);
}

interface ButtonWanted {
  readonly parent: HTMLElement;
  readonly clientId: string;
}

function googleButtonShown(
  identity: Promise<GoogleIdentity>,
  { parent, clientId }: ButtonWanted,
  happened: Hears,
): () => void {
  let wanted = true;
  const signedIn = ({ credential }: { readonly credential: string }) =>
    happened({ kind: "google_signed_in", idToken: credential });
  identity.then(
    ({ accounts: { id } }) => {
      id.initialize({ client_id: clientId, callback: signedIn });
      if (wanted) {
        id.renderButton(parent, {
          theme: "outline",
          size: "large",
          text: "continue_with",
          shape: "rectangular",
          width: Math.min(parent.clientWidth, WIDEST),
        });
      }
    },
    (failure: unknown) => {
      if (!(failure instanceof ScriptNotLoaded)) {
        throw failure;
      }
      if (wanted) {
        happened({ kind: "google_button_failed" });
      }
    },
  );
  return () => {
    wanted = false;
  };
}

const WIDEST = 400;

interface GoogleIdentity {
  readonly accounts: {
    readonly id: {
      readonly initialize: (options: {
        readonly client_id: string;
        readonly callback: (answer: { readonly credential: string }) => void;
      }) => void;
      readonly renderButton: (
        parent: HTMLElement,
        options: {
          readonly theme: "outline";
          readonly size: "large";
          readonly text: "continue_with";
          readonly shape: "rectangular";
          readonly width: number;
        },
      ) => void;
    };
  };
}

declare const google: GoogleIdentity;

class ScriptNotLoaded extends Error {}

function googleOnce(): () => Promise<GoogleIdentity> {
  let loading: Promise<GoogleIdentity> | null = null;
  return () => {
    loading ??= googleLoaded(() => {
      loading = null;
    });
    return loading;
  };
}

function googleLoaded(failing: () => void): Promise<GoogleIdentity> {
  return new Promise((loaded, failed) => {
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.addEventListener("load", () => loaded(google));
    script.addEventListener("error", () => {
      script.remove();
      failing();
      failed(new ScriptNotLoaded("Google's sign-in script didn't load"));
    });
    document.head.append(script);
  });
}
