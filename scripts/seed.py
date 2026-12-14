"""Datos de demo: `python -m scripts.seed`. Crea tablas, catálogo, usuario demo, pedidos y KB."""
from sqlalchemy.orm import Session

from app.db import Base, ensure_columns, get_engine
from app.models import Order, Product, User
from app.rag.embeddings import get_embedder
from app.rag.retriever import current_kb, index_products, ingest
from app.security import hash_password

PRODUCTS = [
    ("Wireless headphones", "Speakers and Headphones", "Auriculares inalámbricos con cancelación de ruido", 99.99, 25),
    ("HD Web Camera for Remote Work", "Camera and Accessories", "Cámara web HD 1080p con micrófono", 49.99, 40),
    ("Smart Security Camera Outdoor/Indoor, Battery-powered, 2nd Gen", "Home Security",
     "Cámara de seguridad inteligente con batería, uso interior y exterior", 72.00, 15),
    ("Gaming Controller", "Computer and Accessories", "Control inalámbrico para PC y consola", 59.90, 0),
    ("Ultrabook 14 pulgadas", "Computer and Accessories", "Laptop ligera de 14 pulgadas, 16 GB RAM", 899.00, 8),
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
        cam = db.query(Product).filter(Product.name.like("Smart Security%")).one()
        hp = db.query(Product).filter_by(name="Wireless headphones").one()
        db.add_all([
            Order(user_id=user.id, product_id=cam.id, tracking_number="5359139619113",
                  status="Preparing for Shipment", total=72.00, eta="Friday"),
            Order(user_id=user.id, product_id=hp.id, tracking_number="5359139000042",
                  status="Delivered", total=99.99, eta="Entregado"),
        ])
        db.commit()
    ingest(db, embedder, current_kb(db, embedder, KB))
    index_products(db, embedder)


if __name__ == "__main__":
    Base.metadata.create_all(get_engine())
    ensure_columns(get_engine())
    with Session(get_engine()) as session:
        seed(session, get_embedder())
    print("Seed listo. Usuario demo: demo@electra.ai / demo12345")
