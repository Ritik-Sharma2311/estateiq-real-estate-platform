import { expect, test } from "@playwright/test";

// Real speech through the real stack (Deepgram + the language model). Needs API keys on the server and a WAV of a
// spoken question: MAYA_QUESTION_WAV=/path/question.wav CHROMIUM_PATH=... E2E_BASE_URL=... npx playwright test maya-live
const wav = process.env.MAYA_QUESTION_WAV;
test.skip(!wav, "set MAYA_QUESTION_WAV to run the live voice test");

test.use({
  permissions: ["microphone"],
  launchOptions: {
    executablePath: process.env.CHROMIUM_PATH,
    args: ["--no-sandbox", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${wav}%noloop`, "--autoplay-policy=no-user-gesture-required"],
  },
});

test("18. a real spoken question gets a real spoken answer", async ({ page }) => {
  test.setTimeout(90_000);
  await page.goto("/");
  await page.getByTestId("maya-open").click();
  await page.getByTestId("maya-call").click();
  await expect(page.getByTestId("maya-msg-customer").first()).toBeVisible({ timeout: 45_000 });
  await expect(page.getByTestId("maya-msg-maya").first()).not.toBeEmpty();
  await expect(page.getByTestId("maya-meta").first()).toContainText("hearing");
  await expect(page.getByTestId("maya-state")).toContainText("Maya is speaking");
  await page.getByTestId("maya-end").click();
});
