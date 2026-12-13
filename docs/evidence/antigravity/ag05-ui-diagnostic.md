# Diagnóstico de control UI para AG-05

**Candidato:** 5.2.0. **Fecha:** 8 de diciembre de 2026.

El recorrido anterior avanzó hasta el selector de carpeta, donde `Open` permaneció deshabilitado. En la comprobación de diagnóstico posterior, CUA devolvió el error de captura ScreenCaptureKit `-3811` al usar una copia del instalador con un identificador de bundle propio, distinto al del producto. Este cambio de identificador buscaba distinguir la copia del producto; no demuestra que solo hubiera una app abierta. La sesión de Claude expiró antes de completar una inspección alternativa.

No se probó la variante asíncrona de control. El fallo del mecanismo de captura impide recoger más evidencia UI; por sí solo no demuestra un defecto del instalador. El recorrido sigue incompleto: no se observó cliente seleccionado, configuración, pantalla final, reapertura ni salida del espacio. La guía para un usuario nuevo y el flujo de la app Antigravity independiente tampoco están verificados; la integración en Gemini sí tiene evidencia nativa en AG-02/AG-04.

El resultado de GitHub Actions está en [github-ci.json](github-ci.json): el runner macOS arm64 no adquirió el trabajo, el job quedó cancelado y no hubo pasos de CI. Esa salida no equivale ni a una suite remota fallida ni a una ejecución CI satisfactoria. La validación local final de 196 pruebas está en [full-regression-5.2.txt](full-regression-5.2.txt).
