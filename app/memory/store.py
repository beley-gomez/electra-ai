from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ChatMessage


def load_history(db: Session, user_id: int, thread_id: str, limit: int) -> list[BaseMessage]:
    rows = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.user_id == user_id, ChatMessage.thread_id == thread_id)
        .order_by(ChatMessage.id.desc())
        .limit(limit)
    ).all()
    cls = {"user": HumanMessage, "assistant": AIMessage}
    return [cls[r.role](content=r.content) for r in reversed(rows)]


def list_messages(db: Session, user_id: int, thread_id: str, limit: int) -> list[ChatMessage]:
    rows = db.scalars(
        select(ChatMessage)
        .where(ChatMessage.user_id == user_id, ChatMessage.thread_id == thread_id)
        .order_by(ChatMessage.id.desc())
        .limit(limit)
    ).all()
    return list(reversed(rows))


def save_message(
    db: Session, user_id: int, thread_id: str, role: str, content: str, events: list | None = None
) -> ChatMessage:
    m = ChatMessage(user_id=user_id, thread_id=thread_id, role=role, content=content, events=events)
    db.add(m)
    db.commit()
    return m
