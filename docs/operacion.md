# Operación

Guía para diagnosticar y resolver problemas de un espacio de Second Brain 5.0. En el uso normal la persona no necesita nada de esto: el agente lee los mismos estados y los explica en llano. Los comandos se escriben con el runtime instalado (`~/Library/Application Support/Second Brain/runtimes/<huella>/runtime/second-brain`) o, desde el código fuente, con `python3 -m second_brain`.

## Diagnóstico

`second-brain --root <espacio> doctor` (o `sb_context doctor` desde el cliente) devuelve:

| Campo | Qué dice |
|---|---|
| `version`, `runtime`, `system` | Versión de Second Brain (5.1.0), de Python y sistema operativo. |
| `integrity` | `ok` o los errores de `PRAGMA integrity_check`, leídos con una conexión nueva de solo lectura para no fiarse de cachés de otra conexión. |
| `instance` | Identidad de la instancia. |
| `vault_available` | Si la carpeta de originales existe y es accesible. |
| `sync` | Estado de sincronización: eventos y originales pendientes, conflictos, último intento y una frase llana. |
| `model_observed` | Siempre `null`: el diagnóstico no inventa el modelo. |
| `client_validation`, `authority` | Recordatorios: la configuración no certifica la conducta del agente; los permisos del cliente mandan. |

Otras consultas útiles: `sb_sync status`, `sb_context begin` (conflictos, reservas, originales pendientes), `sb_usage audit` y `sb_context history` de una entidad.

## Fallos típicos y qué hacer

| Síntoma | Causa | Qué hacer |
|---|---|---|
| La entrega dice `pending` o el estado de sincronización es `pending` con error. | El remoto no responde (sin red, credencial caducada, repositorio inaccesible). | Nada se ha perdido: la cola reintenta sola cada 20 segundos mientras el cliente está abierto, y al volver a abrirlo. Si persiste, mira `last_attempt.error`. Con Git, comprueba que la credencial del llavero sigue siendo válida (en el instalador: Conectar de nuevo). |
| `pending_objects` mayor que cero. | Un evento cita un original que aún no ha llegado a la carpeta de originales (Dropbox no ha terminado de copiar o este Mac no tiene la carpeta). | Espera a que Dropbox termine o indica la carpeta correcta. Se puede seguir trabajando; ese entregable no se sella ni se entrega hasta que llegue. Un original con huella distinta aparece con motivo `hash_mismatch`: no se usa. |
| `begin` devuelve conflictos o una entidad dice «Hay versiones divergentes». | Dos equipos o sesiones cambiaron lo mismo desde la misma revisión. | Lee ambas cabezas (`get` con `revision`), decide y llama a `resolve` con las dos y una explicación. El resto del espacio sigue funcionando. |
| Una reserva aparece como de otra sesión. | Otra ventana o cliente trabaja sobre esa entidad. | Es un aviso. Coordina o continúa sabiendo que puede haber que reconciliar. Caduca sola. |
| `begin` devuelve `ready: false` con `worker_active`. | Otra sincronización está en curso. | Reintenta en unos segundos; no leas memoria hasta entonces. |
| El instalador dice «No coincide la huella de un archivo del programa». | La aplicación descargada está dañada o alterada. | Vuelve a descargarla. La instalación anterior no se ha tocado. |
| El cliente no ve las herramientas `sb_*`. | El cliente no aceptó el servidor del proyecto, o se borró la carpeta de runtimes a la que apuntan los adaptadores. | Abre la carpeta del espacio en el cliente y acepta el servidor MCP del proyecto. En Codex puede hacer falta marcar el proyecto como de confianza. Si falta el runtime, abre Second Brain y elige ese espacio (ruta D): reinstala el runtime y reescribe los adaptadores. Una herramienta ausente es un problema de configuración, no una razón para desactivar controles. |
| El cliente pide permisos todo el rato o nunca. | El perfil elegido. | Vuelve a ejecutar `setup --profile` con otro perfil o abre Second Brain sobre el espacio. Si editaste a mano `.claude/settings.json` o las claves de `config.toml`, `setup` no los pisa y pide reconciliar. |
| El agente no puede controlar el Mac, ver la pantalla o leer archivos. | Falta un permiso de macOS para Claude o Codex. | Ajustes del Sistema › Privacidad y seguridad › Accesibilidad, Grabación de pantalla o Acceso total al disco, y activa el cliente (no Second Brain). |
| Una fuente queda `pending_extraction`. | Formato sin extractor, PDF protegido, audio sin permiso de reconocimiento de voz o sin modelo local en español. | El original está guardado. Concede el permiso o extrae el texto por otro medio y regístralo con `extracted`. |
| `setup` dice «Archivo editado por la persona; no se sobrescribe». | Cambiaste `METHOD.md`, `AGENTS.md` u otro adaptador. | Guarda tus cambios en otro sitio y borra el archivo, o mantén tu versión y no ejecutes `setup` sobre él. |
| `integrity` distinto de `ok`. | Base de datos dañada. | No la edites. Haz copia de la carpeta del espacio y recupera desde el remoto con `restore` en una carpeta nueva, o restaura una copia de seguridad. |
| `restore` dice que la carpeta no está vacía. | Se intentó recuperar sobre un espacio existente. | Elige una carpeta nueva: la recuperación nunca mezcla instancias. |
| El remoto «pertenece a otra instancia». | Ese repositorio o carpeta ya guarda otro espacio. | Para continuarlo, recupéralo (ruta C); para empezar de cero, usa un repositorio vacío nuevo. |

## Dónde vive cada cosa

| Ruta | Contenido |
|---|---|
| `/Applications/Second Brain.app` | El instalador con el runtime empaquetado. Se puede borrar tras instalar: los espacios usan la copia de `runtimes/`. |
| `~/Library/Application Support/Second Brain/runtimes/<huella>/` | Runtime estable por compilación: `runtime/second-brain`, `sb-extract`, licencias, avisos y manifiesto. |
| `<espacio>/instance.json` | Identidad de instancia y dispositivo, carpeta de originales, configuración de sincronización. |
| `<espacio>/state.sqlite3` (+ `-wal`, `-shm`) | Eventos, cabezas, cola, índices, reservas y estado local. |
| `<espacio>/METHOD.md`, `AGENTS.md`, `CLAUDE.md`, `BIENVENIDA.md`, `PERMISOS.md` | Instrucciones para el cliente. |
| `<espacio>/.mcp.json`, `.claude/`, `.codex/config.toml`, `.agents/skills/` | Adaptadores de cada cliente. |
| `<espacio>/.second-brain-files.json` | Huellas de los archivos gestionados y perfil elegido. |
| `<espacio>/deliveries/<recibo>/` | Copias legibles de cada entrega, con su nombre real. |
| `<espacio>/scratch/`, `model-runs/` | Temporales por encargo y pasos del ejecutor nativo; `tidy` los limpia. |
| `<espacio>/exports/` | Vistas Markdown generadas con `export`. |
| `<espacio>/.sync-cache/` | Caché del repositorio de datos de Git. No es un directorio de trabajo; no lo edites. |
| `<originales>/objects/aa/<sha256>` | Originales y entregables por huella. En la ruta local, `<espacio>-originales` junto al espacio; con nube, `Dropbox/Second Brain/<repositorio>-originales`. |
| `<originales>/recovered/<sha256>/<nombre>` | Copias de originales recuperados con su nombre de archivo. |
| Repositorio Git de datos | `data/identity.json` y `data/events/<id>.json`. Solo texto. |

## Copia de seguridad

- **Con continuidad configurada**, el repositorio Git guarda todos los eventos y Dropbox los originales: es una copia completa que `restore` reconstruye.
- **En local**, copia juntas, con los clientes cerrados, la carpeta del espacio y la de originales. No copies solo `state.sqlite3` con el servidor abierto: copia también `-wal`, o mejor cierra antes los clientes.
- `sb_context export` genera una vista Markdown navegable con `events.json`, la historia completa en formato portable. Sirve para inspeccionar; no es la vía de restauración.
- Ninguna operación borra eventos ni originales; `tidy` solo borra temporales y trazas de pasos de modelo.

## Componente semántico 5.1

Consulta [búsqueda semántica local](busqueda-semantica.md) para preparación, estado, lotes, modelos, licencias y reversión. Los vectores y pesos son locales y reconstruibles; no se sincronizan como eventos. El núcleo sin extra sigue funcionando con búsqueda textual. El instalador semántico incluye componentes adicionales y el modelo.
