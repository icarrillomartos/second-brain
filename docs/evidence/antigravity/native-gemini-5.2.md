# Recorrido nativo de Antigravity en Gemini · 5.2

**Fecha:** 8 de diciembre de 2026
**Host observado:** Gemini para Mac, modo Antigravity integrado (`com.google.GeminiMacOS`).
**Conversación:** `15e75d64-7260-4e87-9f0d-8df339638155`
**Instancia:** de prueba local; el contenido utilizado es ficticio.

## Resultado observado

El agente guardó un dato de prueba con el valor `1250` y la fecha `18 de diciembre`. En una conversación nueva lo recuperó con su cita; después aceptó una corrección a `1400` sin perder la fecha y terminó la ficha. La entrega observada fue `local_only`, con recibo `7ca2aad509cc385a0a218d8073a043990d5bb39d17827c77784345ebb388dc97`. No se afirmó sincronización remota.

En la interfaz se observaron dos subagentes reales: uno de ejecución con tier `flash` (sesión `1ef3e7e7-0da4-4dc1-9bf7-28de595abab8`) y uno revisor con tier `pro` (sesión `5147f38b-2eda-4f06-906e-e34097bee633`). El revisor informó `PASS` para tres criterios en 41 palabras.

## Límites de esta evidencia

- Esta ficha recoge la observación de interfaz reportada por el responsable del ensayo; no es una exportación o transcripción completa del chat.
- Se observaron tiers `flash` y `pro`; los identificadores internos de modelo y los precios reales no se observaron. No se afirma que `pro` cueste un importe determinado ni que los tiers prueben un ranking de modelos.
- La persistencia exacta de revisión/procedencia y el estado del encargo se contrastan por separado con el runtime.
- Este recorrido no acredita el traspaso entre Antigravity, Codex y Claude Code, la UI del instalador, la aplicación Antigravity independiente ni continuidad remota.

**Estado:** evidencia nativa positiva para captura, recuperación en frío, corrección y entrega local. Las comprobaciones restantes se mantienen abiertas en la matriz AG.
