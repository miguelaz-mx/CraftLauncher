import argparse
import sys


def cli_prepare(args) -> int:
    from core.accounts import add_account
    from core.http import make_session
    from core.launch import prepare_launch, run_launch
    from core.settings import load_settings
    from core.sysutil import describe_error

    config = load_settings()
    try:
        account = add_account(args.user)
        plan = prepare_launch(
            config,
            account,
            args.version,
            use_fabric=args.fabric,
            fabric_loader=args.loader or "",
            log=print,
            progress=lambda *a, **k: None,
            session=make_session(),
        )
    except (ValueError, RuntimeError, KeyError, OSError) as exc:
        print(f"Error: {describe_error(exc)}", file=sys.stderr)
        return 1
    except Exception as exc:  # red, JSON inesperado, etc.
        print(f"Error: {describe_error(exc)}", file=sys.stderr)
        return 1
    print("\n=== COMANDO ===")
    print(" ".join(plan.command))
    print("=== /COMANDO ===")
    if not args.play:
        return 0
    handle = None
    try:
        handle = run_launch(plan, log=print)
        return handle.wait()  # termina cuando se cierra el juego (antes quedaba un bucle infinito)
    except KeyboardInterrupt:
        print("\nInterrumpido; cerrando el juego...")
        if handle:
            handle.terminate()
        return 130
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="CraftLauncher - lanzador de Minecraft Java no premium")
    parser.add_argument("--version", help="ID de versión (ej: 1.20.1)")
    parser.add_argument("--user", default="Steve", help="Nombre de jugador offline")
    parser.add_argument("--fabric", action="store_true", help="Usar Fabric")
    parser.add_argument("--loader", default="", help="Versión de Fabric Loader")
    parser.add_argument("--play", action="store_true", help="Lanzar el juego (CLI)")
    parser.add_argument("--gui", action="store_true", help="Forzar interfaz gráfica")
    args = parser.parse_args()

    if args.version and not args.gui:
        return cli_prepare(args)

    try:
        from core.gui.app import run_app
    except ImportError as exc:
        print(f"No se pudo cargar la interfaz gráfica: {exc}", file=sys.stderr)
        print("Instala las dependencias: pip install -r requirements.txt", file=sys.stderr)
        print("En Linux también puede hacer falta tkinter: sudo apt install python3-tk", file=sys.stderr)
        return 1
    run_app()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
