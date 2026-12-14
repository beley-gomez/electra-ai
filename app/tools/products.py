import json

from langchain_core.tools import tool
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Product
from app.rag import keywords
from app.rag.embeddings import Embedder
from app.rag.retriever import search_products_semantic


def make_product_tools(db: Session, embedder: Embedder):
    @tool
    def search_products(query: str, max_price: float | None = None) -> str:
        """Busca productos del catálogo por nombre, categoría o descripción; entiende español e inglés
        y sinónimos (audífonos, auriculares, headphones). Úsala cuando el cliente pregunte por
        precios, disponibilidad o recomendaciones. `max_price` es opcional (precio máximo)."""
        like = f"%{query.strip()}%"
        rows = list(db.scalars(
            select(Product).where(
                Product.active, or_(Product.name.ilike(like), Product.category.ilike(like), Product.description.ilike(like))
            )
        ).all())
        try:
            seen = {p.id for p in rows}
            rows += [p for p in search_products_semantic(db, embedder, query) if p.id not in seen]
        except Exception:  # sin red o sin embeddings: queda la búsqueda por palabras
            if not rows:
                active = db.scalars(select(Product).where(Product.active)).all()
                hits = keywords.rank(query, active, lambda p: f"{p.name} {p.category}", lambda p: p.description)
                rows = [p for _, p in hits]
        if max_price is not None:
            rows = [p for p in rows if p.price <= max_price]
        if not rows:
            return "No se encontraron productos."
        return json.dumps(
            [{"id": p.id, "name": p.name, "category": p.category, "price": p.price, "in_stock": p.stock > 0} for p in rows[:5]],
            ensure_ascii=False,
        )

    return [search_products]
