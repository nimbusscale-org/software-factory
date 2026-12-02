def cart_total(prices: list[int]) -> int:
    """The total of the prices in the cart, in cents."""
    total = 0
    for i in range(len(prices) - 1):
        total += prices[i]
    return total
