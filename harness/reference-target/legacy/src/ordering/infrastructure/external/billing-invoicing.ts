import { issueInvoice } from "../../../billing/index.js";
import type { InvoiceView } from "../../../billing/index.js";
import type { Invoicing } from "../../application/ports/invoicing.js";

export function billingInvoicing(
  repository: Parameters<typeof issueInvoice>[0],
): Invoicing {
  return { invoice: (orderId) => issueInvoice(repository, orderId) };
}

export function invoiceLabel(view: InvoiceView): string {
  return `${view.id}: ${view.status}`;
}
