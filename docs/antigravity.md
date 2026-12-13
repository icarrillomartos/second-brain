# Gemini y Antigravity · conexión de Second Brain

Second Brain se conecta por MCP local. La persona entrega la URL de documentación a su agente; el agente prepara el programa y configura la memoria elegida. No se utiliza instalador gráfico. El soporte forma parte de la versión 5.3 preparada para publicación y conserva el formato de memoria, originales, perfiles y conexiones de otros clientes.

## Descubrimiento y selección

La documentación de Google describe plugins de proyecto en `.agents/plugins/` y personales en `~/.gemini/config/plugins/`. En Gemini para Mac 1.156.8.1774 observamos un límite concreto: el plugin del proyecto de prueba no apareció, incluso después de reiniciar la aplicación; seguía disponible un plugin personal de otra instancia. Esto no es un fallo del transporte MCP ni prueba que ocurra en todas las versiones.

`setup --client antigravity` conserva la configuración de proyecto. Cuando el cliente no la descubre, `antigravity-register --plugins-dir RUTA` crea un registro personal gestionado por el producto, con nombre derivado del UUID completo de la instancia. Es una ruta soportada de configuración; no requiere escribir a mano un alias provisional. El directorio debe corresponder al perfil local que utiliza el cliente; el agente comprueba la superficie instalada. No se registran simultáneamente rutas globales supuestas.

Un registro personal está disponible en otros proyectos. El nombre único evita colisiones, pero **no selecciona por sí solo la memoria apropiada**. Antes de buscar, leer, escribir o llamar `begin`, el agente debe usar la conexión elegida para pedir `doctor` y comparar el UUID y la raíz con los esperados. Si no coinciden o no aparece la herramienta, se detiene ese uso de memoria. Una respuesta del runtime por terminal no reemplaza esta comprobación dentro de Gemini.

## Conservación y protección

El registro personal no adopta ni sustituye un plugin global `second-brain` anterior. Conserva su propia relación entre raíz, UUID y archivos gestionados. Repetir la operación es seguro; cambiar archivos gestionados o encontrar la misma identidad vinculada a otra raíz exige conciliación, sin sobreescritura silenciosa. Los enlaces simbólicos que desvían el destino se rechazan. Una escritura fallida se revierte.

El arranque generado utiliza `--expected-instance`: si se sustituye la memoria bajo la ruta configurada por otra identidad, el servidor falla antes de abrir la base de datos o iniciar sincronización. `doctor` devuelve también la raíz para comprobar la selección. Esta protección no convierte la configuración local en una barrera contra un host que puede ejecutar comandos arbitrarios.

La retirada con `antigravity-unregister --plugins-dir RUTA` elimina únicamente archivos gestionados intactos de esa conexión. Conserva extras ajenos, otras conexiones y la memoria. Los cambios manuales se concilian antes de retirar.

## Clientes y permisos

| Selección de setup | Clientes configurados |
|---|---|
| `both` o sin selector | Codex y Claude |
| `codex` / `claude` | El cliente indicado |
| `antigravity` | Antigravity, conservando textos y adaptadores existentes |
| `all` | Los tres clientes |
| `codex+antigravity` / `claude+antigravity` | La pareja indicada |

Para añadir Antigravity a una memoria existente se usa `antigravity`, no `all`. La configuración de permisos del host sigue siendo independiente. No se copian perfiles de Claude o Codex ni se desactivan controles. La selección de modelos informa los modelos/canales realmente disponibles, sin inventar precios ni invocar Codex CLI en nombre de Antigravity.

## Verificación y alcance

Sigue [la guía del agente](../INSTALAR-ANTIGRAVITY.md). La configuración devuelve verificación nativa pendiente hasta que el cliente demuestre la identidad correcta. La aceptación exige captura ficticia, recuperación en otra conversación sin proporcionar el dato, corrección con original conservado y repetición de configuración. No basta con crear JSON ni listar herramientas.

Las pruebas automáticas verifican registros, integridad, conflictos, reversión y MCP; las pruebas nativas acreditan solo el cliente y versión observados. El historial de 5.2 se conserva en [su informe](evidence/antigravity/validation.md); sus afirmaciones de descubrimiento se refieren a aquel ensayo, no a una garantía general. Los requisitos pendientes de publicación siguen pendientes: no se rebaja la barrera de release por corregir esta integración.

Fuentes oficiales consultadas el 13 de diciembre de 2026: [descubrimiento](https://antigravity.google/docs/customization-discovery/), [plugins](https://antigravity.google/docs/plugins/) y [MCP](https://antigravity.google/docs/mcp/).
