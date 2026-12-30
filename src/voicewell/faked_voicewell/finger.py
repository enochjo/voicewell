from playwright.async_api import Page

__all__ = ["drags", "holds", "lifts", "swipes"]

_FINGER = """
  const [across, starts] = [innerWidth / 2, innerHeight / 2];
  const under = document.elementFromPoint(across, starts);
  const drawn = () => new Promise(requestAnimationFrame);
  let finger = starts;
  const points = (kind) =>
    under.dispatchEvent(
      new PointerEvent(kind, { bubbles: true, isPrimary: true, pointerType: "touch", clientX: across, clientY: finger }),
    );
  const touches = (kind) => {
    const touch = { identifier: 0, target: under, clientX: across, clientY: finger };
    const told = new Event(kind, { bubbles: true });
    const held = kind === "touchend" ? [] : [touch];
    under.dispatchEvent(Object.assign(told, { touches: held, targetTouches: held, changedTouches: [touch] }));
  };
  const scrolls = async (step) => {
    scrollBy({ top: step, behavior: "instant" });
    await drawn();
  };
  const holds = async (by, steps) => {
    points("pointerdown");
    touches("touchstart");
    await drawn();
    if (by === 0) {
      return;
    }
    points("pointermove");
    points("pointercancel");
    for (let step = 0; step < steps; step++) {
      finger -= by / steps;
      touches("touchmove");
      await scrolls(by / steps);
    }
  };
  const drags = async (by, steps) => {
    await holds(by, steps);
    touches("touchend");
  };
"""
_SWIPES = f"""async (by) => {{
{_FINGER}
  const [dragged, coasts] = [0.4, 0.2];
  await drags(by * dragged, 8);
  for (let left = by * (1 - dragged); left !== 0; ) {{
    const step = Math.abs(left) > 5 ? left * coasts : left;
    left -= step;
    await scrolls(step);
  }}
}}"""
_DRAGS = f"""async (to) => {{
{_FINGER}
  await drags(to - scrollY, 1);
  await drawn();
}}"""

_HOLDS = f"""async (by) => {{
{_FINGER}
  await holds(by, 8);
  window.liftsFinger = () => touches("touchend");
}}"""


async def swipes(page: Page, by: float) -> None:
    await page.evaluate(_SWIPES, by)


async def drags(page: Page, *, to: float) -> None:
    await page.evaluate(_DRAGS, to)


async def holds(page: Page, *, by: float) -> None:
    await page.evaluate(_HOLDS, by)


async def lifts(page: Page) -> None:
    await page.evaluate("liftsFinger()")
