CREATE TABLE orders (
  id BIGSERIAL PRIMARY KEY,
  cart_id TEXT NOT NULL,
  amount_minor BIGINT NOT NULL
);
