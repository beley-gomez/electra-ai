import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import openai
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models, schemas
from app.agents.llm import get_llm
from app.agents.service import run_chat, stream_chat
from app.api.admin import router as admin_router
from app.config import get_settings
from app.db import get_db, migrate
from app.memory.store import list_messages
from app.rag.embeddings import get_embedder
from app.ratelimit import chat_rate_limit, client_ip, enforce, limiter
from app.security import create_token, current_user, hash_password, verify_password

logger = logging.getLogger("electra")


def provider_error(e: openai.APIError) -> str:
    if isinstance(e, openai.RateLimitError):  # reintentar de inmediato no sirve si es el cupo diario
        return "El modelo alcanzó su límite de uso. Intenta más tarde."
    return f"El proveedor del modelo no respondió ({type(e).__name__}). Intenta de nuevo."


def llm_dependency():
    try:
        return get_llm()
    except RuntimeError as e:  # falta la API key
        raise HTTPException(503, str(e)) from None


@asynccontextmanager
async def lifespan(_: FastAPI):
    migrate()
    yield


app = FastAPI(title="ElectraAI", description="Agente de atención al cliente para e-commerce", lifespan=lifespan)


STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.include_router(admin_router)


@app.get("/admin", include_in_schema=False)
def admin_page():
    return FileResponse(STATIC / "admin.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(STATIC / "favicon.svg", media_type="image/svg+xml")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/products")
def products(db: Session = Depends(get_db)):
    rows = db.scalars(select(models.Product).where(models.Product.active).order_by(models.Product.id)).all()
    return [{"id": p.id, "name": p.name, "category": p.category, "description": p.description,
             "price": p.price, "in_stock": p.stock > 0} for p in rows]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/auth/register", response_model=schemas.TokenOut, status_code=201)
def register(body: schemas.RegisterIn, request: Request, db: Session = Depends(get_db)):
    enforce(f"register:{client_ip(request)}", get_settings().register_per_hour, 3600,
            "Demasiadas cuentas nuevas desde tu conexión. Intenta más tarde.")
    email = body.email.lower()
    if db.scalar(select(models.User).where(models.User.email == email)):
        raise HTTPException(409, "El correo ya está registrado")
    user = models.User(email=email, name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    return schemas.TokenOut(access_token=create_token(user.id))


@app.post("/auth/login", response_model=schemas.TokenOut)
def login(body: schemas.LoginIn, request: Request, db: Session = Depends(get_db)):
    s, ip, email = get_settings(), client_ip(request), body.email.lower()
    wait_message = "Demasiados intentos. Espera unos minutos antes de volver a probar."
    pair = f"login:{email}:{ip}"
    # Por correo+IP, para que un tercero no pueda bloquear la cuenta de otro con pocos intentos.
    enforce(pair, s.login_attempts, 900, wait_message)
    enforce(f"login-ip:{ip}", s.login_attempts_ip, 900, wait_message)
    enforce(f"login-email:{email}", s.login_attempts_email, 900, wait_message)
    user = db.scalar(select(models.User).where(models.User.email == email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Correo o contraseña incorrectos")
    limiter.clear(pair)
    return schemas.TokenOut(access_token=create_token(user.id))


@app.get("/me")
def me(user: models.User = Depends(current_user)):
    return {"id": user.id, "email": user.email, "name": user.name, "is_admin": user.is_admin}


@app.post("/chat", response_model=schemas.ChatOut, dependencies=[Depends(chat_rate_limit)])
def chat(
    body: schemas.ChatIn,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
    llm=Depends(llm_dependency),
    embedder=Depends(get_embedder),
):
    try:
        done = run_chat(db, user, body.thread_id, body.message, llm, embedder)
    except openai.APIError as e:
        raise HTTPException(502, provider_error(e)) from None
    return schemas.ChatOut(**{k: done[k] for k in ("reply", "tools", "message_id", "thread_id")})


@app.post("/chat/stream", dependencies=[Depends(chat_rate_limit)])
def chat_stream(
    body: schemas.ChatIn,
    user: models.User = Depends(current_user),
    db: Session = Depends(get_db),
    llm=Depends(llm_dependency),
    embedder=Depends(get_embedder),
):
    """Como `/chat`, pero envía la respuesta a medida que se genera (un JSON por línea)."""

    def lines():
        line = lambda event: json.dumps(event, ensure_ascii=False) + "\n"
        try:
            for event in stream_chat(db, user, body.thread_id, body.message, llm, embedder):
                yield line(event)
        except openai.APIError as e:
            yield line({"type": "error", "detail": provider_error(e)})
        except Exception:  # la respuesta ya empezó: solo se puede avisar dentro del flujo
            logger.exception("Fallo durante la respuesta en streaming")
            yield line({"type": "error", "detail": "Ocurrió un error al responder. Intenta de nuevo."})
        finally:
            db.close()

    return StreamingResponse(lines(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/chat/history")
def history(thread_id: str = "default", user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    msgs = list_messages(db, user.id, thread_id, get_settings().history_window * 4)
    return [{"role": m.role, "content": m.content, "tools": m.events or []} for m in msgs]


@app.post("/feedback", status_code=201)
def feedback(body: schemas.FeedbackIn, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    msg = db.get(models.ChatMessage, body.message_id)
    if msg is None or msg.user_id != user.id or msg.role != "assistant":
        raise HTTPException(404, "Mensaje no encontrado")
    db.add(models.Feedback(user_id=user.id, message_id=msg.id, helpful=body.helpful))
    db.commit()
    return {"ok": True}
