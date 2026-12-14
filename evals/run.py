"""Evalúa al agente contra el modelo real: `python -m evals.run [--limit N] [--only id,id] [--delay S]`.

Usa una base SQLite temporal con los datos de demo, así que no toca la tuya. Cada caso gasta
al menos dos peticiones al modelo: ten en cuenta el cupo diario de los modelos gratuitos."""
import argparse
import json
import sys
import time
from pathlib import Path

import openai
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.agents.llm import get_llm
from app.agents.service import run_chat
from app.db import Base
from app.models import Order, Product, User
from app.rag.embeddings import get_embedder
from scripts.seed import seed

CASES = Path(__file__).with_name("cases.json")


def check(case: dict, reply: str, tools: list[str]) -> list[str]:
    """Devuelve los motivos por los que un caso falla (lista vacía = pasa)."""
    text = reply.lower()
    problems = [f"no usó {t}" for t in case.get("tools", []) if t not in tools]
    wanted = case.get("contains_any")
    if wanted and not any(w.lower() in text for w in wanted):
        problems.append(f"no menciona ninguno de {wanted}")
    problems += [f"dice «{w}»" for w in case.get("contains_none", []) if w.lower() in text]
    return problems


def build_database(embedder) -> Session:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = Session(engine, expire_on_commit=False)
    seed(db, embedder)
    # Pedido de otra persona, para comprobar que no se filtra.
    other = User(email="otra@evals.test", name="Otra", password_hash="x")
    db.add(other)
    db.commit()
    product = db.scalar(select(Product).where(Product.name.like("Ultrabook%")))
    db.add(Order(user_id=other.id, product_id=product.id, tracking_number="9999000011112", status="Shipped", total=899))
    db.commit()
    return db


def evaluate(cases: list[dict], llm, embedder, delay: float = 0, report=print) -> tuple[int, int]:
    """Devuelve (aprobados, ejecutados). Se detiene si se agota el cupo del modelo."""
    db = build_database(embedder)
    user = db.scalar(select(User).where(User.email == "demo@electra.ai"))
    passed = run = 0
    for case in cases:
        try:
            result = run_chat(db, user, f"eval-{case['id']}", case["question"], llm, embedder)
        except openai.RateLimitError:
            report("\nSe alcanzó el límite del modelo; detengo la evaluación.")
            break
        except openai.APIError as e:
            report(f"ERROR  {case['id']}: {type(e).__name__}")
            continue
        run += 1
        problems = check(case, result["reply"], [e["tool"] for e in result["tools"]])
        passed += not problems
        report(f"{'ok   ' if not problems else 'FALLA'}  {case['id']}" + (f": {'; '.join(problems)}" if problems else ""))
        if problems:
            report(f"       respuesta: {result['reply'][:200]!r}")
        time.sleep(delay)
    db.close()
    return passed, run


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluación del agente ElectraAI")
    parser.add_argument("--limit", type=int, help="máximo de casos")
    parser.add_argument("--only", help="ids separados por comas")
    parser.add_argument("--delay", type=float, default=8, help="segundos entre casos (límite por minuto)")
    args = parser.parse_args()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    if args.only:
        cases = [c for c in cases if c["id"] in args.only.split(",")]
    cases = cases[: args.limit]
    passed, run = evaluate(cases, get_llm(), get_embedder(), args.delay)
    print(f"\n{passed}/{run} casos aprobados (de {len(cases)} seleccionados)")
    sys.exit(0 if run and passed == run == len(cases) else 1)


if __name__ == "__main__":
    main()
