import { query } from "./database";

export async function saveOrder(cartId: string, amountMinor: number) {
  return query("INSERT INTO orders (cart_id, amount_minor) VALUES ($1, $2)", [cartId, amountMinor]);
}
