import type { Order } from "../../domain/model/order/order.js";
import type { Invoicing } from "../ports/invoicing.js";

export async function placeOrder(
  order: Order,
  invoicing: Invoicing,
): Promise<Order> {
  await invoicing.invoice(order.id);
  return { ...order, invoiced: true };
}
