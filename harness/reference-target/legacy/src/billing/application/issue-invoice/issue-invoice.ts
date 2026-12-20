import type { InvoiceRepository } from "../../domain/model/invoice/invoice-repository.js";
import { label } from "../../domain/model/invoice/invoice.js";

export async function issueInvoice(
  repository: InvoiceRepository,
  id: string,
): Promise<string> {
  const invoice = await repository.load(id);
  return invoice === undefined ? "missing" : label(invoice.status);
}
