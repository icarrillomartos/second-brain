# Windows: Second Brain 5.4.1

El recorrido previsto es el mismo que en Mac: copiar la petición de la web, pegarla en un cliente con herramientas locales y seguir la conversación. La implementación Windows usa procesos nativos; no necesita WSL. El workflow de release debe ejecutar las comprobaciones finales de plataforma de 5.4.1 sobre el tag exacto. Las pruebas automatizadas no verifican por sí solas un cliente de escritorio nativo, permisos del sistema ni una instalación completa; consulta el historial de [evidencia de 5.4.0](evidence/next54/README.md) y el [estado de 5.4.1](evidence/next541/README.md).

## Qué prepara el agente

1. Comprueba Windows x64 y Python 3.12 de 64 bits. Si falta Python, acompaña su instalación oficial sin cambiar permisos ni aceptar diálogos por la persona. Usa rutas permanentes separadas para programa, memoria y originales; evita una ruta larga para el programa.
2. Comprueba si hay una instancia existente y acuerda clientes, carpetas y sincronización. Una aprobación del conjunto cubre programa, SQLite, búsqueda semántica, modelo multilingüe, índice y, en Windows, OCR y voz local. No pregunta si quiere omitir partes obligatorias.
3. Descarga el paquete y verifica tamaño, SHA-256 y commit. El [bootstrap](../installer/bootstrap.py) crea un entorno permanente; instala dependencias y prepara Whisper small. El agente inicializa una instancia nueva o conserva la existente según el modo, configura los clientes y prepara el modelo semántico y el índice.
4. Comprueba `doctor`, identidad, modelo preparado, índice sin pendientes y captura/recuperación. En cada cliente confirma que MCP apunta a la instancia correcta. Solo entonces declara la instalación completa. El [verificador stdio](../installer/verify.py) no sustituye esta comprobación del cliente.

El bootstrap deja expresamente `installation_status: incomplete`: instalar el programa no crea por sí solo la memoria ni termina el modelo semántico. La guía del agente completa esas fases. Un fallo de descarga se registra y se puede reanudar conservando lo existente; no se sustituye por búsqueda textual presentada como instalación completa.

## Componentes y diferencias con Mac

| Componente | Windows | Mac |
|---|---|---|
| Memoria | SQLite local, eventos y originales con el mismo formato | Mismo formato |
| Búsqueda por significado | FastEmbed y MiniLM multilingüe ONNX, CPU local | Mismo motor/modelo |
| Bloqueo entre procesos | `msvcrt.locking`, liberado al cerrar el descriptor | `flock` |
| Escritura duradera | Archivo sincronizado y `MoveFileExW` con write-through | Reemplazo y sincronización del directorio |
| PDF e imágenes | PDFium y RapidOCR; OCR local de páginas escaneadas | Se conserva el extractor Apple |
| Audio | faster-whisper, Whisper small, CPU int8; modelo preparado al instalar | Se conserva el extractor Apple |
| Configuración MCP | Python dentro de `venv/Scripts`, argumentos separados, UTF-8 | Python dentro de `venv/bin` |

La extracción de imagen reconoce texto; no interpreta escenas. El OCR y la transcripción son automáticos y revisables. Un PDF ilegible, audio silencioso, documento excesivo o tiempo agotado conserva el original pendiente, nunca se marca como leído. No hay un límite universal de captura de 256 MB: el almacenamiento del original sigue `resources.max_bytes` de la instancia. Para HTML, la extracción local admite hasta 256.000.000 bytes de entrada y hasta 6.000.000 bytes de texto visible. El extractor de PDF, imagen y audio tiene una espera máxima de 100 segundos; el lector PDF acota 500 páginas. Si se supera un límite, el original se conserva y la extracción queda pendiente. Los documentos extensos pueden necesitar división. No se envían documentos a servicios externos para extraerlos.

La descarga de bibliotecas y modelos usa sus distribuidores públicos. La búsqueda y la extracción posteriores utilizan archivos locales. El cliente de IA conserva su propio funcionamiento y condiciones.

## Actualización y continuidad

No se reinicia el perfil ni se crea otra identidad al actualizar. Con escrituras detenidas, se conserva una copia comprobada de instancia, originales y configuración, y se ensaya el runtime nuevo sobre una copia aislada antes de apuntar los clientes a él. El formato de eventos sigue siendo el mismo. Los índices son derivados y se pueden reconstruir; si cambia su firma/pipeline, se vuelve a preparar el modelo desde una copia local válida y se indexa hasta terminar, sin descargar silenciosamente ni reutilizar un índice incompatible.

Los saltos de línea CRLF de Windows se normalizan al interpretar el frontmatter de una migración 4.3.1; los bytes del original se conservan. La migración solo admite los formatos y pares de versiones declarados en el manifiesto. Git y carpeta se comprueban con repositorios de prueba; el inicio de sesión y la sincronización real de Dropbox se verifican en el equipo de destino.

## Cómo se valida

El flujo [Windows and Mac portability](../.github/workflows/windows.yml) ejecuta en runners reales de ambos sistemas:

- Instalación desde un ZIP servido por URL en un runtime y una instancia nuevos, con espacios y caracteres acentuados en las rutas.
- Creación de SQLite; descarga y preparación real del modelo de embeddings; índice vacío y con contenido; consulta semántica que no encuentra resultado por coincidencia literal.
- Configuración repetida de los tres clientes y ejercicio real del protocolo MCP stdio.
- OCR sobre una imagen y un PDF escaneado ficticios; voz sintetizada y transcrita en Windows; captura de esos archivos mediante el runtime instalado.
- Suite de regresión: memoria, revisiones, concurrencia, migración, sincronización, configuración y límites; pruebas semánticas con el modelo preparado.

Los artefactos conservan sistema, versión, commit, resultado, dependencias y logs. Las pruebas usan datos ficticios. El estado de una ejecución se consulta en CI: la existencia de este documento no afirma que haya pasado.

Pendiente fuera de CI: recorrido de una persona en Windows 11 de escritorio, permisos y descubrimiento de MCP en cada aplicación, inicio de sesión y sincronización real entre equipos. El runner Windows es Windows Server; no certifica por sí solo todos los entornos Windows 10/11, ARM, políticas corporativas, GPU ni versiones de clientes. El ejecutor opcional Codex CLI depende de que haya un binario nativo y una sesión autorizada; no se acredita un uso pagado por una prueba de procesos.
