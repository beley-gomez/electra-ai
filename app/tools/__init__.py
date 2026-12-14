from langchain_core.tools import BaseTool
from sqlalchemy.orm import Session

from app.rag.embeddings import Embedder
from app.tools.handoff import make_handoff_tools
from app.tools.knowledge import make_knowledge_tool
from app.tools.orders import make_order_tools
from app.tools.products import make_product_tools


def build_tools(db: Session, user_id: int, embedder: Embedder, thread_id: str = "default") -> list[BaseTool]:
    """Las herramientas se crean por petición y quedan atadas al usuario
    autenticado: el LLM nunca decide de quién son los pedidos que consulta."""
    return [
        *make_product_tools(db, embedder),
        *make_order_tools(db, user_id),
        make_knowledge_tool(db, embedder),
        *make_handoff_tools(db, user_id, thread_id),
    ]
