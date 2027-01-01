# Encargo

Un encargo es la unidad de trabajo de Second Brain 5.4.1: una petición con su acuerdo, sus borradores, sus comprobaciones y su recibo. Este documento recorre las operaciones de `sb_work` en el orden en que se usan. Implementación: [`second_brain/work.py`](../second_brain/work.py), envuelta por [`second_brain/api.py`](../second_brain/api.py), que añade lo que depende de la sesión (productor, revisor, lecturas). Diagramas: [ciclo del encargo](architecture/diagrams.md#ciclo-del-encargo-con-retornos) y [fiscalización y cierre](architecture/diagrams.md#fiscalización-y-cierre).

## Estados

| Estado | Significado | Se llega con |
|---|---|---|
| `proposed_without_context` | Propuesta sin contexto válido; no se puede aprobar. | `create` sin contexto suficiente; `amend` de un encargo que nunca lo tuvo. |
| `proposed` | Propuesta lista para la persona. | `create` o `contextualize` con contexto válido; `amend`. |
| `working` | Aprobado; se puede producir y revisar. | `approve`; `checkpoint`; `feedback` de revisión o rechazo; `create` rápido. |
| `waiting_input` | Falta un dato o decisión de la persona. | `checkpoint(status=waiting_input)`. |
| `cancelled` | Abandonado con su historia. | `checkpoint(status=cancelled)`. |
| `delivered` | Sellado; recibo conservado. | `seal`. |

La aceptación va aparte: `not_requested`, `awaiting_feedback` tras sellar, y `accepted`, `revise` o `reject` según el feedback. El silencio nunca se convierte en aceptación.

## Ruta rápida: `respond`

`respond(request_id, request, objective, name, text, checks, memory_summary, …)` conserva en una sola llamada una respuesta pequeña y reversible:

1. Crea un encargo `quick` cuyo contrato son las comprobaciones dadas, sin efectos externos.
2. Guarda el texto exacto como entregable `name`.
3. Registra cada comprobación (`passed` y explicación).
4. Audita y, si todo pasa, sella y entrega.

Devuelve `response_text`, que el agente debe mostrar tal cual. Si una comprobación falla, el resultado queda como borrador con sus incidencias y nada se entrega. `request_id` hace idempotentes los reintentos: la misma clave con los mismos argumentos devuelve la misma entrega sin duplicar; con otros argumentos, se rechaza. Requiere sesión abierta con `begin`. Pruebas: [`tests/test_quick_reply.py`](../tests/test_quick_reply.py).

## Ruta sustancial

### `create`: proponer con contexto

`create(request, objective, output, criteria, mode?, topics?, scope?, assumptions?, limits?, effects?, context?)`:

- `request` conserva las palabras originales de la persona; `objective` la interpretación.
- `output` son nombres de archivo únicos, sin rutas. `criteria` son `{id, description}` únicos: criterios que podrían refutar el resultado.
- `limits` y `effects` describen límites y efectos externos autorizables (publicar, enviar…). Una consulta `quick` no admite efectos.
- `assumptions`: textos o `{id, text, scope}`. Cada supuesto es una predicción de lo que espera la persona y queda `pending` hasta que se confirma o corrige.
- `context` es la **puerta «contexto antes de proponer»**:

| Campo | Regla |
|---|---|
| `memory_refs` | `{entity, revision}` que se hayan leído en esta sesión con esa revisión. |
| `memory_empty_reason` | Obligatorio si no hay `memory_refs`: por qué la memoria no aporta nada. |
| `gaps` | Lo que la petición menciona y la memoria no tiene. |
| `external_refs` | Fuentes capturadas fuera (deben ser entidades `source`). |
| `gap_decision` | Obligatorio si hay lagunas y ninguna fuente externa: qué se decide con ellas. |

Si el contexto falta o no cumple, el encargo se crea igualmente como `proposed_without_context`, con `context_issues` que explican qué falta, y `approve` lo rechaza. El coste de orientarse (llamadas, caracteres recuperados, fuentes externas) queda guardado en el encargo. Pruebas: `tests/test_job_gates.py`.

### `contextualize`

`contextualize(job, expected, context)` aporta o sustituye el contexto de un encargo `proposed_without_context` o `proposed`. Si el contexto nuevo no sirve, se rechaza sin degradar una propuesta que ya era válida.

### Supuestos etiquetados y corregidos

Los supuestos llevan identificador (`a1`, `a2`…, o el que se dé). Al aprobar, los indicados en `corrected` pasan a `corrected` y el resto a `confirmed`. En `amend` y `feedback` se pueden marcar más como corregidos. Supuestos guardados como texto en versiones anteriores se leen como etiquetados pendientes. Estos estados alimentan la medida de divergencia; ver [Aprendizaje](aprendizaje.md).

### `approve`: aprobación con cita

`approve(job, expected, quote, interpretation, event?, corrected?)` exige la propuesta vigente en estado `proposed`, la **cita literal** de la persona y la interpretación del agente. Guarda también el identificador del contrato aprobado.

- Con `event = {at, id | sha256}` (instante ISO 8601 y el identificador o la huella del mensaje en el cliente), la verificación queda `host_event_bound`. Un mismo evento no puede respaldar dos aprobaciones.
- Sin evento, queda `agent_reported_not_native_attestation`: la aprobación es la interpretación del agente, no una firma.

Escribe una señal `plan_approved_directly` (sin enmiendas ni correcciones) o `plan_approved_after_correction`, con la cita y el ámbito.

### `amend`: re-proponer

`amend(job, expected, objective, output, criteria, limits, effects, corrected?, assumptions?, quote?)` cambia el contrato, retira la aprobación, conserva borradores e historia y deja el encargo `proposed` para confirmar solo el cambio. Escribe una señal `plan_corrected` con los campos que cambiaron; su origen es `user` solo si se aporta `quote` con las palabras de la persona. Las comprobaciones anteriores quedan obsoletas porque estaban ligadas al contrato anterior.

### `checkpoint`: anotar sin cambiar el contrato

`checkpoint(job, expected, summary, next_action, status?, note_kind?, reason?)` guarda avance y siguiente acción en un encargo aprobado. `note_kind`:

| Tipo | Uso | `reason` |
|---|---|---|
| `progress` | Avance ordinario. | Opcional. |
| `strategy` | Cambio de medios o método. | Obligatorio. |
| `discovery` | Un hallazgo que replantea. | Obligatorio. |
| `return` | Volver a explorar. | Obligatorio. |

`status` puede pasar a `waiting_input` o `cancelled`. Nada de esto toca el contrato.

### `artifact`: borradores

`artifact(job, expected, name, text | path, dependencies?)` guarda un borrador como objeto con huella en la carpeta de originales. Solo en un encargo aprobado y en trabajo. No tiene un tope universal de 256 MB: se aplica el límite `resources.max_bytes` de la instancia (64 GiB si no se configura otro valor), además del espacio disponible. `dependencies` son `{entity, revision}` de memoria en las que se apoya. El **productor** (modelo observado y sesión) lo pone el sistema a partir de la sesión de `begin`; el agente no puede declararlo.

### `review`: revisor identificado

`review(job, criterion, names, passed, explanation, reviewer, dependencies?)` registra la comprobación de un criterio sobre unos entregables. La evidencia queda ligada al contrato aprobado, a la huella de cada entregable y a la revisión de cada apoyo (los del propio borrador incluidos).

`reviewer = {role, model, delegation?}`:

- `role`: `producer`, `reviewer` o `auditor`; `model`: el modelo observado.
- Sin `delegation`, la sesión del revisor es la de este proceso, la misma que la del productor.
- Con `delegation` (el `call_id` de un paso registrado con `usage.record` en canal `subagent` o `native_cli` para este encargo), la sesión pasa a `delegated:<call_id>` y el modelo se toma del registro. Declarar otro nombre de sesión o de modelo no acredita nada.

`review_batch(job, expected, reviews)` aplica varias revisiones por criterio contra una sola revisión esperada del encargo. Cada entrada conserva los campos de `review`; el lote se escribe en una transacción y se revierte entero si una entrada no es válida.

### `audit` y `seal`: el portero

`audit(job)` compara el estado con el contrato, no con la memoria del agente:

- El encargo está aprobado y en trabajo.
- Están todos los entregables del contrato.
- Cada criterio tiene evidencia que pasó y sigue vigente: mismo contrato, mismos bytes y apoyos sin cambios.
- Ningún borrador tiene el original pendiente de llegar ni bytes dañados.

`seal(job, expected, memory_summary, memory_refs?)` repite la auditoría **dentro de la misma transacción** de escritura (sin carrera entre comprobar y guardar) y además:

- En un encargo sustancial exige que en este proceso se haya declarado la disponibilidad de revisor con `usage.choose(role=review)` o `usage.plan`.
- Si se declaró un revisor independiente disponible, rechaza cualquier criterio revisado por el propio productor (misma sesión y mismo modelo, o rol `producer`).
- Si no lo había, sella y el recibo lo declara: `same_identity_review`, `same_model_review`, y si dirección y ejecución compartieron modelo.
- `memory_summary` registra qué se aprendió o por qué no hay nada que añadir; `memory_refs` deben seguir vigentes.

Si la escritura falla, no queda ni recibo ni estado entregado: todo o nada (`test_failed_persistence_rolls_back_receipt_and_closed_state`).

`close(job, expected, memory_summary, memory_refs?, idempotency_key, wait_seconds?)` ofrece el cierre reanudable. Reutiliza una clave estable para que un reintento recupere el mismo recibo; no se puede reutilizar la clave con otros argumentos. El cierre registra su avance, sella, materializa la entrega en el almacén de originales y limpia temporales del encargo. Esas fases pueden reanudarse; la operación completa no es una única transacción. `wait_seconds` acepta de 0 a 30 y solo espera por una solicitud de sincronización que se haya encolado. Un `busy` o un bloqueo no significa que se haya encolado.

### `tidy`, `scratch` y `deliver`

- `scratch(job)` da una carpeta temporal del encargo dentro del espacio.
- `tidy(job)`, solo tras sellar: borra esa carpeta y las trazas (`trace.jsonl`, `stderr.txt`) de los pasos de modelo del encargo. Los eventos y los originales se conservan siempre.
- `deliver(receipt, wait_seconds?)` acepta `wait_seconds` de 0 a 120 (por defecto 5), pero la espera efectiva del coordinador no supera 30 segundos. Vencerla no cancela el trabajo en segundo plano. Con `delivery_policy='vault'` (valor predeterminado), copia cada entregable a `<originales>/entregas/<encargo>/<revisión del recibo>/<nombre>`; una instancia legacy puede usar `deliveries/<revisión del recibo>/<nombre>`. No sobrescribe una copia editada. Devuelve el estado observado de esta entrega:

| Estado | Cuándo |
|---|---|
| `local_only` | No hay continuidad configurada. |
| `pending` | La sincronización está configurada, pero esta entrega todavía no tiene una verificación remota propia. La cola conserva el trabajo; una verificación de eventos no prueba por sí sola la subida del objeto al proveedor. |

`deliver` devuelve `local_only` o `pending`; no devuelve `verified` basándose en una carpeta Dropbox ni en una sincronización anterior. Consulta `sb_sync status` para el estado de eventos y comprueba por separado la disponibilidad de originales en su proveedor.

Un entregable cuyo original aún no ha llegado a este equipo no se entrega.

### `feedback`

`feedback(job, expected, quote, kind?, corrected?)` registra la respuesta de la persona sobre la última entrega: `revise` y `reject` devuelven el encargo a trabajo dentro del mismo acuerdo; `accept` lo marca aceptado. Los recibos anteriores se conservan. Requiere una entrega previa.

### `effect_allowed`

`effect_allowed(job, effect)` responde si un efecto (por ejemplo «publicar en la web») está en el contrato aprobado y el encargo está en trabajo. Es una comprobación del acuerdo, no un permiso: los permisos del cliente siguen mandando.

## El recibo

Al sellar se guarda una entidad `receipt` con:

| Campo | Contenido |
|---|---|
| `job`, `job_revision` | Encargo y revisión sellada. |
| `contract`, `contract_id` | Contrato aprobado y su huella. |
| `artifacts` | Cada entregable con su objeto, apoyos, productor y fecha. |
| `checks` | Comprobaciones vigentes con su revisión. |
| `memory` | Resumen de lo aprendido y referencias vigentes. |
| `review` | Disponibilidad de revisor independiente, autorrevisión, mismo modelo, revisores por criterio y declaración del plan de modelos. |
| `closed_at`, `acceptance` | Fecha y `awaiting_feedback`. |

## Garantías del código frente a conducta

| Garantiza el código | Depende del agente o del cliente |
|---|---|
| No se aprueba sin contexto válido ni sin cita; un evento del cliente no respalda dos aprobaciones. | Interpretar correctamente si la persona aprobó; no deducir aprobación del silencio. |
| No se produce sin aprobación; `amend` retira la aprobación. | Detectar cuándo un cambio es material. |
| El productor sale de la sesión; la independencia del revisor solo se acredita con un paso delegado registrado o un modelo observado distinto. | Que la explicación de la revisión sea verdadera. |
| El sello vuelve a auditar en la misma transacción y es atómico. | Mostrar `response_text` sin sustituirlo y no enseñar resultados antes de sellar. |
| El estado remoto se calcula con los eventos de esta entrega, nunca «nube». | Comunicarlo tal cual. |
| `effect_allowed` responde según el contrato. | Llamarlo antes de un efecto; los permisos del cliente son la barrera real. |
