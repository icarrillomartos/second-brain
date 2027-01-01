# Desarrollo de Second Brain

Este repositorio contiene Second Brain 5.4.1, una corrección de parche dentro de la línea 5.4. Los activos instalables se identifican con el tag y el manifiesto `latest` de GitHub. 5.3.0 permanece en historial. La autorización de 5.4.0 no se transfiere a 5.4.1 ni convierte límites abiertos en pruebas superadas. No es una instancia de memoria personal y no importa el runtime ni los datos de 4.3.1. No ejecutar el asistente apuntando a esta carpeta; las pruebas crean instancias nuevas en directorios temporales.

El alcance y la barrera de entrega están en `docs/requirements/acceptance.md`. No eliminar requisitos ni sustituir pruebas nativas por fixtures. La excepción de publicación de 5.4.0 está ligada a su versión, huella y lista de condiciones abiertas; no se aplica a otras versiones. `docs/requirements/status.json` y `docs/evidence/status.md` separan evidencia y carencias.

Dirección con el modelo más capaz realmente disponible; ejecución con herramientas deterministas o el modelo más económico solvente. Registrar selección observada y limitaciones sin afirmar cambios no realizados. Los modelos del host y sus permisos son externos al runtime. No desactivar controles para hacer pasar una prueba.

Comprobación ordinaria: `python3 -m unittest discover -s tests -v`. El caso de `examples/` es guionizado, no una conversación real. `scripts/check-docs.py` comprueba enlaces locales; `scripts/check-release.py` comprueba la barrera de publicación. Las pruebas nativas requieren clientes autorizados, datos ficticios y registro de sus límites. No copiar credenciales, conversaciones privadas ni la bóveda original al repositorio.
