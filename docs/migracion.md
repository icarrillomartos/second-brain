# Migración desde Second Brain 4.3.1

Second Brain 5.0 (versión 5.0.0) incluye una herramienta que traslada una bóveda de Second Brain 4.3.1 a una instancia 5.0. La herramienta solo abre la bóveda 4.3.1 para leer: no escribe, mueve ni borra nada en ella, y rechaza cualquier destino, almacén de originales o informe situado dentro de ella (o que la contenga). Por eso la bóveda sigue siendo la vuelta atrás. Lo que la herramienta no puede impedir es que otro proceso (por ejemplo, el controlador de 4.3.1) escriba en la bóveda mientras migra: eso se detecta y se informa aparte.

La herramienta trabaja en tres pasadas (mecánica, de revisión y de verificación), admite un ensayo en seco que no escribe nada, y puede repetirse o reanudarse sin duplicar. El código está en `second_brain/migrate.py`; las pruebas, en `tests/test_migration.py`.

## Comando

```sh
python3 -m second_brain --root <instancia 5.0> migrate --from <bóveda 4.3.1> [--dry-run] [--only-originals] [--originals clone|copy|link|skip] [--vault <almacén de originales>] [--user-source <patrón>]... [--user-source-declaration "<cita literal>"] [--report <carpeta>]
```

| Opción | Efecto |
|---|---|
| `--root` | Instancia 5.0 de destino. Si no existe, se crea (como `init`); si existe, se reanuda sobre ella. No puede estar dentro de la bóveda 4.3.1 ni contenerla. |
| `--from` | Bóveda 4.3.1 de origen (la carpeta que contiene `memoria/`). Solo lectura. |
| `--dry-run` | Ensayo en seco: lee, planifica y emite el informe; no crea la instancia ni escribe nada en el destino. |
| `--originals clone` | Valor por omisión. Clon *copy-on-write* de APFS (`cp -c`, que usa `clonefile`): un archivo independiente, sin inodo compartido con 4.3.1 y sin ocupar espacio extra mientras ninguno de los dos cambie. El clon se nombra por la huella de sus propios bytes. Si el volumen no admite clones (otro volumen, otro sistema de archivos), copia los bytes y lo anota una vez como `clone_unavailable_copied`. |
| `--originals copy` | Copia cada original al almacén por su SHA-256, en flujo y con escritura atómica. Ocupa el espacio completo. |
| `--originals link` | **Peligroso; no recomendado.** Enlace duro (*hardlink*): el objeto 5.0 y el archivo 4.3.1 son el mismo inodo. Si 4.3.1 sigue en uso y reescribe ese archivo en su sitio, el objeto 5.0 cambia con él y deja de coincidir con su huella. Solo tiene sentido con 4.3.1 retirada. Requiere el mismo volumen; si el sistema lo rechaza, el original queda pendiente (`link_failed`). |
| `--originals skip` | No trae bytes: registra huella (la declarada por 4.3.1 o calculada), ruta y tamaño, y el original queda pendiente en `pending_objects`. `--only-originals` (o una ejecución completa con `clone`, `copy` o `link`) lo completa después. |
| `--only-originals` | Completa los originales pendientes de una instancia ya migrada (por ejemplo, tras `skip`) con `clone`, `copy` o `link`. No escribe eventos ni cambia textos, decisiones o revisiones. |
| `--vault` | Almacén de originales de una instancia nueva (por omisión, la carpeta hermana `<root>-originales`). No puede estar dentro de la bóveda 4.3.1; tampoco se acepta una instancia existente cuyo almacén lo esté. |
| `--user-source` | Patrón (estilo `fnmatch`) de identificadores 4.3.1 cuyas fuentes la persona declara como suyas. Repetible. Solo se aplica junto con `--user-source-declaration`. Ver «Autoría». |
| `--user-source-declaration` | La cita literal de la persona que declara esas fuentes como suyas. Se guarda como fuente de rol usuario y se cita en el `role_basis` de cada fuente afectada. Sin ella, los patrones se ignoran y se anota `user_source_without_declaration`. |
| `--report` | Carpeta adicional, fuera de la bóveda, donde guardar `informe.json` e `informe.md` (en ensayo en seco y en migración real). |

La salida es JSON. Siempre incluye `summary` con recuentos enteros (`notes`, `sources`, `originals`, `originals_pending`, `links`, `jobs`, `receipts`, `capabilities`, `preferences`, `issues`), `source_untouched` y el informe completo. En una migración real, el mismo informe queda en `<root>/migracion/informe.json` y `<root>/migracion/informe.md`.

Uso recomendado:

1. Ensayo en seco y lectura del informe.
2. Migración con `--originals skip` (rápida; trae todo el texto, los registros y las huellas).
3. `--only-originals` (con `clone` por omisión) cuando el almacén de originales esté donde debe vivir. Solo transfiere lo pendiente.
4. Abrir la instancia con `begin` y buscar con `memory.search`.

Conviene ejecutarla con 4.3.1 en reposo (sin clientes trabajando en la bóveda) o sobre una copia: si otro proceso escribe en la bóveda durante la migración, la comprobación final lo detecta y lo informa.

## Qué se lee de 4.3.1

El catálogo se construye con las mismas reglas que `sistema/controles/indice_memoria.py` de 4.3.1, pero sin su caché (que escribiría en `entorno/runtime/`):

- Filas del índice global `memoria/indice.md` y de los índices de encargo `proyectos/*/encargos/*/indice.md`, más todo `memoria/**/*.md`, excluidas las carpetas históricas (`historial`, `operaciones`, `recibos`, `eventos`, `evidencias`, `entregables`, `planes`, `procesados`). Un enlace de un índice de encargo se resuelve primero desde la carpeta de ese índice y después con la regla de 4.3.1 (desde `memoria/`); 4.3.1 solo aplicaba la segunda y declaraba inseguras rutas correctas como `../../../../memoria/fuentes/x.md`.
- Cada nota: cabecera YAML o JSON entre `---`, con `id` y `kind`; máximo 512 KB.
- 5.0 no tiene dependencias, así que la cabecera YAML se lee con un lector propio del subconjunto que usa 4.3.1 (mapas y listas de bloque, escalares planos, entrecomillados y de bloque, colecciones en línea, anclas y alias). Se contrastó con PyYAML sobre los 2.735 archivos con cabecera de la bóveda real: resultado idéntico en todos (el único desacuerdo fue un archivo que el controlador de 4.3.1 reescribió entre las dos lecturas). Las fechas se conservan como el texto escrito.
- Encargos: cada carpeta `proyectos/<p>/encargos/<e>/`.
- Capacidades: cada carpeta `capacidades/usuario/<nombre>/` con su `<nombre>.md` hermano.
- Originales: `adjuntos/<proyecto>/originales/<id>/r<N>/…`, agrupados por `<id>`.

No se leen `.git`, `entorno/`, `.obsidian/` ni enlaces simbólicos (estos se anotan como incidencia).

## Correspondencia 4.3.1 → 5.0

La identidad 5.0 se deriva del identificador 4.3.1 de forma estable: `<tipo 5.0>/<id 4.3.1>`.

| 4.3.1 | 5.0 | Identidad | Notas |
|---|---|---|---|
| Fuente (`kind: source`) | `source` | `source/<id>` | El original es el archivo de `storage` (o el primero del grupo de `adjuntos/`); todos los archivos del grupo van en `files`. Sin original, el texto de la ficha es el original. El texto es el cuerpo de la ficha; `access: excerpt` en la procedencia da `partial_extraction`. |
| Conocimiento (`knowledge`), `note` | `note` | `note/<id>` | Categoría y autoría en la pasada de revisión. |
| Experiencia | `note`, categoría `experience` | `note/<id>` | Autoría del agente. |
| Artefacto (ficha de entregable) | `note`, categoría `synthesis` | `note/<id>` | Los bytes del entregable van con su encargo. |
| Estado de encargo (`kind: project` en `encargos/<e>/estado.md`) | `job` | `job/<id>` | Ver «Encargos». |
| Estado de proyecto u otra nota `project` | `note`, `synthesis` | `note/<id>` | |
| Perfil | `preference` declarada o `note` | `preference/<id>` o `note/<id>` | Ver «Autoría». |
| Referencia externa citada como procedencia (URL, «mensaje humano», ruta) | `source` de referencia | `source/ref-<20 primeros hex del SHA-256 de la referencia>` | Solo la referencia; estado `pending_extraction`, porque su contenido no se leyó al migrar. |
| Grupo de `adjuntos/` sin ficha | `source` | `source/<id>` | Rol `external`, estado `pending_extraction`. |
| Nota sin procedencia (5.0 la exige) | Procedencia mínima: `source` del archivo 4.3.1 | `source/archivo-4.3.1/<id>` | Rol `assistant` (lo escribió el agente de 4.3.1), localización = ruta; se anota `note_without_provenance`. |
| Nota con `id` y sin `kind` (4.3.1 la omitía en silencio) | `note`, `synthesis` | `note/<id>` | `legacy_kind: untyped`; se anota `kind_missing`. |
| Declaración de `--user-source-declaration` | `source` de rol `user` | `source/declaracion-migracion-<16 hex>` | Texto: la cita literal. |
| Capacidad de usuario | `capability` | `capability/<id del .md hermano>` o `capability/<carpeta>` | Mediante `capabilities.import_skill`. |
| `memoria/historial`, `memoria/operaciones`, índices | `observation` | `observation/migracion-4.3.1/<nombre>` | Archivos conservados tal cual. |
| Identificador repetido | igual, con sufijo | `<tipo>/<id>~dup-<8 hex>` | 4.3.1 ocultaba ambas copias; aquí la primera ruta conserva el id y la otra no se pierde. |

Cada carga útil migrada lleva `migration` (versión de origen y destino, migrador, `legacy_id`, `legacy_kind`, ruta, huella de la migración, archivo 4.3.1 completo como original y huella de su cuerpo) y `legacy` (la cabecera 4.3.1 completa; si supera 256 KB, solo sus claves, porque el archivo íntegro ya está en `migration.file`).

### Relaciones

- `links` → `links` con `relation` y `reason`. Si 4.3.1 no escribió motivo, el motivo dice «Vínculo «relación» migrado de 4.3.1 sin motivo escrito». Un destino que no existe va a `migration.unresolved`, nunca a un vínculo colgante.
- `depends_on` → `depends_on` con la revisión 5.0 leída del destino, como la procedencia; así 5.0 avisa cuando la dependencia cambie. Si 4.3.1 guardaba la huella del destino y ya no coincidía, se conserva en `legacy_sha256` y se marca `legacy_changed`.
- `provenance` → `provenance` con entidad, revisión, localización y alcance (`full`, `excerpt` o `metadata`); fecha y versión se guardan como `legacy_accessed` y `legacy_version`. Las entradas sin fuente (por ejemplo, las de tipo `runtime`) quedan en `migration.legacy_provenance_without_entity`.
- Las referencias con revisión se escriben en orden topológico. Una dependencia circular no puede citar una revisión que aún no existe: esa arista se conserva como vínculo `depends_on` o `cites` sin revisión, con el motivo explicado, y se lista en `cycle_edges`.

### Encargos

Cada carpeta de encargo es un `job` con estado `migrated`:

- Contrato (`objective`, `output`, `criteria`, `limits`, `effects`) derivado, por este orden, de `approved_plan.plan` del estado, del JSON de plan al que apunta `approved_plan`, del plan JSON más reciente o, si solo hay planes en Markdown, del objetivo escrito. `contract_basis` dice de dónde salió y `contract_complete` si había criterios y salida.
- `approval` vale `null`: 5.0 no hereda autorizaciones que no puede comprobar. Un encargo migrado no se continúa directamente; se abre uno nuevo que lo cite como memoria.
- Se conservan como originales, byte a byte: `estado.md`, `indice.md`, los archivos de primer nivel y las carpetas `planes`, `recibos`, `evidencias`, `fuentes`, `respuestas` y `artefactos` (`legacy_records`; texto siempre, binarios según `--originals`), y `entregables/` (`deliverables`, según `--originals`). Los recibos 4.3.1 no se convierten en recibos 5.0, porque no hubo un sellado 5.0: quedan en `legacy_receipts` y `legacy_receipt_entries`.
- Las fichas que viven dentro del encargo se vinculan con la relación `contains`.
- Las demás carpetas de trabajo del encargo (`work/`, `produccion/`, `investigacion/`…) no migran; su recuento aparece en `not_migrated` y siguen en 4.3.1.

### Capacidades

`import_skill` lee la carpeta (con `SKILL.md`, o con el `.md` hermano como definición si no lo hay) y empaqueta sus archivos con huella. Cuando existen ambos, una segunda revisión añade el `.md` hermano como adjunto `definicion-4.3.1/<nombre>.md`. El ámbito sale de `scopes` del hermano o, en su defecto, es `usuario`. Quedan como `candidate`: su eficacia en 5.0 aún no está probada.

## Autoría: la pasada de revisión

5.0 exige lo que 4.3.1 dejaba al texto: quién afirma y con qué respaldo. La regla de autoría de `memory.note` se aplica igual: una postura del usuario solo existe si todas sus procedencias son fuentes de rol `user`.

**Rol de cada fuente.** Solo cuenta lo que 4.3.1 registró en los campos `source`, `kind` y `role` de cada entrada de procedencia, buscado por palabras completas; nunca la `location`, las rutas, las URL ni los esquemas `dropbox:`, `file:` o `sb-resource:`. Así, una ruta con «-ivan», un enlace a `dropbox:/second-brain-ivan/…`, una «entrevista al autor» o la revista «Human Relations» no hacen de una fuente algo del usuario.

- `user`: **todas** las entradas llevan un marcador explícito de mensaje o feedback humano: «mensaje humano», «human message», «user message», «feedback», «feedback humano», «usuario» (como «usuario:conversación…» o «usuario-chat»), «petición humana», «aprobación humana»; o `role: user`, o un `kind` como `direct_user_feedback`. Un archivo que la persona aportó (PDF, capturas, adjuntos, imágenes, audio, documentos) conserva su propio autor y no cuenta como `user`.
- `assistant`: todas las entradas nombran un generador o agente (imagegen, «generado», agente, Codex, Claude…).
- `external`: todo lo demás, incluidas las mezclas. Es el valor conservador: nunca respalda una postura del usuario.

Las fuentes dudosas (mezcla de marcador humano y otro origen, o una pista débil como «Iván» o «autor» en la ruta) se listan en `review.roles_to_confirm` para que la persona las confirme. El rol y su base (`role_basis`) quedan en `origin`.

**Categoría de cada conocimiento** según `epistemic_status`:

| Estado 4.3.1 | Categoría 5.0 | Autor |
|---|---|---|
| referencia-citada, marco-institucional, feedback-externo | `external_claim` | La fuente citada |
| reflexion-propia | `user_position` solo con todas las fuentes de rol usuario; si no, `synthesis` en revisión | Usuario / agente |
| hipotesis-propia | `hypothesis` | Agente |
| sintesis-agente | `synthesis` | Agente |
| practica-observada | `experience` | Agente |
| pregunta-agente | `question` | Agente |
| Estados no estándar | Por palabra clave (referencia, síntesis, hipótesis, práctica, pregunta, autorrelato…), listados en el informe | Según categoría |
| Sin estado o sin correspondencia | `synthesis` con estado `needs_review` | Agente |

Una cita ajena nunca se convierte en postura del usuario: si no hay respaldo de rol usuario, la nota queda como síntesis del agente, con `needs_review` y el motivo en `migration.review_reasons`.

**Perfiles.** Un perfil con al menos una procedencia de rol usuario se migra como preferencia declarada (`category: declared_preference`, `author: user`, `authority: never_permission`, `declarations` con entidad, revisión y localización), con la misma forma y las mismas condiciones que `memory.learn` con `declarations`. Si 4.3.1 no escribió localización, se usa la real: ruta y línea del perfil 4.3.1 donde figura esa procedencia (por ejemplo, `memoria/perfil/x.md:8`). Sin procedencia de rol usuario, el perfil es una nota de síntesis del agente. En 4.3.1 la conversación original no se guardaba: la preferencia lo dice en su `explanation`.

**Puertas de 5.0.** Antes de escribir, cada carga útil pasa las mismas condiciones que imponen `memory.note` (categoría, vigencia, contenido, autor, alcance, procedencia con revisión, localización y alcance de lectura; postura del usuario solo con fuentes de rol usuario; síntesis e hipótesis del agente; dependencias con revisión y motivo; vínculos con relación y motivo), `memory.learn` (declaraciones de rol usuario localizadas) y `capture` (rol y autor). Una carga que no las pasa no se escribe: queda como incidencia `gate_failed` y la verificación la cuenta como ausente. Al final se comprueba que todo vínculo llega a una entidad existente (`link_target_missing` si no).

**Fuentes declaradas por la persona.** Muchas fuentes de 4.3.1 son escritos propios guardados en servicios externos (por ejemplo, apuntes de Notion): por su URL quedan como `external`. Si la persona confirma que son suyas, `--user-source 'src-leinn-notion-*' --user-source-declaration "<sus palabras>"` las marca como `user`. Su cita se guarda como fuente de rol usuario y cada fuente afectada la cita en `role_basis` (`declared:--user-source:source/declaracion-migracion-…`). Sin la cita, el patrón no se aplica. Es una decisión de la persona, no del agente.

## Verificación de ida y vuelta

Tras escribir, el comando comprueba y deja en el informe:

- **Recuentos por tipo:** notas 4.3.1 por `kind` = entidades 5.0 por `migration.legacy_kind`.
- **Relaciones:** por campo, entradas 4.3.1 = migradas + conservadas como vínculo + listadas como no resueltas o sin entidad.
- **Textos:** para cada nota, el archivo 4.3.1 conservado en el almacén tiene la misma huella que el leído y el cuerpo 5.0 es idéntico; también los registros de encargo.
- **Originales:** cada objeto presente se rehace por SHA-256 (todos los de hasta 32 MB y una muestra de 20 mayores); los pendientes se cuentan.
- **Muestra de vínculos:** 200 vínculos 4.3.1 al azar (semilla fija) llegan a la entidad 5.0 correspondiente con la misma relación.
- **Integridad SQLite** con una conexión nueva de solo lectura.
- **Origen intacto** (`untouched.coverage` lo declara en el informe): al empezar se guardan la huella SHA-256 de **todos** los textos leídos, la huella y la fecha de una **muestra** al azar de hasta 200 originales de 32 MB o menos, y el tamaño y la fecha de **todos** los originales referenciados; al terminar se recalculan. `source_untouched: true` significa que nada de eso cambió. No cubre el contenido de los originales fuera de la muestra (solo tamaño y fecha) ni los archivos que no migran.

## Idempotencia y reanudación

Cada entidad guarda en `migration.fingerprint` la huella de lo que la produjo (archivos, decisiones de revisión, revisiones citadas y versión del migrador), y la instancia guarda la revisión exacta que escribió la migración. Al repetir:

- una entidad con la misma huella no se reescribe;
- una que cambió en 4.3.1 recibe una revisión nueva **solo si su cabeza actual es exactamente la revisión que escribió la migración**;
- si la entidad cambió en 5.0 después de migrarse (una nota corregida con `memory.note`, por ejemplo), no se toca: queda la versión 5.0, se anota `changed_in_5_0` y la verificación la cuenta sin compararla con 4.3.1. Los originales ya presentes se reconocen por huella, con una caché local por ruta, tamaño y fecha. Las escrituras se confirman en lotes de 100: una interrupción deja lo confirmado y la siguiente ejecución completa el resto. Una capacidad guarda su huella en el estado local de la instancia, porque su carga útil no admite campos ajenos.

Al terminar, si la instancia no tiene perfil, se crea `profile/user` (nombre de `.second-brain/instance.json` de 4.3.1 o de la carpeta; propósito «Memoria migrada desde Second Brain 4.3.1»; procedencia: ruta de origen y fecha), para que `begin` no repita la bienvenida.

## Qué garantiza el código y qué queda para el agente

Garantiza el código: la bóveda 4.3.1 solo se abre para leer y ningún destino, almacén o informe puede quedar dentro de ella; las puertas de 5.0 se aplican a cada carga útil; una entidad editada en 5.0 nunca se sobrescribe; los clones no comparten inodo con 4.3.1; huellas de todo lo trasladado; identidad estable; relaciones conservadas o listadas, nunca descartadas en silencio; regla de autoría de 5.0; ninguna aprobación ni sellado heredados; idempotencia; informe con lo que no migra.

Depende del agente y de la persona: revisar las notas en `needs_review` y las posturas rebajadas a síntesis; decidir qué fuentes son de la persona (`--user-source`); completar extracciones de las fuentes de referencia que se necesiten; abrir encargos nuevos para continuar el trabajo migrado; decidir si trasladar las carpetas de trabajo que no migran.

## Límites

- Las carpetas de trabajo de los encargos, `sistema/` y los temporales no migran; siguen en 4.3.1. En la bóveda real son 88.693 archivos y 40,2 GB, casi todos en `proyectos/<carpeta-privada>`.
- Los entregables de los encargos son originales: en la bóveda real, 19.113 archivos y 34,0 GB, que se suman a los 11,5 GB de `adjuntos/`. Con `clone` no ocupan espacio extra mientras no cambien; con `copy` ocupan su tamaño completo; `link` comparte el inodo con 4.3.1 y no se recomienda mientras 4.3.1 siga en uso.
- Las revisiones anteriores de `memoria/historial` se conservan como archivos, no como eventos anteriores de cada entidad.
- La clasificación de roles es conservadora: puede dejar como `external` escritos propios (para eso están `roles_to_confirm` y `--user-source` con declaración).
- Un clon o una copia se hacen archivo a archivo; si 4.3.1 reescribe un original durante la migración, el objeto 5.0 corresponde a los bytes clonados y la comprobación de origen lo informa.
- Una huella declarada por 4.3.1 que no coincida con los bytes reales se anota (`original_hash_differs_from_4.3.1`) y se usa la real.
- Un original declarado en una ficha cuyo archivo falta en 4.3.1 queda pendiente con la huella declarada (`original_missing_in_4.3.1`).

## Cómo revertir

La herramienta no escribe en la bóveda 4.3.1, así que basta con seguir usándola. Para descartar la migración, se borran la carpeta de la instancia 5.0 y su almacén de originales. Los clones y las copias son archivos independientes; con `link`, borrar el almacén elimina solo los enlaces duros y los archivos de 4.3.1 siguen en su sitio.

## Diagnóstico

- `migracion/informe.md` resume; `migracion/informe.json` detalla `issues` (hasta 2.000), `review.needs_review_items`, `review.downgraded_items`, `cycle_edges` y `verification`.
- Estado de la última ejecución: clave local `migration:state` de la instancia (`running`, `written`, `verified` o `verification_failed`).
- Originales pendientes: `begin` los cuenta en `pending_objects`; repetir con `--originals copy` los completa.
- `source_untouched: false` lista en `untouched.changed_during_run` los archivos que cambiaron mientras se migraba; la herramienta no escribe en el origen, así que indica otro proceso trabajando en la bóveda.
- `complete: true` significa que no hay problemas reales. Los originales omitidos a propósito (`skip`) quedan como pendientes sin impedirlo, y un cambio hecho por otro proceso en el origen se informa aparte en `source_changed_during_run`.
- `complete: false` y `verification.ok: false` señalan qué falló: recuentos, relaciones, textos, objetos dañados, entidades ausentes (también las que no pasaron una puerta), muestra de vínculos o SQLite.

## Ensayos del 12 de noviembre de 2026

Ejecutados con la versión del migrador `second-brain-4.3.1-to-5.0.0/3`, que incorpora las correcciones de la revisión independiente (roles, clones, protección del trabajo hecho en 5.0, puertas, rutas de índices de encargo).

### Ensayo en seco sobre la bóveda real

`python3 -m second_brain --root /tmp/sb-migracion-ensayo migrate --from <bóveda 4.3.1 de origen> --dry-run` terminó en unos 5 segundos, no creó el destino y dejó el origen intacto: 1.531 textos por huella, una muestra de 200 originales por huella y 23.736 originales por tamaño y fecha.

| Concepto | Recuento |
|---|---|
| Notas | 1.374: 646 conocimientos, 456 fuentes, 174 artefactos, 71 estados de proyecto o encargo, 9 perfiles, 5 experiencias, 1 nota y 12 notas sin `kind` |
| Relaciones | 4.244 vínculos (4.157 con destino), 2.804 dependencias (2.788 con destino), 2.524 procedencias |
| Referencias externas citadas | 756, que pasan a fuentes de referencia |
| Fuentes 5.0 previstas | 1.254, incluidas 27 procedencias mínimas de notas que no tenían ninguna |
| Roles de las fuentes | 237 `user` con marcador explícito de mensaje humano; 959 `external` (599 por URL, 14 mezclas); 44 `assistant`; 153 para confirmar en `roles_to_confirm` |
| Originales en `adjuntos/` | 3.906 archivos, 11,5 GB, 195 grupos (15 sin ficha) |
| Originales sujetos a `--originals` | 23.736 archivos, 54,0 GB (incluidos 19.113 entregables, 34,0 GB) |
| Textos y registros conservados siempre | 8.268 archivos, 285 MB |
| Trabajo | 37 proyectos, 133 encargos (13 con plan estructurado), 159 planes, 361 recibos (319 archivos JSON de recibo) |
| Capacidades, perfiles, mapas | 7 capacidades, 10 archivos de perfil (9 en el catálogo), 12 mapas |
| Revisión | 443 síntesis, 305 afirmaciones externas, 71 experiencias, 42 hipótesis, 10 preguntas, 5 posturas del usuario; 109 posturas sin fuente de rol usuario rebajadas a síntesis; 183 notas en revisión; 6 perfiles como preferencias declaradas y 3 como notas |
| Incidencias del índice | 170 relaciones sin destino, 168 notas sin indexar, 21 destinos ausentes, 46 otras; 530 incidencias en total |

Resumen: 1.374 notas, 1.254 fuentes, 23.736 originales, 4.157 vínculos, 133 encargos, 361 recibos, 7 capacidades, 6 preferencias, 530 incidencias.

### Migración completa sobre una copia

Copia de la bóveda sin `adjuntos/`, `.git`, `entorno/` ni `.obsidian/`; de `proyectos/` solo los archivos de texto (Markdown, JSON, texto, YAML, CSV, HTML, Typst): 1,7 GB. Tres ejecuciones seguidas: migración con `--originals skip` (unos 11 segundos), repetición, y `--only-originals` con `clone` (unos 33 segundos).

| Comprobación | Resultado |
|---|---|
| Entidades escritas | 2.265; la repetición, 0 escritas y 2.265 sin cambios |
| Recuentos por tipo | iguales: 646 / 456 / 174 / 71 / 9 / 5 / 1 / 12 |
| Relaciones | vínculos 4.244 = 4.244; dependencias 2.804 = 2.804; procedencias 2.524 = 2.524 |
| Textos por huella | 6.719 comprobados, 0 diferencias |
| Originales tras `skip` | 13.530 referenciados; 7.297 presentes y verificados; 0 dañados; 6.233 pendientes |
| Tras `--only-originals` | 6.026 clonados, ningún evento nuevo; 13.321 presentes y verificados; 209 pendientes (originales que la copia no lleva) |
| Muestra de vínculos | 200 comprobados, 0 ausentes |
| SQLite | `ok` |
| Origen intacto / completa | sí / sí, en las tres ejecuciones |
| `begin` | onboarding `ready`, perfil «Second Brain de ejemplo» |
| `memory.search` | «Kolb aprendizaje experiencial»: notas de LEINN sobre Kolb; «infografía Everleinner»: fichas de infografías y la preferencia declarada de infografías didácticas |

Resumen de la copia: 1.374 notas, 1.239 fuentes, 10.466 originales, 4.153 vínculos, 133 encargos, 360 recibos, 7 capacidades, 6 preferencias. Las cifras de fuentes y originales son menores que en la bóveda real porque la copia no lleva `adjuntos/` ni los binarios de los encargos.
