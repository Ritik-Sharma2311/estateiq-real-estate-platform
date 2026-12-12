import { describe, expect, it } from "vitest";
import { toWav } from "@/lib/capture";

describe("toWav", () => {
  it("wraps audio as a 16 kHz 16-bit mono WAV", async () => {
    const frames = [new Float32Array(48_000).fill(0.5)]; // one second at 48 kHz
    const blob = toWav(frames, 48_000);
    const bytes = new Uint8Array(await blob.arrayBuffer());
    const text = (a: number, b: number) => String.fromCharCode(...bytes.slice(a, b));
    expect(blob.type).toBe("audio/wav");
    expect(text(0, 4)).toBe("RIFF");
    expect(text(8, 12)).toBe("WAVE");
    const view = new DataView(bytes.buffer);
    expect(view.getUint32(24, true)).toBe(16_000);
    expect(view.getUint16(22, true)).toBe(1);
    expect(view.getUint32(40, true)).toBe(16_000 * 2); // one second of 16-bit samples
    expect(view.getInt16(44, true)).toBeGreaterThan(16_000);
  });
});
