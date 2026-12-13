# Comprobaciones acumulativas de la candidata 5.3

13 de diciembre de 2026. Estos resultados prueban mecanismos concretos sobre datos ficticios. El contrato completo está en [aceptación 5.3](../../requirements/release-5.3.md). La revisión de publicación y las conversaciones nativas se registran por separado.

## Tres procesos MCP y dos dispositivos ficticios

[Resultado observado](three-mcp-two-devices.json), producido por [`check-three-client-continuity.py`](../../../scripts/check-three-client-continuity.py).

Tres procesos stdio reales se abren simultáneamente: dos sobre la misma base y uno sobre una segunda base restaurada, con igual UUID de instancia y distinto ID de dispositivo. Conservan tres respuestas/recibos mientras la sincronización está bloqueada. Un productor se mata antes de publicar; los trabajadores restantes vacían la cola automáticamente, sin nuevas peticiones del cliente durante la espera.

La indisponibilidad del remoto se induce moviendo solo el repositorio bare desechable. Ambos lados guardan cambios divergentes desde la misma revisión. Tras reiniciar un proceso y restaurar el transporte, ambas ramas siguen legibles; la reconciliación explícita produce una revisión compartida y conserva cuatro versiones históricas. Al final ambos dispositivos contienen los mismos 23 eventos, tres recibos y SQLite íntegro.

Se recupera un original por bytes y SHA-256. Cuando se retira temporalmente del almacén, la recuperación falla y la sincronización declara el objeto pendiente; al devolverlo, el reintento verifica el destino. Git contiene solo identidad y eventos; los originales usan el almacén compartido.

El modelo MiniLM local real se prepara e indexa en ambas bases. La consulta «alimento carmesí» no tiene coincidencia léxica y recupera la fuente «Una manzana roja descansa sobre la mesa» mediante semántica. Los hashes de fuentes, script, pesos y pipeline acompañan al resultado.

Límites: un Mac físico, clientes de protocolo sintéticos, remoto Git local y un almacén compartido. No acredita tres aplicaciones nativas, GitHub/Dropbox reales, una red física ni SB-25.

## Transporte GitHub real: Mac → Windows → Mac

El [resultado exportado y redactado](github-roundtrip.json) registra tres jobs aprobados en un repositorio privado nuevo de ensayo y una rama de datos aislada. El workflow y el [script](../../../scripts/check-github-roundtrip.py) comprueban que el repositorio sea privado y dedicado antes de escribir. No se modifican las refs del producto ni se guardan tokens en configuración o evidencias.

Mac crea nueve eventos y un recibo, Windows restaura la misma instancia con otro dispositivo, verifica el original exacto, guarda una corrección y un segundo recibo. Un fallo de transporte HTTP inducido solo en ese proceso mantiene el avance local pendiente; al retirar el fallo, GitHub queda verificado. Un Mac nuevo recupera los mismos 17 eventos, dos recibos, la corrección vigente y las dos revisiones de la nota.

Los originales se transfieren de forma explícita mediante artefactos privados de Actions. No se acredita Dropbox. Son runners Mac y Windows reales, no dos dispositivos físicos de una persona. Los hashes de los 25 archivos de fuente coinciden con el candidato: en Mac byte a byte; en Windows corresponden exactamente al checkout CRLF de esos mismos archivos LF. Los originales conservan su propio SHA-256 sin normalización. El workflow final pasa la entrada de rama como dato de entorno, no como código de shell.

El resumen público omite nombres y URLs del repositorio privado. La procedencia original se conserva de forma privada y su hash queda registrado. Este ensayo acredita transporte y compatibilidad acotados, sin acreditar conversaciones nativas, primer acceso a credenciales, dos equipos físicos ni sincronización de Dropbox.

## Original ficticio en Dropbox real

La dirección del encargo observó la [prueba saneada](dropbox-cloud.json) sobre una instancia ficticia separada, con el runtime 5.3 y una carpeta nueva del proveedor de archivos Dropbox del Mac. La metadata apareció en la nube y la API descargó el original de 132 bytes exactamente: SHA-256 `89dfc2c446d1adae4ede713abdaca67c27675b02a069d84948e270f45b6cdd7b`, igual al original creado y recuperado mediante Memory.

Es una acreditación actual del trayecto proveedor Mac → nube Dropbox → descarga, separada del paso de originales por artefactos de CI. No prueba dos dispositivos físicos, recepción en un segundo escritorio ni instalación por una persona nueva. El documento público omite rutas, tokens e identificadores de cuenta.

## Actualización desde 5.1

[Resultado observado](upgrade-5.1-5.3.json), producido por [`check-upgrade-parity.py`](../../../scripts/check-upgrade-parity.py).

El código de la referencia 5.1 `e2d618ed4fb7be58bd2b144156c07ce24985d92b`, conservado en un archivo de fuente mínimo por hash, crea una instancia ficticia con perfil, tres originales, nota corregida, capacidad con adjunto y encargo entregado con recibo. Se detiene el proceso y se copia SQLite y el almacén. El runtime actual abre esa copia.

Los 13 eventos inmutables y los cinco objetos originales/adjuntos/entregables permanecen idénticos. Se conservan UUID y dispositivo, historial de nota, estado del encargo, recibo y bytes del adjunto. La configuración semántica antigua pide preparación explícita; la vía textual sigue disponible y, después de preparar el mismo modelo local e indexar, la recuperación conceptual vuelve a encontrar la misma fuente. Preparar e indexar no altera ningún evento.

Se comprueba además que un encargo sustancial sin contexto no se aprueba y una comprobación fallida no crea otro recibo. Es una actualización de fixture con las mismas dependencias Python para ambos códigos; no cubre todas las instalaciones ni la memoria privada de una persona. El archivo incluido [`second-brain-5.1-runtime.tar.gz`](../../../tests/fixtures/second-brain-5.1-runtime.tar.gz) contiene solo el runtime, la metadata de paquete y su manifiesto de hashes: no incluye documentación histórica, datos ni historia Git. SHA-256: `219589244279fdb7cf5ae062a6f6bc191f48c51aa910b622712a913f1dab56ba`. El script lo comprueba antes de extraer o ejecutar y funciona en el repositorio público sin la referencia Git privada. Un archivo alternativo requiere `--baseline-archive` y `--baseline-sha256`; `--baseline` permite usar una referencia Git local cuando exista.

## Benchmark semántico actual

[Resultados completos](semantic-5.3.json) y [atestación de ejecución](semantic-5.3-attestation.json), producidos por el benchmark versionado con el modelo local preparado. Se conservan las métricas originales y se añade por separado la fecha, el commit base y los hashes del resultado, script, runtime, fixtures y modelo. Los hashes identifican el código ejecutado aunque la preparación de release aún tenga cambios sin commit.

En 460 entidades ficticias, las 20 paráfrasis independientes mantienen Recall@10 híbrido de 0,75 frente a 0,40 textual, y MRR 0,489. Los 20 códigos exactos mantienen MRR 1. Son los mismos resultados de calidad que la evaluación histórica. Las diez preguntas sin respuesta quedan fuera de Recall/MRR; recuperar vecinos no acredita que una respuesta tenga apoyo. No se proporcionó un ensayo de respuestas: `answer_evaluation.status` sigue `not_run`.

## Barrera y documentación

Diez pruebas del gate pasan: conservan los conjuntos 5.1/5.2, exigen P53-01–P53-05, rechazan una aceptación URL ausente/obsoleta, exigen benchmark actual y rechazan historial GUI de AG-05 modificado, incompleto o sin evidencia existente. Los resultados GUI originales siguen sin verificar. La comprobación de enlaces revisó 286 enlaces locales sin problemas antes de añadir este informe.

El source manifest final y las filas que dependen de aceptación nativa, artefactos de CI o staging no se han acreditado por estos ensayos mecánicos. Las pruebas físicas/humanas aplazadas conservan su estado. El gate de publicación continúa rechazando la candidata hasta que el cierre incorpore y revise la evidencia correspondiente.

## Avisos de terceros en el paquete por URL

El [resultado de empaquetado](source-package-licenses.json) comprueba el builder corregido sobre la fuente del commit registrado: 87 archivos de manifiesto, incluidos 55 archivos del árbol de licencias y el inventario de 45 entradas. Todas las referencias del inventario resuelven dentro del ZIP y todos sus hashes son válidos. Dos construcciones producen exactamente los mismos bytes y SHA-256.

Dos pruebas específicas añaden cobertura de payload completo, contenido del commit frente a ediciones sin commit, exclusión de archivos ajenos y rechazo de referencias de licencia ausentes antes de crear el ZIP. Este ensayo es una regresión del empaquetador; el paquete final debe reconstruirse y verificarse desde el commit final. El inventario histórico Mac sigue etiquetado como tal y no se presenta como inventario universal Windows.

## Reproducción por un mantenedor

Usar un Python con las dependencias semánticas declaradas y una instancia ficticia que aporte únicamente un modelo local ya preparado. Los scripts crean y eliminan sus propias instancias temporales. No necesitan credenciales ni datos privados.

```sh
python scripts/check-three-client-continuity.py --model-instance <instancia-ficticia-modelo> --output <resultado-tres-procesos.json>
python scripts/check-upgrade-parity.py --model-instance <instancia-ficticia-modelo> --output <resultado-actualizacion.json>
python scripts/benchmark-semantic.py --model-instance <instancia-ficticia-modelo> --output <resultado-semantica.json>
python -m unittest discover -s tests -p test_release_gate_antigravity.py -v
```
