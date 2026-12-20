"""Control only the local Uvicorn instance launched by this checkout."""
import os
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local"
RUN = LOCAL / "run"
READY = RUN / "ready"
STOP = RUN / "stop"
LOG = RUN / "server.log"
URL = "http://127.0.0.1:8000"


def compose(*args):
    subprocess.run([
        "docker", "compose", "--project-directory", str(ROOT),
        "-f", str(LOCAL / "compose.yaml"), *args,
    ], check=True)


def docker_ready():
    return subprocess.run(
        ["docker", "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ).returncode == 0


def start_db():
    try:
        if os.name == "nt" and not os.getenv("DOCKER_HOST") and not docker_ready():
            desktop = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Docker/Docker/Docker Desktop.exe"
            if desktop.is_file():
                print("Starting Docker Desktop...", flush=True)
                subprocess.Popen(
                    [str(desktop)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
                )
                for _ in range(60):
                    time.sleep(2)
                    if docker_ready():
                        break
        compose("up", "-d", "--wait", "db")
    except FileNotFoundError:
        sys.exit("Install Docker with Compose, or set DATABASE_URL in .env.")


def lock(handle):
    # The OS releases this lock even if the server crashes.
    handle.seek(0)
    if os.name == "nt":
        import msvcrt
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


def running():
    if not RUN.exists():
        return False
    with (RUN / "server.lock").open("a+b") as handle:
        try:
            lock(handle)
        except (PermissionError, BlockingIOError):
            return True
        return False


def serve(token):
    import uvicorn

    with (RUN / "server.lock").open("a+b") as handle:
        lock(handle)
        STOP.unlink(missing_ok=True)
        READY.unlink(missing_ok=True)
        server = uvicorn.Server(uvicorn.Config("app.main:app", access_log=False))

        def watch_stop():
            while not server.started and not STOP.exists():
                time.sleep(0.05)
            if server.started:
                READY.write_text(token, encoding="ascii")
            while not STOP.exists():
                time.sleep(0.2)
            server.should_exit = True

        threading.Thread(target=watch_stop, daemon=True).start()
        try:
            server.run()
        finally:
            READY.unlink(missing_ok=True)


def healthy():
    try:
        with urlopen(URL + "/health", timeout=0.5) as response:
            return response.status == 200
    except (OSError, URLError):
        return False


def status():
    if not running():
        print("Stopped")
    elif healthy():
        print("Running:", URL)
    else:
        sys.exit(f"Server not responding. See {LOG}")


def start():
    if running():
        return status()
    RUN.mkdir(parents=True, exist_ok=True)
    options = {"start_new_session": True}
    if os.name == "nt":
        options = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
    token = secrets.token_hex(16)
    with LOG.open("ab") as log:
        child = subprocess.Popen(
            [sys.executable, "-m", "scripts.server", "serve", token],
            stdin=subprocess.DEVNULL, stdout=log, stderr=log, **options
        )
    for _ in range(100):
        if child.poll() is not None:
            break
        try:
            ready = READY.read_text(encoding="ascii") == token
        except FileNotFoundError:
            ready = False
        if ready and healthy() and child.poll() is None:
            print("Running:", URL)
            return
        time.sleep(0.1)
    if child.poll() is None:
        child.terminate()
        child.wait()
    sys.exit(f"Startup failed. Check port 8000 and {LOG}")


def stop():
    if running():
        STOP.touch()
        for _ in range(150):
            if not running():
                break
            time.sleep(0.1)
        else:
            sys.exit(f"Shutdown timed out. See {LOG}")
    print("Stopped")


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "serve":
        serve(sys.argv[2])
    else:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
        if not os.getenv("DATABASE_URL"):
            start_db()
        if action == "restart":
            stop()
        if action in {"start", "restart"}:
            start()
