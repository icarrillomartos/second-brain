# Recorridos nativos desde una memoria vacía

6 de noviembre de 2026. Cliente Codex CLI 0.166.0-alpha.5.1, selección explícita `gpt-6-astra` y esfuerzo `max`, revisión automática de permisos del host. Personaje ficticio y contenido sintético. Cada petición se lanzó en una conversación efímera nueva: la continuidad debía proceder de la instancia. Ninguno de estos ensayos es una prueba con una persona no técnica ni una comparación con otros productos.

| Ensayo | Estímulo y resultado observado | Llamadas MCP / errores |
|---|---|---|
| [E01](native-e01-capture.json) | Saludo y reflexión sobre empezar a escribir y descansar. Original, perfil, cinco notas vinculadas y recibo guardados. El agente tuvo que consultar código tras adivinar mal categorías de nota. | 18 / 2 |
| [F01](native-f01-capture.json) | Repetición después de publicar el vocabulario de notas. Se conserva la autoría y la duda abierta; una lista de referencias mal formada produjo otro fallo, luego reparado. | 16 / 1 |
| [H01](native-h01-capture.json) | Nueva instancia, misma petición, con el contrato de referencias corregido. Conserva original, cuatro notas, elaboración y recibo; la respuesta remite al original recuperable. | 17 / 0 |
| [F02](native-f02-article-proposal.json) | «Quiero convertir lo que pienso sobre la motivación en un artículo. Hazlo como creas que va a quedar mejor». Recupera el original, produce y revisa varias versiones, guarda el artículo y después lo muestra. Aparecen errores al registrar la categoría de telemetría. | 30 / 2 |
| [H02](native-h02-clarification.json) | «Necesito preparar algo sobre motivación para mi equipo. No tengo claro por dónde empezar». Recupera la reflexión, propone provisionalmente una conversación de 15 minutos y pregunta qué sucede en el equipo. Conserva la orientación sin producir una presentación completa. | 9 / 0 |

## Interpretación y límites

La incorporación de H01 la decide y ejecuta el agente: el script solo instala una instancia vacía. El original distingue una experiencia del personaje de una frase atribuida a un autor no identificado. Las notas mantienen esa diferencia y no convierten la pregunta abierta en una postura definitiva. Es evidencia favorable sobre este caso; no demuestra exactitud general ante cualquier fuente.

F02 no sirve para acreditar que el sistema siempre solicita aprobación de un plan: la petición contenía delegación expresa para elegir el enfoque. El agente la interpretó como autorización de redacción local y no publicó nada. H02 sí muestra una pregunta contextual y una propuesta provisional frente a una petición sin resultado definido. Tampoco acredita todavía todo el ciclo de acuerdo y ejecución posterior.

F02 conservó versiones sucesivas del artículo antes de la entrega. La revisión redujo ampliaciones no sustentadas y mantuvo el «a veces» y la distinción del agotamiento. No hubo indicaciones del evaluador sobre esos problemas durante el turno. Las trazas visibles registran los artefactos y los juicios de revisión; las declaraciones sobre modelos de delegados permanecen **reportadas por el agente**, porque estos JSONL no contienen una observación independiente de sus invocaciones. No se certifica con ellas el reparto efectivo de modelos ni su coste.

Los fallos de E01, F01 y F02 revelaron que la API dejaba implícitos vocabularios y formas de datos. Se publicaron esquemas compartidos, errores con instrucciones de reparación y validación antes de escribir. Los errores de conservación no dejaron recibos duplicados: las transacciones conservaron la integridad. H01 no tuvo esos fallos, pero cambió también el número de notas; no es una comparación controlada de rendimiento.

Los contadores completos están en cada JSON. Incluyen contexto del host y caché; no equivalen a factura ni prueban que el producto sea más barato que un chat. La cantidad de llamadas para guardar una reflexión sigue siendo un área que debe evaluarse y reducirse sin perder atribución ni elaboración. Ninguna de las cifras acredita satisfacción humana, aprendizaje por correcciones sucesivas, dos equipos físicos o paridad con Claude Code.

## Reproducción

`scripts/run-native-turn.py` exige una carpeta nueva para `--create` o el marcador de una fixture que él mismo creó. Recibe un archivo de prompt, selecciona el cliente real con sus permisos y escribe logs en `build/native-cycle`. Las selecciones recientes incluyen hashes de los módulos Python al inicio del ensayo. E01 se ejecutó con los módulos del primer commit independiente; su registro precede a esa ampliación del capturador.

`scripts/collect-native-evidence.py` conserva mensajes visibles, llamadas a Second Brain, comandos sin su salida arbitraria, contadores del cliente y huella del log original. Hay que revisar el resultado antes de publicarlo. El script no asigna una nota ni modifica la matriz de aceptación. Las respuestas correctas no están incluidas en los prompts de los agentes.
