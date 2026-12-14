from langchain_core.tools import tool
from sqlalchemy.orm import Session

from app.rag.embeddings import Embedder
from app.rag.retriever import search


def make_knowledge_tool(db: Session, embedder: Embedder):
    @tool
    def search_knowledge_base(question: str) -> str:
        """Busca en las políticas de la tienda (envíos, devoluciones, garantía, pagos).
        Úsala para cualquier pregunta sobre políticas; no inventes políticas."""
        hits = search(db, embedder, question)
        if not hits:
            return "No hay información en la base de conocimiento sobre eso."
        return "\n\n".join(f"[{h['title']}]\n{h['content']}" for h in hits)

    return search_knowledge_base
