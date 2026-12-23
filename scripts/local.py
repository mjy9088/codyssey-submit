# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["python-dotenv==1.2.2"]
# ///

"""Entry point shared by just and direct development commands."""
import argparse
import os
import subprocess
import sys
from urllib.parse import urlsplit

from dotenv import load_dotenv

AI_SETTINGS = ("AI_API_KEY", "AI_API_URL", "AI_MODEL", "CHAT_PROVIDER_API_KEY")


def uses_local_db(database_url):
    if not database_url:
        return True
    try:
        url = urlsplit(database_url)
        return (
            url.scheme in {"postgres", "postgresql"}
            and url.hostname in {"localhost", "127.0.0.1"}
            and url.port == 55432
        )
    except ValueError:
        return False


def main():
    sys.dont_write_bytecode = True
    import server

    parser = argparse.ArgumentParser()
    lifecycle = ("start", "stop", "restart")
    parser.add_argument("action", choices=("bootstrap", *lifecycle, "status", "test"))
    parser.add_argument("target", nargs="?", choices=("all", "web", "ai", "db"))
    args = parser.parse_args()
    if args.target and args.action not in lifecycle:
        parser.error("target is only supported for start, stop, and restart")
    action = args.action
    target = args.target or "all"
    os.chdir(server.ROOT)
    load_dotenv(server.ROOT / ".env")
    env = {
        **os.environ,
        "UV_PROJECT_ENVIRONMENT": str(server.LOCAL / "venv"),
        "PYTHONPYCACHEPREFIX": str(server.LOCAL / "pycache"),
    }
    env.pop("VIRTUAL_ENV", None)
    if not env.get("CHAT_PROVIDER_URL") and all(env.get(key, "").strip() for key in AI_SETTINGS):
        env["CHAT_PROVIDER_URL"] = server.Service("ai").url + "/chat"

    try:
        if action == "bootstrap":
            subprocess.run(["uv", "sync", "--locked"], env=env, check=True)
        elif action == "status":
            for name in server.SERVICES:
                server.Service(name).status()
        elif action == "test":
            server.start_db()
            subprocess.run(["uv", "run", "--locked", "--no-active", "python", "-m", "pytest", "-q"],
                           env=env, check=True)
        else:
            services = [name for name in server.SERVICES if target in {"all", name}]
            database = target == "db" or (target == "all" and uses_local_db(env.get("DATABASE_URL")))
            if action in {"start", "restart"}:
                for name in services:
                    server.Service(name).check_startable(restarting=action == "restart")
            if action in {"stop", "restart"}:
                for name in reversed(services):
                    server.Service(name).stop()
            if database:
                if action == "stop":
                    server.compose("stop", "db")
                else:
                    server.start_db(restart=action == "restart", reject_running=action == "start")
            if services and action != "stop":
                subprocess.run(["uv", "run", "--locked", "--no-active", "--no-dev",
                                "python", "-m", "scripts.server", "start", *services],
                               env=env, check=True)
    except subprocess.CalledProcessError as exc:
        raise SystemExit(exc.returncode) from None


if __name__ == "__main__":
    main()
