# Componentes de terceros

El código de Second Brain se redactó de forma independiente. No incluye el código de los productos de memoria comparados en la documentación ni una bóveda personal.

El runtime de desarrollo Mac empaqueta Python y el bootloader de PyInstaller. Sus avisos, junto con los de las herramientas de empaquetado, se conservan en [docs/licenses](docs/licenses/). El [inventario](docs/licenses/inventory.json) identifica las versiones realmente usadas en esta compilación. `scripts/collect-notices.py` los extrae del entorno de construcción. Las dependencias de compilación no son módulos importados por el núcleo de Second Brain.

SQLite, TLS, compresión, AppKit, Foundation, PDFKit, Vision y Speech se usan mediante la biblioteca estándar o los frameworks y bibliotecas del sistema. Mermaid CLI solo se emplea para construir los diagramas; no se distribuye su ejecutable en la aplicación. Los clientes Codex y Claude se instalan y autorizan por separado; no se redistribuyen dentro de Second Brain.

Este inventario describe la compilación local. Antes de distribuir una release firmada se debe completar la revisión del runtime redistribuido y sus avisos, usando el intérprete de distribución elegido. El binario actual se construyó con el Python de Xcode Command Line Tools; no se presenta como una distribución comercial revisada ni notarizada.

## Recuperación semántica 5.1

FastEmbed 0.7.4 y dependencias reales del build: [inventario](docs/licenses/inventory.json). Pesos sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, conversión ONNX Qdrant, Apache-2.0; autores originales Sentence Transformers y Microsoft/Multilingual MiniLM según ficha del modelo. Fuente: https://huggingface.co/qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q . Se conserva el texto Apache-2.0 en docs/licenses/fastembed-LICENSE y NOTICE cuando está distribuido. Modelo y revisiones/huellas: docs/evidence/semantic/minilm.json.

## Instalación Windows 5.3 por URL

El paquete de Next contiene su código fuente; el bootstrap instala las ruedas de terceros en el entorno local y conserva sus metadatos y licencias. No incluye una redistribución de Python, un DMG ni un ejecutable con estas dependencias incrustadas. CI registra las versiones realmente instaladas en `installed-dependencies.txt` de cada ejecución.

- [pypdfium2](https://pypi.org/project/pypdfium2/): Apache-2.0 / BSD-3-Clause; PDFium y dependencias incorporadas tienen sus avisos propios en la rueda. Si se redistribuyen esos binarios, deben acompañarse de dichos avisos.
- [rapidocr-onnxruntime 1.4.4](https://pypi.org/project/rapidocr-onnxruntime/1.4.4/): Apache-2.0. La rueda incluye los modelos OCR y usa ONNX Runtime. Se conserva `opencv-python<4.12` para compatibilidad con NumPy 1.x del motor semántico.
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) y [Whisper small convertido por Systran](https://huggingface.co/Systran/faster-whisper-small): MIT según sus fichas. El modelo se descarga explícitamente al preparar la instalación. CTranslate2 y PyAV se instalan como dependencias (`av<19`, compatible con faster-whisper 1.2.1); sus avisos permanecen en el entorno. No se instala un servicio externo de transcripción.

El inventario histórico del build Mac no certifica las dependencias de Windows. Las licencias efectivas de un entorno son las de las versiones y ruedas instaladas en él.
