import threading

from conftest import OWNER, make_video
from studio import db


def test_claim_complete(worker, channel):
    v = make_video(worker, channel, status="scripting")
    jid = db.enqueue(worker, OWNER, str(v["id"]), "script")
    j = db.claim(worker, "w1", ["script"])
    assert j["id"] == jid and j["status"] == "running" and j["attempts"] == 1
    assert db.claim(worker, "w2", ["script"]) is None
    db.complete(worker, jid, {"ok": 1})
    assert worker.execute("select status from jobs where id=%s", (jid,)).fetchone()["status"] == "done"


def test_retry_with_backoff_then_fail(worker, channel):
    v = make_video(worker, channel, status="scripting")
    jid = db.enqueue(worker, OWNER, str(v["id"]), "script")
    for attempt in (1, 2):
        worker.execute("update jobs set run_after=now() where id=%s", (jid,))
        assert db.claim(worker, "w", ["script"])["attempts"] == attempt
        assert db.fail(worker, jid, "boom") == "queued"
        delay = worker.execute("select extract(epoch from run_after-now()) as d from jobs where id=%s", (jid,)).fetchone()["d"]
        assert 60 * 2 ** (attempt - 1) - 5 < float(delay) <= 60 * 2 ** (attempt - 1)
    worker.execute("update jobs set run_after=now() where id=%s", (jid,))
    db.claim(worker, "w", ["script"])
    assert db.fail(worker, jid, "boom") == "failed"


def test_two_workers_never_get_the_same_job(dsn, worker, channel):
    import psycopg
    from psycopg.rows import dict_row
    v = make_video(worker, channel, status="scripting")
    for _ in range(20):
        db.enqueue(worker, OWNER, str(v["id"]), "script")
    got: list[int] = []
    lock = threading.Lock()

    def run(name):
        c = psycopg.connect(dsn, autocommit=True, row_factory=dict_row)
        while (j := db.claim(c, name, ["script"])):
            with lock:
                got.append(j["id"])
        c.close()

    ts = [threading.Thread(target=run, args=(f"w{i}",)) for i in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(got) == 20 and len(set(got)) == 20


def test_stale_jobs_are_requeued(worker, channel):
    v = make_video(worker, channel, status="scripting")
    jid = db.enqueue(worker, OWNER, str(v["id"]), "script")
    db.claim(worker, "dead", ["script"])
    worker.execute("update jobs set locked_at=now()-interval '2 hours' where id=%s", (jid,))
    assert worker.execute("select requeue_stale_jobs() as n").fetchone()["n"] == 1


def test_budget(worker, channel):
    assert db.budget_left_inr(worker, OWNER) == 8000
    db.log_cost(worker, OWNER, None, "anthropic", "claude-sonnet-5-5", usd=10.0)
    assert db.budget_left_inr(worker, OWNER) == 8000 - 900


def test_duplicate_topic_detection(human, channel):
    human.execute("insert into topics(channel_id,title) values (%s,'Why we overthink everything')", (channel["id"],))
    rows = human.execute("select * from similar_topics(%s,'Why do we overthink everything?')", (channel["id"],)).fetchall()
    assert rows and rows[0]["score"] > 0.5
    assert not human.execute("select * from similar_topics(%s,'How touchscreens work')", (channel["id"],)).fetchall()
