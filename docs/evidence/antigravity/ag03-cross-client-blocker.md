# AG-03: intento inicial y comprobación cruzada final

El primer intento de Codex fue rechazado bajo la política de aprobación disponible (`approval never`); Claude CLI tampoco estaba instalado. No se elimina ese resultado histórico: véase [cross-client.json](cross-client.json), que registra que Iván autorizó después una única sesión CLI efímera y limitada a la instancia ficticia. No se cambió una política global ni se accedió a memoria personal.

La comprobación cruzada se completó después con Codex CLI, Claude Code de escritorio y Antigravity activo en Gemini. Véase [cross-client.json](cross-client.json), [claude-native.json](claude-native.json) y la evidencia original de [persistencia nativa](native-persistence.json): la instancia es `c77abc07-1bf7-4f2f-b2da-a4f76cefc763`; la revisión actual `fba5821a…` conserva la corrección a 1.400 euros y el historial `0730610e…` conserva los 1.250 euros; los tres clientes observaron el recibo `7ca2aad5…`. Claude se probó en su interfaz gráfica Code con servidor Second Brain 5.1.0, no en CLI; la descarga oficial del CLI había expirado. El original del borrador de usuario permaneció intacto y se abrió una sesión nueva.

El escenario era ficticio. El encargo quedó `awaiting_feedback`; no se afirma aprobación final. La autorización del usuario fue específica para completar el ensayo, no para modificar permisos globales.

**Estado final:** AG-03 verificado en el recorrido documentado de tres clientes; la falta del binario Claude CLI queda como limitación registrada, no como fallo de la comprobación GUI.
