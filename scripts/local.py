# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = []
# ///

"""Entry point shared by just and direct development commands."""
import argparse
import os
import subprocess
import sys


def main():
    sys.dont_write_bytecode = True
    import server

    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("start", "stop", "restart", "status", "db-start", "db-stop", "test"))
    action = parser.parse_args().action
    os.chdir(server.ROOT)

    try:
        if action in {"stop", "status"}:
            getattr(server, action)()
            return
        if action == "db-stop":
            server.stop()
            server.compose("stop", "db")
            return

        env = {
            **os.environ,
            "UV_PROJECT_ENVIRONMENT": str(server.LOCAL / "venv"),
            "PYTHONPYCACHEPREFIX": str(server.LOCAL / "pycache"),
        }
        command = ["uv", "run", "--locked", "--no-active"]
        if action == "test":
            server.start_db()
            command += ["python", "-m", "pytest", "-q"]
        else:
            command += ["--no-dev", "python", "-m", "scripts.server", action]
        raise SystemExit(subprocess.call(command, env=env))
    except subprocess.CalledProcessError as exc:
        raise SystemExit(exc.returncode) from None


if __name__ == "__main__":
    main()
