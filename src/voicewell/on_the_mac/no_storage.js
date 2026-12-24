// A browser that refuses the Phone page its storage. Run in the page before its own script.
Object.defineProperty(window, "localStorage", {
  get() {
    throw new DOMException("The page may keep nothing.", "SecurityError");
  },
});
