// Tells the faked Voicewell again and again what the page shows and where, so a design sheet's lines stand on real
// edges, and hides from the finger the buttons that are out of sight. Run in the Phone page before its own script.
(() => {
  // Where Safari draws the page on the simulated iPhone's screen, in CSS pixels from its top.
  const PAGE_STARTS = 59;
  const kindOf = (element) => {
    if (element.matches("button, input, a[href]")) {
      return "control";
    }
    if (element.matches("svg")) {
      return "icon";
    }
    return /, 0\)$/.test(getComputedStyle(element).backgroundColor) ? null : "surface";
  };
  const things = () => {
    const found = [];
    const count = {};
    const add = (kind, node, says) => {
      const around = document.createRange();
      around.selectNode(node);
      let { left, right, top, bottom } = around.getBoundingClientRect();
      // Only what shows, as a list may be scrolled.
      for (let box = node.parentElement; box !== document.body; box = box.parentElement) {
        if (getComputedStyle(box).overflowY !== "visible") {
          const cut = box.getBoundingClientRect();
          [left, right] = [Math.max(left, cut.left), Math.min(right, cut.right)];
          [top, bottom] = [Math.max(top, cut.top), Math.min(bottom, cut.bottom)];
        }
      }
      const shows = right > left && bottom > top && bottom > -PAGE_STARTS && top < innerHeight + PAGE_STARTS;
      if (kind === "control") {
        // The finger finds only what it could touch.
        node.ariaHidden = shows ? null : "true";
      }
      if (shows) {
        count[kind] = (count[kind] ?? 0) + 1;
        const at = { left, top: top + PAGE_STARTS, right, bottom: bottom + PAGE_STARTS };
        found.push({ id: `${kind}-${count[kind]}`, kind, says: says.replace(/\s+/g, " ").trim().slice(0, 60), ...at });
      }
    };
    for (const element of document.querySelectorAll("#page *")) {
      const shows = element.closest("[inert]") === null && element.checkVisibility({ opacityProperty: true });
      if (!shows || element.closest("svg *") !== null) {
        continue;
      }
      const kind = kindOf(element);
      if (kind !== null) {
        add(kind, element, element.getAttribute("aria-label") ?? element.textContent);
      }
      for (const node of element.childNodes) {
        if (node instanceof Text && node.data.trim() !== "") {
          add("words", node, node.data);
        }
      }
    }
    return found;
  };
  setInterval(() => {
    const body = JSON.stringify({ opened: performance.timeOrigin, things: things() });
    fetch("/faked/things", { method: "POST", body }).catch(() => undefined);
  }, 250);
})();
