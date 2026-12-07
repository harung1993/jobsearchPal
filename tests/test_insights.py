from datetime import date

from autoapply import insights
from autoapply.db import DB


def test_no_cards_before_the_first_application(tmp_path):
    assert insights.cards(DB(tmp_path / "a.db"), date(2026, 12, 7)) == []


def test_cards_come_from_the_record(tmp_path):
    db = DB(tmp_path / "a.db")
    for i in range(4):
        jid = f"greenhouse:acme:{i}"
        db.upsert_job({"id": jid, "ats": "greenhouse", "company": "Acme", "title": "Analytics Engineer", "location": "",
                       "url": "u", "apply_url": "u", "description": ""})
        db.update(jid, status="submitted", submitted_at=f"2026-11-0{i + 1} 09:00")
    out = insights.cards(db, date(2026, 12, 7))
    assert out and out[0]["k"] == "Your record" and "4 applications sent" in out[0]["t"]
    assert len(out) <= insights.MAX_CARDS and all(c["href"].startswith("/") for c in out)
