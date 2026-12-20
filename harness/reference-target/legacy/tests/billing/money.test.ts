import { describe, expect, it } from "vitest";

import { Money } from "../../src/billing/domain/model/invoice/value-objects/money.js";

describe("Money", () => {
  it("adds two amounts of one currency", () => {
    expect(new Money(2, "EUR").add(new Money(3, "EUR")).equals(new Money(5, "EUR"))).toBe(true);
  });
});
