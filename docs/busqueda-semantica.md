# Búsqueda semántica local · 5.4.1

Second Brain encuentra ideas aunque la pregunta use otras palabras. Combina SQLite FTS5 con embeddings locales y conserva las relaciones explícitas entre notas. Es recuperación híbrida con grafo existente; no implementa GraphRAG de comunidades. No implica entrenamiento de tus datos ni garantiza encontrar toda respuesta.

## Uso normal

La instalación semántica puede incluir el modelo multilingüe local. Si el modelo ya está disponible y la búsqueda semántica está habilitada, las operaciones de mantenimiento avanzan un lote de hasta 4 entidades/16 pasajes por interacción. Una colección grande necesita más lotes: el agente puede ejecutar `semantic_index` hasta completar; no se instala un daemon. La preparación explícita descarga el modelo solo cuando no se proporciona un directorio local verificado. Se informa de la cobertura pendiente y las notas nuevas siguen disponibles por texto. El modelo no recibe tus datos por Internet.

`auto` usa recuperación híbrida si está habilitada y preparada. Sin componente, sin pesos o con un fallo recuperable vuelve a texto y comunica la degradación; una continuación paginada exige reiniciar si cambia la estrategia. `lexical` conserva el comportamiento anterior y es apropiado para códigos/citas. `semantic` exige disponibilidad, sin ocultar un fallo. No confundas falta de resultados con memoria vacía.

Se conservan las tarjetas, autoría, categorías, vigencia, fuentes, dependencias y lectura explícita. Un candidato recuperado no se registra como leído. «Apoyo X» y «rechazo X» pueden ser próximos: leer sigue siendo obligatorio. Ninguna puntuación es confianza, verdad, autorización ni una nueva relación canónica.

## Operaciones MCP y CLI

Todas pertenecen a `sb_memory`; por CLI: `second-brain --root RUTA call memory OPERACION --data-file argumentos.json`.

| Operación | Argumentos | Efecto |
|---|---|---|
| `semantic_prepare` | `model?`, `model_path?` | Descarga explícita del modelo público, fijada al commit observado, o verifica pesos locales. Construye generación pendiente; no reemplaza el índice activo antes de completar. |
| `semantic_index` | `limit=32`, `max_chunks=128` | Lote local reanudable; hasta 256 entidades/1024 pasajes por llamada. Devuelve `build_pending`, `processed` y cobertura. |
| `semantic_rebuild` | ninguno | Borra solo vectores/progreso derivados para reparar corrupción; continuar con `semantic_index`. |
| `semantic_status` | ninguno | Habilitación, modelo, generación, entidades indexadas/pendientes, modelo en construcción. |
| `semantic_configure` | `enabled`, `scoring?`, `cache_enabled?` | Activar o volver al comportamiento textual y ajustar optimizaciones locales reversibles; no borra eventos. |
| `search` | argumentos anteriores más `strategy`, `snapshot` | Texto, semántica o combinación. |
| `orient` | argumentos anteriores más `strategy`, `snapshot` | Agrupa candidatos del mismo recuperador. `scope` sigue siendo filtro aquí. |

Para instalación desde código: `python3 -m pip install '.[semantic]'`. El núcleo continúa sin dependencias obligatorias. Preparar pesos requiere conexión solo si no se proporciona una carpeta local; después la inferencia usa `local_files_only=True`. El modo textual no necesita instalar el extra.

## Arquitectura y consistencia

`semantic.py` mantiene tablas derivadas `semantic_docs`, `semantic_chunks` y `semantic_progress` en SQLite. No se exportan como eventos ni viajan por Git. Pesos en `semantic-models/` o dentro del runtime empaquetado; modelo, commit, SHA-256 de archivos, versión de segmentador y dimensión identifican el espacio. El modelo se verifica antes de cargarlo; el tokenizador de medición es independiente del de inferencia.

Los campos título y cuerpo se fragmentan según el límite tokenizado real, con solapamiento y offsets de caracteres del texto original. No se trunca silenciosamente un documento largo. Una consulta que exceda el límite debe acotarse; el modo híbrido puede degradar a texto y declararlo. Los fragmentos no sustituyen originales.

La comparación exacta de vectores normalizados evita pérdidas de un índice aproximado, a cambio de coste lineal: no se promete escalado ilimitado. En cada vía se aplican elegibilidad, historial/tipo y prioridades antes del límite. `scope` prioriza sin excluir en `search`, y filtra en `orient`. La fusión usa RRF con pesos 2 semántico/1 textual y constante 60; seleccionados en desarrollo, no son una ley universal. Los cuerpos solo se cargan para la unión seleccionada.

Se deduplican fragmentos por entidad. Las tarjetas citan una revisión concreta. Se comprueban cabezas, generación e índice para evitar mezclar versiones durante una consulta. Los cursores `snapshot` se invalidan con cambios relevantes, incluidos apoyos externos al filtro. La caché de selección evita recodificar cada página. Los recuentos híbridos son candidatos seleccionados, no exhaustividad del corpus; `total_matches` es `null`. Para recorrer toda coincidencia textual usa `lexical`.

El cálculo de embeddings ocurre fuera de la transacción de escritura. Al publicar el lote se verifican revisión, generación y progreso: un trabajador atrasado no sobrescribe un lote más avanzado. Un cambio de modelo conserva la generación activa hasta terminar la nueva; la conmutación se realiza en una transacción. Conflictos y entidades retiradas no se sirven desde un vector antiguo. El historial sigue sus reglas explícitas; una revisión sustituida no se convierte en vigente por similitud.

## Modelo y costes

Opción empaquetada: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, conversión ONNX cuantizada de Qdrant, FastEmbed 0.7.4, CPU y dos hilos. Alternativa evaluada: `paraphrase-multilingual-mpnet-base-v2`. Las huellas y revisiones reales constan en los [resultados](evidence/semantic/minilm.json).

El modelo pequeño obtuvo cobertura híbrida comparable en el primer conjunto de comprobación, con menor tiempo y tamaño, por lo que se seleccionó para distribuir. Hay coste de descarga, almacenamiento, RAM e indexación; búsqueda textual es más rápida. El modelo local y los vectores son datos derivados sensibles, no anonimización. Los pesos se redistribuyen bajo su licencia Apache-2.0 y con atribución; las dependencias tienen su propio inventario.

## Evidencia y límites

[Informe de evaluación](evidence/semantic/evaluacion.md), [benchmark reproducible](../scripts/benchmark-semantic.py), [pruebas adversariales](../tests/test_semantic_review.py).

No se afirma superioridad en todos los sentidos. No se evaluó la memoria privada ni una respuesta generada por cada host para cada pregunta. El conjunto independiente es sintético y pequeño; sus resultados no acreditan comprensión universal. Las pruebas físicas previamente aplazadas no se convierten en superadas. El agente sigue siendo responsable de abstenerse cuando las fuentes no responden.

## Recuperación y reversión

Desactivar `semantic_configure(enabled=false)` conserva toda la memoria y vuelve a texto. Un fallo en pesos requiere volver a preparar el modelo; un índice parcial continúa con `semantic_index`. La sincronización de eventos en otro equipo no asegura que sus pesos estén preparados: comprobar `semantic_status`. No copiar la base SQLite abierta entre equipos. Desinstalar la mejora no elimina originales ni modifica revisiones históricas.

## Mejoras candidatas de diciembre de 2026

La implementación incorpora cálculo matricial exacto, caché por firma, contexto compacto y controles de evidencia. Consulta [opciones, límites y reversión](mejoras-memoria.md). Las evidencias históricas de este documento mantienen su fecha y alcance.
