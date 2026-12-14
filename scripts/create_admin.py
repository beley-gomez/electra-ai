"""Crea o promueve un administrador: `python -m scripts.create_admin correo@dominio.com`.
La contraseña se pide por teclado (o se toma de ADMIN_PASSWORD)."""
import os
import sys
from getpass import getpass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Base, ensure_columns, get_engine
from app.models import User
from app.security import hash_password


def main() -> None:
    if len(sys.argv) != 2 or "@" not in sys.argv[1]:
        sys.exit("Uso: python -m scripts.create_admin correo@dominio.com")
    email = sys.argv[1].lower()
    password = os.environ.get("ADMIN_PASSWORD") or getpass("Contraseña (mínimo 10 caracteres): ")
    if not 10 <= len(password) <= 72:
        sys.exit("La contraseña debe tener entre 10 y 72 caracteres.")
    Base.metadata.create_all(get_engine())
    ensure_columns(get_engine())
    with Session(get_engine()) as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, name="Administrador")
            db.add(user)
        user.is_admin = True
        user.password_hash = hash_password(password)
        db.commit()
    print(f"Administrador listo: {email}. Entra en /admin")


if __name__ == "__main__":
    main()
