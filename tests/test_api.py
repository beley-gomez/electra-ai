from langchain_core.messages import AIMessage, ToolMessage

from tests.conftest import ScriptedChat, tool_call


def test_register_login_and_me(client):
    r = client.post("/auth/register", json={"email": "Ana@x.com", "name": "Ana", "password": "supersecret"})
    assert r.status_code == 201
    assert client.post("/auth/register", json={"email": "ana@x.com", "name": "A", "password": "supersecret"}).status_code == 409
    token = client.post("/auth/login", json={"email": "ana@x.com", "password": "supersecret"}).json()["access_token"]
    me = client.get("/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["email"] == "ana@x.com"


def test_bad_credentials_and_missing_token(client):
    assert client.post("/auth/login", json={"email": "demo@electra.ai", "password": "mala-clave"}).status_code == 401
    assert client.get("/me").status_code == 401
    assert client.post("/chat", json={"message": "hola"}).status_code == 401
    assert client.get("/me", headers={"Authorization": "Bearer basura"}).status_code == 401


def test_chat_order_status_uses_tool(client, auth, llm_holder):
    llm = ScriptedChat(script=[
        tool_call("get_order_status", {"order_ref": "5359139619113"}),
        AIMessage("Tu pedido está en preparación y llegará el viernes."),
    ])
    llm_holder["llm"] = llm
    r = client.post("/chat", json={"message": "¿Dónde está mi pedido 5359139619113?"}, headers=auth())
    assert r.status_code == 200
    assert "viernes" in r.json()["reply"]
    ev = r.json()["tools"][0]
    assert ev["tool"] == "get_order_status" and ev["data"]["status"] == "Preparing for Shipment"
    tool_msgs = [m for m in llm.seen[-1] if isinstance(m, ToolMessage)]
    assert "Preparing for Shipment" in tool_msgs[0].content


def test_order_isolation_between_users(client, auth, llm_holder):
    client.post("/auth/register", json={"email": "otro@x.com", "name": "Otro", "password": "supersecret"})
    llm = ScriptedChat(script=[tool_call("get_order_status", {"order_ref": "5359139619113"}), AIMessage("no")])
    llm_holder["llm"] = llm
    client.post("/chat", json={"message": "mi pedido"}, headers=auth("otro@x.com", "supersecret"))
    tool_msgs = [m for m in llm.seen[-1] if isinstance(m, ToolMessage)]
    assert "No se encontró" in tool_msgs[0].content
    assert "Preparing" not in tool_msgs[0].content


def test_rag_tool_returns_policy(client, auth, llm_holder):
    llm = ScriptedChat(script=[
        tool_call("search_knowledge_base", {"question": "cuántos días tengo para devolver un producto reembolso"}),
        AIMessage("Tienes 30 días."),
    ])
    llm_holder["llm"] = llm
    client.post("/chat", json={"message": "¿Puedo devolver?"}, headers=auth())
    tool_msgs = [m for m in llm.seen[-1] if isinstance(m, ToolMessage)]
    assert "30 días" in tool_msgs[0].content


def test_memory_persists_across_turns(client, auth, llm_holder):
    llm = ScriptedChat(script=[AIMessage("Hola Sasha"), AIMessage("Te acuerdo")])
    llm_holder["llm"] = llm
    client.post("/chat", json={"message": "Hola, soy Sasha"}, headers=auth())
    client.post("/chat", json={"message": "¿Cómo me llamo?"}, headers=auth())
    contents = [m.content for m in llm.seen[-1]]
    assert "Hola, soy Sasha" in contents and "Hola Sasha" in contents
    hist = client.get("/chat/history", headers=auth()).json()
    assert [h["role"] for h in hist] == ["user", "assistant", "user", "assistant"]


def test_recursion_limit_falls_back(client, auth, llm_holder):
    llm_holder["llm"] = ScriptedChat(script=[tool_call("list_my_orders", {})])  # bucle infinito de tools
    r = client.post("/chat", json={"message": "hola"}, headers=auth())
    assert r.status_code == 200 and "agente humano" in r.json()["reply"]


def test_feedback_only_on_own_assistant_messages(client, auth):
    mid = client.post("/chat", json={"message": "hola"}, headers=auth()).json()["message_id"]
    assert client.post("/feedback", json={"message_id": mid, "helpful": True}, headers=auth()).status_code == 201
    client.post("/auth/register", json={"email": "otro@x.com", "name": "O", "password": "supersecret"})
    other = auth("otro@x.com", "supersecret")
    assert client.post("/feedback", json={"message_id": mid, "helpful": False}, headers=other).status_code == 404


def test_validation(client, auth):
    assert client.post("/chat", json={"message": ""}, headers=auth()).status_code == 422
    assert client.post("/auth/register", json={"email": "malo", "name": "x", "password": "supersecret"}).status_code == 422
    assert client.post("/auth/register", json={"email": "a@b.co", "name": "x", "password": "corta"}).status_code == 422


def test_chat_without_api_key_returns_503(client, auth, monkeypatch):
    from app.main import app, llm_dependency

    app.dependency_overrides.pop(llm_dependency)
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    from app.config import get_settings
    get_settings.cache_clear()
    r = client.post("/chat", json={"message": "hola"}, headers=auth())
    assert r.status_code == 503 and "OPENROUTER_API_KEY" in r.json()["detail"]
    get_settings.cache_clear()


def test_long_tracking_number_does_not_break_lookup(db):
    from app.tools.orders import make_order_tools

    get_status = make_order_tools(db, 1)[0]
    assert "Preparing for Shipment" in get_status.invoke({"order_ref": "5359139619113"})
    assert "No se encontró" in get_status.invoke({"order_ref": "99999999999999999999"})


def test_llm_provider_error_returns_502(client, auth, llm_holder):
    import httpx
    import openai

    class Boom(ScriptedChat):
        def _generate(self, *a, **k):
            req = httpx.Request("POST", "https://x")
            raise openai.RateLimitError("429", response=httpx.Response(429, request=req), body=None)

    llm_holder["llm"] = Boom(script=[AIMessage("x")])
    r = client.post("/chat", json={"message": "hola"}, headers=auth())
    assert r.status_code == 502


def test_rag_event_lists_sources(client, auth, llm_holder):
    llm_holder["llm"] = ScriptedChat(script=[
        tool_call("search_knowledge_base", {"question": "devolver reembolso días"}), AIMessage("30 días.")])
    r = client.post("/chat", json={"message": "¿Puedo devolver?"}, headers=auth())
    assert "Devoluciones y reembolsos" in r.json()["tools"][0]["data"]["sources"]


def test_products_and_index_are_public(client):
    prods = client.get("/products").json()
    assert len(prods) == 5 and {"name", "price", "in_stock", "category"} <= prods[0].keys()
    r = client.get("/")
    assert r.status_code == 200 and "ElectraAI" in r.text


def test_handoff_creates_ticket_and_event(client, auth, llm_holder, db):
    from app.models import SupportTicket

    llm_holder["llm"] = ScriptedChat(script=[
        tool_call("request_human_agent", {"summary": "Quiere comprar Audífonos inalámbricos"}),
        AIMessage("Registré tu solicitud n.° 1."),
    ])
    r = client.post("/chat", json={"message": "Los quiero comprar"}, headers=auth())
    ev = r.json()["tools"][0]
    assert ev["tool"] == "request_human_agent" and ev["data"]["status"] == "Abierta"
    t = db.get(SupportTicket, ev["data"]["ticket_id"])
    assert "Audífonos" in t.summary and t.user_id == 1


def test_history_keeps_tool_events_after_reload(client, auth, llm_holder):
    llm_holder["llm"] = ScriptedChat(script=[
        tool_call("get_order_status", {"order_ref": "5359139619113"}), AIMessage("En preparación.")])
    client.post("/chat", json={"message": "mi pedido"}, headers=auth())
    hist = client.get("/chat/history", headers=auth()).json()
    assert hist[0]["tools"] == [] and hist[1]["tools"][0]["tool"] == "get_order_status"


def test_semantic_product_search_finds_what_text_search_misses(db):
    from app.rag.embeddings import HashEmbedder
    from app.tools.products import make_product_tools

    search = make_product_tools(db, HashEmbedder())[0]
    # No es subcadena de ningún campo, pero comparte palabras con la descripción del producto.
    out = search.invoke({"query": "auriculares con cancelación"})
    assert "Audífonos inalámbricos" in out
    assert "No se encontraron" in search.invoke({"query": "refrigerador industrial", "max_price": 1})


def test_favicon_is_served(client):
    assert client.get("/favicon.ico").status_code == 200
