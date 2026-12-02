"""Tomorrow's suggestions and the resume-matched Apply choices (Coach checks in, 2026-12-01). All plain code."""
from datetime import date, datetime

import pytest

from autoapply import benefits, coach, dayplan, goals, stats
from autoapply.config import Settings
from autoapply.db import DB

WED = date(2026, 12, 2)   # a Wednesday
THU = date(2026, 12, 3)


@pytest.fixture
def db(tmp_path):
    (tmp_path / "data").mkdir()
    return DB(tmp_path / "data" / "autoapply.db")


@pytest.fixture
def settings(tmp_path):
    (tmp_path / "materials" / "context").mkdir(parents=True)
    (tmp_path / "materials" / "context" / "notes.md").write_text("dbt snowflake airflow looker analytics engineering sql python " * 3)
    return Settings(root=tmp_path, profile={"first_name": "Alex"},
                    raw={"data_dir": str(tmp_path / "data"),
                         "search": {"title_keywords": ["analytics engineer"]},
                         "work_search": {"label": "DUA", "weekly_minimum": 3, "claiming": True, "state": "MA",
                                         "certify_day": "Sunday"}})


def _job(db, n, company, title="Analytics Engineer", status="new", desc="dbt snowflake airflow looker sql"):
    jid = f"greenhouse:{company.lower()}:{n}"
    db.upsert_job({"id": jid, "ats": "greenhouse", "company": company, "title": title, "location": "Remote",
                   "url": f"https://x/{n}", "apply_url": f"https://x/{n}", "description": desc})
    db.conn.execute("update jobs set found_at = ? where id = ?", (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), jid))
    db.conn.commit()
    if status != "new":
        db.update(jid, status=status)
    return jid


def test_choices_ready_first_then_picks_then_shortlist(db, settings):
    a = _job(db, 1, "Acme")
    f = _job(db, 2, "Fennel", status="filled")
    out = dayplan.apply_choices(db, settings)
    assert [c["job_id"] for c in out][:2] == [f, a]
    assert out[0]["state"] == "Ready to submit" and out[1]["state"] == "Prepared by morning"


def test_choices_one_per_company(db, settings):
    _job(db, 1, "Acme")
    _job(db, 2, "Acme", title="Senior Analytics Engineer")
    _job(db, 3, "Brightwater")
    assert sorted(c["company"] for c in dayplan.apply_choices(db, settings)) == ["Acme", "Brightwater"]


def test_closed_or_skipped_job_drops_out(db, settings):
    _job(db, 1, "Acme", status="skipped")
    _job(db, 2, "Fennel", status="submitted")
    assert dayplan.apply_choices(db, settings) == []


def test_fit_line_names_resume_words(db, settings):
    _job(db, 1, "Acme")
    fit = dayplan.apply_choices(db, settings)[0]["fit"]
    assert "Your title" in fit and "resume words" in fit and "dbt" in fit


def test_apply_goal_from_weekly_plan_and_rough_cap(db):
    week = stats.week_start(THU)
    goals.save_week(db, week, {"apps": 10, "reach": 0, "prep": 0, "learn": 0}, ["Mon", "Tue", "Wed", "Thu", "Fri"],
                    "", "", week)
    assert dayplan.apply_goal(db, THU, rough=False) == 2
    assert dayplan.apply_goal(db, THU, rough=True) == 1
    assert dayplan.apply_goal(db, date(2027, 1, 7), rough=False) == 1  # no plan that week


def test_suggest_dated_items_first(db, settings):
    benefits.add_task(db, "Initial RESEA review", due=THU.isoformat(), kind="resea")
    items = dayplan.suggest(db, settings, THU, datetime(2026, 12, 2, 20, 0))
    assert items[0]["text"].startswith("Initial RESEA review") and items[0]["task_id"]
    assert items[-1]["kind"] == "you" and items[-1]["text"] == ""


def test_suggest_claim_day_the_day_before(db, settings):
    sat = date(2026, 12, 5)
    items = dayplan.suggest(db, settings, date(2026, 12, 6), datetime.combine(sat, datetime.min.time()))
    assert any("benefit payment" in i["text"] for i in items)


def test_suggest_after_rough_day_is_small(db, settings):
    week = stats.week_start(THU)
    goals.save_week(db, week, {"apps": 5, "reach": 120, "prep": 60, "learn": 60}, ["Mon", "Tue", "Wed", "Thu", "Fri"],
                    "", "", week)
    dayplan.save(db, WED, [], "evening")
    dayplan.set_mood(db, WED, "rough")
    items = dayplan.suggest(db, settings, THU, datetime(2026, 12, 2, 20, 0))
    assert [i["kind"] for i in items if i["kind"] in ("reach", "prep", "learn")] == []
    assert items[-1]["kind"] == "you"


def test_suggest_dua_line_only_from_wednesday(db, settings):
    tue_eve = datetime(2026, 12, 1, 20, 0)   # planning Wednesday
    mon_eve = datetime(2026, 11, 30, 20, 0)  # planning Tuesday
    assert any(i["kind"] == "dua" for i in dayplan.suggest(db, settings, WED, tue_eve))
    assert not any(i["kind"] == "dua" for i in dayplan.suggest(db, settings, date(2026, 12, 1), mon_eve))


def test_queued_jobs_only_new(db):
    a = _job(db, 1, "Acme")
    f = _job(db, 2, "Fennel", status="filled")
    dayplan.save(db, THU, [{"text": "Send Acme", "kind": "apply", "job_id": a},
                           {"text": "Send Fennel", "kind": "apply", "job_id": f}], "evening")
    assert dayplan.queued_jobs(db, THU) == [a]


def test_rough_recent_counts_answered_days(db):
    for d, m in [(date(2026, 11, 28), "rough"), (date(2026, 11, 29), "ok"), (date(2026, 11, 30), "rough"),
                 (date(2026, 12, 1), "rough")]:
        dayplan.save(db, d, [], "evening")
        dayplan.set_mood(db, d, m)
    assert dayplan.rough_recent(db, WED) == 3
    assert dayplan.was_rough(db, date(2026, 12, 1)) and not dayplan.was_rough(db, date(2026, 11, 29))


def test_dua_line_reads_as_a_sentence(db, settings):
    tue_eve = datetime(2026, 12, 1, 20, 0)
    line = next(i["text"] for i in dayplan.suggest(db, settings, WED, tue_eve) if i["kind"] == "dua")
    assert line == "Log 3 more DUA activities to cover this week"
    settings.raw["work_search"]["label"] = "Work search"
    line = next(i["text"] for i in dayplan.suggest(db, settings, WED, tue_eve) if i["kind"] == "dua")
    assert line == "Log 3 more work search activities to cover this week"
