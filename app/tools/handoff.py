import json

from langchain_core.tools import tool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SupportTicket


def make_handoff_tools(db: Session, user_id: int, thread_id: str):
    @tool
    def request_human_agent(summary: str) -> str:
        """Registra una solicitud para que una persona del equipo atienda al cliente. Úsala cuando el
        cliente pida hablar con una persona, quiera comprar (tú no puedes procesar compras) o tenga un
        problema que no puedes resolver. `summary`: resumen breve del caso, en una o dos frases."""
        t = SupportTicket(user_id=user_id, thread_id=thread_id, summary=summary.strip()[:1000])
        db.add(t)
        db.commit()
        return json.dumps({"ticket_id": t.id, "status": t.status, "summary": t.summary}, ensure_ascii=False)

    @tool
    def list_my_tickets() -> str:
        """Lista las solicitudes que el cliente abrió antes, con su estado y la respuesta del equipo."""
        rows = db.scalars(
            select(SupportTicket).where(SupportTicket.user_id == user_id).order_by(SupportTicket.id.desc()).limit(5)
        ).all()
        if not rows:
            return "El cliente no tiene solicitudes."
        return json.dumps(
            [{"ticket_id": t.id, "status": t.status, "summary": t.summary, "response": t.response} for t in rows],
            ensure_ascii=False,
        )

    return [request_human_agent, list_my_tickets]
