# Mejoras de memoria y recuperación

Implementación de la versión 5.3, preparada para publicación en diciembre de 2026 y coordinada con la adaptación Windows. No cambia originales, eventos ni identidades. La búsqueda y las cachés funcionan localmente; no envían memoria a una API de embeddings.

## Cálculo y reutilización

La similitud usa bloques NumPy sobre los mismos vectores float32 almacenados, con cálculo float64. Comparaciones cuyos intervalos de error se solapan vuelven a la suma escalar original: se preserva el orden y el primer pasaje en los empates. No se usa un índice aproximado ni reducción de dimensionalidad. Sin NumPy se utiliza la vía escalar.

Los embeddings se reutilizan por texto exacto, generación y firma del pipeline: archivos del modelo, segmentación, normalización, pooling y versiones del codificador. Cada fuente conserva su identidad, autor y localización. `processed_chunks` cuenta trabajo total, `encoded_chunks` entradas realmente codificadas y `cache_hits` reutilizaciones; `max_chunks` limita el trabajo aunque haya aciertos. La caché se valida por checksum, dimensiones y norma; una entrada dañada se recalcula. Se limita a 64 MiB de vector+texto y 50.000 entradas al finalizar cada lote, con crecimiento transitorio acotado por el tamaño de ese lote. Las firmas antiguas se retiran al promover una generación.

Una configuración semántica antigua sin firma, o un cambio de bibliotecas, devuelve `needs_prepare`. Durante una actualización se debe ejecutar `semantic_prepare` con la copia local verificada del modelo y completar `semantic_index` hasta cero pendientes. No hace falta descargar de nuevo si esa copia existe. La consulta no mezcla vectores incompatibles ni descarga; explica el fallo y puede recurrir al texto. El runtime anterior y los datos se conservan hasta validar la actualización.

La extracción UTF-8/HTML también tiene una caché derivada por hash del original, MIME y versión del parser. Se limita a 128 entradas/32 MB. Los extractores externos de PDF, imagen y audio no se cachean sin una firma fiable de su pipeline. Un archivo idéntico puede producir una nueva fuente con procedencia distinta: solo se reutiliza el cálculo.

## Contexto y políticas

`search` materializa eventos solo para la página solicitada. La orientación usa las proyecciones de temas y ámbitos, sin cargar todos los cuerpos. Se comprueba que las revisiones y el índice no hayan cambiado durante la recuperación.

`context_mode="compact"` es el valor predeterminado. Cuando dos tarjetas repiten exactamente un fragmento, la segunda conserva sus metadatos y usa `excerpt_ref` hacia una tarjeta anterior de esa misma página. No se eliminan fuentes, contradicciones, correcciones ni textos solo parecidos. `context_mode="full"` recupera la presentación anterior. `context_chars_saved` mide caracteres de tarjetas, **no tokens ni coste facturado**.

`ranking_policy="balanced"` conserva la fusión anterior. `adaptive` es una opción explícita para priorizar códigos alfanuméricos con separadores, como `ZXQ-1234`; exige coincidencia delimitada, respeta elegibilidad y prioridad de ámbito y no aprende pesos sin evaluación. Las consultas conceptuales mantienen la combinación anterior. Cambiar política o modo de contexto invalida la paginación híbrida anterior.

## Calidad, citas y ausencia de respuesta

Cada captura conserva señales observables de extracción: texto vacío, caracteres de reemplazo, controles inusuales, extracción parcial y escasez de texto en documentos. No se deduce que una fórmula o tabla se haya leído bien porque no haya avisos. `assess(entity, revision?)` permite revisar fuentes/notas anteriores sin modificarlas. Los avisos son orientativos, no una calificación de verdad.

`note` acepta opcionalmente `claims`, una lista de objetos con `text`, `entity`, `revision`, `quote`, `field` (`text` o `body`) y `offset`. Las citas deben coincidir literalmente en una de sus referencias de procedencia; una cita errónea se rechaza antes de guardar. Además, una nota nueva `category="quote"` solo se guarda cuando su `body` entero aparece en `text` de una fuente `source` citada en `provenance`; el offset del cuerpo se infiere y no es un campo obligatorio. Un claim válido sobre otro pasaje no valida el cuerpo ni autentica a su autor. Para paráfrasis o texto mixto, usa `category="synthesis"` y `author="assistant"`. Una nota histórica puede leerse/exportarse y resolverse sin cambios si se selecciona una rama idéntica, con aviso; no se certifica retroactivamente ni sirve por sí sola como fuente literal para otra cita. `evidence(claims)` realiza la comprobación de anclajes y señala apoyos desactualizados. Estas operaciones no convierten una tarjeta en lectura completa ni una fuente externa en postura del usuario.

La búsqueda informa `evidence.state`: `no_candidates` o `candidates_unverified`. Siempre mantiene `answer_verified=false` y `confidence=null`. El agente debe leer la evidencia y reconocer una laguna cuando no encuentre apoyo. No se añade un umbral de similitud arbitrario ni un clasificador entrenado con datos insuficientes.

## Evaluación y reversión

El [benchmark semántico](../scripts/benchmark-semantic.py) incluye las diez preguntas sin respuesta del conjunto reservado. Las separa de Recall/MRR/nDCG, conserva grupos por documento y no interpreta vecinos como respuestas inventadas. `--answers` admite un ensayo de respuestas conservado y revisado externamente, con abstención, apoyo y tokens observados; sin él la evaluación de respuestas indica `not_run`. No se fabrican respuestas ni facturación.

Reversión mediante MCP: `semantic_configure(enabled=true, scoring="scalar", cache_enabled=false)`, `search(context_mode="full", ranking_policy="balanced")` y `extraction_configure(enabled=false, clear=true)`. `semantic_rebuild` elimina exclusivamente derivados semánticos y permite reconstruirlos. Las nuevas columnas de payload son aditivas; una vuelta al runtime anterior conserva los eventos, aunque no use las funciones nuevas. No reemplazar bases de datos por copias antiguas para revertir el cálculo.

Las pruebas nuevas cubren matrices/empates, caché/revisiones/corrupción/límites, paginación y cambios concurrentes, texto repetido frente a contradicciones, citas/autoría e interpretación de métricas. Los resultados con modelo real y la ejecución Windows se conservan por separado; una prueba automática no acredita el recorrido visual de un cliente.
