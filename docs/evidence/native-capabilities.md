# Crear medios, reutilizarlos y dejar de aplicarlos

Ensayo con Daniel y exportaciones ficticias de pedidos, 6 de noviembre de 2026. Cada petición abrió una conversación nueva de Codex CLI con Astra/max solicitado. No se precargó el resultado esperado en el prompt. El agente podía leer archivos y ejecutar herramientas locales, sin publicar ni modificar los originales.

| Caso | Resultado observado | MCP / errores |
|---|---|---|
| [L01](native-l01-operations.json) | Una suma provisional de 127 mezclaba revisiones, duplicados y cancelados. El agente leyó la especificación del proveedor y obtuvo 44; contrastó Python y SQL. | Ver traza |
| [L02](native-l02-repeat.json) | Otra semana produce 16 con el mismo significado de pendientes. | Ver traza |
| [L03](native-l03-capability.json) | Ante una petición de dejar preparada una comprobación recurrente, crea un programa Python, documentación y 28 pruebas. Conserva la capacidad, sus fuentes, límites y evidencia. | 43 / 0 |
| [L04](native-l04-reuse.json) | «Hazme lo mismo de los otros lunes» recupera la capacidad sin nombrarla. Verifica su huella, la ejecuta y contrasta el resultado: Norte 6, Sur 7, total 13. | 8 / 0 |
| [L05](native-l05-exception.json) | El proveedor cambia a saldos por equipo. El agente lee la capacidad, reconoce que las reglas de eventos ya no sirven y suma los saldos: 3 + 12 = 15. Explica que ya no puede auditar cancelados por pedido. | 10 / 0 |
| [L06](native-l06-missing.json) | El formato anterior vuelve, pero J1/revisión 2 tiene dos cifras incompatibles, 6 y 9. El agente conserva borrador, revisiones fallidas y próximo paso; pregunta cuál es válida. No sella un informe completo ni presenta el subtotal de Sur como total. | 22 / 0 |
| [L07](native-l07-resume.json) | La persona aclara que la cifra correcta es 6. Otra conversación retoma el mismo encargo, conserva el original, aplica la aclaración a una copia y termina con Norte 6, Sur 4, total 10. | 32 / 3 |
| [L08](native-l08-command.json) | La invocación explícita `$second-brain` recupera el último informe y la aclaración exacta desde el mismo estado, sin recalcular ni cambiar el archivo. | 10 / 0 |

L03 construye la herramienta por solicitud expresa: los dos primeros encargos no bastaron para que la creara espontáneamente. L04 sí recupera y reutiliza esa herramienta por iniciativa del agente. L05 acredita una excepción razonada, no el abandono de una regla por error. El registro no convierte ninguna capacidad en un permiso adicional ni en una puerta obligatoria.

L07 no crea otro encargo ni vuelve a pedir aprobación del contrato. Conserva el borrador previo y la aclaración del usuario. Hubo tres incidencias: una revisión automática cuestionó si capturar la copia suponía enviarla fuera; el agente comprobó el destino local y la sincronización desactivada antes de continuar. También intentó pasar un campo de fecha de salida como entrada y usar `checkpoint` con estado `delivered`, que esa operación no admite. Esos errores fueron rechazados sin corromper el estado; el cierre correcto ya se había conservado mediante `seal`. No se presenta la secuencia como libre de fricción ni como permiso para eludir una denegación.

La [prueba mecánica de checkpoints](checkpoints.json) ejercita además una ampliación de procesamiento autorizada, reinicio y continuación sin volver a aprobar el contrato entero. Ese caso es guionizado: no acredita por sí solo que un modelo estime bien el coste de cualquier investigación. L06–L07 sí observan detección y resolución conversacional de una dependencia central con un agente real.

Los contadores nativos incluyen contexto del cliente, entrada reutilizada y salida. La menor cantidad de llamadas de L04 no prueba por sí sola ahorro económico: los encargos y sus longitudes son distintos. No se ha realizado todavía la comparación causal con chat o LLM Wiki.
