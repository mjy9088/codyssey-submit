# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = []
# ///

"""Compatibility entry point for the Compose demo."""
import subprocess
import sys

import server


def print_url():
    with (server.ROOT / "scripts" / "demo_url.py").open(encoding="utf-8") as probe:
        server.compose("--profile", "demo", "exec", "-T", "backend", "python", "-", stdin=probe)


def start():
    server.compose("--profile", "demo", "up", "-d", "--build", "--wait", "--wait-timeout", "90")
    print_url()


def stop():
    server.compose("--profile", "demo", "stop")


if __name__ == "__main__":
    try:
        stop() if sys.argv[1:] == ["stop"] else start()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
