"""The currencies plans can be priced in, and how an amount moves between them.

Prices are set per currency by an admin, never converted for display: a rate that moves every day would make
prices that move every day. The rate is only used to charge a dollar price through a payment gateway that takes
pesos, and to add up revenue in one currency.
"""

from __future__ import annotations

HOME_CURRENCY = "PHP"  # Philippine businesses, what the payment gateway takes, and the catalog's base prices
DEFAULT_CURRENCY = "USD"  # the public site and revenue totals, until an admin chooses otherwise
ABROAD_CURRENCY = "USD"  # businesses in other countries, while it is turned on
CURRENCIES: dict[str, tuple[str, str]] = {"PHP": ("Philippine peso", "₱"), "USD": ("US dollar", "$")}

# Pesos per US dollar, in centavos: open.er-api.com, 21 December 2026 (64.15). An admin keeps it up to date.
DEFAULT_CENTAVOS_PER_USD = 6415


def convert(cents: int, source: str, target: str, centavos_per_usd: int) -> int:
    """`cents` of `source` in `target`, rounded to the nearest hundredth."""
    if source == target:
        return cents
    if (source, target) == ("USD", "PHP"):
        return (cents * centavos_per_usd + 50) // 100
    if (source, target) == ("PHP", "USD"):
        return (cents * 100 + centavos_per_usd // 2) // centavos_per_usd
    raise ValueError(f"No rate from {source} to {target}")


def format_money(cents: int, currency: str) -> str:
    """"₱499", "$7.50": cents only when there are some."""
    code = currency.upper()
    symbol = CURRENCIES[code][1] if code in CURRENCIES else f"{code} "
    return f"{symbol}{cents / 100:,.0f}" if cents % 100 == 0 else f"{symbol}{cents / 100:,.2f}"
