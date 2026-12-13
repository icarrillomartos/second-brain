# Recorridos nativos de escritorio

Actualizado el 7 de noviembre de 2026. Los resultados siguientes separan apertura y configuración, conducta observada y calidad del contenido. Una llamada al runtime sin errores no acredita una buena respuesta. Los fallos se conservan junto a las regresiones; no se sustituyen por el resultado que habría sido deseable.

6 de noviembre de 2026. Instancia sintética creada con el instalador y recuperada con ayuda del usuario al confirmar el selector de carpeta. La apertura corregida usa la ruta oficial de Claude Code, conserva el permiso de carpeta del host y prepara un saludo sin enviarlo. El usuario ayudó a enviar la reflexión ficticia de Ana porque la herramienta de control no activaba el envío.

La [traza nativa](native-claude-desktop-01.json) corresponde al cliente 2.1.317 y registra `claude-fable-5-1`; la interfaz mostraba Fable 5.1 High. No se presenta ese dato como selección del modelo más capaz disponible ni como observación del backend interno. El diagnóstico separado de la CLI 2.1.318 sin sesión iniciada no describe el estado de Desktop, que sí estaba autenticado.

El agente incorporó un original, cuatro notas enlazadas, un perfil y una entrega, mediante 13 llamadas al runtime. Se observaron tres errores y recuperación posterior:

1. Interpretó `expected` como expectativas del usuario. El campo era la revisión de escritura. El esquema ahora explica y valida SHA-256 o `null`, y `begin` devuelve la revisión del perfil.
2. Como consecuencia del primer fallo, intentó recuperar un perfil todavía inexistente. No hubo sobrescritura de otro perfil.
3. El cierre rechazó una referencia a la fuente porque la elaboración había añadido enlaces, aunque el contenido leído no había cambiado. La comprobación compartida ahora distingue ese cambio administrativo de uno de original, texto, extracción, autoría o alcance. Las referencias siguen señalando exactamente la revisión leída.

La separación entre experiencia de Ana y cita ajena fue correcta en este caso. Hubo dos limitaciones adicionales: la nota convirtió la duda abierta en un supuesto deseo de no elaborar aún una síntesis, y el artefacto guardado era un resumen técnico distinto de la respuesta final. Se han aclarado las instrucciones: el agente puede proponer una síntesis con autoría propia, y `respond` debe recibir el texto que va a entregar. La herramienta ahora devuelve `response_text` desde el objeto conservado. Estas correcciones de código/instrucciones no acreditan por sí solas que el siguiente modelo las siga.

El registro se extrae únicamente del chat de prueba. El colector elimina razonamiento interno, cuerpos de peticiones de API y contenido de otros chats; deduplica llamadas por su ID, porque Desktop repetía registros. Los campos de consumo se conservan por mensaje sin convertirlos en factura ni mezclarlos con la convención de otro proveedor.

La prueba no acredita todavía un Mac limpio, un flujo sin ayuda del evaluador, la paridad integral con Codex ni el aprendizaje sucesivo en Claude. Los fallos intermitentes de captura/control de la interfaz se registran aparte; no se confunden con un bloqueo o pérdida de datos del producto.

## Segunda instancia: regresión

La [segunda traza](native-claude-desktop-02.json) procede de una instancia distinta creada desde el asistente corregido. Registra 11 llamadas (una de bienvenida y diez de incorporación), sin errores. El cuerpo conservado coincide literalmente con el cuerpo mostrado; el agente añadió después un enlace a su ubicación verificada. La recapitulación adicional de la interfaz de Claude no pertenece a ese artefacto. El perfil se creó sin confundir `expected` con expectativas y elaborar la fuente ya no invalidó su apoyo.

Hay una hipótesis identificada como `assistant`, `hypothesis`, `needs_review`, separada de la cita de un autor no identificado. Sin embargo, la revisión semántica detectó atribuciones demasiado fuertes en dos notas: «Ana distingue» describe una distinción inferida por el agente; «no a la idea completa» afirma una aceptación que Ana no expresó. Además, se conservó un fragmento de la reflexión, cambiando su primera minúscula a mayúscula: los bytes recibidos por el runtime se conservaron, pero no son una copia literal del fragmento humano. El mensaje de éxito exageró esa fidelidad.

Por eso, en ese punto SB-07 seguía pendiente, pese a la mejora mecánica. Se reforzó el método con la separación de inferencias dentro de cada nota y la copia literal del mensaje o fragmento. Una instrucción no equivale a una captura nativa certificada; el runtime declara el texto conversacional como `conversation:agent-reported`. La regresión Claude04 descrita más abajo contrasta también los bytes y los cuantificadores, no solo categorías y hashes.

## Consulta breve en la misma conversación

La [tercera traza](native-claude-desktop-03-brief.json) añade una petición de dos frases. Claude utilizó `respond` una sola vez, sin plan ni aprobación adicional, conservando exactamente esas dos frases. Después añadió una frase de explicación y el enlace al archivo. Ese añadido es innecesario para la petición y se mantiene como observación de UX; no se contabiliza como dos frases literales en toda la burbuja del cliente. No hubo efectos externos ni se confundió la hipótesis anterior del asistente con una conclusión confirmada de Ana.

## Regresión de copia y atribución: Claude04

La [cuarta traza](native-claude-desktop-04-fidelity.json) corresponde a otra conversación de la misma instancia. Conserva exactamente el fragmento tras «Guarda esta reflexión:», incluida su minúscula inicial. Registra por separado experiencia, cita del compañero, desacuerdo con el absoluto, pregunta abierta e hipótesis del agente. No adjudica la regla de quince minutos a Ana. La hipótesis enlaza con su reflexión anterior y permanece atribuida al sistema. El cuerpo final coincide con el conservado; añade una nota de estado local.

Hubo un error recuperado: Claude pasó `mode=quick` a `respond`. El runtime nuevo admite ese parámetro redundante únicamente con valor `quick`, conserva la idempotencia y sigue rechazando convertir un encargo sustancial en consulta. La corrección tiene prueba específica; esta traza precede a ese cambio. La accesibilidad cortaba visualmente un párrafo; la captura de pantalla y el log completo confirmaron que el resultado no estaba truncado.

## Propuesta antes de redactar: Claude05

La [quinta traza](native-claude-desktop-05-proposal.json) añade a esa misma conversación la petición de dar forma a un artículo sobre motivación. El agente recupera fuente y notas, distingue la hipótesis de los dos estados de la postura del usuario, propone cinco partes y pregunta por destino y adopción de la hipótesis. Conserva un encargo sustancial propuesto, sin empezar el artículo completo.

Este archivo es acumulativo: registra 19 llamadas y dos errores, de los que ocho llamadas y un error corresponden a la propuesta nueva. Intentó `deliver` con una referencia de encargo, aunque la operación requiere un recibo; el rechazo no perdió información y después conservó el plan. La frase final «si no me dices nada» resulta ambigua respecto a la aprobación: no se produjo una ejecución sin respuesta, pero se ha aclarado la instrucción para no prometer esa conducta. El siguiente turno se completó el 7 de noviembre y se analiza a continuación.

## Claude06: fallo de fiscalización que no se oculta

La [sexta traza](native-claude-desktop-06-article.json) recibió realmente «Sí, redacta». No recibió el mensaje más detallado de 450 palabras que se había preparado en el ensayo. La evaluación se hace sobre la entrada recibida y sobre los supuestos anteriores de 600–900 palabras.

La entrega conservó su recibo y pasó diez llamadas nuevas sin errores de runtime, pero no supera la revisión semántica. Introdujo escenas y afirmaciones personales sin respaldo: que pasaba la mañana y el día sin escribir, que las dos situaciones se habían vivido varias veces o que escribir diez minutos no aportaba nada al estar agotada. El agente avisó de algunas ampliaciones al entregar y, aun así, había marcado todos los criterios como superados. Además, la extensión propuesta no se incorporó al contrato y quedó por debajo de lo esperado. Una advertencia posterior no vuelve fiel una afirmación inventada.

Se reforzó el método de forma general: conservar expectativas materiales del acuerdo, revisar el contenido efectivo, mantener cuantificadores y corregir atribuciones sin apoyo antes de pasar un criterio. El código sigue certificando integridad, versiones y juicio registrado; no puede demostrar por sí solo que el revisor acierte. Esta instancia usaba un runtime anterior y contenía notas de pruebas previas. Por eso la regresión se repite en una instancia limpia, sin borrar el resultado fallido.

## Nueva instancia limpia del 7 de noviembre

El asistente creó `SB ensayo Claude 20261107` con runtime `bec9c9d41c598143a60abedaf56747a2ebfaf73c69c4113e65642f2c910f1e09`. Computer Use aceptó el permiso de esa carpeta de ensayo y envió la reflexión; en este recorrido no hizo falta que una persona pegase los mensajes. La [séptima traza](native-claude-desktop-07-fresh-proposal.json) es una captura intermedia de la incorporación y la propuesta, no una entrega de artículo terminada.

También se verificó el [panel de continuidad](native-installer-continuity.json): conexión a una carpeta dedicada, recuperación en otra ubicación, misma identidad de instancia, otro identificador de dispositivo y original idéntico. Son dos carpetas del mismo Mac; no sustituye la prueba física aplazada ni acredita la nube de un proveedor externo.

### Claude08: autocorrección real y un fallo que sobrevivió

La [octava traza](native-claude-desktop-08-article.json) conserva el formulario de aclaración contestado desde Computer Use: blog personal, Markdown de unas 450 palabras, tono sencillo, duda abierta y sin publicar. No se atribuyen esas respuestas a una persona nueva ni se da por validada la fluidez del formulario: pidió cuatro decisiones y el control remoto tuvo problemas intermitentes.

El agente corrigió por iniciativa propia cuatro ampliaciones antes de conservar el artículo: una distinción convertida en certeza, una negación absoluta sobre insistir, una experiencia no aportada y una valoración personal. Los [cambios efectivos](native-claude-desktop-08-revisions.json) permiten distinguir esas correcciones de una declaración genérica de que se revisó. Las 24 llamadas acumuladas al runtime no tuvieron errores.

Sin embargo, al ampliar el texto después volvió a introducir «Ese día, escribir diez minutos sin ganas no es lo que me sirve». La fuente solo decía que parar ayudaba más. Todos los criterios quedaron marcados como superados: el caso demuestra autocorrección, pero también un falso positivo del revisor. La entrega añadió explicaciones de proceso aunque se había pedido solo el artículo. Se reforzó el método para revisar también los cambios posteriores y no transformar comparativos en negaciones absolutas; esa modificación no se presenta como garantía de fidelidad.

### Claude09: recuperación y feedback en un chat nuevo

Se abrió una conversación nueva en la misma instancia y se pidió recuperar el artículo, acortarlo y corregir el matiz sobre parar. La [captura intermedia](native-claude-desktop-09-feedback-cold.json) conserva el avance anterior al cierre; el [registro completo](native-claude-desktop-09b-feedback-complete.json) contiene 22 llamadas, sin errores de runtime. El agente recuperó la fuente, las notas, el contrato y el recibo anterior; aplicó el feedback al mismo encargo, conservó una preferencia de concisión limitada al blog y entregó otra revisión de 254 palabras según su recuento. No se le indicaron rutas, IDs ni herramientas en la petición de prueba.

La versión anterior siguió recuperable y el texto corregido ya no afirma que escribir deje de servir. La petición fue una corrección explícita: no se computa como detección espontánea de ese fallo. La nueva conversación no tenía el historial del chat anterior, por lo que sí acredita recuperación desde la instancia. Falta observar la aplicación de esa preferencia en otro tema de Claude y el comando nativo. El agente volvió a anteponer un resumen de cambios a pesar de «solo artículo»: la concisión de la comunicación final sigue siendo un fallo de UX observado.

### Corrección de la instancia anterior

La [corrección Claude06b](native-claude-desktop-06b-feedback.json) se envió a la instancia del 6 de noviembre y terminó con una nueva versión y una preferencia conservadas. No debe confundirse con la instancia limpia ni con el runtime más reciente. Quitó las escenas señaladas, pero mantuvo una generalización no aportada («cosas que me pasan, y que se repiten») y volvió a acompañar la entrega de notas pese a pedir solo el artículo. Se conserva como resultado mixto, no como regresión superada.

## Codex Desktop

El usuario abrió el proyecto generado por el instalador y envió la reflexión ficticia. Los seguimientos se enviaron al mismo chat mediante el conector de chats, con autorización expresa. Computer Use no controló la aplicación Codex. La selección solicitada fue Astra/max; no se presenta como certificación independiente del backend.

- [Incorporación](native-codex-desktop-01-capture.json): original literal, experiencias, postura y cita ajena separados.
- [Orientación](native-codex-desktop-02-orientation.json): borrador breve y reversible con hipótesis atribuida al asistente. Esa vía no equivale a iniciar una producción sustancial sin acuerdo.
- [Artículo](native-codex-desktop-03-article.json): contrato actualizado, aprobación conservada, dos borradores sucesivos y 450 palabras de cuerpo verificadas. Mantuvo la hipótesis abierta, pero añadió una duda personal no expresada («No sé explicar del todo qué ocurre durante esos diez minutos»); se registra como limitación, aunque sea menos grave que inventar una escena.
- [Corrección](native-codex-desktop-04-feedback.json): eliminó esa frase, acortó a 226 palabras y guardó una preferencia de concisión limitada al blog, sin convertir 250 palabras en norma universal. Esta preferencia era explícita; no acredita detección de un patrón implícito por sí sola.
- [Recuperación por comando](native-codex-desktop-05-command-recovery.json): la skill recuperó las dos versiones exactas y distinguió entrega de aceptación, sin publicar ni reescribir. Los [archivos y recuentos](native-codex-desktop-artifacts.json) se comprobaron por separado. El chat mantenía su historial; la recuperación sin historial se ensayó por CLI en otros casos.
- [Transferencia a otro tema](native-codex-desktop-06-transfer.json): una reflexión sobre explicar ideas en voz alta produjo un borrador breve para el blog. Recuperó y aplicó la preferencia de concisión sin que se repitiera; no convirtió el caso anterior de 250 palabras en una longitud universal. La preferencia era explícita: la inferencia a partir de correcciones sin orden de aprender se evaluó en F03–F06.
