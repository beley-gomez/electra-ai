# Arquitectura

## Vista general

```mermaid
flowchart LR
    UI[Tienda y chat<br/>HTML + JS] -->|JSON + JWT| API[FastAPI]
    ADM[Panel /admin] -->|JSON + JWT de admin| API
    API --> DB
    API --> SVC[Servicio de chat]
    SVC --> G[Grafo LangGraph]
    G --> LLM[OpenRouter<br/>chat]
    G --> T[Herramientas]
    T --> DB[(PostgreSQL)]
    T --> EMB[OpenRouter<br/>embeddings]
    SVC --> DB
```

## El grafo del agente

Es un bucle de razonamiento y acción (`app/agents/graph.py`):

```mermaid
flowchart TD
    START([inicio]) --> agent
    agent -->|pide herramientas| tools
    tools --> agent
    agent -->|responde| END([fin])
```

- `agent` llama al modelo con el prompt del sistema y la conversación.
- `tools` ejecuta las herramientas que el modelo pidió y le devuelve el resultado.
- El bucle tiene un límite de 10 pasos. Si lo alcanza, el cliente recibe una respuesta que ofrece atención humana.

## Qué ocurre en cada mensaje

1. La API valida el token y obtiene el usuario.
2. Se cargan los últimos 12 mensajes del hilo (`history_window`).
3. Se guarda el mensaje del cliente.
4. Se crean las herramientas atadas a ese usuario y se ejecuta el grafo.
5. Se guarda la respuesta junto con los resultados de las herramientas.
6. La API devuelve el texto y esos resultados, que la interfaz dibuja como recibos.

`/chat` y `/chat/stream` comparten el mismo código (`stream_chat`). El segundo envía un JSON por línea; si el modelo escribe algo y después decide usar una herramienta, emite `reset` para descartar ese texto.

## Herramientas

| Herramienta | Entrada | Acceso a datos |
|---|---|---|
| `search_products` | `query`, `max_price?` | Catálogo |
| `get_order_status` | `order_ref` | Pedidos del usuario |
| `list_my_orders` | ninguna | Pedidos del usuario |
| `search_knowledge_base` | `question` | Políticas de la tienda |
| `request_human_agent` | `summary` | Crea una solicitud |
| `list_my_tickets` | ninguna | Solicitudes del usuario y respuestas del equipo |

## Recuperación (RAG)

- Cada documento y producto se convierte en un vector, que se guarda como JSON en PostgreSQL.
- La consulta se compara por similitud coseno en numpy. No requiere extensiones.
- Cada vector registra con qué modelo se generó, para no mezclar espacios distintos.
- La búsqueda de productos combina coincidencia de texto y similitud (umbral 0.24, ajustado con frases de prueba). Si falla el servicio de embeddings, queda la búsqueda por texto.
- Sin `OPENROUTER_API_KEY` se usa un embedder local de prueba, que no es semántico.

## Modelo de datos

```mermaid
erDiagram
    users ||--o{ orders : tiene
    products ||--o{ orders : "aparece en"
    products ||--o{ product_embeddings : indexa
    users ||--o{ chat_messages : escribe
    chat_messages ||--o{ feedback : recibe
    users ||--o{ support_tickets : abre
    kb_documents {
        string title
        text content
        string embedder
        json embedding
    }
```

## Panel de administración

`app/api/admin.py` agrupa las rutas bajo `/api/admin`. El rol se exige en el router completo, no ruta por ruta, y solo `scripts/create_admin.py` puede concederlo: el registro público lo ignora.

- El stock se descuenta con un `UPDATE` condicional para no vender dos veces la última unidad; cancelar un pedido lo repone una vez.
- Los productos no se borran, se ocultan, porque hay pedidos que los referencian.
- Si falla el servicio de embeddings, un producto se guarda sin indexar; un documento de conocimiento no se guarda.

## Decisiones

| Decisión | Motivo | Coste |
|---|---|---|
| Herramientas creadas por petición | El modelo nunca elige de qué usuario son los datos. | Se reconstruye el grafo en cada mensaje. |
| Vectores en JSON, sin `pgvector` | Funciona en Termux sin compilar extensiones. | No escala a miles de documentos. |
| Memoria en tablas propias | El historial es consultable y lo usa también la interfaz. | No se usa el checkpointer de LangGraph. |
| Respaldo de modelos en OpenRouter | Los modelos gratuitos se saturan. | Máximo 3 modelos. |
| Interfaz sin framework | No hay compilación y la sirve FastAPI. | Más código manual si crece. |

## Sin servicio de embeddings

Si la llamada falla, `app/rag/keywords.py` ordena políticas y productos por las raíces de palabra que comparten con la consulta. El seed guarda las políticas sin vector y las indexa cuando se vuelve a ejecutar con cuota.

## Seguridad

- Límite de peticiones con ventana deslizante en `app/ratelimit.py`: login por correo+IP, por IP y por correo; altas por IP; chat por usuario y total diario.
- El esquema de la base se versiona en `migrations/`; una prueba falla si se separa de los modelos.
- Contraseñas con bcrypt y sesiones con JWT (24 horas).
- Las consultas de pedidos filtran por el usuario autenticado; hay una prueba con dos cuentas.
- Todas las rutas de administración responden 401 sin sesión y 403 a un cliente, con prueba por ruta.
- La tienda y el panel escriben el texto del modelo y de los clientes como nodos de texto, no como HTML.
- Pendiente: ver "Limitaciones conocidas" en el [README](../README.md).
