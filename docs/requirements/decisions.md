# Decisiones del producto

Fuente: requisitos expresados y matizados por Iván, el usuario, durante la entrevista de producto del 6 de noviembre de 2026. Esta especificación se redacta desde cero; no exige conocer la implementación anterior. Las decisiones posteriores matizan las anteriores, especialmente el equilibrio entre acotar y empezar.

| Decisión | Significado operativo |
|---|---|
| D01 | Resolver objetivo y formato antes de gastar en producción material. Un formato probable puede proponerse a partir del contexto, sin atribuir una certeza inexistente. |
| D02 | Preguntar tiene coste. Una tarea pequeña y reversible puede resolverse con un supuesto corregible; una ambigüedad que implique mucho retrabajo merece aclaración. |
| D03 | Se permite una exploración inicial breve por iniciativa propia. El agente llega con una propuesta fundada, no solo con preguntas. La experiencia debe seguir siendo fluida. |
| D04 | Incorporar significa guardar original aparte, extraer, interpretar, conectar e indexar. Mantener actual e histórico; ampliar procesamiento cuando sea útil y autorizado. No fingir incorporación completa ante fallo. |
| D05 | Separar autor externo, usuario e inferencia del sistema. Conservar tensiones, respaldo, vigencia e historia. La recencia no convierte una idea en verdad ni una hipótesis en postura confirmada. |
| D06 | Desarrollar hipótesis y decidir medios dentro del encargo. En compromisos importantes, proponer orientación y apoyos decisivos antes de ejecutar. Aprender no elimina la necesidad de aclarar lo que siga importando. |
| D07 | Detectar preferencias de bajo riesgo en correcciones reales, aplicarlas con alcance sin pedir una activación manual y retirarlas o acotarlas ante nueva evidencia. Tres correcciones es un ejemplo, no una ley. |
| D08 | Crear y probar herramientas/procedimientos locales reversibles; mantenerlos opcionales y retirables. Poder auditar el consumo y aprender de calidad, proceso y coste sin convertir cada regla en una restricción rígida. |
| D09 | Graduar profundidad por expectativa, utilidad y coste total. «Bien documentado» autoriza la investigación ordinaria adecuada; una ampliación material se plantea de forma concreta. |
| D10 | Si falta una pieza central, decir qué impide cumplir y ofrecer decisiones. Durante ejecución, conservar avance y retomar solo lo afectado; no exigir aprobar de nuevo todo el encargo. |
| D11 | Entrega breve con resultado y ubicación verificados. Añadir límites cuando afecten a calidad, acceso o uso; no obligar al usuario a leer un informe interno en cada entrega. |
| D12 | Mac primero y preparación sin terminal para el recorrido normal. Instancia y cliente listos cuando sea viable; local funcional y remoto opcional. Bienvenida por lenguaje natural o comando. |
| D13 | Dos entradas opcionales: incorporar información o iniciar un reto. Una petición directa no pasa por un menú obligatorio. Conocer al usuario con preguntas que ayuden, sin interrogatorio. |
| D14 | Memoria vacía no significa instancia nueva. Recuperar por núcleos temáticos, relaciones y proyectos comparables; profundizar lo necesario y volver a buscar ante una laguna. |
| D15 | Reutilizar correcciones de trabajos anteriores para reducir incertidumbre sobre lo esperado. La relevancia para pensar no implica permiso para divulgar datos a otra audiencia. |
| D16 | Contradecir una propuesta cuando la evidencia justifique otra orientación, explicando el motivo. No oponerse por rutina ni ignorar un acuerdo vigente. |
| D17 | Formular preguntas internas de preparación y resolverlas primero con contexto. Aprender medios y preferencias reversibles; distinguir preparar, desplegar y publicar. |
| D18 | Fiscalizar contra criterios de salida del plan. Reutilizar sellos válidos, no repetir investigación indiscriminadamente. Corregir antes de mostrar; conservar evidencia y versiones. |
| D19 | Dirección y revisión con el modelo más capaz observado; ejecución con el más económico solvente. La asignación debe corresponder a capacidad real del host y no a un nombre ficticio en un registro. |
| D20 | Adaptar modelos ante disponibilidad y cuota; con uno solo, separar pasadas sin fingir independencia. Auditar mediciones reales y desconocidos. |
| D21 | Guardar y cerrar antes de mostrar; silencio no es aceptación. Feedback tardío reabre una revisión. Local primero, cola durable, reintento y frescura; conflictos no se resuelven sobrescribiendo. |

## Condiciones de construcción

Iván corrigió explícitamente el enfoque inicial: un producto nuevo, con repositorio, historial, código y documentación propios. Second Brain 4.3.1 y los referentes son insumos intelectuales, no una base que se renombra. La construcción empezó como una línea independiente 0.x; tras auditarla frente a 4.3.1 (10–12 de noviembre de 2026), sus 22 correcciones se implementaron en cinco fases y el producto se publica como **Second Brain 5.0**, versión 5.0.0, sucesor de 4.3.1. La memoria de 4.3.1 se traslada con la herramienta de [migración](../migracion.md), que abre la bóveda anterior solo para lectura.

La documentación explica el producto y su funcionamiento sin conocimiento previo, en dos niveles: una página para cualquier persona y una documentación técnica y funcional extensa (feedback 18 de Iván). Incluye ventajas y costes frente a LLM Wiki, diagramas y una matriz que preserva todos los requisitos. El producto no se comunica como terminado mientras la [matriz](acceptance.md) tenga filas sin acreditar ni aplazar con la cita de Iván.

Selección de modelos durante la construcción: dirección con el modelo más capaz observado en el cliente, revisión independiente con un subagente y comprobaciones mediante guiones deterministas. No se afirma el uso de modelos ejecutores distintos sin observarlo.

## Ampliación autorizada el 23-11-2026

Iván aprobó el plan de búsqueda semántica y su publicación: «adelante ejecutalo todo». Se incorpora recuperación híbrida local, manteniendo D01–D21 y requisitos SB/DOC/C. La petición de superioridad en todos los sentidos se interpreta como objetivo de calidad, no como permiso para ocultar costes ni afirmar resultados no medidos.
