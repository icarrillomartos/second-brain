# Second Brain 5.4.1

Second Brain 5.4.1 es una versión de parche de la línea 5.4. Conserva el formato de memoria de 5.4.0 e incluye tres correcciones reproducidas:

- Los comandos mutadores y las llamadas directas de sincronización rechazan una instancia abierta en modo solo consulta antes de realizar escrituras o publicar datos.
- La captura local de HTML grande usa el parser estándar por fragmentos, con límites explícitos de 256 MB de entrada y 6 MB de texto visible. Si se supera un límite, conserva el original y deja la extracción pendiente.
- La captura de archivos extrae el texto desde la copia inmutable conservada, por lo que un cambio posterior del archivo de origen no asocia texto nuevo con una huella anterior.

## Validación y límites

La suite local de 5.4.1 registró 435 pruebas: 431 pasaron, 0 fallaron y 4 pruebas de encoder se omitieron porque el fixture no incluía un modelo público. NumPy y FastEmbed estaban disponibles; no se usó una instancia personal ni se descargó un modelo. El workflow de release debe ejecutar las comprobaciones finales de Mac y Windows sobre la etiqueta exacta.

La autorización de publicación está ligada a 5.4.1 y su huella. `technical_acceptance_passed` sigue en `false`: R17 permanece fallida; la aceptación de cliente nativo, plataforma, actualización/restauración y observación de 48 horas de 5.4.1 sigue abierta. Los resultados y la autorización de 5.4.0 son históricos y no se transfieren a este parche. Consulta la [evidencia de 5.4.1](../docs/evidence/next541/README.md) y el [registro de autorización](../docs/evidence/next541/publication-authorization-5.4.1.json).

El cambio de 5.4.0 a 5.4.1 no tiene compatibilidad automática verificada; cualquier transición existente requiere evaluación asistida de esa instancia. La edición previa se conserva en [release-notes-5.4.0.md](release-notes-5.4.0.md).
