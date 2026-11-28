// The journey of starting a session: the Host opens the Front desk's address, taps start, and sees the session is
// ready, with the Front desk and a local session running and RunPod faked, as scripts/run-on-the-mac runs them.
import { expect, test } from "@playwright/test";
import { stepsOn } from "./steps";

test("starting a session shows it is ready", async ({ page }) => {
  const step = stepsOn(page);
  await step("the Front desk's address shows the start button", async () => {
    await page.goto("/");
    await expect(page.getByRole("button", { name: "Start a session" })).toBeVisible();
  });
  await step("tapping start shows the session is ready", async () => {
    await page.getByRole("button", { name: "Start a session" }).tap();
    await expect(page.getByRole("status")).toHaveText("The session is ready.");
  });
});
