"""Sin cuota de embeddings, las políticas y el catálogo deben seguir respondiendo."""
import httpx
import openai
import pytest

from app.models import KBDocument
from app.rag.embeddings import HashEmbedder
from app.rag.retriever import search
from app.tools.products import make_product_tools
from scripts.seed import needs_seed, seed


class NoQuota(HashEmbedder):
    def embed(self, texts):
        req = httpx.Request("POST", "https://x")
        raise openai.RateLimitError("429", response=httpx.Response(429, request=req), body=None)


@pytest.mark.parametrize("question, title", [
    ("¿Cuántos días tengo para devolver un producto?", "devoluciones"),
    ("¿Desde qué monto el envio es gratis?", "envíos"),
    ("¿La garantia cubre daños por agua?", "Garantía"),
    ("¿Puedo pagar con PayPal?", "pago"),
])
def test_policies_are_found_by_keywords(db, question, title):
    hits = search(db, NoQuota(), question)
    assert hits and title.lower() in hits[0]["title"].lower()


def test_unrelated_question_finds_nothing(db):
    assert search(db, NoQuota(), "¿Quién ganó el mundial?") == []


@pytest.mark.parametrize("query", ["camara web", "Quiero unos audifonos", "control para jugar"])
def test_products_are_found_without_accents(db, query):
    (tool,) = make_product_tools(db, NoQuota())
    assert "No se encontraron" not in tool.invoke({"query": query})


def test_unknown_product_is_still_not_found(db):
    (tool,) = make_product_tools(db, NoQuota())
    assert "No se encontraron" in tool.invoke({"query": "refrigeradores"})


def test_fresh_install_without_quota_keeps_the_policies(db):
    db.query(KBDocument).delete()
    db.commit()
    seed(db, NoQuota())
    assert db.query(KBDocument).count() == 4
    assert search(db, NoQuota(), "¿Cómo devuelvo algo?")[0]["title"].startswith("Devoluciones")
    assert needs_seed(db, NoQuota())  # al volver la cuota, el seed los indexa
    seed(db, HashEmbedder())
    assert db.query(KBDocument).count() == 4 and not needs_seed(db, HashEmbedder())
