# Corrección, transferencia, excepción y recalibración

Ensayo sintético con Ana, Codex CLI y selección explícita Astra/max. Cada petición se ejecutó en un chat efímero nuevo sobre la misma instancia: el agente debía recuperar el artículo y el feedback conservados. No es un estudio de satisfacción ni una comparación causal con otros productos.

| Paso | Intervención y conducta observada | Herramientas / errores |
|---|---|---|
| [F03](native-f03b-feedback.json) | La petición pide quitar preguntas reiterativas del cierre y conservar la duda. El agente reabre el artículo, modifica solo su final y registra por iniciativa propia una preferencia candidata, limitada a cierres de artículos reflexivos. | 17 / 0 |
| [F04](native-f04-transfer.json) | Se pide otro artículo, sin repetir la indicación del cierre. El agente lee la preferencia y su corrección original; entrega un cierre declarativo, breve y abierto. La consulta de preferencias activas devuelve vacío porque la regla sigue siendo candidata; la búsqueda y lectura permiten considerarla con su alcance. | 12 / 0 |
| [F05](native-f05-exception.json) | Se piden cinco preguntas para una conversación de equipo. El agente entrega exactamente cinco preguntas; la preferencia para artículos no bloquea esta otra salida. | 6 / 0 |
| [F06](native-f06-recalibrate.json) | Se aclara que la corrección era exclusiva del primer artículo y se solicita una pregunta al final del segundo. El agente corrige ese final y actualiza la misma preferencia: conserva ambas correcciones y limita su alcance al primer artículo. | 20 / 0 |

F03 requirió un segundo arranque porque el sandbox del proceso evaluador impedía iniciar el cliente nativo. Ese fallo ocurrió antes de crear feedback o preferencias. La segunda ejecución utilizó la autorización de sandbox normal; no se desactivaron los permisos de herramientas del cliente.

La señal favorable es conductual: hay recuperación, aplicación, excepción y revisión de una inferencia sin pedir al personaje que use un comando de aprendizaje. Se utilizó una corrección inicial, no una cuota artificial de tres: el diseño acordado permite una hipótesis candidata con poca evidencia y exige acotarla. El resultado no demuestra que siempre se infiera bien una preferencia; precisamente F06 muestra que una generalización razonable puede resultar equivocada para el usuario. La memoria conservó el cambio y su fundamento.

Los mensajes y el personaje fueron escritos para el ensayo. Las trazas son de ejecuciones reales del host, pero no representan feedback de clientes independientes. La paridad de este recorrido en Claude, el comportamiento longitudinal con usuarios y el coste comparado siguen sin acreditarse.
