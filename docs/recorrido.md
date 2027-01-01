# Recorrido de un encargo

Este documento explica el recorrido de un encargo en Second Brain 5.4.1, desde que la persona escribe hasta que recibe el resultado y el sistema aprende de lo ocurrido. La fuente es el método que se instala en cada espacio como `METHOD.md` (constante `METHOD` de [`second_brain/setup.py`](../second_brain/setup.py)) y las operaciones que lo sostienen en [`second_brain/work.py`](../second_brain/work.py), [`memory.py`](../second_brain/memory.py) y [`api.py`](../second_brain/api.py).

## Dos capas

El producto separa dos responsabilidades:

- **Puertas en el código.** Comprobaciones deterministas que viven en las operaciones `sb_*` y no se pueden saltar: contexto antes de proponer, aprobación antes de producir, portero antes de sellar, recibo antes de entregar.
- **Conducta en las instrucciones.** Lo que el agente decide dentro de cada tramo: qué buscar, cuándo parar, qué preguntar, cómo redactar. Vive en `METHOD.md`, que el cliente lee al abrir el espacio.

El propio método lo resume así: una puerta sin conducta produce trámite; una conducta sin puerta produce triquiñuelas. Las puertas son pequeñas y estrictas; la conducta es libre y proporcional al encargo.

## Ruta rápida y ruta sustancial

Cualquier petición es un encargo, pero no todos recorren los seis tramos.

| | Ruta rápida | Ruta sustancial |
|---|---|---|
| Para qué | Una respuesta pequeña y reversible: una pregunta, un dato, una frase. | Un trabajo con coste o consecuencias: un artículo, una web, un análisis. |
| Operación | `sb_work respond` en una sola llamada. | `create` → (`contextualize`) → `approve` → `artifact` → `review` → `seal` → `tidy` → `deliver`. |
| Aprobación | No hace falta; la petición directa cuenta como aprobación (`direct_reversible_request`). | Obligatoria, con la cita literal de la persona. |
| Efectos externos | Prohibidos: `respond` no acepta efectos. | Solo los que figuran en el acuerdo (`effect_allowed`). |
| Comprobaciones | Sí: cada criterio con resultado y explicación. Si uno falla, se guarda como borrador y no se entrega. | Sí, por criterio, ligadas a los bytes del entregable. |
| Tramos | Situar, trabajar, cerrar. | Los seis. |

## Los seis tramos

### 1 · Situar

Al empezar o retomar, el agente llama a `sb_context begin` con la petición y, si lo conoce, el modelo observado de la ventana. `begin`:

- Abre el límite de sesión y consulta el estado de frescura sin esperar a la red. Si la sincronización está habilitada y hace falta una observación nueva, solicita un refresh durable al coordinador; la lectura local puede continuar. Solo `require_fresh=true` hace que `ready` dependa de la observación remota, mientras `local_ready` sigue indicando si la memoria local está disponible.
- Abre la **huella de sesión**: qué revisiones se leen, qué identidades se ven, cuánto cuesta recuperar y qué modelo se observó. Sin huella no se puede proponer un encargo sustancial ni responder por la ruta rápida.
- Devuelve los encargos abiertos con su siguiente acción, el perfil de la persona, conflictos con el paso para reconciliarlos, reservas de otras sesiones y originales pendientes.
- Con una consulta, devuelve **focos** (`orient`) y unas pocas tarjetas; sin consulta, un mapa corto de temas.

Conducta: leer los encargos abiertos antes de interpretar; si la petición continúa uno, retomarlo sin repetir lo resuelto; no narrar herramientas ni estados internos.

### 2 · Contextualizar, dentro y fuera

El agente busca de forma ramificada: los focos de `orient` señalan ámbitos y temas; `search` con `scope` o `kinds` trae tarjetas; `neighbors` expande solo donde aparece algo útil; `read` lee pasajes cuando un criterio lo exige. Dos profundidades: ligera antes de proponer, profunda tras la aprobación.

Anota las **lagunas**: lo que la petición menciona y la memoria no tiene. Ante una laguna, busca fuera por iniciativa propia (una ronda por laguna, pocas fuentes) y conserva cada fuente útil con `capture` antes de usarla. Si decide no buscar fuera, registra el motivo. Ver [Memoria](memoria.md).

### 3 · Acordar

En un encargo sustancial, `create` registra objetivo, salida concreta, criterios que podrían refutar el resultado, límites, efectos, supuestos etiquetados y el bloque `context` (referencias leídas en esta sesión, lagunas, fuentes externas o motivos). Sin un contexto válido el encargo queda `proposed_without_context` y no se puede aprobar.

La propuesta a la persona enumera hallazgos («he encontrado…»), interpretaciones («he interpretado que…»), supuestos corregibles y lo que no se pudo resolver. Se pregunta solo lo que cambia materialmente el trabajo. `approve` guarda la cita real, la interpretación del agente, el evento del cliente si lo expone y qué supuestos corrigió la persona. Un cambio material del alcance pasa por `amend`, que retira la aprobación; un cambio de medios o un descubrimiento se anota con `checkpoint` sin tocar el contrato. Ver [Encargo](encargo.md).

### 4 · Trabajar

El agente reparte el trabajo según el plan aprobado, con modelos por función (`sb_usage plan` o `choose`): dirigir, decidir y revisar con el modelo más capaz observado; ejecutar con el más barato entre los capaces; tareas mecánicas sin modelo. Cada paso delegado se registra con `usage.record`. Ver [Modelos](modelos.md).

Dentro del acuerdo puede investigar, cambiar de método, instalar herramientas locales reversibles que el cliente permita y descartar hipótesis sin pedir permiso por cada paso. Si falta un dato central o se amplía el esfuerzo o el efecto autorizado, guarda un `checkpoint` y plantea la mínima decisión. Los borradores se guardan con `artifact`; el **portero** (`audit` y `seal`) comprueba cada criterio sobre los bytes actuales y exige un revisor distinto del productor cuando hay uno disponible.

### 5 · Cerrar y entregar

El camino por operaciones separadas es `seal` (atómico; no espera feedback) → `tidy` (temporales y trazas; eventos y originales nunca se borran) → `deliver`, que pide sincronización con espera acotada, copia los entregables con su nombre real y comunica `local_only` o `pending`. `close` ofrece otro camino reanudable con clave idempotente: sella, materializa en el almacén de originales y limpia; sus fases no forman una sola transacción. En ambos caminos, espera solo si la solicitud quedó encolada. Un estado de eventos verificado no acredita por sí solo que el objeto esté subido al proveedor. El encargo queda entregado con aceptación pendiente; el silencio no es aceptación.

### 6 · Aprender y retomar

Cada aprobación directa, corrección del plan o feedback deja una **señal** y marca qué supuestos acertaron y cuáles fallaron; `sb_learning divergence` lo mide por ámbito. Con la política v2, una declaración respaldada puede quedar activa, mientras una preferencia inferida se conserva como candidata y solo se puede aplicar de modo reversible al encargo y ámbito respaldados. Un procedimiento que se repetirá se guarda como **capacidad** con sus archivos. Al retomar, se lee el encargo, su siguiente acción y el último punto de control, no la memoria entera. Ver [Aprendizaje](aprendizaje.md).

## La bienvenida

El instalador termina pidiendo escribir «Bienvenida» (en Claude Code también existe `/bienvenida`). `METHOD.md` remite entonces a `BIENVENIDA.md`:

1. Llamar a `sb_context begin`. Si ya hay perfil (espacio recuperado o usado), no hacer la bienvenida: saludar en una línea y retomar.
2. Presentarse y enlazar el vídeo de presentación (el guion reserva su hueco; el vídeo está por producir).
3. Ofrecer tres opciones y esperar: conocernos mejor, incorporar conocimiento nuevo, iniciar un encargo.
4. Conocernos: nombre, a qué se dedica, para qué quiere el second brain, qué sabe de IA, cómo prefiere que le escriban; guardar con `sb_context onboard` (nombre, propósito y cita literal) y enseñar un resumen para corregir.
5. Incorporar: preguntar qué aprender, con ejemplos genéricos o adaptados al perfil, y guiar la captura.
6. Encargo: entrar en el tramo 1.

El perfil de primer uso es explícito: una memoria vacía no significa instalación nueva (`tests/test_interfaces.py`, `test_onboarding_is_explicit_not_an_empty_search`).

## Puertas en código frente a conducta del agente

| Tramo | Puerta en el código (no se puede saltar) | Conducta del agente (orientada por `METHOD.md`) |
|---|---|---|
| 1 · Situar | `begin` abre una sesión local y solicita una actualización remota en segundo plano cuando la configuración lo permite. Solo exige frescura con `require_fresh=true`; sin ella, no afirma que el remoto esté actualizado. Sin huella de sesión, `respond`, `create` sustancial, `contextualize` y `approve` se rechazan. `begin` devuelve conflictos, reservas y originales pendientes. | Elegir si la petición continúa un encargo; decidir si la tarea realmente exige frescura remota; no narrar herramientas. |
| 2 · Contextualizar | `orient` y `search` aplican ámbito, vigencia y tipo antes del tope de candidatos y paginan; `read` devuelve vista parcial marcada como tal; `capture` guarda bytes exactos con huella; las fuentes llevan `authority: data`. | Qué focos seguir, cuándo parar (Pareto), qué lagunas declarar, si buscar fuera, qué variantes de búsqueda probar. |
| 3 · Acordar | `create` sustancial exige contexto válido: referencias leídas en esta sesión con esa revisión, o motivo de memoria vacía; lagunas con fuentes capturadas o decisión. Sin él, `proposed_without_context` y `approve` se rechaza. `approve` exige cita e interpretación y no reutiliza un evento del cliente; `amend` retira la aprobación. | Qué proponer, qué supuestos etiquetar, qué preguntar, interpretar correctamente la respuesta humana como aprobación. |
| 4 · Trabajar | `artifact` y `review` solo en un encargo aprobado; el productor se toma de la sesión, no del agente; `review` exige revisor con función y modelo; la independencia solo se acredita con un paso delegado registrado o un modelo observado distinto; `effect_allowed` responde según el contrato. | Repartir modelos, investigar, cambiar medios, decidir cuándo pedir una ampliación, juzgar si un criterio se cumple. |
| 5 · Cerrar y entregar | `seal` vuelve a auditar dentro de la transacción: todos los entregables, todas las comprobaciones vigentes sobre los bytes y apoyos actuales; exige declaración de disponibilidad de revisor en encargos sustanciales y rechaza la autorrevisión si había revisor independiente. `deliver` necesita recibo, no entrega un original pendiente y calcula el estado remoto de los eventos de esta entrega. `tidy` solo tras sellar. | Mostrar el resultado tal cual se conservó, comunicar el estado remoto sin adornos, no repetir el cierre. |
| 6 · Aprender y retomar | `approve`, `amend` y `feedback` escriben señales y marcan supuestos; con política v2, `preference_v2` conserva declaraciones respaldadas como activas e inferencias como candidatas, que solo pueden aplicarse reversiblemente al encargo y ámbito con evidencia; las capacidades `available` exigen evidencia de prueba. | Extraer la regla y su alcance, aplicarla solo al trabajo respaldado, retirarla ante una corrección contraria, no aprender la voz de textos inventados. |

## Qué garantiza el código y qué no

El código garantiza el orden y las condiciones de cada puerta: no se puede aprobar sin contexto, producir sin aprobación, sellar con un criterio fallido u obsoleto ni entregar sin recibo. No garantiza la calidad del juicio: si una explicación de revisión es verdadera, si la propuesta es la adecuada, si el agente buscó lo suficiente. Tampoco puede impedir que un cliente muestre texto antes de llamar a `seal`, ni vigilar herramientas del cliente ajenas a Second Brain: los permisos del cliente mandan y el servidor MCP no es un sandbox. Esa conducta se mide en ensayos con clientes reales; ver [Pruebas](pruebas.md) y [Casos](casos.md).
