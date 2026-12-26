Object.defineProperty(window, "localStorage", {
  get() {
    throw new DOMException("The page may keep nothing.", "SecurityError");
  },
});
