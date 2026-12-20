export type InvoiceStatus = "draft" | "issued" | "paid";

export type Invoice = { readonly id: string; readonly status: InvoiceStatus };

export function label(status: InvoiceStatus): string {
  switch (status) {
    case "draft":
      return "Draft";
    case "issued":
      return "Issued";
    case "paid":
      return "Paid";
  }
}
