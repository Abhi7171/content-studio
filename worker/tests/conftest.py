import os
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[2]
ADMIN_DSN = os.environ.get("TEST_ADMIN_DSN", "postgresql://postgres@/postgres?host=/tmp&port=54329")
REAL_REEL = os.environ.get("TEST_REEL_DIR", "/mnt/user-data/uploads/ReelFactory/reels/why-we-overthink")

OWNER = "11111111-1111-1111-1111-111111111111"
STRANGER = "22222222-2222-2222-2222-222222222222"


@pytest.fixture()
def dsn():
    name = "t_" + uuid.uuid4().hex[:10]
    with psycopg.connect(ADMIN_DSN, autocommit=True) as a:
        a.execute(f"create database {name}")
    d = ADMIN_DSN.replace("/postgres?", f"/{name}?")
    with psycopg.connect(d, autocommit=True) as c:
        c.execute((ROOT / "supabase/tests/supabase_stub.sql").read_text())
        c.execute((ROOT / "supabase/migrations/0001_init.sql").read_text())
    yield d
    with psycopg.connect(ADMIN_DSN, autocommit=True) as a:
        a.execute(f"drop database {name} with (force)")


def _conn(d, user=None):
    c = psycopg.connect(d, autocommit=True, row_factory=dict_row)
    if user:
        c.execute("select set_config('request.jwt.claim.sub', %s, false)", (user,))
    return c


@pytest.fixture()
def worker(dsn):
    """The AI worker: service connection, no signed-in user."""
    c = _conn(dsn)
    yield c
    c.close()


@pytest.fixture()
def human(dsn):
    c = _conn(dsn, OWNER)
    yield c
    c.close()


@pytest.fixture()
def stranger(dsn):
    c = _conn(dsn, STRANGER)
    yield c
    c.close()


@pytest.fixture()
def channel(human):
    human.execute("insert into settings(owner) values (%s)", (OWNER,))
    return human.execute(
        "insert into channels(slug,name,brand,platform) values ('whywedo-ig','Why We Do','psychology','instagram')"
        " returning *").fetchone()


def make_video(conn, channel, status="awaiting_approval", qa_passed=True, fmt="reel"):
    v = conn.execute(
        "insert into videos(owner,channel_id,format,title,status,current_version) values (%s,%s,%s,'t',%s,1)"
        " returning *", (OWNER, channel["id"], fmt, status)).fetchone()
    conn.execute("insert into video_versions(video_id,version,qa_passed,video_path) values (%s,1,%s,'/tmp/x.mp4')",
                 (v["id"], qa_passed))
    return v
