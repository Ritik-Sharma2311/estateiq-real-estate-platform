import { beforeEach, describe, expect, it } from "vitest";
import { MAX_COMPARE, useCompare } from "@/stores/compare";

beforeEach(() => useCompare.getState().clear());

describe("compare store", () => {
  it("adds, removes and toggles", () => {
    expect(useCompare.getState().toggle("a")).toBe("added");
    expect(useCompare.getState().toggle("a")).toBe("removed");
    expect(useCompare.getState().ids).toEqual([]);
  });
  it("refuses more than the limit", () => {
    for (let i = 0; i < MAX_COMPARE; i++) useCompare.getState().toggle(`p${i}`);
    expect(useCompare.getState().toggle("extra")).toBe("full");
    expect(useCompare.getState().ids).toHaveLength(MAX_COMPARE);
  });
});
