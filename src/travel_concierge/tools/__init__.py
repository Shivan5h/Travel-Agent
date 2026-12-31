"""Google ADK FunctionTool registrations for Travel Concierge."""

from google.adk.tools import FunctionTool

from travel_concierge.tools.budget import estimate_budget
from travel_concierge.tools.documents import search_documents
from travel_concierge.tools.itinerary import create_itinerary
from travel_concierge.tools.research import research_destination
from travel_concierge.tools.web_search import search_web_travel

research_destination_tool = FunctionTool(research_destination)
create_itinerary_tool = FunctionTool(create_itinerary)
estimate_budget_tool = FunctionTool(estimate_budget)
search_documents_tool = FunctionTool(search_documents)
search_web_travel_tool = FunctionTool(search_web_travel)

ALL_TOOLS: list[FunctionTool] = [
    research_destination_tool,
    create_itinerary_tool,
    estimate_budget_tool,
    search_documents_tool,
    search_web_travel_tool,
]

__all__ = [
    "ALL_TOOLS",
    "create_itinerary_tool",
    "estimate_budget_tool",
    "research_destination_tool",
    "search_documents_tool",
    "search_web_travel_tool",
]
