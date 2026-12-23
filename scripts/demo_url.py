"""Print the issued Quick Tunnel URL and optionally check public access."""
import argparse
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


def wait_for_url():
    print("Waiting for Cloudflare to issue the Quick Tunnel URL...", flush=True)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        url = latest_url()
        if url:
            return url
        time.sleep(1)
    raise SystemExit("Cloudflare has not issued a URL yet. See: docker compose --profile demo logs tunnel")


def verify_url(url):
    print("Checking public DNS and HTTPS...", flush=True)
    health = url + "/health"
    try:
        with urlopen(health, timeout=4) as response:
            if response.geturl() == health and json.load(response) == {"status": "ok"}:
                print("Public access verified.", flush=True)
                return
    except HTTPError as exc:
        raise SystemExit(f"{health} returned HTTP {exc.code}.") from None
    except URLError as exc:
        if isinstance(exc.reason, socket.gaierror):
            raise SystemExit(f"DNS could not resolve {url}.") from None
        raise SystemExit(f"HTTPS connection failed for {url}: {exc.reason}") from None
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Health check failed for {url}: {exc}") from None
    raise SystemExit(f"{health} returned an unexpected response.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true", help="check public access to /health")
    args = parser.parse_args()
    url = wait_for_url()
    print(f"Quick Tunnel URL: {url}", flush=True)
    if args.verify:
        verify_url(url)
    else:
        print("Check public access with: just demo-url", flush=True)


if __name__ == "__main__":
    main()
