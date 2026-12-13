# Second Brain 5.3.0

Second Brain 5.3.0 reúne la instalación guiada desde el chat para Mac y Windows, la conexión MCP con Codex, Claude Code y Gemini/Antigravity, y las mejoras de memoria y recuperación compatibles con 5.1.

Empieza en [hardment.com/second-brain](https://hardment.com/second-brain). El agente descarga el paquete, verifica sus huellas y configura una instancia local. GitHub para los eventos y Dropbox para los originales son opciones de continuidad entre equipos.

Comprobaciones de esta versión:

- 272 pruebas por sistema en runners Mac y Windows, sin omisiones en la suite de portabilidad; instalación, búsqueda semántica real y extracción de medios comprobadas.
- Los tres clientes nativos en Mac comparten una memoria ficticia: captura, recuperación en conversaciones nuevas, corrección con historial, preferencias y respuestas conservadas con recibo.
- Actualización de una instancia ficticia creada con el código 5.1: identidad, eventos, originales, historial y entregas conservados.
- Concurrencia de tres procesos MCP, continuidad GitHub entre runners Mac/Windows/Mac y descarga de un original ficticio desde Dropbox con el mismo hash.

Las pruebas nativas de los clientes corresponden a Mac. Los runners no sustituyen un ensayo con dos ordenadores físicos ni el primer uso por una persona nueva. La auditoría distingue estos límites y los aplazamientos históricos en [el contrato de aceptación](https://github.com/icarrillomartos/second-brain/blob/main/docs/requirements/release-5.3.md).

El ZIP contiene el runtime, la documentación incluida en el paquete y los avisos/licencias de sus dependencias. El archivo SHA-256 permite verificar la descarga. El instalador gráfico histórico queda retirado del recorrido actual.

