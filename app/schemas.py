from typing import Any, Literal

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=72)  # límite de bcrypt


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    thread_id: str = Field(default="default", max_length=64)


class ToolEvent(BaseModel):
    tool: str
    data: Any = None
    text: str | None = None


class ChatOut(BaseModel):
    reply: str
    tools: list[ToolEvent] = []
    message_id: int
    thread_id: str


class FeedbackIn(BaseModel):
    message_id: int
    helpful: bool


# ---------- Administración ----------
OrderStatus = Literal["Preparing for Shipment", "Shipped", "Delivered", "Cancelled"]
TicketStatus = Literal["Abierta", "En curso", "Resuelta"]


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=2000)
    price: float = Field(gt=0, le=1_000_000)
    stock: int = Field(ge=0, le=1_000_000)
    active: bool = True


class OrderIn(BaseModel):
    email: str
    product_id: int
    eta: str = Field(default="", max_length=80)


class OrderPatch(BaseModel):
    status: OrderStatus | None = None
    eta: str | None = Field(default=None, max_length=80)


class TicketPatch(BaseModel):
    status: TicketStatus | None = None
    response: str | None = Field(default=None, max_length=2000)


class KBIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=5000)
