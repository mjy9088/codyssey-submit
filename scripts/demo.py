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
    running = server.compose("--profile", "demo", "ps", "--status", "running", "--quiet",
                             "backend", capture_stdout=True).stdout.strip()
    option = "--no-recreate" if running else "--build"
    server.compose("--profile", "demo", "up", "-d", option,
                   "--wait", "--wait-timeout", "90", "backend")
    server.compose("--profile", "demo", "stop", "tunnel")
    server.compose("--profile", "demo", "exec", "-T", "backend", "python", "-c",
                   "from pathlib import Path; Path('/run/chat-recall-tunnel/cloudflared.log').unlink(missing_ok=True)")
    server.compose("--profile", "demo", "up", "-d", "--no-deps", "tunnel")
    print_url()


def stop():
    server.compose("--profile", "demo", "stop")


if __name__ == "__main__":
    try:
        stop() if sys.argv[1:] == ["stop"] else start()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
