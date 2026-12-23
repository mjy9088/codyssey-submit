# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["python-dotenv==1.2.2"]
# ///

"""Run the full stack with a real AI provider and a public Cloudflare URL."""
import os
import shutil
import subprocess
import sys

from dotenv import dotenv_values

import server

REQUIRED = ("AI_API_KEY", "AI_API_URL", "AI_MODEL", "CHAT_PROVIDER_API_KEY")


def start():
    env = {**dotenv_values(server.ROOT / ".env"), **os.environ}
    missing = [name for name in REQUIRED if not (env.get(name) or "").strip()]
    if missing:
        sys.exit("Set these in .env: " + ", ".join(missing))
    if not shutil.which("cloudflared"):
        sys.exit("Install cloudflared first.")

    server.stop()
    server.start_db()
    server.compose("--profile", "full", "up", "-d", "--build", "--wait")
    print("Local:", server.URL)
    print("Open the trycloudflare.com URL below. Ctrl+C closes the tunnel.", flush=True)
    try:
        subprocess.run(["cloudflared", "tunnel", "--url", server.URL], check=True)
    except KeyboardInterrupt:
        print("Tunnel closed. Run `just demo-stop` to stop the containers.")


def stop():
    server.compose("--profile", "full", "stop")


if __name__ == "__main__":
    try:
        stop() if sys.argv[1:] == ["stop"] else start()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)