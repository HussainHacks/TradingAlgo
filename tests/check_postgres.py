"""Integration on disposable PostgreSQL DB. Never connects to primary ledger for writes."""

from datetime import datetime, timezone, timedelta
import os
from uuid import uuid4
import psycopg
from psycopg import sql
from apex.engine import Paper, Bar

dsn = os.environ["APEX_LEDGER"]
name = "verify_" + uuid4().hex
with psycopg.connect(dsn, autocommit=True) as admin:
    admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        other = dsn.rsplit("/", 1)[0] + "/" + name
        now = datetime.now(timezone.utc)
        bar = Bar(now - timedelta(seconds=2), "BTC/USD", 100, 101, 98, 100, 1000000)
        Paper(other).step(bar, 0.04)
        later = Bar(now, "BTC/USD", 100, 101, 98, 100, 1000000)
        Paper(other).step(later, None)
        Paper(other).step(later, None)
        state = Paper(other).snapshot()
        assert len(state["orders"]) == 1 and state["positions"]["BTC/USD"]["qty"] > 0
        Paper(other).kill()
        assert Paper(other).snapshot()["killed"]
        print("PostgreSQL recovery, replay and shutdown passed")
    finally:
        admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
