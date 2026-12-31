"""Destination research tool."""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

_DESTINATION_KNOWLEDGE: dict[str, dict[str, object]] = {
    "kyoto": {
        "best_seasons": "March-May (cherry blossoms) and October-November (autumn foliage)",
        "ideal_duration_days": "3-5 days",
        "key_areas": ["Gion & Higashiyama", "Arashiyama", "Downtown Kawaramachi"],
        "transit_tip": "Use ICOCA/Suica IC cards on buses and subways; walk early morning in Higashiyama.",
        "highlights": ["Fushimi Inari Taisha", "Kiyomizu-dera", "Arashiyama Bamboo Grove", "Nishiki Market"],
    },
    "lisbon": {
        "best_seasons": "April-June and September-October (mild weather, fewer crowds)",
        "ideal_duration_days": "3-4 days",
        "key_areas": ["Baixa & Chiado", "Alfama", "Bairro Alto", "Belem"],
        "transit_tip": "Get a Navegante card for metro, trams, and ferries; wear grippy shoes for steep hills.",
        "highlights": ["Alfama viewpoints", "Tram 28 route", "Belem Tower & Pastéis", "Day trip to Sintra"],
    },
    "paris": {
        "best_seasons": "April-June and September-October",
        "ideal_duration_days": "4-5 days",
        "key_areas": ["Le Marais", "Saint-Germain-des-Pres", "Latin Quarter", "Montmartre"],
        "transit_tip": "Use the Metro with Navigo Easy / phone pass; pre-book major museums weeks ahead.",
        "highlights": ["Louvre & Musee d'Orsay", "Seine evening walk", "Le Marais cafes", "Sainte-Chapelle"],
    },
}


def research_destination(
    destination: str,
    travel_month: Optional[str] = None,
    interests: Optional[list[str]] = None,
) -> dict[str, object]:
    """Retrieve structured destination guidance for trip planning.

    Args:
        destination: City or region name (e.g., "Kyoto", "Lisbon").
        travel_month: Optional target month or season (e.g., "October").
        interests: Optional traveler interests (e.g., ["food", "history", "nature"]).

    Returns:
        A dictionary with seasonality, neighborhoods, transit tips, and highlights.
    """
    logger.info(
        "Tool research_destination called",
        extra={"tool": "research_destination", "destination": destination},
    )
    key = destination.strip().lower()
    known = _DESTINATION_KNOWLEDGE.get(key)

    if known is not None:
        return {
            "status": "found",
            "destination": destination.strip(),
            "requested_month": travel_month or "flexible",
            "requested_interests": interests or [],
            **known,
        }

    return {
        "status": "general_guidance",
        "destination": destination.strip(),
        "requested_month": travel_month or "flexible",
        "requested_interests": interests or [],
        "planning_checklist": [
            "Check peak vs. shoulder season weather and local holidays.",
            "Pick 1-2 central neighborhoods near major transit lines.",
            "Verify entry/visa requirements and reserve high-demand attractions early.",
        ],
    }
