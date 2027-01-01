# Aprendizaje

En Second Brain 5.4.1, aprender es **predecir mejor lo que espera la persona**. No se entrenan los pesos del modelo: se guardan señales de acierto y error, preferencias con evidencia y procedimientos probados, y el agente los recupera en el siguiente encargo pertinente. Implementación: [`second_brain/work.py`](../second_brain/work.py) (señales y supuestos), [`second_brain/api.py`](../second_brain/api.py) (divergencia), [`second_brain/memory.py`](../second_brain/memory.py) (preferencias) y [`second_brain/capabilities.py`](../second_brain/capabilities.py).

## Señales de aprobación y corrección

Cada decisión de la persona sobre un plan deja una entidad `signal` con la cita, el ámbito del encargo y su origen:

| Momento | Señal | Origen |
|---|---|---|
| `approve` sin enmiendas ni supuestos corregidos | `plan_approved_directly` | `user` |
| `approve` tras enmiendas o con supuestos corregidos | `plan_approved_after_correction` | `user` |
| `amend` con `quote` (la persona pidió el cambio) | `plan_corrected`, con los campos que cambiaron | `user` |
| `amend` sin `quote` (el agente replanteó) | `plan_corrected` | `assistant` |

El feedback sobre una entrega (`feedback`) crea una entidad `feedback` de origen `user` con la cita y su tipo (`revise`, `accept`, `reject`). Las señales y el feedback son la evidencia que admite una preferencia.

## Divergencia por ámbito

Cada supuesto de una propuesta es una predicción etiquetada. Al aprobar, los supuestos corregidos por la persona quedan `corrected` y el resto `confirmed`; `amend` y `feedback` pueden marcar más como corregidos. `sb_learning divergence(scope?, limit?)` cuenta, por ámbito, cuántos supuestos acertaron y cuántos fallaron, con los ejemplos más recientes y las preferencias activas de ese ámbito. Mide solo los supuestos registrados (`coverage: registered_assumptions_only`), no los que el agente no declaró. Pruebas: `test_divergence_counts_confirmed_and_corrected_per_scope` en [`tests/test_job_gates.py`](../tests/test_job_gates.py).

## Preferencias

Para el aprendizaje v2, llama explícitamente a `sb_learning preference_v2(title, body, scope, corrections, explanation, entity?, expected?, status?, declarations?, application?)`. `learning_policy='v2'` registra la política de la instancia; no redirige por sí sola la operación heredada `preference`:

- **Inferida** de correcciones: `corrections` cita entidades `feedback` o `signal` de origen `user`. Una señal solo vale si conserva las palabras de la persona y su ámbito coincide en parte con el de la preferencia. El silencio, un texto del agente o una fuente ajena no sirven.
- **Declarada** por la persona: `declarations` cita una fuente de rol `user` con la revisión y el pasaje donde lo dijo; entonces `corrections` puede estar vacía.
- `status`: una declaración respaldada puede quedar `active`; una inferencia queda `candidate` de forma predeterminada. Una candidata puede aplicarse de forma reversible solo a un encargo y ámbito con evidencia de ese encargo, sin convertirla en preferencia global. Para retirar o acotar una revisión se guarda una nueva con `entity` y `expected`; la historia se conserva.
- Se guarda con `authority: never_permission`: una preferencia nunca amplía permisos. Su autor es `user` si es declarada y `assistant` si es inferida.

`sb_memory preferences(scope, job?)` devuelve preferencias activas de un ámbito y, si se indica `job`, candidatas aplicadas de forma reversible a ese encargo. La operación heredada `sb_learning preference(...)` sigue disponible para registros con política legacy; no es la ruta de escritura predeterminada bajo v2.

Conducta esperada, según el método: tras una corrección, extraer la regla y su alcance sin que la persona lo pida, aplicarla al siguiente encargo pertinente y retirarla o acotarla si una corrección posterior la contradice. No aprender la voz de la persona de textos que inventó el agente. Tres correcciones son un ejemplo, no un umbral.

## Capacidades

Una capacidad es un procedimiento probado que va a repetirse, empaquetado con sus archivos.

`sb_learning capability(title, procedure, scope, test_evidence, entity?, expected?, status?, attachments?, description?)`:

- `procedure` es el texto del procedimiento; `description`, una frase para identificarlo.
- `attachments` son `{name, path | text}` con nombres relativos (por ejemplo `assets/plantilla.typ`), sin `..`; cada archivo se guarda por huella con su tipo. El límite de almacenamiento procede de `resources.max_bytes` de la instancia (64 GiB si no se configura otro valor); no hay un tope universal de 256 MB.
- `status`: `candidate` por defecto; `available` exige `test_evidence` con referencias a entidades existentes; `retired` la deja de ofrecer.
- Cada revisión es completa: título, procedimiento, ámbito, evidencia y todos los adjuntos.
- Es opcional y no concede permisos (`authority: no_new_permissions`).

`capability_export(entity, destination)` escribe una carpeta de skill (`SKILL.md` con `name` y `description` en la cabecera, más los adjuntos con bytes idénticos) en una carpeta nueva con el nombre normalizado. La escritura se prepara aparte y se mueve al final: nunca sobrescribe una carpeta existente y, si falta un original, no deja nada a medias.

`capability_import(path, scope, test_evidence?, status?, entity?, expected?)` lee:

- Una carpeta de skill con `SKILL.md` y sus archivos (`assets/`, `references/`, `agents/`…).
- Una capacidad de Second Brain 4.3.1: carpeta con un archivo hermano `<nombre>.md` que contiene la definición.

La cabecera original se conserva línea a línea (también claves anidadas), de modo que exportar e importar devuelve la misma skill. Los archivos ocultos se ignoran y un enlace que salga de la carpeta se rechaza. En la auditoría de 5.0, las siete capacidades de usuario de 4.3.1 se importaron y exportaron idénticas. Pruebas: [`tests/test_capabilities.py`](../tests/test_capabilities.py).

Conducta esperada: recuperar una capacidad antes de reconstruirla y descartarla si sus supuestos no encajan con el caso. Sin cuotas: no todo encargo aprende ni crea capacidades.

## Garantías del código frente a conducta

| Garantiza el código | Depende del agente |
|---|---|
| Señales con cita y origen en cada aprobación y enmienda; supuestos marcados al aprobar, enmendar y recibir feedback. | Etiquetar supuestos útiles en cada propuesta. |
| Una preferencia exige evidencia humana con cita y ámbito común, o una declaración localizada de la persona. | Extraer la regla correcta, con el alcance correcto, y aplicarla después. |
| Retirada con historia; las preferencias nunca dan permisos. | Detectar cuándo una corrección contradice una preferencia. |
| Capacidad `available` solo con evidencia de prueba; adjuntos por huella; exportar e importar sin pérdidas ni sobrescrituras. | Decidir qué merece ser capacidad y cuándo no aplicarla. |
