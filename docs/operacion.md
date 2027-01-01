# Operación

Guía para diagnosticar y resolver problemas de un espacio de Second Brain 5.4.1. En el uso normal la persona no necesita nada de esto: el agente lee los mismos estados y los explica en llano. Para comandos, usa el ejecutable `second-brain` de la ruta que elegiste al instalar el runtime o `python3 -m second_brain` desde el código fuente. No hace falta abrir una aplicación Mac para reparar una instalación portable.

## Diagnóstico

`second-brain --root <espacio> doctor` (o `sb_context doctor` desde el cliente) devuelve:

| Campo | Qué dice |
|---|---|
| `version`, `runtime`, `system` | Versión de Second Brain, de Python y sistema operativo. |
| `integrity` | `ok` o los errores de `PRAGMA integrity_check`, leídos con una conexión nueva de solo lectura para no fiarse de cachés de otra conexión. |
| `instance` | Identidad de la instancia. |
| `vault_available` | Si la carpeta de originales existe y es accesible. |
| `sync` | Estado de sincronización: eventos y originales pendientes, conflictos, último intento y una frase llana. |
| `model_observed` | Siempre `null`: el diagnóstico no inventa el modelo. |
| `client_validation`, `authority` | Recordatorios: la configuración no certifica la conducta del agente; los permisos del cliente mandan. |

Otras consultas útiles: `sb_sync status`, `sb_context begin` (conflictos, reservas, originales pendientes), `sb_usage audit` y `sb_context history` de una entidad.

Para clientes o automatizaciones que solo deban consultar, el modo `--read-only` restringe las operaciones MCP de memoria antes del despacho. Sus garantías y límites de archivos SQLite están en [Consulta sin mutaciones](next54-readonly.md).

## Fallos típicos y qué hacer

| Síntoma | Causa | Qué hacer |
|---|---|---|
| La entrega dice `pending` o el estado de sincronización es `pending` con error. | El remoto no responde, la sincronización está desactivada o el servicio no está activo. | El trabajo local y su cola se conservan. Comprueba `sb_sync status`, el servicio y `last_error`/`last_attempt`. Si el remoto vuelve y no hay un bloqueo declarado, el coordinador reintenta con espera acotada; `sb_sync run` solicita un intento explícito. El cliente no hace la red por su cuenta. Con Git, comprueba que la credencial del llavero sigue siendo válida. |
| `pending_objects` mayor que cero. | Un evento cita un original que aún no ha llegado a la carpeta de originales (Dropbox no ha terminado de copiar o este Mac no tiene la carpeta). | Espera a que Dropbox termine o indica la carpeta correcta. Se puede seguir trabajando; ese entregable no se sella ni se entrega hasta que llegue. Un original con huella distinta aparece con motivo `hash_mismatch`: no se usa. |
| `begin` devuelve conflictos o una entidad dice «Hay versiones divergentes». | Dos equipos o sesiones cambiaron lo mismo desde la misma revisión. | Lee ambas cabezas (`get` con `revision`), decide y llama a `resolve` con las dos y una explicación. El resto del espacio sigue funcionando. |
| Una reserva aparece como de otra sesión. | Otra ventana o cliente trabaja sobre esa entidad. | Es un aviso. Coordina o continúa sabiendo que puede haber que reconciliar. Caduca sola. |
| `begin` devuelve `ready: false`. | Ocurre cuando se pidió `require_fresh=true` y no hay una observación remota fresca. `local_ready` informa por separado si la sesión local está disponible; `worker_active` no bloquea la lectura local. | Si la tarea exige frescura remota, consulta `sb_sync status` y corrige el motivo pendiente o bloqueado antes de reclamarla. Si no la exige, trabaja con la memoria local e indica que la frescura remota no está verificada. No repitas `begin(require_fresh=true)` como vía para esperar: con sync desactivado no puede producir una observación remota. |
| El instalador dice que no coincide la huella de un archivo del programa. | El paquete descargado está dañado o alterado. | Descarga de nuevo el paquete y compara tamaño y SHA-256 con el manifiesto. La instalación anterior no se ha tocado. |
| El cliente no ve las herramientas `sb_*`. | El cliente no aceptó el servidor del proyecto, o la configuración apunta a un runtime que ya no está instalado. | Abre el proyecto en el cliente y revisa su configuración MCP. Si falta el runtime, instala una versión desde el manifiesto y ejecuta `second-brain --root <espacio> setup --client <cliente>` para volver a registrar el cliente. En Codex puede hacer falta aprobar los hooks del proyecto. Una herramienta ausente es un problema de configuración, no una razón para desactivar controles. |
| El cliente pide permisos todo el rato o nunca. | El perfil elegido. | Vuelve a ejecutar `setup --profile` con otro perfil o abre Second Brain sobre el espacio. Si editaste a mano `.claude/settings.json` o las claves de `config.toml`, `setup` no los pisa y pide reconciliar. |
| El agente no puede usar una función que requiere permiso de macOS. | El sistema no ha concedido el permiso concreto que pidió el cliente o el runtime. | Atiende el aviso real del sistema y concede solo el permiso pertinente si corresponde. No concedas Acceso total al disco de forma general ni cambies TCC para evitar un rechazo. |
| El servicio aparece habilitado o hay un PID, pero el coordinador no informa actividad. | La definición se registró, pero el proceso puede no haber podido abrir la instancia; macOS puede tener pendiente un aviso de Documents para el Python del runtime. | Confirma el estado fresco del coordinador y un intento actual que haya procesado la cola esperada. Atiende el aviso real del sistema; no cambies TCC ni des Acceso total al disco indiscriminadamente. |
| Una fuente queda `pending_extraction`. | Formato sin extractor, PDF protegido, audio sin permiso de reconocimiento de voz o sin modelo local en español. | El original está guardado. Concede el permiso o extrae el texto por otro medio y regístralo con `extracted`. |
| `setup` dice «Archivo editado por la persona; no se sobrescribe». | Cambiaste un archivo gestionado o su propiedad ya no coincide con el registro del espacio. | Conserva tu versión. Revisa el archivo y el cambio que querías aplicar; reconcilia explícitamente la propiedad antes de volver a ejecutar `setup`. El setup no debe borrar el archivo para forzar su sustitución. |
| `integrity` distinto de `ok`. | Base de datos dañada. | No la edites. Haz copia de la carpeta del espacio y recupera desde el remoto con `restore` en una carpeta nueva, o restaura una copia de seguridad. |
| `restore` dice que la carpeta no está vacía. | Se intentó recuperar sobre un espacio existente. | Elige una carpeta nueva: la recuperación nunca mezcla instancias. |
| El remoto «pertenece a otra instancia». | Ese repositorio o carpeta ya guarda otro espacio. | Para continuarlo, recupéralo (ruta C); para empezar de cero, usa un repositorio vacío nuevo. |

## Dónde vive cada cosa

| Ruta | Contenido |
|---|---|
| Carpeta de runtime elegida durante la instalación | Runtime versionado, su manifiesto, licencias y herramientas. La instalación es independiente de los espacios y no sustituye un runtime existente. |
| `<espacio>/instance.json` | Identidad de instancia y dispositivo, carpeta de originales, configuración de sincronización. |
| `<espacio>/state.sqlite3` (+ `-wal`, `-shm`) | Eventos, cabezas, cola, índices, reservas y estado local. |
| `<espacio>/METHOD.md`, `AGENTS.md`, `CLAUDE.md`, `BIENVENIDA.md`, `PERMISOS.md` | Instrucciones para el cliente. |
| `<espacio>/.mcp.json`, `.claude/`, `.codex/config.toml`, `.agents/skills/` | Adaptadores de cada cliente. |
| `<espacio>/.second-brain-files.json` | Huellas de los archivos gestionados y perfil elegido. |
| `<originales>/entregas/<encargo>/<recibo>/` | Copias legibles de entrega bajo la política predeterminada `vault`. Instancias legacy pueden conservar `<espacio>/deliveries/<recibo>/`. |
| `<espacio>/scratch/`, `model-runs/` | Temporales por encargo y pasos del ejecutor nativo; `tidy` los limpia. |
| `<espacio>/exports/` | Vistas Markdown generadas con `export`. |
| `<espacio>/.sync-cache/` | Caché del repositorio de datos de Git. No es un directorio de trabajo; no lo edites. |
| `<originales>/objects/aa/<sha256>` | Originales y entregables por huella. En la ruta local, `<espacio>-originales` junto al espacio; con nube, `Dropbox/Second Brain/<repositorio>-originales`. |
| `<originales>/recovered/<sha256>/<nombre>` | Copias de originales recuperados con su nombre de archivo. |
| Repositorio Git de datos | `data/identity.json` y `data/events/<id>.json`. Solo texto. |

## Copia de seguridad

- **Con continuidad configurada**, Git guarda eventos y el proveedor de originales puede guardar los objetos. Una copia de recuperación solo queda comprobada cuando el estado remoto confirma los eventos y cada original requerido está presente con su huella; una ruta Dropbox local o un ACK de Git no demuestra por sí solo todos esos hechos.
- **En local**, cierra los clientes, el coordinador y cualquier otro escritor antes de copiar juntas la carpeta del espacio y la de originales. No copies solo `state.sqlite3` con escritores abiertos: copia también `-wal`, o mejor cierra los escritores primero.
- `sb_context export` genera una vista Markdown navegable con `events.json`, la historia completa en formato portable. Sirve para inspeccionar; no es la vía de restauración.
- Ninguna operación borra eventos ni originales; `tidy` solo borra temporales y trazas de pasos de modelo.

## Búsqueda semántica local

Consulta [búsqueda semántica local](busqueda-semantica.md) para preparación, estado, lotes, modelos, licencias y reversión. Los vectores y pesos son locales y reconstruibles; no se sincronizan como eventos. El núcleo sin extra sigue funcionando con búsqueda textual. Los componentes semánticos y el modelo se preparan aparte del runtime y de la instancia.
