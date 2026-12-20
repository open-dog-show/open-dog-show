import { describe, expect, it } from "vitest";

import { issueInvoice } from "../../src/billing/application/issue-invoice/issue-invoice.js";
import { inMemoryInvoices } from "../../src/billing/infrastructure/persistence/inmemory/in-memory-invoice-repository.js";

describe("Issue invoice", () => {
  it("labels an issued invoice", async () => {
    const repository = inMemoryInvoices([{ id: "i-1", status: "issued" }]);
    expect(await issueInvoice(repository, "i-1")).toBe("Issued");
  });

  it("names a missing invoice", async () => {
    expect(await issueInvoice(inMemoryInvoices([]), "i-2")).toBe("missing");
  });
});
