# Dos procesos, cierre local y reintento automático

El [script reproducible](../../scripts/check-mcp-concurrency.py) abre dos servidores MCP reales por stdio con una instancia ficticia y un Git bare dedicado en el mismo Mac. Un bloqueo de sincronización deliberado impide publicar mientras ambas sesiones conservan respuestas diferentes. Después se mata uno de los procesos, se libera el bloqueo y se observa la cola sin pedir otra operación al servidor restante.

La [segunda ejecución](mcp-concurrency-02.json) conserva dos recibos, responde en 3–4 milisegundos en esta muestra local y drena doce eventos en unos veinte segundos mediante el worker restante. Tras otro reinicio se recuperan ambas entregas y la integridad es correcta. Estos tiempos no representan latencia del modelo, red ni nube. El caso de divergencia que conserva ambas ramas está en `test_runtime.py`.

La [primera ejecución](mcp-concurrency-01.json) informó de un checksum FTS5 inconsistente desde la conexión que el observador había mantenido abierta. La reproducción con SQLite 3.54.0 aisló el efecto: después de escribir desde otra conexión, la conexión antigua daba ese aviso; una conexión nueva devolvía `ok`, la búsqueda recuperaba todas las filas y después la antigua también devolvía `ok`. No se concluyó que hubiese pérdida de datos ni se reconstruyó el índice.

`Store.integrity` abre ahora una conexión de solo lectura con una instantánea nueva y conserva todos los errores que encuentre. Una prueba de inyección de daño en una base desechable comprueba que el diagnóstico no devuelve éxito cuando el archivo está dañado. Los [tests](tests.txt) incluyen ese contraejemplo.

No son conversaciones de dos LLM ni dos Mac. Acreditan procesos MCP concurrentes, cola, pérdida abrupta de sesión y reintento sin una orden manual. El traspaso físico está aplazado expresamente para el usuario.
