import pytest
from langchain_core.messages import AIMessage, ToolMessage

from app import models
from app.security import hash_password
from tests.conftest import ScriptedChat, tool_call

ADMIN = ("jefa@tienda.test", "clave-de-admin")


@pytest.fixture
def admin(db, auth):
    db.add(models.User(email=ADMIN[0], name="Jefa", password_hash=hash_password(ADMIN[1]), is_admin=True))
    db.commit()
    return auth(*ADMIN)


ADMIN_ROUTES = ["stats", "orders", "products", "tickets", "kb", "customers", "conversations"]


@pytest.mark.parametrize("route", ADMIN_ROUTES)
def test_admin_requires_admin_role(client, auth, route):
    assert client.get(f"/api/admin/{route}").status_code == 401
    assert client.get(f"/api/admin/{route}", headers=auth()).status_code == 403


@pytest.mark.parametrize("route", ADMIN_ROUTES)
def test_admin_can_read(client, admin, route):
    assert client.get(f"/api/admin/{route}", headers=admin).status_code == 200


def test_register_cannot_grant_admin(client):
    r = client.post("/auth/register", json={"email": "x@x.co", "name": "x", "password": "supersecret", "is_admin": True})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/me", headers=h).json()["is_admin"] is False
    assert client.get("/api/admin/stats", headers=h).status_code == 403


def test_stats_count_business_data(client, admin):
    s = client.get("/api/admin/stats", headers=admin).json()
    assert s["customers"] == 1 and s["orders"] == 2 and s["open_tickets"] == 0
    assert s["revenue"] == pytest.approx(171.99)
    assert s["orders_by_status"]["Delivered"] == 1
    assert any(p["name"] == "Control para videojuegos" for p in s["low_stock"])
    assert s["satisfaction"] is None


def test_product_create_edit_and_deactivate(client, admin):
    body = {"name": "Teclado mecánico", "category": "Computación y accesorios", "description": "Teclado",
            "price": 45.5, "stock": 3, "active": True}
    r = client.post("/api/admin/products", json=body, headers=admin)
    assert r.status_code == 201 and r.json()["indexed"] is True
    pid = r.json()["id"]
    assert any(p["id"] == pid for p in client.get("/products").json())
    assert client.put(f"/api/admin/products/{pid}", json={**body, "active": False}, headers=admin).status_code == 200
    assert not any(p["id"] == pid for p in client.get("/products").json())
    assert client.post("/api/admin/products", json={**body, "price": -1}, headers=admin).status_code == 422


def test_inactive_product_is_hidden_from_agent(db):
    from app.rag.embeddings import HashEmbedder
    from app.tools.products import make_product_tools

    db.query(models.Product).filter_by(name="Audífonos inalámbricos").one().active = False
    db.commit()
    assert "Audífonos inalámbricos" not in make_product_tools(db, HashEmbedder())[0].invoke({"query": "headphones"})


def test_order_create_updates_stock_and_cancel_restores(client, admin, db):
    p = db.query(models.Product).filter_by(name="Audífonos inalámbricos").one()
    before = p.stock
    r = client.post("/api/admin/orders", json={"email": "demo@electra.ai", "product_id": p.id}, headers=admin)
    assert r.status_code == 201
    oid = r.json()["id"]
    db.refresh(p)
    assert p.stock == before - 1
    for _ in range(2):  # cancelar dos veces no repone dos veces
        assert client.patch(f"/api/admin/orders/{oid}", json={"status": "Cancelled"}, headers=admin).status_code == 200
    db.refresh(p)
    assert p.stock == before
    assert client.get("/api/admin/stats", headers=admin).json()["revenue"] == pytest.approx(171.99)


def test_order_rejects_no_stock_unknown_customer_and_bad_status(client, admin, db):
    out = db.query(models.Product).filter_by(name="Control para videojuegos").one()
    assert client.post("/api/admin/orders", json={"email": "demo@electra.ai", "product_id": out.id}, headers=admin).status_code == 409
    assert client.post("/api/admin/orders", json={"email": "no@x.co", "product_id": 1}, headers=admin).status_code == 404
    assert client.patch("/api/admin/orders/1", json={"status": "Perdido"}, headers=admin).status_code == 422


def test_ticket_reply_reaches_the_customer_through_the_agent(client, admin, auth, llm_holder):
    llm_holder["llm"] = ScriptedChat(script=[tool_call("request_human_agent", {"summary": "Quiere comprar"}), AIMessage("ok")])
    tid = client.post("/chat", json={"message": "comprar"}, headers=auth()).json()["tools"][0]["data"]["ticket_id"]
    r = client.patch(f"/api/admin/tickets/{tid}", json={"status": "Resuelta", "response": "Pedido creado."}, headers=admin)
    assert r.status_code == 200
    llm = ScriptedChat(script=[tool_call("list_my_tickets", {}), AIMessage("resuelta")])
    llm_holder["llm"] = llm
    client.post("/chat", json={"message": "¿y mi solicitud?"}, headers=auth())
    out = [m for m in llm.seen[-1] if isinstance(m, ToolMessage)][-1].content
    assert "Pedido creado." in out and "Resuelta" in out


def test_kb_edit_changes_what_the_agent_reads_and_survives_reseed(client, admin, db):
    from app.rag.embeddings import HashEmbedder
    from app.rag.retriever import search
    from scripts.seed import seed

    doc = client.get("/api/admin/kb", headers=admin).json()[0]
    body = {"title": doc["title"], "content": "El envío gratis es desde 80 dólares."}
    assert client.put(f"/api/admin/kb/{doc['id']}", json=body, headers=admin).status_code == 200
    new = client.post("/api/admin/kb", json={"title": "Horario", "content": "Atendemos de lunes a viernes."}, headers=admin)
    assert new.status_code == 201
    seed(db, HashEmbedder())  # volver a sembrar no debe pisar lo editado
    titles = [d["title"] for d in client.get("/api/admin/kb", headers=admin).json()]
    assert "Horario" in titles and len(titles) == 5
    assert "80 dólares" in search(db, HashEmbedder(), "envío gratis dólares")[0]["content"]
    assert client.delete(f"/api/admin/kb/{new.json()['id']}", headers=admin).status_code == 204


def test_conversations_show_tools_and_feedback(client, admin, auth):
    mid = client.post("/chat", json={"message": "hola"}, headers=auth()).json()["message_id"]
    client.post("/feedback", json={"message_id": mid, "helpful": True}, headers=auth())
    conv = client.get("/api/admin/conversations", headers=admin).json()[0]
    assert conv["positive"] == 1 and conv["messages"] == 2
    msgs = client.get(f"/api/admin/conversations/{conv['user_id']}/{conv['thread_id']}", headers=admin).json()
    assert [m["role"] for m in msgs] == ["user", "assistant"] and msgs[1]["rating"] is True
    assert client.get("/api/admin/stats", headers=admin).json()["satisfaction"] == 100


def test_default_jwt_secret_is_never_a_public_value(monkeypatch):
    from app.config import Settings

    for value in ("", "cambia-esto-por-un-valor-largo-y-aleatorio"):
        monkeypatch.setenv("JWT_SECRET", value)
        secret = Settings(_env_file=None).jwt_secret
        assert secret != value and len(secret) >= 32


def test_reseed_ignores_stale_copies_from_another_embedder(db):
    from app.rag.embeddings import HashEmbedder
    from app.rag.retriever import current_kb

    db.add(models.KBDocument(title="Borrado hace tiempo", content="viejo", embedder="otro", embedding=[0.0]))
    db.commit()
    titles = [d["title"] for d in current_kb(db, HashEmbedder(), [])]
    assert "Borrado hace tiempo" not in titles and len(titles) == 4
