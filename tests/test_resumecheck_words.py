"""Resume check: possible typos and words from saved roles (2026-12-01)."""
from datetime import date, datetime, timedelta

from autoapply import leads, resumecheck
from autoapply.db import DB

TODAY = date(2026, 12, 2)


def _db(tmp_path):
    (tmp_path / "data").mkdir(exist_ok=True)
    return DB(tmp_path / "data" / "autoapply.db")


def _job(db, jid, status, desc, days_ago=5, title="Data Analyst"):
    db.upsert_job({"id": jid, "ats": "greenhouse", "company": jid, "title": title, "location": "", "url": "", "apply_url": "",
               "description": desc})
    when = (datetime(2026, 12, 2) - timedelta(days=days_ago)).isoformat(sep=" ", timespec="seconds")
    db.conn.execute("update jobs set status = ?, found_at = ? where id = ?", (status, when, jid))
    db.conn.commit()


def test_possible_typo_found_and_named():
    out = resumecheck.spelling("Worked with every stakehodler on weekly reports", set())
    assert [x["id"] for x in out] == ["typo:stakehodler"]
    assert out[0]["group"] == "worth_a_look" and "Possible" in out[0]["title"] and "stakeholder" in out[0]["body"]


def test_typo_skips_names_tech_and_allowlist():
    text = "Rivera led Kubernetes and dbt work; analytics onboarding; built pyspark jobs at Fenwick; Q3 2024 stakehodler"
    assert resumecheck.spelling(text, {"stakehodler"}) == []


def test_typo_cap_ten():
    text = " ".join(["recieved managment"] * 3 + ["accomodate", "seperate", "occurence", "definately", "goverment",
                                                    "enviroment", "untill", "wich", "becuase", "acheive", "beleive"])
    assert len(resumecheck.spelling(text, set())) == 10


def test_allowlist_has_context_postings_and_dismissed(tmp_path):
    (tmp_path / "materials" / "context").mkdir(parents=True)
    (tmp_path / "materials" / "context" / "about.md").write_text("I love Snowpark and Fivetranish tools")
    allow = resumecheck.allowlist(tmp_path, [{"title": "x", "company": "y", "description": "dagster pipelines"}], {"zzword"})
    assert {"fivetranish", "dagster", "zzword"} <= allow


def test_keywords_listed_with_counts_never_percent():
    roles = [{"title": "Analytics Engineer", "company": c, "description": d} for c, d in [
        ("A", "airflow pipelines and dbt"), ("B", "airflow and snowflake"), ("C", "airflow, snowflake, looker"),
        ("D", "snowflake warehouse")]]
    f = resumecheck.keywords("Data analyst. SQL, dbt, Looker dashboards.", roles)
    assert f["id"] == "keywords" and f["group"] == "worth_a_look"
    assert "airflow (in 3 of your 4 saved roles)" in f["body"] and "snowflake (in 3 of your 4 saved roles)" in f["body"]
    assert "dbt" not in f["body"].split("roles):")[0] and "%" not in f["body"]
    assert "only add" in f["body"].lower()


def test_keywords_needs_three_roles():
    roles = [{"title": "t", "company": "c", "description": "airflow"}] * 2
    assert resumecheck.keywords("sql", roles) is None


def test_saved_roles_query(tmp_path):
    db = _db(tmp_path)
    _job(db, "a", "prepped", "airflow")
    _job(db, "b", "submitted", "snowflake")
    _job(db, "c", "skipped", "nope")
    _job(db, "d", "submitted", "old", days_ago=90)
    _job(db, "e", "new", "starred one")
    leads.ensure(db)
    db.conn.execute("insert into leads (key, title, company, status, job_id, first_seen, last_seen) values "
                    "('k1', 'Analyst', 'Starco', 'starred', 'e', '2026-11-30', '2026-11-30')")
    db.conn.execute("insert into leads (key, title, company, status, description, first_seen, last_seen) values "
                    "('k2', 'Engineer', 'Pasted', 'starred', 'pasted text', '2026-11-30', '2026-11-30')")
    db.conn.commit()
    got = resumecheck.saved_roles(db, TODAY)
    descs = sorted(r["description"] for r in got)
    assert descs == ["airflow", "pasted text", "snowflake", "starred one"]


def test_spelling_without_the_package_is_quiet(monkeypatch):
    import builtins
    real = builtins.__import__

    def no_spell(name, *a, **k):
        if name == "spellchecker":
            raise ImportError("not installed")
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", no_spell)
    assert resumecheck.spelling("Worked with every stakehodler", set()) == []
