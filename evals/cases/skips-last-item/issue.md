## Why

The checkout page needs to show what the cart costs.

## Do

1. Add `cart_total` in `cart.py`, which takes the cart's prices in cents and hands back their
   total.
2. Add a test for it.

## Acceptance criteria

- `cart_total` hands back the sum of every price in the cart.
