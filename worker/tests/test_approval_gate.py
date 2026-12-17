"""The publish gate must hold even if the application code is wrong."""
import psycopg
import pytest

from conftest import make_video


def test_worker_cannot_approve(worker, channel):
    v = make_video(worker, channel)
    with pytest.raises(psycopg.errors.RaiseException, match="only a signed-in human"):
        worker.execute("insert into approvals(video_id,version,decision) values (%s,1,'approved')", (v["id"],))


def test_worker_cannot_mark_video_approved_or_published(worker, channel):
    v = make_video(worker, channel)
    for status in ("approved", "scheduled", "publishing", "published"):
        with pytest.raises(psycopg.errors.RaiseException, match="no human approval"):
            worker.execute("update videos set status=%s where id=%s", (status, v["id"]))


def test_worker_cannot_queue_publish_job_or_publication(worker, channel):
    v = make_video(worker, channel)
    with pytest.raises(psycopg.errors.RaiseException, match="publish gate"):
        worker.execute("insert into jobs(owner,video_id,kind,payload) values (%s,%s,'publish','{\"version\":1}')",
                       (v["owner"], v["id"]))
    with pytest.raises(psycopg.errors.RaiseException, match="publish gate"):
        worker.execute("insert into publications(video_id,version,platform) values (%s,1,'instagram')", (v["id"],))


def test_human_approval_unlocks_publish(human, worker, channel):
    v = make_video(worker, channel)
    st = human.execute("select decide_video(%s,'approved') as s", (v["id"],)).fetchone()["s"]
    assert st == "approved"
    job = worker.execute("select * from jobs where video_id=%s and kind='publish'", (v["id"],)).fetchone()
    assert job and job["payload"]["version"] == 1
    worker.execute("insert into publications(video_id,version,platform) values (%s,1,'instagram')", (v["id"],))
    worker.execute("update videos set status='published' where id=%s", (v["id"],))
    log = worker.execute("select * from audit_log where video_id=%s", (v["id"],)).fetchall()
    assert log and log[0]["action"] == "decision:approved"


def test_cannot_approve_version_that_failed_qa(human, worker, channel):
    v = make_video(worker, channel, qa_passed=False)
    with pytest.raises(psycopg.errors.RaiseException, match="has not passed QA"):
        human.execute("select decide_video(%s,'approved')", (v["id"],))


def test_cannot_approve_before_video_is_ready(human, worker, channel):
    v = make_video(worker, channel, status="render")
    with pytest.raises(psycopg.errors.RaiseException, match="not awaiting approval"):
        human.execute("select decide_video(%s,'approved')", (v["id"],))


def test_new_version_needs_new_approval(human, worker, channel):
    v = make_video(worker, channel)
    human.execute("select decide_video(%s,'approved')", (v["id"],))
    worker.execute("insert into video_versions(video_id,version,qa_passed) values (%s,2,true)", (v["id"],))
    with pytest.raises(psycopg.errors.RaiseException, match="cannot change the version"):
        worker.execute("update videos set current_version=2 where id=%s", (v["id"],))
    # a publish job for an unapproved version is refused too
    with pytest.raises(psycopg.errors.RaiseException, match="publish gate"):
        worker.execute("insert into jobs(owner,video_id,kind,payload) values (%s,%s,'publish','{\"version\":2}')",
                       (v["owner"], v["id"]))


def test_rejection_after_approval_blocks_publish(human, worker, channel):
    v = make_video(worker, channel)
    human.execute("select decide_video(%s,'approved')", (v["id"],))
    human.execute("select decide_video(%s,'rejected','wrong hook')", (v["id"],))
    job = worker.execute("select id from jobs where video_id=%s and kind='publish'", (v["id"],)).fetchone()
    with pytest.raises(psycopg.errors.RaiseException, match="publish gate"):
        worker.execute("update jobs set status='running' where id=%s", (job["id"],))


def test_approvals_are_append_only(human, worker, channel):
    v = make_video(worker, channel)
    human.execute("select decide_video(%s,'approved')", (v["id"],))
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
        human.execute("update approvals set decision='rejected' where video_id=%s", (v["id"],))
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
        human.execute("delete from approvals where video_id=%s", (v["id"],))


def test_someone_else_cannot_approve(stranger, worker, channel):
    v = make_video(worker, channel)
    with pytest.raises(psycopg.errors.RaiseException, match="not found or not yours"):
        stranger.execute("select decide_video(%s,'approved')", (v["id"],))
    with pytest.raises(psycopg.errors.RaiseException, match="not the owner"):
        stranger.execute("insert into approvals(video_id,version,decision) values (%s,1,'approved')", (v["id"],))


def test_changes_requested_sends_back_to_script(human, worker, channel):
    v = make_video(worker, channel)
    st = human.execute("select decide_video(%s,'changes_requested','shorter hook') as s", (v["id"],)).fetchone()["s"]
    assert st == "changes_requested"
    j = worker.execute("select * from jobs where video_id=%s", (v["id"],)).fetchone()
    assert j["kind"] == "script" and j["payload"]["note"] == "shorter hook"


def test_baby_channel_must_be_made_for_kids(human):
    with pytest.raises(psycopg.errors.CheckViolation):
        human.execute("insert into channels(slug,name,brand,platform,made_for_kids)"
                      " values ('pp','Pebble Patch','baby','youtube',false)")
