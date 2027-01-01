# Comparación histórica: Second Brain 5.0 y LLM Wiki de Karpathy

Comparación de diseño escrita para la línea 5.0. Las métricas citadas y sus conclusiones son históricas; no constituyen una evaluación comparativa de Second Brain 5.4.1.

## Qué propone LLM Wiki

El [LLM Wiki de Andrej Karpathy](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) propone que un modelo de lenguaje mantenga una wiki persistente en Markdown a partir de las fuentes que le das: lee, resume, crea páginas, las enlaza, señala contradicciones y conserva los hallazgos, de modo que el conocimiento se acumula en vez de reconstruirse en cada conversación. También contempla consultar esa wiki y producir análisis con ella. Es una idea potente y sencilla: un agente capaz más una carpeta de texto bien llevada. Presentarla como un almacén que «no piensa» sería una caricatura.

## Qué comparten

Ambos parten de la misma intuición: el conocimiento útil debe quedar escrito, enlazado y legible fuera del chat, y el modelo trabaja sobre él. Ambos conservan fuentes, sintetizan, conectan ideas y permiten volver a consultar. En los dos el juicio lo pone el modelo del cliente.

## Qué añade Second Brain 5.0

La diferencia no está en «tener memoria», sino en **conducir el encargo** y en hacer que ciertas cosas no dependan de que el agente se acuerde de hacerlas.

| Situación | LLM Wiki | Second Brain 5.0 | Coste añadido |
|---|---|---|---|
| Petición ambigua con salida costosa | El agente decide si pregunta o empieza. | No se puede aprobar sin contexto recuperado; contrato con objetivo, salida, criterios, límites y efectos; aprobación con la cita de la persona. | Una propuesta y una espera antes de trabajar. |
| Borrador que incumple lo acordado | El agente revisa si se acuerda. | El portero comprueba cada criterio sobre los bytes actuales y exige un revisor distinto del productor cuando existe. | Llamadas de revisión; un subagente si se delega. |
| Atribución | Convenciones de la wiki. | Una postura de la persona solo con fuentes de la persona; síntesis e hipótesis firmadas por el agente; procedencia por revisión y pasaje. | Más metadatos por nota. |
| Fuente cambiada | Se reescribe la página. | Historial inmutable; aviso de dependencias caducadas; las comprobaciones que se apoyaban en ella dejan de valer. | Base de datos y revisiones en vez de solo archivos. |
| Memoria grande | Leer índice y páginas. | Focos, tarjetas con presupuesto, vecinos y pasajes paginados; medido: 12/12 de precisión en 532 notas con 1.727 caracteres de orientación. | Desde 5.1 combina texto y embeddings locales; requiere modelo e indexación. [Evaluación](busqueda-semantica.md). |
| Cerrar sin feedback | Lo que quedó escrito. | Sello atómico de resultado, recibo y estado; aceptación aparte; el silencio no acepta. | El cliente debe respetar el orden de cierre. |
| Varios equipos y sesiones | Sincronizar la carpeta. | Eventos con revisión esperada, conflictos conservados, dos canales (Git para texto, Dropbox para lo pesado), estado remoto honesto. | Más infraestructura; cuentas de GitHub y Dropbox. |
| Correcciones recurrentes | Editar instrucciones a mano. | Señales en cada aprobación y enmienda, divergencia de supuestos por ámbito, preferencias con evidencia y retirada, capacidades probadas. | Registro de supuestos en cada propuesta. |
| Coste | Lo que informe el cliente. | Reparto de modelos por tarea y registro deduplicado por fase y modelo, con lo desconocido declarado. | Telemetría solo donde el cliente la expone. |
| Instalación | Crear una carpeta y unas instrucciones. | Instalador Mac con perfiles de permisos y continuidad guiada. | Una aplicación que mantener. |

## Ventaja de diseño frente a superioridad medida

Lo anterior es una **ventaja de diseño**: describe qué garantiza el código y qué orienta el método. No es una superioridad medida. Lo que sí está medido es mecánico: la precisión de recuperación frente a 4.3.1 en un mismo corpus, que las puertas bloquean lo que deben y que la continuidad no pierde datos en las pruebas. Lo que no está medido:

- Que una persona obtenga mejores resultados con Second Brain 5.0 que con una wiki dirigida por el mismo agente.
- Que las preguntas y propuestas añadidas compensen su fricción.
- Que el aprendizaje mejore los resultados a lo largo de semanas.

Esa comparación exige mantener fijo el agente y el modelo, cambiar solo la estructura e instrucciones, y medir resultado, preguntas, correcciones y coste con personas reales. No se ha hecho. Tampoco se afirma que estas funciones sean imposibles en una wiki: Second Brain las empaqueta de una forma concreta y debe demostrar que funcionan juntas.

Los ensayos con clientes reales también muestran los límites de la infraestructura: un revisor puede dar por buena una atribución que la fuente no sostiene ([evidencias](evidence/native-desktop.md)). Un recibo prueba qué se guardó y qué juicio se registró, no que el juicio sea verdadero.

## Cuándo basta la wiki

- Si lo principal es leer, conectar y consultar fuentes con un agente que ya sabes dirigir.
- Si trabajas en un solo equipo y no necesitas cierre atómico, recibos ni estado remoto.
- Si prefieres editar tu memoria a mano como archivos de texto: en Second Brain el Markdown es una exportación, no la fuente de verdad.
- Si el coste de proponer, aprobar y revisar supera el valor de tus encargos.

Second Brain 5.0 tiene sentido cuando delegas trabajos con consecuencias, quieres que lo acordado se cumpla antes de verlo y necesitas retomar en otro momento u otro equipo sin repetir nada.
