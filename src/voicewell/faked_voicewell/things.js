{
  const PAGE_STARTS = innerHeight === screen.height ? 0 : Number(document.currentScript.dataset.clockHigh);
  const KINDS = [
    ["button, input, a[href]", "control"],
    ["svg.shape", null],
    ["svg", "icon"],
    [".bubble, .circle", "surface"],
  ];
  const kindOf = (element) => {
    const known = KINDS.find(([selector]) => element.matches(selector));
    if (known !== undefined) {
      return known[1];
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
  const isDrawn = (element) =>
    element.closest("[inert]") === null &&
    element.checkVisibility({ opacityProperty: true }) &&
    element.closest("svg *") === null;
  const wordsIn = (element) =>
    [...element.childNodes]
      .filter((node) => node instanceof Text && node.data.trim() !== "")
      .map((node) => ({ kind: "words", node, says: node.data, measured: { lines: linesOf(node) } }));
  const drawnBy = (element) => {
    const kind = kindOf(element);
    const says = element.getAttribute("aria-label") ?? element.textContent;
    return [...(kind === null ? [] : [{ kind, node: element, says, measured: { lines: [] } }]), ...wordsIn(element)];
  };
  const isOnTheScreen = ({ left, right, top, bottom }) =>
    right > left && bottom > top && bottom > -PAGE_STARTS && top < innerHeight + PAGE_STARTS;
  const hideFromTaps = ({ kind, node, shows }) => {
    if (kind === "control") {
      node.ariaHidden = shows ? null : "true";
    }
  };
  const things = () => {
    const count = {};
    const found = [];
    for (const drawn of [...document.querySelectorAll("#page *")].filter(isDrawn).flatMap(drawnBy)) {
      const { kind, node, says, measured } = drawn;
      const { left, right, top, bottom } = edgesShown(node);
      const shows = isOnTheScreen({ left, right, top, bottom });
      hideFromTaps({ kind, node, shows });
      if (shows) {
        count[kind] = (count[kind] ?? 0) + 1;
        const at = { left, top: top + PAGE_STARTS, right, bottom: bottom + PAGE_STARTS };
        const id = `${kind}-${count[kind]}`;
        found.push({ id, kind, says: says.replace(/\s+/g, " ").trim().slice(0, 60), ...at, ...measured });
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
}
