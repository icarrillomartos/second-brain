# Selección efectiva de modelos y consumo

Ensayo del 6 de noviembre de 2026 sobre una instancia ficticia, con el ejecutor opcional de [pasos nativos](../../second_brain/native_models.py). La [traza resumida](native-model-selection.json) conserva las selecciones, resultados y contadores. El [script](../../scripts/check-native-models.py) no forma parte de los tests automáticos: hace llamadas reales y consume la cuenta del cliente autorizado.

La selección eligió `gpt-6-luna` para una operación de texto y `gpt-6-astra` para revisar. Ambos procesos terminaron correctamente; la suma fue 16 y el revisor la comprobó contra los datos originales. Repetir la clave del primer paso recuperó el resultado sin lanzar otra llamada. El registro contiene una llamada por fase, con 14.118 tokens de entrada/18 de salida en ejecución y 14.752/129 en revisión. Son contadores del cliente, no una factura ni certificación independiente del backend. La configuración de una selección no demuestra por sí sola que se haya ejecutado: aquí existen ambos informes de proceso.

La primera prueba no llegó al modelo: combinaba `--approve-for-me` y `--sandbox read-only`, opciones incompatibles en la CLI instalada. Se corrigió manteniendo el sandbox de solo lectura. No se desactivaron los permisos para resolverlo. Los tests comprueban además rechazo de permisos, timeout, cambio del encargo padre y repetición de una llamada. El fallback por indisponibilidad se prueba con fallos controlados; no se agotó deliberadamente una cuota real.

El coste de arranque resulta desproporcionado para una suma tan pequeña. Este caso demuestra funcionamiento, no conveniencia económica. Agrupar un bloque suficiente o calcular de forma determinista evita pagar dos agentes para una operación trivial. El selector usa capacidad y costes comparables declarados; el catálogo del host es una observación local, no una garantía de cuota.

Fuentes para la elección fechada: [modelos de Codex](https://learn.chatgpt.com/docs/models) y [consumo de créditos](https://learn.chatgpt.com/docs/pricing), consultadas el 6 de noviembre de 2026. Los valores de créditos del catálogo del ensayo no se convierten a euros ni se presentan como costes de la suscripción.

## Límites operativos

El ejecutor es opcional y usa el Codex CLI ya instalado y autorizado. No inicia sesión, copia credenciales ni cambia el modelo de la conversación principal. Un agente de Claude puede mantener las tres funciones con su modelo nativo; usar otro proveedor necesita autorización aplicable. El proceso solo recibe el contexto adjunto, trabaja en una carpeta temporal y devuelve un resultado provisional. El director conserva la responsabilidad de revisar y entregar. Las trazas completas permanecen locales en `model-runs/`; la sincronización conserva resultados e informes, no esas trazas.

La auditoría solo suma llamadas registradas. Si el cliente principal no expone su consumo, esa parte es desconocida. No se deduce consumo cero de una ausencia de telemetría ni se promete ahorro frente a un chat.

El [artículo H06](native-agreement.md) muestra una alternativa real dentro del host cuando la revisión automática impidió usar el ejecutor adicional: redacción y fiscalización se hicieron en pasadas del mismo modelo, sin afirmar independencia ni reintentar la transferencia rechazada. Es distinto del fallo controlado de disponibilidad de los tests y de un agotamiento real de cuota, que no se ha provocado.

La [consulta natural de auditoría](native-n2-audit.json) recuperó las dos fases, sumó correctamente 29.017 tokens, identificó la dirección sin telemetría y no aseguró gasto externo inexistente. La prueba mecánica demuestra que el reintento observado no lanzó otra llamada; la respuesta del agente fue más conservadora porque no tenía esa observación dentro del registro consultado.
