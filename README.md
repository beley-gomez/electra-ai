# ElectraAI

Agente de atención al cliente para comercio electrónico. Consulta pedidos, busca productos, responde sobre las políticas de la tienda y, cuando no puede resolver algo, registra una solicitud para una persona del equipo.

Incluye una tienda de demostración ("Voltaje") con el chat integrado y un panel de administración para el negocio.

![CI](https://github.com/beley-gomez/electra-ai/actions/workflows/ci.yml/badge.svg)

**Stack:** LangGraph, FastAPI, PostgreSQL, RAG con embeddings, modelos vía OpenRouter y una interfaz web sin paso de compilación (HTML, CSS y JavaScript).

![Tienda con el chat de ElectraAI mostrando el recibo de un pedido](docs/img/tienda.png)

| Panel de administración | Chat en el móvil |
|---|---|
| ![Resumen del panel](docs/img/panel.png) | <img src="docs/img/movil.png" alt="Chat en un teléfono" width="240"> |

*Capturas con datos de demo. Las conversaciones con el agente son respuestas reales del modelo; las cifras del panel vienen de actividad de prueba.*

## Qué hace

| Capacidad | Cómo funciona |
|---|---|
| Estado de pedidos | El agente consulta solo los pedidos del usuario autenticado. |
| Búsqueda de productos | Texto más similitud semántica: "auriculares" encuentra "Audífonos inalámbricos". |
| Políticas de la tienda (RAG) | Responde a partir de la base de conocimiento y cita la fuente. |
| Traspaso a una persona | Guarda una solicitud en la base de datos y entrega su número. |
| Memoria | La conversación se guarda por usuario e hilo. |
| Seguimiento | El cliente puede preguntar por solicitudes anteriores y leer la respuesta del equipo. |
| Transparencia | La interfaz muestra un "recibo" con los datos que el agente consultó. |
| Valoración | 👍 / 👎 en cada respuesta. |
| Streaming | La respuesta aparece a medida que se genera. |
| Límites | Intentos de login, altas y mensajes, para proteger las cuentas y la cuota del modelo. |
| Respaldo sin embeddings | Si ese servicio falla, políticas y catálogo se buscan por palabras. |

## Panel de administración

Disponible en `/admin`. No existe ninguna cuenta de administrador por defecto; créala así:

```bash
python -m scripts.create_admin tu@correo.com   # pide la contraseña (mínimo 10 caracteres)
```

| Sección | Qué permite |
|---|---|
| Resumen | Ventas, pedidos, clientes, solicitudes abiertas, satisfacción, qué le piden al agente y poco stock. |
| Pedidos | Crear pedidos y cambiar estado y entrega. El stock se ajusta solo. |
| Productos | Crear, editar y ocultar. Se re-indexan para la búsqueda. |
| Solicitudes | Atender los traspasos; el cliente recibe la respuesta al preguntar al agente. |
| Conocimiento | Editar las políticas que lee el agente. |
| Clientes | Actividad por cliente. |
| Conversaciones | Leer cada hilo, con las herramientas usadas y las valoraciones. |

## Puesta en marcha

Necesitas Python 3.13, PostgreSQL en ejecución y una clave de [OpenRouter](https://openrouter.ai). Si usas Android, sigue la [guía para Termux](docs/termux.md).

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

createdb electra
cp .env.example .env        # completa OPENROUTER_API_KEY, DATABASE_URL y JWT_SECRET

python -m scripts.seed      # tablas, datos de demo e índices de embeddings
python main.py              # http://localhost:8000
```

### Sin PostgreSQL

Para verlo rápido sirve SQLite: omite `createdb` y pon en `.env`:

```
DATABASE_URL=sqlite:///electra.db
```

Entra con el botón **"Entrar con la cuenta demo"** (`demo@electra.ai` / `demo12345`).

### Preguntas para probar

- ¿Dónde está mi pedido 5359139619113?
- ¿Y cuánto me costó?
- ¿Cuántos días tengo para devolver un producto?
- Quiero unos audífonos
- Los quiero comprar

## Configuración

| Variable | Para qué sirve |
|---|---|
| `OPENROUTER_API_KEY` | Obligatoria para chatear. Sin ella, `/chat` responde 503. |
| `DATABASE_URL` | Conexión a PostgreSQL (`postgresql+psycopg://...`). |
| `JWT_SECRET` | Firma de las sesiones: aleatorio, de 32 caracteres o más. Si falta, se genera uno temporal. |
| `CHAT_MODEL` | Modelo principal. Debe admitir llamadas a herramientas. |
| `CHAT_FALLBACK_MODELS` | Respaldo separado por comas. OpenRouter admite 3 modelos en total. |
| `EMBEDDING_MODEL` | Modelo de embeddings para el RAG y el catálogo. |
| `CHAT_PER_MINUTE`, `CHAT_PER_DAY` | Mensajes por usuario y minuto, y total diario del servicio (0 desactiva). |
| `LOGIN_ATTEMPTS` | Intentos de login por correo e IP cada 15 minutos. |

Los valores de `.env.example` usan modelos gratuitos. Si cambias `EMBEDDING_MODEL`, vuelve a ejecutar el seed.

## API

La referencia interactiva está en `http://localhost:8000/docs`. Las rutas marcadas con sesión requieren `Authorization: Bearer <token>`.

| Método y ruta | Sesión | Descripción |
|---|---|---|
| `POST /auth/register` | No | `{email, name, password}`; devuelve un token. |
| `POST /auth/login` | No | `{email, password}`; devuelve un token. |
| `GET /me` | Sí | Datos del usuario. |
| `POST /chat` | Sí | `{message, thread_id?}`; devuelve `reply`, `message_id` y `tools`. |
| `POST /chat/stream` | Sí | Igual que `/chat`, un evento JSON por línea (`token`, `tool`, `reset`, `done`, `error`). |
| `GET /chat/history?thread_id=` | Sí | Mensajes del hilo, con las herramientas usadas. |
| `POST /feedback` | Sí | `{message_id, helpful}`. |
| `GET /products` | No | Catálogo. |
| `GET /health` | No | Estado del servicio. |
| `/api/admin/*` | Admin | Panel de administración (ver `/docs`). |

## Pruebas

```bash
python -m pytest -q
```

Las pruebas usan SQLite en memoria, un LLM guionizado y embeddings locales, así que no necesitan red ni clave. Cubren autenticación, aislamiento de pedidos entre usuarios, herramientas, memoria, búsqueda semántica, traspaso, errores del proveedor, streaming, límites de peticiones, migraciones, el límite de iteraciones del agente y los permisos del panel.

No sustituyen a una prueba contra PostgreSQL y un modelo real: SQLite no detectó un desbordamiento de entero que PostgreSQL sí.

## Evaluación del agente

20 casos en `evals/cases.json` comprueban qué herramienta usa y qué dice (o no debe decir): pedidos ajenos, promesas falsas, cancelaciones, erratas y sinónimos.

```bash
python -m evals.run --limit 5          # contra el modelo real configurado en .env
```

Cada caso gasta varias peticiones; los 20 pueden superar el cupo diario de un modelo gratuito. **Última ejecución (14 de diciembre de 2026):** 20 de 20 casos aprobados con los modelos gratuitos, en dos tandas. La cuota de embeddings estaba agotada, así que los casos de políticas y catálogo usaron la búsqueda por palabras: el resultado no mide la búsqueda semántica.

## Migraciones

El esquema se gestiona con Alembic y se aplica solo al arrancar. Después de cambiar un modelo:

```bash
alembic revision --autogenerate -m "describe el cambio"
alembic upgrade head
```

## Despliegue

Es un proyecto de demostración y se ejecuta en local. [docs/despliegue.md](docs/despliegue.md) describe cómo se desplegaría; esa configuración no se ha probado.

## Estructura

```
app/
  agents/    grafo LangGraph, prompt y servicio de chat
  tools/     herramientas del agente
  api/       rutas de administración
  rag/       embeddings y recuperación
  memory/    historial de conversación
  static/    tienda, chat y panel
  ratelimit.py  límite de peticiones
  main.py    API FastAPI
scripts/     datos de demo y alta de administradores
migrations/  esquema de base de datos (Alembic)
evals/       evaluación del agente
tests/       pruebas
docs/        arquitectura, despliegue y guía para Termux
```

Más detalle en [docs/arquitectura.md](docs/arquitectura.md).

## Limitaciones conocidas

Es un proyecto de portafolio, todavía no listo para producción.

- **Sin demo publicada.** Está pensado para ejecutarse en local.
- **Sin compras.** El agente no procesa pagos ni modifica pedidos; los pedidos se crean desde el panel.
- **Cupo diario de los modelos gratuitos.** OpenRouter limita las peticiones `:free` por día. Al agotarlo, el chat puede dejar de responder hasta el día siguiente; sin embeddings, la búsqueda es por palabras y entiende menos sinónimos.
- **Seguridad:** los tokens se guardan en `localStorage` y la cuenta demo de cliente es pública.
- **Límites en memoria:** valen para una sola instancia y se reinician con el servidor.
- **Modelos gratuitos:** pueden saturarse (la API responde 502), tardan varios segundos y el proveedor puede registrar las peticiones. No envíes datos reales.
- **RAG a pequeña escala:** la similitud se calcula en memoria con numpy. Para miles de documentos convendría `pgvector`.

## Próximos pasos

1. Comparar modelos con la evaluación y con la búsqueda semántica activa.
2. Mover los tokens a cookies `httpOnly`.
3. Registro de latencia y coste por conversación.

## Licencia

[MIT](LICENSE)
