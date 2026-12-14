from langchain_openai import ChatOpenAI

from app.config import get_settings


def get_llm() -> ChatOpenAI:
    s = get_settings()
    if not s.openrouter_api_key:
        raise RuntimeError("Falta OPENROUTER_API_KEY en el .env")
    fallbacks = [m.strip() for m in s.chat_fallback_models.split(",") if m.strip()]
    # OpenRouter acepta como máximo 3 modelos en total
    extra = {"models": [s.chat_model, *fallbacks][:3]} if fallbacks else {}
    return ChatOpenAI(model=s.chat_model, api_key=s.openrouter_api_key, base_url=s.openrouter_base_url,
                      temperature=0.2, max_retries=2, timeout=90, extra_body=extra)
