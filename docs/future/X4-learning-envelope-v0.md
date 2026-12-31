# X4: sobre futuro de aprendizaje v0

Estado: contrato de diseño y fixtures ficticios. No hay transporte ni ingestión remota implementados por este documento.

## Propósito y límites

El sobre v0 transporta propuestas de aprendizaje acotadas de un hilo cliente a un futuro núcleo autoritativo. No es una copia de la conversación, no consolida conocimiento y no convierte una propuesta en una preferencia activa. El futuro receptor deberá conservar origen, ámbito, fuentes y condiciones para que una consolidación posterior pueda decidir qué hacer.

Un envío solo puede crearse como respuesta a una petición explícita de la persona y debe limitarse al material que esa petición autoriza. Un hilo no enviará paquetes por iniciativa propia. El sobre declara quién pidió el envío y qué ámbito se autorizó, pero esos campos son afirmaciones del cliente hasta que el transporte futuro aporte una prueba de autenticación. No se elevarán a identidad autenticada por estar presentes en JSON.

## Forma experimental

El sobre v0 es JSON UTF-8 más fuentes de texto UTF-8. Cada archivo textual del paquete, incluido el manifiesto, mide como máximo 200 KiB. Este límite experimental no aplica a originales multimedia de Next 5.4: el sobre no contiene audio, vídeo, imágenes ni binarios. Una futura versión puede definir referencias a esos materiales bajo controles distintos; v0 los rechaza.

```json
{
  "schema": "future-learning-envelope/0",
  "id": "2026-01-15-demo-regla",
  "origin": {
    "client": "codex",
    "thread": "demo sintetico de una correccion",
    "project": "proyecto-ficticio",
    "date": "2026-01-15",
    "role": "worker",
    "authentication": {"state": "unverified_claim", "method": null}
  },
  "request": {
    "requested_by": "Persona Ejemplo",
    "request_id": "demo-request-01",
    "authorized_scope": ["proyecto-ficticio"]
  },
  "sources": [
    {"id": "S01", "role": "person_literal", "name": "persona.txt", "text": "Texto literal ficticio.", "sha256": "..."},
    {"id": "S02", "role": "agent_reported", "name": "relato.txt", "text": "Resultado observado por el agente.", "sha256": "..."}
  ],
  "proposals": []
}
```

Campos obligatorios del manifiesto:

- `schema`, `id`, `origin`, `request`, `sources` y `proposals`.
- `origin.client`, `thread`, `project`, `date` y `role` se declaran de forma honesta. `authentication.state` indica `unverified_claim` si el transporte no probó la identidad; `method` es `null` en ese caso.
- `request.requested_by`, `request_id` y `authorized_scope` registran la petición y su límite. Son prueba de intención declarada, no autenticación.
- Cada fuente tiene identidad, rol, nombre, texto literal y SHA-256 sobre sus bytes UTF-8. Roles v0: `person_literal`, `agent_reported` y `external`. El texto atribuido a una persona solo es válido si una extracción determinista lo conservó literalmente; una paráfrasis o recuerdo del agente usa `agent_reported`.
- Cada propuesta declara `id`, `title`, `body`, `scope`, `conditions` y `citations`. `conditions` contiene `problem`, `tried`, `worked`, `repeat_when` y `not_applicable_when`. Cada cita identifica una fuente y una subcadena literal exacta de ella.

El paquete se rechaza completo si hay un campo obligatorio ausente o inválido, ID duplicado, fuente/cita o SHA-256 incorrectos, ámbito fuera de la autorización declarada, tamaño excedido, multimedia, indicios de secretos o datos ajenos a la petición. El futuro receptor primero valida todos los archivos y referencias y después inicia una transacción de ingestión; un rechazo no deja fuentes, propuestas ni registros parciales. La clave de deduplicación es `(sender principal autenticado, envelope.id)`. Hasta que exista autenticación real, el emisor solo puede declararse y no obtiene un namespace confiable; un receptor de piloto debe rechazar o aislar esos sobres sin atribuirlos a una persona autenticada.

## Compatibilidad con el diseño existente

El formato de este fixture adapta las distinciones útiles de `especificacion-paquete.md` del ZIP de entrega: manifiesto, fuentes separadas, roles de atribución, condiciones, citas literales, huellas y límite textual de 200 KiB. No copia paquetes, corpus, nombres, citas ni rutas privadas. X4 añade que la autorización pertenece a la petición concreta y que la identidad autenticada no se infiere del manifiesto.

## No implementado ni demostrado

No se implementan envío, buzón, red, autenticación, permisos remotos, validación de secretos, límite de bytes en un receptor, transacción atómica real, deduplicación operativa ni consolidación. Las fixtures solo enseñan una forma válida y un caso inválido para una futura implementación. No prueban transporte, recepción, identidad, seguridad, calidad de aprendizaje ni operación entre dos equipos.
