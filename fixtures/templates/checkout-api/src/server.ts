import express from "express";
import { saveOrder } from "./store";

const app = express();
app.use(express.json());

app.post("/checkout", async (req, res) => {
  const { cartId, amountMinor } = req.body;
  // The wire contract currently assumes USD minor units throughout.
  const quoteResponse = await fetch("http://pricing-service.local/quote", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ cartId, amountMinor }),
  });
  if (!quoteResponse.ok) return res.status(502).json({ error: "pricing unavailable" });
  const quote = await quoteResponse.json();
  await saveOrder(cartId, quote.amountMinor);
  return res.json({ cartId, amountMinor: quote.amountMinor });
});

app.get("/health", (_req, res) => res.json({ ok: true }));

export async function dynamicCall(url: string) {
  return fetch(url);
}

export default app;
