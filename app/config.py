import logging
import secrets
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Valores públicos (aparecen en el repositorio): nunca deben firmar sesiones.
_PUBLIC_SECRETS = {"", "cambia-esto-por-un-valor-largo-y-aleatorio", "dev-secret-change-me-please-use-32+bytes"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://localhost:5432/electra"
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    chat_model: str = "nvidia/nemotron-3-ultra-550b-a55b:free"
    # Respaldo del lado de OpenRouter cuando el modelo principal da 429/error (separados por coma)
    chat_fallback_models: str = "google/gemma-4-31b-it:free,openrouter/free"
    embedding_model: str = "nvidia/nemotron-3.5-embed-1b:free"
    jwt_secret: str = Field(default="", validate_default=True)
    jwt_expire_minutes: int = 60 * 24
    history_window: int = 12  # mensajes previos que se envían al agente

    # Límites de peticiones (0 desactiva)
    login_attempts: int = 5  # por correo e IP cada 15 minutos
    login_attempts_ip: int = 30  # por IP cada 15 minutos
    login_attempts_email: int = 50  # por correo desde cualquier IP cada 15 minutos
    register_per_hour: int = 5  # altas por IP
    chat_per_minute: int = 8  # por usuario
    chat_per_day: int = 200  # total del servicio: protege la cuota del proveedor

    @field_validator("database_url")
    @classmethod
    def _use_psycopg3(cls, value: str) -> str:
        # Los proveedores entregan postgres:// o postgresql://, que SQLAlchemy abriría con psycopg2.
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix) :]
        return value

    @field_validator("jwt_secret")
    @classmethod
    def _safe_secret(cls, value: str) -> str:
        if value in _PUBLIC_SECRETS or len(value) < 32:
            logging.getLogger("electra").warning(
                "JWT_SECRET ausente o inseguro: uso uno aleatorio; las sesiones se cierran al reiniciar."
            )
            return secrets.token_urlsafe(48)
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
