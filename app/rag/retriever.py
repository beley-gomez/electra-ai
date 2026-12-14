import numpy as np
import openai
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import KBDocument, Product, ProductEmbedding
from app.rag import keywords
from app.rag.embeddings import Embedder


def _cosine(m: np.ndarray, q: np.ndarray) -> np.ndarray:
    denom = np.linalg.norm(m, axis=1) * (np.linalg.norm(q) or 1.0)
    return (m @ q) / np.where(denom == 0, 1.0, denom)


def ingest(db: Session, embedder: Embedder, docs: list[dict]) -> int:
    """Reemplaza la base de conocimiento por `docs` ({title, content}) indexados con `embedder`."""
    vectors = embedder.embed([f"{d['title']}\n{d['content']}" for d in docs])
    db.query(KBDocument).delete()  # se borra tras calcular vectores: si fallan, no se pierde nada
    for d, v in zip(docs, vectors, strict=True):
        db.add(KBDocument(title=d["title"], content=d["content"], embedder=embedder.name, embedding=v))
    db.commit()
    return len(docs)


def search(db: Session, embedder: Embedder, query: str, k: int = 3, min_score: float = 0.05) -> list[dict]:
    """Similitud coseno en numpy. Suficiente para una KB de cientos de
    fragmentos; con más volumen se migra a pgvector."""
    rows = db.scalars(select(KBDocument).where(KBDocument.embedder == embedder.name)).all()
    vector = None
    if rows:
        try:
            vector = embedder.embed([query])[0]
        except openai.OpenAIError:  # sin cuota o sin red
            pass
    if vector is None:  # por palabras; también cuando aún no se han podido indexar
        pool = rows or list({r.title: r for r in db.scalars(select(KBDocument).order_by(KBDocument.id))}.values())
        hits = keywords.rank(query, pool, lambda r: r.title, lambda r: r.content, k)
        return [{"title": r.title, "content": r.content, "score": float(s)} for s, r in hits]
    scores = _cosine(np.array([r.embedding for r in rows]), np.array(vector))
    ranked = sorted(zip(scores, rows, strict=True), key=lambda x: -x[0])[:k]
    return [{"title": r.title, "content": r.content, "score": float(s)} for s, r in ranked if s >= min_score]


def index_products(db: Session, embedder: Embedder) -> int:
    prods = db.scalars(select(Product)).all()
    db.query(ProductEmbedding).filter(ProductEmbedding.embedder == embedder.name).delete()
    if prods:
        vectors = embedder.embed([f"{p.name}. {p.category}. {p.description}" for p in prods])
        for p, v in zip(prods, vectors, strict=True):
            db.add(ProductEmbedding(product_id=p.id, embedder=embedder.name, embedding=v))
    db.commit()
    return len(prods)


def search_products_semantic(db: Session, embedder: Embedder, query: str, k: int = 3, min_score: float = 0.24) -> list[Product]:
    """Encuentra productos por significado: 'algo para escuchar música' -> 'Audífonos inalámbricos'."""
    rows = db.execute(
        select(ProductEmbedding, Product)
        .join(Product, Product.id == ProductEmbedding.product_id)
        .where(ProductEmbedding.embedder == embedder.name, Product.active)
    ).all()
    if not rows:
        return []
    scores = _cosine(np.array([e.embedding for e, _ in rows]), np.array(embedder.embed([query])[0]))
    ranked = sorted(zip(scores, rows, strict=True), key=lambda x: -x[0])[:k]
    return [p for s, (_, p) in ranked if s >= min_score]


def index_product(db: Session, embedder: Embedder, p: Product) -> bool:
    """Re-indexa un producto. Devuelve False si el servicio de embeddings falla
    (el producto sigue siendo localizable por texto)."""
    db.query(ProductEmbedding).filter(ProductEmbedding.product_id == p.id).delete()
    db.commit()
    try:
        vector = embedder.embed([f"{p.name}. {p.category}. {p.description}"])[0]
    except Exception:
        return False
    db.add(ProductEmbedding(product_id=p.id, embedder=embedder.name, embedding=vector))
    db.commit()
    return True


def current_kb(db: Session, embedder: Embedder, defaults: list[dict]) -> list[dict]:
    """Documentos vigentes (respeta lo editado en el panel); `defaults` solo si no hay ninguno.
    Los de otro embedder solo cuentan si el actual aún no tiene (cambio de modelo)."""
    rows = db.scalars(select(KBDocument).where(KBDocument.embedder == embedder.name).order_by(KBDocument.id)).all()
    rows = rows or db.scalars(select(KBDocument).order_by(KBDocument.id)).all()
    return list({r.title: {"title": r.title, "content": r.content} for r in rows}.values()) or defaults
