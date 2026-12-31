# Consulta sin mutaciones de memoria

La superficie `readonly` preserva eventos, cabezas, sesiones persistidas, encargos,
aprobaciones, colas, índices, configuración y originales. Rechaza las operaciones
de escritura antes de despacharlas. La sesión de consulta permanece en el proceso.
No prepara modelos, mantiene índices, captura material ni solicita sincronización.
Las consultas compuestas usan una transacción de lectura para conservar el mismo
snapshot durante una petición.

Esta garantía **no significa cero escrituras físicas en el sistema de archivos**.
SQLite abierto con `mode=ro` y `PRAGMA query_only=ON` puede crear un archivo
`state.sqlite3-wal` vacío y un `state.sqlite3-shm`, y coordinar lectores mediante el
SHM. Se observó este comportamiento con Python 3.12 en macOS: la prueba original
que comparaba el hash de todos los archivos antes y después falló por esos dos
archivos nuevos. Esa prueba no superó el criterio físico literal. El WAL puede
contener commits durables de otro escritor; por eso **no se excluye su contenido**
de la comprobación de conservación.

Es una precisión operativa de «sin escritura de memoria» (R2 y §8 del plan 5.4),
no una acreditación de la frase «cero escrituras» interpretada literalmente sobre
cada byte del disco. Para necesitar esa garantía física más fuerte haría falta
un contrato y una arquitectura distintos. `immutable=1` no es una solución para
esta base activa: no debe perderse la visibilidad de los commits presentes en WAL.
Tampoco se retiran los archivos SHM/WAL de otros procesos.

La evidencia automatizada distingue las garantías:

- `test_readonly_lifecycle_preserves_memory_and_durable_files` compara el volcado
  lógico completo de SQLite, comprueba cero cambios SQL, registra la traza de
  sentencias y compara tamaños y huellas de todos los archivos de la instancia y
  su almacén de originales. Incluye inicio MCP, begin, lectura, brief, original,
  estado semántico y diagnóstico. Intercepta llamadas de captura, mantenimiento,
  preparación, indexación, sincronización y conexiones de red para fallar si se
  intentan. Solo admite variación del SHM exacto; si aparece un WAL nuevo, exige
  cero bytes; si ya existía, exige identidad exacta.
- `test_all_unadvertised_mutators_denied_before_dispatch` fuerza las rutas de
  escritura ocultas y comprueba su rechazo sin cambios lógicos.
- `test_readonly_does_not_change_live_wal_bytes` mantiene un escritor vivo,
  conserva un WAL no vacío, lee sus commits desde el lector restringido y exige
  que los bytes del WAL permanezcan idénticos.
- Las pruebas de snapshot compuesto y lectura de commits en WAL comprueban
  consistencia y actualidad local. No acreditan actualidad de un proveedor remoto.

Estos ensayos usan instancias ficticias desechables. No equivalen al ensayo
continuado de 48 horas, al uso nativo por cliente ni a una prueba en dos equipos.
La superficie autorizada es la API de operaciones; no es un aislamiento de
permisos del proceso anfitrión ni impide sus herramientas externas.
