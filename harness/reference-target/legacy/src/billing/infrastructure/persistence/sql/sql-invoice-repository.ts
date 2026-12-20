import type { Invoice } from "../../../domain/model/invoice/invoice.js";

export type Execute = (sql: string, parameters: readonly unknown[]) => Promise<number>;

export function saveInvoice(execute: Execute, invoice: Invoice, version: number): Promise<number> {
  return execute(
    "UPDATE invoices SET status = $1, version = version + 1 WHERE id = $2 AND version = $3",
    [invoice.status, invoice.id, version],
  );
}
