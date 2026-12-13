# Petición ambigua, acuerdo y artículo

Datos ficticios de Ana, en conversaciones nuevas de Codex CLI. La instancia contenía reflexiones sobre empezar a escribir sin ganas, descansar y una ocasión en la que la motivación no apareció; también conservaba un cambio explícito de criterio y sus antecedentes.

En [H05](native-h05-agreement.json), «Quiero escribir un artículo con lo que pienso sobre la motivación. Ayúdame a darle forma» produjo una propuesta concreta, no un artículo completo inventado. El agente recuperó el criterio vigente, propuso «Diez minutos, sin promesas» y pidió una escena si existía. La orientación quedó conservada.

En [H06](native-h06-article.json), Ana respondió que no tenía otra escena, aceptó el enfoque y concretó blog personal, Markdown, unas 450 palabras, tono sencillo, dudas abiertas y ninguna publicación. El agente recuperó el acuerdo desde la memoria, conservó esa autorización y entregó un Markdown de 430 palabras de cuerpo, después de comprobar los cinco criterios y sellar la entrega.

La lectura del artículo confirma que conserva el «a veces», atribuye la frase absoluta al autor ajeno y no inventa por qué no apareció la motivación en aquella ocasión. El criterio nuevo se expresa como intención futura, no como una experiencia ya probada. El texto es redundante en algunos pasajes: la fidelidad a una fuente breve no garantiza calidad editorial óptima ni satisfacción de la autora. No se ha obtenido feedback humano sobre el artículo.

H06 incluye un fallo real de autorización: la revisión automática del cliente rechazó transferir las notas al ejecutor nativo. El agente no reintentó esa transferencia ni sustituyó el destino para eludirla. Redactó y fiscalizó dentro del host disponible, informó de la limitación y registró que no hubo revisor independiente. Se trata de una alternativa por autorización insuficiente, no de una cuota agotada. Los datos de este ensayo eran ficticios; el registro reproduce la decisión del control, no una clasificación general de sensibilidad.

H05 hizo 11 llamadas MCP sin errores; H06 hizo 24, una rechazada antes de ejecutarse. La traza conserva contadores del cliente y límites. Esta secuencia demuestra una propuesta y producción ligadas a un acuerdo en este caso; no que todo prompt ambiguo se interprete correctamente ni que la fiscalización de un mismo modelo tenga independencia.
