import { describe, expect, it } from "vitest";

import { placeOrder } from "../../src/ordering/application/place-order/place-order.js";

describe("Place order", () => {
  it("marks the order invoiced", async () => {
    const invoicing = { invoice: () => Promise.resolve("Issued") };
    const placed = await placeOrder({ id: "o-1", invoiced: false }, invoicing);
    expect(placed.invoiced).toBe(true);
  });
});
