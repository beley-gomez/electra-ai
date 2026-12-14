import httpx
import openai

from app.config import Settings
from app.models import KBDocument, Product
from app.rag.embeddings import HashEmbedder
from scripts.seed import needs_seed, seed


def test_hosted_database_urls_use_the_installed_driver(monkeypatch):
    for url in ("postgres://u:p@h/db", "postgresql://u:p@h/db"):
        monkeypatch.setenv("DATABASE_URL", url)
        assert Settings(_env_file=None).database_url == "postgresql+psycopg://u:p@h/db"


def test_seed_survives_an_exhausted_quota(db):
    class NoQuota(HashEmbedder):
        name = "sin-cuota"

        def embed(self, texts):
            req = httpx.Request("POST", "https://x")
            raise openai.RateLimitError("429", response=httpx.Response(429, request=req), body=None)

    before = db.query(KBDocument).count()
    seed(db, NoQuota())  # no lanza
    assert db.query(KBDocument).count() == before and db.query(Product).count() == 5
    assert needs_seed(db, NoQuota()) and not needs_seed(db, HashEmbedder())
