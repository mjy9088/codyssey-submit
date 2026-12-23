"""Print a Quick Tunnel URL once it serves this application's health check."""
import json
import re
import socket
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


LOG = Path("/run/chat-recall-tunnel/cloudflared.log")
QUICK_URL = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com\b")


def latest_url():
    try:
        addresses = QUICK_URL.findall(LOG.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    return addresses[-1] if addresses else None


def print_public_url():
    deadline = time.monotonic() + 35
    problem = "Cloudflare has not issued a Quick Tunnel URL."
    while time.monotonic() < deadline:
        url = latest_url()
        if url:
            health = url + "/health"
            try:
                with urlopen(health, timeout=4) as response:
                    if response.geturl() == health and json.load(response) == {"status": "ok"}:
                        print(f"Public URL: {url}", flush=True)
                        return
                problem = f"{url} returned an unexpected health response."
            except HTTPError as exc:
                problem = f"{url}/health returned HTTP {exc.code}."
            except URLError as exc:
                if isinstance(exc.reason, socket.gaierror):
                    problem = f"DNS could not resolve {url}."
                else:
                    problem = f"HTTPS connection failed for {url}: {exc.reason}"
            except (OSError, ValueError) as exc:
                problem = f"Health check failed for {url}: {exc}"
        time.sleep(2)

    raise SystemExit(
        f"{problem}\nRequest a new URL with: just demo\nCheck the current URL with: just demo-url\n"
        "Local URL: http://127.0.0.1:8000"
    )


if __name__ == "__main__":
    print_public_url()
