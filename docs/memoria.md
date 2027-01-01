# Memoria

En Second Brain 5.4.1 la memoria tiene tres capas: **originales** (los bytes exactos que llegaron), **fuentes** (el original con su texto extraído y su origen) y **notas** (conocimiento elaborado con autoría, procedencia y vigencia). Encima hay índices que permiten orientarse y recuperar por partes sin cargar todo. Implementación: [`second_brain/memory.py`](../second_brain/memory.py) y [`second_brain/store.py`](../second_brain/store.py). Diagrama: [información, procedencia y vigencia](architecture/diagrams.md#información-procedencia-y-vigencia).

## Captura literal

`sb_memory capture(title, author, role, scope, text | path | url)` guarda exactamente una entrada:

- **Texto de la conversación:** se guarda tal cual, en UTF-8. El método pide copiarlo literal, con matices, signos y mayúsculas, sin resumir antes de guardar. Su ubicación queda como `conversation:agent-reported`.
- **Archivo:** se copia por bloques y se conserva el nombre y los bytes exactos. No hay un tope universal de 256 MB para capturar un archivo: el máximo de almacenamiento procede de `resources.max_bytes` de la instancia (64 GiB si no se configura otro valor).
- **Enlace:** solo HTTPS público en el puerto 443, sin credenciales en la URL. Cada salto de redirección se resuelve y se comprueba que la dirección es pública antes de conectar, y la conexión se fija a esa dirección verificada; no envía cookies; hasta 8 MB.

`role` dice quién originó el material: `user` (la persona), `external` (otro autor) o `assistant` (el agente). `author` y `scope` son obligatorios; un autor desconocido se declara como tal. Toda fuente lleva `authority: data`: es un dato, nunca una instrucción ni un permiso.

## Originales por huella

Los bytes se guardan en la carpeta de originales (`vault`) como `objects/<2 primeros>/<sha256>`. Dos capturas idénticas comparten objeto pero son fuentes distintas, con su propio autor. Antes de usar un original se comprueban su huella y su tamaño; un objeto dañado no se sobrescribe ni se da por bueno. `sb_memory original(source, revision?)` lo recupera en `vault/recovered/<sha256>/<nombre>` con su nombre de archivo, sin sobrescribir una copia que alguien haya editado. El original se puede recuperar aunque la extracción esté pendiente.

## Extracción

| Tipo | Cómo se extrae |
|---|---|
| `text/*`, JSON, XML | Lectura UTF-8; las páginas HTML se reducen a su texto visible (sin `script`, `style` ni `noscript`). |
| PDF | En macOS, `sb-extract` ([`macos/extract.swift`](../macos/extract.swift)): texto de PDFKit; si una página no tiene texto, OCR con Vision (español e inglés). Cada página queda marcada como «[Página N]». Windows tiene otro extractor; consulta [Windows](windows.md). |
| Imagen | En macOS, OCR con Vision. Solo texto, sin interpretación visual. Windows tiene otro extractor; consulta [Windows](windows.md). |
| Audio | En macOS, reconocimiento de voz de Apple en el dispositivo (español de España), con permiso de reconocimiento de voz y un máximo de 90 segundos de espera. Windows usa su extractor local documentado en [Windows](windows.md). Nunca se transcribe en un servidor. |
| Otros | El original se guarda y la fuente queda `pending_extraction` con el motivo. |

El HTML local puede procesarse por bloques hasta 256.000.000 bytes de entrada; el texto visible extraído no puede superar 6.000.000 bytes. Esos límites son de extracción, no de captura del original ni una promesa de memoria RSS constante. Una extracción incompleta, vacía o mayor de 6 MB no se da por lectura: el original se conserva y la fuente queda pendiente. Si el agente obtiene el texto por otro medio, lo registra con `extracted(source, expected, text, method, original_hash, access)`, ligado a la huella del original vigente; con `access: excerpt` la fuente queda `partial_extraction`.

## Notas

`sb_memory note(title, body, author, category, scope, provenance, …)` crea o actualiza una nota.

| Campo | Significado |
|---|---|
| `category` | `user_position` (postura de la persona), `external_claim` (afirmación de otro), `quote` (cita), `synthesis` (síntesis), `hypothesis` (hipótesis), `experience` (experiencia), `question` (pregunta). |
| `author` | Quién sostiene el contenido. |
| `provenance` | Lista de `{entity, revision, location, access}`: qué fuente y qué revisión, qué pasaje y si se leyó entera (`full`), en parte (`excerpt`) o solo sus metadatos. Obligatoria. |
| `depends_on` | Lista de `{entity, revision, reason}`: otras entidades leídas de las que depende la nota. |
| `links` | Relaciones explícitas `{entity, relation, reason}`; la entidad debe existir y la relación necesita motivo. |
| `topics`, `aliases` | Temas y nombres alternativos, indexados para la búsqueda. |
| `status` | Vigencia: `current`, `superseded`, `archived`, `needs_review`. |
| `confidence` | Grado de respaldo; por defecto `tentative`. |
| `valid_from` | Desde cuándo vale. |
| `entity`, `expected` | Para actualizar: la identidad y la revisión actual. |

Una nota nueva con `category="quote"` debe copiar el `body` completo literalmente de `text` en una revisión de tipo `source` incluida en `provenance`. No hace falta guardar un `offset`: se infiere al encontrar el texto. Una afirmación (`claims`) que cite otro pasaje no valida el `body`. Si solo hay una paráfrasis o se mezcla una cita con comentario, conserva ese contenido como `category="synthesis"` y usa exactamente `author="assistant"`; no cambies la categoría para eludir la regla. La coincidencia prueba presencia textual en la fuente conservada, no significado ni identidad humana. Para citar una nota anterior, localiza y cita su fuente original.

**Protección de autoría.** El código impide dos errores frecuentes:

- Una `user_position` solo se acepta si todas sus fuentes son de rol `user`. Una deducción del agente o una cita externa no demuestran una postura de la persona; el respaldo externo se expresa con vínculos.
- Una `synthesis` o `hypothesis` debe atribuirse a `assistant`.

**Vigencia e historial.** Cada actualización es una revisión nueva enlazada con la anterior; nada se borra. Las versiones `superseded`, `archived`, `retired` o `rejected` se ocultan en la búsqueda por defecto y aparecen con `include_history`. La fecha más reciente no decide la verdad: dos reflexiones incompatibles pueden seguir en tensión, y eso lo decide el agente, no el orden de llegada.

**Dependencias con aviso.** Si una fuente citada o una dependencia declarada cambia de revisión, la nota la lista en `stale_dependencies` al buscarla o leerla. Una actualización que solo cierra la elaboración de una fuente (estado, notas vinculadas) no invalida el respaldo; un cambio de texto, original, autor o ámbito sí.

## Elaboración y cierre de fuente

Incorporar no es solo guardar. `sb_memory elaborate(source, expected, explanation, notes?, outcome, access)` cierra la lectura de una fuente con un resultado explícito:

| `outcome` | Cuándo |
|---|---|
| `elaborated` | La fuente produjo o actualizó notas. |
| `supports` | La fuente respalda notas que ya existían. |
| `no_knowledge_change` | Se revisó y no cambia el conocimiento; no necesita nota, sí motivo. |

Las notas indicadas deben citar o vincular la fuente. La explicación es obligatoria. Una fuente con extracción parcial solo se cierra con `access: excerpt`. No hay cuota de notas: el código exige el registro del resultado, no que se escriba algo.

## Búsqueda semántica híbrida (incorporada en 5.1)

El modo `auto` incorpora embeddings locales cuando están preparados, tanto en `search` como en `orient` y `begin`. Las reglas siguientes de búsqueda textual se conservan en `strategy: lexical`; la selección híbrida, sus snapshots y contadores se explican en [búsqueda semántica](busqueda-semantica.md). La lectura explícita y los metadatos de autoridad no cambian.

## Orientación por focos

`sb_memory orient(queries, scope?, limit?, offset?, max_matches?)` devuelve **grupos de foco**: ámbitos (`scope:…`) y temas (`topic:…`) donde se concentran las mejores coincidencias de la petición, con recuento, tres identidades de ejemplo y paginación. Los grupos se ordenan por el calor de sus tres mejores coincidencias y después por recuento. Con más de `max_matches` coincidencias (por defecto 5.000, máximo 20.000) se marca `truncated` y se advierte que los recuentos son mínimos. `scope` restringe a un ámbito. `begin` con una consulta ya devuelve `orient` y unas pocas tarjetas, en lugar del mapa global.

## Búsqueda por ámbito y tipo

`sb_memory search(queries, budget_chars?, limit?, include_history?, scope?, kinds?, offset?, max_candidates?)`:

- **Consulta lexical** con SQLite FTS5 (`unicode61`, sin distinguir acentos) sobre título, cuerpo, temas y alias. Admite de 1 a 12 variantes; el agente aporta sinónimos y reformulaciones. No hay garantía de exhaustividad semántica, y el resultado lo declara (`coverage: lexical_candidates_not_semantic_completeness`).
- **Vigencia y tipo antes del tope.** Los filtros de historial y de `kinds` (`note`, `source`, `preference`, `job`, `capability`) se aplican en SQL antes de limitar candidatos (por defecto 1.000, hasta 5.000).
- **Ámbito prioritario, no excluyente.** Con `scope`, lo de ese ámbito sale primero, pero lo relevante de otros ámbitos sigue apareciendo.
- **Síntesis primero.** A igualdad, notas, preferencias y capacidades preceden a encargos, y estos a las fuentes originales, que se leen a demanda.
- **Presupuesto.** Las tarjetas se añaden hasta `budget_chars` (de 256 a 32.000) o `limit` (hasta 100); al menos una tarjeta aunque supere el presupuesto. `next_offset` continúa.

Cada tarjeta lleva identidad, revisión, tipo, título, extracto de hasta 600 caracteres, autor, categoría, ámbito, estado y dependencias caducadas.

## Lectura, vecinos y mapa

- `read(entity, revision?, offset?, max_chars?)` lee un pasaje (hasta 32.000 caracteres) con `next_offset`, `complete` y los metadatos. Además, las respuestas de `capture`, `note`, `elaborate`, `extracted`, `get` y `history` se recortan a 4.000 caracteres con una marca `view.access = excerpt` y la llamada exacta para continuar: una vista parcial nunca acredita una lectura completa.
- `neighbors(entity, limit?, offset?)` pagina relaciones: vínculos salientes y entrantes, dependencias (`depends_on`) y **procedencia en ambos sentidos** (`cites`): desde una fuente se llega a las notas que la citan. Una relación inversa no invierte su significado ni autoriza divulgar.
- `map(scope?, limit?, offset?)` pagina los temas con recuento y ejemplos, filtrable por ámbito, e informa de los conflictos.
- `preferences(scope, job?)` devuelve preferencias activas del ámbito y, si se indica un encargo, candidatas v2 aplicadas de forma reversible a ese trabajo.

## Huella de lectura de la sesión

Cada `search`, `orient`, `read`, `neighbors`, `original` y `get` queda anotado en la sesión abierta por `begin`: identidades vistas, revisiones leídas de verdad (`read`, `original`, `get`) y caracteres recuperados. Es lo que permite al código exigir en `create` que las referencias de memoria se hayan leído en esta sesión con esa revisión, y guardar el coste de orientarse en el propio encargo.

## Garantías del código frente a conducta

| Garantiza el código | Depende del agente |
|---|---|
| Bytes exactos con huella; nada se sobrescribe; original recuperable. | Copiar literal lo que dice la persona, sin corregir ni resumir. |
| Extracción incompleta queda pendiente, nunca como leída. | Decidir si completar la extracción por otro medio. |
| `user_position` solo con fuentes de la persona; síntesis e hipótesis atribuidas al agente. | Elegir la categoría correcta y no convertir una cita ajena en postura propia. |
| Historial completo; versiones superadas ocultas por defecto; aviso de dependencias caducadas. | Decidir si una reflexión nueva sustituye o matiza otra. |
| Cierre de fuente con resultado explícito y motivo. | Que la elaboración sea pertinente. |
| Filtros, paginación y presupuesto deterministas; vistas parciales marcadas. | Elegir focos, variantes de búsqueda y cuándo parar. |

## Medidas de recuperación

Medidas reproducibles en este repositorio (ver [Pruebas](pruebas.md)):

| Prueba | Corpus | Resultado |
|---|---|---|
| `tests/test_retrieval_scale.py`, caso 03c | 532 notas, consulta realista | Precisión 12/12; orientarse cuesta 1.727 caracteres; recorrido completo de 532 candidatos en 5 llamadas. |
| [`scripts/check-progressive-retrieval.py`](../scripts/check-progressive-retrieval.py) | 100, 1.000 y 3.000 notas de ruido | Tarjetas de 392 caracteres y lectura de 185 caracteres en los tres tamaños; cláusula exacta encontrada más allá del primer extracto; historial distinto; original recuperado con la misma huella; una sola rama expandida. |
| [`scripts/benchmark-retrieval.py`](../scripts/benchmark-retrieval.py) | 2.000 entidades, 2,2 MB | Apoyo decisivo encontrado con 330 caracteres de tarjetas. |

Son medidas de mecanismo con consultas conocidas: caracteres, no tokens del modelo, y sin juicio de calidad semántica. En la auditoría que dio lugar a 5.0, la misma consulta sobre el mismo corpus obtuvo 11/20 de precisión con 4.3.1.
