# Modelos

## Integración con Antigravity

`usage.plan(client="antigravity")` reconoce el canal `subagent` del cliente, sin reutilizar el ejecutor Codex CLI. La selección efectiva, la disponibilidad y el consumo siguen siendo observaciones del host. El adaptador no cambia el modelo de la ventana ni garantiza que cada cuenta/superficie ofrezca delegación. Si no hay canal real, el agente debe usar el plan sin cliente delegado y declarar el mismo modelo. Véase [compatibilidad y evidencia](antigravity.md).


Second Brain 5.4.1 no trae su propio modelo de lenguaje: trabaja con el modelo que ejecute el cliente (Claude Code, Codex o Antigravity). Aporta un plan por tarea y el registro de modelos, canales y consumo observados; en Codex hay un ejecutor opcional para pasos acotados con otro modelo. La disponibilidad real de cada canal la determina y reporta el host. Implementación: [`second_brain/models.py`](../second_brain/models.py) y [`second_brain/native_models.py`](../second_brain/native_models.py). Diagrama: [selección y ejecución de modelos](architecture/diagrams.md#selección-y-ejecución-de-modelos).

## Política

Dirección con el más capaz, ejecución con el más barato capaz, revisor distinto:

- **Dirección y revisión** (pensar, decidir, juzgar): el modelo más capaz observado, sin economizar.
- **Ejecución**: el más barato entre los capaces de la tarea.
- **Tareas mecánicas** (índice, huellas, cola, comprobaciones): sin modelo.
- **Revisión**: por un revisor distinto del productor cuando exista; si no, el recibo lo declara.
- **Nunca** fingir un cambio de modelo que el cliente no permita ni usar otro ejecutor para esquivar un rechazo de permisos.

## Canales reales

| Canal | Qué es | Dónde existe |
|---|---|---|
| `host_window` | La ventana del chat: el modelo que la persona tiene seleccionado. Es siempre el director. | Claude Code y Codex. |
| `subagent` | Un subagente del cliente, con su propio modelo si el host ofrece ese canal. | Claude Code, Codex y Antigravity; disponibilidad y uso efectivo se registran como observaciones del host. |
| `native_cli` | El ejecutor nativo de Second Brain sobre Codex CLI, con modelo explícito. | Codex, con autorización local. |
| `deterministic` | Código, sin modelo. | Siempre. |

## `usage.choose`

`choose(catalog, role, required?, unavailable?)` recomienda un modelo para una función. El catálogo es una lista de `{id, available, capabilities, quality_rank?, cost_per_unit?, provenance?}` que aporta el agente a partir de lo que observa. Solo cuentan los modelos con `available: true`, que no estén en `unavailable` y que tengan todas las capacidades de `required`.

- Para `direction` y `review`: el de mayor `quality_rank`; sin rangos, el primero elegible (`only_observed_options_no_ranking`).
- Para `execution`: el de menor `cost_per_unit` si todos tienen precio comparable; si no, el primero y sin afirmar que sea el más barato (`cost_unknown_no_cheapest_claim`).

Devuelve también `independent_reviewer_available` (hay más de un modelo elegible). Es una recomendación: `observed` es siempre `null` porque el cliente es quien selecciona. Con `role=review`, la respuesta queda registrada como declaración de disponibilidad de revisor para el portero ([Encargo](encargo.md#audit-y-seal-el-portero)).

## `usage.plan`

`plan(catalog, tasks, client?, unavailable?)` asigna modelo y canal a cada tarea `{id, role, required?}`, con `role` en `direction`, `execution`, `review` o `mechanical`:

- `mechanical` → canal `deterministic`, sin modelo.
- `direction` → `host_window`, con el modelo observado de la ventana (el que se pasó a `begin`) o, si no se conoce, el mejor declarado.
- `execution` y `review` → el canal de delegación del cliente (`subagent`; en Codex, `native_cli` si el ejecutor está autorizado), con el modelo que recomienda `choose`. Sin canal, se quedan en la ventana con el mismo modelo, y el plan lo declara.

La **declaración** del plan indica si dirección y ejecución comparten modelo, si la revisión comparte modelo con la dirección y si hay una identidad de revisor independiente (un canal separado cuenta como identidad distinta aunque use el mismo modelo). Se copia en el recibo y alimenta el portero. Pruebas: [`tests/test_models_plan.py`](../tests/test_models_plan.py).

## `usage.record`

`record(call_id, job, phase, model, input_tokens?, output_tokens?, cached_input?, reasoning_output?, basis?, provider?, channel?)` registra un paso:

- `basis`: `provider_report` (informe del proveedor; exige `provider`), `reported`, `estimated` o `unknown`.
- `cached_input` es parte de la entrada y `reasoning_output` parte de la salida: se validan como subconjuntos y nunca se suman dos veces.
- Se deduplica por proveedor y `call_id`: el mismo paso con las mismas medidas devuelve el registro existente; con medidas distintas se rechaza.
- `channel` queda guardado y es lo que permite a `review` acreditar un revisor delegado.

## `usage.audit`

`audit(job)` agrupa el consumo registrado del encargo por fase, modelo y base de medida: llamadas, entrada y salida conocidas y llamadas sin medida. Informa si dirección, ejecución y revisión compartieron modelo (si una fase se registró en la ventana, comparte el modelo de la ventana), qué canales se usaron, la cobertura (`registered_calls_only` o `no_telemetry`) y la última recuperación de memoria en caracteres. Advierte que caracteres no son tokens y que no es la factura de la suscripción. Es lo que responde a «¿cuánto ha costado este encargo?».

## Ejecutor nativo de Codex

Para delegar un paso de texto acotado en otro modelo, Second Brain puede usar el Codex CLI que ya esté instalado.

- `native_status()` busca `codex` en el `PATH` o dentro de la aplicación de ChatGPT, y lee el catálogo de modelos que Codex guarda en caché local (`~/.codex/models_cache.json`). No lee credenciales. El catálogo no acredita cuota disponible.
- `native_configure(allowed_models, authorization)` lo habilita solo para esta instancia, con una autorización en texto y modelos que aparezcan en el catálogo observado.
- `native_run(request_id, job, phase, model, prompt, effort?, timeout_seconds?)` ejecuta un paso:
  - Exige modelo autorizado, encargo aprobado y en trabajo, fase válida, un prompt de hasta 80.000 caracteres, un esfuerzo que el modelo admita y un tiempo de 10 a 600 segundos.
  - Lanza `codex exec` efímero, sin la configuración de la persona, con sandbox de **solo lectura**, en una carpeta temporal, con instrucciones de no publicar, enviar, instalar ni tocar archivos y de no delegar.
  - `request_id` hace el paso idempotente: un reintento recupera el resultado guardado y nunca vuelve a facturar; un paso interrumpido no se relanza solo; dos llamadas simultáneas no lanzan dos procesos.
  - Al agotar el tiempo detiene el grupo de procesos completo.
  - Guarda el resultado como objeto con huella, el consumo que informa Codex (canal `native_cli`, o `unknown` si no informa) y un informe en `observation/<call_id>`, con si el encargo cambió durante el paso.
  - Clasifica los fallos: `permission` (detén esa rama; no autoriza otro ejecutor), `model_availability` (se puede valorar otra alternativa autorizada) o `unknown`.
  - El resultado es provisional: se fiscaliza contra el acuerdo como cualquier otro.

Pruebas: [`tests/test_native_models.py`](../tests/test_native_models.py) con un ejecutor simulado, y [`scripts/check-native-models.py`](../scripts/check-native-models.py) con Codex real y autorización expresa.

## Garantías del código frente a conducta

| Garantiza el código | Depende del agente o del cliente |
|---|---|
| `choose` y `plan` nunca dicen haber seleccionado un modelo; sin canal, el plan declara «mismo modelo». | Seleccionar de verdad el modelo en el cliente y pasar a `begin` el modelo observado. |
| El registro de uso es deduplicado y aritméticamente coherente; lo desconocido queda como desconocido. | Registrar cada paso delegado con su modelo y canal. |
| La independencia del revisor solo se acredita con un paso delegado registrado o un modelo observado distinto. | Delegar la revisión cuando el cliente lo permite. |
| El ejecutor nativo exige autorización local, encargo aprobado y sandbox de solo lectura; no relanza ni duplica gasto. | Decidir cuándo compensa: arrancar otro agente puede costar más que una tarea diminuta. |
