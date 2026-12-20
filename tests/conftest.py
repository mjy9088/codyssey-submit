from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from app import db


@pytest.fixture(scope="session", autouse=True)
def isolated_schema():
    # Never run the test suite against an externally configured database.
    name = "test_" + uuid4().hex
    ident = sql.Identifier(name)
    with psycopg.connect(db.LOCAL_URL, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(ident))
        try:
            with pytest.MonkeyPatch.context() as patch:
                url = make_conninfo(db.LOCAL_URL, options=f"-c search_path={name}")
                patch.setenv("DATABASE_URL", url)
                patch.delenv("CHAT_PROVIDER_URL", raising=False)
                db.initialize()
                yield
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(ident))
