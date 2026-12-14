import json

from langchain_core.tools import tool
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Order, Product


STATUS_ES = {"Preparing for Shipment": "En preparación", "Shipped": "Enviado", "Delivered": "Entregado", "Cancelled": "Cancelado"}


def _serialize(o: Order, p: Product) -> dict:
    return {"order_id": o.id, "tracking_number": o.tracking_number, "product": p.name,
            "status": o.status, "status_label": STATUS_ES.get(o.status, o.status), "total": o.total, "eta": o.eta}


def make_order_tools(db: Session, user_id: int):
    @tool
    def get_order_status(order_ref: str) -> str:
        """Consulta el estado de un pedido del cliente por número de seguimiento o ID de pedido.
        Si el cliente no da la referencia, pídesela o usa list_my_orders."""
        ref = order_ref.strip()
        cond = Order.tracking_number == ref
        if ref.isdigit() and int(ref) <= 2**31 - 1:  # evita overflow del INTEGER de Postgres
            cond = or_(cond, Order.id == int(ref))
        row = db.execute(
            select(Order, Product)
            .join(Product, Product.id == Order.product_id)
            .where(Order.user_id == user_id, cond)  # solo pedidos del usuario autenticado
        ).first()
        if row is None:
            return "No se encontró ningún pedido tuyo con esa referencia."
        return json.dumps(_serialize(*row), ensure_ascii=False)

    @tool
    def list_my_orders() -> str:
        """Lista los últimos pedidos del cliente autenticado."""
        rows = db.execute(
            select(Order, Product)
            .join(Product, Product.id == Order.product_id)
            .where(Order.user_id == user_id)
            .order_by(Order.created_at.desc())
            .limit(5)
        ).all()
        if not rows:
            return "El cliente no tiene pedidos."
        return json.dumps([_serialize(o, p) for o, p in rows], ensure_ascii=False)

    return [get_order_status, list_my_orders]
