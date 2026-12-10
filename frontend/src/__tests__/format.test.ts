import { describe, expect, it } from "vitest";
import { formatPrice, pricePerSqft, titleCase } from "@/lib/format";
import { buildQuery } from "@/lib/api";
import { loginSchema, registerSchema } from "@/lib/schemas";

describe("formatPrice", () => {
  it("uses crore and lakh for sale prices", () => {
    expect(formatPrice("12500000", "SALE")).toBe("₹1.25 Cr");
    expect(formatPrice(8500000, "SALE")).toBe("₹85 L");
  });
  it("appends /mo for rent", () => {
    expect(formatPrice(45000, "RENT")).toBe("₹45,000/mo");
  });
});

describe("helpers", () => {
  it("title-cases enum values", () => expect(titleCase("UNDER_OFFER")).toBe("Under Offer"));
  it("computes price per sq ft", () => expect(pricePerSqft("10000000", 1000)).toBe(10000));
  it("skips empty params and repeats array params", () => {
    expect(buildQuery({ q: "", a: 1, b: undefined, c: [1, 2] })).toBe("?a=1&c=1&c=2");
    expect(buildQuery({})).toBe("");
  });
});

describe("schemas", () => {
  it("rejects weak registration passwords", () => {
    const r = registerSchema.safeParse({ full_name: "Asha Rao", email: "a@b.co", password: "abcdefgh" });
    expect(r.success).toBe(false);
  });
  it("accepts a valid registration", () => {
    expect(registerSchema.safeParse({ full_name: "Asha Rao", email: "a@b.co", password: "Passw0rd1" }).success).toBe(true);
  });
  it("requires a valid login email", () => {
    expect(loginSchema.safeParse({ email: "nope", password: "x" }).success).toBe(false);
  });
});
