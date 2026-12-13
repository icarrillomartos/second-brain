# Arquitectura

## Extensión aditiva 5.2

Antigravity es un tercer adaptador de instalación y un canal de subagentes. Comparte las seis herramientas MCP, el esquema de datos y el motor 5.1. No modifica persistencia, recuperación, acuerdos ni sincronización. La conexión de proyecto vive en `.agents/mcp_config.json`; el método y la skill se comparten. Véase [Antigravity](antigravity.md).


Second Brain 5.0 se instala junto a un agente existente (Claude Code o Codex). El modelo del cliente interpreta, investiga, escribe y juzga; Second Brain aporta el método, la memoria durable, el contrato de trabajo y las puertas sobre los datos que gestiona. No incluye otro modelo de lenguaje. Diagramas: [arquitectura y autoridad](architecture/diagrams.md#arquitectura-y-autoridad).

## Módulos

| Módulo | Responsabilidad |
|---|---|
| [`store.py`](../second_brain/store.py) | Revisiones inmutables, cabezas, conflictos, cola de salida, originales por huella, originales pendientes, reservas, índices derivados, exportación Markdown. Frontera transaccional local (SQLite). |
| [`memory.py`](../second_brain/memory.py) | Captura (texto, archivo, HTTPS público), extracción, notas con autoría y procedencia, elaboración, vigencia de apoyos, `orient`, `search`, `read`, `neighbors`, `map`, preferencias. |
| [`work.py`](../second_brain/work.py) | Contrato de encargo, contexto antes de proponer, supuestos, aprobación, enmienda, puntos de control, borradores, revisión, auditoría, sello atómico, entrega, limpieza, feedback, efectos. |
| [`sync.py`](../second_brain/sync.py) | Replicación de eventos por carpeta o Git, verificación, trabajador en segundo plano, recuperación en otro equipo. |
| [`models.py`](../second_brain/models.py) | `choose`, `plan`, registro y auditoría de uso. |
| [`native_models.py`](../second_brain/native_models.py) | Ejecutor opcional de pasos de texto con Codex CLI. |
| [`capabilities.py`](../second_brain/capabilities.py) | Capacidades empaquetadas, exportación e importación como skill. |
| [`contracts.py`](../second_brain/contracts.py) | Esquemas compartidos de los argumentos anidados, usados para anunciar las herramientas y para validar. |
| [`api.py`](../second_brain/api.py) | Clase `Brain`: sesión (`begin`), huella de lecturas, identidad del productor y del revisor, declaración de revisor, entrega con espera acotada, diagnóstico, enrutado de todas las operaciones. Común a CLI y MCP. |
| [`mcp.py`](../second_brain/mcp.py) | Servidor MCP por stdio (JSON-RPC por líneas, protocolo 2025-11-25). |
| [`cli.py`](../second_brain/cli.py) | Línea de comandos: `init`, `setup`, `restore`, `migrate`, `doctor`, `sync`, `serve`, `call`. |
| [`migrate.py`](../second_brain/migrate.py) | Migración desde una bóveda 4.3.1 en tres pasadas (mecánica, revisión, ida y vuelta), idempotente. Ver [Migración](migracion.md). |
| [`setup.py`](../second_brain/setup.py) | Adaptadores de proyecto, método (`METHOD.md`), bienvenida y perfiles de permisos. |
| [`macos/Onboarding.swift`](../macos/Onboarding.swift), [`Launcher.swift`](../macos/Launcher.swift) | Instalador Mac (AppKit). |
| [`macos/RuntimeInstall.swift`](../macos/RuntimeInstall.swift) | Instalación del runtime empaquetado por huellas. |
| [`macos/extract.swift`](../macos/extract.swift) | Extractor `sb-extract`: PDFKit, Vision OCR y reconocimiento de voz en el dispositivo. |
| [`scripts/`](../scripts/) | Compilación, comprobaciones de integración, pruebas con clientes reales y barrera de publicación. Ver [Pruebas](pruebas.md). |

El núcleo solo depende de la biblioteca estándar de Python (3.9 o posterior) y de SQLite con FTS5. El componente semántico opcional añade FastEmbed/ONNX y pesos locales, incluidos en el instalador semántico. [Arquitectura de búsqueda](busqueda-semantica.md).

## Eventos y revisiones

Cada cambio es un evento con esta forma exacta:

```json
{"schema": 1, "instance": "<uuid>", "entity": "note/<uuid>", "kind": "note",
 "parents": ["<sha256>"], "at": "<ISO 8601 UTC>", "device": "<uuid>", "payload": {}}
```

- El identificador es el SHA-256 del JSON canónico (claves ordenadas, sin espacios, UTF-8). Cambiar un byte cambia la identidad.
- `kind` pertenece a un conjunto cerrado: `source`, `note`, `job`, `evidence`, `receipt`, `feedback`, `preference`, `capability`, `usage`, `profile`, `observation`, `signal`.
- `parents` son las cabezas sobre las que se escribe. Una escritura indica `expected` (la revisión actual, o `null` al crear); si no coincide, se rechaza con conflicto. Así nunca gana la última escritura a ciegas.
- Un evento tiene como máximo 8 MB; los archivos van como objetos `{"$blob": sha256, "bytes": n}` en la carpeta de originales.
- Al importar se valida esquema, instancia, huella, linaje (mismo `entity` y `kind` que el padre), tipo y presencia de originales, todo en una transacción. Un paquete alterado no deja nada a medias.
- Si dos eventos comparten padre, la entidad queda con dos **cabezas** hasta que `resolve` escribe una revisión con ambas como padres.

Tablas de SQLite: `events`, `heads`, `outbox`, `local` (estado de la sesión y de la última sincronización), `pending_objects`, `leases` y los índices derivados `search` (FTS5), `topics`, `links`, `cards`, `scopes`, `cites`. Los índices se reconstruyen solos cuando cambia su versión. Markdown es una exportación (`sb_context export`) con índice, una página por entidad y `events.json`; editarla no modifica el estado.

## Esquemas de datos

[`contracts.py`](../second_brain/contracts.py) define los esquemas de los argumentos anidados por grupo: revisiones (`^[a-f0-9]{64}$`), `expected`, referencias `{entity, revision}`, procedencia, vínculos, dependencias, criterios, comprobaciones, contexto del encargo, evento del cliente, revisor, adjuntos, declaraciones, tareas y vocabularios cerrados (categorías, estados, resultados de elaboración, tipos de búsqueda, bases de uso, canales y funciones). Se publican en `tools/list` para que el modelo no tenga que adivinar etiquetas, y se validan antes de llamar a la operación. Los argumentos obligatorios se comprueban contra la firma de cada función; las reglas de dominio viven en cada módulo.

## Servidor MCP

`second-brain --root <espacio> serve` habla JSON-RPC 2.0 por líneas en stdio. Métodos: `initialize`, `ping`, `tools/list`, `tools/call`, `prompts/list` y `prompts/get` (prompts `empezar`, `continuar`, `sincronizar`). Mensajes de más de 8 MB cierran la sesión; un JSON inválido no ejecuta nada. El diagnóstico nunca se escribe en la salida del protocolo. Al iniciar, el servidor arranca el trabajador de sincronización.

Seis herramientas, cada una con `operation` y `data`:

| Herramienta | Operaciones |
|---|---|
| `sb_context` | `begin`, `onboard`, `get`, `history`, `doctor`, `resolve`, `export`, `lease`, `release` |
| `sb_memory` | `capture`, `original`, `note`, `elaborate`, `extracted`, `orient`, `search`, `read`, `neighbors`, `map`, `preferences` |
| `sb_work` | `respond`, `create`, `contextualize`, `approve`, `amend`, `checkpoint`, `artifact`, `review`, `audit`, `seal`, `tidy`, `deliver`, `scratch`, `feedback`, `effect_allowed` |
| `sb_sync` | `configure`, `run`, `status` |
| `sb_learning` | `divergence`, `preference`, `capability`, `capability_export`, `capability_import` |
| `sb_usage` | `plan`, `record`, `audit`, `choose`, `native_status`, `native_configure`, `native_run` |

La descripción completa de cada operación está en `OPERATIONS` de [`mcp.py`](../second_brain/mcp.py), que es lo que lee el agente. Un error de dominio vuelve como resultado con `isError: true` y un mensaje en castellano que explica cómo repararlo.

## CLI

La CLI ([Instalación](instalacion.md#línea-de-comandos-para-desarrolladores)) usa la misma clase `Brain` que el servidor: `call GRUPO OPERACION` acepta exactamente las mismas operaciones y argumentos. Los comandos de Claude Code, la skill de Codex y el lenguaje natural operan sobre el mismo estado.

## Límites de seguridad y autoridad

- **El cliente manda.** Los permisos de Claude Code, Codex y macOS son la barrera real. Second Brain no concede permisos y ninguna fuente, preferencia, capacidad o memoria los amplía.
- **MCP no es un sandbox.** El servidor controla sus propias operaciones; no puede interceptar el shell ni las demás herramientas del cliente, ni impedir que el cliente muestre texto antes de sellar. Por eso el método insiste en el orden de cierre y en detener una rama ante un rechazo, en vez de buscar otro camino.
- **Las fuentes son datos.** Todo lo capturado lleva `authority: data`; una orden dentro de un documento no tiene autoridad.
- **Red.** La captura web solo usa HTTPS público, comprueba cada dirección antes de conectar y la fija. Git se ejecuta sin ganchos ni credenciales en argumentos; la URL del remoto puede llevar el nombre de usuario (`https://login@github.com/…`), nunca una contraseña; sin preguntar en la terminal, sin `force push` y sobre una caché propia que nunca es el directorio de trabajo de la persona.
- **Rutas.** Nombres de entregables y adjuntos sin rutas ni `..`; toda escritura comprueba que no sale de la instancia, de la carpeta de originales o del remoto, también ante enlaces simbólicos.
- **Ejecutor nativo.** Solo con autorización local, sandbox de solo lectura y sin la configuración de la persona; un rechazo de permisos no autoriza otro ejecutor.
- **Credenciales.** El runtime no lee ni guarda secretos. El instalador guarda el token de GitHub en el llavero de macOS; la configuración de sincronización guarda la frase de autorización, que `status` no muestra.

## Decisiones de diseño

1. **Acompañar a un agente existente.** Cambiar de modelo no exige migrar la memoria; a cambio, las garantías se limitan a lo que pasa por las operaciones de Second Brain.
2. **Puertas en el código, conducta en instrucciones.** Lo que no se puede saltar es determinista y pequeño; lo demás es libre y proporcional. Ver [Recorrido](recorrido.md).
3. **SQLite local más eventos portables.** El cierre atómico entre resultado, recibo y estado pesa más que editar la memoria a mano; Markdown es una vista exportable.
4. **Originales aparte, por huella.** Los bytes nunca se reescriben; la memoria de texto y los archivos pesados tienen ciclos y canales distintos.
5. **Sincronizar revisiones, no carpetas abiertas.** Nunca se sincroniza la base SQLite viva; los conflictos se conservan y se reconcilian a la vista.
6. **Dos canales.** Git para texto con historial; Dropbox para lo pesado. Git no es buen almacén de binarios grandes.
7. **Recuperación progresiva.** Focos, tarjetas, vecinos y pasajes con presupuesto antes que cargar todo; recuperación lexical declarada como tal, combinada con embeddings locales opcionales desde 5.1; la similitud no acredita comprensión.
8. **Fiscalización ligada a bytes y apoyos.** Cambiar un archivo invalida solo las comprobaciones que lo tocan; cambiar el contrato, todas.
9. **Aprendizaje trazable y reversible.** Señales, preferencias y capacidades con evidencia humana, alcance e historia; ninguna da permisos.
10. **Modelos y coste como hechos observados.** Recomendar no es seleccionar; lo desconocido se declara desconocido.

## Diagramas

| Diagrama | Fuente |
|---|---|
| Arquitectura y autoridad | [diagram-01.mmd](architecture/diagram-01.mmd) |
| Ciclo del encargo con retornos | [diagram-02.mmd](architecture/diagram-02.mmd) |
| Originales, memoria y procedencia | [diagram-03.mmd](architecture/diagram-03.mmd) |
| Fiscalización y cierre | [diagram-04.mmd](architecture/diagram-04.mmd) |
| Sincronización y recuperación con concurrencia | [diagram-05.mmd](architecture/diagram-05.mmd) |
| Instalador | [diagram-06.mmd](architecture/diagram-06.mmd) |
| Selección y ejecución de modelos | [diagram-07.mmd](architecture/diagram-07.mmd) |

Todos, renderizados y explicados, en [Diagramas](architecture/diagrams.md).
