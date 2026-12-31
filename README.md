# Second Brain 5.4 candidate

**Dile qué necesitas. Tu second brain hace el resto.**

Second Brain es un segundo cerebro para trabajar con inteligencia artificial. Le hablas con normalidad desde Claude Code, Codex o Antigravity, y él recuerda lo que le has contado, entiende lo que pides aunque lo digas a medias, trabaja contigo y aprende de cada corrección.

Este checkout prepara el candidato 5.4.0. **La versión estable publicada sigue siendo 5.3.0**: [instalar desde el chat](https://hardment.com/second-brain/) · [release y descarga verificable](https://github.com/icarrillomartos/second-brain/releases/tag/5.3.0). El candidato sigue sujeto a las pruebas de publicación; esta rama no cambia la descarga estable ni acredita por sí sola el comportamiento descrito abajo. [Alcance Windows y validación de 5.3](docs/windows.md).

Las capacidades y evidencias de la instalación pública siguen identificadas como 5.3. Los cambios de la candidata, sus pruebas pendientes y el estado del gate se describen por separado en [README en inglés](README.en.md) y [la guía candidata](docs/next54-install.md).

**Nuevo: búsqueda por significado.** Encuentra ideas expresadas con otras palabras combinando embeddings locales, búsqueda textual y relaciones. El instalador incluye el modelo; la memoria no se envía a una API. Conserva lectura, fuentes, revisiones y controles. Añade consumo de disco y cálculo; no promete acertar siempre. [Funcionamiento y resultados](docs/busqueda-semantica.md).

## Qué es

Piensa en un ayudante que lleva un cuaderno muy ordenado. Cada documento, enlace o idea que le das queda guardado tal cual, con su origen. Encima escribe sus propias notas, separando lo que dices tú, lo que dice otro autor y lo que él deduce.

Cuando le pides algo, no empieza de cero: consulta el cuaderno, busca fuera lo que falta y te propone un plan antes de ponerse a trabajar. Todo queda guardado en tu ordenador y, si quieres, también en tu cuenta privada de GitHub y en tu Dropbox.

## Cómo funciona

1. **Hablas.** Escribes en Claude Code, Codex o Antigravity como hablarías con una persona. No hace falta aprender comandos.
2. **Recuerda y sitúa.** Revisa lo que ya sabe de ti y de tus proyectos, y si lo que pides continúa algo empezado.
3. **Busca lo que falta.** Si tu petición menciona algo que no tiene guardado, lo busca fuera y guarda las fuentes útiles.
4. **Acuerda contigo lo decisivo.** Para un trabajo de verdad te propone objetivo, formato y cómo sabrá que está bien. No empieza hasta que dices que sí.
5. **Trabaja.** Investiga, prueba y cambia de enfoque por su cuenta dentro de lo acordado.
6. **Lo revisa un portero.** Antes de entregar, comprueba cada punto acordado sobre el resultado final. Si algo falla, lo corrige antes de enseñártelo.
7. **Te lo entrega y lo guarda.** Te dice dónde está y si ya está copiado fuera de tu Mac o todavía no.
8. **Aprende.** Si le corriges, entiende la regla y la aplica la próxima vez, sin que se lo pidas.

Lo pequeño y reversible (una pregunta, un dato) se resuelve al momento, sin plan ni aprobación.

## Qué puede hacer, con ejemplos

| Le dices… | Y ocurre… |
|---|---|
| «Guárdate este PDF del contrato» | Guarda el archivo exacto, saca su texto (también de páginas escaneadas) y te confirma qué ha leído. |
| «Lee este artículo: https://…» | Descarga la página, guarda una copia y anota lo que aporta, citando el pasaje. |
| «Escríbeme un artículo sobre la motivación» | Busca lo que ya has pensado sobre el tema, te propone enfoque, extensión y criterios, y espera tu «sí» antes de escribir. |
| «Así no; quítale el tono de manual» | Corrige el texto y guarda la preferencia. El siguiente artículo ya sale sin ese tono. |
| Cierras el chat a medias y mañana dices «sigue con el artículo» en otro Mac | Retoma el mismo encargo, con el plan aprobado y el borrador, sin volver a preguntarte lo resuelto. |
| «¿Cuánto ha costado este encargo?» | Te da el consumo registrado por fase y modelo, y te dice qué no se pudo medir. |
| «Esto de revisar facturas lo vamos a repetir» | Lo convierte en una capacidad reutilizable, con sus plantillas, y la usa en el siguiente encargo parecido. |
| «¿Qué sabes de mi proyecto de la web?» | Te orienta por temas, te enseña lo relevante y amplía solo donde hace falta. |
| «Prepara la web, pero no la publiques» | La prepara. Publicar solo ocurre si está en el acuerdo, y tu cliente sigue pidiendo permiso según lo elegiste. |

## Qué necesitas

- Un Mac con Apple Silicon o Windows x64. La versión Windows usa Python 3.12 de 64 bits; el agente te ayuda a prepararlo. Windows ARM y Linux no están validados.
- Codex, Claude Code o Antigravity, con sesión iniciada y capacidad para conectar un servidor MCP local. La carga efectiva se comprueba en cada cliente.
- Conexión para descargar el programa y sus modelos. Después la búsqueda y la extracción locales no necesitan una API de IA.
- Opcional, para sincronizar entre ordenadores: GitHub privado y Dropbox.

## Instalar desde tu chat

En la página de instalación, copia la petición y pégala en tu aplicación de IA. El agente comprueba si empiezas de cero o ya tienes una instancia, acuerda dónde guardarla y prepara el programa, la base de datos, el modelo de búsqueda y el índice. En Windows prepara también el lector local de PDF e imágenes y el modelo local de voz.

El flujo vigente es **URL → agente → MCP**. No requiere una app instaladora ni un DMG. La versión 5.3 está publicada. La [verificación pública](docs/evidence/official-release/publication-5.3.md) comprueba las URLs, el tag y las descargas por sus huellas. Una dirección `127.0.0.1` solo funciona en el ordenador que sirve esa página: para otro equipo debe publicarse la página y todos los recursos que enlaza.

El agente verifica los componentes antes de dar la instalación por terminada. Los permisos y el inicio de sesión se atienden en la aplicación correspondiente. Para actualizar, conserva tu instancia y prepara una copia comprobada antes de cambiar nada. [Detalle técnico y límites](docs/windows.md).

## Versiones y distribución

El producto se mantiene en un único repositorio público. La memoria personal se conserva en instancias y repositorios privados separados. La web consulta la última versión estable y descarga sus recursos directamente desde GitHub; no aloja una copia del programa.

- [Histórico de versiones](https://hardment.com/second-brain/documentacion/historico-versiones/).
- [Catálogo versionado](distribution/versions.json) y [cómo publicar la siguiente versión](distribution/README.md).
- [Manifiesto estable de instalación](https://github.com/icarrillomartos/second-brain/releases/latest/download/manifest.json).

## Más información

- [Documentación completa](docs/README.md): instalación pantalla a pantalla, funcionamiento, arquitectura, pruebas y límites.
- [Instalación detallada](docs/instalacion.md) y [migración desde 4.3.1](docs/migracion.md).
- [Código del programa](second_brain/) y [del instalador Mac](macos/).
- [Avisos de terceros](THIRD_PARTY_NOTICES.md).
