# Revisión independiente de aceptación 5.3

13 de diciembre de 2026. Revisión realizada por una sesión distinta de la que preparó código y estados. Se contrastaron contrato, archivos, llamadas visibles, hashes y resultados conservados; no se atribuye al revisor una observación directa de todos los paneles nativos. Los paneles de Gemini y Claude fueron observados por el coordinador y sus transcripciones se contrastaron con resultados persistidos. No se infiere identidad de backend por un nombre de modelo declarado.

## Dictamen técnico

La evidencia permite acreditar la aceptación vigente de AG-05 y P53-01–P53-04 con los alcances siguientes. No acredita la antigua interfaz gráfica de AG-05 ni transforma los seis aplazamientos históricos en pruebas superadas. La preparación documental y web P53-05 requiere además revisar el paquete y el staging final; SB-27 se verifica después de publicar. Este informe por sí solo no autoriza afirmar que esas comprobaciones posteriores ya sucedieron.

| Requisito | Dictamen y evidencia |
|---|---|
| AG-01 | Compatibilidad, repetición, reversión y preservación de registros cubiertas por regresión actual y comprobación de retirada. La [limpieza nativa](native-cleanup-5.3.json) conserva cinco archivos personales y el artefacto ficticio; no acredita reinicio del cliente tras retirar el registro. |
| AG-02–AG-04 | Los tres clientes usaron la misma instancia; Codex capturó, Gemini recuperó en frío y corrigió, y Codex/Claude recuperaron la corrección y conservaron respuestas con recibo. La [evidencia nativa](native-clients-5.3.md) distingue CLI de interfaces de escritorio y el registro personal por UUID del descubrimiento histórico de proyecto. Claude no hizo una nueva corrección sustantiva: su escritura fue respuesta y recibo. |
| AG-05 vigente / P53-01 | La equivalencia URL conserva instalación/configuración, identidad, memoria, originales, modelo, continuación, reapertura y retirada/reversión. Se combinan instalación portable aislada, actualización ficticia, configuración repetida, uso nativo actual y pruebas de registro/recarga anteriores sobre los mismos módulos. No se presenta la CI como instalación por una persona nueva ni como comprobación de la interfaz Windows. |
| P53-02 | [272 pruebas por sistema sin omisiones](portable-platforms-5.3.md), instalación aislada, SQLite, MCP, modelo real, paráfrasis y medios locales. Los 101 hashes de código, pruebas y flujos de la CI coinciden con el snapshot público `807bb214bfcfbd5e7aa68a459dc54dd4ee21947b`. El workflow solo de runtime tiene siete omisiones opcionales; no se confunde con la ejecución portable completa. |
| P53-03 | La [actualización desde 5.1](upgrade-5.1-5.3.json) conserva 13 eventos, cinco objetos, identidad, revisiones, recibo y capacidad. El baseline es una fuente mínima por hash, reproducible sin historia privada. El [benchmark actual](semantic-5.3-attestation.json) y los hashes del código ejecutado siguen vigentes; no evalúan respuestas de un LLM ni corpus privados. |
| P53-04 | El [harness](three-mcp-two-devices.json) acredita tres procesos simultáneos, cola, caída/reinicio, conflicto conservado y convergencia; los tres clientes nativos acreditan estado compartido por separado. [GitHub Mac–Windows–Mac](github-roundtrip.json) acredita transporte remoto real; [Dropbox](dropbox-cloud.json) acredita subida y descarga de un original ficticio con el mismo hash. Son ensayos distintos: no forman una prueba de dos escritorios físicos con Dropbox ni certifican toda conducta concurrente de tres agentes. |

El último panel `doctor` de Claude mostró modelo semántico preparado con un elemento pendiente. La instalación portable terminó con índice sin pendientes; no se afirma que todas las observaciones posteriores tras nuevas escrituras mostrasen cero.

## Fidelidad y comportamiento nativo

La reflexión inicial de Nora coincide exactamente con los 453 bytes capturados. Sus matices, excepción y cita ajena permanecen distinguidos. El borrador aprobado tiene 47 palabras, 270 bytes y SHA-256 `c88e010f6ca7ba705a237b52e603547ad046056ebb8e0d8ac022ce78231d1ab1`; primer artefacto, revisión registrada, recibo y texto mostrado coinciden. El hash permanece igual después de la corrección de memoria a 740 euros.

La respuesta final de Claude tiene 346 bytes y SHA-256 `5527df8b2775f90f2e7328a8d53ac443214a19631b96849d8a3315b0a48ad310`, igual al artefacto observado. Distingue 740 euros actuales, 680 históricos y el borrador anterior preservado; usa dos frases conforme a la preferencia recuperada.

Los errores de nombres/argumentos de herramientas fueron rechazados y recuperados sin pérdida observada. No se oculta la identidad de modelo mal registrada en una propuesta de Codex. Tampoco se confunde una auditoría sin revisiones todavía con autocorrección sustantiva: los bytes del borrador no cambiaron. La preferencia fue explícita y su excepción se conservó, pero no se ensayó la excepción ni su retirada. Se observó delegación y registro de revisor; el extracto no contiene el dictamen final del hijo. Estos límites impiden presentar SB-26 o la selección óptima de modelos como plenamente acreditados por el ensayo.

## Privacidad, distribución y barrera

El snapshot público se crea sin historia Git privada, datos de instancia, entornos o resultados temporales. Se retiraron los mapas de carpetas personales de tres informes de migración, conservando agregados y declaración de redacción. El redactor incluye una regresión que impide reincorporar esos nombres. Se revisó el índice contra el manifiesto exacto y no se encontraron tokens habituales ni claves privadas en la selección revisada.

El constructor del ZIP incluye avisos, inventario y los textos de terceros que referencia; dos pruebas específicas verifican presencia, hashes y reproducción, y rechazan inventarios con avisos ausentes. No existe una licencia propia declarada y no se añadió una; los avisos de terceros no se presentan como una licencia del proyecto.

La revisión del staging web corrigió referencias anuladas a recursos existentes y restituyó código, diagramas, índices y licencias. La selección por rutas y hashes, los casos negativos, `noindex`, CSP sin ampliación y ausencia de nuevas entradas en los menús se verificaron. El paquete/versiones/textos de promoción finales y los bytes públicos deben fijarse antes de la aceptación final de P53-05; no basta con reutilizar el inventario de una candidata anterior.

El gate mantiene SB-02, SB-05, SB-25, SB-26, DOC-01 y DOC-02 como `deferred_to_user` con sus citas históricas, no como `verified`. El historial GUI de AG-05 permanece `implemented_unverified`; su aceptación URL se evalúa aparte. Las diez pruebas de gate revisadas preservan los requisitos 5.1/5.2 y exigen las ampliaciones 5.3, el historial y evidencia vigente. El manifiesto de fuentes y los estados finales deben coincidir con el contenido finalmente preparado; regenerar hashes sin estas evidencias no satisface la aceptación.

Se aprueba técnicamente la promoción del código dentro de ese alcance. El GO de publicación requiere el gate final satisfactorio y la revisión del staging final. La comprobación de URLs, visibilidad, refs y descargas efectivamente públicas pertenece al cierre posterior SB-27.
