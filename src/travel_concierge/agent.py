"""Travel Concierge LlmAgent definition."""

from typing import Optional

from google.adk.agents import LlmAgent

from travel_concierge.config import Settings, get_settings
from travel_concierge.prompts import TRAVEL_CONCIERGE_INSTRUCTION
from travel_concierge.tools import ALL_TOOLS


def create_travel_concierge_agent(settings: Optional[Settings] = None) -> LlmAgent:
    """Build and return the single Travel Concierge LlmAgent."""
    cfg = settings or get_settings()
    return LlmAgent(
        name="travel_concierge",
        model=cfg.gemini_model,
        description=(
            "Travel Concierge: helps users research destinations, build itineraries, "
            "estimate trip budgets, and answer grounded travel questions."
        ),
        instruction=TRAVEL_CONCIERGE_INSTRUCTION,
        tools=list(ALL_TOOLS),
    )


# Exposed for `adk web` / `adk run` CLI discovery
root_agent = create_travel_concierge_agent()
