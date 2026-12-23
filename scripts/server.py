"""Control the local Uvicorn processes launched by this checkout."""
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local"

SERVICES = {
    "ai": ("chat_provider.main:app", 8001, LOCAL / "run" / "ai"),
    "web": ("app.main:app", 8000, LOCAL / "run"),
}


def compose(*args, capture_stdout=False, stdin=None):
    return subprocess.run([
        "docker", "compose", "--project-directory", str(ROOT),
        "-f", str(ROOT / "compose.yaml"), *args,
    ], check=True, text=True, stdin=stdin, stdout=subprocess.PIPE if capture_stdout else None)


def docker_ready():
    return subprocess.run(
        ["docker", "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ).returncode == 0


def start_db(*, restart=False, reject_running=False):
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
        if restart:
            compose("stop", "db")
        elif reject_running and compose(
            "ps", "--status", "running", "-q", "db", capture_stdout=True
        ).stdout.strip():
            sys.exit("db: already running. Use restart.")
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


class Service:
    def __init__(self, name):
        self.name = name
        self.app, self.port, self.run_dir = SERVICES[name]
        self.url = f"http://127.0.0.1:{self.port}"
        self.ready_file = self.run_dir / "ready"
        self.stop_file = self.run_dir / "stop"
        self.log_file = self.run_dir / "server.log"

    def running(self):
        if not self.run_dir.exists():
            return False
        with (self.run_dir / "server.lock").open("a+b") as handle:
            try:
                lock(handle)
            except (PermissionError, BlockingIOError):
                return True
            return False

    def serve(self, token):
        import uvicorn

        with (self.run_dir / "server.lock").open("a+b") as handle:
            lock(handle)
            self.stop_file.unlink(missing_ok=True)
            self.ready_file.unlink(missing_ok=True)
            server = uvicorn.Server(uvicorn.Config(self.app, port=self.port, access_log=False))

            def watch_stop():
                while not server.started and not self.stop_file.exists():
                    time.sleep(0.05)
                if server.started:
                    self.ready_file.write_text(token, encoding="ascii")
                while not self.stop_file.exists():
                    time.sleep(0.2)
                server.should_exit = True

            threading.Thread(target=watch_stop, daemon=True).start()
            try:
                server.run()
            finally:
                self.ready_file.unlink(missing_ok=True)

    def healthy(self):
        try:
            with urlopen(self.url + "/health", timeout=0.5) as response:
                return response.status == 200
        except (OSError, URLError):
            return False

    def status(self):
        if not self.running():
            print(f"{self.name}: stopped")
        elif self.healthy():
            print(f"{self.name}: running at {self.url}")
        else:
            sys.exit(f"{self.name}: not responding. See {self.log_file}")

    def check_startable(self, *, restarting=False):
        if self.running():
            if restarting:
                return
            sys.exit(f"{self.name}: already running. Use restart.")
        try:
            connection = socket.create_connection(("127.0.0.1", self.port), timeout=0.5)
        except OSError:
            return
        connection.close()
        sys.exit(f"{self.name}: port {self.port} is already in use.")

    def start(self):
        self.check_startable()
        self.run_dir.mkdir(parents=True, exist_ok=True)
        options = {"start_new_session": True}
        if os.name == "nt":
            options = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
        token = secrets.token_hex(16)
        with self.log_file.open("ab") as log:
            child = subprocess.Popen(
                [sys.executable, "-m", "scripts.server", "serve", self.name, token],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log, **options
            )
        for _ in range(100):
            if child.poll() is not None:
                break
            try:
                ready = self.ready_file.read_text(encoding="ascii") == token
            except FileNotFoundError:
                ready = False
            if ready and self.healthy() and child.poll() is None:
                print(f"{self.name}: running at {self.url}")
                return
            time.sleep(0.1)
        if child.poll() is None:
            child.terminate()
            child.wait()
        sys.exit(f"{self.name}: startup failed. Check port {self.port} and {self.log_file}")

    def stop(self):
        if self.running():
            self.stop_file.touch()
            for _ in range(150):
                if not self.running():
                    break
                time.sleep(0.1)
            else:
                sys.exit(f"{self.name}: shutdown timed out. See {self.log_file}")
        print(f"{self.name}: stopped", flush=True)


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "serve":
        Service(sys.argv[2]).serve(sys.argv[3])
    elif action == "start":
        for name in sys.argv[2:]:
            Service(name).start()
