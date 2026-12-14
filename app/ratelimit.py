"""Límite de peticiones con ventana deslizante, en memoria.

Vale para un solo proceso. Con varias instancias habría que moverlo a Redis."""
import math
import time
from collections import deque
from threading import Lock

from fastapi import Depends, HTTPException, Request

from app.config import get_settings
from app.models import User
from app.security import current_user

_MAX_KEYS = 10_000


class RateLimiter:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._hits: dict[str, tuple[deque, float]] = {}
        self._lock = Lock()

    def allow(self, key: str, limit: int, window: float) -> int:
        """Registra un intento. Devuelve 0 si se permite, o los segundos que faltan."""
        if limit <= 0:
            return 0
        with self._lock:
            now = self._clock()
            if len(self._hits) >= _MAX_KEYS:  # descarta claves ya vencidas
                self._hits = {k: v for k, v in self._hits.items() if v[0] and v[0][-1] > now - v[1]}
            hits, _ = self._hits.setdefault(key, (deque(), window))
            while hits and hits[0] <= now - window:
                hits.popleft()
            if len(hits) >= limit:
                return max(1, math.ceil(hits[0] + window - now))
            hits.append(now)
            return 0

    def clear(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "desconocida"


def enforce(key: str, limit: int, window: float, message: str) -> None:
    wait = limiter.allow(key, limit, window)
    if wait:
        raise HTTPException(429, message, headers={"Retry-After": str(wait)})


def chat_rate_limit(user: User = Depends(current_user)) -> None:
    s = get_settings()
    enforce(f"chat:{user.id}", s.chat_per_minute, 60, "Vas muy rápido. Espera un momento antes de enviar otro mensaje.")
    enforce("chat:global", s.chat_per_day, 86_400, "La demo alcanzó su límite de mensajes por hoy.")
