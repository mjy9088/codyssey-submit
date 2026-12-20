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

RUN = Path(".run")
RUN.mkdir(exist_ok=True)
READY = RUN / "ready"
STOP = RUN / 'stop'
LOG = RUN / "server.log"
URL = "http://127.0.0.1:8000"


def lock(handle):
    # The OS releases this lock even if the server crashes.
    if os.name == "nt":
        import msvcrt
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


def running():
    with (RUN / "server.lock").open("a+b") as handle:
        try:
            lock(handle)
        except (PermissionError, BlockingIOError):
            return True
        return False


def serve():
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
                READY.write_text(sys.argv[2])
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
            ready = READY.read_text() == token
        except FileNotFoundError:
            ready = False
        if ready and healthy() and child.poll() is None:
            print("Running:", URL)
            return
        time.sleep(0.1)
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
    if action == "restart":
        stop()
        start()
    else:
        {"start": start, "stop": stop, "status": status, "serve": serve}[action]()
