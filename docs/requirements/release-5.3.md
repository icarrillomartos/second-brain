# Contrato acumulativo 5.3: Mac, Windows y entrada desde el chat

La versión 5.3 publicada mantiene los requisitos SB-01–SB-27, DOC-01–DOC-07, C1–C22, SEM-01–SEM-05 y AG-01–AG-05. Las ampliaciones siguientes son acumulativas. Una comprobación de código, una conversación nativa y una prueba física/humana tienen alcances distintos. No se convierten unas en otras ni se dan por superados los aplazamientos anteriores.

## Cambio de recorrido autorizado

El recorrido vigente acordado es **URL → agente → MCP** en Mac y Windows. La app y el DMG históricos de 5.0–5.2 se conservan como historia, sin ofrecérselos como entrada actual a una persona nueva. Este cambio de medio conserva las funciones del instalador: identificar una instancia nueva/existente, preservar memoria y personalizaciones, configurar clientes y permisos comprensibles, preparar todos los componentes, verificar identidad, ofrecer bienvenida solo cuando corresponde y permitir recuperación/reversión.

La prueba GUI de AG-05 de 5.2 terminó sin completar el selector de carpeta. Sigue **implementada, no verificada**. No se acredita esa interfaz por haber probado una URL. `status.json` conserva el resultado original y `historical_acceptance`; `current_acceptance`, con perfil `url_agent_mcp_5.3`, evalúa por separado la aceptación vigente de AG-05. El gate 5.3 exige el resultado vigente y el historial, además de todas las filas acumulativas.

C21 también conserva su resultado histórico: asistente y perfiles implementados, recorrido GUI real sin verificar. La equivalencia vigente se acredita mediante P53-01 y AG-05 actual: configuración por bloques comprensible desde el chat, preservación/recuperación, elección de clientes, permisos y bienvenida. No se declara acreditada la antigua interfaz, OAuth o TCC que no se hayan observado.

## Aceptación vigente de AG-05

Desde el paquete servido por la URL de release, con datos ficticios y clientes autorizados:

1. Instalar o actualizar de forma idempotente: conservar identidad, memoria, originales, configuración ajena y selecciones previas de Codex/Claude. Añadir Antigravity con el registro del producto por UUID y la comprobación de identidad antes de escribir.
2. Completar runtime, memoria SQLite, dependencias, modelo semántico e índice sin pendientes; en Windows, extracción local de PDF/imagen/audio. Una instalación del programa o un handshake stdio no bastan.
3. En los clientes reales seleccionados, observar herramientas cargadas y `doctor` con UUID/raíz esperados; realizar lectura y escritura ficticias. Documentar los permisos y la recarga/reinicio que realmente requiera ese cliente.
4. Ensayar inicio, continuación, reapertura y salida del recorrido vigente; distinguir bienvenida nueva de continuación de una memoria existente. Repetir registro/configuración y comprobar que el estado sigue siendo el mismo.
5. Probar retirada/reversión de lo gestionado sin borrar memoria ni otros plugins. Registrar sistema, versión de cliente, paquete/commit/huellas y límites. No afirmar que otra aplicación o versión también pasó.

Los perfiles son configuraciones del cliente; la carga y los permisos efectivos necesitan observación nativa. El registro personal Antigravity es accesible en otros proyectos: la selección explícita de la instancia sigue siendo necesaria y no es una frontera de seguridad frente al host.

## Ampliaciones obligatorias

| ID | Requisito | Evidencia necesaria y límites |
|---|---|---|
| P53-01 | Instalación completa por URL en Mac y Windows x64, nueva/existente, repetible y reversible. | Paquete y manifiesto por HTTP con versión/commit/huellas; runtime/modelo/índice/memoria; configuración de clientes, identidad y recuperación de fallo. Separar CI de escritorio nativo y mantener pendientes de persona nueva. Incluye las garantías vigentes equivalentes de AG-05/C21. |
| P53-02 | Memoria, semántica y medios locales Windows sin perder Mac. | Runners reales de ambos sistemas: instalación portable, SQLite/bloqueos/escritura durable, embeddings reales y paráfrasis sin coincidencia textual; OCR imagen/PDF y audio Windows; original exacto y fallo de extracción declarado. No certifica Windows ARM, todas las políticas corporativas, calidad universal del OCR/voz ni apps de chat. |
| P53-03 | Actualización y paridad respecto de 5.1, incluidas las optimizaciones de memoria. | Baseline y regresión acumulativa; fixture 5.1 actualizada sin cambiar identidad/originales/eventos ni perder recibos/capacidades; reconstrucción de derivados compatible, benchmark real comparable, paginación/contradicciones/citas/fallback. No usar la memoria personal para demostrarlo. |
| P53-04 | Tres clientes sobre una instancia y concurrencia/continuidad sin pérdida. | Integración reproducible de tres procesos MCP y dos dispositivos ficticios: escrituras simultáneas, parada/reinicio, cola automática, remoto indisponible, ramas conservadas/reconciliadas, originales por hash, integridad y convergencia. Además, Codex/Claude Code/Antigravity nativos con identidad común, recuperación fría/corrección/historial/recibo y estado compartido. El harness no sustituye esas conversaciones, Dropbox real ni SB-25 físico. |
| P53-05 | Documentación, paquete y entrada pública coherentes con el producto vigente. | Guías Mac/Windows y diferencias de clientes; entrada canónica y todos sus recursos en una copia de staging comprobable antes de publicar, versiones/huellas exactas, instrucciones recuperables, límites y resultados fechados. La comprobación de las URLs públicas desde otro equipo corresponde al cierre posterior SB-27. Revisión por persona nueva sigue identificada aparte; no convertir enlaces existentes en comprensión acreditada. |

## Evidencia disponible y lo que queda

El [harness de tres procesos](../../scripts/check-three-client-continuity.py) prueba transporte MCP real, dos bases con dispositivos distintos y una identidad, Git local aislado y un almacén compartido. Usa el modelo local preparado expresamente, sin enviar memoria a una API. El [resultado observado](../evidence/official-release/three-mcp-two-devices.json) conserva hashes del código ejecutado y del modelo. La indisponibilidad remota se induce moviendo solo el repositorio bare de ensayo; el original ausente se restaura por bytes. No se simula una factura ni el criterio de un modelo de lenguaje.

La [actualización desde el código 5.1 real](../../scripts/check-upgrade-parity.py) construye una instancia ficticia con un snapshot mínimo por hash de la referencia histórica (sin requerir historia Git privada), detiene el proceso y ensaya 5.3 sobre una copia aislada de SQLite y originales. El [resultado](../evidence/official-release/upgrade-5.1-5.3.json) conserva 13 eventos inmutables y cinco objetos por hash, identidad/dispositivo, dos revisiones de nota, recibo y adjunto de capacidad. El índice antiguo exige preparación explícita; se usa el modelo local y vuelve a recuperarse la misma fuente por concepto. Las puertas siguen rechazando aprobación sin contexto y entrega con comprobación fallida.

El [benchmark semántico actual](../evidence/official-release/semantic-5.3.json) conserva el corpus y las huellas de fixtures: 460 entidades. En las 20 paráfrasis independientes, híbrida obtiene Recall@10 de 0,75 frente a 0,40 textual, y MRR 0,489; los 20 códigos exactos mantienen MRR 1. Son los mismos resultados de calidad que el benchmark histórico. La [atestación de ejecución](../evidence/official-release/semantic-5.3-attestation.json) fija fecha, commit y hashes del resultado, script, runtime, fixtures y modelo. Las diez preguntas sin respuesta se separan de estas métricas; las respuestas de un LLM no se han evaluado. El gate 5.3 exige este archivo actual, no se conforma con el benchmark histórico.

El [transporte GitHub real entre runners Mac/Windows/Mac](../evidence/official-release/github-roundtrip.json) acredita identidad común con dispositivos distintos, original exacto, corrección Windows visible en Mac, historial/recibos y fallo de red con avance pendiente y reintento verificado. Los originales se pasan por artefacto privado explícito, no por Dropbox. Los identificadores privados se han retirado del resumen público, conservando su procedencia y hash de forma privada. Este resultado no completa SB-25.

La [observación actual de Dropbox](../evidence/official-release/dropbox-cloud.json) comprueba un original ficticio de 132 bytes creado mediante el runtime 5.3 en una carpeta nueva del proveedor local y recuperado desde la API de la nube con el mismo SHA-256. Acredita ese trayecto Mac → Dropbox y descarga de bytes, no un segundo escritorio físico ni primer uso por una persona nueva. SB-25 conserva su porción física pendiente.

El [payload de licencias](../evidence/official-release/source-package-licenses.json) comprueba que el ZIP incluye el árbol de avisos y el inventario que enlaza su documentación, resuelve todas sus referencias y reproduce exactamente los mismos bytes. El paquete de distribución final se reconstruye desde el commit final antes de acreditarlo.

Las pruebas nativas deben añadir trazas de las llamadas efectivas, no solo el texto final del agente. La propuesta integral (SB-26) incluye antecedentes no nombrados, laguna resuelta o declarada, acuerdo, autocorrección antes de mostrar, aprendizaje con excepción y retoma. La selección efectiva de modelos (SB-17/18) requiere canales/modelos observados y consumo desconocido cuando no haya telemetría; no se reutiliza un catálogo/precio antiguo como si fuera actual.

SB-25 conserva el ensayo pendiente de dos dispositivos físicos y Dropbox real. Dos directorios en un Mac, dos runners o una carpeta compartida no lo superan. SB-02, SB-05, SB-26, DOC-01 y DOC-02 mantienen sus porciones humanas/nativas pendientes o aplazadas mientras no haya evidencia específica. Los aplazamientos históricos no son pruebas aprobadas.

## Cierre

La barrera de publicación no se pasa regenerando hashes. Primero se conservan pruebas y resultados sobre los bytes finales, con revisión y límites; después se actualizan estado/manifiesto y se ejecuta el gate. SB-27 se completa verificando las refs, la web y las descargas efectivamente publicadas. Una release oficial no acredita escenarios que figuren pendientes.

## Publicación observada

SB-27 está verificado mediante la [evidencia pública posterior a la publicación](../evidence/official-release/publication-5.3.md): repositorio público, tag y release 5.3.0, descargas anónimas con hash exacto, web completa e instalación nueva desde HTTPS. El tag y el paquete permanecen en `bb61383f17172dac9a358a84280e4e183ca0d796`; el cierre documental posterior no los reconstruye ni desplaza. Los aplazamientos humanos y físicos conservan su estado.
