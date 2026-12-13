# Rutas de extracción comprobadas

Las comprobaciones son muestras acotadas, no un benchmark general de lectura o transcripción.

| Ruta | Resultado y límite |
|---|---|
| Texto | Incorporación nativa en Codex y Claude de una reflexión sintética; original y procedencia preservados. |
| PDF e imagen | [PDFKit/Vision y recuperación del original](pdf-image-capture.json) extrajo la frase conocida de una página y una imagen sintéticas. OCR es lectura de texto, no comprensión visual completa. |
| HTTPS | El [runtime empaquetado](iana-web-capture.json) capturó la página pública de IANA, extrajo texto y recuperó los bytes originales con la misma huella. `example.com` siguió fallando en DNS también fuera del sandbox; se conserva ese [intento fallido](public-web-capture.json). No se cambió TLS ni se sustituyó una lectura fallida por contenido inventado. |
| Audio | Una voz estándar de macOS produjo un audio sintético de 5,17 segundos. Apple Speech devolvió pendiente por falta de permiso. VoiceStudio 0.5.6, ya instalado, lo transcribió localmente con `mlx-whisper` en modo rápido, sin refinamiento ni descarga de modelos. El texto coincidió con el guion. [Integración](audio-extraction.json): original conservado, transcripción vinculada por hash, nota elaborada y recuperación idéntica del audio. |

La transcripción alternativa fue orquestada por el evaluador mediante las operaciones públicas `capture`, `extracted`, `note`, `elaborate` y `original`. Comprueba la vía de un extractor autorizado del cliente, no que cualquier usuario disponga de VoiceStudio ni que el agente haya descubierto e instalado esa dependencia por sí mismo. VoiceStudio no se incluye como requisito del paquete. El reconocimiento de Apple y el alta de extractores en un Mac limpio siguen pendientes.

Para reproducir el audio en un Mac con la voz instalada: generar un archivo AIFF con `say -v Mónica -o reflexion.aiff` y el texto conservado en el informe. Comprobar formato/duración con `afinfo`. Consultar el contrato y modelos instalados del servicio local antes de usar `/transcribe` con `mode=fast` y `refine=false`; no activar descargas ni proveedores externos por defecto. Conservar el resultado original del transcriptor y el hash del audio antes de registrarlo como extracción completa.

La repetición de OCR dentro del sandbox del evaluador devolvió un error de Vision y guardó el original como pendiente ([registro](ocr-sandbox-attempt.json)). La ejecución autorizada fuera de ese sandbox completó ambos archivos. No se cambió ningún permiso de macOS ni se presentó el intento fallido como lectura.
