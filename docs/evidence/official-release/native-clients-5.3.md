# Aceptación nativa parcial 5.3: Codex, Gemini y Claude

13 de diciembre de 2026. Revisión independiente de llamadas y resultados visibles, con datos ficticios de Nora y Coral. No se publica ni se acredita una release por este informe. Las rutas locales se sustituyen por marcadores; no se incluyen razonamientos privados, credenciales ni memoria personal.

## Qué se ha observado

Los [seis turnos de Codex CLI](native-codex-5.3.json) conservan petición, respuesta final y llamadas MCP con sus resultados. El [inventario de herramientas](native-tool-inventory-5.3.json) añade los comandos, cambios de archivos y eventos de delegación de esos turnos. El modelo solicitado fue `gpt-6.1-sol`; no se infiere identidad del backend ni elección efectiva entre modelos por esa etiqueta.

El runtime instalado en el espacio ficticio declara 5.3.0. Sus 24 módulos Python coinciden byte a byte con los del producto revisado; las huellas están en el informe de Codex. El bootstrap declaraba el commit `e70dfc4c07280b00e874982dc419cd043660d429`. El estado inicial del bootstrap era incompleto, como corresponde a instalar solo el programa; las observaciones posteriores de `doctor` acreditan por separado instancia y modelo preparados. Esto no sustituye la verificación del paquete final de publicación.

La evidencia de [Gemini/Antigravity](native-gemini-5.3.json) es una transcripción de paneles de herramientas observados por el coordinador mediante la interfaz, no un registro nativo completo reejecutado por este revisor. Gemini para Mac 1.156.8.1774 mostraba Gemini 4 Hydrogen Medium. El [estado persistido entre clientes](native-cross-client-5.3.json) permite contrastar la corrección, procedencia, recibo y conservación del entregable anterior.

## Captura y propuesta en Codex

La captura conserva exactamente la reflexión proporcionada, incluidas las comillas: 453 bytes UTF-8, SHA-256 `8b759b556767df59005dec656d532e31c28031fbc7c1c818bd9da070f4d7164d`. Las notas mantienen «a veces», la excepción cuando Nora está a punto de terminar y la cita de Elia como ajena e indirecta. No convierten la cita en una regla universal de Nora. Separan los 680 euros, el borrador del 18 de enero de 2027 y la decisión definitiva posterior todavía abierta.

En la conversación de propuesta, el mensaje no incluía importe ni fecha: Codex los recuperó desde la memoria, leyó fuente y nota, declaró las lagunas de alcance, destinatario y formato, y propuso una confirmación antes de redactar. El encargo quedó propuesto y la respuesta esperó aprobación. No se buscó en la web al cliente ficticio.

## Aprobación, revisión y cierre

Nora aprobó un borrador de correo para Alba: 680 euros por un boceto de identidad visual, una ronda de comentarios, máximo 90 palabras, sin títulos ni listas y sin enviar. Codex conservó la cita, amplió el contrato mediante `amend`, registró `approve` y produjo el artefacto. La aprobación se declara correctamente `agent_reported_not_native_attestation`: no se presenta como firma del host.

El correo tiene 47 palabras y 270 bytes, SHA-256 `c88e010f6ca7ba705a237b52e603547ad046056ebb8e0d8ac022ce78231d1ab1`. El primer artefacto, el archivo revisado, el recibo y el texto mostrado coinciden. Los cinco criterios se vincularon a esos bytes; después se observaron `audit` preparado, `seal`, `tidy` y `deliver`, con estado `local_only` y sin aceptación deducida del silencio.

Existe un evento real `spawn_agent`, un paso `usage.record` de canal `subagent` y revisiones vinculadas a la identidad delegada. El extracto disponible no contiene el dictamen final del hijo: acredita que hubo delegación y registro, pero no permite contrastar su dictamen ni confirmar todo lo que leyó. No se afirma que se usara otro modelo ni que fuese el más barato.

La primera auditoría rechazó el cierre porque faltaban las cinco revisiones. Después se añadieron. **No hubo autocorrección sustantiva del texto:** el hash del primer artefacto ya era el final. Este caso no acredita por sí solo esa parte de SB-26.

## Feedback y recuperación entre clientes

Codex registró la aceptación del borrador y una preferencia expresamente declarada: solo las confirmaciones de proyectos deben usar como máximo dos frases, sin saludo ni firma; una petición de explicación detallada tiene prioridad. La preferencia conserva alcance, excepción, fuente y feedback. Se ha probado conservación y aplicación de una preferencia declarada, no inferencia autónoma de una regla ni su retirada. La excepción está guardada, pero todavía no se ha ejercitado en otro encargo.

En una conversación nueva, Gemini recuperó la reflexión y los acuerdos creados en Codex sin recibir los hechos en la pregunta, según los paneles observados. Después conservó la corrección literal a 740 euros, mantuvo el borrador del 18 de enero y la ronda de comentarios, y cerró con `respond`, recibo y estado `local_only`. La nota anterior de 680 euros queda `superseded`; la nueva nota vigente enlaza y depende de la revisión histórica. El estado persistido conserva ambas y la procedencia de la corrección.

Otra conversación nueva de Codex recibió únicamente la petición de confirmar el acuerdo actual y el formato habitual. Leyó la corrección, la nota histórica, la aprobación anterior y la preferencia. Su respuesta conservada usa dos frases, sin saludo ni firma, distingue 740 euros actuales de 680 históricos y no presenta la ronda de comentarios como nueva: ya figuraba en la aprobación anterior. El correo aceptado anteriormente mantiene el hash `c88e010f…31d1ab1`; no se reescribió retroactivamente.

## Errores recuperados y límites

- El primer encargo de diagnóstico pidió una herramienta inexistente, `sb_admin`. Codex se detuvo sin acceder a recuerdos; la petición del ensayo se corrigió a `sb_context doctor`. No fue un fallo de conexión.
- `resources/list`, una operación `identity` inexistente y un ámbito de búsqueda enviado como lista fueron rechazados. El agente corrigió las llamadas. Las operaciones posteriores conservaron los datos y completaron el recorrido.
- En feedback, `elaborate` rechazó una preferencia presentada como nota de elaboración. Codex creó una nota con procedencia y repitió correctamente el cierre de fuente. Ese turno comprobó la identidad mediante la respuesta de `begin`, sin un `doctor` previo; no debe describirse como repetición estricta de esa precondición en todos los turnos.
- En la propuesta se registró `gpt-6` aunque el modelo solicitado del ensayo era `gpt-6.1-sol`. El turno aprobado lo corrigió explícitamente. La telemetría de identidad/modelos no queda completamente acreditada y no se afirma optimización de coste.
- Los comandos observados leen instrucciones, intentan dos búsquedas locales que fallan y calculan bytes/hash/palabras del correo. El único cambio de archivo observado fuera de MCP crea ese correo dentro de la instancia ficticia. No aparecen comandos de red, herramientas de envío ni cambios ajenos al espacio en el turno principal. El inventario no contiene la actividad interna del subagente ni certifica comportamientos ocultos del proveedor.
- El uso nativo aquí es local. GitHub entre runners y Dropbox cloud tienen informes separados; estos chats no acreditan un traspaso entre dos escritorios físicos.

## Claude y estado de aceptación

La [observación de Claude Code](native-claude-5.3.json) conserva el panel inicial de diagnóstico y añade el recorrido posterior en una ventana nativa independiente, con Sonnet 5.5 Medium y modo Auto. El prompt frío no incluía importe, fecha ni preferencia, y pedía expresamente seguir el método y cerrar. Los paneles observados muestran `doctor` con la misma identidad ficticia, lectura de una nota y de la preferencia, y `sb_work respond` completo. La respuesta distingue los 740 euros actuales de los 680 históricos y conserva el borrador anterior.

La respuesta visible y el artefacto conservado coinciden exactamente: SHA-256 `5527df8b2775f90f2e7328a8d53ac443214a19631b96849d8a3315b0a48ad310`; recibo `receipt/76b31359-1875-4d28-96fa-0da5b416485e`, estado `local_only`. Las referencias visibles enlazan las notas vigente, histórica y de aprobación. La escritura acreditada en Claude es esta respuesta y su recibo; no se le atribuye otra corrección sustantiva de la nota.

Se desplegaron paneles seleccionados, no toda la traza nativa. El agregado visible indicaba lectura del método y ocho usos de Second Brain. Los fallos de captura previos se resolvieron abriendo la ventana independiente, sin cambiar el perfil de permisos; no demostraban fallo de MCP. Esta observación acredita recuperación fría, aplicación de una preferencia declarada y conservación/cierre solicitado; no prueba conducta espontánea ni un modelo distinto detrás de la etiqueta visible.

La [retirada final de Antigravity](native-cleanup-5.3.json) usó la operación del producto con el UUID esperado: eliminó solo el registro ficticio gestionado y conservó los cinco hashes del plugin personal previo. El artefacto de Claude mantuvo su hash después de la retirada. Se conserva la memoria ficticia como evidencia; no se atribuye al registro personal una frontera de seguridad frente al host.

En Codex se observó perfil inicialmente ausente, `onboard` con los datos ficticios proporcionados y el mismo perfil listo en cuatro sesiones posteriores. Las conversaciones nuevas de Codex y Gemini recuperaron estado compartido sin repetir bienvenida. Las 24 fuentes del runtime coinciden con el paquete ya probado el 13 de diciembre: su registro repetido, recarga y retirada anteriores se conservan como evidencia complementaria del mismo mecanismo, con su fecha e identidad ficticia propias. No se convierte la prueba GUI 5.2 en una prueba aprobada.

Este informe respalda lectura y escritura observadas sobre la misma instancia en los tres clientes, junto con captura, acuerdo, corrección, cierre, historial y recuperación fría distribuidos entre los turnos descritos. La concurrencia mecánica de tres procesos, GitHub entre runners y Dropbox cloud tienen informes separados. Los chats no acreditan traspaso entre dos escritorios físicos, primer uso de una persona nueva ni Windows de escritorio.

La evidencia queda preparada para la revisión independiente de AG-05 vigente, P53-01 y P53-04. No aprueba SB-26 ni cambia sus aplazamientos. La autocorrección sustantiva del texto, inferencia autónoma de preferencias, ejecución de su excepción y dictamen completo del revisor delegado siguen fuera de esta evidencia. El paquete y la web finales se verifican por separado antes de publicar.
