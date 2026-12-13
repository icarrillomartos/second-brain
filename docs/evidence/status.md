# Evidencias de Second Brain 5.0

12 de noviembre de 2026. Esta carpeta es un registro fechado: cada archivo conserva la salida real de una prueba en el momento en que se ejecutó. Los archivos con sufijo `-5-0` corresponden al código de la versión 5.0.0; los anteriores (6 y 7 de noviembre) corresponden a la línea previa del producto y se conservan como historia, con sus nombres y su vocabulario de entonces. La [matriz de aceptación](../requirements/status.json) dice qué fila se apoya en qué archivo; [pruebas](../pruebas.md) explica qué demuestra cada guion y qué no.

## Ejecutadas sobre 5.0.0 por el agente

| Archivo | Qué registra | Alcance |
|---|---|---|
| [tests-5-0.txt](tests-5-0.txt) | La suite automática completa (`python3 -m unittest discover -s tests`), incluidas las diez regresiones de la auditoría y las pruebas de migración. | Código, en este Mac. |
| [first-use-5-0.json](first-use-5-0.json) | Primer uso de un espacio nuevo por el transporte MCP real: `setup`, servidor lanzado desde `.mcp.json`, bienvenida, captura, nota, respuesta rápida, encargo sin contexto rechazado, contexto, aprobación, borrador, autorrevisión bloqueada, revisión delegada, sello, limpieza y entrega con estado remoto `local_only`. | Datos ficticios; mismo Mac; sin cliente real. |
| [first-use-packaged-5-0.json](first-use-packaged-5-0.json) | El mismo recorrido con el runtime empaquetado dentro de la aplicación construida. | Binario del DMG; sin cliente real. |
| [macos-install-5-0.json](macos-install-5-0.json) | Runtime instalado por huellas: ruta estable, repetición, funciona sin la descarga, ambos adaptadores, runtime alterado rechazado. | No prueba notarización, Mac limpio ni persona. |
| [cloud-continuity-5-0.json](cloud-continuity-5-0.json) | Continuidad real con GitHub privado (`second-brain-next-sync-test`, rama dedicada nueva): envío, recuperación con la carpeta de originales compartida, misma identidad de instancia, dispositivo distinto, original exacto, cambio del receptor recuperado antes del contexto. | Dos instancias en un Mac; la autenticación de GitHub ya existía. |
| [native-models-5-0.json](native-models-5-0.json) | Codex CLI real: `gpt-6-luna` para ejecutar y `gpt-6-astra` para revisar un paso ficticio, reintento deduplicado, consumo por fase y sello con revisor distinto. | Dos pasos de texto; el catálogo no es cuota viva. |
| [continuity-5-0.json](continuity-5-0.json) | Procesos reales con remoto Git local: identidad recuperada, frescura antes de contexto, bienvenida no repetida, avance sin red conservado, original recuperado por bytes. | Un Mac. |
| [mcp-concurrency-5-0.json](mcp-concurrency-5-0.json) | Dos servidores MCP en paralelo con el remoto bloqueado; proceso matado antes de publicar; publicación automática de los pendientes. | Un Mac, remoto Git local. |
| [checkpoints-5-0.json](checkpoints-5-0.json) | Borrador tras reinicio; fuente central ausente impide entregar; la decisión adicional continúa el mismo acuerdo. | Caso guionizado. |
| [progressive-retrieval-5-0.json](progressive-retrieval-5-0.json) y [benchmark-retrieval-5-0.json](benchmark-retrieval-5-0.json) | Recuperación con corpus crecientes (hasta 3.000 distractores; 2.000 entidades): cláusula exacta, historial, original por huella, una rama expandida, apoyo decisivo en 330 caracteres. | Caracteres, no tokens ni recall semántico. |
| [run-case-5-0.txt](run-case-5-0.txt) | Caso completo de encargo con criterio fallido, corrección y entrega. | Guionizado. |
| `migration-*.json` | Ensayo en seco de la migración sobre la bóveda real 4.3.1 (solo lectura) y migración completa sobre una copia sin originales, con verificación de ida y vuelta. Ver [migración](../migracion.md). | La bóveda real no se modifica. |

## Pendientes de Iván

Instalador en un Mac limpio (rutas A-D), perfiles de permisos reales en Claude Code y Codex, continuidad entre dos Mac físicos con Dropbox, persona no técnica con solo el DMG y la guía, y el ensayo en vivo de la conducta (el caso del artículo sobre motivación). Están marcadas «pendiente de Iván» en la matriz y descritas en [pruebas](../pruebas.md). No se presentan como superadas.

## Histórico (6 y 7 de noviembre de 2026)

Los demás archivos de esta carpeta registran los recorridos nativos en Codex y Claude Desktop, la continuidad en la nube y las comprobaciones de la línea previa. Siguen siendo verificables con su fecha; describen un código anterior a las fases 1-6 de 5.0 y no acreditan filas de la matriz de 5.0.0 por sí solos.

## Candidato 5.2 — Antigravity (8 de diciembre de 2026)

El candidato suma una suite final de 196 pruebas, sin omisiones, ejecutada con Python 3.9 y el modelo local real MiniLM bajo el entorno de dependencias fijado al baseline ([regresión](antigravity/full-regression-5.2.txt)). El paquete del runtime pasó las comprobaciones de instalación por huellas y primer uso mediante MCP real ([instalador](antigravity/macos-install.json), [primer uso empaquetado](antigravity/first-use-packaged.json)); este último usa harness, no un chat de Antigravity.

El plugin de proyecto de Second Brain se cargó en Gemini con Antigravity y el humo final confirmó seis herramientas stdio reales con doctor 5.2 ([plugin empaquetado](antigravity/packaged-plugin.json)). En una interacción nativa con datos ficticios se observó captura, recuperación en frío con cita, corrección y entrega `local_only` ([informe](antigravity/native-gemini-5.2.md)). La API confirma la revisión actual de 1.400 euros, el historial que conserva 1.250 euros y tres comprobaciones válidas del recibo ([persistencia](antigravity/native-persistence.json)). La instalación personal mantuvo la misma instancia y pasó integridad, con solo el manifiesto cambiado entre 16 archivos revisados ([instalación personal](antigravity/personal-installation.json)). Los subagentes `flash`/`pro` y el pase de revisión se registraron como tiers visibles; no se infieren modelos internos ni precios.

El retest del plan nativo declaró `client=antigravity`, canal `subagent` e identidad de revisor independiente ([comprobación](antigravity/comprobacion-plan-antigravity.md)). El mismo plan declara costes desconocidos y prohíbe clasificar opciones por precios no observados; no se infieren IDs internos ni precios.

| Requisito 5.2 | Situación observada |
|---|---|
| AG-01 | Verificado: suite final 196/0 y cobertura de rollback, preservación, reintento y compatibilidad en entorno fijado. |
| AG-02 | Verificado: plugin y herramientas MCP reales usados en Gemini; retest del plan Antigravity observó canal de subagente, revisor independiente y límites honestos de coste. |
| AG-03 | Verificado: Codex CLI, Claude Code en interfaz gráfica y Antigravity/Gemini observaron la misma instancia, revisión actual/anterior y recibo. El primer rechazo Codex quedó resuelto tras autorización explícita y limitada; Claude CLI no se instaló, pero sí se recorrió el cliente Code de escritorio con servidor 5.1.0. ([detalle](antigravity/ag03-cross-client-blocker.md)) |
| AG-04 | Captura, recuperación fría, corrección y entrega local; API confirma revisión, historial y tres checks válidos del recibo. |
| AG-05 | Implementado, no verificado: `Open` siguió deshabilitado; el diagnóstico posterior devolvió ScreenCaptureKit `-3811` al probar una copia con identificador de bundle propio, distinto al del producto, y la sesión de Claude expiró. No se probó la variante asíncrona; tampoco se verifica la guía para usuario nuevo ni la app independiente. ([recorrido](antigravity/installer-ui-walk-5.2.md), [diagnóstico](antigravity/ag05-ui-diagnostic.md)) |

Esto no cambia aplazamientos anteriores ni autoriza publicar 5.2. AG-03 queda verificado; el gate permanece bloqueado por AG-05 en la matriz [AG-01–AG-05](../requirements/acceptance.md#extensión-52--integración-antigravity). El estado y el source manifest se regeneran con esta evidencia dejando AG-05 implementado, no verificado.
