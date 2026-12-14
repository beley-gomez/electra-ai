"""Punto de entrada: `python main.py` levanta la API en el puerto 8000."""
import uvicorn

from app.main import app  # noqa: F401  (uvicorn también lo carga como "main:app")

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
