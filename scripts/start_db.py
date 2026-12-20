import os
import subprocess

if not os.getenv("DATABASE_URL"):
    subprocess.run(["docker", "compose", "up", "-d", "--wait", "db"], check=True)
