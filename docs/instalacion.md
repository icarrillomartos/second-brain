# Instalación

## Flujo vigente: URL, agente y MCP

En la versión estable 5.4.0, el recorrido del producto es pegar la petición de la página de instalación en el chat. El agente instala el runtime y guía por separado la preparación de la instancia, las dependencias semánticas, el modelo y el índice; la verificación aislada del bootstrap no completó esas fases. La conexión nativa de cada cliente todavía requiere comprobación en ese host. La instalación Windows x64 y sus límites se describen en [Windows](windows.md). No se distribuye una nueva app instaladora ni un DMG para este recorrido.

**Archivo histórico:** las secciones siguientes documentan el asistente Mac de 5.0–5.2 y sus pruebas originales; no son las instrucciones de entrada actuales.

## Actualización 5.2: añadir Antigravity

El asistente incorpora Antigravity, incluida su entrada desde Gemini para Mac. Para conectar una instancia 5.1 existente elige «Ya tengo un espacio › En este Mac» y añade solo Antigravity. El selector histórico `both` sigue configurando únicamente Claude y Codex; `all` incluye los tres. Los permisos de Antigravity se revisan dentro de ese cliente. No hay migración de la memoria 5.1. Consulta [instalación y compatibilidad](antigravity.md) y [la guía para pedirlo al agente](../INSTALAR-ANTIGRAVITY.md). Las secciones y capturas que siguen describen la base 5.0/5.1; la evidencia nueva se distingue en [el informe 5.2](evidence/antigravity/validation.md).


Second Brain 5.0 se instala con una aplicación Mac que prepara el espacio de trabajo, conecta los clientes (Claude Code, Codex o ambos), aplica el nivel de permisos elegido y, si la persona lo quiere, configura la continuidad entre equipos con GitHub y Dropbox. Este documento describe el instalador tal como está escrito en [`macos/Onboarding.swift`](../macos/Onboarding.swift) y el código Python que ejecuta por debajo ([`second_brain/setup.py`](../second_brain/setup.py), [`second_brain/sync.py`](../second_brain/sync.py) y [`second_brain/cli.py`](../second_brain/cli.py)).

## Requisitos

- Mac con Apple Silicon (el paquete se compila para `arm64-apple-macos13.0`) y macOS 13 o posterior. En macOS 26 la tarjeta del instalador usa el efecto Liquid Glass; en versiones anteriores, un material translúcido equivalente.
- Al menos un cliente: Claude Code (el instalador lo detecta por la aplicación de escritorio de Claude, identificador `com.anthropic.claudefordesktop`) o Codex (identificador `com.openai.codex`).
- Para la ruta en varios equipos: una cuenta de GitHub y la aplicación de Dropbox con la sesión iniciada. Git en el Mac: el instalador usa el de las herramientas de Apple, Xcode o GitHub Desktop, y si no hay ninguno ofrece instalar las herramientas de Apple.
- No hace falta Python: la aplicación lleva su propio runtime.

## Qué se descarga

| Artefacto | Contenido |
|---|---|
| `Second-Brain-5.1.0.dmg` | Imagen de disco con `Second Brain.app` para arrastrar a Aplicaciones. |
| `Second-Brain-5.1.0-macos-arm64.zip` | La misma aplicación en ZIP. |
| `Second Brain.app` | Identificador `com.secondbrain.setup`, versión 5.1.0. Dentro: el asistente (`Contents/MacOS/SecondBrain`), el runtime Python empaquetado con PyInstaller (`Contents/Resources/runtime`), el extractor de PDF, imagen y audio (`sb-extract`), el manifiesto de huellas (`runtime-manifest.json`), licencias y avisos de terceros. |

Descarga: [publicación 5.1.0](https://github.com/icarrillomartos/second-brain/releases/tag/5.1.0); también la sirve la web local del producto (`scripts/serve-site.sh`).

La aplicación está firmada ad hoc ([`scripts/build-macos.sh`](../scripts/build-macos.sh)), sin notarizar: en el Mac de quien la instala no hay ni hace falta certificado alguno, pero Gatekeeper bloquea la primera apertura de todo lo que llega con la marca de cuarentena del navegador. Hay dos vías de instalación.

### Opción 1 · descarga del DMG

La primera vez que se abre la aplicación, macOS dice que «no pudo verificar que Second Brain no contiene software malicioso» y solo ofrece «Listo» o «Trasladar a la papelera». Pulsar «Listo» y, una sola vez:

1. Ajustes del Sistema › Privacidad y seguridad, bajar hasta «Seguridad».
2. Junto a «Se ha bloqueado "Second Brain" para proteger tu Mac», pulsar «Abrir igualmente».
3. Contraseña o Touch ID y, en el aviso siguiente, «Abrir».

Si el botón no aparece, abrir la app otra vez y volver a Ajustes: macOS solo lo muestra tras un intento reciente. Equivalente desde el Terminal, con la app ya en Aplicaciones: `xattr -dr com.apple.quarantine "/Applications/Second Brain.app"`. En macOS 13 y 14 basta con clic derecho sobre la app › Abrir.

### Opción 2 · desde el Terminal, sin pasar por Ajustes

La web del producto compone una línea con su propia dirección y la ofrece con un botón «Copiar»:

```bash
curl -fsSL http://localhost:8765/instalar.sh | sh -s -- http://localhost:8765/
```

El guion es [`scripts/instalar.sh`](../scripts/instalar.sh) (la web lo sirve como `instalar.sh`; `scripts/build-site.py` lo copia). Lo que hace, en orden: lee `descargas/version.json` (nombre, versión y huella del DMG publicado); descarga el DMG; comprueba la huella SHA-256 con `shasum` y se detiene si no coincide; monta la imagen con `hdiutil`, copia la aplicación a `/Applications` (o a `~/Applications` si la primera no es escribible) sustituyendo una copia anterior si la hubiera; desmonta; elimina una eventual marca de cuarentena; y abre la aplicación con `open`. Lo descargado con `curl` no lleva `com.apple.quarantine`, por lo que Gatekeeper no interviene (comprobado el 12-11-2026: la app instalada así solo tiene `com.apple.provenance`). No necesita Python ni herramientas de desarrollo. `SB_NO_OPEN=1` omite la apertura final, para pruebas.

Ambas vías instalan la misma aplicación. El aviso de la opción 1 desaparecerá cuando la distribución esté notarizada, lo que requiere una cuenta del Apple Developer Program.

## Pantalla a pantalla

La ventana mide 840 × 940 puntos, con fondo de burbujas de color y una tarjeta de cristal centrada. Las pantallas intermedias llevan puntos de progreso (ocho pasos). «Atrás» siempre vuelve a la pantalla anterior y recuerda lo elegido.

### 1 · Portada

Título «Dile qué necesitas. Tu second brain hace el resto.» y una frase de presentación. Un único botón: **Empezar**. No hay nada que rellenar.

### 2 · Crea tu base de conocimiento (paso 1)

Dos tarjetas:

- **Crear un espacio.** Aparece un campo con el nombre (por defecto «Mi Second Brain»), la carpeta donde se guardará (por defecto `~/Documents`) y un botón **Cambiar**. Si en esa carpeta ya hay un espacio con ese nombre, el instalador lo dice y propone «Ya tengo un espacio».
- **Ya tengo un espacio.** Pregunta «¿Dónde está tu espacio?» con dos tarjetas:
  - **En este Mac.** Abre un selector de carpetas; solo acepta una carpeta que contenga `instance.json`. No se borra ni reinicia nada.
  - **En la nube.** Muestra tres tarjetas: **Carpeta en este Mac** (destino de la descarga, cambiable), **GitHub** y **Dropbox**. GitHub se conecta con el mismo flujo de dispositivo que en la pantalla 4; después el instalador busca, entre los 40 repositorios propios más recientes de la cuenta, los que contienen `data/identity.json` (la marca de un espacio de Second Brain). Si hay uno lo adopta; si hay varios, ofrece elegir; si no hay ninguno, lo dice y permite elegir a mano o conectar otra cuenta. Comprueba con `git ls-remote` que este Mac puede leerlo. Dropbox se busca en `~/Dropbox` y en `~/Library/CloudStorage/Dropbox*`; la tarjeta indica si los originales del espacio ya han llegado. **Continuar** solo se activa con GitHub comprobado y Dropbox encontrado.

  - **En la versión anterior.** Trae la memoria de Second Brain 4.3.1 a un espacio nuevo. Abre un selector de carpetas para la bóveda 4.3.1 y solo la acepta si contiene `.second-brain/instance.json` con una versión 4.x y `memoria/indice.md`. Propone como nombre del espacio nuevo «<carpeta> 5.0» y pide cerrar antes los chats de 4.3.1 sobre esa bóveda. La bóveda 4.3.1 se abre solo para lectura.

Un espacio existente (en este Mac o en la nube) salta directamente a la pantalla 5. La ruta «En la versión anterior» sigue por la pantalla 3, porque crea un espacio nuevo que puede ser local o en varios equipos. No elijas la carpeta de una bóveda 4.3.1 en «En este Mac»: no es un espacio de 5.0 y el instalador no la acepta como tal; para eso está «En la versión anterior».

### 3 · ¿Dónde vas a usarlo? (paso 2)

Para un espacio nuevo, también el que se crea al migrar desde 4.3.1. **Solo en este Mac** (seleccionada por defecto) o **En varios equipos**, que explica el reparto: el texto viaja por GitHub y los archivos pesados por Dropbox, los dos privados. Con «Solo en este Mac» se salta a la pantalla 5; la continuidad puede activarse más adelante.

### 4 · Conecta la nube (paso 3)

Solo en la ruta «Crear › En varios equipos». Dos tarjetas que deben quedar en verde:

- **Dropbox.** Botones **Descargar** (abre la web de Dropbox), **Comprobar** y **Elegir carpeta**. Cuando GitHub ya está conectado, el instalador crea la carpeta de originales del espacio: `Dropbox/Second Brain/<nombre del repositorio>-originales`. El mismo nombre se usa al recuperar en otro Mac.
- **GitHub.** Botones **Crear cuenta** (abre `github.com/signup`) y **Conectar**. Conectar sigue el flujo de dispositivo OAuth de GitHub:
  1. Pide un código a `https://github.com/login/device/code` con el identificador público de la aplicación OAuth (`SBGitHubClientID` en `Info.plist`; se puede sustituir con la variable `SB_GITHUB_CLIENT_ID`) y el permiso `repo`.
  2. Muestra el código en grande, lo copia al portapapeles y abre la página de verificación de GitHub en el navegador.
  3. Consulta `https://github.com/login/oauth/access_token` al ritmo que indica GitHub, respetando `slow_down`, y explica en llano si el código caduca o la persona cancela.
  4. Pregunta a la API quién es la cuenta y guarda el token en el llavero de macOS como contraseña de internet de `github.com` para esa cuenta, que es donde la busca el Git de Apple (`credential.helper=osxkeychain`). Antes borra solo las entradas antiguas de **esa misma cuenta** (`security delete-internet-password -a <login>`); las de otras cuentas de GitHub del Mac no se tocan. Añade los ayudantes de credenciales de Git como aplicaciones de confianza para evitar diálogos del sistema.
  5. El remoto se guarda como `https://<login>@github.com/<cuenta>/<repositorio>.git`: el nombre de usuario va en la URL, nunca la contraseña, para que el llavero elija la credencial correcta aunque el Mac tenga guardada otra cuenta de GitHub.
  6. Aparece el campo «Nombre de tu repositorio» con «Second Brain» puesto y el botón **Crear repositorio**, que crea un repositorio privado sin README. Si ya existe uno vacío con ese nombre, lo reutiliza; si tiene contenido, pide otro nombre.
  7. Comprueba con `git ls-remote` que este Mac puede leer y escribir. Si falta Git, ofrece **Instalar herramientas** (`xcode-select --install`).

### 5 · Instala el entorno de trabajo (paso 4)

Dos tarjetas, Claude Code y Codex, con su marca. Una tarjeta en verde indica que el cliente está instalado; pulsándola se elige (las instaladas vienen elegidas). Mientras no está instalado muestra **Descargar** y **Comprobar**. Hace falta al menos un cliente elegido. La elección decide qué adaptadores se escriben: Claude Code, Codex o ambos.

### 6 · Dale permisos a Second Brain (paso 5)

Dos niveles excluyentes, con «Control total» elegido por defecto:

- **Pregunta antes de actuar** → perfil `ask_first`.
- **Control total · recomendado** → perfil `never_ask`.

El texto recuerda que, pase lo que pase, Second Brain nunca publica, envía ni paga nada que no se haya acordado. El tercer perfil del runtime, `full_control` («control amplio»), está disponible desde la línea de comandos; el instalador no lo ofrece. Lo que escribe cada perfil se detalla [más abajo](#perfiles-de-permisos-del-cliente).

### 7 · Permisos del Mac (paso 6)

Cuatro tarjetas, cada una con **Abrir ajuste** (o **Instalar**), **Comprobar** y **Ya está**:

| Tarjeta | Ajuste de macOS | Comprobación |
|---|---|---|
| Controlar el Mac | Privacidad › Accesibilidad | Lectura de la base de permisos del sistema (TCC) para los clientes elegidos. |
| Ver la pantalla | Privacidad › Grabación de pantalla | Igual. |
| Leer archivos | Privacidad › Acceso total al disco | Igual. |
| Usar Chrome | Extensión Claude en Chrome | Busca una extensión llamada «Claude» en los perfiles de Chrome. |

macOS solo concede estos permisos a la aplicación que los usa, por eso se activan para Claude o Codex, no para Second Brain. Cuando macOS no deja leer la base de permisos desde el instalador, **Ya está** permite marcarlo a mano. **Hacer más tarde** continúa sin ellos: el cliente los pedirá cuando los necesite.

### 8 · Preparando tu espacio (paso 7)

Lista de pasos que se marcan al completarse: «Creando tu base de conocimiento», «Trayendo tu memoria de 4.3.1» (solo al migrar), «Configurando ecosistema en la nube» (solo con continuidad), «Instalando el entorno de trabajo» y «Ajustando permisos». Por debajo, el instalador:

1. Instala el runtime empaquetado en `~/Library/Application Support/Second Brain/runtimes/<huella>` (ver [Runtime por huellas](#runtime-empaquetado-por-huellas)).
2. Crea o recupera el espacio: `init` (con `--vault` en la carpeta de Dropbox si hay nube) o `restore --provider git` para un espacio que viene de otro Mac.
3. Al migrar desde 4.3.1, tras `init`: `migrate --from <bóveda 4.3.1> --originals clone` en un espacio local (los archivos pesados se clonan con copia instantánea de APFS: sin duplicar espacio y sin compartir el archivo con 4.3.1; si el disco no admite clones, se copian) o `--originals skip` en un espacio en la nube (los archivos pesados se quedan en 4.3.1 de momento). Si este paso falla y se reintenta, la migración se repite desde el principio sin duplicar nada: es idempotente.
4. En un espacio nuevo con nube: `call sync configure` con el repositorio, rama `main` y la autorización en texto («La persona eligió «En varios equipos» en el instalador, conectó su cuenta de GitHub y creó el repositorio desde el instalador»), y después `sync`.
5. `setup --client <claude|codex|both> --profile <perfil>`, que escribe los adaptadores.

Si GitHub aún no responde o los originales todavía no han llegado por Dropbox, lo explica en una línea y continúa: el texto queda en la cola y se publicará solo. Si algo falla de verdad, marca el paso en rojo, dice qué ha pasado y ofrece **Atrás**; nada de lo ya guardado se pierde.

### 9 · Todo listo

- Espacio nuevo: «Todo listo. Empieza presentándote a tu Second Brain». Indica abrir el cliente y escribir «Bienvenida».
- Espacio recuperado o existente: «Todo listo. Tu espacio ya está en este Mac». Indica abrir el cliente y continuar; no hay bienvenida.
- Migrado desde 4.3.1: «Todo listo. Tu memoria de 4.3.1 ya está aquí», con los recuentos de notas, fuentes, encargos y capacidades traídos. En local, si algún archivo pesado no se pudo traer, lo dice y sigue en 4.3.1. Avisa de que lo que cambies en 4.3.1 a partir de ahora no se refleja en 5.0. En la nube avisa de que los archivos pesados se quedan en 4.3.1 hasta ejecutar `migrate --originals copy` con el almacén en Dropbox. No hay bienvenida: el perfil se crea en la migración.

Botones **Abrir en Claude Code** y/o **Abrir en Codex**, según lo elegido. Claude Code se abre con el enlace `claude://code/new?folder=<espacio>` y, en un espacio nuevo, con «Bienvenida» ya escrito (`q=Bienvenida`). Codex se abre con la carpeta del espacio.

## Las cinco rutas

| Ruta | Pantallas | Qué ejecuta |
|---|---|---|
| A · Espacio nuevo, solo este Mac | 1 → 2 (Crear) → 3 (Solo en este Mac) → 5 → 6 → 7 → 8 → 9 | `init`, `setup`. Originales en `<espacio>-originales`, junto a la carpeta del espacio. |
| B · Espacio nuevo, varios equipos | 1 → 2 (Crear) → 3 (En varios equipos) → 4 → 5 → 6 → 7 → 8 → 9 | `init --vault Dropbox/Second Brain/<repo>-originales`, `sync configure` (Git), `sync`, `setup`. |
| C · Recuperar desde la nube en otro Mac | 1 → 2 (Ya tengo › En la nube) → 5 → 6 → 7 → 8 → 9 | `restore --provider git --vault <carpeta de Dropbox>`, `setup`. Misma identidad de instancia, dispositivo nuevo. |
| D · Espacio ya en este Mac | 1 → 2 (Ya tengo › En este Mac) → 5 → 6 → 7 → 8 → 9 | Solo `setup` sobre la carpeta elegida. |
| E · Migrar desde 4.3.1 | 1 → 2 (Ya tengo › En la versión anterior) → 3 → (4 si varios equipos) → 5 → 6 → 7 → 8 → 9 | `init`, `migrate --from <bóveda> --originals clone` (local) o `skip` (nube), configuración de la nube si procede, `setup`. Sin bienvenida. |

## Perfiles de permisos del cliente

Los perfiles gobiernan cuántas veces interrumpe el cliente para pedir confirmación. Las puertas del producto (aprobación del plan, portero antes de sellar, efectos externos solo si están en el acuerdo) siguen vigentes en todos. El instalador llama a `setup --profile`; el perfil queda guardado en `.second-brain-files.json` y una ejecución posterior de `setup` sin `--profile` lo conserva.

| Perfil | `.claude/settings.json` | `.codex/config.toml` (bloque gestionado) |
|---|---|---|
| `ask_first` · «Pregunta antes de actuar» | `permissions.defaultMode = "default"`, `allow = ["mcp__second_brain"]`, `enableAllProjectMcpServers = true` | `approval_policy = "untrusted"`, `sandbox_mode = "workspace-write"` |
| `full_control` · «Control amplio» (solo línea de comandos) | `defaultMode = "acceptEdits"`, `allow` con `Bash`, `Read`, `Edit`, `Write`, `WebFetch`, `WebSearch`, `mcp__second_brain` y `mcp__claude-in-chrome`; `enableAllProjectMcpServers = true` | `approval_policy = "on-request"`, `sandbox_mode = "workspace-write"` y `[sandbox_workspace_write] network_access = true` |
| `never_ask` · «Control total» | `defaultMode = "bypassPermissions"`, la misma lista `allow`, `enableAllProjectMcpServers = true` | `approval_policy = "never"`, `sandbox_mode = "danger-full-access"` |

Reglas de escritura, comprobadas por [`tests/test_setup_profiles.py`](../tests/test_setup_profiles.py):

- En `config.toml`, las claves del perfil van entre `# BEGIN SECOND BRAIN PROFILE` y `# END SECOND BRAIN PROFILE`, antes de la primera tabla, y el servidor MCP entre `# BEGIN SECOND BRAIN` y `# END SECOND BRAIN`, al final. Si la persona ya fijó `approval_policy` o `sandbox_mode` fuera del bloque gestionado, el perfil no se aplica y el instalador pide reconciliar.
- En `settings.json` se fusionan las claves del perfil con las existentes. Si la persona editó esas claves con valores distintos, no se sobrescriben.
- Además se escribe `PERMISOS.md` con el perfil elegido en palabras y el recordatorio de que las puertas siguen vigentes.

## Runtime empaquetado por huellas

[`macos/RuntimeInstall.swift`](../macos/RuntimeInstall.swift) instala solo bytes empaquetados y verificados:

1. Lee `runtime-manifest.json`: un identificador de compilación (SHA-256 del inventario) y la huella SHA-256 de cada archivo de `runtime/`, `sb-extract`, `licenses/` y `THIRD_PARTY_NOTICES.md`. Rechaza rutas absolutas, `..` o fuera de esas carpetas.
2. Comprueba cada huella dentro de la aplicación.
3. Si `runtimes/<build>` ya existe, lo vuelve a validar y lo usa. Si no, copia a una carpeta temporal `.install-<uuid>`, valida, y la mueve a su sitio en una operación atómica. Si otro instalador ganó la carrera con la misma compilación, valida la suya y la usa.
4. Devuelve la ruta estable `runtimes/<build>/runtime/second-brain`, que es la que quedan apuntando los adaptadores.

Una huella alterada detiene la instalación con «Vuelve a descargar la aplicación; no se ha sustituido tu instalación». Las instancias y los originales nunca se mueven. Como cada compilación vive en su propia carpeta, actualizar la aplicación no rompe la configuración de un espacio que apunte a la anterior. [`scripts/check-macos-install.py`](../scripts/check-macos-install.py) lo comprueba con la aplicación construida.

## Qué deja en el espacio

`setup` escribe estos archivos de forma idempotente, con su huella registrada en `.second-brain-files.json`. Un archivo que la persona haya editado no se sobrescribe; `setup` falla con el nombre del archivo y no deja una escritura a medias.

| Archivo | Para qué |
|---|---|
| `METHOD.md` | El método: seis tramos, puertas y conducta. Ver [Recorrido](recorrido.md). |
| `AGENTS.md`, `CLAUDE.md` | Entrada de cada cliente: hablar con sencillez, leer `METHOD.md`, usar las herramientas `sb_*`. |
| `BIENVENIDA.md` | Guion de la primera conversación. |
| `PERMISOS.md` | Perfil elegido y qué significa (solo si hay perfil). |
| `.mcp.json` | Servidor MCP `second_brain` para Claude Code: el runtime estable con `--root <espacio>`, `--extractor` y `serve`. |
| `.claude/commands/empezar.md`, `continuar.md`, `sincronizar.md`, `bienvenida.md` | Comandos `/empezar`, `/continuar`, `/sincronizar` y `/bienvenida` de Claude Code. |
| `.claude/settings.json` | Perfil de permisos de Claude Code. |
| `.codex/config.toml` | Servidor MCP `second_brain` y perfil de permisos de Codex. |
| `.agents/skills/second-brain/SKILL.md` | Skill de proyecto para Codex (`$second-brain`). |

El servidor MCP ofrece además tres prompts a cualquier cliente que los muestre: `empezar`, `continuar` y `sincronizar`.

Archivos del propio espacio (no son adaptadores): `instance.json` (identidad de instancia y de dispositivo, carpeta de originales, configuración de sincronización), `state.sqlite3` con sus archivos WAL, `deliveries/` (copias legibles de las entregas), `scratch/` (temporales por encargo), `model-runs/` (pasos del ejecutor nativo), `exports/` (vistas Markdown bajo demanda) y `.sync-cache/` (caché del repositorio de datos). La carpeta de originales vive aparte: el runtime exige que no esté dentro del espacio ni el espacio dentro de ella, para que Dropbox nunca copie una base de datos abierta. Detalle en [Operación](operacion.md#dónde-vive-cada-cosa).

## Recuperación de un espacio

- **Desde la nube en otro Mac:** ruta C del instalador. Por debajo, `restore` exige una carpeta nueva y vacía, lee `data/identity.json` del repositorio, crea la instancia con la misma identidad y un dispositivo nuevo, configura la sincronización e importa los eventos. Los originales llegan por la carpeta de Dropbox indicada con `--vault`; mientras no lleguen, se declaran pendientes y el texto ya está disponible. Ver [Continuidad](continuidad.md#recuperar-en-otro-equipo).
- **Espacio en este Mac:** ruta D. No se toca la memoria; solo se reescriben los adaptadores.
- **Bienvenida:** si el espacio ya tiene perfil, el agente no repite la bienvenida (lo exige `METHOD.md` y lo comprueba `tests/test_method.py`).

## Diagnóstico

`second-brain --root <espacio> doctor` (o `sb_context doctor` desde el cliente) devuelve versión, versión de Python, sistema, integridad de SQLite leída con una conexión nueva de solo lectura, identidad de instancia, si la carpeta de originales está disponible y el estado de sincronización. Declara expresamente que la configuración y el saludo MCP no certifican la conducta del agente y que los permisos del cliente mandan. Más casos en [Operación](operacion.md).

## Reversión y desinstalación

No hay desinstalador automático. Para retirar Second Brain sin perder datos:

1. Cierra Claude Code y Codex.
2. Borra `Second Brain.app` de Aplicaciones y, si quieres, `~/Library/Application Support/Second Brain/runtimes/`.
3. En cada espacio, elimina los adaptadores que lista `.second-brain-files.json` (por ejemplo `.mcp.json`, `.codex/config.toml`, `.claude/`, `.agents/`) o solo las entradas `second_brain` si compartes esos archivos con otra configuración.
4. Conserva la carpeta del espacio y la de originales: contienen la memoria. Una exportación legible se obtiene con `sb_context export`.
5. Si conectaste GitHub, la credencial está en el llavero como contraseña de internet de `github.com` de tu cuenta; puedes revocar la aplicación OAuth desde los ajustes de GitHub.

Volver a una versión anterior del runtime es posible porque cada compilación vive en su carpeta; los adaptadores apuntan a la ruta exacta escrita por el último `setup`.

## Línea de comandos para desarrolladores

El mismo runtime se usa desde la terminal ([`second_brain/cli.py`](../second_brain/cli.py)). Desde el código fuente: `python3 -m second_brain`; dentro de la aplicación: el ejecutable `runtime/second-brain`.

| Orden | Qué hace |
|---|---|
| `--root R init [--vault V] [--identity ID]` | Crea una instancia vacía en una carpeta nueva. |
| `--root R setup [--client codex\|claude\|both] [--profile ask_first\|full_control\|never_ask]` | Escribe adaptadores y perfil. |
| `--root R restore --provider folder\|git --location L --authorization TEXTO [--branch main] [--vault V]` | Recupera una instancia desde un remoto. |
| `--root R doctor` | Diagnóstico. |
| `--root R sync` | Ejecuta una sincronización. |
| `--root R serve` | Servidor MCP por stdio. |
| `--root R migrate --from BÓVEDA_4.3.1 [--dry-run] [--originals copy\|link\|skip] [--vault V] [--user-source PATRÓN] [--report R]` | Migra una bóveda 4.3.1, abierta solo para lectura. Ver [Migración](migracion.md). |
| `--root R call GRUPO OPERACION [--data-file F]` | Llama a una operación con argumentos JSON (por defecto, desde la entrada estándar). |
| `--extractor RUTA` | Extractor de PDF, imagen y audio (`sb-extract`). |

Los errores se devuelven en JSON por la salida de error con código 2.

Compilar la aplicación:

```sh
python3 -m venv /tmp/sb-build
/tmp/sb-build/bin/python -m pip install pyinstaller==6.22.3
PATH=/tmp/sb-build/bin:$PATH sh scripts/build-macos.sh
```

Produce `dist/Second Brain.app`, `dist/Second-Brain-5.1.0-macos-arm64.zip` y `dist/Second-Brain-5.1.0.dmg`. `SB_BUILD_ROOT` y `SB_DIST_ROOT` cambian las carpetas de trabajo. Variables útiles del instalador para pruebas: `SB_INSTALL_SUPPORT` (carpeta de runtimes), `SB_SETUP_TEST_ROOT` (carpeta del espacio), `SB_SCREENSHOTS` (dibuja cada pantalla a PNG sin ejecutar nada).

## Migración desde 4.3.1

Second Brain 5.0 no trabaja directamente sobre una bóveda 4.3.1: la memoria se traslada a un espacio nuevo. La vía normal es el propio instalador (ruta E, «Ya tengo un espacio › En la versión anterior»). Lo que no debe hacerse es elegir la bóveda 4.3.1 como espacio existente en «En este Mac». La vía por línea de comandos es `second-brain migrate`, que abre la bóveda anterior solo para lectura, admite un ensayo en seco y deja un informe de ida y vuelta; su uso completo está en [Migración desde 4.3.1](migracion.md).

## Garantías y límites de la instalación

- **Garantizado por el código:** runtime verificado por huellas, escritura idempotente de adaptadores sin pisar ediciones de la persona, perfil persistente, `restore` en carpeta nueva con la misma identidad, carpeta de originales separada del espacio.
- **Depende del cliente:** que Claude Code respete `bypassPermissions` y `allow` del proyecto, que Codex cargue `.codex/config.toml` del proyecto (puede pedir marcarlo como de confianza), que Claude Code acepte el enlace `claude://code/new` con el mensaje prellenado.
- **Pendiente de prueba en un Mac real:** las rutas A–E completas con la interfaz, el flujo de dispositivo de GitHub hasta el primer envío, la ausencia de diálogos del llavero, la lectura de permisos TCC. Ver [Pruebas](pruebas.md#pruebas-pendientes-de-iván).

## Componente semántico 5.1

Consulta [búsqueda semántica local](busqueda-semantica.md) para preparación, estado, lotes, modelos, licencias y reversión. Los vectores y pesos son locales y reconstruibles; no se sincronizan como eventos. El núcleo sin extra sigue funcionando con búsqueda textual. El instalador semántico incluye componentes adicionales y el modelo.
