import type { Invoice } from "../../../domain/model/invoice/invoice.js";
import type { InvoiceRepository } from "../../../domain/model/invoice/invoice-repository.js";

export function inMemoryInvoices(invoices: readonly Invoice[]): InvoiceRepository {
  return {
    load: (id) => Promise.resolve(invoices.find((invoice) => invoice.id === id)),
  };
}
