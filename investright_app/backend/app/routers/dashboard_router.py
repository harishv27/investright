from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app import models, schemas, auth
from app.snapshot import build_snapshot

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("", response_model=schemas.DashboardResponse)
def get_dashboard(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    profile = db.query(models.FinancialProfile).filter(
        models.FinancialProfile.user_id == current_user.id
    ).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Complete your financial profile first")

    latest_risk = (
        db.query(models.RiskAssessment)
        .filter(models.RiskAssessment.user_id == current_user.id)
        .order_by(models.RiskAssessment.created_at.desc())
        .first()
    )

    snapshot = build_snapshot(
        profile.income, profile.expenses, profile.savings, profile.planned_investment,
        profile.horizon_years, latest_risk.risk_category if latest_risk else None,
    )
    response = schemas.DashboardResponse(
        **snapshot,
        evidence_count=db.query(models.FinancialEvidence).filter(
            models.FinancialEvidence.user_id == current_user.id,
            models.FinancialEvidence.confirmed == 1,
        ).count(),
    )

    if latest_risk:
        response.risk_score = latest_risk.score
        response.risk_max_score = len(latest_risk.responses) * 5

        latest_recommendation = (
            db.query(models.Recommendation)
            .filter(models.Recommendation.user_id == current_user.id)
            .order_by(models.Recommendation.created_at.desc())
            .first()
        )
        if not latest_recommendation or (
            latest_recommendation.category != snapshot["recommended_category"]
            or latest_recommendation.rationale != snapshot["recommendation_rationale"]
        ):
            db.add(models.Recommendation(
                user_id=current_user.id,
                category=snapshot["recommended_category"],
                rationale=snapshot["recommendation_rationale"],
            ))
            db.commit()

    history = (
        db.query(models.Recommendation)
        .filter(models.Recommendation.user_id == current_user.id)
        .order_by(models.Recommendation.created_at.desc())
        .limit(10)
        .all()
    )
    response.recommendation_history = [
        {"category": item.category, "rationale": item.rationale, "created_at": item.created_at.isoformat()}
        for item in history
    ]

    return response


@router.post("/preview", response_model=schemas.DashboardResponse)
def preview_dashboard(
    payload: schemas.DashboardPreviewRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    """Recalculate the snapshot for hypothetical numbers. Nothing is saved."""
    latest_risk = (
        db.query(models.RiskAssessment)
        .filter(models.RiskAssessment.user_id == current_user.id)
        .order_by(models.RiskAssessment.created_at.desc())
        .first()
    )
    snapshot = build_snapshot(
        payload.income, payload.expenses, payload.savings, payload.planned_investment,
        payload.horizon_years, latest_risk.risk_category if latest_risk else None,
    )
    response = schemas.DashboardResponse(**snapshot)
    if latest_risk:
        response.risk_score = latest_risk.score
        response.risk_max_score = len(latest_risk.responses) * 5
    return response
