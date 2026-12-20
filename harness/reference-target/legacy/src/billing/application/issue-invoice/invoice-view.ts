export type InvoiceView = {
  readonly id: string;
  readonly status: "draft" | "issued" | "paid";
  readonly lines: readonly { readonly amount: number }[];
};
