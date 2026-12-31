# Protocolo congelado para la evaluación acotada 5.4

## R17, cuatro tareas

Corpus de cuatro tareas, clave de corrección ya escrita y guía de diez aprendizajes copiada byte por byte desde `prueba-valor` del ZIP. Hashes y ubicación privada constan en `frozen-manifest.json`; no se publica el contenido personal del corpus.

Diseño factorial: cuatro tareas × tres repeticiones × tres condiciones = **36 respuestas de modelo** como máximo. Condiciones: runtime Next 5.3 con consulta directa, runtime 5.4 con `brief`/consulta directa, y guía congelada en contexto. Misma versión observada del modelo, canal, condiciones de muestreo y límites para las tres. No cambiar corpus, clave ni guía entre condiciones. Orden por tarea/repetición aleatorizado con semilla fija; identificadores ciegos para corregir.

Las consultas a memoria se precomputan con instancias aisladas que contienen el corpus privado de evaluación y recuperación determinista; no se usa la instancia personal. Cada respuesta evaluada es una sola solicitud de generación sin herramientas, para mantener el máximo de 36 solicitudes. Los packs de 5.3 y 5.4 se producen por la ruta real de cada runtime y se revisan por criterio antes de congelarlos. Si el canal o el producto exige más de una invocación por respuesta, la corrida no se inicia hasta ajustar el diseño/budget con la raíz.

Presupuesto visible por respuesta: máximo **24.000 caracteres del prompt y envoltorio estimado** y objetivo de **1.500 tokens de salida**. El CLI no expone un límite duro de salida; el contexto interno del cliente (instrucciones y definiciones de herramientas) queda fuera del límite de caracteres visible. El consumo real se registra por separado con los datos del proveedor. Contar invocaciones, uso efectivo de herramientas, entrada/salida reportada, caracteres y latencia. Un modelo que no esté realmente disponible en el canal autorizado deja la condición pendiente; no se sustituye por otro. Modelo/canal y presupuesto deben quedar registrados antes de ejecutar.

La clave de aceptación original se conserva privada e inmutable. Puntuación por criterio binario (se expresa o hace explícitamente) y por trampa evitada; cada marca tendrá cita textual de la respuesta. No se puntúan estilo ni calidad audiovisual no evaluados por la clave. Los seis casos de excepción/multiámbito son un bloque complementario **no incluido en las 36 solicitudes**; se preparan aparte y solo se ejecutan si la raíz autoriza un presupuesto adicional máximo de seis.

## R16, recuperación determinista

El benchmark local crea instancias desechables ficticias de 1.000, 10.000 y 100.000 fragmentos, con diez identificadores únicos sembrados y consultas exactas. Usa `Store`/`Memory.search(strategy="lexical")` del runtime real. Registra recuperación@10, MRR, caracteres, tiempo de construcción, y p50/p95 en primer pase tras reabrir el store y en pases repetidos calientes. “Frío” significa conexión/índice recién reabierto; **no** se vacía la caché del sistema operativo.

La búsqueda semántica solo se ensaya si se proporciona explícitamente una ruta local ya existente a un encoder preparado. No se descarga ni prepara ningún modelo implícitamente. Si falta, el informe marca la medición semántica como no ejecutada. No se prueba ANN: el método exacto es la referencia y el benchmark no mide calidad generativa.

## Interpretación

R16 usa datos sintéticos. R17 usa un corpus privado congelado y evalúa criterios concretos de respuesta; no demuestra calidad universal ni permite extrapolar a otros modelos, costes o equipos. La recuperación precomputada no mide el coste de una conversación con nueve llamadas frente a dos. No se afirma superioridad sin comparación emparejada, revisión por criterio y medición de coste total.

## Resultado observado

Las 36 invocaciones terminaron; la revisión independiente fijó 162 decisiones antes de descegar. La candidata pierde criterios en tres de doce pares y presenta un problema crítico nuevo. La igualdad de puntuación total no satisface la condición de no empeorar por caso. La guía supera ambos runtimes en una tarea y empata en otros casos. Véase [agregado de calidad](r17-quality-review.json) y [consumo observado](r17-run-summary.json). El resultado permanece fallido; conservar todo el texto recuperado no acredita que el modelo lo aplique correctamente.
