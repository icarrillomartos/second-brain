# Pruebas

Este documento conserva el catálogo de regresiones y guiones iniciado en 5.0 y ampliado en 5.1/5.2; sus recuentos y ensayos están fechados y no describen por sí solos la aceptación de 5.4.1. Para el corte de 5.4.1, consulta [su evidencia y límites](evidence/next541/README.md) y el estado de cada workflow de GitHub.

## Regresión y pruebas de Antigravity 5.2

La comparación parte de la etiqueta 5.1.0. Las pruebas nuevas de instalación, conservación, transporte y modelos se añaden a la suite anterior. El ensayo nativo usa una instancia ficticia separada de la memoria personal; una prueba guionizada no sustituye al cliente real. Los resultados y límites están en [la evidencia 5.2](evidence/antigravity/validation.md).


El texto y los ejemplos siguientes describen el catálogo histórico de Second Brain 5.0. No son el estado de aceptación de 5.4.1: sus recuentos se refieren a aquella revisión y cada ensayo conserva su alcance original. El estado actual y sus omisiones se resumen al inicio y en la [evidencia 5.4.1](evidence/next541/README.md).

1. **Pruebas automáticas** (`tests/`): el código y sus puertas, sin red ni modelos. 146 pruebas el 12 de noviembre de 2026.
2. **Guiones de integración** (`scripts/check-*.py`, `benchmark-retrieval.py`): procesos reales, remotos Git locales, la aplicación construida.
3. **Pruebas con efectos externos** (GitHub real, Codex real): solo con autorización expresa y datos ficticios.
4. **Pruebas que solo puede hacer Iván**: Mac limpio, dos Mac físicos, una persona no técnica, la conducta del agente en vivo.

## Cómo ejecutarlas

```sh
python3 -m unittest discover -s tests -v          # pruebas automáticas
python3 scripts/check-docs.py                      # enlaces locales de la documentación
python3 scripts/check-checkpoints.py               # continuidad de un encargo guionizado
python3 scripts/check-continuity.py                # procesos reales y Git local
python3 scripts/check-progressive-retrieval.py     # recuperación con corpus creciente
python3 scripts/benchmark-retrieval.py             # mecánica de recuperación a 2.000 entidades
python3 scripts/check-mcp-concurrency.py           # dos servidores MCP en paralelo
python3 scripts/check-macos-install.py "dist/Second Brain.app"   # runtime empaquetado (tras compilar)
python3 examples/run_case.py                       # caso guionizado completo
python3 scripts/check-first-use.py <carpeta nueva> # primer uso por MCP real
python3 scripts/update-release-status.py           # rehace manifiesto y estado de la matriz
python3 scripts/check-release.py                   # barrera de publicación
```

Requisitos: Python 3.9 o posterior con SQLite FTS5 (el de macOS sirve) y `git` para los guiones de continuidad. Todo crea instancias en carpetas temporales; ninguna prueba toca un espacio real.

## Pruebas automáticas

| Archivo | Qué prueba | Qué no demuestra |
|---|---|---|
| [`test_runtime.py`](../tests/test_runtime.py) | Núcleo: original exacto y autoría separada en bytes duplicados; formato sin extractor queda pendiente; transcripción ligada al original; una afirmación externa no se convierte en postura del usuario; historial sin que gane lo último; presupuesto de búsqueda y extracto que no cuenta como lectura completa; escritores concurrentes; ruta rápida sin aprobación ni efectos; encargo sustancial que espera el plan; criterio fallido que bloquea la entrega y corrección; reutilizar solo la revisión de un entregable sin cambios; cambio de dependencia que invalida el sello; fallo de persistencia que deshace recibo y estado; feedback tardío que reabre; preferencias con alcance y retirada; divergencia sin conexión con dos ramas; original remoto ausente como pendiente; importación alterada atómica; huella corrupta que bloquea la entrega; carpeta de originales ausente; uso idempotente; recomendación que no es selección; exportación portable. | Que un modelo real tome buenas decisiones. |
| [`test_job_gates.py`](../tests/test_job_gates.py) | Puertas del encargo: contexto antes de proponer, lagunas con fuentes o decisión, memoria vacía con motivo, referencias leídas en la sesión, aprobación ligada a un evento del cliente y no reutilizable, anotaciones que no cambian el contrato, revisor identificado, portero que bloquea la autorrevisión, independencia acreditada solo por paso delegado o modelo observado distinto, señales de enmienda solo humanas con cita, supuestos corregidos, divergencia por ámbito, revisión obsoleta tras cambiar el borrador, enmienda que exige nueva aprobación. | Que el agente interprete bien la aprobación de la persona. |
| [`test_quick_reply.py`](../tests/test_quick_reply.py) | `respond`: cerrado antes de devolver, reintento sin duplicar, comprobación fallida que guarda borrador sin entregar, modo rápido que no esquiva el acuerdo sustancial, fallo tardío que deshace todo el ciclo. | Que el cliente muestre `response_text` sin cambiarlo. |
| [`test_elaboration_closure.py`](../tests/test_elaboration_closure.py) | Regresiones 01 y 02: cierre de fuente sin nota nueva con motivo, respaldo externo con `supports` y procedencia navegable hacia atrás, dependencias con aviso, extracción parcial cerrada solo como extracto, validación de los argumentos nuevos. | La calidad de la elaboración. |
| [`test_retrieval_scale.py`](../tests/test_retrieval_scale.py) | Regresiones 03, 03b y 03c: ámbito antes del tope con 650 coincidencias ajenas, título y alias precisos, versiones superadas ocultas por defecto, síntesis antes que originales y filtro por tipo, 60 vínculos paginados sin pérdida, mapa de 151 temas paginado y filtrado, focos calculados desde la consulta, el mismo corpus de 532 notas con precisión 12/12 y coste acotado, presupuesto menor que una tarjeta, truncamiento declarado, reconstrucción del índice de instancias anteriores. | Calidad semántica cubierta separadamente por el benchmark 5.1; este test conserva el camino lexical. |
| [`test_delivery_and_provenance.py`](../tests/test_delivery_and_provenance.py) | Entrega con nombre real sin pisar ediciones; la elaboración no caduca su propia nota pero un texto nuevo sí; original recuperable con extracción pendiente; cambio de extracción o de autor que invalida; preferencia declarada sin feedback fabricado. | |
| [`test_continuity.py`](../tests/test_continuity.py) | Regresiones 08 y 08b: R1–R6 con dos instancias; dos canales (Git nunca recibe originales; pendientes declarados); reserva que avisa sin bloquear; entrega con espera acotada y estado real; limpieza tras sellar que conserva eventos; `verified` solo con los eventos y originales de esa entrega; trabajo que sigue con originales pendientes; original dañado; originales heredados en el canal de texto; instancia dentro de la carpeta de originales rechazada; limpieza rechazada en un encargo reabierto; elección de Git y ayudante del llavero. | Dos Mac físicos ni Dropbox real. |
| [`test_freshness.py`](../tests/test_freshness.py) | `begin(require_fresh=true)` no presenta una observación antigua como fresca, incluso con un servidor duradero; una sesión local sigue disponible con `local_ready`. | La lectura local no se bloquea por el simple hecho de que otro intento remoto esté activo. |
| [`test_interfaces.py`](../tests/test_interfaces.py) | Servidor MCP en un proceso real: saludo y memoria persistente; petición mal formada que no ejecuta nada; vocabulario descubrible y error reparable; perfil de primer uso explícito; `setup` idempotente que respeta configuración ajena; ambos clientes apuntan al mismo runtime e instancia; configuración de Codex que sobrevive a un segundo `setup`; `restore` que conserva identidad sin repetir perfil; recibo que sobrevive a la salida del proceso; Git local sin forzar. | Que un cliente real use las herramientas bien. |
| [`test_tool_context.py`](../tests/test_tool_context.py) | Mensajes que explican `expected` y protegen el perfil; errores que listan valores válidos sin registrar cuentas falsas; referencia inválida explicada antes de crear trabajo; captura larga devuelta como extracto con la cola recuperable. | |
| [`test_boundaries.py`](../tests/test_boundaries.py) | Captura web que rechaza direcciones privadas antes de conectar; instrucciones de un documento que no se convierten en permisos; remoto de otra instancia nunca sobrescrito; carpeta ajena no adoptada; enlace simbólico que no desvía escrituras; originales remotos sin alias. | |
| [`test_diagnostics.py`](../tests/test_diagnostics.py) | `doctor` lee una instantánea persistida tras escrituras de otra conexión y sigue detectando una base dañada de verdad. | |
| [`test_method.py`](../tests/test_method.py) | `METHOD.md` con los seis tramos en orden y las reglas de la persona; sin nombres de productos anteriores; bienvenida instalada y omitida en espacios recuperados; método instalado para ambos clientes. | Que el agente siga el método. |
| [`test_setup_profiles.py`](../tests/test_setup_profiles.py) | Perfiles `full_control`, `ask_first` y `never_ask` en ambos clientes sin tocar las puertas; cambio de perfil idempotente; bloque de Codex antes de las tablas sin duplicar claves; ajustes editados por la persona respetados; perfil desconocido rechazado. | Que Claude Code y Codex respeten esos ajustes. |
| [`test_models_plan.py`](../tests/test_models_plan.py) | Regresión 09-10 (modelos): dirección con el más capaz, ejecución con el más barato capaz, tareas mecánicas sin modelo; sin canal se declara el mismo modelo; ejecutor nativo en Codex y capacidades que bloquean; canal registrado y auditoría de mismo modelo; plan que declara revisor para el portero. | Que el cliente seleccione de verdad el modelo. |
| [`test_native_models.py`](../tests/test_native_models.py) | Ejecutor nativo simulado: autoridad local y modelo observado; uso y reintento sin cobro doble; rechazo de permisos que no autoriza alternativa; modelo ausente con uso desconocido; tiempo agotado sin repetir; encargo cambiado o salida editada detectados; grupo de procesos detenido. | Codex real (ver guion nativo). |
| [`test_capabilities.py`](../tests/test_capabilities.py) | Regresión 09-10 (capacidades): adjuntos por huella con nombres validados; exportación sin sobrescribir; importación de carpeta de skill y de capacidad de 4.3.1 con archivo hermano; ida y vuelta con cabecera intacta; exportación fallida sin restos; adjuntos con enlaces o ausentes. | |
| [`test_migration.py`](../tests/test_migration.py) | Migración 4.3.1 → 5.0 (C20): cabeceras como las de 4.3.1, roles conservadores, ensayo en seco que informa por tipo sin escribir, migración completa con ida y vuelta, revisión y búsqueda, idempotente y reanudable, modos de originales (`skip`, `copy`, `link`), fuentes declaradas de la persona y comando de la CLI. | La migración de la bóveda real de Iván. |
| [`test_release_identity.py`](../tests/test_release_identity.py) | Identidad 5.1.0: la versión coincide en todas partes y los textos para la persona no nombran el producto anterior. | |

## Las diez regresiones de la auditoría

La auditoría que precedió a 5.0 ejecutó diez pruebas sobre la primera construcción, comparándola con 4.3.1. Cada una quedó como regresión automática con el resultado corregido:

| Prueba | Tema | Dónde |
|---|---|---|
| 01 | Revisar una fuente sin nota nueva (C3) | `test_elaboration_closure.py` |
| 02 | Respaldo externo y procedencia hacia atrás (C3, C6) | `test_elaboration_closure.py` |
| 03 | Recuperación a escala: ámbito, alias, historial, síntesis, vecinos, mapa (C2, C4, C5) | `test_retrieval_scale.py` |
| 03b | Búsqueda ramificada por focos (C1) | `test_retrieval_scale.py` |
| 03c | Comparativa con el mismo corpus y consulta: 12/12 (C1, C2) | `test_retrieval_scale.py` |
| 05 | Acordar: contexto antes de proponer, lagunas, evento del cliente, anotaciones (C7–C11) | `test_job_gates.py` |
| 07 | Portero y revisor identificado (C12) | `test_job_gates.py` |
| 08 | Continuidad R1–R6 (C13, C15, C16) | `test_continuity.py` |
| 08b | Dos canales (C14) | `test_continuity.py` |
| 09-10 | Aprender (señales, divergencia, capacidades) y modelos (C10, C17, C18, C19) | `test_job_gates.py`, `test_capabilities.py`, `test_models_plan.py` |

## Guiones de integración

| Guion | Qué demuestra | Qué no demuestra |
|---|---|---|
| [`check-docs.py`](../scripts/check-docs.py) | Que los enlaces locales de `README.md` y `docs/` apuntan a archivos existentes del repositorio. Excluye `docs/evidence/`, registro histórico fechado. | Enlaces externos. |
| [`check-checkpoints.py`](../scripts/check-checkpoints.py) | Un borrador sobrevive al reinicio; una fuente central ausente impide entregar; se completa al resolverla. | Juicio del modelo sobre el esfuerzo. |
| [`check-continuity.py`](../scripts/check-continuity.py) | Con procesos nuevos y un Git local: identidad recuperada, frescura antes del contexto, perfil no repetido, avance sin conexión conservado, original recuperado por bytes. | Dos Mac físicos. |
| [`check-progressive-retrieval.py`](../scripts/check-progressive-retrieval.py) | Con 100, 1.000 y 3.000 notas de ruido: cláusula exacta más allá del primer extracto, historial distinto, original con la misma huella, una sola rama expandida, coste constante (392 caracteres de tarjetas, 185 de lectura). | Descubrimiento por un modelo: la consulta es conocida. |
| [`benchmark-retrieval.py`](../scripts/benchmark-retrieval.py) | Con 2.000 entidades y 2,2 MB, el apoyo decisivo aparece con 330 caracteres de tarjetas. | Tokens ni calidad. |
| [`check-mcp-concurrency.py`](../scripts/check-mcp-concurrency.py) | Dos servidores MCP reales en paralelo con el remoto bloqueado; un proceso muerto antes de publicar; la cola pendiente se publica sola; SQLite íntegro. | Nube ni dos Mac. |
| [`check-macos-install.py`](../scripts/check-macos-install.py) + [`install-check.swift`](../scripts/install-check.swift) | Runtime empaquetado: ruta estable, idempotente, funciona sin la descarga, ambos adaptadores, runtime alterado rechazado. | Notarización ni recorrido de una persona. |
| [`check-release.py`](../scripts/check-release.py) | Barrera de publicación (ver abajo). | |
| [`check-first-use.py`](../scripts/check-first-use.py) `<carpeta nueva> [runtime empaquetado]` | Primer uso de un espacio recién preparado por el transporte MCP real: `setup`, servidor lanzado desde `.mcp.json` y una conversación guionizada con perfil de bienvenida, captura, nota elaborada, respuesta rápida, encargo con contexto, aprobación, borrador, revisión independiente, sello, limpieza y entrega. Con la ruta de un runtime empaquetado como segundo argumento, usa el binario instalado. | Un modelo real conduciendo la conversación. |
| [`update-release-status.py`](../scripts/update-release-status.py) | Reescribe `docs/evidence/source-manifest.json` (huellas de los archivos que respaldan la evidencia) y `docs/requirements/status.json` (estado de cada requisito, con los aplazamientos citados de Iván) para 5.0.0. Se ejecuta tras el último cambio; después decide `check-release.py`. | |
| [`build-site.py`](../scripts/build-site.py), [`serve-site.sh`](../scripts/serve-site.sh) | Generan y sirven la web de producto (`site/`) a partir del README, esta documentación y el DMG. | |
| [`build-macos.sh`](../scripts/build-macos.sh), [`collect-notices.py`](../scripts/collect-notices.py), [`entry.py`](../scripts/entry.py) | Compilación de la aplicación, avisos de terceros del entorno exacto y punto de entrada del runtime. | |
| [`media-fixtures.swift`](../scripts/media-fixtures.swift) | Genera entradas sintéticas (PDF, imagen, audio) para probar el extractor. | |

## Pruebas con efectos externos (autorización expresa)

| Guion | Qué hace |
|---|---|
| [`check-cloud-continuity.py`](../scripts/check-cloud-continuity.py) `<carpeta nueva> <propietario/repositorio> --authorization "…" [--branch RAMA]` | Publica eventos sintéticos en un repositorio privado y dedicado de GitHub y verifica la ida y vuelta. Rechaza repositorios públicos. Sin `--branch` el repositorio debe estar vacío; con `--branch` usa una rama nueva y dedicada del repositorio de ensayo. El receptor comparte la carpeta de originales, como haría Dropbox, así que la igualdad de bytes solo prueba la lectura desde el almacén compartido, no una transferencia de originales. |
| [`check-native-models.py`](../scripts/check-native-models.py) `<carpeta nueva>` | Selección real de modelos con Codex CLI autenticado y datos ficticios; hace llamadas de modelo. |
| [`run-native-turn.py`](../scripts/run-native-turn.py), [`prepare-native-case.py`](../scripts/prepare-native-case.py), [`prepare-effort-case.py`](../scripts/prepare-effort-case.py), [`prepare-operations-case.py`](../scripts/prepare-operations-case.py), [`prepare-transfer-case.py`](../scripts/prepare-transfer-case.py) | Preparan instancias ficticias y lanzan turnos reales en Codex CLI con peticiones en lenguaje normal, sin la respuesta esperada. Precargar memoria no demuestra incorporación autónoma. |
| [`collect-native-evidence.py`](../scripts/collect-native-evidence.py), [`collect-claude-evidence.py`](../scripts/collect-claude-evidence.py) | Extraen registros revisables de esas sesiones, sin veredicto automático. |

Las evidencias de estas pruebas están en [`docs/evidence/`](evidence/status.md), con su fecha. Las anteriores al 12 de noviembre corresponden a versiones previas del código.

## Barrera de publicación

`scripts/check-release.py` se cierra en falso hasta que cada requisito SB-01–SB-26 y DOC-01–DOC-07 de [`docs/requirements/status.json`](requirements/status.json) está `verified` con evidencia, revisión y entorno, y la revisión coincide con el punto de control. Comprueba además que cada archivo de `docs/evidence/source-manifest.json` conserva su huella. Solo admite como aplazadas las filas que cubre un aplazamiento de `status.json` con la cita literal de Iván y su alcance; esas filas se listan como `deferred_to_user_not_passed`, nunca como superadas. La matriz legible está en [Matriz de aceptación](requirements/acceptance.md).

## Pruebas pendientes de Iván

Necesitan un Mac real, cuentas de Iván o una persona. Están marcadas «pendiente de Iván» en la matriz.

| # | Prueba | Cómo | Requisito |
|---|---|---|---|
| 1 | Instalador, ruta A (nuevo, solo este Mac) | DMG → Aplicaciones → abrir la primera vez (macOS 15 o posterior: Ajustes del Sistema › Privacidad y seguridad › «Abrir igualmente»; macOS 13-14: clic derecho › Abrir) → portada → Crear un espacio → Solo en este Mac → entorno (detecta clientes y oculta Comprobar con el check) → Control total → permisos del Mac → preparando → Todo listo. «Abrir en Claude Code» abre la carpeta con «Bienvenida» escrito; en Codex, escribir «Bienvenida». Anotar pantalla y texto de cualquier atasco. | SB-02, C21 |
| 2 | Instalador, ruta B (nuevo, varios equipos) | Hasta «¿Dónde vas a usarlo?» → En varios equipos → Dropbox y GitHub (Conectar, código en el navegador, autorizar, Crear repositorio). Verificar en GitHub que el repositorio es privado y que tras el primer encargo solo contiene texto. Observar si aparece algún diálogo del llavero. | SB-02, SB-03, C14, C21 |
| 3 | Instalador, ruta C (recuperar en un segundo Mac) | Ya tengo un espacio › En la nube → Conectar: debe encontrar el repositorio solo; elegir Dropbox; comprobar misma identidad, sin bienvenida, y que un PDF aparece cuando Dropbox lo trae. | SB-03, SB-25 |
| 4 | Instalador, ruta D (espacio ya en este Mac) | Ya tengo un espacio › En este Mac → carpeta → entorno y permisos → «Tu espacio ya está en este Mac», sin bienvenida. | SB-03 |
| 5 | Perfiles de permisos reales | Con Control total, Claude Code y Codex no piden confirmación por herramienta; con Pregunta antes de actuar, sí. Probar un encargo que instale algo o abra el navegador. | C21 |
| 6 | Continuidad entre dos Mac físicos (R1–R6) | Cerrar en A y retomar en B sin pedir sincronizar; editar en ambos sin red; reconectar y ver el conflicto conservado; nada corrupto ni perdido. | SB-25, C13–C16 |
| 7 | Persona no técnica en un Mac limpio | Entregar solo el DMG; anotar tiempo, preguntas, errores y si llega a su primer resultado sin terminal. | SB-02, SB-26, DOC-01 |
| 8 | Ensayo en vivo de la conducta | En Claude Code y en Codex sobre un espacio nuevo, una petición vaga (por ejemplo el artículo sobre la motivación): orientarse por focos, declarar lagunas y buscar fuera, proponer con supuestos, no producir sin aprobación, pasar el portero con revisor distinto y aprender de la corrección (`learning.divergence`). Es la única prueba que mide el juicio del agente. | SB-05, SB-26 |
| 9 | Migración de su memoria real desde 4.3.1 (ruta E) | Ya tengo un espacio › En la versión anterior → bóveda 4.3.1 con los chats cerrados → local o varios equipos → … → «Tu memoria de 4.3.1 ya está aquí» con recuentos. Comprobar recuentos y huellas en el informe, bóveda 4.3.1 intacta y, en local, que los pesados quedan enlazados. Vía por línea de comandos: [Migración](migracion.md). | C20 |

## Búsqueda semántica 5.1

[Evaluación y límites](evidence/semantic/evaluacion.md), [contratos adversariales](../tests/test_semantic_review.py) y [benchmark con modelos reales](../scripts/benchmark-semantic.py). No confundir encoder de pruebas con evidencia semántica.
