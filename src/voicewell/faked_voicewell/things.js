(() => {
  const PAGE_STARTS = 59;
  const kindOf = (element) => {
    if (element.matches("button, input, a[href]")) {
      return "control";
    }
    if (element.matches("svg")) {
      return element.matches(".shape") ? null : "icon";
    }
    if (element.matches(".bubble, .circle")) {
      return "surface";
    }
    return /, 0\)$/.test(getComputedStyle(element).backgroundColor) ? null : "surface";
  };
  const edgesShown = (node) => {
    const around = document.createRange();
    around.selectNode(node);
    let { left, right, top, bottom } = around.getBoundingClientRect();
    for (let box = node.parentElement; box !== document.body; box = box.parentElement) {
      if (getComputedStyle(box).overflowY !== "visible") {
        const cut = box.getBoundingClientRect();
        [left, right] = [Math.max(left, cut.left), Math.min(right, cut.right)];
        [top, bottom] = [Math.max(top, cut.top), Math.min(bottom, cut.bottom)];
      }
    }
    return { left, right, top, bottom };
  };
  const linesOf = (node) => {
    const around = document.createRange();
    around.selectNode(node);
    return [...around.getClientRects()].map(({ width }) => width);
  };
  const things = () => {
    const found = [];
    const count = {};
    const add = (kind, node, says, measured) => {
      const { left, right, top, bottom } = edgesShown(node);
      const shows = right > left && bottom > top && bottom > -PAGE_STARTS && top < innerHeight + PAGE_STARTS;
      if (kind === "control") {
        node.ariaHidden = shows ? null : "true";
      }
      if (shows) {
        count[kind] = (count[kind] ?? 0) + 1;
        const at = { left, top: top + PAGE_STARTS, right, bottom: bottom + PAGE_STARTS };
        const id = `${kind}-${count[kind]}`;
        found.push({ id, kind, says: says.replace(/\s+/g, " ").trim().slice(0, 60), ...at, ...measured });
      }
    };
    const isDrawn = (element) =>
      element.closest("[inert]") === null &&
      element.checkVisibility({ opacityProperty: true }) &&
      element.closest("svg *") === null;
    for (const element of [...document.querySelectorAll("#page *")].filter(isDrawn)) {
      const kind = kindOf(element);
      if (kind !== null) {
        add(kind, element, element.getAttribute("aria-label") ?? element.textContent);
      }
      for (const node of element.childNodes) {
        if (node instanceof Text && node.data.trim() !== "") {
          add("words", node, node.data, { lines: linesOf(node) });
        }
      }
    }
    return found;
  };
  setInterval(() => {
    const body = JSON.stringify({ opened: performance.timeOrigin, things: things() });
    fetch("/faked/things", { method: "POST", body }).catch((refused) =>
      console.warn("The faked Voicewell wasn't told what is shown", refused),
    );
  }, 250);
})();
