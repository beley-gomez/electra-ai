import json
import re

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.errors import GraphRecursionError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.memory.store import load_history, save_message
from app.models import ChatMessage, User
from app.rag.embeddings import Embedder
from app.tools import build_tools
from app.agents.graph import build_graph

FALLBACK = "Lo siento, no pude completar tu consulta. ¿Quieres que te comunique con un agente humano?"


def _event(name: str, content: str) -> dict:
    """Resultado de herramienta en forma estructurada para que la UI lo muestre."""
    if name == "search_knowledge_base":
        return {"tool": name, "data": {"sources": re.findall(r"^\[(.+)\]$", content, re.M)}}
    try:
        return {"tool": name, "data": json.loads(content)}
    except ValueError:
        return {"tool": name, "data": None, "text": content}


def run_chat(db: Session, user: User, thread_id: str, text: str, llm, embedder: Embedder) -> tuple[ChatMessage, list[dict]]:
    history = load_history(db, user.id, thread_id, get_settings().history_window)
    save_message(db, user.id, thread_id, "user", text)
    graph = build_graph(llm, build_tools(db, user.id, embedder, thread_id))
    events: list[dict] = []
    try:
        result = graph.invoke({"messages": [*history, HumanMessage(text)]}, {"recursion_limit": 10})
        new = result["messages"][len(history) + 1 :]
        events = [_event(m.name, str(m.content)) for m in new if isinstance(m, ToolMessage)]
        last = next((m for m in reversed(result["messages"]) if isinstance(m, AIMessage) and m.content), None)
        reply = last.content if last else FALLBACK
    except GraphRecursionError:
        reply = FALLBACK
    return save_message(db, user.id, thread_id, "assistant", str(reply), events or None), events
