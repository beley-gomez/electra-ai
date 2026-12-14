import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app, llm_dependency
from app.rag.embeddings import HashEmbedder, get_embedder
from app.ratelimit import limiter
from scripts.seed import seed


class ScriptedChat(BaseChatModel):
    """LLM falso: devuelve respuestas guionizadas y registra lo que recibe."""

    script: list[AIMessage]
    _i: int = PrivateAttr(default=0)
    _seen: list = PrivateAttr(default_factory=list)

    @property
    def seen(self):
        return self._seen

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self._seen.append(list(messages))
        msg = self.script[min(self._i, len(self.script) - 1)]
        self._i += 1
        return ChatResult(generations=[ChatGeneration(message=msg)])


def tool_call(name: str, args: dict, id_: str = "c1") -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": id_}])


@pytest.fixture(autouse=True)
def _reset_limits():
    limiter.reset()


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as s:
        seed(s, HashEmbedder())
        yield s


@pytest.fixture
def llm_holder():
    return {"llm": ScriptedChat(script=[AIMessage("ok")])}


@pytest.fixture
def client(db, llm_holder):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[llm_dependency] = lambda: llm_holder["llm"]
    app.dependency_overrides[get_embedder] = lambda: HashEmbedder()
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def auth(client):
    def _login(email="demo@electra.ai", password="demo12345"):
        r = client.post("/auth/login", json={"email": email, "password": password})
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return _login
