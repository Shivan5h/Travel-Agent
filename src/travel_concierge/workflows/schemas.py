"""Pydantic schemas for Structured Output trip planning."""

from typing import Optional

from pydantic import BaseModel, Field


class BudgetBreakdown(BaseModel):
    """Structured trip cost breakdown."""

    lodging_usd: float = Field(ge=0)
    food_usd: float = Field(ge=0)
    local_transit_usd: float = Field(ge=0)
    activities_usd: float = Field(ge=0)
    contingency_usd: float = Field(ge=0)
    total_usd: float = Field(ge=0)
    currency_note: str = Field(default="Approximate USD estimate excluding long-haul flights.")


class DayPlan(BaseModel):
    """Single day in a structured itinerary."""

    day: int = Field(ge=1)
    theme: str
    morning: str
    afternoon: str
    evening: str


class EvaluationResult(BaseModel):
    """Output of the Evaluator-Optimizer quality gate."""

    passed: bool
    budget_ok: bool
    schedule_ok: bool
    issues: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)


class StructuredTripPlan(BaseModel):
    """Validated structured trip plan returned by the workflow."""

    destination: str
    days: int = Field(ge=1, le=14)
    travelers: int = Field(ge=1)
    tier: str
    overview: str
    highlights: list[str] = Field(default_factory=list)
    itinerary: list[DayPlan] = Field(default_factory=list)
    budget: BudgetBreakdown
    live_advisories: list[str] = Field(default_factory=list)
    evaluation: Optional[EvaluationResult] = None
