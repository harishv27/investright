import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db
from app import models, schemas, auth
from app.agent import run_agent, stream_agent
from app.retrieval import retrieve_user_context

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.get("/conversations", response_model=list[schemas.ConversationResponse])
def get_conversations(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    return (
        db.query(models.Conversation)
        .filter(models.Conversation.user_id == current_user.id)
        .order_by(models.Conversation.created_at.asc())
        .limit(50)
        .all()
    )


def _latest(db: Session, model, user_id: int):
    return (
        db.query(model)
        .filter(model.user_id == user_id)
        .order_by(model.created_at.desc())
        .first()
    )


def _prepare_agent_call(db: Session, user: models.User, payload: schemas.AgentQueryRequest):
    """Gather the profile facts, retrieved memories and recent turns for one question."""
    profile = db.query(models.FinancialProfile).filter(models.FinancialProfile.user_id == user.id).first()
    context, retrieval_sources = retrieve_user_context(
        db, user.id, payload.message, profile,
        _latest(db, models.RiskAssessment, user.id),
        _latest(db, models.Recommendation, user.id),
        mode=payload.retrieval_mode or "lexical_rag",
    )
    context["user_identity"] = {"full_name": user.full_name, "age": user.age}

    recent = (
        db.query(models.Conversation)
        .filter(models.Conversation.user_id == user.id)
        .order_by(models.Conversation.created_at.desc())
        .limit(6)
        .all()
    )
    history = []
    for turn in reversed(recent):
        history.append({"role": "user", "content": turn.query})
        history.append({"role": "assistant", "content": turn.response})
    return context, retrieval_sources, history


def _save_conversation(user_id: int, message: str, answer: str, tool_trace: list) -> None:
    with SessionLocal() as session:
        session.add(models.Conversation(
            user_id=user_id, query=message, response=answer, tool_trace=tool_trace,
        ))
        session.commit()


@router.post("/query", response_model=schemas.AgentQueryResponse)
def agent_query(
    payload: schemas.AgentQueryRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    context, sources, history = _prepare_agent_call(db, current_user, payload)
    result = run_agent(
        payload.message, context, conversation_history=history,
        retrieval_sources=sources, tone=payload.tone,
    )
    _save_conversation(current_user.id, payload.message, result["answer"], result["tool_trace"])
    return result


def _sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/stream")
def agent_stream(
    payload: schemas.AgentQueryRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_current_user),
):
    """Server-sent events version of /query.

    The client sees which sources were retrieved, which tools ran and the answer
    as it is written. The turn is saved to the conversation history once it ends.
    """
    context, sources, history = _prepare_agent_call(db, current_user, payload)
    user_id, message = current_user.id, payload.message

    def events():
        for item in stream_agent(
            message, context, conversation_history=history,
            retrieval_sources=sources, tone=payload.tone,
        ):
            if item["event"] == "done" and settings.groq_api_key:
                done = item["data"]
                _save_conversation(user_id, message, done["answer"], done["tool_trace"])
            yield _sse(item["event"], item["data"])

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
