import argparse, getpass, platform, shutil, sqlite3, sys
from pathlib import Path
import pydantic
from . import assets, server, manuals, controller
from .config import connect, root, active, settings
from .zim_reader import Reader
from .ranking import clean


def status():
    if server.running():
        server.client(touch=False)
        print("Ready. Schema probe passed.")
    else:
        server.free_port()
        print("Stopped")


def doctor(db):
    print(
        platform.machine(),
        sys.version.split()[0],
        "Pydantic",
        pydantic.__version__,
        "SQLite",
        sqlite3.sqlite_version,
    )
    print(root, "free GiB", round(shutil.disk_usage(root).free / 2**30, 1))
    for folder in ("app", "knowledge", "models", "state"):
        print(root / folder, (root / folder).is_dir())
    for k in ("zim", "model"):
        a = active(db, k)
        print(k, a.path if a else "unconfigured")
        if a and k == "zim":
            print(
                "Full-text index",
                Reader(root / a.path, a.digest).archive.has_fulltext_index,
            )
    print(
        "Reviewed sections", db.execute("SELECT count(*) FROM sections").fetchone()[0]
    )
    native = Path("/data/data/com.termux/files/usr/bin/llama-server")
    print(
        "llama-server",
        shutil.which("llama-server") or (native if native.exists() else "missing"),
        settings(),
    )
    status()


def main():
    parser = argparse.ArgumentParser(
        description="Offline reader. For urgent situations use field emergency TOPIC"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ["ask", "search", "emergency", "read", "review"]:
        p = sub.add_parser(name)
        p.add_argument("text", nargs="?" if name in ("ask", "emergency") else None)
        if name == "ask":
            p.add_argument("--sources-only", action="store_true")
    p = sub.add_parser("import-manual")
    p.add_argument("pdf", type=Path)
    p.add_argument("record", type=Path)
    sub.add_parser("model").add_argument(
        "action", choices=["start", "stop", "status", "foreground"]
    )
    for name in ["verify", "doctor", "clear-cache"]:
        sub.add_parser(name)
    sub.add_parser("chat").add_argument("--room", default="main")
    args = parser.parse_args()
    cmd = args.cmd
    if cmd in ("search", "ask", "emergency"):
        q = args.text
        if q is None:
            q = getpass.getpass("Private question: ") if cmd == "ask" else ""
        return controller.run(
            None, q, "search" if getattr(args, "sources_only", False) else cmd
        )
    db = connect()
    if cmd == "chat":
        from .chat import tui

        return tui(db, args.room)
    if cmd == "doctor":
        doctor(db)
    elif cmd == "verify":
        assets.verify(db)
    elif cmd == "clear-cache":
        with db:
            db.execute("DELETE FROM locators")
    elif cmd == "model":
        if args.action == "start":
            server.start(explicit=True)
        elif args.action == "stop":
            server.stop()
        elif args.action == "foreground":
            a = active(db, "model")
            if not a:
                raise RuntimeError("No verified model")
            server.serve(root / a.path, settings().threads)
        status()
    elif cmd == "read":
        controller.read(db, args.text)
    elif cmd == "import-manual":
        print("Pending review", manuals.stage(db, args.pdf, args.record))
    elif cmd == "review":
        if not manuals.show(db, args.text, True):
            raise ValueError("unknown manual")


def entry():
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:
        msg = (
            str(exc)
            if type(exc) in (RuntimeError, ValueError, TimeoutError)
            else type(exc).__name__
        )
        sys.exit(
            "Field unavailable. "
            + clean(msg)[:180]
            + " Try field doctor or field verify."
        )
