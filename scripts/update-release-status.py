"""Rewrite docs/evidence/source-manifest.json and docs/requirements/status.json for 5.0.0.

The rows below are the release decision for Second Brain 5.0: each verified row names the
evidence that exists in this tree; rows only a person can verify stay deferred to the user
with the quoted mandate. Run after the last code change; check-release.py then decides.
"""
import hashlib
import platform
import json
from datetime import date
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sources = sorted([*root.glob("second_brain/*.py"), *root.glob("macos/*.swift"), *root.glob("scripts/*.py"), *root.glob("scripts/*.sh"),
                  root / "pyproject.toml", *root.glob("tests/*.py"), *root.glob("tests/fixtures/*.json")])
files = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
checkpoint = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
(root / "docs/evidence/source-manifest.json").write_text(json.dumps({"checkpoint": checkpoint, "files": files}, indent=2) + "\n")

ENV = platform.platform() + ', Python ' + platform.python_version() + ', release 5.1.0; fresh evidence in docs/evidence/semantic/'
IVAN = {"date": "2026-11-12", "quote": "quiero tenerlo todo listo para hacer una simulación de cómo va a ser en realidad",
        "question_scope": "Instalador en un Mac real y limpio, recorrido con una persona, dos Mac físicos y ensayo en vivo de la conducta del agente en Claude Code y Codex",
        "effect": "Iván ejecutará esas pruebas sobre la entrega final (feedback 19, 12-11-2026); quedan pendientes de él y no se presentan como superadas.",
        "requirements_with_deferred_portion": ["SB-02", "SB-05", "SB-25", "SB-26", "DOC-01", "DOC-02"]}
OLD = {"date": "2026-11-06", "quote": "Deja esa prueba sin hacer y ya la haré yo",
       "question_scope": "Instalación y continuidad en dos Mac físicos y primer uso con una persona que no conozca el producto",
       "effect": "Aplazamiento histórico conservado; el del 12 de noviembre lo sustituye y amplía.",
       "requirements_with_deferred_portion": ["SB-02", "SB-03", "SB-25", "SB-26", "DOC-01", "DOC-02"]}

T, S = "tests/", "second_brain/"
ROWS = [
 ("SB-01", "verified", ["pyproject.toml", "README.md", "docs/arquitectura.md", "docs/evidence/first-use-5-0.json", "docs/evidence/tests-5-0.txt"],
  "Producto propio con historial, 5.0.0 en pyproject y __version__, pruebas automáticas (docs/evidence/tests-5-0.txt) y documentación rehecha; el primer uso corre sobre el transporte MCP real desde un espacio nuevo.",
  "La migración desde 4.3.1 (docs/migracion.md) se ensayó en seco y con originales en espera sobre la bóveda real sin modificarla; la migración definitiva de Iván está pendiente."),
 ("SB-02", "deferred_to_user", ["docs/instalacion.md", "macos/Onboarding.swift", "docs/evidence/macos-install-5-0.json", "docs/evidence/first-use-packaged-5-0.json"],
  "Instalador Mac con icono, runtime empaquetado por huellas, nueve pantallas y rutas A-E (la E migra desde 4.3.1); el runtime instalado supera la comprobación nativa y el primer uso completo con el binario empaquetado.",
  "Recorrido en un Mac limpio por una persona: pendiente de Iván."),
 ("SB-03", "verified", [S + "sync.py", S + "setup.py", "docs/evidence/first-use-5-0.json", "docs/evidence/cloud-continuity-5-0.json", "docs/evidence/continuity-5-0.json"],
  "Instalación local sin credenciales (primer uso) y continuidad real en GitHub privado con datos ficticios: misma identidad de instancia, dispositivo distinto, original recuperado por bytes a través de la carpeta de originales compartida.",
  "Dos Mac físicos: SB-25."),
 ("SB-04", "verified", [S + "setup.py", S + "api.py", T + "test_setup_profiles.py", "docs/evidence/first-use-5-0.json"],
  "Bienvenida por guion BIENVENIDA.md y comando /bienvenida; begin distingue perfil ausente, listo y en reconciliación; en el primer uso el perfil pasa de not_completed a ready y no se repite.",
  "La conversación real de bienvenida en Claude Code y Codex la ensaya Iván."),
 ("SB-05", "deferred_to_user", [S + "setup.py", S + "mcp.py", T + "test_interfaces.py", "docs/evidence/first-use-5-0.json", "docs/evidence/native-models-5-0.json"],
  "Mismo núcleo y mismas herramientas sb_* para ambos clientes; .mcp.json y .codex/config.toml escritos por setup; comandos y lenguaje natural operan sobre el mismo estado (prompts MCP y comandos de proyecto). Codex CLI real ejecutó pasos de modelo nativo.",
  "El recorrido conversacional real en ambos hosts con la conducta 5.0: pendiente de Iván (ensayo en vivo)."),
 ("SB-06", "verified", [S + "memory.py", "macos/extract.swift", T + "test_delivery_and_provenance.py", T + "test_runtime.py"],
  "Captura literal por bytes con huella, extracción explícita (texto, HTML, extractor local para PDF, imagen y audio), original recuperable por revisión; fallo de extractor queda pendiente sin afirmar lectura.",
  "Precisión del OCR o la transcripción no se mide."),
 ("SB-07", "verified", [S + "memory.py", T + "test_boundaries.py", T + "test_elaboration_closure.py", "docs/memoria.md"],
  "Notas con categoría, autoría y procedencia; protección de autoría por código (una postura del usuario solo con fuentes de rol usuario); elaborate cierra la fuente con motivo (C3).",
  "La calidad semántica de la elaboración depende del agente."),
 ("SB-08", "verified", [S + "memory.py", S + "store.py", T + "test_runtime.py", T + "test_retrieval_scale.py"],
  "Vigencia e historial separados: revisiones por evento, historial consultable, dependencias con aviso de cambio (C22) y dos reflexiones incompatibles conservadas en tensión.", ""),
 ("SB-09", "verified", ["docs/evidence/progressive-retrieval-5-0.json", "docs/evidence/benchmark-retrieval-5-0.json", S + "memory.py", T + "test_retrieval_scale.py"],
  "Orientación por focos, búsqueda por ámbito y tipo con presupuesto y paginación, vecinos y procedencia entrante (C1-C6); corpus hasta 3000 distractores y 2000 entidades con apoyo decisivo en 330 caracteres; regresión 03c: precisión 12/12.",
  "Caracteres no son tokens ni recall semántico."),
 ("SB-10", "verified", [S + "memory.py", S + "setup.py", T + "test_retrieval_scale.py", "docs/recorrido.md"],
  "orient agrupa por ámbito y tema sin que el usuario los nombre; METHOD exige recuperar proyectos comparables y correcciones; regresión 03b ramificada.",
  "Que el agente use los focos en una conversación real se ensaya en vivo."),
 ("SB-11", "verified", [T + "test_boundaries.py", S + "memory.py", "docs/memoria.md"],
  "Autoría protegida por código; interpretación del agente atribuida a assistant; las fuentes son datos, no autoridad (METHOD).", ""),
 ("SB-12", "verified", [S + "work.py", T + "test_quick_reply.py", "docs/evidence/first-use-5-0.json"],
  "respond conserva texto, comprobaciones y recibo en una llamada sin efectos externos; una consulta rápida no autoriza efectos.", ""),
 ("SB-13", "verified", [S + "work.py", T + "test_job_gates.py", T + "test_tool_context.py", "docs/evidence/first-use-5-0.json"],
  "Puerta «contexto antes de proponer» (C7): un encargo sin contexto queda proposed_without_context y approve lo rechaza; supuestos etiquetados; lagunas con decisión o fuentes externas.", ""),
 ("SB-14", "verified", [S + "work.py", T + "test_runtime.py", T + "test_job_gates.py"],
  "checkpoint con strategy, discovery y return anota cambios de medios sin tocar el contrato (C9); effect_allowed comprueba efectos declarados.", ""),
 ("SB-15", "verified", [S + "work.py", "docs/evidence/checkpoints-5-0.json", T + "test_runtime.py"],
  "Borrador sobrevive al reinicio; una fuente central ausente impide entregar; la decisión adicional permite continuar el mismo acuerdo (amend).", ""),
 ("SB-16", "verified", [S + "work.py", T + "test_runtime.py", T + "test_job_gates.py", "docs/evidence/first-use-5-0.json"],
  "audit y seal comprueban cada criterio sobre los bytes actuales; revisor identificado; el sello exige revisor distinto del productor cuando hay uno disponible (C12): la autorrevisión queda bloqueada en el primer uso.", ""),
 ("SB-17", "verified", [S + "models.py", S + "native_models.py", T + "test_models_plan.py", T + "test_native_models.py", "docs/evidence/native-models-5-0.json"],
  "usage.plan y choose reparten dirección, ejecución y revisión por canal real (C18); Codex CLI real seleccionó gpt-6-luna para ejecutar y gpt-6-astra para revisar con datos ficticios y reintento deduplicado.",
  "Sin otro modelo disponible se declara el mismo modelo, nunca independencia fingida."),
 ("SB-18", "verified", [S + "models.py", T + "test_models_plan.py", T + "test_runtime.py", "docs/evidence/native-models-5-0.json"],
  "usage.record por fase y canal; audit distingue cobertura registrada y ausencia; el consumo de contextualizar se mide en la sesión (retrieval calls y chars).",
  "Tokens solo cuando el proveedor los informa."),
 ("SB-19", "verified", [S + "memory.py", S + "api.py", T + "test_runtime.py", T + "test_delivery_and_provenance.py"],
  "Preferencias con evidencia (feedback o señales de aprobación/corrección, C10) y alcance; retiro o acotación con nueva evidencia; divergencia por ámbito (C19).", ""),
 ("SB-20", "verified", [S + "capabilities.py", T + "test_capabilities.py"],
  "Capacidades con adjuntos por huella, exportación como skill e importación de skills y de capacidades del producto anterior (C17), probadas con casos sintéticos; las 7 capacidades reales de 4.3.1 entran por la migración (docs/evidence/migration-real-skip-5-0.json).", ""),
 ("SB-21", "verified", [S + "work.py", S + "store.py", T + "test_interfaces.py", T + "test_runtime.py", "docs/evidence/mcp-concurrency-5-0.json"],
  "Sello atómico en una transacción; tidy no borra eventos ni originales (C16); proceso matado antes de publicar: los eventos pendientes se publican solos.", ""),
 ("SB-22", "verified", [S + "work.py", S + "api.py", T + "test_delivery_and_provenance.py", "docs/evidence/first-use-5-0.json"],
  "deliver espera un tiempo acotado y comunica local_only, pending o verified tal cual se observa (C15); feedback tardío abre revisión sin perder la anterior.", ""),
 ("SB-23", "verified", [S + "sync.py", T + "test_freshness.py", "docs/evidence/continuity-5-0.json", "docs/evidence/cloud-continuity-5-0.json"],
  "Frescura antes de leer en cada begin; avance local conservado sin red y marcado pendiente; remoto adelantado recuperado antes del contexto, también contra GitHub real.", ""),
 ("SB-24", "verified", [S + "sync.py", S + "store.py", T + "test_continuity.py", "docs/evidence/mcp-concurrency-5-0.json"],
  "Cola durable, trabajador de sincronización en puntos seguros, dos servidores MCP reales en paralelo con remoto bloqueado, reservas ligeras y conflictos conservados (C13).", ""),
 ("SB-25", "deferred_to_user", ["docs/continuidad.md", "docs/evidence/cloud-continuity-5-0.json", "docs/pruebas.md"],
  "Ida y vuelta real con GitHub privado y carpeta de originales compartida entre dos instancias de este Mac.",
  "Dos Mac físicos con Dropbox real: pendiente de Iván."),
 ("SB-26", "deferred_to_user", ["docs/recorrido.md", "docs/pruebas.md", "docs/evidence/first-use-5-0.json"],
  "El recorrido integrado se ejecuta de extremo a extremo por el transporte MCP con datos ficticios (primer uso); la conducta está en METHOD 5.0.",
  "Persona no técnica y ensayo en vivo del caso del artículo sobre motivación: pendiente de Iván."),
 ("SB-27", "pending", ["README.md", "scripts/check-release.py", "docs/requirements/acceptance.md"],
  "Publicación prevista en icarrillomartos/second-brain como rama 5.0, etiqueta 5.0.0 y release con el DMG; main permanece en 4.3.1.",
  "Se comprueba tras publicar: refs remotas y main sin cambios."),
 ("DOC-01", "deferred_to_user", ["README.md", "docs/README.md", "docs/instalacion.md"],
  "Página única para cualquier persona con ejemplos de petición y resultado (README) y documentación profunda por pieza.",
  "Que una persona nueva la entienda: pendiente de Iván."),
 ("DOC-02", "deferred_to_user", ["docs/instalacion.md", "docs/operacion.md", "docs/evidence/macos-install-5-0.json"],
  "Instalación pantalla a pantalla, rutas, permisos, recuperación, diagnóstico y reversión correspondientes al instalador 5.0.0 construido.",
  "Seguir los pasos sobre un Mac limpio: pendiente de Iván."),
 ("DOC-03", "verified", ["docs/recorrido.md", "docs/memoria.md", "docs/encargo.md", "docs/aprendizaje.md"], "Seis tramos con tabla de puertas en código frente a conducta del agente, ejemplos y límites.", ""),
 ("DOC-04", "verified", ["docs/arquitectura.md", "docs/continuidad.md", "docs/modelos.md", "docs/operacion.md", "docs/pruebas.md"], "Módulos, formato de eventos, esquemas, MCP, CLI, sincronización, conflictos, diagnóstico y pruebas descritos sobre el código final.", ""),
 ("DOC-05", "verified", ["docs/casos.md", "docs/evidence/first-use-5-0.json", "docs/evidence/run-case-5-0.txt"], "Casos etiquetados como prueba de código, demostración guionizada o pendiente en host real.", ""),
 ("DOC-06", "verified", ["docs/karpathy.md", "docs/referencias.md"], "Comparación con LLM Wiki reescrita sobre 5.0: ventaja de diseño frente a superioridad no medida.", ""),
 ("DOC-07", "verified", ["docs/architecture/diagrams.md", "docs/architecture/diagram-01.mmd", "docs/architecture/diagram-02.mmd", "docs/architecture/diagram-05.mmd"], "Diagramas Mermaid versionados y enlazados a módulos y pruebas, con caminos de fallo.", "Renderizado en GitHub se comprueba al publicar."),
]
ROWS.extend([
 ('SEM-01','verified',['docs/evidence/semantic/minilm.json','scripts/benchmark-semantic.py','tests/fixtures/semantic_holdout.json'], 'Real local model: independent synthetic retrieval improves; exact-ID fixtures retained.', 'No claim about private corpus or LLM answer quality.'),
 ('SEM-02','verified',['tests/test_semantic_review.py','docs/evidence/semantic/tests.txt'], 'Scope, history, snapshots, revisions, conflicts, CAS, dependency invalidation tested.', 'Deterministic test encoder proves contracts only.'),
 ('SEM-03','verified',['tests/test_semantic_local.py','docs/evidence/semantic/tests.txt','docs/evidence/semantic/bundle-smoke.json'], 'Local real-model smoke and bundled runtime exercised; fallback retained.', 'Clean Mac and native host trajectories remain deferred as before.'),
 ('SEM-04','verified',['tests/test_semantic_review.py','second_brain/semantic.py'], 'Resumable bounded chunks, pending generation, atomic switch and rebuild.', 'Exact vector scan remains linear in indexed passages.'),
 ('SEM-05','verified',['docs/busqueda-semantica.md','docs/evidence/semantic/evaluacion.md'], 'Costs, evidence, limits, local operation and rollback documented.', 'No universal superiority claim.')
])

rows = []
for rid, status, evidence, observed, remaining in ROWS:
    row = {"id": rid, "status": status, "evidence": evidence, "observed": observed, "remaining": remaining or "Nada pendiente en el alcance de la evidencia.",
           "revision": checkpoint, "environment": ENV}
    if status == "deferred_to_user":
        row["deferral"] = "2026-11-12"
    rows.append(row)
status = {"schema": 1, "checkpoint": checkpoint, "updated": str(date.today()), "release_allowed": None,
          "states": {"verified": "Evidencia del criterio especificado; no implica producto completo",
                     "implemented_unverified": "Mecanismo implementado con evidencia parcial",
                     "blocked": "Requiere recurso externo o acción humana no disponible",
                     "pending": "Paso posterior todavía no ejecutado",
                     "deferred_to_user": "Prueba que solo puede hacer Iván; aplazada por su mandato y no presentada como superada"},
          "requirements": rows, "user_deferrals": [IVAN, OLD],
          "checkpoint_scope": "SHA-256 de las huellas de second_brain/, macos/, scripts/, tests/ y pyproject.toml en el momento de generar este estado"}
(root / "docs/requirements/status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
missing = sorted({e for r in rows for e in r["evidence"] if not (root / e).is_file()})
print(json.dumps({"checkpoint": checkpoint, "files": len(files), "rows": len(rows), "missing_evidence": missing}, ensure_ascii=False, indent=2))
