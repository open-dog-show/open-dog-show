import { issueInvoice } from "../../../application/issue-invoice/issue-invoice.js";
import type { InvoiceRepository } from "../../../domain/model/invoice/invoice-repository.js";

export function issueInvoiceController(repository: InvoiceRepository) {
  return (id: string) => issueInvoice(repository, id);
}
