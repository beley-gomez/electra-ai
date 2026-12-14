# Despliegue en Railway

El repositorio incluye `railway.json` y `.python-version`. **Esta configuración todavía no se ha probado en Railway.**

1. Crea un proyecto y añade un servicio **PostgreSQL**.
2. Añade un servicio desde tu repositorio de GitHub.
3. Define las variables del servicio web:

| Variable | Valor |
|---|---|
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` |
| `OPENROUTER_API_KEY` | tu clave |
| `JWT_SECRET` | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `CHAT_PER_DAY` | según tu cupo, p. ej. `40` con modelos gratuitos |

4. Genera un dominio público.
5. Crea el administrador desde una consola del servicio: `python -m scripts.create_admin tu@correo.com`.

Al arrancar se aplican las migraciones y, si la base está vacía, se cargan los datos de demo.

## Antes de compartir el enlace

- La cuenta `demo@electra.ai` es pública: cualquiera puede leer y escribir en sus conversaciones.
- `--forwarded-allow-ips='*'` confía en la cabecera `X-Forwarded-For`. Si el proxy no la sobrescribe, los límites por IP se pueden esquivar; los límites por correo y el total diario de mensajes siguen aplicando.
- El límite de peticiones vive en memoria: usa una sola instancia.
