from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from backend.app.core.database import get_db
from backend.app.models.entities import AdminUser
from backend.app.api.deps import require_email_privilege
from backend.app.schemas.crm_segments import AIGenerateEmailRequest, AIGenerateEmailResponse
from backend.app.services.ai_content_service import generate_grounded_email_draft

router = APIRouter(prefix="/ai", tags=["AI Content Generation"])


@router.post("/generate-email", response_model=AIGenerateEmailResponse)
def generate_email_content(
    payload: AIGenerateEmailRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_email_privilege),
):
    """Generate CRM-grounded email copy using backend AI service (never exposes keys to frontend)."""
    if payload.mode == "prospect" and payload.prospect_id is None:
        raise HTTPException(status_code=400, detail="prospect_id is required when mode is 'prospect'")
    if payload.mode == "event" and payload.event_id is None:
        raise HTTPException(status_code=400, detail="event_id is required when mode is 'event'")

    return generate_grounded_email_draft(
        db=db,
        mode=payload.mode,
        objective=payload.objective,
        campaign_name=payload.campaign_name,
        key_points=payload.key_points,
        tone=payload.tone or "professional",
        cta_text=payload.cta_text,
        prospect_id=payload.prospect_id,
        event_id=payload.event_id,
    )
