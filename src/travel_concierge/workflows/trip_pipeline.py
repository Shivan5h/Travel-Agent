"""Parallel Fan-Out + Structured Output + Evaluator-Optimizer trip workflow."""

import asyncio
import json
import logging
from typing import Optional

from google import genai
from google.genai import types

from travel_concierge.config import Settings
from travel_concierge.storage import get_document_store
from travel_concierge.tools.budget import estimate_budget
from travel_concierge.tools.itinerary import create_itinerary
from travel_concierge.tools.research import research_destination
from travel_concierge.tools.web_search import search_web_travel
from travel_concierge.workflows.schemas import EvaluationResult, StructuredTripPlan

logger = logging.getLogger(__name__)


def evaluate_trip_plan(
    plan: StructuredTripPlan,
    expected_days: int,
    max_budget_usd: Optional[float] = None,
) -> EvaluationResult:
    """Evaluator: verify schedule completeness and optional budget constraint."""
    issues: list[str] = []
    suggestions: list[str] = []

    schedule_ok = len(plan.itinerary) == expected_days
    if not schedule_ok:
        issues.append(
            f"Itinerary has {len(plan.itinerary)} days, expected {expected_days}."
        )
        suggestions.append(f"Adjust itinerary to exactly {expected_days} days.")

    for day in plan.itinerary:
        if not (day.morning.strip() and day.afternoon.strip() and day.evening.strip()):
            schedule_ok = False
            issues.append(f"Day {day.day} has an empty morning/afternoon/evening slot.")
            suggestions.append(f"Fill all 3 time slots for Day {day.day}.")

    budget_ok = True
    if max_budget_usd is not None and plan.budget.total_usd > max_budget_usd:
        budget_ok = False
        issues.append(
            f"Estimated total (${plan.budget.total_usd:.2f}) exceeds max budget (${max_budget_usd:.2f})."
        )
        suggestions.append(
            "Reduce lodging/activity costs or shift to a lower tier to fit max_budget_usd."
        )

    return EvaluationResult(
        passed=schedule_ok and budget_ok,
        budget_ok=budget_ok,
        schedule_ok=schedule_ok,
        issues=issues,
        suggestions=suggestions,
    )


async def run_structured_trip_workflow(
    settings: Settings,
    destination: str,
    days: int = 3,
    travelers: int = 1,
    tier: str = "midrange",
    travel_month: Optional[str] = None,
    interests: Optional[list[str]] = None,
    max_budget_usd: Optional[float] = None,
    user_id: str = "anonymous",
) -> StructuredTripPlan:
    """Execute Parallel Fan-Out -> Structured Synthesis -> Evaluator-Optimizer."""
    safe_days = max(1, min(days, 14))
    store = get_document_store(settings)

    # 1. Parallel Fan-Out: gather destination, itinerary, budget, RAG, and live web info concurrently
    logger.info("Starting parallel fan-out", extra={"destination": destination, "days": safe_days})
    advisory_query = (
        f"{destination} latest travel advisory weather visa {travel_month or ''}".strip()
    )
    research_res, itinerary_res, budget_res, web_res, rag_res = await asyncio.gather(
        asyncio.to_thread(research_destination, destination, travel_month, interests),
        asyncio.to_thread(create_itinerary, destination, safe_days, "balanced", interests),
        asyncio.to_thread(estimate_budget, destination, safe_days, travelers, tier),
        asyncio.to_thread(search_web_travel, advisory_query, 3),
        asyncio.to_thread(store.search, destination, 3, user_id),
    )

    context_payload = {
        "request": {
            "destination": destination,
            "days": safe_days,
            "travelers": travelers,
            "tier": tier,
            "travel_month": travel_month or "flexible",
            "interests": interests or [],
            "max_budget_usd": max_budget_usd,
        },
        "research": research_res,
        "itinerary_skeleton": itinerary_res,
        "budget_estimate": budget_res,
        "live_web": web_res,
        "saved_docs": [
            {"title": d.title, "excerpt": d.excerpt} for d in rag_res
        ],
    }

    # 2. Structured Output synthesis via Gemini JSON schema
    client = genai.Client()
    synthesis_prompt = (
        "Synthesize a complete, realistic travel plan using ONLY the grounded context below. "
        f"Ensure exactly {safe_days} days in `itinerary` and populate `budget` accurately.\n\n"
        f"Context:\n{json.dumps(context_payload, default=str)}"
    )
    response = await client.aio.models.generate_content(
        model=settings.gemini_model,
        contents=synthesis_prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=StructuredTripPlan,
        ),
    )
    plan = StructuredTripPlan.model_validate_json(response.text)

    # 3. Evaluator-Optimizer: verify constraints and run at most 1 repair pass if needed
    evaluation = evaluate_trip_plan(plan, expected_days=safe_days, max_budget_usd=max_budget_usd)
    if not evaluation.passed:
        logger.info("Evaluator flagged issues; running optimizer pass", extra={"issues": evaluation.issues})
        repair_prompt = (
            "Fix the following issues in this trip plan while keeping all other details grounded:\n"
            f"Issues: {evaluation.issues}\n"
            f"Suggestions: {evaluation.suggestions}\n\n"
            f"Current Plan JSON:\n{plan.model_dump_json()}"
        )
        repaired_resp = await client.aio.models.generate_content(
            model=settings.gemini_model,
            contents=repair_prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=StructuredTripPlan,
            ),
        )
        plan = StructuredTripPlan.model_validate_json(repaired_resp.text)
        evaluation = evaluate_trip_plan(plan, expected_days=safe_days, max_budget_usd=max_budget_usd)

    plan.evaluation = evaluation
    return plan
