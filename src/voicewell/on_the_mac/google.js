// The fake of Google's sign-in script. One tap on its button signs a phone in, as the person the faked Voicewell takes the
// phone for.
window.google = {
  accounts: {
    id: {
      initialize({ callback }) {
        this.signedIn = callback;
      },
      renderButton(parent, { width }) {
        const button = document.createElement("button");
        button.textContent = "Continue with a fake Google";
        button.style.cssText = `width: ${width}px; height: 40px; border: 1px solid; border-radius: 20px; background: white; font: 14px sans-serif`;
        button.addEventListener("click", async () => {
          const answer = await fetch("/faked/id_token");
          this.signedIn({ credential: await answer.text() });
        });
        parent.replaceChildren(button);
      },
    },
  },
};
