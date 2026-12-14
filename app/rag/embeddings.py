import re
import zlib
from typing import Protocol

import numpy as np
from openai import OpenAI

from app.config import get_settings


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OpenRouterEmbedder:
    def __init__(self, api_key: str, base_url: str, model: str):
        self._client = OpenAI(api_key=api_key, base_url=base_url)
        self._model = model
        self.name = f"openrouter:{model}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        res = self._client.embeddings.create(model=self._model, input=texts)
        return [d.embedding for d in res.data]


class HashEmbedder:
    """Embedder determinista sin red (bolsa de palabras hasheada). Sirve para
    tests y para desarrollar sin API key; no es semántico."""

    DIM = 256
    name = "hash-256"

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            v = np.zeros(self.DIM)
            for w in re.findall(r"\w+", t.lower()):
                v[zlib.crc32(w.encode()) % self.DIM] += 1.0
            n = np.linalg.norm(v)
            out.append((v / n if n else v).tolist())
        return out


def get_embedder() -> Embedder:
    s = get_settings()
    if s.openrouter_api_key:
        return OpenRouterEmbedder(s.openrouter_api_key, s.openrouter_base_url, s.embedding_model)
    return HashEmbedder()
