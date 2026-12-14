import json

from langchain_core.messages import AIMessage

from tests.conftest import ScriptedChat, tool_call


def stream(client, headers, message="¿mi pedido 5359139619113?"):
    r = client.post("/chat/stream", json={"message": message}, headers=headers)
    return r, [json.loads(line) for line in r.text.splitlines()]


def test_stream_emits_tool_then_text_then_done(client, auth, llm_holder):
    llm_holder["llm"] = ScriptedChat(script=[
        tool_call("get_order_status", {"order_ref": "5359139619113"}), AIMessage("Está en preparación.")])
    headers = auth()
    r, events = stream(client, headers)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-ndjson")
    kinds = [e["type"] for e in events]
    assert kinds.index("tool") < kinds.index("token") < kinds.index("done") == len(kinds) - 1
    assert "".join(e["text"] for e in events if e["type"] == "token") == events[-1]["reply"] == "Está en preparación."
    hist = client.get("/chat/history", headers=headers).json()
    assert hist[-1]["content"] == "Está en preparación." and hist[-1]["tools"][0]["tool"] == "get_order_status"


def test_stream_reports_provider_errors_as_an_event(client, auth, llm_holder):
    import httpx
    import openai

    class Boom(ScriptedChat):
        def _generate(self, *a, **k):
            req = httpx.Request("POST", "https://x")
            raise openai.RateLimitError("429", response=httpx.Response(429, request=req), body=None)

    llm_holder["llm"] = Boom(script=[AIMessage("x")])
    _, events = stream(client, auth())
    assert events[-1]["type"] == "error" and "límite" in events[-1]["detail"]


def test_stream_requires_session(client):
    assert client.post("/chat/stream", json={"message": "hola"}).status_code == 401
