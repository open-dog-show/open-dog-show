import type { Invoice } from "./invoice.js";

export type InvoiceRepository = {
  readonly load: (id: string) => Promise<Invoice | undefined>;
};
