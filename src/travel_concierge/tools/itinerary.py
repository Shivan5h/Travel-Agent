"""Itinerary creation tool."""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


def create_itinerary(
    destination: str,
    days: int,
    pace: str = "balanced",
    interests: Optional[list[str]] = None,
) -> dict[str, object]:
    """Build a structured day-by-day itinerary skeleton for a trip.

    Args:
        destination: Target city or region.
        days: Number of days for the trip (clamped between 1 and 14 for v1).
        pace: Travel pace — "relaxed", "balanced", or "packed".
        interests: Optional focus areas (e.g., ["culture", "food", "outdoors"]).

    Returns:
        A structured itinerary outline with morning, afternoon, and evening slots per day.
    """
    logger.info(
        "Tool create_itinerary called",
        extra={"tool": "create_itinerary", "destination": destination, "days": days},
    )
    clamped_days = max(1, min(days, 14))
    normalized_pace = pace.strip().lower() if pace else "balanced"
    if normalized_pace not in {"relaxed", "balanced", "packed"}:
        normalized_pace = "balanced"

    focus = interests or ["local highlights", "food", "neighborhood walks"]
    blocks_per_day = {"relaxed": 2, "balanced": 3, "packed": 4}[normalized_pace]

    schedule: list[dict[str, object]] = []
    for day_num in range(1, clamped_days + 1):
        if day_num == 1:
            theme = f"Arrival & orientation walk in {destination.strip()}"
        elif day_num == clamped_days:
            theme = f"Final favorite spots, souvenirs & departure from {destination.strip()}"
        else:
            theme = f"Explore {focus[(day_num - 2) % len(focus)]} in {destination.strip()}"

        schedule.append(
            {
                "day": day_num,
                "theme": theme,
                "activity_slots": blocks_per_day,
                "structure": {
                    "morning": "Primary landmark or outdoor walk (arrive early to beat crowds)",
                    "afternoon": "Neighborhood exploration, museum, or local market",
                    "evening": "Dinner in a walkable dining district and relaxed evening stroll",
                },
            }
        )

    return {
        "destination": destination.strip(),
        "days": clamped_days,
        "pace": normalized_pace,
        "interests": focus,
        "schedule": schedule,
    }
