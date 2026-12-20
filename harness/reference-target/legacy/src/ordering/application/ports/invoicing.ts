export type Invoicing = {
  readonly invoice: (orderId: string) => Promise<string>;
};
