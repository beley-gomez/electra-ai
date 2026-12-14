"""Datos de demo: `python -m scripts.seed`. Crea tablas, catálogo, usuario demo, pedidos y KB.
Con `--if-empty` (arranque en el servidor) no hace nada si ya está sembrado e indexado."""
import sys

import openai
from sqlalchemy.orm import Session

from app.db import get_engine, migrate
from app.models import KBDocument, Order, Product, User
from app.rag.embeddings import get_embedder
from app.rag.retriever import current_kb, index_products, ingest
from app.security import hash_password

PRODUCTS = [
    ("Audífonos inalámbricos", "Audio",
     "Auriculares inalámbricos (headphones) con cancelación de ruido", 99.99, 25),
    ("Cámara web HD para teletrabajo", "Cámaras y accesorios",
     "Webcam HD 1080p con micrófono para videollamadas", 49.99, 40),
    ("Cámara de seguridad inteligente con batería, 2.ª gen.", "Seguridad del hogar",
     "Cámara de vigilancia para casa, uso interior y exterior", 72.00, 15),
    ("Control para videojuegos", "Computación y accesorios",
     "Mando inalámbrico para jugar en PC y consola", 59.90, 0),
    ("Ultrabook 14 pulgadas", "Computación y accesorios",
     "Laptop ligera de 14 pulgadas, 16 GB RAM", 899.00, 8),
]

KB = [
    {"title": "Política de envíos",
     "content": "Los pedidos se preparan en 24-48 horas hábiles. El envío estándar tarda 3-5 días hábiles y es gratis desde $50. "
                "El envío exprés tarda 1-2 días y cuesta $12.99. Recibirás un número de seguimiento por correo."},
    {"title": "Devoluciones y reembolsos",
     "content": "Puedes devolver un producto dentro de 30 días desde la entrega si está sin usar y en su empaque original. "
                "El reembolso se procesa en 5-7 días hábiles al método de pago original una vez recibido el producto."},
    {"title": "Garantía",
     "content": "Todos los productos tienen 12 meses de garantía del fabricante contra defectos de fábrica. "
                "La garantía no cubre daños por caídas, líquidos o mal uso."},
    {"title": "Métodos de pago",
     "content": "Aceptamos tarjetas de crédito y débito Visa, Mastercard y American Express, además de PayPal. "
                "El cobro se realiza al confirmar el pedido."},
]


def seed(db: Session, embedder) -> None:
    if db.query(Product).count() == 0:
        db.add_all(Product(name=n, category=c, description=d, price=p, stock=s) for n, c, d, p, s in PRODUCTS)
        db.commit()
    if db.query(User).filter_by(email="demo@electra.ai").first() is None:
        user = User(email="demo@electra.ai", name="Sasha", password_hash=hash_password("demo12345"))
        db.add(user)
        db.commit()
        cam = db.query(Product).filter(Product.name.like("Cámara de seguridad%")).one()
        hp = db.query(Product).filter_by(name="Audífonos inalámbricos").one()
        db.add_all([
            Order(user_id=user.id, product_id=cam.id, tracking_number="5359139619113",
                  status="Preparing for Shipment", total=72.00, eta="Viernes"),
            Order(user_id=user.id, product_id=hp.id, tracking_number="5359139000042",
                  status="Delivered", total=99.99, eta="Entregado"),
        ])
        db.commit()
    docs = current_kb(db, embedder, KB)
    try:
        ingest(db, embedder, docs)
        index_products(db, embedder)
    except openai.APIError as e:  # sin cuota o sin red: la app debe poder arrancar igual
        db.rollback()
        if db.query(KBDocument).count() == 0:  # se guardan sin vector; se buscan por palabras
            db.add_all(KBDocument(**d, embedder="sin-indexar", embedding=[]) for d in docs)
            db.commit()
        print(f"Aviso: no se pudo indexar ({type(e).__name__}). Vuelve a ejecutar el seed más tarde.")


def needs_seed(db: Session, embedder) -> bool:
    return db.query(Product).count() == 0 or db.query(KBDocument).filter_by(embedder=embedder.name).count() == 0


if __name__ == "__main__":
    migrate()
    with Session(get_engine()) as session:
        embedder = get_embedder()
        if "--if-empty" not in sys.argv or needs_seed(session, embedder):
            seed(session, embedder)
            print("Seed listo. Usuario demo: demo@electra.ai / demo12345")
