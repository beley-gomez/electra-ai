import json
import re
from collections.abc import Iterator

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.errors import GraphRecursionError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.memory.store import load_history, save_message
from app.models import User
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


def stream_chat(
    db: Session, user: User, thread_id: str, text: str, llm, embedder: Embedder, tokens: bool = True
) -> Iterator[dict]:
    """Ejecuta el agente y emite eventos: `token`, `tool`, `reset` y, al final, `done`."""
    history = load_history(db, user.id, thread_id, get_settings().history_window)
    save_message(db, user.id, thread_id, "user", text)
    graph = build_graph(llm, build_tools(db, user.id, embedder, thread_id))
    events: list[dict] = []
    reply = ""
    modes = ["updates", "messages"] if tokens else ["updates"]
    try:
        stream = graph.stream({"messages": [*history, HumanMessage(text)]}, {"recursion_limit": 10}, stream_mode=modes)
        for mode, data in stream:
            if mode == "messages":
                chunk, meta = data
                if meta.get("langgraph_node") == "agent" and isinstance(chunk, AIMessage) and chunk.content:
                    yield {"type": "token", "text": str(chunk.content)}
                continue
            for update in data.values():
                for m in (update or {}).get("messages", []):
                    if isinstance(m, ToolMessage):
                        events.append(_event(m.name, str(m.content)))
                        yield {"type": "tool", **events[-1]}
                    elif isinstance(m, AIMessage) and m.tool_calls:
                        yield {"type": "reset"}  # lo escrito antes de usar herramientas no es la respuesta
                    elif isinstance(m, AIMessage) and m.content:
                        reply = str(m.content)
    except GraphRecursionError:
        events = []
    msg = save_message(db, user.id, thread_id, "assistant", reply or FALLBACK, events or None)
    yield {"type": "done", "reply": msg.content, "message_id": msg.id, "thread_id": thread_id, "tools": events}


def run_chat(db: Session, user: User, thread_id: str, text: str, llm, embedder: Embedder) -> dict:
    """Igual que `stream_chat`, devolviendo solo el resultado final."""
    *_, done = stream_chat(db, user, thread_id, text, llm, embedder, tokens=False)
    return done
