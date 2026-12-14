"""API del panel de administración. Todo el router exige rol de administrador."""
import secrets
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import schemas
from app.db import get_db
from app.models import ChatMessage, Feedback, KBDocument, Order, Product, ProductEmbedding, SupportTicket, User
from app.rag.embeddings import get_embedder
from app.rag.retriever import index_product
from app.security import current_admin

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(current_admin)])
LOW_STOCK = 10


def _product(p: Product) -> dict:
    return {"id": p.id, "name": p.name, "category": p.category, "description": p.description,
            "price": p.price, "stock": p.stock, "active": p.active}


def _order(o: Order, p: Product, u: User) -> dict:
    return {"id": o.id, "tracking_number": o.tracking_number, "status": o.status, "total": o.total, "eta": o.eta,
            "product": p.name, "customer": u.name, "email": u.email, "created_at": o.created_at}


def _ticket(t: SupportTicket, u: User) -> dict:
    return {"id": t.id, "status": t.status, "summary": t.summary, "response": t.response,
            "customer": u.name, "email": u.email, "created_at": t.created_at}


def _get(db: Session, model, id_: int):
    row = db.get(model, id_)
    if row is None:
        raise HTTPException(404, "No encontrado")
    return row


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    count = lambda model, *where: db.scalar(select(func.count()).select_from(model).where(*where))
    ratings = db.scalars(select(Feedback.helpful)).all()
    tools = Counter(
        e["tool"]
        for events in db.scalars(select(ChatMessage.events).where(ChatMessage.role == "assistant"))
        for e in (events or [])
    )
    low = db.scalars(select(Product).where(Product.active, Product.stock < LOW_STOCK).order_by(Product.stock)).all()
    return {
        "revenue": float(db.scalar(select(func.coalesce(func.sum(Order.total), 0)).where(Order.status != "Cancelled"))),
        "orders": count(Order),
        "customers": count(User, User.is_admin.is_(False)),
        "open_tickets": count(SupportTicket, SupportTicket.status != "Resuelta"),
        "questions": count(ChatMessage, ChatMessage.role == "user"),
        "satisfaction": round(100 * sum(ratings) / len(ratings)) if ratings else None,
        "ratings": len(ratings),
        "orders_by_status": dict(db.execute(select(Order.status, func.count()).group_by(Order.status)).all()),
        "tool_usage": dict(tools.most_common()),
        "low_stock": [_product(p) for p in low],
    }


# ---------- Pedidos ----------
def _order_rows(db: Session, *where):
    stmt = (select(Order, Product, User).join(Product, Product.id == Order.product_id)
            .join(User, User.id == Order.user_id).where(*where).order_by(Order.id.desc()).limit(200))
    return [_order(*row) for row in db.execute(stmt).all()]


@router.get("/orders")
def orders(status: str | None = None, db: Session = Depends(get_db)):
    return _order_rows(db, *([Order.status == status] if status else []))


def _take_stock(db: Session, product_id: int) -> None:
    # UPDATE condicional: dos pedidos simultáneos no pueden vender la última unidad dos veces.
    done = db.execute(update(Product).where(Product.id == product_id, Product.stock > 0).values(stock=Product.stock - 1))
    if done.rowcount != 1:
        raise HTTPException(409, "No queda stock de ese producto")


@router.post("/orders", status_code=201)
def create_order(body: schemas.OrderIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if user is None:
        raise HTTPException(404, "No hay ningún cliente con ese correo")
    product = db.get(Product, body.product_id)
    if product is None or not product.active:
        raise HTTPException(404, "Producto no disponible")
    _take_stock(db, product.id)
    order = Order(user_id=user.id, product_id=product.id, total=product.price, eta=body.eta,
                  status="Preparing for Shipment",
                  tracking_number="".join(secrets.choice("0123456789") for _ in range(13)))
    db.add(order)
    db.commit()
    return _order_rows(db, Order.id == order.id)[0]


@router.patch("/orders/{order_id}")
def update_order(order_id: int, body: schemas.OrderPatch, db: Session = Depends(get_db)):
    order = _get(db, Order, order_id)
    if body.status and body.status != order.status:
        if body.status == "Cancelled":
            db.execute(update(Product).where(Product.id == order.product_id).values(stock=Product.stock + 1))
        elif order.status == "Cancelled":
            _take_stock(db, order.product_id)
        order.status = body.status
    if body.eta is not None:
        order.eta = body.eta
    db.commit()
    return _order_rows(db, Order.id == order.id)[0]


# ---------- Productos ----------
@router.get("/products")
def products(db: Session = Depends(get_db)):
    return [_product(p) for p in db.scalars(select(Product).order_by(Product.id))]


@router.post("/products", status_code=201)
def create_product(body: schemas.ProductIn, db: Session = Depends(get_db), embedder=Depends(get_embedder)):
    product = Product(**body.model_dump())
    db.add(product)
    db.commit()
    return {**_product(product), "indexed": index_product(db, embedder, product)}


@router.put("/products/{product_id}")
def update_product(product_id: int, body: schemas.ProductIn, db: Session = Depends(get_db), embedder=Depends(get_embedder)):
    product = _get(db, Product, product_id)
    text_changed = (product.name, product.category, product.description) != (body.name, body.category, body.description)
    for key, value in body.model_dump().items():
        setattr(product, key, value)
    db.commit()
    missing = db.scalar(select(ProductEmbedding.id).where(
        ProductEmbedding.product_id == product.id, ProductEmbedding.embedder == embedder.name)) is None
    indexed = index_product(db, embedder, product) if text_changed or missing else True
    return {**_product(product), "indexed": indexed}


# ---------- Solicitudes ----------
@router.get("/tickets")
def tickets(status: str | None = None, db: Session = Depends(get_db)):
    stmt = select(SupportTicket, User).join(User, User.id == SupportTicket.user_id).order_by(SupportTicket.id.desc())
    if status:
        stmt = stmt.where(SupportTicket.status == status)
    return [_ticket(*row) for row in db.execute(stmt.limit(200)).all()]


@router.patch("/tickets/{ticket_id}")
def update_ticket(ticket_id: int, body: schemas.TicketPatch, db: Session = Depends(get_db)):
    ticket = _get(db, SupportTicket, ticket_id)
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(ticket, key, value)
    db.commit()
    return _ticket(ticket, db.get(User, ticket.user_id))


# ---------- Base de conocimiento ----------
def _doc(d: KBDocument) -> dict:
    return {"id": d.id, "title": d.title, "content": d.content}


def _embed_doc(embedder, body: schemas.KBIn) -> list[float]:
    try:
        return embedder.embed([f"{body.title}\n{body.content}"])[0]
    except Exception:
        raise HTTPException(502, "No se pudo indexar el documento; no se guardaron cambios. Intenta de nuevo.") from None


@router.get("/kb")
def kb(db: Session = Depends(get_db), embedder=Depends(get_embedder)):
    stmt = select(KBDocument).where(KBDocument.embedder == embedder.name).order_by(KBDocument.id)
    return [_doc(d) for d in db.scalars(stmt)]


@router.post("/kb", status_code=201)
def create_doc(body: schemas.KBIn, db: Session = Depends(get_db), embedder=Depends(get_embedder)):
    doc = KBDocument(**body.model_dump(), embedder=embedder.name, embedding=_embed_doc(embedder, body))
    db.add(doc)
    db.commit()
    return _doc(doc)


@router.put("/kb/{doc_id}")
def update_doc(doc_id: int, body: schemas.KBIn, db: Session = Depends(get_db), embedder=Depends(get_embedder)):
    doc = _get(db, KBDocument, doc_id)
    doc.embedding, doc.embedder = _embed_doc(embedder, body), embedder.name
    doc.title, doc.content = body.title, body.content
    db.commit()
    return _doc(doc)


@router.delete("/kb/{doc_id}", status_code=204)
def delete_doc(doc_id: int, db: Session = Depends(get_db)):
    db.delete(_get(db, KBDocument, doc_id))
    db.commit()
    return Response(status_code=204)


# ---------- Clientes y conversaciones ----------
@router.get("/customers")
def customers(db: Session = Depends(get_db)):
    def per_user(model, *where):
        return dict(db.execute(select(model.user_id, func.count()).where(*where).group_by(model.user_id)).all())

    orders_, tickets_ = per_user(Order), per_user(SupportTicket)
    questions = per_user(ChatMessage, ChatMessage.role == "user")
    users = db.scalars(select(User).where(User.is_admin.is_(False)).order_by(User.id.desc()).limit(500))
    return [{"id": u.id, "name": u.name, "email": u.email, "created_at": u.created_at,
             "orders": orders_.get(u.id, 0), "tickets": tickets_.get(u.id, 0), "questions": questions.get(u.id, 0)}
            for u in users]


@router.get("/conversations")
def conversations(db: Session = Depends(get_db)):
    ratings = dict(db.execute(select(Feedback.message_id, Feedback.helpful).order_by(Feedback.id)).all())
    threads: dict[tuple, dict] = {}
    stmt = select(ChatMessage, User).join(User, User.id == ChatMessage.user_id).order_by(ChatMessage.id.desc()).limit(2000)
    for m, u in db.execute(stmt).all():  # del más nuevo al más antiguo
        t = threads.setdefault((u.id, m.thread_id), {
            "user_id": u.id, "thread_id": m.thread_id, "customer": u.name, "email": u.email,
            "last_at": m.created_at, "preview": "", "messages": 0, "positive": 0, "negative": 0})
        t["messages"] += 1
        if m.role == "user":
            t["preview"] = m.content[:120]  # termina siendo la primera pregunta
        if m.id in ratings:
            t["positive" if ratings[m.id] else "negative"] += 1
    return list(threads.values())[:200]


@router.get("/conversations/{user_id}/{thread_id:path}")
def conversation(user_id: int, thread_id: str, db: Session = Depends(get_db)):
    rows = db.scalars(select(ChatMessage).where(ChatMessage.user_id == user_id, ChatMessage.thread_id == thread_id)
                      .order_by(ChatMessage.id).limit(500)).all()
    ratings = dict(db.execute(select(Feedback.message_id, Feedback.helpful)
                              .where(Feedback.message_id.in_([m.id for m in rows])).order_by(Feedback.id)).all())
    return [{"role": m.role, "content": m.content, "tools": [e["tool"] for e in (m.events or [])],
             "rating": ratings.get(m.id), "created_at": m.created_at} for m in rows]
