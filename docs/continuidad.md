# Continuidad

Second Brain conserva localmente memoria, encargos y originales. Con sincronización configurada, publica y recupera cambios entre equipos sin compartir la base de datos abierta. La versión 5.4.1 usa un coordinador independiente por instancia. La validación nativa, de plataforma y de duración para esta versión permanece pendiente. Una instancia observó el servicio launchd de 5.4.0 y una sincronización automática; ese resultado no acredita 5.4.1 ni la aceptación universal. Implementación: [`second_brain/store.py`](../second_brain/store.py), [`second_brain/sync.py`](../second_brain/sync.py) y [coordinador 5.4](next54-sync.md). Diagrama: [sincronización y recuperación](architecture/diagrams.md#sincronización-y-recuperación-con-concurrencia).

## Criterios por resultados

El diseño se mide por seis resultados, comprobados en [`tests/test_continuity.py`](../tests/test_continuity.py) con dos instancias en un mismo ordenador:

| Criterio | Qué significa |
|---|---|
| R1 | Accesible desde cualquier equipo al iniciar. |
| R2 | La persona nunca tiene que pedir sincronizar. |
| R3 | Sin bloqueos entre chats, clientes o equipos; nada se pierde si tocan lo mismo. |
| R4 | Sin corrupción: todo se comprueba por huella. |
| R5 | Sin pérdida: recuento cruzado de eventos y originales. |
| R6 | Retomar no repite contextualización ni producción. |

## Almacén de eventos

Todo cambio es una **revisión inmutable**: un documento JSON con esquema, instancia, entidad, tipo, padres, instante, dispositivo y contenido, cuyo identificador es su SHA-256. Se guarda en SQLite local (modo WAL, `synchronous=FULL`, transacciones `BEGIN IMMEDIATE`) junto con:

- `heads`: la revisión vigente de cada entidad. Una escritura indica la revisión que espera (`expected`); si otra sesión la cambió, se rechaza sin sobrescribir.
- `outbox`: la cola durable de eventos aún no confirmados por el remoto, con intentos y último error.
- `pending_objects`: originales citados por eventos que aún no han llegado a la carpeta de originales.
- `leases`: reservas ligeras de esta máquina.

Los bytes pesados (originales y entregables) no van en los eventos: se guardan como objetos por huella en la carpeta de originales. Formato completo en [Arquitectura](arquitectura.md#eventos-y-revisiones).

## Dos canales

| Canal | Qué viaja | Por dónde |
|---|---|---|
| Texto | Eventos (memoria, encargos, recibos, señales). | Repositorio Git privado y dedicado (proveedor `git`) o una carpeta dedicada (proveedor `folder`). |
| Pesado | Originales y entregables, por huella. | La carpeta de originales, que la aplicación de Dropbox copia entre equipos. |

Con Git, **solo viajan eventos de texto**: los binarios nunca se publican en el repositorio. Si un repositorio escrito por una versión anterior aún contiene originales, se recuperan a la carpeta de originales cuando falten y no se publican nuevos. Con el proveedor `folder`, eventos y objetos se escriben en la carpeta remota (objetos primero, eventos después) y se vuelven a leer para verificarlos.

## Configurar, ejecutar y consultar

- `sb_sync configure(provider, location, authorization, branch?)` exige una autorización explícita en texto para copiar datos fuera. Para `folder`, la carpeta debe estar separada del espacio y de la carpeta de originales y estar vacía o marcada con la identidad de esta instancia; nunca se adopta una carpeta de otra instancia. Para `git`, la URL puede llevar el nombre de usuario (`https://login@github.com/cuenta/repositorio.git`, como la guarda el instalador para que el llavero elija la cuenta correcta), nunca una contraseña, y la rama se valida.
- `sb_sync run()` solicita sincronización al coordinador con espera acotada; no ejecuta la red dentro del cliente. Una solicitud en cola no acredita publicación remota. Un reintento explícito permite recuperar un bloqueo después de corregir su causa.
- `sb_sync status()` informa de eventos pendientes, originales pendientes, conflictos y el estado con una frase llana.

En el repositorio Git, una sincronización hace siempre: traer lo remoto a una caché propia (`.sync-cache`), importar eventos nuevos, escribir los locales como archivos inmutables, `commit` y `push` sin forzar nunca, y volver a traer para verificar la unión (otro equipo pudo publicar entretanto). Hasta tres intentos. Git se ejecuta sin ganchos, sin preguntar credenciales en la terminal y con el ayudante del llavero de macOS; se elige el Git de las herramientas de Apple, de Xcode o de GitHub Desktop antes que el de `PATH`, para no abrir el diálogo de instalación de herramientas (`SB_GIT` permite forzar uno).

## Trabajador de sincronización

En la línea 5.4, un coordinador independiente por instancia sustituye al trabajador ligado a cada cliente MCP. Agrupa cambios durante 30 segundos y comprueba el remoto cada 300 segundos cuando no hay cola; las solicitudes prioritarias no esperan ese agrupamiento. Son operaciones deterministas y no llaman a ningún modelo ni consumen tokens. La ejecución real observada en 5.4.0 no certifica el arranque, permisos ni continuidad de 5.4.1. Una prueba temporal de LaunchAgent que usaba `/bin/sh` y `cat` fue denegada por permisos; no ejerció el coordinador Python. La aceptación nativa y la observación prolongada de 5.4.1 siguen pendientes.

La cola y la intención de cada operación remota se conservan antes de acceder a la red. Los errores transitorios se reintentan con espera creciente; permisos, integridad o un resultado desconocido tras reiniciar quedan bloqueados y visibles hasta corregir la causa y solicitar un reintento explícito. Las sesiones pueden trabajar con el contexto local mientras tanto. Los candados evitan dos coordinadores simultáneos y mantienen compatibilidad con el transporte anterior. Detalles y límites: [coordinador 5.4](next54-sync.md).

## Frescura antes de leer

`begin` trabaja localmente por defecto. Pasa `require_fresh=true` solo si el encargo exige confirmar el remoto antes de leerlo. Esa opción solicita sincronización y devuelve `ready: false` si la frescura no puede verificarse; si la sincronización está desactivada, esperar o repetir por sí solo no la habilita. Se puede continuar con trabajo local autorizado usando el contexto local, sin afirmar frescura remota. Pruebas: [`tests/test_freshness.py`](../tests/test_freshness.py).

## Conflictos conservados y `resolve`

Si dos equipos cambian la misma entidad desde la misma revisión, al sincronizar quedan **dos cabezas**. Ninguna gana por fecha. Mientras dure, la entidad se excluye de la búsqueda normal, `get` explica que hay versiones divergentes y `begin` lo anuncia con el paso para reconciliar. Lo demás sigue funcionando.

`sb_context resolve(entity, expected_heads, payload, explanation)` crea una revisión nueva con ambas cabezas como padres, el contenido reconciliado y la explicación. La historia completa se conserva. El perfil de la persona con conflicto aparece como `needs_reconciliation`.

## Reservas ligeras

`sb_context lease(entity, ttl_seconds?, note?)` reserva una entidad para la sesión actual (de 1 segundo a 24 horas; por defecto 15 minutos) y `release(entity)` la libera. Es un aviso, nunca un candado: otra sesión que pida la misma entidad recibe `granted: false`, quién la tiene y hasta cuándo, y puede continuar sabiendo que habrá que reconciliar. `begin` lista las reservas de otras sesiones. Son locales a este ordenador y no se sincronizan.

## Recuperar en otro equipo

`restore(root, provider, location, authorization, branch?, vault?)` (ruta C del instalador):

1. Exige una carpeta nueva y vacía para no mezclar instancias.
2. Lee la identidad del remoto (`data/identity.json` en Git, `identity.json` en una carpeta).
3. Crea la instancia con **la misma identidad de instancia y una identidad de dispositivo nueva**.
4. Configura la sincronización y la ejecuta: los eventos entran aunque falten originales, que quedan pendientes.
5. Devuelve si la recuperación está completa, cuántos originales faltan y qué hacer: indicar con `vault` la carpeta compartida (por ejemplo dentro de Dropbox) o esperar a que llegue.

El perfil ya existe, así que la bienvenida no se repite. Mientras un original falta se puede seguir trabajando: un borrador cuyo original es pendiente se puede citar de nuevo (por ejemplo en un punto de control), pero no se sella ni se entrega hasta que llega; un original dañado queda pendiente con motivo `hash_mismatch` sin bloquear los demás eventos.

## Identidad de instancia frente a dispositivo

`instance.json` guarda `instance` (la memoria, común a todos los equipos) y `device` (este ordenador). Cada evento registra el dispositivo que lo escribió. Un paquete de eventos de otra instancia se rechaza; un remoto marcado con otra identidad no se sobrescribe. La carpeta del espacio no puede vivir dentro de la carpeta de originales ni al revés: Dropbox nunca debe copiar una base de datos abierta.

## Qué dice y qué no dice cada estado

| Estado | Dice | No dice |
|---|---|---|
| `disabled` / `local_only` | Guardado en este equipo; sin continuidad configurada. | Nada sobre otros equipos. |
| `pending` | Guardado en este equipo; la publicación remota sigue pendiente. El coordinador activo reintenta errores transitorios; un bloqueo declarado requiere corregir su causa. | Que se haya perdido algo o que el servicio esté activo. |
| `pending_objects` (en `run`) | Los eventos están verificados en el remoto, pero algún original no ha llegado a la carpeta de originales. | Que los originales estén en Dropbox. |
| `verified` | Los eventos constan en el destino configurado en el momento de observarlo, y los originales citados están presentes. | Que Dropbox haya subido los bytes a la nube, ni que siga fresco mañana. |
| `worker_active` | Un intento directo de sincronización no pudo entrar porque otro propietario trabaja. | No dice que una llamada local a `begin` deba esperar ni que la memoria local no se pueda leer. `begin` devuelve `local_ready` y exige frescura solo cuando se solicitó `require_fresh=true`; si se necesita esa frescura, consulta `sb_sync status` y explica que no está verificada hasta que haya una observación remota válida. |

## Garantías del código frente a pruebas pendientes

Las pruebas con procesos reales, remoto Git local y dos instancias en un ordenador cubren dos canales, conflictos, reservas, espera acotada, limpieza y originales pendientes o dañados ([Pruebas](pruebas.md)). No acreditan por sí solas R1–R6 en dos equipos físicos ni que el supervisor nativo funcione con los clientes cerrados. Contra GitHub real existe una prueba sintética histórica del 7 de noviembre ([evidencia](evidence/cloud-continuity.json)), anterior al diseño en dos canales. La [evidencia 5.4](evidence/next54/README.md) conserva los resultados actuales y sus límites: aceptación de servicio nativo y continuidad real requieren sus propias observaciones. El soak histórico no cubrió 48 horas y no se presenta como aprobado.

## Búsqueda semántica local

Consulta [búsqueda semántica local](busqueda-semantica.md) para preparación, estado, lotes, modelos, licencias y reversión. Los vectores y pesos son locales y reconstruibles; no se sincronizan como eventos. El núcleo sin extra sigue funcionando con búsqueda textual. El instalador semántico incluye componentes adicionales y el modelo.
