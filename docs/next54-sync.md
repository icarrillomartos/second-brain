# Coordinador de sincronización Next 5.4

La sincronización se ejecuta en un servicio por instancia. Los clientes pueden crear una solicitud durable y consultar estado; esas operaciones no esperan a Git ni a Dropbox. El coordinador agrupa cambios locales durante 30 segundos, procesa lotes de hasta 200 eventos y vuelve a comprobar el remoto cada 300 segundos cuando no hay cola. Las solicitudes prioritarias empiezan de inmediato. La espera predeterminada de entrega es de 5 segundos y ninguna espera de cliente supera 30 segundos. Vencer una espera no cancela el trabajo de fondo.

## Interfaz Python

```python
from second_brain.coordinator import SyncCoordinator

coordinator = SyncCoordinator(instance_root)
coordinator.start()
request = coordinator.request("cambios de este encargo")
delivery = coordinator.request("entrega", priority=True)
handoff = coordinator.prepare_handoff(request_id="handoff-unique-id")
delivery_state = coordinator.wait(delivery["request_id"], timeout=5) if delivery.get("queued") else delivery
handoff_request = handoff["request"]
handoff_state = coordinator.wait(handoff_request["request_id"], timeout=30) if handoff_request.get("queued") else handoff_request
state = coordinator.status()
coordinator.close()
```

Espera por un resultado solo cuando la respuesta tenga `queued: true`; `busy` o un bloqueo no encolan trabajo y no deben pasarse a `wait`. `Sync.run()` y `Sync.status()` se conservan para compatibilidad. Un ciclo fija los IDs de outbox antes de la red y confirma solo esos IDs. El transporte Git usa eventos inmutables y mantiene los objetos en la carpeta de originales; si no existe prueba del proveedor, el estado no acredita subida a la nube. El servicio nunca sincroniza el archivo SQLite abierto.

La operación MCP `sb_sync run` solicita el trabajo al coordinador; no inicia red dentro del cliente. `begin`, cierre y avisos automáticos conservan un bloqueo por permisos o integridad. Tras corregir su causa, una solicitud explícita `run` o `handoff` permite volver a intentarlo. Una petición prioritaria permanece pendiente hasta terminar sus páginas de salida y entrada. Un traspaso conserva su manifiesto como observación técnica, separado de las notas recuperables.

La instalación se prepara sin activarla. `second-brain setup` activa el servicio solo cuando la instancia ya tiene sincronización configurada y habilitada. La interfaz CLI permite administrar el ciclo manualmente:

```python
from second_brain.coordinator import install_service, uninstall_service
definition = install_service(instance_root, activate=False)  # prepara solamente
active = install_service(instance_root, activate=True)       # registra y arranca el servicio de usuario
# uninstall_service(instance_root) elimina solo una definición que coincida con esta instancia
```

En CLI: `second-brain --root PATH sync-service install|activate|status|uninstall`. `install` prepara la definición; `activate` la registra y arranca, solo si `sync.enabled` ya es verdadero; `status` es local y no inicia red; `uninstall` retira el servicio y conserva la configuración y cola local.

La cola está en `.sync-coordinator.json` y se conserva al reiniciar. El cerrojo de propietario impide dos coordinadores simultáneos para una instancia; no debe borrarse manualmente. El cerrojo de sincronización existente mantiene la exclusión con clientes compatibles que todavía llamen directamente a `Sync.run()`.

## macOS (servicio de usuario)

Instala el producto en un entorno estable y ejecuta el servicio con el mismo Python/paquete que usan los clientes. El identificador debe ser único por instancia. Un agente de usuario se inicia al iniciar sesión y se recupera al morir el proceso:

```xml
<!-- ~/Library/LaunchAgents/com.secondbrain.sync.<instance>.plist -->
<plist version="1.0"><dict>
  <key>Label</key><string>com.secondbrain.sync.<instance></string>
  <key>ProgramArguments</key><array><string>/path/to/python3-venv</string><string>-c</string><string>from second_brain.coordinator import main; main(['--root', '/path/to/instance'])</string></array>
  <key>RunAtLoad</key><true/><key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>/path/to/instance/sync-service.log</string>
  <key>StandardErrorPath</key><string>/path/to/instance/sync-service-error.log</string>
</dict></plist>
```

`install_service(..., activate=True)` validates the instance-specific label, bootstraps the generated definition, enables it, and starts it. `uninstall_service(...)` boots it out and removes only a matching definition. Verify the Python path and instance root before activation. Installing the service does not enable the sync configuration in `instance.json`.

Una prueba temporal anterior de LaunchAgent que ejecutaba `/bin/sh` y `cat` fue denegada por permisos; no ejerció el coordinador Python de 5.4.0 ni el código de 5.4.1. Una respuesta exitosa de `activate`, `sync.enabled=true` o un PID de LaunchAgent no demuestra que el worker haya abierto la instancia ni completado sincronización. Verifica un estado fresco con `coordinator=running` y un intento actual que haya procesado la cola esperada; la presencia de eventos en outbox o un ACK anterior no sustituye esa observación. En macOS, el Python del runtime puede recibir una solicitud de acceso a Documents: espera la decisión real del sistema y la persona, no cambies TCC ni uses otro ejecutor para rodear un rechazo. Las pruebas de procesos iniciados desde una terminal no sustituyen la comprobación del servicio instalado.

## Windows (Task Scheduler)

`install_service(..., activate=False)` writes the per-user Task Scheduler XML definition. With `activate=True`, it registers and starts the task. The task uses **At log on**, restarts after failures, runs only under the current user, and ignores duplicate instances. It first queries an existing deterministic task name and refuses to replace it unless its command and instance root match. `uninstall_service(...)` verifies the same ownership before ending and deleting it. Action:

```powershell
Program: C:\path\to\python.exe
Arguments: -c "from second_brain.coordinator import main; main(['--root', r'C:\path\to\instance'])"
```

The generated task runs only while the user is logged on so it uses that user's Git credentials and Dropbox folder. Do not configure multiple tasks for one instance. The coordinator's owner lock rejects a duplicate, while its durable queue resumes after restart. Windows registration has command-mock coverage; native Windows task registration and recovery behavior still require validation on Windows.

## States and limits

`request()` reports a queued request, not a remote success. `status()` separates the current outbox/object state from the service request. Folder presence proves local observation only; provider-side arrival is unverified. Authentication, integrity, and conflict errors are retained and marked blocked instead of retried as a tight loop. Other failures use bounded exponential backoff with jitter. No cycle calls a model.

The service owns only event synchronization. It does not implement a second Dropbox uploader, guarantee cloud arrival, or certify another computer's freshness. The handoff manifest must retain an immutable event cut and dependency/resource hashes, and remains unverified until each required provider channel has evidence.
