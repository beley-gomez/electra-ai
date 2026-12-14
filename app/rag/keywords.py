"""Búsqueda por palabras: respaldo cuando el servicio de embeddings no responde."""
import re
import unicodedata

# Palabras frecuentes que no dicen de qué trata la pregunta.
_COMMON = set(
    "algo como con cual cuales cuando cuanto cuantos del desde donde esta este estos hay las los mas para pero por "
    "porque puedo que quien quiero son sus tengo tiene tienen una uno unos unas venden producto productos tienda".split()
)


def _stems(text: str) -> set[str]:
    """Raíces sin tildes: 'devolver' y 'devoluciones' coinciden en 'devol'."""
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    words = (w for w in re.findall(r"[a-z0-9]+", plain) if len(w) >= 3 and w not in _COMMON)
    return {w.replace("ue", "o")[:5] for w in words}  # "devuelvo" -> "devol"


def rank(query: str, items: list, title_of, body_of, k: int = 3) -> list[tuple[float, object]]:
    """Los `k` elementos con palabras en común con la consulta; las del título valen el triple."""
    wanted = _stems(query)
    scored = [(3 * len(wanted & _stems(title_of(i))) + len(wanted & _stems(body_of(i))), i) for i in items]
    return sorted((s for s in scored if s[0] > 0), key=lambda s: -s[0])[:k]
