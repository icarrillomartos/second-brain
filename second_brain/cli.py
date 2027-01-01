import argparse
import json
import sys
import sqlite3
from .store import BrainError, Store
from .api import Brain
from .mcp import serve
from .setup import CLIENT_CHOICES


def main():
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Second Brain runtime — normally invoked by your conversational client")
    parser.add_argument("--root", required=True)
    parser.add_argument("--expected-instance", help="Rechaza una identidad distinta antes de abrir la memoria")
    parser.add_argument("--extractor")
    parser.add_argument("--read-only", action="store_true", help="Consulta sin cambios, mantenimiento ni sincronización implícitos")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init"); init.add_argument("--vault"); init.add_argument("--identity")
    sub.add_parser("serve"); sub.add_parser("doctor")
    hook = sub.add_parser("hook")
    hook.add_argument("--event", choices=["session_start", "user_request", "session_close"], required=True)
    hook.add_argument("--client", choices=["claude", "codex", "antigravity"], required=True)
    setup = sub.add_parser("setup"); setup.add_argument("--client", choices=CLIENT_CHOICES, default="both")
    setup.add_argument("--profile", choices=["ask_first", "full_control", "never_ask"], default=None)
    service = sub.add_parser("sync-service", help="Preparar, activar, consultar o retirar el servicio independiente de sincronización")
    service.add_argument("action", choices=["install", "activate", "status", "uninstall"])
    service.add_argument("--python", help="Ejecutable Python del entorno instalado del producto")
    for action in ("antigravity-register", "antigravity-unregister"):
        registration = sub.add_parser(action)
        registration.add_argument("--plugins-dir", required=True, help="Directorio personal de plugins observado en el cliente")
    sub.add_parser("sync")
    recover = sub.add_parser("restore"); recover.add_argument("--provider", choices=["folder", "git"], required=True)
    recover.add_argument("--location", required=True); recover.add_argument("--authorization", required=True); recover.add_argument("--branch", default="main")
    recover.add_argument("--vault", default=None, help="Carpeta compartida de originales (por ejemplo dentro de Dropbox)")
    call = sub.add_parser("call"); call.add_argument("group"); call.add_argument("operation"); call.add_argument("--data-file", default="-")
    migrate = sub.add_parser("migrate", help="Migrar una bóveda Second Brain 4.3.1 (solo lectura) a esta instancia")
    migrate.add_argument("--from", dest="source", required=True); migrate.add_argument("--dry-run", action="store_true")
    migrate.add_argument("--originals", choices=["clone", "copy", "link", "skip"], default="clone"); migrate.add_argument("--vault", default=None)
    migrate.add_argument("--user-source", action="append", default=[]); migrate.add_argument("--report", default=None)
    migrate.add_argument("--user-source-declaration", default=None); migrate.add_argument("--only-originals", action="store_true")
    args = parser.parse_args()
    brain = None
    try:
        # `--read-only` is a CLI-wide contract, not just an API surface flag.
        # These commands mutate before a Brain(readonly=True) is constructed.
        mutating_commands = {"init", "setup", "restore", "migrate",
                             "antigravity-register", "antigravity-unregister", "sync"}
        if args.read_only and (args.command in mutating_commands or
                               args.command == "sync-service" and args.action != "status"):
            raise BrainError("El modo de solo consulta no permite esta operación.", code="read_only")
        if args.expected_instance is not None:
            from .antigravity import instance_identity
            instance_identity(args.root, args.expected_instance)
        if args.command == "init":
            store = Store.create(args.root, args.vault, args.identity)
            value = {"instance": store.config["instance"], "root": str(store.root), "vault": str(store.vault), "local": True}; store.close()
        elif args.command == "restore":
            from .sync import restore
            value = restore(args.root, args.provider, args.location, args.authorization, args.branch, args.vault)
        elif args.command == "setup":
            from .setup import setup
            value = setup(args.root, args.client, profile=args.profile)
        elif args.command == "sync-service":
            from .coordinator import SyncCoordinator, install_service, uninstall_service
            service_store = Store(args.root, readonly=True)
            try:
                enabled = service_store.config.get("sync", {}).get("enabled", False)
            finally:
                service_store.close()
            if args.read_only and args.action != "status":
                raise BrainError("El modo de solo consulta no permite cambiar el servicio de sincronización.")
            if args.action in {"install", "activate"} and not enabled:
                raise BrainError("La continuidad está desactivada; configura explícitamente la sincronización antes de instalar el servicio.")
            if args.action == "status":
                value = SyncCoordinator(args.root).status()
            elif args.action == "uninstall":
                value = uninstall_service(args.root, python=args.python)
            else:
                value = install_service(args.root, python=args.python, activate=args.action == "activate")
        elif args.command in ("antigravity-register", "antigravity-unregister"):
            from .antigravity import register, unregister
            value = (register if args.command == "antigravity-register" else unregister)(args.root, args.plugins_dir)
        elif args.command == "migrate":
            from .migrate import migrate as run_migration
            value = run_migration(args.source, args.root, args.vault, args.originals, args.dry_run, args.user_source, args.report,
                                  args.user_source_declaration, args.only_originals)
        else:
            brain = Brain(args.root, args.extractor, readonly=args.read_only or args.command == "hook")
            if args.command == "hook":
                from .lifecycle import hook_response
                print(json.dumps(hook_response(brain, args.event, args.client), ensure_ascii=False))
                return
            if args.command == "serve":
                serve(brain); return
            if args.command == "doctor":
                value = brain.doctor()
            elif args.command == "sync":
                value = brain.sync.run()
            else:
                if args.data_file == "-":
                    data = json.load(sys.stdin)
                else:
                    with open(args.data_file, encoding="utf-8") as file:
                        data = json.load(file)
                value = brain.call(args.group, args.operation, data)
        print(json.dumps(value, ensure_ascii=False, indent=2))
    except (BrainError, OSError, ValueError, sqlite3.Error) as exc:
        print(json.dumps({"error": str(exc), "complete": False}, ensure_ascii=False), file=sys.stderr)
        sys.exit(2)
    finally:
        if brain:
            brain.store.close()


if __name__ == "__main__":
    main()
