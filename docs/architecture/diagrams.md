# Diagramas

Siete diagramas Mermaid versionados documentan la arquitectura y los recorridos de la línea. Cada uno tiene su fuente editable (`.mmd`) y su versión renderizada (`.svg`, generada con `npx -y @mermaid-js/mermaid-cli -i diagram-0N.mmd -o diagram-0N.svg -b white`). Algunos diagramas conservan pasos del onboarding histórico; sus flechas hacia el cliente describen obligaciones de conducta, no garantías del código. La separación actual está en [Recorrido](../recorrido.md#puertas-en-código-frente-a-conducta-del-agente).

## Arquitectura y autoridad

<img src="diagram-01.svg" alt="Arquitectura y autoridad" width="760" />

[Fuente](diagram-01.mmd). La persona habla con el cliente; el modelo de la ventana dirige. El cliente lee la conducta en `METHOD.md` y llama a las seis herramientas MCP, que la clase `Brain` de [`api.py`](../../second_brain/api.py) enruta a los módulos. El cliente guarda solicitudes durables; el coordinador independiente por instancia consume la cola y `sync.py` realiza el transporte. Las herramientas propias del cliente (shell, archivos, web) solo obedecen a los permisos del cliente y de macOS: el contexto recuperado nunca es un permiso y el servidor MCP no es un sandbox. El texto viaja por Git y lo pesado por Dropbox. Pruebas: [`tests/test_interfaces.py`](../../tests/test_interfaces.py) (protocolo en un proceso real) y [`tests/test_boundaries.py`](../../tests/test_boundaries.py) (límites de red, remoto y permisos).

## Ciclo del encargo con retornos

<img src="diagram-02.svg" alt="Ciclo del encargo" width="900" />

[Fuente](diagram-02.mmd). Estados reales del encargo en [`work.py`](../../second_brain/work.py). La ruta rápida entrega en una llamada o deja un borrador si una comprobación falla. Sin contexto válido no se puede aprobar; `amend` vuelve a propuesta y retira la aprobación; `checkpoint` anota sin tocar el contrato; el feedback reabre dentro del mismo acuerdo y el silencio no acepta. Pruebas: [`tests/test_job_gates.py`](../../tests/test_job_gates.py), [`tests/test_quick_reply.py`](../../tests/test_quick_reply.py), [`tests/test_runtime.py`](../../tests/test_runtime.py).

## Información, procedencia y vigencia

<img src="diagram-03.svg" alt="Originales, memoria y procedencia" width="700" />

[Fuente](diagram-03.mmd). El original se guarda por huella antes de cualquier interpretación; una extracción incompleta queda pendiente. La elaboración cierra la fuente con un resultado explícito; una postura del usuario solo nace de fuentes de rol usuario. La recuperación va de focos a tarjetas, vecinos, pasajes y originales, y avisa si un apoyo cambió. Ver [Memoria](../memoria.md). Pruebas: [`tests/test_elaboration_closure.py`](../../tests/test_elaboration_closure.py), [`tests/test_retrieval_scale.py`](../../tests/test_retrieval_scale.py), [`tests/test_delivery_and_provenance.py`](../../tests/test_delivery_and_provenance.py).

## Fiscalización y cierre

<img src="diagram-04.svg" alt="Fiscalización y cierre" width="900" />

[Fuente](diagram-04.mmd). El productor sale de la sesión; el revisor delegado se acredita con un paso registrado. El sello vuelve a auditar dentro de la transacción y es todo o nada; con un revisor independiente disponible, rechaza la autorrevisión. `review_batch` agrupa comprobaciones por criterio. Después, la limpieza y la entrega materializan con la política `vault` (la ruta `deliveries` permanece para instancias legacy). `deliver` devuelve `local_only` o `pending`; el ACK de eventos no acredita la subida de originales al proveedor. `close` ofrece un cierre reanudable, no una transacción única. Caminos de fallo: evidencia obsoleta, criterio fallido, original pendiente, autorrevisión y error de persistencia. Ver [Encargo](../encargo.md). Pruebas: `test_gatekeeper_blocks_self_review_when_an_independent_reviewer_exists`, `test_stale_review_after_draft_change_blocks_sealing`, `test_failed_persistence_rolls_back_receipt_and_closed_state`.

## Sincronización y recuperación con concurrencia

<img src="diagram-05.svg" alt="Sincronización y recuperación" width="600" />

[Fuente](diagram-05.mmd). `begin` abre una sesión local; solo exige frescura remota cuando se pidió `require_fresh=true`. El coordinador independiente consume la cola durable, publica eventos inmutables sin forzar y verifica la unión. Consulta [Continuidad](../continuidad.md) y [Recorrido](../recorrido.md) para el contrato. Las sesiones escriben con revisión esperada y las reservas solo avisan; los originales que no han llegado quedan pendientes. Pruebas: [`tests/test_continuity.py`](../../tests/test_continuity.py), [`tests/test_freshness.py`](../../tests/test_freshness.py), [`scripts/check-mcp-concurrency.py`](../../scripts/check-mcp-concurrency.py).

## Instalador

<img src="diagram-06.svg" alt="Instalador" width="640" />

[Fuente](diagram-06.mmd). Las nueve pantallas y las cinco rutas (A nuevo local, B nuevo en la nube, C recuperar desde la nube, D espacio existente, E migrar desde 4.3.1) con lo que ejecuta cada una por debajo. Los avisos no detienen la preparación; un fallo real se explica y permite volver atrás. Ver [Instalación](../instalacion.md). Pruebas: [`tests/test_setup_profiles.py`](../../tests/test_setup_profiles.py), [`scripts/check-macos-install.py`](../../scripts/check-macos-install.py); el recorrido con la interfaz en un Mac real está pendiente de Iván.

## Selección y ejecución de modelos

<img src="diagram-07.svg" alt="Selección y ejecución de modelos" width="760" />

[Fuente](diagram-07.mmd). El plan asigna canal y modelo por tarea; sin canal declara el mismo modelo. El ejecutor nativo de Codex es idempotente, de solo lectura y se detiene ante un rechazo de permisos. Cada paso delegado se registra y sirve para acreditar un revisor independiente. Ver [Modelos](../modelos.md). Pruebas: [`tests/test_models_plan.py`](../../tests/test_models_plan.py), [`tests/test_native_models.py`](../../tests/test_native_models.py).
