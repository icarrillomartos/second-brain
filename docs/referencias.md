# Referencias y procedencia

Esta página registra el origen del diseño de Second Brain 5.0 y las fuentes de sus decisiones. No es una ficha de capacidades o aceptación de 5.4.1. La línea se construyó desde cero, con historial, código y documentación propios; las ideas de otros sistemas se reimplementaron de forma independiente y no se atribuyen a este producto sus resultados publicados.

## De dónde viene

| Origen | Qué aporta a 5.0 |
|---|---|
| [Second Brain 4.3.1](https://github.com/icarrillomartos/second-brain/tree/0e131d5ae55dca2d545d2d5712937114086f6fcc) | Objetivos que se conservan: procedencia, acuerdo antes de producir, conservar antes de mostrar, continuidad entre equipos, capacidades de usuario como carpetas de skill. Se sustituyen su motor de fases y sus controles por contratos, revisiones inmutables y puertas en el código. |
| Entrevista de producto (6 de noviembre de 2026) | Las decisiones D01–D21 y los requisitos SB-01–SB-27 y DOC-01–DOC-07. Ver [decisiones](requirements/decisions.md) y [matriz](requirements/acceptance.md). |
| Auditoría de la primera construcción y feedback de Iván (10–12 de noviembre de 2026) | Hallazgos F-01–F-23 y correcciones C1–C22, diseñadas como D1–D17 e implementadas en las fases 1–5. Ver la tabla C en la [matriz](requirements/acceptance.md#correcciones-c1c22). |

## Ideas tomadas de otros sistemas

| Referente | Idea aprovechada | Cómo queda en 5.0 |
|---|---|---|
| [LLM Wiki de Karpathy](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) | Memoria persistente que el modelo elabora y enlaza a partir de fuentes. | Notas con procedencia y vínculos; comparación detallada en [Frente a LLM Wiki](karpathy.md). |
| [Hermes, sistema de skills](https://hermes-agent.nousresearch.com/docs/user-guide/features/skills) | Cargar procedimientos cuando sirven y ampliar sus referencias de forma gradual. | Capacidades opcionales con adjuntos, exportables como skill. |
| [OpenClaw, procedencia de memoria](https://docs.openclaw.ai/concepts/memory-provenance) | Mantener el linaje al revisar memoria. | Revisiones con padres explícitos y procedencia por revisión y pasaje. |
| [Letta, memoria](https://docs.letta.com/agent-sdk/memory) | Estado persistente separado de una conversación. | Instancia y memoria independientes del cliente y del modelo. |
| [Cognee](https://www.cognee.ai/cognee-1-0-announcement) | Operaciones diferenciadas de memoria y recuperación. | API explícita (`capture`, `note`, `elaborate`, `orient`, `search`, `read`, `neighbors`) sin infraestructura de grafos. |
| [ReMe](https://arxiv.org/abs/2512.10696) | Extraer experiencia de resultados y adaptar su reutilización. | Preferencias y capacidades con evidencia y retirada. |
| [ACE](https://arxiv.org/abs/2510.04618) | Actualizaciones incrementales de estrategias con reflexión y curación. | Historial y alcance de reglas, sin reescritura libre del método. |
| [OpenViking](https://github.com/volcengine/OpenViking) | Contexto organizado por niveles y tipos. | Focos, tarjetas, pasajes y originales; filtro por tipo. |
| [EverOS](https://github.com/EverMind-AI/EverOS) y [MemOS](https://github.com/MemTensor/MemOS) | Memoria como infraestructura de contexto. | Referentes de arquitectura. |
| [KITE](https://github.com/memoket/memoket-kite) | Separar diagnóstico de extracción y recuperación. | Extracción pendiente distinta de ausencia de conocimiento. |
| [Sakana DGM](https://sakana.ai/dgm/) | Evaluar cambios por resultados observables. | Capacidades `available` solo con evidencia de prueba; sin autoedición del núcleo. |

Estas fuentes sustentan decisiones de diseño; no constituyen una clasificación del «mejor segundo cerebro».

## Fuentes de integración

- [MCP en Codex](https://learn.chatgpt.com/docs/extend/mcp), [MCP en Claude Code](https://code.claude.com/docs/en/mcp) y [transporte stdio de MCP 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports).
- [Flujo de dispositivo OAuth de GitHub](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps#device-flow) y [API de repositorios](https://docs.github.com/en/rest/repos/repos).
- [PyInstaller](https://pyinstaller.org/en/stable/usage.html), [PDFKit](https://developer.apple.com/documentation/pdfkit/pdfdocument), [Vision OCR](https://developer.apple.com/documentation/vision/recognizing-text-in-images) y [Speech](https://developer.apple.com/documentation/speech/sfspeechrecognizer).
- [Mermaid](https://mermaid.js.org/) para los diagramas.
- Marcas de Claude, OpenAI, GitHub y Dropbox en el instalador: vectores de [Simple Icons](https://simpleicons.org/) (CC0); las marcas pertenecen a sus titulares.

## Dependencias

El núcleo usa solo la biblioteca estándar de Python y SQLite con FTS5. La aplicación Mac añade el runtime Python empaquetado con PyInstaller y frameworks del sistema de Apple (AppKit, CryptoKit, PDFKit, Vision, Speech). Los avisos de terceros acompañan la aplicación: [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) y [licencias](licenses/).

## Búsqueda semántica local (incorporada en 5.1)

Consulta [búsqueda semántica local](busqueda-semantica.md) para preparación, estado, lotes, modelos, licencias y reversión. Los vectores y pesos son locales y reconstruibles; no se sincronizan como eventos. El núcleo sin extra sigue funcionando con búsqueda textual. El instalador semántico incluye componentes adicionales y el modelo.
