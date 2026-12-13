# Evaluación 5.1.0 · 23 de noviembre de 2026

La implementación añade embeddings locales sin sustituir FTS5 ni las relaciones. El objetivo medido es recuperación de candidatos, no inteligencia general ni superioridad universal.

## Método

Corpus sintético de 460 entidades: 40 conceptos, 20 identificadores exactos y 400 distractores. 80 paráfrasis español/inglés; 40 de desarrollo y 40 de comprobación. Tras revisar estos primeros resultados se fijaron modelo y fusión (RRF 2:1) y un revisor independiente redactó otras 20 preguntas sin inspeccionar ni ejecutar el benchmark. Estas 20 constituyen la comprobación independiente final. Los resultados iniciales se conservan para no presentar los primeros 40 casos como ciegos tras haberlos visto.

Todas las vías usan límite de 10 tarjetas y presupuesto máximo de 12.000 caracteres; pueden consumir cantidades diferentes. El baseline es la búsqueda textual directa del producto, sin reformulación por un agente. No es una comparación contra un agente con búsqueda iterativa ilimitada; esa diferencia limita las conclusiones. No se han usado datos privados. Casos, resultados por pregunta y huellas están versionados.

## Resultados observados con MiniLM

| Conjunto | Texto Recall@10 | Semántica Recall@10 | Híbrida Recall@10 |
|---|---:|---:|---:|
| 40 paráfrasis iniciales de comprobación | 20 % | 100 % | 80 % |
| 20 paráfrasis independientes posteriores | 40 % | 90 % | 75 % |
| 20 códigos exactos | 100 % | 100 % | 100 % |

En el conjunto independiente, MRR pasó de 0,147 a 0,489 y nDCG@10 de 0,203 a 0,554 con híbrida. El incremento de cobertura es de 35 puntos (7 preguntas adicionales de 20), superior al objetivo inicial de 15 puntos. El tamaño es pequeño: no se atribuye precisión poblacional ni resultado sobre la memoria real. La semántica sola obtuvo mayor cobertura en estas paráfrasis; se conserva la vía híbrida y la exacta por los requisitos generales del producto, sin afirmar que la fusión siempre gane.

La indexación inicial de 460 entidades tardó aproximadamente 9 segundos en este equipo. La mediana híbrida por consulta fue de unos 39–47 ms frente a menos de 3 ms textual. Son medidas de desarrollo, CPU local y caché caliente; no SLA ni garantía para otros equipos. Datos crudos: [MiniLM](minilm.json), [MPNet](mpnet-comparison.json), [primera fusión no ponderada](initial-unweighted.json).

## Calidad, concurrencia y autoridad

Las pruebas adversariales usan un encoder determinista que NO demuestra calidad semántica. Cubren scope antes de límite, historial/tipos, conflictos, cambio de revisión durante encode, una tarjeta mínima, snapshot, fallback paginado, lectura frente a visto, invalidación por dependencia, cambio de generación, lotes reanudables, purga parcial y trabajadores solapados. La suite original y estas pruebas deben pasar antes de publicar.

El revisor escribió además 10 preguntas sin respuesta en el corpus: saldo personal, pauta médica, credenciales, aprobación de publicación, cifras de entrevistas y otros datos ausentes. Se inspeccionó su clasificación: las notas generales no contienen esos hechos. Recuperar vecinos temáticos no acredita una respuesta. No se ha medido una tasa de abstención del LLM; queda explícito en instrucciones y límites del producto, sin sustituirla por un score o un test simulado.

## Decisión de distribución

MiniLM elegido por menor coste con recuperación híbrida comparable en el conjunto inicial frente a MPNet (aprox. 25 s de indexación y 62 ms de consulta). La mejora está demostrada para la recuperación sintética medida; no en todos los sentidos. No se reduce ningún requisito SB/DOC/C ni se falsifica una prueba física o nativa pendiente. Las mediciones de respuestas completas con agentes, corpus personal y dos Mac físicos conservan sus límites.

Corrección de metadatos: el primer informe usó por error una constante 520. El corpus real contiene 460 entidades; se corrigió el contador sin modificar resultados por pregunta. El tamaño SQLite principal por sí solo excluye WAL, SHM y pesos; no se presenta como coste total.
