# Validación de Antigravity 5.2

**Candidato:** 5.2.0, sobre la etiqueta 5.1.0 y el commit base `e2d618ed4fb7be58bd2b144156c07ce24985d92b`.
**Fecha de esta revisión:** 8 de diciembre de 2026.
**Decisión:** candidato bloqueado para publicación por AG-05. AG-01, AG-02, AG-03 y AG-04 se verificaron con la evidencia descrita. El estado estructurado y el source manifest se regeneran con esta revisión, manteniendo AG-05 implementado pero no verificado.

## CI remota

[github-ci.json](github-ci.json) registra una cancelación de infraestructura: el runner macOS arm64 no adquirió el job, no ejecutó pasos y no corrió pruebas. No se cuenta como fallo de producto ni como CI aprobada. La suite local final sí corrió 196 pruebas con cero omisiones ([log](full-regression-5.2.txt)).

## Regresión y paquete

- La referencia 5.1.0 registra 176 pruebas y cero omitidas: [baseline.json](baseline.json) y [baseline-5.1-tests.txt](baseline-5.1-tests.txt).
- La suite final 5.2 registra 196 pruebas, cero omitidas y resultado `OK`: [full-regression-5.2.txt](full-regression-5.2.txt). Se ejecutó con el entorno de dependencias fijado al baseline e incluye el modelo local real MiniLM.
- [macos-install.json](macos-install.json) observa la instalación estable del runtime empaquetado, repetición idempotente y rechazo de bytes alterados. Declara explícitamente que no prueba notarización, Mac limpio, usuario nuevo ni conversación nativa. El build final usa el runtime SHA-256 `fd421b4a6792187659bf82a62a09264163d969f2e0103c2e0c52cb9dcc205582`. [package.json](package.json) conserva las huellas de DMG/ZIP, el manifiesto y firma ad-hoc (no notarizada).
- [first-use-packaged.json](first-use-packaged.json) registra el primer uso desde el runtime empaquetado y transporte MCP real. Es un harness de runtime con Codex y Claude; no representa Antigravity ni una conversación de host.
- La instalación automática pasó de MCP suelto a plugin de proyecto en `.agents/plugins/second-brain/` tras observarse que Gemini no cargaba el primer formato. El plugin de proyecto sí cargó herramientas en Antigravity nativo; la configuración presente y el listado de herramientas por sí solos no sustituyen a una llamada real.
- El humo final de [packaged-plugin.json](packaged-plugin.json) observó stdio MCP real, seis herramientas y doctor 5.2; el plugin preservó la ruta de memoria canónica y declaró el cliente Antigravity.
- La [revisión independiente](independent-review.md) aprobó las regresiones de código, el plugin y el contrato MCP de coste desconocido. Su alcance es técnico y no cierra los bloqueos del recorrido UI o cross-client.
- [personal-installation.json](personal-installation.json) registra instalación 5.2.0 sobre la misma instancia, con integridad correcta y 16 archivos anteriores inspeccionados; solo cambió el manifiesto de archivos. La configuración de Antigravity requiere permisos manuales en el host.

## Recorrido nativo en Gemini

[native-gemini-5.2.md](native-gemini-5.2.md) conserva el resumen observado en interfaz para datos ficticios. El agente capturó un dato, lo recuperó en frío con cita, aplicó una corrección y dejó una entrega `local_only` con recibo. La lectura API está en [native-persistence.json](native-persistence.json): la revisión actual contiene 1.400 euros, el historial conserva 1.250 euros y el recibo contiene tres comprobaciones válidas. Se observaron subagentes `flash` y `pro`, y una revisión `PASS` de tres criterios. No se asigna un ID de modelo ni un precio a esos tiers.

La misma instancia y revisión actual/anterior se comprobaron entre Codex CLI, Claude Code en interfaz gráfica y Gemini con Antigravity activo. Véanse [cross-client.json](cross-client.json), [claude-native.json](claude-native.json) y el resumen del [intento inicial y resolución](ag03-cross-client-blocker.md). El intento Codex previo había sido rechazado bajo `approval never`; Iván autorizó después una única sesión de CLI sobre la fixture ficticia. Claude CLI no se instaló por timeout de descarga, pero el cliente Code de escritorio sí completó el recorrido. Ese backend reportó Second Brain 5.1.0; la continuidad demostrada es del formato/estado compartido, no un reclamo de que el backend fuera 5.2.

La primera comprobación encontró `client: null` en la declaración del plan. El retest nativo corrigió esa carencia: declaró `client=antigravity`, canal `subagent` e independencia del revisor. La evidencia [comprobacion-plan-antigravity.md](comprobacion-plan-antigravity.md) registra el hash del recibo. El host mostró tiers `flash`/`pro`; el plan declara que los costes son desconocidos y que no se debe ordenar opciones por un precio por unidad que no se observó. No se infieren IDs internos ni costes.

## Matriz de estado de esta revisión

| Requisito | Estado de evidencia observado | Carencia vigente |
|---|---|---|
| AG-01 | Las pruebas finales de selectores, preservación, rollback y reintento pasaron; suite fijada al baseline 196/0. | No hay carencia observada dentro del alcance probado. |
| AG-02 | El plugin de proyecto cargó y se usaron herramientas MCP reales. Retest plan nativo declaró Antigravity, canal de subagente y revisor independiente. | No se observó coste por unidad; ninguna afirmación de modelo interno o precio. |
| AG-03 | Codex CLI, Claude Code de escritorio y Antigravity en Gemini observaron la misma identidad, revisión actual y revisión anterior del escenario ficticio. El recibo/encargo y valores coinciden. El rechazo inicial de Codex quedó resuelto con autorización explícita y limitada; Claude CLI no se usó. | Ninguna carencia en el criterio del mismo estado entre los tres clientes; la evidencia de Claude corresponde a GUI Code con servidor 5.1.0. No representa prueba de CLI Claude. |
| AG-04 | Captura, recuperación fría citada, corrección, cierre y entrega local observadas; API confirma revisión, historial y tres checks válidos del recibo. | No acredita continuidad entre hosts. |
| AG-05 | Runtime 5.2 compilado; checks de paquete pasaron; renders `05c` y `09d` revisados sin cortes. | Implementado, no verificado: recorrido llegó hasta selector de carpeta; «Open» siguió deshabilitado. Diagnóstico CUA posterior devolvió ScreenCaptureKit `-3811` al probar una copia del instalador con identificador de bundle propio, distinto al del producto; la sesión de Claude expiró. No se probó variante asíncrona. No se verificó la guía para usuario nuevo ni la app Antigravity independiente. |

## Límites y aplazamientos

El ensayo nativo de AG-04 ocurrió en Gemini con Antigravity activo y no prueba la app Antigravity independiente. La captura automática de ventanas registró errores ScreenCaptureKit 3812 y `-3811`; no se interpretan como fallos del producto. La sesión directa de la app independiente expiró antes de completar la inspección. En AG-05 el botón «Open» deshabilitado detuvo el recorrido UI antes de llegar al selector de cliente, configuración o listo; el diagnóstico posterior tampoco pudo continuar por el error de control y timeout.

Los aplazamientos históricos de 5.1 sobre Mac limpio, persona nueva, dos Mac físicos y recorridos anteriores a 5.2 permanecen intactos. El recorrido cross-client actual satisface AG-03, pero no se usa para retirar esos aplazamientos históricos. AG-05 mantiene el gate cerrado.
