# Documentación de Second Brain 5.4

Esta documentación cubre Second Brain 5.4.1. Consulta la [guía de instalación y ciclo de vida](next54-install.md) y la [evidencia de 5.4.1](evidence/next541/README.md). La autorización de publicación de 5.4.0 conserva sus límites históricos y no se transfiere a 5.4.1.

Esta es la documentación técnica y funcional de la línea 5.4. La [verificación pública de 5.3](evidence/official-release/publication-5.3.md) conserva sus refs, URLs y huellas históricas; no acredita 5.4.1. Si buscas una explicación de una página, empieza por el [README principal](../README.md). Aquí cada documento profundiza en una pieza, con referencias al código, las pruebas y sus límites.

La superficie MCP de 5.4.1 contiene seis herramientas agrupadas y 67 operaciones; el paquete fuente contiene 31 módulos Python. Los contratos actuales se listan en [Arquitectura](arquitectura.md) y se derivan de las rutas y esquemas publicados.

Una convención recorre todos los documentos: el producto tiene **puertas en el código**, que no se pueden saltar, y **conducta en las instrucciones**, que orienta al agente dentro de cada tramo. Cuando una afirmación depende de la conducta del agente o del cliente (Claude Code, Codex o Antigravity), se dice en su sección de garantías, no en cada párrafo.

## Usar e instalar

| Documento | Qué contiene |
|---|---|
| [Instalación](instalacion.md) | Entrada vigente URL → agente → MCP; conserva aparte el recorrido histórico del instalador Mac y sus resultados. |
| [Mac y Windows](windows.md) | Instalación portable, componentes, diferencias y validación por plataforma, con sus límites de escritorio y primer uso. |
| [Gemini/Antigravity](antigravity.md) | Descubrimiento, registro por UUID, selección de identidad, recarga y retirada. |
| [Aceptación acumulativa 5.3 (histórica)](requirements/release-5.3.md) | Requisitos y evidencia del release 5.3; el estado 5.4 se conserva en `requirements/next54-status.json`. |
| [Migración desde 4.3.1](migracion.md) | Procedimiento histórico de la línea 5.0 para pasar una memoria 4.3.1. No es una guía de actualización 5.4.1. |
| [Operación](operacion.md) | Diagnóstico, fallos típicos y qué hacer, dónde vive cada cosa en disco y copia de seguridad. |

## Cómo funciona

[Búsqueda semántica local](busqueda-semantica.md): comportamiento actual en 5.4.1, función incorporada en 5.1, preparación, índice incremental, costes, evaluación y reversión.


| Documento | Qué contiene |
|---|---|
| [Recorrido](recorrido.md) | Los seis tramos del método, la ruta rápida frente a la sustancial, la bienvenida y la tabla de puertas en código frente a conducta del agente. |
| [Memoria](memoria.md) | Captura de originales, extracción, notas con autoría y procedencia, elaboración, orientación por focos, búsqueda con presupuesto, vecinos, mapa y preferencias. |
| [Encargo](encargo.md) | El ciclo de un encargo operación a operación: proponer con contexto, aprobar, anotar, producir, revisar, sellar con portero, entregar y recibir feedback. |
| [Continuidad](continuidad.md) | Almacén de eventos, sincronización en dos canales (GitHub y Dropbox), frescura, conflictos, reservas y recuperación en otro equipo. |
| [Modelos](modelos.md) | Reparto de modelos por tarea, canales reales de cada cliente, registro y auditoría de consumo y ejecutor nativo de Codex. |
| [Aprendizaje](aprendizaje.md) | Señales de aprobación y corrección, divergencia por ámbito, preferencias y capacidades reutilizables. |

## Para mantenedores

| Documento | Qué contiene |
|---|---|
| [Arquitectura](arquitectura.md) | Módulos, formato de eventos y revisiones, esquemas, servidor MCP y sus operaciones, CLI, límites de seguridad y decisiones de diseño. |
| [Diagramas](architecture/diagrams.md) | Siete diagramas Mermaid versionados con su explicación y enlaces al código. |
| [Pruebas](pruebas.md) | Qué demuestra cada prueba y cada guion, cómo ejecutarlos, las regresiones de la auditoría y las pruebas que solo puede hacer Iván. |
| [Casos](casos.md) | Casos reproducibles, etiquetados como prueba de código, demostración guionizada o pendiente en un cliente real. |
| [Frente a LLM Wiki de Karpathy](karpathy.md) | Comparación de diseño escrita para la línea 5.0; sus mediciones y conclusiones son históricas, no una evaluación de 5.4.1. |
| [Matriz de aceptación](requirements/acceptance.md) | Requisitos SB-01 a SB-27, controles DOC-01 a DOC-07 y correcciones C1 a C22 con su estado. |
| [Decisiones del producto](requirements/decisions.md) | Las decisiones D01 a D21 de la entrevista de producto y las condiciones de construcción. |
| [Referencias](referencias.md) | Procedencia de las ideas y fuentes de integración. |
| [Evidencias](evidence/status.md) | Registros de pruebas ejecutadas, conservados con su fecha. |
