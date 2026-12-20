import os
from pathlib import Path

import psycopg

LOCAL_URL = "postgresql://recall:recall_local_only@127.0.0.1:55432/recall"


def connect():
    return psycopg.connect(os.getenv("DATABASE_URL") or LOCAL_URL, connect_timeout=4)


def initialize():
    with connect() as db:
        db.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
