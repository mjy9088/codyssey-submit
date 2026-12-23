# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = []
# ///

"""Compatibility entry point for the Compose demo."""
import subprocess
import sys

import server


def start():
    server.compose("--profile", "demo", "up", "--build", "--abort-on-container-exit",
                   "--attach", "chat-provider", "--attach", "tunnel")


def stop():
    server.compose("--profile", "demo", "stop")


if __name__ == "__main__":
    try:
        stop() if sys.argv[1:] == ["stop"] else start()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
