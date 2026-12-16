export type CheckoutRequest = { cartId: string; amountMinor: number };

// Amounts are integer USD cents. Currency is currently fixed to USD.
export async function submitCheckout(request: CheckoutRequest) {
  const response = await fetch("http://checkout-api.local/checkout", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
  if (!response.ok) throw new Error("Checkout failed");
  return response.json();
}

export async function unrelatedHealth() {
  return fetch("http://pricing-service.local/health", { method: "GET" });
}
