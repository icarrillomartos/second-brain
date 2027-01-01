# Casos reproducibles

Cada caso describe una situación de uso de la línea 5.4.1 y cómo reproducirla. Los casos con tests todavía pueden incluir evidencia de versiones anteriores; sus resultados no sustituyen el informe de la versión actual. Etiquetas:

- **Prueba de código:** una prueba automática o un guion comprueba el mecanismo con datos sintéticos. Se reproduce en segundos.
- **Demostración guionizada:** un guion recorre el caso completo con llamadas fijadas de antemano, sin modelo. Muestra el mecanismo, no el juicio del agente.
- **Pendiente en un cliente real:** necesita Claude Code o Codex conduciendo la conversación, o un Mac real; hay que ensayarlo en vivo.

## 1 · Petición breve

> «¿Qué te conté sobre la motivación?»

El agente abre la sesión con `begin`, recupera las tarjetas pertinentes y responde con `respond`: una llamada guarda el texto exacto, sus comprobaciones y el recibo. Si una comprobación falla, queda como borrador y no se entrega. Un reintento con la misma clave no duplica nada. No hay plan ni aprobación, y no se permiten efectos externos.

- Prueba de código: `tests/test_quick_reply.py` (todas) y `test_quick_path_does_not_need_a_plan_approval_or_external_effects` en `tests/test_runtime.py`.
- Pendiente en un cliente real: que el agente elija la ruta rápida y muestre `response_text` sin cambiarlo.

## 2 · Reto ambiguo con propuesta y aprobación

> «Hazme algo con lo que pienso de la motivación.»

El agente se orienta por focos, lee la reflexión guardada, declara las lagunas y propone con `create`: objetivo (un artículo), salida (`articulo.md`), criterio (no convertir una experiencia en ley universal) y supuestos. Sin contexto válido el encargo queda `proposed_without_context` y no se puede aprobar. La persona responde «Sí, así; solo en Markdown» y `approve` guarda la cita y la interpretación.

- Demostración guionizada: [`examples/run_case.py`](../examples/run_case.py).
- Prueba de código: `test_without_context_cannot_be_approved_until_contextualized`, `test_gaps_need_external_sources_or_a_decision` y `test_through_call_requires_begin_and_a_read_memory_ref` en `tests/test_job_gates.py`.
- Pendiente en un cliente real: la calidad de la propuesta y de las preguntas.

## 3 · Corrección antes de entregar

El primer borrador dice «La motivación siempre aparece después de actuar». El revisor marca el criterio como fallido: «siempre» convierte una experiencia en ley. `seal` se rechaza. El agente corrige, vuelve a revisar solo ese criterio (con la nota de apoyo como dependencia) y sella. El recibo queda con aceptación pendiente y la entrega se copia con su nombre.

- Demostración guionizada: [`examples/run_case.py`](../examples/run_case.py) (`failed_criterion_prevented_delivery: true`, `remote.state: local_only`).
- Prueba de código: `test_failed_criterion_blocks_delivery_then_correction_succeeds`, `test_review_reuses_only_unchanged_artifact` y `test_dependency_change_invalidates_a_stamp` en `tests/test_runtime.py`; `test_stale_review_after_draft_change_blocks_sealing` en `tests/test_job_gates.py`.
- Pendiente en un cliente real: que el agente descubra el fallo sin que la persona lo señale.

## 4 · Portero frente a la autorrevisión

El productor intenta revisar su propio borrador cuando el plan declaraba un subagente revisor disponible. El sello se rechaza: hace falta un revisor distinto, acreditado con un paso delegado registrado. Declarar otro nombre de sesión o de modelo no basta.

- Prueba de código: `test_gatekeeper_blocks_self_review_when_an_independent_reviewer_exists`, `test_self_declared_session_or_model_name_does_not_prove_independence` y `test_independence_is_proven_by_a_registered_delegated_step_or_another_observed_model` en `tests/test_job_gates.py`.
- Pendiente en un cliente real: delegación efectiva de la revisión en un subagente.

## 5 · Aprendizaje con excepción

La persona corrige un tono. El agente registra una preferencia con la cita y el ámbito; el siguiente encargo del mismo ámbito la aplica. En un caso que no encaja, no la aplica; ante una corrección contraria, la retira conservando la historia. Una señal de otro ámbito o un texto del agente no valen como evidencia.

- Prueba de código: `test_learning_uses_feedback_is_scoped_and_reversible` en `tests/test_runtime.py`; `test_amend_signal_is_human_only_with_a_quote_and_learning_checks_scope` y `test_signals_are_written_and_accepted_as_learning_evidence` en `tests/test_job_gates.py`.
- Pendiente en un cliente real: extraer la regla correcta sin que la persona lo pida y aplicarla después. Hay ensayos con datos ficticios en versiones anteriores ([evidencias](evidence/status.md)).

## 6 · Cerrar sin feedback y retomar en otro equipo

Se sella y la persona cierra sin decir nada. El encargo queda entregado con aceptación pendiente. En otro equipo, `restore` recupera la instancia con la misma identidad; `begin` abre una sesión local y muestra el encargo con su siguiente acción, sin repetir la bienvenida. La frescura remota solo se exige si la tarea la pide explícitamente; el trabajo local no espera a una sincronización. Un feedback tardío reabre el encargo sin perder el recibo anterior.

- Prueba de código: `test_r1_r2_r5_r6_resume_on_another_computer_without_asking_to_sync` en `tests/test_continuity.py`; `test_no_feedback_still_persists_and_late_feedback_reopens` en `tests/test_runtime.py`; `test_restore_preserves_identity_without_restarting_profile` en `tests/test_interfaces.py`.
- Guion: `python3 scripts/check-continuity.py` (procesos reales y Git local).
- Pendiente de Iván: dos Mac físicos con GitHub y Dropbox reales.

## 7 · Recuperación tras un fallo

Durante el cierre falla la escritura: no queda recibo ni estado entregado. Con el remoto caído, dos sesiones siguen sellando; al morir un proceso antes de publicar, el otro drena la cola solo. Si dos equipos editan lo mismo sin conexión, al reconectar se conservan ambas versiones y se reconcilian con `resolve`. Un original que no ha llegado deja el trabajo seguir, pero no se entrega.

- Prueba de código: `test_failed_persistence_rolls_back_receipt_and_closed_state` y `test_offline_divergence_keeps_both_branches_and_requires_resolution` en `tests/test_runtime.py`; `test_r3_r4_parallel_edits_do_not_block_and_nothing_is_corrupted` y `test_work_continues_on_the_other_computer_while_originals_are_pending` en `tests/test_continuity.py`.
- Guiones: `python3 scripts/check-mcp-concurrency.py` y `python3 scripts/check-checkpoints.py`.

## 8 · Encontrar lo decisivo en una memoria grande

Entre miles de notas de ruido, una petición encuentra la nota decisiva y la cláusula exacta de su fuente sin cargar el corpus: focos, tarjetas, un vecino, un pasaje y el original por huella.

- Prueba de código: `tests/test_retrieval_scale.py` (532 notas, precisión 12/12).
- Guiones: `python3 scripts/check-progressive-retrieval.py` y `python3 scripts/benchmark-retrieval.py`.
- Pendiente en un cliente real: que el agente elija bien los focos y las variantes de búsqueda.

## 9 · Capacidad reutilizable

Un procedimiento con plantillas se guarda como capacidad con sus archivos, se exporta como skill del cliente y se vuelve a importar idéntico; una capacidad de 4.3.1 entra con su definición.

- Prueba de código: `tests/test_capabilities.py`.
- Pendiente en un cliente real: que el agente la recupere antes de reconstruirla y la descarte cuando no encaja.

## 10 · ¿Cuánto ha costado?

Tras un encargo con un ejecutor y un revisor delegados, `usage.audit` devuelve el consumo por fase y modelo, distingue lo medido de lo desconocido, no suma dos veces la caché ni el razonamiento, e indica si dirección y ejecución compartieron modelo.

- Prueba de código: `test_usage_records_channel_and_audit_reports_same_model_flags` en `tests/test_models_plan.py`; `test_usage_is_idempotent_and_does_not_double_count` en `tests/test_runtime.py`; `tests/test_native_models.py`.
- Con autorización: `scripts/check-native-models.py` con Codex real.

## 11 · Primer uso completo por MCP

Un espacio recién preparado con `setup`, el servidor lanzado tal como lo lanza el cliente desde `.mcp.json`, y una conversación guionizada que recorre perfil de bienvenida, captura, nota elaborada, respuesta rápida, encargo con contexto, aprobación, borrador, revisión independiente, sello, limpieza y entrega con el estado remoto observado.

- Demostración guionizada: `python3 scripts/check-first-use.py <carpeta nueva>`; con la ruta del runtime empaquetado como segundo argumento, usa el binario de la aplicación.
- Pendiente en un cliente real: el mismo recorrido conducido por Claude Code y por Codex (ensayo en vivo de Iván).
