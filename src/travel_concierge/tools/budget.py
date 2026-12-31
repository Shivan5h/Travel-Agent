"""Trip budget estimation tool."""

import logging

logger = logging.getLogger(__name__)

_DAILY_BASELINES_USD: dict[str, dict[str, float]] = {
    "budget": {
        "lodging": 55.0,
        "food": 30.0,
        "local_transit": 12.0,
        "activities": 20.0,
    },
    "midrange": {
        "lodging": 150.0,
        "food": 65.0,
        "local_transit": 25.0,
        "activities": 45.0,
    },
    "luxury": {
        "lodging": 380.0,
        "food": 150.0,
        "local_transit": 60.0,
        "activities": 110.0,
    },
}


def estimate_budget(
    destination: str,
    days: int,
    travelers: int = 1,
    tier: str = "midrange",
    contingency_pct: float = 0.12,
) -> dict[str, object]:
    """Estimate an approximate trip budget excluding long-haul flights.

    Args:
        destination: Target city or country.
        days: Number of trip days (at least 1).
        travelers: Number of travelers sharing the trip (at least 1).
        tier: Spending tier — "budget", "midrange", or "luxury".
        contingency_pct: Buffer fraction (default 0.12 for 12%).

    Returns:
        A dictionary with itemized estimated costs in USD and a contingency buffer.
    """
    logger.info(
        "Tool estimate_budget called",
        extra={"tool": "estimate_budget", "destination": destination, "days": days, "tier": tier},
    )
    safe_days = max(1, days)
    safe_travelers = max(1, travelers)
    normalized_tier = tier.strip().lower() if tier else "midrange"
    if normalized_tier not in _DAILY_BASELINES_USD:
        normalized_tier = "midrange"

    rates = _DAILY_BASELINES_USD[normalized_tier]
    # Lodging scales slightly sub-linearly for 2+ travelers sharing a room
    room_multiplier = 1.0 if safe_travelers == 1 else max(1.0, safe_travelers * 0.6)

    lodging_total = round(rates["lodging"] * safe_days * room_multiplier, 2)
    food_total = round(rates["food"] * safe_days * safe_travelers, 2)
    transit_total = round(rates["local_transit"] * safe_days * safe_travelers, 2)
    activities_total = round(rates["activities"] * safe_days * safe_travelers, 2)

    subtotal = round(lodging_total + food_total + transit_total + activities_total, 2)
    buffer_rate = max(0.0, min(contingency_pct, 0.30))
    contingency = round(subtotal * buffer_rate, 2)
    total = round(subtotal + contingency, 2)

    return {
        "destination": destination.strip(),
        "currency": "USD",
        "days": safe_days,
        "travelers": safe_travelers,
        "tier": normalized_tier,
        "note": "Approximate on-the-ground estimate excluding international/long-haul flights.",
        "breakdown": {
            "lodging": lodging_total,
            "food": food_total,
            "local_transit": transit_total,
            "activities": activities_total,
            "contingency": contingency,
        },
        "estimated_total_usd": total,
    }
