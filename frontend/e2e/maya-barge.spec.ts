import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test } from "@playwright/test";

// A synthetic caller: 1 s quiet, a 1.5 s "sentence", a long quiet gap while Maya talks, a second 2 s "sentence"
// (the interruption), then quiet. The sound is a loud 300 Hz tone with a little wobble, standing in for a voice.
const RATE = 48_000;
function wav(): string {
  const seg = (seconds: number, tone: boolean) => Array.from({ length: Math.floor(seconds * RATE) }, (_, i) => (tone ? 0.35 * Math.sin((2 * Math.PI * 300 * i) / RATE) * (0.8 + 0.2 * Math.sin(i / 3000)) : 0));
  const samples = [...seg(1, false), ...seg(1.5, true), ...seg(7, false), ...seg(2, true), ...seg(30, false)];
  const data = Buffer.alloc(samples.length * 2);
  samples.forEach((v, i) => data.writeInt16LE(Math.round(v * 32767), i * 2));
  const head = Buffer.alloc(44);
  head.write("RIFF", 0); head.writeUInt32LE(36 + data.length, 4); head.write("WAVEfmt ", 8); head.writeUInt32LE(16, 16); head.writeUInt16LE(1, 20); head.writeUInt16LE(1, 22);
  head.writeUInt32LE(RATE, 24); head.writeUInt32LE(RATE * 2, 28); head.writeUInt16LE(2, 32); head.writeUInt16LE(16, 34); head.write("data", 36); head.writeUInt32LE(data.length, 40);
  const file = join(mkdtempSync(join(tmpdir(), "maya-")), "caller.wav");
  writeFileSync(file, Buffer.concat([head, data]));
  return file;
}
const CALLER = wav();

test.use({
  permissions: ["microphone"],
  launchOptions: {
    executablePath: process.env.CHROMIUM_PATH,
    args: ["--no-sandbox", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${CALLER}%noloop`, "--autoplay-policy=no-user-gesture-required"],
  },
});

function silentWav(seconds: number): string {
  const rate = 8000;
  const data = Buffer.alloc(rate * 2 * seconds);
  const head = Buffer.alloc(44);
  head.write("RIFF", 0); head.writeUInt32LE(36 + data.length, 4); head.write("WAVEfmt ", 8); head.writeUInt32LE(16, 16); head.writeUInt16LE(1, 20); head.writeUInt16LE(1, 22);
  head.writeUInt32LE(rate, 24); head.writeUInt32LE(rate * 2, 28); head.writeUInt16LE(2, 32); head.writeUInt16LE(16, 34); head.write("data", 36); head.writeUInt32LE(data.length, 40);
  return Buffer.concat([head, data]).toString("base64");
}

test("19. the caller can interrupt a long reply and is heard straight away", async ({ page }) => {
  test.setTimeout(60_000);
  const turns: { at: number; bytes: number }[] = [];
  const start = Date.now();
  const longReply = "Here is a very long answer about the first flat. ".repeat(8);
  await page.route("**/api/v1/agent/channels", (r) => r.fulfill({ json: { whatsapp_number: null, voice: true, model: false } }));
  await page.route("**/api/v1/agent/voice-turn*", async (r) => {
    turns.push({ at: Date.now() - start, bytes: r.request().postDataBuffer()?.length ?? 0 });
    const n = turns.length;
    await r.fulfill({ json: {
      call_id: "22222222-2222-4222-8222-222222222222", reply: n === 1 ? longReply : "Sure, the second flat has parking.", results: [], handoff: false, lead_saved: false,
      source: "model", took_ms: 300, search_ms: null, matches: null, tools: [], transcript: n === 1 ? "tell me about the flats" : "what about parking",
      audio_base64: silentWav(n === 1 ? 25 : 1), audio_mime: "audio/wav", stt_ms: 100, tts_ms: 100,
    } });
  });
  await page.goto("/");
  await page.getByTestId("maya-open").click();
  await page.getByTestId("maya-call").click();

  // the first sentence is answered with a 25 s reply...
  await expect(page.getByTestId("maya-state")).toContainText("Maya is speaking", { timeout: 15_000 });
  const speakingSince = Date.now();
  // ...and when the caller cuts in (at about 9 s of the recording) Maya stops long before the 25 s are over
  await expect(page.getByTestId("maya-msg-customer").nth(1)).toContainText("parking", { timeout: 25_000 });
  expect(Date.now() - speakingSince).toBeLessThan(20_000);
  expect(turns).toHaveLength(2);
  expect(turns[1].bytes).toBeGreaterThan(20_000); // a real recorded sentence, not a click
  await expect(page.getByTestId("maya-meta").first()).toContainText("interrupted");
  await expect(page.getByTestId("maya-msg-maya").nth(1)).toContainText("second flat has parking");
});

test("20. mute stops the microphone and the stop button silences Maya", async ({ page }) => {
  await page.route("**/api/v1/agent/channels", (r) => r.fulfill({ json: { whatsapp_number: null, voice: true, model: false } }));
  let calls = 0;
  await page.route("**/api/v1/agent/voice-turn*", async (r) => {
    calls += 1;
    await r.fulfill({ json: {
      call_id: "33333333-3333-4333-8333-333333333333", reply: "A long reply.", results: [], handoff: false, lead_saved: false, source: "model", took_ms: 1,
      search_ms: null, matches: null, tools: [], transcript: "hello there", audio_base64: silentWav(20), audio_mime: "audio/wav", stt_ms: 1, tts_ms: 1,
    } });
  });
  await page.goto("/");
  await page.getByTestId("maya-open").click();
  await page.getByTestId("maya-call").click();
  await expect(page.getByTestId("maya-state")).toContainText("Maya is speaking", { timeout: 15_000 });
  await page.getByTestId("maya-stop").click();
  await expect(page.getByTestId("maya-state")).toContainText("Listening");
  await page.getByTestId("maya-mute").click();
  await expect(page.getByTestId("maya-mute")).toHaveAttribute("aria-pressed", "true");
  await page.waitForTimeout(9_000); // the recording's second sentence plays now, but a muted caller is not heard
  expect(calls).toBe(1);
  await page.getByTestId("maya-end").click();
});
