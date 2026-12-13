# Instalación portable 5.3 · Mac y Windows

El commit candidato `807bb214bfcfbd5e7aa68a459dc54dd4ee21947b` supera las comprobaciones automáticas en ambos runners: **272 tests por sistema, sin omisiones**, instalación aislada, memoria SQLite, MCP, modelo local, búsqueda semántica y medios. La [evidencia estructurada](portable-platforms-5.3.json) conserva hashes de código, fixtures, flujos y artefactos.

- [CI portable Mac y Windows](https://github.com/icarrillomartos/second-brain-public/actions/runs/49056822157): ambos jobs `success`.
- [CI de runtime](https://github.com/icarrillomartos/second-brain-public/actions/runs/49056822144): 272 tests, siete omisiones de dependencias opcionales; documentación, caso y benchmark pasan. El job de aceptación se ejecuta por separado mediante `workflow_dispatch`.
- [Artefacto Mac](https://github.com/icarrillomartos/second-brain-public/actions/runs/49056822157/artifacts/16651554593) y [artefacto Windows](https://github.com/icarrillomartos/second-brain-public/actions/runs/49056822157/artifacts/16651234010): informe portable y dependencias instaladas.

El bootstrap prepara runtime, extractor y dependencias y devuelve `installation_status=incomplete`. Después el guion inicializa una instancia ficticia con originales separados, configura clientes, prepara el modelo e indexa. Ambos sistemas terminan con integridad SQLite `ok`, almacén de originales disponible y cero pendientes del índice. La paráfrasis sin coincidencia léxica recupera la fruta ficticia mediante búsqueda semántica. Los seis grupos MCP superan inicialización, captura, lectura, corrección, búsqueda y recibo.

Mac verifica OCR de imagen y PDF escaneado. Windows verifica también transcripción local Whisper y captura de imagen, PDF y audio en memoria. Los informes mantienen `native_verified=false`: la apertura de aplicaciones y la intervención de una persona se documentan en evidencias nativas separadas.

Alcance: runners de GitHub, datos ficticios y manifiesto de ensayo servido en localhost. La instalación pública por HTTPS, el onboarding humano, una bóveda personal y la continuidad entre dos dispositivos físicos con Dropbox quedan fuera de este ensayo. El paquete de distribución completo se comprueba por separado: 88 archivos, 55 avisos/licencias, manifiesto interno verificado y dos construcciones idénticas. El repositorio seguía privado en esta observación; no se crea etiqueta ni release.
