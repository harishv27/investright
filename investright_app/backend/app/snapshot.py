"""One place that turns a set of profile numbers into the dashboard snapshot.

The saved dashboard and the live "what if" preview both call this, so the two
can never disagree: every figure comes from the same deterministic functions.
"""

from app.analytics import calculate_financials
from app.capacity import adjust_risk_for_capacity, calculate_capacity
from app.recommendation import match_investment_category


def build_snapshot(
    income: float,
    expenses: float,
    savings: float,
    planned_investment: float,
    horizon_years: int,
    willingness_category: str | None = None,
) -> dict:
    financials = calculate_financials(income, expenses, planned_investment)
    capacity = calculate_capacity(income, expenses, savings, planned_investment)

    snapshot = {
        **financials,
        "income": income,
        "expenses": expenses,
        "savings": savings,
        "planned_investment": planned_investment,
        "horizon_years": horizon_years,
        "capacity_score": capacity["capacity_score"],
        "capacity_category": capacity["capacity_category"],
        "emergency_months": capacity["emergency_months"],
        "capacity_guidance": capacity["guidance"],
    }

    if willingness_category:
        decision, explanation = adjust_risk_for_capacity(willingness_category, capacity["capacity_category"])
        match = match_investment_category(decision, horizon_years)
        snapshot.update({
            "risk_category": willingness_category,
            "decision_risk_category": decision,
            "decision_risk_explanation": explanation,
            "recommended_category": match["recommended_category"],
            "recommendation_rationale": match["rationale"],
        })
    return snapshot
